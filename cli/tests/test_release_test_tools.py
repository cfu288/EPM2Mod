"""Tests of the release test's host tools (tools/release-test/stage.py), by their self-tests.

    uv run python -m unittest discover -s cli/tests -p test_release_test_tools.py
"""

import subprocess
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / "tools" / "release-test"


class ReleaseTestToolTests(unittest.TestCase):
    """The release test's tools pass their self-tests, and no release test script names a build."""

    def test_stage_writes_the_arm_files_for_any_label(self) -> None:
        run = subprocess.run(
            [sys.executable, str(TOOLS / "stage.py"), "--selftest"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), "stage selftest: ok")

    def test_no_release_test_script_names_a_build(self) -> None:
        # the stamp binds a staged script to its build; a `build` line would need an edit for each new release build
        for source in sorted(TOOLS.glob("*.src")):
            lines = source.read_text(encoding="utf-8").splitlines()
            self.assertFalse([x for x in lines if x.startswith("build ")], source.name)


if __name__ == "__main__":
    unittest.main()
