"""The 12 test LUTs fitted with the shipped model and with a new one: what the camera would show. No camera needed.

    python experiments/2026-12-30-lut-refine/scripts/new_model_luts.py readings.pkl JOBS

The camera's colours of the present fits are measured (run 12). Those of the new fits are predicted: the new model plus, for each patch, the
miss of the new model on the present fit, held constant. The new form is in camera-run/new_model.py; the shipped file is not changed."""
import pickle, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest import mock
import numpy as np
from epm2mod import lutcheck, lutfit as lf
sys.path.insert(0, str(Path(__file__).parents[1] / "camera-run"))
from new_model import MODEL as NEW, predict as new_model_predict, render_pre

D = pickle.load(open(sys.argv[1], "rb")); OLD, TABLES = D["model"], D["tables"]; MODEL = {**OLD, **NEW}
U = np.array(OLD["patches"]["u"], float).reshape(-1, 3); SETTINGS = lf.load_settings(Path("data/films/lut-fit-settings.json"))

def predict(fit, off=0.0): return new_model_predict(fit, U, OLD, TABLES, off)


def one(name):
    cube = next(r["cube"] for r in D["rows"] if r["family"] == "luts" and r["name"] == name); t = time.time()
    a = lf.fit_lut(OLD, TABLES, cube, SETTINGS); old_s = time.time() - t; t = time.time()
    with mock.patch.object(lf, "render_pre", render_pre): return cube, a, old_s, lf.fit_lut(MODEL, TABLES, cube, SETTINGS), time.time() - t


if __name__ == "__main__":
    rows = {r["name"]: r for r in D["rows"] if r["family"] == "luts"}; kind = np.array(OLD["patches"]["kind"]); test = np.isin(kind, lf.TEST_KINDS); jpg = np.array(OLD["patches"]["jpg"], float).reshape(-1, 3); out = []; lab = lutcheck._lab
    with ProcessPoolExecutor(int(sys.argv[2])) as pool: got = list(pool.map(one, rows))
    print(f"{'LUT':24s} present fit, measured | present fit, new model | new fit, predicted | new fit, own estimate    (mean / 95 % / largest; then skin, neutrals, saturated)")
    for (name, r), (cube, a, sa, b, sb) in zip(rows.items(), got):
        target = lf.target_lab(cube, jpg); m = lf.load_model(MODEL, TABLES); ok = test & np.isfinite(r["rgb"][:, 0])
        with mock.patch.object(lf, "render_pre", render_pre): off = np.nan_to_num(lf.measured_offset(m, r["fit"], r["rgb"], U))
        C = np.hypot(target[:, 1], target[:, 2]); g = (ok, ok & (kind == 8), ok & (C < 5), ok & (C >= 30)); line = []
        for rgb in (r["rgb"], predict(r["fit"]), predict(b, off), predict(b)): e = lutcheck._de(lab(rgb), target); line.append([e[ok].mean(), np.percentile(e[ok], 95), e[ok].max()] + [e[q].mean() if q.any() else np.nan for q in g[1:]])
        out.append(line + [[sa, sb]]); print(f"{name:24s} " + " | ".join("{:.2f} / {:.2f} / {:.1f}  ({:.2f} {:.2f} {:.2f})".format(*v) for v in line) + f" | same settings again: {np.abs(np.array(a['gain']) - r['fit']['gain'])} gain steps | {sa:.0f} s, {sb:.0f} s", flush=True)
    v = np.array([x[:4] for x in out]); print("median".ljust(24), " | ".join("{:.2f} / {:.2f} / {:.1f}  ({:.2f} {:.2f} {:.2f})".format(*np.nanmedian(v[:, k], 0)) for k in range(4)), "| better for", int((v[:, 2, 0] < v[:, 0, 0]).sum()), "of", len(v), "LUTs in the mean,", int((v[:, 2, 1] < v[:, 0, 1]).sum()), "in the 95 %")
    print("fit time, median:", np.median([x[4][0] for x in out]).round(1), "s with the shipped model,", np.median([x[4][1] for x in out]).round(1), "s with the new one")
