"""Judge the new fitter against the shipped fits: every limit of NOTES.md section 1 that needs no camera, and a picture of the gray ramps.

    python judge_new.py LUTS PHOTOS.npz OUT.pkl [RAMPS.png]          OUT.pkl: from new_fits.py. Exit status 1 when a limit fails"""
import pickle, sys
from pathlib import Path
import numpy as np
import table_fits as F
old, lf, lutcheck = F.old, F.lf, F.lutcheck
CAST_RISE, CAST_MOST, STEP_MOST, LIGHT_MOST = .5, 1.25, 2.5, 2         # LIGHT_MOST: L* of the near-white grays; STEP_MOST: twice what people can see, between two neighbors of the ramp


def ramp():
    """The gray ramp of the test RAW, dark to light: sensor values and Natural's color."""
    p = old.MODEL["patches"]; g = np.array(p["kind"]) == 2; u, j = np.reshape(p["u"], (-1, 3))[g], np.reshape(p["jpg"], (-1, 3))[g]; o = np.argsort(j @ [.299, .587, .114]); return u[o], j[o]


def steps(x): return np.linalg.norm(np.diff(x, axis=0), axis=1)       # between neighbors of the ramp, in L*, a*, b*


GRAYS = ("dark", "middle", "light", "photo grays", "near-white L*")


def misses(x, t, r, rt, near, w, E):
    """The groups of the fitter's gray rule: the ramp's dark, middle and light third and the near-grays of photographs (its difference), and the near-white grays (L*)."""
    rl = old.lab(ramp()[1])[:, 0]; third = np.minimum((rl / 100 * 3).astype(int), 2); q = E(*r.T, *rt.T); b = rt[:, 0] > 85; e = E(*x[near].T, *t[near].T)
    return [*(q[third == k].mean() for k in range(3)), e @ w[near] / w[near].sum(), (r - rt)[b, 0].mean() if b.any() else 0.]


def passes(m): return max(m[:4]) < old.VISIBLE and abs(m[4]) < LIGHT_MOST


def main(luts, photos, out, png=None):
    ph = np.load(photos); got = pickle.loads(Path(out).read_bytes()); cam = ph["cam"]; u, nat, group = cam[:, 3:6], cam[:, 6:9], cam[:, 2]; H = ph["coco_cam"][ph["half"] == 1].astype(float); H /= H.sum(1, keepdims=True); w = H.mean(0); on, off = F.tables(True), F.tables(False); E, lab = old.de(old.KL), old.lab
    nl = lab(nat); gray = np.hypot(nl[:, 1], nl[:, 2]) < 5; grads = F.ramps(); parts = {g: group == 40 + k for k, g in enumerate(("skin", "foliage", "sky"))}; ru, rj = ramp(); rows = {}; info = {}; keys = ("score", "cast", "ramp cast", "ramp step", *GRAYS, "skin", "foliage", "sky", "step")
    for i in range(24):
        r = old.load(luts, i); cube = r["cube"]; t, rt = lf.target_lab(cube, nat), lf.target_lab(cube, rj); f = got["new", i]; new = on if f["natural_regions"] else off; info[i] = dict(name=r["name"], on=f["natural_regions"], ramps=[old.lf.target_rgb(cube, rj)])
        for n, fit, tab in (("today", r["old"], off), ("new", f, new), ("new on webcam-19", f, off)):
            st = lutcheck.stages(fit); x = lab(F.picture(st, u, tab)); e = E(*x.T, *t.T); d = x[:, 1:] - t[:, 1:]; rgb = F.picture(st, ru, tab); m = misses(x, t, lab(rgb), rt, gray, w, E); q = (lab(rgb) - rt)[:, 1:]; info[i]["ramps"].append(rgb); info[i][n] = q
            rows[i, n] = dict(**dict(zip(GRAYS, [*m[:4], abs(m[4])])), score=np.sqrt(e * e @ w), cast=np.hypot(*d[gray].T) @ w[gray] / w[gray].sum(), per=np.sqrt(H @ (e * e)), step=max(np.linalg.norm(np.diff(F.picture(st, g, tab), axis=0), axis=1).max() for g in grads.values()), **{"ramp cast": np.hypot(*q.T).mean(), "ramp step": (steps(lab(rgb)) - steps(rt)).max()}, **{k: np.sqrt((e[a] ** 2).mean()) for k, a in parts.items()})
    use = [i for i in range(24) if i not in F.UNSTABLE]; names = ("today", "new", "new on webcam-19"); V = old.VISIBLE
    print(f"{len(use)} LUTs, median and worst; table on for {sum(info[i]['on'] for i in use)}\n{'':18s}" + " ".join(f"{k:>13s}" for k in keys) + "   better worse | by more than 1.25 | photos better, worse by more than 1.25")
    for n in names:
        o, v = (np.array([rows[i, m]["score"] for i in use]) for m in ("today", n)); dp = np.concatenate([rows[i, n]["per"] - rows[i, "today"]["per"] for i in use]); print(f"{n:18s}" + " ".join(f"{np.median([rows[i, n][k] for i in use]):6.2f} {max(rows[i, n][k] for i in use):6.2f}" for k in keys) + f"   {(v < o).sum():4d} {(v > o).sum():5d} | {(o - v > V).sum()} {(v - o > V).sum()} | {(dp < -V).mean():.1%} {(dp > V).mean():.1%}")
    print("\n" + f"{'LUT, today -> new':30s} table " + " ".join(f"{k:>13s}" for k in keys) + "   score on webcam-19")
    for i in range(24): print(f"{info[i]['name'][:28]:28s}{'*' if i in F.UNSTABLE else ' '}  {'on ' if info[i]['on'] else 'off'}  " + " ".join(f"{rows[i, 'today'][k]:6.2f} {rows[i, 'new'][k]:6.2f}" for k in keys) + f"   {rows[i, 'new on webcam-19']['score']:.2f}")
    fail = []
    for i in range(24):
        a, b, c = (rows[i, n] for n in names); n = info[i]["name"]
        for bad, text in ((b["score"] > a["score"], f"photo score {a['score']:.2f} -> {b['score']:.2f}"), (c["score"] - a["score"] > .25, f"on webcam-19 {a['score']:.2f} -> {c['score']:.2f}"), (b["ramp step"] > max(a["ramp step"], STEP_MOST), f"largest step of the gray ramp above the LUT's {a['ramp step']:.2f} -> {b['ramp step']:.2f}"), *((b[k] - a[k] > CAST_RISE or b[k] > max(CAST_MOST, a[k]), f"{k} {a[k]:.2f} -> {b[k]:.2f}") for k in ("cast", "ramp cast")), *((b[k] >= most, f"{k} {a[k]:.2f} -> {b[k]:.2f}") for k, most in zip(GRAYS, (old.VISIBLE,) * 4 + (LIGHT_MOST,)))):
            if bad: fail.append(f"{n}: {text}")
    print("\nFAIL " + "\nFAIL ".join(fail) if fail else "\nevery limit passes")
    worst = sorted(range(24), key=lambda i: -(rows[i, "new"]["ramp cast"] - rows[i, "today"]["ramp cast"]))[:3]; elite = [i for i in range(24) if info[i]["name"].startswith("Kodak Elite 100 XPRO")]; show = list(dict.fromkeys(worst + elite)); L = rj @ [.299, .587, .114]
    for i in show:
        print(f"\n{info[i]['name']}: a*, b* of the picture less the LUT's, along the gray ramp"); at = [int(np.argmin(abs(L - v))) for v in range(8, 256, 24)]; print("  Natural's code " + " ".join(f"{L[k]:9.0f}" for k in at)); [print(f"  {n:14s} " + " ".join(f"{info[i][n][k, 0]:4.1f},{info[i][n][k, 1]:4.1f}" for k in at)) for n in ("today", "new")]
    if png:
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (1040, 150 * len(show)), "white"); d = ImageDraw.Draw(im)
        for r_, i in enumerate(show):
            for k, (n, c) in enumerate(zip(("LUT", "today", "new"), info[i]["ramps"])): x = np.linspace(0, len(c) - 1, 900); row = np.stack([np.interp(x, range(len(c)), np.convolve(np.pad(c[:, j], 2, "edge"), np.ones(5) / 5, "valid")) for j in range(3)], 1); im.paste(Image.fromarray(np.tile(row.round().astype(np.uint8), (40, 1, 1))), (130, 150 * r_ + 20 + 40 * k)); d.text((5, 150 * r_ + 32 + 40 * k), n, "black")
            d.text((130, 150 * r_ + 4), info[i]["name"], "black")
        im.save(png)
    return bool(fail)


if __name__ == "__main__": sys.exit(main(*sys.argv[1:]))
