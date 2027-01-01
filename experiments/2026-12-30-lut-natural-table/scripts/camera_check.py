"""The camera run of Natural's 12-region table in film simulations: make its kit, run it, judge it.

    python camera_check.py kit KIT FITS.pkl POSITIVE.npz TESTRAW.ORF RUN    writes KIT for RUN 1, 2 or 3 of BATCHES; FITS.pkl: from gray_rule.py fit
    python camera_check.py self-check KIT                 the judge on made-up cameras: the right one passes, each wrong one fails
    python camera_check.py run KIT RUN                    develops 13 JPEGs for each batch, unattended, and puts the camera back
    python camera_check.py put-back KIT RUN               only puts the camera back as it was before the first start of the run
    python camera_check.py judge KIT RUN                  exit status 1 when a limit fails

PYTHONPATH holds cli/src of this checkout. ``run`` needs numpy and Pillow, USB mode MTP and a build with natural-regions. After a cut,
the same command goes on; ``../../2026-12-30-lut-refine/camera-run/run_camera.py`` says how it saves and restores the camera."""
import contextlib, json, pickle, shutil, signal, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]; sys.path[:0] = [str(HERE), str(HERE.parents[1] / "2026-12-30-lut-refine/camera-run")]
from epm2mod import lutfit as lf, lutcheck, testraw
from epm2mod.looks import lookfile

LAYOUT, RAW, DEBUG_LOG = ROOT / "data/films/pb130001-layout.json", "PB130001.ORF", 447
CODES = (79, 75, 71, 72, 94, 92, 125, 85, 98, 144, 156, 159)  # the art codes of ART 1 to 12
#: The limits, written before any picture of this run. VISIBLE: what people can see in photographs (NOTES.md); STEP: twice that, between two neighbors of the ramp
VISIBLE, CAST_RISE, STEP, RAMP_PATCHES = 1.25, .5, 2.5, 2
NEUTRAL = ("neutral, table on", "neutral, table off")
LIFTED = "Polaroid PX-680 Warm 3"  # a LUT that lifts black: the camera model once had green stripes there
EXCEPTION = "Fuji Superia 200 XPRO"  # the cast of its grays misses the limit in the model too; the photo score must still get better
#: identity has the most foliage gain; the light grays of colour-pop-red and bright-desaturating were 4 and 8 L* too dark before the fitter had its limits
BATCHES = {
    "1": ((*NEUTRAL, "Kodak Elite 100 XPRO", "Polaroid PX-70 Cold 5", EXCEPTION, "identity", "colour-pop-red"), ("Positive Film", NEUTRAL[0] + ", again", LIFTED, "bright-desaturating", "Polaroid 690 Warm 5", "Fuji FP-100c Negative 2", "teal-orange")),
    # run 2, made to check a margin for the camera's grays (since removed): the fits that it changed, the LUTs over an old limit, and four that no run had
    "2": ((*NEUTRAL, "Kodak Elite 100 XPRO", EXCEPTION, "teal-orange", "colour-pop-red", "bright-desaturating"), ("bleach-bypass", "dimmed-white_F-Log2C", "hue-rotate-20", "split-tone", "velvia-like", "vivid"),
          ("Polaroid Time Zero", "TensionGreen4", "cross-process", "CrispWarm", "BleachBypass1", "Polaroid PX-100UV+")),
    # run 3: the LUTs that run 2 photographed only with the margin; two are there twice, to fill the 12 entries
    "3": ((*NEUTRAL, "velvia-like", "Polaroid Time Zero", "TensionGreen4", "Polaroid Time Zero", "TensionGreen4"),),
}
LIGHT = 2  # L*, the near-white grays


def neutral(on):
    """A film simulation that changes nothing, with the saturation that fits Natural best without the table."""
    flat = lf.quantise(lf.XK.tolist()); A = [256, 0, 0, 0, 256, 0, 0, 0, 256]; m = json.loads((ROOT / "data/films/lut-model.json").read_text()); return dict(G=np.stack([np.arange(1024.)] * 3), gain=round(1.08 / m["satPerGain"]), S=[0] * 6, H=[0] * 6, A=A, P=[v / 128 for v in lf.renormalise(A)], cb=flat, cr=flat, natural_regions=on)


def lab(rgb): return np.stack(lf.srgb_to_lab(*np.asarray(rgb, float).T), 1)
def error(a, b): return lf.de2000(*a.T, *b.T, lf.KL)
def rms(e, w): return float(np.sqrt(e * e @ w / w.sum()))
def steps(x): return np.linalg.norm(np.diff(x, axis=0), axis=1)


def batches(folder): return range(1, len(list(Path(folder).glob("pack-*.bin"))) + 1)


def kit(out, fits, positive, raw, which):
    """Each LUT is in its batch with today's fit and the new one."""
    import table_fits as F
    out = Path(out); out.mkdir(parents=True); shutil.copy(raw, out / RAW); shutil.copy(LAYOUT, out / LAYOUT.name); got = pickle.loads(Path(fits).read_bytes()); model = F.old.MODEL; tab = F.tables(True); jpg = np.reshape(model["patches"]["jpg"], (-1, 3)); plans = []
    pick = lambda start: next(n for n in got if n.startswith(start)); positive = {**lutcheck.stages(dict(np.load(positive))), "A": np.load(positive)["A"].ravel().tolist()}
    alone = {NEUTRAL[0]: neutral(True), NEUTRAL[1]: neutral(False), "Positive Film": positive, NEUTRAL[0] + ", again": neutral(True)}
    for b, chosen in enumerate(BATCHES[which], 1):
        slots = [(n, alone[n], None) for n in chosen if n in alone]
        for n in (pick(n) for n in chosen if n not in alone): g = got[n]; t = lf.target_rgb(g["cube"], jpg); slots += [(n + ", today", g["today"], t), (n + ", new", g["chosen"], t)]
        truth = {}
        for art, (n, f, t) in enumerate(slots, 1):
            on, off = ({**f, "natural_regions": v} for v in (True, False)); truth |= {f"on{art}": lutcheck.predict(on, model, tab).round(2), f"off{art}": lutcheck.predict(off, model, tab).round(2)}
            if t is not None: truth[f"target{art}"] = t.round(2)
        np.savez_compressed(out / f"truth-{b}.npz", **truth); (out / f"names-{b}.json").write_text(json.dumps([[n, bool(f.get("natural_regions"))] for n, f, _ in slots], indent=1))
        (out / f"pack-{b}.bin").write_bytes(lutcheck.pack([lutcheck.Slot(a, f"T{b} {a:02d}", f, None) for a, (_, f, _) in enumerate(slots, 1)]))
        import run_camera as R
        plans.append({"name": f"table-{b}", **{k: v for key, v_ in (("raw", RAW), ("layout", LAYOUT.name), ("pack", f"pack-{b}.bin")) for k, v in ((key, v_), (key + "_sha", R.sha((out / v_).read_bytes())))}})
    (out / "plan-table.json").write_text(json.dumps(plans, indent=1)); packs_hold_the_names(out); print("kit in", out)


def packs_hold_the_names(folder):
    """The table's switch, byte 161 of a record, is in the look packs as in the names: the first kit had it off in all of them."""
    for b in batches(folder):
        data = (Path(folder) / f"pack-{b}.bin").read_bytes(); got = [bool(data[at + 161]) for at in range(lookfile.HEADER_BYTES, len(data), lookfile.RECORD_BYTES)]; want = [on for _, on in json.loads((Path(folder) / f"names-{b}.json").read_text())]
        if got != want: sys.exit(f"pack-{b}.bin has Natural's table on in {got}, not in {want}: make the kit again")


def run(folder, out, only_put_back=False):
    """Develop the batches with the Debug Log On and keep its film_regions records."""
    import run_camera as R
    from epm2mod.camera import Camera
    from epm2mod.camrecipes import settings_for
    from epm2mod.paths import RepoPaths
    repo, folder, out = RepoPaths(ROOT), Path(folder), Path(out); packs_hold_the_names(folder)
    def stop(*_): raise KeyboardInterrupt("a stop signal")
    for s in (signal.SIGTERM, signal.SIGHUP): signal.signal(s, stop)

    @contextlib.contextmanager
    def connect():
        with Camera.connect(repo, wait=60, say=lambda s: print("   ", s, flush=True)) as camera:
            inner, names = camera.develop, iter(b["name"] for b in plan if not (out / b["name"]).exists())
            def develop(*a):
                records = []
                try:
                    camera.live_view()
                    with settings_for(camera.cam, {DEBUG_LOG: 1}):
                        camera.open_menu("Shooting Menu 1"); camera.live_view()       # the firmware reads the setting Debug Log while a menu opens
                        with camera.logging(repo) as records: return inner(*a)
                finally: (out / f"log-{next(names)}.json").write_text(json.dumps({"lost": getattr(records, "lost", None), "records": [r for r in records if r["event"] == "film_regions"]}, default=str))
            camera.develop = develop; yield camera
    plan = json.loads((folder / "plan-table.json").read_text())
    try: return R.go(connect, folder, out, plan, lutcheck.DEVELOP, lambda c: c.states, only_put_back)
    except R.Stop as error: print("STOPPED:", error); return 1


def judge(folder, reads, logs, show=True):
    """Every limit on the patch colors ``reads[batch][entry]`` (entry 0: Natural) and the log records; the names of those that fail."""
    folder = Path(folder); p = json.loads((ROOT / "data/films/lut-model.json").read_text())["patches"]; w, kind, ref = np.array(p["weight"]), np.array(p["kind"]), np.reshape(p["jpg"], (-1, 3)); limits = lutcheck._limits(lutcheck.load_accuracy(ROOT / "data/films/lut-model-accuracy.json")); fails = []; ramp = np.flatnonzero(kind == 2); ramp = ramp[np.argsort(ref[ramp] @ [.299, .587, .114], kind="stable")]; nl = lab(ref); near = np.where(np.hypot(nl[:, 1], nl[:, 2]) < 5, w, 0)

    def check(name, value, limit, low=False, only_shown=False):
        ok = value >= limit if low else value <= limit
        if show: print(f"  {'ok  ' if ok else 'note' if only_shown else 'FAIL'} {name}: {value:.2f}, limit {'at least' if low else 'at most'} {limit:.2f}")
        if not ok and not only_shown: fails.append(name)
    for b, colors in reads.items():
        names, truth = json.loads((folder / f"names-{b}.json").read_text()), np.load(folder / f"truth-{b}.npz"); ok = np.isfinite(colors).all((0, 2)); W = np.where(ok, w, 0); g = ramp[ok[ramp]]; kinds = [k if o else 0 for k, o in zip(kind.tolist(), ok)]; seen = {}
        natural = np.nan_to_num(colors[0]); say = print if show else (lambda *_: None); say(f"batch {b}"); check(f"batch {b}: Natural against the model's reading", rms(error(lab(natural), nl), W), lutcheck.NATURAL_LIMIT)
        for art, (name, on) in enumerate(names, 1):
            c = lab(np.nan_to_num(colors[art])); a, z = (lab(truth[k + str(art)]) for k in ("on", "off")); model, other = (a, z) if on else (z, a)
            for r in lf.score(np.where(ok[:, None], model, 0), kinds, np.where(ok, lf.de2000(*c.T, *model.T), 0))["groups"]:
                if r["mean"] > limits.get(r["id"], limits["all"]): check(f"{name}: camera against the model, {r['label']}", r["mean"], limits.get(r["id"], limits["all"]))
            far = rms(error(a, z), W)
            if far > VISIBLE / 2: check(f"{name}: distance to the model with the table {'on' if on else 'off'}, as a share of that with it {'off' if on else 'on'}", rms(error(c, model), W) / rms(error(c, other), W), .75)
            if name.startswith(NEUTRAL[0]): check(f"{name}: photo score against Natural", rms(error(c, lab(natural)), W), rms(error(a, nl), W) + .5)
            if f"target{art}" not in truth.files: continue
            t = lab(truth[f"target{art}"]); q = np.hypot(*(c - t)[:, 1:].T); e = error(c, t); third = np.minimum((nl[g, 0] / 100 * 3).astype(int), 2); high = g[t[g, 0] > 85]; grays = {k: float(e[g][third == n].mean()) for n, k in enumerate(("dark", "middle", "light"))} | {"white": abs(float((c - t)[high, 0].mean())) if len(high) else 0.}; up = steps(c[g]) - steps(t[g]); value = dict(score=rms(error(c, t), W), near=float(q @ np.where(ok, near, 0) / near[ok].sum()), ramp=float(q[g].mean()), step=float(np.sort(up)[-1 - RAMP_PATCHES]), **grays); lut, which = name.rsplit(", ", 1)
            if which == "today": seen = value; continue
            say(f"  {lut}: today -> new " + ", ".join(f"{k} {seen[k]:.2f} -> {value[k]:.2f}" for k in value)); spare = lut.startswith(EXCEPTION)
            check(f"{lut}: photo score, new less today", value["score"] - seen["score"], 0)
            for k, what in (("near", "near-grays"), ("ramp", "gray ramp")): check(f"{lut}: {what}", value[k], max(min(seen[k] + CAST_RISE, VISIBLE), seen[k]), only_shown=spare)
            for k in ("dark", "middle", "light"): check(f"{lut}: {k} grays with their lightness", value[k], max(VISIBLE, seen[k]), only_shown=spare)
            check(f"{lut}: lightness of the near-white grays, L*", value["white"], max(LIGHT, seen["white"]))
            check(f"{lut}: step of the gray ramp above the LUT's", value["step"], max(seen["step"], STEP), only_shown=spare)
        told = {}
        for r in logs.get(b, []): told.setdefault(int(r["args"]["code"]), set()).add(int(r["args"]["natural"]))
        want = {CODES[a]: {int(on)} for a, (_, on) in enumerate(names)}; bad = {c: (sorted(told.get(c, ())), sorted(v)) for c, v in want.items() if told.get(c) != v}
        if bad: fails.append(f"batch {b}: log")
        say(f"  {'FAIL' if bad else 'ok  '} batch {b}: film_regions records of the 12 entries" + (f"; code: (logged, wanted) {bad}" if bad else ""))
    return fails


def read(folder, out):
    layout = testraw.load_layout(LAYOUT); reads, logs = {}, {}
    for b in batches(folder): reads[b] = np.stack([testraw.read((Path(out) / f"table-{b}" / f"{n:02d}.jpg").read_bytes(), layout)[layout.model] for n in range(13)]); logs[b] = json.loads((Path(out) / f"log-table-{b}.json").read_text())["records"]
    return reads, logs


def self_check(folder):
    """Made-up cameras: the model's own pictures with noise, and faults."""
    folder = Path(folder); packs_hold_the_names(folder); rng = np.random.default_rng(1); p = json.loads((ROOT / "data/films/lut-model.json").read_text())["patches"]; ref = np.reshape(p["jpg"], (-1, 3)); bad = 0

    def camera(change=lambda b, a, name, on, truth: truth[("on" if on else "off") + str(a)], logged=lambda on: on):
        reads, logs = {}, {}
        for b in batches(folder):
            names, truth = json.loads((folder / f"names-{b}.json").read_text()), np.load(folder / f"truth-{b}.npz"); pics = [ref] + [change(b, a, n, on, truth) for a, (n, on) in enumerate(names, 1)]
            reads[b] = np.clip(np.stack(pics) + rng.normal(0, .3, (13, *ref.shape)), 0, 255); logs[b] = [{"args": {"code": CODES[a], "natural": int(logged(on))}} for a, (_, on) in enumerate(names)]
        return reads, logs
    right = lambda b, a, n, on, t: t[("on" if on else "off") + str(a)]
    other = lambda b, a, n, on, t: next(v for m, (x, o) in enumerate(json.loads((folder / f"names-{b}.json").read_text()), 1) if x == n for v in [t[("on" if o else "off") + str(m + (1 if n.endswith("today") else -1))]]) if n.endswith(("today", "new")) else right(b, a, n, on, t)
    def striped(b, a, n, on, t): x = right(b, a, n, on, t).copy(); r = np.flatnonzero(np.array(p["kind"]) == 2); r = r[np.argsort(ref[r] @ [.299, .587, .114], kind="stable")]; x[r[4:16:3]] = 0, 51, 0; return x if n.endswith("new") else right(b, a, n, on, t)
    for name, args, want in (("the model's own pictures", {}, ""), ("firmware that ignores the flag", {"change": lambda b, a, n, on, t: t[f"off{a}"], "logged": lambda on: False}, "table on"), ("the table always on", {"change": lambda b, a, n, on, t: t[f"on{a}"], "logged": lambda on: True}, "table off"),
                             ("today and new swapped", {"change": other}, "new less today"), ("green stripes near black", {"change": striped}, "step of the gray ramp"), ("a cast of 4 codes", {"change": lambda b, a, n, on, t: right(b, a, n, on, t) + [0, 4, 0]}, "against the model"), ("light grays 4 L* darker", {"change": lambda b, a, n, on, t: right(b, a, n, on, t) - (10 * (ref > 205)) * n.endswith("new")}, "near-white"), ("no log records", {"logged": lambda on: 9}, "log")):
        got = judge(folder, *camera(**args), show=False); ok = not got if not want else any(want in f for f in got); bad += not ok; print("ok  " if ok else "FAIL", name, "->", f"{len(got)} limits fail" + (f", first: {got[0]}" if got else ""))
    return int(bad > 0)


if __name__ == "__main__":
    what, *rest = sys.argv[1:]
    if what == "kit": kit(*rest)
    elif what == "run": sys.exit(run(*rest))
    elif what == "put-back": sys.exit(run(*rest, only_put_back=True))
    elif what == "self-check": sys.exit(self_check(*rest))
    elif what == "judge": failed = judge(rest[0], *read(*rest)); print("PASS" if not failed else f"{len(failed)} limits fail:\n  " + "\n  ".join(failed)); sys.exit(bool(failed))
    else: sys.exit(__doc__)
