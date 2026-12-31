"""What the camera does with a channel below 0 when the tone curve of a film simulation starts above 0 (a LUT that lifts black).

    python below_zero.py LUTS PHOTOS.npz RUN        RUN: the comparison run of 2026-12-30, with the shipped fits in the camera
    python below_zero.py LUTS PHOTOS.npz RUN jump   how far below 0 the camera's jump is

The shipped model takes the curve as an odd function: minus the curve's first value just below 0, and 0 at 0 (before BELOW_ZERO of lutfit)."""
import sys
import numpy as np
import table_fits as F
old, lf, lutcheck = F.old, F.lf, F.lutcheck
WAYS = {"odd (shipped)": lambda t, x: np.where(x < 0, -lf.tab(t, -x), np.where(x > 0, lf.tab(t, x), 0.)), "odd, first value at 0": lambda t, x: np.where(x < 0, -lf.tab(t, -x), lf.tab(t, x)), "first value below 0": lambda t, x: lf.tab(t, np.maximum(x, 0)), "odd around the first value": lambda t, x: np.where(x < 0, 2 * t[0] - lf.tab(t, -x), lf.tab(t, x))}

def jump(luts, photos, run):
    """The miss of the model over the colors with a channel from -5 to 0 raw codes, with the jump at each of several places."""
    cam = np.load(photos)["cam"]; u = cam[:, 3:6]; camera = old.readings(run, cam); tab = F.tables(False); places = (0, .25, .5, .75, 1, 1.25, 1.5, 2, 2.5, 3, 4); rows, low = [], []
    for i in range(24):
        r = old.load(luts, i)
        for new, f in ((0, r["old"]), (1, r["new"])):
            st = lutcheck.stages(f)
            if max(g[0] for g in st["G"]) < 60: continue
            lo = (u @ np.reshape(st["P"], (3, 3)).T).min(1); c = camera(i, new); ok = np.isfinite(c).all(1) & (lo < 0) & (lo > -5); row = []; keep = lf.BELOW_ZERO
            for lf.BELOW_ZERO in places: row.append(np.abs(F.picture(st, u[ok], tab) - c[ok]).max(1))
            lf.BELOW_ZERO = keep; rows.append(row); low.append(lo[ok])
    x, lo = np.concatenate([np.array(r) for r in rows], 1), np.concatenate(low); print(f"{x.shape[1]} colors of {len(rows)} fits; largest channel miss in codes, by the place of the jump")
    for p, m in zip(places, x): print(f"  -{p:<5} mean {m.mean():5.2f}   channel from -1 to 0: {m[lo > -1].mean():5.1f}   from -2 to -1: {m[(lo <= -1) & (lo > -2)].mean():5.1f}")


if __name__ == "__main__" and sys.argv[4:] == ["jump"]: jump(*sys.argv[1:4])
elif __name__ == "__main__":
    lf.BELOW_ZERO = 0; ph = np.load(sys.argv[2]); cam = ph["cam"]; u = cam[:, 3:6]; camera = old.readings(sys.argv[3], cam); m = lf.load_model(old.MODEL, F.tables(False)); rows = {}; keep = lf.odd
    for i in range(24):
        r = old.load(sys.argv[1], i)
        for new, f in ((0, r["old"]), (1, r["new"])):
            st = lutcheck.stages(f); first = np.array([g[0] for g in st["G"]])
            if first.max() < 40: continue
            v = u @ np.reshape(st["P"], (3, 3)).T; low = (v.min(1) < 2); c = camera(i, new); ok = np.isfinite(c).all(1)
            for w, f_ in WAYS.items(): lf.odd = f_; p = F.picture(st, u, F.tables(False)); lf.odd = keep; e = np.abs(p - c).max(1); rows.setdefault(w, []).append((e[low & ok].mean(), np.percentile(e[low & ok], 95), e[~low & ok].mean(), (low & ok).sum()))
            print(r["name"][:28], "new" if new else "shipped", "curves start at", first.round(), " ".join(f"{w}: {rows[w][-1][0]:.1f}/{rows[w][-1][1]:.0f}" for w in WAYS), "| other colors", " ".join(f"{rows[w][-1][2]:.1f}" for w in WAYS), "n", rows["odd (shipped)"][-1][3])
    print("\nlargest channel miss in codes, colors with a channel below 2: mean, 95 %; other colors: mean"); [print(f"{w:28s}", *np.mean([x[:3] for x in v], 0).round(2)) for w, v in rows.items()]
