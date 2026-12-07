"""Print every differing byte range of two firmware files, per block, with block-0 addresses. Research code.

    uv run python experiments/2026-12-04-iso-low/scripts/bindiff.py A.BIN B.BIN
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "cli", "src"))
from epm2mod.container import parse  # noqa: E402

BASE = 0x7E421020
a, b = (parse(open(p, "rb").read()).blocks for p in sys.argv[1:3])
assert len(a) == len(b)
for n, (x, y) in enumerate(zip(a, b)):
    x, y = bytes(x.payload), bytes(y.payload)
    assert len(x) == len(y), n
    i = 0
    while i < len(x):
        if x[i] == y[i]:
            i += 1
            continue
        j = i
        while j < len(x) and (x[j] != y[j] or x[j + 1:j + 3] != y[j + 1:j + 3]):  # joins runs up to 2 equal bytes apart
            j += 1
        while x[j - 1] == y[j - 1]:
            j -= 1
        print("block %d 0x%08X-0x%08X %3d B  %s -> %s" % (n, (BASE if n == 0 else 0) + i, (BASE if n == 0 else 0) + j, j - i,
                                                         x[i:j].hex()[:40], y[i:j].hex()[:40]))
        i = j
