"""The sealed record of a camera run (epm2mod.camruns): a tampered record fails, and verdicts come from the values."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from support import camera_check, write_camera_run

from epm2mod import camruns
from epm2mod.runchecks import seal

SHA = "ab" * 32
BUDGET = {"shutter": 1, "flashes": 0, "replugs": 0, "live_view_min": 8}


def record(*checks: dict[str, object]) -> dict[str, object]:
    """A sealed record of ``checks`` (default: one passing check)."""
    return camruns.make("pin", "2026-11-10", "x", "2026.11.10", [SHA], list(checks) or [camera_check()], BUDGET)


class Record(unittest.TestCase):
    """What a record holds, and what ``problems`` finds in it."""

    def test_a_fresh_record_holds(self) -> None:
        doc = record()
        self.assertEqual(camruns.problems(doc), [])
        self.assertEqual(doc["env"], "camera")
        self.assertEqual(doc["wear"]["used"], {"shutter": 0, "flashes": 0, "replugs": 0, "live_view_min": 2.0})
        self.assertEqual(doc["checks"][0]["samples"], [{"t": 1.0, "temperature": {"state": "SAFE"}}])  # no card_files

    def test_an_edited_record_fails_its_seal(self) -> None:
        doc = record()
        doc["checks"][0]["measures"][0]["measured"] = 1  # type: ignore[index]
        self.assertEqual(camruns.problems(doc), ["the seal does not match: the record was edited after the run"])

    def test_a_resealed_verdict_that_its_measures_do_not_give_fails(self) -> None:
        doc = record()
        doc["checks"][0]["measures"][0]["measured"] = 1  # type: ignore[index]
        self.assertEqual(
            camruns.problems(seal(doc)), ["SHUT: the verdict is passed, its values give failed", "failed: SHUT"]
        )

    def test_a_failed_check_fails_and_a_declared_expected_failure_does_not(self) -> None:
        """028: release-3's record failed RAW, END and SETS, and problems printed []. A declared expected failure
        (xfail, W13's accepted known issue) is stored as skipped and passes."""
        known = dict(camera_check("PHOTO_PAUSE", measured=5.2), outcome="skipped", reason="xfail: known issue")
        self.assertEqual(camruns.problems(record(camera_check(), camera_check("RAW", measured=0, expected=1))),
                         ["failed: RAW"])
        self.assertEqual(camruns.problems(record(camera_check(), known)), [])

    def test_resealed_wear_that_the_snapshots_do_not_give_fails(self) -> None:
        doc = record()
        doc["wear"]["used"]["shutter"] = 0.5  # type: ignore[index]
        self.assertIn("the wear does not match the first and the last snapshot", camruns.problems(seal(doc)))

    def test_wear_over_budget_fails(self) -> None:
        check = camera_check()
        check["side_effects"]["after"]["shutter"] = 12  # type: ignore[index]
        self.assertEqual(camruns.problems(record(check)), ["wear shutter: used 2, budget 1"])

    def test_verdicts(self) -> None:
        self.assertEqual(camruns.verdict({"outcome": "skipped", "measures": []}), "skipped")
        self.assertEqual(camruns.verdict({"outcome": "failed", "measures": [], "reason": "boom"}), "failed")
        self.assertEqual(camruns.verdict(camera_check(measured=1)), "failed")
        self.assertEqual(camruns.verdict(camera_check()), "passed")


class ReleaseProblems(unittest.TestCase):
    """A release or a pin finds a passing camera record of its build, or says what is missing."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name) / "camera-runs"

    def test_a_passing_record_of_the_build(self) -> None:
        write_camera_run(self.folder, "x", SHA)
        self.assertEqual(camruns.release_problems(self.folder, "x", [SHA, "cd" * 32]), [])

    def test_no_record_another_build_or_another_sha256(self) -> None:
        write_camera_run(self.folder, "y", SHA)
        write_camera_run(self.folder, "x", "cd" * 32, name="other")
        (why,) = camruns.release_problems(self.folder, "x", [SHA])
        self.assertIn("no record in camera-runs/ of a camera run of x", why)

    def test_a_failed_check_a_tampered_record_and_the_emulator_do_not_count(self) -> None:
        path = write_camera_run(self.folder, "x", SHA)
        failed = camruns.make("f", "2026-11-10", "x", "", [SHA], [camera_check(measured=1)], BUDGET)
        (self.folder / "f.json").write_text(json.dumps(failed))
        emulator = camera_check()
        emulator["side_effects"]["env"] = "emulator"  # type: ignore[index]
        (self.folder / "e.json").write_text(json.dumps(camruns.make("e", "", "x", "", [SHA], [emulator], BUDGET)))
        doc = json.loads(path.read_text())
        doc["day"] = "2026-11-11"
        path.write_text(json.dumps(doc))
        why = camruns.release_problems(self.folder, "x", [SHA])
        self.assertEqual(len(why), 3)  # in the order of the file names
        self.assertIn("2026-11-10-pin-x.json: the seal does not match", why[0])
        self.assertIn("e.json: it ran on 'emulator', not the camera", why[1])
        self.assertIn("f.json: failed: SHUT", why[2])

    def test_the_update_record_alone_does_not_cover_the_plan(self) -> None:
        """webcam-17, 2026-12-25: the sealed update record alone let ``build pin`` pass before the regression run."""
        covered = {"test_soak": "carried over from w, run 064", "test_usb_update": "x-update"}
        update = camruns.make("x-update", "2026-12-25", "x", "", [SHA], [camera_check("USB_UPDATE")], BUDGET)
        self.folder.mkdir()
        (self.folder / "u.json").write_text(json.dumps(update))
        (why,) = camruns.release_problems(self.folder, "x", [SHA], covered)
        self.assertIn("no record in camera-runs/ of a camera run of x", why)
        write_camera_run(self.folder, "x", SHA)  # the regression run's
        self.assertEqual(camruns.release_problems(self.folder, "x", [SHA], covered), [])
        (self.folder / "u.json").unlink()
        (why,) = camruns.release_problems(self.folder, "x", [SHA], covered)
        self.assertIn("no record x-update in camera-runs/ with a passed test_usb_update", why)
        # the name alone is not the run
        write_camera_run(self.folder, "x", SHA, name="x-update")
        self.assertEqual(len(camruns.release_problems(self.folder, "x", [SHA], covered)), 1)


if __name__ == "__main__":
    unittest.main()
