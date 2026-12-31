"""The four fits of each LUT, judged on the grays by lightness: the 24 LUTs and the three test LUTs that are not among them.

    python gray_rule.py fit LUTS LUT_FIT.mjs OUT.pkl JOBS TESTLUTS OLD       OLD: today's fits of the three, NAME-old.json
    python gray_rule.py show LUTS PHOTOS.npz OUT.pkl [every]        every: all four fits

LUT_FIT.mjs returns ``candidates`` (a line added to the bundle: every fit, not only the chosen one)."""
import json, pickle, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import table_fits as F, judge_new as J, web_fits as W
old, lf, lutcheck = F.old, F.lf, F.lutcheck
EXTRA = ("bleach-bypass", "colour-pop-red", "mono-red-filter")


def whole(f): return {**f, "natural_regions": f["naturalRegions"] if "naturalRegions" in f else f.get("natural_regions", False), "G": np.array(f["G"]), "P": [v / 128 for v in lf.renormalise(f["A"])]}


def fit(luts, mjs, out, jobs, tests, before):
    todo = [(i, None) for i in range(24)] + [(n, f"{tests}/{n}.cube") for n in EXTRA]; got = {}

    def one(job):
        import subprocess
        i, path = job; f = json.loads(subprocess.run(["node", mjs, "fit", path or W.cube_file(luts, i)], check=True, capture_output=True, text=True).stdout)
        if path: cube, name, was = lf.read_lut(Path(path).name, Path(path).read_text())[0], i, whole(json.loads(Path(f"{before}/{i}-old.json").read_text()))
        else: r = old.load(luts, i); cube, name, was = r["cube"], r["name"], r["old"]
        return name, dict(index=i, cube=cube, today=was, chosen=whole(f), fits=[whole(c) for c in f["candidates"]], seconds=f["seconds"])
    with ThreadPoolExecutor(int(jobs)) as pool: got = dict(pool.map(one, todo))
    Path(out).write_bytes(pickle.dumps(got)); Path(out + ".new").write_bytes(pickle.dumps({("new", v["index"]): v["chosen"] for v in got.values()})); print(max(v["seconds"] for v in got.values()), "s at most")


def show(luts, photos, out, every=""):
    ph = np.load(photos); cam = ph["cam"]; u, nat = cam[:, 3:6], cam[:, 6:9]; w = ph["coco_cam"][ph["half"] == 1].astype(float); w = (w / w.sum(1, keepdims=True)).mean(0); on, off = F.tables(True), F.tables(False); E, lab = old.de(old.KL), old.lab
    nl = lab(nat); near = np.hypot(nl[:, 1], nl[:, 2]) < 5; ru, rj = J.ramp(); rows = {}
    for name, g in pickle.loads(Path(out).read_bytes()).items():
        t, rt = lf.target_lab(g["cube"], nat), lf.target_lab(g["cube"], rj); print(name)
        for n, f in [("today", g["today"]), ("new", g["chosen"]), *((c["name"], c) for c in g["fits"] if every)]:
            st = lutcheck.stages(f); tab = on if f.get("natural_regions") else off; x = lab(F.picture(st, u, tab)); e = E(*x.T, *t.T); r = lab(F.picture(st, ru, tab)); m = J.misses(x, t, r, rt, near, w, E); d = r - rt; rows[name, n] = m
            print(f"  {n:24s} {'table' if f.get('natural_regions') else '     '} score {np.sqrt(e * e @ w):.2f} | dark, middle, light, photo grays {' '.join(f'{v:.2f}' for v in m[:4])} | near-white L* {m[4]:5.1f} | {'ok  ' if J.passes(m) else 'over'} | cast a*b* {np.hypot(d[:, 1], d[:, 2]).mean():.2f} | largest step above the LUT's {(J.steps(r) - J.steps(rt)).max():.2f} | cost {f.get('cost', 0):.0f}")
    print("over a limit:", {k: [n for (n, j), m in rows.items() if j == k and not J.passes(m)] for k in ("today", "new")})


if __name__ == "__main__": {"fit": fit, "show": show}[sys.argv[1]](*sys.argv[2:])
