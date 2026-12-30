"""What a raw value of exactly 0 becomes: the tone curves' first entries, the model and the camera.

    python experiments/2026-12-30-lut-refine/scripts/black.py readings.pkl"""
import pickle, sys
import numpy as np
from epm2mod import lutcheck, lutfit
D = pickle.load(open(sys.argv[1], "rb")); M = lutfit.load_model(D["model"], D["tables"])
kind = np.array(D["model"]["patches"]["kind"]); U = np.array(D["model"]["patches"]["u"]).reshape(-1, 3)
zero = np.flatnonzero(np.isin(kind, lutfit.TEST_KINDS) & (U == 0).all(1))
print("patches with raw 0,0,0:", len(zero))
for r in D["rows"]:
    f = r["fit"]; G = np.asarray(f["G"], float).reshape(3, -1)
    first = G[:, 0] / 4; y = first @ [0.299, 0.587, 0.114]; sat = f["gain"] * M["satPerGain"]
    cb = np.clip(0.564 * sat * (first[2] - y), -M["clamp"], M["clamp"]) + 128; cr = np.clip(0.713 * sat * (first[0] - y), -M["clamp"], M["clamp"]) + 128
    a, b, c = lutfit.ycc2rgb(np.array([lutfit.tab(M["ident"], np.array([y]))[0] / 4]), np.array([cb]), np.array([cr]))
    fixed = np.clip(np.stack(lutfit.chroma_stored(a, b, c, f["cb"], f["cr"]), 1), 0, 255)[0]
    p = lutcheck.predict(f, D["model"], D["tables"])[zero[0]]; cam = np.nanmedian(r["rgb"][zero], 0)
    if first.max() > 3: print(f"{r['name']:20s} curves at 0..4 (codes) {np.round(G[:, :5] / 4).astype(int).tolist()}  model {p.round().astype(int)}  with curve[0] {fixed.round().astype(int)}  camera {cam.astype(int)}")
