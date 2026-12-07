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
                     "file ls -l", "file cd DCIM", "file cd /", "prm getval 0x0db1", "echo step-1",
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

    def test_magnify_after_playback(self):
        g = epm2usb.Guard(epm2usb.load_patterns())
        self.assertIsNone(g.check("app key zu"))
        g.learn("app key q")
        for line in ["app key zu", "ui key skey 10 0", "app evstat 200000a"]:
            self.assertIn("after playback", g.check(line) or "", line)
        self.assertIsNone(g.check("app key m"))

    def test_runs_from_a_copied_folder(self):
        here = os.path.dirname(os.path.abspath(__file__))
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("epm2usb.py", "usbprobe.py", "camera-1.txt"):
                shutil.copy(os.path.join(here, name), tmp)
            shutil.copy(epm2usb.FAMILY_TSV, tmp)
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


if __name__ == "__main__":
    unittest.main()
