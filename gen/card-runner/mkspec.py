"""Write the card runner, version 4 (version 3 with the row named Run Custom Script; experiments/2026-12-08-armed-start/NOTES.md, experiments/2026-12-08-runner-2/NOTES.md): two specs, a log dictionary and the
build description. A developer test tool: a build description that names it carries "developer_tool": true, and
`tools/buildlint.py` keeps it out of every other one.

    uv run python gen/card-runner/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

data/specs/custom-menu-rows-7.json takes the place of custom-menu-rows-6. It is custom-menu-rows-6 with one row more
at the end of group J, after Debug Log (setting 448, list 595).
  item table: 86 rows + the end group, moved into the bytes of the `sdk api` handlers n13.. (the strict reference
    test below), the 10 address loads re-pointed; those handlers' table words point at a stock `clr d0; retf`;
  child list: 87 entries, moved to 0x7EBF1FC0 (where custom-menu-rows-6's item table was), the 11 page records
    re-pointed;
  row constants: last index 85, count 86, row-state array 172 B; rows in group J 8 -> 9.

data/specs/card-runner-10.json goes last: the row's picker (list 595's descriptor re-keyed to setting 448 with Off = 1
and On = 0, its value -> text list), the code and the deny-list in the bytes of `sdk api` handlers from p13 on (as
many as the code needs), the jump of log-menu's T_GUI to card-looks' T_GUI re-pointed through R_GUI, the log flush's
first instruction a jump to R_TASK, and the dictionary's build id in the flush's block header. The deny-list comes
from data/cam/script-deny.json. The spec's keys `_stamp_seed` and `_stamp_byte` give the start value of a script's stamp for this
build: the seed plus the byte at an address that the Disable IBIS variant's specs change (`epm2mod script`). The operation codes, the key
table, the magic and the size limit of runner.s come from data/cam/script.json, which `epm2mod script` reads too. data/specs/card-runner.json (the text runner of the build combined-2) and
data/specs/card-runner-2.json (runner 2 of the build runner-2, without the stored arm) and
data/specs/card-runner-3.json (the build armed-1, camera-tested 2026-12-08: the row is named Run EPM2CMD.BIN and
shows no value while the arm is stored) and data/specs/card-runner-4.json to data/specs/card-runner-9.json (the builds
armed-2 and myset-panel-1 to myset-panel-5; myset-panel-1, -3 and -4 ran on the camera on
2026-12-09: this version's code with those builds' log dictionary and stamp) are committed spec files; this script made them at earlier commits and no
longer does.
"""

import copy
import functools
import hashlib
import json
import os
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
import mkspec_log as L  # noqa: E402
import importlib.util  # noqa: E402

_s = importlib.util.spec_from_file_location("lss_menu_mkspec", os.path.join(ROOT, "gen", "lss-menu", "mkspec.py"))
_m = importlib.util.module_from_spec(_s)
sys.path.insert(0, os.path.join(ROOT, "gen", "lss-menu"))
_s.loader.exec_module(_m)
BASE, Ops, image, spec = _m.BASE, _m.Ops, _m.image, _m.spec

BUILD, NAME, LABEL = "iso-low-4", "myset-panel-6", "2027.01.09"
# the test record that `epm2mod build pin` wrote into data/builds/myset-panel-6.json (docs/camera-log/2026-12-09-myset-panel-6.md)
PINNED_SHA256, CAMERA_TESTED = "05e4375895271a932e1d4bd9777cb5fd8088fcd212ff31f859cba0d66d8f6199", "2026-12-09"
# the menu screens that differ from the base build's on purpose (the menu comparison; names of the emulator's menu crawl)
MENU_DIFFERS = (
    ("custrows01.04", "Custom Menu B, Button Function: the help text of the entries Myset1 to Myset4 of the button lists"),
    ("custrows01.05", "Custom Menu B: the list has one row more, Mysets for iAUTO, so the crawl sees its last rows in another unit"),
    ("custrows01.06", "Custom Menu B: the list has one row more, Mysets for iAUTO, so the crawl sees its last rows in another unit"),
    ("custrows01.07", "Custom Menu B: the list has one row more, Mysets for iAUTO, so the crawl sees its last rows in another unit"),
    ("custrows02.00", "Custom Menu B: the row Mysets for iAUTO, its picker and its help text"),
    ("custrows10.03", "Custom Menu J: the page of Debug Log has one row more"),
    ("custrows10.04", "Custom Menu J: the row Run Custom Script of the card runner, a developer tool"),
    ("custrows10.05", "Custom Menu J: its last rows, one place later because Custom Menu B has one row more"),
)
# the features this test build carries besides the runner, after the base build's specs (experiments/2026-12-08-combined-1)
EXTRA = ["data/specs/%s.json" % s for s in ("artbkt-names", "myset-button-2", "myset-coverage", "myset-log-2",
                                             "myset-modescreen-3", "myset-panel-4")]
LOG_OLD, LOG_NEW = "log-menu-3", "log-menu-4"     # the base build's log spec, and the one this build has in its place
OLD, ROWS7, CODE = "custom-menu-rows-6", "custom-menu-rows-9", "card-runner-10"
LOOKS_OLD, LOOKS_NEW = "card-looks-9", "card-looks-10"   # the film loader with the help text 1512 in its text table
NOTES = ("experiments/2026-12-08-armed-start/NOTES.md, experiments/2026-12-08-runner-2/NOTES.md, "
         "experiments/2026-12-07-card-runner/NOTES.md")
# custom-menu-rows-7 is also the text runner's (the test build combined-2, in git at 1b231d81): its description stays as it was made
NOTES7 = "experiments/2026-12-07-card-runner/NOTES.md, experiments/2026-12-08-combined-1/NOTES.md, experiments/2026-12-08-combined-2/NOTES.md"

# custom-menu-rows-7
OLD_ITEMS, OLD_KIDS = 0x7EBF1FC0, 0x7EE3CBF4
B_HELP = 1512                                    # "Show saved Mysets on the mode / screen in place of iAUTO.": the film loader's text
                                                 # table (gen/stock-films/loader.py) points the id at it in the loaded
                                                 # language; no free text id has room for a sentence in every language
                                                 # (experiments/2026-12-07-myset-issue40/NOTES.md section 2)
OLD_ROWS, ROWS = 85, 87
# the row Mysets for iAUTO in group B (Button/Dial), after its four stock rows (Button Function, Dial Function, Dial
# Direction, the lock row), where the E-PL5 has Mode Dial Function: {group 1, text 1511, setting 442, order 3, help
# 1512, value list 652}; data/specs/myset-modescreen-3.json has the text and the list
B_AT, B_ROW, B_KID = 16, (1, 1511, 442, 3, B_HELP, 652, 0), (652, 442)
GROUP_B = 0x7E8EE850 + 2 * 1
SETTING, TAG, LIST = 448, 0xD7A1, 595            # tier-1 dormant setting (look-editor settings.md), a list page no
                                                 # table names (spot-af's scripts/menu_free_lists.py on snap-focus)
T_LABEL, T_HELP = 1475, 1477                     # E-M5 texts in no E-PM2 row: the help of Half Way Rls With IS and
                                                 # of LV Close Up Mode (1474 and 1476, their labels, are snap-focus's)
GROUP_J = 0x7E8EE850 + 2 * 9
CONSTS = {                                       # custom-menu-rows-6's value -> this spec's value
    "2daa00": ("2dae00", "clear the row-state array, 170 -> 174 bytes"),
    "a554": ("a556", "cmp last index 84 -> 86"),
    "aa55": ("aa57", "cmp row count 85 -> 87"),
    "8554": ("8556", "wrap to last index 84 -> 86"),
    "8054": ("8056", "wrap to last index 84 -> 86"),
    "a054": ("a056", "cmp last index 84 -> 86"),
}

# the `sdk api` table: 636 x {name, method name, handler}
SDK_TABLE, SDK_N = 0x7EBF8180, 636
STUB = 0x7E611AE7                                # stock `clr d0; retf` (segment 1), as space-proof and iso-low-4 used
N_FIRST = "n13"                                  # the item table: n13-n26 (n27 is iso-low-4's)
# Runs of `sdk api` handlers that pass the strict test (each asserted below). Only the printing groups p (PENPAL),
# m (EasyPrint, the Myset code), n (CustomPrint) and T (DPOF) may be taken: the owner's rule of 2026-12-08
# (experiments/2026-12-08-combined-1/NOTES.md). One section per run.
FIRST, LAST_ALLOWED = "p13", "p33"               # the code's run: from p13, as many handlers as it needs, at most to p33
ALIASES = (0, 0x40000000, (0x402C0020 - BASE) & 0xFFFFFFFF, (0x402C0020 - BASE + 0x40000000) & 0xFFFFFFFF)

# card-runner
DESC, VT_WORD = 0x7F00BFFC, 0x7F014614 + 4 * LIST
OFFON = 0x7F008CC0                               # list 200's items: Off (text 1371, value 0), On (198, 1)
DLOG_VT = 0x7EE3CF04                             # Debug Log's value -> text list (0 Off, 1 On)
TGUI_JMP = 0x7EBF2753                            # the last instruction of log-menu's T_GUI: jmp card-looks' T_GUI
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)                 # the log flush (task USRTEST_B's entry)
LANG, LANG_SPAN = 0xBFF3D000, 0x43000
EVENTS = [
    ("cmd_arm", "The row Run Custom Script (Run EPM2CMD.BIN before armed-2) was set to On, or its stored arm (value 2, written over the USB cable) was "
     "seen at live view. state = the GUI state; what = 1 armed (runs at live view), 2 not armed: a run is armed or "
     "under way, 3 not armed: On at a session's first GUI state, 4 armed by the stored arm",
     [{"name": "state", "format": "hex"}, {"name": "what", "format": "dec"}]),
    ("cmd_start", "The runner read EPM2CMD.BIN and its stamp fits: size in bytes, the stamp",
     [{"name": "size", "format": "dec"}, {"name": "stamp", "format": "hex"}]),
    ("cmd_op", "An operation before it runs (keys, set, get, shell line; a wait has no record): op.offset = its "
     "offset in the file, op.code = its first byte (128: a shell line); at.state = the GUI state before it, "
     "at.row and at.tab = the menu's cursor bytes 0x602BE490 and 0x602BE48C",
     [{"name": "op", "format": "hex", "fields": [{"name": "offset", "shift": 0, "bits": 16, "format": "dec"},
                                                 {"name": "code", "shift": 16, "bits": 8, "format": "dec"}]},
      {"name": "at", "format": "hex", "fields": [{"name": "state", "shift": 0, "bits": 16, "format": "hex"},
                                                 {"name": "row", "shift": 16, "bits": 8, "format": "dec"},
                                                 {"name": "tab", "shift": 24, "bits": 8, "format": "dec"}]}]),
    ("cmd_val", "The result of a get (value = the setting's value) or of a shell line (value = the parser's return "
     "value, op.length = the answer's bytes): op.offset = the operation's offset. A cmd_op of a shell line without "
     "its cmd_val is a line that did not return",
     [{"name": "op", "format": "hex", "fields": [{"name": "offset", "shift": 0, "bits": 16, "format": "dec"},
                                                 {"name": "length", "shift": 16, "bits": 16, "format": "dec"}]},
      {"name": "value", "format": "sdec"}]),
    ("cmd_data", "Eight bytes of a shell line's answer, in order after its cmd_val: the answer's first 96 bytes",
     [{"name": "text0", "format": "hex"}, {"name": "text4", "format": "hex"}]),
    ("cmd_end", "The run ended; the flush and the end signal (three half presses) follow. end.status: 0 every "
     "operation ran, 2 a shell line is on the deny-list, 3 no EPM2CMD.BIN, 4 longer than 2048 B, 5 no live view in "
     "120 s, 6 no console capture, 7 the file does not read or is shorter than its header, 8 not a script of this "
     "format or a malformed operation, 9 the stamp is not this build's stamp of the file; nothing ran unless the "
     "status is 0. end.offset = the offset of the last operation looked at; state = the GUI state",
     [{"name": "end", "format": "hex", "fields": [{"name": "status", "shift": 0, "bits": 8, "format": "dec"},
                                                  {"name": "offset", "shift": 16, "bits": 16, "format": "dec"}]},
      {"name": "state", "format": "hex"}]),
    ("cmd_armrun", "The run that follows was started by the stored arm. Before this record the runner wrote the "
     "stored value of the row back to 1 (Off) and saved the settings bank: stored = the row's stored value read back (1: the arm is "
     "cleared), save = the bank save's result (0 saved). The run's cmd_start, or its cmd_end with the reason of a "
     "refusal, comes next",
     [{"name": "stored", "format": "dec"}, {"name": "save", "format": "sdec"}]),
]
FIRST_ID = 13 * 256                              # ranges 10, 11, 12 are taken on other branches
TEXTS = {T_LABEL: "Run Custom Script",
         T_HELP: "On, then live view: runs\r\nthe script EPM2CMD.BIN\r\nfrom the card. Test tool."}
VARB = 0x7EC1C7C0                                # the check list of the Image Stabilizer row: 0x54, and 0x3E in the
                                                 # Disable IBIS variant (data/specs/no-ibis-menu.json), whose menus differ
# the compiled form of a script: one table file for this generator and for `epm2mod script`
FORMAT = json.load(open(os.path.join(ROOT, "data", "cam", "script.json")))["format"]
KEYS = tuple(k["code"] for k in FORMAT["keys"])   # OK, up, down, left, right, MENU, INFO, Fn: operations 0x00-0x07
OPCODES = FORMAT["ops"]
assert [OPCODES[k] for k in ("wait", "pace", "set", "set_current", "get")] == list(range(OPCODES["wait"], OPCODES["wait"] + 5))
assert len(KEYS) <= OPCODES["wait"] < OPCODES["shell"] == 0x80    # runner.s tells the kinds apart by these ranges
EXTRA_WHAT = ("; with ART BKT while shooting, each JPEG records the name of the film simulation it is developed with, and with Debug Log On the log records each frame's entry and the name written; Myset button: a button set to Myset1 to Myset4 switches to that Myset with one press and back with the next, instead of working only while it is held; the screen that MENU opens can leave a Myset, and a Myset is left when no button is set to it; a Myset stores Peaking, Lowest S/S Setting, the three Spot Metering rows and Preset MF distance; Spot Hilight is no longer set to On by Reset/Myset, Myset n, Yes; with Debug Log On the log records each press of a Myset button, each Myset save and recall, each start, the values of the six rows at each of them and every write of the Spot Hilight setting; the shooting icons show again after a press; Mysets on the top menu: Custom Menu B. Button/Dial has a row Mysets for iAUTO (Off by default), whose help reads \"Show saved Mysets on the mode screen in place of iAUTO.\" in every menu language; with it On the top menu's iAUTO position offers the saved Mysets (up and down step through them, the text line names the Myset), and OK loads one with its own shooting mode; the top menu leaves it; with Debug Log On the log records each top-menu open, step and choice and, at each Myset record, the shooting mode, Picture Mode, ART entry, WB, WB shift, exposure compensation, AF target and tone curve; on that position the top menu shows the saved Mysets as My1 to My4 on the position's pale strip, as it shows P, A, S and M, the one that OK loads in blue, and while the cursor is on another position a label with that Myset's name stands over iAUTO's; with Debug Log On the log records each time these are drawn or removed, with the Mysets listed and the one chosen; with Debug Log On the log writes the film_stage record once per change on each processor, not once per frame while the peaking lines show")
# the description leads with what a photographer gets; the test tool's row is its last clause
WHAT = ("; a test tool: Custom Menu J has a row Run Custom Script (Off by default) that runs only script files that "
        "carry the stamp of the computer's check, when it is set to On or, once, when its stored value is written "
        "as 2 over the USB cable")


def stamp_seed(bid):
    """Return the start value of a script's stamp for this build: its name, its label and its event list."""
    return int.from_bytes(hashlib.sha256(("%s %s " % (NAME, LABEL)).encode() + bid).digest()[:4], "little")


def deny_tables():
    """Return the two deny tables of data/cam/script-deny.json as bytes: {u8 length, characters} entries, a 0 after each table."""
    d = json.load(open(os.path.join(ROOT, "data", "cam", "script-deny.json")))
    one = [e["prefix"] for e in d["shell"]] + ["sdk api "]
    two = [e["prefix"] for e in d["sdk_api"]]
    enc = lambda xs: b"".join(bytes([len(x)]) + x.encode() for x in xs)  # noqa: E731
    return enc(one[:-1]), enc(two)


def handlers(blk):
    """Return {name: (start, end, table word address)} of the `sdk api` handlers: each up to the next handler."""
    get = lambda a, n: blk[a - BASE:a - BASE + n]  # noqa: E731
    rows = []
    for i in range(SDK_N):
        np_, _, h = struct.unpack("<III", get(SDK_TABLE + 12 * i, 12))
        nm = get(np_, 8).split(b"\0")[0].decode()
        rows.append((h, nm, SDK_TABLE + 12 * i + 8))
    rows.sort()
    return {nm: (h, rows[k + 1][0], w) for k, (h, nm, w) in enumerate(rows[:-1])}


def run_of(hs, first, last=None, need=None):
    """Return the handlers from `first` in address order: up to `last`, or until `need` bytes are covered."""
    order = sorted(hs, key=lambda n: hs[n][0])
    k, out = order.index(first), []
    while True:
        nm = order[k]
        assert not out or hs[out[-1]][1] == hs[nm][0], "not contiguous at %s" % nm
        out.append(nm)
        if nm == last or (need is not None and hs[nm][1] - hs[first][0] >= need):
            return out
        k += 1


def strict(blk, hs, names, work):
    """The strict reference test (free-area notes of exp/combined-probe, section 3): every byte offset of the run,
    in all four address aliases, over the whole base image, is found only as each handler's own table word; no
    word points inside a handler but at its first byte; no call, jump or branch of the stock code from outside lands
    inside (build/map/linear.txt)."""
    lo, hi = hs[names[0]][0], hs[names[-1]][1]
    want = sorted((hs[n][2], hs[n][0], 0) for n in names)
    for n in names:
        assert blk[hs[n][2] - BASE:hs[n][2] - BASE + 4] == struct.pack("<I", hs[n][0]), n
    wins = []
    for al in ALIASES:
        a0, a1 = (lo + al) & 0xFFFFFFFF, (hi - 1 + al) & 0xFFFFFFFF
        for top in sorted({a0 >> 16, a1 >> 16}):
            pat, i = struct.pack("<H", top), -1
            while (i := blk.find(pat, i + 1)) >= 0:
                if i < 2:
                    continue
                w = struct.unpack_from("<I", blk, i - 2)[0]
                a = (w - al) & 0xFFFFFFFF
                if lo <= a < hi:
                    wins.append((BASE + i - 2, a, al))
    assert sorted(set(wins)) == want, "a window into the run besides the table words: %s" % (
        [(hex(x), hex(y), hex(z)) for x, y, z in sorted(set(wins)) if (x, y, z) not in want])
    hits = L.branch_targets_inside([(hs[n][0], hs[n][1] - hs[n][0]) for n in names], blk, work)
    assert not hits, hits
    into = [(hex(site), op, hex(t)) for site, op, t in transfers() if lo <= t < hi and not lo <= site < hi]
    assert not into, "a call, jump or branch into the run: %s" % into
    return lo, hi


@functools.cache
def transfers():
    """Return (site, mnemonic, target) of every direct call, jump and branch of the stock image's linear disassembly
    build/map/linear.txt (the firmware map of `uv run epm2mod repo init`, not committed)."""
    path = os.path.join(ROOT, "build", "map", "linear.txt")
    assert os.path.exists(path), "%s is missing: make it with `uv run python tools/fwmap.py build`" % path
    rx = re.compile(r"^\s*([0-9a-f]+):\t[^\t]*\t(call|calls|jmp|b[a-z]+)\t0x([0-9a-f]+)\b", re.M)
    out = [(int(a, 16), op, int(t, 16)) for a, op, t in rx.findall(open(path).read())]
    assert len(out) > 300000, "build/map/linear.txt has %d transfers: rebuild it with tools/fwmap.py" % len(out)
    return out


def rows7(specs, blk, hs, work):
    before = specs[:specs.index("data/specs/%s.json" % OLD)]
    o = Ops(*image(before))
    old = json.load(open(os.path.join(ROOT, "data", "specs", OLD + ".json")))
    need = (ROWS * 16) + 2
    names = run_of(hs, N_FIRST, need=need)
    assert "n27" not in names, names
    lo, hi = strict(blk, hs, names, work)
    stock = image([])[0]
    for n in names:
        assert blk[hs[n][0] - BASE:hs[n][1] - BASE] == stock[hs[n][0] - BASE:hs[n][1] - BASE], "%s is in use" % n
    items = lo
    kids_new = OLD_ITEMS
    for x in old["ops"]:
        a, note = x.get("_addr"), x["_note"]
        if a == "0x%08X" % OLD_ITEMS:
            t = bytes.fromhex(x["new"])
            assert len(t) == OLD_ROWS * 16 + 2 and t[-2:] == struct.pack("<H", 98)
            last = struct.unpack_from("<HHIHHHH", t, (OLD_ROWS - 1) * 16)
            assert last == (9, 1507, 447, 7, 1508, 608, 0), "the last row is not Debug Log: %s" % (last,)
            row = struct.pack("<HHIHHHH", 9, T_LABEL, SETTING, 8, T_HELP, LIST, 0)
            t = t[:-2] + row + t[-2:]
            at = B_AT * 16
            assert [struct.unpack_from("<H", t, i * 16)[0] for i in range(B_AT - 4, B_AT + 1)] == [1, 1, 1, 1, 2]
            t = t[:at] + struct.pack("<HHIHHHH", *B_ROW) + t[at:]
            o.add(items, t, "Custom Menu item table, 87 rows + the end group 98: the 85 rows of "
                  "custom-menu-rows-6, {group 1 (B), text 1511 'Mysets for iAUTO', setting 442, order 3, help 1512, "
                  "value list 652, 0} at index 16, after B's four stock rows, and {group 9 (J), text %d 'Run "
                  "EPM2CMD.TXT', setting %d, order 8, help %d, "
                  "value list %d, 0} at the end, after Debug Log; in the bytes of the `sdk api` handlers %s-%s "
                  "(0x%08X-0x%08X, %d B, the table needs %d B)" % (T_LABEL, SETTING, T_HELP, LIST, names[0],
                                                                    names[-1], lo, hi, hi - lo, need))
        elif a == "0x%08X" % OLD_KIDS:
            k = bytes.fromhex(x["new"])
            assert len(k) == (OLD_ROWS + 1) * 8 and k[-8:] == bytes(8)
            assert struct.unpack_from("<II", k, (OLD_ROWS - 1) * 8) == (608, 447)
            k = k[:-8] + struct.pack("<II", LIST, SETTING) + bytes(8)
            assert struct.unpack_from("<II", k, (B_AT - 1) * 8) == (116, 386)
            k = k[:B_AT * 8] + struct.pack("<II", *B_KID) + k[B_AT * 8:]
            o.add(kids_new, k, "Custom Menu child list, 88 "
                  "entries + zero entry, with (list 652, setting 442) at index 16, moved from 0x%08X to 0x%08X (custom-menu-rows-6's item table was here): "
                  "custom-menu-rows-6's list and (list %d, setting %d) at index 85" % (OLD_KIDS, kids_new, LIST,
                                                                                       SETTING))
        elif note.startswith("item-table address"):
            assert x["new"].endswith(struct.pack("<I", OLD_ITEMS).hex())
            o.add(int(a, 16), bytes.fromhex(x["new"][:4]) + struct.pack("<I", items),
                  "item-table address -> 0x%08X" % items)
        elif note.startswith("page record") and x["new"] == struct.pack("<I", OLD_KIDS).hex():
            o.add(int(a, 16), struct.pack("<I", kids_new), note.split(" -> ")[0] + " -> 0x%08X" % kids_new)
        elif a == "0x%08X" % GROUP_J:
            assert x["new"] == "0800"
            o.add(GROUP_J, struct.pack("<H", 9), ".data image (RAM 0x602BE3A2): rows in group 9 (J), 6 -> 9 "
                  "(Load Looks, Debug Log, Run EPM2CMD.TXT)")
        elif x["new"] in CONSTS:
            new, what = CONSTS[x["new"]]
            o.add(int(a, 16), bytes.fromhex(new), "%s: %s" % (note.split(":")[0], what))
        else:
            n = dict(x)
            b = o.b0 if x["block"] == 0 else o.b1
            off = int(x["offset"], 16)
            assert b[off:off + len(x["new"]) // 2].hex() == x["expect"], note
            n["_note"] = note + " (as custom-menu-rows-6)"
            o.ops.append(n)
    assert sum(1 for x in o.ops if x["_note"].startswith("item-table address")) == 10
    assert sum(1 for x in o.ops if x["_note"].startswith("page record") and x["new"] == struct.pack(
        "<I", kids_new).hex()) == 11
    assert sum(1 for x in o.ops if x["new"] in [v[0] for v in CONSTS.values()]) == 9
    assert len(o.ops) == len(old["ops"])
    stock0 = image([])[0]
    assert o.get(GROUP_B, 2) == struct.pack("<H", 4) == stock0[GROUP_B - BASE:GROUP_B - BASE + 2]
    o.add(GROUP_B, struct.pack("<H", 5), ".data image (RAM 0x602BE392): rows in group 1 (B), 4 -> 5 (Mysets for iAUTO)")
    for n in names:
        o.add(hs[n][2], struct.pack("<I", STUB), "`sdk api` table 0x%08X, %s's handler word: 0x%08X -> 0x%08X, a "
              "stock `clr d0; retf`: the shell command cannot enter the item table" % (SDK_TABLE, n, hs[n][0], STUB))
    spec(ROWS7, "The Custom Menu with eight added rows: Mysets for iAUTO at the end of B (setting 442, list 652: "
         "data/specs/myset-modescreen-3.json has its text and picker), Peaking and Preset MF distance in A, Lowest S/S Setting and "
         "Spot Metering in E, Load Looks and Debug Log in J (all six as data/specs/custom-menu-rows-6.json, whose "
         "place this spec takes) and Run EPM2CMD.TXT at the end of J (setting %d, list %d; the list and the code are "
         "in the card-runner spec, which a build with this spec needs). No stock row is changed. An 87-row "
         "copy of the item table in the bytes of the `sdk api` handlers %s-%s (0x%08X, 10 address loads "
         "re-pointed; the handlers' table words point at a stock stub; the strict reference test of "
         "gen/card-runner/mkspec.py), the 88-entry child list at 0x%08X (11 page records re-pointed), 9 row "
         "constants (last index 86, count 87, row-state array 174 B), the group sizes of A (12), B (5), E (15) and J (9). "
         "Every expect is a byte string of the specs before custom-menu-rows-6 in data/builds/%s.json. A developer "
         "test tool: %s." % (SETTING, LIST, names[0], names[-1], items, kids_new, BUILD, NOTES7), o.ops,
         _ram="the row-state array of the Custom Menu page grows by 16 bytes (158 -> 174) into 0x606A31B6-C5 (the "
              "next addressed object is 0x606A32F0)")
    return items, kids_new


def wide(label, s):
    return "    .balign 2\n%s:\n    .short %s, 0\n" % (label, ", ".join(str(ord(c)) for c in s))


def cstr(label, s):
    return "%s:\n    .byte %s, 0\n" % (label, ", ".join(str(b) for b in s.encode()))


def table(label, data):
    return "%s:\n%s" % (label, "".join("    .byte %s\n" % ", ".join(str(b) for b in data[i:i + 16])
                                       for i in range(0, len(data), 16)))


def code(specs, blk, hs, kids_new, work):
    stock = image([])[0]
    get = lambda a, n: blk[a - BASE:a - BASE + n]  # noqa: E731
    lo = hs[FIRST][0]

    # the dictionary of the last spec before the runner that has one: every event of the base build and of EXTRA
    prev = [x for x in specs if "_build_id" in json.load(open(os.path.join(ROOT, x)))][-1]
    sf = json.load(open(os.path.join(ROOT, prev)))
    d = json.load(open(os.path.join(ROOT, "data", "logdict", "events-%s.json" % sf["_build_id"])))
    assert L.build_id(d["events"]).hex() == sf["_build_id"], prev
    ids = {nm: FIRST_ID + k for k, (nm, _, _) in enumerate(EVENTS)}
    assert not {e["id"] for e in d["events"]} & set(ids.values())
    events = d["events"] + [{"id": ids[nm], "name": nm, "level": "info", "args": args, "doc": doc, "spec": CODE,
                             "feature": "card runner"} for nm, doc, args in EVENTS]
    bid = L.build_id(events)
    dd = copy.deepcopy(d)
    dd["events"] = events
    dd["note"] = ("The dictionary of data/builds/%s.json (a developer test build, not for release): the events of "
                  "data/logdict/events-%s.json (%s) and the card runner's %d events (%s). Written by "
                  "gen/card-runner/mkspec.py." % (NAME, sf["_build_id"], prev, len(EVENTS), NOTES))
    out = os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid.hex())
    with open(out, "w") as fh:
        json.dump(dd, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    # the kept form: each event and table once, in data/logdict/definitions.json
    subprocess.run([sys.executable, "-m", "epm2mod", "--project", ROOT, "log", "compact", out], check=True, stdout=subprocess.DEVNULL)
    print("wrote", os.path.relpath(out, ROOT))
    seed = stamp_seed(bid)
    ns = json.load(open(os.path.join(ROOT, "data", "specs", "no-ibis-menu.json")))
    assert get(VARB, 1) == b"\x54" and [x["new"] for x in ns["ops"] if x["_addr"] == "0x%08X" % VARB] == ["3e"]

    head = bytes.fromhex("cff0f2e6")
    at = [0x7E4C9514 + i for i in range(0x40) if get(0x7E4C9514 + i, 4) == head]
    assert len(at) == 3 and at[0] == 0x7E4C9514, at
    j = get(TGUI_JMP, 5)
    assert j[0] == 0xDC, j.hex()
    cl_tgui = (TGUI_JMP + struct.unpack("<i", j[1:])[0]) & 0xFFFFFFFF
    assert cl_tgui == 0x7ECB0EE8, hex(cl_tgui)
    assert get(FLUSH[0], 5) == bytes.fromhex("cff0f8fec0"), get(FLUSH[0], 5).hex()

    (cl_spec,) = [x for x in specs if os.path.basename(x).startswith("card-looks")]
    cl_flags = int(json.load(open(os.path.join(ROOT, cl_spec)))["_symbols"]["FLAGS"], 16) + 0x40000000
    assert struct.pack("<I", cl_flags) in blk[0x7EBF2600 - BASE:TGUI_JMP - BASE], "log-menu's T_GUI does not read FLAGS"
    # the row's picker: list 595 (a list page no table names) -> setting 448, Off = 1, On = 0; its items and value
    # list (PICK) start the section, after the bytes that bring them to a multiple of 4
    assert struct.unpack("<HHIII", get(DESC, 16)) == (450, 6, 0, 1, 0x7F007590)
    assert get(VT_WORD, 4) == struct.pack("<I", 0x7F01408C) == stock[VT_WORD - BASE:VT_WORD - BASE + 4]
    off_on = get(OFFON, 56)
    assert struct.unpack_from("<BBH", off_on, 0)[1:] == (2, 1371) and struct.unpack_from("<BBH", off_on, 28)[1:] == (2, 198)
    its = bytearray(off_on)
    struct.pack_into("<i", its, 16, 1)
    struct.pack_into("<i", its, 28 + 16, 0)
    vt = bytearray(get(DLOG_VT, 72))
    assert struct.unpack_from("<ii", vt, 0) == (0, 2) and struct.unpack_from("<ii", vt, 24) == (1, 2)
    struct.pack_into("<i", vt, 0, 1)
    struct.pack_into("<i", vt, 24, 0)
    one, two = deny_tables()
    parts = {}                                   # label -> bytes of each data part, for the size table

    def part(label, text, size):
        parts[label] = size
        return text

    data = '\n.section .rp,"ax"\n'
    data += part("deny-list tables", table("DENYT", one) + "    .byte 8\n" + cstr("SDKP", "sdk api ") + table("DENY2", two + b"\0"),
                 len(one) + 10 + len(two) + 1)
    data += part("key table", table("KEYT", b"".join(struct.pack("<H", k) for k in KEYS)), 2 * len(KEYS))
    strs = (("S_PATH", "C:\\EPM2CMD.BIN"), ("S_RMODE", "r"), ("S_HALF", "ui key skey 256 "))
    data += part("small strings", "".join(cstr(lab, t) for lab, t in strs), sum(len(t) + 1 for _, t in strs))
    data += part("the row's two texts", wide("S_LABEL", TEXTS[T_LABEL]) + wide("S_HELP", TEXTS[T_HELP]), 0)
    # the value -> text list the row uses: PICK's list and one entry more, 2 (the stored arm) -> On. It is after the
    # texts, and PICK keeps its own list unused, so that the code stays at card-runner-3's addresses. The picker's
    # items stay Off and On: the menu cannot write 2
    vt2 = bytes(vt[:48]) + struct.pack("<iii", 2, 2, 198) + bytes(12) + bytes(vt[48:])
    data += part("the value -> text list", "    .fill (4 - ((. - PICK) & 3)) & 3, 1, 0\n" + table("VT2", vt2), 0)   # PICK is at a multiple of 4; .balign would move the section
    asm = open(os.path.join(HERE, "runner.s")).read() % dict(
        ids, lang=LANG, lang_neg=(-LANG) & 0xFFFFFFFF, lang_span=LANG_SPAN, cl_flags=cl_flags, off_label=4 * T_LABEL,
        off_help=4 * T_HELP, tag=TAG, setting=SETTING, cl_tgui=cl_tgui, flush5=FLUSH[0] + 5, seed=seed, varb=VARB,
        op_wait=OPCODES["wait"], op_pace=OPCODES["pace"], op_set=OPCODES["set"], op_setc=OPCODES["set_current"],
        op_get=OPCODES["get"], op_end=OPCODES["get"] + 1, op_shell=OPCODES["shell"], n_keys=len(KEYS),
        scrmax=FORMAT["size_max"],
        magic=int.from_bytes(FORMAT["magic"].encode() + bytes([FORMAT["version"]]), "little"))
    pick = '.section .rp,"ax"\n    .fill %d,1,0\n' % ((-lo) % 4) + table("PICK", bytes(its) + bytes(vt))
    asm = asm.replace("# ---------", pick + "# ---------", 1) + data
    asm += '\n.section .site1,"ax"\n    jmp R_GUI\n.section .site2,"ax"\n    jmp R_TASK\n'
    # absolute targets become symbols (the assembler would encode a constant relative to the section)
    targets = sorted(set(re.findall(r"(?:call|jmp)\s+0x([0-9a-f]{8})", asm)))
    asm = re.sub(r"((?:call|jmp)\s+)0x([0-9a-f]{8})", r"\1s_\2", asm)
    defsyms = ["--defsym=s_%s=0x%s" % (t, t) for t in targets]
    s, ob, e, sb = (os.path.join(work, "runner." + k) for k in ("s", "o", "elf", "bin"))
    with open(s, "w") as fh:
        fh.write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", ob, s)
    L.run(L.BIN + "/mn10300-elf-ld", "--defsym=log_put=%#x" % at[2], *defsyms, "--section-start=.rp=%#x" % lo,
          "--section-start=.site1=%#x" % TGUI_JMP, "--section-start=.site2=%#x" % FLUSH[0], "-e", "%#x" % lo,
          "-o", e, ob)

    def sect(nm):
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        return open(sb, "rb").read()

    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        a, _, n = line.split()
        syms[n] = int(a, 16)
    b = sect(".rp")
    # the run: the handlers from p13 that the code covers, whole handlers; each passes the strict test
    names = run_of(hs, FIRST, need=len(b))
    assert names.index(names[-1]) <= run_of(hs, FIRST, last=LAST_ALLOWED).index(names[-1]), names
    for n in names:
        assert get(hs[n][0], hs[n][1] - hs[n][0]) == stock[hs[n][0] - BASE:hs[n][1] - BASE], "%s is in use" % n
    alo, ahi = strict(blk, hs, names, work)
    assert alo == lo and lo + len(b) <= ahi
    # the size table: each label's bytes up to the next label of this list (the assembled code)
    marks = [("the row: PICK, R_GUI", "PICK"), ("task entry R_TASK, F_ORIG", "R_TASK"),
             ("RUNNER: wait for live view, Debug Log On, read the file", "RUNNER"), ("the stamp", "STAMP"),
             ("start record", "R_PASS0"),
             ("operation decode, both passes", "R_PASS"), ("flush during the run, step record", "R_REC"),
             ("set and get", "OP_SET"), ("key, wait, pace", "OP_KEY"), ("shell line: copy, deny call", "OP_SHELL"),
             ("shell line: run, capture, answer records", "SH_RUN"), ("end of a pass, capture block", "R_PEND"),
             ("end of run: record, flush, end signal", "R_END"), ("RD16, VALREC, SETLINE", "RD16"),
             ("deny-list compare", "DENY"), ("card wait", "CARDWAIT"), ("deny-list tables", "DENYT"),
             ("key table", "KEYT"), ("small strings", "S_PATH"), ("the row's two texts", "S_LABEL"),
             ("the value -> text list", "VT2")]
    order = sorted(marks, key=lambda m: syms[m[1]]) + [("", None)]
    sizes = {}
    for (what, lab), (_, nxt) in zip(order, order[1:]):
        sizes[what] = (lo + len(b) if nxt is None else syms[nxt]) - syms[lab]
    sizes["the row: PICK, R_GUI"] += syms["PICK"] - lo
    assert sum(sizes.values()) == len(b), (sum(sizes.values()), len(b))
    guard = sizes["the stamp"] + sizes["deny-list compare"] + sizes["deny-list tables"]
    with open(os.path.join(work, "sizes.json"), "w") as fh:
        json.dump({"total": len(b), "guard": guard, "run": [names[0], names[-1], ahi - alo], "parts": sizes}, fh, indent=1)
    for what, n in sizes.items():
        print("  %4d B  %s" % (n, what))
    print("runner %d B (the guard: stamp, deny compare and tables, %d B) of %d (%s-%s), %d B left"
          % (len(b), guard, ahi - alo, names[0], names[-1], ahi - alo - len(b)))
    o = Ops(blk, b"")
    o.add(alo, b, "the card runner: the row's picker, R_GUI, the task, the operations, the deny-list and the row's "
          "texts, in the bytes of the `sdk api` handlers %s-%s (0x%08X-0x%08X, %d B; %d B used, %d B left)"
          % (names[0], names[-1], alo, ahi, ahi - alo, len(b), ahi - alo - len(b)))
    for n in names:
        o.add(hs[n][2], struct.pack("<I", STUB), "`sdk api` table 0x%08X, %s's handler word: 0x%08X -> 0x%08X, a "
              "stock `clr d0; retf`: the shell command cannot enter the runner" % (SDK_TABLE, n, hs[n][0], STUB))
    o.add(TGUI_JMP, sect(".site1"), "log-menu's T_GUI, last instruction: `jmp 0x%08X` (card-looks' T_GUI) -> "
          "`jmp R_GUI` 0x%08X, which ends with that jump" % (cl_tgui, syms["R_GUI"]))
    o.add(FLUSH[0], sect(".site2"), "the log flush (task USRTEST_B's entry), first two instructions `movm "
          "[d2,d3,a2,a3],(sp); add -64,sp` -> `jmp R_TASK` 0x%08X, which runs them (F_ORIG) unless a run is armed"
          % syms["R_TASK"])

    pick = syms["PICK"]
    assert pick % 4 == 0, hex(pick)
    o.add(DESC, struct.pack("<HHIII", SETTING, 2, 0, 1, pick), "list descriptor of %d (no table names the list): "
          "setting 450, 6 items at 0x7F007590 -> setting %d (prm tag 0x%04X: 1 Off, 0 On), 2 items at 0x%08X"
          % (LIST, SETTING, TAG, pick))
    assert syms["VT2"] % 4 == 0, hex(syms["VT2"])
    o.add(VT_WORD, struct.pack("<I", syms["VT2"]), "value -> text list %d: 0x7F01408C (its six stock values) -> 0x%08X "
          "(1 Off, 0 On, 2 On)" % (LIST, syms["VT2"]))
    old = bytes.fromhex(sf["_build_id"])
    for half in (0, 4):
        word = b"\xfc\xcc" + old[half:half + 4]
        i = blk.find(word)
        assert i >= 0 and blk.find(word, i + 1) < 0 and FLUSH[0] <= BASE + i < FLUSH[1], half
        a, b2 = old[half:half + 4], bid[half:half + 4]
        for k in range(4):                       # changed bytes only: a byte both ids share is not kept by this spec
            if a[k] != b2[k]:
                o.add(BASE + i + 2 + k, b2[k:k + 1], "flush task, block header: build id byte %d %02x -> %02x "
                      "(data/logdict/events-%s.json)" % (half + k, a[k], b2[k], bid.hex()))
    spec(CODE, "The card runner, version 4, a developer test tool (%s): a build description that names it carries "
         "\"developer_tool\": true. Custom Menu J, Run Custom Script (setting %d, prm tag 0x%04X; "
         "data/specs/custom-menu-rows-7.json adds the row; its picker is list %d, re-keyed here; the row shows On "
         "while the stored arm is set): when the row is "
         "set to On, R_GUI (from the end of log-menu's T_GUI, task CA_MAIN) sets it back to Off and arms the run; "
         "when it reads 2 (the stored arm, written over the USB cable with `app Set_CameraUserInfo` and "
         "`app Set_CameraInfo`) at a still-shooting live view state with no run armed or under way, R_GUI does the "
         "same, and the task writes the stored value back to 1 (0x7E67FC78), saves the settings bank (0x7E680272), "
         "writes the record cmd_armrun and waits 3 s before anything else; "
         "task USRTEST_B (the log flush's task: its first instruction jumps to R_TASK, which runs the flush when no "
         "run is armed) waits for still-shooting live view (GUI state 0x51xx, at most 120 s), sets Debug Log to On, "
         "reads C:\\EPM2CMD.BIN (at most 2048 B) and runs it only when its stamp (h = h * 33 + byte over the bytes "
         "from offset 8, from the start value 0x%08X of this build plus the byte at 0x7EC1C7C0, which the Disable IBIS "
         "variant changes) fits, every operation is well formed and no "
         "shell line starts with an entry of the deny-list (data/cam/script-deny.json). The operations: a key press "
         "and release through the event post 0x7E880EFF, wait, set (0x7E67F882 and 0x7E67FC78), get (0x7E67F822), a "
         "shell line through the U_SHELL parser 0x7E503CB7 with the console capture of ADJ sub-op 15. Each operation "
         "but a wait writes one record before it runs; a get and a shell line write their result, a shell line the "
         "first 96 bytes of its answer. The log flush runs inside the run whenever a ring holds 128 records that are "
         "not in EPM2LOG.BIN, and at the end, before three half presses of the shutter button (`ui key skey 256`). "
         "Events %s. RAM: 0x7E4F6800-0x7E4F7198 (uncached alias), PST+84..87, PST+101. %d B in the bytes of the `sdk api` "
         "handlers %s-%s (their table words point at a stock stub). The build id %s of "
         "data/logdict/events-%s.json goes into the flush's block header. Needs the specs of data/builds/%s.json "
         "with custom-menu-rows-7 in place of custom-menu-rows-6." % (
             NOTES, SETTING, TAG, LIST, seed, ", ".join("%s %d" % (k, v) for k, v in ids.items()),
             len(b), names[0], names[-1], bid.hex(), bid.hex(), NAME), o.ops,
         _build_id=bid.hex(), _stamp_seed="0x%08X" % seed, _stamp_byte={"address": "0x%08X" % VARB, "value": "0x54"},
         _ram="0x7E4F6800-0x7E4F7198 (uncached 0xBE4F6800): EPM2CMD.BIN 2,049 B, the shell line 128 B, 24 B of "
              "state; PST+84 armed, +85 running, +86 the last GUI state, +101 armed by the stored arm (cleared at every start by log-menu-3's "
              "T_BOOT); a 16 KiB block of the stock pool for the console capture during a run",
         _symbols={k: "0x%08X" % v for k, v in sorted(syms.items())
                   if k in ("R_GUI", "R_TASK", "F_ORIG", "RUNNER", "R_REC", "R_END", "DENY", "DENYT", "PICK")})
    return bid


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    build = json.load(open(os.path.join(ROOT, "data", "builds", BUILD + ".json")))
    specs = [s.replace(LOG_OLD, LOG_NEW) for s in build["specs"]] + EXTRA
    assert "data/specs/%s.json" % LOG_NEW in specs
    blk, _ = image(specs)
    hs = handlers(image([])[0])                  # the handlers' bounds from the stock table (a base may stub words)
    _, kids_new = rows7(specs, blk, hs, work)
    specs = [s.replace(OLD, ROWS7).replace(LOOKS_OLD, LOOKS_NEW) for s in specs]
    blk7, _ = image(specs)
    bid = code(specs, blk7, hs, kids_new, work)
    assert build["label"] in build["what"]
    desc = {"what": build["what"].replace(build["label"], LABEL) + EXTRA_WHAT + WHAT,
            "stock": build["stock"], "specs": specs + ["data/specs/%s.json" % CODE],
            "sha256": PINNED_SHA256, "camera_tested": CAMERA_TESTED, "first_code": True,
            "developer_tool": True, "label": LABEL}
    for key in ("boot_differs", "no_stabilizer"):
        if key in build:
            desc[key] = build[key]
    desc["menu_differs"] = {"screens": [{"prefix": prefix, "why": why} for prefix, why in MENU_DIFFERS]}
    path = os.path.join(ROOT, "data", "builds", NAME + ".json")
    with open(path, "w") as fh:                  # as `epm2mod build pin` saves it: ASCII, the test record after the specs
        json.dump(desc, fh, indent=1, ensure_ascii=True)
        fh.write("\n")
    print("wrote", os.path.relpath(path, ROOT), "build id", bid.hex())


if __name__ == "__main__":
    main()
