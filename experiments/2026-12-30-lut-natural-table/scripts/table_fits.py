"""The fits with one photo score and with Natural's 12-region table, against the shipped fits. No camera needed.

    python table_fits.py fit LUTS PHOTOS.npz OUT.pkl JOBS         fit the 24 LUTs in each way that is not in OUT yet
    python table_fits.py judge LUTS PHOTOS.npz OUT.pkl            the table of NOTES.md

LUTS, PHOTOS.npz: from experiments/2026-12-30-lut-score/scripts (fits.py split, photos.py). Set EPM2_STOCK to the folder of the stock firmware."""
import functools, os, pickle, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from unittest import mock
import numpy as np
HERE = Path(__file__).resolve(); sys.path.insert(0, str(HERE.parents[2] / "2026-12-30-lut-score/scripts"))
import fits as old  # noqa: E402  (the score, the weights, the shipped settings)
from epm2mod import container, lutcheck, lutfit as lf  # noqa: E402

#: name: (photo score, table on, four starts)
WAYS = {"score only": (True, False, False), "table only": (False, True, False), "both": (True, True, False), "both, 4 starts": (True, True, True), "score only, 4 starts": (True, False, True)}
UNSTABLE = (16, 19)     # their fits move by more than 0.30 when the LUT moves by a quarter of a code (experiments/2026-12-30-lut-score)


@functools.cache
def tables(on):
    """The firmware's tables; off: with a 12-region table that has no region on."""
    t = lf.firmware_tables(container.parse(next(old.STOCK.glob("*1600*")).read_bytes()).blocks[0].payload); return t if on else {**t, "regions": [0] * lf.REGION_WORDS}


def one(job):
    way, i, luts, data, tab = job; score, on, four = WAYS[way]; t = time.time()
    with mock.patch.object(lf, "de2000", old.de(old.KL if score else 1.0)):
        fit = lf.fit_lut(data, tab, old.load(luts, i)["cube"], {**old.SETTINGS, "saturationStart": four})
    return way, i, {k: v for k, v in fit.items() if k not in ("predicted", "de")}, time.time() - t


def fit(luts, photos, out, jobs):
    ph = np.load(photos); out = Path(out); got = pickle.loads(out.read_bytes()) if out.exists() else {}; data = {s: old.weighted(ph, "coco" if s else "shipped") for s in (True, False)}; tab = {on: tables(on) for on in (True, False)}
    with ProcessPoolExecutor(int(jobs)) as pool:
        for f in as_completed([pool.submit(one, (w, i, luts, data[s], tab[on])) for w, (s, on, _) in WAYS.items() for i in range(24) if (w, i) not in got]):
            w, i, r, sec = f.result(); got[w, i] = r; out.write_bytes(pickle.dumps(got)); print(w, i, round(sec), "s", flush=True)


def picture(st, u, tab): m = lf.load_model(old.MODEL, tab); return np.clip(np.stack(lf.chroma_stored(*lf.render_pre(m, st["G"], st["gain"] * m["satPerGain"], st["S"], st["H"], st["P"], *u.T), st["cb"], st["cr"]), 1), 0, 255)


def ramps():
    """Gradients in sensor values: gray, sky, skin, leaves, sunset; 256 steps each."""
    stops = {"gray": ((2, 2, 2), (255, 255, 255)), "sky": ((40, 90, 180), (120, 170, 220), (225, 235, 245)), "skin": ((90, 50, 35), (200, 140, 110), (250, 215, 195)), "leaves": ((40, 60, 20), (110, 140, 50), (200, 210, 120)), "sunset": ((30, 50, 110), (150, 120, 150), (240, 150, 90), (250, 220, 150))}
    p = old.MODEL["patches"]; jpg, u = np.reshape(p["jpg"], (-1, 3)), np.reshape(p["u"], (-1, 3)); out = {}
    for n, s in stops.items():
        way = np.stack([np.interp(np.linspace(0, len(s) - 1, 256), range(len(s)), [c[k] for c in s]) for k in range(3)], 1); d = np.linalg.norm(way[:, None] - jpg, axis=2); i = np.argsort(d, 1)[:, :8]; d = np.take_along_axis(d, i, 1); w = 1 / (d + 1) ** 2; raw = np.maximum((w[..., None] * u[i]).sum(1) / w.sum(1)[:, None], 0)
        k = np.ones(31) / 31; out[n] = np.stack([np.convolve(np.pad(np.sqrt(raw[:, c]), 15, "edge"), k, "valid") for c in range(3)], 1) ** 2
    return out


def judge(luts, photos, out):
    ph = np.load(photos); got = pickle.loads(Path(out).read_bytes()); cam = ph["cam"]; u, nat, group = cam[:, 3:6], cam[:, 6:9], cam[:, 2]; H = ph["coco_cam"][ph["half"] == 1].astype(float); H /= H.sum(1, keepdims=True); w = H.mean(0)
    on, off = tables(True), tables(False); E = old.de(old.KL); lab = old.lab; nl = lab(nat); gray = np.hypot(nl[:, 1], nl[:, 2]) < 5; grads = ramps(); parts = {g: group == 40 + k for k, g in enumerate(("skin", "foliage", "sky"))}; T = {}
    for i in range(24):
        r = old.load(luts, i); t = lf.target_lab(r["cube"], nat); base = lab(picture(lutcheck.stages(r["old"]), u, off)); T[i] = {}
        fits = {"today": (r["old"], off), **{n: (got[n, i], on if WAYS[n][1] else off) for n in WAYS if (n, i) in got}, **{f"{n}, table off in the camera": (got[n, i], off) for n in WAYS if WAYS[n][1] and (n, i) in got}}
        for n, (f, tab) in fits.items():
            st = lutcheck.stages(f); x = lab(picture(st, u, tab)); e = E(*x.T, *t.T); per = np.sqrt(H @ (e * e)); d = np.hypot(x[:, 1] - t[:, 1], x[:, 2] - t[:, 2]); jump = max(np.linalg.norm(np.diff(picture(st, g, tab), axis=0), axis=1).max() for g in grads.values())
            T[i][n] = dict(score=np.sqrt(e * e @ w), cast=d[gray] @ w[gray] / w[gray].sum(), **{k: np.sqrt((e[a] ** 2).mean()) for k, a in parts.items()}, step=jump, per=per, x=x, target_step=0)
    names = list(max(T.values(), key=len)); use = [i for i in T if i not in UNSTABLE]; keys = ("score", "cast", "skin", "foliage", "sky", "step")
    print(f"{len(use)} LUTs. better / worse: photo score by more than {old.VISIBLE}; photos: share of the odd photos that get better / worse by more than that\n{'':36s}" + " ".join(f"{k + ' med':>11s} {'max':>5s}" for k in keys) + "  better worse  lower | photos better worse")
    for n in names:
        ii = [i for i in use if n in T[i]]; v = {k: np.array([T[i][n][k] for i in ii]) for k in keys}; o = np.array([T[i]["today"]["score"] for i in ii]); dp = np.concatenate([T[i][n]["per"] - T[i]["today"]["per"] for i in ii])
        print(f"{n:36s}" + " ".join(f"{np.median(v[k]):11.2f} {v[k].max():5.2f}" for k in keys) + f"  {(o - v['score'] > old.VISIBLE).sum():4d} {(v['score'] - o > old.VISIBLE).sum():5d} {(v['score'] < o).sum():6d} | {(dp < -old.VISIBLE).mean():8.1%} {(dp > old.VISIBLE).mean():6.1%}")
    for k in ("score", "cast", "skin", "foliage", "sky"):
        print(f"\n{k} by LUT\n{'':30s}" + " ".join(f"{n[:9] + n[-12:] if len(n) > 21 else n:>21s}" for n in names)); [print(f"{old.load(luts, i)['name'][:28]:28s}{'*' if i in UNSTABLE else ' '} " + " ".join(f"{T[i][n][k]:21.2f}" if n in T[i] else " " * 21 for n in names)) for i in T]


if __name__ == "__main__": {"fit": fit, "judge": judge}[sys.argv[1]](*sys.argv[2:])
