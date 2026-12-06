"""Write the fourth Myset button candidate (experiments/2026-12-06-myset-button-4/NOTES.md): the spec
data/specs/myset-log.json, its log dictionary data/logdict/events-BUILDID.json and the build description
data/builds/myset-button-4.json.

    uv run python experiments/2026-12-06-myset-button-4/scripts/mkspec_button4.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

Research code. The spec goes after the specs of data/builds/myset-button-3.json. It holds mysetlog.s:
  1. the Debug Log events of the Myset button (myset_press, myset_mode, myset_recall, myset_save, myset_start,
     myset_check, myset_rows) in the bytes of the GUI's debug print code in segment 3, which four changed branches
     make dead, with six call sites in segments 2 and 3;
  2. set_write: two hooks in segment 1's settings setters and 88 B in segment 1's free run;
  3. the icon fix: the end of the held function sets the GUI's flag "show the shooting icons" again;
  4. the build id of the dictionary in the log's block header.
"""

import copy
import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
import mkspec_log as L  # noqa: E402
from epm2mod.container import parse  # noqa: E402
from epm2mod.spec import BytesOp, load_spec  # noqa: E402

BASE_BUILD, NAME, SPEC = "myset-button-3", "myset-button-4", "myset-log"
LABEL = "2026.12.17"                             # this build's date on the Firmware screen
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)                 # log-menu's flush task: the block header's build id is in its code

# Code sections: name -> (first address, end, what was there, what goes there)
CODE = {
    ".ma": (0x7ECE64B3, 0x7ECE6569, "segment 3, the GUI's debug print functions 0x7ECE64B3 and 0x7ECE64FE",
            "MLOG (one event record and its rows records), ROWS (one myset_rows record), GETDIAL"),
    ".mb": (0x7ECE627C, 0x7ECE631E, "segment 3, the GUI's debug print helpers 0x7ECE627C and 0x7ECE62DE",
            "M_PRESS (myset_press, around LATCH), M_FIX (myset_start, before FIX)"),
    ".mc": (0x7ECE638F, 0x7ECE6408, "segment 3, the print half of the GUI's debug print function 0x7ECE6368",
            "M_CHANGED (myset_mode), M_FIXACT (myset_check), M_RECALL (myset_recall), M_SAVE (myset_save)"),
    ".mh": (0x7ECE6355, 0x7ECE6365, "segment 3, the print branch of the GUI's debug print function 0x7ECE634A",
            "GETDIAL (the mode dial state)"),
    ".md": (0x7ECD9330, 0x7ECD9349, "segment 3, the bytes of the held function's end that the icon fix leaves unreached",
            "data: the list of the seven settings"),
    ".w1": (0x7E69ED32, 0x7E69ED8B, "segment 1, the free run of the reclaimed exp debug printers",
            "H_USER, H_INFO and their common part (set_write)"),
}
# In-place sites: name -> (address, the bytes of the base build, note)
SITES = {
    ".gate1": (0x7ECE6327, "c8", "GUI debug print 0x7ECE631E: `beq` over the print (the test 'is this log on' gave "
               "0) -> `bra`: the print code is never reached"),
    ".gate2": (0x7ECE633D, "c8", "GUI debug print 0x7ECE6333: `beq` over the print -> `bra`"),
    ".gate3": (0x7ECE6353, "c8", "GUI debug print 0x7ECE634A: `beq` over the print -> `bra`"),
    ".gate4": (0x7ECE638A, "c905", "GUI debug print 0x7ECE6368: `bne 0x7ECE638F` (to the print) -> `bne 0x7ECE638C` "
               "(the `ret` that follows)"),
    ".g2": (0x7ECD931A, "c9103c2010801f60fcddea56ed7eca0e3c2014801f60", "the icon fix, end of a held Myset function "
            "0x7ECD924A (key release): the choice between two log texts and the first text's set-up -> `mov (4,sp),a0; "
            "mov 7,d0; mov a3,a1; call 0x7ECD5270` (as stock, 28 bytes later) and then `mov 1,d0; mov d0,(0x602B4ACC)`, "
            "the GUI's flag 'show the shooting icons', which the handler's reason 7 had cleared; `bra 0x7ECD9363`. The "
            "25 bytes after it (0x7ECD9330-0x7ECD9348) are no longer reached"),
    ".sfix": (0x7ECD5334, None, "the shooting state's handler 0x7ECD5270: `call FIX` -> `call M_FIX` (myset_start at "
              "the first run after a start, then FIX)"),
    ".schg": (0x7ECD5469, "8001fc81cc4a2b60", "the handler 0x7ECD5270 after a mode change: `mov 1,d0; mov "
              "d0,(0x602B4ACC)` -> `call M_CHANGED; nop` (the same two instructions, then myset_mode)"),
    ".sact": (0x7EBF280A, None, "FIXB: `call 0x7ECD363D` (the GUI's flag) -> `call M_FIXACT` (myset_check, then the "
              "same call)"),
    ".srec": (0x7EB927F8, "dd84a6b6ffc014", "loadCustom, MyMode 0x7EB927F4 (Reset/Myset, Myset n, Yes): `call "
              "mcon_if_load_custom 0x7E6FCE7C` -> `call M_RECALL` (the same call, then myset_recall)"),
    ".ssav": (0x7E9E7D61, "ddcd50d1ffc010", "the Myset save 0x7E9E7D45 (Reset/Myset, Myset n, Set): `call "
              "mcon_if_save_mymode 0x7E6FCE2E` -> `call M_SAVE` (the same call, then myset_save)"),
    ".hu": (0x7E67FC78, "f1e5811da500", "segment 1, SetUser 0x7E67FC78(id, value): `mov d1,a1; mov d0,d1; exthu d1; "
            "cmp 0,d1` -> `jmp H_USER; nop`"),
    ".hi": (0x7E67F88E, "1e8d88cd0800e014", "segment 1, Set_CameraInfo 0x7E67F882(id, value) after its lock test: "
            "`exthu d2; mov d3,d1; mov d2,d0; call 0x7E67F899` (the write) -> `jmp H_INFO; nop; nop; nop`; H_INFO "
            "runs the four instructions and the function's `ret`"),
}
TABLE = {0x7EED5268: 2263, 0x7EED5270: 2264, 0x7EED5278: 2265, 0x7EED5280: 2266}   # Fn dispatcher: handler words
SYMBOLS = ("MLOG", "MLOG0", "ROWS", "GETDIAL", "M_PRESS", "M_FIX", "IDS", "M_CHANGED", "M_FIXACT", "M_RECALL", "M_SAVE",
           "WRAPPED", "H_USER", "H_INFO", "WCOM", "WCOMI")

MODE = {"name": "mode", "format": "hex", "fields": [
    {"name": "dial", "shift": 0, "bits": 8, "format": "dec"},
    {"name": "last", "shift": 8, "bits": 8, "format": "dec"}]}
MODE_NAMES = {"mode.dial": "mode_dial", "mode.last": "mode_dial"}
MODE_DOC = ("mode.dial = the mode dial state now (prm 0x9954: 1-4 = P, A, S, M, 53-56 = Myset1-4); mode.last = the "
            "state at the Myset record before this one (0 = none since the start). Four myset_rows records follow, "
            "three when no Myset is on")
EVENTS = [
    {"id": 2816, "name": "myset_press", "level": "info",
     "doc": "A press of a button whose function is Myset1-4 reached the latch, written when the latch is done. "
     "press.myset = 1-4; press.outcome: on, off, or why nothing changed; press.before and press.after = the mode "
     "dial state before and after; press.key = the low byte of the key event. mode.dial = the mode dial state now; "
     "mode.last = the state at the Myset record before this one. After on and off, myset_mode and its myset_rows "
     "records come before this record; after another outcome four myset_rows records follow it",
     "names": {**MODE_NAMES, "press.before": "mode_dial", "press.after": "mode_dial", "press.key": "myset_key"},
     "args": [MODE, {"name": "press", "format": "hex", "fields": [
         {"name": "myset", "shift": 0, "bits": 4, "format": "dec"},
         {"name": "outcome", "shift": 4, "bits": 4, "enum": {
             "1": "on", "2": "off", "3": "refused_never_saved", "4": "refused_wrong_mode", "5": "no_change"}},
         {"name": "before", "shift": 8, "bits": 8, "format": "dec"},
         {"name": "after", "shift": 16, "bits": 8, "format": "dec"},
         {"name": "key", "shift": 24, "bits": 8, "format": "hex"}]}]},
    {"id": 2817, "name": "myset_mode", "level": "info",
     "doc": "The shooting state's handler 0x7ECD5270 changed the shooting mode: a press, OK on the mode screen, or "
     "the check that leaves a Myset no button holds. " + MODE_DOC,
     "names": MODE_NAMES, "args": [MODE, {"name": "zero", "format": "hex"}]},
    {"id": 2818, "name": "myset_recall", "level": "info",
     "doc": "Reset/Myset, Myset n, Yes: mcon_if_load_custom is done. loaded.myset = 53-56; loaded.result = its "
     "return value (0 = done). " + MODE_DOC,
     "names": {**MODE_NAMES, "loaded.myset": "mode_dial"},
     "args": [MODE, {"name": "loaded", "format": "hex", "fields": [
         {"name": "myset", "shift": 0, "bits": 8, "format": "dec"},
         {"name": "result", "shift": 16, "bits": 16, "format": "hex"}]}]},
    {"id": 2819, "name": "myset_save", "level": "info",
     "doc": "Reset/Myset, Myset n, Set: mcon_if_save_mymode is done. saved.myset = 53-56; saved.result = its return "
     "value. " + MODE_DOC,
     "names": {**MODE_NAMES, "saved.myset": "mode_dial"},
     "args": [MODE, {"name": "saved", "format": "hex", "fields": [
         {"name": "myset", "shift": 0, "bits": 8, "format": "dec"},
         {"name": "result", "shift": 16, "bits": 16, "format": "hex"}]}]},
    {"id": 2820, "name": "myset_start", "level": "info",
     "doc": "The first run of the shooting state's handler after a start, or after Debug Log was set to On. " + MODE_DOC,
     "names": MODE_NAMES, "args": [MODE, {"name": "zero", "format": "hex"}]},
    {"id": 2821, "name": "myset_check", "level": "info",
     "doc": "A Myset is on and no button holds its function: the check sets the mode dial state back, written "
     "before the mode changes (myset_mode follows). to_mode = the mode it goes to, as the API numbers it (9-12 = P, "
     "A, S, M). " + MODE_DOC,
     "names": {**MODE_NAMES, "to_mode": "api_mode"}, "args": [MODE, {"name": "to_mode", "format": "dec"}]},
    {"id": 2822, "name": "myset_rows", "level": "info",
     "doc": "The six rows that travel with a Myset, and the old Spot Hilight setting 660, as stored numbers, read "
     "from one store. a: peaking (458: 1 Off, 3 White, 2 Red, 4 Yellow, 5 Blue), lss (653: 0 Auto, 1-55 = 60 s to "
     "1/4000 s in 1/3 EV), spot (593), hilight (402: 0 Off, 1 On). b: shadow (621), distance (451: 0 2m, 1 2.5m, "
     "2 3.5m, 3 5m, 4 INF, 5 Hyperfocal, 6 1m, 7 1.5m), old660 (660), store",
     "names": {"b.store": "myset_store"},
     "args": [{"name": "a", "format": "hex", "fields": [
         {"name": "peaking", "shift": 0, "bits": 8, "format": "dec"},
         {"name": "lss", "shift": 8, "bits": 8, "format": "dec"},
         {"name": "spot", "shift": 16, "bits": 8, "format": "dec"},
         {"name": "hilight", "shift": 24, "bits": 8, "format": "dec"}]},
         {"name": "b", "format": "hex", "fields": [
             {"name": "shadow", "shift": 0, "bits": 8, "format": "dec"},
             {"name": "distance", "shift": 8, "bits": 8, "format": "dec"},
             {"name": "old660", "shift": 16, "bits": 8, "format": "dec"},
             {"name": "store", "shift": 24, "bits": 8, "format": "dec"}]}]},
    {"id": 2823, "name": "set_write", "level": "info",
     "doc": "A write of setting 402 (Spot Hilight) or 660 (the old Spot Hilight setting; a stock menu recall of "
     "Myset n writes n there). what.store: user = the value the menus show (SetUser 0x7E67FC78), active = the value "
     "the camera works with (the body of Set_CameraInfo 0x7E67F899). caller = the return address of the setter",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "id", "shift": 0, "bits": 16, "format": "dec"},
         {"name": "store", "shift": 16, "bits": 1, "enum": {"0": "user", "1": "active"}},
         {"name": "value", "shift": 17, "bits": 15, "format": "dec"}]},
         {"name": "caller", "format": "addr"}]},
]
TABLES = {
    "mode_dial": {"0": "none", "1": "P", "2": "A", "3": "S", "4": "M", "10": "movie", "42": "SCN", "49": "iAUTO",
                  "51": "ART", "53": "Myset1", "54": "Myset2", "55": "Myset3", "56": "Myset4"},
    "api_mode": {"9": "P", "10": "A", "11": "S", "12": "M"},
    "myset_store": {"0": "menu values (user)", "1": "active values", "16": "bank 0, the settings from before a Myset",
                    "21": "Myset1's bank", "22": "Myset2's bank", "23": "Myset3's bank", "24": "Myset4's bank"},
    "myset_key": {},
}
KEYS = {0x2E: "Fn", 0x22: "record button"}       # press.key -> the button, seen in the emulator (L-Fn: not known)
EV = {"myset_press": "EV_PRESS", "myset_mode": "EV_MODE", "myset_recall": "EV_RECALL", "myset_save": "EV_SAVE",
      "myset_start": "EV_START", "myset_check": "EV_CHECK", "myset_rows": "EV_ROWS", "set_write": "EV_WRITE"}


def base_block(specs):
    """Return block 0 of the stock firmware with the BytesOps of `specs` applied, and stock block 0."""
    blk = bytearray(parse(open(os.path.join(ROOT, L.STOCK), "rb").read()).blocks[0].payload)
    stock = bytes(blk)
    for s in specs:
        for op in load_spec(Path(ROOT, s)).ops:
            assert isinstance(op, BytesOp), s
            if op.block == 0:
                assert bytes(blk[op.offset:op.offset + len(op.expect)]) == op.expect, s
                blk[op.offset:op.offset + len(op.new)] = op.new
    return bytes(blk), stock


def dictionary(keys):
    """Write the dictionary of this build: the events and tables of data/logdict/events.json and this spec's."""
    d = json.load(open(os.path.join(ROOT, "data", "logdict", "events.json")))
    old = L.build_id(d["events"])
    for k in keys:
        TABLES["myset_key"][str(k)] = keys[k]
    events = d["events"] + [dict(e, spec=SPEC, feature="myset") for e in copy.deepcopy(EVENTS)]
    assert len({e["id"] for e in events}) == len(events) and not set(TABLES) & set(d["tables"])
    bid = L.build_id(events)
    out = os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid.hex())
    json.dump({"format": d["format"], "record_size": d["record_size"], "time": d["time"], "levels": d["levels"],
               "note": "The dictionary of data/builds/%s.json: the events of events.json and those of data/specs/%s.json "
               "(experiments/2026-12-06-myset-button-4/NOTES.md). Written by scripts/mkspec_button4.py there."
               % (NAME, SPEC), "tables": {**d["tables"], **TABLES}, "events": events},
              open(out, "w"), indent=1, ensure_ascii=False)
    open(out, "a").write("\n")
    print("wrote", os.path.relpath(out, ROOT))
    return old, bid


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    build = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, stock = base_block(build["specs"])
    get = lambda a, n: blk[a - L.BASE:a - L.BASE + n]  # noqa: E731
    base_syms = json.load(open(os.path.join(ROOT, "data", "specs", "myset-button-2.json")))["_symbols"]
    latch, fix, fixb = (int(base_syms[k], 16) for k in ("LATCH", "FIX", "FIXB"))
    SITES[".sfix"] = (0x7ECD5334, (b"\xdd" + struct.pack("<i", fix - 0x7ECD5334) + b"\xc0\x0c").hex(), SITES[".sfix"][2])
    assert SITES[".sact"][0] == fixb
    SITES[".sact"] = (fixb, (b"\xdd" + struct.pack("<i", 0x7ECD363D - fixb) + b"\x00\x00").hex(), SITES[".sact"][2])
    old_id, bid = dictionary(KEYS)

    ops, taken = [], set()

    def op(addr, new, note, expect=None):
        old = get(addr, len(new))
        assert expect is None or old == expect, "0x%X: the base has %s, expected %s" % (addr, old.hex(), expect.hex())
        assert old != new and not taken & set(range(addr, addr + len(new))), note
        taken.update(range(addr, addr + len(new)))
        ops.append({"type": "bytes", "block": 0, "offset": "0x%X" % (addr - L.BASE), "expect": old.hex(),
                    "new": new.hex(), "_addr": "0x%08X" % addr, "_note": note})

    # log_put: the third `movm [d2,d3,a2,a3],(sp); mov psw,d2` of log-menu's kernel run (log_chg, log_cnt, log_put)
    lo = 0x7E4C9514
    at = [lo + i for i in range(0x40) if get(lo + i, 4) == bytes.fromhex("cff0f2e6")]
    assert len(at) == 3 and at[0] == lo, at

    asm = open(os.path.join(HERE, "mysetlog.s")).read()
    targets = sorted(set(re.findall(r"(?:call|jmp|C16)\s+(?:0x|s_)([0-9a-f]{8})", asm)))
    asm = re.sub(r"(call\s+)0x([0-9a-f]{8})", r"\1s_\2", asm)
    ids = {e["name"]: e["id"] for e in EVENTS}
    args = ["--defsym=s_%s=0x%s" % (t, t) for t in targets]
    asm = "".join(".equ %s, %d\n" % (EV[n], i) for n, i in ids.items()) + asm
    args += ["--defsym=log_put=%#x" % at[2], "--defsym=LATCH=%#x" % latch, "--defsym=FIX=%#x" % fix,
             "--defsym=G2_END=0x7ecd9363"]
    args += ["--section-start=%s=%#x" % (k, v[0]) for k, v in list(CODE.items()) + list(SITES.items())]
    s, o, e, sb = (os.path.join(work, "mysetlog." + k) for k in ("s", "o", "elf", "bin"))
    open(s, "w").write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", o, s)
    L.run(L.BIN + "/mn10300-elf-ld", *args, "-e", "%#x" % CODE[".ma"][0], "-o", e, o)
    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        a, _, n = line.split()
        syms[n] = int(a, 16)

    def section(nm):
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        return open(sb, "rb").read()

    total = {}
    for nm, (lo, hi, where, what) in CODE.items():
        b = section(nm)
        assert lo + len(b) <= hi, "%s: %d B, %d free" % (nm, len(b), hi - lo)
        assert get(lo, hi - lo) == stock[lo - L.BASE:hi - L.BASE], "%s is in use" % nm   # no spec of the build writes there
        op(lo, b, "code: %s, in %s (%d B at 0x%08X, %d B left)" % (what, where, len(b), lo, hi - lo - len(b)))
        total[nm] = len(b)
        print("%s: %d B, %d left" % (nm, len(b), hi - lo - len(b)))
    for nm, (addr, was, what) in SITES.items():
        b = section(nm)
        assert len(b) == len(was) // 2, (nm, len(b), b.hex())
        op(addr, b, "%s (%d B in place)" % (what, len(b)), bytes.fromhex(was))
    for addr, code in TABLE.items():
        op(addr, struct.pack("<I", syms["M_PRESS"]), "Fn dispatcher table 0x7EED5254, code %d (Myset%d): LATCH "
           "0x%08X -> M_PRESS, which calls LATCH" % (code, code - 2262, latch), struct.pack("<I", latch))
    # no branch from outside into the replaced bytes of the hooks, the call sites and the rewritten block
    hits = L.branch_targets_inside([(a, len(w) // 2) for nm, (a, w, _) in SITES.items() if nm not in
                                    (".gate1", ".gate2", ".gate3", ".gate4", ".g2")], blk, work)
    assert not hits, hits
    hits = L.branch_targets_inside([(0x7ECD931B, 0x7ECD9349 - 0x7ECD931B)] + [(lo - 1, hi - lo + 1) for nm, (lo, hi, _, _)
                                   in CODE.items() if nm != ".w1"], blk, work)
    assert not hits, hits         # no word of block 0 points into the code that is dead now

    for half in (0, 4):
        word = b"\xfc\xcc" + old_id[half:half + 4]
        i = blk.find(word)
        assert i >= 0 and blk.find(word, i + 1) < 0 and FLUSH[0] <= L.BASE + i < FLUSH[1], half
        op(L.BASE + i + 2, bid[half:half + 4], "flush task, block header: build id bytes %d-%d %s -> %s "
           "(data/logdict/events-%s.json)" % (half, half + 3, old_id[half:half + 4].hex(), bid[half:half + 4].hex(), bid.hex()))

    out = os.path.join(ROOT, "data", "specs", SPEC + ".json")
    seg3 = sum(n for k, n in total.items() if k != ".w1")
    json.dump({
        "name": SPEC,
        "description": "Myset button, fourth candidate (experiments/2026-12-06-myset-button-4/NOTES.md): the Debug Log "
        "records what the Myset button does, and the shooting icons come back after a press. (1) Events myset_press, "
        "myset_mode, myset_recall, myset_save, myset_start, myset_check, each followed by myset_rows records with the "
        "values of Peaking, Lowest S/S Setting, Spot, Spot Hilight, Spot Shadow, Preset MF distance and the old Spot "
        "Hilight setting 660 from the menu values, the active values, bank 0 and the Myset's bank: %d B of code in "
        "segment 3, in the bytes of the GUI's debug print code, which four changed branches make dead; six call sites "
        "in segments 2 and 3 and the four words of the Fn dispatcher's table. (2) Event set_write for every write of "
        "the settings 402 and 660 through SetUser and through the body of Set_CameraInfo, with the caller: two 6-byte "
        "hooks in segment 1 and %d B in segment 1's free run 0x7E69ED32, which calls only log_put in the kernel range. "
        "(3) The end of the held function, which runs at the key's release, sets the GUI's flag 'show the shooting "
        "icons' after the handler has cleared it: 22 B in place in segment 3. (4) The build id %s of "
        "data/logdict/events-%s.json in the log's block header. Nothing is written with Debug Log Off. Needs the specs "
        "of data/builds/%s.json before it." % (seg3, total[".w1"], bid.hex(), bid.hex(), BASE_BUILD),
        "base": L.STOCK,
        "base_sha256": hashlib.sha256(open(os.path.join(ROOT, L.STOCK), "rb").read()).hexdigest(),
        "_build_id": bid.hex(),
        "_ram": "2 bytes at 0x7E4FD0B8 (uncached 0xBE4FD0B8, PST+120 and PST+121 of the log's state block, cleared at "
        "every start): the mode dial state at the last Myset record, and the state when the press came",
        "_symbols": {k: "0x%08X" % v for k, v in sorted(syms.items()) if k in SYMBOLS},
        "ops": ops}, open(out, "w"), indent=1)
    open(out, "a").write("\n")
    print("wrote", os.path.relpath(out, ROOT), len(ops), "ops:", seg3, "B in segment 3,", total[".w1"], "B in segment 1")

    for key in ("sha256", "camera_tested"):
        build.pop(key, None)
    assert build["label"] in build["what"] and build["label"] != LABEL
    build["what"] = build["what"].replace(build["label"], LABEL) + (
        "; with Debug Log On the log records each press of a Myset button, each Myset save and recall, each start, the "
        "values of the six rows at each of them and every write of the Spot Hilight setting; the shooting icons show "
        "again after a press")
    build["label"] = LABEL
    build["specs"] = build["specs"] + ["data/specs/%s.json" % SPEC]
    bout = os.path.join(ROOT, "data", "builds", NAME + ".json")
    json.dump(build, open(bout, "w"), indent=1, ensure_ascii=False)
    open(bout, "a").write("\n")
    print("wrote", os.path.relpath(bout, ROOT))


if __name__ == "__main__":
    main()
