"""Write data/specs/myset-touch.json, its log dictionary and data/builds/myset-panel-12.json: a touch on a Myset row
of the mode screen picks that row (experiments/2026-12-10-myset-touch/NOTES.md).

    uv run python gen/myset/mkspec_touch.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

On myset-panel-11 the Myset rows stand on the place of iAUTO, which the stock touch table of the mode screen has as one
column: a touch on any row moved the cursor to the place and its tap loaded the Myset that the place already held.
The code is touch.s, in a string pool of segment 1 that nothing reads (tools/space-ledger/candidates.tsv, exp-restore),
after log-pc-off's code, as console-restore placed the other Myset code; one call site in the mode screen state's touch slot (segment 3). The Debug Log writes
myset_touch at each press on a place of the mode screen. The build myset-panel-12 is myset-panel-11 with this spec last.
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

NAME, BASE_BUILD, BUILD, LABEL = "myset-touch", "myset-panel-11", "myset-panel-12", "2027.01.21"
NOTES = "experiments/2026-12-10-myset-touch/NOTES.md"
LO, END = 0x7E79956A, 0x7E799A10       # free in the pool 0x7E79944E-0x7E79A16B after log-pc-off (tools/freespace.py area)
SITE, OLD = 0x7EDB3248, "dd2fac0400f018"   # `call 0x7EDFDE77,[d2,d3,a2,a3],24` in the touch slot 0x7EDB3239
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
EVENT = {"id": 2831, "name": "myset_touch", "level": "info",
         "doc": "A press on a place of the mode screen (the touch screen). what.result: picked = the cursor was on the "
         "place of iAUTO with two or more Mysets listed, and the row under the press chose the Myset that OK loads; "
         "the other values leave the stock path: elsewhere = the cursor was on another place (the press moves it "
         "there), no_myset = the place is iAUTO, one_saved = one Myset listed, no_point = no press point; "
         "other_place = the press was on another place. what.code: the place, 41 ART, 42 iAUTO, 43 SCN, 44 movie, "
         "45-48 P, A, S, M, 49 SETUP. what.cell: the row, 0 = top; what.rows: the Mysets listed. touch.y: the press "
         "point's y (0-479); touch.mysets: bit 0 = Myset1 ... bit 3 = Myset4; touch.mode: the place's mode after the "
         "press (2 iAUTO, 16-19 Myset1-4)",
         "args": [{"name": "what", "format": "hex", "fields": [
             {"name": "result", "shift": 0, "bits": 8, "enum": {"0": "picked", "1": "elsewhere", "2": "no_myset",
                                                                "3": "one_saved", "4": "no_point", "5": "other_place"}},
             {"name": "code", "shift": 8, "bits": 8, "format": "dec"},
             {"name": "cell", "shift": 16, "bits": 8, "format": "dec"},
             {"name": "rows", "shift": 24, "bits": 8, "format": "dec"}]},
             {"name": "touch", "format": "hex", "fields": [
                 {"name": "y", "shift": 0, "bits": 16, "format": "dec"},
                 {"name": "mysets", "shift": 16, "bits": 8, "format": "hex"},
                 {"name": "mode", "shift": 24, "bits": 8, "format": "dec"}]}]}


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, _ = C.image(desc["specs"])
    stock = C.image([])[0]
    end = END
    o = C.Ops(blk, b"")
    old_id, bid = C.extend_dictionary(
        desc["specs"], [EVENT],
        lambda old, prev: ("The dictionary of data/builds/%s.json: the events of data/logdict/events-%s.json (%s) and "
                           "myset_touch of data/specs/%s.json (%s). Written by gen/myset/mkspec_touch.py."
                           % (BUILD, old, prev, NAME, NOTES)),
        NAME, "myset",
    )

    asm = ".equ EV_TOUCH, %d\n" % EVENT["id"] + open(os.path.join(HERE, "touch.s")).read()
    defsyms = [("s_" + t, int(t, 16)) for t in sorted(set(re.findall(r"s_([0-9a-f]{8})", asm)))]
    defsyms.append(("log_put", C.find_log_put(o)))
    syms, section = C.link_asm(work, "touch", asm, [(".x", LO), (".shook", SITE)], LO, defsyms)

    code = section(".x")
    assert LO + len(code) <= end, "TOUCH does not fit: %d B, %d free" % (len(code), end - LO)
    assert o.get(LO, end - LO) == stock[LO - BASE:end - BASE], "the pool's bytes are in use"
    print(".x: %d B at 0x%08X, %d B of the free run left" % (len(code), LO, end - LO - len(code)))
    o.add(LO, code, "TOUCH: a press on a Myset row of the mode screen picks that row; in a string pool of segment 1 "
          "that nothing reads, after log-pc-off's code (free 0x%08X-0x%08X, %d B left)" % (LO, end, end - LO - len(code)))
    hook = section(".shook")
    assert len(hook) == len(OLD) // 2 and o.get(SITE, len(hook)) == bytes.fromhex(OLD)
    o.add(SITE, hook, "the mode screen state's touch slot 0x7EDB3239: `call 0x7EDFDE77,[d2,d3,a2,a3],24` (the cursor "
          "to the pressed place) -> `call TOUCH,[d2,d3,a2,a3],40` (picks the Myset row under the press, then calls "
          "0x7EDFDE77)")
    hits = L.branch_targets_inside([(SITE, len(hook))], blk, work)
    assert not hits, hits

    C.patch_build_id(o, blk, old_id, bid, FLUSH)

    C.spec(NAME, "A touch on a Myset row of the mode screen picks that row (%s). With the row Mysets for iAUTO On, two "
           "or more Mysets saved and the cursor on the place of iAUTO, a press on the place makes the Myset of the "
           "row under the press the one that OK loads, and the tap that ends the touch loads it, as a touch on P, A, "
           "S or M picks that mode. Any other press is the stock path. The Debug Log writes myset_touch (%d) at each "
           "press on a place. %d B of code in a string pool of segment 1 that nothing reads (from 0x%08X); one "
           "call site in the mode screen state's touch slot; the build id %s of data/logdict/events-%s.json in the "
           "log's block header. Needs the specs of data/builds/%s.json before it."
           % (NOTES, EVENT["id"], len(code), LO, bid.hex(), bid.hex(), BASE_BUILD), o.ops, _build_id=bid.hex(),
           _symbols={k: "0x%08X" % v for k, v in sorted(syms.items()) if k == "TOUCH"})

    desc = dict(desc)
    desc["what"] = desc["what"].replace(BASE_BUILD, BUILD).replace(desc["label"], LABEL)
    desc["what"] += ("; on the mode screen a touch on a Myset row loads that Myset, as a touch on P, A, S or M loads "
                     "that mode, and with Debug Log On the log records each press on the screen (data/specs/%s.json)"
                     % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    desc["label"] = LABEL
    C.write_build(BUILD, desc)


if __name__ == "__main__":
    main()
