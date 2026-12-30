#!/usr/bin/env python3
"""Generate data/specs/myset-21-log.json, its log dictionary and data/builds/myset-21.json: webcam-19 with Myset Cycle (GitHub
issue 99, mkspec_cycle.py) and Mysets by Lens (issue 187, mkspec_lens.py), for one camera test of both. Each feature's own
spec also applies without the other, and in either order.

    uv run python gen/myset/mkspec_both.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common as C  # noqa: E402

BASE, PARTS, BUILD, LABEL = "webcam-19", ("myset-cycle", "myset-lens"), "myset-21", "2027.03.19"
#: The build of each feature alone, whose description says what it adds.
ALONE = ("myset-cycle-3", "myset-lens-5")


def build(name):
    return json.load(open(os.path.join(C.ROOT, "data", "builds", name + ".json")))


def main():
    desc, log = build(BASE), BUILD + "-log"
    base_what = desc["what"].replace(desc["label"], LABEL)
    desc["what"], screens = base_what, []
    for name in ALONE:
        one = build(name)
        what = one["what"].replace(one["label"], LABEL)
        assert what.startswith(base_what), "%s is not on %s" % (name, BASE)
        desc["what"] += what[len(base_what):]
        screens += one.get("menu_differs", {}).get("screens", [])
    desc["specs"] += ["data/specs/%s.json" % p for p in PARTS]
    C.log_spec(log, desc["specs"], BUILD, "gen/myset/mkspec_both.py")
    desc["specs"].append("data/specs/%s.json" % log)
    desc["label"] = LABEL
    desc["first_code"] = True
    desc["menu_differs"] = {"base": BASE, "screens": screens}
    C.write_build(BUILD, desc)


if __name__ == "__main__":
    main()
