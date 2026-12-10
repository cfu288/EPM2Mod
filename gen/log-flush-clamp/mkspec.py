"""Flush a Debug Log ring whose file count is above its write count: the spec log-flush-clamp and the build
myset-panel-11.

    uv run python gen/log-flush-clamp/mkspec.py

Each CPU's ring header holds w (records written, +4), f (records already in the file, +8) and a check word (+24) that
covers only w. log-menu-4's flush clamps f to w when f > w, but only in a register, so f stays above w in RAM and
that ring is never flushed again. RAM bits change while the camera is off: on 2026-12-10 (build/fw-test/release9,
runs 1c and 3c) the ring of CPU 0 was lost for whole sessions this way.

This spec changes that one byte: `mov d2,d3` becomes `clr d3` (both 1 byte), so f > w is read as f = 0. The flush
then takes its existing wrap path (w > 512: f = w - 512, the lost records are counted as dropped) or writes the ring
from record 0 (w <= 512); each written block stores f. Nothing else moves.
The build myset-panel-11 is myset-panel-10 with this spec last.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "lss-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
from mkspec import Ops, image, spec  # noqa: E402  (gen/lss-menu)

NAME, BASE_BUILD, BUILD, LABEL = "log-flush-clamp", "myset-panel-10", "myset-panel-11", "2027.01.20"
# log-menu-4's flush, f_ring: mov (8,a2),d3 / cmp d3,d2 / bcc 9f / mov d2,d3 / 9: mov d2,d0
SITE, OLD = 0x7EBF2CA9, bytes.fromhex("f80e08aec6038b88")
CLAMP = SITE + 6                      # the byte of `mov d2,d3`
CLR_D3 = bytes.fromhex("0c")


def main():
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    ops = Ops(*image(desc["specs"]))
    assert ops.get(SITE, len(OLD)) == OLD, "the flush is not log-menu-4's"
    ops.add(CLAMP, CLR_D3, "flush, f_ring: f above w is read as f = 0 (clr d3 for mov d2,d3), so the wrap path stores "
            "a valid f and the ring is flushed again")
    spec(NAME, "Debug Log: a ring whose count of flushed records (header +8) is above its count of written records "
         "(+4) is flushed again: the flush reads that count as 0, so its wrap path sets it to w - 512 and counts the "
         "lost records as dropped. One byte in log-menu-4's flush. Needs the specs of data/builds/%s.json before it. "
         "See gen/log-flush-clamp/mkspec.py." % BASE_BUILD, ops.ops)
    desc = dict(desc)
    desc["what"] = desc["what"].replace(BASE_BUILD, BUILD).replace(desc["label"], LABEL)
    desc["what"] += ("; with Debug Log On a ring whose flushed count was changed in RAM while the camera was off is "
                     "written to the card again (data/specs/%s.json)" % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    desc["label"] = LABEL
    for key in ("sha256", "camera_tested"):
        desc.pop(key, None)  # menu_differs stays: log-flush-clamp changes no menu, so the base build's declaration holds
    out = os.path.join(ROOT, "data", "builds", BUILD + ".json")
    # the test record is written by `epm2mod build pin`; keep it (a changed build no longer matches its sha256)
    if os.path.exists(out):
        with open(out) as fh:
            old = json.load(fh)
        record = {key: old[key] for key in ("sha256", "camera_tested") if key in old}
        at = list(desc).index("specs") + 1
        desc = dict(list(desc.items())[:at] + list(record.items()) + list(desc.items())[at:])
    with open(out, "w") as fh:
        json.dump(desc, fh, indent=1)
        fh.write("\n")
    print("wrote data/builds/%s.json" % BUILD)


if __name__ == "__main__":
    main()
