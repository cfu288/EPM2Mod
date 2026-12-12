"""check.py: invariance checker for stress-1 and stress-2 camera runs.

Reuses SHUT, SETS, CARD, LOG, and FLOW from tools/release-test/release_check.py
against tools/release-test/stress-expected.json.

Usage:
  uv run python experiments/2026-12-11-release-stress-test/check.py --run stress1 /path/to/run-stress1
  uv run python experiments/2026-12-11-release-stress-test/check.py --run stress2 /path/to/run-stress2
  uv run python experiments/2026-12-11-release-stress-test/check.py --flow /path/to/session
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "release-test"))

import release_check as rc  # noqa: E402

EXPECTED = os.path.join(HERE, "..", "..", "tools", "release-test", "stress-expected.json")


def main(argv):
    with open(EXPECTED) as fh:
        want = json.load(fh)

    if len(argv) == 3 and argv[0] == "--run" and argv[1] in ("stress1", "stress2"):
        key, folder = argv[1], argv[2]
        part = want[key]
        verdicts = [
            ("SHUT", rc.shut(folder, part["shutter"])),
            ("SETS", rc.sets(folder, part["settings"])),
            ("CARD", rc.card(folder, part)),
            ("LOG", rc.log(folder)),
        ]
    elif len(argv) == 2 and argv[0] == "--flow":
        verdicts = [("FLOW", rc.flow(argv[1], want, ["stress1", "stress2"]))]
    else:
        sys.exit(__doc__)

    for cid, why in verdicts:
        print("%-9s %s" % ("FAIL" if why else "PASS", cid))
        if why:
            print("  " + why)
    return 1 if any(why for _, why in verdicts) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
