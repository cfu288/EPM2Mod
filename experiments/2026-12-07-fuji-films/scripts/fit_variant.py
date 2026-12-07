"""Fit one LUT with other patch weights: web/scripts/fit_lut_lm.py's fit_lut, unchanged, on lut-model.json with the weights
of the skin patches (kind 8), the near-neutrals (kind 3), the ColorChecker (kind 7, a factor), the natural colours
(kind 5, a factor) and the loss scale f_scale changed (NOTES.md §2).

    uv run python experiments/2026-12-07-fuji-films/scripts/fit_variant.py /path/to/epm2-tools LUT.cube OUT.npz \
        SKIN NEARNEUTRAL CC_FACTOR F_SCALE NATURAL_FACTOR

The fit of the site tool is SKIN 20, NEARNEUTRAL 4, CC_FACTOR 1, F_SCALE 3, NATURAL_FACTOR 1."""
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(sys.argv[1]); cube_path, out = Path(sys.argv[2]), Path(sys.argv[3])
skin, nn, ccs, fs, nat = map(float, sys.argv[4:9])
sys.path.insert(0, str(ROOT / "web/scripts"))
import fit_lut_lm as LM
data, fw = LM.load_inputs()
pt = data["patches"]
w = []
for k, x in zip(pt["kind"], pt["weight"]):
    w.append(skin if k == 8 else nn if k == 3 else x * ccs if k == 7 else x * nat if k == 5 else x)
pt["weight"] = w
cube = LM.parse_cube(cube_path.read_text())
f = LM.fit_lut(data, fw, cube, f_scale=fs)
cb, cr = f["cb"], f["cr"]
np.savez(out, G=f["G"], gain=f["gain"], S=np.array(f["S"]), H=np.array(f["H"]), A=np.array(f["A"]).reshape(3, 3),
         P=np.array(f["P"]).reshape(3, 3), Cb=np.array([cb["x"], cb["y"], cb["s"][:16]]), Cb_slope17=np.array(cb["s"]),
         Cr=np.array([cr["x"], cr["y"], cr["s"][:16]]), Cr_slope17=np.array(cr["s"]), model="fit_lut_lm",
         weights=np.array([skin, nn, ccs, fs, nat]))
print(out.name, "done")
