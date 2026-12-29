"""Judge a camera case that a card script runs (``when=CARD``), from the files on the card.

The cable changes what such a case looks at, so no session with ``--on camera`` can run it. ``judge`` reads the script's log
and screen copies and adds a sealed attempt to the case's file, as such a session does. The attempt counts after ``confirm``
has compared the settings from before the script with those after ``camera restore``. From ``cli/``:

    uv run python tests/cardcase.py judge CASE CARD_FOLDER BEFORE.json --build NAME --sha256 HEX
    uv run python tests/cardcase.py confirm CASE BEFORE.json AFTER.json
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

from cardrun import LOG, measured
from envs import ROOT, differs
from featurecases import attempt

from epm2mod import camrestore, codedeps, testcases
from epm2mod.errors import Epm2ModError
from epm2mod.fileio import read_bytes, read_json
from epm2mod.hashing import sha256_bytes
from epm2mod.paths import RepoPaths

#: Why an attempt does not count before ``confirm``.
UNCONFIRMED = "nothing has compared the settings after the restore yet"


def card_case(case_id: str) -> testcases.Case:
    """The case with this id.

    Raises:
        Epm2ModError: no case with ``CARD`` has it.
    """
    for case in testcases.cases(ROOT):
        if case.id == case_id and case.when == testcases.CARD:
            return case
    raise Epm2ModError(f"{case_id} is no case that a card script runs")


def judge(case_id: str, folder: Path, saved: Path, build: str, sha256: str) -> Path:
    """Measure one run and add its attempt, held until ``confirm``; return the case's file.

    Raises:
        Epm2ModError: the files are of another build, image or script, one is not copied yet, or an attempt has them
            already and the code that reads them is the same; nothing is written.
    """
    case, before = card_case(case_id), read_json(saved)
    if sha256 not in testcases.images(ROOT, build):
        raise Epm2ModError(f"{sha256[:12]} is no image of {build}")
    label = RepoPaths(ROOT).build(build).label
    if before["label"] != label:
        raise Epm2ModError(
            f"the camera had the build label {before['label']}, and {build} has {label}"
        )
    log = sha256_bytes(read_bytes(folder / LOG))
    source = testcases.card_script(case)
    ran_by = f"card script {source.name}, sha256 {sha256_bytes(read_bytes(source))}"
    code = testcases.depends(codedeps.Code(ROOT), case)
    old = testcases.load(ROOT, case_id)["attempts"]
    judged = [a for a in old if a["notes"].get("log") == log]
    if judged:
        # When only the code that reads the log changed, judge the last run's files again: the camera did not change
        last = old[-1]
        if judged[-1] is not last or last["code"] == code or last["ran by"] != ran_by:
            raise Epm2ModError("an attempt has this log already")
    c, seconds = measured(case, folder, build, sha256)
    # a run that ended well wrote all its files, so a missing one was not copied: that says nothing about the camera
    if any(m["field"] == "the script's end status" and m["measured"] == 0 for m in c.measures):
        text = testcases.card_script(case).read_text(encoding="utf-8")
        names = re.findall(r"^\s*shell file memdump (\S+)", text, re.M)
        if missing := [x for x in names if not (folder / x).is_file()]:
            raise Epm2ModError(f"copy these files from the card first: {', '.join(missing)}")
    c.notes |= {"log": log, "settings before": sha256_bytes(read_bytes(saved))}
    if judged:
        c.notes["judged again, the run of"] = judged[0]["day"]

    head = ["git", "-C", str(ROOT), "rev-parse", "HEAD"]
    about = {
        "build": build,
        "image": sha256,
        "camera": before["serial"][-3:],
        "commit": subprocess.run(head, capture_output=True, text=True).stdout.strip(),
        "ran by": ran_by,
        "specs": testcases.specs(ROOT, build),
        "code": code,
    }
    good = all(m["measured"] == m["expected"] for m in c.measures)
    outcome = "passed" if good else "failed", ""
    done = attempt(case_id, c, outcome, seconds, about)  # type: ignore[arg-type]
    return testcases.add(ROOT, done, UNCONFIRMED)


def confirm(case_id: str, saved: Path, after: Path) -> list[str]:
    """Let the last attempt count when the settings after the restore are those from before the script; else keep it held.
    Return what differs.

    Raises:
        Epm2ModError: the snapshots are not of the attempt's build and camera; nothing changes.
    """
    card_case(case_id)
    attempts = testcases.load(ROOT, case_id)["attempts"]
    if not attempts or attempts[-1]["notes"].get("settings before") != sha256_bytes(
        read_bytes(saved)
    ):
        raise Epm2ModError(f"{saved.name} is not the snapshot of the last attempt")
    before, now = read_json(saved), read_json(after)
    camrestore.check_same(before, now)
    if now["label"] != before["label"] or now["clock"] <= before["clock"]:
        raise Epm2ModError(f"{after.name} is of another build, or not from after it")
    left = differs(before, now)
    testcases.hold(ROOT, case_id, f"not back: {'; '.join(left)}" if left else "")
    return left


def main() -> int:
    """Run ``judge`` or ``confirm``; 0 when the case passed, or its attempt counts now."""
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    one = actions.add_parser("judge")
    two = actions.add_parser("confirm")
    for each in (one, two):
        each.add_argument("case")
    one.add_argument("card", type=Path)
    for each in (one, two):
        each.add_argument("before", type=Path)
    two.add_argument("after", type=Path)
    one.add_argument("--build", required=True)
    one.add_argument("--sha256", required=True)
    args = parser.parse_args()
    try:
        if args.action == "confirm":
            left = confirm(args.case, args.before, args.after)
            print("\n".join(left) or "the settings are back: the attempt counts")
            return 1 if left else 0
        file = judge(args.case, args.card, args.before, args.build, args.sha256)
    except Epm2ModError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    last = testcases.load(ROOT, args.case)["attempts"][-1]
    for m in last["measures"]:
        print(f"{m['field']}: {m['measured']}, expected {m['expected']}")
    print(f"{last['outcome']}, held until `confirm`: {file}")
    return 0 if testcases.passed(last) else 1


if __name__ == "__main__":
    sys.exit(main())
