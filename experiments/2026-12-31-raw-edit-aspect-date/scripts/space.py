"""List the handlers of the approved print commands that the build raw-edit-colors-5 leaves as Olympus made them.

    uv run python experiments/2026-12-31-raw-edit-aspect-date/scripts/space.py WORK

Each handler listed also passes the strict reference test of gen/card-runner/mkspec.py: nothing but its own table word names it.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "gen"), str(ROOT / "gen" / "card-runner")]
import common as C  # noqa: E402
import mkspec as R  # noqa: E402

stock = bytes(C.image([])[0])
specs = json.loads((ROOT / "data/builds/raw-edit-colors-5.json").read_text())["specs"]
built = bytes(C.image(specs)[0])
hs, total = R.handlers(stock), 0
runs: list[list] = []
for name in sorted((n for n in hs if n[0] in "Tmn"), key=lambda n: hs[n][0]):
    lo, hi, _ = hs[name]
    a, b = lo - R.BASE, hi - R.BASE
    try:
        assert stock[a:b] == built[a:b], "used by the build"
        R.strict(stock, hs, [name], sys.argv[1])
    except AssertionError as e:
        print(f"{name} {lo:#x} {hi - lo:5} B  no: {str(e)[:90]}")
        continue
    if runs and runs[-1][2] == lo:
        runs[-1][1:3] = [name, hi]
        continue
    runs.append([name, name, hi, lo])
for first, last, hi, lo in runs:
    total += hi - lo
    print(f"free {first} to {last}: {lo:#x} to {hi:#x}, {hi - lo} B")
print("together", total, "B")
