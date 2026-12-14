"""Tests of the writing rules (``.githooks/writing.py``), the commit-msg and pre-commit hooks that run them, and
``tools/check_pr_text.py``.

    uv run python -m unittest discover -s cli/tests
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "writing", ROOT / ".githooks" / "writing.py"
)
assert SPEC and SPEC.loader
writing = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(writing)

# For each subject or PR title, expect this result of the hard check (Conventional Commits, an imperative verb first).
TITLES = [
    # the form
    ("feat(web): add the LUT tool", True),
    ("feat: add the LUT tool", True),
    ("fix(patch/movie-limit): raise the cap", True),
    ("feat(cli)!: rename the make command", True),
    ("chore!: clean up setup, CI and releases", True),
    ("exp(model-calibration): refit model2 on the table-off readings", True),
    ("feat(web) add the LUT tool", False),
    ("feat(web):add the LUT tool", False),
    ("feat(web):  add the LUT tool", False),
    ("Feat(web): add the LUT tool", False),
    ("feature(web): add the LUT tool", False),
    ("feat(Web): add the LUT tool", False),
    ("feat(web): ", False),
    ("add the LUT tool", False),
    ("", False),
    ("feat(web): add the LUT tool.", False),
    ("feat(web): add the LUT tool (#34)", True),
    ("docs: prepare the user documents for the first final release (#31)", True),
    # the mood of the first word
    ("feat(web): adds the LUT tool", False),
    ("feat(web): added the LUT tool", False),
    ("feat(web): adding the LUT tool", False),
    ("fix(films): applies the identity look", False),
    ("fix(films): copied the tables", False),
    ("feat(web): the LUT tool lives with the experiment", False),
    ("feat(web): a LUT tool", False),
    ("feat(web): new default film simulations", False),
    ("docs(todo): film-simulation items after the run", False),
    ("feat(web): Add the LUT tool", False),
    ("feat(web): LUT tool for the site", False),
    ("feat(web): EXIF name of the film simulation", False),
    ("feat(web): `epm2mod make` writes the build", False),
    ("feat(web): 'Load Looks' reads the pack", False),
    ("docs: wrote the guide", False),
    ("docs: rewritten guide", False),
    ("fix(release): tests for the preview title", False),
    ("exp(peaking-mf): checks of the record-view fix", False),
    ("feat(web): record the film simulation's name in the EXIF data", True),
    ("feat(web): add EXIF and LUT support", True),
    ("feat(web): add `epm2mod make --out-dir`", True),
    ("feat(web): rename 'Load Looks' to 'Load Film Simulations'", True),
    # verbs that look like nouns
    ("fix(release): update the notes", True),
    ("test(web): test the storage", True),
    ("ci: check the title of draft pull requests", True),
    ("docs(camera-log): record the flash of peaking-mf", True),
    ("feat(cli): set the default card", True),
    ("feat(site): show the arrow keys as keycaps", True),
    ("docs: list every feature", True),
    ("refactor(gen): split the loader into two files", True),
    ("feat(films): pin films-twelve-off", True),
    ("chore(specs): process the specs in order", True),
    ("perf(serve): cache the zip", True),
    ("feat(web): embed the fit in the page", True),
    ("feat(web): bring back the carousel", True),
    ("refactor: re-run the generator", True),
    ("refactor: re-enable the check", True),
    ("feat(web): don't ship the firmware tables", True),
    # revert, merge, fixup
    ("revert: feat(web): add the LUT tool", True),
    ('revert: "feat(web): add the LUT tool"', True),
    ("revert: the LUT tool lives with the experiment", False),
    ("revert(web): undo the LUT tool", True),
    ('Revert "feat(web): add the LUT tool"', False),
    ("Merge branch 'main' into ci/writing-checks", True),
    ("Merge pull request #12 from fork/branch", True),
    ("fixup! feat(web): add the LUT tool", False),
    ("squash! feat(web): add the LUT tool", False),
    ("amend! feat(web): add the LUT tool", False),
]

# For each body, expect these warnings, by their start.
BODIES = [
    (
        "When developing an image with RAW Data Edit, record the film simulation's name in the metadata.",
        [],
    ),
    (
        "RAW Data Edit records the film simulation it develops with.",
        ["say the context first"],
    ),
    (
        "Record the film simulation's name when the image is developed.",
        ["put the condition first"],
    ),
    ("Record the name if the look has one.", ["put the condition first"]),
    ("Check if the file exists before the run.", []),
    ("Ask when the owner is free.", []),
    ("Adds the check.", ["use the imperative"]),
    ("Added a test for it.", ["use the imperative"]),
    ("Adding the check to the hook.", ["use the imperative"]),
    ("Pinned builds keep their sha256.", ["say the context first"]),
    ("The Films page has a second tool.", ["say the context first"]),
    ("If the build fails, the hook refuses the commit.", ["after the context"]),
    ("If the build fails, refuse the commit.", []),
    ("For a build that adds a hook, run the emulator first.", []),
    ("To make the zip, run `epm2mod release`.", []),
    (
        "When the title is wrong, CI, the hook and the script all refuse it.",
        ["after the context"],
    ),
    ("When the title is wrong, in CI and locally, refuse it.", []),
    ("Use `epm2mod make` to build it.", []),
    ("Do not edit the camera log.", []),
    ("Then run the emulator on it.", []),
    ("Always run the boot test first.", []),
    ("`epm2mod make` refuses a build without a sha256.", ["say the context first"]),
    ('"Load Looks" reads the pack from the card.', ["say the context first"]),
    ("**Load Looks** reads the pack from the card.", ["say the context first"]),
    ("See #7.", []),
    ("Closes #12", []),
    ("No AI attribution lines in this repository", []),
    ("", []),
    ("Test results show a gain.", []),
    ("Test is slow on CI.", ["say the context first"]),
    ("Keep EXIF and LUT names as the camera shows them.", []),
    ("Set the ISO to 200, e.g. for the test sheet.", []),
    (
        "- Add the check.\n- The hook refuses the commit.\n- [x] Run the tests.",
        ["say the context first"],
    ),
    ("1. Add the check.\n2. Run the tests.", []),
    (
        "- `writing.py`: holds the rules.\n- **Hook**: runs the checks.",
        ["use the imperative", "use the imperative"],
    ),
    ("Add the check:\n\n```\nThe hook refuses the commit.\n```", []),
    ("Add the check:\n\n    The hook refuses the commit.", []),
    ("> The hook refuses the commit.\n\nAdd the check.", []),
    ("https://example.com/the/hook/refuses", []),
    ("See https://example.com/a for the rule that the hook refuses.", []),
    (
        "## Summary\n\nAdd the check.\n\n| Rule | Hook |\n|---|---|\n| The hook refuses | yes |",
        [],
    ),
    ("<!-- The hook refuses the commit. -->\nAdd the check.", []),
    ("Add the check.\n\nSigned-off-by: A Person <a@example.com>", []),
    (
        "Add the check.\n\nCo-authored-by: A Person <a@example.com>",
        ["no Co-authored-by"],
    ),
    ("Add the check. The check runs in CI.", ["say the context first"]),
    ("Run tools/ci.sh before a pull request.", []),
    ("Name the film simulation 'Classic Chrome' in the menu.", []),
]

# For each comment line of a git diff, under a path, expect these warnings, by their start.
COMMENTS = [
    ("x.py", "# When the card is missing, stop the run.", []),
    ("x.py", "# The card is missing, so the run stops.", ["say the context first"]),
    ("x.py", "# stop the run when the card is missing", ["put the condition first"]),
    ("x.py", "# drop trailing blank lines left behind", []),
    ("x.py", "x = 1  # the hook refuses this value", ["say the context first"]),
    ("x.py", 'url = "http://example.com/#anchor"  # keep the anchor', []),
    ("x.py", 'text = "# the hook refuses this"', []),
    ("x.py", "#!/usr/bin/env python3", []),
    ("x.py", "x: int = 1  # type: ignore[assignment]", []),
    ("x.py", "import os  # noqa: F401", []),
    ("x.py", "# SPDX-License-Identifier: MIT", []),
    ("x.py", "# Copyright 2026 The project authors. The authors hold the rights.", []),
    ("x.py", "# TODO: add the second stage", []),
    ("x.py", "# TODO: the loader skips the second stage", ["say the context first"]),
    (
        "x.py",
        "# shortcut: the list holds English verbs only, add more when a subject is refused",
        [],
    ),
    ("x.py", "# x = compute(a, b)", []),
    ("x.py", "# return value;", []),
    ("x.py", "# fallback", []),
    ("x.py", "# カメラはファイルを読みます", []),
    ("x.sh", "# shellcheck disable=SC2086", []),
    (
        "x.sh",
        "echo hi  # The camera reads the card at start-up.",
        ["say the context first"],
    ),
    ("x.ts", "// When the LUT is empty, show the hint.", []),
    ("x.ts", "// The fitter returns a record per group.", ["say the context first"]),
    ("x.ts", "const a = 1; // the fitter returns a record", ["say the context first"]),
    ("x.ts", 'const u = "https://example.com/a"; // keep the link', []),
    ("x.ts", "// @ts-expect-error the type is wrong upstream", []),
    ("x.ts", "// eslint-disable-next-line no-console", []),
    ("x.ts", "/** Fits a LUT to the camera's controls. */", ["use the imperative"]),
    ("x.ts", "/** Fit a LUT to the camera's controls. */", []),
    ("x.ts", " * @param lut the LUT that the fitter reads", []),
    (
        "x.tsx",
        "{/* The carousel shows every film simulation. */}",
        ["say the context first"],
    ),
    ("x.mjs", "// prettier-ignore", []),
    ("x.md", "# The hook refuses the commit.", []),
]


def diff_of(path: str, *lines: str) -> str:
    """Return a git diff -U0 that adds `lines` to `path` from line 1."""
    added = "\n".join("+" + line for line in lines)
    return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -0,0 +1,{len(lines)} @@\n{added}\n"


class TitleTests(unittest.TestCase):
    def test_titles(self) -> None:
        for title, passes in TITLES:
            with self.subTest(title=title):
                self.assertEqual(
                    writing.check_title(title) == [], passes, writing.check_title(title)
                )

    def test_the_messages_name_the_fix(self) -> None:
        self.assertIn("'add', not 'adds'", writing.check_title("feat: adds x")[0])
        self.assertIn("not 'the'", writing.check_title("feat: the x")[0])
        self.assertIn("add it to VERBS", writing.check_title("feat: frobnicate x")[0])
        self.assertIn("types:", writing.check_title("nope: add x")[0])

    def test_the_history_of_main_scores_as_recorded(self) -> None:
        rows = [
            line.split("\t", 2)
            for line in (ROOT / "cli" / "tests" / "writing_history.tsv")
            .read_text()
            .splitlines()
            if not line.startswith("#")
        ]
        self.assertEqual(len(rows), 200)
        for verdict, _human, subject in rows:
            with self.subTest(subject=subject):
                self.assertEqual(
                    "pass" if not writing.check_title(subject) else "fail", verdict
                )


class BodyTests(unittest.TestCase):
    def test_bodies(self) -> None:
        for body, expected in BODIES:
            with self.subTest(body=body):
                found = [
                    problem for _line, problem, _sentence in writing.body_problems(body)
                ]
                self.assertEqual(len(found), len(expected), found)
                for problem, start in zip(found, expected):
                    self.assertTrue(problem.startswith(start), problem)

    def test_a_warning_names_its_line(self) -> None:
        found = writing.body_problems("Add the check.\n\nThe hook refuses the commit.")
        self.assertEqual(found[0][0], 3)

    def test_a_message_file_drops_git_comments_and_the_diff(self) -> None:
        text = "feat: add x\n\nAdd the check.\n# Please enter the message\n# ------------------------ >8 ------------------------\nThe hook refuses.\n"
        self.assertEqual(writing.message_parts(text), ("feat: add x", "Add the check."))


class CommentTests(unittest.TestCase):
    def test_comments(self) -> None:
        for path, line, expected in COMMENTS:
            with self.subTest(path=path, line=line):
                found = [
                    problem
                    for _p, _n, problem, _t in writing.staged_comment_problems(
                        diff_of(path, line)
                    )
                ]
                self.assertEqual(len(found), len(expected), found)
                for problem, start in zip(found, expected):
                    self.assertTrue(problem.startswith(start), problem)

    def test_a_comment_over_several_lines_is_one_text(self) -> None:
        diff = diff_of(
            "x.py", "# When the card is missing,", "# stop the run.", "x = 1"
        )
        self.assertEqual(writing.staged_comment_problems(diff), [])
        diff = diff_of(
            "x.ts", "/**", " * The fitter returns", " * a record per group.", " */"
        )
        found = writing.staged_comment_problems(diff)
        self.assertEqual(
            [(path, line) for path, line, _p, _t in found], [("x.ts", 1)]
        )  # the line of /**

    def test_removed_lines_are_not_checked(self) -> None:
        diff = "+++ b/x.py\n@@ -1 +0,0 @@\n-# The hook refuses the commit.\n"
        self.assertEqual(writing.staged_comment_problems(diff), [])


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Run git in `cwd` with a fixed identity."""
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=check,
    )


@unittest.skipUnless(shutil.which("uv"), "the hooks need uv")
class HookTests(unittest.TestCase):
    """The hooks in a new repository: a commit is accepted or refused."""

    def setUp(self) -> None:
        self.repo = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo)
        shutil.copytree(
            ROOT / ".githooks",
            self.repo / ".githooks",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        git(self.repo, "init", "-q")
        git(self.repo, "config", "core.hooksPath", ".githooks")
        git(self.repo, "add", ".githooks")
        git(
            self.repo, "commit", "-q", "--no-verify", "-m", "chore: add the hooks"
        )  # the set-up, not a test

    def commit(
        self, message: str, name: str = "a.py", text: str = "x = 1\n"
    ) -> subprocess.CompletedProcess[str]:
        (self.repo / name).write_text(text)
        git(self.repo, "add", name)
        return git(self.repo, "commit", "-q", "-m", message, check=False)

    def test_an_imperative_subject_is_accepted(self) -> None:
        done = self.commit(
            "feat(web): add the LUT tool\n\nWhen the LUT is empty, show the hint."
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("warning", done.stderr)

    def test_a_noun_subject_is_refused(self) -> None:
        done = self.commit("feat(web): the LUT tool lives with the experiment")
        self.assertEqual(done.returncode, 1)
        self.assertIn("start the subject with a verb", done.stderr)

    def test_a_subject_without_a_type_is_refused(self) -> None:
        self.assertEqual(self.commit("add the LUT tool").returncode, 1)

    def test_a_fixup_is_refused(self) -> None:
        self.assertEqual(
            self.commit("fixup! feat(web): add the LUT tool").returncode, 1
        )

    def test_a_declarative_body_only_warns(self) -> None:
        done = self.commit(
            "feat(web): add the LUT tool\n\nThe fitter returns a record per group."
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("commit-msg: warning: line 1: say the context first", done.stderr)

    def test_an_ai_attribution_line_is_removed(self) -> None:
        done = self.commit(
            "feat(web): add the LUT tool\n\nCo-Authored-By: Claude <noreply@anthropic.com>"
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(
            git(self.repo, "log", "-1", "--format=%B").stdout.strip(),
            "feat(web): add the LUT tool",
        )

    def test_a_declarative_comment_only_warns(self) -> None:
        done = self.commit(
            "feat: add a script", "b.py", "x = 1  # the hook refuses this value\n"
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("b.py:1: warning: comment: say the context first", done.stderr)


class PrTextTests(unittest.TestCase):
    OPENING = (
        "This PR adds a tool. This was an issue because none existed. "
        "These changes enable a user to fit a look. We were able to do this by adding one page."
    )

    def run_script(self, title: str, body: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools" / "check_pr_text.py"),
                "--title",
                title,
                "--body-file",
                "-",
            ],
            input=body,
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def test_a_good_title_and_body_pass_with_the_reminder_and_no_sentence_warning(
        self,
    ) -> None:
        done = self.run_script("feat(web): add the LUT tool", self.OPENING)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, "")
        self.assertIn("as a stranger", done.stdout)

    def test_a_body_with_project_text_fails(self) -> None:
        done = self.run_script(
            "feat(web): add the LUT tool", "Run `gen/run.sh --check` on each spec."
        )
        self.assertEqual(done.returncode, 1)
        self.assertIn("body: command flags (--check)", done.stderr)
        self.assertIn("body: 'spec' is a project word", done.stderr)
        self.assertNotIn("stranger", done.stdout)

    def test_a_body_over_500_words_warns(self) -> None:
        done = self.run_script(
            "feat(web): add the LUT tool",
            self.OPENING + " When the site loads, show the tool." * 76,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("body: warning: the body has 563 words, over 500", done.stderr)

    def test_a_body_outside_the_template_form_fails(self) -> None:
        done = self.run_script(
            "feat(web): add the LUT tool", "The fitter returns a record per group."
        )
        self.assertEqual(done.returncode, 1)
        self.assertIn("body: the first paragraph needs", done.stderr)

    def test_a_body_of_500_words_does_not_warn_on_length(self) -> None:
        self.assertIsNone(writing.length_problem("word " * 500))
        self.assertIsNotNone(writing.length_problem("word " * 501))

    def test_a_bad_title_fails(self) -> None:
        done = self.run_script("feat(web): the LUT tool", "Add the check.")
        self.assertEqual(done.returncode, 1)
        self.assertIn("title: start the subject with a verb", done.stderr)


if __name__ == "__main__":
    unittest.main()
