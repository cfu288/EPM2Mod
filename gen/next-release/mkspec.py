"""Write data/builds/next-release-3.json, its log spec and its log dictionary: webcam-19 with every feature for the next
release. To add a feature, add its spec with the build that has it alone, and take a new build name and label.

    uv run python gen/next-release/mkspec.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common as C  # noqa: E402

BASE, BUILD, LABEL = "webcam-19", "next-release-3", "2027.04.01"
PARTS = {
    "raw-edit-sharpness": "raw-edit-sharpness-1",
    "myset-cycle": "myset-cycle-3",
    "myset-lens": "myset-lens-5",
    "playback-cable-2": "playback-cable-3",
}

if __name__ == "__main__":
    C.join_builds(BASE, PARTS, BUILD, LABEL, "gen/next-release/mkspec.py")
