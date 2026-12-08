"""Tests of epm2usb.py without a camera: the allow-list, the op guard, the framing, the script runner.

    uv run python -m unittest experiments/2026-12-07-sdk-api/scripts/test_epm2usb.py
"""

import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epm2usb  # noqa: E402
from usbprobe import Wrap  # noqa: E402

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "camera-1.txt")


class Ep:
    """A fake bulk endpoint: records writes, returns queued reads."""

    def __init__(self, reads=()):
        self.written, self.reads = [], list(reads)

    def write(self, data):
        self.written.append(bytes(data))

    def read(self, n, timeout=0):
        return self.reads.pop(0)


def csw(tag):
    return b"USBS" + struct.pack("<IIB", tag, 0, 0)


class AllowList(unittest.TestCase):
    g = epm2usb.Guard(epm2usb.load_patterns())

    def test_allowed(self):
        for line in ["help", "sdk api l06", "sdk api F20 2", "sdk api M09 1", "app Get_CameraInfo 6", "app key m",
                     "app key zd", "app Set_CameraInfo 6 1536", "app Set_CameraInfo 6 0", "app Set_CameraUserInfo 6 1536", "app Set_CameraInfo 447 1",
                     "app evstat 2000100", "app evstat 2010101", "ui key skey 256 0", "ui key skey 137 1",
                     "file ls -l", "file cd /", "prm getval 0x0db1", "echo step-1",
                     "app tool getmodeinfo", "mcon if camera_get2", "cam mem",
                     "lens confdata adapter", "file rawread 0", "file rawread -c 123456 0", "app show evque"]:
            self.assertIsNone(self.g.check(line), line)

    def test_refused(self):
        for line in ["lens data lens 255", "app show modeinfo", "sdk api F07", "sdk api A01", "sdk api A02 1", "sdk api l09", "sdk api q01", "sdk api B19 0",
                     "prm setval 3505 0", "prm psave 2", "flash addr", ":help", "file format", "file rm X",
                     "bas 10 print", "shell", "pwr off", "mcon if full_reset", "app key p", "app key e",
                     "app evstat 200000c", "ui key skey 12 0", "app Set_CameraInfo 6 1280",
                     "app Set_CameraInfo 6 1537", "app Set_CameraInfo 10 5", "app Set_CameraUserInfo 10 5", "app Set_CameraInfo 447 2",
                     "help; sdk api F07", "help\nsdk api F07", "x" * 128, "app evtset 2c", "fcs info", "dbg show",
                     "usb fifo0", "disp tp boot_on", "sdk api N01", "sdk api M01 9", "app show modeinfo2",
                     "file cat EPM2MEM.BIN", "exp call x", "sdk dbgfunc 1 1", "app evexec 2c"]:
            self.assertIsNotNone(self.g.check(line), line)

    def test_leading_zeros(self):
        for line in ["app Set_CameraInfo 6 01536", "app Set_CameraInfo 447 01", "file memdump EPM2MEM.BIN 7e47b368 0256"]:
            self.assertIsNotNone(epm2usb.Guard(epm2usb.load_patterns()).check(line), line)

    def test_runs_from_a_copied_folder(self):
        here = os.path.dirname(os.path.abspath(__file__))
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("epm2usb.py", "usbprobe.py", "camera-1.txt"):
                shutil.copy(os.path.join(here, name), tmp)
            shutil.copy(epm2usb.FAMILY_TSV, tmp)
            shutil.copy(epm2usb.ALLOW_JSON, tmp)
            run = subprocess.run([sys.executable, "epm2usb.py", "camera-1.txt", "--dry-run"], cwd=tmp,
                                 capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_restore_value_read_from_camera(self):
        g = epm2usb.Guard(epm2usb.load_patterns())
        self.assertIsNotNone(g.check("app Set_CameraInfo 6 1280"))
        g.learn("app Get_CameraInfo 6", "app Get_CameraInfo 6\nvalue:1280\n")
        self.assertIsNone(g.check("app Set_CameraInfo 6 1280"))
        self.assertIsNotNone(g.check("app Set_CameraInfo 447 1280"))


class MemDump(unittest.TestCase):
    def test_only_the_fixed_form_after_cd_root_once(self):
        g = epm2usb.Guard(epm2usb.load_patterns())
        line = "file memdump EPM2MEM.BIN 7e47b368 256"
        self.assertIn("file cd /", g.check(line))
        g.learn("file cd DCIM")
        self.assertIsNotNone(g.check(line))
        g.learn("file cd /")
        self.assertIsNone(g.check(line))
        for bad in ["file memdump EPM2MEM.BIN 7e421000 16", "file memdump EPM2MEM.BIN 7f1a0f00 256",
                    "file memdump EPM2MEM.BIN 7e47b368 4097", "file memdump EPM2MEM.BIN 7e47b368 0",
                    "file memdump DCIM.BIN 7e47b368 16", "file memdump EPM2MEM.BIN 0x7e47b368 16",
                    "file memdump EPM2MEM.BIN 7E47B368 16", "file memdump EPM2MEM.BIN 7e47b368 16 1",
                    "file memdump ../X.BIN 7e47b368 16", "file memload EPM2MEM.BIN 7e47b368",
                    "rec write 7e47b368 16", "play load 1 7e47b368"]:
            self.assertIsNotNone(g.check(bad), bad)
        g.learn(line)
        self.assertIn("one memdump", g.check(line))

    def test_dry_run_checks_in_order(self):
        path = os.path.join(os.path.dirname(SCRIPT), "camera-2.txt")
        self.assertEqual(epm2usb.main([path, "--dry-run"]), 0)


class Ops(unittest.TestCase):
    def test_only_listed_ops(self):
        s = epm2usb.Session(None)
        for code, params in [(0x902B, [14, 1]), (0x902B, [15, 2]), (0x902B, [15, 0]), (0x902A, [46]), (0x900D, []),
                             (0x9029, []), (0x1009, [1]), (0x100B, [1])]:
            with self.assertRaises(PermissionError):
                s.request(code, params)


class Framing(unittest.TestCase):
    def test_shell_line(self):
        out = Ep()
        resp = struct.pack("<IHHII", 16, 3, 0x2001, 0, 0)
        inn = Ep([csw(0x42424242), csw(0x42424243), resp, csw(0x42424244)])
        w = Wrap(None, None, out, inn)
        rc, rp, _ = epm2usb.Session(w).request(0x902B, [15, 1], send=b"help")
        self.assertEqual((rc, rp), (0x2001, [0]))
        cbw, req, cbw2, data, cbw3 = out.written
        self.assertEqual(cbw[:4], b"USBC")
        self.assertEqual(cbw[15], 0xC0)  # CDB byte 0: send request
        self.assertEqual(struct.unpack_from("<I", cbw, 8)[0], len(req))
        self.assertEqual(req, struct.pack("<IHHIII", 20, 1, 0x902B, 0, 15, 1))
        self.assertEqual(cbw2[15], 0xC1)  # send data
        self.assertEqual(data, struct.pack("<IHHI", 16, 2, 0x902B, 0) + b"help")
        self.assertEqual((cbw3[15], cbw3[12]), (0xC3, 0x80))  # read response, device to host


class Runner(unittest.TestCase):
    def test_script(self):
        steps = epm2usb.parse("# a\nsend app Get_CameraInfo 6\nsave iso value:(\\d+)\nsend app Set_CameraInfo 6 1536\n"
                              "send app Get_CameraInfo 6\nexpect value:1536\nsend app Set_CameraInfo 6 {iso}\n"
                              "until 1 /OLY_FALSE/ sdk api F20 2\n")
        state, sent, said = {6: "1280"}, [], []

        def shell(line):
            sent.append(line)
            if line.startswith("app Set_CameraInfo 6 "):
                state[6] = line.split()[-1]
            return f"value:{state[6]}" if "CameraInfo" in line else "OLY_FALSE"

        self.assertEqual(epm2usb.execute(steps, epm2usb.Guard(epm2usb.load_patterns()), shell, said.append), 0)
        self.assertEqual(sent[-2], "app Set_CameraInfo 6 1280")

    def test_refused_line_stops(self):
        said = []
        steps = epm2usb.parse("send help\nsend sdk api F07\nsend help\n")
        r = epm2usb.execute(steps, epm2usb.Guard(epm2usb.load_patterns()), lambda line: "x", said.append)
        self.assertEqual(r, 2)
        self.assertTrue(any("REFUSED" in s for s in said))

    def test_bad_steps(self):
        for text in ["run help", "wait 100", "until 5 OLY sdk api F20 2", "save x"]:
            with self.assertRaises(ValueError):
                epm2usb.parse(text)

    def test_camera_script_dry_run(self):
        self.assertEqual(epm2usb.main([SCRIPT, "--dry-run"]), 0)


class Fixes(unittest.TestCase):
    """The faults the review of epm2mod cam found, fixed here too (NOTES 15, 16)."""

    def test_bad_steps(self):
        for text in ["send help\nsave x API", "send help\nsave x (", "send echo {nope}", "send help\nexpect (",
                     "until 5 /(/ sdk api F20 2", "send help\nsave a {nope}(x)"]:
            with self.assertRaises(ValueError, msg=text):
                epm2usb.parse(text)

    def test_a_quantifier_is_not_a_name(self):
        steps = epm2usb.parse("send sdk api l06\nexpect 0x[0-9A-F]{8}\nsave r RELEASE +0x([0-9A-F]{8})\n"
                              "expect 0x{r}\nuntil 1 /0x[0-9A-F]{8}/ sdk api l06\n")
        answer = "API_MAINTENANCE_RELEASE   0x0000339E"
        said = []
        self.assertEqual(epm2usb.execute(steps, epm2usb.Guard(epm2usb.load_patterns()), lambda line: answer,
                                         said.append), 0, said)

    def test_until_says_the_line_before_sending(self):
        said = []

        def hang(line):
            raise TimeoutError

        with self.assertRaises(TimeoutError):
            epm2usb.execute(epm2usb.parse("until 5 /OLY_FALSE/ sdk api F20 2"),
                            epm2usb.Guard(epm2usb.load_patterns()), hang, said.append)
        self.assertEqual(said, ["> sdk api F20 2"])

    def test_refusals_before_the_run(self):
        for text in ["send file cd /\nuntil 1 /never/ file memdump EPM2MEM.BIN 7e47b368 256",
                     "send help\nsave k (q)\nsend app key {k}\nsend app key zu",
                     "send help\nsave x (\\w+)\nsend file format {x}"]:
            self.assertNotEqual(epm2usb.refusals(epm2usb.parse(text), epm2usb.load_patterns()), [], text)

    def test_an_error_answer_is_read_back(self):
        text = b"usage: x\n\0"
        error = struct.pack("<IHHII", 16, 3, 0x2001, 0, 1)
        head = struct.pack("<IHHI", 12 + len(text), 2, 0x902A, 1)
        ok = struct.pack("<IHHI", 12, 3, 0x2001, 1)
        inn = Ep([csw(1), csw(2), error, csw(3), csw(4), head + struct.pack("<I", 12 + len(text)), csw(5),
                  head + text, csw(6), ok, csw(7)])
        with self.assertRaises(RuntimeError) as caught:
            epm2usb.Session(Wrap(None, None, Ep(), inn)).run("x")
        self.assertIn("usage: x", str(caught.exception))
        self.assertEqual(inn.reads, [])

    def test_a_failed_open_session_gives_the_interface_back(self):
        intf = mock.MagicMock(bInterfaceNumber=0)
        intf.__iter__.return_value = [mock.Mock(bEndpointAddress=0x01), mock.Mock(bEndpointAddress=0x81)]
        dev = mock.Mock()
        dev.get_active_configuration.return_value = {(0, 0): intf}
        dev.is_kernel_driver_active.return_value = True
        util = mock.Mock(ENDPOINT_OUT=0, ENDPOINT_IN=0x80)
        util.endpoint_direction = lambda address: address & 0x80
        core = mock.Mock()
        core.find.return_value = dev
        modules = {"usb": mock.Mock(core=core, util=util), "usb.core": core, "usb.util": util,
                   "libusb_package": mock.Mock()}
        wrap = mock.Mock()
        wrap.return_value.request.side_effect = TimeoutError
        with mock.patch.dict(sys.modules, modules), mock.patch.object(epm2usb, "Wrap", wrap):
            with self.assertRaises(TimeoutError):
                epm2usb.open_camera()
        util.release_interface.assert_called_once_with(dev, 0)
        dev.attach_kernel_driver.assert_called_once_with(0)


def _attack_lines():
    """Return lines that probe the guards' edges: case, white space, NUL, leading zeros, 0x, id edges, memdump."""
    lines = ["HELP", "help ", " help", "help\0", "help\t", "sdk api l06 ", "sdk api L06", "app key ZU",
             "app Get_CameraInfo 6 ", "app Get_CameraInfo 06", "app Get_CameraInfo 0x6", "app Get_CameraInfo -1",
             "app Get_CameraInfo 0", "app Get_CameraInfo 1034", "app Get_CameraInfo 1035", "prm getval 3505",
             "prm getval 03505", "prm getval 0x0DB1", "prm getval 0xdb1", "prm getval 0x0db1", "file rawread -c 3333 7",
             "file rawread -c 3333 8", "file rawread -c 3333 07", "file cd /", "file cd DCIM", "file cd ..",
             "app Set_CameraInfo 6 1536", "app Set_CameraInfo 6 +1536", "app Set_CameraUserInfo 447 1",
             "sdk api F20 2", "sdk api F20 3", "sdk api F20 2 2", "sdk api M12", "sdk api M12 1", "sdk api A06 1 1",
             "sdk api A06 1  1", "x" * 127, "help " + "x" * 122, "help\nsdk api F07", "app key q", "ui key skey 135 0",
             "app evstat 2000087", "ui key skey 10 0", "ui key skey 10 1", "app evstat 200000a", "app evstat 201000a",
             "app evstat 201000A", "app key zu", "app key zd", "app evstat 2010087", "ui key skey 135 1",
             "file cd /", "file cd DCIM", "file cd ..", "file cd", "file cd / "]
    lines += [f"app Set_Camera{s}Info {i} {v}" for s in ("", "User") for i in (6, 447)
              for v in sorted(set(epm2usb.ISO) | {1, 2, 1280, 1537, 3329})]
    lines += [f"{v} {i}" for v in ("app Get_CameraInfo", "app Get_CameraUserInfo", "mcon Get_CameraInfo")
              for i in range(0, 1040, 7)]
    for size in ("16", "82", "100", "256", "512", "513", "4096", "4097", "0", "016"):
        for addr in ("7e47b368", "7E47B368", "7e421000", "7e42101f", "7e421020", "7f1a0fe0", "7f1a0fd0",
                     "7f1a0fdf", "7f1a0ee0", "0x7e47b36"):
            for name in ("EPM2MEM.BIN", "epm2mem.bin", "X.BIN"):
                lines.append(f"file memdump {name} {addr} {size}")
    return lines


class SameVerdictsAsTheCli(unittest.TestCase):
    """Feed the same lines and scripts to the guard of epm2mod cam and to this one: each verdict must agree."""

    @classmethod
    def setUpClass(cls):
        import json

        from epm2mod import camshell

        sys.path.insert(0, os.path.join(os.path.dirname(epm2usb.FAMILY_TSV), "..", "..", "cli", "tests"))
        import test_camshell

        cls.camshell, cls.tests = camshell, test_camshell
        with open(epm2usb.ALLOW_JSON) as f:
            cls.data = json.load(f)
        cls.allow = camshell.AllowList.load(cls.data)

    def verdicts(self, sequence):
        """Return (CLI allows, POC allows) for each (line, answer) of ``sequence``, learning each line sent."""
        cli, poc, out = self.camshell.Guard(self.allow), epm2usb.Guard(epm2usb.load_patterns()), []
        for line, answer in sequence:
            pair = (cli.check(line) is None, poc.check(line) is None)
            out.append((line, pair))
            if pair[0]:
                cli.learn(line, answer)
            if pair[1]:
                poc.learn(line, answer)
        return out

    def assert_same(self, sequence):
        for line, (cli, poc) in self.verdicts(sequence):
            self.assertEqual(cli, poc, f"{line!r} in {[l for l, _ in sequence][:4]}...")

    def test_single_lines(self):
        examples = [l[2:] for e in self.data["lines"] for l in e["example"].splitlines() if l.startswith("> ")]
        lines = examples + self.tests.ALLOWED_LINES + self.tests.REFUSED_LINES + _attack_lines()
        for line in lines:
            self.assert_same([(line, "")])

    def test_sequences(self):
        memdump = [l for l in _attack_lines() if l.startswith("file memdump")]
        for line in memdump:
            self.assert_same([("file cd /", ""), (line, ""), (line, "")])
            self.assert_same([("file cd DCIM", ""), (line, "")])
            self.assert_same([("file cd /", "status = 0x1301\n"), (line, "")])
        for get, sets in [("app Get_CameraInfo 6", ["app Set_CameraInfo 6 1280", "app Set_CameraUserInfo 6 1280"]),
                          ("app Get_CameraUserInfo 6", ["app Set_CameraInfo 6 1280", "app Set_CameraUserInfo 6 1280"]),
                          ("mcon Get_CameraInfo 447", ["app Set_CameraInfo 447 1280", "app Set_CameraInfo 447 2"])]:
            self.assert_same([(get, "value:1280\n")] + [(s, "") for s in sets])
        for opener in ["app key q", "ui key skey 135 0", "app evstat 2000087"]:
            self.assert_same([(opener, "")] + [(m, "") for m in ["app key zu", "ui key skey 10 0", "ui key skey 10 1",
                                                                 "app evstat 200000a", "app evstat 201000a"]])

    def test_scripts(self):
        here = os.path.dirname(os.path.abspath(__file__))
        scripts = [os.path.join(here, f) for f in sorted(os.listdir(here))
                   if f.endswith(".txt") and f not in ("uses.txt", "isites.txt")]
        texts = [open(f).read() for f in scripts] + [
            "send file cd /\nuntil 1 /never/ file memdump EPM2MEM.BIN 7e47b368 256",
            "send help\nsave k (q)\nsend app key {k}\nsend app key zu",
            "send help\nsave x (\\w+)\nsend file format {x}",
            "send help\nsave x (\\w+)\nsend file cd {x}\nsend file memdump EPM2MEM.BIN 7e47b368 256",
            "send file cd /\nsend help\nsave x (\\w+)\nsend file memdump EPM2MEM.BIN 7e47b368 {x}\n"
            "send file memdump EPM2MEM.BIN 7e47b368 256",
        ]
        for text in texts:
            cli_steps = self.camshell.parse_script(text)
            poc_steps = epm2usb.parse(text)
            self.assertEqual(bool(self.camshell.refusals(cli_steps, self.allow)),
                             bool(epm2usb.refusals(poc_steps, epm2usb.load_patterns())), text[:60])
        for text in ["wait .5", "wait 5.", "wait 60.0", "wait 61", "save 8 (x)", "expect ("]:
            cli_ok = poc_ok = True
            try:
                self.camshell.parse_script("send help\n" + text)
            except Exception:
                cli_ok = False
            try:
                epm2usb.parse("send help\n" + text)
            except ValueError:
                poc_ok = False
            self.assertEqual(cli_ok, poc_ok, text)

    def test_every_script_passes_the_pre_check(self):
        here = os.path.dirname(os.path.abspath(__file__))
        for name in sorted(os.listdir(here)):
            if name.endswith(".txt") and name not in ("uses.txt", "isites.txt"):
                with open(os.path.join(here, name)) as f:
                    text = f.read()
                self.assertEqual(self.camshell.refusals(self.camshell.parse_script(text), self.allow), [], name)

    def test_the_tables(self):
        self.assertEqual(epm2usb.PLACEHOLDERS, self.camshell.placeholders(self.data))
        self.assertEqual(sorted(epm2usb.NEVER), sorted(self.camshell.NEVER))
        self.assertEqual(epm2usb.MEMDUMP_FILE, self.camshell.DUMP_FILE)
        self.assertEqual({str(k) for k in epm2usb.KEYS}, set(self.data["keys"]))
        self.assertEqual({k: frozenset(v) for k, v in epm2usb.SETTINGS.items()}, self.allow.values)
        self.assertEqual((epm2usb.MEMDUMP_RANGE, epm2usb.MEMDUMP_MAX), (self.allow.dump_range, self.allow.dump_max))

    def test_out_is_not_the_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = os.path.join(tmp, "s.txt")
            with open(script, "w") as f:
                f.write("send help\n")
            self.assertEqual(epm2usb.main([script, "--out", script]), 2)
            with open(script) as f:
                self.assertEqual(f.read(), "send help\n")


if __name__ == "__main__":
    unittest.main()
