"""The new fitter (lutfit.fit_lut) on the 24 LUTs, for table_fits.py judge.

    python new_fits.py LUTS PHOTOS.npz OUT.pkl JOBS [STARTS [SHARE]]      STARTS: 3 or 4; SHARE: leave out the rarest patches that hold less than this share of the pixels together"""
import pickle, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import numpy as np
import table_fits as F
old, lf = F.old, F.lf


def data(photos, share=0.):
    d = old.weighted(np.load(photos), "coco"); w = np.array(d["patches"]["weight"]); rare = np.argsort(w); cut = rare[np.cumsum(w[rare]) <= share * w.sum()]; w[cut] = 0; return {**d, "patches": {**d["patches"], "kind": old.MODEL["patches"]["kind"], "weight": w.tolist()}}


def one(job): i, luts, d, tab, four = job; t = time.time(); f = lf.fit_lut(d, tab, old.load(luts, i)["cube"], {**old.SETTINGS, "saturationStart": four}); return i, {k: v for k, v in f.items() if k not in ("predicted", "de")}, time.time() - t


if __name__ == "__main__":
    luts, photos, out, jobs = sys.argv[1:5]; four = sys.argv[5:6] == ["4"]; d = data(photos, float(sys.argv[6]) if len(sys.argv) > 6 else 0.); print((np.array(d["patches"]["weight"]) > 0).sum(), "patches"); got = {}
    with ProcessPoolExecutor(int(jobs)) as pool:
        for f in as_completed([pool.submit(one, (i, luts, d, F.tables(True), four)) for i in range(24)]): i, r, sec = f.result(); got["new", i] = r; Path(out).write_bytes(pickle.dumps(got)); print(i, round(sec), "s", "table on" if r["natural_regions"] else "off", {k: (round(v), round(r["grays"][k], 2)) for k, v in r["costs"].items()}, flush=True)
