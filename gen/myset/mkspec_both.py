#!/usr/bin/env python3
"""Generate data/specs/myset-21-log.json, its log dictionary and data/builds/myset-21.json: webcam-19 with Myset Cycle (GitHub
issue 99, mkspec_cycle.py) and Mysets by Lens (issue 187, mkspec_lens.py), for one camera test of both. Each feature's own
spec also applies without the other, and in either order.

    uv run python gen/myset/mkspec_both.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common as C  # noqa: E402

if __name__ == "__main__":
    C.join_builds("webcam-19", {"myset-cycle": "myset-cycle-3", "myset-lens": "myset-lens-5"}, "myset-21", "2027.03.19",
                  "gen/myset/mkspec_both.py")
