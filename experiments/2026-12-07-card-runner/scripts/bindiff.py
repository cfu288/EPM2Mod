"""bindiff.py A.BIN B.BIN: the byte ranges of blocks 0 to 3 that differ, each with the spec op that writes it (from
data/builds/card-runner.json). Research code."""
import json
import sys

sys.path.insert(0, "cli/src")
from epm2mod.container import parse  # noqa: E402

BASE = 0x7E421020
a, b = (parse(open(p, "rb").read()) for p in sys.argv[1:3])
ops = []
for s in json.load(open("data/builds/card-runner.json"))["specs"][-30:]:
    for o in json.load(open(s))["ops"]:
        if o.get("block", 0) == 0:
            lo = BASE + int(o["offset"], 16)
            ops.append((lo, lo + len(o["new"]) // 2, s.split("/")[-1][:-5], o.get("_note", "")[:90]))
total = 0
for k, (x, y) in enumerate(zip(a.blocks, b.blocks)):
    p, q = x.payload, y.payload
    assert len(p) == len(q)
    i = 0
    while i < len(p):
        if p[i] == q[i]:
            i += 1
            continue
        j = i
        while j < len(p) and (p[j] != q[j] or (j + 8 < len(p) and p[j:j + 8] != q[j:j + 8])):
            j += 1
        total += sum(1 for t in range(i, j) if p[t] != q[t])
        if k == 0:
            who = sorted({(s, n) for lo, hi, s, n in ops if lo < BASE + j and BASE + i < hi})
            print("0x%08X-0x%08X %5d  %s" % (BASE + i, BASE + j, j - i, " | ".join("%s: %s" % w for w in who) or "?"))
        else:
            print("block %d 0x%X-0x%X %d" % (k, i, j, j - i))
        i = j
print("bytes that differ:", total)
