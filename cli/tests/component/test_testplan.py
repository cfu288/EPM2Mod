"""The release test plan: a plan covers every change, and a result allows a release only when all of it passed."""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from epm2mod import testplan
from epm2mod.errors import BuildError
from epm2mod.paths import RepoPaths

ROOT = Path(__file__).resolve().parents[3]
TAG = "v2026.11.30"
SPECS = ["iso-low", "snap-focus"]
SHA = "a" * 64
PLAN = (
    "# Release test plan for b\n\nBuild: `b`.\nSince: `v2026.11.30`.\n\n"
    + testplan.COLUMNS
    + "| `iso-low` | ISO LOW for stills | ISO | iso_frame Sv 0x0500, EXIF ISO 100 | yes | |\n"
    + "| `snap-focus` | Preset MF on Fn | | | | [camera log](x.md) |\n"
    + "\n## Invariance\n\n| Criterion | What | Success |\n|---|---|---|\n"
    + "".join(f"| {cid} | x | y |\n" for cid in testplan.INVARIANTS)
)
READ = "step x\n    PASS      expect get 2 == 1 [ISO]\n\nthe run ended with status 0\nPASS      ISO\n" + "".join(
    f"PASS      {cid}\n" for cid in testplan.INVARIANTS
)


class CoverageTests(unittest.TestCase):
    def test_a_filled_plan_covers_its_changes(self) -> None:
        self.assertEqual(testplan.coverage_problems(PLAN, TAG, SPECS), [])

    def test_a_skeleton_names_every_change_and_is_refused_until_filled(self) -> None:
        text = testplan.skeleton("b", TAG, SPECS)
        self.assertEqual(sorted(testplan.rows(text)), SPECS)
        found = testplan.coverage_problems(text, TAG, SPECS)
        self.assertIn("the row iso-low names no criterion and no other evidence", found)
        self.assertIn("the row iso-low does not say what it does for the photographer", found)

    def test_a_change_without_a_row_is_refused(self) -> None:
        found = testplan.coverage_problems(PLAN, TAG, SPECS + ["artbkt-names"])
        self.assertEqual(found, ["the change artbkt-names has no row"])

    def test_a_change_with_two_rows_is_refused(self) -> None:
        """webcam-15's plan had two rows for usb-card-write-2: only the last one's criteria were required."""
        row = "| `iso-low` | ISO LOW for stills | ISO |"
        text = PLAN.replace(row, row.replace("ISO |", "FIRST |") + " x | yes | |\n" + row)
        for check in (
            lambda: testplan.coverage_problems(text, TAG, SPECS),
            lambda: testplan.result_problems(testplan.with_result(text, SHA, [READ]), {SHA}),
        ):
            with self.assertRaisesRegex(BuildError, "iso-low has two rows"):
                check()

    def test_a_criterion_without_a_deterministic_answer_is_refused(self) -> None:
        for answer in ("", "maybe", "no"):
            text = PLAN.replace("EXIF ISO 100 | yes |", f"EXIF ISO 100 | {answer} |")
            found = testplan.coverage_problems(text, TAG, SPECS)
            self.assertEqual(found, ["the row iso-low: Deterministic must be 'yes' or 'no (why)'"], answer)
        text = PLAN.replace("EXIF ISO 100 | yes |", "EXIF ISO 100 | no (the count depends on the scene) |")
        self.assertEqual(testplan.coverage_problems(text, TAG, SPECS), [])

    def test_a_criterion_without_a_success_cell_is_refused(self) -> None:
        text = PLAN.replace("iso_frame Sv 0x0500, EXIF ISO 100", "")
        self.assertEqual(testplan.coverage_problems(text, TAG, SPECS), ["the row iso-low has no success criterion"])

    def test_a_plan_for_another_release_is_refused(self) -> None:
        found = testplan.coverage_problems(PLAN, "v2026.12.20", SPECS)
        self.assertTrue(found[0].startswith("the plan is not for the changes since v2026.12.20"))

    def test_a_plan_without_an_invariance_row_is_refused(self) -> None:
        text = PLAN.replace("| SHUT | x | y |\n", "")
        self.assertEqual(testplan.coverage_problems(text, TAG, SPECS), ["the section Invariance has no row SHUT"])

    def test_a_run_that_did_not_pass_an_invariance_criterion_is_refused(self) -> None:
        text = testplan.with_result(PLAN, SHA, [READ.replace("PASS      SETS", "FAIL      SETS")])
        found = testplan.result_problems(text, {SHA})
        self.assertIn("the criterion SETS: FAIL", found)
        self.assertIn("the invariance criterion SETS has no PASS", found)

    def test_a_row_that_is_not_a_change_is_refused(self) -> None:
        found = testplan.coverage_problems(PLAN, TAG, ["iso-low"])
        self.assertEqual(found, ["the row snap-focus is not a change since v2026.11.30"])

    def test_a_missing_plan_is_refused(self) -> None:
        paths = RepoPaths(ROOT)
        found = testplan.problems(paths, paths.pinned_build(), None, None)
        self.assertEqual(len(found), 1)
        self.assertIn("no test plan docs/release-tests/", found[0])


class ChangesTests(unittest.TestCase):
    def test_the_build_of_the_last_release_is_found_and_another_build_is_not(self) -> None:
        with mock.patch.object(testplan, "last_release", return_value="v1"), mock.patch.object(
            testplan, "_pinned_at", return_value=("shipped", {})
        ):
            self.assertEqual(testplan.released_in(mock.sentinel.paths, "shipped"), "v1")
            self.assertIsNone(testplan.released_in(mock.sentinel.paths, "next"))
        with mock.patch.object(testplan, "last_release", return_value=None):
            self.assertIsNone(testplan.released_in(mock.sentinel.paths, "shipped"))

    def test_a_new_spec_and_a_spec_with_new_bytes_are_changes_and_new_words_are_not(self) -> None:
        old_spec = {"description": "old words", "ops": [{"at": 1, "_note": "x"}]}
        blobs = {
            "v1:data/pinned-build.json": {"build": "data/builds/b.json"},
            "v1:data/builds/b.json": {"specs": ["data/specs/same.json", "data/specs/bytes.json"]},
            "v1:data/specs/same.json": old_spec,
            "HEAD:data/specs/same.json": {"description": "new words", "ops": [{"at": 1, "_note": "y"}]},
            "v1:data/specs/bytes.json": old_spec,
            "HEAD:data/specs/bytes.json": {"description": "old words", "ops": [{"at": 2}]},
        }

        def git(paths: RepoPaths, *args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(args, 0, json.dumps(blobs[args[1]]), "")

        paths = RepoPaths(ROOT)
        build = mock.Mock(specs=("data/specs/same.json", "data/specs/bytes.json", "data/specs/new.json"))
        with mock.patch.object(testplan, "_git", git):
            self.assertEqual(testplan.changes(paths, build, "v1"), ["bytes", "new"])
        self.assertEqual(testplan.changes(paths, build, None), ["same", "bytes", "new"])


class MenuComparisonTests(unittest.TestCase):
    SCREENS = [{"prefix": "custrows01.04", "why": "Custom Menu B: the row Mysets for iAUTO"}]

    def check(self, passed: dict[str, str], screens: list[dict[str, str]] | None = None) -> list[str]:
        text = json.dumps({"menu_differs": {"screens": screens or self.SCREENS}, "passed": passed})
        build = mock.Mock(sha256="cd" * 32)
        build.name = "b"
        with mock.patch.object(testplan, "last_release", return_value="v1"), mock.patch.object(
            testplan, "_pinned_at", return_value=("old", {"sha256": "ab" * 32})
        ):
            return testplan.menu_problems(RepoPaths(ROOT), build, text)

    def passed(self) -> dict[str, str]:
        return {"since": "v1", "base": "old", "base_sha256": "ab" * 32, "sha256": "cd" * 32,
                "screens_sha256": testplan.screens_sha256(self.SCREENS)}  # fmt: skip

    def test_a_recorded_pass_for_this_build_and_these_screens_allows_the_release(self) -> None:
        self.assertEqual(self.check(self.passed()), [])

    def test_a_pass_for_another_build_or_other_screens_is_refused(self) -> None:
        self.assertIn("(sha256 differ)", self.check({**self.passed(), "sha256": "ef" * 32})[0])
        self.assertIn("(screens_sha256 differ)", self.check(self.passed(), self.SCREENS + self.SCREENS)[0])
        self.assertIn("(since, base differ)", self.check({**self.passed(), "since": "v0", "base": "x"})[0])

    def test_no_pass_and_no_file_are_refused(self) -> None:
        self.assertEqual(len(self.check({})), 1)
        build = mock.Mock()
        build.name = "b"
        self.assertIn("tools/menu-check.sh release b", testplan.menu_problems(RepoPaths(ROOT), build, None)[0])

    def test_the_screens_hash_is_the_one_jq_writes(self) -> None:
        # jq -cS '.menu_differs.screens' FILE | sha256sum, for this file's SCREENS
        self.assertEqual(
            testplan.screens_sha256([{"why": "Custom Menu B: é", "prefix": "custrows01"}]),
            "66ef1965f49e5b806f4dc41fe800e07e907362fc54b41e298e457580f0603963",
        )


class ResultTests(unittest.TestCase):
    def test_a_passed_run_on_the_released_firmware_allows_the_release(self) -> None:
        text = testplan.with_result(PLAN, SHA, [READ])
        self.assertEqual(testplan.result_problems(text, {SHA}), [])
        self.assertEqual(testplan.coverage_problems(text, TAG, SPECS), [])

    def test_the_webcam_checks_are_read_as_criteria(self) -> None:
        # When a webcam run is recorded, read its verdict_lines output as criteria.
        read = READ.replace("PASS      ISO\n", "")
        for passed, verdict in ((True, []), (False, ["the criterion ISO: FAIL"])):
            webcam = "\n".join(testplan.verdict_lines([("ISO", passed, "1920 x 1080: 29.99 fps")]))
            found = testplan.result_problems(testplan.with_result(PLAN, SHA, [read, webcam]), {SHA})
            self.assertEqual([p for p in found if "criterion ISO:" in p], verdict)
            self.assertEqual(passed, not found)

    def test_recording_again_replaces_the_result(self) -> None:
        once = testplan.with_result(PLAN, SHA, [READ])
        self.assertEqual(testplan.with_result(once, SHA, [READ]), once)

    def test_no_result_is_refused(self) -> None:
        self.assertEqual(len(testplan.result_problems(PLAN, {SHA})), 1)

    def test_a_result_for_other_firmware_is_refused(self) -> None:
        text = testplan.with_result(PLAN, SHA, [READ])
        self.assertEqual(testplan.result_problems(text, {"b" * 64}), [f"the result is for other firmware ({SHA})"])

    def test_a_failed_criterion_is_refused(self) -> None:
        text = testplan.with_result(PLAN, SHA, [READ.replace("PASS      ISO", "FAIL      ISO")])
        found = testplan.result_problems(text, {SHA})
        self.assertIn("the criterion ISO: FAIL", found)
        self.assertIn("the row iso-low: the criterion ISO has no PASS", found)

    def test_a_run_that_did_not_end_with_status_0_is_refused(self) -> None:
        text = testplan.with_result(PLAN, SHA, [READ.replace("status 0", "status 3")])
        self.assertEqual(testplan.result_problems(text, {SHA}), ["a run did not end with status 0 (statuses: [3])"])

    def test_a_run_cut_short_is_refused_beside_a_run_with_status_0(self) -> None:
        cut = "the run has no end record: it was cut short after operation 4 (x)\n"
        text = testplan.with_result(PLAN, SHA, [READ, cut])
        self.assertEqual(testplan.result_problems(text, {SHA}), [f"a run was cut short: {cut.strip()}"])

    def test_a_criterion_of_the_plan_missing_from_the_run_is_refused(self) -> None:
        text = testplan.with_result(PLAN, SHA, [READ.replace("PASS      ISO\n", "")])
        self.assertEqual(
            testplan.result_problems(text, {SHA}), ["the row iso-low: the criterion ISO has no PASS"]
        )

    def test_a_file_that_is_not_read_output_is_refused(self) -> None:
        with self.assertRaises(BuildError):
            testplan.with_result(PLAN, SHA, ["nothing here"])


CARRY = "\n## Carry-over\n\n| Run | From build | Criteria |\n|---|---|---|\n| 2 | a | ISO |\n"
OLD = "the run ended with status 0\nPASS      ISO\nFAIL      LOG\nPASS      SHUT\n"


class CarryOverTests(unittest.TestCase):
    def test_a_carried_run_counts_only_for_its_listed_criteria(self) -> None:
        new = READ.replace("PASS      ISO\n", "")
        text = testplan.with_result(PLAN + CARRY, SHA, [new], [(2, OLD)], {"a": "b" * 64})
        self.assertNotIn("FAIL      LOG", text)
        self.assertIn("# run 2, carried over from a", text)
        self.assertIn("Carried over from a, firmware sha256: `" + "b" * 64 + "`", text)
        self.assertEqual(testplan.result_problems(text, {SHA}), [])

    def test_the_invariance_criteria_come_from_the_new_runs_only(self) -> None:
        text = testplan.with_result(PLAN + CARRY, SHA, [READ.replace("PASS      LOG\n", "")], [(2, OLD)], {"a": "b" * 64})
        self.assertIn("the invariance criterion LOG has no PASS", testplan.result_problems(text, {SHA}))
        with self.assertRaises(BuildError):
            testplan.carry_over(CARRY.replace("| ISO |", "| ISO LOG |"))

    def test_a_carried_run_needs_its_row_and_the_tested_firmware(self) -> None:
        with self.assertRaises(BuildError):
            testplan.with_result(PLAN + CARRY, SHA, [READ], [(3, OLD)], {"a": "b" * 64})
        with self.assertRaises(BuildError):
            testplan.with_result(PLAN + CARRY, SHA, [READ], [(2, OLD)])


KNOWN = "\n## Known issues\n\n| Criterion | Accepted | Measured |\n|---|---|---|\n| ISO | owner, 2026-12-15 | 5.1 s |\n"


class KnownIssueTests(unittest.TestCase):
    def test_a_known_issue_fails_without_refusing_the_release(self) -> None:
        self.assertEqual(testplan.known_issues(PLAN + KNOWN), {"ISO": ("owner, 2026-12-15", "5.1 s")})
        self.assertEqual(testplan.coverage_problems(PLAN + KNOWN, TAG, SPECS), [])
        text = testplan.with_result(PLAN + KNOWN, SHA, [READ.replace("PASS      ISO", "FAIL      ISO")])
        self.assertEqual(testplan.result_problems(text, {SHA}), [])

    def test_a_known_issue_still_needs_its_run(self) -> None:
        text = testplan.with_result(PLAN + KNOWN, SHA, [READ.replace("PASS      ISO\n", "")])
        self.assertEqual(
            testplan.result_problems(text, {SHA}),
            ["the row iso-low: the criterion ISO has no PASS or FAIL (a known issue still needs its run)"],
        )

    def test_a_known_issue_needs_a_row_criterion_a_day_and_the_measured_values(self) -> None:
        bad = KNOWN.replace("| ISO | owner, 2026-12-15 | 5.1 s |", "| SHUT | owner | |")
        self.assertEqual(
            testplan.coverage_problems(PLAN + bad, TAG, SPECS),
            [
                "the known issue SHUT is not a criterion of a row (an invariance criterion cannot be one)",
                "the known issue SHUT: Accepted must name who and the day (YYYY-MM-DD)",
                "the known issue SHUT: Measured must give the measured values",
            ],
        )
        text = testplan.with_result(PLAN + bad, SHA, [READ.replace("PASS      SHUT", "FAIL      SHUT")])
        self.assertIn("the criterion SHUT: FAIL", testplan.result_problems(text, {SHA}))


class FlowTests(unittest.TestCase):
    def test_a_further_invariance_row_needs_its_pass(self) -> None:
        plan = PLAN + "| FLOW | x | y |\n"
        self.assertEqual(testplan.invariants(plan), [*testplan.INVARIANTS, "FLOW"])
        found = testplan.result_problems(testplan.with_result(plan, SHA, [READ]), {SHA})
        self.assertEqual(found, ["the invariance criterion FLOW has no PASS"])
        passed = testplan.with_result(plan, SHA, [READ + "PASS      FLOW\n"])
        self.assertEqual(testplan.result_problems(passed, {SHA}), [])



def sealed(*checks: tuple[str, bool, int | None], build: str = "b", sha: str = SHA) -> dict[str, object]:
    """A sealed camera run record of (id, passed, status) checks, as the e2e suite writes it with --record."""
    import sys

    sys.path.insert(0, str(ROOT / "cli" / "tests"))
    from support import camera_check

    from epm2mod import camruns

    results = []
    for cid, passed, status in checks:
        check = camera_check(cid, 0, 0 if passed else 1)
        if status is not None:
            check["status"] = status
        results.append(check)
    budget = {"shutter": 0, "flashes": 0, "replugs": 0, "live_view_min": 9}
    return camruns.make("e2e-release", "2026-12-15", build, "2027.02.15", [sha], results, budget)


class RecordTests(unittest.TestCase):
    """A sealed camera run record feeds the result directly: its criteria and each script's end status."""

    INVARIANT_CHECKS = [(f"CRITERION[RELEASE-1:{cid}]", True, 0) for cid in testplan.INVARIANTS]

    def test_a_passing_record_allows_the_release(self) -> None:
        doc = sealed(("CRITERION[RELEASE-1:ISO]", True, 0), *self.INVARIANT_CHECKS, ("LABEL", True, None))
        lines = testplan.record_lines(doc, "b", SHA)
        self.assertIn("the run ended with status 0", lines)
        self.assertIn("PASS      LABEL", lines)
        plan = PLAN + "| LABEL | x | y |\n"
        self.assertEqual(testplan.result_problems(testplan.with_result(plan, SHA, [lines]), {SHA}), [])

    def test_a_record_without_a_status_is_refused(self) -> None:
        doc = sealed(("CRITERION[RELEASE-1:ISO]", True, None), *[(c, p, None) for c, p, _ in self.INVARIANT_CHECKS])
        text = testplan.with_result(PLAN, SHA, [testplan.record_lines(doc, "b", SHA)])
        self.assertEqual(testplan.result_problems(text, {SHA}), ["a run did not end with status 0 (statuses: none)"])

    def test_a_status_other_than_0_is_refused(self) -> None:
        doc = sealed(("CRITERION[RELEASE-1:ISO]", True, 3), *self.INVARIANT_CHECKS[1:])
        text = testplan.with_result(PLAN, SHA, [testplan.record_lines(doc, "b", SHA)])
        self.assertIn("a run did not end with status 0", "; ".join(testplan.result_problems(text, {SHA})))

    def test_a_failed_edited_or_foreign_record_is_refused(self) -> None:
        with self.assertRaisesRegex(BuildError, "failed"):
            testplan.record_lines(sealed(("CRITERION[RELEASE-1:ISO]", False, 0)), "b", SHA)
        edited = sealed(("CRITERION[RELEASE-1:ISO]", True, 0))
        edited["name"] = "x"
        with self.assertRaisesRegex(BuildError, "seal"):
            testplan.record_lines(edited, "b", SHA)
        with self.assertRaisesRegex(BuildError, "not b"):
            testplan.record_lines(sealed(("LABEL", True, None), build="c"), "b", SHA)
        with self.assertRaisesRegex(BuildError, "other firmware"):
            testplan.record_lines(sealed(("LABEL", True, None)), "b", "c" * 64)


class TestedLineTests(unittest.TestCase):
    def test_the_tested_line_names_the_plan_and_its_sha256(self) -> None:
        import hashlib

        paths = RepoPaths(ROOT)
        line = testplan.tested_line(paths, "b", PLAN)
        digest = hashlib.sha256(PLAN.encode()).hexdigest()
        self.assertEqual(line, f"Tested: {paths.relative(testplan.plan_path(paths, 'b'))} {digest} PASS")
        sys_path = ROOT / "tools"
        import importlib.util

        spec = importlib.util.spec_from_file_location("camera_evidence", sys_path / "camera_evidence.py")
        assert spec and spec.loader
        evidence = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(evidence)
        match = evidence.TESTED.match(line)  # the CI check reads it
        assert match is not None
        self.assertEqual(match.group(2), digest)

if __name__ == "__main__":
    unittest.main()
