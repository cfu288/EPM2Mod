"""The coverage RAWs: flat patches, other colours in every RAW, the same anchors in all.

    python cover.py KIT DONOR FIRST LAST PATCH     writes KIT/cover-NN.ORF and KIT/cover-NN.npz (its layout)

Half of the free patches spread evenly over the white-balanced sensor range in steps of equal visible size (Natural's
lightness), by one low-discrepancy sequence that goes on from RAW to RAW. The other half goes in equal parts to clipping, the
sign change after the colour matrix, the chroma limit, dark saturated colours, and the borders of the six-axis sectors.
Kinds in the layout: 20 marker, 21 even, 22 clip, 23 sign, 24 chroma limit, 25 dark, 26 sector, 27 anchor, 28 anchor again
at a random place (its neighbours differ: this measures bleed), 29 border (not read)."""
import json, sys
from pathlib import Path
import numpy as np
from epm2mod import container, lutcheck, lutfit as lf
import orf

ROOT = Path(__file__).resolve().parents[3]
PATCH, SEED = 80, 20261231      # PATCH: set from the command line
MODEL = json.loads((ROOT / "data/films/lut-model.json").read_text())
FW = lf.firmware_tables(container.parse(next((ROOT / "firmware/stock/E-PM2").glob("*1600*")).read_bytes()).blocks[0].payload)
M = lf.load_model(MODEL, FW)
P = np.array([lf.rint(v * 128) for v in lf.M5300]) / 128
ID = np.arange(1024.0)


def natural(u):
    """The model's RGB of white-balanced sensor values, neutral settings, before the chroma curves; not clipped."""
    return np.stack(lf.render_pre(M, [ID] * 3, 1.0, [0] * 6, [0] * 6, P, *u.T), 1)
lab = lambda u: lutcheck._lab(np.clip(natural(u), 0, 255))

_x = np.linspace(0, orf.UMAX, 4000)
_t = .85 * lab(np.repeat(_x[:, None], 3, 1))[:, 0]
_t = np.maximum.accumulate((_t - _t[0]) / (_t[-1] - _t[0]) * .85 + .15 * _x / orf.UMAX)
even = lambda t: np.interp(t, _t, _x)                       # 0..1 in equal visible steps -> sensor value


def sequence(start, n, dims=3):
    """Points start .. start + n of the R_d low-discrepancy sequence (M. Roberts)."""
    g = 2.0
    for _ in range(40): g = (1 + g) ** (1 / (dims + 1))
    return (.5 + np.arange(start + 1, start + n + 1)[:, None] * g ** -np.arange(1, dims + 1)) % 1


def special(kind, n, rng):
    """n colours near one limit of the camera's colour stages."""
    out, m = [], P.reshape(3, 3)
    while sum(map(len, out)) < n:
        u = even(rng.random((40000, 3)))
        if kind == 22:                                      # one or two channels at 90 to 100 % of the sensor's range
            hit = rng.random(u.shape) < .45; hit[hit.all(1), 0] = False
            u = np.where(hit, orf.UMAX * rng.uniform(.9, 1, u.shape), u)[hit.any(1)]
        elif kind == 23:                                    # a channel after the matrix within 1.5 % of zero
            k = rng.integers(0, 3, len(u)); r = np.arange(len(u)); eps = rng.uniform(-.015, .015, len(u)) * orf.UMAX
            rest = (u * m[k]).sum(1) - u[r, k] * m[k, k]; u[r, k] = (eps - rest) / m[k, k]
        elif kind == 24:                                    # Cb or Cr within reach of the limit at the saturations fitted
            v = natural(u); y = v @ [.299, .587, .114]
            c = np.maximum(abs(v[:, 2] - y) * .564, abs(v[:, 0] - y) * .713); u = u[c > 75]
        elif kind == 25:
            c = lab(u); u = u[(c[:, 0] < 30) & (np.hypot(c[:, 1], c[:, 2]) > 20)]
        else:                                               # two channels after the matrix within 3 % of each other
            v = u @ m.T; i = rng.integers(0, 3, len(u)); j = (i + rng.integers(1, 3, len(u))) % 3; r = np.arange(len(u))
            v[r, j] = v[r, i] * (1 + rng.uniform(-.03, .03, len(u))); u = v @ np.linalg.inv(m).T
        out.append(u[((u >= 0) & (u <= orf.UMAX)).all(1)][: n // 4 + 1])
    return np.concatenate(out)[:n]


def anchors():
    """The 300 colours in every RAW: 240 of PB130001's (raw values and their patch there) and 60 grays."""
    d = json.loads((ROOT / "data/films/pb130001-layout.json").read_text()); rng = np.random.default_rng(SEED)
    raw, kind, pos, model = (np.array(d[k]) for k in ("raw_rgb", "kind", "pos", "model"))
    ok = model[(pos[model] >= [3, 4]).all(1) & (pos[model] < [69, 92]).all(1)]
    pick = np.concatenate([rng.permutation(ok[kind[ok] == k])[:n] for k, n in ((2, 30), (3, 30), (5, 90), (7, 40), (8, 20), (10, 30))])
    gray = np.round(even((np.arange(60) + .5) / 60)[:, None] / orf.WB).astype(int)
    return np.concatenate([raw[pick], gray]), np.concatenate([pick, np.full(60, -1)])


def colours(index):
    """Every inner patch of RAW ``index``: raw values, kinds, and the anchors' patches in PB130001 (-1: none)."""
    *_, inner, _ = orf.cells(PATCH); a, sid = anchors(); again = 60
    n = len(inner) - len(a) - again; half = n // 2; each = [(n - half) // 5 + (i < (n - half) % 5) for i in range(5)]
    rng = np.random.default_rng([SEED, index])
    u = np.concatenate([even(sequence(index * half, half)), *(special(22 + i, k, rng) for i, k in enumerate(each))])
    raw = np.clip(np.round(u / orf.WB), 0, orf.UMAX).astype(int)
    kind = np.concatenate([np.full(half, 21), *(np.full(k, 22 + i) for i, k in enumerate(each)), np.full(len(a), 27)])
    return np.concatenate([raw, a]), kind, np.concatenate([np.full(n, -1), sid]), np.linspace(0, len(a) - 1, again).round().astype(int)


def make(index, kit, donor):
    raw, kind, sid, again = colours(index); nr, nc, markers, inner, border = orf.cells(PATCH); rng = np.random.default_rng([SEED, index, 1])
    order = orf.colour_order(lab(raw * orf.WB)); a_raw, a_sid = anchors()
    at = np.sort(rng.choice(len(inner), len(again), replace=False)); free = np.setdiff1d(np.arange(len(inner)), at)
    R, Kd, Sd = np.zeros((len(inner), 3), int), np.zeros(len(inner), int), np.full(len(inner), -1)
    R[free], Kd[free], Sd[free] = raw[order], kind[order], sid[order]
    R[at], Kd[at], Sd[at] = a_raw[again], 28, a_sid[again]
    red = np.round(np.array([3600, 150, 150]) / orf.WB).astype(int)    # the unread border keeps blue from being the frame's main hue
    black = (markers.sum(1) // 8) % 2 == 1
    pos = np.concatenate([markers, inner, border]); R = np.concatenate([np.where(black[:, None], 0, orf.WHITE), R, np.tile(red, (len(border), 1))])
    layout = dict(pos=pos, raw_rgb=R, kind=np.concatenate([np.full(len(markers), 20), Kd, np.full(len(border), 29)]), sid=np.concatenate([np.full(len(markers), -1), Sd, np.full(len(border), -1)]),
                  P=PATCH, X0=orf.X0, Y0=orf.Y0, NC=nc, NR=nr, WB=orf.WB, M=np.array(lf.M5300).reshape(3, 3))
    orf.write(kit / f"cover-{index:02d}.ORF", donor, PATCH, pos, R); np.savez_compressed(kit / f"cover-{index:02d}.npz", **layout)
    share, idle = orf.scene_stats(R)
    print(f"cover-{index:02d}: {nr} x {nc}, {len(inner)} inner patches, {len(np.unique(R, axis=0))} colours; bins R G B Y C M {share.round(2)}, scene stage idle: {idle}; {(kit / f'cover-{index:02d}.ORF').stat().st_size / 1e6:.1f} MB", flush=True)


if __name__ == "__main__":
    PATCH = int(sys.argv[5])
    for i in range(int(sys.argv[3]), int(sys.argv[4]) + 1): make(i, Path(sys.argv[1]), sys.argv[2])
