"""Read the patches of a developed RAW, at the places where the camera's lens correction puts them.

The correction comes from the RAW's header, which all RAWs of this run share, so one map fits every picture (0.2 to 0.4 px, measured by
geometry.py). testraw's registration cannot place the coverage RAWs: their neighbours look alike, and it was up to 10 px off in the corners."""
import io, json
from pathlib import Path
import numpy as np
from PIL import Image
from epm2mod import testraw

#: half the window (px)
WIN = 6
from lens_map import MAP


def forward(p, x, y):
    """Where the uncorrected place (x, y) lies in the JPEG: a radial polynomial around a centre, with a scale and a shift for each axis."""
    cx, cy, sx, sy, k1, k2, k3, tx, ty = p; w, h = testraw.JW / 2, testraw.JH / 2
    u, v = (x - w - cx) / 2880, (y - h - cy) / 2880; r = u * u + v * v; f = 1 + r * (k1 + r * (k2 + r * k3))
    return w + cx + tx + 2880 * u * f * (1 + sx), h + cy + ty + 2880 * v * f * (1 + sy)


def nominal(L):
    """The patches' centres before the lens correction."""
    return L.x0 - testraw.OX + (L.pos[:, 1] + .5) * L.patch - .5, L.y0 - testraw.OY + (L.pos[:, 0] + .5) * L.patch - .5


def layout_of(path):
    """The layout of a kit's .npz or of data/films/pb130001-layout.json."""
    path = Path(path)
    if path.suffix == ".json": return testraw.load_layout(path)
    d = np.load(path)
    return testraw.Layout(d["pos"], d["raw_rgb"].astype(float), d["kind"], np.arange(len(d["pos"])), int(d["P"]), int(d["X0"]), int(d["Y0"]), int(d["NC"]), int(d["NR"]), d["WB"], d["M"])


def read(jpeg, layout, win=WIN, mode="RGB", shrink=1):
    """Each patch's median colour (NaN: not in the picture), and the spread of its window (90 % minus 10 %, largest channel).

    ``mode`` YCbCr gives what the JPEG holds, before RGB clips it. ``shrink`` 4 decodes a quarter of the size: fast, for a check."""
    im = Image.open(io.BytesIO(jpeg))
    if im.size != (testraw.JW, testraw.JH): raise ValueError(f"the JPEG is {im.size[0]} x {im.size[1]}, not the Large size")
    im.draft(mode, (testraw.JW // shrink, testraw.JH // shrink)); a = np.asarray(im if im.mode == mode else im.convert(mode))
    x, y = (np.round((v + .5) / shrink - .5).astype(int) for v in forward(MAP, *nominal(layout))); win = max(win // shrink, 1); h, w = a.shape[:2]
    ok = (x >= win) & (y >= win) & (x + win <= w) & (y + win <= h); k = np.arange(-win, win)
    c = a[(y[ok, None, None] + k[None, :, None]), (x[ok, None, None] + k[None, None, :])].reshape(ok.sum(), -1, 3)
    med, spread = np.full((len(x), 3), np.nan), np.full(len(x), np.nan)
    med[ok] = np.median(c, 1); q = np.percentile(c, (10, 90), axis=1); spread[ok] = (q[1] - q[0]).max(1); return med, spread
