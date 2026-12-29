"""The test report of a build, as one Markdown page (``epm2mod release report``).

It reads like pytest's own: tests that pass are counted, a test that failed is named with its reason, and the totals come
last. ``testcases.rows`` decides what counts, as for ``release status``. All of it is computed from the records or fixed text
of this file: no sentence that a person or a model wrote about a run is in it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import testcases
from .testcases import ASKED, CAMERA, EMULATOR, FEATURES, PERSON, Record, Row


def _files(root: Path, build: str, count: list[Row]) -> list[str]:
    """A line for each of the two firmware files, with how many of the tests that count passed on it."""
    path = root / "docs" / "release-tests" / f"{build}.json"
    doc: Record = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    standard = doc.get("emulator_standard", {})
    good = {
        on: [r.case.id for r in count if r.on == on and not r.missing]
        for on in (EMULATOR, CAMERA)
    }
    camera = [testcases.load(root, name)["attempts"] for name in good[CAMERA]]
    out = []
    for n, (name, image) in enumerate(
        zip(("Standard", "Disable IBIS"), testcases.images(root, build))
    ):
        here = set(good[EMULATOR])
        if not n:
            here &= set(
                standard.get("passed", ()) if standard.get("sha256") == image else ()
            )
        newest = [[a for a in runs if a["image"] == image][-1:] for runs in camera]
        ran = sum(testcases.passed(a) for one in newest for a in one)
        out.append(
            f"- {name}: {len(here)} passed in the emulator, {ran} on a camera (sha256 `{image}`)"
        )
    return out


def _known(root: Path) -> dict[str, list[str]]:
    """The known bugs: {case id: the settings with which each happens}."""
    features = json.loads((root / FEATURES).read_text(encoding="utf-8"))["features"]
    out: dict[str, list[str]] = {}
    for name, feature in features.items():
        for bug in feature.get("known", {}).values():
            when = ", ".join(f"{k} {v}" for k, v in bug["levels"].items())
            out.setdefault(f"{name}.{bug['check']}", []).append(when)
    return out


def _runs(root: Path, build: str, row: Row) -> tuple[Record, list[Record]]:
    """A camera test's record, and its runs on this build."""
    doc = testcases.load(root, row.case.id)
    return doc, [a for a in doc["attempts"] if a.get("build") == build]


def _found(attempt: Record) -> str:
    """What the program recorded of a failure: the error, or the measures that were not as expected."""
    wrong = [m["field"] for m in attempt["measures"] if m["measured"] != m["expected"]]
    text = " ".join((attempt["reason"] or f"wrong: {', '.join(wrong)}").split())
    return text if len(text) <= 120 else text[:117] + "..."


def _failed_first(root: Path, build: str, rows: list[Row]) -> list[str]:
    """The camera tests that failed on this build before they passed: how often, what the program recorded, and the commit
    of the fix or the day of the owner's decision. The written causes stay in the records: nothing checks them.
    """
    out = []
    for r in rows:
        if r.on != CAMERA:
            continue
        doc, runs = _runs(root, build, r)
        bad = [a for a in runs if not testcases.passed(a)]
        if not bad or not testcases.passed(runs[-1]):
            continue
        out.append(f"{_line(r)}: failed {len(bad)} of {len(runs)} runs")
        for a in bad:
            fix = doc["fixes"].get(a.get("sha256"), {})
            how = "no fix recorded"
            if fix.get("commit"):
                how = f"fixed in {fix['commit'][:9]}"
            elif fix.get("accepted"):
                how = f"not explained, accepted {fix['accepted']}"
            out.append(
                f"  - {a['day'][:10]}, {how}: `{_found(a).replace('`', chr(39))}`"
            )
    return out


def _noted(root: Path, build: str, rows: list[Row], name: str) -> list[list[Any]]:
    """What each camera test of this build read of ``name`` (temperature or memory), from its start to its end."""
    return [
        list(a["notes"][name].values())
        for r in rows
        if r.on == CAMERA
        for a in _runs(root, build, r)[1]
        if a.get("notes", {}).get(name)
    ]


def _memory(readings: list[Any]) -> int:
    """How many blocks of the camera's memory changed hands from a test's start to its end. Whether a set bit is a used or
    a free block is unknown, so the count has no sign."""
    return sum(
        abs(readings[-1][pool] - readings[0][pool])
        for pool in ("small_set", "middle_set", "large_set")
    )


def _title(feature: str) -> str:
    """A feature's name as a heading."""
    return feature[:1].upper() + feature[1:]


def _passed(rows: list[Row], on: str) -> str:
    """How many of a feature's tests in one place count; a dash where it has none."""
    here = [r for r in rows if r.on == on]
    if here and all(r.state == "due" for r in here):
        return "not current"
    return f"{sum(not r.missing for r in here)} of {len(here)}" if here else "–"


def _line(row: Row) -> str:
    """A test by its name, for a list."""
    place = "camera" if row.on == CAMERA else "emulator"
    return f"- `{row.case.feature}.{row.case.name}` ({place})"


def page(root: Path, build: str) -> str:
    """The report of a build."""
    description = json.loads(
        (root / "data" / "builds" / f"{build}.json").read_text(encoding="utf-8")
    )
    every = testcases.rows(root, build)
    count = [r for r in every if r.on in (EMULATOR, CAMERA)]
    asked = testcases.camera_rows(
        root, build, [c for c in testcases.cases(root) if c.when in ASKED]
    )
    failed = [r for r in count if r.missing and r.state != "due"]
    due = [r for r in count if r.state == "due"]
    out = [
        f"# Test report: EPM2Mod {description.get('label', '')} ({build})",
        "",
        *_files(root, build, count),
        "",
        "| Feature | Emulator | Camera | Hottest sensor reading | Memory blocks changed |",
        "|---|---|---|---|---|",
    ]
    heat = _noted(root, build, count, "temperature")
    for feature in dict.fromkeys(r.case.feature for r in count):
        rows = [r for r in count if r.case.feature == feature]
        # the raw reading falls as the sensor warms
        hottest = [
            t["sensor"] for x in _noted(root, build, rows, "temperature") for t in x
        ]
        memory = [_memory(x) for x in _noted(root, build, rows, "memory")]
        cells = [_passed(rows, on) for on in (EMULATOR, CAMERA)]
        cells.append(str(min(hottest)) if hottest else "–")
        cells.append(str(max(memory)) if memory else "–")
        out.append(f"| {_title(feature)} | {' | '.join(cells)} |")
    if heat:
        out += [
            "",
            f"A lower reading is hotter: the camera warns at {heat[0][0]['warn']} and switches off at {heat[0][0]['lock']}. "
            "The memory column has the largest change from the start of one test to its end.",
        ]
    by_id = {r.case.id: r for r in count}
    sections = {
        "Failed": [f"{_line(r)}: {r.why}" for r in failed],
        "Known bugs": [
            f"{_line(by_id[case_id])}: fails with {', or '.join(when)}"
            for case_id, when in _known(root).items()
        ],
        "Failed before they passed": _failed_first(root, build, count),
        "Changes without a test": [
            f"- {name}" for name in testcases.uncovered(root, build, every)
        ],
        "Run by hand only": [
            f"{_line(r)}: {'needs a person' if r.case.when == PERSON else 'needs a long run or a fast computer'}"
            for r in asked
            if r.missing
        ],
    }
    for heading, lines in sections.items():
        if lines:
            out += ["", f"## {heading}", "", *lines]
    totals = [f"{len(count) - len(failed) - len(due)} passed", f"{len(failed)} failed"]
    if due:
        totals.append(f"{len(due)} not run on the current code")
    return "\n".join([*out, "", f"**{', '.join(totals)}**", ""])
