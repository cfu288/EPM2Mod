"""Which form of the model does the camera run support? Training settings and colours only: the held-out ones are not loaded.

    python forms.py KIT RUN                  compare the forms
    python forms.py KIT RUN NAME MODEL       fit one form on all training data and write its constants to MODEL

Four folds: in each, six RAWs with their settings are left out, so neither was fitted

The residual is taken on luma, Cb and Cr as the JPEG holds them, so that a colour whose RGB is clipped still counts. A reading at the end
of its range (luma below 3 or above 252, Cb or Cr within 1 of its end) does not count. The score is dE2000 of RGB, over all colours."""
import sys, time
from pathlib import Path
import numpy as np
import torch
import fit_model as fm
T = fm.T
W = T([1.7, 1.8, 1.6])                  # what one code of luma, Cb and Cr moves RGB


def load(kit, run, rows):
    """{RAW number: (settings, their rows, white-balanced values, camera RGB, camera YCbCr, kinds)} of the training part."""
    out = {}
    for b in range(24):
        L = np.load(kit / f"cover-{b:02d}.npz"); r = np.load(run / "read" / f"cover-{b:02d}.npz"); at = (L["kind"] >= 21) & (L["kind"] <= 27); n = [i for i in range(12) if not rows[12 * b + i][3]]
        rs = [rows[12 * b + i] for i in n]; out[b] = fm.Settings([x[2] for x in rs]), rs, T(L["raw_rgb"][at] * L["WB"])[None].expand(len(n), -1, -1), r["rgb"][1:][n][:, at], T(r["ycc"][1:][n][:, at]), L["kind"][at]
    return out


def fit(const, names, batches, steps=30, most=2.0):
    """Gauss-Newton with a robust loss on the constants ``names``."""
    p0 = torch.cat([const[n].reshape(-1) for n in names]); size = torch.cat([const[n].abs().max().clamp(min=.1).expand(const[n].numel()) for n in names]); cut = np.cumsum([const[n].numel() for n in names])[:-1].tolist()
    of = lambda q: {**const, **{n: v.reshape(const[n].shape) for n, v in zip(names, torch.tensor_split(q * size, cut))}}; p, lam = p0 / size, 1e-3; eye = torch.eye(len(p), device=p.device, dtype=p.dtype)
    def cost(p, jac):
        c, A, g = 0.0, 0 * eye, 0 * p
        for st, _, u, _, cam, _ in batches:
            ok = (cam[..., 0] > 2) & (cam[..., 0] < 253) & (cam[..., 1:] > 1).all(-1) & (cam[..., 1:] < 254).all(-1); f = lambda q: ((fm.render(of(q), st, u, ycc=True) - cam) * W)[ok].ravel(); r = f(p); z = (r / most) ** 2; c += float((2 * most ** 2 * ((1 + z).sqrt() - 1)).sum())
            if jac: J = torch.func.vmap(lambda t: torch.func.jvp(f, (p,), (t,))[1], chunk_size=16)(eye).T; w = (1 + z) ** -.5; A += J.T @ (J * w[:, None]); g += J.T @ (w * r)
        return c, A, g
    c, A, g = cost(p, True)
    for _ in range(steps):
        step = torch.linalg.solve(A + lam * torch.diag(A.diag().clamp(min=1e-9)), -g); new, *_ = cost(p + step, False)
        if new < c:
            done = c - new < 1e-7 * c; p, lam = p + step, lam / 5; c, A, g = cost(p, True)
            if done: break
        else:
            lam *= 10
            if lam > 1e6: break
    return of(p)


def score(const, batches, **kw): return [fm.lab_de(fm.render(const, st, u, **kw).cpu().numpy(), cam) for st, _, u, cam, _, _ in batches]


BASIC = ["xv", "K", "spg", "clamp"]


def forms(old):
    """{name: (constants to start from, those that are fitted, options)}. In the table, 1 at the first knot is not forced: spg absorbs it."""
    fade, dy = {"fade": T([205.0, .91])}, {"dy": T(-.4)}; at = [128, 192, 208, 216, 224, 232, 240, 248, 256]; many = dict(fade_at=T(at), fades=T([1, 1, .99, .98, .965, .95, .94, .925, .91]))
    more = dict(dy=T(-.4), dv=T(-.1), dg=T(-.1), mix=T([.001, .001, .001])); second = (["dv"], ["dg"], ["dv", "dg"], ["dy", "mix"], ["dv", "mix"], ["dv", "dy", "mix"], ["dv", "dg", "dy", "mix"])     # looked for after the first final score
    return {"present": (old, [], dict(zero=False)), "refit": (old, BASIC, {}), "refit + dy": ({**old, **dy}, BASIC + ["dy"], {}), "refit + fade": ({**old, **fade}, BASIC + ["fade"], {}),
            "refit + fade + dy": ({**old, **fade, **dy}, BASIC + ["fade", "dy"], {}), "refit + fade last + dy": ({**old, **fade, **dy, "fade_last": True}, BASIC + ["fade", "dy"], {}),
            "refit + fade table + dy": ({**old, **many, **dy}, BASIC + ["fades", "dy"], {}), **{f"refit + fade + {' + '.join(n)}": ({**old, **fade, **{k: more[k] for k in n}}, BASIC + ["fade", *n], {}) for n in second}}


if __name__ == "__main__":
    kit, run = Path(sys.argv[1]), Path(sys.argv[2]); lf, model, fw, rows = fm.kit_inputs(kit); old = fm.shipped(lf, model, fw); data = load(kit, run, rows)
    print(sum(len(d[1]) for d in data.values()), "training settings,", sum(d[2].shape[1] for d in data.values()), "patches"); folds = [[b for b in data if b % 4 == k] for k in range(4)]
    if len(sys.argv) > 3: start, names, _ = forms(old)[sys.argv[3]]; t = time.time(); fm.save_model(fit(start, names, list(data.values())), sys.argv[4]); sys.exit(print(f"{sys.argv[3]} written to {sys.argv[4]} in {time.time() - t:.0f} s"))
    for name, (start, names, kw) in forms(old).items():
        t = time.time(); de, kinds, found = [], [], []
        for fold in folds:
            c = fit(start, names, [data[b] for b in data if b not in fold]) if names else start; found.append(c); out = [data[b] for b in fold]; de += [d.ravel() for d in score(c, out, **kw)]; kinds += [np.tile(d[5], len(d[1])) for d in out]
        de, kinds = np.concatenate(de), np.concatenate(kinds); fl = np.concatenate([d.ravel() for k, fold in enumerate(folds) for d in score(found[k], [data[b] for b in fold], rounded=True, **kw)])
        quiet = np.concatenate([(torch.hypot(d[4][..., 1] - 128, d[4][..., 2] - 128) < 25).cpu().numpy().ravel() for fold in folds for d in (data[b] for b in fold)]); dark = quiet & np.concatenate([(d[4][..., 0] < 90).cpu().numpy().ravel() for fold in folds for d in (data[b] for b in fold)])
        print(f"{name:32s} muted {de[quiet].mean():.3f}, muted and dark {de[dark].mean():.3f} | left out: mean {de.mean():.3f}, 95 % {np.percentile(de, 95):.2f}, 99.9 % {np.percentile(de, 99.9):.1f} | rounded as a JPEG {fl.mean():.3f} | " + ", ".join(f"{v} {de[kinds == k].mean():.2f}" for k, v in fm.KINDS.items()) + f" | {time.time() - t:.0f} s | "
              + " ".join(f"{n} {[tuple(np.round(np.atleast_1d(c[n].cpu().numpy()), 5).tolist()) for c in found[:2]]}" for n in names if n != "xv"), flush=True)
