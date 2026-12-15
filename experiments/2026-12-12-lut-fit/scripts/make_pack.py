"""The camera pack for the LUT fit fix (NOTES.md): the reported kinds of LUT fitted with the fixed fitter, one with the
fitter before the fix, and the three Fujifilm Camera Profiles LUTs.

A copy of ../../2026-12-01-lut-camera-test/scripts/make_pack.py with other slots, build/lut-fit for build/lut-test,
and the fitter before the fix (web/scripts/fit_lut_lm.py at commit b75585d0) for the slots marked "before".

    uv run --group research --with colour-science python experiments/2026-12-12-lut-fit/scripts/make_pack.py \\
        --checkout /path/to/epm2-tools --luts /path/to/luts

--luts holds the three files of "provia conversion luts" of github.com/abpy/FujifilmCameraProfiles under the names
below; the test LUTs come from web/packages/ui/src/test/luts. Writes into --checkout:
  build/EPM2LOOK-lut-fit.BIN        the look pack (ART 1-12 in SLOTS order)
  build/lut-fit/fits/*.npz          the fit of each slot
  build/lut-fit/lut-test.json       each slot's values and the model's and the LUT's Lab per patch of PB130001 (model
                                    output made with the firmware's tables: it stays out of git)
"""

import argparse
import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
ap = argparse.ArgumentParser()
ap.add_argument("--checkout", type=Path, default=ROOT)
ap.add_argument("--luts", type=Path, required=True)
args = ap.parse_args()
CK = args.checkout.resolve()
OUT = CK / "build" / "lut-fit"
FITS = OUT / "fits"
sys.path.insert(0, str(ROOT / "web" / "scripts"))
sys.path.insert(0, str(ROOT / "cli" / "src"))
import fit_lut_lm as LM  # noqa: E402

TEST_LUTS = ROOT / "web" / "packages" / "ui" / "src" / "test" / "luts"
BEFORE = "b75585d0"  # origin/main before the fix

# (ART name on the camera, kind, source): kind "lut" with the fixed fitter, "before" with the fitter before the fix
SLOTS = [
    ("T dimmed white", "lut", "dimmed-white.cube"),  # harsh roll-off: the fix
    ("T dimmed before", "before", "dimmed-white.cube"),  # the same LUT, the fitter before the fix
    ("T pink top", "lut", "pink-highlights.cube"),  # pink highlights: the LUT's own tint
    ("T bright desat", "lut", "bright-desaturating.cube"),  # neon: saturation that falls with lightness
    ("T velvia-like", "lut", "velvia-like.cube"),  # strong saturation and contrast
    ("T velvia before", "before", "velvia-like.cube"),
    ("T identity", "lut", "identity.cube"),
    ("T max sat", "lut", "max-saturation.cube"),  # the gain at the top of its range: the page's note
    ("F Nostalgic Neg", "lut", "nostalgic_neg.cube"),
    ("F Classic Neg", "lut", "classic_neg.cube"),
    ("F Bleach Bypass", "lut", "bleach_bypass.cube"),
    ("F Classic before", "before", "classic_neg.cube"),
]


def source(cube):
    """Return the path of a slot's .cube file: a test LUT of the repository, the made-here one, or one of --luts."""
    return next((d / cube for d in (TEST_LUTS, OUT) if (d / cube).exists()), args.luts / cube)


def fitter(kind):
    """Return the fitter module of a slot: the checkout's, or the one before the fix (from git)."""
    if kind != "before":
        return LM
    import importlib.util
    import subprocess
    import tempfile
    text = subprocess.run(["git", "-C", str(ROOT), "show", f"{BEFORE}:web/scripts/fit_lut_lm.py"], check=True, capture_output=True, text=True).stdout
    path = Path(tempfile.mkdtemp()) / "fit_lut_before.py"
    path.write_text(text.replace("ROOT = Path(__file__).resolve().parents[2]", f"ROOT = Path({str(ROOT)!r})"))
    spec = importlib.util.spec_from_file_location("fit_lut_before", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fit_name(kind, cube):
    return f"{Path(cube).stem}{'-before' if kind == 'before' else ''}.npz"


def fit_one(job):
    kind, cube = job
    M = fitter(kind)
    data, fw = M.load_inputs()
    f = M.fit_lut(data, fw, M.parse_cube(source(cube).read_text()))
    cb, cr = f["cb"], f["cr"]
    np.savez(FITS / fit_name(kind, cube), G=f["G"], gain=f["gain"], S=np.array(f["S"]), H=np.array(f["H"]),
             A=np.array(f["A"]).reshape(3, 3), P=np.array(f["P"]).reshape(3, 3), Cb=np.array([cb["x"], cb["y"], cb["s"][:16]]),
             Cb_slope17=np.array(cb["s"]), Cr=np.array([cr["x"], cr["y"], cr["s"][:16]]), Cr_slope17=np.array(cr["s"]),
             lut=cube, model="fit_lut_lm" + (f" {BEFORE}" if kind == "before" else ""))
    return cube


if __name__ == "__main__":
    FITS.mkdir(parents=True, exist_ok=True)
    rows = [[min(max(y + 3 * (c - y), 0), 1) for c in (r, g, b)] for b in np.linspace(0, 1, 9) for g in np.linspace(0, 1, 9)
            for r in np.linspace(0, 1, 9) for y in [0.2126 * r + 0.7152 * g + 0.0722 * b]]
    (OUT / "max-saturation.cube").write_text("LUT_3D_SIZE 9\n" + "".join(f"{r:.5f} {g:.5f} {b:.5f}\n" for r, g, b in rows))
    todo = sorted({(k, src) for _, k, src in SLOTS if not (FITS / fit_name(k, src)).exists()})
    with ProcessPoolExecutor(6) as pool:
        for cube in pool.map(fit_one, todo):
            print("fitted", cube)

    from epm2mod.looks.lookfile import MENU_ENTRIES, pack  # noqa: E402
    from epm2mod.looks.lookpack import look_of_fit  # noqa: E402

    FILM = CK / "experiments" / "2026-11-09-film-portra"
    os.environ["MODEL2_CALIB"] = "model3.npz"
    sys.argv = ["x"]
    os.chdir(FILM)
    sys.path.insert(0, str(FILM))
    import chroma as C  # noqa: E402
    import colour  # noqa: E402
    import model2 as M2  # noqa: E402
    from mocklib import lab, load  # noqa: E402

    Am = load("A_natural")
    have = np.isfinite(Am["u"][:, 0]) & np.isfinite(Am["jpg"]).all(1)
    looks, slots = [], []
    for art, (name, k, src) in enumerate(SLOTS, 1):
        path = FITS / fit_name(k, src)
        z = np.load(path)
        looks.append(look_of_fit(z, MENU_ENTRIES[art - 1], name, str(path)))
        pred = np.full((len(have), 3), np.nan)
        pred[have] = lab(np.clip(M2.render(Am["u"][have], z["G"], int(z["gain"]), z["S"], z["H"], z["P"], M2.chroma_of(z)), 0, 255))
        target = None
        if k in ("lut", "before"):
            t = np.full((len(have), 3), np.nan)
            t[have] = lab(np.clip(np.asarray(colour.read_LUT(str(source(src))).apply(np.clip(Am["jpg"][have] / 255, 0, 1)), float), 0, 1) * 255)
            target = [None if np.isnan(r[0]) else np.round(r, 3).tolist() for r in t]
        slots.append({"art": art, "entry": MENU_ENTRIES[art - 1], "name": name, "kind": k, "source": src, "fit": str(path.relative_to(CK)),
                      "gain": int(z["gain"]), "S": z["S"].astype(int).tolist(), "H": z["H"].astype(int).tolist(), "A": z["A"].astype(int).ravel().tolist(),
                      "curves_at_0_64_128_256_512_1023": z["G"][:, [0, 64, 128, 256, 512, 1023]].round(1).tolist(),
                      "predicted_lab": [None if np.isnan(r[0]) else np.round(r, 3).tolist() for r in pred], "target_lab": target})
        print(f"ART {art:2d} {name:16s} gain {int(z['gain'])} S {z['S'].astype(int).tolist()} H {z['H'].astype(int).tolist()}")
    blob = pack(looks)
    dest = CK / "build" / "EPM2LOOK-lut-fit.BIN"
    dest.write_bytes(blob)
    json.dump({"pack": str(dest.relative_to(CK)), "sha256": hashlib.sha256(blob).hexdigest(), "layout": "mock2a (read_mock.py)",
               "raw": "experiments/2026-11-09-film-portra/testraw/PB130001.ORF", "kind": Am["kind"].tolist(), "slots": slots},
              open(OUT / "lut-test.json", "w"))
    print(dest, len(blob), "bytes, sha256", hashlib.sha256(blob).hexdigest())
