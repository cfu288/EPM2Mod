"""Did the camera use the settings that the look pack asked for?   python check_pack.py KIT RUN     (needs RUN/read from read_run.py)

For every ART picture and every other setting of its batch: among the colours where the two predictions differ by more than the model's
usual error (1.5 dE2000), the picture must be nearer to its own setting's prediction for nine of ten. Then the error by kind of patch."""
import json, sys
from pathlib import Path
import numpy as np
import fit_model as fm, reader
kit, run = Path(sys.argv[1]), Path(sys.argv[2]); lf, model, fw, rows = fm.kit_inputs(kit); const = fm.shipped(lf, model, fw); bad = 0
for b in [b for p in kit.glob("plan-*.json") for b in json.loads(p.read_text())]:
    f = run / "read" / f"{b['name']}.npz"
    if not f.exists() or b["pack"][5] == "h": continue
    L = reader.layout_of(kit / b["layout"]); s = rows[12 * int(b["pack"][5:7]):][:12]; cam = np.load(f)["rgb"][1:]; use = ~np.isin(L.kind, (0, 6, 20, 28, 29)) & np.isfinite(cam).all((0, 2)); u = fm.T(L.raw[use] * L.wb); cam = cam[:, use]
    want = fm.render(const, fm.Settings([r[2] for r in s]), u[None].expand(12, -1, -1)).cpu().numpy(); own = np.array([fm.lab_de(want[n], cam[n]) for n in range(12)]); print(f"\n{b['name']}: {use.sum()} colours")
    for n in range(12):
        least = (1, "-", 0)
        for k in range(12):
            tell = fm.lab_de(want[k], want[n]) > 1.5
            if k != n and tell.sum() >= 20: least = min(least, (float((own[n][tell] < fm.lab_de(want[k], cam[n])[tell]).mean()), s[k][1], int(tell.sum())))
        ok = least[0] >= .9; bad += not ok; print(f"  {'pass' if ok else 'FAIL'} {n + 1:02d} {s[n][0]:10s} {s[n][1]:15s} nearer to its own setting for at least {least[0]:.1%} (against {least[1]}, {least[2]} colours); error mean {own[n].mean():.3f}, 95 % {np.percentile(own[n], 95):.2f}")
    for k in np.unique(L.kind[use]): e = own[:, L.kind[use] == k]; print(f"  kind {k} {fm.KINDS.get(k, ''):15s} {e.shape[1]:5d} colours: mean {e.mean():.3f}, 95 % {np.percentile(e, 95):.2f}")
sys.exit(bool(bad))
