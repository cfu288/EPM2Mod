"""Write the card runner (experiments/2026-12-07-card-runner/NOTES.md): two specs, a log dictionary and the build
description. A developer test tool: never put it into a release build description.

    uv run python gen/card-runner/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

data/specs/custom-menu-rows-7.json takes the place of custom-menu-rows-6 in data/builds/snap-focus.json. It is
custom-menu-rows-6 with one row more: "Run EPM2CMD.TXT" at the end of group J, after Debug Log (setting 448, list
595).
  item table: 86 rows + the end group, moved into the bytes of the `sdk api` handlers n01.. (the strict reference
    test below), the 10 address loads re-pointed; those handlers' table words point at a stock `clr d0; retf`;
  child list: 87 entries, moved to 0x7EBF1FC0 (where custom-menu-rows-6's item table was), the 11 page records
    re-pointed;
  row constants: last index 85, count 86, row-state array 172 B; rows in group J 8 -> 9.

data/specs/card-runner.json goes last: the row's picker (list 595's descriptor re-keyed to setting 448 with Off = 1
and On = 0, its value -> text list), the code and the allow-list table in the bytes of the handlers p01..p34, the
jump of log-menu's T_GUI to card-looks' T_GUI re-pointed through R_GUI, the log flush's first instruction a jump to
R_TASK, and the dictionary's build id in the flush's block header. The allow-list table is compiled from
data/cam/allow.json and camshell.NEVER by allow.py, so `gen/run.sh --check` fails when they change and the spec
does not.
"""

import copy
import functools
import hashlib
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
import allow as A  # noqa: E402
import mkspec_log as L  # noqa: E402
import importlib.util  # noqa: E402

_s = importlib.util.spec_from_file_location("lss_menu_mkspec", os.path.join(ROOT, "gen", "lss-menu", "mkspec.py"))
_m = importlib.util.module_from_spec(_s)
sys.path.insert(0, os.path.join(ROOT, "gen", "lss-menu"))
_s.loader.exec_module(_m)
BASE, Ops, image, spec = _m.BASE, _m.Ops, _m.image, _m.spec

BUILD, NAME, LABEL = "iso-low-4", "combined-2", "2026.12.28"
# the features this test build carries besides the runner, after the base build's specs (experiments/2026-12-08-combined-1)
EXTRA = ["data/specs/%s.json" % s for s in ("artbkt-names", "myset-button-2", "myset-coverage", "myset-log-2",
                                             "myset-modescreen-2")]
OLD, ROWS7, CODE = "custom-menu-rows-6", "custom-menu-rows-7", "card-runner"
NOTES = "experiments/2026-12-07-card-runner/NOTES.md, experiments/2026-12-08-combined-1/NOTES.md, experiments/2026-12-08-combined-2/NOTES.md"

# custom-menu-rows-7
OLD_ITEMS, OLD_KIDS = 0x7EBF1FC0, 0x7EE3CBF4
OLD_ROWS, ROWS = 85, 86
SETTING, TAG, LIST = 448, 0xD7A1, 595            # tier-1 dormant setting (look-editor settings.md), a list page no
                                                 # table names (spot-af's scripts/menu_free_lists.py on snap-focus)
T_LABEL, T_HELP = 1475, 1477                     # E-M5 texts in no E-PM2 row: the help of Half Way Rls With IS and
                                                 # of LV Close Up Mode (1474 and 1476, their labels, are snap-focus's)
GROUP_J = 0x7E8EE850 + 2 * 9
CONSTS = {                                       # custom-menu-rows-6's value -> this spec's value
    "2daa00": ("2dac00", "clear the row-state array, 170 -> 172 bytes"),
    "a554": ("a555", "cmp last index 84 -> 85"),
    "aa55": ("aa56", "cmp row count 85 -> 86"),
    "8554": ("8555", "wrap to last index 84 -> 85"),
    "8054": ("8055", "wrap to last index 84 -> 85"),
    "a054": ("a055", "cmp last index 84 -> 85"),
}

# the `sdk api` table: 636 x {name, method name, handler}
SDK_TABLE, SDK_N = 0x7EBF8180, 636
STUB = 0x7E611AE7                                # stock `clr d0; retf` (segment 1), as space-proof and iso-low-4 used
N_FIRST = "n13"                                  # the item table: n13-n26 (n27 is iso-low-4's)
# Runs of `sdk api` handlers that pass the strict test (each asserted below). Only the printing groups p (PENPAL),
# m (EasyPrint, the Myset code), n (CustomPrint) and T (DPOF) may be taken: the owner's rule of 2026-12-08
# (experiments/2026-12-08-combined-1/NOTES.md). One section per run.
AREAS = ((".rp", "p13", "p33", "R_GUI, the run's main routine, the allow-list table and its texts"),
         (".rc", "n06", "n10", "the check of a line and the matcher"),
         (".rn", "p05", "p11", "the never-send prefixes and the steps"),
         (".rw", "n28", "n23", "the card and text routines, the info id map, a text"),
         (".rr", "p03", "p03", "the refusal reasons, the log head, a character set"),
         (".rt", "T11", "T15", "the row's texts, a character set, the short texts"),
         (".rx", "n01", "n03", "two texts and the row's picker"))
ALIASES = (0, 0x40000000, (0x402C0020 - BASE) & 0xFFFFFFFF, (0x402C0020 - BASE + 0x40000000) & 0xFFFFFFFF)

# card-runner
DESC, VT_WORD = 0x7F00BFFC, 0x7F014614 + 4 * LIST
OFFON = 0x7F008CC0                               # list 200's items: Off (text 1371, value 0), On (198, 1)
DLOG_VT = 0x7EE3CF04                             # Debug Log's value -> text list (0 Off, 1 On)
TGUI_JMP = 0x7EBF2753                            # the last instruction of log-menu's T_GUI: jmp card-looks' T_GUI
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)                 # the log flush (task USRTEST_B's entry)
LANG, LANG_SPAN = 0xBFF3D000, 0x43000
EVENTS = [
    ("cmd_arm", "The row Run EPM2CMD.TXT was set to On. state = the GUI state; what = 1 armed (runs at live view), "
     "2 not armed: a run is armed or under way, 3 not armed: On at a session's first GUI state",
     [{"name": "state", "format": "hex"}, {"name": "what", "format": "dec"}]),
    ("cmd_start", "The runner read EPM2CMD.TXT (at most 8192 B): size in bytes, lines in it. Not logged when the file "
     "does not open (cmd_card 1), does not read (cmd_card 6) or is longer (cmd_end status 4)",
     [{"name": "size", "format": "dec"}, {"name": "lines", "format": "dec"}]),
    ("cmd_line", "A line of EPM2CMD.TXT before it runs: line = its number, verdict = 0 runs, 256 wait, else the "
     "refusal (1 never-send, 2 not in the allow-list, 3 setting value, 4 longer than 127, 5 not printable ASCII "
     "or a NUL byte, "
     "6 more than 250 lines, 7 wait not 0-60 s, 8 a computer step, 9 refused on the camera); value = the wait "
     "in ms for a wait line, else the GUI state before the line (so the state a key line produced is the value of "
     "the next line that is not a wait). A refusal comes from the check of every line before the run: nothing has run",
     [{"name": "line", "format": "hex", "fields": [{"name": "line", "shift": 0, "bits": 16, "format": "dec"},
                                                   {"name": "verdict", "shift": 16, "bits": 16, "format": "dec"}]},
      {"name": "value", "format": "hex"}]),
    ("cmd_done", "A shell line ran: ret = the parser's return value; out.bytes = the answer's bytes kept, out.line "
     "= the line number. A cmd_line without its cmd_done is a line that did not return",
     [{"name": "ret", "format": "sdec"}, {"name": "out", "format": "hex", "fields": [
         {"name": "bytes", "shift": 0, "bits": 16, "format": "dec"}, {"name": "line", "shift": 16, "bits": 16,
                                                                    "format": "dec"}]}]),
    ("cmd_end", "The run ended (EPM2CMD.LOG is written; the Debug Log is flushed right after this record): counts.run shell lines run, counts.refused, counts.status (0 passed, 2 a line was "
     "refused: nothing ran, 3 no EPM2CMD.TXT, 4 longer than 8192 B, 5 no live view in 120 s, 6 no capture memory, "
     "7 EPM2CMD.TXT does not read), counts.errors (card errors); log.bytes = EPM2CMD.LOG's size written (0: not "
     "written), log.cut = 1 when the log text was cut at 20480 bytes",
     [{"name": "counts", "format": "hex", "fields": [
         {"name": "run", "shift": 0, "bits": 8, "format": "dec"}, {"name": "refused", "shift": 8, "bits": 8,
                                                                   "format": "dec"},
         {"name": "status", "shift": 16, "bits": 8, "format": "dec"}, {"name": "errors", "shift": 24, "bits": 8,
                                                                       "format": "dec"}]},
      {"name": "log", "format": "hex", "fields": [
          {"name": "bytes", "shift": 0, "bits": 24, "format": "dec"}, {"name": "cut", "shift": 24, "bits": 8,
                                                                     "format": "dec"}]}]),
    ("cmd_card", "A card or memory error of the runner: what = 1 EPM2CMD.TXT does not open, 2 no console capture "
     "block, 3 EPM2CMD.LOG does not open, 4 a sector of EPM2CMD.LOG was not written, 5 the card stayed busy for "
     "30 s (before a shell line, which then runs, or before the log is written), 6 EPM2CMD.TXT does not read; "
     "value = the capture pointer (2), the bytes written before (4), the line number (5; 0: the log), the read's "
     "return value (6)",
     [{"name": "what", "format": "dec"}, {"name": "value", "format": "hex"}]),
]
FIRST_ID = 13 * 256                              # ranges 10, 11, 12 are taken on other branches
TEXTS = {T_LABEL: "Run EPM2CMD.TXT",
         T_HELP: "On, then live view: runs\r\nEPM2CMD.TXT from the card,\r\nwrites EPM2CMD.LOG. Test tool."}
EXTRA_WHAT = ("; with ART BKT while shooting, each JPEG records the name of the film simulation it is developed with, and with Debug Log On the log records each frame's entry and the name written; Myset button: a button set to Myset1 to Myset4 switches to that Myset with one press and back with the next, instead of working only while it is held; the screen that MENU opens can leave a Myset, and a Myset is left when no button is set to it; a Myset stores Peaking, Lowest S/S Setting, the three Spot Metering rows and Preset MF distance; Spot Hilight is no longer set to On by Reset/Myset, Myset n, Yes; with Debug Log On the log records each press of a Myset button, each Myset save and recall, each start, the values of the six rows at each of them and every write of the Spot Hilight setting; the shooting icons show again after a press; Mysets on the mode screen: Custom Menu B, Button Function, has a row Mysets for iAUTO (Off by default); with it On the mode screen's iAUTO position offers the saved Mysets (up and down step through them, the text line names the Myset), and OK loads one with its own shooting mode; the mode screen leaves it; with Debug Log On the log records each mode-screen open, step and choice and, at each Myset record, the shooting mode, Picture Mode, ART entry, WB, WB shift, exposure compensation, AF target and tone curve")
WHAT = ("; TEST BUILD, a developer tool not for release: Custom Menu J has a row Run EPM2CMD.TXT after Debug Log; "
        "set to On, the camera runs the allow-listed shell lines of EPM2CMD.TXT in the card's root when live view "
        "next shows and writes their answers to EPM2CMD.LOG")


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
    build/map/linear.txt (the firmware map of `uv run epm2mod init`, not committed)."""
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
            o.add(items, t[:-2] + row + t[-2:], "Custom Menu item table, 86 rows + the end group 98: the 85 rows of "
                  "custom-menu-rows-6 and {group 9 (J), text %d 'Run EPM2CMD.TXT', setting %d, order 8, help %d, "
                  "value list %d, 0} at index 85, after Debug Log; in the bytes of the `sdk api` handlers %s-%s "
                  "(0x%08X-0x%08X, %d B, the table needs %d B)" % (T_LABEL, SETTING, T_HELP, LIST, names[0],
                                                                    names[-1], lo, hi, hi - lo, need))
        elif a == "0x%08X" % OLD_KIDS:
            k = bytes.fromhex(x["new"])
            assert len(k) == (OLD_ROWS + 1) * 8 and k[-8:] == bytes(8)
            assert struct.unpack_from("<II", k, (OLD_ROWS - 1) * 8) == (608, 447)
            o.add(kids_new, k[:-8] + struct.pack("<II", LIST, SETTING) + bytes(8), "Custom Menu child list, 87 "
                  "entries + zero entry, moved from 0x%08X to 0x%08X (custom-menu-rows-6's item table was here): "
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
    for n in names:
        o.add(hs[n][2], struct.pack("<I", STUB), "`sdk api` table 0x%08X, %s's handler word: 0x%08X -> 0x%08X, a "
              "stock `clr d0; retf`: the shell command cannot enter the item table" % (SDK_TABLE, n, hs[n][0], STUB))
    spec(ROWS7, "The Custom Menu with seven added rows: Peaking and Preset MF distance in A, Lowest S/S Setting and "
         "Spot Metering in E, Load Looks and Debug Log in J (all six as data/specs/custom-menu-rows-6.json, whose "
         "place this spec takes) and Run EPM2CMD.TXT at the end of J (setting %d, list %d; the list and the code are "
         "in data/specs/card-runner.json, which a build with this spec needs). No stock row is changed. An 86-row "
         "copy of the item table in the bytes of the `sdk api` handlers %s-%s (0x%08X, 10 address loads "
         "re-pointed; the handlers' table words point at a stock stub; the strict reference test of "
         "gen/card-runner/mkspec.py), the 87-entry child list at 0x%08X (11 page records re-pointed), 9 row "
         "constants (last index 85, count 86, row-state array 172 B), the group sizes of A (12), E (15) and J (9). "
         "Every expect is a byte string of the specs before custom-menu-rows-6 in data/builds/%s.json. A developer "
         "test tool: %s." % (SETTING, LIST, names[0], names[-1], items, kids_new, BUILD, NOTES), o.ops,
         _ram="the row-state array of the Custom Menu page grows by 14 bytes (158 -> 172) into 0x606A31B6-C3 (the "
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
    runs = {}
    for sec, first, last, _ in AREAS:
        names = run_of(hs, first, last=last)
        for n in names:
            assert get(hs[n][0], hs[n][1] - hs[n][0]) == stock[hs[n][0] - BASE:hs[n][1] - BASE], "%s is in use" % n
        runs[sec] = (names,) + strict(blk, hs, names, work)
    lo = runs[".rp"][1]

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
    print("wrote", os.path.relpath(out, ROOT))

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
    tab, src = A.compile_allow(A.load())
    never = A.never_prefixes()
    # the row's picker: list 595 (a list page no table names) -> setting 448, Off = 1, On = 0; its items and value
    # list go into section .rx (PICK), which starts 4-aligned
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
    k = len(tab) - (A.INFO_MAX // 8 + 1)
    data = '\n.section .rp,"ax"\n' + table("ALLOWT", tab[:k])
    data += '\n.section .rc,"ax"\n' + cstr("S_NOLV", "# live view did not show within 120 s: nothing runs\n")
    data += '\n.section .rn,"a"\n'
    data += table("S_SEND", A.prefix_table(["send "])[:-1]) + table("S_WAIT", A.prefix_table(["wait "])[:-1])
    data += table("STEPS", A.prefix_table(list(A.COMPUTER_STEPS)))
    data += table("NEVERT", A.prefix_table(never)) + table("RNEVER", A.prefix_table(list(A.RUNNER_PREFIXES)))
    data += '\n.section .rw,"ax"\n' + table("INFOMAP", tab[k:])
    data += cstr("S_CUT", "# the log is cut: it keeps 20480 bytes\n")
    data += '\n.section .rr,"a"\n'
    data += table("REASONS", b"".join(A.REASONS[k].encode() + b"\0" for k in sorted(A.REASONS)))
    data += cstr("S_HEAD", "# EPM2CMD.LOG of the EPM2Mod card runner (test build %s)\n" % LABEL)
    data += cstr("WORDCH", "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-")
    data += '\n.section .rt,"a"\n' + wide("S_LABEL", TEXTS[T_LABEL]) + wide("S_HELP", TEXTS[T_HELP])
    for lab, s in (("S_FILE", "# EPM2CMD.TXT: "), ("S_BYTES", " bytes, "), ("S_LINES", " lines\n"),
                   ("S_EXIT", "# exit "), ("S_RAN", ": ran "), ("S_REFD", ", refused "), ("S_NL", "\n"),
                   ("S_GT", "> "), ("S_REF1", "REFUSED line "), ("S_REF1B", " '"), ("S_REF2", "': "),
                   ("S_PTXT", "C:\\EPM2CMD.TXT"), ("S_PLOG", "C:\\EPM2CMD.LOG"), ("S_RMODE", "r"), ("S_WMODE", "w"),
                   ("DIRCH", "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")):
        data += cstr(lab, s)
    data += '\n.section .rx,"a"\n    .balign 4\n' + table("PICK", bytes(its) + bytes(vt))
    for lab, s in (("S_NOCAP", "# the console capture is in use or has no memory: nothing runs\n"),
                   ("S_NOREAD", "# EPM2CMD.TXT does not read: nothing runs\n")):
        data += cstr(lab, s)
    for lab, s in (("S_NOFILE", "# EPM2CMD.TXT is not in the card's root: nothing runs\n"),
                   ("S_TOOBIG", "# EPM2CMD.TXT has more than 8192 bytes: nothing runs\n")):
        data += cstr(lab, s)
    assert sorted(A.REASONS) == list(range(1, 10))
    asm = open(os.path.join(HERE, "runner.s")).read() % dict(
        ids, lang=LANG, lang_neg=(-LANG) & 0xFFFFFFFF, lang_span=LANG_SPAN, cl_flags=cl_flags, off_label=4 * T_LABEL,
        off_help=4 * T_HELP, tag=TAG, setting=SETTING, cl_tgui=cl_tgui, flush5=FLUSH[0] + 5,
        lines_max=A.LINES_MAX, LIT=A.LIT, DEC=A.DEC, NUM=A.NUM, ALT=A.ALT, WORD=A.WORD, SETV=A.SETV,
        INFO=A.INFO, info_max=A.INFO_MAX)
    asm = asm.replace('.section .rg,"ax"', '.section .rp,"ax"')   # R_GUI first in .rp
    asm += data
    asm += '\n.section .site1,"ax"\n    jmp R_GUI\n.section .site2,"ax"\n    jmp R_TASK\n'
    # absolute targets become symbols (the assembler would encode a constant relative to the section)
    targets = sorted(set(re.findall(r"(?:call|jmp)\s+0x([0-9a-f]{8})", asm)))
    asm = re.sub(r"((?:call|jmp)\s+)0x([0-9a-f]{8})", r"\1s_\2", asm)
    defsyms = ["--defsym=s_%s=0x%s" % (t, t) for t in targets]
    s, ob, e, sb = (os.path.join(work, "runner." + k) for k in ("s", "o", "elf", "bin"))
    with open(s, "w") as fh:
        fh.write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", ob, s)
    L.run(L.BIN + "/mn10300-elf-ld", "--defsym=log_put=%#x" % at[2], *defsyms, *["--section-start=%s=%#x" % (k, v[1]) for k, v in runs.items()],
          "--section-start=.site1=%#x" % TGUI_JMP, "--section-start=.site2=%#x" % FLUSH[0], "-e", "%#x" % lo,
          "-o", e, ob)

    def sect(nm):
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        return open(sb, "rb").read()

    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        a, _, n = line.split()
        syms[n] = int(a, 16)
    o = Ops(blk, b"")
    sizes, used = {}, []
    for sec, first, last, what in AREAS:
        names, alo, ahi = runs[sec]
        b = sect(sec)
        assert alo + len(b) <= ahi, "%s: %d B, the run %s-%s has %d" % (sec, len(b), first, last, ahi - alo)
        u = [n for n in names if hs[n][0] < alo + len(b)]
        used += names                            # the whole run: every handler of it is taken
        sizes[sec] = len(b)
        print("%s %s: %d B of %d (%s-%s), %d B left" % (sec, what, len(b), ahi - alo, u[0], u[-1], ahi - alo - len(b)))
        o.add(alo, b, "%s, in the bytes of the `sdk api` handlers %s-%s (0x%08X-0x%08X, %d B; %d B used, %d B left)"
              % (what, names[0], names[-1], alo, ahi, ahi - alo, len(b), ahi - alo - len(b)))
    body = b"x" * sum(sizes.values())
    print("allow table %d B, %d patterns; never-send prefixes %d" % (len(tab), len(src), len(never)))
    for n in used:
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
    o.add(VT_WORD, struct.pack("<I", pick + 56), "value -> text list %d: 0x7F01408C (its six stock values) -> 0x%08X" % (LIST, pick + 56))
    old = bytes.fromhex(sf["_build_id"])
    for half in (0, 4):
        word = b"\xfc\xcc" + old[half:half + 4]
        i = blk.find(word)
        assert i >= 0 and blk.find(word, i + 1) < 0 and FLUSH[0] <= BASE + i < FLUSH[1], half
        a, b = old[half:half + 4], bid[half:half + 4]
        for k in range(4):                       # changed bytes only: a byte both ids share is not kept by this spec
            if a[k] != b[k]:
                o.add(BASE + i + 2 + k, b[k:k + 1], "flush task, block header: build id byte %d %02x -> %02x "
                      "(data/logdict/events-%s.json)" % (half + k, a[k], b[k], bid.hex()))
    spec(CODE, "The card runner, a developer test tool (%s): never in a release build. Custom Menu J, Run "
         "EPM2CMD.TXT (setting %d, prm tag 0x%04X; data/specs/custom-menu-rows-7.json adds the row; its picker is "
         "list %d, re-keyed here): when the row is set to On, R_GUI (from the end of log-menu's T_GUI, task CA_MAIN) "
         "sets it back to Off and arms the run; task USRTEST_B (the log flush's task: its first instruction jumps to "
         "R_TASK, which runs the flush when no run is armed) waits for still-shooting live view (GUI state 0x51xx, "
         "at most 120 s), reads C:\\EPM2CMD.TXT (at most 8192 B), checks each line against the allow-list compiled "
         "from data/cam/allow.json and the never-send prefixes of camshell.NEVER (and its own: %s), runs each "
         "line through the U_SHELL parser 0x7E503CB7 with the console capture of ADJ sub-op 15 (a 16 KiB "
         "block from 0x7E507325, pointer 0x602A9B64) when every line passed the check (one refused line, or a NUL "
         "byte, runs nothing), waits before each shell line while the camera writes the card (at most 30 s), and "
         "writes C:\\EPM2CMD.LOG "
         "(replaced; whole sectors, padded), then logs cmd_end and runs the flush (EPM2LOG.BIN) at once. Steps: send LINE or a bare line, wait S (0-60 s), # comments. Events "
         "%s. RAM: 0x7E4CA000-0x7E4CF000 and 0x7E4F6800-0x7E4F8A40 (uncached alias), PST+84..87. Code and table %d B in the bytes of the "
         "`sdk api` handlers %s (their table words point at a stock stub). The build id %s of "
         "data/logdict/events-%s.json goes into the flush's block header. Needs the specs of data/builds/%s.json "
         "with custom-menu-rows-7 in place of custom-menu-rows-6." % (
             NOTES, SETTING, TAG, LIST, ", ".join(A.RUNNER_PREFIXES) + "; the navigation keys only by `app evstat` press and release words, the shutter halves and Fn also by `ui key skey`: the other key lines are left out of its table", ", ".join("%s %d" % (k, v) for k, v in
                                                                           ids.items()),
             len(body), ", ".join("%s-%s" % (f, l) for _, f, l, _ in AREAS), bid.hex(), bid.hex(), NAME), o.ops,
         _build_id=bid.hex(),
         _ram="0x7E4CA000-0x7E4CF000 (uncached 0xBE4CA000): the log text 20 KiB; 0x7E4F6800-0x7E4F8A40 (uncached "
              "0xBE4F6800): EPM2CMD.TXT 8 KiB, two line buffers, 64 B of state; PST+84 armed, +85 running, +86 the last GUI state (cleared at every start by "
              "log-menu-3's T_BOOT); a 16 KiB block of the stock pool for the console capture during a run",
         _symbols={k: "0x%08X" % v for k, v in sorted(syms.items()) if re.fullmatch(r"[A-Z][A-Z_0-9]+", k)
                   and k in ("R_GUI", "R_TASK", "F_ORIG", "RUNNER", "CHECK", "MATCH", "WRITE", "ALLOWT", "NEVERT")})
    return bid


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    build = json.load(open(os.path.join(ROOT, "data", "builds", BUILD + ".json")))
    specs = build["specs"] + EXTRA
    blk, _ = image(specs)
    hs = handlers(image([])[0])                  # the handlers' bounds from the stock table (a base may stub words)
    _, kids_new = rows7(specs, blk, hs, work)
    specs = [s.replace(OLD, ROWS7) for s in specs]
    blk7, _ = image(specs)
    bid = code(specs, blk7, hs, kids_new, work)
    assert build["label"] in build["what"]
    desc = {"what": "TEST ONLY, a developer tool, never a release: " + build["what"].replace(
        build["label"], LABEL) + EXTRA_WHAT + WHAT,
            "stock": build["stock"], "specs": specs + ["data/specs/%s.json" % CODE], "first_code": True,
            "label": LABEL}
    for key in ("boot_differs", "no_stabilizer"):
        if key in build:
            desc[key] = build[key]
    path = os.path.join(ROOT, "data", "builds", NAME + ".json")
    with open(path, "w") as fh:
        json.dump(desc, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    print("wrote", os.path.relpath(path, ROOT), "build id", bid.hex())


if __name__ == "__main__":
    main()
