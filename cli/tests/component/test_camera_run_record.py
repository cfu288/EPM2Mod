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


if __name__ == "__main__":
    unittest.main()
