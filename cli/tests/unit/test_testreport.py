"""The rules of the test report for photographers (epm2mod.testreport)."""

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
ATTEMPT = {"day": "2026-12-26 05:00", "image": "b" * 64}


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
    write(testcases.LIMITS.as_posix(), f"Before.\n\n{testreport.LIMITS_TITLE}- One limit.\n\nAfter.\n")
    monkeypatch.setattr(testcases, "cases", lambda _: [INSTALL])
    monkeypatch.setattr(testcases, "camera_rows", lambda *_: [Row(INSTALL, CAMERA, "due", "it never ran")])
    monkeypatch.setattr(testcases, "uncovered", lambda *_: [])

    def page(camera: str = GOOD, emulator: str = GOOD) -> str:
        rows = [Row(FN, EMULATOR, emulator, ""), Row(FN, CAMERA, camera, "a.py changed"), Row(CLOCK, EMULATOR, GOOD, "")]
        monkeypatch.setattr(testcases, "rows", lambda *_: rows)
        return testreport.page(tmp_path, "b")

    return page


def test_what_counts_reads_passed_with_its_day(report: Any) -> None:
    text = report()
    assert "| Fn loads my Myset. | passed, 2026-12-25 | passed, 2026-12-26 |" in text
    assert "**All 3 tests that a release needs count.** The known bugs are below." in text and "What failed" not in text


@pytest.mark.parametrize("state, cell", testreport.MISSING.items())
def test_what_does_not_count_never_reads_passed(report: Any, state: str, cell: str) -> None:
    text = report(camera=state)
    assert f"| Fn loads my Myset. | passed, 2026-12-25 | {cell} |" in text
    assert "**1 of the 3 tests that a release needs do not count yet.**" in text
    head = "## What was not tested" if state == "due" else "## What failed"
    assert f"{head}\n\n- **Mysets**, on a camera: Fn loads my Myset." in text


def test_a_change_without_a_test_is_at_the_top(report: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(testcases, "uncovered", lambda *_: ["x: no camera case"])
    assert "**No test covers 1 of the changes.**" in report()


def test_a_known_bug_is_no_pass(report: Any) -> None:
    """Its case counts for a release because it fails as it must."""
    text = report()
    assert "| It starts without the clock. | known bug |  |" in text
    assert "- **Mysets**: It starts without the clock. (clock unset)" in text


def test_no_known_bug_leaves_no_heading(report: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(testreport, "_known", lambda _: {})
    text = report()
    assert "**All 3 tests that a release needs passed.**\n" in text and "nown bugs" not in text


def test_each_image_says_where_it_ran(report: Any) -> None:
    text = report()
    assert "The emulator tests ran the Disable IBIS file." in text
    assert f"| Standard | no | `{'a' * 64}` |" in text and f"| Disable IBIS | yes | `{'b' * 64}` |" in text


def test_what_needs_a_person_or_has_no_camera_case_is_named(report: Any) -> None:
    text = report().partition("## What was not tested")[2]
    assert "- **Mysets**, needs a person: I update the camera." in text
    assert "- **Debug Log** has no test of its own on a camera." in text and "**Mysets** has no test" not in text


def test_the_limits_come_from_the_document(report: Any) -> None:
    assert report().endswith("The tests also have these limits:\n\n- One limit.\n")


def test_no_code_in_the_page(report: Any) -> None:
    text = report(camera="due")
    assert "a.py" not in text and FN.id not in text


def test_the_limits_of_this_checkout() -> None:
    assert testreport._limits(Path(__file__).resolve().parents[3])[0].startswith("- ")
