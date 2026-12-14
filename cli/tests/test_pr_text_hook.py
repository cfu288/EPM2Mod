"""Tests of the PreToolUse hook that checks PR text before `gh pr create` and `gh pr edit` (``.claude/hooks/pr_text.py``).

uv run python -m unittest discover -s cli/tests
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / ".claude" / "hooks" / "pr_text.py"
SPEC = importlib.util.spec_from_file_location("pr_text", HOOK)
assert SPEC and SPEC.loader
pr_text = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pr_text)


def run_hook(command: str, cwd: str = ".") -> str:
    """Run the hook as Claude Code does and return what it prints."""
    data = json.dumps(
        {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}
    )
    done = subprocess.run(
        [sys.executable, str(HOOK)],
        input=data,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


class ParseTests(unittest.TestCase):
    def test_create_with_title_and_body(self) -> None:
        found = pr_text.pr_text(
            'gh pr create --title "feat: add a row" --body "Short."', Path(".")
        )
        self.assertEqual(found, ("feat: add a row", "Short."))

    def test_edit_with_short_flags_and_equals(self) -> None:
        found = pr_text.pr_text("gh pr edit 43 -t 'fix: x' --body=Text", Path("."))
        self.assertEqual(found, ("fix: x", "Text"))

    def test_body_file_is_read_relative_to_cwd(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "b.md").write_text("From a file.", encoding="utf-8")
            self.assertEqual(
                pr_text.pr_text("gh pr create --body-file b.md", Path(folder)),
                (None, "From a file."),
            )

    def test_other_commands_are_ignored(self) -> None:
        self.assertIsNone(pr_text.pr_text("gh pr view 43", Path(".")))
        self.assertIsNone(pr_text.pr_text("ls -la", Path(".")))
        self.assertIsNone(pr_text.pr_text("echo 'unclosed", Path(".")))


class HookTests(unittest.TestCase):
    def test_a_long_body_warns_without_blocking(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "b.md").write_text(
                "This PR adds a tool. This was an issue because none existed. These changes enable a user to fit a look. We were able to do this by adding one page."
                + " When the site loads, show the tool." * 80,
                encoding="utf-8",
            )
            out = json.loads(
                run_hook(
                    'gh pr create --title "feat(web): add the LUT tool" --body-file b.md',
                    folder,
                )
            )
        self.assertIn("over 500", out["systemMessage"])
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])

    def test_text_that_needs_project_knowledge_refuses_the_command(self) -> None:
        out = json.loads(
            run_hook(
                'gh pr edit 58 --title "chore(gen): add a generator for the ISO LOW specs"'
                " --body 'Run `gen/run.sh --check`.'"
            )
        )["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("title: 'generator'", out["permissionDecisionReason"])
        self.assertIn("body: command flags (--check)", out["permissionDecisionReason"])

    def test_plain_text_passes_with_the_reminder(self) -> None:
        out = json.loads(
            run_hook(
                'gh pr create --title "feat(web): add the LUT tool" --body "This PR adds a tool. This was an issue because none existed. These changes enable a user to fit a look. We were able to do this by adding one page."'
            )
        )
        self.assertNotIn("systemMessage", out)
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])
        self.assertIn("stranger", out["hookSpecificOutput"]["additionalContext"])

    def test_a_release_command_points_to_the_example_notes(self) -> None:
        for command in (
            "gh release edit v2026.12.11 --notes-file notes.md",
            "gh workflow run release.yml -f summary=x",
        ):
            context = json.loads(run_hook(command))["hookSpecificOutput"][
                "additionalContext"
            ]
            self.assertIn("release/examples/release-notes-2026.12.11.md", context)
        self.assertTrue(
            (ROOT / "release/examples/release-notes-2026.12.11.md").is_file()
        )

    def test_an_unrelated_command_prints_nothing(self) -> None:
        self.assertEqual(run_hook("git status"), "")


if __name__ == "__main__":
    unittest.main()
