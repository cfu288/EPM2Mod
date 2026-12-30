"""Measure the lens correction's map from the edges of the patches.

    python geometry.py KIT RUN BATCH         writes lens_map.py beside this file, from Natural of BATCH (old-00 of the pilot)
    python geometry.py KIT RUN BATCH check   how far the present map is from the edges in every picture of BATCH; exit status 1 above 1 px"""
import json, sys
from pathlib import Path
import numpy as np
import reader
from epm2mod import testraw


def edges(jpeg, L):
    """For each axis, the patches with a visible edge on both sides: their centre before the correction, and in the JPEG."""
    Y = testraw.decode(jpeg).astype(np.float32) @ np.array([.299, .587, .114], np.float32); P, reach = L.patch, 6; out = ([], []); X, V = reader.nominal(L)
    for a, b, x, y in zip(X, V, *(np.round(v).astype(int) for v in reader.forward(reader.MAP, X, V))):
        if min(x, y) < P + reach or x > testraw.JW - P - reach or y > testraw.JH - P - reach: continue
        for axis in (0, 1):
            line = Y[y - 4:y + 5, x - P:x + P + 1].mean(0) if axis == 0 else Y[y - P:y + P + 1, x - 4:x + 5].mean(1); mid = np.median(line[P - 3:P + 4]); found = []
            for side in (-1, 1):
                seg = line[P + side * np.arange(P)]; far = np.median(seg[-6:])
                if abs(far - mid) < 25: break
                f = (seg - mid) / (far - mid); k = int(np.argmax(f > .5)); found.append(k - (f[k] - .5) / (f[k] - f[k - 1]) if k else np.nan)
            if len(found) == 2 and abs(sum(found) - P) < 4: out[axis].append((a, b, (x, y)[axis] + (found[1] - found[0]) / 2))
    return [np.array(o) for o in out]


def misses(p, ex, ey): return np.concatenate([reader.forward(p, ex[:, 0], ex[:, 1])[0] - ex[:, 2], reader.forward(p, ey[:, 0], ey[:, 1])[1] - ey[:, 2]])


if __name__ == "__main__":
    kit, run, name = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]; b = next(b for p in kit.glob("plan-*.json") for b in json.loads(p.read_text()) if b["name"] == name); L = reader.layout_of(kit / b["layout"])
    if sys.argv[4:] == ["check"]:
        rms = []
        for f in sorted((run / name).glob("*.jpg")): r = misses(reader.MAP, *edges(f.read_bytes(), L)); rms.append(np.sqrt((r ** 2).mean())); print(f.name, len(r), f"edges: rms {rms[-1]:.2f} px, 95 % {np.percentile(abs(r), 95):.2f}, largest {abs(r).max():.2f}")
        sys.exit(max(rms) > 1)
    from scipy.optimize import least_squares
    e = edges((run / name / "00.jpg").read_bytes(), L); fit = least_squares(misses, np.zeros(9), args=e, loss="soft_l1", x_scale=[10, 10, 1e-3, 1e-3, .01, .01, .01, 1, 1]); r = misses(fit.x, *e)
    Path(__file__).with_name("lens_map.py").write_text(f'"""Written by geometry.py. {b["raw"]} developed with Natural: {len(r)} edges, rms {np.sqrt((r ** 2).mean()):.2f} px"""\nMAP = {json.dumps(fit.x.tolist())}\n'); print(len(r), "edges, rms", np.sqrt((r ** 2).mean()).round(3))
