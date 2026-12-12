# A copy: the source of truth is web/packages/ui/src/lib/lut (fit.ts, lm.ts). cli/tests/test_lut_parity.py compares the two.
"""The browser's LUT fitter in Python: web/packages/ui/src/lib/lut (cube.ts, color.ts, model.ts, lm.ts, fit.ts) line
for line, with the same float64 arithmetic in the same order, so that the two give the same fit. Sums that decide the
steps (the cost, Jᵀr, JᵀJ) are sequential like the TypeScript loops (np.cumsum), and the Cholesky solve is plain
Python. What can still differ is the last bit of a transcendental function (pow, cbrt, atan2, sin, cos, exp: V8's
against the C library's); experiments/2026-12-01-lut-camera-test/scripts/compare_lut_fit.py reports how far that moves the fit.

    uv run python web/scripts/fit_lut_lm.py FILE.cube [--fast] [-o FIT.npz]

It reads data/films/lut-model.json and web/apps/site/public/lut/firmware-tables.json (export_lut_model.py) and writes
a fit file for `epm2mod look pack` (as fit_lut.py does). Keep it in step with the TypeScript.
"""

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CURVE_POINTS = 1024
XK = np.array([0, 28, 58, 88, 108, 128, 148, 168, 198, 228, 255], float)
M5300 = [v / 256 for v in (418, -140, -22, -56, 360, -48, 14, -132, 374)]
SEC = np.array([-1, 3, 5, 3, -1, 4, 5, 4, -1])
KN = 16
KX = np.array([(k * (CURVE_POINTS - 1)) / (KN - 1) for k in range(KN)])
I_SAT = 3 * KN
I_S, I_H = I_SAT + 1, I_SAT + 7
I_P, I_Q = I_H + 6, I_H + 12
N_PARAMS = I_Q + 16
EPS = math.sqrt(2.220446049250313e-16)
D2R = math.pi / 180
np.seterr(all="ignore")  # np.where computes both branches; the unused one may divide by zero
P25_7 = 25**7


# ---- cube.ts ----
def parse_cube(text):
    size1 = size3 = 0
    dmin, dmax, range1, range3, rows = [0.0] * 3, [1.0] * 3, None, None, []
    for line, raw in enumerate(text.splitlines(), 1):
        t = raw.split("#")[0].strip()
        if not t:
            continue
        key, *rest = t.split()
        if key[0] in "-+.0123456789":
            vals = [float(w) for w in [key, *rest]]
            assert len(vals) == 3, f"line {line}: expected 3 numbers"
            rows += vals
            continue
        if key == "LUT_1D_SIZE":
            size1 = int(float(rest[0]))
        elif key == "LUT_3D_SIZE":
            size3 = int(float(rest[0]))
        elif key == "DOMAIN_MIN":
            dmin = [float(w) for w in rest]
        elif key == "DOMAIN_MAX":
            dmax = [float(w) for w in rest]
        elif key == "LUT_1D_INPUT_RANGE":
            range1 = [float(w) for w in rest]
        elif key == "LUT_3D_INPUT_RANGE":
            range3 = [float(w) for w in rest]
    assert len(rows) == 3 * (size1 + size3**3), "the table does not match its sizes"
    data = np.array(rows, np.float32).astype(float)  # cube.ts keeps the table as Float32Array

    def table(size, d, rng):
        lo, hi = ([rng[0]] * 3, [rng[1]] * 3) if rng else (dmin, dmax)
        return {"size": size, "data": d, "min": lo, "max": hi}

    return (table(size1, data[: 3 * size1], range1) if size1 else None,
            table(size3, data[3 * size1:], range3) if size3 else None)


def _at(t, x, c):
    lo, hi = t["min"][c], t["max"][c]
    return min(max((x - lo) / (hi - lo), 0), 1) * (t["size"] - 1)


def apply_cube(cube, r, g, b):
    rgb = [min(max(v, 0), 1) for v in (r, g, b)]
    t1, t3 = cube
    if t1:
        d = t1["data"]
        for c in range(3):
            p = _at(t1, rgb[c], c)
            i = min(math.floor(p), t1["size"] - 2)
            f = p - i
            rgb[c] = d[3 * i + c] * (1 - f) + d[3 * (i + 1) + c] * f
    if t3:
        n, d = t3["size"], t3["data"]
        pr, pg, pb = (_at(t3, rgb[c], c) for c in range(3))
        r0, g0, b0 = (min(math.floor(p), n - 2) for p in (pr, pg, pb))
        fr, fg, fb = pr - r0, pg - g0, pb - b0
        out = []
        for c in range(3):
            v = 0.0
            for k in range(8):
                dr, dg, db = k & 1, (k >> 1) & 1, (k >> 2) & 1
                w = (fr if dr else 1 - fr) * (fg if dg else 1 - fg) * (fb if db else 1 - fb)
                if w:
                    v += w * d[3 * (r0 + dr + n * (g0 + dg + n * (b0 + db))) + c]
            out.append(v)
        rgb = out
    return rgb


# ---- dmath.ts: elementary functions from +, -, *, /, sqrt and floor, the same bits in both languages ----
PI = 3.141592653589793
LN2_HI, LN2_LO = 0.6931471803691238, 1.9082149292705877e-10
PIO2_HI, PIO2_LO = 1.5707963267341256, 6.077100506506192e-11
EXP, SIN, COS, ATAN = [1.0], [1.0], [1.0], [1.0]
for _k in range(1, 16):
    EXP.append(EXP[_k - 1] / _k)
for _k in range(1, 10):
    SIN.append(-SIN[_k - 1] / (2 * _k * (2 * _k + 1)))
    COS.append(-COS[_k - 1] / ((2 * _k - 1) * (2 * _k)))
for _k in range(1, 13):
    ATAN.append((-1 if _k % 2 else 1) / (2 * _k + 1))


def horner(c, x):
    s = np.zeros_like(x)
    for k in range(len(c) - 1, -1, -1):
        s = c[k] + x * s
    return s


CBRT = (0.49714322, 0.68823069, -0.1861571, (1, 1.2599210498948732, 1.5874010519681994))
ROOT5 = (0.67341882, 0.46591424, -0.13996567, (1, 1.148698354997035, 1.3195079107728942, 1.515716566510398, 1.7411011265922482))


def root(x, n):
    """dmath.cbrt and root5, element by element."""
    x, c = np.frexp(np.asarray(x, float))  # dmath.split
    g0, g1, g2, scales = CBRT if n == 3 else ROOT5
    y = g0 + x * (g1 + x * g2)
    for _ in range(3):
        y2 = y * y
        p = y2 if n == 3 else y2 * y2
        y = y - (p * y - x) / (n * p)
    q = np.floor(c / n)
    return y * np.array(scales)[(c - q * n).astype(int)] * np.ldexp(1.0, q.astype(int))


def cbrt(x):
    return root(x, 3)


def pow24(x):
    r = root(x, 5)
    return x * x * (r * r)


def pow7(x):
    x2 = x * x
    return x2 * x2 * x2 * x


def hypot(a, b):
    return np.sqrt(a * a + b * b)


def dexp(x):
    k = np.floor(x / (LN2_HI + LN2_LO) + 0.5)
    r = x - k * LN2_HI - k * LN2_LO
    scale = np.ldexp(1.0, np.clip(k, -1060, 1060).astype(int))  # exact: the TypeScript multiplies by 2 k times
    return np.where(x < -700, 0.0, horner(EXP, r) * scale)


def sin_cos(x):
    k = np.floor((x * 2) / PI + 0.5)
    r = x - k * PIO2_HI - k * PIO2_LO
    r2 = r * r
    s, c = r * horner(SIN, r2), horner(COS, r2)
    q = np.fmod(np.fmod(k, 4) + 4, 4)
    return (np.where(q == 0, s, np.where(q == 1, c, np.where(q == 2, -s, -c))),
            np.where(q == 0, c, np.where(q == 1, -s, np.where(q == 2, -c, s))))


def dsin(x):
    return sin_cos(x)[0]


def dcos(x):
    return sin_cos(x)[1]


def atan(t):
    inv = t > 1
    t = np.where(inv, 1 / t, t)
    t = t / (1 + np.sqrt(1 + t * t))
    t = t / (1 + np.sqrt(1 + t * t))
    a = 4 * (t * horner(ATAN, t * t))
    return np.where(inv, PI / 2 - a, a)


def atan2(y, x):
    ay = np.abs(y)
    a = np.where(x > 0, atan(ay / x), np.where(x < 0, PI - atan(ay / -x), np.where(ay > 0, PI / 2, 0.0)))
    return np.where(y < 0, -a, a)


# ---- color.ts ----
def srgb_to_lab(r, g, b):
    def decode(c):
        x = np.minimum(np.maximum(c, 0), 255) / 255
        return np.where(x <= 0.04045, x / 12.92, pow24((np.maximum(x, 0.04045) + 0.055) / 1.055))

    def f(t):
        return np.where(t > 216 / 24389, cbrt(np.maximum(t, 216 / 24389)), ((24389 / 27) * t + 16) / 116)

    R, G, B = decode(r), decode(g), decode(b)
    fx = f((0.4124564 * R + 0.3575761 * G + 0.1804375 * B) / 0.95047)
    fy = f(0.2126729 * R + 0.7151522 * G + 0.072175 * B)
    fz = f((0.0193339 * R + 0.119192 * G + 0.9503041 * B) / 1.08883)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def de2000(L1, a1, b1, L2, a2, b2):
    Cm = (hypot(a1, b1) + hypot(a2, b2)) / 2
    Cm7 = pow7(Cm)
    G = 0.5 * (1 - np.sqrt(Cm7 / (Cm7 + P25_7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = hypot(a1p, b1), hypot(a2p, b2)
    h1 = np.fmod(np.fmod(atan2(b1, a1p) / D2R, 360) + 360, 360)
    h2 = np.fmod(np.fmod(atan2(b2, a2p) / D2R, 360) + 360, 360)
    dL, dC = L2 - L1, C2p - C1p
    zero = C1p * C2p == 0
    dh = h2 - h1
    dh = np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh))
    dh = np.where(zero, 0, dh)
    dH = 2 * np.sqrt(C1p * C2p) * dsin((dh * D2R) / 2)
    Lm, Cpm, hs = (L1 + L2) / 2, (C1p + C2p) / 2, h1 + h2
    hm = np.where(np.abs(h1 - h2) <= 180, hs / 2, np.where(hs < 360, (hs + 360) / 2, (hs - 360) / 2))
    hm = np.where(zero, hs, hm)
    T = (1 - 0.17 * dcos((hm - 30) * D2R) + 0.24 * dcos(2 * hm * D2R) + 0.32 * dcos((3 * hm + 6) * D2R)
         - 0.2 * dcos((4 * hm - 63) * D2R))
    Lm50 = (Lm - 50) * (Lm - 50)
    Sl = 1 + (0.015 * Lm50) / np.sqrt(20 + Lm50)
    Sc = 1 + 0.045 * Cpm
    Sh = 1 + 0.015 * Cpm * T
    Cpm7 = pow7(Cpm)
    e = (hm - 275) / 25
    Rt = -2 * np.sqrt(Cpm7 / (Cpm7 + P25_7)) * dsin(60 * dexp(-(e * e)) * D2R)
    lt, ct, ht = dL / Sl, dC / Sc, dH / Sh
    return np.sqrt(lt * lt + ct * ct + ht * ht + Rt * ct * ht)


# ---- model.ts ----
def rint(x):
    return float(np.rint(x))


def tab(t, x):
    n = len(t) - 1
    i = np.clip(np.floor(x), 0, n - 1).astype(int)
    a = t[i]
    out = a + (x - i) * (t[i + 1] - a)
    return np.where(~(x > 0), t[0], np.where(x >= n, t[n], out))


def interp(x, xp, fp):
    n = len(xp) - 1
    i = np.clip(np.searchsorted(xp, x, "left") - 1, 0, n - 1)
    x0, f0 = xp[i], fp[i]
    out = f0 + ((x - x0) * (fp[i + 1] - f0)) / (xp[i + 1] - x0)
    return np.where(x <= xp[0], fp[0], np.where(x >= xp[n], fp[n], out))


def odd(t, x):
    return np.where(x < 0, -tab(t, -x), np.where(x > 0, tab(t, x), 0.0))


def ycc2rgb(y, cb, cr):
    r = y + (cr - 128) * 1.402
    b = y + (cb - 128) * 1.772
    return r, (y - 0.299 * r - 0.114 * b) / 0.587, b


def render_pre(m, G, sat, S, H, P, u0, u1, u2):
    v = np.stack([P[0] * u0 + P[1] * u1 + P[2] * u2, P[3] * u0 + P[4] * u1 + P[5] * u2, P[6] * u0 + P[7] * u1 + P[8] * u2], 1)
    rows = np.arange(len(v))
    at = lambda o: v[rows, o]  # noqa: E731
    o0 = np.where(v[:, 1] > v[:, 0], 1, 0)
    o0 = np.where(v[:, 2] > at(o0), 2, o0)
    oa, ob = (o0 + 1) % 3, (o0 + 2) % 3
    swap = at(oa) >= at(ob)
    o1, o2 = np.where(swap, oa, ob), np.where(swap, ob, oa)
    w1, w2 = at(o0) - at(o1), at(o1) - at(o2)
    k2 = SEC[3 * o0 + o1]
    xv = m["xv"].reshape(6, 6)
    Sa, Ha = np.asarray(S, float), np.asarray(H, float)
    for k, w in ((o0, w1), (k2, w2)):
        s, h = Sa[k], Ha[k]
        for c in range(3):
            v[:, c] = np.where(w != 0, v[:, c] + w * (s * xv[k, c] + h * xv[k, 3 + c]), v[:, c])
    b0 = odd(G[0], odd(m["base"], m["K"] * v[:, 0])) / 4
    b1 = odd(G[1], odd(m["base"], m["K"] * v[:, 1])) / 4
    b2 = odd(G[2], odd(m["base"], m["K"] * v[:, 2])) / 4
    y = 0.299 * b0 + 0.587 * b1 + 0.114 * b2
    yl = tab(m["ident"], np.maximum(y, 0)) / 4
    cl = m["clamp"]
    cb = np.minimum(np.maximum(0.564 * sat * (b2 - y), -cl), cl) + 128
    cr = np.minimum(np.maximum(0.713 * sat * (b0 - y), -cl), cl) + 128
    return ycc2rgb(yl, cb, cr)


def chroma_float(r, g, b, cb_ys, cr_ys):
    y = 0.299 * r + 0.587 * g + 0.114 * b
    return ycc2rgb(y, interp(128 + (b - y) * 0.564, XK, cb_ys), interp(128 + (r - y) * 0.713, XK, cr_ys))


def ev_bytes(c, k):
    x, y, s = (np.asarray(k[key], float) for key in "xys")
    i = np.minimum(np.searchsorted(x, c, "left"), 15)
    return y[i] + (s[i] * (c - x[i])) / 128


def chroma_stored(r, g, b, cb, cr):
    y = 0.299 * r + 0.587 * g + 0.114 * b
    return ycc2rgb(y, ev_bytes(128 + (b - y) * 0.564, cb), ev_bytes(128 + (r - y) * 0.713, cr))


def ys_of(q):
    h = [v * v for v in q]
    lo, s = [], 108.0
    for i in range(3, -1, -1):
        s -= h[i]
        lo.insert(0, s)
    hi, s = [], 148.0
    for i in range(4, 8):
        s += h[i]
        hi.append(s)
    return np.array([*lo, 108, 128, 148, *hi], float)


def q_of(ys):
    return [math.sqrt(ys[i + 1] - ys[i]) for i in (0, 1, 2, 3, 6, 7, 8, 9)]


def quantise(ys):
    y = [min(max(rint(v), 0), 255) for v in ys]
    y[4:7] = [108, 128, 148]
    for i in range(1, len(y)):
        y[i] = max(y[i], y[i - 1])
    sl = [0] + [min(max(rint((128 * (y[i] - y[i - 1])) / (XK[i] - XK[i - 1])), 0), 255) for i in range(1, len(XK))]
    pad = 16 - len(XK)
    return {"x": [*XK.tolist(), *[255.0] * pad], "y": [*y, *[y[-1]] * pad], "s": [*sl, *[sl[-1]] * (pad + 1)]}


M7 = [rint(v * 128) for v in M5300]


def mul3(a, b):
    out = []
    for i in range(3):
        for j in range(3):
            s = 0.0
            for k in range(3):
                s += a[3 * i + k] * b[3 * k + j]
            out.append(s)
    return out


def inv3(m):
    a, b, c, d, e, f, g, h, i = m
    A, B, C = e * i - f * h, -(d * i - f * g), d * h - e * g
    det = a * A + b * B + c * C
    return [v / det for v in (A, -(b * i - c * h), b * f - c * e, B, a * i - c * g, -(a * f - c * d), C, -(a * h - b * g), a * e - b * d)]


MINV = inv3(M5300)


def renormalise(A256):
    p = [math.floor(v / 256) for v in mul3(A256, M7)]
    p[1] &= ~1
    if (p[3] + p[5]) & 1:
        p[3] &= ~1
        p[5] &= ~1
    p[7] &= ~1
    for i in range(3):
        p[4 * i] = 128 - (p[3 * i] + p[3 * i + 1] + p[3 * i + 2] - p[4 * i])
    return p


def find_a(Pt):
    A = [int(rint(v * 256)) for v in mul3(Pt, MINV)]
    for i in range(3):
        A[4 * i] = A[4 * i] + 256 - (A[3 * i] + A[3 * i + 1] + A[3 * i + 2])

    def error(T):
        s = 0.0
        for k, v in enumerate(renormalise(T)):
            s += abs(v - Pt[k] * 128)
        return s

    best, bA = 1e9, A
    for _ in range(4):
        improved = False
        for i in range(3):
            for j in range(3):
                if i == j:
                    continue
                for d in (-2, -1, 1, 2):
                    T = list(bA)
                    T[3 * i + j] += d
                    T[4 * i] -= d
                    e = error(T)
                    if e < best - 1e-9:
                        best, bA, improved = e, T, True
        if not improved:
            break
    return bA


# ---- lm.ts ----
def seqsum(a):
    """A sum in index order, as a JavaScript loop adds."""
    return float(np.cumsum(a)[-1]) if len(a) else 0.0


def robust(raw, fs):
    q = raw / fs
    z = q * q
    v = np.sign(raw) * fs * np.sqrt(2 * (np.sqrt(1 + z) - 1))
    return v, seqsum(v * v) / 2


def solve(A, b, n):
    for j in range(n):
        d = A[j][j]
        for k in range(j):
            d -= A[j][k] * A[j][k]
        if not d > 0:
            return False
        d = math.sqrt(d)
        A[j][j] = d
        for i in range(j + 1, n):
            s = A[i][j]
            for k in range(j):
                s -= A[i][k] * A[j][k]
            A[i][j] = s / d
    for i in range(n):
        s = b[i]
        for k in range(i):
            s -= A[i][k] * b[k]
        b[i] = s / A[i][i]
    for i in range(n - 1, -1, -1):
        s = b[i]
        for k in range(i + 1, n):
            s -= A[k][i] * b[k]
        b[i] = s / A[i][i]
    return True


def lm(fun, x0, lo, hi, max_nfev, fs, cheap_from=None, on_iteration=None):
    n = len(x0)
    lo, hi = list(map(float, lo)), list(map(float, hi))
    x = [min(max(float(v), lo[j]), hi[j]) for j, v in enumerate(x0)]
    r, cost = robust(fun(np.array(x), False), fs)
    nfev, lam = 1, 1e-3
    while nfev < max_nfev:
        J = []
        for j in range(n):
            if j == cheap_from:
                fun(np.array(x), False)
            xj = x[j]
            h = EPS * max(1, abs(xj))
            if xj + h > hi[j]:
                h = -h
            x[j] = xj + h
            rt, _ = robust(fun(np.array(x), cheap_from is not None and j >= cheap_from), fs)
            x[j] = xj
            J.append((rt - r) / h)
        g = [seqsum(J[a] * r) for a in range(n)]
        JtJ = [[0.0] * n for _ in range(n)]
        for a in range(n):
            for b in range(a + 1):
                JtJ[a][b] = JtJ[b][a] = seqsum(J[a] * J[b])
        free = [j for j in range(n) if not ((x[j] <= lo[j] and g[j] > 0) or (x[j] >= hi[j] and g[j] < 0))]
        gnorm = 0.0
        for j in free:
            gnorm = max(gnorm, abs(g[j]))
        if gnorm < 1e-8 or not free:
            break
        accepted = done = False
        while nfev < max_nfev:
            k = len(free)
            A = [[JtJ[a][b] for b in free] for a in free]
            for ia, a in enumerate(free):
                diag = JtJ[a][a]
                A[ia][ia] = diag + lam * max(diag, 1e-12)
            d = [-g[a] for a in free]
            if not solve(A, d, k):
                lam *= 4
                continue
            xn = list(x)
            for ia, a in enumerate(free):
                xn[a] = x[a] + d[ia]
            xn = [min(max(v, lo[j]), hi[j]) for j, v in enumerate(xn)]
            rn, cn = robust(fun(np.array(xn), False), fs)
            nfev += 1
            if cn < cost:
                step = size = 0.0
                for j in range(n):
                    dx = xn[j] - x[j]
                    step += dx * dx
                    size += x[j] * x[j]
                done = cost - cn < 1e-8 * cost or math.sqrt(step) < 1e-8 * (1e-8 + math.sqrt(size))
                x, r, cost = xn, rn, cn
                lam = max(lam / 3, 1e-9)
                accepted = True
                break
            lam *= 2
            if lam > 1e12:
                break
        if on_iteration:
            on_iteration(nfev, cost)
        if not accepted or done:
            break
    return np.array(x), cost, nfev


# ---- fit.ts ----
def curves_of(p):
    out = []
    for c in range(3):
        ys, s = [], 0.0
        for k in range(KN):
            q = p[c * KN + k]
            s += q * q
            ys.append(min(s, 1023))
        out.append(interp(np.arange(CURVE_POINTS, dtype=float), KX, np.array(ys)))
    return out


def knots_of(G):
    out = []
    for curve in G:
        prev = 0.0
        for x in KX:
            y = float(tab(np.asarray(curve, float), np.array([x]))[0])
            out.append(math.sqrt(max(y - prev, 1e-3)))
            prev = y
    return out


def p_of(o):
    a, b, c, d, e, f = o
    return [v / 128 for v in (128 - a - b, a, b, c, 128 - c - d, d, e, f, 128 - e - f)]


def off(P):
    return [P[i] for i in (1, 2, 3, 5, 6, 7)]


def load_model(data, fw):
    return {"xv": np.array(data["Xv"], float), "K": data["K"], "satPerGain": data["satPerGain"], "clamp": data["clamp"],
            "base": np.array(fw["base"], float), "ident": np.array(fw["identity"], float)}


def target_lab(cube, jpg):
    rgb = np.array([[min(max(v, 0), 1) * 255 for v in apply_cube(cube, *(jpg[i] / 255))] for i in range(len(jpg))])
    return np.stack(srgb_to_lab(rgb[:, 0], rgb[:, 1], rgb[:, 2]), 1)


def fit_lut(data, fw, cube, fast=False, edge_weight=0.25, f_scale=3.0, progress=None):
    m = load_model(data, fw)
    pt = data["patches"]
    u, jpg = np.array(pt["u"], float).reshape(-1, 3), np.array(pt["jpg"], float).reshape(-1, 3)
    kind, weight = pt["kind"], pt["weight"]
    n = len(kind)
    target = target_lab(cube, jpg)
    chroma = sorted(float(v) for v in hypot(target[:, 1], target[:, 2]))
    p = 0.99 * (n - 1)
    i = math.floor(p)
    mono = chroma[i] + (p - i) * (chroma[min(i + 1, n - 1)] - chroma[i]) < 3
    sel, sw = [], []
    for i in range(n):
        k, w = kind[i], weight[i]
        wa = w if w > 0 else 20 if k == 8 else 4 if k == 3 else 20 if k == 2 else edge_weight if k == 10 else 0
        if wa > 0:
            sel.append(i)
            sw.append(math.sqrt(wa))
    sel, sw = np.array(sel), np.array(sw)
    us, ts = u[sel], target[sel]
    cache = {}

    def unpack(p):
        return curves_of(p), p[I_SAT], [p[I_S + k] for k in range(6)], [0.0] + [p[I_H + k] for k in range(1, 6)], p_of([p[I_P + k] for k in range(6)])

    lo = [0.0] * (3 * KN) + [0.0 if mono else 0.6] + [-40] * 6 + [-20] * 6 + [-64] * 6
    hi = [40.0] * (3 * KN) + [1.5] + [40] * 6 + [20] * 6 + [64] * 6
    sq = [math.sqrt(XK[i] - XK[i - 1]) for i in (1, 2, 3, 4, 7, 8, 9, 10)]
    LO = lo + [v * math.sqrt(0.35) for v in sq] * 2
    HI = hi + [v * math.sqrt(1.6) for v in sq] * 2

    def curve_res(G):
        return [0.05 * (c[32 * j + 64] - 2 * c[32 * j + 32] + c[32 * j]) for c in G for j in range(30)]

    def patch_res(rgb):
        L, a, b = srgb_to_lab(*rgb)
        return sw * de2000(L, a, b, ts[:, 0], ts[:, 1], ts[:, 2])

    def slope_diffs(ys):
        sl = [(ys[i + 1] - ys[i]) / (XK[i + 1] - XK[i]) for i in range(len(ys) - 1)]
        return [0.3 * (sl[i + 1] - sl[i]) for i in range(len(sl) - 1)]

    def res1(p, cheap):
        G, sat, S, H, P = unpack(p)
        if not cheap:
            cache["pre"] = render_pre(m, G, sat, S, H, P, us[:, 0], us[:, 1], us[:, 2])
        cb, cr = ys_of(p[I_Q:I_Q + 8]), ys_of(p[I_Q + 8:I_Q + 16])
        return np.concatenate([patch_res(chroma_float(*cache["pre"], cb, cr)), curve_res(G), [0.1 * p[I_S + k] for k in range(12)],
                               slope_diffs(cb), slope_diffs(cr)])

    neutral = (knots_of([np.arange(CURVE_POINTS, dtype=float)] * 3) + [0.05 if mono else 1.0] + [0.0] * 12
               + off([rint(v * 128) for v in M5300]) + q_of(XK) + q_of(XK))
    # the LUT's grays as tone curves: a start near a strong tone change (a dimmed white), which neutral and Portra miss
    grays = [[min(max(1023 * apply_cube(cube, x / 1023, x / 1023, x / 1023)[c], 0), 1023) for x in range(CURVE_POINTS)] for c in range(3)]
    from_lut = knots_of([np.maximum.accumulate(np.array(g)) for g in grays]) + neutral[3 * KN:]
    starts = [("neutral", neutral), ("LUT", from_lut)]
    if not fast:
        z = data["portraStart"]
        G = [np.array(z["G"][c * CURVE_POINTS:(c + 1) * CURVE_POINTS], float) for c in range(3)]
        starts.append(("Portra", knots_of(G) + [z["gain"] * m["satPerGain"]] + z["S"] + z["H"] + off([v * 128 for v in z["P"]])
                       + q_of(z["cb"]) + q_of(z["cr"])))
    best, costs = None, {}
    for name, p0 in starts:
        x0 = [min(max(v, LO[j] + 1e-6), HI[j] - 1e-6) for j, v in enumerate(p0)]
        x, cost, _ = lm(res1, x0, LO, HI, 300, f_scale, I_Q, progress and (lambda nf, c, s=name: progress(f"start {s}", nf, c)))
        costs[name] = cost
        if best is None or cost < best[1]:
            best = (x, cost)
    x = best[0]
    _, _, S, H, P = unpack(x)
    S, H = [rint(v) for v in S], [rint(v) for v in H]
    A = find_a(P)
    Pq = [v / 128 for v in renormalise(A)]
    cb, cr = quantise(ys_of(x[I_Q:I_Q + 8])), quantise(ys_of(x[I_Q + 8:I_Q + 16]))

    def res2(p, _cheap):
        G = curves_of(p)
        rgb = chroma_stored(*render_pre(m, G, p[I_SAT], S, H, Pq, us[:, 0], us[:, 1], us[:, 2]), cb, cr)
        return np.concatenate([patch_res(rgb), curve_res(curves_of(p)), [0.1 * v for v in S + H]])

    n0 = I_SAT + 1
    x2, costs["polish"], _ = lm(res2, x[:n0], LO[:n0], HI[:n0], 100, f_scale, None, progress and (lambda nf, c: progress("polish", nf, c)))
    G = curves_of(x2)
    gain = int(rint(x2[I_SAT] / m["satPerGain"]))
    return {"G": np.array(G), "gain": gain, "S": S, "H": H, "A": A, "P": Pq, "cb": cb, "cr": cr, "mono": mono, "costs": costs}


def load_inputs():
    data = json.loads((ROOT / "data" / "films" / "lut-model.json").read_text())
    fw = json.loads((ROOT / "web" / "apps" / "site" / "public" / "lut" / "firmware-tables.json").read_text())
    return data, fw


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("lut", type=Path)
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("-o", "--out", type=Path)
    a = ap.parse_args()
    t0 = time.time()
    fit = fit_lut(*load_inputs(), parse_cube(a.lut.read_text()), a.fast, progress=lambda s, nf, c: print(f"  {s}: {nf} evaluations, cost {c:.1f}"))
    print(f"{a.lut.name}: {time.time() - t0:.0f} s; gain {fit['gain']}; S {fit['S']}; H {fit['H']}; A {fit['A']}")
    if a.out:
        cb, cr = fit["cb"], fit["cr"]
        np.savez(a.out, G=fit["G"], gain=fit["gain"], S=np.array(fit["S"]), H=np.array(fit["H"]), A=np.array(fit["A"]).reshape(3, 3),
                 P=np.array(fit["P"]).reshape(3, 3), Cb=np.array([cb["x"], cb["y"], cb["s"][:16]]), Cb_slope17=np.array(cb["s"]),
                 Cr=np.array([cr["x"], cr["y"], cr["s"][:16]]), Cr_slope17=np.array(cr["s"]), model="lm.ts")
