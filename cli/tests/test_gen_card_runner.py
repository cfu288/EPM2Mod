"""Tests of gen/card-runner/allow.py: the card runner's allow-list in the firmware against `epm2mod cam`'s guard.

The camera's table is compiled from data/cam/allow.json and camshell.NEVER. The model reads the compiled bytes as the
firmware does (runner.s CHECK); the lab run of experiments/2026-12-07-card-runner compares the firmware with it.
"""

import importlib.util
import unittest
from pathlib import Path
from types import ModuleType

from epm2mod import camshell

ROOT = Path(__file__).resolve().parents[2]


def load() -> ModuleType:
    """Import the generator's module from its file (gen/ is not a package)."""
    path = ROOT / "gen" / "card-runner" / "allow.py"
    spec = importlib.util.spec_from_file_location("card_runner_allow", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


A = load()


class CardRunnerAllowTests(unittest.TestCase):
    """The camera allows a subset of what the USB tool allows, and refuses the never-send lines first."""

    def setUp(self) -> None:
        """Compile the table and the never-send prefixes of the current data file."""
        self.data = A.load()
        self.tab, _ = A.compile_allow(self.data)
        self.never = A.never_prefixes()
        self.allow = camshell.AllowList.load(self.data)

    def verdicts(self) -> list[tuple[str, int, str | None]]:
        """Return (line, camera code, USB guard's reason) for each shell line of the corpus."""
        out = []
        for line in A.corpus(self.data):
            if not line or line.startswith(("send ", "wait ")) or line.split(" ")[0] in A.COMPUTER_STEPS:
                continue
            code = A.check(self.tab, self.never, line)[0]
            out.append((line, code, camshell.Guard(self.allow).check(line)))
        return out

    def test_camera_allows_only_what_usb_allows(self) -> None:
        """Every line the camera runs, the USB guard sends."""
        for line, code, why in self.verdicts():
            if code == 0:
                self.assertIsNone(why, line)

    def test_camera_runs_what_usb_runs_but_the_runner_refusals(self) -> None:
        """Every line the USB guard sends, the camera runs, except the runner's own refusals."""
        for line, code, why in self.verdicts():
            if why is None and not line.startswith(A.RUNNER_NEVER):
                self.assertEqual(code, 0, line)

    def test_never_send_comes_first(self) -> None:
        """A line on camshell.NEVER is refused as never-send, whatever the allow-list says."""
        for p in A.never_prefixes():
            self.assertEqual(A.check(self.tab, self.never, p + " 1")[0], 1, p)

    def test_setting_values(self) -> None:
        """A setting write takes only the values of the allow-list."""
        self.assertEqual(A.check(self.tab, self.never, "app Set_CameraInfo 6 1536")[0], 0)
        self.assertEqual(A.check(self.tab, self.never, "app Set_CameraInfo 6 1537")[0], 3)
        self.assertEqual(A.check(self.tab, self.never, "app Set_CameraInfo 9 1")[0], 2)

    def test_steps(self) -> None:
        """send, wait and the computer's steps."""
        self.assertEqual(A.check(self.tab, self.never, "send sdk api l06")[:2], (0, "sdk api l06"))
        self.assertEqual(A.check(self.tab, self.never, "wait 1.5"), (0x100, "wait 1.5", 1500))
        self.assertEqual(A.check(self.tab, self.never, "wait 60.001")[0], 7)
        self.assertEqual(A.check(self.tab, self.never, "expect /x/")[0], 8)
        self.assertEqual(A.check(self.tab, self.never, "x" * 128)[0], 4)
        self.assertEqual(A.check(self.tab, self.never, "lens data lens 255")[0], 9)


if __name__ == "__main__":
    unittest.main()
