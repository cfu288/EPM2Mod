"""The second pilot's verdict, with the limits of RUN.md.   python judge_pilot.py KIT RUN     exit status 0: a patch size holds"""
import json, sys
from pathlib import Path
import numpy as np
import reader
from epm2mod import lutcheck, testraw

SAME, REACH, MARGIN = .99, .001, 4       # the share that reads identical; the share of places that ends the reach; px between reach and window
kit, run = Path(sys.argv[1]), Path(sys.argv[2]); sizes = (32, 48, 64, 80, 96, 128); miss = {s: [] for s in sizes}; place, over, seen = [], np.zeros(61), 0; AROUND = ("similar", "saturated", "black or white")
for b in json.loads((kit / "plan-pilot2.json").read_text()):
    L, d = reader.layout_of(kit / b["layout"]), np.load(kit / b["layout"]); X, Y = (np.round(v).astype(int) for v in reader.forward(reader.MAP, *reader.nominal(L)))
    for n in range(13):
        data = (run / b["name"] / f"{n:02d}.jpg").read_bytes(); m, _ = reader.read(data, L); rgb = testraw.decode(data).astype(int); assert np.isfinite(m).all(), "a tested patch is outside the picture"
        for c in np.unique(d["colour"]):
            at = d["colour"] == c; big = at & (d["size"] == 128) & (d["around"] == 0); want = np.median(m[big], 0); place.append(np.ptp(m[big], 0).max())
            for i in np.flatnonzero(at): miss[d["size"][i]].append((d["around"][i], abs(m[i] - want).max(), lutcheck._de(lutcheck._lab(m[i:i + 1]), lutcheck._lab(want[None]))[0], n, c, d["third"][i]))
        for i in np.flatnonzero((d["size"] == 128) & (d["around"] > 0)):       # how far the frame reaches into the largest patch, on all four sides
            for a, e in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                seen += 1; over += [np.median([abs(rgb[Y[i] + a * (64 - q) + (e != 0) * t, X[i] + e * (64 - q) + (a != 0) * t] - m[i]).max() for t in range(-4, 5)]) >= 1 for q in range(1, 62)]
over /= seen; reach = int(np.flatnonzero(over > REACH).max(initial=-1)) + 1; place = np.array(place); frame = (place == 0).mean() >= SAME and place.max() <= 1
print(f"{'pass' if frame else 'FAIL'}  the place in the frame: 128 px patches in similar colours read the same in all three thirds in {(place == 0).mean():.1%} of the cases, largest difference {place.max():.0f} codes")
print("the share of places that differ from the patch's centre, by distance from its edge (px):", ", ".join(f"{q}: {over[q - 1]:.2%}" for q in (4, 8, 12, 16, 20, 24, 28, 32, 40, 48, 56))); print(f"a neighbour reaches {reach} px into a patch"); good = {}
for s in sizes:
    v = np.array(miss[s]); good[s] = (v[:, 1] == 0).mean() >= SAME and v[:, 1].max() <= 1 and s / 2 - reader.WIN >= reach + MARGIN
    print(f"{'pass' if good[s] else 'FAIL'}  {s:3d} px, window from {s // 2 - reader.WIN} px:", "; ".join(f"next to {AROUND[a]}: identical {(w[:, 1] == 0).mean():.1%}, largest {w[:, 1].max():.0f} codes, mean dE2000 {w[:, 2].mean():.3f}" for a in range(3) for w in [v[v[:, 0] == a]]))
if np.mean([x[1] == 0 for x in miss[32] if x[0]]) >= SAME: print("32 px patches read right: this pilot does not see the blending that the first one showed, so it proves nothing"); sys.exit(1)
hold = [s for s in sizes if all(good[t] for t in sizes if t >= s)]
print(f"use {hold[0]} px patches" if hold and frame else "no size holds: another cause than blending is left"); sys.exit(not (hold and frame))
