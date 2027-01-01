"""Why the fit of a LUT that lifts black stops in a bad place, and what helps: the fit with other first stages.

    python solver.py LUTS PHOTOS.npz JOBS INDEX...

A tone curve that starts at T0 above 0 jumps from T0 to -T0 where a channel of the matrix crosses 0; the solver's differences do not
see the jump. plain: 4 starts as they are; robust: each start first with the shipped fit's loss (scale 3), then the photo score; smooth: each
start first without the jump (the curve's first value fades in over 40 steps)."""
import sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
import table_fits as F, new_fits as N
old, lf = F.old, F.lf
lm, odd = lf.lm, lf.odd


def smooth(t, x): return odd(t, x) if t[0] == 0 else odd(t, x) - np.where(x < 0, -1., 1.) * t[0] * np.exp(-np.abs(x) / 40)


def first(way):
    def go(fun, x0, lo, hi, nfev, fs, cheap=None, it=None):
        if cheap is not None and way == "robust": x0 = lm(fun, x0, lo, hi, 100, 3., cheap)[0]
        if cheap is not None and way == "smooth": lf.odd = smooth; x0 = lm(fun, x0, lo, hi, 100, fs, cheap)[0]; lf.odd = odd
        return lm(fun, x0, lo, hi, nfev, fs, cheap, it)
    return go


def one(job): way, i, luts, d, tab = job; lf.lm = first(way); t = time.time(); f = lf.fit_lut(d, tab, old.load(luts, i)["cube"], {**old.SETTINGS, "saturationStart": True}); return way, i, f, time.time() - t


if __name__ == "__main__":
    luts, photos, jobs, *at = sys.argv[1:]; d = N.data(photos, .005)
    with ProcessPoolExecutor(int(jobs)) as pool:
        for f in as_completed([pool.submit(one, (w, int(i), luts, d, F.tables(True))) for i in at for w in ("plain", "robust", "smooth")]): w, i, r, sec = f.result(); print(i, w, round(sec), "s", r["natural_regions"], {k: round(v) for k, v in r["costs"].items()}, flush=True)
