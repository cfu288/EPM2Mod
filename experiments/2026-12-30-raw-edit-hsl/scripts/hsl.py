"""The HSL edit of a RAW Data Edit slot as two records of the 12-region table, and a model of the stage.

    uv run python experiments/2026-12-30-raw-edit-hsl/scripts/hsl.py    the self-check and the gradient tables of NOTES.md

Research code. The rules of `stage` are fitted to camera JPEGs (NOTES.md section 4, PROBE-2.md). Colors are 8-bit YCbCr codes.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "2026-11-20-twelve-region" / "scripts"))
import tables as T  # noqa: E402

NAMES = ("red", "orange", "yellow", "green", "aqua", "blue", "purple", "magenta")
NODES = ((5,), (6,), (7, 8), (10,), (13,), (15, 16), (17,), (18,))  # the 22.5-degree nodes where a color has full weight
STEPS = 5
LEVEL = 538  # a curve level for 1/6 of a step, times 256: the full level 63 at STEPS; the feature has 7 steps and 384
# the most of each, for the pluses and for the minuses: degrees; 1/4 codes of chroma at chroma 128; 1/4 codes of luma
H, S, L = (20.0, 20.0), (256, 512), (120, 120)
KC, KY = 4.0, 4.0  # units of the chroma and luma windows for one 8-bit code


def weights(nodes=NODES):
    """16 x colors: the share of each color at each node. Two neighbors share the nodes between them."""
    w = np.zeros((16, len(nodes)))
    ring = [(n, c) for c, ns in enumerate(nodes) for n in ns]
    for (a, ca), (b, cb) in zip(ring, ring[1:] + [(ring[0][0] + 16, ring[0][1])]):
        for n in range(a, b):
            w[n % 16, ca] += (b - n) / (b - a)
            w[n % 16, cb] += (n - a) / (b - a)
    return w


def closed(v):
    """The 16 points of a curve that goes back to its first value."""
    return T.points([*v, v[0]])


S_CHROMA = [min(8 * i, 63) for i in range(17)]  # full at chroma 512, 128 codes
H_CHROMA = [0, 32] + [63] * 15  # full at chroma 128, 32 codes
L_CHROMA = [0, 21, 42] + [63] * 14  # full at chroma 192, 48 codes


def signed_record(values):
    """The other encoding: one record for both signs, with levels of -63 to 63 (U: whether the camera reads them so)."""
    node = np.rint(6 * weights()) @ np.asarray(values)
    lev = (node.astype(int) * LEVEL + 128) >> 8
    lev[:, 1] = np.where(lev[:, 1] > 0, lev[:, 1] >> 1, lev[:, 1])  # the effect is that of the minuses, twice the pluses'
    slot = {k: T.points([*(v % 256), v[0] % 256], [*np.diff(v), v[0] - v[-1]]) for k, v in zip((1, 0, 6), lev.T)}
    slot |= {4: T.points(H_CHROMA), 3: T.points(S_CHROMA), 2: T.points(L_CHROMA)}
    return T.Rec(dh=H[0] * T.DEG, ds=S[1], dl=L[0], slot=slot, msov={"hue": (128, 14)})


def edited_table(base: bytes, values, signed=False) -> bytes:
    """The table of raw-edit-probe-2: one record in each group and none of the base's, or one signed record in the second group
    behind the base's first group."""
    recs = [None] * 12
    if signed:
        recs[6] = signed_record(values)
    else:
        recs[0], recs[6] = records(values)
    new, out = T.encode(recs, 0), bytearray(base)
    for i in (i for i, r in enumerate(recs) if r):
        g, j = divmod(i, 6)
        a = T.GROUP[g]
        for at, n in ((28 * i, 28), *((a[k] + 64 * j, 64) for k in (0, 1)), *((a[k] + 32 * j, 32) for k in (2, 3, 4))):
            out[at : at + n] = new[at : at + n]
    mask = int.from_bytes(base[T.MASK_AT : T.MASK_AT + 2], "little") & 0x3F | 0x40 if signed else 0x41
    out[T.MASK_AT : T.MASK_AT + 4] = mask.to_bytes(4, "little")
    return bytes(out)


def records(values, amp=(H, S, L), nodes=NODES):
    """values: colors x (hue, saturation, luminance), -STEPS to STEPS. -> the record of the pluses and that of the minuses."""
    node = np.rint(6 * weights(nodes)) @ np.asarray(values)  # -30 to 30, as the firmware code has it
    out = []
    for k, sign in enumerate((1, -1)):
        lev = (np.maximum(sign * node, 0).astype(int) * LEVEL + 128) >> 8  # 0 to 63
        slot = {1: closed(lev[:, 0]), 0: closed(lev[:, 1]), 6: closed(lev[:, 2])}
        slot |= {4: T.points(H_CHROMA), 3: T.points(S_CHROMA), 2: T.points(L_CHROMA)}
        out.append(T.Rec(dh=sign * amp[0][k] * T.DEG, ds=sign * amp[1][k], dl=sign * amp[2][k], slot=slot, msov={"hue": (128, 14)}))
    return out


def per_color(values, shape, amp=(H, S, L), centers=None, half=None):
    """The other layouts: one record for each color, with `shape` over its hue window."""
    c = np.array(centers)
    lo, hi = (np.roll(c, 1) - 360 * (np.arange(len(c)) == 0)), (np.roll(c, -1) + 360 * (np.arange(len(c)) == len(c) - 1))
    if half:  # windows that end midway to the neighbor
        lo, hi = (lo + c) / 2, (hi + c) / 2
    out = []
    for i, v in enumerate(np.asarray(values, float) / STEPS):
        if shape == "tent":
            p = np.linspace(lo[i], hi[i], 17)
            lev = [round(63 * x) for x in np.minimum((p - lo[i]) / (c[i] - lo[i]), (hi[i] - p) / (hi[i] - c[i])).clip(0, 1)]
        else:
            lev = {"flat": T.FLAT, "trapezoid": T.TRAP}[shape]
        hue = T.points(lev)
        at = [a[int(x < 0)] for a, x in zip(amp, v)]
        slot = {0: hue, 1: hue, 6: hue, 4: T.points(H_CHROMA), 3: T.points(S_CHROMA), 2: T.points(L_CHROMA)}
        out.append(T.Rec(hue=T.hue_win(lo[i], hi[i]), dh=v[0] * at[0] * T.DEG, ds=v[1] * at[1], dl=v[2] * at[2], slot=slot))
    return out


def decoded(recs):
    """The records as the stage gets them: through the table's bytes."""
    recs = [recs[0], *[None] * 5, recs[1], *[None] * 5] if len(recs) == 2 else [*recs, *[None] * (12 - len(recs))]
    return T.decode(T.encode(recs, sum(1 << i for i, r in enumerate(recs) if r)))


def _curve(points, p):
    """The weight at window position p (0 to 256), or 0 outside the window."""
    i = np.clip(p // 16, 0, 15).astype(int)
    return np.where((p >= 0) & (p < 256), points[i, 0] + points[i, 1] * (p - 16 * i) / 16, 0) / 64


def stage(table, y, cb, cr, whole=True, levels="signed", every=False):
    """The 12-region stage. All records read the input color; a record's lightness reads the hue that it shifted. Records 0 to 5
    are one group and 6 to 11 the other: a color takes only the first record of a group that it is in, and the two add up.

    whole: the position in a window is a whole number, 0 to 255 (the bad case; not measured). False: it is exact.
    levels: how the hardware reads a curve level of 128 to 255: "signed", "unsigned" or "zero" (not measured).
    every: all records add up, as this model had it before the camera run of 2026-12-30.
    """
    chroma, hue = np.hypot(cb, cr), np.degrees(np.arctan2(cr, cb)) + 0.13
    dh = ds = dl = 0.0
    taken = np.zeros((2, *np.shape(chroma)), bool)
    for i, r in enumerate(table["recs"]):
        if not table["mask"] >> i & 1:
            continue
        (hw, cw, lw), ms, c = r["win"], r["ms"], r["curves"].copy()
        high = c[..., 0] > 127
        c[..., 0] -= {"signed": 256 * high, "unsigned": 0, "zero": c[..., 0] * high}[levels]

        def at(v, w, k, turn=None):
            d = v - w[0] if turn is None else np.mod(np.floor(v) - w[0], turn)
            p = d * ms[k][0] / 2.0 ** ms[k][1]
            return np.where((d >= 0) & ((d <= w[1]) | (w[1] == 0)), np.floor(p) if whole else p, -1)

        around = lambda a: at(a * T.DEG, hw, 0, T.HUE_TURN)  # noqa: E731
        pc, py = at(chroma * KC, cw, 1), at(y * KY, lw, 2)
        inside = (around(hue) >= 0) & (pc >= 0) & (py >= 0)
        wy = _curve(c[5], py) * (inside & ~taken[i // 6] | every)
        taken[i // 6] |= inside
        turn = _curve(c[1], around(hue)) * _curve(c[4], pc) * wy * r["eff"][0] / T.DEG
        dh = dh + turn
        ds = ds + _curve(c[0], around(hue)) * _curve(c[3], pc) * wy * r["eff"][1] / 4
        dl = dl + _curve(c[6], around(hue + turn)) * _curve(c[2], pc) * wy * r["eff"][2] / 4
    c2, a = np.maximum(chroma + ds, 0), np.radians(hue - 0.13 + dh)
    return y + dl, c2 * np.cos(a), c2 * np.sin(a)


def ycc(rgb):
    m = np.array([[0.299, 0.587, 0.114], [-0.168736, -0.331264, 0.5], [0.5, -0.418688, -0.081312]])
    return tuple(m @ np.asarray(rgb, float))


def path(*rgb, n=256):
    """A gradient through RGB colors."""
    p = np.linspace(0, len(rgb) - 1, n)
    return ycc([np.interp(p, range(len(rgb)), [c[k] for c in rgb]) for k in range(3)])


def wheel(c, y=128):
    a = np.linspace(0, 2 * np.pi, int(2 * np.pi * c) + 1)  # one code between neighbors
    return np.full(a.shape, float(y)), c * np.cos(a), c * np.sin(a)


def growth(table, color, whole=True):
    """The largest step between neighbors after the edit, in codes. The input steps are 1 code or less."""
    return float(np.max(np.sqrt(sum(np.diff(x) ** 2 for x in stage(table, *color, whole)))))


PATHS = {
    "sky": ((40, 90, 180), (120, 170, 220), (225, 235, 245)),
    "sunset": ((30, 50, 110), (150, 120, 150), (240, 150, 90), (250, 220, 150)),
    "skin": ((90, 50, 35), (200, 140, 110), (250, 215, 195)),
    "leaves": ((40, 60, 20), (110, 140, 50), (200, 210, 120)),
}
SCENES = {"wheel 100": wheel(100), "wheel 40": wheel(40), **{name: path(*stops) for name, stops in PATHS.items()}}
SIX = (((5,), (8,), (10,), (13,), (16,), (18,)))
EIGHT_AT, SIX_AT = (112.5, 135, 168.75, 225, 292.5, 348.75, 382.5, 405), (112.5, 180, 225, 292.5, 360, 405)


def main():
    zero = decoded(records(np.zeros((8, 3))))
    color = wheel(60)
    assert all(np.allclose(a, b) for a, b in zip(stage(zero, *color), color))  # values of 0 change nothing
    assert np.allclose(weights().sum(1), 1) and np.allclose(weights(SIX).sum(1), 1)
    grey = (np.arange(0, 256.0), np.zeros(256), np.zeros(256))
    assert all(np.allclose(a, b) for a, b in zip(stage(decoded(records(np.full((8, 3), 5))), *grey), grey))  # greys stay
    all_up = stage(decoded(records([[0, 0, 5]] * 8)), *wheel(60))[0]
    assert np.ptp(all_up) < 1.5  # equal values give an equal change all around the wheel, also where it closes
    grey_out = stage(decoded(records([[0, -5, 0]] * 8)), *wheel(100))
    print("saturation -5 of all colors leaves chroma %.1f of 100" % np.hypot(*grey_out[1:]).max())

    def patterns(n):
        for axis, name in enumerate("HSL"):
            for what, v in (("one", [5] + [0] * (n - 1)), ("one", [-5] + [0] * (n - 1)), ("turns", [5, -5] * (n // 2))):
                for k in range(n if what == "one" else 2):
                    out = np.zeros((n, 3))
                    out[:, axis] = np.roll(v, k)
                    yield name, what, out

    print("\nlargest step after the edit between input steps of 1 code or less, in codes")
    print("one = one color at +5 or -5; turns = +5, -5, +5 ...; exact = the window position is not rounded")
    layouts = {
        "8 hard regions": lambda v: per_color(v, "flat", centers=EIGHT_AT, half=1),
        "8 stock-shaped regions": lambda v: per_color(v, "trapezoid", centers=EIGHT_AT, half=1),
        "8 overlapping tents": lambda v: per_color(v, "tent", centers=EIGHT_AT),
        "2 records, 8 colors": records,
        "6 overlapping tents": lambda v: per_color(v, "tent", centers=SIX_AT),
        "2 records, 6 colors": lambda v: records(v, nodes=SIX),
    }
    print("%-32s" % "", "  ".join("%-9s" % s for s in SCENES))
    for name, make in layouts.items():
        n = 6 if "6" in name else 8
        for what in ("one", "turns"):
            for axis in "HSL":
                tabs = [decoded(make(v)) for a, w, v in patterns(n) if (a, w) == (axis, what)]
                got = ["%4.1f (%.1f)" % tuple(max(growth(t, c, whole) for t in tabs) for whole in (True, False)) for c in SCENES.values()]
                print("%-24s %-5s %s" % (name, what, axis), "  ".join("%-9s" % g for g in got))
    print("%-32s" % "no edit", "  ".join("%4.1f     " % growth(zero, c) for c in SCENES.values()))
    rng = np.random.default_rng(0)
    tabs = [decoded(records(rng.integers(-5, 6, (8, 3)))) for _ in range(300)]
    for name, whole in (("whole", True), ("exact", False)):
        got = np.array([[growth(t, c, whole) for t in tabs] for c in SCENES.values()])
        print("300 random edits, %s: median %s, most %s" % (name, np.median(got, 1).round(1), got.max(1).round(1)))
    print("\nhow far a hue edit can go before two hues change places (one color)")
    for top in (10, 15, 20, 22, 25, 30, 40):
        a = np.linspace(0, 360, 361)
        worst = 9.0
        for k in range(8):
            v = np.zeros((8, 3))
            v[k, 0] = 5
            for sign in (1, -1):
                color = np.full(a.shape, 128.0), 100 * np.cos(np.radians(a)), 100 * np.sin(np.radians(a))
                _, cb, cr = stage(decoded(records(sign * v, ((top, top), S, L))), *color, False)
                worst = min(worst, np.min(np.diff(np.unwrap(np.arctan2(cr, cb))) / np.radians(1)))
        print("  %d degrees: smallest hue slope %.2f" % (top, worst))
    print("\nsmallest change of one step, codes at chroma 40 and 100:")
    for axis, name in enumerate("HSL"):
        for c in (40, 100):
            color, v = wheel(c), np.zeros((8, 3))
            v[:, axis] = 1
            moved = [np.sqrt(sum((a - b) ** 2 for a, b in zip(stage(decoded(records(k * v)), *color), color))).mean() for k in (1, -1)]
            print("  %s chroma %d: +1 %.1f, -1 %.1f" % (name, c, *moved))


if __name__ == "__main__":
    main()
