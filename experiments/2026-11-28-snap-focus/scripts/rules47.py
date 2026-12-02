"""The mode controller's rules of one setting (design.md section 5.11). Research code.

    uv run python experiments/2026-11-28-snap-focus/scripts/rules47.py [SETTING] [CODE ...]

The rule index 0x7E825DA8 has 92 records {u16 setting, u16 2000, u32 rules, u32 count, 0, 0}. A rule is 16 B
{u32 conditions, u32 n, u32 map, u32 pairs}: n conditions {u16 setting, u16 value, 0, 0} and a map of pairs
{u16 value, u16 result}; result 2000 hides the value. For each rule: its conditions, the values it changes, and how
it treats each CODE (missing = not in the map).
"""
import struct
import sys

sys.path.insert(0, "tools")
import oetool  # noqa: E402

BASE = 0x7E421020
b = oetool.parse(open("firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN", "rb").read())[0][0]["payload"]


def r(a, n):
    return b[a - BASE:a - BASE + n]


setting = int(sys.argv[1]) if len(sys.argv) > 1 else 47
codes = [int(c) for c in sys.argv[2:]] or [88, 621, 2319]
for i in range(92):
    s, _, rules, count = struct.unpack("<HHII", r(0x7E825DA8 + 20 * i, 12))
    if s != setting:
        continue
    print("setting %d: %d rules at 0x%08X" % (s, count, rules))
    for k in range(count):
        c, n, m, p = struct.unpack("<IIII", r(rules + 16 * k, 16))
        cond = [struct.unpack("<HH", r(c + 8 * j, 4)) for j in range(n)]
        mp = struct.unpack("<%dH" % (2 * p), r(m, 4 * p))
        pairs = dict(zip(mp[0::2], mp[1::2]))
        changed = {v: t for v, t in pairs.items() if t != v}
        how = ", ".join("%d: %s" % (x, pairs.get(x, "missing")) for x in codes)
        print("  rule %2d when %s: map 0x%08X; %s | changes %s" % (
            k, " and ".join("setting %d = %d" % cv for cv in cond), m, how, changed))
