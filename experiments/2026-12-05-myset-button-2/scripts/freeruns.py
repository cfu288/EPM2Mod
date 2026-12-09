"""List the free runs of the space ledger's areas for a build description: bytes that none of its specs writes.

    uv run python experiments/2026-12-05-myset-button-2/scripts/freeruns.py data/builds/NAME.json [MIN_RUN]

Research code. The specs of the build's no_stabilizer variant count as used. tools/freespace.py check is the judge of a
spec; this only finds room for one.
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "cli" / "src"))
from epm2mod.spec import BytesOp, load_spec  # noqa: E402

BASE = 0x7E421020


def used(build):
    """Return the set of block-0 offsets that the build's specs write."""
    out = set()
    for s in build["specs"] + build.get("no_stabilizer", {}).get("specs", []):
        for op in load_spec(ROOT / s).ops:
            if isinstance(op, BytesOp) and op.block == 0:
                out.update(range(op.offset, op.offset + len(op.new)))
    return out


def main():
    build = json.load(open(sys.argv[1]))
    least = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    u = used(build)
    for line in open(ROOT / "tools" / "space-ledger" / "candidates.tsv"):
        if line.startswith("#") or not line.strip():
            continue
        lo, hi, kind, status = line.split("\t")[:4]
        lo, hi = int(lo, 16), int(hi, 16)
        runs, a = [], lo
        while a < hi:
            if a - BASE in u:
                a += 1
                continue
            b = a
            while b < hi and b - BASE not in u:
                b += 1
            runs.append((a, b - a))
            a = b
        total = sum(n for _, n in runs)
        big = ", ".join("0x%08X %d" % r for r in sorted(runs, key=lambda r: -r[1]) if r[1] >= least)
        print("%08X-%08X %s %s: %d B free of %d; runs >= %d: %s" % (lo, hi, kind, status.strip(), total, hi - lo, least, big or "-"))


if __name__ == "__main__":
    main()
