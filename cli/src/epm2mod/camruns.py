"""The sealed record of a camera run before a release: one compact JSON file in the project's camera runs folder.

The test suite writes it when it runs on the camera with ``--record NAME``, in a file named for its day and its name. A release of
the pinned build (``epm2mod release check``) and ``epm2mod build pin`` need a record of the build's camera run that
passes ``problems``; the camera evidence check of a pull request checks every record that the change adds or edits.

A record (``SCHEMA``) holds:

- ``name``, ``day``, ``env`` (camera, or the environment that ran the checks), ``build`` (name), ``label`` and
  ``build_sha256`` (the sha256 of each file of the build that may have been flashed: the build and its Disable IBIS
  variant, or the one file the run names);
- ``setup``: the computer and the camera's USB bus and port, read from the computer;
- ``checks``: for each check its ``id``, ``scenario``, ``outcome`` (passed, failed or skipped), ``verdict``,
  ``reason``, a camera script's end ``status`` (0: it ran to its end; absent for other checks), ``measures`` (each ``field``, ``measured``, ``expected``), and its side effects (``before``,
  ``after``, ``changed``, and ``samples`` with only the keys of ``SAMPLE_KEYS``);
- ``before`` and ``after``: the first and the last snapshot of the session; ``wear``: ``used`` (``used`` of them)
  and ``budget``, each a value for each of ``COUNTERS``;
- ``left_out``: each e2e test the run left out (deselected, skipped), with the record or evidence that covers it
  (``session_problems``);
- ``sha256``: the seal (``runchecks.digest``), so an edited record fails.

The checks recompute every verdict from the measures and the wear from the snapshots; the stored verdicts are only
compared with them. The module needs only the standard library, so a check without the package's dependencies can
import it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .runchecks import digest, seal

Run = dict[str, Any]

SCHEMA = "epm2-camera-run/1"
COUNTERS = ("shutter", "flashes", "replugs", "live_view_min")
#: The snapshot keys a record keeps for each sample; the before and after snapshots keep every key.
SAMPLE_KEYS = (
    "t",
    "event",
    "temperature",
    "battery",
    "heap",
    "shutter",
    "usb_connects",
    "live_view_min",
)


def used(before: Run, after: Run) -> dict[str, float]:
    """The wear from snapshot ``before`` to snapshot ``after``, for each of ``COUNTERS``."""
    keys = {"replugs": "usb_connects"}
    return {
        k: (after.get(keys.get(k, k)) or 0) - (before.get(keys.get(k, k)) or 0)
        for k in COUNTERS
    }


def verdict(check: Run) -> str:
    """The verdict of a check from its stored values: skipped, failed (a measure differs, or a reason) or passed."""
    if check.get("outcome") == "skipped":
        return "skipped"
    differ = [m for m in check.get("measures", []) if m["measured"] != m["expected"]]
    return "failed" if differ or check.get("reason") else "passed"


def make(
    name: str,
    day: str,
    build: str,
    label: str,
    shas: list[str],
    results: list[Run],
    budget: dict[str, float],
    left_out: dict[str, str] | None = None,
) -> Run:
    """The sealed record of a session's check results (the test suite's), with the wear ``budget`` it declared and
    the tests it ``left_out``, each with what covers it."""
    checks, snaps = [], []
    for r in results:
        side = r.get("side_effects") or {}
        if side.get("before"):
            snaps.append(side["before"])
        if side.get("after"):
            snaps.append(side["after"])
        checks.append(
            {
                "id": r["id"],
                "scenario": r["scenario"],
                "outcome": r["outcome"],
                "reason": r["reason"],
                **({"status": r["status"]} if r.get("status") is not None else {}),
                "measures": r.get("measures", []),
                "env": side.get("env", ""),
                "before": side.get("before", {}),
                "after": side.get("after", {}),
                "changed": side.get("changed", []),
                "samples": [
                    {k: s[k] for k in SAMPLE_KEYS if k in s}
                    for s in side.get("samples", [])
                ],
            }
        )
    for c in checks:
        c["verdict"] = verdict(c)
    envs = sorted({c["env"] for c in checks if c["env"]})
    before, after = (snaps[0], snaps[-1]) if snaps else ({}, {})
    doc: Run = {
        "schema": SCHEMA,
        "name": name,
        "day": day,
        "env": envs[0] if len(envs) == 1 else ",".join(envs),
        "build": build,
        "label": label,
        "build_sha256": sorted(set(shas)),
        "setup": before.get("setup", {}),
        "checks": checks,
        "before": before,
        "after": after,
        "wear": {"used": used(before, after), "budget": budget},
        **({"left_out": left_out} if left_out else {}),
    }
    return seal(doc)


def test_of(nodeid: str) -> str:
    """The test function of a pytest node id: ``FILE::test_soak`` gives ``test_soak``."""
    return nodeid.rsplit("::", 1)[-1].split("[", 1)[0]


def session_problems(
    name: str, ran: dict[str, str], left_out: dict[str, str], covered: dict[str, str]
) -> list[str]:
    """Why the session ``name`` may not give a record; empty if it may.

    ``ran``: {node id: passed, failed, skipped or xfailed} of each test that ran. ``left_out``: {node id or test
    module: why} of each test the session collected and did not run (deselected, as the slow ones) or did not collect.
    ``covered``: the plan's section Covered elsewhere ({test: record or evidence}). A session whose ``name`` is a
    record there is that separate record: its own tests must have run, the rest may be left out. Any other session
    may leave out only the tests that section names; a skipped test counts as left out.
    """
    own = sorted(t for t, by in covered.items() if by == name)
    if own:
        done = {test_of(n) for n, o in ran.items() if o in ("passed", "xfailed")}
        return [
            f"{t} did not run, and this record covers it" for t in own if t not in done
        ]
    gone = dict(left_out)
    gone.update({n: "skipped" for n, o in ran.items() if o == "skipped"})
    return [
        f"{n} was {why}, and the plan's section Covered elsewhere does not name it"
        for n, why in sorted(gone.items())
        if test_of(n) not in covered
    ]


def problems(doc: Run) -> list[str]:
    """What is wrong with a record: its schema or seal, a verdict or the wear that its values do not give, and a check
    that failed. A declared expected failure (pytest's xfail, as W13's accepted known issue) is stored as skipped.
    """
    if doc.get("schema") != SCHEMA:
        return [f"the schema is {doc.get('schema')!r}, not {SCHEMA}"]
    if doc.get("sha256") != digest(doc):
        return ["the seal does not match: the record was edited after the run"]
    out = []
    for c in doc["checks"]:
        if c["verdict"] != verdict(c):
            out.append(
                f"{c['id']}: the verdict is {c['verdict']}, its values give {verdict(c)}"
            )
    failed = [c["id"] for c in doc["checks"] if verdict(c) == "failed"]
    if failed:
        out.append("failed: " + ", ".join(failed))
    wear = doc["wear"]
    if wear["used"] != used(doc["before"], doc["after"]):
        out.append("the wear does not match the first and the last snapshot")
    for k in COUNTERS:
        if wear["used"].get(k, 0) > wear["budget"].get(k, 0):
            out.append(
                f"wear {k}: used {wear['used'][k]}, budget {wear['budget'].get(k, 0)}"
            )
    return out


#: A Record cell of Covered elsewhere that names a sealed record; any other text is evidence in words.
_RECORD_NAME = re.compile(r"[\w.-]+")


def release_problems(
    folder: Path, build: str, shas: list[str], covered: dict[str, str] | None = None
) -> list[str]:
    """Empty when ``folder`` holds the passing records of the camera runs that a release of ``build`` needs, each on
    one of ``shas``.

    ``covered`` is the plan's section Covered elsewhere ({test: record or evidence}). The release run's record must be
    there: one with a check that is not of a test in that section. So must each record that the section names, with a
    passed check of the test it covers. Evidence in words asks for no record.
    """
    covered = covered or {}
    check_ids = {t: t.removeprefix("test_").upper() for t in covered}
    good: list[Run] = []
    seen = []
    for path in sorted(folder.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("build") != build or not set(shas) & set(
            doc.get("build_sha256", [])
        ):
            continue
        why = problems(doc)
        if doc.get("env") != "camera":
            why.append(f"it ran on {doc.get('env')!r}, not the camera")
        if not doc.get("checks"):
            why.append("it holds no check")
        if why:
            seen.append(f"{path.name}: " + "; ".join(why))
        else:
            good.append(doc)

    def passed(doc: Run) -> set[str]:
        """The ids of the record's passed checks, without a parameter (``SOAK``, ``CRITERION``)."""
        return {
            c["id"].split("[", 1)[0] for c in doc["checks"] if verdict(c) == "passed"
        }

    out = []
    if not any(passed(doc) - set(check_ids.values()) for doc in good):
        out += seen or [
            f"no record in {folder.name}/ of a camera run of {build} ({', '.join(shas)}): "
            "run the e2e suite on the camera with --record NAME"
        ]
    for test, by in sorted(covered.items()):
        if _RECORD_NAME.fullmatch(by) and not any(
            doc["name"] == by and check_ids[test] in passed(doc) for doc in good
        ):
            out.append(
                f"no record {by} in {folder.name}/ with a passed {test}, which the plan's section Covered elsewhere names"
            )
    return out
