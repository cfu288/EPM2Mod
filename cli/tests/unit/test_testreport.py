"""The rules of the test report (epm2mod.testreport)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from epm2mod import testcases, testreport
from epm2mod.testcases import CAMERA, EMULATOR, GOOD, Case, Row

FN = Case("mysets", "fn", "Fn loads my Myset.", (EMULATOR, CAMERA), "release", 30, "", (), (), Path("x.py"))
CLOCK = replace(FN, name="clock", sentence="It starts without the clock.", on=(EMULATOR,))
INSTALL = replace(FN, name="install", sentence="I update the camera.", on=(CAMERA,), when=testcases.PERSON)
BUG = {"check": "clock", "levels": {"clock": "unset"}, "why": "code"}
ATTEMPT = {"day": "2026-12-26 05:00", "image": "b" * 64, "reason": "", "measures": [{"measured": 1, "expected": 1}]}


@pytest.fixture
def report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The report of a small checkout, with these rows in place of what ``release status`` finds."""

    def write(path: str, doc: object) -> None:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(doc if isinstance(doc, str) else json.dumps(doc))

    ran = {FN.id: {"starts": ["stock"], "day": "2026-12-25"}, CLOCK.id: {"starts": ["lost"], "day": "2026-12-25"}}
    write("data/builds/b.json", {"label": "2027.03.06", "sha256": "a" * 64, "no_stabilizer": {"sha256": "b" * 64}})
    write("docs/release-tests/b.json", {"emulator_cases": {"cases": ran}})
    write("docs/camera-runs/cases/mysets.fn.json", {"case": FN.id, "attempts": [ATTEMPT], "fixes": {}})
    write(testcases.FEATURES.as_posix(), {"features": {"mysets": {"known": {"lost": BUG}}, "Debug Log": {}}})
    monkeypatch.setattr(testcases, "cases", lambda _: [INSTALL])
    monkeypatch.setattr(testcases, "camera_rows", lambda *_: [Row(INSTALL, CAMERA, "due", "it never ran")])
    monkeypatch.setattr(testcases, "uncovered", lambda *_: [])

    def page(camera: str = GOOD, emulator: str = GOOD) -> str:
        rows = [Row(FN, EMULATOR, emulator, ""), Row(FN, CAMERA, camera, "a.py changed"), Row(CLOCK, EMULATOR, GOOD, "")]
        monkeypatch.setattr(testcases, "rows", lambda *_: rows)
        return testreport.page(tmp_path, "b")

    return page


def test_what_passed_is_only_counted(report: Any) -> None:
    text = report()
    assert "| Mysets | 2 of 2 | 1 of 1 | – | – |" in text and text.endswith("\n**3 passed, 0 failed**\n")
    assert FN.sentence not in text


@pytest.mark.parametrize("state", ["failed", "flaky"])
def test_what_failed_is_named_with_its_reason(report: Any, state: str) -> None:
    text = report(camera=state)
    assert "## Failed\n\n- `mysets.fn` (camera): a.py changed" in text
    assert "| Mysets | 2 of 2 | 0 of 1 | – | – |" in text and "**2 passed, 1 failed**" in text


def test_what_did_not_run_never_counts_as_passed(report: Any) -> None:
    text = report(camera="due")
    assert "| Mysets | 2 of 2 | not current | – | – |" in text
    assert "**2 passed, 0 failed, 1 not run on the current code**" in text and "## Failed" not in text


def test_a_change_without_a_test_is_named(report: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(testcases, "uncovered", lambda *_: ["x: no camera case"])
    assert "## Changes without a test\n\n- x: no camera case" in report()


@pytest.mark.parametrize(
    "fix, how",
    [
        ({"commit": "0123456789abc"}, "fixed in 012345678"),
        ({"accepted": "2026-12-28"}, "not explained, accepted 2026-12-28"),
        ({}, "no fix recorded"),
    ],
)
def test_a_test_that_failed_first_has_what_was_recorded(report: Any, tmp_path: Path, fix: Any, how: str) -> None:
    """How often it failed on this build, the program's own words, and no written cause."""
    good = ATTEMPT | {"build": "b"}
    bad = good | {"reason": "no row", "sha256": "f" * 64}
    old = bad | {"build": "a"}
    fixes = {"f" * 64: {"cause": "It pressed too early", **fix}}
    path = tmp_path / "docs/camera-runs/cases/mysets.fn.json"
    path.write_text(json.dumps({"case": FN.id, "attempts": [old, bad, good], "fixes": fixes}))
    text = report()
    assert f"- `mysets.fn` (camera): failed 1 of 2 runs\n  - 2026-12-26, {how}: `no row`\n" in text
    assert "too early" not in text
    path.write_text(json.dumps({"case": FN.id, "attempts": [old, good], "fixes": fixes}))
    assert "Failed before" not in report()


def test_the_temperatures_and_memory_of_this_build(report: Any, tmp_path: Path) -> None:
    """The lowest reading is the hottest, and another build's readings do not count."""

    def ran(build: str, *sensor: int) -> dict[str, Any]:
        noted = [{"sensor": s, "warn": 197, "lock": 176} for s in sensor]
        blocks = [{"small_set": s, "middle_set": 5, "large_set": 2} for s in sensor]
        both = {"temperature": noted, "memory": blocks}
        return ATTEMPT | {"build": build, "notes": {k: dict(zip(("start", "end"), v)) for k, v in both.items()}}

    path = tmp_path / "docs/camera-runs/cases/mysets.fn.json"
    path.write_text(json.dumps({"case": FN.id, "attempts": [ran("a", 200), ran("b", 330, 301)], "fixes": {}}))
    text = report()
    assert "| Mysets | 2 of 2 | 1 of 1 | 301 | 29 |" in text and "warns at 197 and switches off at 176" in text


def test_a_known_bug_has_its_settings(report: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    assert "- `mysets.clock` (emulator): fails with clock unset" in report()
    monkeypatch.setattr(testreport, "_known", lambda _: {})
    assert "Known bugs" not in report()


def test_each_file_has_its_own_counts(report: Any, tmp_path: Path) -> None:
    text = report()
    assert f"- Standard: 0 passed in the emulator, 0 on a camera (sha256 `{'a' * 64}`)" in text
    assert f"- Disable IBIS: 2 passed in the emulator, 1 on a camera (sha256 `{'b' * 64}`)" in text
    starts: dict[str, dict[str, bool | None]] = {
        FN.id: {"stock": True},
        CLOCK.id: {"stock": True, "lost": False},
        INSTALL.id: {"stock": None},
    }
    testcases.record_standard(tmp_path, "b", starts, "a" * 64)
    assert "- Standard: 1 passed in the emulator" in report()
    testcases.record_standard(tmp_path, "b", starts, "c" * 64)
    assert "- Standard: 0 passed in the emulator" in report()


def test_what_needs_a_person_is_named(report: Any) -> None:
    assert "## Run by hand only\n\n- `mysets.install` (camera): needs a person" in report()
