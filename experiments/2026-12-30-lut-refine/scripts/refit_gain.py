"""What one correction from the camera would gain for the 24 LUTs with a camera reading: each fit is corrected by
``lutfit.fit_lut`` with its measured colours, and the prediction is compared with the measured error. No camera needed.

    python experiments/2026-12-30-lut-refine/scripts/refit_gain.py readings.pkl JOBS"""
import json, pickle, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from epm2mod import lutcheck, lutfit, lutrefine

D = pickle.load(open(sys.argv[1], "rb"))
model, tables = D["model"], D["tables"]
old = np.array(model["patches"]["jpg"], float).reshape(-1, 3)
jpg = np.where(np.isfinite(D["natural"]), D["natural"], old)
data = {**model, "patches": {**model["patches"], "jpg": jpg.ravel().tolist()}}
kind = model["patches"]["kind"]
settings = lutfit.load_settings(Path("data/films/lut-fit-settings.json"))

def one(i):
    r = D["rows"][i]; target = lutfit.target_lab(r["cube"], jpg)
    before = lutrefine._means(target, kind, lutcheck.color_difference(r["rgb"], target))
    fit = lutfit.fit_lut(data, tables, r["cube"], settings, anchor=(r["fit"], r["rgb"]))
    groups = {g["id"]: g["mean"] for g in fit["score"]["groups"]}
    return r["family"], r["name"], before, {g: groups[g] for g in before}

if __name__ == "__main__":
    todo = [i for i, r in enumerate(D["rows"]) if r["cube"] is not None]
    out = []
    with ProcessPoolExecutor(int(sys.argv[2])) as pool:
        for f, n, b, a in pool.map(one, todo):
            out.append((lutrefine.error_of(b), lutrefine.error_of(a)))
            print(f"{f:12s} {n:18s} error {out[-1][0]:.2f} -> {out[-1][1]:.2f}  " + "  ".join(f"{g} {b[g]:.2f} -> {a[g]:.2f}" for g in b), flush=True)
    b, a = np.array(out).T
    print(f"median {np.median(b):.2f} -> {np.median(a):.2f}; {int((b - a >= lutrefine.MIN_GAIN).sum())} of {len(b)} predict a gain of {lutrefine.MIN_GAIN} or more")
