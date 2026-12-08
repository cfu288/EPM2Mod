"""Tests of gen/card-runner/allow.py: the card runner's allow-list in the firmware against `epm2mod cam`'s guard.

The camera's table is compiled from data/cam/allow.json and camshell.NEVER. The model reads the compiled bytes as the
firmware does (runner.s CHECK); the lab run of experiments/2026-12-07-card-runner compares the firmware with it.
"""

import importlib.util
import json
import unittest
from pathlib import Path
from types import ModuleType

from epm2mod import camshell, eventlog

ROOT = Path(__file__).resolve().parents[2]


def load(path: Path = ROOT / "gen" / "card-runner" / "allow.py") -> ModuleType:
    """Import a module from its file (gen/ and experiments/ are not packages)."""
    spec = importlib.util.spec_from_file_location("card_runner_" + path.stem, path)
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

    def test_camera_accepts_the_usb_lines_minus_runner_never(self) -> None:
        """The lines the camera runs are the lines a new USB guard sends, minus RUNNER_NEVER."""
        verdicts = self.verdicts()
        camera = {line for line, code, _ in verdicts if code == 0}
        usb = {line for line, _, why in verdicts if why is None}
        self.assertEqual(camera, {line for line in usb if not A.refused(line)})
        self.assertGreater(len(camera), 90)

    def test_navigation_keys_by_evstat(self) -> None:
        """A run presses the shutter halves and Fn by `ui key skey` or `app evstat`, and the navigation keys by
        `app evstat` (press and release words); the movie key and the other routes of the navigation keys are
        refused."""
        for line in ("ui key skey 256 0", "ui key skey 257 1", "ui key skey 11 0", "app key zd", "app evstat 2000100",
                     "app evstat 2000089", "app evstat 2010089", "app evstat 2000004", "app evstat 2011205",
                     "app evstat 2000008", "app evstat 2010005"):
            self.assertEqual(A.check(self.tab, self.never, line)[0], 0, line)
        for line in ("app key m", "app key o", "ui key okey", "ui key skey 4 0", "ui key skey 137 1",
                     "ui key skey 4617 0", "app evstat 2001209", "app evstat 2011209"):
            self.assertIsNone(camshell.Guard(self.allow).check(line), line)
            self.assertEqual(A.check(self.tab, self.never, line)[0], 2, line)

    def test_a_run_cannot_arm_the_next_run(self) -> None:
        """`epm2mod cam` may write the runner's row (448) to arm a run; the camera's table leaves the row out."""
        for line in ("app Set_CameraInfo 448 0", "app Set_CameraUserInfo 448 0"):
            self.assertIsNone(camshell.Guard(self.allow).check(line), line)
            self.assertEqual(A.check(self.tab, self.never, line)[0], 2, line)
        self.assertEqual(A.check(self.tab, self.never, "app Set_CameraInfo 406 1")[0], 0)

    def test_magnify_is_never_sent(self) -> None:
        """A magnify line is refused by both, also before any playback line."""
        for zoom in ("app key zu", "ui key skey 10 0", "ui key skey 10 1", "app evstat 200000a", "app evstat 201000a"):
            self.assertEqual(A.check(self.tab, self.never, zoom)[0], 1, zoom)
            self.assertIsNotNone(camshell.Guard(self.allow).check(zoom), zoom)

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
        self.assertEqual(A.check(self.tab, self.never, "lens data lens 255")[0], 2)
        self.assertEqual(A.check(self.tab, self.never, "app Set_CameraInfo 6 01536")[0], 2)


class CardRunnerExpandTests(unittest.TestCase):
    """A NEVER rule the runner cannot turn into literal prefixes stops the generator."""

    def test_top_level_bar_and_later_caret(self) -> None:
        """A top-level `|` or a `^` after the first would become a literal character."""
        for rule in ("^a|^b", "^a^b"):
            with self.assertRaises(AssertionError, msg=rule):
                A.expand(rule)
        self.assertEqual(A.expand("^(a|b) c"), ["a c", "b c"])


class CardRunnerEventTests(unittest.TestCase):
    """The runner's events decode as the firmware writes their arguments (runner.s, CARDERR and cmd_end)."""

    def setUp(self) -> None:
        """Load the dictionary named in data/specs/card-runner.json."""
        spec = json.loads((ROOT / "data" / "specs" / "card-runner.json").read_text())
        raw = json.loads((ROOT / "data" / "logdict" / f"events-{spec['_build_id']}.json").read_text())
        self.events = {e.name: e for e in eventlog.load_dictionary(raw).events.values()}

    def args(self, name: str, arg0: int, arg1: int) -> dict[str, object]:
        """Return the decoded arguments of a record (d1 = arg0, a0 = arg1 of log_put)."""
        a, b = self.events[name].args
        return {a.name: a.value(arg0), b.name: b.value(arg1)}

    def test_cmd_card(self) -> None:
        """CARDERR passes what in d1 (arg0) and the value in a0 (arg1)."""
        self.assertEqual(self.args("cmd_card", 1, 0), {"what": 1, "value": "0x00000000"})

    def test_cmd_end(self) -> None:
        """cmd_end's second argument holds the bytes written and, in bit 24, a cut log."""
        log = self.args("cmd_end", 0x00020016, 0x01005000)["log"]
        self.assertEqual((log["bytes"], log["cut"]), (20480, 1))  # type: ignore[index]


class ReadRunTests(unittest.TestCase):
    """The reader of a run (experiments/2026-12-07-card-runner/scripts/read_run.py)."""

    def test_counts_not_compared_in_a_cut_log(self) -> None:
        """A cut log skips the count check, also when the refused count differs."""
        r = load(ROOT / "experiments" / "2026-12-07-card-runner" / "scripts" / "read_run.py")
        want = [("run", "x"), ("refused", "y", 2, 2)]
        self.assertFalse(r.counts_differ(True, want, 0, 0))
        self.assertTrue(r.counts_differ(False, want, 1, 0))
        self.assertFalse(r.counts_differ(False, want, 1, 1))


if __name__ == "__main__":
    unittest.main()
