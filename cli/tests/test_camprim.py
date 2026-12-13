"""Tests of layer 1 of the camera API (``epm2mod.camprim``) against data/cam/allow.json, without a camera.

    uv run python -m unittest cli/tests/test_camprim.py

Each allow.json entry has exactly one primitive; each primitive's line passes the guard and its parser reads the
entry's example answer; values outside allow.json are refused before anything is sent.
"""

from __future__ import annotations

import contextlib
import json
import struct
import sys
import unittest
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Literal, get_args, get_origin, get_type_hints

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import ROOT  # noqa: E402  (puts cli/src on the path)

from epm2mod import camlink, camprim, camshell  # noqa: E402

DATA = json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8"))
#: The other arguments of a primitive whose Literal values are checked.
CALL_VALUES: dict[str, Any] = {"grab": 1, "key": camprim.Key.OK}
ALLOW = camshell.AllowList.load(DATA)


class ScriptLink:
    """A ``camlink.Transport`` whose shell answers with ``answer(line)`` after a real guard passed the line; memory
    from ``words``. Every line sent is kept in ``lines``."""

    def __init__(
        self,
        answer: Callable[[str], str] = lambda line: "",
        words: dict[int, int] | None = None,
        card_script: bool = False,
    ) -> None:
        self.answer, self.words = answer, words or {}
        self.writes: list[tuple[int, list[int]]] = []
        self.guard = camshell.Guard(ALLOW, card_script=card_script)
        self.lines: list[str] = []
        self.lives: list[int] = []

    def peek(self, address: int, length: int) -> bytes:
        return struct.pack("<I", self.words.get(address, 0))[:length].ljust(length, b"\0")

    def live(self, parameter: int) -> int:
        self.lives.append(parameter)
        return camlink.OK

    def has_op(self, code: int) -> bool:
        return True

    def write(self, code: int, params: Sequence[int], data: bytes | None = None) -> int:
        self.writes.append((code, list(params)))
        return 0x2001

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        return camlink.NOT_SUPPORTED, b""

    def events(self) -> tuple[bytes, list[int]]:
        return b"", []

    def shell(self, line: str) -> str:
        why = self.guard.check(line)
        if why:
            raise PermissionError(why)
        self.lines.append(line)
        text = self.answer(line)
        self.guard.learn(line, text)
        return text

    def close(self) -> None:
        pass


#: One call per allow.json entry: the function and its arguments after the link.
CALLS: dict[str, tuple[Callable[..., Any], tuple[Any, ...]]] = {
    "app evstat <keyword>": (camprim.app_evstat, (0x2001205,)),
    "app show dbglvl": (camprim.app_show_dbglvl, ()),
    "app show exec": (camprim.app_show, ("exec",)),
    "app show imdfunc": (camprim.app_show, ("imdfunc",)),
    "app show hist": (camprim.app_show, ("hist",)),
    "app show evque": (camprim.app_show, ("evque",)),
    "app Get_CameraInfo <info>": (camprim.get_camera_info, (6,)),
    "app Get_CameraUserInfo <info>": (camprim.get_camera_user_info, (6,)),
    "app Set_CameraInfo <setting>": (camprim.set_camera_info, (6, 1536)),
    "app Set_CameraUserInfo <setting>": (camprim.set_camera_user_info, (447, 1)),
    **{f"app key {k}": (camprim.app_key, (k,)) for k in ("o", "u", "d", "l", "r", "m", "i", "zd")},
    "app tool getmodeinfo": (camprim.getmodeinfo, ()),
    "app tool getmodeconf": (camprim.getmodeconf, ()),
    "prm getval <num>": (camprim.prm_getval, ("0x0db1",)),
    "prm getstr <num>": (camprim.prm_getstr, ("3505",)),
    "prm getval_def <num>": (camprim.prm_getval_def, ("3505",)),
    "prm getstr_def <num>": (camprim.prm_getstr_def, ("3505",)),
    "prm getdevice <num>": (camprim.prm_getdevice, ("3505",)),
    "prm chkload": (camprim.prm_chkload, ()),
    **{
        what: (camprim.debug_dump, (what,))
        for what in (
            "take dbginfo",
            "cam dbginfo",
            "cam mem",
            "rec dbginfo",
            "play info",
            "lens data lens",
            "exp info",
            "ui key okey",
            "file dbginfo",
            "mec info",
        )
    },
    "mov exec 1": (camprim.mov_exec, (1,)),
    "mov exec 2": (camprim.mov_exec, (2,)),
    "mov through": (camprim.mov_through, ()),
    "play dbglv": (camprim.play_dbglv, ()),
    "lens confdata lens": (camprim.lens_confdata, ("lens",)),
    "lens confdata adapter": (camprim.lens_confdata, ("adapter",)),
    **{f"lens {n}": (camprim.lens_switch, (n,)) for n in ("fcslimitsw", "llpsw", "pow", "polling")},
    "ui key skey <skey> <bit>": (camprim.ui_key, (camprim.Key.INFO, 0)),
    "ui key pwr_fact": (camprim.ui_power_factor, ()),
    "pwr vbat": (camprim.pwr_vbat, ()),
    **{f"pwr {n}": (camprim.pwr, (n,)) for n in ("vac", "tmp", "get_src", "level")},
    "pwr pbhtmp": (camprim.pwr_pbhtmp, ()),
    "file pwd": (camprim.file_pwd, ()),
    "file cd /": (camprim.file_cd_root, ()),
    "file ls -l": (camprim.file_ls, ()),
    "file rawread <lba>": (camprim.file_rawread, (0,)),
    "file rawread -c <lba> <sector>": (camprim.file_rawread_cluster, (46273, 0)),
    "file memdump EPM2MEM.BIN <memaddr> <memlen>": (camprim.file_memdump, (0x7E47B368, 256)),
    **{
        f"file memdump EPM2S<grab>{p}.BIN {r}": (camprim.file_memdump_grab, (1, p))
        for p, r in camprim.GRAB_PARTS.items()
    },
    "damage get": (camprim.damage_get, ()),
    "res": (camprim.res, ()),
    "help": (camprim.shell_help, ()),
    "echo <word>": (camprim.echo, ("marker",)),
    "mcon Get_CameraInfo <info>": (camprim.mcon_get_camera_info, (6,)),
    "mcon if camera_get": (camprim.mcon_camera_get, ("camera_get",)),
    "mcon if camera_get2": (camprim.mcon_camera_get, ("camera_get2",)),
    "sdk api <query>": (camprim.sdk_api, ("A21",)),
}
#: The camera's answer to a `mov exec` it took (camera 2026-12-12; the lab's example has none).
MOV_ANSWERS = {
    "mov exec 1": "mov_dbg_exec \n 00000001\nmov debug commands MOV_CMD_RECORD_START\n",
    "mov exec 2": "mov_dbg_exec \n 00000002\nmov debug commands MOV_CMD_RECORD_END\n",
}


def example_answer(entry: dict[str, Any]) -> str:
    """The answer in an entry's example: without the ``> line`` it starts with, the ``...`` and the notes."""
    if entry["line"] in MOV_ANSWERS:
        return MOV_ANSWERS[entry["line"]]
    lines = entry["example"].splitlines()
    if lines and lines[0].startswith("> "):
        lines = lines[1:]
    lines = [line for line in lines if line.strip() != "..." and not line.startswith("(")]
    if lines and lines[0] == "@S" and "@E" not in lines:
        lines.append("@E")  # the example is shortened
    return "\n".join(lines) + "\n"


def entry_pattern(entry: dict[str, Any]) -> Any:
    """The guard's pattern of one entry alone."""
    return camshell.AllowList.load({**DATA, "lines": [entry]}).patterns[0]


class RegistryTests(unittest.TestCase):
    def test_each_entry_has_exactly_one_primitive(self) -> None:
        lines = [entry["line"] for entry in DATA["lines"]]
        self.assertEqual(len(lines), len(set(lines)))
        self.assertEqual(sorted(camprim.COMMANDS), sorted(lines))
        self.assertEqual(sorted(CALLS), sorted(lines))

    def test_a_line_cannot_have_two_primitives(self) -> None:
        with self.assertRaises(ValueError):
            camprim.command("pwr level")(lambda link: None)

    def test_the_sdk_queries_are_those_of_allow_json(self) -> None:
        self.assertEqual(list(get_args(camprim.SdkQuery)), DATA["sdk_queries"])

    def test_each_literal_value_sends_an_allowed_line(self) -> None:
        allow = camshell.AllowList.load(DATA)
        functions = {f for f in camprim.COMMANDS.values()}
        checked = 0
        for function in functions:
            hints = get_type_hints(function)
            for name, hint in hints.items():
                if get_origin(hint) is not Literal or name == "return":
                    continue
                for value in get_args(hint):
                    sent: list[str] = []
                    link = ScriptLink(lambda line: "")
                    link.shell = lambda line, sent=sent: sent.append(line) or ""  # type: ignore[method-assign]
                    arguments = {n: CALL_VALUES.get(n, 1) for n in hints if n not in ("link", "return", name)}
                    if function is camprim.sdk_api:
                        arguments["arguments"] = DATA["sdk_query_args"].get(value, [""])[0]
                    with contextlib.suppress(camprim.ReplyError, ValueError, IndexError, KeyError):
                        function(link, **{name: value}, **arguments)
                    guard = camshell.Guard(allow, card_script=function is camprim.file_memdump_grab)
                    guard.learn("file cd /")  # a memdump goes after it
                    with self.subTest(f"{function.__name__}({name}={value!r})"):
                        self.assertTrue(sent)
                        self.assertIsNone(guard.check(sent[0]), sent[0])
                    checked += 1
        self.assertGreater(checked, 40)

    def test_the_codes_are_those_of_allow_json(self) -> None:
        self.assertEqual({int(k) for k in DATA["keys"]}, {int(k) for k in camprim.Key})
        self.assertEqual(set(camlink.LIVE_PARAMETERS), {int(m) for m in camprim.LiveMode})


class ExampleTests(unittest.TestCase):
    """Each primitive sends one line of its entry, the guard passes it, and it parses the entry's example."""

    def test_each_entry(self) -> None:
        for entry in DATA["lines"]:
            with self.subTest(entry["line"]):
                function, args = CALLS[entry["line"]]
                self.assertIs(camprim.COMMANDS[entry["line"]], function)
                answer = example_answer(entry)
                link = ScriptLink(lambda line: answer, card_script="EPM2S" in entry["line"])
                if entry["line"].startswith("file memdump"):
                    link.guard.learn("file cd /", "sd: /")
                function(link, *args)
                self.assertEqual(len(link.lines), 1, link.lines)
                self.assertTrue(entry_pattern(entry).match(link.lines[0]), link.lines[0])


class ParseTests(unittest.TestCase):
    """The parsed answers of the examples, as the camera printed them."""

    @staticmethod
    def parse(line: str) -> Any:
        entry = next(e for e in DATA["lines"] if e["line"] == line)
        function, args = CALLS[line]
        answer = example_answer(entry)
        link = ScriptLink(lambda sent: answer, card_script=True)
        link.guard.learn("file cd /", "sd: /")
        return function(link, *args)

    def test_values(self) -> None:
        self.assertEqual(self.parse("app Set_CameraInfo <setting>"), 1536)
        self.assertEqual(self.parse("pwr level"), 100)
        self.assertEqual(self.parse("pwr vbat"), (0x334, 0xCD))
        self.assertIsNone(self.parse("pwr pbhtmp"))
        self.assertEqual(self.parse("pwr get_src"), 0x200)
        self.assertEqual(self.parse("lens polling"), 1)
        self.assertEqual(self.parse("mcon if camera_get2"), 1)
        self.assertEqual(self.parse("prm getval <num>"), camprim.PrmValue(1, 0x603B4740, (0,)))
        self.assertEqual(self.parse("prm chkload"), ("FlD", "ElR", "BlD", "MlR"))

    def test_records(self) -> None:
        self.assertEqual(
            self.parse("lens confdata lens"), camprim.LensInfo((0, 0, 14, 10, 0, 0), "ABJG27304", 1004)
        )
        self.assertEqual(self.parse("lens confdata adapter").serial, "")
        key = self.parse("ui key skey <skey> <bit>")
        self.assertEqual((key.event, key.state), (0x1205, 0))
        files = self.parse("file ls -l")
        self.assertEqual(files[2], camprim.FileEntry(0x20, 6, 337920, "2026/12/ 7  7:40:46", "EPM2LOG.BIN"))
        sector = self.parse("file rawread -c <lba> <sector>")
        self.assertEqual((sector.status, sector.lba), (0, 23821824))
        self.assertEqual(sector.data[:5], b"E-PM2")
        self.assertEqual(len(sector.data), 48)
        self.assertEqual(self.parse("file memdump EPM2MEM.BIN <memaddr> <memlen>"), 0)
        self.assertEqual(self.parse("mov exec 1").command, "MOV_CMD_RECORD_START")
        self.assertEqual(self.parse("mov exec 2").command, "MOV_CMD_RECORD_END")
        self.assertEqual(self.parse("res")["RES_MODE_SOUND"], 2)
        self.assertIn("pwr", self.parse("help"))
        self.assertEqual(self.parse("app tool getmodeconf"), {40: (0, 2), 692: (25, 4)})

    def test_sdk_api(self) -> None:
        reply = self.parse("sdk api <query>")
        self.assertEqual((reply.method, reply.words), ("CameraCommon::getModeDialState", ("API_MODE_DIAL_P",)))
        answer = example_answer({"line": "", "example": DATA["sdk_examples"]["l06"]["example"]})
        l06 = camprim.sdk_api(ScriptLink(lambda line: answer), "l06")
        self.assertEqual(camprim.counters(l06)["RELEASE"], 0x339E)
        f20 = camprim.sdk_api(ScriptLink(lambda line: "MediaCtrl::isMediaWriting, 0\nOLY_FALSE\n"), "F20", "2")
        self.assertIn("OLY_FALSE", f20.words)

    def test_a_cut_table_and_a_strange_answer_raise(self) -> None:
        with self.assertRaises(camprim.ReplyError):
            camprim.getmodeinfo(ScriptLink(lambda line: "@S\n@D0,0,0,0,0,0\n"))
        with self.assertRaises(camprim.ReplyError) as caught:
            camprim.get_camera_info(ScriptLink(lambda line: "ERR\n"), 6)
        self.assertIn("app Get_CameraInfo 6", str(caught.exception))
        table = camprim.getmodeinfo(ScriptLink(lambda line: "@S\n@D2,-85,-85,-85,0,0\n@E\n"))
        self.assertEqual(table, {2: (-85, -85, -85, 0, 0)})


class RefusalTests(unittest.TestCase):
    """A value outside allow.json is refused by the guard and nothing is sent."""

    def test_out_of_range(self) -> None:
        link = ScriptLink(lambda line: "value:0\n")
        for call in (
            lambda: camprim.get_camera_info(link, 1035),  # not an info id
            lambda: camprim.set_camera_info(link, 6, 7),  # a value the lab never showed
            lambda: camprim.set_camera_info(link, 5, 0),  # not a setting of allow.json
            lambda: camprim.file_rawread_cluster(link, 1, 8),  # sector 0 to 7
            lambda: camprim.file_memdump(link, 0x7E47B368, 256),  # no `file cd /` first
            lambda: camprim.file_memdump_grab(link, 1, "A"),  # a grab over the cable
            lambda: camprim.echo(link, "two words"),
            lambda: camprim.sdk_api(link, "F07"),  # formats the card
            lambda: camprim.app_evstat(link, 0x2000087),  # playback
        ):
            with self.assertRaises(PermissionError):
                call()
        self.assertEqual(link.lines, [])

    def test_a_value_read_from_this_camera_may_be_written_back(self) -> None:
        link = ScriptLink(lambda line: "value:-85\n")
        self.assertEqual(camprim.get_camera_info(link, 2), -85)
        camprim.set_camera_info(link, 2, -85)
        with self.assertRaises(PermissionError):
            camprim.set_camera_user_info(link, 2, -85)  # read from the current store only


class MemoryTests(unittest.TestCase):
    def test_the_state_words(self) -> None:
        link = ScriptLink(
            words={
                camprim.MOV_STATE: 6,
                camprim.MOV_CONTEXT: camprim.MOV_FN_RECORDING,
                camprim.GUI_STATE: 0x5100,
                camprim.MEDIA_OVERRIDE: 0xFFFF,
                camprim.MEDIA_STATE: 0xF000,
                camprim.LIMIT: 47850,
                camlink.WRITES_OFF_WORD: 41,
                camprim.RING_ENTRY: 0x652B2400,
                camprim.SHOWN: 0xBD73E000,
            }
        )
        self.assertEqual(camprim.mov_task_state(link), 6)
        self.assertEqual(camprim.mov_task_function(link), camprim.MOV_FN_RECORDING)
        self.assertEqual(camprim.gui_state(link), 0x5100)
        self.assertEqual(camprim.media_state(link), 0xF000)
        link.words[camprim.MEDIA_OVERRIDE] = 0x1001
        self.assertEqual(camprim.media_state(link), 0x1001)
        self.assertEqual(camprim.recorder_limit(link), 47850)
        self.assertEqual(camprim.card_write_switch(link), 41)
        self.assertEqual(camprim.stream_address(link), 0x652B2400)
        self.assertEqual(camprim.shown_page(link), 0xBD73E000)
        self.assertEqual(set(camprim.movrec_stop_words(link)), set(camprim.STOP_WORDS))

    def test_live_and_peek(self) -> None:
        link = ScriptLink(words={0xA0000000: 7})
        self.assertEqual(camprim.live(link, camprim.LiveMode.SHOOT_WRITES_OFF), camlink.OK)
        self.assertEqual(link.lives, [0x101])
        self.assertEqual(camprim.peek(link, 0xA0000000, 4), b"\x07\0\0\0")

    def test_video_samples(self) -> None:
        raw = bytearray(camprim.VIDEO_SAMPLES * camprim.SAMPLE_SIZE)
        struct.pack_into("<I", raw, 0x50, 9)  # frame 9 at a cached address, in flight
        struct.pack_into("<I", raw, 0x58, 0x652B2400)
        struct.pack_into("<II", raw, 0x64, 0x1001, 1)
        struct.pack_into("<I", raw, camprim.SAMPLE_SIZE + 0x50, 10)  # frame 10, done
        struct.pack_into("<I", raw, camprim.SAMPLE_SIZE + 0x58, 0xA52C2400)
        table = camprim.video_samples(lambda a, n: bytes(raw[:n]), 0xA0000000)
        self.assertEqual(table[9], camprim.VideoSample(0xA52B2400, 0x1001, 1))
        self.assertEqual(table[10], camprim.VideoSample(0xA52C2400, 0, 0))


if __name__ == "__main__":
    unittest.main()
