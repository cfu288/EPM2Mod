"""Write data/specs/myset-list.json, its log dictionary and data/builds/myset-panel-14.json: the Myset place of the mode
screen shows the saved Mysets wherever the cursor is, marks the Myset that is on, and a touch on a row loads it from
any cursor place (experiments/2026-12-10-myset-touch/NOTES.md section 7).

    uv run python gen/myset/mkspec_list.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

On myset-panel-13 the place showed iAUTO's picture (or myset-label's label) until the arrow keys moved the cursor onto
it, and a touch on a row loaded the place's Myset unless the cursor was already there. The code is list.s, after
myset-label's SHOWL in the same string pool of segment 1; two call sites and one branch in PANEL (myset-panel-4's
code, where console-restore moved it), one branch in TOUCH (myset-touch). The Debug Log writes myset_list each time
PANEL draws the list. The build myset-panel-14 is myset-panel-13 with this spec last.
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen"))
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
import common as C  # noqa: E402
import mkspec_log as L  # noqa: E402

BASE = C.BASE

NAME, BASE_BUILD, BUILD, LABEL = "myset-list", "myset-panel-13", "myset-panel-14", "2027.01.23"
NOTES = "experiments/2026-12-10-myset-touch/NOTES.md"
END = 0x7E799A10                       # the free run of the pool 0x7E79944E-0x7E79A16B ends here
SITES = {   # section -> (address, the base build's bytes, what they are)
    ".scolor": (0x7E813B57, "5c0c80145908a6c904801e",
                "PANEL's choice of a cell's text colour: `mov (12,sp),a0; mov 20,d0; mov (8,sp),d1; cmp d1,d2; bne; "
                "mov 30,d0` -> `call COLOR,[],12; mov (12,sp),a0; nop; nop` (each cell's colours: the cursor's or the "
                "Myset that is on)"),
    ".shint": (0x7E813BF9, "00af01c8048001",
               "PANEL's hint: `clr d0; cmp 1,d3; beq; mov 1,d0` -> `call HINTL,[],12` (the hint only with the cursor "
               "on the place; writes myset_list)"),
}
BRANCHES = [   # (address, old byte(s), new, what)
    (0x7E813A53, "c905", "cbcb", "PANEL: `bne` to the label path after `cmp 3` (the cursor on the place) -> two nops: "
     "the list is drawn for every cursor place, and the label (myset-label's SHOWL) is no longer shown"),
    (0x7E799586, "c8", "ca", "TOUCH (myset-touch): `beq` past the jump out when the cursor is not on the place -> "
     "`bra`: a press on a Myset row picks that row wherever the cursor is"),
]
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
EVENT = {"id": 2833, "name": "myset_list", "level": "info",
         "doc": "The list of saved Mysets on the place of iAUTO of the mode screen, written each time it is drawn (the "
         "row Mysets for iAUTO On, a Myset saved). list.mode: the mode dial state, 16-19 = Myset1-4 is on and its row "
         "is marked; list.entry: the entry under the cursor, 3 = the place (the strip, the row that OK loads in blue), "
         "else the dark list; list.current: the mode of the row that OK loads on the place (16-19); list.rows: the "
         "rows drawn. mysets: bit 0 = Myset1 ... bit 3 = Myset4",
         "args": [{"name": "list", "format": "hex", "fields": [
             {"name": "mode", "shift": 0, "bits": 8, "format": "dec"},
             {"name": "entry", "shift": 8, "bits": 8, "format": "dec"},
             {"name": "current", "shift": 16, "bits": 8, "format": "dec"},
             {"name": "rows", "shift": 24, "bits": 8, "format": "dec"}]},
             {"name": "mysets", "format": "hex"}]}


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, _ = C.image(desc["specs"])
    stock = C.image([])[0]
    o = C.Ops(blk, b"")
    lo = 0
    for s, sym in (("myset-touch", "TOUCH"), ("myset-label", "SHOWL")):
        d = json.load(open(os.path.join(ROOT, "data", "specs", s + ".json")))
        lo = max([lo] + [int(x["_addr"], 16) + len(x["new"]) // 2 for x in d["ops"] if x["_note"].startswith(sym)])
    old_id, bid = C.extend_dictionary(
        desc["specs"], [EVENT],
        lambda old, prev: ("The dictionary of data/builds/%s.json: the events of data/logdict/events-%s.json (%s) and "
                           "myset_list of data/specs/%s.json (%s). Written by gen/myset/mkspec_list.py."
                           % (BUILD, old, prev, NAME, NOTES)),
        NAME, "myset",
    )

    asm = ".equ EV_LIST, %d\n" % EVENT["id"] + open(os.path.join(HERE, "list.s")).read()
    defsyms = [("s_" + t, int(t, 16)) for t in sorted(set(re.findall(r"s_([0-9a-f]{8})", asm)))]
    defsyms.append(("log_put", C.find_log_put(o)))
    sections = [(".x", lo)] + [(k, v[0]) for k, v in SITES.items()]
    syms, section = C.link_asm(work, "list", asm, sections, lo, defsyms)

    code = section(".x")
    assert lo + len(code) <= END and o.get(lo, END - lo) == stock[lo - BASE:END - BASE], "the pool's bytes are in use"
    print(".x: %d B at 0x%08X, %d B of the free run left" % (len(code), lo, END - lo - len(code)))
    o.add(lo, code, "COLOR, ONNOW, HINTL: the Myset list on the mode screen for every cursor place, with the Myset "
          "that is on marked; in a string pool of segment 1 that nothing reads, after myset-label's SHOWL (free "
          "0x%08X-0x%08X, %d B left)" % (lo, END, END - lo - len(code)))
    for nm, (site, old, note) in SITES.items():
        hook = section(nm)
        assert len(hook) == len(old) // 2 and o.get(site, len(hook)) == bytes.fromhex(old), nm
        o.add(site, hook, note)
    for site, old, new, note in BRANCHES:
        assert o.get(site, len(old) // 2) == bytes.fromhex(old), hex(site)
        o.add(site, bytes.fromhex(new), note)
    hits = L.branch_targets_inside([(v[0], len(v[1]) // 2) for v in SITES.values()], blk, work)
    assert not hits, hits

    C.patch_build_id(o, blk, old_id, bid, FLUSH)

    C.spec(NAME, "The Myset place of the mode screen shows the saved Mysets wherever the cursor is, and a touch on a "
           "row loads it from any cursor place (%s). With the cursor on the place the list is as before (the strip, "
           "the row that OK loads in blue) and the Myset that is on is black; with the cursor on another place the "
           "rows are dark gray with white text and the Myset that is on is pale blue white with black text "
           "(myset-panel-1's row in use); no label. A press on a row makes its Myset the one that OK loads for any "
           "cursor place, and the tap loads it. The Debug Log writes myset_list (%d) at each draw of the list. %d B "
           "of code in a string pool of segment 1 (from 0x%08X); two call sites and one branch in PANEL, one branch "
           "in TOUCH; the build id %s of data/logdict/events-%s.json in the log's block header. Needs the specs of "
           "data/builds/%s.json before it."
           % (NOTES, EVENT["id"], len(code), lo, bid.hex(), bid.hex(), BASE_BUILD), o.ops, _build_id=bid.hex(),
           _symbols={k: "0x%08X" % v for k, v in sorted(syms.items()) if k in ("COLOR", "ONNOW", "HINTL")})

    desc = dict(desc)
    desc["what"] = desc["what"].replace(BASE_BUILD, BUILD).replace(desc["label"], LABEL)
    desc["what"] += ("; the mode screen shows the saved Mysets in the place of iAUTO wherever the cursor is, marks the "
                     "Myset that is on, and a touch on a row loads that Myset from any cursor place "
                     "(data/specs/%s.json)" % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    desc["label"] = LABEL
    C.write_build(BUILD, desc)


if __name__ == "__main__":
    main()
