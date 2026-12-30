"""The 300 settings of the camera run, 12 per look pack, and which of them are held out. The same numbers on every run.

    python settings.py KIT      writes KIT/settings.pkl, KIT/pack-NN.bin and KIT/settings.json (types and split)

Every setting is a parameter vector of the fitter (lutfit: 48 tone-curve knots, saturation, six S, six H, six matrix
numbers, 16 chroma-curve heights), so each value is inside the range that the fitter may use."""
import json, math, pickle, sys
from pathlib import Path
import numpy as np
from epm2mod import lutcheck, lutfit as lf

ROOT = Path(__file__).resolve().parents[3]
SEED = 20261230
MODEL = json.loads((ROOT / "data/films/lut-model.json").read_text())
SPG = MODEL["satPerGain"]
X = np.arange(1024) / 1023
OFF0 = np.array(lf.off([lf.rint(v * 128) for v in lf.M5300]), float)
CHROMA0 = np.array(lf.q_of(lf.XK))
rng = np.random.default_rng(SEED)


def setting(tones=None, sat=1.0, S=(0,) * 6, H=(0,) * 6, off=OFF0, cb=CHROMA0, cr=CHROMA0):
    """One setting as a fit: the values as the look file stores them. ``tones``: three curves, 0 to 1 at each of X."""
    tones = [X] * 3 if tones is None else tones
    p = np.array(lf.knots_of([np.maximum.accumulate(np.clip(t, 0, 1)) * 1023 for t in tones]))
    G = np.round(lf.curves_of(p)).astype(int)
    for g in G:
        for i in range(1, 1024): g[i] = min(max(g[i], g[i - 1]), g[i - 1] + 15)
    A = lf.find_a(lf.p_of(np.clip(off, OFF0 - 64, OFF0 + 64)))
    clip = lambda q: np.clip(q, CHROMA0 * math.sqrt(0.35), CHROMA0 * math.sqrt(1.6))
    return {"G": G, "gain": int(round(sat / SPG)), "S": [int(np.clip(round(v), -40, 40)) for v in S], "H": [int(np.clip(round(v), -20, 20)) for v in H],
            "A": A, "P": [v / 128 for v in lf.renormalise(A)], "cb": lf.quantise(lf.ys_of(clip(np.asarray(cb)))), "cr": lf.quantise(lf.ys_of(clip(np.asarray(cr))))}


gamma = lambda g: X ** g
lift = lambda b, w=1.0: b + (w - b) * X
def contrast(k): return X + k * np.sin(2 * np.pi * X) / (2 * np.pi) * -1
def unit(i, v, n=6): return [v if j == i else 0 for j in range(n)]
def tone(level):
    """Three random smooth curves; ``level`` 0 to 1 is how far they are from the straight line."""
    base = (gamma(2 ** (level * rng.uniform(-1, 1))), contrast(level * rng.uniform(-.9, .9)))
    out = []
    for _ in range(3):
        g = 2 ** (level * rng.uniform(-.35, .35)); b, w = level * rng.uniform(0, .18), 1 - level * rng.uniform(0, .2)
        out.append(b + (w - b) * np.interp(base[0], X, base[1]) ** g)
    return out
def matrix(level): return OFF0 + level * rng.uniform(-64, 64, 6)
def chroma(level): return CHROMA0 * np.sqrt(np.clip(1 + level * rng.uniform(-.65, .6, 8), .35, 1.6))
def six(level, most): return np.round(level * rng.uniform(-most, most, 6))
sign = lambda: rng.choice([-1, 1])


def sweeps():
    one = lambda kind, name, **kw: (kind, name, setting(**kw))
    for i, a in enumerate("RGBYCM"):
        for v in (-40, -20, 20, 40): yield one("S", f"S{a} {v}", S=unit(i, v))
        for v in (-20, -10, 10, 20): yield one("H", f"H{a} {v}", H=unit(i, v))
    for i in range(6):
        for v in (-64, -32, 32, 64): yield one("matrix", f"P{i} {v}", off=OFF0 + unit(i, v))
    for v in (0.0, 0.3, 0.6, 0.8, 1.2, 1.35, 1.5, 1.65): yield one("gain", f"saturation {v}", sat=v)
    for n, t in {"gamma 0.5": [gamma(.5)] * 3, "gamma 0.75": [gamma(.75)] * 3, "gamma 1.4": [gamma(1.4)] * 3, "gamma 2": [gamma(2)] * 3,
                 "contrast up": [contrast(.8)] * 3, "contrast down": [contrast(-.8)] * 3, "black lifted 0.1": [lift(.1)] * 3, "black lifted 0.3": [lift(.3)] * 3,
                 "white 0.8": [lift(0, .8)] * 3, "red up blue down": [gamma(.7), X, gamma(1.4)], "red down blue up": [gamma(1.4), X, gamma(.7)],
                 "green up": [X, gamma(.75), X], "tinted black": [lift(.2), X, lift(.1)], "tinted white": [X, lift(0, .92), lift(0, .75)]}.items():
        yield one("tone", n, tones=t)
    low, high = CHROMA0 * math.sqrt(.35), CHROMA0 * math.sqrt(1.6)
    ends = lambda a, b: np.concatenate([a[:4], b[4:]])
    for n, (cb, cr) in {"both low": (low, low), "both high": (high, high), "Cb low": (low, CHROMA0), "Cb high": (high, CHROMA0), "Cr low": (CHROMA0, low),
                        "Cr high": (CHROMA0, high), "blue only": (ends(low, high), CHROMA0), "yellow only": (ends(high, low), CHROMA0),
                        "red only": (CHROMA0, ends(low, high)), "cyan only": (CHROMA0, ends(high, low)), "steps": (CHROMA0 * np.sqrt([1.6, .35] * 4), CHROMA0 * np.sqrt([.35, 1.6] * 4)),
                        "random 1": (chroma(1), chroma(1)), "random 2": (chroma(1), chroma(1)), "random 3": (chroma(1), chroma(1))}.items():
        yield one("chroma", n, cb=cb, cr=cr)


def extreme(stage):
    if stage == "matrix": return {"off": OFF0 + rng.choice([-1, 1], 6) * rng.uniform(32, 64, 6)}
    if stage == "S": return {"S": rng.choice([-1, 1], 6) * rng.uniform(20, 40, 6)}
    if stage == "H": return {"H": rng.choice([-1, 1], 6) * rng.uniform(10, 20, 6)}
    if stage == "gain": return {"sat": rng.choice([rng.uniform(.3, .7), rng.uniform(1.25, 1.6)])}
    if stage == "tone": return {"tones": tone(1)}
    return {"cb": chroma(1), "cr": chroma(1)}


def pairs():
    for a, b in (("matrix", "S"), ("matrix", "H"), ("matrix", "gain"), ("matrix", "tone"), ("S", "H"), ("S", "gain"), ("S", "tone"), ("H", "gain"), ("H", "tone"),
                 ("gain", "tone"), ("gain", "chroma"), ("tone", "chroma")):
        for n in range(4): yield "pair", f"{a} + {b} {n + 1}", setting(**extreme(a), **extreme(b))


def random(n):
    for i in range(n):
        level = (i + .5) / n                                # mild to extreme, evenly
        yield "random", f"level {level:.2f}", setting(tone(level), 1 + level * rng.uniform(-.6, .6), six(level, 40), six(level, 20), matrix(level), chroma(level), chroma(level))


def near(n):
    files = sorted((ROOT / "data/films/fits").glob("*.npz")); files = [f for f in files if "Cb_slope17" in np.load(f)]
    for i, k in enumerate(rng.permutation(len(files))[:n]):
        f = dict(np.load(files[k])); jit = lambda a, by: np.asarray(a, float) * (1 + rng.uniform(-by, by, np.shape(a)))
        q = lambda c: jit(lf.q_of(np.maximum.accumulate(f[c][1][:11].astype(float))), .1)
        yield "near a fit", files[k].stem, setting([jit(g / 1023, 0) ** (2 ** rng.uniform(-.15, .15)) for g in f["G"].reshape(3, -1)], int(f["gain"]) * SPG * rng.uniform(.9, 1.1),
                                                   f["S"] + rng.uniform(-5, 5, 6), f["H"] + rng.uniform(-3, 3, 6), np.array(lf.off(f["P"].ravel() * 128)) + rng.uniform(-6, 6, 6), q("Cb"), q("Cr"))


def build():
    """(type, name, fit, held out) of each setting, in the order of the packs."""
    rows = [("neutral", "neutral", setting())] + [*sweeps()] + [*pairs()] + [*near(36)]
    rows += random(297 - len(rows))
    kinds, held = np.array([r[0] for r in rows]), np.zeros(len(rows), bool)
    for k in dict.fromkeys(kinds):
        at = rng.permutation(np.flatnonzero(kinds == k)); held[at[:round(len(at) * .2)]] = True
    fit = [i for i in range(len(rows)) if not held[i]]
    first = [0] + [rng.choice([i for i in fit if kinds[i] == k]) for k in ("S", "H", "matrix", "gain", "tone", "chroma", "pair", "random", "random", "near a fit", "near a fit")]
    first = list(dict.fromkeys(int(i) for i in first))
    rest = [int(i) for i in rng.permutation(len(rows)) if i not in first]
    order = first + [rest.pop() for _ in range(12 - len(first))] + rest
    out = [(*rows[i], bool(held[i])) for i in order]
    for n, at in enumerate((0, 3, 9)): out.insert(100 + 90 * n, ("repeat", out[at][1], out[at][2], False))   # three settings of the first pack again
    return out


if __name__ == "__main__":
    kit = Path(sys.argv[1]); kit.mkdir(parents=True, exist_ok=True); rows = build()
    assert len(rows) == 300, len(rows)
    for b in range(25):
        slots = [lutcheck.Slot(n + 1, f"B{b:02d} {n + 1:02d}", rows[12 * b + n][2], None) for n in range(12)]
        (kit / f"pack-{b:02d}.bin").write_bytes(lutcheck.pack(slots))
    held = [i for i, r in enumerate(rows) if r[3]][:60]     # for the normal RAW: only settings that fit nothing
    for b in range(5):
        slots = [lutcheck.Slot(n + 1, f"H{b} {n + 1:02d}", rows[held[12 * b + n]][2], None) for n in range(12)]
        (kit / f"pack-h{b}.bin").write_bytes(lutcheck.pack(slots))
    (kit / "held.json").write_text(json.dumps(held)); pickle.dump(rows, open(kit / "settings.pkl", "wb"))
    (kit / "settings.json").write_text(json.dumps([{"batch": i // 12, "art": i % 12 + 1, "type": k, "name": n, "held_out": h} for i, (k, n, _, h) in enumerate(rows)], indent=0))
    ks = [r[0] for r in rows]; print({k: (ks.count(k), sum(r[3] for r in rows if r[0] == k)) for k in dict.fromkeys(ks)}, "held out:", sum(r[3] for r in rows))
    print("first pack:", [(r[0], r[1]) for r in rows[:12]])
