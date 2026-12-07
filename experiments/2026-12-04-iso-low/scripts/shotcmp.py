"""Compare the screenshots of two folders by name: equal, or the box that holds every differing pixel. Research code.

    uv run python experiments/2026-12-04-iso-low/scripts/shotcmp.py FOLDER_A FOLDER_B
"""
import os
import struct
import sys
import zlib


def rd(p):
    b, i, dat = open(p, "rb").read(), 8, b""
    while i < len(b):
        n, t = struct.unpack(">I4s", b[i:i + 8])
        d = b[i + 8:i + 8 + n]
        i += 12 + n
        if t == b"IHDR":
            w, h = struct.unpack(">II", d[:8])
        if t == b"IDAT":
            dat += d
    raw = zlib.decompress(dat)
    return w, [raw[y * (w * 3 + 1) + 1:(y + 1) * (w * 3 + 1)] for y in range(h)]


a, b = sys.argv[1:3]
for name in sorted(os.listdir(a)):
    (w, ra), (_, rb) = rd(os.path.join(a, name)), rd(os.path.join(b, name))
    pts = [(x, y) for y in range(len(ra)) if ra[y] != rb[y] for x in range(w) if ra[y][3 * x:3 * x + 3] != rb[y][3 * x:3 * x + 3]]
    if pts:
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        print("%-26s %5d pixels differ, all in x %d-%d, y %d-%d" % (name, len(pts), min(xs), max(xs), min(ys), max(ys)))
    else:
        print("%-26s equal" % name)
