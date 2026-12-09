"""Write data/specs/myset-modescreen-3.json: Mysets on the mode screen (GitHub issue #40) without the row in Button
Function. It is data/specs/myset-modescreen-2.json (the builds up to myset-panel-4, camera-tested 2026-12-09) less
the two operations that put the row Mysets for iAUTO into Custom Menu B > Button Function: the sub-item records 111
to 116 and panel 114's child list pointer. Button Function is then Olympus's own. The row is a row of Custom Menu B
itself in data/specs/custom-menu-rows-8.json (gen/card-runner/mkspec.py), which uses what this spec keeps: the row's
text 1511 in every language, list 652 as its Off / On picker and that list's value texts.

    uv run python gen/myset/mkspec_modescreen3.py

Every other operation, the code among them, is myset-modescreen-2's byte for byte: the code's copy of panel 114's
longer child list stays in the handlers' bytes, and nothing points at it. (No generator of myset-modescreen-2 is in
gen/ on this branch: its script is experiments/2026-12-08-combined-1/scripts/mkspec_modescreen2.py.)
"""

import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OLD, NEW = "myset-modescreen-2", "myset-modescreen-3"
DROP = {"0x7EFEFDA8": "sub-item records 111-116", "0x7EFFADC0": "panel 114 (Button Function), child list pointer"}


def main():
    d = json.load(open(os.path.join(ROOT, "data", "specs", OLD + ".json")))
    gone = [x for x in d["ops"] if x.get("_addr") in DROP]
    assert len(gone) == 2 and all(x["_note"].startswith(DROP[x["_addr"]]) for x in gone), [x["_note"][:40] for x in gone]
    d["ops"] = [x for x in d["ops"] if x.get("_addr") not in DROP]
    d["name"] = NEW
    d["description"] = ("data/specs/%s.json without its row in Custom Menu B > Button Function (the sub-item records "
                        "111-116 and panel 114's child list pointer are Olympus's again): the row Mysets for iAUTO "
                        "(setting 442) is a row of Custom Menu B in data/specs/custom-menu-rows-8.json. Kept, and "
                        "equal byte for byte: the mode screen's code and call sites, the row's text 1511 in every "
                        "language, list 652's descriptor (the Off / On picker of setting 442), its value texts, the "
                        "log's build id. gen/myset/mkspec_modescreen3.py. " % OLD) + d["description"]
    with open(os.path.join(ROOT, "data", "specs", NEW + ".json"), "w") as fh:
        json.dump(d, fh, indent=1)
        fh.write("\n")
    print("wrote data/specs/%s.json: %d ops" % (NEW, len(d["ops"])))


if __name__ == "__main__":
    main()
