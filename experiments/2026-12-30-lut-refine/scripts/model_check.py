"""What is left between the camera model and the camera, and what a refit of the model gains on filters it did not see.
Input: the file of readings.py. Needs scipy.

    python experiments/2026-12-30-lut-refine/scripts/model_check.py readings.pkl"""
import pickle, sys
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from scipy.optimize import least_squares
from epm2mod import lutcheck, lutfit

D = pickle.load(open(sys.argv[1], "rb"))
model, tables = D["model"], D["tables"]
kind = np.array(model["patches"]["kind"]); U = np.array(model["patches"]["u"], float).reshape(-1, 3)
test = np.isin(kind, lutfit.TEST_KINDS)
lab, de = lutcheck._lab, lutcheck._de
M0 = lutfit.load_model(model, tables)
X0 = M0["xv"].ravel().copy()

def pre(m, f, at=slice(None)):
    u = U[at]
    return np.stack(lutfit.render_pre(m, f["G"], f["gain"] * m["satPerGain"], f["S"], f["H"], f["P"], u[:, 0], u[:, 1], u[:, 2]), 1)
def post(f, p): return np.clip(np.stack(lutfit.chroma_stored(p[:, 0], p[:, 1], p[:, 2], f["cb"], f["cr"]), 1), 0, 255)
def err(m, r): return de(lab(r["rgb"]), lab(post(r["fit"], pre(m, r["fit"]))))
def mean(ds): return float(np.mean([np.nanmean(d[test]) for d in ds]))

rows, odd = [], []
for r in D["rows"]:
    (odd if np.nanmean(err(M0, r)) > 2 else rows).append(r)
print("left out (no fit file explains the reading):", [r["name"] for r in odd])
fam = {f: [r for r in rows if r["family"] == f] for f in ("films", "luts", "rawtherapee")}

print("\n1. Camera against the shipped model, mean dE2000 per group")
names = [g for g, _, _ in lutfit.GROUPS]
print(f"{'':12s}" + "".join(f"{n[:9]:>10s}" for n in names))
for f, rs in fam.items():
    acc = {n: [] for n in names}
    for r in rs:
        p = lab(post(r["fit"], pre(M0, r["fit"])))
        for g in lutfit.score(p, kind.tolist(), err(M0, r))["groups"]: acc[g["id"]].append(g["mean"])
    print(f"{f:12s}" + "".join(f"{np.mean(v) if v else np.nan:10.2f}" for v in acc.values()))

print("\n2. The floor")
# patches with the same raw value in one JPEG: what the camera itself differs by
raw = {}
for i, u in enumerate(U.round(3).tolist()):
    if test[i]: raw.setdefault(tuple(u), []).append(i)
pairs = np.array([(v[0], w) for v in raw.values() for w in v[1:]])
for f, rs in fam.items():
    d = [np.nanmean(de(lab(r["rgb"][pairs[:, 0]]), lab(r["rgb"][pairs[:, 1]]))) for r in rs]
    q = [np.nanmean(de(lab(np.round(x)), lab(x))[test]) for r in rs for x in [post(r["fit"], pre(M0, r["fit"]))]]
    print(f"{f:12s} two patches with one raw value in one JPEG: {np.mean(d):.3f} ({len(pairs)} pairs); rounding the model to 8 bits: {np.mean(q):.3f}")

print("\n3. By setting (all filters): correlation of a filter's error with its settings")
E = np.array([np.nanmean(err(M0, r)[test]) for r in rows])
def spread(G): return max(np.abs(np.asarray(G[a]) - np.asarray(G[b])).max() / 4 for a, b in ((0, 1), (0, 2), (1, 2)))
def slope(G): return max(np.diff(np.asarray(g)[::16]).max() / 16 for g in G)
for n, v in (("saturation gain", [r["fit"]["gain"] for r in rows]), ("largest |S|", [max(map(abs, r["fit"]["S"])) for r in rows]), ("largest |H|", [max(map(abs, r["fit"]["H"])) for r in rows]),
             ("tone curve spread", [spread(r["fit"]["G"]) for r in rows]), ("steepest tone curve", [slope(r["fit"]["G"]) for r in rows]), ("largest off-diagonal", [max(abs(r["fit"]["P"][i]) for i in (1, 2, 3, 5, 6, 7)) for r in rows])):
    v = np.array(v, float); hi = v >= np.quantile(v, .8)
    print(f"{n:22s} r {np.corrcoef(v, E)[0, 1]:+.2f}; error in the top fifth {E[hi].mean():.2f}, in the rest {E[~hi].mean():.2f}; range {v.min():.2f} to {v.max():.2f}")

print("\n4. Refits, scored on filters left out of the fit (all colors, mean dE2000)")
sub = np.flatnonzero(np.isin(kind, (2, 3, 5, 6, 7, 8, 9, 10)))[::3]
def of(p): return {**M0, "xv": p[:36], "K": M0["K"] * p[36], "satPerGain": M0["satPerGain"] * p[37]}
def resid(p, train):
    m, out = of(p), []
    for r in train:
        J = r["rgb"][sub]; ok = (J.min(1) > 3) & (J.max(1) < 252)
        out.append(np.where(ok[:, None], post(r["fit"], pre(m, r["fit"], sub)) - np.nan_to_num(J), 0).ravel())
    return np.concatenate([*out, 30 * (p[:36] - X0) / np.abs(X0).max()])
def fit(train): return of(least_squares(resid, np.concatenate([X0, [1, 1]]), args=(train,), loss="soft_l1", f_scale=2.0, x_scale="jac", max_nfev=40).x)
def common(m, train):
    """Each patch's mean miss over the training filters, before the chroma curves: the most that a better formula for the
    stages that do not depend on the filter could correct."""
    return np.nanmean([lutfit.measured_offset(m, r["fit"], r["rgb"], U) for r in train], 0)
def fold(name):
    held = fam[name]; train = [r for r in rows if r["family"] != name]
    m = fit(train); c0, c1 = common(M0, train), common(m, train)
    def with_common(m, c): return [de(lab(r["rgb"]), lab(post(r["fit"], pre(m, r["fit"]) + c))) for r in held]
    base, new = [err(M0, r) for r in held], [err(m, r) for r in held]
    own = [err(fit([r]), r) for r in held[:4]]
    return (f"{name:12s} {len(held)} filters: shipped {mean(base):.3f}; refitted on the other {len(train)} {mean(new):.3f} (better for {sum(np.nanmean(b[test]) > np.nanmean(n[test]) for b, n in zip(base, new))}); "
            f"shipped + common miss per patch {mean(with_common(M0, c0)):.3f}; refitted + common miss {mean(with_common(m, c1)):.3f}\n"
            f"{'':12s} K x{m['K'] / M0['K']:.4f}, saturation x{m['satPerGain'] / M0['satPerGain']:.4f}, largest six-axis change {np.abs(m['xv'] - X0).max():.5f} of {np.abs(X0).max():.5f}; fitted to one filter alone (4 filters, not held out) {mean(base[:4]):.3f} -> {mean(own):.3f}")
if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        for line in pool.map(fold, ["luts", "rawtherapee", "films"]): print(line, flush=True)
