"""Write Preset MF (experiments/2026-11-28-snap-focus/design.md, section 5): three specs and the build description.

    uv run python gen/snap-focus/mkspec.py WORKDIR [LISTING.txt]
    WORKDIR  scratch folder for the assembler files (outside the repository)

data/specs/custom-menu-rows-6.json takes the place of custom-menu-rows-4 in data/builds/raw-edit-film-name-2.json. It
is custom-menu-rows-4 with one row more: "Preset MF distance" in group A right after AF Mode (setting 451, list
654).
  item table: 85 rows + the end group at 0x7EBF1FC0 (16 B earlier, so it still ends at 0x7EBF2512);
  child list: 86 entries in place at 0x7EE3CBF4 (8 B longer); Debug Log's value -> text list moves to the free run
    0x7EE3CF04 (in place it would reach page 594's child list at 0x7EE3CEE4, spot-menu);
  row constants: last index 84, count 85, row-state array 170 B; rows in group A 11 -> 12.

data/specs/snap-menu.json: the row's picker and the Fn Function entry. Setting 451 (prm tag 0xD7D1, u8, full-reset
default 0; no stock code reads it, experiments/2026-11-18-look-editor/settings.md tier 1). List 654 (panel 651's
Myset3 list; no menu reaches panel 651) gets its descriptor re-keyed to 451 and its nine item records rewritten in
place with eight: 1m, 1.5m, 2m, 2.5m, 3.5m, 5m, INF, Hyperfocal (stock numeric kinds 4 and 11 with the unit text 1768,
kind 2 for INF and Hyperfocal). Value 0, the stored value of the dormant setting, is
2m. Its value -> text list goes into the free run 0x7EE40760. The Fn Function list (menu list 3, setting 47) gets a
22nd record, Preset MF (code 621), right after Live Guide: the lists of the buttons after it (O Function, setting 48) move 16 B,
the > Function list (setting 53) moves to a free run, and the mode controller's code list of setting 47 moves to a
free run of segment 1 with the code added.

data/specs/snap-focus.json goes last: the code, and the Fn dispatcher's slot for code 621. The texts of the row and
of the Fn Function entry (texts no E-PM2 screen shows) are written into the loaded language's pointer array at each
refresh of the live-view panel, as the film loader writes its own, so they read the same in every menu language.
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
from mkspec import BASE, Ops, image, spec  # noqa: E402  (gen/lss-menu)
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
import mkspec_log as L  # noqa: E402
from epm2mod.container import parse  # noqa: E402
from epm2mod.spec import BytesOp, load_spec  # noqa: E402

BUILD = "raw-edit-film-name-2"
OLD, ROWS6, MENU, CODE = "custom-menu-rows-4", "custom-menu-rows-6", "snap-menu", "snap-focus"
LABEL_DATE = "2026.12.08"
# the pin: 1807774c, the build of the camera tests, with only the Fn Function help text and the place of the text
# Hyperfocal changed (docs/camera-log/2026-12-02-snap-focus.md)
PINNED_SHA256 = "0a4ba87533e60d40125da6657f194ba74c83da7318e8f50f4f138c5caba38a2a"
CAMERA_TESTED = "2026-12-02"

# custom-menu-rows-6
OLD_ITEMS, ITEMS_TABLE, KIDS = 0x7EBF1FD0, 0x7EBF1FC0, 0x7EE3CBF4
OLD_ROWS, ROWS = 84, 85
SETTING, LIST, T_LABEL, T_HELP, T_M = 451, 654, 1510, 1474, 1768
T_INF, T_HYP = 1353, 1476                         # 'Mode Dial Function' (panel 651, unreachable), 'LV Close Up Mode'
T_PMF, T_PMF_HELP = 1354, 1769                   # panel 651's help; the help of Release Lag-Time (no E-PM2 row)
TAG = 0xD7D1                                     # prm tag of setting 451
AT = 1                                           # right after AF Mode (index 0 of group A)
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
# The list in the order shown; the value of each item is what setting 451 stores (0, the dormant setting's value, is
# 2m, the default).
SHOWN = ["1m", "1.5m", "2m", "2.5m", "3.5m", "5m", "INF", "Hyperfocal"]
VAL = [6, 7, 0, 1, 2, 3, 4, 5]
KINDS = [(4, 1, T_M, 0, 0), (11, 1, 5, T_M, 0), (4, 2, T_M, 0, 0), (11, 2, 5, T_M, 0), (11, 3, 5, T_M, 0),
         (4, 5, T_M, 0, 0), (2, T_INF, 0, 0, 0), (2, T_HYP, 0, 0, 0)]
CM = [100, 150, 200, 250, 350, 500, 10000, 0]    # cm; INF = 100 m; Hyperfocal = 0 (computed)
BYVAL = sorted(range(8), key=lambda i: VAL[i])   # item index of each value
DIST = [CM[i] for i in BYVAL]
VH = VAL[SHOWN.index("Hyperfocal")]
LABELS = [SHOWN[i] if i != SHOWN.index("Hyperfocal") else "H" for i in BYVAL]   # the row's value in the label

# The Fn Function entry Preset MF (design.md section 5.8)
# 621: a code the mode controller's 25 rules of setting 47 already list and treat exactly as MF (88), so Preset MF
# is selectable wherever MF is; no stock Fn Function list, dispatcher slot or value record has it (design.md 5.11).
# (621 - 21) & 31 = 24: an empty slot of the Fn dispatcher's table. 2319 was in no rule, and a rule that does not
# list a value makes it unselectable: the camera hid it.
CODE_PMF = 621
FN_DESC, FN_ITEMS, FN_N = 0x7F005E20, 0x7F00538C, 21          # menu list 3: setting 47, Fn Function
REC_DESC, REC_ITEMS, REC_N = 0x7F005E2C, 0x7F0054DC, 23       # menu list 4: setting 48, O Function
RT_DESC, RT_ITEMS, RT_N = 0x7F005E38, 0x7F00564C, 6           # menu list 5: setting 53, > Function
RT_NEW = (0x7EBF2F6C, 0x7EBF3000)                # segment 2, reclaim-space row 1: free after the specs of this build
MC_REC, MC_LIST, MC_N = 0x7E84AA68, 0x7E84951E, 21           # mode controller: setting 47's record and code list
MC_NEW = (0x7E880FB0, 0x7E880FE4)                # segment 1, free (0xFF run after the static-constructor table), after
                                                 # the text of .dy (here the load-order check decodes it as no transfer)
AREA_G = (0x7EE3CEA4, 0x7EE3CEE4)                # segment 3, reclaim-space row 6: after the Custom Menu child list, before
                                                 # page 594's child list: T_PMF
AREA_I = (0x7EE3CFBC, 0x7EE3CFE2)                # segment 3, reclaim-space row 6: after the tables .tb: PMF2
AREA_E = (0x7EBF2FCC, 0x7EBF3000)                # segment 2, after the moved > Function list: REL1
AREA_F = (0x7ECB0B81, 0x7ECB0BA0)                # segment 2, after peaking-mf's code (free in this build): REL2
REL_WORDS = {"REL1": (0x7EEE3460, 0x7ECD8FD2), "REL2": (0x7EEE35D0, 0x7ECD9029)}   # 6 release events each
SHOWREC = 0x7EFF0620                             # value display table 0x7EFF0460 {setting, value, 1 icon / 2 text, id}:
                                                 # (47, 84, icon 47), unreachable: 84 is not in the Fn Function list
AFTER_GUI = 15132                                # Live Guide, the Fn Function a camera starts with: Preset MF is one
                                                 # press away in the picker, which shows one entry at a time (5.11)
AFTER = 2267                                     # Magnify: in the mode controller's list the code after it decodes as no
                                                 # transfer for emulator/hookcheck.py (after MF, 477 would decode as a call)

# snap-focus
AREA = (0x7EBB2D18, 0x7EBB2F00)                  # segment 2, code (the probes' run, up to raw-edit-film-name's code)
AREA_O = (0x7EBB2F45, 0x7EBB2FEC)                # segment 2, the rest of that run after raw-edit-film-name's code
AREA_T = (0x7E69ECB8, 0x7E69ED1C)                # segment 1, the exp debug printers (code-space ledger): TXT, a leaf
                                                 # that only late code calls (segments 2 and 3 have no run left for it)
AREA_B = (0x7EBF1F50, 0x7EBF1FC0)                # segment 2, reclaim-space row 1: after peaking-direct-4, before the item table
AREA_C = (0x7EBF2E98, 0x7EBF2F20)                # segment 2, reclaim-space row 1
AREA_D = (0x7ECB0FD8, 0x7ECB1000)                # segment 2, after card-looks-9
RS = (0x7EE46C3C, 0x7EE46CB0)                    # segment 3, free run (reclaim-space row 8): the label's record
DATA = (0x7EE46F10, 0x7EE4709D)                  # segment 3, free run (reclaim-space row 7): texts and formats
TABS = (DLOG_VT + 72, 0x7EE3CFBC)                # after Debug Log's moved list: the distance and f-number tables
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
OLD_ID = "afe27672d672fc95"
EVENTS = ["snap_check", "snap_drive", "snap_reply"]
FN_TABLE, FN_DEFAULT = 0x7EED5254, 0x7ECD7BE8   # the Fn dispatcher's table {code - 21, handler} and its empty slots' handler
FN_SLOT = FN_TABLE + 8 * ((CODE_PMF - 21) & 31)
LABEL_RECT = (8, 8, 520, 32)
LANG, LANG_SPAN = 0xBFF3D000, 0x43000
CHECKN = 3                                       # refreshes after the reply before the check
TEXTS = {T_LABEL: "Preset MF distance", T_HELP: "Distance for the Fn\r\nfunction Preset MF.", T_M: "m",
         T_INF: "INF", T_HYP: "Hyperfocal", T_PMF: "Preset MF",
         T_PMF_HELP: "@A01E@ snaps focus to the\r\nPreset MF distance in\r\nCustom Menu A."}
FMTS = {"F_STD": "PreMF %s %s-%sm", "F_FAR": "PreMF %s %sm+", "F_H": "PreMF H %sm %sm+",
        "F_NOZ": "PreMF %s", "F_NS": "PreMF: lens not supported"}
DX, DY = (".dx", (0x7EBF2556, 0x7EBF2600)), (".dy", (0x7E880F5C, 0x7E880FB0))   # segment 2, reclaim-space row 1:
                                                 # free after this build's specs; segment 1, before the moved list
DU = (".du", (0x7E69ED1C, 0x7E69ED8B))            # segment 1, after TXT in the same free run: the text Hyperfocal
MORE = {T_PMF_HELP: DX, T_HYP: DU, T_HELP: DY}   # texts outside .dt
NUMFMTS = {"F_N1": "%d.%d", "F_N0": "%d"}
NL = {"F_NL": "PreMF: no lens"}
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
    (FN_SLOT, "00000000", struct.pack("<I", CODE_PMF - 21).hex(), "Fn dispatcher 0x7ECD7A61, hash table 0x%08X "
     "slot %d (empty): key 0 -> %d = code %d (Preset MF) - 21" % (FN_TABLE, (CODE_PMF - 21) & 31, CODE_PMF - 21, CODE_PMF)),
    (FN_SLOT + 4, struct.pack("<I", FN_DEFAULT).hex(), "T_PMF", "Fn dispatcher table, slot %d: the empty slots' "
     "handler 0x%08X -> T_PMF (the stock MF toggle, then the drive)" % ((CODE_PMF - 21) & 31, FN_DEFAULT)),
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
            assert struct.unpack_from("<HHI", t, (AT - 1) * 16) == (0, 51, 2000), "row 0 is not AF Mode"
            assert struct.unpack_from("<HHI", t, AT * 16) == (0, 539, 98), "row 1 is not Full-time AF"
            cut = AT * 16
            o.add(ITEMS_TABLE, t[:cut] + ROW + t[cut:], "Custom Menu item table, 85 rows + the end group 98: the 84 "
                  "rows of custom-menu-rows-4 and {group 0, text %d 'Preset MF distance', setting %d, order 10, help %d, value "
                  "list %d, 0} at index %d, right after AF Mode" % (T_LABEL, SETTING, T_HELP, LIST, AT))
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
                  "(Peaking, Preset MF distance)")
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
         "spec takes) and Preset MF distance in A right after AF Mode (setting %d, list %d; the list is in data/specs/snap-menu.json, "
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


def fnrec(help_, label, icon, code):
    return struct.pack("<8H", help_, 513, label, 0, 0, icon, code, 0)


def menu(specs):
    o = Ops(*image(specs))
    assert struct.unpack("<HHIII", o.get(DESC, 16)) == (492, 9, 0, 1, ITEMS)
    assert o.b0.count(struct.pack("<I", ITEMS)) == 1 and o.b0.count(struct.pack("<I", DESC)) == 1
    assert o.get(VT_WORD, 4) == bytes(4)
    items = b"".join(item(*KINDS[i], VAL[i]) for i in range(len(SHOWN)))
    o.add(ITEMS, items, "list items of %d, in place of its nine Myset3 records (no menu reaches panel 651): %s; 28 B "
          "each, values %s" % (LIST, ", ".join(SHOWN), ", ".join(map(str, VAL))))
    names = b"".join(name(*KINDS[i], VAL[i]) for i in BYVAL) + name(0, 0, 0, 0, 0, -15)
    assert NAMES + len(names) <= DL[0]
    o.add(NAMES, names, "value -> text list of the row Preset MF distance, by value: %s, end mark -15 (24 B each)"
          % ", ".join(SHOWN[i] for i in BYVAL))
    o.add(DESC, struct.pack("<HHIII", SETTING, len(SHOWN), 0, 1, ITEMS), "list descriptor of %d: setting 492, 9 items "
          "-> setting %d, %d items" % (LIST, SETTING, len(SHOWN)))
    o.add(VT_WORD, struct.pack("<I", NAMES), "value -> text list %d: null -> 0x%08X" % (LIST, NAMES))

    # The Fn Function entry: menu list 3 grows by one record in place; list 4 moves 16 B; list 5 moves to a free run.
    for d, it, n, st in ((FN_DESC, FN_ITEMS, FN_N, 47), (REC_DESC, REC_ITEMS, REC_N, 48), (RT_DESC, RT_ITEMS, RT_N, 53)):
        sd, _, cnt, ptr = struct.unpack("<HHII", o.get(d, 12))
        assert (sd, cnt, ptr) == (st, n, it), hex(d)
        assert o.b0.count(struct.pack("<I", it)) == 1
    assert FN_ITEMS + 16 * FN_N == REC_ITEMS and REC_ITEMS + 16 * REC_N == RT_ITEMS
    fn = [o.get(FN_ITEMS + 16 * k, 16) for k in range(FN_N)]
    at = [struct.unpack("<8H", r)[6] for r in fn].index(AFTER_GUI) + 1
    new = fn[:at] + [fnrec(T_PMF_HELP, T_PMF, 0, CODE_PMF)] + fn[at:]
    rec = o.get(REC_ITEMS, 16 * REC_N)
    rt = o.get(RT_ITEMS, 16 * RT_N)
    stock = image([])[0]
    unused = lambda a, n: o.get(a, n) == stock[a - BASE:a - BASE + n]  # noqa: E731  (no spec before writes there)
    assert RT_NEW[0] + len(rt) <= RT_NEW[1] and unused(RT_NEW[0], len(rt))
    o.add(RT_NEW[0], rt, "the 6 records of menu list 5 (setting 53, > Function), moved from 0x%08X to the free run "
          "0x%08X" % (RT_ITEMS, RT_NEW[0]))
    o.add(FN_ITEMS + 16 * at, b"".join(new[at:]) + rec, "menu list 3 (setting 47, Fn Function) from index %d: "
          "{help %d, 513, label %d 'Preset MF', 0, 0, icon 0, code %d, 0} right after Live Guide and the %d records after it; then "
          "the 23 records of menu list 4 (setting 48, O Function), 16 B later (into the first record of list 5, "
          "which moved)" % (at, T_PMF_HELP, T_PMF, CODE_PMF, FN_N - at))
    o.add(FN_DESC + 4, struct.pack("<I", FN_N + 1), "menu list 3 (Fn Function): %d records -> %d" % (FN_N, FN_N + 1))
    o.add(REC_DESC + 8, struct.pack("<I", REC_ITEMS + 16), "menu list 4 (O Function): items 0x%08X -> 0x%08X"
          % (REC_ITEMS, REC_ITEMS + 16))
    o.add(RT_DESC + 8, struct.pack("<I", RT_NEW[0]), "menu list 5 (> Function): items 0x%08X -> 0x%08X"
          % (RT_ITEMS, RT_NEW[0]))

    # The value the Button Function page shows for Fn Function = Preset MF: an unreachable record of setting 47.
    assert struct.unpack("<5I", o.get(SHOWREC, 20)) == (47, 84, 1, 47, 0)
    assert 84 not in [struct.unpack("<8H", r)[6] for r in fn]
    o.add(SHOWREC, struct.pack("<4I", 47, CODE_PMF, 2, T_PMF), "value display table 0x7EFF0460 (the value of a "
          "setting as a page shows it): the record {setting 47, value 84, icon 47}, which no Fn Function value reaches "
          "(84 is not in its list), -> {47, %d, text, %d 'Preset MF'}" % (CODE_PMF, T_PMF))

    # The mode controller's code list of setting 47 (prm 0x8612): moved to segment 1's free run, with the code added.
    flag, ptr, _, size = struct.unpack("<IIII", o.get(MC_REC, 16))
    assert (flag, ptr, size) == (0x80002F, MC_LIST, 0x20000 | 2 * MC_N)
    codes = list(struct.unpack("<%dH" % MC_N, o.get(MC_LIST, 2 * MC_N)))
    assert codes == [struct.unpack("<8H", r)[6] for r in fn]
    codes.insert(codes.index(AFTER) + 1, CODE_PMF)
    lst = struct.pack("<%dH" % len(codes), *codes)
    assert MC_NEW[0] + len(lst) <= MC_NEW[1] and unused(MC_NEW[0], len(lst))
    o.add(MC_NEW[0], lst, "the mode controller's code list of setting 47 (Fn Function), %d codes: the %d of 0x%08X "
          "and %d (Preset MF) after %d (Magnify)" % (len(codes), MC_N, MC_LIST, CODE_PMF, AFTER))
    o.add(MC_REC + 4, struct.pack("<I", MC_NEW[0]), "mode controller record of setting 47: list 0x%08X -> 0x%08X"
          % (MC_LIST, MC_NEW[0]))
    o.add(MC_REC + 12, struct.pack("<I", 0x20000 | len(lst)), "mode controller record of setting 47: %d bytes -> %d"
          % (2 * MC_N, len(lst)))
    spec(MENU, "Preset MF, the menu part. (1) The picker of the row Preset MF distance that "
         "data/specs/custom-menu-rows-6.json adds to Custom Menu A right after AF Mode. Setting %d (prm tag 0x%04X, u8, "
         "full-reset default 0; no stock code reads it, experiments/2026-11-18-look-editor/settings.md tier 1) holds "
         "the value: %s; 0, the value of the dormant setting on every camera, is 2m. List %d (the Myset3 list of panel "
         "651, which no menu reaches) gets its descriptor re-keyed to %d and its item records rewritten in place: kind "
         "2 for INF (text %d) and Hyperfocal (text %d, also in the row), kinds 4 and 11 (the "
         "stock '5min' and '3.5fps' records) with the unit text %d 'm'. Its value -> text list goes into the free run "
         "0x%08X. (2) The Fn Function entry Preset MF, code %d, right after Live Guide: a record in menu list 3 (setting 47; the "
         "list grows in place, menu list 4 moves 16 B and menu list 5 moves to 0x%08X) and the code in the mode "
         "controller's list of setting 47 (moved to 0x%08X in segment 1). The texts (%s) are written by "
         "data/specs/snap-focus.json, which also adds the code to the Fn dispatcher. No code." % (
             SETTING, TAG, ", ".join("%d %s" % (VAL[i], SHOWN[i]) for i in BYVAL), LIST, SETTING, T_INF, T_HYP,
             T_M, NAMES, CODE_PMF, RT_NEW[0], MC_NEW[0], ", ".join(map(str, TEXTS))),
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

    strings = "".join(wide("S_%d" % t, s) for t, s in TEXTS.items() if t not in MORE) + "".join(
        wide(k, s) for k, s in FMTS.items())
    for t, (sec, _) in MORE.items():
        strings += '\n.section %s,"a"\n    .balign 2\n%s' % (sec, wide("S_%d" % t, TEXTS[t]))
    strings += '\n.section .dt,"a"\n'                 # NS follows in .dt
    stores = "".join("    mov S_%d,d0\n    mov d0,(%d,a0)\n" % (t, 4 * t) for t in TEXTS)
    x, y, w, h = LABEL_RECT
    asm = L.SYMS + ASM % dict(ids, tag=TAG, checkn=CHECKN, vmax=len(SHOWN) - 1, vh=VH, code_pmf=CODE_PMF, x=x, y=y, w=w, h=h, lang=LANG,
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
    args += ["--section-start=.se=%#x" % AREA_E[0], "--section-start=.sf=%#x" % AREA_F[0],
             "--section-start=.sg=%#x" % AREA_G[0], "--section-start=.si=%#x" % AREA_I[0]]
    args += ["--section-start=.sb=%#x" % AREA_B[0], "--section-start=.sc=%#x" % AREA_C[0], "--section-start=.sd=%#x" % AREA_D[0], "--section-start=.sh=%#x" % SH[0],
             "--section-start=.dn=%#x" % DN[0], "--section-start=.dl=%#x" % DL[0],
             "--section-start=.rs=%#x" % RS[0]]
    args += ["--section-start=.sn=%#x" % AREA[0], "--section-start=.so=%#x" % AREA_O[0],
             "--section-start=.st=%#x" % AREA_T[0], "--section-start=.tb=%#x" % TABS[0],
             "--section-start=.dt=%#x" % DATA[0]]
    args += ["--section-start=%s=%#x" % (sec, area[0]) for sec, area in (DX, DY, DU)]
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

    for nm, (lo_, hi_), what in ((".sn", AREA, "code: PRM, T_INIT, T_UPD, K88, DRV2 (the end of DRIVE)"),
                                 (".so", AREA_O, "code: DRIVE (to its lens request)"),
                                 (".st", AREA_T, "code: TXT (the row's texts into the language table)"),
                                 (".se", AREA_E, "code: REL1 (an MF state's key-release handler, with Preset MF "
                                  "read as MF)"),
                                 (".sg", AREA_G, "code: T_PMF (the Fn function Preset MF)"),
                                 (".si", AREA_I, "code: PMF2 (T_PMF's drive and its error check)"),
                                 (".sf", AREA_F, "code: REL2 (the other MF state's key-release handler, with Preset "
                                  "MF read as MF)"),
                                 (".sb", AREA_B, "code: CB (the lens's reply), HRD (the drive in H when the aperture moves)"),
                                 (".sd", AREA_D, "code: DM (cm to metres and tenths)"),
                                 (".sc", AREA_C, "code: STATE (the check and the H drive)"),
                                 (".rs", RS, "the label's resource record and rectangles"),
                                 (".tb", TABS, "tables: the row's distances (mm) and the f-number x 10 per third stop"),
                                 (".sh", SH, "code: HCM (the hyperfocal distance)"),
                                 (".dn", DN, "the row's values as the label writes them, UTF-16"),
                                 (".dl", DL, "the label's no-lens text, UTF-16"),
                                 *((sec, area, "the texts %s, UTF-16 (written into the language table)" % ", ".join(
                                     str(t) for t in MORE if MORE[t] == (sec, area))) for sec, area in (DX, DY, DU)),
                                 (".dt", DATA, "PMF3-PMF5, TOG, MFX, NS and the texts of the row (written into the language table) and the label's "
                                  "formats, UTF-16")):
        b = sect(nm)
        assert lo_ + len(b) <= hi_, "%s: %d B, %d free" % (nm, len(b), hi_ - lo_)
        assert get(lo_, len(b)) == stock[lo_ - L.BASE:lo_ - L.BASE + len(b)] or nm == ".tb", "%s is in use" % nm
        if b[-1] == get(lo_ + len(b) - 1, 1)[0]:
            b += b"\xcb" if nm in (".sn", ".so", ".st", ".sb", ".sc", ".sd", ".sh", ".se", ".sf", ".sg", ".si") else b"\x00"
        op(lo_, b, "%s (%d B at 0x%08X, %d B free after)" % (what, len(b), lo_, hi_ - lo_ - len(b)))
        print("%s: %d B, %d free" % (nm, len(b), hi_ - lo_ - len(b)))
    for addr, oldb, _, note in CALLS:
        op(addr, sect(".s%x" % addr), note, bytes.fromhex(oldb))
    for nm, (first, old) in REL_WORDS.items():
        for k in range(6):
            op(first + 16 * k, struct.pack("<I", syms[nm]), "the GUI's MF state, event table: key-release handler "
               "0x%08X -> %s (also ends the state for Preset MF)" % (old, nm), struct.pack("<I", old))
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
        "description": "Preset MF (experiments/2026-11-28-snap-focus/design.md, section 5). The Fn Function entry "
        "Preset MF (code %d; data/specs/snap-menu.json) runs T_PMF from the Fn dispatcher's table 0x%08X: the stock MF "
        "toggle, then in MF the lens goes to the Custom Menu A row Preset MF distance (setting %d), or for Hyperfocal "
        "to the hyperfocal distance of the aperture set (setting 3001, Av x 256) and the lens's focal length "
        "(0x604F67DC) with a circle of confusion of 0.015 mm, through LENS_FOCUS_MODE_DST_ABS and the async lens call "
        "0x7E531C9F (the probes' request). A second press returns to the AF mode before. While Preset MF is on, the "
        "lens goes there again at the first refresh of the live-view panel (after playback or a menu, unless it is "
        "already there) and in Hyperfocal when the aperture moves a quarter stop. A label at the top left of live "
        "view shows the distance and the zone of sharpness (PreMF 2m 1.7-2.5m, PreMF H 2.4m 1.2m+); with "
        "no lens it shows PreMF: no lens, and when the lens refuses or the focus distance it then reports is more "
        "than a quarter off (INF: under 10 m), PreMF: lens not supported, and a press that switched to MF switches back to AF. In MF without the label (after a restart) a press applies the preset without the toggle. At each refresh the "
        "texts %s go into the loaded language's pointer array. Events snap_drive, snap_reply, snap_check. State in "
        "16 bytes of the log's state block (cleared at every start). Needs the specs of data/builds/snap-focus.json "
        "before it. It puts the build id %s of data/logdict/events.json into the block header." % (
            CODE_PMF, FN_TABLE, SETTING, ", ".join("%d %r" % kv for kv in TEXTS.items()), bid.hex()),
        "base": L.STOCK,
        "base_sha256": hashlib.sha256(open(os.path.join(ROOT, L.STOCK), "rb").read()).hexdigest(),
        "_build_id": bid.hex(),
        "_ram": "16 bytes at 0x7E4FD0A8 (uncached 0xBE4FD0A8, PST+104..119), cleared at every start by log-menu-3's "
                "T_BOOT; a 104-byte request per drive from the lens message pool, freed by its callback; child slot 0 "
                "of the live-view panel object holds the label; four words of the loaded language's pointer array",
        "_symbols": {k: "0x%08X" % v for k, v in sorted(syms.items())
                     if k in ("T_PMF", "K88", "REL1", "REL2", "DRIVE", "LG", "CB", "HCM", "STATE", "T_INIT", "T_UPD", "TXT", "RES")},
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
    what = build["what"].replace(
        "; the names of the added menu rows",
        "; Preset MF (experimental, snap focus): Fn Function has a Preset MF entry right after Live Guide, and Custom "
        "Menu A a Preset MF distance row right after AF Mode (1m, 1.5m, 2m (default), 2.5m, 3.5m, 5m, INF, "
        "Hyperfocal); Fn switches to MF and the lens goes to that distance, the top left of live view shows the "
        "distance and the zone of sharpness, and Fn again returns to the AF mode before; the names of the added "
        "menu rows").replace("EPM2Mod %s)" % build["label"], "EPM2Mod %s)" % LABEL_DATE)
    assert "Preset MF" in what and LABEL_DATE in what, "the base build's description has changed"
    desc = {"what": what, "stock": build["stock"], "specs": specs + ["data/specs/%s.json" % CODE],
            "sha256": PINNED_SHA256, "camera_tested": CAMERA_TESTED, "first_code": True, "label": LABEL_DATE}
    for key in ("boot_differs", "no_stabilizer"):
        if key in build:
            desc[key] = build[key]
    path = os.path.join(ROOT, "data", "builds", CODE + ".json")
    json.dump(desc, open(path, "w"), indent=1)
    open(path, "a").write("\n")
    print("wrote", os.path.relpath(path, ROOT))


if __name__ == "__main__":
    main()
