"""Write the specs myset-cycle and myset-cycle-log, the log dictionary and data/builds/myset-cycle-3.json: the Fn Function
entry Myset Cycle (GitHub issue 99, experiments/2026-12-14-myset-cycle/NOTES.md).

    uv run python gen/myset/mkspec_cycle.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

Each press of Fn set to Myset Cycle goes to the next saved Myset; after the last one it goes back to the shooting mode
from before (LATCH's SET and myset-button-2's PREV do the switch). A button set to Myset1-4 does nothing either while a movie starts,
records or ends (GATE). The entry is the Fn Function list's record after
Myset4. The list moves to a string pool of segment 1, because in place it would grow into menu list 4, whose bytes
snap-menu keeps. The mode controller's code list of setting 47 gets the code. The rule map of the 12 ART entries gets
it in place of its pair for 2337, a code no Fn list holds (a code missing from a map is hidden there, as 2337 is after
the change). An unreachable value record of setting 47 shows its name, and slot 26 of the Fn dispatcher calls CYC.
myset-button-2's check FIX counts a button set to Myset Cycle as holding every Myset. The label and help are rows of
the film loader's text table (moved here with two rows more), which writes them into the loaded language's table.

The bytes of the log's build id are in the spec myset-cycle-log, so myset-cycle applies before or after another spec
with events of its own. The build myset-cycle-3 is webcam-19 with the two specs last.
"""

import importlib.util
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen"))
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
import common as C  # noqa: E402
import mkspec_log as L  # noqa: E402


def _load(name, path):
    s = importlib.util.spec_from_file_location(name, os.path.join(ROOT, path))
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


CR = _load("console_restore_mkspec", "gen/console-restore/mkspec.py")   # moved(): where console-restore put M_PRESS and MLOG

BASE = C.BASE
NAME, LOG, BASE_BUILD, BUILD, LABEL = "myset-cycle", "myset-cycle-log", "webcam-19", "myset-cycle-3", "2027.03.20"
NOTES = "experiments/2026-12-14-myset-cycle/NOTES.md"
CODE = 2255              # in no stock list, table or code; (2255 - 21) & 31 = 26, an empty slot of the Fn dispatcher
T_LBL, T_HLP = 1487, 1489    # E-M5 power battery holder texts ('PBH Battery' and its help), in no E-PM2 row
LBL, HLP = "Myset Cycle", "Press for the next saved Myset.\r\nAfter the last one, a press\r\nreturns to your earlier mode."
POOL = (0x7E799888, 0x7E799A10)   # a string pool of segment 1 that nothing reads: after usb-onoff's code, up to console-restore's exp piece
FN_DESC, FN_ITEMS = 0x7F005E20, 0x7F00538C        # menu list 3: setting 47, Fn Function (22 records since snap-menu)
LIST = (0x7E7D9A0C, 0x7E7D9C55)                   # another one: list 3, then the help text
MYSET1 = 2263                                     # the codes of Myset1-4
AFTER = 2266                                      # Myset4: the entry comes right after it
MC_REC, MC_END = 0x7E84AA68, 0x7E880FE4           # setting 47's mode-controller record; the end of its list's free run
ART_MAP, ART_PAIR = 0x7E81BF54, (2337, 2000)      # rules 13-24 of setting 47 (Picture Mode = an ART entry)
SHOWREC = 0x7EFF05A0                              # value display {47, 241, icon 45}: 241 is in no list of setting 47
FN_TABLE, FN_DEFAULT = 0x7EED5254, 0x7ECD7BE8
FIXA = (0x7EBF2F3C, 0x7EBF2F6C)
GETTER = 0x7ECD3975
LOADER = ((0x7EE5398B, "fcdcd03c817e"), (0x7EE53991, "8f0b"))   # NAMES: `mov TXTTAB,a0`, `mov 11,d3`
OLD_TAB, OLD_N = 0x7E813CD0, 11
EVENT = {"id": 2838, "name": "myset_cycle", "level": "info",
         "doc": "A press of a button whose function is Myset Cycle reached its handler, written before the mode "
         "changes (myset_mode and its myset_rows records follow a change). cycle.outcome: into (a Myset from P, A, "
         "S, M), next (the next saved Myset), back (the mode from before), or why nothing changed; cycle.target = "
         "the state set (API: 9-12 = P, A, S, M, 16-19 = Myset1-4; 0 when refused); cycle.key = the low byte of the "
         "key event. refused_movie with a target is a press of a button whose function is that Myset, not Myset Cycle. mode.dial = the mode dial state now; mode.last = the state at the Myset record before this one",
         "names": {"mode.dial": "mode_dial", "mode.last": "mode_dial", "cycle.target": "api_mode",
                   "cycle.key": "myset_key"},
         "args": [{"name": "mode", "format": "hex", "fields": [
             {"name": "dial", "shift": 0, "bits": 8, "format": "dec"},
             {"name": "last", "shift": 8, "bits": 8, "format": "dec"}]},
             {"name": "cycle", "format": "hex", "fields": [
                 {"name": "outcome", "shift": 0, "bits": 8, "enum": {
                     "1": "into", "2": "next", "3": "back", "4": "refused_none_saved", "5": "refused_wrong_mode",
                     "6": "refused_checks", "7": "refused_movie"}},
                 {"name": "target", "shift": 8, "bits": 8, "format": "dec"},
                 {"name": "key", "shift": 24, "bits": 8, "format": "hex"}]}]}


def sym(spec, name):
    return int(json.load(open(os.path.join(ROOT, "data", "specs", spec + ".json")))["_symbols"][name], 16)


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, _ = C.image(desc["specs"])
    stock = C.image([])[0]
    o = C.Ops(blk, b"")
    u32 = lambda a: struct.unpack("<I", o.get(a, 4))[0]  # noqa: E731

    # the shipped code this one jumps to, where the build has it
    SET, PREV = sym("myset-button-2", "SET"), sym("myset-button-2", "PREV")
    M_PRESS = CR.moved(sym("myset-log-2", "M_PRESS"))
    MLOG = CR.moved(sym("myset-log-2", "MLOG"))
    log2 = json.load(open(os.path.join(ROOT, "data", "specs", "myset-log-2.json")))
    mlog_op = [x for x in log2["ops"] if int(x["_addr"], 16) <= sym("myset-log-2", "MLOG") < int(x["_addr"], 16) + len(x["new"]) // 2][0]
    k = sym("myset-log-2", "MLOG") - int(mlog_op["_addr"], 16)
    assert o.get(MLOG, 8) == bytes.fromhex(mlog_op["new"])[k:k + 8], "MLOG is not where console-restore moved it"
    for name, a in (("SET", SET), ("PREV", PREV)):
        b2 = json.load(open(os.path.join(ROOT, "data", "specs", "myset-button-2.json")))
        op = [x for x in b2["ops"] if "_addr" in x and int(x["_addr"], 16) <= a < int(x["_addr"], 16) + len(x["new"]) // 2][0]
        j = a - int(op["_addr"], 16)
        assert o.get(a, 4) == bytes.fromhex(op["new"])[j:j + 4], name

    # FIXA's call of the setting getter
    site = None
    for a in range(*FIXA):
        if o.get(a, 1) == b"\xdd" and struct.unpack("<i", o.get(a + 1, 4))[0] == GETTER - a and o.get(a + 5, 2) == b"\xa0\x18":
            site = a
    assert site, "FIXA's getter call"

    asm = ".equ EV_CYCLE, %d\n.equ CODE, %d\n" % (EVENT["id"], CODE) + open(os.path.join(HERE, "cycle.s")).read()
    defsyms = [("s_" + t, int(t, 16)) for t in sorted(set(re.findall(r"s_([0-9a-f]{8})", asm)))]
    defsyms += [("SET", SET), ("PREV", PREV), ("M_PRESS", M_PRESS), ("MLOG", MLOG)]
    syms, section = C.link_asm(work, "cycle", asm, [(".x", POOL[0]), (".sfix", site)], POOL[0], defsyms)
    code = section(".x")
    assert len(section(".sfix")) == 7

    # data after the code: the loader's text table with two rows more, then the label; the help is behind list 3
    tab = (POOL[0] + len(code) + 3) & ~3
    rows = [o.get(OLD_TAB + 8 * i, 8) for i in range(OLD_N)]
    ids = [struct.unpack("<H", r[:2])[0] for r in rows]
    assert T_LBL not in ids and T_HLP not in ids, ids
    t_lbl = tab + 8 * (OLD_N + 2)
    lbl = LBL.encode("utf-16-le") + b"\0\0"
    t_hlp = LIST[0] + 16 * 23
    hlp = HLP.encode("utf-16-le") + b"\0\0"
    rows += [struct.pack("<HHI", T_LBL, 0, t_lbl), struct.pack("<HHI", T_HLP, 0, t_hlp)]
    data = b"".join(rows) + lbl
    end = t_lbl + len(lbl)
    assert end <= POOL[1] and o.get(POOL[0], end - POOL[0]) == stock[POOL[0] - BASE:end - BASE], "the pool is in use"
    blob = code + b"\0" * (tab - POOL[0] - len(code)) + data
    o.add(POOL[0], blob, "CYC, GATE, LOGC, FIXG (%d B of code), then the film loader's text table (%d rows: card-looks-11's "
          "%d and %d '%s', %d its help) and the label; in a string pool of segment 1 that nothing reads, after "
          "usb-onoff's code (free 0x%08X-0x%08X, %d B left)"
          % (len(code), OLD_N + 2, OLD_N, T_LBL, LBL, T_HLP, POOL[0], POOL[1], POOL[1] - end))
    o.add(site, section(".sfix"), "FIXA (myset-button-2): `call 0x7ECD3975,[d2,a2],24` (the GUI's setting getter) -> "
          "`call FIXG,[],4`: a button set to Myset Cycle holds every Myset")
    (a1, w1), (a2, w2) = LOADER
    assert o.get(a1, 6).hex() == w1 and o.get(a2, 2).hex() == w2
    o.add(a1 + 2, struct.pack("<I", tab), "the film loader's NAMES: `mov 0x%08X,a0` (its text table) -> 0x%08X" % (OLD_TAB, tab))
    o.add(a2 + 1, bytes([OLD_N + 2]), "the film loader's NAMES: `mov %d,d3` (the table's rows) -> %d" % (OLD_N, OLD_N + 2))

    # the Fn Function list: moved with a record after Myset4 (in place it would grow into list 4, whose bytes
    # snap-menu keeps); its old bytes stay and nothing reads them
    s, t, n, items = struct.unpack("<HHII", o.get(FN_DESC, 12))
    assert (s, n, items) == (47, 22, FN_ITEMS)
    fn = [o.get(FN_ITEMS + 16 * i, 16) for i in range(n)]
    codes = [struct.unpack("<8H", r)[6] for r in fn]
    assert CODE not in codes
    for alias in CR.ALIASES:                     # no word but the descriptor's points into the list
        for x in range(FN_ITEMS + 4, FN_ITEMS + 16 * n, 4):
            assert blk.find(struct.pack("<I", (x + alias) & 0xFFFFFFFF)) < 0, hex(x)
    at = codes.index(AFTER) + 1
    lst3 = b"".join(fn[:at]) + struct.pack("<8H", T_HLP, 513, T_LBL, 0, 0, 0, CODE, 0) + b"".join(fn[at:])
    assert LIST[0] + len(lst3) == t_hlp and t_hlp + len(hlp) <= LIST[1]
    assert o.get(LIST[0], LIST[1] - LIST[0]) == stock[LIST[0] - BASE:LIST[1] - BASE]
    o.add(LIST[0], lst3 + hlp, "menu list 3 (setting 47, Fn Function), moved from 0x%08X with %d records: {help %d, 513, "
          "label %d 'Myset Cycle', 0, 0, icon 0, code %d, 0} at index %d, right after Myset4; then its help "
          "text; in a string pool of segment 1 that nothing reads (free 0x%08X-0x%08X, %d B left)"
          % (FN_ITEMS, n + 1, T_HLP, T_LBL, CODE, at, *LIST, LIST[1] - t_hlp - len(hlp)))
    o.add(FN_DESC + 4, struct.pack("<II", n + 1, LIST[0]), "menu list 3 (Fn Function): %d records at 0x%08X -> %d at "
          "0x%08X" % (n, FN_ITEMS, n + 1, LIST[0]))

    # the mode controller's code list of setting 47
    flag, lst, _, size = struct.unpack("<IIII", o.get(MC_REC, 16))
    nmc = (size & 0xFFFF) // 2
    assert size >> 16 == 2 and lst + 2 * nmc + 2 <= MC_END and o.get(lst + 2 * nmc, 2) == b"\xff\xff"
    assert sorted(struct.unpack("<%dH" % nmc, o.get(lst, 2 * nmc))) == sorted(codes)
    o.add(lst + 2 * nmc, struct.pack("<H", CODE), "the mode controller's code list of setting 47 (0x%08X): %d after "
          "its %d codes" % (lst, CODE, nmc))
    o.add(MC_REC + 12, struct.pack("<I", size + 2), "mode controller record of setting 47: %d bytes -> %d"
          % (size & 0xFFFF, (size & 0xFFFF) + 2))

    # the rule map of the ART entries: Myset Cycle is selectable there, as Myset1-4 are
    pairs = [struct.unpack("<HH", o.get(ART_MAP + 4 * i, 4)) for i in range(23)]
    i = pairs.index(ART_PAIR)
    assert (2263, 2263) in pairs and CODE not in [p[0] for p in pairs]
    o.add(ART_MAP + 4 * i, struct.pack("<HH", CODE, CODE), "setting 47's rule map 0x%08X (rules 13-24, Picture Mode "
          "= an ART entry), pair %d: {2337 -> 2000} -> {%d -> %d}: Myset Cycle is selectable in an ART entry as "
          "Myset1-4 are; 2337, in no Fn list, is hidden there as before (a value missing from a map is hidden)" % (ART_MAP, i, CODE, CODE))

    # the name on the Button Function page
    assert struct.unpack("<5I", o.get(SHOWREC, 20)) == (47, 241, 1, 45, 0) and 241 not in codes
    o.add(SHOWREC, struct.pack("<4I", 47, CODE, 2, T_LBL), "value display table 0x7EFF0460: the record {47, 241, icon "
          "45}, which no Fn Function value reaches, -> {47, %d, text, %d 'Myset Cycle'}" % (CODE, T_LBL))

    # the Fn dispatcher
    slot = FN_TABLE + 8 * ((CODE - 21) & 31)
    assert struct.unpack("<II", o.get(slot, 8)) == (0, FN_DEFAULT)
    assert all(struct.unpack("<I", o.get(FN_TABLE + 8 * j, 4))[0] != CODE - 21 for j in range(32))
    o.add(slot, struct.pack("<II", CODE - 21, syms["CYC"]), "Fn dispatcher table 0x%08X, slot %d: empty -> {%d, CYC "
          "0x%08X}" % (FN_TABLE, (CODE - 21) & 31, CODE - 21, syms["CYC"]))

    # Myset1-4 get the same check of the movie
    for n in range(4):
        slot = FN_TABLE + 8 * ((MYSET1 + n - 21) & 31)
        assert struct.unpack("<II", o.get(slot, 8)) == (MYSET1 + n - 21, M_PRESS)
        o.add(slot + 4, struct.pack("<I", syms["GATE"]), "Fn dispatcher table 0x%08X, code %d (Myset%d): M_PRESS 0x%08X -> GATE, "
              "which goes on to M_PRESS when no movie starts, records or ends" % (FN_TABLE, MYSET1 + n, n + 1, M_PRESS))

    hits = L.branch_targets_inside([(site, 7)], blk, work)
    assert not hits, hits
    C.spec(NAME, "Myset Cycle, a new Fn Function entry (GitHub issue 99, %s): each press of Fn set to it goes to the "
           "next saved Myset (Myset1-4 whose settings 1004-1007 are 1; unsaved ones are skipped), and the press after "
           "the last saved Myset goes back to the shooting mode from before (myset-button-2's PREV), from P, A, S or "
           "M; LATCH's SET switches, as for Myset1-4. Nothing happens while a movie starts, records or ends (MOV_TASK's state "
           "0x605B03D0 is 5 or more), and neither from a button set to Myset1-4 then; Myset1's start checks run first. The entry is the Fn Function "
           "list's record after Myset4 (code %d; the list moves to a string pool of segment 1), in the mode controller's list of setting 47 and "
           "in the rule map of the ART entries, shown by a value record on Button Function and run by slot %d of the "
           "Fn dispatcher; myset-button-2's FIX counts a button set to it as holding every Myset. Label '%s' (text %d) "
           "and help (text %d) in the film loader's text table, which this spec moves with two rows more. %d B of code "
           "in a string pool of segment 1 (from 0x%08X); the Debug Log writes myset_cycle (%d). "
           "Needs the specs of data/builds/%s.json before it, and after it a log spec, whose dictionary has the _events."
           % (NOTES, CODE, (CODE - 21) & 31, LBL, T_LBL, T_HLP, len(code), POOL[0], EVENT["id"], BASE_BUILD), o.ops,
           _symbols={k: "0x%08X" % v for k, v in sorted(syms.items()) if k in ("CYC", "GATE", "LOGC", "FIXG")},
           _events=[dict(EVENT, spec=NAME, feature="myset")])

    desc = dict(desc)
    desc["what"] = desc["what"].replace(desc["label"], LABEL)
    desc["what"] += ("; Fn Function has the entry Myset Cycle: each press goes to the next saved Myset, and after the "
                     "last one back to the mode from before (data/specs/%s.json)" % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    C.log_spec(LOG, desc["specs"], BUILD, "gen/myset/mkspec_cycle.py")
    desc["specs"].append("data/specs/%s.json" % LOG)
    desc["label"] = LABEL
    desc["menu_differs"] = {"base": BASE_BUILD, "screens": [
        {"prefix": "custrows01.04.00", "why": "Custom Menu B, Button Function: the Fn Function picker has Myset Cycle after Myset4"},
    ]}
    C.write_build(BUILD, desc)


if __name__ == "__main__":
    main()
