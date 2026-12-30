"""Lay the frozen colours of the normal RAW out in patches of another size, over as many RAWs as they need.

    python spread.py KIT FROZEN DONOR PATCH     FROZEN: normal.npz of normal.py; writes KIT/normal-0.ORF, .npz, ...

Every RAW gets the same share of each group. Free patches repeat colours (kind 28, not scored)."""
import hashlib, sys
from pathlib import Path
import numpy as np
import cover, orf
from epm2mod import lutfit as lf
kit, donor, patch = Path(sys.argv[1]), sys.argv[3], int(sys.argv[4]); f = np.load(sys.argv[2]); at = f["kind"] >= 40; raw, kind = f["raw_rgb"][at], f["kind"][at]
order = np.lexsort((orf.colour_order(cover.lab(raw * orf.WB)).argsort(), kind)); raw, kind = raw[order], kind[order]     # by group, then by colour
nr, nc, markers, inner, border = orf.cells(patch); count = -(-len(raw) // len(inner)); black = (markers.sum(1) // 8) % 2 == 1; red = np.round(np.array([3600, 150, 150]) / orf.WB).astype(int); done = []
for k in range(count):
    r, g = raw[k::count], kind[k::count]; more = np.linspace(0, len(r) - 1, len(inner) - len(r)).astype(int); r, g = np.concatenate([r, r[more]]), np.concatenate([g, np.full(len(more), 28)]); o = orf.colour_order(cover.lab(r * orf.WB))
    pos = np.concatenate([markers, inner, border]); R = np.concatenate([np.where(black[:, None], 0, orf.WHITE), r[o], np.tile(red, (len(border), 1))]); K = np.concatenate([np.full(len(markers), 20), g[o], np.full(len(border), 29)])
    orf.write(kit / f"normal-{k}.ORF", donor, patch, pos, R); done.append(np.concatenate([R, K[:, None]], 1)[K >= 40])
    np.savez_compressed(kit / f"normal-{k}.npz", pos=pos, raw_rgb=R, kind=K, sid=np.full(len(pos), -1), P=patch, X0=orf.X0, Y0=orf.Y0, NC=nc, NR=nr, WB=orf.WB, M=np.array(lf.M5300).reshape(3, 3))
    print(f"normal-{k}: {(K >= 40).sum()} colours, by group {np.bincount(K[K >= 40] - 40)}, scene stage idle: {orf.scene_stats(R)[1]}, sha256 {hashlib.sha256((kit / f'normal-{k}.ORF').read_bytes()).hexdigest()}")
same = lambda a: a[np.lexsort(a.T)]; assert (same(np.concatenate(done)) == same(np.concatenate([raw, kind[:, None]], 1))).all(), "a frozen colour is missing or doubled"; print("all", len(raw), "frozen colours, each once")
