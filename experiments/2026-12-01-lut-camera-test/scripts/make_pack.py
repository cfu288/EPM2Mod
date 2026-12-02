"""The camera test pack for LUT fits: 12 looks, six fitted LUTs and six extremes at the model's weak edges.

    uv run --group research --with colour-science python experiments/2026-12-01-lut-camera-test/scripts/make_pack.py \\
        --checkout /path/to/epm2-tools --luts /path/to/luts

--checkout holds what git does not keep (build/blocks/, experiments/2026-11-09-film-portra/out/); --luts holds the
.cube files below. Writes into --checkout:
  build/EPM2LOOK-lut-test.BIN       the look pack (ART 1-12 in SLOTS order)
  build/lut-test/fits/*.npz         the fit of each slot (web/scripts/fit_lut_lm.py, the browser's fitter)
  build/lut-test/lut-test.json      each slot's values, and per patch of PB130001 (read_mock.py layout mock2a, 6912
                                    patches) the model's predicted Lab and, for a LUT, the LUT's target Lab (null where
                                    the patch has no reading). It holds model output made with the firmware's tables,
                                    so it stays out of git.
A fit already in build/lut-test/fits/ is reused.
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
OUT = CK / "build" / "lut-test"
FITS = OUT / "fits"
sys.path.insert(0, str(ROOT / "web" / "scripts"))
sys.path.insert(0, str(ROOT / "cli" / "src"))
import fit_lut_lm as LM  # noqa: E402

# (ART name on the camera, kind, source): a LUT fit, or an extreme made from the identity fit
SLOTS = [
    ("LUT identity", "lut", "identity.cube"),
    ("LUT GR warm", "lut", "Demo-Warm.cube"),
    ("LUT GR cool", "lut", "Demo-Cool.cube"),
    ("LUT Chrome", "lut", "classic_chrome_sRGB.cube"),
    ("LUT Neg", "lut", "classic_neg_sRGB.cube"),
    ("LUT teal-orange", "lut", "teal-orange.cube"),
    ("X cross-process", "lut", "cross-process.cube"),  # strongly split channel curves
    ("X split-tone", "lut", "split-tone.cube"),  # opposite tints in shadows and highlights
    ("X six-axis max", "extreme", "six-axis"),  # every six-axis value at the fitter's bounds
    ("X shadow lift", "extreme", "lift"),  # blacks lifted to 96 of 1023
    ("X shadow crush", "extreme", "crush"),  # the darkest 120 of 1023 crushed to black
    ("X max gain", "extreme", "gain"),  # saturation gain at the fitter's bound (1.5)
]


def fit_one(cube):
    data, fw = LM.load_inputs()
    f = LM.fit_lut(data, fw, LM.parse_cube((args.luts / cube).read_text()))
    cb, cr = f["cb"], f["cr"]
    np.savez(FITS / f"{Path(cube).stem}.npz", G=f["G"], gain=f["gain"], S=np.array(f["S"]), H=np.array(f["H"]),
             A=np.array(f["A"]).reshape(3, 3), P=np.array(f["P"]).reshape(3, 3), Cb=np.array([cb["x"], cb["y"], cb["s"][:16]]),
             Cb_slope17=np.array(cb["s"]), Cr=np.array([cr["x"], cr["y"], cr["s"][:16]]), Cr_slope17=np.array(cr["s"]),
             lut=cube, model="fit_lut_lm")
    return cube


def extreme(base, kind):
    z = {k: np.array(base[k]) for k in base.files}
    if kind == "six-axis":
        z["S"], z["H"] = np.array([40.0, -40, 40, -40, 40, -40]), np.array([0.0, 20, -20, 20, -20, 20])
    elif kind == "lift":
        z["G"] = 96 + z["G"] * (1023 - 96) / 1023
    elif kind == "crush":
        z["G"] = np.clip((z["G"] - 120) * 1023 / (1023 - 120), 0, 1023)
    elif kind == "gain":
        data, _ = LM.load_inputs()
        z["gain"] = np.array(int(LM.rint(1.5 / data["satPerGain"])))
    return z


if __name__ == "__main__":
    FITS.mkdir(parents=True, exist_ok=True)
    todo = [src for _, k, src in SLOTS if k == "lut" and not (FITS / f"{Path(src).stem}.npz").exists()]
    with ProcessPoolExecutor(4) as pool:
        for cube in pool.map(fit_one, todo):
            print("fitted", cube)
    base = np.load(FITS / "identity.npz")
    for _, k, src in SLOTS:
        if k == "extreme":
            np.savez(FITS / f"x-{src}.npz", **extreme(base, src))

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
        path = FITS / (f"{Path(src).stem}.npz" if k == "lut" else f"x-{src}.npz")
        z = np.load(path)
        looks.append(look_of_fit(z, MENU_ENTRIES[art - 1], name, str(path)))
        pred = np.full((len(have), 3), np.nan)
        pred[have] = lab(np.clip(M2.render(Am["u"][have], z["G"], int(z["gain"]), z["S"], z["H"], z["P"], M2.chroma_of(z)), 0, 255))
        target = None
        if k == "lut":
            t = np.full((len(have), 3), np.nan)
            t[have] = lab(np.clip(np.asarray(colour.read_LUT(str(args.luts / src)).apply(np.clip(Am["jpg"][have] / 255, 0, 1)), float), 0, 1) * 255)
            target = [None if np.isnan(r[0]) else np.round(r, 3).tolist() for r in t]
        slots.append({"art": art, "entry": MENU_ENTRIES[art - 1], "name": name, "kind": k, "source": src, "fit": str(path.relative_to(CK)),
                      "gain": int(z["gain"]), "S": z["S"].astype(int).tolist(), "H": z["H"].astype(int).tolist(), "A": z["A"].astype(int).ravel().tolist(),
                      "curves_at_0_64_128_256_512_1023": z["G"][:, [0, 64, 128, 256, 512, 1023]].round(1).tolist(),
                      "predicted_lab": [None if np.isnan(r[0]) else np.round(r, 3).tolist() for r in pred], "target_lab": target})
        print(f"ART {art:2d} {name:16s} gain {int(z['gain'])} S {z['S'].astype(int).tolist()} H {z['H'].astype(int).tolist()}")
    blob = pack(looks)
    dest = CK / "build" / "EPM2LOOK-lut-test.BIN"
    dest.write_bytes(blob)
    json.dump({"pack": str(dest.relative_to(CK)), "sha256": hashlib.sha256(blob).hexdigest(), "layout": "mock2a (read_mock.py)",
               "raw": "experiments/2026-11-09-film-portra/testraw/PB130001.ORF", "kind": Am["kind"].tolist(), "slots": slots},
              open(OUT / "lut-test.json", "w"))
    print(dest, len(blob), "bytes, sha256", hashlib.sha256(blob).hexdigest())
