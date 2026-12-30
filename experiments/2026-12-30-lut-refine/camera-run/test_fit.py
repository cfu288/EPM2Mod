"""A made-up run from a model with other constants and a fade: forms.fit must find them, and judge must ship the result; it must refuse the
present model for a camera that equals it.   python test_fit.py KIT"""
import json, sys, tempfile
from pathlib import Path
import numpy as np
import fit_model as fm, forms
kit = Path(sys.argv[1]); lf, model, fw, rows = fm.kit_inputs(kit); old = fm.shipped(lf, model, fw); held = json.loads((kit / "held.json").read_text()); rng = np.random.default_rng(3)
start, names, _ = forms.forms(old)["refit + fade + dy"]; true = {**start, "xv": old["xv"] * fm.T(1 + rng.uniform(-.3, .3, 36)), "K": old["K"] * 1.02, "spg": old["spg"] * .97, "clamp": fm.T(121.0), "fade": fm.T([198.0, .87]), "dy": fm.T(-.2)}
for name, camera, want in (("another camera", true, True), ("the present model", old, False)):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); (tmp / "read").mkdir()
        for b in json.loads((kit / "plan-main.json").read_text()):
            n, k = b["name"], b["pack"][5:7]
            if n[:3] == "old": continue
            L = np.load(kit / b["layout"]); i = held[12 * int(k[1]):][:12] if k[0] == "h" else range(12 * int(k), 12 * int(k) + 12); u = fm.T(L["raw_rgb"] * L["WB"])[None].expand(12, -1, -1); st = fm.Settings([rows[q][2] for q in i])
            np.savez(tmp / "read" / f"{n}.npz", **{key: np.concatenate([c[:1], c]) for key, c in (("rgb", fm.render(camera, st, u, rounded=True).cpu().numpy()), ("ycc", fm.render(camera, st, u, rounded=True, ycc=True).clamp(0, 255).cpu().numpy()))})
        found = forms.fit(start, names, list(forms.load(kit, tmp, rows).values())) if want else old; fm.save_model(found, tmp / "model.json")
        if want: miss = {n: float((found[n] / true[n] - 1).abs().max()) for n in names}; print("largest error of each constant:", miss); assert max(miss[n] for n in ("K", "spg", "clamp", "fade")) < .003
        print("==", name); assert fm.judge(kit, tmp, tmp / "model.json") == want, name
