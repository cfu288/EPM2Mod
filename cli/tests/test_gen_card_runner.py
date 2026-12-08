"""Tests of gen/card-runner/script.py: the compiled script, its stamp and the two guards of a card runner script.

The computer validates a script with `epm2mod cam`'s guard; the camera holds a short deny-list (deny.json). The
firmware side is checked in the emulator (experiments/2026-12-08-runner-2/NOTES.md).
"""

import importlib.util
import json
import re
import struct
import sys
import unittest
from pathlib import Path
from types import ModuleType

from epm2mod import camshell

ROOT = Path(__file__).resolve().parents[2]
GEN = ROOT / "gen" / "card-runner"
TESTS = ROOT / "experiments" / "2026-12-08-runner-2" / "scripts"


def load(name: str) -> ModuleType:
    """Import a module of gen/card-runner from its file (gen/ is not a package)."""
    sys.path.insert(0, str(GEN))
    spec = importlib.util.spec_from_file_location("card_runner_" + name, GEN / (name + ".py"))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


X = load("script")
S = X.S


def test_of(lines: str) -> object:
    """Return the test of some source lines without criteria."""
    return S.parse("pace 0.5\n" + lines)


class CompileTests(unittest.TestCase):
    """A source compiles to the bytes runner.s reads, and back."""

    def test_bytes(self) -> None:
        """One byte per key, short operations, a shell line with its length; the header carries the stamp."""
        t = test_of("key MENU OK\nwait 1.5\nset 111 100\nset 363 1 current\nget 111\nshell help\ndown HALF\n")
        data, at = X.compile_test(t, 0x1234)
        ops = bytes([0x31, 0xF4, 0x01, 5, 0, 0x30, 0xDC, 0x05, 0x32, 111, 0, 100, 0, 0x33, 0x6B, 1, 1, 0, 0x34, 111, 0])
        ops += bytes([0x84]) + b"help" + bytes([0x80 | 17]) + b"ui key skey 256 0"
        self.assertEqual(data[12:], ops)
        self.assertEqual(data[:4], b"EPC\x02")
        self.assertEqual(struct.unpack_from("<HH", data, 8), (len(ops), len(t.ops)))
        self.assertEqual(struct.unpack_from("<I", data, 4)[0], X.stamp(data[8:], 0x1234))
        self.assertEqual(at[12], 0)
        self.assertEqual(at[15], 1)

    def test_stamp(self) -> None:
        """The stamp is h = h * 33 + byte from the build's start value: another build or byte gives another."""
        self.assertEqual(X.stamp(b"", 7), 7)
        self.assertEqual(X.stamp(b"\x01\x02", 1), (1 * 33 + 1) * 33 + 2)
        self.assertNotEqual(X.stamp(b"abc", 1), X.stamp(b"abc", 2))
        self.assertNotEqual(X.stamp(b"abc", 1), X.stamp(b"abd", 1))

    def test_round_trip(self) -> None:
        """`show` gives the source's operations again (the shutter halves as their shell lines)."""
        for name in ("smoke.src", "myset40.src"):
            t = S.parse((TESTS / name).read_text())
            data, at = X.compile_test(t, 1)
            got = X.decode(data)
            self.assertEqual([a for a, _ in got], sorted(at))
            for (_, op), want in zip(got, t.ops):
                lines = X.shell_lines(want)
                text = "shell " + lines[0] if want.kind in ("down", "up") else S.op_text(want)
                self.assertEqual(S.op_text(op), text)
            self.assertLessEqual(len(data), X.SIZE_MAX)

    def test_limits(self) -> None:
        """A file over 2,048 B, a step that starts with a wait and a key the runner has no byte for are refused."""
        with self.assertRaisesRegex(S.SourceError, "the camera reads 2048"):
            X.compile_test(test_of("shell echo %s\n" % ("a" * 100) * 25), 1)
        with self.assertRaisesRegex(S.SourceError, "starts with an operation that leaves a record"):
            X.compile_test(test_of('step "s"\nwait 1\n'), 1)
        with self.assertRaisesRegex(S.SourceError, "shutter halves"):
            X.compile_test(test_of("key HALF\n"), 1)

    def test_key_table(self) -> None:
        """The key bytes are the order of runner.s's key table (mkspec.py KEYS)."""
        m = re.search(r"^KEYS = \(([^)]*)\)", (GEN / "mkspec.py").read_text(), re.M)
        assert m is not None
        self.assertEqual([int(x, 0) for x in m[1].split(",")], X.KEY_OPS)


class GuardTests(unittest.TestCase):
    """The computer's guard validates; the camera's deny-list is inside what the guard refuses."""

    def setUp(self) -> None:
        """Load the allow-list and the deny-list."""
        self.data = json.loads((ROOT / "data" / "cam" / "allow.json").read_text())
        self.allow = camshell.AllowList.load(self.data)
        self.deny = X.deny_prefixes()

    def test_the_committed_tests_pass(self) -> None:
        """The staged tests pass the guard."""
        for name in ("smoke.src", "myset40.src"):
            self.assertEqual(X.static_check(S.parse((TESTS / name).read_text())), [], name)

    def test_refusals(self) -> None:
        """A never-send line, a line outside the allow-list and a setting value the lab did not validate are refused."""
        for line, why in (
            ("shell flash dump 0", "never-send"),
            ("shell sdk api F07 2", "never-send"),
            ("shell mec info x", "not in the allow-list"),
            ("set 216 0", "not in the allow-list"),
            ("set 111 3", "neither seen in the lab"),
            ("set 448 2", "arm another run"),
            ("shell app Set_CameraInfo 448 0", "arm another run"),
        ):
            bad = X.static_check(test_of(line + "\n"))
            self.assertTrue(bad and why in bad[0], (line, bad))

    def test_guard_refuses_every_deny_entry(self) -> None:
        """No line the guard lets through starts with an entry of the camera's deny-list."""
        self.assertEqual(len(self.deny), 23)
        for prefix in self.deny:
            for tail in ("", " 1", "x", " a b"):
                self.assertIsNotNone(camshell.Guard(self.allow).check(prefix + tail), prefix + tail)
        sent = ["sdk api " + q for q in self.data["sdk_queries"]]
        sent += [e["line"].split("<")[0] for e in self.data["lines"]]
        sent += [e["example"].split("\n")[0][2:] for e in self.data["lines"] if e.get("example", "").startswith("> ")]
        for line in sent:
            self.assertFalse([p for p in self.deny if line.startswith(p)], line)

    def test_deny_tables_fit_the_budget(self) -> None:
        """The two tables are {length, characters} entries: 126 B with the entry `sdk api ` and the end marks."""
        d = json.loads((GEN / "deny.json").read_text())
        one = sum(1 + len(e["prefix"]) for e in d["shell"]) + 1 + len("sdk api ") + 1
        two = sum(1 + len(e["prefix"]) for e in d["sdk_api"]) + 1
        self.assertEqual(one + two, 126)


class RecordTests(unittest.TestCase):
    """The reader turns the runner's records into results per operation."""

    def test_run_of(self) -> None:
        """A get's value, a shell line's answer from its data records, the end, and the events of a step."""
        t = S.parse('criteria C\nstep "one"\nkey OK\nexpect get 111 == 100 [C]\nshell help\nexpect answer /^ab/ [C]\n')
        _, at = X.compile_test(t, 1)
        off = {i: o for o, i in at.items()}

        def ev(name: str, **args: object) -> dict[str, object]:
            return {"event": name, "args": args, "time_us": 0, "seq": 0}

        events = [
            ev("cmd_start", size=30, stamp="0x1"),
            ev("cmd_op", op={"raw": hex(off[0])}, at={"raw": "0x03095701"}),
            ev("gui_state", state="0x5100"),
            ev("cmd_op", op={"raw": hex(off[1] | 0x34 << 16)}, at={"raw": "0x00005100"}),
            ev("cmd_val", op={"raw": hex(off[1])}, value=100),
            ev("cmd_op", op={"raw": hex(off[2] | 0x80 << 16)}, at={"raw": "0x00005100"}),
            ev("cmd_val", op={"raw": hex(off[2] | 3 << 16)}, value=-1),
            ev("cmd_data", text0="0x0A636261", text4="0x00000000"),
            ev("cmd_end", end={"raw": "0x00000000"}, state="0x5100"),
        ]
        run = X.run_of(t, events, at)
        self.assertEqual((run.results[0].state, run.results[0].cursor), (0x5701, 0x0309))
        self.assertEqual(run.results[1].value, 100)
        self.assertEqual((run.results[2].ret, run.results[2].answer), (-1, "abc"))
        self.assertEqual((run.status, run.end_state), (0, 0x5100))
        self.assertEqual([e["event"] for e in run.events[1]], ["gui_state"])
        self.assertEqual(S.report(t, run)[1], 0)
        cut = X.run_of(t, events[:4], at)
        self.assertIsNone(cut.status)
        self.assertEqual(S.verdicts(t, cut)[1], {"C": S.NONE})


if __name__ == "__main__":
    unittest.main()
