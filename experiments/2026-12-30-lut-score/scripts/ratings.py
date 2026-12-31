"""Which score of a color error agrees with people? Ratings of whole-picture tone and saturation changes, and visibility thresholds.

    uv run --with pyarrow python ratings.py KADID_ZIP TID_FOLDER COCO_ZIP

KADID-10k (81 pictures, crowd ratings) and TID2013 (25 pictures, lab ratings): only the changes that act on every pixel alike. Both rate
quality next to the original. COCO_ZIP: photos (val2017), on which the changes that 50 % of 32 observers saw (Stokes,
Fairchild and Berns 1992) are made: a good score gives them all about the same number."""
import csv, io, sys, zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from epm2mod import lutfit as lf

KADID = {7: "saturation (HSV)", 8: "saturation (Lab)", 16: "brighten", 17: "darken", 18: "mean shift", 25: "contrast"}
TID = {16: "mean shift", 17: "contrast", 18: "saturation"}
KL = (.5, 1, 1.5, 2, 2.3, 3, 4)


def lab(im):
    im = im.convert("RGB"); im = im.reduce(4)                     # 4 x 4 px averaged: about what the eye merges at arm's length
    return np.stack(lf.srgb_to_lab(*np.asarray(im, float).reshape(-1, 3).T), 1)


def parts(a, b):
    """CIEDE2000's three terms and its rotation term, from the shipped formula: lightness alone, then the rest."""
    whole = lf.de2000(*a.T, *b.T) ** 2; Lm = (a[:, 0] + b[:, 0]) / 2; q = (Lm - 50) ** 2; dl = b[:, 0] - a[:, 0]
    lt = dl / (1 + .015 * q / np.sqrt(20 + q)); return dl, lt, np.maximum(whole - lt * lt, 0), a


def pool(e, how):
    if how == "soft": return (18 * (np.sqrt(1 + (e / 3) ** 2) - 1)).mean() ** .5      # the fitter's present loss
    if how[0] == "q": return np.percentile(e, float(how[1:]))
    return (e ** float(how)).mean() ** (1 / float(how))


def scores(a, b):
    dl, lt, rest, _ = parts(a, b); C = np.hypot(b[:, 1], b[:, 2]); out = {}; C0 = np.hypot(a[:, 1], a[:, 2])
    for k in KL:
        e = np.sqrt((lt / k) ** 2 + rest)
        for how in ("1", "1.5", "2", "4", "q90", "q95", "soft"): out[f"DE2000 kL={k} pool {how}"] = pool(e, how)
        out[f"HyCH kL={k} pool 1"] = (abs(lt) / k + np.sqrt(rest)).mean()
        out[f"DE2000, SL=1, kL={k} pool 1"] = np.sqrt((dl / k) ** 2 + rest).mean()
        out[f"CIELAB kL={k} pool 1"] = np.sqrt((dl / k) ** 2 + (a[:, 1] - b[:, 1]) ** 2 + (a[:, 2] - b[:, 2]) ** 2).mean()
    e = np.sqrt(lt ** 2 + rest)
    for g in (4, 20, 150): w = np.where(C0 < 5, g, 1); out[f"DE2000 kL=1, near-grays x{g}, pool 1"] = (w * e).sum() / w.sum()
    out["mean color of the picture only"] = lf.de2000(*a.mean(0)[:, None], *b.mean(0)[:, None])[0]
    return out


def rank(v): o = np.argsort(np.argsort(v)); return o.astype(float)
def srocc(a, b): return np.corrcoef(rank(a), rank(b))[0, 1]


def report(name, rows):
    """rows: (picture, change, rating, scores). Agreement over all pairs, and among the changed copies of the same picture."""
    ref, kind, mos = (np.array([r[i] for r in rows]) for i in range(3)); refs = np.unique(ref); names = list(rows[0][3]); V = np.array([[r[3][n] for n in names] for r in rows]); rng = np.random.default_rng(0)
    each = np.array([[srocc(-V[ref == p, j], mos[ref == p]) for p in refs] for j in range(len(names))]); base = names.index("DE2000 kL=1 pool 1")
    pick = rng.integers(0, len(refs), (4000, len(refs))); print(f"\n{name}: {len(rows)} pairs, {len(refs)} pictures. Rank correlation: all pairs | within a picture | change against DE2000 mean, 95 % range")
    for j in np.argsort(-each.mean(1)):
        d = (each[j] - each[base])[pick].mean(1); print(f"  {names[j]:38s} {srocc(-V[:, j], mos):.3f} | {each[j].mean():.3f} | {each[j].mean() - each[base].mean():+.3f} ({np.percentile(d, 2.5):+.3f} to {np.percentile(d, 97.5):+.3f})")
    print("  ratings by change:", {k: round(float(mos[kind == k].mean()), 2) for k in np.unique(kind)})
    return names, V, ref, kind, mos


def kadid(path):
    z = zipfile.ZipFile(path); at = {Path(n).name: n for n in z.namelist() if "__MACOSX" not in n}; rows, refs = [], {}
    for r in csv.DictReader(io.TextIOWrapper(z.open(at["dmos.csv"]))):
        t = int(r["dist_img"].split("_")[1])
        if t not in KADID: continue
        p = r["ref_img"]
        if p not in refs: refs[p] = lab(Image.open(z.open(at[p])))
        rows.append((p, KADID[t], float(r["dmos"]), scores(refs[p], lab(Image.open(z.open(at[r["dist_img"]]))))))
    return rows


def tid(folder):
    """TID2013 as parquet files with the columns reference, distorted, mos, reference_id, distortion_id."""
    import pyarrow.parquet as pq
    refs, rows = {}, []
    for f in sorted(Path(folder).glob("*.parquet")):
        for batch in pq.ParquetFile(f).iter_batches(16):
            for r in batch.to_pylist():
                t, p = r["distortion_id"], r["reference_id"]
                if t not in TID: continue
                if p not in refs: refs[p] = lab(Image.open(io.BytesIO(r["reference"]["bytes"])))
                rows.append((str(p), TID[t], r["mos"], scores(refs[p], lab(Image.open(io.BytesIO(r["distorted"]["bytes"]))))))
    return rows


def thresholds(path, n=60):
    """The changes at the threshold of Stokes et al., in CIELAB. The powers act on L* / 100 and C* / 100 (our reading of the abstract)."""
    z = zipfile.ZipFile(path); files = sorted(x for x in z.namelist() if x.endswith(".jpg")); files = [files[i] for i in np.random.default_rng(1).permutation(len(files))[:n]]
    change = {"L x0.93": lambda L, C, h: (L * .93, C, h), "L ^1.10": lambda L, C, h: (100 * (L / 100) ** 1.10, C, h), "L ^0.92": lambda L, C, h: (100 * (L / 100) ** .92, C, h), "C x0.92": lambda L, C, h: (L, C * .92, h),
              "C ^1.12": lambda L, C, h: (L, 100 * (C / 100) ** 1.12, h), "C ^0.88": lambda L, C, h: (L, 100 * (C / 100) ** .88, h), "hue +5.2": lambda L, C, h: (L, C, h + np.radians(5.2)), "hue -4.6": lambda L, C, h: (L, C, h - np.radians(4.6))}
    table = {}
    for f in files:
        a = lab(Image.open(z.open(f))); L, C, h = np.clip(a[:, 0], 0, 100), np.hypot(a[:, 1], a[:, 2]), np.arctan2(a[:, 2], a[:, 1])
        for c, g in change.items(): l, k, t = g(L, C, h); table.setdefault(c, []).append(scores(a, np.stack([l, k * np.cos(t), k * np.sin(t)], 1)))
    names = list(table["L x0.93"][0]); M = np.array([[np.mean([r[n] for r in table[c]]) for c in change] for n in names]); spread = M.std(1) / M.mean(1)
    print(f"\nChanges seen by 50 % of observers, on {n} photos: the score of each; 'uneven' is the spread / mean (0 is ideal)\n  {'':38s} {'uneven':>7s} " + " ".join(f"{c:>8s}" for c in change))
    for j in np.argsort(spread): print(f"  {names[j]:38s} {spread[j]:7.2f} " + " ".join(f"{v:8.2f}" for v in M[j]))


if __name__ == "__main__":
    a = np.array([[50, 2.6772, -79.7751]]); b = np.array([[50, 0, -82.7485]]); assert abs(np.sqrt(parts(a, b)[2][0]) - 2.0425) < 1e-3       # the published CIEDE2000 test pair
    assert abs(np.hypot(parts(a, b + [5, 0, 0])[1], np.sqrt(parts(a, b + [5, 0, 0])[2])) - lf.de2000(*a.T, *(b + [5, 0, 0]).T)) < 1e-9
    thresholds(sys.argv[3]); report("KADID-10k", kadid(sys.argv[1]))
    report("TID2013", tid(sys.argv[2]))
