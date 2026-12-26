"""The scope step of the firmware workflow sends every change to the tests that need it.

``tools/ci.sh cli`` runs no emulator test. The scope step of ``.github/workflows/firmware.yml`` picks ``cli`` unless a
changed path matches its firmware pattern, so an emulator test that the pattern misses runs in no pull request check
when only that test changed. ``tests/integration/test_hookcheck.py`` was missed until this check.
"""

from __future__ import annotations

import re
import unittest

from epm2mod import testcases

from support import ROOT

WORKFLOW = ROOT / ".github" / "workflows" / "firmware.yml"


def firmware_pattern() -> re.Pattern[str]:
    """Return the pattern the workflow's scope step matches a changed path against to pick the firmware checks."""
    for line in WORKFLOW.read_text().splitlines():
        found = re.search(r"grep -qE '([^']+)'", line)
        if found:
            return re.compile(found.group(1))
    raise AssertionError(f"{WORKFLOW.name} has no firmware pattern in its scope step")


def emulator_tests() -> set[str]:
    """The test files with a test for the emulator, as paths from the top of the repository."""
    files = {c.file for c in testcases.cases(ROOT) if testcases.EMULATOR in c.on}
    for file in (ROOT / "cli" / "tests").glob("*/test_*.py"):
        if re.search(r'^(pytestmark = |@).*mark\.on\("emulator"', file.read_text(), re.M):
            files.add(file)
    return {f.relative_to(ROOT).as_posix() for f in files}


class Scope(unittest.TestCase):
    """The workflow's firmware pattern, against the emulator tests and against sample paths."""

    def test_every_emulator_test_selects_firmware(self) -> None:
        pattern, found = firmware_pattern(), emulator_tests()
        self.assertIn("cli/tests/integration/test_hookcheck.py", found)
        self.assertIn("cli/tests/features/test_mysets.py", found)
        self.assertEqual([path for path in found if not pattern.match(path)], [])

    def test_sample_paths(self) -> None:
        pattern = firmware_pattern()
        for path, firmware in [
            ("gen/common.py", True),
            ("emulator/hookcheck.py", True),
            ("data/pinned-build.json", True),
            ("data/specs/log-menu-4.json", True),
            ("tools/freespace.py", True),
            ("cli/tests/conftest.py", True),
            ("cli/src/epm2mod/camtether.py", False),
            ("cli/tests/integration/test_serve.py", False),
            ("cli/src/epm2mod/serve.py", False),
        ]:
            with self.subTest(path=path):
                self.assertEqual(bool(pattern.match(path)), firmware)


if __name__ == "__main__":
    unittest.main()
