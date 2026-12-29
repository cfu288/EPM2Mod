"""The test report of a build for photographers, as one Markdown page (``epm2mod release report``).

It says only what the records say: ``testcases.rows`` decides what counts, as for ``release status``.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import testcases
from .errors import Epm2ModError
from .testcases import ASKED, CAMERA, EMULATOR, FEATURES, GOOD, PERSON, Record, Row

#: The line before the list of the suite's limits, in ``testcases.LIMITS``.
LIMITS_TITLE = "The suite has these limits:\n\n"
#: What a cell of the tables says of a case that does not count, by its state.
MISSING = {
    "due": "not tested",
    "failed": "failed",
    "flaky": "failed, and passed later for no known reason",
}


def _record(root: Path, build: str) -> Record:
    """What ran in the emulator for the build: {case id: its record}."""
    path = root / "docs" / "release-tests" / f"{build}.json"
    if not path.is_file():
        return {}
    doc: Record = json.loads(path.read_text(encoding="utf-8"))
    cases: Record = doc.get("emulator_cases", {}).get("cases", {})
    return cases


def _files(root: Path, build: str, count: list[Row]) -> list[str]:
    """The table of the two firmware files, with how many tests passed on each."""
    path = root / "docs" / "release-tests" / f"{build}.json"
    doc: Record = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    standard = doc.get("emulator_standard", {})
    good = sum(r.on == EMULATOR and not r.missing for r in count)
    camera = [testcases.load(root, r.case.id) for r in count if r.on == CAMERA]
    out = [
        "| Firmware file | Passed in the emulator | Passed on a camera | sha256 |",
        "|---|---|---|---|",
    ]
    for n, (name, image) in enumerate(
        zip(("Standard", "Disable IBIS"), testcases.images(root, build))
    ):
        here = (
            good
            if n
            else (
                len(standard.get("passed", ()))
                if standard.get("sha256") == image
                else 0
            )
        )
        newest = [
            [a for a in case["attempts"] if a["image"] == image][-1:] for case in camera
        ]
        ran = sum(testcases.passed(a) for one in newest for a in one)
        out.append(f"| {name} | {here or 'not run'} | {ran or 'not run'} | `{image}` |")
    return out


def _known(root: Path) -> dict[str, dict[str, dict[str, str]]]:
    """The known bugs: {case id: {start settings: the settings with which it happens}}."""
    features = json.loads((root / FEATURES).read_text(encoding="utf-8"))["features"]
    out: dict[str, dict[str, dict[str, str]]] = {}
    for name, feature in features.items():
        for start, bug in feature.get("known", {}).items():
            out.setdefault(f"{name}.{bug['check']}", {})[start] = bug["levels"]
    return out


def _accepted(root: Path, rows: list[Row]) -> list[str]:
    """The failures with no known cause that the owner accepted, for a list."""
    out = []
    for r in rows:
        if r.on != CAMERA:
            continue
        doc = testcases.load(root, r.case.id)
        for a in doc["attempts"]:
            fix = doc["fixes"].get(a.get("sha256"), {})
            if fix.get("accepted"):
                out.append(
                    f"- **{_title(r.case.feature)}**, {a['day'][:10]}: {r.case.sentence} {fix['cause']}"
                )
    return out


def _failed_first(root: Path, build: str, rows: list[Row]) -> list[str]:
    """The camera tests that failed on this build before they passed, for a list: how often, and the cause if it is known."""
    out = []
    for r in rows:
        if r.on != CAMERA:
            continue
        doc = testcases.load(root, r.case.id)
        runs = [a for a in doc["attempts"] if a.get("build") == build]
        bad = [a for a in runs if not testcases.passed(a)]
        if not bad or not testcases.passed(runs[-1]):
            continue
        causes = [doc["fixes"].get(a.get("sha256"), {}).get("cause") for a in bad]
        why = (
            " ".join(dict.fromkeys(c for c in causes if c)) or "The cause is not known."
        )
        out.append(
            f"- **{_title(r.case.feature)}**: {r.case.sentence} It failed in {len(bad)} of {len(runs)} runs. {why}"
        )
    return out


def _title(feature: str) -> str:
    """A feature's name as a heading."""
    return feature[:1].upper() + feature[1:]


def _limits(root: Path) -> list[str]:
    """The list of the suite's limits, as ``testcases.LIMITS`` has it.

    Raises:
        Epm2ModError: the document has no such list.
    """
    _, found, rest = (
        (root / testcases.LIMITS).read_text(encoding="utf-8").partition(LIMITS_TITLE)
    )
    if not found:
        raise Epm2ModError(
            f"{testcases.LIMITS} has no list after '{LIMITS_TITLE.strip()}'"
        )
    return rest.partition("\n\n")[0].splitlines()


def _result(row: Row, root: Path, ran: Record, bugs: Record) -> str:
    """What a case's cell says. Only a case that counts for a release reads "passed"."""
    if row.on == CAMERA:
        attempts = testcases.load(root, row.case.id)["attempts"]
        day = attempts[-1]["day"][:10] if attempts else ""
    else:
        day = ran.get(row.case.id, {}).get("day", "")
    if row.state != GOOD:
        return MISSING[row.state]
    starts = set(ran.get(row.case.id, {}).get("starts", ()))
    # a case that ran only with the settings of a known bug passes by failing
    if row.on == EMULATOR and starts and starts <= bugs.get(row.case.id, {}).keys():
        return "known bug"
    return f"passed, {day or 'date not recorded'}"


def _passed(rows: list[Row], on: str) -> str:
    """How many of a feature's tests in one place count, for the overview."""
    here = [r for r in rows if r.on == on]
    if not here:
        return "tested on a camera" if on == EMULATOR else "tested in the emulator"
    return f"{sum(not r.missing for r in here)} of {len(here)}"


def _line(row: Row) -> str:
    """A test that does not count, for a list."""
    place = "on a camera" if row.on == CAMERA else "in the emulator"
    return f"- **{_title(row.case.feature)}**, {place}: {row.case.sentence}"


def page(root: Path, build: str) -> str:
    """The report of a build."""
    description = json.loads(
        (root / "data" / "builds" / f"{build}.json").read_text(encoding="utf-8")
    )
    rows = testcases.rows(root, build)
    asked = testcases.camera_rows(
        root, build, [c for c in testcases.cases(root) if c.when in ASKED]
    )
    ran, bugs = _record(root, build), _known(root)
    count = [r for r in rows if r.on in (EMULATOR, CAMERA)]
    missing = [r for r in count if r.missing]
    failed = [r for r in missing if r.state != "due"]
    bare = testcases.uncovered(root, build, rows)
    out = [
        f"# Test report: {build}",
        "",
        f"This report says how EPM2Mod {description.get('label', '')} was tested. The emulator runs the camera's firmware on "
        "a computer, without the camera's parts. The camera tests ran on a real E-PM2.",
        "",
        (
            f"**{len(missing)} of the {len(count)} tests that a release needs do not count yet.**"
            if missing
            else f"**All {len(count)} tests that a release needs {'count.** The known bugs are below.' if bugs else 'passed.**'}"
        ),
        *([f"**No test covers {len(bare)} of the changes.**"] if bare else []),
        "",
        *_files(root, build, count),
        "",
        "The Disable IBIS test applies only to the Disable IBIS file. A release shows its own date on the Firmware screen, so "
        "its files have another sha256.",
        "",
        "## Features",
        "",
        "The emulator repeats a test with many starting settings. The camera runs every test that a real camera can run, "
        "with its real parts, such as the lens and the card.",
        "",
        "| Feature | Passed in the emulator | Passed on a camera |",
        "|---|---|---|",
    ]
    for feature in dict.fromkeys(r.case.feature for r in count):
        rows_of = [r for r in count if r.case.feature == feature]
        passed = [_passed(rows_of, on) for on in (EMULATOR, CAMERA)]
        out.append(f"| {_title(feature)} | {' | '.join(passed)} |")
    out += ["", "## What was tested"]
    for feature in dict.fromkeys(r.case.feature for r in count):
        out += ["", f"### {_title(feature)}", ""]
        out += ["| Test | Emulator | Camera |", "|---|---|---|"]
        cells: dict[str, dict[str, str]] = {}
        for r in count:
            if r.case.feature == feature:
                cells.setdefault(r.case.sentence, {})[r.on] = _result(
                    r, root, ran, bugs
                )
        out += [
            f"| {sentence} | {cell.get(EMULATOR, '–')} | {cell.get(CAMERA, '–')} |"
            for sentence, cell in cells.items()
        ]
    if bugs:
        out += ["", "## Known bugs", ""]
        out += ["These tests fail, each with the settings named:", ""]
    by_id = {r.case.id: r.case for r in count}
    for case_id, starts in bugs.items():
        when = ", or ".join(
            ", ".join(f"{name} {value}" for name, value in levels.items())
            for levels in starts.values()
        )
        case = by_id[case_id]
        out.append(f"- **{_title(case.feature)}**: {case.sentence} ({when})")
    if failed:
        out += ["", "## What failed", "", *map(_line, failed)]
    if again := _failed_first(root, build, count):
        out += ["", "## Tests that failed before they passed", "", *again]
    if accepted := _accepted(root, count):
        out += ["", "## Failures with no known cause", ""]
        out += ["These tests failed once and passed in every run after that:", ""]
        out += accepted
    out += ["", "## What was not tested", ""]
    out += [_line(r) for r in missing if r not in failed]
    for r in asked:
        if r.missing:
            why = "needs a person" if r.case.when == PERSON else "a long run"
            out.append(f"- **{_title(r.case.feature)}**, {why}: {r.case.sentence}")
    tested = {r.case.feature for r in (*rows, *asked) if r.on == CAMERA}
    for feature in json.loads((root / FEATURES).read_text("utf-8"))["features"]:
        if feature not in tested:
            out.append(f"- **{_title(feature)}** has no test of its own on a camera.")
    out += ["", "The tests also have these limits:", "", *_limits(root), ""]
    return "\n".join(out)
