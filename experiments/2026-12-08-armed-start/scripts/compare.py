"""compare.py RESULTS: the two comparisons of armed.sh's results with runner-2. Research code.

unset: every Debug Log record of a start with the arm not set, armed-1 against runner-2 (ids and both arguments).
row: the step records (cmd_op) of the run the stored arm started against the run the row started, on armed-1, and the
row-started run on runner-2 against it.
"""

import json
import os
import sys

d = sys.argv[1]
load = lambda n: json.load(open(os.path.join(d, n + ".json")))  # noqa: E731
a, r = load("unset"), load("unset-runner-2")
diff = [(i, x, y) for i, (x, y) in enumerate(zip(a["all"], r["all"])) if x != y]
print("unset: %d records on this build, %d on runner-2, %d differ %s; times differ at %d records" % (
    len(a["all"]), len(r["all"]), len(diff), diff[:8], sum(x != y for x, y in zip(a["times"], r["times"]))))
arm, row, row2 = load("arm")["ops"], load("row")["ops"], load("row-runner-2")["ops"]
for name, x, y in (("arm against row (this build)", arm, row), ("row on this build against row on runner-2", row, row2)):
    op = sum(p[0] != q[0] for p, q in zip(x, y))
    state = sum((p[1] & 0xFFFF) != (q[1] & 0xFFFF) for p, q in zip(x, y))
    cur = [i for i, (p, q) in enumerate(zip(x, y)) if (p[1] >> 16) != (q[1] >> 16)]
    print("%s: %d and %d step records; operation differs at %d, GUI state at %d, menu cursor bytes at %d (records %s)" % (
        name, len(x), len(y), op, state, len(cur), cur))
