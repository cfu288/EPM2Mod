"""How far a neighbour's colour reaches into a patch.   python bleed.py KIT RUN BATCH ...

1. By distance from a patch's edge, on the sides where the contrast is 100 codes or more: the share of the places that differ from the
patch's centre at all, by more than one code, and the largest difference (codes, any channel), over all 13 pictures.
2. Patches of equal raw values next to different neighbours: do they read the same? This also catches what reaches the centre, and any
effect of the place in the frame."""
import json, sys
from pathlib import Path
import numpy as np
import reader
from epm2mod import lutcheck, testraw

kit, run = Path(sys.argv[1]), Path(sys.argv[2]); plans = {b["name"]: b for p in kit.glob("plan-*.json") for b in json.loads(p.read_text())}
for name in sys.argv[3:]:
    L = reader.layout_of(kit / plans[name]["layout"]); at = {tuple(p): i for i, p in enumerate(L.pos.tolist())}; sides = ((-1, 0), (1, 0), (0, -1), (0, 1))
    near = np.array([[at.get((r + a, c + b), -1) for a, b in sides] for r, c in L.pos.tolist()]); inner = (near >= 0).all(1); _, g = np.unique(L.raw, axis=0, return_inverse=True); g = g.ravel()
    first = {}; two = np.array([(first.setdefault(g[i], i), i) for i in np.flatnonzero(inner & (L.kind != 20) & (L.kind != 29))]); two = two[two[:, 0] != two[:, 1]]; X, Y = (np.round(v).astype(int) for v in reader.forward(reader.MAP, *reader.nominal(L)))
    H = L.patch // 2; depth = np.arange(1, H, 1); differs, more, most, total, equal = np.zeros(len(depth)), np.zeros(len(depth)), np.zeros(len(depth)), 0, []
    for n in range(13):
        data = (run / name / f"{n:02d}.jpg").read_bytes(); rgb = testraw.decode(data).astype(int); m, _ = reader.read(data, L); ok = np.isfinite(m[:, 0]) & inner & (X > H) & (Y > H) & (X < testraw.JW - H) & (Y < testraw.JH - H)
        for s, (a, b) in enumerate(sides):
            i = np.flatnonzero(ok); i = i[np.isfinite(m[near[i, s], 0])]; i = i[abs(m[near[i, s]] - m[i]).max(1) >= 100]; total += len(i)
            for k, d in enumerate(depth):                               # H - d px from the centre: d px inside the edge, 9 px along it
                e = np.median([abs(rgb[Y[i] + a * (H - d) + (b != 0) * t, X[i] + b * (H - d) + (a != 0) * t] - m[i]) for t in range(-4, 5)], 0).max(1); differs[k] += (e > 0).sum(); more[k] += (e > 1).sum(); most[k] = max(most[k], e.max())
        i, j = two[ok[two].all(1)].T; far = abs(m[near[i]] - m[i][:, None]).max((1, 2)); far = np.maximum(far, abs(m[near[j]] - m[j][:, None]).max((1, 2))); e = abs(m[i] - m[j]).max(1); de = lutcheck._de(lutcheck._lab(m[i]), lutcheck._lab(m[j]))
        equal.append((len(i), np.median(far), (e == 0).mean(), (e <= 1).mean(), de.mean(), de.max()))
    print(f"\n{name}: {L.patch} px patches, {total} edges with a contrast of 100 codes or more, in 13 pictures\n  px from the edge   differ at all   by more than 1 code   largest")
    for d, a, b, c in zip(depth, differs / total, more / total, most): print(f"  {d:10d} {a:18.3%} {b:18.3%} {c:12.0f}")
    print("  equal raw values, other neighbours:  pairs, median contrast, identical, within one code, mean dE2000, largest")
    for n, v in enumerate(equal): print(f"  {n:02d}  {v[0]:5d} {v[1]:6.0f} {v[2]:8.1%} {v[3]:8.1%} {v[4]:8.3f} {v[5]:7.2f}")
