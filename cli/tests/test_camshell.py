"""Tests of the camera's shell over USB (``epm2mod.camshell`` and ``epm2mod camera``), without a camera.

    uv run python -m unittest discover -s cli/tests

The answers below are copied from transcripts: the emulator's boot lab (stock v1.6, P-mode state) and the
camera run camera-1 of 2026-12-07 (``experiments/2026-12-07-sdk-api/NOTES.md`` section 9).
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import ROOT  # noqa: E402

from epm2mod import camlink, camshell, cli, readme  # noqa: E402
from epm2mod.errors import Epm2ModError, UnavailableError  # noqa: E402

DATA: dict[str, Any] = json.loads(
    (ROOT / "data" / "cam" / "allow.json").read_text("utf-8")
)
ALLOW = camshell.AllowList.load(DATA)

# The camera's answer to `sdk api l06` (camera-1, 2026-12-07).
CAMERA_L06 = """API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_RELEASE   0x0000339E
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_STROBE    0x00000221
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_CLEANING  0x00000000
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_USF       0x00000705
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_LIVEVIEW  0x00000000
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_LIFE_TEST 0x00000000
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_BLUR      0x00002EAB
"""
# The lab's answers (camera-2-lab).
LAB = {
    "pwr vbat": "vbat16 : 00000200\nvbat8  : 00000080\n",
    "pwr level": "Level : 00000064\n",
    "pwr tmp": "tmp : 00000200\n",
    "sdk api l06": CAMERA_L06,
    "lens confdata lens": "LENS_INFO_CONFDATA\nid            = 0 0 0 0 0 0\nserial_number = \nfirm_version  = 0\n",
    "lens confdata adapter": "ADAP_INFO_CONFDATA\nid            = 0 0 0 0 0 0\nserial_number = \nfirm_version  = 0\n",
    "app tool getmodeinfo": "@S\n@D0,0,0,0,0,0\n@D3,1280,1280,1280,1280,0\n@D6,0,0,0,0,0\n@D447,0,0,0,0,0\n@D1034,0,0,0,0,0\n@E\n",
}


# Lines the guard allows at the start of a run.
def fake_link(session: Any, close: Any) -> Any:
    """A stand-in for ``camlink.open_shell``: a link whose shell session is ``session`` and whose closer is ``close``."""
    return lambda *args: mock.Mock(shell_session=session, close=close)


ALLOWED_LINES = [
    "help",
    "sdk api l06",
    "sdk api F20 2",
    "app tool getmodeinfo",
    "app Set_CameraInfo 6 1536",
    "app Set_CameraInfo 447 1",
    "app key m",
    "ui key skey 257 0",
    "app evstat 2000100",
    "cam mem",
    "mov through",
    "app Set_CameraInfo 82 4",
    "app Set_CameraUserInfo 82 4",
    "mov exec 1",
    "mov exec 2",
    "lens confdata adapter",
    "file rawread 0",
    "file rawread -c 1234567 0",
    "file rawread 129792",
    "file rawread 4294967295",
    "file rawread -c 9999999999 7",
    "file cd /",
]
# Lines the guard refuses at the start of a run.
REFUSED_LINES = [
    "sdk api F07",
    "mov exec 3",
    "sdk api A01",
    "sdk api q20 1 2 3",
    "prm setval 3505 0",
    "flash addr",
    ":help",
    "file format",
    "file rm X",
    "file memload EPM2MEM.BIN 7e47b368",
    "file cat EPM2MEM.BIN",
    "rec write 7e47b368 16",
    "play load 1 7e47b368",
    "pwr off",
    "app key p",
    "app Set_CameraInfo 6 1537",
    "app Set_CameraInfo 6 01536",
    "app Set_CameraInfo 447 01",
    "app Set_CameraUserInfo 6 00",
    "app Set_CameraInfo 10 5",
    "help; sdk api F07",
    "help\nsdk api F07",
    "x" * 128,
    "exp call x",
    "lens data lens 255",
    "app show modeinfo",
    "sdk dbgfunc 1 1",
    "sdk api M09 0",
    "sdk api M12 0",
    "sdk api M12 1",
    "sdk api A06 0",
    "sdk api A06 1",
    "sdk api l06 1",
    "app Get_CameraInfo 99999",
    "app Get_CameraInfo 1035",
    "app Get_CameraUserInfo 01",
    "mcon Get_CameraInfo 2000",
    "file cd DCIM",
    "file cd ..",
    "app key q",
    "ui key skey 135 0",
    "ui key skey 135 1",
    "app evstat 2000087",
    "app evstat 2010087",
]


class Ep:
    """A fake bulk endpoint: records the writes, returns the queued reads."""

    def __init__(self, reads: list[bytes] | None = None) -> None:
        self.written: list[bytes] = []
        self.reads = list(reads or [])

    def write(self, data: bytes) -> int:
        self.written.append(bytes(data))
        return len(data)

    def read(self, size: int, timeout: int = 0) -> bytes:
        return self.reads.pop(0)


def csw(tag: int, status: int = 0) -> bytes:
    """Return a command status block."""
    return b"USBS" + struct.pack("<IIB", tag, 0, status)


class Silent(Ep):
    """A fake bulk endpoint of a camera that stopped answering: every read times out, as pyusb's does."""

    def read(self, size: int, timeout: int = 0) -> bytes:
        raise TimeoutError("[Errno 60] Operation timed out")


class FramingTests(unittest.TestCase):
    def test_a_shell_line(self) -> None:
        out = Ep()
        response = struct.pack("<IHHII", 16, 3, 0x2001, 0, 0)
        inn = Ep([csw(0x42424242), csw(0x42424243), response, csw(0x42424244)])
        code, params, _ = camshell.Session(camshell.Wrap(out, inn)).request(
            0x902B, [15, 1], send=b"help"
        )
        self.assertEqual((code, params), (0x2001, [0]))
        cbw, request, cbw2, data, cbw3 = out.written
        self.assertEqual((cbw[:4], len(cbw), cbw[15]), (b"USBC", 31, 0xC0))
        self.assertEqual(struct.unpack_from("<I", cbw, 8)[0], len(request))
        self.assertEqual(request, struct.pack("<IHHIII", 20, 1, 0x902B, 0, 15, 1))
        self.assertEqual(cbw2[15], 0xC1)
        self.assertEqual(data, struct.pack("<IHHI", 16, 2, 0x902B, 0) + b"help")
        self.assertEqual((cbw3[15], cbw3[12]), (0xC3, 0x80))

    def test_the_read_back(self) -> None:
        text = b"value:0\n\0"
        head = struct.pack("<IHHI", 12 + len(text), 2, 0x902A, 0)
        size = head + struct.pack(
            "<I", 12 + len(text)
        )  # 0xC4: the data phase's length at offset 12
        response = struct.pack("<IHHI", 12, 3, 0x2001, 0)
        tag = 0x42424242
        inn = Ep(
            [
                csw(tag),
                size,
                csw(tag + 1),
                head + text,
                csw(tag + 2),
                response,
                csw(tag + 3),
            ]
        )
        code, _, data = camshell.Wrap(Ep(), inn).request(0x902A, [47], receive=True)
        self.assertEqual((code, data), (0x2001, text))

    def test_a_refused_command(self) -> None:
        with self.assertRaises(UnavailableError):
            camshell.Wrap(Ep(), Ep([csw(0x42424242, status=1)])).scsi(0, True, b"x")

    def test_a_refused_command_says_what_to_do(self) -> None:
        with self.assertRaises(UnavailableError) as caught:
            camshell.Wrap(Ep(), Ep([csw(0x42424242, status=1)])).scsi(0, True, b"x")
        self.assertIn("switch the camera off and on", str(caught.exception))

    def test_a_data_length_over_the_capture_is_refused(self) -> None:
        tag = 0x42424242
        head = struct.pack("<IHHII", 16, 2, 0x902A, 0, 16384 + 13)
        inn = Ep([csw(tag), head, csw(tag + 1)])
        with self.assertRaises(UnavailableError):
            camshell.Wrap(Ep(), inn).request(0x902A, [47], receive=True)
        self.assertEqual(inn.reads, [])

    def test_a_usb_error_that_is_not_a_timeout(self) -> None:
        class Broken(Ep):
            def read(self, size: int, timeout: int = 0) -> bytes:
                raise OSError(32, "Pipe error")

        with self.assertRaises(UnavailableError) as caught:
            camshell.Wrap(Ep(), Broken()).scsi(0, True, b"x")
        self.assertNotIn("5 s", str(caught.exception))
        self.assertIn("switch the camera off and on", str(caught.exception))

    def test_a_status_block_of_another_command(self) -> None:
        with self.assertRaises(UnavailableError) as caught:
            camshell.Wrap(Ep(), Ep([csw(0x42424241)])).scsi(0, True, b"x")
        self.assertIn("tag", str(caught.exception))
        self.assertIn("switch the camera off and on", str(caught.exception))
        self.assertIn("eject", str(caught.exception))

    def test_a_short_response(self) -> None:
        tag = 0x42424242
        inn = Ep([csw(tag), csw(tag + 1), b"\x10\x00", csw(tag + 2)])
        with self.assertRaises(UnavailableError) as caught:
            camshell.Session(camshell.Wrap(Ep(), inn)).request(
                0x902B, [15, 1], send=b"help"
            )
        self.assertIn("switch the camera off and on", str(caught.exception))

    def _reads(self, code: int, result: int, text: bytes) -> list[bytes]:
        """The bulk reads of one shell line: 0x902B answers ``code`` with parameter ``result``, then the read-back."""
        tag = 0x42424242
        answer = struct.pack("<IHHII", 16, 3, code, 0, result)
        head = struct.pack("<IHHI", 12 + len(text), 2, 0x902A, 1)
        size = head + struct.pack("<I", 12 + len(text))
        ok = struct.pack("<IHHI", 12, 3, 0x2001, 1)
        return [
            csw(tag),
            csw(tag + 1),
            answer,
            csw(tag + 2),
            csw(tag + 3),
            size,
            csw(tag + 4),
            head + text,
            csw(tag + 5),
            ok,
            csw(tag + 6),
        ]

    def test_a_result_that_is_not_0_is_no_error(self) -> None:
        # camera 2026-12-12: `mov exec 1` answered 0x2001 with parameter 1, its handler's return for a posted command
        text = b"mov_dbg_exec \n 00000001\nmov debug commands MOV_CMD_RECORD_START\n\0"
        inn = Ep(self._reads(0x2001, 1, text))
        session = camshell.Session(camshell.Wrap(Ep(), inn))
        self.assertIn("MOV_CMD_RECORD_START", session.run("mov exec 1"))
        self.assertEqual(session.result, 1)
        self.assertEqual(inn.reads, [])

    def test_a_line_with_an_error_is_read_back(self) -> None:
        # 0x902B answers another code than 0x2001: the text is still read back (it frees the capture block).
        inn = Ep(self._reads(0x2002, 0, b"usage: x\n\0"))
        with self.assertRaises(UnavailableError) as caught:
            camshell.Session(camshell.Wrap(Ep(), inn)).run("x")
        self.assertIn("usage: x", str(caught.exception))
        self.assertEqual(inn.reads, [])

    def test_only_the_four_operations(self) -> None:
        session = camshell.Session(camshell.Wrap(Ep(), Ep()))
        for code, params in [
            (0x902B, [14, 1]),
            (0x902B, [15, 2]),
            (0x902B, [15, 0]),
            (0x902A, [46]),
            (0x900D, []),
            (0x9029, []),
            (0x1009, [1]),
        ]:
            with self.assertRaises(PermissionError):
                session.request(code, params)


class ResetTests(unittest.TestCase):
    def test_the_class_reset_and_both_clears_are_sent_even_when_the_camera_stalls(
        self,
    ) -> None:
        calls: list[tuple[Any, ...]] = []

        class Dev:
            def ctrl_transfer(self, *args: Any) -> None:
                calls.append(("ctrl", *args))
                raise OSError("pipe stalled")

            def clear_halt(self, endpoint: Any) -> None:
                calls.append(("clear", endpoint))

        camshell.reset_bulk(Dev(), 0, ["out", "in"])
        self.assertEqual(
            calls, [("ctrl", 0x21, 0xFF, 0, 0, None), ("clear", "out"), ("clear", "in")]
        )


class GuardTests(unittest.TestCase):
    def test_allowed(self) -> None:
        guard = camshell.Guard(ALLOW)
        for line in ALLOWED_LINES:
            self.assertIsNone(guard.check(line), line)

    def test_refused(self) -> None:
        guard = camshell.Guard(ALLOW)
        for line in REFUSED_LINES:
            self.assertIsNotNone(guard.check(line), line)

    def test_the_lab_arguments_of_the_queries(self) -> None:
        guard = camshell.Guard(ALLOW)
        for line in [
            "sdk api M09 1",
            "sdk api M12",
            "sdk api A06 1 1",
            "sdk api F20 2",
            "sdk api B22 0",
            "app Get_CameraInfo 1034",
            "app Get_CameraInfo 0",
            "mcon Get_CameraInfo 447",
        ]:
            self.assertIsNone(guard.check(line), line)

    def test_magnify_is_never_sent(self) -> None:
        # Playback may be open from an earlier run in the same camera boot, so magnify is refused always.
        guard = camshell.Guard(ALLOW)
        for line in [
            "app key zu",
            "ui key skey 10 0",
            "ui key skey 10 1",
            "app evstat 200000a",
            "app evstat 201000a",
        ]:
            self.assertEqual(guard.check(line), "on the never-send list", line)
        self.assertIsNone(guard.check("app key m"))

    def test_only_the_ids_the_settings_table_lists(self) -> None:
        guard = camshell.Guard(ALLOW)
        ids = set(DATA["info_ids"])
        self.assertEqual(len(ids), 736)
        missing = next(i for i in range(1035) if i not in ids)
        for line in [
            "app Get_CameraInfo",
            "app Get_CameraUserInfo",
            "mcon Get_CameraInfo",
        ]:
            self.assertIsNone(guard.check(f"{line} 1034"), line)
            self.assertIsNotNone(guard.check(f"{line} {missing}"), line)

    def test_the_lab_values_of_prm_rawread_and_memdump(self) -> None:
        guard = camshell.Guard(ALLOW)
        for line in [
            "prm getval 3505",
            "prm getdevice 0x0db1",
            "file rawread -c 3333 7",
        ]:
            self.assertIsNone(guard.check(line), line)
        for line in [
            "prm getval 3506",
            "prm getval 0x0db2",
            "prm getstr 0x0DB1",
            "file rawread -c 3333 8",
        ]:
            self.assertIsNotNone(guard.check(line), line)
        guard.learn("file cd /")
        for size in [16, 82, 256, 512, 1024, 4096]:
            self.assertIsNone(
                guard.check(f"file memdump EPM2MEM.BIN 7e47b368 {size}"), size
            )
        for size in [17, 100, 4000]:
            self.assertIsNotNone(
                guard.check(f"file memdump EPM2MEM.BIN 7e47b368 {size}"), size
            )

    def test_a_failed_cd_leaves_the_folder_unknown(self) -> None:
        guard = camshell.Guard(ALLOW)
        guard.learn("file cd /", "status = 0x1301\n")
        self.assertIn(
            "file cd /", guard.check("file memdump EPM2MEM.BIN 7e47b368 256") or ""
        )
        guard.learn("file cd /", "sd: /\n")
        self.assertIsNone(guard.check("file memdump EPM2MEM.BIN 7e47b368 256"))

    def test_a_value_is_restored_only_to_its_store(self) -> None:
        guard = camshell.Guard(ALLOW)
        guard.learn("app Get_CameraUserInfo 6", "value:1280\n")
        self.assertIsNotNone(guard.check("app Set_CameraInfo 6 1280"))
        self.assertIsNone(guard.check("app Set_CameraUserInfo 6 1280"))

    def test_a_large_value_read_from_the_camera_may_be_set_back(self) -> None:
        guard = camshell.Guard(ALLOW)
        guard.learn(
            "app Get_CameraUserInfo 6", "value:3670010\n"
        )  # setting 337 held this on the camera
        self.assertIsNone(guard.check("app Set_CameraUserInfo 6 3670010"))
        self.assertIsNotNone(guard.check("app Set_CameraUserInfo 6 3670011"))
        self.assertIsNotNone(
            guard.check("app Set_CameraUserInfo 6 12345678901")
        )  # more than a u32 has digits

    def test_a_negative_value_read_from_the_camera_may_be_set_back(self) -> None:
        guard = camshell.Guard(ALLOW)
        guard.learn(
            "app Get_CameraUserInfo 2", "value:-85\n"
        )  # the camera reported @D2,-85
        self.assertIsNone(guard.check("app Set_CameraUserInfo 2 -85"))
        self.assertIsNotNone(guard.check("app Set_CameraUserInfo 2 -86"))
        self.assertIsNotNone(guard.check("app Set_CameraUserInfo 2 -0"))

    def test_never_is_checked_first(self) -> None:
        data = json.loads(json.dumps(DATA))
        data["lines"].append({"line": "flash addr", "class": "READ"})
        guard = camshell.Guard(camshell.AllowList.load(data))
        self.assertEqual(guard.check("flash addr"), "on the never-send list")

    def test_a_value_read_from_the_camera_may_be_set_back(self) -> None:
        guard = camshell.Guard(ALLOW)
        self.assertIsNotNone(guard.check("app Set_CameraInfo 6 1280"))
        guard.learn("app Get_CameraInfo 6", "value:1280\n")
        self.assertIsNone(guard.check("app Set_CameraInfo 6 1280"))
        self.assertIsNotNone(guard.check("app Set_CameraInfo 447 1280"))

    def test_memdump(self) -> None:
        guard = camshell.Guard(ALLOW)
        line = "file memdump EPM2MEM.BIN 7e47b368 256"
        self.assertIn("file cd /", guard.check(line) or "")
        guard.learn("file cd DCIM")
        self.assertIsNotNone(guard.check(line))
        guard.learn("file cd /")
        self.assertIsNone(guard.check(line))
        for bad in [
            "file memdump EPM2MEM.BIN 7e421000 16",
            "file memdump EPM2MEM.BIN 7f1a0f00 256",
            "file memdump EPM2MEM.BIN 7e47b368 4097",
            "file memdump EPM2MEM.BIN 7e47b368 0",
            "file memdump OTHER.BIN 7e47b368 16",
            "file memdump EPM2MEM.BIN 0x7e47b368 16",
            "file memdump EPM2MEM.BIN 7E47B368 16",
            "file memdump EPM2MEM.BIN 7e47b368 16 1",
            "file memdump EPM2MEM.BIN 7e47b368 0256",
        ]:
            self.assertIsNotNone(guard.check(bad), bad)
        guard.learn(line)
        self.assertIn("one memdump", guard.check(line) or "")

    def test_the_arm_scripts_pass_the_guard(self) -> None:
        # the stored arm of the card runner (docs/dev/camera-scripts.md): the lines `epm2mod camera run` sends
        for name in ("script-arm.txt", "script-after.txt"):
            steps = camshell.parse_script(
                (ROOT / "data" / "cam" / name).read_text("utf-8")
            )
            self.assertEqual(camshell.refusals(steps, ALLOW), [], name)
        for path in sorted((ROOT / "tools" / "release-test" / "host").glob("*.txt")):
            steps = camshell.parse_script(path.read_text("utf-8"))
            self.assertEqual(camshell.refusals(steps, ALLOW), [], path.name)
        arm = (ROOT / "data" / "cam" / "script-arm.txt").read_text("utf-8")
        self.assertIn(
            "send app Set_CameraUserInfo 448 2\nsend app Set_CameraInfo 448 2\n", arm
        )

    def test_screen_grab_dumps(self) -> None:
        planes = "file memdump EPM2S1A.BIN be1f4200 2150400"
        usb = camshell.Guard(ALLOW)
        usb.learn("file cd /")
        self.assertIn("card runner script only", usb.check(planes) or "")
        guard = camshell.Guard(ALLOW, card_script=True)
        self.assertIn("file cd /", guard.check(planes) or "")
        guard.learn("file cd /")
        parts = [
            planes,
            "file memdump EPM2S1B.BIN 605afaf4 1184",
            "file memdump EPM2S1C.BIN 605d7d48 408",
            "file memdump EPM2S1D.BIN be016000 883200",
            "file memdump EPM2S1E.BIN bd73e000 3145728",
            "file memdump EPM2S1F.BIN 60505f40 512",
            "file memdump EPM2S1G.BIN 6059a8b0 8192",
            "file memdump EPM2S1H.BIN 60515000 4096",
            "file memdump EPM2S1I.BIN b7636200 1048576",
        ]
        for line in parts:
            self.assertIsNone(guard.check(line), line)
            guard.learn(line)
            self.assertIn("once per run", guard.check(line) or "")
        self.assertIsNone(guard.check("file memdump EPM2S9A.BIN be1f4200 2150400"))
        self.assertIsNone(guard.check("file memdump EPM2MEM.BIN 7e47b368 256"))
        for bad in [
            "file memdump EPM2S2A.BIN be1f4200 2150401",
            "file memdump EPM2S2A.BIN be1f4000 2150400",
            "file memdump EPM2S2B.BIN be1f4200 2150400",
            "file memdump EPM2S2A.BIN 605afaf4 1184",
            "file memdump EPM2S0A.BIN be1f4200 2150400",
            "file memdump EPM2S2D.BIN be1f4200 2150400",
            "file memdump EPM2S2I.BIN be016000 883200",
            "file memdump EPM2S2J.BIN b7636200 1048576",
            "file memdump EPM2MEM.BIN be1f4200 2150400",
            "file memdump EPM2LOG.BIN be1f4200 2150400",
        ]:
            self.assertIsNotNone(guard.check(bad), bad)


class DataTests(unittest.TestCase):
    def test_every_entry_has_the_reference_fields(self) -> None:
        source = r"(camera|lab) \d{4}-\d{2}-\d{2}|unknown"
        for entry in DATA["lines"]:
            with self.subTest(entry["line"]):
                self.assertEqual(
                    [key for key in readme.CAM_FIELDS if key not in entry], []
                )
                self.assertIn(entry["class"], readme.CAM_EFFECTS)
                for arg in entry["args"]:
                    self.assertEqual(sorted(arg), ["name", "range", "type"])
                for ret in entry["returns"]:
                    self.assertEqual(sorted(ret), ["field", "meaning", "type"])
                for key in ("why", "use", "output", "example"):
                    self.assertTrue(entry[key].strip())
                self.assertRegex(entry["example_source"], rf"\A({source})\Z")
        for name, entry in DATA["sdk_examples"].items():
            with self.subTest(name):
                self.assertIn(name, DATA["sdk_queries"])
                self.assertEqual(sorted(entry), ["example", "example_source", "use"])
                self.assertRegex(entry["example_source"], rf"\A({source})\Z")

    def test_the_api_reference_has_a_row_for_each_setting(self) -> None:
        page = (ROOT / "docs" / "reference" / "camera-api.md").read_text("utf-8")
        rows = set(re.findall(r"^\| (\d+)(?: to (\d+))? \|", page, re.M))
        ids = {n for a, b in rows for n in range(int(a), int(b or a) + 1)}
        self.assertEqual(sorted({int(k) for k in DATA["settings"]} - ids), [])

    def test_the_query_arguments_belong_to_queries(self) -> None:
        self.assertLessEqual(set(DATA["sdk_query_args"]), set(DATA["sdk_queries"]))

    def test_writes_and_keys_are_not_called_ram_only(self) -> None:
        # Debug Log 1 then MENU wrote EPM2LOG.BIN in the lab, and keys drive menus that store settings.
        for kind in ("SETTING", "KEY"):
            self.assertNotIn("RAM only", readme.CAM_EFFECTS[kind])

    def test_the_never_list_says_why(self) -> None:
        for rule, why in camshell.NEVER.items():
            self.assertTrue(why.strip(), rule)


class ScriptTests(unittest.TestCase):
    def test_a_run(self) -> None:
        steps = camshell.parse_script(
            "# a\nsend app Get_CameraInfo 6\nsave iso value:(\\d+)\nsend app Set_CameraInfo 6 1536\n"
            "send app Get_CameraInfo 6\nexpect value:1536\nsend app Set_CameraInfo 6 {iso}\n"
            "until 1 /OLY_FALSE/ sdk api F20 2\nwait 0.1\n"
        )
        state, sent = {6: "1280"}, []
        said: list[str] = []

        def shell(line: str) -> str:
            sent.append(line)
            if line.startswith("app Set_CameraInfo 6 "):
                state[6] = line.split()[-1]
            return f"value:{state[6]}" if "CameraInfo" in line else "OLY_FALSE"

        status = camshell.run_script(
            steps, camshell.Guard(ALLOW), shell, said.append, sleep=lambda s: None
        )
        self.assertEqual(status, camshell.PASSED)
        self.assertEqual(sent[-2], "app Set_CameraInfo 6 1280")
        self.assertIn("# a", said)

    def test_a_failed_expect_stops(self) -> None:
        steps = camshell.parse_script("send help\nexpect nope\nsend help\n")
        sent: list[str] = []
        status = camshell.run_script(
            steps, camshell.Guard(ALLOW), lambda line: sent.append(line) or "x", sent.append  # type: ignore[func-returns-value]
        )
        self.assertEqual((status, sent.count("help")), (camshell.FAILED, 1))

    def test_a_refused_line_stops(self) -> None:
        said: list[str] = []
        steps = camshell.parse_script("send help\nsend sdk api F07\nsend help\n")
        status = camshell.run_script(
            steps, camshell.Guard(ALLOW), lambda line: "x", said.append
        )
        self.assertEqual(status, camshell.REFUSED)
        self.assertTrue(any("REFUSED" in line for line in said))

    def test_bad_steps(self) -> None:
        for text in [
            "run help",
            "wait 100",
            "until 5 OLY sdk api F20 2",
            "save x",
            "send help\nsave x API",
            "send help\nsave 8 (API)",
            "send help\nsave x (",
            "send help\nexpect (",
            "until 5 /(/ sdk api F20 2",
            "send echo {nope}",
            "send help\nexpect {nope}",
            "until 5 /OLY/ sdk api F20 {nope}",
            "send app Set_CameraInfo 6 {iso}\nsend help\nsave iso value:(\\d+)",
            "send help\nsave a {nope}(\\d+)",
        ]:
            with self.assertRaises(Epm2ModError, msg=text):
                camshell.parse_script(text)

    def test_a_quantifier_is_not_a_name(self) -> None:
        steps = camshell.parse_script(
            "send sdk api l06\nexpect 0x[0-9A-F]{8}\nsave r RELEASE +0x([0-9A-F]{8})\n"
            "expect RELEASE +0x{r}\\b\nuntil 1 /0x[0-9A-F]{8}/ sdk api l06\n"
        )
        said: list[str] = []
        status = camshell.run_script(
            steps,
            camshell.Guard(ALLOW),
            lambda line: CAMERA_L06,
            said.append,
            sleep=lambda s: None,
        )
        self.assertEqual(status, camshell.PASSED, said)

    def test_a_name_in_a_save_regex_is_filled(self) -> None:
        steps = camshell.parse_script("send help\nsave a (\\w)\nsave b {a}(\\d)\n")
        said: list[str] = []
        status = camshell.run_script(
            steps, camshell.Guard(ALLOW), lambda line: "x x7", said.append
        )
        self.assertEqual(status, camshell.PASSED, said)
        self.assertIn("  save b = 7", said)

    def test_a_recall_reads_the_value_an_earlier_run_saved(self) -> None:
        store: dict[str, dict[str, str]] = {}
        arm = camshell.parse_script(
            "send app Get_CameraInfo 82\nsave usb value:(\\d+)\n"
        )
        said: list[str] = []
        status = camshell.run_script(
            arm,
            camshell.Guard(ALLOW),
            lambda line: "value:255",
            said.append,
            store=store,
        )
        self.assertEqual(
            (status, store),
            (
                camshell.PASSED,
                {"usb": {"value": "255", "read": "app Get_CameraInfo 82"}},
            ),
            said,
        )
        # 7 is no value of the allow-list for setting 82: only the recall, a value read from this camera, allows it
        store["usb"]["value"] = "7"
        after = camshell.parse_script("recall usb\nsend app Set_CameraInfo 82 {usb}\n")
        sent: list[str] = []

        def shell(line: str) -> str:
            sent.append(line)
            return "ok"

        status = camshell.run_script(
            after, camshell.Guard(ALLOW), shell, said.append, store=store
        )
        self.assertEqual(
            (status, sent), (camshell.PASSED, ["app Set_CameraInfo 82 7"]), said
        )
        self.assertIsNotNone(camshell.Guard(ALLOW).check("app Set_CameraInfo 82 7"))
        self.assertEqual(
            camshell.run_script(
                after, camshell.Guard(ALLOW), lambda line: "ok", said.append, store={}
            ),
            camshell.FAILED,
        )

    def test_until_is_read_one_way(self) -> None:
        steps = camshell.parse_script("until 1 /x/y/ help\n")
        sent: list[str] = []
        camshell.run_script(
            steps, camshell.Guard(ALLOW), lambda line: sent.append(line) or "x/y", sent.append  # type: ignore[func-returns-value]
        )
        self.assertEqual([line for _, line in camshell.sent_lines(steps)], ["help"])
        self.assertIn("help", sent)

    def test_the_last_line_said_is_the_line_sent(self) -> None:
        # A hang leaves `> LINE` as the last transcript line, for send and for until.
        def hang(line: str) -> str:
            raise UnavailableError(camshell.HUNG)

        for text, line in [
            ("send help", "help"),
            ("until 5 /OLY_FALSE/ sdk api F20 2", "sdk api F20 2"),
        ]:
            said: list[str] = []
            with self.assertRaises(UnavailableError):
                camshell.run_script(
                    camshell.parse_script(text),
                    camshell.Guard(ALLOW),
                    hang,
                    said.append,
                )
            self.assertEqual(said[-1], f"> {line}")

    def test_refusals_before_the_run(self) -> None:
        for text in [
            "send file cd /\nuntil 1 /never/ file memdump EPM2MEM.BIN 7e47b368 256",
            "send help\nsave k (q)\nsend app key {k}\nsend app key zu",
            "send help\nsave x (\\w+)\nsend file format {x}",
        ]:
            with self.subTest(text):
                self.assertNotEqual(
                    camshell.refusals(camshell.parse_script(text), ALLOW), []
                )

    def test_refusals_fill_names_from_the_store(self) -> None:
        steps = camshell.parse_script("recall u2\nsend app Set_CameraUserInfo 2 {u2}\n")
        read = "app Get_CameraUserInfo 2"
        self.assertEqual(
            camshell.refusals(steps, ALLOW, {"u2": {"value": "-85", "read": read}}), []
        )
        # A value read for another setting may not be written to this one.
        wrong = {"u2": {"value": "-85", "read": "app Get_CameraUserInfo 4"}}
        problems = camshell.refusals(steps, ALLOW, wrong)
        self.assertEqual(len(problems), 1)
        self.assertIn("line 2 'app Set_CameraUserInfo 2 -85'", problems[0])

    def test_refusals_check_the_form_of_a_line_with_an_unknown_value(self) -> None:
        good = "send app Get_CameraInfo 2\nsave c2 value:(-?\\d+)\nsend app Set_CameraInfo 2 {c2}\n"
        self.assertEqual(camshell.refusals(camshell.parse_script(good), ALLOW), [])
        bad = "send app Get_CameraInfo 2\nsave c2 value:(-?\\d+)\nsend app Set_CameraInfo 99999 {c2}\n"
        problems = camshell.refusals(camshell.parse_script(bad), ALLOW)
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("line 3 "), problems)

    def test_refusals_follow_the_folder(self) -> None:
        steps = camshell.parse_script(
            "send file memdump EPM2MEM.BIN 7e47b368 16\nsend file cd /\n"
            "send file memdump EPM2MEM.BIN 7e47b368 16\n"
        )
        problems = camshell.refusals(steps, ALLOW)
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("line 1 "))


class SnapshotTests(unittest.TestCase):
    def test_parse(self) -> None:
        doc = camshell.take_snapshot(LAB.__getitem__, ALLOW)
        self.assertEqual(doc["settings"]["3"], [1280, 1280, 1280, 1280, 0])
        self.assertEqual(len(doc["settings"]), 5)
        self.assertEqual(doc["counters"]["RELEASE"], 13214)
        self.assertEqual(doc["counters"]["BLUR"], 0x2EAB)
        self.assertEqual(
            doc["battery"],
            {
                "vbat16": "00000200",
                "vbat8": "00000080",
                "Level": "00000064",
                "tmp": "00000200",
            },
        )
        self.assertEqual(doc["lens"]["firm_version"], "0")
        self.assertEqual(doc["lens"]["serial_number"], "")
        self.assertNotIn("lens data lens 255", doc["answers"])

    def test_a_cut_settings_table_is_refused(self) -> None:
        cut = dict(LAB)
        cut["app tool getmodeinfo"] = LAB["app tool getmodeinfo"].split("@D447")[0]
        with self.assertRaises(UnavailableError) as caught:
            camshell.take_snapshot(cut.__getitem__, ALLOW)
        self.assertIn("@E", str(caught.exception))

    def test_diff(self) -> None:
        a = camshell.take_snapshot(LAB.__getitem__, ALLOW)
        after = dict(LAB)
        after["app tool getmodeinfo"] = LAB["app tool getmodeinfo"].replace(
            "@D6,0,0", "@D6,1536,1536"
        )
        after["sdk api l06"] = CAMERA_L06.replace("0x0000339E", "0x0000339F")
        b = camshell.take_snapshot(after.__getitem__, ALLOW)
        self.assertEqual(
            camshell.diff(a, b, ALLOW.names),
            [
                "setting 6 (ISO): 0,0,0,0,0 -> 1536,1536,0,0,0",
                "counters.RELEASE: 13214 -> 13215",
            ],
        )
        self.assertEqual(camshell.diff(a, a, ALLOW.names), [])


class CommandTests(unittest.TestCase):
    def run_cli(self, *argv: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = cli.main(["--project", str(ROOT), *argv])
        return status, out.getvalue() + err.getvalue()

    def test_run_dry_run_and_refusal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp, "good.txt")
            good.write_text(
                "send file cd /\nsend file memdump EPM2MEM.BIN 7e47b368 256\n"
            )
            status, text = self.run_cli("camera", "run", str(good), "--dry-run")
            self.assertEqual(status, 0, text)
            self.assertIn(
                "line 2: would send 'file memdump EPM2MEM.BIN 7e47b368 256'", text
            )
            bad = Path(tmp, "bad.txt")
            bad.write_text("send help\nsend sdk api F07\n")
            status, text = self.run_cli("camera", "run", str(bad), "--dry-run")
            self.assertEqual(status, 7, text)
            self.assertIn("line 2 'sdk api F07': on the never-send list", text)

    def test_a_bad_step_exits_7(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp, "bad.txt")
            bad.write_text("bogus x\n")
            status, text = self.run_cli("camera", "run", str(bad), "--dry-run")
        self.assertEqual(status, 7, text)
        self.assertIn("is not one of", text)

    def test_a_timeout_exits_6_with_what_to_do(self) -> None:
        session = camshell.Session(camshell.Wrap(Ep(), Silent()))
        with self.assertRaises(UnavailableError) as caught:
            session.run("help")
        self.assertEqual(str(caught.exception), camshell.HUNG)
        closed: list[bool] = []
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp, "s.txt")
            script.write_text("send help\n")
            with mock.patch.object(
                camlink, "open_shell", fake_link(session, lambda: closed.append(True))
            ):
                status, text = self.run_cli("camera", "run", str(script))
            log = Path(tmp, "s.log").read_text()
        self.assertEqual(status, 6, text)
        self.assertIn("pull the USB cable", text)
        self.assertNotIn("Traceback", text)
        self.assertEqual(closed, [True])
        self.assertIn("> help", log)
        self.assertIn("pull the USB cable", log)

    def test_the_transcript_is_written_as_it_goes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script, log = Path(tmp, "s.txt"), Path(tmp, "s.log")
            script.write_text("# first\nsend help\n")
            seen: list[str] = []

            class Camera:
                def run(self, line: str) -> str:
                    seen.append(log.read_text())
                    return "x"

            with mock.patch.object(
                camlink, "open_shell", fake_link(Camera(), lambda: None)
            ):
                status, text = self.run_cli("camera", "run", str(script))
        self.assertEqual(status, 0, text)
        self.assertTrue(seen[0].endswith("# first\n> help\n"), seen)

    def test_a_rerun_keeps_the_values_saved_first(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script, state = Path(tmp, "s.txt"), Path(tmp, "saved")
            script.write_text(
                "send app Get_CameraInfo 2\nsave c2 value:(-?\\d+)\nexpect never\n"
            )
            first = {"c2": {"value": "-85", "read": "app Get_CameraInfo 2"}}
            state.write_text(json.dumps(first))

            class Camera:
                def run(self, line: str) -> str:
                    return "value:0"

            with mock.patch.object(
                camlink, "open_shell", fake_link(Camera(), lambda: None)
            ):
                status, text = self.run_cli(
                    "camera", "run", str(script), "--state", str(state)
                )
            self.assertEqual(status, 1, text)
            self.assertEqual(json.loads(state.read_text())["c2"]["value"], "0")
            self.assertEqual(
                json.loads(state.with_suffix(".prev" + state.suffix).read_text()), first
            )

    def test_the_dry_run_fills_names_from_the_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script, state = Path(tmp, "s.txt"), Path(tmp, "saved")
            script.write_text("recall u2\nsend app Set_CameraUserInfo 2 {u2}\n")
            state.write_text(
                json.dumps({"u2": {"value": "-85", "read": "app Get_CameraUserInfo 4"}})
            )
            status, text = self.run_cli(
                "camera", "run", str(script), "--state", str(state), "--dry-run"
            )
        self.assertEqual(status, 7, text)
        self.assertIn("line 2 'app Set_CameraUserInfo 2 -85'", text)

    def test_an_unfilled_name_is_refused_before_the_session(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp, "s.txt")
            script.write_text("send help\nsend echo {nope}\n")
            with mock.patch.object(
                camlink, "open_shell", side_effect=AssertionError("opened")
            ):
                for extra in ([], ["--dry-run"]):
                    status, text = self.run_cli("camera", "run", str(script), *extra)
                    self.assertEqual(status, 7, text)
                    self.assertIn("{nope}", text)

    def test_snapshot_dry_run_runs_the_guard(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(camshell, "SNAPSHOT_LINES", ("pwr vbat", "sdk api F07")),
        ):
            status, text = self.run_cli(
                "camera", "snapshot", str(Path(tmp, "a.json")), "--dry-run"
            )
        self.assertEqual(status, 7, text)
        self.assertIn("never-send", text)

    def test_a_snapshot_line_refused_at_run_time_exits_7(self) -> None:
        with mock.patch.object(camshell, "SNAPSHOT_LINES", ("pwr vbat", "sdk api F07")):
            with self.assertRaises(Epm2ModError) as caught:
                camshell.take_snapshot(LAB.__getitem__, ALLOW)
        self.assertEqual(caught.exception.exit_status, 7)

    def test_the_transcript_is_not_the_script(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp, "s.txt")
            script.write_text("send help\n")
            with mock.patch.object(
                camlink, "open_shell", side_effect=AssertionError("opened")
            ):
                status, text = self.run_cli(
                    "camera", "run", str(script), "--out", str(script)
                )
            self.assertEqual(script.read_text(), "send help\n")
        self.assertNotEqual(status, 0, text)

    def test_run_and_snapshot_pick_the_transport(self) -> None:
        # as camera live: auto by the camera's USB product id unless --transport names one
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp, "s.txt")
            script.write_text("send help\n")
            seen: list[str] = []

            class Camera:
                def run(self, line: str) -> str:
                    return "x"

            def link(allow: Any, transport: str) -> Any:
                seen.append(transport)
                return fake_link(Camera(), lambda: None)()

            with mock.patch.object(camlink, "open_shell", link):
                self.assertEqual(self.run_cli("camera", "run", str(script))[0], 0)
                self.assertEqual(
                    self.run_cli("camera", "run", str(script), "--transport", "mtp")[0],
                    0,
                )
                self.run_cli(
                    "camera",
                    "snapshot",
                    str(Path(tmp, "a.json")),
                    "--transport",
                    "storage",
                )
        self.assertEqual(seen, ["auto", "mtp", "storage"])

    def test_a_default_store_that_cannot_be_written_moves_to_the_fallback(self) -> None:
        # camera 2026-12-12: an old root run left the default store root-owned
        if os.geteuid() == 0:
            self.skipTest("root writes any folder")
        with tempfile.TemporaryDirectory() as tmp:
            default, fallback = Path(tmp, "locked", "camera-saved"), Path(
                tmp, "home", "camera-saved"
            )
            default.parent.mkdir()
            default.write_text(
                json.dumps({"c2": {"value": "1", "read": "app Get_CameraInfo 2"}})
            )
            os.chmod(default.parent, 0o500)
            try:
                with (
                    mock.patch.object(cli, "STATE_DEFAULT", str(default)),
                    mock.patch.object(cli, "STATE_FALLBACK", str(fallback)),
                ):
                    self.assertEqual(cli._state_file(str(default)), fallback)
                    self.assertEqual(
                        json.loads(fallback.read_text())["c2"]["value"], "1"
                    )
                    self.assertEqual(
                        cli._state_file(str(Path(tmp, "given"))), Path(tmp, "given")
                    )
            finally:
                os.chmod(default.parent, 0o700)

    def test_the_shell_over_mtp_opens_our_session_first(self) -> None:
        # usb-tools-5 passes 0x902B/0x902A over MTP only while live_on is set (camera 2026-12-12: no answer)
        for transport, sent in (("mtp", [0x101]), ("storage", [])):
            lives: list[int] = []

            def live(parameter: int) -> int:
                lives.append(parameter)
                return camlink.OK

            link = mock.Mock(live=live)
            with mock.patch.object(camlink, "open_link", lambda allow, t: link):
                self.assertIs(camlink.open_shell(ALLOW, transport), link)
            self.assertEqual(lives, sent, transport)

    def test_a_refusal_during_the_run_says_so(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp, "s.txt")
            script.write_text(
                "send app Get_CameraInfo 447\nsave v value:(\\d+)\nsend app Set_CameraInfo 6 {v}\n"
            )

            class Camera:
                def run(self, line: str) -> str:
                    return "value:5"  # 5 is no ISO value: the Set is refused after the Get was sent

            with mock.patch.object(
                camlink, "open_shell", fake_link(Camera(), lambda: None)
            ):
                status, text = self.run_cli("camera", "run", str(script))
        self.assertEqual(status, 7, text)
        self.assertIn("refused during the run; the lines before it were sent", text)

    def test_a_snapshot_timeout_does_not_mention_a_script(self) -> None:
        session = camshell.Session(camshell.Wrap(Ep(), Silent()))
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(camlink, "open_shell", fake_link(session, lambda: None)),
        ):
            status, text = self.run_cli("camera", "snapshot", str(Path(tmp, "a.json")))
        self.assertEqual(status, 6, text)
        self.assertIn("pull the USB cable", text)
        self.assertNotIn("script", text)

    def test_diff_of_a_json_that_is_not_a_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pa, pb = Path(tmp, "a.json"), Path(tmp, "b.json")
            pa.write_text("[1, 2]")
            pb.write_text("{}")
            status, text = self.run_cli("camera", "diff", str(pa), str(pb))
        self.assertEqual(status, 2, text)
        self.assertNotIn("Traceback", text)

    def test_the_set_up_keeps_root_out_of_the_checkout(self) -> None:
        for text in (camshell.SETUP, camshell.NO_INTERFACE):
            self.assertIn("sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync", text)

    def test_snapshot_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp, "a.json")
            status, text = self.run_cli("camera", "snapshot", str(out), "--dry-run")
            self.assertEqual(status, 0, text)
            self.assertIn("would send 'app tool getmodeinfo'", text)
            self.assertFalse(out.exists())

    def test_diff(self) -> None:
        a = camshell.take_snapshot(LAB.__getitem__, ALLOW)
        b: dict[str, Any] = json.loads(json.dumps(a))
        b["settings"]["447"] = [1, 1, 0, 0, 0]
        with tempfile.TemporaryDirectory() as tmp:
            pa, pb = Path(tmp, "a.json"), Path(tmp, "b.json")
            pa.write_text(json.dumps(a))
            pb.write_text(json.dumps(b))
            status, text = self.run_cli("camera", "diff", str(pa), str(pb))
            self.assertEqual(status, 1, text)
            self.assertIn("setting 447 (Debug Log): 0,0,0,0,0 -> 1,1,0,0,0", text)
            self.assertEqual(self.run_cli("camera", "diff", str(pa), str(pa))[0], 0)

    def test_no_usb_backend(self) -> None:
        with (
            mock.patch.dict(sys.modules, {"usb": None, "usb.core": None}),
            mock.patch.object(sys, "platform", "linux"),
        ):
            with self.assertRaises(UnavailableError) as caught:
                camshell.open_camera()
        self.assertIn("uv sync --extra usb", str(caught.exception))

    def fake_usb(self, dev: mock.Mock) -> tuple[dict[str, Any], mock.Mock]:
        """Return the modules of a fake pyusb whose ``find`` gives ``dev``, and its ``usb.util``."""
        util = mock.Mock(ENDPOINT_OUT=0, ENDPOINT_IN=0x80)
        util.endpoint_direction = lambda address: address & 0x80
        core = mock.Mock()
        core.find.return_value = dev
        usb = mock.Mock(core=core, util=util)
        package = mock.Mock()
        return {
            "usb": usb,
            "usb.core": core,
            "usb.util": util,
            "libusb_package": package,
        }, util

    def fake_camera(self) -> mock.Mock:
        """Return a camera whose disk driver is active, with one bulk OUT and one IN endpoint."""
        intf = mock.MagicMock(bInterfaceNumber=0)
        intf.__iter__.return_value = [
            mock.Mock(bEndpointAddress=0x01),
            mock.Mock(bEndpointAddress=0x81),
        ]
        dev = mock.Mock()
        dev.get_active_configuration.return_value = {(0, 0): intf}
        dev.is_kernel_driver_active.return_value = True
        return dev

    def test_a_usb_error_after_find_exits_6(self) -> None:
        dev = self.fake_camera()
        dev.detach_kernel_driver.side_effect = OSError("[Errno 13] Access denied")
        modules, util = self.fake_usb(dev)
        with (
            mock.patch.dict(sys.modules, modules),
            mock.patch.object(sys, "platform", "linux"),
        ):
            with self.assertRaises(UnavailableError) as caught:
                camshell.open_camera()
        self.assertIn("eject the card's disk", str(caught.exception))
        util.claim_interface.assert_not_called()
        util.dispose_resources.assert_called_once_with(dev)

    def test_a_failed_open_session_gives_the_interface_back(self) -> None:
        dev = self.fake_camera()
        modules, util = self.fake_usb(dev)
        wrap = mock.Mock()
        wrap.return_value.request.side_effect = UnavailableError(camshell.HUNG)
        with (
            mock.patch.dict(sys.modules, modules),
            mock.patch.object(sys, "platform", "linux"),
            mock.patch.object(camshell, "Wrap", wrap),
        ):
            with self.assertRaises(UnavailableError):
                camshell.open_camera()
        util.release_interface.assert_called_once_with(dev, 0)
        dev.attach_kernel_driver.assert_called_once_with(0)

    def test_open_session_0xa000_says_eject(self) -> None:
        dev = self.fake_camera()
        modules, util = self.fake_usb(dev)
        wrap = mock.Mock()
        wrap.return_value.request.return_value = (0xA000, [], b"")
        with (
            mock.patch.dict(sys.modules, modules),
            mock.patch.object(sys, "platform", "linux"),
            mock.patch.object(camshell, "Wrap", wrap),
        ):
            with self.assertRaises(UnavailableError) as caught:
                camshell.open_camera()
        self.assertIn("eject", str(caught.exception))

    def test_no_camera_keeps_the_old_transcript(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script, log = Path(tmp, "s.txt"), Path(tmp, "s.log")
            script.write_text("send help\n")
            log.write_text("the last run\n")
            with mock.patch.object(
                camshell,
                "open_camera",
                side_effect=UnavailableError("no camera 07b4:012e"),
            ):
                status, text = self.run_cli("camera", "run", str(script))
            self.assertEqual(log.read_text(), "the last run\n")
        self.assertEqual(status, 6, text)

    def test_not_root_on_macos(self) -> None:
        with (
            mock.patch.object(sys, "platform", "darwin"),
            mock.patch.object(os, "geteuid", lambda: 501, create=True),
        ):
            with self.assertRaises(UnavailableError) as caught:
                camshell.open_camera()
        self.assertIn(
            "sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync", str(caught.exception)
        )
        self.assertIn("uv sync --extra usb", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
