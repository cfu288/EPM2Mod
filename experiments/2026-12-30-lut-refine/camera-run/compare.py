"""The fits of the shipped and the new model side by side in the camera (RUN.md, "Comparison run").

    python compare.py choose KIT HALD        choose 12 LUTs of the RawTherapee collection by rule, before any fit; writes KIT/luts.json
    python compare.py fit KIT HALD JOBS      fit the 24 LUTs with each model; writes KIT/fits.pkl
    python compare.py luck KIT HALD JOBS     how much a fit varies by chance: every fit again for 3 LUTs that differ by up to a quarter of a code
    python compare.py kit KIT MAIN_KIT MAIN_RUN      write the look packs, the RAWs, Natural's colours and plan-compare.json
    python compare.py score KIT RUN          measure both fits of each LUT and apply the limits; needs RUN/read from read_run.py

HALD is the collection's folder Color. Its files stay out of the repository."""
import hashlib, json, pickle, re, shutil, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest import mock
import numpy as np
from epm2mod import container, lutcheck, lutcmd, lutfit as lf
import new_model

ROOT = Path(__file__).resolve().parents[3]; RAWS = ("normal-0", "normal-1", "cover-24")
#: in the catalogue since 2026-12-17, with fits that were tuned to nothing but have scores
KNOWN = {"Polaroid Time Zero (Expired) 5 +", "Polaroid PX-100UV+ Cold 5 ++", "Polaroid PX-70 6 +++", "SoftWarming", "EdgyEmber", "Polaroid Polachrome", "Fuji 160C 4 ++", "Kodak Elite Color 400", "CrispWinter", "FuturisticBleak4", "Moonlight", "Smokey"}
NORMAL = ["skin", "foliage", "sky and water", "neutrals", "warm indoor light", "night", "other"]
#: the limits of RUN.md, frozen before the run
GAIN, LUT_LOSS, SAME, LOSS, LUCK = .05, .10, .02, .05, .30
CHECK = True                                               # test_compare.py turns the check of the pictures off
model = json.loads((ROOT / "data/films/lut-model.json").read_text()); settings = lf.load_settings(ROOT / "data/films/lut-fit-settings.json")


def family(stem): return re.sub(r"(?<=[a-z])\d$| \d [-+]+.*$| \d( Alt)?$", "", stem)


def choose(kit, hald):
    """Two LUTs for each of four properties, highest first, and four at random; one of a family, none that is known, none in black and white,
    and none that turns black lighter than white: the camera cannot do that."""
    jpg = np.array(model["patches"]["jpg"], float).reshape(-1, 3); chroma = lambda lab: np.hypot(lab[:, 1], lab[:, 2]); rows, refused = {}, []
    for f in sorted(hald.rglob("*.png")):
        if f.stem in KNOWN: continue
        try: cube = lutcmd.read_file(f, True)[0]
        except lutcmd.LutError as error: refused.append(f"{f.name}: {error}"); continue
        lab = lf.target_lab(cube, jpg); black, white = lf.target_lab(cube, np.array([[0.] * 3, [255.] * 3]))[:, 0]
        if chroma(lab).mean() >= 3 and black < white: rows[f] = {"saturated": chroma(lab).mean(), "bright": lab[:, 0].mean(), "high contrast": np.ptp(np.percentile(lab[:, 0], (5, 95))), "lifted black": black}
    out, seen = [], {family(k) for k in KNOWN}
    def take(f, why): out.append(dict(file=str(f.relative_to(hald)), sha256=hashlib.sha256(f.read_bytes()).hexdigest(), why=why, **{k: round(float(v), 1) for k, v in rows[f].items()})); seen.add(family(f.stem))
    for _ in range(2):
        for p in ("saturated", "bright", "high contrast", "lifted black"): take(max((f for f in rows if family(f.stem) not in seen), key=lambda f: rows[f][p]), p)
    for f in np.random.default_rng(20261230).permutation(sorted(map(str, rows))):
        if len(out) < 12 and family(Path(f).stem) not in seen: take(Path(f), "random")
    print(len(rows), "LUTs to choose from; refused by the reader:", refused); (kit / "luts.json").write_text(json.dumps(out, indent=1))
    for r in out: print(r)


def luts(kit, hald):
    """(name, LUT, new to the fitter) of the 24: the 12 test LUTs, then the 12 chosen."""
    own = [(n, lutcmd.read_file(ROOT / "web/packages/ui/src/test/luts" / f"{n}.cube")[0], False) for n in lutcheck.TEST_FITS]
    for r in json.loads((kit / "luts.json").read_text()):
        assert hashlib.sha256((hald / r["file"]).read_bytes()).hexdigest() == r["sha256"], r["file"]
        own.append((Path(r["file"]).stem, lutcmd.read_file(hald / r["file"], True)[0], True))
    return own


def one(job):
    cube, tables, new, *seed = job; t = time.time()
    if seed: cube = lutcmd.jitter(cube, *seed)
    if not new: return lf.fit_lut(model, tables, cube, settings), time.time() - t
    with mock.patch.object(lf, "render_pre", new_model.render_pre): return lf.fit_lut({**model, **new_model.MODEL}, tables, cube, settings), time.time() - t


def firmware(): return lf.firmware_tables(container.parse(next((ROOT / "firmware/stock/E-PM2").glob("*1600*")).read_bytes()).blocks[0].payload)


def fit(kit, hald, jobs):
    tables, all_ = firmware(), luts(kit, hald)
    with ProcessPoolExecutor(jobs) as pool: got = list(pool.map(one, [(c, tables, new) for _, c, _ in all_ for new in (False, True)]))
    out = [dict(name=n, cube=c, unseen=u, old=got[2 * i][0], new=got[2 * i + 1][0]) for i, (n, c, u) in enumerate(all_)]; pickle.dump(out, open(kit / "fits.pkl", "wb"))
    for r in out[:12]:                                      # the present fitter must give the fits that the project keeps
        kept = lutcheck.stages(dict(np.load(ROOT / "data/films/lut-check" / f"{r['name']}.npz"))); mine = lutcheck.stages(lutcheck._saved(r["old"]))
        print(r["name"], "the present fit is the kept one:", all(np.array_equal(np.asarray(kept[k]), np.asarray(mine[k])) for k in ("G", "gain", "S", "H", "P", "cb", "cr") if not isinstance(kept[k], dict)))
    print("seconds per fit, median: shipped", np.median([s for _, s in got[::2]]).round(), "new", np.median([s for _, s in got[1::2]]).round())


def luck(kit, hald, jobs):
    """Each fit again with the project's noise (lutcmd.jitter), scored by the new model on the normal RAWs against the LUT without noise."""
    tables, all_ = firmware(), luts(kit, hald); natural = json.loads((kit / "natural.json").read_text()); u, nat = [], []
    for raw in RAWS[:2]:
        L = np.load(kit / f"{raw}.npz")
        for r, k in zip(L["raw_rgb"].astype(int), L["kind"]):
            if k >= 40 and (c := natural.get(" ".join(map(str, r)))): u.append(r * L["WB"]); nat.append(c)
    u, nat = np.array(u), np.array(nat, float); rows = pickle.load(open(kit / "fits.pkl", "rb"))
    error = lambda fit, i: lutcheck._de(lutcheck._lab(new_model.predict(lutcheck.stages(fit), u, model, tables)), lf.target_lab(all_[i][1], nat)).mean()
    out = np.full((len(all_), 2, 4), np.nan); jobs_ = [(i, new, seed) for i in range(len(all_)) for new in (0, 1) for seed in (1, 2, 3)]
    for i, r in enumerate(rows): out[i, :, 0] = error(r["old"], i), error(r["new"], i)
    with ProcessPoolExecutor(jobs) as pool:                 # each worker adds its own noise: the noisy LUTs together do not fit in memory
        for (i, new, seed), (got, _) in zip(jobs_, pool.map(one, [(all_[i][1], tables, new, seed) for i, new, seed in jobs_])): out[i, new, seed] = error(got, i); np.save(kit / "luck.npy", out)
    print("mean error on the normal RAWs by the new model: the kit's fit, then the 3 with noise")
    for (n, *_), v in zip(all_, out): print(f"{n[:30]:31s} shipped {v[0].round(3)} new {v[1].round(3)}")
    a = out.mean(2); print("change shipped -> new, mean of the 4:", (a[:, 1] - a[:, 0]).round(3), "\nover the LUTs:", (a[:, 1] - a[:, 0]).mean().round(3), "median", np.median(a[:, 1] - a[:, 0]).round(3), "; spread of one fit's error (largest - smallest), median over the LUTs:", np.median(np.ptp(out, 2), 0).round(3))


def slots(n): return [(p, 2 * k + 1 + (new ^ k % 2), 6 * p + k, new) for p in range(n // 6) for k in range(6) for new in (0, 1)]     # pack, ART entry, LUT, model: the first place alternates


def make(kit, main_kit, main_run):
    import run_camera
    rows = pickle.load(open(kit / "fits.pkl", "rb")); sha = lambda n: hashlib.sha256((kit / n).read_bytes()).hexdigest()
    for r in RAWS:
        for end in ("ORF", "npz"): shutil.copy(main_kit / f"{r}.{end}", kit)
    colours = {}
    for r in RAWS: colours |= run_camera.colours_of((main_run / r / "00.jpg").read_bytes(), kit / f"{r}.npz")
    (kit / "natural.json").write_text(json.dumps(colours))
    for p in range(len(rows) // 6): (kit / f"compare-{p}.bin").write_bytes(lutcheck.pack([lutcheck.Slot(art, f"C{i + 1:02d} {'new' if new else 'old'}", rows[i]["new" if new else "old"], None) for q, art, i, new in sorted(slots(len(rows))) if q == p]))
    plan = [dict(name=f"compare-{p}-{r}", raw=f"{r}.ORF", raw_sha=sha(f"{r}.ORF"), layout=f"{r}.npz", layout_sha=sha(f"{r}.npz"), pack=f"compare-{p}.bin", pack_sha=sha(f"compare-{p}.bin")) for p in range(len(rows) // 6) for r in RAWS]
    (kit / "plan-compare.json").write_text(json.dumps(plan, indent=1)); print(len(plan), "batches")


def score(kit, run):
    """Each LUT's error against the LUT applied to Natural of the same batch, for both fits; True when all limits hold."""
    rows, tables, got = pickle.load(open(kit / "fits.pkl", "rb")), firmware(), {}
    for p, art, i, new in slots(len(rows)):
        for raw in RAWS:
            rgb, kind = np.load(run / "read" / f"compare-{p}-{raw}.npz")["rgb"], np.load(kit / f"{raw}.npz")["kind"]; use = ((kind >= 40) | (kind >= 21) & (kind <= 27)) & np.isfinite(rgb).all((0, 2)); target = lf.target_lab(rows[i]["cube"], rgb[0][use].astype(float))
            got[i, new, raw] = lutcheck._de(lutcheck._lab(rgb[art][use].astype(float)), target), kind[use], target
    swapped = []
    for i, r in enumerate(rows):                            # did each entry show its own fit, and not the other one of the pair?
        raw = RAWS[0]; L = np.load(kit / f"{raw}.npz"); rgb = np.load(run / "read" / f"compare-{i // 6}-{raw}.npz")["rgb"]; use = (L["kind"] >= 40) & np.isfinite(rgb).all((0, 2)); u = L["raw_rgb"][use] * L["WB"]
        art = {new: a for _, a, j, new in slots(len(rows)) if j == i}; want = [new_model.predict(lutcheck.stages(r[k]), u, model, tables) for k in ("old", "new")]; far = lambda a, b: lutcheck._de(lutcheck._lab(a), lutcheck._lab(b)).mean()
        own, other = (sum(far(rgb[art[n]][use].astype(float), want[n ^ x]) for n in (0, 1)) for x in (0, 1)); apart = far(*want)
        if own >= other and apart > .1 or own / 2 > 2: swapped.append(f"{r['name']}: {own / 2:.2f} from its own fit, {other / 2:.2f} from the other")
    if swapped and CHECK: raise SystemExit("the pictures do not show the fits of the kit: " + "; ".join(swapped))
    groups = {"all colours": lambda k, t: k > 0, "normal RAWs": lambda k, t: k >= 40, "coverage RAW": lambda k, t: k < 40, **{g: lambda k, t, n=n: k == 40 + n for n, g in enumerate(NORMAL)},
              "target chroma 30 or more": lambda k, t: (k >= 40) & (np.hypot(t[:, 1], t[:, 2]) >= 30), "target L* 80 or more": lambda k, t: (k >= 40) & (t[:, 0] >= 80), "target L* 20 or less": lambda k, t: (k >= 40) & (t[:, 0] <= 20)}
    table = np.full((len(rows), len(groups), 2, 3), np.nan)              # LUT, group, model, (mean, 95 %, largest)
    for i in range(len(rows)):
        for new in (0, 1):
            de, kind, target = (np.concatenate([got[i, new, r][n] for r in RAWS]) for n in range(3))
            for g, test in enumerate(groups.values()):
                if (d := de[test(kind, target)]).size >= 20: table[i, g, new] = d.mean(), np.percentile(d, 95), d.max()
    names, unseen = list(groups), np.array([r["unseen"] for r in rows]); change = table[:, :, 1] - table[:, :, 0]
    print("\nLUT".ljust(38), "mean shipped -> new, change | 95 % | largest | normal RAWs | coverage RAW")
    for i, r in enumerate(rows): a = table[i]; print(f"{'unseen' if r['unseen'] else 'test  '} {r['name'][:29]:30s} {a[0, 0, 0]:.3f} -> {a[0, 1, 0]:.3f} {change[i, 0, 0]:+.3f} | {a[0, 0, 1]:.2f} -> {a[0, 1, 1]:.2f} | {a[0, 0, 2]:.1f} -> {a[0, 1, 2]:.1f} | {change[i, 1, 0]:+.3f} | {change[i, 2, 0]:+.3f}")
    counts = np.ptp(np.load(kit / "luck.npy"), 2).max(1) <= LUCK; print("\nnot counted below, because chance moves the fit by more than %.2f:" % LUCK, [r["name"] for r, c in zip(rows, counts) if not c]); table, change, unseen = table[counts], change[counts], unseen[counts]
    rng = np.random.default_rng(0)
    def line(what, v):                                      # the mean over the LUTs, and its 95 % range when other LUTs had been chosen
        v = v[np.isfinite(v)]; b = v[rng.integers(0, len(v), (20000, len(v)))].mean(1); return f"{what}: {v.mean():+.3f} (95 % range {np.percentile(b, 2.5):+.3f} to {np.percentile(b, 97.5):+.3f}), better for {(v < 0).sum()} of {len(v)}"
    print("\ngroup: mean over the LUTs, shipped -> new")
    for g, n in enumerate(names): a = np.nanmean(table[:, g], 0); print(f"  {n:26s} {a[0, 0]:.3f} -> {a[1, 0]:.3f}, 95 % {a[0, 1]:.2f} -> {a[1, 1]:.2f}; {line('change', change[:, g, 0])}")
    for what, at in (("the test LUTs", ~unseen), ("the unseen LUTs", unseen)): print(line(what, change[at, 0, 0]))
    m = change[:, 0, 0]; b = m[rng.integers(0, len(m), (20000, len(m)))].mean(1); grp = [names.index(n) for n in NORMAL]
    lost = [("no LUT is worse by more than %.2f in its mean" % LUT_LOSS, m.max(), LUT_LOSS), ("the mean 95th percentile does not rise by more than %.2f" % LOSS, change[:, 0, 1].mean(), LOSS), ("the normal RAWs are not worse by more than %.2f" % SAME, change[:, 1, 0].mean(), SAME),
            *((f"{names[g]} is not worse by more than {LOSS:.2f}", np.nanmean(change[:, g, 0]), LOSS) for g in grp)]
    better = -m.mean() >= GAIN and np.percentile(b, 97.5) < 0; print(f"\n{'pass' if better else 'miss'}  the mean over the LUTs falls by {GAIN:.2f} or more, and its 95 % range is below 0: {-m.mean():.3f}")
    for what, v, most in lost: print("pass " if v <= most else "FAIL ", f"{what}: {v:+.3f}")
    safe = all(v <= most for _, v, most in lost); verdict = "do not ship" if not safe or m.mean() > SAME else "ship" if better else "about the same"
    print("verdict:", verdict); return verdict


if __name__ == "__main__":
    what, kit, *rest = sys.argv[1:]; kit = Path(kit); kit.mkdir(parents=True, exist_ok=True)
    {"choose": lambda: choose(kit, Path(rest[0])), "fit": lambda: fit(kit, Path(rest[0]), int(rest[1])), "luck": lambda: luck(kit, Path(rest[0]), int(rest[1])), "kit": lambda: make(kit, *map(Path, rest)), "score": lambda: score(kit, *map(Path, rest))}[what]()
