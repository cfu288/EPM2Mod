"""Every menu path to Load Looks that a user reads is the one path in ``camera_steps.LOAD_LOOKS_PATH``.

The site takes the path from ``LOAD_LOOKS_PATH`` in web/packages/ui/src/lib/flashSteps.ts; the guides write it out.
"""

from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path

from epm2mod.camera_steps import LOAD_LOOKS_PATH

ROOT = Path(__file__).resolve().parents[3]
#: The menu path up to the row, as a guide writes it before "→ Load" or "**".
ROW = LOAD_LOOKS_PATH.split(" → Load Looks")[0] + " → Load Looks"
#: Dated records keep the words of their day (AGENTS.md rule 20).
RECORDS = ("experiments/", "docs/camera-log/", "data/specs/")


class LoadLooksPathTests(unittest.TestCase):
    def test_the_site_constant_is_the_command_line_constant(self) -> None:
        source = (ROOT / "web/packages/ui/src/lib/flashSteps.ts").read_text(encoding="utf-8")
        self.assertIn(f"export const LOAD_LOOKS_PATH = '{LOAD_LOOKS_PATH}'", source)

    def test_every_written_path_to_load_looks_is_the_one_path(self) -> None:
        files = subprocess.run(
            ["git", "ls-files", "*.md", "*.ts", "*.tsx", "*.py"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.split()
        wrong = []
        for name in files:
            if name.startswith(RECORDS) or name == "cli/tests/lint/test_load_looks_path.py":
                continue
            text = (ROOT / name).read_text(encoding="utf-8")
            for match in re.finditer(r"→ Load Looks", text):
                if not text[: match.end()].endswith(ROW):
                    line = text.count("\n", 0, match.start()) + 1
                    wrong.append(f"{name}:{line}")
        self.assertEqual(wrong, [], f"write the Load Looks path as {LOAD_LOOKS_PATH!r}")


if __name__ == "__main__":
    unittest.main()
