"""Write a build that is another build with card-looks-11 in place of card-looks-10 (Pin Hole without its white balance).

    uv run python gen/stock-films/pin_hole_wb.py BASE_BUILD BUILD LABEL

gen/run.sh writes pin-hole-wb from myset-panel-14 and the pinned build webcam-7-pin-hole-wb from webcam-7 with it. The
test record of BUILD (sha256, camera_tested and the variant's sha256) stays as committed.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen"))
from common import write_build  # noqa: E402

OLD, NEW = "data/specs/card-looks-10.json", "data/specs/card-looks-11.json"
WHAT = ("; a film simulation in Pin Hole develops without Pin Hole's own white balance, as in the other eleven entries "
        "(%s)" % NEW)


def main():
    base_build, build, label = sys.argv[1:]
    desc = json.load(open(os.path.join(ROOT, "data", "builds", base_build + ".json")))
    assert desc["specs"].count(OLD) == 1 and NEW not in desc["specs"], base_build
    desc["specs"] = [NEW if s == OLD else s for s in desc["specs"]]
    assert desc["what"].count(desc["label"]) == 1, "the label is not in the text once"
    desc["what"] = desc["what"].replace(desc["label"], label) + WHAT
    desc["label"] = label
    write_build(build, desc)


if __name__ == "__main__":
    main()
