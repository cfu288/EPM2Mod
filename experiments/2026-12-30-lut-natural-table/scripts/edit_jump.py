"""What a picture loses when a color edit of RAW Data Edit takes Natural's 12-region table away, and how much of it the edit's own table can keep.

    python edit_jump.py LUTS PHOTOS.npz [OUT.pkl]

The edit has one region for the pluses and one for the minuses (gen/raw-edit-colors), so Natural's seven regions are off. Its levels over hue (16 for
each of hue shift, saturation and lightness) can start from Natural's effect in place of 0. Prints those 48 levels and the photo score of the change."""
import pickle, sys
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
import table_fits as F
old, lf, lutcheck = F.old, F.lf, F.lutcheck

CHROMA = ([0, 32] + [63] * 15, [min(8 * i, 63) for i in range(17)], [0, 21, 42] + [63] * 14)      # hue shift, saturation, lightness: gen/raw-edit-colors
EFFECT = np.array([[20 * 32768 / 360, 256, 120], [-20 * 32768 / 360, -512, -120]])


def edit(p, chroma=CHROMA):
    """The two regions of an edit from 3 x 16 signed levels (-63 to 63)."""
    out = []
    for g, sign in enumerate((1, -1)):
        lev = np.maximum(sign * np.reshape(p, (3, 16)), 0); over = lambda v: (v, np.roll(v, -1) - v); c = [over(lev[1]), over(lev[0]), *((np.array(chroma[k][:16], float), np.diff(chroma[k])) for k in (2, 1, 0)), (np.full(16, 63.), np.zeros(16)), over(lev[2])]
        out.append(dict(group=g, windows=[(0, 0, 128 / 2 ** 14), (0, 1023, .25), (0, 1023, .25)], effects=EFFECT[g], levels=np.stack([a for a, _ in c]), slopes=np.stack([b for _, b in c])))
    return out


def second(p):
    """Natural's first group, and the edit in the second one: one level of either sign for each hue. The camera cannot hold both signs in one region, but
    its six regions can share the hue circle, each with its own signs."""
    r = edit(p); a, b = r; return [q for q in TABLE if q["group"] == 0] + [dict(a, group=1, effects=EFFECT[0] * [1, 2, 1], levels=np.concatenate([a["levels"][:2] * [[.5], [1]] - b["levels"][:2], a["levels"][2:6], a["levels"][6:] - b["levels"][6:]]), slopes=np.concatenate([a["slopes"][:2] * [[.5], [1]] - b["slopes"][:2], a["slopes"][2:6], a["slopes"][6:] - b["slopes"][6:]]))]


TABLE = lf.regions_of(F.tables(True)["regions"])
# regions 0 to 3, then 8 and 7, in the first group; region 9 alone in the second one, which leaves its five other places to the edit
MOVED = [q for q in TABLE if q["group"] == 0] + [dict(TABLE[5], group=0), dict(TABLE[4], group=0), TABLE[6]]
WAYS = {"two regions": edit, "first group stays": second}


def picture(st, u, regions):
    m = {**lf.load_model(old.MODEL, F.tables(False)), "regions": regions}; return np.clip(np.stack(lf.chroma_stored(*lf.render_pre(m, st["G"], st["gain"] * m["satPerGain"], st["S"], st["H"], st["P"], *u.T), st["cb"], st["cr"]), 1), 0, 255)


if __name__ == "__main__":
    flat = lf.quantise(lf.XK.tolist()); natural = dict(G=np.stack([np.arange(1024.)] * 3), gain=282, S=[0] * 6, H=[0] * 6, P=[lf.rint(v * 128) / 128 for v in lf.M5300], cb=flat, cr=flat); ph = np.load(sys.argv[2]); cam = ph["cam"]; u = cam[:, 3:6]; E = old.de(old.KL); table = lf.regions_of(F.tables(True)["regions"])
    fit_w, H = ph["coco_cam"][ph["half"] == 0].mean(0).astype(float), ph["coco_cam"][ph["half"] == 1].astype(float); fit_w /= fit_w.sum(); H /= H.sum(1, keepdims=True)
    kind = {"foliage": cam[:, 2] == 41, "skin": cam[:, 2] == 40, "sky": cam[:, 2] == 42}; want = old.lab(picture(natural, u, table)); sw = np.sqrt(fit_w * len(u))
    best = {}
    for way, make in WAYS.items():
        cost = lambda p: np.append(sw * E(*old.lab(picture(natural, u, make(p))).T, *want.T), 1e-3 * p)
        r = min((least_squares(cost, x0, bounds=(-63, 63), diff_step=.02, x_scale=10, max_nfev=60) for x0 in (np.full(48, .5), np.full(48, -.5))), key=lambda r: r.cost); best[way] = np.rint(r.x)
        print(f"{way}: levels over hue, 22.5 degrees apart"); [print(f"  {n:10s}", *best[way][16 * k:16 * k + 16].astype(int)) for k, n in enumerate(("hue shift", "saturation", "lightness"))]
    ways = {"all of the table off": [], "two regions, with Natural's part": edit(best["two regions"]), "first group stays, second off": [q for q in TABLE if q["group"] == 0], "first group stays, second with Natural's part": second(best["first group stays"]), "regions 8 and 7 moved behind 0 to 3": MOVED}
    def change(st):
        a = old.lab(picture(st, u, table)); out = []
        for reg in ways.values(): e = E(*old.lab(picture(st, u, reg)).T, *a.T); per = np.sqrt(H @ (e * e)); out += [np.sqrt(e * e @ H.mean(0)), np.sqrt((e[kind["foliage"]] ** 2).mean()), np.sqrt((e[kind["skin"]] ** 2).mean()), (per > old.VISIBLE).mean()]
        return out
    print("\nchange of the picture at the first edit: photo score, foliage, skin, share of photos over %.2f, for" % old.VISIBLE, " | ".join(ways)); show = lambda n, v: print(f"{n[:28]:30s}" + " | ".join(" ".join(f"{x:5.2f}" for x in v[k:k + 4]) for k in range(0, len(v), 4))); show("Natural", change(natural))
    if len(sys.argv) > 3:
        got = pickle.loads(Path(sys.argv[3]).read_bytes()); rows = []
        for i in range(24):
            if ("both", i) in got and i not in F.UNSTABLE: rows.append(change(lutcheck.stages(got["both", i]))); show(old.load(sys.argv[1], i)["name"], rows[-1])
        show("median", np.median(rows, 0)); show("worst", np.max(rows, 0))
