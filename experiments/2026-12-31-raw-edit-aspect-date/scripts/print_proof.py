"""Show that no print screen of the camera reaches the commands CustomPrint n13 to n25, whose bytes the probe uses.

    uv run python experiments/2026-12-31-raw-edit-aspect-date/scripts/print_proof.py WORK

It reads Olympus's firmware: who can enter the bytes, who reads the table that names them, and which functions the commands call
that other code calls too. Those functions do the printing, and they stay as they are.
"""

import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "gen"), str(ROOT / "gen" / "card-runner")]
import common as C  # noqa: E402
import mkspec as R  # noqa: E402

FIRST, LAST = "n13", "n25"
stock = bytes(C.image([])[0])
hs = R.handlers(stock)
names = R.run_of(hs, FIRST, last=LAST)
lo, hi = R.strict(stock, hs, names, sys.argv[1])  # raises when anything but the table words names the run
print(f"{len(names)} commands, {lo:#x} to {hi:#x}: only their own words of the command table name them, and no call or branch enters")

print("\nwho names the command table (its start, or any address in it):")
end = R.SDK_TABLE + 12 * R.SDK_N
for at in range(len(stock) - 3):
    (word,) = struct.unpack_from("<I", stock, at)
    if R.SDK_TABLE <= word < end or R.SDK_TABLE <= word - 0x40000000 < end:
        print(f"  the word at {C.BASE + at:#x} is {word:#x}, {(word - R.SDK_TABLE) % 12} bytes into an entry")

lines = (ROOT / "build" / "map" / "linear.txt").read_text()
calls = [(int(a, 16), int(t, 16)) for a, t in re.findall(r"^\s*([0-9a-f]+):\t[^\t]*\tcalls?\t0x([0-9a-f]+)", lines, re.M)]
api = sorted({t for a, t in calls if lo <= a < hi and not lo <= t < hi})
handler_bytes = [(a, b) for a, b, _ in hs.values()]
print("\nfunctions that these commands call, and calls to them from code that is no command:")
for t in api:
    other = [a for a, x in calls if x == t and not any(p <= a < q for p, q in handler_bytes)]
    print(f"  {t:#x}: {len(other)} calls", " ".join(hex(a) for a in other[:4]))
