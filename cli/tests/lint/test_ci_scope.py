"""The scope step of the firmware workflow sends every check to the tests that need it.

``tools/ci.sh cli`` leaves out the integration tests that need built firmware or the emulator (its ``LAB`` list). The
scope step of ``.github/workflows/firmware.yml`` picks ``cli`` unless a changed path matches its firmware pattern, so
a test on that list that the pattern misses runs in no pull request check when only that test changed.
``tests/integration/test_hookcheck.py`` was missed until this check.
"""

from __future__ import annotations

import re
import shlex
import unittest

from support import ROOT

WORKFLOW = ROOT / ".github" / "workflows" / "firmware.yml"
CI = ROOT / "tools" / "ci.sh"


def firmware_pattern() -> re.Pattern[str]:
    """Return the pattern the workflow's scope step matches a changed path against to pick the firmware checks."""
    for line in WORKFLOW.read_text().splitlines():
        found = re.search(r"grep -qE '([^']+)'", line)
        if found:
            return re.compile(found.group(1))
    raise AssertionError(f"{WORKFLOW.name} has no firmware pattern in its scope step")


def lab_tests(which: str) -> list[str]:
    """Return the integration tests that ``tools/ci.sh`` leaves out in its ``part`` check, as paths from the top of the
    repository. ``which`` is ``cli`` or ``rest``: the script holds one list for each."""
    lines = CI.read_text().splitlines()
    if which == "cli":
        start = next(i for i, line in enumerate(lines) if line.strip() == 'if [ "$part" = cli ]; then')
    else:
        start = next(i for i, line in enumerate(lines) if line.strip() == "all_builds() {")
    for line in lines[start:]:
        found = re.match(r"\s*LAB=\((.*)\)\s*$", line)
        if found:
            return [f"cli/{path}" for path in shlex.split(found.group(1))]
    raise AssertionError(f"{CI.name} has no LAB list after its {which} part")


class Scope(unittest.TestCase):
    """The workflow's firmware pattern, against the tests the cli checks leave out and against sample paths."""

    def test_every_test_the_cli_checks_leave_out_selects_firmware(self) -> None:
        """A test the cli checks skip must select the firmware checks, which run it."""
        pattern = firmware_pattern()
        missed = [path for path in lab_tests("cli") if not pattern.match(path)]
        self.assertEqual(missed, [])

    def test_the_emulator_tests_of_the_firmware_part_are_the_same(self) -> None:
        """The two lists name the same tests, except the one the firmware part runs in its integration tier."""
        self.assertEqual(set(lab_tests("rest")), set(lab_tests("cli")) - {"cli/tests/integration/test_hookcheck.py"})

    def test_sample_paths(self) -> None:
        pattern = firmware_pattern()
        for path, firmware in [
            ("gen/common.py", True),
            ("emulator/hookcheck.py", True),
            ("data/pinned-build.json", True),
            ("data/specs/log-menu-4.json", True),
            ("tools/freespace.py", True),
            ("cli/tests/integration/test_hookcheck.py", True),
            ("cli/src/epm2mod/camtether.py", False),
            ("cli/tests/integration/test_serve.py", False),
            ("cli/src/epm2mod/serve.py", False),
        ]:
            with self.subTest(path=path):
                self.assertEqual(bool(pattern.match(path)), firmware)


if __name__ == "__main__":
    unittest.main()
