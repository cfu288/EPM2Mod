"""Compare the LUT fitters. A local tool, not a CI check.

    uv run --group research --with colour-science python experiments/2026-12-01-lut-camera-test/scripts/compare_lut_fit.py \\
        [--checkout /path/to/epm2-tools] LUT.cube [LUT.cube ...]

Three fits of each LUT:
  TS      the browser's fitter (web/packages/ui/src/lib/lut, through web/scripts/lut_fit.mjs, in Node);
  Py-LM   the same algorithm in Python (web/scripts/fit_lut_lm.py): it should give the same record, byte for byte;
  scipy   experiments/2026-11-22-lut-import/scripts/fit_lut.py (scipy's least_squares), for reference; a fit already
          made under the name cmp-NAME is reused, with the run time from its report.
It prints, per LUT:
  - model parity: every fit rendered by model.ts (TS) and by model2.py on all test patches, ΔE2000 between the two
    renders (mean, max): the two camera models must agree to floating-point noise;
  - target parity: the LUT applied by cube.ts against colour-science's reading of it, ΔE (mean, max);
  - for each fit: the grade and ΔE per colour group (groups.ts scores every fit; target: colour-science's), time;
  - TS against Py-LM: the record bytes that differ and ΔE between their predictions; TS against scipy the same.
--checkout is the checkout with the files git does not keep (build/blocks/, the experiment's out/, fit_lut.py);
default: this one. Run export_lut_model.py first.
"""

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
ap = argparse.ArgumentParser()
ap.add_argument("--checkout", type=Path, default=ROOT)
ap.add_argument("luts", nargs="+", type=Path)
args = ap.parse_args()
sys.stdout.reconfigure(line_buffering=True)  # each LUT shows as soon as it is compared
FILM = args.checkout.resolve() / "experiments" / "2026-11-09-film-portra"
LUTDIR = FILM.parent / "2026-11-22-lut-import"
FIT_LUT = LUTDIR / "scripts" / "fit_lut.py"

os.environ["MODEL2_CALIB"] = "model3.npz"
sys.argv = ["x"]
os.chdir(FILM)
sys.path.insert(0, str(FILM))
sys.path.insert(0, str(ROOT / "cli" / "src"))
sys.path.insert(0, str(ROOT / "web" / "scripts"))
import chroma as C  # noqa: E402
import colour  # noqa: E402
import fit_lut_lm as LM  # noqa: E402
import model2 as M2  # noqa: E402
from fit_xp9 import renormalise  # noqa: E402
from mocklib import de, lab, load  # noqa: E402

from epm2mod.looks.lookfile import encode_record  # noqa: E402
from epm2mod.looks.lookpack import colour_look  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="lutcmp-"))
bundle = tmp / "lut_fit.mjs"
node = [str(ROOT / "tools" / "node.sh")]
subprocess.run(node + ["npx", "rolldown", "scripts/lut_fit.mjs", "--format", "esm", "--platform", "node", "-o", str(bundle)],
               cwd=ROOT / "web", check=True, capture_output=True)
Am = load("A_natural")
ok = np.isfinite(Am["u"][:, 0]) & np.isfinite(Am["jpg"]).all(1)
u, jpg, kind = Am["u"][ok], Am["jpg"][ok], Am["kind"][ok]
nat = kind == 5
FIELDS = [(0, 4, "slot, kind"), (4, 20, "name"), (20, 22, "gain"), (22, 34, "six-axis S"), (34, 46, "six-axis H"),
          (46, 64, "art matrix"), (64, 161, "chroma curves"), (164, 678, "red curve"), (678, 1192, "green curve"),
          (1192, 1706, "blue curve")]
lm_data, lm_fw = LM.load_inputs()


def run_node(*a):
    out = subprocess.run(node + ["node", str(bundle), *map(str, a)], cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def groups_of(target_lab, d):
    p = tmp / "patches.json"
    p.write_text(json.dumps({"lab": target_lab.ravel().tolist(), "kind": kind.tolist(), "de": d.tolist()}))
    return run_node("score", p)


def fit_of(G, gain, S, H, A, cb, cr):
    """A fit as model2.py and the encoders take it; cb, cr: (x, y, slope[17])."""
    A = np.array(A).reshape(3, 3)
    return {"G": np.asarray(G, float), "gain": int(gain), "S": np.asarray(S, float), "H": np.asarray(H, float), "A": A,
            "P": renormalise(A) / 128.0, "cb": tuple(np.asarray(v) for v in cb), "cr": tuple(np.asarray(v) for v in cr)}


def predict(z):
    return np.clip(C.apply(M2.render(u, z["G"], z["gain"], z["S"], z["H"], z["P"], None, clip=False), z["cb"], z["cr"], stored=True), 0, 255)


def predict_ts(z):
    st = {"u": u.ravel().tolist(), "G": z["G"].tolist(), "gain": z["gain"], "S": z["S"].tolist(), "H": z["H"].tolist(),
          "P": z["P"].ravel().tolist(), "cb": dict(zip("xys", (v.tolist() for v in z["cb"]))), "cr": dict(zip("xys", (v.tolist() for v in z["cr"])))}
    (tmp / "stages.json").write_text(json.dumps(st))
    return np.array(run_node("render", tmp / "stages.json")).reshape(-1, 3)


def record_of(z):
    fit = {"G": z["G"], "gain": np.array(z["gain"]), "S": z["S"], "H": z["H"], "A": z["A"],
           "Cb": np.array([z["cb"][0], z["cb"][1]]), "Cb_slope17": z["cb"][2],
           "Cr": np.array([z["cr"][0], z["cr"][1]]), "Cr_slope17": z["cr"][2]}
    return encode_record(colour_look(fit, 0, "LUT", "compare"))


def bytes_differ(a, b):
    diff = [i for i in range(len(a)) if a[i] != b[i]]
    fields = sorted({f for lo, hi, f in FIELDS for i in diff if lo <= i < hi})
    return f"{len(diff)} of {len(a)} bytes" + (f" ({', '.join(fields)})" if fields else "")


def stats(d, mask=None):
    d = d if mask is None else d[mask]
    return f"mean {d.mean():.3g} max {d.max():.3g}"


for lut in args.luts:
    name = f"cmp-{lut.stem}"
    npz, report = LUTDIR / "out" / f"fit_{name}.npz", LUTDIR / "out" / f"{name}_report.txt"
    if not npz.exists():
        subprocess.run([sys.executable, "-I", str(FIT_LUT), "--lut", str(lut.resolve()), "--name", name], cwd=FILM, check=True,
                       env={**os.environ, "OMP_NUM_THREADS": "2"})
    zp = np.load(npz)
    fits, seconds = {}, {}
    fits["scipy"] = fit_of(zp["G"], zp["gain"], zp["S"], zp["H"], zp["A"], (zp["Cb"][0], zp["Cb"][1], zp["Cb_slope17"]),
                           (zp["Cr"][0], zp["Cr"][1], zp["Cr_slope17"]))
    seconds["scipy"] = float(re.search(r"(\d+) s\n", report.read_text()).group(1))
    t = run_node("fit", lut.resolve())
    fits["TS"] = fit_of(t["G"], t["gain"], t["S"], t["H"], t["A"], [t["cb"][k] for k in "xys"], [t["cr"][k] for k in "xys"])
    seconds["TS"], ts_record = t["seconds"], base64.b64decode(t["record"])
    t0 = time.time()
    f = LM.fit_lut(lm_data, lm_fw, LM.parse_cube(lut.read_text()))
    seconds["Py-LM"] = time.time() - t0
    fits["Py-LM"] = fit_of(f["G"], f["gain"], f["S"], f["H"], f["A"], [f["cb"][k] for k in "xys"], [f["cr"][k] for k in "xys"])

    target = lab(np.clip(np.asarray(colour.read_LUT(str(lut)).apply(np.clip(jpg / 255.0, 0, 1)), float), 0, 1) * 255)
    target_ts = np.array(run_node("target", lut.resolve())).reshape(-1, 3)
    pred = {k: predict(z) for k, z in fits.items()}
    print(f"\n== {lut.name}")
    print(f"  model parity (model.ts against model2.py, all {len(u)} patches, ΔE):")
    for k, z in fits.items():
        print(f"    {k:6s} fit: {stats(de(lab(predict_ts(z)), lab(pred[k])))}")
    print(f"  target parity (cube.ts against colour-science, ΔE): {stats(de(target_ts, target))}")
    for k in ("TS", "Py-LM", "scipy"):
        g = groups_of(target, de(lab(pred[k]), target))
        line = ", ".join(f"{x['label'].lower()} {x['mean']:.2f}/{x['p95']:.2f}" for x in g["groups"])
        print(f"  {k:6s} {g['grade']:11s} natural {g['natural']['mean']:.2f} (p95 {g['natural']['p95']:.2f}); {seconds[k]:.0f} s"
              f"; gain {fits[k]['gain']} S {fits[k]['S'].astype(int).tolist()} H {fits[k]['H'].astype(int).tolist()}")
        print(f"         groups (mean/p95): {line}")
    for k in ("Py-LM", "scipy"):
        d = de(lab(pred["TS"]), lab(pred[k]))
        print(f"  TS against {k}: records differ in {bytes_differ(ts_record, record_of(fits[k]))};"
              f" ΔE between the fits: natural {stats(d, nat)}, all {stats(d)}")
    print(f"  the TS fit encoded by Python is {'byte-equal' if record_of(fits['TS']) == ts_record else 'DIFFERENT'} to the TS record")
