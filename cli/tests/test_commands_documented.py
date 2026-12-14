"""Every command of ``epm2mod`` has a line in README.md and a section in its tutorial, so none ships undocumented.

The tutorial of an owner command is docs/guide/command-line.md; the tutorial of a developer namespace is the guide
that its ``Command.guide`` names in the manifest. A section is a Markdown heading that holds the command's name.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from epm2mod import cli
from epm2mod.paths import RepoPaths

ROOT = Path(__file__).resolve().parents[2]
PATHS = RepoPaths(ROOT)
OWNER_GUIDE = ROOT / "docs" / "guide" / "command-line.md"


def headings(path: Path) -> list[str]:
    """Return the headings of a Markdown file, without their marks and backticks."""
    text = path.read_text(encoding="utf-8")
    return [
        line.lstrip("#").replace("`", "").strip()
        for line in text.splitlines()
        if re.match(r"#{1,6} ", line)
    ]


class CommandsDocumentedTests(unittest.TestCase):
    def test_every_command_has_a_readme_line(self) -> None:
        readme = PATHS.readme.read_text(encoding="utf-8")
        for name, command in cli.COMMANDS.items():
            if command.group == cli.OWNERS or " " not in name:
                with self.subTest(command=name):
                    self.assertIn(f"`epm2mod {name}`", readme)

    def test_every_command_has_a_tutorial_section(self) -> None:
        for name, command in cli.COMMANDS.items():
            top = cli.COMMANDS[name.split()[0]]
            if command.group == cli.OWNERS:
                guide = OWNER_GUIDE
            else:
                self.assertTrue(top.guide, f"{top.name} names no guide")
                guide = PATHS.location(top.guide)
            if " " not in name and command.group != cli.OWNERS:
                continue  # a namespace: its guide is the tutorial, its actions are the sections
            with self.subTest(command=name):
                self.assertTrue(
                    any(
                        re.search(rf"(^|\s){re.escape(name)}(\s|$)", heading)
                        for heading in headings(guide)
                    ),
                    f"{PATHS.relative(guide)} has no heading with '{name}'",
                )


if __name__ == "__main__":
    unittest.main()
