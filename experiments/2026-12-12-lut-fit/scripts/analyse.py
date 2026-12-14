"""Score the camera's developments of the LUT fit pack (make_pack.py here) against the model and the LUT targets.

A copy of ../../2026-12-01-lut-camera-test/scripts/analyse.py that reads and writes build/lut-fit in place of build/lut-test.

    uv run --group research --with colour-science python experiments/2026-12-12-lut-fit/scripts/analyse.py \\
        --checkout /path/to/epm2-tools /path/to/epm2-tools/build/fw-test/lut-fit

The folder holds the 13 JPEGs of one ART BKT development of PB130001: Natural, then ART 1 to 12 (file-name order).
Each is read with read_mock.py (copied first as lutfit-NN.JPG, so no earlier reading is overwritten). Per slot, per
colour group of web/packages/ui/src/lib/lut/groups.ts (mean / p95 ΔE2000):
  camera vs model   how well the model predicts the camera for this look (the model renders the reading's own raw values)
  camera vs target  how close the camera gets to the LUT (LUT slots)
  model vs target   what the page promised
Writes build/lut-fit/results.json and prints the tables. Natural against the reading the fits were made on is the
first line: it shows whether the development matches the earlier one (white balance, exposure).
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
ap = argparse.ArgumentParser()
ap.add_argument("--checkout", type=Path, default=ROOT)
ap.add_argument("jpegs", type=Path)
args = ap.parse_args()
CK = args.checkout.resolve()
FILM = CK / "experiments" / "2026-11-09-film-portra"
info = json.loads((CK / "build" / "lut-fit" / "lut-test.json").read_text())
files = sorted(p for p in args.jpegs.iterdir() if p.suffix.upper() == ".JPG")
assert len(files) == 13, f"{args.jpegs}: expected 13 JPEGs (Natural, ART 1-12), found {len(files)}"

tmp = Path(tempfile.mkdtemp(prefix="lutfit-"))
node = [str(ROOT / "tools" / "node.sh")]
subprocess.run(node + ["npx", "rolldown", "scripts/lut_fit.mjs", "--format", "esm", "--platform", "node", "-o", str(tmp / "lut_fit.mjs")],
               cwd=ROOT / "web", check=True, capture_output=True)
os.environ["MODEL2_CALIB"] = "model3.npz"
sys.argv = ["x"]
os.chdir(FILM)
sys.path.insert(0, str(FILM))
import model2 as M2  # noqa: E402
from mocklib import de, lab, load  # noqa: E402


def groups(target_lab, kind, d):
    p = tmp / "patches.json"
    p.write_text(json.dumps({"lab": np.nan_to_num(target_lab).ravel().tolist(), "kind": kind.tolist(), "de": [None if np.isnan(x) else float(x) for x in d]}))
    out = subprocess.run(node + ["node", str(tmp / "lut_fit.mjs"), "score", str(p)], cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


readings = []
for i, f in enumerate(files):
    name = f"lutfit-{i:02d}"
    shutil.copy(f, tmp / f"{name}.JPG")
    r = subprocess.run([sys.executable, "-I", "read_mock.py", str(tmp / f"{name}.JPG")], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{f.name}: read_mock.py failed\n{r.stdout}{r.stderr}")
    readings.append(load(name))

An = load("A_natural")
nat = readings[0]
ok = nat["ok"] & np.isfinite(An["jpg"]).all(1)
d0 = de(lab(nat["jpg"][ok]), lab(An["jpg"][ok]))
print(f"Natural now against the reading the fits used: ΔE mean {d0.mean():.2f} p95 {np.percentile(d0, 95):.2f} (n={ok.sum()})")
results = {"natural_vs_fit_reading": {"mean": float(d0.mean()), "p95": float(np.percentile(d0, 95))}, "slots": []}
for slot, d in zip(info["slots"], readings[1:]):
    z = np.load(CK / slot["fit"])
    okk = d["ok"]
    cam = np.full((len(okk), 3), np.nan)
    cam[okk] = lab(d["jpg"][okk])
    model = np.full_like(cam, np.nan)
    model[okk] = lab(M2.render(d["u"][okk], z["G"], int(z["gain"]), z["S"], z["H"], z["P"], M2.chroma_of(z)))
    target = np.array([[np.nan] * 3 if t is None else t for t in slot["target_lab"]]) if slot["target_lab"] else None
    ref = target if target is not None else model  # the groups follow the colour the look should give
    row = {"art": slot["art"], "name": slot["name"]}
    pairs = [("camera vs model", cam, model)] + ([("camera vs target", cam, target), ("model vs target", model, target)] if target is not None else [])
    print(f"\nART {slot['art']} {slot['name']} ({slot['source']})")
    for label, a, b in pairs:
        dd = de(np.nan_to_num(a), np.nan_to_num(b))
        dd[~(np.isfinite(a).all(1) & np.isfinite(b).all(1))] = np.nan
        s = groups(ref, d["kind"], dd)
        row[label] = s
        print(f"  {label:17s} grade {s['grade']:11s} natural {s['natural']['mean']:.2f}/{s['natural']['p95']:.2f} | "
              + ", ".join(f"{g['label'].lower()} {g['mean']:.2f}/{g['p95']:.2f}" for g in s["groups"]))
    results["slots"].append(row)
(CK / "build" / "lut-fit" / "results.json").write_text(json.dumps(results, indent=1))
print("\nwrote", CK / "build" / "lut-fit" / "results.json")
