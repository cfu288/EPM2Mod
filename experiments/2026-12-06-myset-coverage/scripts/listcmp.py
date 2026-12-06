"""listcmp.py OLD.BIN NEW.BIN: the full-list comparison of two firmware files. Research code.

For list A, list B and each per-mode bank list: the ids that left and the ids that came, whether every other id is at
the same place with the same plane, and how many bytes of block 0 differ outside the lists. Exit 0 when every list
differs by the same ids.
"""

import sys

from lists import BASE, LEN_A, LEN_B, LIST_A, LIST_B, Lists, block0

old, new = Lists(block0(sys.argv[1])), Lists(block0(sys.argv[2]))
diffs = set()
for name, o, n in [("A", old.a, new.a), ("B", old.bl, new.bl)] + [("bank 0x%08X" % lp, old.bank[lp], new.bank[lp]) for lp in sorted(old.bank)]:
    left = [x for x, y in zip(o, n) if x != y]
    came = [y for x, y in zip(o, n) if x != y]
    key = lambda v: v[0] if isinstance(v, tuple) else v  # noqa: E731
    planes = all(x[1] == y[1] for x, y in zip(o, n)) if isinstance(o[0], tuple) else True
    d = (tuple(sorted(key(x) for x in left)), tuple(sorted(key(y) for y in came)))
    diffs.add(d)
    if name in "AB":
        print("list %s: %d ids before, %d after; left %s; came %s; %d ids unchanged in place" % (
            name, len(set(o)), len(set(n)), list(d[0]), list(d[1]), len(o) - len(left)))
    assert planes and len(set(map(key, n))) == len(n), name
print("%d bank lists: each loses and gains the same ids as A and B: %s; every plane is unchanged" % (len(old.bank), len(diffs) == 1))
inside = set(range(LIST_A, LIST_A + 2 * LEN_A)) | set(range(LIST_B, LIST_B + 2 * LEN_B))
for lp, v in old.bank.items():
    inside |= set(range(lp, lp + 4 * len(v)))
out = [BASE + i for i, (x, y) in enumerate(zip(old.b, new.b)) if x != y and BASE + i not in inside]
print("bytes of block 0 that differ outside the lists: %d %s" % (len(out), " ".join("0x%08X" % a for a in out[:40])))
sys.exit(0 if len(diffs) == 1 else 1)
