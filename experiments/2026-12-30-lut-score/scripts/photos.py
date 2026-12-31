"""How often each color occurs in photographs, as a weight for each patch: no weight is chosen by hand.

    uv run --with scipy python photos.py COCO_ZIP STIMULI_ZIP GAZE_ZIP KIT NATURAL_JSON OUT.npz

Every pixel of a photo goes to the nearest patch (CIELAB). Each photo counts the same. COCO val2017 (Flickr photos) gives the weights: the
even photos make them, the odd ones only judge. MIT1003 (Judd et al. 2009: 1,003 photos, 15 viewers) gives two sets for a check: by pixel,
and by where people looked. Only shares go into OUT, no picture. The patches are those of the fitter's RAW, and those of the
comparison run in the camera."""
import io, json, sys, zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
from epm2mod import lutfit as lf

MODEL = json.loads((Path(__file__).resolve().parents[3] / "data/films/lut-model.json").read_text()); RAWS = ("normal-0", "normal-1", "cover-24")
tolab = lambda rgb: np.stack(lf.srgb_to_lab(*np.asarray(rgb, float).reshape(-1, 3).T), 1)


def fit_patches():
    """Which patches the fit may use: the kinds that the shipped fitter fits (kind 9 stays its hold-out)."""
    return np.isin(MODEL["patches"]["kind"], (2, 3, 5, 6, 7, 8, 10))


def camera_patches(kit, natural):
    """Sensor value, Natural's color, RAW and group of every color of the comparison run."""
    nat = json.loads(Path(natural).read_text()); out = []
    for k, r in enumerate(RAWS):
        L = np.load(Path(kit) / f"{r}.npz"); use = (L["kind"] >= 40) | (L["kind"] >= 21) & (L["kind"] <= 27)
        for i in np.flatnonzero(use):
            c = nat.get(" ".join(map(str, L["raw_rgb"][i].astype(int))))
            if c: out.append((k, i, L["kind"][i], *(L["raw_rgb"][i] * L["WB"]), *c))
    return np.array(out, float)


def small(z, name, size=128):
    im = Image.open(io.BytesIO(z.read(name))).convert("RGB"); f = max(1, min(im.size) // size); return im.reduce(f), f


if __name__ == "__main__":
    coco, stim, gaze, kit, natural, out = sys.argv[1:]; jpg = np.array(MODEL["patches"]["jpg"], float).reshape(-1, 3); fit = np.flatnonzero(fit_patches()); cam = camera_patches(kit, natural)
    trees = {"fit": (cKDTree(tolab(jpg[fit])), len(fit)), "cam": (cKDTree(tolab(cam[:, 6:9])), len(cam))}; res = {"fit_index": fit, "cam": cam}
    def shares(lab, w=None): return {n: np.bincount(t.query(lab)[1], w, m) / (len(lab) if w is None else w.sum()) for n, (t, m) in trees.items()}
    z = zipfile.ZipFile(coco); names = sorted(n for n in z.namelist() if n.endswith(".jpg")); rows = {"fit": [], "cam": []}; far, sample, half = [], [], []
    for i, n in enumerate(names):
        lab = tolab(small(z, n)[0])
        if np.hypot(lab[:, 1], lab[:, 2]).mean() < 2: continue             # black-and-white photos say nothing about color
        s = shares(lab); [rows[k].append(s[k].astype(np.float32)) for k in rows]; far.append(trees["fit"][0].query(lab[::50])[0]); sample.append(lab[::200].copy()); half.append(i % 2)
    for k in rows: res[f"coco_{k}"] = np.array(rows[k])
    res["half"] = np.array(half); far, sample = np.concatenate(far), np.concatenate(sample); C, L = np.hypot(sample[:, 1], sample[:, 2]), sample[:, 0]
    print(len(half), "color photos; distance to the nearest fitted patch: median %.1f, 95 %% %.1f (CIELAB)" % tuple(np.percentile(far, (50, 95))))
    print("chroma of a photo's pixels, 25/50/75/90/95/99 %:", np.percentile(C, (25, 50, 75, 90, 95, 99)).round(1), "; share below 5: %.2f, below 10: %.2f, 30 or more: %.2f, 50 or more: %.3f" % ((C < 5).mean(), (C < 10).mean(), (C >= 30).mean(), (C >= 50).mean()))
    print("L*, 5/25/50/75/95 %:", np.percentile(L, (5, 25, 50, 75, 95)).round())
    zs, zg = zipfile.ZipFile(stim), zipfile.ZipFile(gaze); have = {Path(n).name: n for n in zg.namelist()}; both = {f"{a}_{k}": [] for a in ("pixel", "gaze") for k in trees}
    for n in sorted(zs.namelist()):
        if not n.endswith(".jpeg") or "__MACOSX" in n or ".svn" in n: continue
        g = have.get(Path(n).stem + "_fixMap.jpg")
        if not g: continue
        im, f = small(zs, n); lab = tolab(im); m = np.asarray(Image.open(io.BytesIO(zg.read(g))).convert("L").reduce(f), float)
        if m.size != len(lab) or np.hypot(lab[:, 1], lab[:, 2]).mean() < 2: continue
        for a, w in (("pixel", None), ("gaze", m.ravel() + 1e-9)):
            for k, v in shares(lab, w).items(): both[f"{a}_{k}"].append(v)
    for k, v in both.items(): res[f"mit_{k}"] = np.mean(v, 0)
    print(len(v), "photos with gaze"); lab = tolab(jpg[fit]); kind = np.array(MODEL["patches"]["kind"])[fit]; C, h = np.hypot(lab[:, 1], lab[:, 2]), np.degrees(np.arctan2(lab[:, 2], lab[:, 1])) % 360; now = np.array(MODEL["patches"]["weight"])[fit]; now = np.where(now > 0, now, np.select([kind == 8, kind == 3, kind == 2, kind == 10], [20, 4, 20, .25], 0))
    # skin: the region where measured skin lies in the normal RAWs (their skin group, middle 90 %)
    sk = tolab(cam[cam[:, 2] == 40][:, 6:9]); sc, sh = np.hypot(sk[:, 1], sk[:, 2]), np.degrees(np.arctan2(sk[:, 2], sk[:, 1])); (c0, c1), (h0, h1) = np.percentile(sc, (5, 95)), np.percentile(sh, (5, 95))
    region = {"near-gray, C* < 5": C < 5, "skin-like": (C >= c0) & (C <= c1) & (h >= h0) & (h <= h1), "foliage-like": (C >= 10) & (h > 95) & (h < 170), "sky-like": (C >= 8) & (h > 200) & (h < 290), "C* 30 or more": C >= 30}
    sets = {"shipped weights": now / now.sum(), "COCO, half 0": res["coco_fit"][res["half"] == 0].mean(0), "COCO, half 1": res["coco_fit"][res["half"] == 1].mean(0), "MIT1003 pixels": res["mit_pixel_fit"], "MIT1003 gaze": res["mit_gaze_fit"]}
    print(f"\nshare of the total weight\n{'':20s} " + " ".join(f"{k:>18s}" for k in sets)); [print(f"{r:20s} " + " ".join(f"{w[at].sum():18.3f}" for w in sets.values())) for r, at in region.items()]
    res["shipped_fit"] = now; np.savez_compressed(out, **res)
