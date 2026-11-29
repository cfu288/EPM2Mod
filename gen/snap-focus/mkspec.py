"""Write Snap Focus (experiments/2026-11-28-snap-focus/design.md, section 5): three specs and the build description.

    uv run python gen/snap-focus/mkspec.py WORKDIR [LISTING.txt]
    WORKDIR  scratch folder for the assembler files (outside the repository)

data/specs/custom-menu-rows-6.json takes the place of custom-menu-rows-4 in data/builds/light-box-dial.json. It is
custom-menu-rows-4 with one row more: "Snap Focus" in group A after Peaking (setting 451, list 654).
  item table: 85 rows + the end group at 0x7EBF1FC0 (16 B earlier, so it still ends at 0x7EBF2512);
  child list: 86 entries in place at 0x7EE3CBF4 (8 B longer); Debug Log's value -> text list moves to the free run
    0x7EE3CF04 (in place it would reach page 594's child list at 0x7EE3CEE4, spot-menu);
  row constants: last index 84, count 85, row-state array 170 B; rows in group A 11 -> 12.

data/specs/snap-menu.json: the row's picker. Setting 451 (prm tag 0xD7D1, u8, full-reset default 0; no stock code
reads it, experiments/2026-11-18-look-editor/settings.md tier 1). List 654 (panel 651's Myset3 list; no menu reaches
panel 651) gets its descriptor re-keyed to 451 and its nine item records rewritten in place with eight: Off, 1m, 1.5m,
2m, 2.5m, 3.5m, 5m, INF, Hyperfocal (stock numeric kinds 4 and 11 with the unit text 1768, kind 2 for Off, INF and
Hyperfocal; the row shows H for Hyperfocal). Its value -> text
list goes into the free run 0x7EE40760.

data/specs/snap-focus.json goes last: the code. The texts of the row (1510 label, 1474 help, 1768 "m", 1954 "H": E-M5
texts no E-PM2 screen shows) are written into the loaded language's pointer array at each refresh of the live-view
panel, as the film loader writes its own, so they read the same in every menu language.
"""

import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "lss-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
from mkspec import Ops, image, spec  # noqa: E402  (gen/lss-menu)
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
import mkspec_log as L  # noqa: E402
from epm2mod.container import parse  # noqa: E402
from epm2mod.spec import BytesOp, load_spec  # noqa: E402

BUILD = "light-box-dial"
OLD, ROWS6, MENU, CODE = "custom-menu-rows-4", "custom-menu-rows-6", "snap-menu", "snap-focus"
LABEL_DATE = "2026.12.06"

# custom-menu-rows-6
OLD_ITEMS, ITEMS_TABLE, KIDS = 0x7EBF1FD0, 0x7EBF1FC0, 0x7EE3CBF4
OLD_ROWS, ROWS = 84, 85
SETTING, LIST, T_LABEL, T_HELP, T_M, T_H = 451, 654, 1510, 1474, 1768, 1954
T_INF, T_HYP = 1353, 1476                         # 'Mode Dial Function' (panel 651, unreachable), 'LV Close Up Mode'
TAG = 0xD7D1                                     # prm tag of setting 451
AT = 8                                           # after Peaking (index 7 of group A)
ROW = struct.pack("<HHIHHHH", 0, T_LABEL, SETTING, 10, T_HELP, LIST, 0)   # order 10: unused in group A
KID = struct.pack("<II", LIST, SETTING)
OLD_DLOG_VT, DLOG_VT, DLOG_WORD = 0x7EE3CE9C, 0x7EE3CF04, 0x7F014F94
GROUP_A = 0x7E8EE850
CONSTS = {
    "2da800": ("2daa00", "clear the row-state array, 168 -> 170 bytes"),
    "a553": ("a554", "cmp last index 83 -> 84"),
    "aa54": ("aa55", "cmp row count 84 -> 85"),
    "8553": ("8554", "wrap to last index 83 -> 84"),
    "8053": ("8054", "wrap to last index 83 -> 84"),
    "a053": ("a054", "cmp last index 83 -> 84"),
}

# snap-menu
DESC, ITEMS, VT_WORD = 0x7F00C77C, 0x7F00B9EC, 0x7F014614 + 4 * LIST
NAMES = 0x7EE40760                               # free run 0x7EE40760-0x7EE40877 (reclaim-space row 8)
T_OFF = 1371
VALUES = [(2, T_OFF, 0, 0, 0), (4, 1, T_M, 0, 0), (11, 1, 5, T_M, 0), (4, 2, T_M, 0, 0), (11, 2, 5, T_M, 0),
          (11, 3, 5, T_M, 0), (4, 5, T_M, 0, 0), (2, T_INF, 0, 0, 0), (2, T_HYP, 0, 0, 0)]   # the list
ROWVALS = VALUES[:-1] + [(2, T_H, 0, 0, 0)]       # the row's value: H in place of Hyperfocal
SHOWN = ["Off", "1m", "1.5m", "2m", "2.5m", "3.5m", "5m", "INF", "Hyperfocal"]
DIST = [0, 100, 150, 200, 250, 350, 500, 10000, 0]   # cm; INF = 100 m; index 8 = H

# snap-focus
AREA = (0x7EBB2D18, 0x7EBB2FEC)                  # segment 2, code (the probes' run)
AREA_B = (0x7EBF1F50, 0x7EBF1FC0)                # segment 2, reclaim-space row 1: after peaking-direct-4, before the item table
AREA_C = (0x7EBF2E98, 0x7EBF2F20)                # segment 2, reclaim-space row 1
AREA_D = (0x7ECB0FD8, 0x7ECB1000)                # segment 2, after card-looks-9
RS = (0x7EE46C3C, 0x7EE46CB0)                    # segment 3, free run (reclaim-space row 8): the label's record
DATA = (0x7EE46F10, 0x7EE4709D)                  # segment 3, free run (reclaim-space row 7): texts and formats
TABS = (DLOG_VT + 72, 0x7EE3CFE2)                # after Debug Log's moved list: the distance and f-number tables
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
OLD_ID = "afe27672d672fc95"
EVENTS = ["snap_check", "snap_drive", "snap_reply"]
FN_SLOT, FN_STUB = 0x7EED5288, 0x7ECD7B18
LABEL_RECT = (8, 8, 520, 32)
LANG, LANG_SPAN = 0xBFF3D000, 0x43000
CHECKN = 3                                       # refreshes after the reply before the check
TEXTS = {T_LABEL: "Snap Focus", T_HELP: "Fn set to MF focuses\r\nat this distance.", T_M: "m", T_H: "H",
         T_INF: "INF", T_HYP: "Hyperfocal"}
FMTS = {"F_STD": "SNAP %s sharp %s-%sm", "F_FAR": "SNAP %s sharp %sm+", "F_H": "SNAP H %sm sharp %sm+",
        "F_NOZ": "SNAP %s", "F_NS": "SNAP: lens not supported"}
NUMFMTS = {"F_N1": "%d.%d", "F_N0": "%d"}
NL = {"F_NL": "SNAP: no lens"}
LABELS = ["", "1m", "1.5m", "2m", "2.5m", "3.5m", "5m", "INF"]   # the row's value in the label, as the menu shows it
SH = (0x7EE53D04, 0x7EE53D6A)                    # segment 3, free run (reclaim-space row 5): HCM
DN = (0x7EE54860, 0x7EE548B1)                    # segment 3, free run (reclaim-space row 3): the label's value texts
DL = (NAMES + 10 * 24, 0x7EE40877)               # after the row's value list: the no-lens text
# f-number x 10 for each third of a stop from f/1 (Av 0): index k = Av x 3, Av = setting 3001 / 256
NT = [10, 11, 13, 14, 16, 18, 20, 22, 25, 28, 32, 35, 40, 45, 50, 56, 63, 71, 80, 90, 100, 110, 130, 140, 160, 180,
      200, 220, 250, 290, 320]

ASM = open(os.path.join(HERE, "snap.s")).read()

CALLS = [
    (0x7ED60F1D, "dd57cff8ff0008", "call T_INIT,[],8",
     "live-view panel (class 0x600A), end of the first refresh 0x7ED60A95: `call 0x7ecede74,[],8` -> "
     "`call T_INIT,[],8`"),
    (0x7ED61377, "ddfdcaf8ff0008", "call T_UPD,[],8",
     "live-view panel, end of the data-update refresh 0x7ED60F27: `call 0x7ecede74,[],8` -> `call T_UPD,[],8`"),
]
DATA_OPS = [
    (0x7ED60A45, "8f01", "8f00", "panel builder 0x7ED60A3E: `mov 1,d3` -> `mov 0,d3`: the child loop starts at index 0"),
    (0x7ED60A4F, "8a04", "8a00", "panel builder: `mov 4,d2` -> `mov 0,d2`: table offset of index 0"),
    (0x7E8E8ED4, "00000000", "RES", "initial value of the RAM word 0x602B8A14, index 0 of the live-view panel's table "
     "of widget resources (a zero word the stock loop never reads) -> the label's record RES"),
    (FN_SLOT, struct.pack("<I", FN_STUB).hex(), "T_SNAP", "Fn dispatcher 0x7ECD7A61, hash table 0x7EED5254 slot 6 "
     "{67 = code 88 (MF) - 21, handler}: the handler 0x7ECD7B18 -> T_SNAP"),
]


def wide(label, s):
    return "%s:\n    .short %s, 0\n" % (label, ", ".join(str(ord(c)) for c in s))


def rows6(specs):
    before = specs[:specs.index("data/specs/%s.json" % OLD)]
    o = Ops(*image(before))
    old = json.load(open(os.path.join(ROOT, "data", "specs", OLD + ".json")))
    for x in old["ops"]:
        a, note = x.get("_addr"), x["_note"]
        if a == "0x%08X" % OLD_ITEMS:
            t = bytes.fromhex(x["new"])
            assert len(t) == OLD_ROWS * 16 + 2
            assert struct.unpack_from("<HHI", t, (AT - 1) * 16) == (0, 1505, 458), "row 7 is not Peaking"
            assert struct.unpack_from("<HHI", t, AT * 16) == (0, 47, 238), "row 8 is not AF Illuminator"
            cut = AT * 16
            o.add(ITEMS_TABLE, t[:cut] + ROW + t[cut:], "Custom Menu item table, 85 rows + the end group 98: the 84 "
                  "rows of custom-menu-rows-4 and {group 0, text %d 'Snap Focus', setting %d, order 10, help %d, value "
                  "list %d, 0} at index %d, after Peaking" % (T_LABEL, SETTING, T_HELP, LIST, AT))
        elif a == "0x%08X" % KIDS:
            k = bytes.fromhex(x["new"])
            assert len(k) == (OLD_ROWS + 1) * 8 and k[-8:] == bytes(8)
            cut = AT * 8
            o.add(KIDS, k[:cut] + KID + k[cut:], "Custom Menu child list, 86 entries + zero entry, in place (8 B "
                  "longer): custom-menu-rows-4's list and (list %d, setting %d) at index %d" % (LIST, SETTING, AT))
        elif note.startswith("item-table address"):
            assert x["new"].endswith(struct.pack("<I", OLD_ITEMS).hex())
            o.add(int(a, 16), bytes.fromhex(x["new"][:4]) + struct.pack("<I", ITEMS_TABLE),
                  "item-table address -> 0x%08X" % ITEMS_TABLE)
        elif a == "0x%08X" % OLD_DLOG_VT:
            o.add(DLOG_VT, bytes.fromhex(x["new"]), "value -> text list of the Debug Log row, moved to the free run "
                  "0x%08X: 0 Off (text 1371), 1 On (text 198), end mark (in place after the longer child list it "
                  "would reach page 594's child list at 0x7EE3CEE4)" % DLOG_VT)
        elif a == "0x%08X" % DLOG_WORD:
            o.add(DLOG_WORD, struct.pack("<I", DLOG_VT), "value -> text list 608: null -> 0x%08X" % DLOG_VT)
        elif a == "0x%08X" % GROUP_A:
            assert x["new"] == "0b00"
            o.add(GROUP_A, struct.pack("<H", 12), ".data image (RAM 0x602BE390): rows in group 0 (A), 10 -> 12 "
                  "(Peaking, Snap Focus)")
        elif x["new"] in CONSTS:
            new, what = CONSTS[x["new"]]
            o.add(int(a, 16), bytes.fromhex(new), "%s: %s" % (note.split(":")[0], what))
        else:
            n = dict(x)
            blk = o.b0 if x["block"] == 0 else o.b1
            off = int(x["offset"], 16)
            assert blk[off:off + len(x["new"]) // 2].hex() == x["expect"], note
            n["_note"] = note + " (as custom-menu-rows-4)"
            o.ops.append(n)
    assert sum(1 for x in o.ops if x["_note"].startswith("item-table address")) == 10
    assert sum(1 for x in o.ops if x["new"] in [v[0] for v in CONSTS.values()]) == 9
    assert len(o.ops) == len(old["ops"])
    spec(ROWS6, "The Custom Menu with six added rows: Peaking in A after MF Assist, Load Looks and Debug Log in J, "
         "Lowest S/S Setting and Spot Metering in E (all five as data/specs/custom-menu-rows-4.json, whose place this "
         "spec takes) and Snap Focus in A after Peaking (setting %d, list %d; the list is in data/specs/snap-menu.json, "
         "which a build with this spec needs). No stock row is changed. An 85-row copy of the item table at 0x%08X (10 "
         "address loads re-pointed), the 86-entry child list in place at 0x%08X, Debug Log's value -> text list moved "
         "to the free run 0x%08X, 9 row constants (last index 84, count 85, row-state array 170 B), the group sizes of "
         "A (12), E (15) and J (8). Every expect is a byte string of the specs before custom-menu-rows-4 in "
         "data/builds/%s.json. See experiments/2026-11-28-snap-focus/design.md section 5."
         % (SETTING, LIST, ITEMS_TABLE, KIDS, DLOG_VT, BUILD), o.ops,
         _ram="the row-state array of the Custom Menu page grows by 12 bytes (158 -> 170) into 0x606A31B6-C1 (the "
              "next addressed object is 0x606A32F0)")


def item(kind, a, b, c, d, value):
    return struct.pack("<BBHHHIIiII", 0, kind, a, b, c, d, 2000, value, 192, 197)


def name(kind, a, b, c, d, value):
    return struct.pack("<iiHHIIi", value, kind, a, b, c, d, 0)


def menu(specs):
    o = Ops(*image(specs))
    assert struct.unpack("<HHIII", o.get(DESC, 16)) == (492, 9, 0, 1, ITEMS)
    assert o.b0.count(struct.pack("<I", ITEMS)) == 1 and o.b0.count(struct.pack("<I", DESC)) == 1
    assert o.get(VT_WORD, 4) == bytes(4)
    items = b"".join(item(*f, i) for i, f in enumerate(VALUES))
    o.add(ITEMS, items, "list items of %d, in place of its nine Myset3 records (no menu reaches panel 651): %s; 28 B "
          "each, value = index" % (LIST, ", ".join(SHOWN)))
    names = b"".join(name(*f, i) for i, f in enumerate(ROWVALS)) + name(0, 0, 0, 0, 0, -15)
    assert NAMES + len(names) <= 0x7EE40877
    o.add(NAMES, names, "value -> text list of the row Snap Focus: %s, end mark -15 (24 B each)" % ", ".join(SHOWN[:-1] + ["H"]))
    o.add(DESC, struct.pack("<HHIII", SETTING, len(VALUES), 0, 1, ITEMS), "list descriptor of %d: setting 492, 9 items "
          "-> setting %d, %d items" % (LIST, SETTING, len(VALUES)))
    o.add(VT_WORD, struct.pack("<I", NAMES), "value -> text list %d: null -> 0x%08X" % (LIST, NAMES))
    spec(MENU, "Snap Focus, the menu part: the picker of the row that data/specs/custom-menu-rows-6.json adds to Custom "
         "Menu A after Peaking. Setting %d (prm tag 0x%04X, u8, full-reset default 0 = Off; no stock code reads it, "
         "experiments/2026-11-18-look-editor/settings.md tier 1) holds the index: %s. List %d (the Myset3 list of "
         "panel 651, which no menu reaches) gets its descriptor re-keyed to %d and its item records rewritten in "
         "place: kind 2 for Off (text 1371), INF (text %d) and Hyperfocal (text %d; the row's value list shows H, text %d), kinds 4 and 11 (the stock '5min' and '3.5fps' records) "
         "with the unit text %d 'm'. Its value -> text list goes into the free run 0x%08X. The row's texts (%d, %d, "
         "%d, %d, %d, %d) are written by data/specs/snap-focus.json. No code." % (SETTING, TAG, ", ".join(
             "%d %s" % (i, s) for i, s in enumerate(SHOWN)), LIST, SETTING, T_INF, T_HYP, T_H, T_M, NAMES, T_LABEL, T_HELP, T_M, T_H, T_INF, T_HYP),
         o.ops)


def base_image(specs, work):
    blk = bytearray(parse(open(os.path.join(ROOT, L.STOCK), "rb").read()).blocks[0].payload)
    for s in specs:
        for op in load_spec(Path(ROOT, s)).ops:
            if isinstance(op, BytesOp) and op.block == 0:
                assert bytes(blk[op.offset:op.offset + len(op.expect)]) == op.expect, s
                blk[op.offset:op.offset + len(op.new)] = op.new
    open(os.path.join(work, "block0_0100.bin"), "wb").write(blk)
    return bytes(blk)


def code(specs, work, listing):
    blk = base_image(specs, work)
    get = lambda a, n: blk[a - L.BASE:a - L.BASE + n]  # noqa: E731
    stock = parse(open(os.path.join(ROOT, L.STOCK), "rb").read()).blocks[0].payload
    d = json.load(open(os.path.join(ROOT, "data/logdict/events.json")))
    ids = {e["name"]: e["id"] for e in d["events"] if e["spec"] == CODE}
    assert sorted(ids) == EVENTS, ids
    bid = L.build_id(d["events"])
    lo = 0x7E4C9514
    head = bytes.fromhex("cff0f2e6")
    at = [lo + i for i in range(0x40) if get(lo + i, 4) == head]
    assert len(at) == 3 and at[0] == lo and get(at[2] + 4, 6) == bytes.fromhex("fcab42d04fbe"), at

    strings = "".join(wide("S_%d" % t, s) for t, s in TEXTS.items()) + "".join(wide(k, s) for k, s in FMTS.items())
    stores = "".join("    mov S_%d,d0\n    mov d0,(%d,a0)\n" % (t, 4 * t) for t in TEXTS)
    x, y, w, h = LABEL_RECT
    asm = L.SYMS + ASM % dict(ids, tag=TAG, checkn=CHECKN, x=x, y=y, w=w, h=h, lang=LANG,
                              lang_neg=(-LANG) & 0xFFFFFFFF, lang_span=LANG_SPAN, txt_stores=stores.rstrip("\n"),
                              dist=", ".join(map(str, DIST)), nt=", ".join(map(str, NT)), strings=strings,
                              namep=", ".join("L_%d" % i for i in range(len(LABELS))),
                              names="".join(wide("L_%d" % i, t) for i, t in enumerate(LABELS)),
                              nl="".join(wide(k, t) for k, t in NL.items()),
                              numfmts="".join(wide(k, t) for k, t in NUMFMTS.items()))
    args = ["--defsym=log_chg=%#x" % at[0], "--defsym=log_put=%#x" % at[2]]
    targets = sorted(set(re.findall(r"call\s+0x([0-9a-f]{8})", asm)))
    args += ["--defsym=s_%s=0x%s" % (t, t) for t in targets]
    asm = re.sub(r"(call\s+)0x([0-9a-f]{8})", r"\1s_\2", asm)
    for addr, _, text, _ in CALLS:
        asm += '\n.section .s%x,"ax"\n    %s\n' % (addr, text)
        args.append("--section-start=.s%x=%#x" % (addr, addr))
    args += ["--section-start=.sb=%#x" % AREA_B[0], "--section-start=.sc=%#x" % AREA_C[0], "--section-start=.sd=%#x" % AREA_D[0], "--section-start=.sh=%#x" % SH[0],
             "--section-start=.dn=%#x" % DN[0], "--section-start=.dl=%#x" % DL[0],
             "--section-start=.rs=%#x" % RS[0]]
    args += ["--section-start=.sn=%#x" % AREA[0], "--section-start=.tb=%#x" % TABS[0],
             "--section-start=.dt=%#x" % DATA[0]]
    s, o, e, sb = (os.path.join(work, "snap." + k) for k in ("s", "o", "elf", "bin"))
    open(s, "w").write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", o, s)
    L.run(L.BIN + "/mn10300-elf-ld", *args, "-e", "%#x" % AREA[0], "-o", e, o)

    def sect(nm):
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        return open(sb, "rb").read()

    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        a, _, n = line.split()
        syms[n] = int(a, 16)
    ops = []

    def op(addr, new, note, expect=None):
        old = get(addr, len(new))
        assert expect is None or old == expect, "0x%X: the base has %s, expected %s" % (addr, old.hex(), expect.hex())
        assert old != new, note
        ops.append({"type": "bytes", "block": 0, "offset": "0x%X" % (addr - L.BASE), "expect": old.hex(),
                    "new": new.hex(), "_addr": "0x%08X" % addr, "_note": note})

    for nm, (lo_, hi_), what in ((".sn", AREA, "code: T_SNAP, PRM, DRIVE, TXT, T_INIT, T_UPD"),
                                 (".sb", AREA_B, "code: CB (the lens's reply), HRD (the drive in H when the aperture moves)"),
                                 (".sd", AREA_D, "code: DM (cm to metres and tenths)"),
                                 (".sc", AREA_C, "code: STATE (the check and the H drive)"),
                                 (".rs", RS, "the label's resource record and rectangles"),
                                 (".tb", TABS, "tables: the row's distances (mm) and the f-number x 10 per third stop"),
                                 (".sh", SH, "code: HCM (the hyperfocal distance)"),
                                 (".dn", DN, "the row's values as the label writes them, UTF-16"),
                                 (".dl", DL, "the label's no-lens text, UTF-16"),
                                 (".dt", DATA, "texts of the row (written into the language table) and the label's "
                                  "formats, UTF-16")):
        b = sect(nm)
        assert lo_ + len(b) <= hi_, "%s: %d B, %d free" % (nm, len(b), hi_ - lo_)
        assert get(lo_, len(b)) == stock[lo_ - L.BASE:lo_ - L.BASE + len(b)] or nm == ".tb", "%s is in use" % nm
        if b[-1] == get(lo_ + len(b) - 1, 1)[0]:
            b += b"\xcb" if nm in (".sn", ".sb", ".sc", ".sd", ".sh") else b"\x00"
        op(lo_, b, "%s (%d B at 0x%08X, %d B free after)" % (what, len(b), lo_, hi_ - lo_ - len(b)))
        print("%s: %d B, %d free" % (nm, len(b), hi_ - lo_ - len(b)))
    for addr, oldb, _, note in CALLS:
        op(addr, sect(".s%x" % addr), note, bytes.fromhex(oldb))
    for addr, oldb, new, note in DATA_OPS:
        val = struct.pack("<I", syms[new]) if new in syms else bytes.fromhex(new)
        op(addr, val, note, bytes.fromhex(oldb))
    old = bytes.fromhex(OLD_ID)
    assert bid != old
    for half in (0, 4):
        word = b"\xfc\xcc" + old[half:half + 4]
        i = blk.find(word)
        assert i >= 0 and blk.find(word, i + 1) < 0 and FLUSH[0] <= L.BASE + i < FLUSH[1], half
        op(L.BASE + i + 2, bid[half:half + 4], "flush task, block header: build id bytes %d-%d %s -> %s "
           "(data/logdict/events.json)" % (half, half + 3, old[half:half + 4].hex(), bid[half:half + 4].hex()))
    out = os.path.join(ROOT, "data", "specs", CODE + ".json")
    json.dump({
        "name": CODE,
        "description": "Snap Focus (experiments/2026-11-28-snap-focus/design.md, section 5). With the Custom Menu A "
        "row Snap Focus (setting %d, data/specs/custom-menu-rows-6.json and snap-menu.json) not Off and the camera in "
        "MF, the lens goes to the row's distance, or for H to the hyperfocal distance of the aperture set (setting "
        "3001, Av x 256) and the lens's focal length (0x604F67DC) with a circle of confusion of 0.015 mm, through "
        "LENS_FOCUS_MODE_DST_ABS and the async lens call 0x7E531C9F (the probes' request). The drive runs when the Fn "
        "function MF switches to MF (slot 6 of the Fn dispatcher's table 0x7EED5254 points at T_SNAP after the stock "
        "toggle), at the first refresh of the live-view panel (after power-on, playback or a menu, unless the lens "
        "is already at that value), and in H when the aperture moves a quarter stop. A label at the top left of "
        "live view shows the distance and the zone of sharpness (SNAP 2m sharp 1.4-3.5m, SNAP H 2.4m sharp 1.2m+) while "
        "Snap is on; with no lens it shows SNAP: no lens, and when the lens refuses or the focus distance it then reports is more than a quarter off (INF: under 10 m), SNAP: lens not supported; the camera stays in MF. At each refresh the row's texts "
        "(label %d, help %d, unit %d 'm', %d 'H', %d 'INF', %d 'Hyperfocal') go into the loaded language's pointer array. Events snap_drive, "
        "snap_reply, snap_check. State in 16 bytes of the log's state block (cleared at every start). Needs the specs "
        "of data/builds/snap-focus.json before it. It puts the build id %s of data/logdict/events.json into the block "
        "header." % (SETTING, T_LABEL, T_HELP, T_M, T_H, T_INF, T_HYP, bid.hex()),
        "base": L.STOCK,
        "base_sha256": hashlib.sha256(open(os.path.join(ROOT, L.STOCK), "rb").read()).hexdigest(),
        "_build_id": bid.hex(),
        "_ram": "16 bytes at 0x7E4FD0A8 (uncached 0xBE4FD0A8, PST+104..119), cleared at every start by log-menu-3's "
                "T_BOOT; a 104-byte request per drive from the lens message pool, freed by its callback; child slot 0 "
                "of the live-view panel object holds the label; four words of the loaded language's pointer array",
        "_symbols": {k: "0x%08X" % v for k, v in sorted(syms.items())
                     if k in ("T_SNAP", "DRIVE", "LG", "CB", "HCM", "STATE", "T_INIT", "T_UPD", "TXT", "RES")},
        "ops": ops}, open(out, "w"), indent=1)
    open(out, "a").write("\n")
    print("wrote", os.path.relpath(out, ROOT), len(ops), "ops; build id", bid.hex())
    if listing:
        txt = L.run(L.BIN + "/mn10300-elf-objdump", "-d", "-j", ".sn", e)
        open(listing, "w").write(re.sub(r"/[^\s:]*snap\.elf", "snap.elf", txt))


def main():
    work = sys.argv[1]
    listing = sys.argv[2] if len(sys.argv) > 2 else None
    os.makedirs(work, exist_ok=True)
    build = json.load(open(os.path.join(ROOT, "data", "builds", BUILD + ".json")))
    specs = build["specs"]
    rows6(specs)
    specs = [s.replace(OLD, ROWS6) for s in specs] + ["data/specs/%s.json" % MENU]
    menu(specs[:-1])
    code(specs, work, listing)
    desc = {"what": "Snap Focus test build (experiments/2026-11-28-snap-focus/design.md, section 5): light-box-dial "
                    "with a Custom Menu A row Snap Focus (Off by default; 1m, 1.5m, 2m, 2.5m, 3.5m, 5m, INF, Hyperfocal): with it "
                    "not Off and Fn set to MF, Fn switches to MF and the lens goes to that distance, and the top left "
                    "of live view shows the distance and the zone of sharpness. Everything else as light-box-dial",
            "stock": build["stock"], "specs": specs + ["data/specs/%s.json" % CODE], "first_code": True,
            "label": LABEL_DATE}
    if "boot_differs" in build:
        desc["boot_differs"] = build["boot_differs"]
    path = os.path.join(ROOT, "data", "builds", CODE + ".json")
    json.dump(desc, open(path, "w"), indent=1)
    open(path, "a").write("\n")
    print("wrote", os.path.relpath(path, ROOT))


if __name__ == "__main__":
    main()
