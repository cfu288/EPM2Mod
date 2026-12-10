"""Take ISO LOW out of the release build: the spec iso-low-off and the build myset-panel-9.

    uv run python gen/iso-low-off/mkspec.py

ISO LOW (data/specs/iso-low.json) has never shipped in a release, and its improved form is still being tested, so
the release build leaves it out. Taking iso-low out of the middle of the spec chain would make every later spec's
expect bytes wrong, so this spec, last in the build, writes Olympus's bytes back at every place iso-low changed: the
ISO lists, their list records and pickers, the Custom Menu E picker's descriptor, and the exposure, bracketing,
recording and flash floors. LOW is then neither offered nor reached by bracketing. The copies iso-low and
console-restore made elsewhere become unread data. iso-low-play stays: its Debug Log records of the exposure and of
ISO changes are used by tests, and its playback state only differs for a LOW photo.
The build myset-panel-9 is myset-panel-8 with this spec last.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "lss-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
from mkspec import Ops, image, spec  # noqa: E402  (gen/lss-menu)

NAME, BASE_BUILD, BUILD, LABEL = "iso-low-off", "myset-panel-8", "myset-panel-9", "2027.01.18"


def main():
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    ops = Ops(*image(desc["specs"]))
    stock, _ = image([])
    iso = json.load(open(os.path.join(ROOT, "data", "specs", "iso-low.json")))
    for op in iso["ops"]:
        addr, n = int(op["_addr"], 16), len(op["new"]) // 2
        want = stock[addr - 0x7E421020:addr - 0x7E421020 + n]
        if ops.get(addr, n) != want:
            ops.add(addr, want, "stock bytes again where iso-low wrote: " + op["_note"][:120])
    assert ops.ops, "nothing of iso-low left to take out"
    spec(NAME, "Takes ISO LOW out: Olympus's bytes again at every place data/specs/iso-low.json changed (the ISO "
         "lists, records, pickers and descriptor, and the exposure, bracketing, recording and flash floors), so LOW "
         "is not offered and not reached. In place, no code. Needs the specs of data/builds/%s.json before it. See "
         "gen/iso-low-off/mkspec.py." % BASE_BUILD, ops.ops)
    desc = dict(desc)
    desc["what"] = desc["what"].replace(BASE_BUILD, BUILD).replace(desc["label"], LABEL)
    desc["what"] += "; ISO LOW is taken out: the ISO lists, pickers and floors are stock again (data/specs/%s.json)" % NAME
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    desc["label"] = LABEL
    for key in ("sha256", "camera_tested"):
        desc.pop(key, None)
    desc["menu_differs"] = {"base": BASE_BUILD, "screens": [
        {"prefix": "custrows05.03", "why": "Custom Menu E, ISO: the picker lists Auto, 200 ... 25600 again, without LOW"}]}
    with open(os.path.join(ROOT, "data", "builds", BUILD + ".json"), "w") as fh:
        json.dump(desc, fh, indent=1)
        fh.write("\n")
    print("wrote data/builds/%s.json with %d ops" % (BUILD, len(ops.ops)))


if __name__ == "__main__":
    main()
