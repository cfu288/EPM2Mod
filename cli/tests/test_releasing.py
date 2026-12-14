"""Tests of starting a release, ``epm2mod.releasing``, and the feature-list check of ``epm2mod.readme``.

uv run python -m unittest discover -s cli/tests
"""

from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import ROOT, write_manifest  # noqa: E402

from epm2mod import builds, cli, readme, releasing, stock, testplan  # noqa: E402
from epm2mod.errors import BuildError  # noqa: E402
from epm2mod.paths import RepoPaths  # noqa: E402
from epm2mod.releasing import next_version, release_notes  # noqa: E402


class NextVersionTests(unittest.TestCase):
    def test_the_first_test_release_of_a_day_is_rc_1(self) -> None:
        self.assertEqual(
            next_version("2026.11.20", ["v2026.11.19-rc.1"], final=False),
            "2026.11.20-rc.1",
        )

    def test_the_next_test_release_counts_up_from_the_highest(self) -> None:
        tags = [
            "v2026.11.19-rc.1",
            "v2026.11.19-rc.3",
            "v2026.11.19-rc.2",
            "v2026.11.18-rc.9",
        ]
        self.assertEqual(
            next_version("2026.11.19", tags, final=False), "2026.11.19-rc.4"
        )

    def test_a_final_release_is_the_date(self) -> None:
        self.assertEqual(
            next_version("2026.11.19", ["v2026.11.19-rc.1"], final=True), "2026.11.19"
        )

    def test_a_final_release_is_tagged_once(self) -> None:
        with self.assertRaises(BuildError):
            next_version("2026.11.19", ["v2026.11.19"], final=True)

    def test_a_named_build_counts_its_own_releases(self) -> None:
        tags = [
            "v2026.11.20-rc.5",
            "v2026.11.20-probe.2",
            "v2026.11.20-probe-2.7",
            "v2026.11.19-probe.9",
        ]
        self.assertEqual(
            next_version("2026.11.20", tags, final=False, build="probe"),
            "2026.11.20-probe.3",
        )
        self.assertEqual(
            next_version("2026.11.20", tags, final=False, build="other"),
            "2026.11.20-other.1",
        )
        self.assertEqual(
            next_version("2026.11.20", tags, final=False), "2026.11.20-rc.6"
        )


class FakedRepository(unittest.TestCase):
    """A checkout with two builds, and git, the stamp, the checks and the documents faked."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.paths = RepoPaths(write_manifest(Path(folder.name)))
        self.paths.release_notes.parent.mkdir(parents=True)
        self.paths.release_notes.write_text("**Install**\n", encoding="utf-8")
        label_spec = self.paths.relative(self.paths.label_spec)
        for name, sha, date in (
            ("probe", "ab" * 32, "2026-11-20"),
            ("untested", None, None),
        ):
            builds.save_description(self.paths, builds.BuildDescription(
                name, f"The {name} build", ("data/specs/a.json", label_spec), sha, date,
                label="2026.11.20", stock=stock.EPM2_V16.file_name,
            ))  # fmt: skip
        self.answers = {
            "status": "", "fetch": "", "rev-parse": "c0ffee", "describe": "v2026.11.20-rc.5",
            "tag": "v2026.11.20-rc.5 v2026.11.20-probe.9 v2026.11.25-probe.1", "log": "feat: a probe\nchore: x",
            "show": "the test plan",
        }  # fmt: skip
        self.coverage: list[str] = []  # what the faked test plan check finds
        self.result: list[str] = []
        self.menus: list[str] = []  # what the faked menu comparison check finds
        self.released: str | None = (
            None  # the final release that pinned the build, if any
        )
        self.firmware: set[str] = set()  # the firmware the result check was given
        for fake in (
            mock.patch.object(
                releasing, "_git", lambda paths, *args: self.answers[args[0]]
            ),
            mock.patch.object(releasing, "stamp", self.stamp),
            mock.patch.object(
                releasing,
                "check_free_space",
                lambda paths, build: self.checked.append(build.label),
            ),
            mock.patch.object(
                releasing,
                "check_in_emulator",
                lambda paths, image, *differs: self.checked.append(image.name),
            ),
            mock.patch.object(readme, "is_current", return_value=True),
            mock.patch.object(readme, "feature_problems", return_value=[]),
            mock.patch.object(testplan, "problems", self.plan_problems),
            mock.patch.object(testplan, "result_problems", self.result_problems),
            mock.patch.object(
                testplan, "menu_problems", lambda paths, build, text: self.menus
            ),
            mock.patch.object(
                testplan, "released_in", lambda paths, name: self.released
            ),
        ):
            fake.start()
            self.addCleanup(fake.stop)

    def plan_problems(
        self,
        paths: RepoPaths,
        build: builds.BuildDescription,
        text: str | None,
        firmware: set[str] | None,
    ) -> list[str]:
        """The faked coverage check of the test plan."""
        return self.coverage if text == "the test plan" else ["no test plan"]

    def result_problems(self, text: str, firmware: set[str]) -> list[str]:
        """The faked result check of the test plan."""
        self.firmware = firmware
        return self.result

    def stamp(
        self, paths: RepoPaths, build: builds.BuildDescription, day: str
    ) -> tuple[builds.BuildDescription, bytes]:
        """Stand in for ``release.stamp``: the build with the label ``day`` and another sha256."""
        return dataclasses.replace(build, label=day, sha256="cd" * 32), b"image"


class PlanTests(FakedRepository):
    """``release --build``: the checks and the notes for a named build."""

    def test_a_named_build_is_a_test_release_with_its_notes(self) -> None:
        self.checked: list[str] = []
        self.assertFalse(self.paths.pinned.exists())  # the pinned build is not needed
        release, problems = releasing.plan(self.paths, build="probe", day="2026.11.25")
        self.assertEqual(problems, [])
        assert release is not None
        self.assertEqual(
            (release.tag, release.commit), ("v2026.11.25-probe.2", "c0ffee")
        )
        # the release holds the build with the day of the release as its label, checked as a candidate is
        self.assertIn(
            "Firmware: EPM2Mod 2026.11.25, sha256 `" + "cd" * 32 + "`.", release.notes
        )
        self.assertIn("camera-tested build (sha256 `" + "ab" * 32 + "`)", release.notes)
        self.assertEqual(self.checked, ["2026.11.25", "probe.BIN"])
        self.assertNotIn(
            "The probe build.", release.notes
        )  # the build description is not in the notes
        self.assertIn("- a probe\n", release.notes)
        self.assertTrue(
            release.notes.endswith("\n**Install**\n")
        )  # release/NOTES.md comes last

    def test_a_build_with_a_developer_tool_is_refused_without_its_option(self) -> None:
        self.checked = []
        tool = dataclasses.replace(
            self.paths.build("probe"), name="tool", developer_tool=True
        )
        builds.save_description(self.paths, tool)
        for build in (None, "tool"):  # as the pinned build, and named
            self.paths.pinned.write_text(
                '{"build": "data/builds/tool.json"}', encoding="utf-8"
            )
            release, problems = releasing.plan(
                self.paths, build=build, day="2026.11.25"
            )
            self.assertIsNone(release)
            self.assertEqual(len(problems), 1)
            self.assertIn("tool holds a developer tool", problems[0])
            self.assertIn("--developer-tool", problems[0])
            release, problems = releasing.plan(
                self.paths, build=build, day="2026.11.25", developer_tool=True
            )
            self.assertEqual(problems, [])
            self.assertIsNotNone(release)
        self.paths.pinned.write_text(
            '{"build": "data/builds/probe.json"}', encoding="utf-8"
        )
        release, problems = releasing.plan(
            self.paths, day="2026.11.25"
        )  # a pinned build without the key
        self.assertEqual(problems, [])
        self.assertIsNotNone(release)

    def test_a_build_with_the_label_of_the_day_is_released_as_tested_and_still_checked(
        self,
    ) -> None:
        self.checked = []
        with mock.patch.object(
            releasing, "stamp", lambda paths, build, day: (build, b"image")
        ):
            release, problems = releasing.plan(
                self.paths, build="probe", day="2026.11.25"
            )
        self.assertEqual(problems, [])
        assert release is not None
        self.assertEqual(release.sha256, "ab" * 32)
        self.assertNotIn("camera-tested build", release.notes)
        self.assertEqual(
            self.checked, ["2026.11.20", "probe.BIN"]
        )  # the start-up and load-order checks ran

    def test_a_failed_start_up_check_stops_the_release(self) -> None:
        def failed(paths: RepoPaths, image: Path) -> list[str]:
            raise BuildError(
                "boot-test: TIMES MOVED: 2 time stamp(s)\nboot-test failed"
            )

        self.checked = []
        with mock.patch.object(releasing, "check_in_emulator", failed):
            release, problems = releasing.plan(
                self.paths, build="probe", day="2026.11.25"
            )
        self.assertIsNone(release)
        self.assertEqual(len(problems), 1)
        self.assertIn("TIMES MOVED", problems[0])

    def test_the_hint_is_the_command_for_the_release_that_was_planned(self) -> None:
        self.checked = []
        argv = [
            "--project",
            str(self.paths.root),
            "release",
            "check",
            "--build",
            "probe",
        ]
        with (
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(cli.main(argv), 0, err.getvalue())
        self.assertIn(
            "release -f kind=rc -f build=probe -f dry_run=false", err.getvalue()
        )

    def test_the_hint_passes_the_summary_quoted(self) -> None:
        self.checked = []
        argv = [
            "--project",
            str(self.paths.root),
            "release",
            "check",
            "--build",
            "probe",
            "--summary",
            "It's new.",
        ]
        with (
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(cli.main(argv), 0, err.getvalue())
        self.assertIn(
            """-f build=probe -f summary='It'"'"'s new.' -f dry_run=false""",
            err.getvalue(),
        )
        self.assertTrue(
            out.getvalue().startswith("EPM2Mod 20")
        )  # the preview shows the title
        self.assertIn("\nIt's new.\n\n", out.getvalue())

    def test_the_json_of_a_plan_that_is_not_ready_has_no_prerelease(self) -> None:
        argv = [
            "--project",
            str(self.paths.root),
            "release",
            "check",
            "--build",
            "untested",
            "--json",
        ]
        with (
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(cli.main(argv), 1)
        document = json.loads(out.getvalue())
        self.assertEqual(
            (document["ready"], document["prerelease"], document["title"]),
            (False, None, None),
        )

    def test_the_json_names_the_title_that_the_preview_prints(self) -> None:
        self.checked = []
        argv = [
            "--project",
            str(self.paths.root),
            "release",
            "check",
            "--build",
            "probe",
        ]
        with (
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(cli.main([*argv, "--json"]), 0)
        document = json.loads(out.getvalue())
        self.assertEqual(
            (document["title"], document["prerelease"]),
            ("EPM2Mod " + document["release_version"], True),
        )
        with (
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(cli.main(argv), 0)
        self.assertTrue(out.getvalue().startswith(document["title"] + "\n\n"))

    def test_a_release_whose_test_plan_does_not_cover_its_changes_is_refused(
        self,
    ) -> None:
        self.coverage = ["the change iso-low has no row"]
        release, problems = releasing.plan(self.paths, build="probe", day="2026.11.25")
        self.assertIsNone(release)
        self.assertEqual(problems, ["test plan: the change iso-low has no row"])

    def test_an_rc_of_the_build_of_the_last_final_release_skips_the_coverage_check(
        self,
    ) -> None:
        self.coverage, self.released, self.checked = (
            ["the row a is not a change since v2026.11.20"],
            "v2026.11.20",
            [],
        )
        release, problems = releasing.plan(self.paths, build="probe", day="2026.11.25")
        self.assertEqual(problems, [])

    def test_a_release_whose_menu_comparison_since_the_last_release_has_not_passed_is_refused(
        self,
    ) -> None:
        self.menus = ["the menu comparison has not passed"]
        release, problems = releasing.plan(self.paths, build="probe", day="2026.11.25")
        self.assertIsNone(release)
        self.assertEqual(problems, ["menus: the menu comparison has not passed"])

    def test_a_test_release_needs_no_result_of_the_camera_run(self) -> None:
        self.result, self.checked = ["the plan has no result"], []
        release, problems = releasing.plan(self.paths, build="probe", day="2026.11.25")
        self.assertEqual(problems, [])

    def test_an_untested_build_is_not_released(self) -> None:
        self.assertEqual(
            releasing.plan(self.paths, build="untested"),
            (None, ["the build untested has no camera test"]),
        )

    def test_a_named_build_is_never_a_final_release(self) -> None:
        argv = [
            "--project",
            str(self.paths.root),
            "release",
            "check",
            "--build",
            "probe",
            "--final",
        ]
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            self.assertEqual(cli.main(argv), 2)
        self.assertIn("--build makes a test release", err.getvalue())


RC_SHA = "cd" * 32


class PromoteTests(FakedRepository):
    """``release --final --from TAG``: a final release is the tested rc, with its commit, date and firmware."""

    def setUp(self) -> None:
        super().setUp()
        self.checked = []
        self.answers["tag"] = "v2026.11.29-rc.1 v2026.11.29-rc.2 v2026.11.28"
        self.view = {
            "isPrerelease": True, "isDraft": False,
            "body": f"New dial.\n\nFirmware: EPM2Mod 2026.11.29, sha256 `{RC_SHA}`. It is the camera-tested ...\n",
        }  # fmt: skip
        for fake in (
            mock.patch.object(
                releasing, "_gh", lambda paths, *args: json.dumps(self.view)
            ),
            mock.patch.object(
                releasing, "pinned_description", lambda paths: paths.build("probe")
            ),
        ):
            fake.start()
            self.addCleanup(fake.stop)

    def promote(
        self, rc: str = "v2026.11.29-rc.1"
    ) -> tuple[releasing.Plan | None, list[str]]:
        """Plan the final release of ``rc`` on a later day than the rc's."""
        return releasing.plan(self.paths, rc=rc, day="2026.12.03", summary="New dial.")

    def test_a_final_release_keeps_the_rc_date_commit_and_firmware(self) -> None:
        release, problems = self.promote()
        self.assertEqual(problems, [])
        assert release is not None
        self.assertEqual((release.tag, release.commit, release.sha256, release.rc_sha256),
                         ("v2026.11.29", "c0ffee", RC_SHA, RC_SHA))  # fmt: skip
        self.assertEqual(
            self.checked[0], "2026.11.29"
        )  # stamped with the rc's date, not the day of the release
        self.assertTrue(
            release.notes.startswith(
                "New dial.\n\nFirmware: EPM2Mod 2026.11.29, sha256 `" + RC_SHA
            )
        )
        self.assertNotIn("Changes", release.notes)
        self.assertTrue(release.notes.endswith("\n**Install**\n"))

    def test_a_final_release_needs_a_passed_camera_run_on_the_rc_firmware(self) -> None:
        self.result = ["the criterion ISO: FAIL"]
        release, problems = self.promote()
        self.assertIsNone(release)
        self.assertEqual(problems, ["test plan: the criterion ISO: FAIL"])
        self.assertIn(RC_SHA, self.firmware)

    def with_variant(self, label_differs: bool) -> None:
        """Make the pinned build one with a Disable IBIS variant, whose tested and relabelled images are faked."""
        probe = dataclasses.replace(
            self.paths.build("probe"),
            no_stabilizer=builds.Variant(("data/specs/b.json",)),
        )
        images = iter((b"variant with the rc date", b"tested variant"))

        def label_check(paths: RepoPaths, tested: bytes, stamped: bytes) -> None:
            if not label_differs:
                raise BuildError("differs outside the date")

        for fake in (
            mock.patch.object(releasing, "pinned_description", lambda paths: probe),
            mock.patch.object(
                releasing,
                "no_stabilizer_image",
                lambda paths, build: (next(images), ""),
            ),
            mock.patch.object(releasing, "check_only_the_label_differs", label_check),
        ):
            fake.start()
            self.addCleanup(fake.stop)

    def test_the_camera_run_of_the_tested_build_counts_for_its_relabelled_rc(
        self,
    ) -> None:
        self.with_variant(label_differs=True)
        release, problems = self.promote()
        self.assertEqual(problems, [])
        tested_variant = hashlib.sha256(b"tested variant").hexdigest()
        self.assertTrue(
            {"ab" * 32, tested_variant, RC_SHA} <= self.firmware, self.firmware
        )

    def test_a_tested_variant_that_differs_outside_the_date_is_refused(self) -> None:
        self.with_variant(label_differs=False)
        release, problems = self.promote()
        self.assertIsNone(release)
        self.assertEqual(
            problems, ["the build with the label 2026.11.29: differs outside the date"]
        )

    def test_only_a_tagged_rc_of_the_pinned_build_is_promoted(self) -> None:
        for rc, problem in (
            ("v2026.11.29-rc.3", "v2026.11.29-rc.3 is not tagged"),
            ("v2026.11.28", "v2026.11.28 is not a test release of the pinned build, like v2026.11.29-rc.1"),
            ("v2026.11.29-probe.1", "v2026.11.29-probe.1 is not a test release of the pinned build, like "
             "v2026.11.29-rc.1"),
            ("main", "main is not a test release of the pinned build, like v2026.11.29-rc.1"),
        ):  # fmt: skip
            self.assertEqual(self.promote(rc), (None, [problem]))

    def test_an_rc_whose_release_is_not_a_published_pre_release_is_refused(
        self,
    ) -> None:
        for field, value in (("isPrerelease", False), ("isDraft", True)):
            self.view = {**self.view, field: value}
            self.assertEqual(
                self.promote(),
                (
                    None,
                    [
                        "the GitHub release v2026.11.29-rc.1 is not a published pre-release"
                    ],
                ),
            )
            self.view = {**self.view, "isPrerelease": True, "isDraft": False}

    def test_an_rc_whose_notes_give_no_firmware_is_refused(self) -> None:
        self.view["body"] = "New dial.\n"
        self.assertEqual(
            self.promote(),
            (None, ["the notes of v2026.11.29-rc.1 give no firmware sha256"]),
        )

    def test_a_final_release_is_made_once(self) -> None:
        self.answers["tag"] += " v2026.11.29"
        self.assertEqual(self.promote(), (None, ["v2026.11.29 is already tagged"]))

    def test_other_firmware_than_the_rc_is_refused(self) -> None:
        self.view["body"] = self.view["body"].replace(RC_SHA, "ef" * 32)
        release, problems = self.promote()
        self.assertIsNone(release)
        self.assertEqual(
            problems,
            [
                f"the firmware {RC_SHA} is not the firmware of v2026.11.29-rc.1 ({'ef' * 32})"
            ],
        )

    def test_the_rc_commit_must_be_checked_out(self) -> None:
        commits = {"HEAD": "c0ffee", "v2026.11.29-rc.1^{commit}": "decade"}
        with mock.patch.object(
            releasing,
            "_git",
            lambda paths, *args: (
                commits[args[1]] if args[0] == "rev-parse" else self.answers[args[0]]
            ),
        ):
            release, problems = self.promote()
        self.assertIsNone(release)
        self.assertEqual(problems, ["HEAD is not v2026.11.29-rc.1: check it out"])

    def test_a_final_release_needs_from_and_from_needs_final(self) -> None:
        for flags in (["--final"], ["--from", "v2026.11.29-rc.1"]):
            argv = ["--project", str(self.paths.root), "release", "check", *flags]
            with (
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()) as err,
            ):
                self.assertEqual(cli.main(argv), 2)
            self.assertIn("give --final with --from TAG", err.getvalue())

    def test_the_json_and_the_hint_name_the_rc(self) -> None:
        argv = [
            "--project",
            str(self.paths.root),
            "release",
            "check",
            "--final",
            "--from",
            "v2026.11.29-rc.1",
        ]
        with (
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(cli.main([*argv, "--json"]), 0)
        document = json.loads(out.getvalue())
        self.assertEqual(
            (document["tag"], document["prerelease"], document["rc_sha256"]),
            ("v2026.11.29", False, RC_SHA),
        )
        with (
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(cli.main(argv), 0)
        self.assertIn(
            "-f kind=final -f from=v2026.11.29-rc.1 -f dry_run=false", err.getvalue()
        )


class ReleaseNotesTests(unittest.TestCase):
    def test_the_notes_name_the_changes_and_the_firmware_without_a_title(self) -> None:
        notes = release_notes(
            "2026.11.20",
            "ab" * 32,
            "v2026.11.25-rc.1",
            ["feat: x", "fix(films): y (#13)"],
        )
        self.assertNotIn(
            "EPM2Mod 2026.11.25", notes
        )  # the release page shows the title
        self.assertTrue(notes.startswith("Changes since v2026.11.25-rc.1:\n"))
        self.assertIn(
            "Firmware: EPM2Mod 2026.11.20, sha256 `" + "ab" * 32 + "`.\n", notes
        )
        self.assertIn("Changes since v2026.11.25-rc.1:\n\n- x\n- y (#13)\n", notes)

    def test_the_notes_of_a_stamped_build_give_both_sha256(self) -> None:
        notes = release_notes(
            "2026.11.26", "cd" * 32, None, [], tested=("ab" * 32, "2026.11.20")
        )
        self.assertIn(
            "Firmware: EPM2Mod 2026.11.26, sha256 `"
            + "cd" * 32
            + "`. It is the camera-tested build (sha256 `"
            + "ab" * 32
            + "`) with the release's date on the Firmware screen.\n",
            notes,
        )

    def test_the_summary_replaces_the_changes_and_the_install_steps_come_last(
        self,
    ) -> None:
        notes = release_notes(
            "2026.11.28",
            "ab" * 32,
            None,
            ["feat: x"],
            summary=" New dial. \n",
            install="**Install**\n",
        )
        self.assertTrue(notes.startswith("New dial.\n\nFirmware: "))
        self.assertNotIn("Changes", notes)
        self.assertTrue(notes.endswith("`.\n\n**Install**\n"))

    def test_no_summary_no_empty_paragraph(self) -> None:
        self.assertTrue(
            release_notes("2026.11.28", "ab" * 32, None, []).startswith("Firmware")
        )

    def test_no_changes_no_change_list(self) -> None:
        self.assertNotIn("Changes", release_notes("2026.11.19", "ab" * 32, None, []))


class FeatureListTests(unittest.TestCase):
    def test_the_repository_lists_every_feature_everywhere(self) -> None:
        self.assertEqual(readme.feature_problems(RepoPaths(ROOT)), [])

    def test_a_guide_missing_from_the_readme_and_the_site_is_found(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = write_manifest(Path(folder))
            (root / "docs" / "guide").mkdir(parents=True)
            (root / "docs" / "guide" / "level-gauge.md").write_text("# Level gauge\n")
            (root / "docs" / "guide" / "new-thing.md").write_text("# New\n")
            (root / "README.md").write_text(
                "| [Level gauge](docs/guide/level-gauge.md) |\n"
            )
            site = RepoPaths(root).site_features
            site.parent.mkdir(parents=True)
            site.write_text("export const features = [{ id: 'film-looks' }]\n")
            problems = readme.feature_problems(RepoPaths(root))
        self.assertIn("README.md does not link docs/guide/new-thing.md", problems)
        self.assertIn(
            "docs/guide/new-thing.md is not in readme.SITE_IDS: add its site id, or None",
            problems,
        )
        self.assertIn(
            "web/apps/site/src/features.ts has no feature 'level-gauge'", problems
        )


if __name__ == "__main__":
    unittest.main()


class ReleaseTagTests(unittest.TestCase):
    def test_named_build_tags_are_not_releases_of_the_pinned_build(self):
        from fnmatch import fnmatchcase

        def matches(tag):
            return any(fnmatchcase(tag, pattern) for pattern in releasing.RELEASE_TAGS)

        for tag in ("v2026.11.19", "v2026.11.19.2", "v2026.11.20-rc.5"):
            self.assertTrue(matches(tag), tag)
        for tag in ("v2026.11.20-pana-ring-probe.1", "v2026.11.20-dev"):
            self.assertFalse(matches(tag), tag)
