"""The model's ΔE2000 per patch kind of fit files against their LUT target (the LUT applied to the patches as stock Natural
develops them), as the site tool predicts it.

    uv run python experiments/2026-12-07-fuji-films/scripts/predict.py /path/to/epm2-tools LUT.cube FIT.npz [FIT.npz ...]"""
import sys
from pathlib import Path
import numpy as np
ROOT = Path(sys.argv[1]); cube_path = Path(sys.argv[2])
sys.path.insert(0, str(ROOT / "web/scripts"))
import fit_lut_lm as LM
data, fw = LM.load_inputs(); m = LM.load_model(data, fw); pt = data["patches"]
u = np.array(pt["u"], float).reshape(-1, 3); jpg = np.array(pt["jpg"], float).reshape(-1, 3); kind = np.array(pt["kind"])
t = LM.target_lab(LM.parse_cube(cube_path.read_text()), jpg)
for f in sys.argv[3:]:
    z = np.load(f)
    G = [np.asarray(c, float) for c in z["G"]]
    cb = {"x": list(z["Cb"][0]), "y": list(z["Cb"][1]), "s": list(z["Cb_slope17"])}
    cr = {"x": list(z["Cr"][0]), "y": list(z["Cr"][1]), "s": list(z["Cr_slope17"])}
    rgb = LM.chroma_stored(*LM.render_pre(m, G, int(z["gain"]) * m["satPerGain"], list(z["S"]), list(z["H"]), list(z["P"].ravel()), u[:, 0], u[:, 1], u[:, 2]), cb, cr)
    rgb = [np.clip(c, 0, 255) for c in rgb]
    L, a, b = LM.srgb_to_lab(*rgb)
    d = LM.de2000(L, a, b, t[:, 0], t[:, 1], t[:, 2])
    row = {n: d[np.isin(kind, k)].mean() for n, k in [("natural", [5]), ("hold-out", [9]), ("CC", [7]), ("skin", [8]), ("grays", [2, 6])]}
    print(Path(f).name.ljust(28), " ".join(f"{n} {v:.2f}" for n, v in row.items()))
