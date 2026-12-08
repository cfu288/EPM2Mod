"""Write data/specs/myset-modescreen-2.json and its log dictionary: the Myset mode-screen candidate of
experiments/2026-12-07-myset-issue40 (this script is its mkspec_issue40.py, changed only where the combined build
needs it: experiments/2026-12-08-combined-1/NOTES.md). The code is issue40.s unchanged; it goes into the `sdk api`
handlers m01-m08 (EasyPrint, a printing group the owner released on 2026-12-08) in place of n24-n26, which the card
runner's Custom Menu item table holds; its base is iso-low-4 with artbkt-names, myset-button-2, myset-coverage and
myset-log-2; no build description is written (gen/card-runner/mkspec.py writes data/builds/combined-1.json).

    uv run python experiments/2026-12-08-combined-1/scripts/mkspec_modescreen2.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

Research code. The spec goes after the specs of data/builds/myset-button-4.json. It holds:
  1. issue40.s in the bytes of the `sdk api` handlers m01-m08 (segment 2), whose table words point at a stock
     `clr d0` / `retf`, and five call sites (segments 2 and 3);
  2. the row "Mysets for iAUTO" (setting 442) as the 7th row of Custom Menu B > Button Function: a sub-item
     record, panel 114's child list (moved into the area), list 652's descriptor, its value list, and the text 1511 in every language;
  3. the build id of the dictionary in the log's block header.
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
sys.path.insert(0, os.path.join(ROOT, "gen", "lss-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
import mkspec_log as L  # noqa: E402
from blob import RUNTIME, Blob  # noqa: E402
from epm2mod.container import parse  # noqa: E402
from epm2mod.spec import BytesOp, load_spec  # noqa: E402
import importlib.util  # noqa: E402

_cr = importlib.util.spec_from_file_location("card_runner_mkspec", os.path.join(ROOT, "gen", "card-runner", "mkspec.py"))
CR = importlib.util.module_from_spec(_cr)
_cr.loader.exec_module(CR)

BASE_BUILD, NAME, SPEC = "iso-low-4", "combined-1", "myset-modescreen-2"
EXTRA = ["data/specs/%s.json" % s for s in ("artbkt-names", "myset-button-2", "myset-coverage", "myset-log-2")]
RUN = ("m01", "m08")                             # EasyPrint handlers: the strict test of gen/card-runner/mkspec.py
BASE_DICT = "events-%s.json" % json.load(open(os.path.join(ROOT, "data", "specs", "myset-log-2.json")))["_build_id"]
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
NOTES = "experiments/2026-12-07-myset-issue40/NOTES.md and experiments/2026-12-08-combined-1/NOTES.md"
TABLE = 0x7EBF8180                               # the `sdk api` table (636 x 12 B)
STUB = 0x7E611AE7                                # stock `clr d0; retf`, as space-proof (M06) and iso-low-4 (n27)
ALIASES = (0, 0x40000000, (0x402C0020 - L.BASE) & 0xFFFFFFFF, (0x402C0020 - L.BASE + 0x40000000) & 0xFFFFFFFF)
SITES = {   # name -> (address, the base build's bytes, note)
    ".sopen": (0x7EDFDA58, "ddac44dfff0004", "the mode screen's open routine 0x7EDFDA2A: `call GMD2,[],4` -> `call "
               "OPEN,[],4` (OPEN sets the iAUTO record for the row and the saved Mysets, then calls GMD2)"),
    ".sstep": (0x7EDFDC76, "f0478c14a4c836", "the mode screen's arrow handler 0x7EDFDBD2: `movbu (a3),d1; mov d3,d0; "
               "extbu d0; cmp d1,d0; beq 0x7EDFDCB1` -> `jmp STEP; nop; nop` (STEP does the same, and up or down on a "
               "Myset entry steps to the next saved Myset)"),
    ".schoose": (0x7EDFDD6F, "f00488f82574f0f1", "the mode screen's OK handler 0x7EDFDCC4, table path: `mov (a0),a1; "
                 "mov d2,d0; mov (116,a1),a1; calls (a1)` (setModeDialState) -> `mov d2,d0; call CHOOSE,[],4` "
                 "(myset_screen, then the same call)"),
    ".sfixa": (0x7EBF2F5C, "cdb3ef0004", "FIXA (myset-button-2), no button holds the Myset that is on: `call "
               "PREV,[],4` -> `jmp FIXE` (with the row On the Myset stays; Off: PREV and FIXB as before)"),
    ".srows": (0x7ECE6519, "fcde3093cd7e", "ROWS (myset-log): `mov IDS,a2` -> `jmp VROWS; nop` (three records per "
               "store: myset_rows as before, myset_vals, myset_vals2)"),
}
SYMBOLS = ("OPEN", "SETE1", "STEP", "MSTEP", "CHOOSE", "CHLOG", "SLOG", "FIXE", "VROWS", "RB", "L0", "L1", "L2",
           "KIDS114")

# The row: Custom Menu B > Button Function (panel 114) gets a 7th row. The sub-item table is walked from top to
# bottom; records 105-110 are panel 114's rows, 111-115 panel 110's (Dial Function), 116 panel 651's Myset1 row
# (panel 651, "Mode Dial Function", is in no child list: no menu reaches it). Records 111-115 move one place down
# over 116, and 111 is the new row.
SUBROWS = 0x7EFEF4FC
R111 = SUBROWS + 111 * 20
ROWREC = (114, 96, 442, 2, 7, 1, 1511, 0)       # panel 114, title 96 "Button Function", setting 442, text 1511
KIDS_WORD, KIDS_OLD = 0x7EFFADC0, 0x7EFF9174     # panel 114's record: its child list pointer
DESC652, ITEMS257 = 0x7F00C75C, 0x7F008C88       # list 652 (panel 651's Myset1 picker); the stock Off/On items of 257
TEXT_ID, TEXT = 1511, "Mysets for iAUTO"       # 1511: the E-M5 Multi Function help, which no E-PM2 screen shows
                                                 # and no spec uses (the mod's rows use 1474, 1497-1510); 18 characters
                                                 # in its shortest language, so the name fits in place in every blob
VT652, DLOG_VT = 0x7F014614 + 4 * 652, 0x7EE3CF04   # value -> text word of list 652; Debug Log's list: 0 Off, 1 On
SETTING = 442                                    # prm 0x6901, u8, full-reset default 0, no stock reader
                                                 # (experiments/2026-11-18-look-editor/settings.md, tier 1)

def ev_rows(eid, name, doc, a, b):
    return {"id": eid, "name": name, "level": "info", "doc": doc, "names": {"b.store": "myset_store"},
            "args": [{"name": "a", "format": "hex", "fields": [
                {"name": n, "shift": 8 * i, "bits": 8, "format": "dec"} for i, n in enumerate(a)]},
                {"name": "b", "format": "hex", "fields": [
                    {"name": n, "shift": 8 * i, "bits": 8, "format": "dec"} for i, n in enumerate(b)] + [
                    {"name": "store", "shift": 24, "bits": 8, "format": "dec"}]}]}


EVENTS = [
    ev_rows(2827, "myset_vals", "The settings a Myset carries for the issue #40 criteria, as stored numbers (low byte), "
            "from one store; written after each myset_rows record. a: mode (43: the shooting mode a Myset keeps, 3-6 = "
            "P, A, S, M), picture (111: Picture Mode, 100 = an ART entry), art_entry (623: the ART entry, 0 = ART1), "
            "wb (9: White Balance, 0 = Auto). b: af_target (85), highlight (384), shadow (385): the tone curve, signed",
            ["mode", "picture", "art_entry", "wb"], ["af_target", "highlight", "shadow"]),
    {"id": 2828, "name": "myset_vals2", "level": "info",
     "doc": "Second part of myset_vals, from the same store. a: expcomp (2: exposure compensation, signed 16 bits, "
     "1/256 EV: 85 = +0.3, 170 = +0.7, 256 = +1.0), wb_a1, wb_a2 (39, 91: the WB shift A; one of them is Auto WB's, "
     "the other the WB in use, I). b: wb_g1, wb_g2 (132, 133: the shift G, the same pair), exp_mode (24: the "
     "exposure mode in use, 3-6 = P, A, S, M). The shifts are signed",
     "names": {"b.store": "myset_store"},
     "args": [{"name": "a", "format": "hex", "fields": [
         {"name": "expcomp", "shift": 0, "bits": 16, "format": "dec"},
         {"name": "wb_a1", "shift": 16, "bits": 8, "format": "dec"},
         {"name": "wb_a2", "shift": 24, "bits": 8, "format": "dec"}]},
         {"name": "b", "format": "hex", "fields": [
             {"name": "wb_g1", "shift": 0, "bits": 8, "format": "dec"},
             {"name": "wb_g2", "shift": 8, "bits": 8, "format": "dec"},
             {"name": "exp_mode", "shift": 16, "bits": 8, "format": "dec"},
             {"name": "store", "shift": 24, "bits": 8, "format": "dec"}]}]},
    {"id": 2829, "name": "myset_screen", "level": "info",
     "doc": "The mode screen with the row Mysets for iAUTO: kind open (the screen opens; the iAUTO record is "
     "set), step (up or down on a Myset entry), choice (OK on an entry). entry = the entry under the cursor (3 = the "
     "iAUTO position; 6-9 = P, A, S, M); mode = the record's API mode at open and step, the mode chosen at a choice "
     "(2 iAUTO, 9-12 P/A/S/M, 16-19 Myset1-4); row = setting 442 (1 = On). shown.text = the record's help text "
     "(1328 iAUTO's, 604-607 Myset1-4), shown.picture = its picture id (348 = iAUTO's)",
     "names": {"what.mode": "api_mode"},
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "kind", "shift": 0, "bits": 8, "enum": {"1": "open", "2": "step", "3": "choice"}},
         {"name": "entry", "shift": 8, "bits": 8, "format": "dec"},
         {"name": "mode", "shift": 16, "bits": 8, "format": "dec"},
         {"name": "row", "shift": 24, "bits": 8, "format": "dec"}]},
         {"name": "shown", "format": "hex", "fields": [
             {"name": "text", "shift": 0, "bits": 16, "format": "dec"},
             {"name": "picture", "shift": 16, "bits": 16, "format": "dec"}]}]},
]
API_NAMES = {"2": "iAUTO", "3": "SCN", "5": "movie", "15": "ART", "16": "Myset1", "17": "Myset2", "18": "Myset3",
             "19": "Myset4"}
EV = {"myset_rows": ("EV_ROWS", 2822), "myset_vals": ("EV_VALS", 2827), "myset_vals2": ("EV_VALS2", 2828),
      "myset_screen": ("EV_SCREEN", 2829)}


def base_blocks(specs):
    """Return blocks 0 and 1 with the BytesOps of `specs` applied, and stock block 0."""
    blocks = [bytearray(b.payload) for b in parse(open(os.path.join(ROOT, L.STOCK), "rb").read()).blocks[:2]]
    stock = bytes(blocks[0])
    for s in specs:
        for op in load_spec(Path(ROOT, s)).ops:
            assert isinstance(op, BytesOp), s
            if op.block < 2:
                assert bytes(blocks[op.block][op.offset:op.offset + len(op.expect)]) == op.expect, s
                blocks[op.block][op.offset:op.offset + len(op.new)] = op.new
    return bytes(blocks[0]), bytes(blocks[1]), stock


def dictionary():
    """Write the dictionary: myset-button-4's events and tables and this spec's."""
    d = json.load(open(os.path.join(ROOT, "data", "logdict", BASE_DICT)))
    old = L.build_id(d["events"])
    assert old.hex() == BASE_DICT[7:23]
    events = d["events"] + [dict(e, spec=SPEC, feature="myset") for e in copy.deepcopy(EVENTS)]
    assert len({e["id"] for e in events}) == len(events)
    d["tables"]["api_mode"].update(API_NAMES)
    bid = L.build_id(events)
    d["note"] = ("The dictionary of data/builds/%s.json: the events of %s and those of data/specs/%s.json (%s). "
                 "Written by scripts/mkspec_issue40.py there." % (NAME, BASE_DICT, SPEC, NOTES))
    d["events"] = events
    out = os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid.hex())
    json.dump(d, open(out, "w"), indent=1, ensure_ascii=False)
    open(out, "a").write("\n")
    print("wrote", os.path.relpath(out, ROOT))
    return old, bid


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    build = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, b1, stock = base_blocks(build["specs"] + EXTRA)
    hs = CR.handlers(stock)
    names = CR.run_of(hs, RUN[0], last=RUN[1])
    HANDLERS = [(n, hs[n][0]) for n in names]
    AREA = CR.strict(blk, hs, names, work)       # the strict single-reference test, as for the runner's runs
    get = lambda a, n: blk[a - L.BASE:a - L.BASE + n]  # noqa: E731
    syms2 = json.load(open(os.path.join(ROOT, "data", "specs", "myset-button-2.json")))["_symbols"]
    old_id, bid = dictionary()
    ops, taken = [], set()

    def op(addr, new, note, expect=None, block=0):
        if block == 0:
            old = get(addr, len(new))
            off = addr - L.BASE
        else:
            off = addr
            old = b1[off:off + len(new)]
        assert expect is None or old == expect, "0x%X: the base has %s, expected %s" % (addr, old.hex(), expect.hex())
        assert old != new and not taken & {(block, a) for a in range(off, off + len(new))}, note
        taken.update((block, a) for a in range(off, off + len(new)))
        o = {"type": "bytes", "block": block, "offset": "0x%X" % off, "expect": old.hex(), "new": new.hex(),
             "_note": note}
        if block == 0:
            o["_addr"] = "0x%08X" % addr
        ops.append(o)

    # log_put: the third `movm [d2,d3,a2,a3],(sp); mov psw,d2` of log-menu's kernel run
    lo = 0x7E4C9514
    at = [lo + i for i in range(0x40) if get(lo + i, 4) == bytes.fromhex("cff0f2e6")]
    assert len(at) == 3 and at[0] == lo, at

    # The handlers of RUN: stock bytes in the base build, and their table words the only windows into them (block 0, every byte
    # offset, the four aliases of tools/freespace.py), as the strict test of iso-low-4 for n27.
    lo, hi = AREA
    entries = [next(e for e in range(636) if get(TABLE + 12 * e + 8, 4) == struct.pack("<I", a)) for _, a in HANDLERS]
    words = [(TABLE + 12 * e + 8, a) for e, (_, a) in zip(entries, HANDLERS)]
    assert get(lo, hi - lo) == stock[lo - L.BASE:hi - L.BASE], "the handlers' bytes are in use"
    assert all(get(w, 4) == struct.pack("<I", a) for w, a in words) and get(STUB, 3) == bytes.fromhex("00de00")
    wins = []
    for a in range(lo, hi):
        for al in ALIASES:
            w, i = struct.pack("<I", (a + al) & 0xFFFFFFFF), -1
            while (i := blk.find(w, i + 1)) >= 0:
                wins.append((L.BASE + i, a, al))
    assert sorted(wins) == sorted((w, a, 0) for w, a in words), wins

    asm = open(os.path.join(HERE, "issue40.s")).read()
    targets = sorted(set(re.findall(r"s_([0-9a-f]{8})", asm)))
    asm = "".join(".equ %s, %d\n" % v for v in EV.values()) + asm
    args = ["--defsym=s_%s=0x%s" % (t, t) for t in targets]
    args += ["--defsym=log_put=%#x" % at[2]] + ["--defsym=%s=%s" % (k, syms2[k]) for k in ("GMD2", "PREV", "FIXB")]
    args += ["--section-start=.x=%#x" % lo] + ["--section-start=%s=%#x" % (k, v[0]) for k, v in SITES.items()]
    s, o, e, sb = (os.path.join(work, "issue40." + k) for k in ("s", "o", "elf", "bin"))
    open(s, "w").write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", o, s)
    L.run(L.BIN + "/mn10300-elf-ld", *args, "-e", "%#x" % lo, "-o", e, o)
    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        a, _, n = line.split()
        syms[n] = int(a, 16)

    def section(nm):
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        return open(sb, "rb").read()

    code = section(".x")
    assert len(code) <= hi - lo, (len(code), hi - lo)
    kids = syms["KIDS114"]
    assert get(KIDS_OLD, 56) == struct.pack("<14I", 184, 47, 186, 48, 187, 53, 188, 51, 602, 158, 605, 56, 0, 0)
    assert code[kids - lo:kids - lo + 64] == get(KIDS_OLD, 48) + struct.pack("<4I", 652, SETTING, 0, 0)
    print(".x: %d B of %d, %d left" % (len(code), hi - lo, hi - lo - len(code)))
    op(lo, code, "code and data: OPEN, SETE1, STEP, MSTEP, CHOOSE, CHLOG, SLOG, FIXE, VROWS, RB, the three setting "
       "lists of the Myset log records and panel 114's moved child list (KIDS114 0x%08X); in segment 2 in the bytes of "
       "the `sdk api` handlers %s-%s (0x%08X-0x%08X, %d B, %d B left)" % (kids, RUN[0], RUN[1], lo, hi, hi - lo, hi - lo - len(code)))
    for (w, a), ent, (what, _) in zip(words, entries, HANDLERS):
        op(w, struct.pack("<I", STUB), "`sdk api` table 0x7EBF8180, entry %d (%s), handler word: 0x%08X -> 0x%08X, a "
           "stock `clr d0` / `retf`: the shell command cannot enter the bytes above" % (ent, what, a, STUB), struct.pack("<I", a))
    for nm, (addr, was, what) in SITES.items():
        b = section(nm)
        assert len(b) == len(was) // 2, (nm, len(b), b.hex())
        op(addr, b, "%s (%d B in place)" % (what, len(b)), bytes.fromhex(was))
    hits = L.branch_targets_inside([(a, len(w) // 2) for a, w, _ in SITES.values()], blk, work)
    assert not hits, hits

    # The row
    rec = lambda i: get(SUBROWS + 20 * i, 20)  # noqa: E731
    unpack = lambda b: struct.unpack("<HHIIHHHH", b)  # noqa: E731
    assert [unpack(rec(i))[0] for i in range(105, 111)] == [114] * 6
    assert [unpack(rec(i))[:3] for i in range(111, 116)] == [(110, 99, s) for s in (70, 74, 72, 76, 342)]
    assert unpack(rec(116)) == (651, 1353, 490, 2, 7, 1, 604, 0)
    assert unpack(rec(117))[0] == 651
    for i in range(111, 117):                    # nothing points at the records that move
        assert blk.count(struct.pack("<I", SUBROWS + 20 * i)) == 0, i
    op(R111, struct.pack("<HHIIHHHH", *ROWREC) + b"".join(rec(i) for i in range(111, 116)), "sub-item records "
       "111-116: {panel 114 'Button Function', title 96, setting %d, 2, 7, 1, text %d, 0}, the 7th row of Button "
       "Function, then panel 110's five rows (Dial Function: settings 70, 74, 72, 76, 342), each one record later, over "
       "record 116 (panel 651 'Mode Dial Function', Myset1; no menu reaches panel 651)" % (SETTING, TEXT_ID))
    assert get(KIDS_WORD, 4) == struct.pack("<I", KIDS_OLD) and blk.count(struct.pack("<I", KIDS_OLD)) == 1
    op(KIDS_WORD, struct.pack("<I", kids), "panel 114 (Button Function), child list pointer 0x%08X -> 0x%08X: the "
       "list with its 7th entry (list 652, setting %d), in the area above" % (KIDS_OLD, kids, SETTING))
    assert struct.unpack("<HHIII", get(DESC652, 16)) == (490, 9, 0, 1, 0x7F00B7F4)
    assert blk.count(struct.pack("<I", DESC652)) == 1
    assert struct.unpack("<HHIII", get(0x7F00C78C, 16)) == (257, 2, 0, 1, ITEMS257)   # light-box's picker uses them
    op(DESC652, struct.pack("<HHIII", SETTING, 2, 0, 1, ITEMS257), "list descriptor of 652 (the picker of panel 651's "
       "Myset1 row; no menu reaches panel 651): setting 490, 9 items -> setting %d, the stock Off/On items 0x%08X of "
       "setting 257 (Light Box's picker uses them too)" % (SETTING, ITEMS257))
    assert get(VT652, 4) == bytes(4) and get(DLOG_VT, 48) == struct.pack("<12I", 0, 2, 1371, 0, 0, 0, 1, 2, 198, 0, 0, 0)
    # The value the row shows: two records of the value display table (32 B each, {setting, value, 1 icon / 2 text,
    # id}) of setting 490 (panel 651's Myset1 row; no menu shows 490) re-keyed to 442: 0 Off, 1 On
    for a, rec_old, rec_new in ((0x7EFF6020, (490, 0, 2, 1371), (SETTING, 0, 2, 1371)),
                                (0x7EFF5F20, (490, 1, 2, 1579), (SETTING, 1, 2, 198))):
        assert struct.unpack("<4I", get(a, 16)) == rec_old
        op(a, struct.pack("<4I", *rec_new), "value display record %r (setting 490, panel 651's Myset1 row, which no "
           "menu shows) -> %r: the row shows %s" % (rec_old, rec_new, "Off" if rec_new[1] == 0 else "On"))
    op(VT652, struct.pack("<I", DLOG_VT), "value -> text list of list 652: null -> 0x%08X, the Debug Log row's list (0 Off, "
       "1 On), which the row shows as its value" % DLOG_VT)

    # The row's text, in place in every language blob (no other id reads the bytes that change)
    new = TEXT.encode("utf-16-le") + b"\0\0"
    for entry in range(1, 35):
        blob = Blob(b1, entry)
        at_ = blob.offset(TEXT_ID)
        assert 2 * len(blob.text(TEXT_ID)) + 2 >= len(new), blob.code
        p0 = blob.pointers[TEXT_ID]
        for t, p in enumerate(blob.pointers):
            assert t == TEXT_ID or not p0 <= p < p0 + len(new), (blob.code, t)
        op(at_, new, "language %s: text %d %r -> %r (the row's name; in place)" % (blob.code, TEXT_ID,
           blob.text(TEXT_ID)[:30], TEXT), block=1)

    for half in (0, 4):
        w = b"\xfc\xcc" + old_id[half:half + 4]
        i = blk.find(w)
        assert i >= 0 and blk.find(w, i + 1) < 0 and FLUSH[0] <= L.BASE + i < FLUSH[1], half
        a, b = old_id[half:half + 4], bid[half:half + 4]
        for k in range(4):                       # changed bytes only: a byte both ids share is not kept by this spec
            if a[k] != b[k]:
                op(L.BASE + i + 2 + k, b[k:k + 1], "flush task, block header: build id byte %d %02x -> %02x "
                   "(data/logdict/events-%s.json)" % (half + k, a[k], b[k], bid.hex()))

    out = os.path.join(ROOT, "data", "specs", SPEC + ".json")
    json.dump({
        "name": SPEC,
        "description": "Mysets on the mode screen (GitHub issue #40; %s). A row 'Mysets for iAUTO' (setting "
        "%d, Off by default) as the 7th row of Custom Menu B > Button Function. With it On the mode screen's iAUTO "
        "position is a Myset entry: its text line reads Myset1-Myset4, up and down step through the saved Mysets, OK "
        "loads the Myset with its own shooting mode (the stock mode dial states 53-56); with no Myset saved it stays "
        "iAUTO. The check of myset-button-2 keeps a Myset on while the row is On. The Debug Log writes myset_screen at "
        "each open, step and choice, and myset_vals / myset_vals2 after each myset_rows record (shooting mode, "
        "Picture Mode, ART entry, WB, WB shift, exposure compensation, AF target, highlight and shadow). %d B of code "
        "and data in segment 2 in the bytes of the `sdk api` handlers %s-%s (from 0x%08X), whose table words point at a stock "
        "stub; five call sites; the sub-item records 111-116, panel 114's child list pointer, list 652's descriptor "
        "and text %d in every language blob; the build id %s of data/logdict/events-%s.json in the log's block "
        "header. Needs the specs of data/builds/%s.json and %s before it."
        % (NOTES, SETTING, len(code), RUN[0], RUN[1], lo, TEXT_ID, bid.hex(), bid.hex(), BASE_BUILD, ", ".join(EXTRA)),
        "base": L.STOCK,
        "base_sha256": hashlib.sha256(open(os.path.join(ROOT, L.STOCK), "rb").read()).hexdigest(),
        "_build_id": bid.hex(),
        "_symbols": {k: "0x%08X" % v for k, v in sorted(syms.items()) if k in SYMBOLS},
        "ops": ops}, open(out, "w"), indent=1)
    open(out, "a").write("\n")
    print("wrote", os.path.relpath(out, ROOT), len(ops), "ops")


if __name__ == "__main__":
    main()
