"""The sealed record of a camera run (epm2mod.camruns): a tampered record fails, and verdicts come from the values."""

from __future__ import annotations

import unittest

from support import camera_check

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

if __name__ == "__main__":
    unittest.main()
