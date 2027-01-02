"""The scope step of the firmware workflow sends every change to the tests that need it.

The ``cli`` scope runs no emulator test. The scope step of ``.github/workflows/firmware.yml`` picks ``cli`` unless a
changed path matches its firmware pattern or a changed test says that it runs in the emulator, so a test that both miss runs
in no pull request check when only that test changed. ``tests/integration/test_hookcheck.py`` was missed until this check.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest

from support import ROOT

WORKFLOW = ROOT / ".github" / "workflows" / "firmware.yml"


def firmware_pattern() -> re.Pattern[str]:
    """Return the pattern the workflow's scope step matches a changed path against to pick the firmware checks."""
    for line in WORKFLOW.read_text().splitlines():
        found = re.search(r"grep -qE '([^']+)'", line)
        if found:
            return re.compile(found.group(1))
    raise AssertionError(f"{WORKFLOW.name} has no firmware pattern in its scope step")


def annotated(path: str) -> bool:
    """Whether the workflow's second test sends a changed test file to the firmware checks: by what the file says."""
    found = re.search(r"grep -E '([^']+)' \| xargs -r grep -lsE '([^']+)'", WORKFLOW.read_text())
    assert found, f"{WORKFLOW.name} does not look for the emulator's mark in the changed tests"
    return bool(re.search(found[1], path) and re.search(found[2], (ROOT / path).read_text()))


def emulator_tests() -> set[str]:
    """The test files with a test for the emulator, as pytest collects them, from the top of the repository."""
    command = [sys.executable, "-m", "pytest", "--on", "emulator", "--starts", "all", "--collect-only", "-q"]
    out = subprocess.run([*command, "-p", "no:cacheprovider"], cwd=ROOT / "cli", capture_output=True, text=True)
    assert out.returncode == 0, out.stdout[-2000:] + out.stderr[-2000:]
    return {f"cli/{line.split('::')[0]}" for line in out.stdout.splitlines() if "::" in line}


class Scope(unittest.TestCase):
    """The workflow's firmware pattern, against the emulator tests and against sample paths."""

    def test_every_emulator_test_selects_firmware(self) -> None:
        pattern, found = firmware_pattern(), emulator_tests()
        self.assertIn("cli/tests/integration/test_hookcheck.py", found)
        self.assertIn("cli/tests/features/test_mysets.py", found)
        self.assertIn("cli/tests/integration/test_firmware_gate.py", found)
        self.assertEqual([path for path in found if not (pattern.match(path) or annotated(path))], [])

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
                self.assertEqual(bool(pattern.match(path) or path.startswith("cli/tests/") and annotated(path)), firmware)

    def test_the_jobs_of_a_firmware_change_are_every_section_of_the_checks(self) -> None:
        """A section or a share that no job runs would fail nothing."""
        script = (ROOT / "tools" / "ci.sh").read_text()
        sections = set(re.findall(r"(?:if|\|\|) runs (\w+)", script)) - {"docs", "emulator"}  # the emulator job runs the last one
        self.assertIn("tests", sections)
        for part in ("cli", "firmware"):
            found = re.search(rf"^ *{part}\) sections='(.+)' ;;$", WORKFLOW.read_text(), re.MULTILINE)
            assert found, part
            jobs = json.loads(found[1])
            shares = [job.split()[1] for job in jobs if job.startswith("tests ")]
            self.assertEqual(shares, [f"{k}/{len(shares)}" for k in range(1, len(shares) + 1)], part)
            needed = sections if part == "firmware" else sections - {"specs", "builds"}
            self.assertEqual({job.split()[0] for job in jobs}, needed, part)


if __name__ == "__main__":
    unittest.main()
