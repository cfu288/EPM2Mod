"""How near the camera's color stages can come to the grays of a LUT when nothing else counts: a fit on the grays alone.

    python gray_reach.py LUTS INDEX [INDEX ...]     prints the gray error (lutfit GRAY_LIMIT) of the four fits"""
import sys
import numpy as np
import table_fits as F
old, lf = F.old, F.lf

if __name__ == "__main__":
    d = old.MODEL; p = d["patches"]; w, kind = np.array(p["weight"]), np.array(p["kind"]); lab = old.lab(np.reshape(p["jpg"], (-1, 3))); near = np.hypot(lab[:, 1], lab[:, 2]) < 5; ramp = kind == 2
    only = np.where(near, w, 0); only[ramp] += only.sum() / ramp.sum(); only *= w.sum() / only.sum(); shares = {**p, "weight": w.tolist()}; gray = {**p, "weight": only.tolist()}
    for i in map(int, sys.argv[2:]):
        r = old.load(sys.argv[1], i)
        for n, q in (("photographs", shares), ("grays alone", gray)): f = lf.fit_lut({**d, "patches": q}, F.tables(True), r["cube"], {"fitNfev": 160}); print(r["name"], "| fitted to", n, {k: round(v, 2) for k, v in f["grays"].items()}, flush=True)
