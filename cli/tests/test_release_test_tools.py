"""Tests of the release test's host tools (tools/release-test/stage.py), by their self-tests.

    uv run python -m unittest discover -s cli/tests -p test_release_test_tools.py
"""

import subprocess
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / "tools" / "release-test"


class ReleaseTestToolTests(unittest.TestCase):
    """The release test's tools pass their self-tests."""

    def test_stage_writes_the_arm_files_for_any_label(self) -> None:
        run = subprocess.run(
            [sys.executable, str(TOOLS / "stage.py"), "--selftest"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), "stage selftest: ok")


if __name__ == "__main__":
    unittest.main()
