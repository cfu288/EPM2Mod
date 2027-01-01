"""The color table of an edit on top of Natural's regions, as gen/raw-edit-colors/table.s builds it.

    from arcs import table
    data, way, why = table(values, base)    # base: Natural's table (3,028 bytes), or None when the picture has no regions of its own

Of each group of six regions the camera takes only the first one that a color is in, and it adds the two groups. Natural's regions
go into the first group and the edit into the second. A region has one sign for each of hue, saturation and lightness, so the edit is
cut into arcs of the hue circle in which no sign changes. All numbers are whole, as in the firmware code. A point is 11.25 degrees of
hue, 0 to 31. NOTES.md, section 8, has the reasons and the measures.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / "2026-12-30-raw-edit-hsl" / "scripts")
)
import hsl  # noqa: E402

T = hsl.T
SPLIT = np.rint(6 * hsl.weights()).astype(
    int
)  # 16 nodes x 8 colors: the share of each color, in sixths
AMP = (
    (1820, 256, 120),
    (-1820, -512, -120),
)  # the most of each for the pluses and the minuses, in the table's units
LONGEST = (
    12  # points of an arc: with 2 more on each side it has the 16 points of a region
)
BORDER, STEEP = (
    800,
    47,
)  # |hue| x |lightness| of a border of 6 codes; a hue shift that ends faster than colors can turn
OWN = (
    13,
    20,
)  # points 13 to 20 (146.25 to 225 degrees) hold Natural's region 9 (147.4 to 216.4 degrees)
KEPT, FIRST, NO_BASE, OFF = 1, 2, 3, 4  # the ways
MANY, EDGE, RING = (
    1,
    2,
    3,
)  # why not: too many arcs, a border, or each arc has to come behind the one before it
NATURAL_MASK = 0x38F  # Muted has all of them but region 3


def points(values):
    """32 points x (hue, saturation, lightness), -84 to 84. Where the sign changes, the smaller one of the two points there becomes 0."""
    node = SPLIT @ np.asarray(values, int)
    raw = np.empty((32, 3), int)
    raw[::2], raw[1::2] = 2 * node, node + np.roll(node, -1, 0)
    out = [raw[30].copy()]
    for k in range(31, 31 + 36):  # once around, with two points before and four behind
        out.append(raw[k % 32].copy())
        for axis in range(3):
            before, now = out[-2][axis], out[-1][axis]
            if now * (before + now) <= 0:
                out[-1][axis] = 0
            elif before * (before + now) <= 0:
                out[-2][axis] = 0
    return np.array(out[2:34])


def arcs(v):
    """[(first point, points)] of the arcs in which no sign changes. An arc begins and ends at zeros, or goes on in the next arc."""
    zero = ~v.any(1)
    start = int(np.argmax(zero))
    out, h, end = [], start, start + 32
    while h < end:
        if not v[h % 32].any() and not v[(h + 1) % 32].any():
            h += 1
            continue
        first, sign = h, np.sign(v[h % 32])
        while h < end and h - first < LONGEST:
            new = np.sign(v[(h + 1) % 32])
            if (sign * new < 0).any():
                break
            sign, h = np.where(sign, sign, new), h + 1
            if not new.any():
                break
        out.append((first % 32, h - first))
    return out


def side(v, c):
    """1 when colors at the cut c turn upward to a point with lightness, -1 when they turn downward to one, else 0. The lightness of a
    region reads the hue that its hue shift gives, up to 20 degrees (2 points) away."""
    way = int(np.sign(v[c % 32, 0]))
    return way if way and v[np.arange(c, c + 3 * way, way) % 32, 2].any() else 0


def misfit(v, cut, room):
    """0, or why the edit cannot stand next to Natural's regions. A border: at the end of an arc colors turn past it to a lightness of
    the other sign, or the hue shift ends there so fast that colors turn past it."""
    if len(cut) > room:
        return MANY
    for first, n in cut:
        light = v[np.arange(first, first + n + 1) % 32, 2]
        for c, way in ((first, -1), (first + n, 1)):
            near, at, *far = (v[(c + k * way) % 32] for k in (-1, 0, 1, 2))
            if any(
                at[0] * way * abs(f[2]) > BORDER and (f[2] * light < 0).any()
                for f in far
            ):
                return EDGE
            if (
                not at[0]
                and near[0] * way > STEEP
                and near[0] * way * abs(at[2]) > BORDER
            ):
                return EDGE
    return RING if cut and all(side(v, first) < 0 for first, _ in cut) else 0


def region(v, first, n, before, behind):
    """The region of an arc that goes on for `before` and `behind` points into its neighbors."""
    at = np.arange(first - before, first - before + 17) % 32
    slot, eff = {}, []
    for axis, curve in enumerate((1, 0, 6)):
        inside = v[np.arange(first, first + n + 1) % 32, axis]
        around = (
            inside
            if inside.any()
            else v[
                np.array([first - 2, first - 1, first + n + 1, first + n + 2]) % 32,
                axis,
            ]
        )
        minus = int((around < 0).any())
        level = (np.maximum(-v[at, axis] if minus else v[at, axis], 0) * 192 + 128) >> 8
        slot[curve] = T.points(level)
        eff.append(AMP[minus][axis])
    slot |= {
        4: T.points(hsl.H_CHROMA),
        3: T.points(hsl.S_CHROMA),
        2: T.points(hsl.L_CHROMA),
    }
    hue = ((first - before) % 32 * 1024, min((n + before + behind) * 1024, 16383))
    return T.Rec(
        hue=hue, dh=eff[0], ds=eff[1], dl=eff[2], slot=slot, msov={"hue": (128, 13)}
    )


def regions(v, cut):
    """The regions in the order of their places."""
    turned = next((i for i, (first, _) in enumerate(cut) if side(v, first) >= 0), 0)
    cut = cut[turned:] + cut[:turned]
    out, run = [], []
    for i, (first, n) in enumerate(cut):
        (a, m), (b, k) = cut[i - 1], cut[(i + 1) % len(cut)]
        up = (
            side(v, first + n) > 0
        )  # two points, or one if the neighbor has one and the arc behind it comes later
        behind = up * (1 + (k > 1 or side(v, b + k) > 0))
        before = (side(v, first) < 0) * (1 + (m > 1 or side(v, a) < 0))
        run.insert(0, region(v, first, n, before, behind))
        if (
            not up
        ):  # where colors turn upward past the end of an arc, the next arc comes first
            out, run = out + run, []
    return out + run


def copied(out, base, i, j):
    """Region i of the base becomes region j."""
    at = lambda i, off, size, more: (
        off + size * i if i < 6 else off + more + size * (i - 6)
    )  # noqa: E731
    for off, size, more in (
        (0, 28, 168),
        (336, 64, 1344),
        (720, 64, 1344),
        (1104, 32, 1344),
        (1296, 32, 1344),
        (1488, 32, 1344),
    ):
        a, b = at(i, off, size, more), at(j, off, size, more)
        out[b : b + size] = base[a : a + size]


def table(values, base=None):
    """The 3,028 bytes, the way and the reason."""
    v = points(values)
    cut = arcs(v)
    way = NO_BASE if base is None else FIRST if v[OWN[0] : OWN[1]].any() else KEPT
    why = misfit(v, cut, 6 - (way == KEPT))
    if why:
        pluses, minuses = hsl.records(
            np.zeros((8, 3))
        )  # one region for all pluses and one for all minuses
        for r, sign in ((pluses, 1), (minuses, -1)):
            level = (np.maximum(sign * v[::2], 0) * 192 + 128) >> 8
            for axis, curve in enumerate((1, 0, 6)):
                r.curves[curve] = hsl.closed(level[:, axis])
        return T.encode([pluses, *[None] * 5, minuses], 0x41), OFF, why
    recs = regions(v, cut)
    mask = ((1 << len(recs)) - 1) << 6
    out = bytearray(T.encode([None] * 6 + recs, 0))
    if way == KEPT:
        for i, j in (
            (0, 0),
            (1, 1),
            (2, 2),
            (3, 3),
            (8, 4),
            (7, 5),
            (9, 6 + len(recs)),
        ):
            copied(out, base, i, j)
        mask |= 0x3F | 0x40 << len(recs)
    if way == FIRST:
        for i, j in ((9, 0), (0, 1), (1, 2), (2, 3), (3, 4), (8, 5)):
            copied(out, base, i, j)
        mask |= 0x3F
    if way in (KEPT, FIRST) and not base[T.MASK_AT] & 8:
        mask &= ~(8 if way == KEPT else 16)
    out[T.MASK_AT : T.MASK_AT + 2] = mask.to_bytes(2, "little")
    return bytes(out), way, why
