"""The writer of the sealed camera run record (conftest.write_record), on a made-up repository."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import pytest
from conftest import write_record
from support import camera_check

from epm2mod import camruns

SHA = "ab" * 32


class Writer(unittest.TestCase):
    """``--record NAME`` writes docs/camera-runs/DAY-NAME.json, sealed, with the budget of each script it ran."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "data" / "builds").mkdir(parents=True)

    def build(self, **fields: object) -> None:
        (self.root / "data" / "builds" / "x.json").write_text(json.dumps({"label": "2026.11.10", **fields}))

    def test_a_tested_build_gets_both_its_sha256(self) -> None:
        self.build(sha256=SHA, no_stabilizer={"sha256": "cd" * 32})
        path = write_record("pin", "x", "", [camera_check(), camera_check("SETS")], self.root)
        self.assertEqual(path.parent, self.root / "docs" / "camera-runs")
        self.assertTrue(path.name.endswith("-pin.json"))
        doc = json.loads(path.read_text())
        self.assertEqual(camruns.problems(doc), [])
        self.assertEqual(doc["build_sha256"], sorted([SHA, "cd" * 32]))
        self.assertEqual(doc["wear"]["budget"], {"shutter": 1, "flashes": 0, "replugs": 0, "live_view_min": 11})
        self.assertEqual(camruns.release_problems(path.parent, "x", [SHA]), [])

    def test_a_candidate_needs_the_flashed_sha256(self) -> None:
        self.build()
        with self.assertRaises(pytest.UsageError):
            write_record("pin", "x", "", [camera_check()], self.root)
        doc = json.loads(write_record("pin", "x", SHA, [camera_check()], self.root).read_text())
        self.assertEqual(doc["build_sha256"], [SHA])

    def test_a_record_with_a_failed_check_is_not_written(self) -> None:
        self.build(sha256=SHA)
        with self.assertRaises(ValueError) as refused:
            write_record("pin", "x", "", [camera_check(), camera_check("RAW", measured=0, expected=1)], self.root)
        self.assertIn("failed: RAW", str(refused.exception))
        self.assertFalse((self.root / "docs" / "camera-runs").exists())

    def test_an_interrupted_session_writes_no_record(self) -> None:
        """Camera run 065: Ctrl-C during the soak (exit status 2) after 92 passed checks still wrote a record."""
        self.build(sha256=SHA)
        with self.assertRaises(ValueError) as refused:
            write_record("pin", "x", "", [camera_check()], self.root, exitstatus=2)
        self.assertIn("exit status 2 (interrupted)", str(refused.exception))
        self.assertFalse((self.root / "docs" / "camera-runs").exists())

    def plan(self, rows: str) -> None:
        folder = self.root / "docs" / "release-tests"
        folder.mkdir(parents=True)
        (folder / "x.md").write_text(f"# Plan\n\n## Covered elsewhere\n\n| Test | Record | Criteria |\n|---|---|---|\n{rows}")

    def test_a_left_out_test_needs_the_plan_to_cover_it(self) -> None:
        """A test that the default or --deselect left out refuses the record, unless the plan's section Covered
        elsewhere names it; the record then lists it with what covers it."""
        self.build(sha256=SHA)
        left = {"tests/e2e/test_webcam.py::test_soak": "deselected"}
        ran = {"tests/e2e/test_cable.py::test_photo": "passed", "tests/e2e/test_webcam.py::test_screen": "skipped"}
        with self.assertRaises(ValueError) as refused:
            write_record("pin", "x", "", [camera_check()], self.root, ran=ran, left_out=left)
        self.assertIn("test_soak was deselected", str(refused.exception))
        self.assertIn("test_screen was skipped", str(refused.exception))
        self.plan("| test_soak | x-soak | W2 RULE |\n| test_screen | [camera log](../camera-log/a.md) | LCD1 |\n")
        doc = json.loads(write_record("pin", "x", "", [camera_check()], self.root, ran=ran, left_out=left).read_text())
        self.assertEqual(doc["left_out"], {"tests/e2e/test_webcam.py::test_soak": "x-soak"})
        self.assertEqual(camruns.problems(doc), [])

    def test_the_soak_that_a_plain_run_leaves_out_is_covered_by_its_own_record(self) -> None:
        """What the e2e level leaves out by default goes into the main record with the record that covers it."""
        from types import SimpleNamespace

        from e2e.conftest import HERE_E2E, leave_out_slow

        def item(name: str, slow: bool) -> SimpleNamespace:
            """A collected e2e test."""
            path = HERE_E2E / "test_webcam.py"
            mark = lambda m: slow and m == "slow"  # noqa: E731
            return SimpleNamespace(nodeid=f"tests/e2e/test_webcam.py::{name}", path=path, get_closest_marker=mark)

        left: dict[str, str] = {}
        hook = SimpleNamespace(pytest_deselected=lambda items: left.update({i.nodeid: "deselected" for i in items}))
        config = SimpleNamespace(option=SimpleNamespace(markexpr=""), args=["tests/e2e"], hook=hook)
        items = [item("test_soak", True), item("test_tether", False)]
        leave_out_slow(config, items)  # type: ignore[arg-type]
        self.assertEqual([i.nodeid for i in items], ["tests/e2e/test_webcam.py::test_tether"])
        self.build(sha256=SHA)
        self.plan("| test_soak | x-soak | W2 RULE |\n")
        ran = {items[0].nodeid: "passed"}
        doc = json.loads(write_record("x", "x", "", [camera_check()], self.root, ran=ran, left_out=left).read_text())
        self.assertEqual(doc["left_out"], {"tests/e2e/test_webcam.py::test_soak": "x-soak"})

    def test_the_separate_record_needs_its_own_tests(self) -> None:
        """The pin-time soak's own record (its name in Covered elsewhere) needs the soak to have passed; the rest of
        the suite may be left out."""
        self.build(sha256=SHA)
        self.plan("| test_soak | x-soak | W2 RULE |\n")
        left = {"tests/e2e/test_cable.py::test_photo": "deselected"}
        with self.assertRaises(ValueError) as refused:
            write_record("x-soak", "x", "", [camera_check()], self.root, ran={}, left_out=left)
        self.assertIn("test_soak did not run", str(refused.exception))
        ran = {"tests/e2e/test_webcam.py::test_soak": "passed"}
        self.assertTrue(write_record("x-soak", "x", "", [camera_check()], self.root, ran=ran, left_out=left).is_file())


if __name__ == "__main__":
    unittest.main()
