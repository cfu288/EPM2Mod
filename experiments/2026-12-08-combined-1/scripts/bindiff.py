"""bindiff.py A.BIN B.BIN BUILD.json: the byte ranges of blocks 0 to 3 that differ, each with the spec ops of BUILD that
write it (the last writer first), and a summary per spec. Research code: experiments/2026-12-07-card-runner/scripts/
bindiff.py with the build as an argument and block 1 owners (experiments/2026-12-08-combined-1/NOTES.md)."""
import collections
import json
import sys

sys.path.insert(0, "cli/src")
from epm2mod.container import parse  # noqa: E402

BASE = 0x7E421020
a, b = (parse(open(p, "rb").read()) for p in sys.argv[1:3])
build = json.load(open(sys.argv[3]))
ops = []
for s in build["specs"] + build.get("no_stabilizer", {}).get("specs", []):
    for o in json.load(open(s))["ops"]:
        lo = int(o["offset"], 16) + (BASE if o.get("block", 0) == 0 else 0)
        ops.append((o.get("block", 0), lo, lo + len(o["new"]) // 2, s.split("/")[-1][:-5], o.get("_note", "")[:80]))
total, per = 0, collections.Counter()
for k, (x, y) in enumerate(zip(a.blocks, b.blocks)):
    p, q = x.payload, y.payload
    assert len(p) == len(q)
    base = BASE if k == 0 else 0
    i = 0
    while i < len(p):
        if p[i] == q[i]:
            i += 1
            continue
        j = i
        while j < len(p) and (p[j] != q[j] or (j + 8 < len(p) and p[j:j + 8] != q[j:j + 8])):
            j += 1
        n = sum(1 for t in range(i, j) if p[t] != q[t])
        total += n
        who = [(s, note) for bk, lo, hi, s, note in ops if bk == k and lo < base + j and base + i < hi][::-1]
        per[who[0][0] if who else "?"] += n
        print("block %d 0x%08X-0x%08X %5d  %s" % (k, base + i, base + j, j - i,
                                                  " | ".join("%s: %s" % w for w in who[:2]) or "? (no op of the build)"))
        i = j
print("bytes that differ:", total)
for s, n in per.most_common():
    print("%7d  %s" % (n, s))
