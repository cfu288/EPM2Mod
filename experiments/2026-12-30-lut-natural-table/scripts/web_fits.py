"""The website's fitter (web/scripts/lut_fit.mjs, bundled) on the 24 LUTs: times it and writes the fits for judge_new.py.

    python web_fits.py LUTS LUT_FIT.mjs OUT.pkl JOBS [EVALUATIONS]     EPM2_LUT_TABLES: the firmware's tables; EPM2_LUT_MODEL: the model data"""
import json, pickle, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import table_fits as F
old, lf = F.old, F.lf


def cube_file(luts, i):
    """The LUT as a .cube file beside its pickle."""
    path = Path(luts) / f"{i:02d}.cube"
    if not path.exists():
        t1, t3 = old.load(luts, i)["cube"]; path.write_text("".join(f"LUT_{d}_SIZE {t['size']}\n" for d, t in (("1D", t1), ("3D", t3)) if t) + "".join("%.9g %.9g %.9g\n" % tuple(v) for t in (t1, t3) if t for v in t["data"].reshape(-1, 3)))
    return str(path)


def one(job):
    i, luts, mjs, n = job; path = cube_file(luts, i); run = subprocess.run(["node", mjs, "fit", path, *(["--settings", json.dumps({"fitNfev": int(n)})] if n else [])], check=True, capture_output=True, text=True)
    f = json.loads(run.stdout); f["natural_regions"] = f.pop("naturalRegions"); f["G"] = np.array(f["G"]); f["P"] = [v / 128 for v in lf.renormalise(f["A"])]; return i, f


if __name__ == "__main__":
    luts, mjs, out, jobs = sys.argv[1:5]; [cube_file(luts, i) for i in range(24)]; n = (sys.argv[5:] or [""])[0]; got = {}
    with ThreadPoolExecutor(int(jobs)) as pool:
        for i, f in pool.map(one, [(i, luts, mjs, n) for i in range(24)]): got["new", i] = f; print(i, round(f["seconds"], 1), "s", "table on" if f["natural_regions"] else "off", round(f["gray"], 2), {k: round(v) for k, v in f["costs"].items()}, flush=True)
    Path(out).write_bytes(pickle.dumps(got)); s = [f["seconds"] for f in got.values()]; print(f"seconds: median {np.median(s):.1f}, most {max(s):.1f}")
