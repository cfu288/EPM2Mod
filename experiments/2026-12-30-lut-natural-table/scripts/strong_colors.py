"""Which strong colors miss a LUT: the colors behind the saturated group of test_lut_corpus.py, and the same colors in photographs.

    python strong_colors.py corpus LUT...                            made-up tables, as the test; run it with each version of the fitter
    python strong_colors.py shares PHOTOS.npz OUT.pkl LUT...         OUT.pkl: from gray_rule.py fit; the real tables, photographs that no fit saw
    python strong_colors.py picture COCO_ZIP OUT.pkl LUT OUT.png     needs scipy; the photographs with the most of the LUT's strong colors

A strong color has a chroma of 30 or more in the LUT's result. Hues are of Natural's color (CIELAB degrees: red 0 to 50, orange 50 to 80)."""
import json, pickle, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
from epm2mod import lutcheck, lutfit as lf

HUES = ((330, 20, "pink to red"), (20, 45, "red"), (45, 75, "orange"), (75, 110, "yellow"), (110, 180, "green"), (180, 270, "cyan to blue"), (270, 330, "blue to purple"))
hue = lambda x: np.degrees(np.arctan2(x[:, 2], x[:, 1])) % 360
lab = lambda c: np.stack(lf.srgb_to_lab(*np.asarray(c, float).reshape(-1, 3).T), 1)
inside = lambda h, a, b: (h >= a) & (h < b) if a < b else (h >= a) | (h < b)


def table(nat, target, fits, weight, kl):
    """One row for each hue: share, the mean error of each fit, and its misses of lightness, chroma and hue."""
    strong = np.hypot(target[:, 1], target[:, 2]) >= 30; h = hue(nat); C = lambda x: np.hypot(x[:, 1], x[:, 2])
    for a, b, name in ((0, 360, "all strong colors"), *HUES):
        g = strong & inside(h, a, b); w = weight[g]
        if not w.sum(): continue
        print(f"    {name:18s} {g.sum():4d} colors, share {w.sum() / weight.sum():6.2%}", end="")
        for n, x in fits.items():
            e = lf.de2000(*x[g].T, *target[g].T, *(() if kl == 1 else (kl,))); turn = (hue(x[g]) - hue(target[g]) + 180) % 360 - 180; print(f" | {n}: error {e @ w / w.sum():5.2f}, L* {(x - target)[g, 0] @ w / w.sum():+5.1f}, chroma {C(target[g]) @ w / w.sum():4.0f} -> {C(x[g]) @ w / w.sum():4.0f}, hue {turn @ w / w.sum():+5.1f}", end="")
        print()


def corpus(*names):
    sys.path[:0] = [str(ROOT / "cli"), str(ROOT / "cli/tests"), str(ROOT / "cli/tests/component")]
    import test_lut_corpus as T
    L = T.fit_lut_lm
    for n in names:
        model, data = T.made_up_data(); p = data["patches"]; path = next(q for q in T.LUTS if q.stem == n); cube = L.read_lut(path.name, path.read_text())[0]
        try: fit = L.fit_lut(data, T.TABLES, cube, fast=True)
        except TypeError: fit = L.fit_lut(data, T.TABLES, cube)
        u = np.reshape(p["u"], (-1, 3)); x = np.clip(np.stack(L.chroma_stored(*L.render_pre(model, fit["G"], fit["gain"] * model["satPerGain"], fit["S"], fit["H"], fit["P"], *u.T), fit["cb"], fit["cr"]), 1), 0, 255)
        keep = np.isin(p["kind"], T.TEST_KINDS); nat = np.reshape(p["jpg"], (-1, 3))[keep]; print(n, "(made-up tables, every patch the same weight, kL = 1)"); t = lf.target_rgb(cube, nat); table(lab(nat), lab(t), {"fit": lab(x[keep])}, np.ones(keep.sum()), 1.); T_, X_ = lab(t), lab(x[keep])
        for i in np.flatnonzero(np.hypot(T_[:, 1], T_[:, 2]) >= 30): print("      Natural", nat[i].round().astype(int), "LUT", t[i].round().astype(int), "fit", x[keep][i].round().astype(int), f"error {lf.de2000(*X_[i], *T_[i]):.2f}")


def fits_of(g):
    import table_fits as F
    on, off = F.tables(True), F.tables(False)
    return lambda u: {n: F.picture(lutcheck.stages(f), u, on if f.get("natural_regions") else off) for n, f in (("today", g["today"]), ("new", g["chosen"]))}


def shares(photos, out, *names):
    ph = np.load(photos); cam = ph["cam"]; w = ph["coco_cam"][ph["half"] == 1].astype(float); w = (w / w.sum(1, keepdims=True)).mean(0); got = pickle.loads(Path(out).read_bytes())
    for n in names: print(n, "(the camera's tables, weight: share of the pixels of photographs, kL = 2.3)"); table(lab(cam[:, 6:9]), lf.target_lab(got[n]["cube"], cam[:, 6:9]), {k: lab(v) for k, v in fits_of(got[n])(cam[:, 3:6]).items()}, w, lf.KL)


def picture(coco, out, name, png, rows=4):
    """LUT, today and new, for the odd photographs with the most strong pixels; a fit's picture is the LUT's picture plus the fit's mean miss on the 8 nearest patches."""
    import io, zipfile
    from PIL import Image, ImageDraw
    from scipy.spatial import cKDTree
    g = pickle.loads(Path(out).read_bytes())[name]; p = json.loads((ROOT / "data/films/lut-model.json").read_text())["patches"]; jpg, u = (np.reshape(p[k], (-1, 3))[np.array(p["weight"]) > 0] for k in ("jpg", "u")); tree = cKDTree(jpg); miss = {k: v - lf.target_rgb(g["cube"], jpg) for k, v in fits_of(g)(u).items()}
    z = zipfile.ZipFile(coco); names = sorted(n for n in z.namelist() if n.endswith(".jpg"))[1::2]; strong = lambda t: np.hypot(t[:, 1], t[:, 2]) >= 30; found = []; sums = np.zeros((2, 2)); worse = []

    def views(im):
        c = np.asarray(im, float).reshape(-1, 3); d, i = tree.query(c, 8); w = 1 / (d + 1) ** 2; t = lf.target_rgb(g["cube"], c); return c, t, {k: np.clip(t + (w[..., None] * m[i]).sum(1) / w.sum(1)[:, None], 0, 255) for k, m in miss.items()}
    for n in names:
        im = Image.open(io.BytesIO(z.read(n))).convert("RGB"); s = im.reduce(max(1, min(im.size) // 64)); c, t, x = views(s); T = lab(t); on = strong(T)
        if on.sum() < 20: continue
        e = [lf.de2000(*lab(x[k])[on].T, *T[on].T, lf.KL).mean() for k in ("today", "new")]; sums += [[e[0] * on.mean(), e[1] * on.mean()], [on.mean()] * 2]; worse.append(e[1] - e[0]); found.append((on.mean(), n, e))
    worse = np.array(worse); print(f"{name}: {len(found)} of {len(names)} photographs have strong pixels; their error, today {sums[0, 0] / sums[1, 0]:.2f}, new {sums[0, 1] / sums[1, 1]:.2f}; new less today, per photograph: median {np.median(worse):+.2f}, worst {worse.max():+.2f}, more than 1.25 worse in {(worse > 1.25).mean():.1%}, more than 1.25 better in {(worse < -1.25).mean():.1%}")
    found.sort(reverse=True); show = found[:rows]; W, H = 300, 240; sheet = Image.new("RGB", (4 * W, 24 + rows * (H + 22)), "white"); d = ImageDraw.Draw(sheet); [d.text((W * k + 6, 6), s, "black") for k, s in enumerate(("Natural", "LUT", "today's fit", "new fit"))]
    for r, (share, n, e) in enumerate(show):
        im = Image.open(io.BytesIO(z.read(n))).convert("RGB"); im.thumbnail((W - 6, H)); c, t, x = views(im)
        for k, v in enumerate((c, t, x["today"], x["new"])): sheet.paste(Image.fromarray(np.clip(v, 0, 255).round().astype(np.uint8).reshape(im.height, im.width, 3)), (W * k + 3, 24 + r * (H + 22)))
        text = f"{n[-16:-4]}: strong pixels {share:.0%}, their error {e[0]:.2f} (today), {e[1]:.2f} (new)"; print("  " + text); d.text((6, 24 + r * (H + 22) + H + 4), text, "black")
    sheet.save(png)


if __name__ == "__main__": what, *rest = sys.argv[1:]; {"corpus": corpus, "shares": shares, "picture": picture}[what](*rest)
