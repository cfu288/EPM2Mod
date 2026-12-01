"""Compare the two LUT fitters: Python (experiments/2026-11-22-lut-import/scripts/fit_lut.py) and TypeScript
(web/packages/ui/src/lib/lut, through web/scripts/lut_fit.mjs). A local tool, not a CI check.

    uv run --group research --with colour-science python web/scripts/compare_lut_fit.py \\
        [--checkout /path/to/epm2-tools] LUT.cube [LUT.cube ...]

For each LUT it fits with both (a Python fit already made under the name cmp-NAME is reused, with the run time from
its report) and prints: the parameter differences, ΔE2000 between the two fits' predictions (both rendered by the
Python model), each fit's grade and its ΔE per colour group (one grouping module, groups.ts, scores both), the bytes
in which the two look records differ, and the run times. --checkout is the checkout with the files git does not keep
(build/blocks/, the experiment's out/, fit_lut.py); default: this one. Run export_lut_model.py first.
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

ROOT = Path(__file__).resolve().parents[2]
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
import chroma as C  # noqa: E402
import colour  # noqa: E402
from fit_xp9 import renormalise  # noqa: E402
import model2 as M2  # noqa: E402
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
FIELDS = [(0, 4, "slot, kind"), (4, 20, "name"), (20, 22, "gain"), (22, 34, "six-axis S"), (34, 46, "six-axis H"),
          (46, 64, "art matrix"), (64, 161, "chroma curves"), (164, 678, "red curve"), (678, 1192, "green curve"),
          (1192, 1706, "blue curve")]


def groups_of(target_lab, d):
    p = tmp / "patches.json"
    p.write_text(json.dumps({"lab": target_lab.ravel().tolist(), "kind": kind.tolist(), "de": d.tolist()}))
    out = subprocess.run(node + ["node", str(bundle), "score", str(p)], cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def predict(z):
    return np.clip(C.apply(M2.render(u, z["G"], int(z["gain"]), z["S"], z["H"], z["P"], None, clip=False), z["cb"], z["cr"], stored=True), 0, 255)


def record_of(z):
    fit = {"G": z["G"], "gain": np.array(z["gain"]), "S": z["S"], "H": z["H"], "A": z["A"],
           "Cb": np.array([z["cb"][0], z["cb"][1]]), "Cb_slope17": z["cb"][2],
           "Cr": np.array([z["cr"][0], z["cr"][1]]), "Cr_slope17": z["cr"][2]}
    return encode_record(colour_look(fit, 0, "LUT", "compare"))


for lut in args.luts:
    name = f"cmp-{lut.stem}"
    npz, report = LUTDIR / "out" / f"fit_{name}.npz", LUTDIR / "out" / f"{name}_report.txt"
    if not npz.exists():
        subprocess.run([sys.executable, "-I", str(FIT_LUT), "--lut", str(lut.resolve()), "--name", name], cwd=FILM, check=True,
                       env={**os.environ, "OMP_NUM_THREADS": "2"})
    py_seconds = float(re.search(r"(\d+) s\n", report.read_text()).group(1))
    zp = np.load(npz)
    py = {"G": zp["G"], "gain": int(zp["gain"]), "S": zp["S"], "H": zp["H"], "A": zp["A"], "P": zp["P"],
          "cb": (zp["Cb"][0], zp["Cb"][1], zp["Cb_slope17"]), "cr": (zp["Cr"][0], zp["Cr"][1], zp["Cr_slope17"])}
    t0 = time.time()
    out = subprocess.run(node + ["node", str(bundle), "fit", str(lut.resolve())], cwd=ROOT, check=True, capture_output=True, text=True)
    t = json.loads(out.stdout)
    A = np.array(t["A"]).reshape(3, 3)
    ts = {"G": np.array(t["G"]), "gain": t["gain"], "S": np.array(t["S"], float), "H": np.array(t["H"], float), "A": A,
          "P": renormalise(A) / 128.0, "cb": tuple(np.array(t["cb"][k]) for k in "xys"), "cr": tuple(np.array(t["cr"][k]) for k in "xys")}
    # the target as fit_lut.py makes it
    table = colour.read_LUT(str(lut))
    target = lab(np.clip(np.asarray(table.apply(np.clip(jpg / 255.0, 0, 1)), float), 0, 1) * 255)
    pp, pt = predict(py), predict(ts)
    between = de(lab(pp), lab(pt))
    nat = kind == 5
    gp, gt = groups_of(target, de(lab(pp), target)), groups_of(target, de(lab(pt), target))
    rp, rt = record_of(py), base64.b64decode(t["record"])
    rp_ts = record_of(ts)
    diff = [i for i in range(len(rp)) if rp[i] != rt[i]]
    print(f"\n== {lut.name}  (Python {py_seconds:.0f} s, TypeScript {t['seconds']:.1f} s in Node)")
    print(f"  parameters: gain {py['gain']} vs {t['gain']}; S {py['S'].astype(int).tolist()} vs {t['S']}; H {py['H'].astype(int).tolist()} vs {t['H']}")
    print(f"              art table {py['A'].ravel().tolist()} vs {A.ravel().tolist()}")
    print(f"              tone curves max |difference| {np.abs(py['G'] - ts['G']).max():.1f} of 1023 (mean {np.abs(py['G'] - ts['G']).mean():.1f});"
          f" chroma y max |difference| Cb {np.abs(py['cb'][1] - ts['cb'][1]).max():.0f} Cr {np.abs(py['cr'][1] - ts['cr'][1]).max():.0f}")
    print(f"  ΔE between the two fits' predictions: natural mean {between[nat].mean():.2f} p95 {np.percentile(between[nat], 95):.2f};"
          f" all mean {between.mean():.2f} max {between.max():.2f}")
    print(f"  grade: Python {gp['grade']} (natural {gp['natural']['mean']:.2f}, p95 {gp['natural']['p95']:.2f}) |"
          f" TypeScript {gt['grade']} (natural {gt['natural']['mean']:.2f}, p95 {gt['natural']['p95']:.2f})")
    print(f"  {'group':22s} {'Python mean/p95':>16s} {'TS mean/p95':>14s}")
    tsg = {g["id"]: g for g in gt["groups"]}
    for g in gp["groups"]:
        h = tsg.get(g["id"], {"mean": float("nan"), "p95": float("nan")})
        print(f"  {g['label']:22s} {g['mean']:7.2f} / {g['p95']:5.2f}  {h['mean']:6.2f} / {h['p95']:5.2f}")
    fields = sorted({f for lo, hi, f in FIELDS for i in diff if lo <= i < hi})
    print(f"  records: {len(diff)} of {len(rp)} bytes differ ({', '.join(fields) or 'none'});"
          f" the TS fit encoded by Python is {'byte-equal' if rp_ts == rt else 'DIFFERENT'} to the TS record")
