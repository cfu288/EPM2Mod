"""Give back the stock row LV Close Up Mode its texts: the spec lv-closeup-texts and the test build myset-panel-7.

    uv run python gen/lv-closeup-texts/mkspec.py

Custom Menu D has the stock row LV Close Up Mode {group 3, text 1476, setting 344, order 10, help 1477, list 586}
(item table 0x7EFF8080 of the stock image). snap-focus writes "Hyperfocal" to text 1476 and card-runner-10 writes its
help to text 1477 in the loaded language's pointer array, so that row reads "Hyperfocal" and its help box shows the
card runner's help. This spec moves both to the texts 1484 '@A005@ Battery Priority' and 1485 (its help), of the
E-M5's power battery holder, which no E-PM2 screen shows (the menu crawl shows no other screen change). Not 1472 and
1473: they are the stock row '+ IS Off' of Custom Menu C.
  - snap-focus's TXT: `mov d0,(4*1476,a0)` -> `(4*1484,a0)`;
  - card-runner-10's store of its help: `mov d0,(4*1477,a0)` -> `(4*1485,a0)`;
  - the Hyperfocal item of list 654 and its entry in the row's value -> text list: text 1476 -> 1484;
  - the card runner's row in the item table: help 1477 -> 1485.
The build myset-panel-7 is myset-panel-6 with this spec last.
"""

import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "lss-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
from mkspec import Ops, image, spec  # noqa: E402  (gen/lss-menu)

NAME, BASE_BUILD, BUILD, LABEL = "lv-closeup-texts", "myset-panel-6", "myset-panel-7", "2027.01.10"
HYP_OLD, HYP_NEW, HELP_OLD, HELP_NEW = 1476, 1484, 1477, 1485
MOV_D0_A0 = b"\xfa\x10"                          # mov d0,(d16,a0)
SNAP_TXT, RUNNER_TXT = 0x7E69ECFE, 0x7E9BA963    # the two stores, after their opcode bytes
HYP_ITEM, HYP_NAME = 0x7F00BAB2, 0x7EE407E0      # list 654's Hyperfocal record, its value -> text entry
RUNNER_ROW = 0x7E9B9AC4                          # the card runner's row {9, 1475, 448, 8, 1477, 595, 0}


def main():
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    b0, b1 = image(desc["specs"])
    ops = Ops(b0, b1)
    stock_row = struct.pack("<HHIHHHH", 3, HYP_OLD, 344, 10, HELP_OLD, 586, 0)
    assert ops.get(0x7EFF8080, 16) == stock_row, "the stock row LV Close Up Mode is not where it was"
    for addr, old, new, what in ((SNAP_TXT, HYP_OLD, HYP_NEW, "snap-focus TXT: the text Hyperfocal"),
                                 (RUNNER_TXT, HELP_OLD, HELP_NEW, "card-runner-10: the row's help")):
        assert ops.get(addr - 2, 4) == MOV_D0_A0 + struct.pack("<H", 4 * old), what
        ops.add(addr, struct.pack("<H", 4 * new), "%s: mov d0,(%d,a0) -> (%d,a0), text %d -> %d"
                % (what, 4 * old, 4 * new, old, new))
    for addr, what in ((HYP_ITEM, "list 654, item Hyperfocal (kind 2)"), (HYP_NAME, "value -> text list of 654, Hyperfocal")):
        assert ops.get(addr, 2) == struct.pack("<H", HYP_OLD), what
        ops.add(addr, struct.pack("<H", HYP_NEW), "%s: text %d -> %d" % (what, HYP_OLD, HYP_NEW))
    row = struct.pack("<HHIHHHH", 9, 1475, 448, 8, HELP_OLD, 595, 0)
    assert ops.get(RUNNER_ROW, 16) == row, "the card runner's row is not where it was"
    ops.add(RUNNER_ROW + 10, struct.pack("<H", HELP_NEW), "the card runner's row (Custom Menu J): help %d -> %d"
            % (HELP_OLD, HELP_NEW))
    spec(NAME, "The stock row LV Close Up Mode (Custom Menu D; texts 1476 and 1477) reads as on the stock camera "
         "again: snap-focus's text Hyperfocal moves to text 1484 and the card runner's help to text 1485, the E-M5's "
         "Battery Priority texts, which no E-PM2 screen shows. Data and two 16-bit displacements, in place. Needs the specs of "
         "data/builds/%s.json before it. See gen/lv-closeup-texts/mkspec.py." % BASE_BUILD, ops.ops)
    desc = dict(desc)
    desc["what"] = desc["what"].replace(BASE_BUILD, BUILD).replace(desc["label"], LABEL)
    desc["what"] += ("; the stock row LV Close Up Mode in Custom Menu D shows its own name and help again "
                     "(data/specs/%s.json)" % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    desc["label"] = LABEL
    # a candidate: no camera test of its own; its menu changes are declared against the base build
    for key in ("sha256", "camera_tested"):
        desc.pop(key, None)
    desc["menu_differs"] = {"base": BASE_BUILD, "screens": [
        {"prefix": "custrows03", "why": "Custom Menu D: the row LV Close Up Mode reads its own name and help again, not Hyperfocal"},
        {"prefix": "custrows04", "why": "Custom Menu D: the row LV Close Up Mode reads its own name and help again, not Hyperfocal"}]}
    with open(os.path.join(ROOT, "data", "builds", BUILD + ".json"), "w") as fh:
        json.dump(desc, fh, indent=1)
        fh.write("\n")
    print("wrote data/builds/%s.json" % BUILD)


if __name__ == "__main__":
    main()
