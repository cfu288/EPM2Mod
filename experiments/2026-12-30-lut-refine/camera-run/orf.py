"""Write a grid of flat patches as an E-PM2 RAW (from make_mock2.py of the film-portra experiment), and order the patches so
that neighbours have similar colours.

The file is the donor PB130001.ORF's header, whose personal fields are blank, and a newly encoded raw strip."""
import struct
from pathlib import Path
import numpy as np
import orfcodec

H, W, X0, Y0 = 3472, 4640, 16, 8
BLACK, UMAX = 255, 3790
WB = np.array([520 / 256, 1.0, 470 / 256])
WHITE = np.round(UMAX / WB).astype(int)
#: the lens correction crops this much of the frame (raw pixels from each edge): no patch there is read
CROP_Y, CROP_X = 96, 144


def hilbert(w, h):
    """Every cell (x, y) of a w x h grid along a generalised Hilbert curve (J. Cerveny's gilbert, BSD): each step is to a
    neighbour."""
    out, sgn = [], lambda v: (v > 0) - (v < 0)
    def go(x, y, ax, ay, bx, by):
        w, h = abs(ax + ay), abs(bx + by)
        dax, day, dbx, dby = sgn(ax), sgn(ay), sgn(bx), sgn(by)
        if h == 1 or w == 1:
            dx, dy, n = (dax, day, w) if h == 1 else (dbx, dby, h)
            for i in range(n): out.append((x + i * dx, y + i * dy))
            return
        ax2, ay2, bx2, by2 = int(ax / 2), int(ay / 2), int(bx / 2), int(by / 2)
        w2, h2 = abs(ax2 + ay2), abs(bx2 + by2)
        if 2 * w > 3 * h:
            if w2 % 2 and w > 2: ax2, ay2 = ax2 + dax, ay2 + day
            go(x, y, ax2, ay2, bx, by); go(x + ax2, y + ay2, ax - ax2, ay - ay2, bx, by)
        else:
            if h2 % 2 and h > 2: bx2, by2 = bx2 + dbx, by2 + dby
            go(x, y, bx2, by2, ax2, ay2); go(x + bx2, y + by2, ax, ay, bx - bx2, by - by2)
            go(x + (ax - dax) + (bx2 - dbx), y + (ay - day) + (by2 - dby), -bx2, -by2, -(ax - ax2), -(ay - ay2))
    go(0, 0, w, 0, 0, h)
    return out


def colour_order(lab, bits=6):
    """The order of the colours along a 3-D Hilbert curve through Lab (Skilling's transform)."""
    x = np.clip((lab - [0, -100, -100]) / [100, 200, 200] * (2 ** bits - 1), 0, 2 ** bits - 1).astype(int).T.copy()
    q = 1 << (bits - 1)
    while q > 1:
        p = q - 1
        for i in range(3):
            hit = (x[i] & q) > 0
            t = (x[0] ^ x[i]) & p
            x[0], x[i] = np.where(hit, x[0] ^ p, x[0] ^ t), np.where(hit, x[i], x[i] ^ t)
        q >>= 1
    for i in (1, 2): x[i] ^= x[i - 1]
    t, q = np.zeros_like(x[0]), 1 << (bits - 1)
    while q > 1:
        t = np.where((x[2] & q) > 0, t ^ (q - 1), t); q >>= 1
    x ^= t
    key = np.zeros(len(lab), np.int64)
    for b in range(bits - 1, -1, -1):
        for i in range(3): key = key << 1 | (x[i] >> b & 1)
    return np.argsort(key, kind="stable")


def cells(patch):
    """The grid: (rows, columns, marker cells, inner cells and border cells, both along the Hilbert curve), as (row, column)."""
    nr, nc = (H - Y0) // patch, (W - X0 - 16) // patch
    free = [(r, c) for c, r in hilbert(nc, nr) if r % 8 or c % 8]
    my, mx = -(-(CROP_Y - Y0) // patch), -(-(CROP_X - X0) // patch)
    inner = [(r, c) for r, c in free if my <= r < nr - my and mx <= c < nc - mx]
    markers = [(r, c) for r in range(0, nr, 8) for c in range(0, nc, 8)]
    return nr, nc, np.array(markers), np.array(inner), np.array(sorted(set(free) - set(inner)))


def write(path, donor, patch, pos, raw):
    """Write the patches (grid position, raw R G B above black) as a RAW file; the rest of the frame is black."""
    raw = np.asarray(raw, int)
    assert raw.min() >= 0 and (raw <= UMAX).all(), "a raw value outside the sensor's range"
    img = np.full((H, W), BLACK, np.int32)
    for (r, c), v in zip(pos, raw):
        b = img[Y0 + r * patch:Y0 + (r + 1) * patch, X0 + c * patch:X0 + (c + 1) * patch]
        b[0::2, 0::2], b[0::2, 1::2], b[1::2, 0::2], b[1::2, 1::2] = BLACK + v[0], BLACK + v[1], BLACK + v[1], BLACK + v[2]
    strip = orfcodec.encode(img)
    assert (orfcodec.decode(strip, H, W) == img).all(), "the strip does not decode to the picture"
    donor = Path(donor).read_bytes()
    at, end, tag = strip_of(donor)
    assert at + end == len(donor), "the donor's raw strip is not its last part"
    strip[:7] = np.frombuffer(donor[at:at + 7], np.uint8)
    head = bytearray(donor[:at]); head[tag:tag + 4] = struct.pack("<I", len(strip))
    Path(path).write_bytes(bytes(head) + strip.tobytes())


def strip_of(data):
    """The raw strip's offset and size, and where its size stands in the header."""
    ifd = struct.unpack_from("<I", data, 4)[0]; found = {}
    for i in range(struct.unpack_from("<H", data, ifd)[0]):
        tag, _, _, value = struct.unpack_from("<HHII", data, ifd + 2 + 12 * i); found[tag] = (value, ifd + 10 + 12 * i)
    return found[0x111][0], found[0x117][0], found[0x117][1]


def read_raw(path):
    """The sensor picture of an E-PM2 RAW file, black not subtracted."""
    data = Path(path).read_bytes(); at, size, _ = strip_of(data)
    return orfcodec.decode(np.frombuffer(data[at:at + size], np.uint8), H, W)


def scene_stats(raw):
    """Cross Process's scene statistics: the six hue bins' shares, and whether its scene-adaptive stage would stay idle."""
    u = raw * WB; o = np.argsort(-u, 1); s = np.take_along_axis(u, o, 1); bins = np.zeros(6)
    sec = np.array([[-1, 3, 5], [3, -1, 4], [5, 4, -1]])
    np.add.at(bins, o[:, 0], s[:, 0] - s[:, 1]); np.add.at(bins, sec[o[:, 0], o[:, 1]], s[:, 1] - s[:, 2])
    return bins / bins.sum(), int(np.argmax(bins)) not in (2, 4)
