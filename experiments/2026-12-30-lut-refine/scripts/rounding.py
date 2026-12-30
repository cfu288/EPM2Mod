"""Where the camera could round: the shipped model with whole numbers at chosen places, against the camera. A place holds
"" (no rounding), "r" (nearest) or "f" (down). The winner is chosen on the film simulations and scored on the other filters.

    python experiments/2026-12-30-lut-refine/scripts/rounding.py readings.pkl"""
import itertools, pickle, sys
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from epm2mod import lutcheck, lutfit

D = pickle.load(open(sys.argv[1], "rb"))
M = lutfit.load_model(D["model"], D["tables"])
kind = np.array(D["model"]["patches"]["kind"]); U = np.array(D["model"]["patches"]["u"], float).reshape(-1, 3)
test = np.isin(kind, lutfit.TEST_KINDS)
lab, de = lutcheck._lab, lutcheck._de
for r in D["rows"]: r["cube"] = None
R = {"": lambda x: x, "r": np.round, "f": np.floor}
PLACES = ("rgb after the tone curves", "luma after the look table", "Cb Cr after the gain", "luma, Cb, Cr after the chroma curves", "RGB")

def linear(f):
    """v after the matrix and the six-axis stage (render_pre, up to the tone curves)."""
    flat = {**M, "base": np.arange(256.0) * 4, "ident": np.arange(256.0) * 4, "clamp": 1e9, "K": 1.0}
    P, u = np.array(f["P"]).reshape(3, 3), U
    v = u @ P.T; n = np.arange(len(v)); o = np.argsort(-v, axis=1, kind="stable"); s = np.take_along_axis(v, o, 1)
    xv, out = M["xv"].reshape(6, 6), v.copy()
    for k, w in ((o[:, 0], s[:, 0] - s[:, 1]), (np.asarray(lutfit.SEC)[3 * o[:, 0] + o[:, 1]], s[:, 1] - s[:, 2])):
        out += w[:, None] * (np.asarray(f["S"], float)[k, None] * xv[k, :3] + np.asarray(f["H"], float)[k, None] * xv[k, 3:])
    return out

def render(f, b, how):
    a, l, c, e, z = (R[h] for h in how)
    b = a(b); y = b @ [0.299, 0.587, 0.114]; sat = f["gain"] * M["satPerGain"]
    yl = l(lutfit.tab(M["ident"], np.maximum(y, 0)) / 4)
    cb = c(np.clip(0.564 * sat * (b[:, 2] - y), -M["clamp"], M["clamp"]) + 128); cr = c(np.clip(0.713 * sat * (b[:, 0] - y), -M["clamp"], M["clamp"]) + 128)
    r, g, bl = lutfit.ycc2rgb(yl, cb, cr)                  # what the luma of the unclipped colour is, as the model has it
    y2 = 0.299 * r + 0.587 * g + 0.114 * bl
    return np.clip(z(np.stack(lutfit.ycc2rgb(e(y2), e(lutfit.ev_bytes(cb, f["cb"])), e(lutfit.ev_bytes(cr, f["cr"]))), 1)), 0, 255)

def tones(f):
    v = linear(f)
    return np.stack([lutfit.odd(np.asarray(f["G"][i], float), lutfit.odd(M["base"], M["K"] * v[:, i])) / 4 for i in range(3)], 1)

def one(r):
    b, C = tones(r["fit"]), lab(r["rgb"])
    check = np.abs(render(r["fit"], b, [""] * 5) - lutcheck.predict(r["fit"], D["model"], D["tables"])).max()
    ideal = lab(render(r["fit"], b, [""] * 5))
    out = {h: (float(np.nanmean(de(C, lab(render(r["fit"], b, h)))[test])), float(np.nanmean(de(ideal, lab(render(r["fit"], b, h)))[test]))) for h in itertools.product(R, repeat=5)}
    return r["family"], r["name"], check, out

if __name__ == "__main__":
    rows = [r for r in D["rows"] if r["name"] not in ("superia-reala", "portra-800", "vision3-250d")]
    with ProcessPoolExecutor(10) as pool: got = list(pool.map(one, rows))
    print("largest gap to lutcheck.predict (codes):", max(g[2] for g in got))
    m = lambda h, fams, j=0: np.mean([g[3][h][j] for g in got if g[0] in fams])
    none = ("",) * 5; held = ("luts", "rawtherapee")
    print(PLACES)
    for h in sorted(got[0][3], key=lambda h: m(h, ("films",)))[:12]:
        print(h, f"films {m(h, ('films',)):.3f}  held out {m(h, held):.3f}  (that rounding alone moves the model by {m(h, held, 1):.3f})")
    print("no rounding", f"films {m(none, ('films',)):.3f}  held out {m(none, held):.3f}")
    for i, p in enumerate(PLACES):
        for w in "rf":
            h = tuple(w if j == i else "" for j in range(5)); print(f"only {w} {p}: films {m(h, ('films',)):.3f} held out {m(h, held):.3f} moves {m(h, held, 1):.3f}")
    r = rows[0]; P = lutcheck.predict(r["fit"], D["model"], D["tables"]); s = np.flatnonzero(np.isin(kind, (2,)))[60:200:9]
    print("gray ramp of", r["name"], "camera / model"); [print(U[i].round(1), r["rgb"][i], P[i].round(2)) for i in s]
