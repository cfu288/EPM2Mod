"""Tests of gen/card-runner/source.py: a test source, its expectations and the verdict per criterion."""

import importlib.util
import sys
import unittest
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]


def load(name: str) -> ModuleType:
    """Import a module of gen/card-runner from its file (gen/ is not a package)."""
    path = ROOT / "gen" / "card-runner" / (name + ".py")
    spec = importlib.util.spec_from_file_location("card_runner_" + name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


S = load("source")
SRC = """
test t
criteria C1 C2
pace 0.5
step "one"
  key MENU OK
  expect state == 0x5100 [C1]
step "two"
  set 111 100
  expect get 111 == 100 [C2]
  expect event myset_mode mode.dial == 53 [C2] camera
"""


class SourceTests(unittest.TestCase):
    """The verdict of a criterion follows its expectations and the records a run left."""

    def test_a_criterion_needs_an_expect(self) -> None:
        """A criterion that no expect proves stops the compile."""
        with self.assertRaisesRegex(S.SourceError, "no expect proves: C2"):
            S.parse("criteria C1 C2\nkey OK\nexpect state == 1 [C1]\n")

    def test_operations(self) -> None:
        """Keys become one operation each; `expect get` adds its get."""
        t = S.parse(SRC)
        self.assertEqual([o.kind for o in t.ops], ["pace", "key", "key", "set", "get"])
        self.assertEqual([S.op_text(o) for o in t.ops][1:4], ["key MENU", "key OK", "set 111 100"])

    def test_verdicts(self) -> None:
        """PASS with the records, FAIL on another value, NO RECORD for what a cut run did not reach."""
        t = S.parse(SRC)
        ev = {"event": "myset_mode", "args": {"mode": {"raw": "0x35", "dial": 53}}}
        full = S.Run(results={1: S.Result(state=0x5100), 2: S.Result(state=0x5701), 3: S.Result(state=0x5100),
                              4: S.Result(state=0x5100, value=100)}, end_state=0x5100, status=0, events={2: [ev]})
        self.assertEqual(S.verdicts(t, full)[1], {"C1": S.PASS, "C2": S.PASS})
        self.assertEqual(S.report(t, full)[1], 0)
        full.results[4].value = 2
        self.assertEqual(S.verdicts(t, full)[1], {"C1": S.PASS, "C2": S.FAIL})
        cut = S.Run(results={1: S.Result(state=0x5100), 2: S.Result(state=0x5701), 3: S.Result(state=0x5100)})
        self.assertEqual(S.verdicts(t, cut)[1], {"C1": S.PASS, "C2": S.NONE})
        text, status = S.report(t, cut)
        self.assertEqual(status, 1)
        self.assertIn("cut short after operation 3 (set 111 100)", text)

    def test_camera_only(self) -> None:
        """The emulator check leaves out an expectation marked `camera`."""
        t = S.parse(SRC)
        self.assertEqual(len(S.verdicts(t, S.Run(), camera=False)[0]), 2)


if __name__ == "__main__":
    unittest.main()
