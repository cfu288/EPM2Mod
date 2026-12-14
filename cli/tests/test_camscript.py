"""Tests of the camera scripts: the source form, the compiled file and its stamp, the two guards, the verdict of a
run (``epm2mod.camscript``, ``epm2mod.scriptlab``) and the command ``epm2mod script``.

The emulator runs of ``script check`` are not unit tests: docs/dev/camera-scripts.md has the check of the committed
tests. The keeping of the destructive screens per image is tested here with a stand-in for the emulator runs.
"""

import contextlib
import io
import json
import struct
import tempfile
import unittest
from pathlib import Path
from typing import Any

from epm2mod import camscript as S
from epm2mod import camshell, cli, scriptlab
from epm2mod.builds import description_path, load_description
from epm2mod.paths import RepoPaths

ROOT = Path(__file__).resolve().parents[2]
PATHS = RepoPaths(ROOT)
TESTS = ROOT / "gen" / "card-runner" / "tests"
TABLES = json.loads(PATHS.location("script_tables").read_text(encoding="utf-8"))
FORM = S.Format.load(TABLES)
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


def test_of(lines: str) -> S.Test:
    """Return the test of some source lines without criteria."""
    return S.parse("pace 0.5\n" + lines, FORM)


class SourceTests(unittest.TestCase):
    """The verdict of a criterion follows its expectations and the records a run left."""

    def test_a_criterion_needs_an_expect(self) -> None:
        with self.assertRaisesRegex(S.SourceError, "no expect proves: C2"):
            S.parse("criteria C1 C2\nkey OK\nexpect state == 1 [C1]\n", FORM)

    def test_operations(self) -> None:
        t = S.parse(SRC, FORM)
        self.assertEqual([o.kind for o in t.ops], ["pace", "key", "key", "set", "get"])
        self.assertEqual(
            [S.op_text(o, FORM) for o in t.ops][1:4],
            ["key MENU", "key OK", "set 111 100"],
        )

    def test_verdicts(self) -> None:
        t = S.parse(SRC, FORM)
        ev = {"event": "myset_mode", "args": {"mode": {"raw": "0x35", "dial": 53}}}
        full = S.Run(
            results={
                1: S.Result(state=0x5100),
                2: S.Result(state=0x5701),
                3: S.Result(state=0x5100),
                4: S.Result(state=0x5100, value=100),
            },
            end_state=0x5100,
            status=0,
            events={2: [ev]},
        )
        self.assertEqual(S.verdicts(t, full)[1], {"C1": S.PASS, "C2": S.PASS})
        self.assertTrue(S.passed(t, full))
        full.results[4].value = 2
        self.assertEqual(S.verdicts(t, full)[1], {"C1": S.PASS, "C2": S.FAIL})
        self.assertFalse(S.passed(t, full))
        cut = S.Run(
            results={
                1: S.Result(state=0x5100),
                2: S.Result(state=0x5701),
                3: S.Result(state=0x5100),
            }
        )
        self.assertEqual(S.verdicts(t, cut)[1], {"C1": S.PASS, "C2": S.NONE})
        self.assertFalse(S.passed(t, cut))
        self.assertIn(
            "cut short after operation 3 (set 111 100)", S.report(t, cut, FORM)
        )

    def test_camera_only(self) -> None:
        # the emulator check leaves out an expectation marked `camera`
        t = S.parse(SRC, FORM)
        self.assertEqual(len(S.verdicts(t, S.Run(), camera=False)[0]), 2)


class CompileTests(unittest.TestCase):
    """A source compiles to the bytes the firmware's runner reads, and back."""

    def test_bytes(self) -> None:
        t = test_of(
            "key MENU OK\nwait 1.5\nset 111 100\nset 363 1 current\nget 111\nshell help\ndown HALF\n"
        )
        data, at = S.compile_test(t, 0x1234, FORM)
        ops = bytes(
            [
                0x31,
                0xF4,
                0x01,
                5,
                0,
                0x30,
                0xDC,
                0x05,
                0x32,
                111,
                0,
                100,
                0,
                0x33,
                0x6B,
                1,
                1,
                0,
                0x34,
                111,
                0,
            ]
        )
        ops += bytes([0x84]) + b"help" + bytes([0x80 | 17]) + b"ui key skey 256 0"
        self.assertEqual(data[12:], ops)
        self.assertEqual(data[:4], b"EPC\x02")
        self.assertEqual(struct.unpack_from("<HH", data, 8), (len(ops), len(t.ops)))
        self.assertEqual(
            struct.unpack_from("<I", data, 4)[0], S.stamp(data[8:], 0x1234)
        )
        self.assertEqual((at[12], at[15]), (0, 1))

    def test_stamp(self) -> None:
        self.assertEqual(S.stamp(b"", 7), 7)
        self.assertEqual(S.stamp(b"\x01\x02", 1), (1 * 33 + 1) * 33 + 2)
        self.assertNotEqual(S.stamp(b"abc", 1), S.stamp(b"abc", 2))
        self.assertNotEqual(S.stamp(b"abc", 1), S.stamp(b"abd", 1))

    def test_round_trip(self) -> None:
        # the decoded file gives the source's operations again (the shutter halves as their shell lines)
        for name in (
            "smoke.src",
            "myset40.src",
            "myset-panel-4.src",
            "myset-panel-6.src",
        ):
            t = S.parse((TESTS / name).read_text(), FORM)
            data, at = S.compile_test(t, 1, FORM)
            got = S.decode(data, FORM)
            self.assertEqual([a for a, _ in got], sorted(at))
            for (_, op), want in zip(got, t.ops):
                lines = S.shell_lines(want, FORM)
                text = (
                    "shell " + lines[0]
                    if want.kind in ("down", "up")
                    else S.op_text(want, FORM)
                )
                self.assertEqual(S.op_text(op, FORM), text)
            self.assertLessEqual(len(data), FORM.size_max)

    def test_limits(self) -> None:
        with self.assertRaisesRegex(S.SourceError, "the camera reads 2048"):
            S.compile_test(test_of("shell echo %s\n" % ("a" * 100) * 25), 1, FORM)
        with self.assertRaisesRegex(
            S.SourceError, "starts with an operation that leaves a record"
        ):
            S.compile_test(test_of('step "s"\nwait 1\n'), 1, FORM)
        with self.assertRaisesRegex(S.SourceError, "shutter halves"):
            S.compile_test(test_of("key HALF\n"), 1, FORM)
        for data in (
            b"",
            b"EPC\x02",
            b"EPC\x02" + bytes(8) + b"\x00",
            b"EPC\x02" + bytes(4) + b"\x01\x00\x01\x00\x20",
        ):
            with self.assertRaises(S.SourceError):
                S.decode(data, FORM)

    def test_the_staged_script_of_the_camera_run(self) -> None:
        # each test compiles, for its build's Disable IBIS variant, to the file that ran on the camera
        # (runner-2 on 2026-12-08, myset-panel-4 and myset-panel-6 on 2026-12-09)
        import hashlib

        for build, source, sha256 in (
            (
                "runner-2",
                "myset40.src",
                "bc70427aeafb2ba41b0581209179699f9323d6d6662b695142af30ba67bc324d",
            ),
            (
                "myset-panel-4",
                "myset-panel-4.src",
                "88926b223c7e5513f0c46840bbd4c6a5516572ab8595740fbbbc24d031dfbca7",
            ),
            (
                "myset-panel-6",
                "myset-panel-6.src",
                "3bfbd72efd154f7c2c614f55e0ae930a5f38b4acb3d49e674589da97b4669376",
            ),
        ):
            description = load_description(description_path(PATHS, build))
            text = (
                (TESTS / source)
                .read_text()
                .replace("build    runner-2\n", f"build    {build}\n")
            )
            t = S.parse(text, FORM)
            data, _ = S.compile_test(
                t, scriptlab.stamp_seed(PATHS, description, True), FORM
            )
            self.assertEqual(hashlib.sha256(data).hexdigest(), sha256, build)
            other, _ = S.compile_test(
                t, scriptlab.stamp_seed(PATHS, description, False), FORM
            )
            self.assertNotEqual(
                data[4:8], other[4:8]
            )  # the build's own stamp differs from its variant's

    def test_a_spec_after_the_runner_keeps_its_stamp(self) -> None:
        # myset-panel-7 is myset-panel-6 with a text fix after the runner spec: the same runner and the same stamp
        six, seven = (
            load_description(description_path(PATHS, b))
            for b in ("myset-panel-6", "myset-panel-7")
        )
        self.assertNotEqual(seven.specs[-1], six.specs[-1])
        for variant in (True, False):
            self.assertEqual(
                scriptlab.stamp_seed(PATHS, seven, variant),
                scriptlab.stamp_seed(PATHS, six, variant),
            )


class GuardTests(unittest.TestCase):
    """The computer's guard validates; the camera's deny-list is inside what the guard refuses."""

    def setUp(self) -> None:
        self.data = json.loads(PATHS.cam_allow.read_text())
        self.allow = camshell.AllowList.load(self.data)
        self.deny_raw = json.loads(PATHS.location("script_deny").read_text())
        self.deny = scriptlab.deny_prefixes(self.deny_raw)

    def check(self, t: S.Test) -> list[str]:
        """Return the refusals of the static check, with a lab that holds only what that check reads."""
        lab: Any = type(
            "Lab", (), {"guard": self.allow, "deny": self.deny, "form": FORM}
        )()
        return scriptlab.static_check(t, lab)

    def test_the_committed_tests_pass(self) -> None:
        for name in (
            "smoke.src",
            "myset40.src",
            "myset-panel-4.src",
            "myset-panel-6.src",
        ):
            self.assertEqual(
                self.check(S.parse((TESTS / name).read_text(), FORM)), [], name
            )

    def test_refusals(self) -> None:
        for line, why in (
            ("shell flash dump 0", "never-send"),
            ("shell sdk api F07 2", "never-send"),
            ("shell mec info x", "not in the allow-list"),
            ("set 216 0", "not in the allow-list"),
            ("set 111 3", "neither seen in the lab"),
            ("set 448 2", "arm another run"),
            ("shell app Set_CameraInfo 448 0", "arm another run"),
        ):
            bad = self.check(test_of(line + "\n"))
            self.assertTrue(bad and why in bad[0], (line, bad))

    def test_playback_only_after_camera_only(self) -> None:
        """The playback key passes after the `camera-only` line, is refused before it, and the marker is once."""
        press = "shell ui key skey 135 0\nshell ui key skey 135 1\n"
        self.assertTrue(self.check(test_of('step "a"\n' + press)))
        after = test_of(
            'step "a"\nwait 1\nstep "b"\ncamera-only "playback"\n'
            + press
            + "expect ret == 0\n"
        )
        self.assertEqual(self.check(after), [])
        self.assertTrue(all(e.camera for e in after.expects))
        before = test_of(
            'step "a"\n' + press + 'step "b"\ncamera-only "playback"\nwait 1\n'
        )
        self.assertTrue(self.check(before))
        for wrong in (
            'step "a"\nwait 1\ncamera-only "x"\n',
            'camera-only "x"\n',
            'step "a"\ncamera-only "x"\nstep "b"\ncamera-only "y"\n',
        ):
            with self.assertRaises(S.SourceError):
                test_of(wrong)

    def test_guard_refuses_every_deny_entry(self) -> None:
        self.assertEqual(len(self.deny), 23)
        for prefix in self.deny:
            for tail in ("", " 1", "x", " a b"):
                self.assertIsNotNone(
                    camshell.Guard(self.allow).check(prefix + tail), prefix + tail
                )
        sent = ["sdk api " + q for q in self.data["sdk_queries"]]
        sent += [e["line"].split("<")[0] for e in self.data["lines"]]
        sent += [
            e["example"].split("\n")[0][2:]
            for e in self.data["lines"]
            if e.get("example", "").startswith("> ")
        ]
        for line in sent:
            self.assertFalse([p for p in self.deny if line.startswith(p)], line)

    def test_deny_tables_fit_the_budget(self) -> None:
        # the two tables are {length, characters} entries: 126 B with the entry `sdk api ` and the end marks
        d = self.deny_raw
        one = sum(1 + len(e["prefix"]) for e in d["shell"]) + 1 + len("sdk api ") + 1
        two = sum(1 + len(e["prefix"]) for e in d["sdk_api"]) + 1
        self.assertEqual(one + two, 126)


def record(name: str, **args: object) -> dict[str, Any]:
    """Return a decoded log record."""
    return {"event": name, "args": args, "time_us": 0, "seq": 0, "session": 1}


class RecordTests(unittest.TestCase):
    """The reader turns the runner's records into results per operation."""

    def test_run_of(self) -> None:
        t = S.parse(
            'criteria C\nstep "one"\nkey OK\nexpect get 111 == 100 [C]\nshell help\nexpect answer /^ab/ [C]\n',
            FORM,
        )
        _, at = S.compile_test(t, 1, FORM)
        off = {i: o for o, i in at.items()}
        events = [
            record("boot"),
            record("cmd_start", size=30, stamp="0x1"),
            record("cmd_op", op={"raw": hex(off[0])}, at={"raw": "0x03095701"}),
            record("gui_state", state="0x5100"),
            record(
                "cmd_op", op={"raw": hex(off[1] | 0x34 << 16)}, at={"raw": "0x00005100"}
            ),
            record("cmd_val", op={"raw": hex(off[1])}, value=100),
            record(
                "cmd_op", op={"raw": hex(off[2] | 0x80 << 16)}, at={"raw": "0x00005100"}
            ),
            record("cmd_val", op={"raw": hex(off[2] | 3 << 16)}, value=-1),
            record("cmd_data", text0="0x0A636261", text4="0x00000000"),
            record("cmd_end", end={"raw": "0x00000000"}, state="0x5100"),
        ]
        last = S.last_run(events, FORM)
        self.assertEqual(last[0]["event"], "cmd_start")
        run = S.run_of(t, last, at, FORM)
        self.assertEqual(
            (run.results[0].state, run.results[0].cursor), (0x5701, 0x0309)
        )
        self.assertEqual(run.results[1].value, 100)
        self.assertEqual((run.results[2].ret, run.results[2].answer), (-1, "abc"))
        self.assertEqual((run.status, run.end_state, run.stamp), (0, 0x5100, 1))
        self.assertEqual([e["event"] for e in run.events[1]], ["gui_state"])
        self.assertTrue(S.passed(t, run))
        cut = S.run_of(t, events[1:5], at, FORM)
        self.assertIsNone(cut.status)
        self.assertEqual(S.verdicts(t, cut)[1], {"C": S.NONE})
        with self.assertRaisesRegex(S.SourceError, "no start record"):
            S.last_run([record("boot")], FORM)


class TableTests(unittest.TestCase):
    """One table file serves the firmware generator and the command."""

    def test_the_generator_reads_the_table_file(self) -> None:
        text = (ROOT / "gen" / "card-runner" / "mkspec.py").read_text(encoding="utf-8")
        self.assertIn('"data", "cam", "script.json"', text)
        asm = (ROOT / "gen" / "card-runner" / "runner.s").read_text(encoding="utf-8")
        code = asm.split("# ---------", 1)[1]
        for literal in (
            "0x30,d2",
            "0x34,d2",
            "0x80,d2",
        ):  # the operation codes are filled in, not written twice
            self.assertNotIn(literal, code)

    def test_the_lab_walks_use_the_format_keys(self) -> None:
        for walk in ("arm", "debug_log_on", "history", "mode_m"):
            self.assertLessEqual(set(TABLES["lab"][walk].split()), set(FORM.names))


class CommandTests(unittest.TestCase):
    """``epm2mod script show`` and ``read`` (``check`` and ``stage`` need the emulator)."""

    def run_cli(self, *args: str) -> tuple[int, str]:
        """Run the command line in the repository and return its exit status and what it printed."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            status = cli.main(["--project", str(ROOT), *args])
        return status, out.getvalue()

    def test_show(self) -> None:
        t = S.parse((TESTS / "smoke.src").read_text(), FORM)
        data, _ = S.compile_test(t, 1, FORM)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "EPM2CMD.BIN")
            path.write_bytes(data)
            status, text = self.run_cli("script", "show", str(path))
            self.assertEqual(status, 0)
            self.assertEqual(
                text.splitlines()[:2], ["  12  pace 0.6", "  15  key MENU"]
            )
            path.write_bytes(b"not a script")
            self.assertEqual(self.run_cli("script", "show", str(path))[0], 7)

    def test_read_of_a_log_without_a_run(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder, "EPM2LOG.BIN")
            log.write_bytes(b"")
            status, _ = self.run_cli(
                "script",
                "read",
                str(log),
                str(TESTS / "smoke.src"),
                "--build",
                "runner-2",
            )
            self.assertEqual(status, 7)
            status, _ = self.run_cli(
                "script",
                "read",
                str(log),
                str(TESTS / "smoke.src"),
                "--build",
                "iso-low-4",
            )
            self.assertEqual(status, 7)  # a build without the card runner


class HistoryStartTests(unittest.TestCase):
    """The history start writes the remembered values of the owner's camera before its walk."""

    def test_the_start_script_writes_then_walks(self) -> None:
        sets = TABLES["lab"]["history_sets"]
        self.assertIn([527, 1], sets)
        walk = str(TABLES["lab"]["history"])
        lab: Any = type(
            "Lab",
            (),
            {
                "form": FORM,
                "seed": 0,
                "walk": lambda self, name: str(TABLES["lab"][name]).split(),
            },
        )()
        text = 'test start\npace 0.6\nstep "the start"\n'
        text += "".join(f"  set {i} {v}\n" for i, v in sets) + f"  key {walk}\n"
        t = S.parse(text, FORM)
        self.assertEqual(
            [o.kind for o in t.ops if o.kind == "set"], ["set"] * len(sets)
        )
        self.assertEqual(
            scriptlab.history_script(lab, "history", sets),
            S.compile_test(t, 0, FORM)[0],
        )


class DestructiveScreenTests(unittest.TestCase):
    """The destructive screens are made once per image and walks, and a walk that reaches no new screen is refused."""

    def test_made_once_per_image(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            (work / "image.BIN").write_bytes(b"one")
            (work / "helper.mjs").write_bytes(b"helper")
            lab: Any = type(
                "Lab",
                (),
                {
                    "image": work / "image.BIN",
                    "helper": work / "helper.mjs",
                    "states": work / "state",
                    "screens": {
                        "walks": [{"name": "Format", "keys": "MENU", "back": 1}]
                    },
                },
            )()
            made: list[bytes] = []

            def walks(lab: Any, walks: Any, work: Path) -> list[dict[str, str]]:
                made.append(lab.image.read_bytes())
                return [
                    {"name": "Format", "hash": "h-" + lab.image.read_bytes().decode()}
                ]

            real = scriptlab.screen_hashes
            scriptlab.screen_hashes = walks  # type: ignore[assignment]
            try:
                first = scriptlab.destructive_screens(lab, work)
                again = scriptlab.destructive_screens(lab, work)
                (work / "image.BIN").write_bytes(b"two")
                other = scriptlab.destructive_screens(lab, work)
            finally:
                scriptlab.screen_hashes = real  # type: ignore[assignment]
            self.assertEqual(first, again)
            self.assertEqual(made, [b"one", b"two"])
            self.assertEqual(other, [{"name": "Format", "hash": "h-two"}])


if __name__ == "__main__":
    unittest.main()
