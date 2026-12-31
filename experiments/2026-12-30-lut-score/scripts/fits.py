"""The LUT fitter with one score for fitting and judging, against the shipped weights. No camera needed.

    python fits.py split FITS.pkl LUTS                                  one file for each LUT of the comparison run, so that a job loads one
    python fits.py fit LUTS PHOTOS.npz OUT.pkl JOBS NAME[,NAME] [0-23]    fit these LUTs by the candidates NAME
    python fits.py judge LUTS PHOTOS.npz RUN OUT.pkl                      score them, and the shipped fits in the camera
    python fits.py limit LUTS PHOTOS.npz RUN OUT.pkl                      what is left of the error of the candidate rms, and why
    python fits.py table LUTS PHOTOS.npz OUT.pkl                          the same if Natural had no 12-region table (candidate rms-no-table)

The photo score of a fit: the root mean square of the color error over the pixels of photographs, where the error is CIEDE2000 with
kL = 2.3 (lightness counts 1 / 2.3; Liu et al. 2013). The weight of a patch is its share of the pixels (photos.py)."""
import json, os, pickle, sys, time
os.environ.setdefault("OMP_NUM_THREADS", "1"); os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest import mock
import numpy as np
from epm2mod import container, lutcheck, lutfit as lf
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT / "experiments/2026-12-30-lut-refine/camera-run"))
import new_model

MODEL = json.loads((ROOT / "data/films/lut-model.json").read_text()); SETTINGS = lf.load_settings(ROOT / "data/films/lut-fit-settings.json"); SHIPPED = lf.de2000
STOCK = Path(os.environ.get("EPM2_STOCK", ROOT / "firmware/stock/E-PM2")); KL = 2.3
#: name: (weights, kL, loss scale, camera model). An infinite scale is plain least squares, so the cost is the score itself.
CANDIDATES = {"rms": ("coco", KL, np.inf, "shipped"), "mean": ("coco", KL, 1.0, "shipped"), "rms-new-model": ("coco", KL, np.inf, "new"), "rms-kl1": ("coco", 1.0, np.inf, "shipped"), "rms-kl3.5": ("coco", 3.5, np.inf, "shipped"),
              "rms-gaze": ("gaze", KL, np.inf, "shipped"), "rms-4-starts": ("coco", KL, np.inf, "shipped"), "rms-no-table": ("no table", KL, np.inf, "shipped"), "again": ("shipped", 1.0, 3.0, "shipped")}


def de(kl):
    """CIEDE2000 with kL: its lightness term is taken out of the shipped formula and put back smaller."""
    def f(L1, a1, b1, L2, a2, b2):
        whole = SHIPPED(L1, a1, b1, L2, a2, b2); q = ((L1 + L2) / 2 - 50) ** 2; lt = (L2 - L1) / (1 + .015 * q / np.sqrt(20 + q)); return np.sqrt(np.maximum(whole * whole - lt * lt * (1 - 1 / kl ** 2), 0))
    return f


def tables(): return lf.firmware_tables(container.parse(next(STOCK.glob("*1600*")).read_bytes()).blocks[0].payload)
def lab(rgb): return np.stack(lf.srgb_to_lab(*np.asarray(rgb, float).T), 1)


def natural_without_table(u, tab):
    """The model's picture of Natural without its 12-region table: stock stages, and the saturation 1.08 that fits Natural best outside yellow to green."""
    flat = lf.quantise(lf.XK.tolist()); return new_model.predict(dict(G=np.stack([np.arange(1024.)] * 3), gain=1.08 / new_model.MODEL["satPerGain"], S=[0] * 6, H=[0] * 6, P=[lf.rint(v * 128) / 128 for v in lf.M5300], cb=flat, cr=flat), u, MODEL, tab)


def weighted(photos, which):
    """The model data with the wanted patch weights; a patch without a weight becomes kind 0, which the fitter leaves out."""
    w = np.zeros(len(MODEL["patches"]["kind"])); at = photos["fit_index"]; now = photos["shipped_fit"]
    if which == "shipped": return MODEL
    w[at] = photos["coco_fit"][photos["half"] == 0].mean(0) if which != "gaze" else photos["mit_gaze_fit"]
    w *= now.sum()                                          # the same total weight, so that the smoothness terms keep their share
    kind = np.where(w > 0, MODEL["patches"]["kind"], 0); p = MODEL["patches"]
    if which == "no table": p = {**p, "jpg": natural_without_table(np.reshape(p["u"], (-1, 3)), tables()).ravel().tolist()}
    return {**MODEL, "patches": {**p, "kind": kind.tolist(), "weight": w.tolist()}}


def one(job):
    name, i, luts, data, tab = job; cube = load(luts, i)["cube"]; _, kl, scale, camera = CANDIDATES[name]; t = time.time()
    with mock.patch.object(lf, "de2000", de(kl)), mock.patch.object(lf, "render_pre", new_model.render_pre if camera == "new" else lf.render_pre):
        fit = lf.fit_lut({**data, **new_model.MODEL} if camera == "new" else data, tab, cube, {**SETTINGS, "saturationStart": name == "rms-4-starts"}, f_scale=scale)
    print(name, i, round(time.time() - t), "s", flush=True); return name, i, {k: v for k, v in fit.items() if k not in ("predicted", "de")}


def load(luts, i): return pickle.loads((Path(luts) / f"{i:02d}.pkl").read_bytes())
def split(fits, luts):
    Path(luts).mkdir(exist_ok=True)
    for i, r in enumerate(pickle.load(open(fits, "rb"))): (Path(luts) / f"{i:02d}.pkl").write_bytes(pickle.dumps(r))


def fit(luts, photos, out, jobs, names, which="0-23"):
    ph = np.load(photos); a, b = map(int, which.split("-")); tab = tables(); out = Path(out); got = pickle.loads(out.read_bytes()) if out.exists() else {}
    data = {k: weighted(ph, k) for k in {CANDIDATES[n][0] for n in names.split(",")}}; todo = [(n, i, luts, data[CANDIDATES[n][0]], tab) for n in names.split(",") for i in range(a, b + 1) if (n, i) not in got]
    with ProcessPoolExecutor(int(jobs)) as pool:
        for n, i, f in pool.map(one, todo): got[n, i] = f; out.write_bytes(pickle.dumps(got))


def rms(e, w): return np.sqrt((e * e) @ w)


def readings(run, cam):
    """A function that gives the camera's colors of LUT i, from the shipped fit (0) or the one of the new model (1)."""
    reads = {(p, r): np.load(Path(run) / "read" / f"compare-{p}-{r}.npz")["rgb"] for p in range(4) for r in ("normal-0", "normal-1", "cover-24")}
    def camera(i, new):                                     # the slot rule of compare.py
        art = 2 * (i % 6) + 1 + (new ^ (i % 6) % 2); out = np.full((len(cam), 3), np.nan)
        for k, r in enumerate(("normal-0", "normal-1", "cover-24")): at = cam[:, 0] == k; out[at] = reads[i // 6, r][art][cam[at, 1].astype(int)]
        return out
    return camera


def limit(luts, photos, run, out):
    ph = np.load(photos); tab = tables(); got = pickle.loads(Path(out).read_bytes()); cam = ph["cam"]; u, nat = cam[:, 3:6], cam[:, 6:9]; w = ph["coco_cam"][ph["half"] == 1].mean(0).astype(float); w /= w.sum(); camera = readings(run, cam); E = de(KL); rows = []
    n = lab(nat); C, h, L = np.hypot(n[:, 1], n[:, 2]), np.degrees(np.arctan2(n[:, 2], n[:, 1])) % 360, n[:, 0]; parts = {"grays C*<5": C < 5, "muted 5-30": (C >= 5) & (C < 30), "saturated 30+": C >= 30, "dark L*<25": L < 25, "light L*>80": L > 80}
    print(f"{'LUT':30s} score  of its square: lightness, chroma, hue | model miss, 8-bit rounding | share of the square / of the pixels: " + ", ".join(parts) + " | at a limit of the settings")
    for i in range(24):
        r = load(luts, i); t = lf.target_lab(r["cube"], nat); f = got["rms", i]; p = new_model.predict(lutcheck.stages(f), u, MODEL, tab); x = lab(p); e2 = E(*x.T, *t.T) ** 2; s = e2 @ w
        old = new_model.predict(lutcheck.stages(r["old"]), u, MODEL, tab); c = lab(camera(i, 0)); ok = np.isfinite(c).all(1); miss = np.sqrt((E(*lab(old).T, *np.nan_to_num(c).T) ** 2 * ok) @ w / (w @ ok)); q = np.sqrt(E(*x.T, *lab(np.rint(p)).T) ** 2 @ w)
        same_l = (E(t[:, 0], x[:, 1], x[:, 2], *t.T) ** 2) @ w; Ct, Cx = np.hypot(t[:, 1], t[:, 2]), np.hypot(x[:, 1], x[:, 2]); k = np.where(Cx > 1e-9, Ct / np.maximum(Cx, 1e-9), 1); hue = (E(t[:, 0], x[:, 1] * k, x[:, 2] * k, *t.T) ** 2) @ w      # take away the lightness error, then the chroma error too
        rows.append([np.sqrt(s), 1 - same_l / s, (same_l - hue) / s, hue / s, miss, q, *(v for a in parts.values() for v in ((e2 * a) @ w / s, w @ a))]); print(f"{r['name'][:29]:30s} {rows[-1][0]:.2f}  " + " ".join(f"{v:.2f}" for v in rows[-1][1:4]) + f" | {miss:.2f} {q:.2f} | " + " ".join(f"{a:.2f}/{b:.2f}" for a, b in zip(rows[-1][6::2], rows[-1][7::2])) + f" | {f['at_limit']}")
    print(f"{'median':30s} " + " ".join(f"{v:.2f}" for v in np.median(rows, 0)))


def table(luts, photos, out):
    """What the fits would score if the camera kept the table: here both the picture and the target do without it. An estimate, not a measurement."""
    ph = np.load(photos); tab = tables(); got = pickle.loads(Path(out).read_bytes()); cam = ph["cam"]; u, nat = cam[:, 3:6], cam[:, 6:9]; w = ph["coco_cam"][ph["half"] == 1].mean(0).astype(float); w /= w.sum(); E = de(KL); bare = natural_without_table(u, tab); rows = []; leaf = cam[:, 2] == 41
    for i in range(24):
        cube = load(luts, i)["cube"]; a, b = (E(*lab(new_model.predict(lutcheck.stages(got[n, i]), u, MODEL, tab)).T, *lf.target_lab(cube, j).T) for n, j in (("rms", nat), ("rms-no-table", bare)))
        rows.append([rms(a, w), rms(b, w), rms(a[leaf], np.full(leaf.sum(), 1 / leaf.sum())), rms(b[leaf], np.full(leaf.sum(), 1 / leaf.sum()))]); print(i, *np.round(rows[-1], 2))
    print("mean: score with the present cameras' missing table, without the need for it; the same for foliage:", np.mean(rows, 0).round(2), "medians", np.median(rows, 0).round(2))


def judge(luts, photos, run, out):
    """All numbers use the odd photos of COCO, which no fit saw, and the colors of the comparison run, which no fit or model used."""
    ph = np.load(photos); names_ = []; tab = tables(); got = pickle.loads(Path(out).read_bytes()); cam = ph["cam"]; u, nat, group = cam[:, 3:6], cam[:, 6:9], cam[:, 2]
    H = ph["coco_cam"][ph["half"] == 1].astype(float); H /= H.sum(1, keepdims=True); w = H.mean(0); E, SH = de(KL), SHIPPED; names = [n for n in CANDIDATES if n != "rms-no-table" and any(k[0] == n for k in got)]
    normal = {g: group == 40 + k for k, g in enumerate(("skin", "foliage", "sky and water", "neutrals", "warm indoor light", "night", "other"))}
    camera = readings(run, cam)
    def numbers(rgb, target):
        x = lab(rgb); ok = np.isfinite(x).all(1); e, s = (np.where(ok, f(*np.nan_to_num(x).T, *target.T), 0) for f in (E, SH)); ww = w * ok / (w * ok).sum(); per = np.sqrt((H * ok) @ (e * e) / (H @ ok))
        return dict(score=rms(e, ww), mean00=s @ ww, seen=(per > VISIBLE).mean(), p95photo=np.percentile(per, 95), **{g: s[at & ok].mean() for g, at in normal.items()}, rare=s[(group < 40) & ok].mean(), red=lf.red_clip(rgb[ok], lf.target_rgb(CUBE, nat[ok])))
    table = {}; between = {}
    for i in range(24):
        global CUBE
        r = load(luts, i); names_.append(r["name"]); CUBE = r["cube"]; target = lf.target_lab(CUBE, nat); fits = {"shipped fit": r["old"], "shipped weights, new model": r["new"], **{n: got[n, i] for n in names if (n, i) in got}}
        pred = {n: new_model.predict(lutcheck.stages(f), u, MODEL, tab) for n, f in fits.items()}
        table[i] = {n: numbers(p, target) for n, p in pred.items()}; table[i]["shipped fit, in the camera"] = numbers(camera(i, 0), target); table[i]["shipped weights, new model, in the camera"] = numbers(camera(i, 1), target)
        a = lab(pred["shipped fit"]); between[i] = {n: np.sqrt(H @ E(*a.T, *lab(p).T) ** 2) for n, p in pred.items()}
    pickle.dump(dict(table=table, between=between, names=names_), open(Path(out).with_suffix(".judged.pkl"), "wb")); report(table, between, names_)


#: the photo score at which half of the observers saw a global change (ratings.py, the mean of Stokes et al.'s eight thresholds)
VISIBLE = 1.25


def report(table, between, lutnames):
    sets = {"the 12 test LUTs": range(12), "the 12 other LUTs": range(12, 24)}
    for title, idx in sets.items():
        for n in table[0]:
            idx_ = [i for i in idx if n in table[i]]
            if not idx_: continue
            keys = list(table[idx_[0]][n]); print(f"\n{title}, {len(idx_)}" if n == "shipped fit" else "", end="\n" if n == "shipped fit" else "")
            if n == "shipped fit": print(f"{'':42s} " + " ".join(f"{k[:9]:>9s}" for k in keys) + "  better  old-new, median photo")
            m = [np.mean([table[i][n][k] for i in idx_]) for k in keys]; b = sum(table[i][n]["score"] < table[i]["shipped fit"]["score"] for i in idx_)
            print(f"{n:42s} " + " ".join(f"{v:9.3f}" for v in m) + f"  {b:3d}" + (f"  {np.mean([np.median(between[i][n]) for i in idx_]):.2f}, over {VISIBLE}: {np.mean([(between[i][n] > VISIBLE).mean() for i in idx_]):.0%}" if n in between[idx_[0]] else ""))
    print("\nphoto score by LUT"); ns = list(table[0]); print(" " * 30 + " ".join(f"{n[-14:]:>14s}" for n in ns)); [print(f"{lutnames[i][:29]:30s}" + " ".join(f"{table[i][n]['score']:14.2f}" if n in table[i] else " " * 14 for n in ns)) for i in table]


if __name__ == "__main__":
    t = np.array([[50, 2.6772, -79.7751], [55, 0, -82.7485]]); assert abs(de(1.)(*t[0], *t[1]) - SHIPPED(*t[0], *t[1])) < 1e-12 and de(2.)(50., 0., 0., 60., 0., 0.) * 2 - SHIPPED(50., 0., 0., 60., 0., 0.) < 1e-12
    {"split": split, "fit": fit, "judge": judge, "limit": limit, "table": table}[sys.argv[1]](*sys.argv[2:])
