"""Score the camera's ART BKT developments of the Fujifilm Camera Profiles test (NOTES.md §4) against the LUTs and the model.

    uv run --group research --with colour-science python experiments/2026-12-07-fuji-films/scripts/analyse.py \\
        --checkout /path/to/epm2-tools --luts "/path/to/FujifilmCameraProfiles/provia conversion luts" \\
        /path/to/epm2-tools/build/fw-test/fuji-films

Copied from ../2026-12-01-lut-camera-test/scripts/analyse.py. The folder holds the JPEGs of ten RAW Data Edit → ART BKT
runs with the 12 ART rows On: per RAW, Natural, then the 12 variants of ../test-pack.json in ART order. A run is the
JPEGs with one capture time (RAW Data Edit keeps the RAW's).

1. Every run: 13 frames, and each variant frame's ImageDescription is its name in the look list.
2. PB130001 (the synthetic test RAW): each frame is read with read_mock.py. Per variant, per colour group of
   web/packages/ui/src/lib/lut/groups.ts and per patch kind (mean ΔE2000):
     camera vs model   the model renders the reading's own raw values with the variant's fit
     camera vs target  the target is the LUT applied to this run's own Natural frame, patch by patch
     model vs target   what the fit promised
   then the acceptance criteria of NOTES.md §3 with PASS or FAIL. Per film it picks a variant: the one that passes
   every criterion with the lowest camera-vs-target natural colours, else the one with the fewest failures. A frame
   that the camera developed with another white balance than the Natural frame (read_mock.py's `wb`; the ART 6 entry,
   NOTES.md §9) has no valid target: it is scored, marked, and never picked.
3. The nine site RAWs: per scene and variant, mean ΔE2000 of the camera frame against the LUT applied to the same run's
   Natural frame (both at 400 px), and this Natural frame against the scene's Natural of the earlier batches.
--checkout holds what git does not keep (the experiment's out/, build/blocks/, .local/site-photos/).
Writes build/fw-test/fuji-films-results.json, and batch 4 into .local/site-photos/batches.json: the picked variant's
ART position holds its film id, the others "skip: NAME" (web/scripts/film_photos.py takes only catalogue ids).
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
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
ap = argparse.ArgumentParser()
ap.add_argument("--checkout", type=Path, default=ROOT)
ap.add_argument("--luts", type=Path, required=True)
ap.add_argument("jpegs", type=Path)
args = ap.parse_args()
CK = args.checkout.resolve()
FILM = CK / "experiments" / "2026-11-09-film-portra"
SYNTHETIC = "2026:11:09 14:54:20"  # PB130001's capture time
LUTS = {"nostalgic-neg": "Provia to Nostalgic Neg sRGB.cube", "classic-neg": "Provia to Classic Neg sRGB.cube",
        "bleach-bypass": "Provia to Bleach Bypass sRGB.cube"}
# ART 1 to 12: (catalogue id, name on the camera, fit), the film id is the fit's name without "-vN"
SLOTS = [(Path(s["fit"]).stem.rsplit("-v", 1)[0], s["name"], s["fit"])
         for s in json.loads((ROOT / "experiments" / "2026-12-07-fuji-films" / "test-pack.json").read_text())["looks"]]
KINDS = [("natural", [5]), ("hold-out", [9]), ("ColorChecker x5", [7]), ("skin", [8]), ("grays", [2, 6])]
# NOTES.md §3: the range of the 31 shipped colour films (docs/dev/film-emulation.md §4) and the model's floor
CRITERIA = [("camera vs model", "natural", 0.7), ("camera vs target", "natural", 1.36),
            ("camera vs target", "ColorChecker x5", 2.53), ("camera vs target", "skin", 1.78), ("camera vs target", "grays", 0.92)]

tmp = Path(tempfile.mkdtemp(prefix="fujitest-"))
node = [str(ROOT / "tools" / "node.sh")]
subprocess.run(node + ["npx", "rolldown", "scripts/lut_fit.mjs", "--format", "esm", "--platform", "node", "-o", str(tmp / "lut_fit.mjs")],
               cwd=ROOT / "web", check=True, capture_output=True)
os.environ["MODEL2_CALIB"] = "model3.npz"
sys.argv = ["x"]
os.chdir(FILM)
sys.path.insert(0, str(FILM))
import fit_look as fl  # noqa: E402
import model2 as M2  # noqa: E402
from mocklib import de, lab, load  # noqa: E402

cubes = {fid: fl.load_cube(args.luts / cube) for fid, cube in LUTS.items()}


def apply(fid, rgb8):
    cube, size = cubes[fid]
    return np.clip(fl.apply_cube(cube, size, rgb8 / 255.0), 0, 1) * 255


def groups(target_lab, kind, d):
    p = tmp / "patches.json"
    p.write_text(json.dumps({"lab": np.nan_to_num(target_lab).ravel().tolist(), "kind": kind.tolist(), "de": [None if np.isnan(x) else float(x) for x in d]}))
    out = subprocess.run(node + ["node", str(tmp / "lut_fit.mjs"), "score", str(p)], cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


# 1. runs
files = sorted(p for p in args.jpegs.iterdir() if p.suffix.upper() == ".JPG")
tags = subprocess.run(["exiftool", "-q", "-T", "-DateTimeOriginal", "-ImageDescription", *map(str, files)],
                      capture_output=True, text=True, check=True).stdout.splitlines()
runs: dict[str, list[Path]] = {}
names: dict[Path, str] = {}
for f, line in zip(files, tags, strict=True):
    time, desc = line.split("\t")
    runs.setdefault(time, []).append(f)
    names[f] = desc.strip()
results: dict = {"runs": {}, "synthetic": {}, "scenes": {}, "criteria": {}}
print(f"{len(files)} JPEGs, {len(runs)} runs")
for time, frames in runs.items():
    got = [names[f] for f in frames[1:]]
    ok = len(frames) == 13 and got == [n for _, n, _ in SLOTS]
    results["runs"][time] = {"frames": [f.name for f in frames], "names": got, "ok": ok}
    print(f"  {time}: {len(frames)} frames, names {got} {'ok' if ok else 'WRONG'}")

# 2. the synthetic RAW
if SYNTHETIC in runs and len(runs[SYNTHETIC]) == 13:
    readings = []
    for i, f in enumerate(runs[SYNTHETIC]):
        name = f"fujitest-{i:02d}"
        shutil.copy(f, tmp / f"{name}.JPG")
        r = subprocess.run([sys.executable, "-I", "read_mock.py", str(tmp / f"{name}.JPG")], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"{f.name}: read_mock.py failed\n{r.stdout}{r.stderr}")
        readings.append(load(name))
    nat = readings[0]
    An = load("A_natural")
    both = nat["ok"] & np.isfinite(An["jpg"]).all(1)
    d0 = de(lab(nat["jpg"][both]), lab(An["jpg"][both]))
    print(f"\nNatural now against the reading the fits used: ΔE mean {d0.mean():.2f} p95 {np.percentile(d0, 95):.2f}")
    results["synthetic"]["natural_vs_fit_reading"] = float(d0.mean())
    for (fid, cam_name, fit), d in zip(SLOTS, readings[1:]):
        z = np.load(CK / fit)
        other_wb = not np.allclose(d["wb"], nat["wb"])
        if other_wb:
            print(f"\n{cam_name}: white balance {d['wb'].tolist()}, Natural {nat['wb'].tolist()}: the target does not apply")
        okk = d["ok"] & nat["ok"]
        cam = np.full((len(okk), 3), np.nan)
        cam[okk] = lab(d["jpg"][okk])
        model = np.full_like(cam, np.nan)
        model[okk] = lab(M2.render(d["u"][okk], z["G"], int(z["gain"]), z["S"], z["H"], z["P"], M2.chroma_of(z)))
        target = np.full_like(cam, np.nan)
        target[okk] = lab(apply(fid, nat["jpg"][okk]))
        row = {}
        print(f"\nART BKT {cam_name}")
        for label, a, b in [("camera vs model", cam, model), ("camera vs target", cam, target), ("model vs target", model, target)]:
            dd = de(np.nan_to_num(a), np.nan_to_num(b))
            dd[~(np.isfinite(a).all(1) & np.isfinite(b).all(1))] = np.nan
            s = groups(target, d["kind"], dd)
            kinds = {k: float(np.nanmean(dd[np.isin(d["kind"], v)])) for k, v in KINDS}
            row[label] = {"score": s, "kinds": kinds}
            print(f"  {label:17s} grade {s['grade']:11s} " + ", ".join(f"{k} {v:.2f}" for k, v in kinds.items())
                  + " | " + ", ".join(f"{g['label'].lower()} {g['mean']:.2f}" for g in s["groups"]))
        verdict = {}
        for label, kind, limit in CRITERIA:
            crit = f"{label} {kind}"
            v = row[label]["kinds"][kind]
            verdict[crit] = {"value": v, "limit": limit, "pass": bool(v <= limit)}
            print(f"  {'PASS' if v <= limit else 'FAIL'} {crit} {v:.2f} (limit {limit})")
        row["other white balance"] = bool(other_wb)
        results["synthetic"][cam_name] = row
        results["criteria"][cam_name] = verdict
else:
    print("\nno complete run of PB130001")

# 3. the site scenes
SHOTS = CK / ".local" / "site-photos"


def small(path):
    im = Image.open(path).convert("RGB")
    im.thumbnail((400, 400))
    return np.asarray(im, float).reshape(-1, 3)


earlier = {}
for folder in ("batch-1", "batch-1b", "batch-2", "batch-3"):
    found = sorted((SHOTS / folder).glob("*.JPG"))
    if found:
        times = subprocess.run(["exiftool", "-q", "-T", "-DateTimeOriginal", *map(str, found)], capture_output=True, text=True, check=True).stdout.splitlines()
        for f, t in zip(found, times):
            earlier.setdefault(t, f)  # the first frame of a run is Natural
print()
for time, frames in runs.items():
    if time == SYNTHETIC or len(frames) != 13:
        continue
    nat = small(frames[0])
    row = {}
    if time in earlier:
        row["natural vs earlier batches"] = float(de(lab(nat), lab(small(earlier[time]))).mean())
    for (fid, cam_name, _), f in zip(SLOTS, frames[1:]):
        row[cam_name] = float(de(lab(small(f)), lab(apply(fid, nat))).mean())
    results["scenes"][time] = row
    print(f"  {time}: " + ", ".join(f"{k} {v:.2f}" for k, v in row.items()))

# 4. the variant of each film
batch = []
for fid in LUTS:
    mine = [name for f, name, _ in SLOTS if f == fid and name in results["criteria"]
            and not results["synthetic"][name]["other white balance"]]
    if not mine:
        continue
    fails = {n: sum(not c["pass"] for c in results["criteria"][n].values()) for n in mine}
    natural = {n: results["criteria"][n]["camera vs target natural"]["value"] for n in mine}
    best = min(mine, key=lambda n: (fails[n], natural[n]))
    results.setdefault("picked", {})[fid] = {"variant": best, "failed criteria": fails[best]}
    print(f"{fid}: {best}, {'passes every criterion' if fails[best] == 0 else f'{fails[best]} criteria failed'}")
if "picked" in results:
    picked = {v["variant"]: f for f, v in results["picked"].items()}
    batch = [picked.get(name, f"skip: {name}") for _, name, _ in SLOTS]
    results["batch4"] = batch
    bfile = SHOTS / "batches.json"
    if bfile.exists():
        batches = json.loads(bfile.read_text())
        batches["4"] = batch
        bfile.write_text(json.dumps(batches, indent=1) + "\n")
        print("wrote batch 4 into", bfile)

out = CK / "build" / "fw-test" / "fuji-films-results.json"
out.write_text(json.dumps(results, indent=1))
print("\nwrote", out)
