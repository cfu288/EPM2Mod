"""The LUT fitter: fit a .cube LUT as a film simulation of the E-PM2's colour stages.

The Python twin of the website's fitter (its modules cube, color, dmath, model, lm and fit), line for line, with the same
float64 arithmetic in the same order, so that the two give the same fit (the parity test of the CLI tests). Sums that decide the steps (the cost, Jᵀr, JᵀJ) are sequential like the TypeScript
loops, and the Cholesky solve is plain Python. Only the last bit of a transcendental function (pow, cbrt, atan2, sin,
cos, exp, log10) can differ between V8 and the C library. The settings come from the project's settings file (manifest key ``lut_settings``).
Needs numpy (the ``looks`` extra).
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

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
np.seterr(
    all="ignore"
)  # np.where computes both branches; the unused one may divide by zero
P25_7 = 25**7


# ---- the page's cube ----
def parse_cube(text: Any) -> Any:
    """Parse a .cube file into its 1-D and 3-D tables (the page's cube parseCube)."""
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
    data = np.array(rows, np.float32).astype(
        float
    )  # the page's cube keeps the table as Float32Array

    def table(size: Any, d: Any, rng: Any) -> Any:
        """Return one table with its domain."""
        lo, hi = ([rng[0]] * 3, [rng[1]] * 3) if rng else (dmin, dmax)
        return {"size": size, "data": d, "min": lo, "max": hi}

    return (
        table(size1, data[: 3 * size1], range1) if size1 else None,
        table(size3, data[3 * size1 :], range3) if size3 else None,
    )


def _at(t: Any, x: Any, c: Any) -> Any:
    """Return the table position of an input value of channel c."""
    lo, hi = t["min"][c], t["max"][c]
    return min(max((x - lo) / (hi - lo), 0), 1) * (t["size"] - 1)


def apply_cube(cube: Any, r: Any, g: Any, b: Any) -> Any:
    """Return the LUT applied to one colour, RGB 0 to 1 (the page's cube applyCube)."""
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
                w = (
                    (fr if dr else 1 - fr)
                    * (fg if dg else 1 - fg)
                    * (fb if db else 1 - fb)
                )
                if w:
                    v += w * d[3 * (r0 + dr + n * (g0 + dg + n * (b0 + db))) + c]
            out.append(v)
        rgb = out
    return rgb


def gray_out(cube: Any, level: Any) -> Any:
    """Return how bright the LUT makes a gray of the given level (Rec. 709 luma)."""
    r, g, b = apply_cube(cube, level, level, level)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def for_finished_pictures(cube: Any) -> Any:
    """Return whether the LUT's grays are not those of a LUT for log footage (the page's cube forFinishedPictures)."""
    return not (gray_out(cube, 0.1) <= 0.02 and gray_out(cube, 0.5) >= 0.65)


#: The film simulations of github.com/abpy/FujifilmCameraProfiles (the page's cube FUJI_FILMS).
FUJI_FILMS = (
    "astia|bleach bypass|classic chrome|classic neg|eterna|nostalgic neg|pro neg hi|pro neg std|provia"
    "|reala ace|velvia"
)


def made_for_linear(name: str, header: str) -> bool:
    """Return whether a LUT is one of FujifilmCameraProfiles' LUTs for pictures with a linear tone curve, by its file
    name or its header (the page's cube madeForLinear). Its "Provia to" files are for finished pictures.
    """
    if re.match(rf"^({FUJI_FILMS})_(srgb|displayp3)\.(cube|png)$", name, re.I):
        return True
    return "github.com/abpy/FujifilmCameraProfiles" in header and not re.match(
        r"^provia to ", name, re.I
    )


#: What a HaldCLUT picture's size is (the page's cube HALD_SIZES).
HALD_SIZES = "a HaldCLUT is square and 512, 1728 or another level cubed pixels wide"


def parse_hald(width: int, height: int, pixels: Any, channels: int) -> Any:
    """Return the 3-D table of a HaldCLUT picture (the page's cube parseHald).

    A HaldCLUT of level L is a square picture L³ pixels wide that lists the L² × L² × L² table, red fastest, row by
    row. ``pixels`` holds 8-bit values, ``channels`` per pixel; the first three are RGB.

    Raises:
        ValueError: if the picture is not square with a side of a level cubed, level 2 to 16.
    """
    level = round(width ** (1 / 3))
    if width != height or level**3 != width or not 2 <= level <= 16:
        raise ValueError(f"{width} × {height} pixels; {HALD_SIZES}")
    rgb = np.asarray(pixels, float).reshape(-1, channels)[:, :3]
    data = (rgb.reshape(-1) / 255).astype(np.float32).astype(float)
    return None, {
        "size": level * level,
        "data": data,
        "min": [0.0] * 3,
        "max": [1.0] * 3,
    }


# Fujifilm's F-Log2 C Data Sheet Ver.1.0 (2024-11-21), sections 2-3 and 3 (fujifilm-x.com, Support, Download,
# Technical data); the page's cube module names its address
FLOG2 = dict(
    a=5.555556, b=0.064829, c=0.245281, d=0.384316, e=8.799461, f=0.092864, cut=0.000889
)
TO_GAMUT = {
    "F-Log2C": [
        0.5170690241,
        0.4129346756,
        0.0699963002,
        0.0886171617,
        0.8092631497,
        0.1021196886,
        0.0177500401,
        0.1094476209,
        0.8728023391,
    ],
    "F-Log2": [
        0.6274038959,
        0.3292830384,
        0.0433130657,
        0.0690972894,
        0.9195403951,
        0.0113623156,
        0.0163914389,
        0.0880133079,
        0.8955952532,
    ],
}
CONVERTED_SIZE = 33


def log_curve_of(name: Any) -> Any:
    """Return the log curve that the file name names, or None (the page's cube logCurveOf)."""
    if re.search(r"f[\s_-]?log[\s_-]?2[\s_-]?c", name, re.I):
        return "F-Log2C"
    if re.search(r"f[\s_-]?log[\s_-]?2(?![\s_-]?c)", name, re.I):
        return "F-Log2"
    return None


def flog2(x: Any) -> Any:
    """Return the F-Log2 code value of a scene reflection."""
    k = FLOG2
    return (
        k["c"] * math.log10(k["a"] * x + k["b"]) + k["d"]
        if x >= k["cut"]
        else k["e"] * x + k["f"]
    )


#: The scene's light (0.18 is middle gray) at 33 even steps of Natural's gray, black to white (the page's cube
#: NATURAL_LIGHT): the gray patches of the camera model. Natural darkens shadows more than the sRGB curve does.
NATURAL_LIGHT = (
    0.0,
    0.008,
    0.0163,
    0.0244,
    0.0342,
    0.0443,
    0.0558,
    0.0681,
    0.0801,
    0.0917,
    0.1059,
    0.1191,
    0.1324,
    0.1473,
    0.1626,
    0.18,
    0.199,
    0.2218,
    0.2434,
    0.2721,
    0.2999,
    0.3304,
    0.3635,
    0.4028,
    0.4444,
    0.4914,
    0.5642,
    0.6629,
    0.8258,
    1.0314,
    1.3462,
    1.8375,
    2.2886,
)


def scene_light(v: Any) -> Any:
    """Return the scene's light that Natural shows as the value v, 0 to 1 (the page's cube sceneLight)."""
    p = v * (len(NATURAL_LIGHT) - 1)
    i = min(math.floor(p), len(NATURAL_LIGHT) - 2)
    return NATURAL_LIGHT[i] * (1 - (p - i)) + NATURAL_LIGHT[i + 1] * (p - i)


def fits_flog2(cube: Any) -> Any:
    """Return whether a log LUT has the shape of an F-Log2 LUT (the page's cube fitsFlog2)."""
    gray = gray_out(cube, flog2(0.18))
    return 0.3 < gray < 0.65 and gray_out(cube, flog2(0)) < 0.1


def to_srgb_input(cube: Any, curve: Any, title: Any = "LUT") -> Any:
    """Return the .cube text of the LUT for Natural's pictures that a LUT for `curve` footage gives (the page's cube toSrgbInput)."""
    m, n = TO_GAMUT[curve], CONVERTED_SIZE - 1
    rows = [f'TITLE "{title} for sRGB"', f"LUT_3D_SIZE {CONVERTED_SIZE}"]
    for b in range(n + 1):
        for g in range(n + 1):
            for r in range(n + 1):
                lin = [scene_light(r / n), scene_light(g / n), scene_light(b / n)]
                enc = [
                    flog2(
                        max(
                            m[3 * i] * lin[0]
                            + m[3 * i + 1] * lin[1]
                            + m[3 * i + 2] * lin[2],
                            0,
                        )
                    )
                    for i in range(3)
                ]
                rows.append(" ".join(f"{v:.6f}" for v in apply_cube(cube, *enc)))
    return "\n".join(rows) + "\n"


def read_table(name: Any, cube: Any) -> Any:
    """the page's cube readTable: a LUT for F-Log2 or F-Log2C footage (by its name and shape) is converted to sRGB
    input; return the LUT, the converted .cube text or None, and the curve or None."""
    curve = log_curve_of(name)
    if not curve or for_finished_pictures(cube) or not fits_flog2(cube):
        return cube, None, None
    converted = to_srgb_input(cube, curve)
    return parse_cube(converted), converted, curve


def read_lut(name: Any, text: Any) -> Any:
    """the page's cube readLut: read_table of a .cube text; the text is the converted one, if converted."""
    cube, converted, curve = read_table(name, parse_cube(text))
    return cube, converted or text, curve


# ---- the page's dmath: elementary functions from +, -, *, /, sqrt and floor, the same bits in both languages ----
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


def horner(c: Any, x: Any) -> Any:
    """Return the polynomial with coefficients c at x."""
    s = np.zeros_like(x)
    for k in range(len(c) - 1, -1, -1):
        s = c[k] + x * s
    return s


CBRT = (0.49714322, 0.68823069, -0.1861571, (1, 1.2599210498948732, 1.5874010519681994))
ROOT5 = (
    0.67341882,
    0.46591424,
    -0.13996567,
    (1, 1.148698354997035, 1.3195079107728942, 1.515716566510398, 1.7411011265922482),
)


def root(x: Any, n: Any) -> Any:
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


def cbrt(x: Any) -> Any:
    """Return the cube root, element by element."""
    return root(x, 3)


def pow24(x: Any) -> Any:
    """Return x to the power 2.4, element by element."""
    r = root(x, 5)
    return x * x * (r * r)


def pow7(x: Any) -> Any:
    """Return x to the power 7."""
    x2 = x * x
    return x2 * x2 * x2 * x


def hypot(a: Any, b: Any) -> Any:
    """Return the length of (a, b)."""
    return np.sqrt(a * a + b * b)


def dexp(x: Any) -> Any:
    """Return e to the power x (dmath.exp)."""
    k = np.floor(x / (LN2_HI + LN2_LO) + 0.5)
    r = x - k * LN2_HI - k * LN2_LO
    scale = np.ldexp(
        1.0, np.clip(k, -1060, 1060).astype(int)
    )  # exact: the TypeScript multiplies by 2 k times
    return np.where(x < -700, 0.0, horner(EXP, r) * scale)


def sin_cos(x: Any) -> Any:
    """Return the sine and cosine of x (dmath)."""
    k = np.floor((x * 2) / PI + 0.5)
    r = x - k * PIO2_HI - k * PIO2_LO
    r2 = r * r
    s, c = r * horner(SIN, r2), horner(COS, r2)
    q = np.fmod(np.fmod(k, 4) + 4, 4)
    return (
        np.where(q == 0, s, np.where(q == 1, c, np.where(q == 2, -s, -c))),
        np.where(q == 0, c, np.where(q == 1, -s, np.where(q == 2, -c, s))),
    )


def dsin(x: Any) -> Any:
    """Return the sine of x (dmath)."""
    return sin_cos(x)[0]


def dcos(x: Any) -> Any:
    """Return the cosine of x (dmath)."""
    return sin_cos(x)[1]


def atan(t: Any) -> Any:
    """Return the arc tangent of a non-negative t (dmath)."""
    inv = t > 1
    t = np.where(inv, 1 / t, t)
    t = t / (1 + np.sqrt(1 + t * t))
    t = t / (1 + np.sqrt(1 + t * t))
    a = 4 * (t * horner(ATAN, t * t))
    return np.where(inv, PI / 2 - a, a)


def atan2(y: Any, x: Any) -> Any:
    """Return the angle of (x, y) (dmath.atan2)."""
    ay = np.abs(y)
    a = np.where(
        x > 0,
        atan(ay / x),
        np.where(x < 0, PI - atan(ay / -x), np.where(ay > 0, PI / 2, 0.0)),
    )
    return np.where(y < 0, -a, a)


# ---- the page's color ----
def srgb_to_lab(r: Any, g: Any, b: Any) -> Any:
    """Return CIELAB (D65) of 8-bit sRGB colours (the page's color srgbToLab)."""

    def decode(c: Any) -> Any:
        """Return the linear light of an sRGB value."""
        x = np.minimum(np.maximum(c, 0), 255) / 255
        return np.where(
            x <= 0.04045, x / 12.92, pow24((np.maximum(x, 0.04045) + 0.055) / 1.055)
        )

    def f(t: Any) -> Any:
        """Return the CIELAB compression of t."""
        return np.where(
            t > 216 / 24389,
            cbrt(np.maximum(t, 216 / 24389)),
            ((24389 / 27) * t + 16) / 116,
        )

    R, G, B = decode(r), decode(g), decode(b)
    fx = f((0.4124564 * R + 0.3575761 * G + 0.1804375 * B) / 0.95047)
    fy = f(0.2126729 * R + 0.7151522 * G + 0.072175 * B)
    fz = f((0.0193339 * R + 0.119192 * G + 0.9503041 * B) / 1.08883)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def de2000(
    L1: Any, a1: Any, b1: Any, L2: Any, a2: Any, b2: Any, kl: float = 1.0
) -> Any:
    """Return CIEDE2000 between two Lab colours (the page's color de2000)."""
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
    hm = np.where(
        np.abs(h1 - h2) <= 180,
        hs / 2,
        np.where(hs < 360, (hs + 360) / 2, (hs - 360) / 2),
    )
    hm = np.where(zero, hs, hm)
    T = (
        1
        - 0.17 * dcos((hm - 30) * D2R)
        + 0.24 * dcos(2 * hm * D2R)
        + 0.32 * dcos((3 * hm + 6) * D2R)
        - 0.2 * dcos((4 * hm - 63) * D2R)
    )
    Lm50 = (Lm - 50) * (Lm - 50)
    Sl = 1 + (0.015 * Lm50) / np.sqrt(20 + Lm50)
    Sc = 1 + 0.045 * Cpm
    Sh = 1 + 0.015 * Cpm * T
    Cpm7 = pow7(Cpm)
    e = (hm - 275) / 25
    Rt = -2 * np.sqrt(Cpm7 / (Cpm7 + P25_7)) * dsin(60 * dexp(-(e * e)) * D2R)
    lt, ct, ht = dL / (kl * Sl), dC / Sc, dH / Sh
    return np.sqrt(lt * lt + ct * ct + ht * ht + Rt * ct * ht)


# ---- the page's model ----
def rint(x: Any) -> Any:
    """Return numpy's round: halves to even."""
    return float(np.rint(x))


def tab(t: Any, x: Any) -> Any:
    """Return the table t at x, linearly interpolated (the page's model tab)."""
    n = len(t) - 1
    i = np.clip(np.floor(x), 0, n - 1).astype(int)
    a = t[i]
    out = a + (x - i) * (t[i + 1] - a)
    return np.where(~(x > 0), t[0], np.where(x >= n, t[n], out))


def interp(x: Any, xp: Any, fp: Any) -> Any:
    """Return fp at x over the rising xp, linearly interpolated (the page's model interp)."""
    n = len(xp) - 1
    i = np.clip(np.searchsorted(xp, x, "left") - 1, 0, n - 1)
    x0, f0 = xp[i], fp[i]
    out = f0 + ((x - x0) * (fp[i + 1] - f0)) / (xp[i + 1] - x0)
    return np.where(x <= xp[0], fp[0], np.where(x >= xp[n], fp[n], out))


def odd(t: Any, x: Any) -> Any:
    """Return the table applied as an odd function: at 0 its first value, just below 0 minus that value."""
    return np.where(x < 0, -tab(t, -x), tab(t, x))


def ycc2rgb(y: Any, cb: Any, cr: Any) -> Any:
    """Return RGB of the camera's YCbCr."""
    r = y + (cr - 128) * 1.402
    b = y + (cb - 128) * 1.772
    return r, (y - 0.299 * r - 0.114 * b) / 0.587, b


#: The angle units of the 12-region table in one radian, and the hue zero of the camera's stage (measured: 0.13 degrees).
HUE_UNITS, HUE_ZERO = 32768 / (2 * PI), 0.13 * 32768 / 360
#: Where the two groups of six regions keep their curves, in 16-bit words of the table, and the word of the on bits.
REGION_CURVES = ((168, 360, 552, 648, 744), (840, 1032, 1224, 1320, 1416))
REGIONS_ON = 1512
#: A channel less than this below 0 (raw codes) is 0 to the camera's tone curves (measured: experiments/2026-12-30-lut-natural-table).
BELOW_ZERO = 1.25
#: How much less lightness counts than color in the photo score: kL of CIEDE2000 for photographs (Liu et al. 2013).
KL = 2.3
#: The largest mean miss of each group of grays, in the score's ΔE: what half of the people see in a photograph.
GRAY_LIMIT = 1.25
#: A miss of the LUT's near-white grays, in L*, from which highlights differ (the page's accuracy HIGHLIGHT_MISS).
HIGHLIGHT_MISS = 2.0
#: The part of its limit that a group of grays may reach in a fit. Photographs that no fit saw miss by up to a tenth more.
GRAY_MOST = 0.9
#: The wall that keeps the grays inside: a cost that is 0 up to this part of a limit and rises from there, in two runs of rising
#: steepness. It starts below GRAY_MOST, because rounding to the stored values moves the grays.
WALL_FROM, WALL_STEEP = 0.8, (300, 3000)


def regions_of(words: Any) -> list[dict[str, Any]]:
    """Return the regions that are on in a 12-region table, given as its 1,514 16-bit words (the page's regions regionsOf).

    Each has its group (0 or 1), its windows of hue, chroma and luma (start, width, scale), its effects (hue shift, saturation,
    lightness) and seven curves of 16 levels and 16 slopes: saturation and hue shift over hue, lightness and saturation over
    chroma, hue shift over chroma, the weight over luma, and lightness over hue.
    """
    w = [int(v) for v in words]
    out = []
    for i in range(12):
        if not w[REGIONS_ON] >> i & 1:
            continue
        r = w[14 * i : 14 * i + 14]
        windows = [
            (r[2 * k], r[2 * k + 1], (r[10 + k] & 255) / 2 ** (r[10 + k] >> 8))
            for k in range(3)
        ]
        a = REGION_CURVES[i // 6]
        j = 16 * (i % 6)
        at = [a[0] + 2 * j, a[0] + 2 * j + 1, a[1] + 2 * j, a[1] + 2 * j + 1]
        at += [a[k] + j for k in (2, 3, 4)]
        points = [
            [w[s + (2 * k if n < 4 else k)] for k in range(16)]
            for n, s in enumerate(at)
        ]
        out.append(
            {
                "group": i // 6,
                "windows": windows,
                "effects": [v - 65536 if v > 32767 else v for v in r[6:9]],
                "levels": np.array([[v >> 8 for v in c] for c in points], float),
                "slopes": np.array(
                    [[((v & 255) ^ 128) - 128 for v in c] for c in points], float
                ),
            }
        )
    return out


def region_stage(regions: Any, y: Any, cb: Any, cr: Any) -> Any:
    """Return luma and chroma (cb and cr without their 128) after the camera's 12-region stage (the page's regions regionStage).

    Of each group a color takes only the first region that it is in, and the two groups add up. The lightness of a region reads
    the hue that the region has shifted (measured on the camera: experiments/2026-12-30-raw-edit-hsl).
    """
    chroma = np.sqrt(cb * cb + cr * cr)
    angle = atan2(cr, cb)
    hue = angle * HUE_UNITS + HUE_ZERO
    zero = np.zeros_like(chroma)
    turn, more, light = zero, zero, zero
    taken = [np.zeros(chroma.shape, bool), np.zeros(chroma.shape, bool)]
    for r in regions:

        def at(k: int, v: Any) -> Any:
            """Return the place of the values in window k (0 to 256), and which are inside."""
            start, width, scale = r["windows"][k]
            d = v - start
            if k == 0:
                d = d - 32768 * np.floor(d / 32768)
            p = d * scale
            return p, (d >= 0) & ((d <= width) | (width == 0)) & (p < 256)

        def curve(n: int, p: Any) -> Any:
            """Return curve n at places p."""
            i = np.clip(np.floor(p / 16), 0, 15).astype(int)
            return (r["levels"][n][i] + r["slopes"][n][i] * (p - 16 * i) / 16) / 64

        ph, in_h = at(0, hue)
        pc, in_c = at(1, chroma * 4)
        py, in_y = at(2, y * 4)
        use = in_h & in_c & in_y & ~taken[r["group"]]
        taken[r["group"]] = taken[r["group"]] | use
        eh, es, el = r["effects"]
        by_luma = np.where(use, curve(5, py), 0.0)
        shift = curve(1, ph) * curve(4, pc) * by_luma * eh
        ps, in_s = at(0, hue + shift)
        turn = turn + shift
        more = more + curve(0, ph) * curve(3, pc) * by_luma * es / 4
        light = (
            light + np.where(in_s, curve(6, ps), 0.0) * curve(2, pc) * by_luma * el / 4
        )
    c = np.maximum(chroma + more, 0)
    a = angle + turn / HUE_UNITS
    used = taken[0] | taken[1]
    return (
        y + light,
        np.where(used, c * dcos(a), cb),
        np.where(used, c * dsin(a), cr),
    )


def render_pre(
    m: Any, G: Any, sat: Any, S: Any, H: Any, P: Any, u0: Any, u1: Any, u2: Any
) -> Any:
    """Return the model's RGB before the chroma curves, not clipped (the page's model renderPre)."""
    v = np.stack(
        [
            P[0] * u0 + P[1] * u1 + P[2] * u2,
            P[3] * u0 + P[4] * u1 + P[5] * u2,
            P[6] * u0 + P[7] * u1 + P[8] * u2,
        ],
        1,
    )
    rows = np.arange(len(v))

    def at(o: Any) -> Any:
        """Return each row's value of channel o."""
        return v[rows, o]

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
            v[:, c] = np.where(
                w != 0, v[:, c] + w * (s * xv[k, c] + h * xv[k, 3 + c]), v[:, c]
            )
    v = np.where((v < 0) & (v > -BELOW_ZERO), 0, v)
    b0 = odd(G[0], odd(m["base"], m["K"] * v[:, 0])) / 4
    b1 = odd(G[1], odd(m["base"], m["K"] * v[:, 1])) / 4
    b2 = odd(G[2], odd(m["base"], m["K"] * v[:, 2])) / 4
    y = 0.299 * b0 + 0.587 * b1 + 0.114 * b2
    yl = tab(m["ident"], np.maximum(y, 0)) / 4
    cl = m["clamp"]
    cb = np.minimum(np.maximum(0.564 * sat * (b2 - y), -cl), cl)
    cr = np.minimum(np.maximum(0.713 * sat * (b0 - y), -cl), cl)
    if m["regions"]:
        yl, cb, cr = region_stage(m["regions"], yl, cb, cr)
    return ycc2rgb(yl, cb + 128, cr + 128)


def chroma_float(r: Any, g: Any, b: Any, cb_ys: Any, cr_ys: Any) -> Any:
    """Return the colours through chroma curves given as y at the knots (the page's model chromaFloat)."""
    y = 0.299 * r + 0.587 * g + 0.114 * b
    return ycc2rgb(
        y,
        interp(128 + (b - y) * 0.564, XK, cb_ys),
        interp(128 + (r - y) * 0.713, XK, cr_ys),
    )


def ev_bytes(c: Any, k: Any) -> Any:
    """Return a stored chroma curve at c, as the camera evaluates it."""
    x, y, s = (np.asarray(k[key], float) for key in "xys")
    i = np.minimum(np.searchsorted(x, c, "left"), 15)
    return y[i] + (s[i] * (c - x[i])) / 128


def chroma_stored(r: Any, g: Any, b: Any, cb: Any, cr: Any) -> Any:
    """Return the colours through the stored chroma curves (the page's model chromaStored)."""
    y = 0.299 * r + 0.587 * g + 0.114 * b
    return ycc2rgb(
        y, ev_bytes(128 + (b - y) * 0.564, cb), ev_bytes(128 + (r - y) * 0.713, cr)
    )


def ys_of(q: Any) -> Any:
    """Return y at the 11 knots of 8 segment heights given as square roots (the page's model ysOf)."""
    h = [v * v for v in q]
    lo: list[float] = []
    s = 108.0
    for i in range(3, -1, -1):
        s -= h[i]
        lo.insert(0, s)
    hi: list[float] = []
    s = 148.0
    for i in range(4, 8):
        s += h[i]
        hi.append(s)
    return np.array([*lo, 108, 128, 148, *hi], float)


def q_of(ys: Any) -> Any:
    """Return the 8 segment heights (as square roots) of y at the knots (the page's model qOf)."""
    return [math.sqrt(ys[i + 1] - ys[i]) for i in (0, 1, 2, 3, 6, 7, 8, 9)]


def quantise(ys: Any) -> Any:
    """Return a chroma curve as stored: x, y and slopes (the page's model quantise)."""
    y = [min(max(rint(v), 0), 255) for v in ys]
    y[4:7] = [108, 128, 148]
    for i in range(1, len(y)):
        y[i] = max(y[i], y[i - 1])
    sl = [0] + [
        min(max(rint((128 * (y[i] - y[i - 1])) / (XK[i] - XK[i - 1])), 0), 255)
        for i in range(1, len(XK))
    ]
    pad = 16 - len(XK)
    return {
        "x": [*XK.tolist(), *[255.0] * pad],
        "y": [*y, *[y[-1]] * pad],
        "s": [*sl, *[sl[-1]] * (pad + 1)],
    }


M7 = [rint(v * 128) for v in M5300]


def mul3(a: Any, b: Any) -> Any:
    """Return the product of two 3 × 3 matrices given by rows."""
    out = []
    for i in range(3):
        for j in range(3):
            s = 0.0
            for k in range(3):
                s += a[3 * i + k] * b[3 * k + j]
            out.append(s)
    return out


def inv3(m: Any) -> Any:
    """Return the inverse of a 3 × 3 matrix given by rows."""
    a, b, c, d, e, f, g, h, i = m
    A, B, C = e * i - f * h, -(d * i - f * g), d * h - e * g
    det = a * A + b * B + c * C
    return [
        v / det
        for v in (
            A,
            -(b * i - c * h),
            b * f - c * e,
            B,
            a * i - c * g,
            -(a * f - c * d),
            C,
            -(a * h - b * g),
            a * e - b * d,
        )
    ]


MINV = inv3(M5300)


def renormalise(A256: Any) -> Any:
    """Return the 7-bit matrix that the camera loads for an art table ×256 (the page's model renormalise)."""
    p = [math.floor(v / 256) for v in mul3(A256, M7)]
    p[1] &= ~1
    if (p[3] + p[5]) & 1:
        p[3] &= ~1
        p[5] &= ~1
    p[7] &= ~1
    for i in range(3):
        p[4 * i] = 128 - (p[3 * i] + p[3 * i + 1] + p[3 * i + 2] - p[4 * i])
    return p


def find_a(Pt: Any) -> Any:
    """Return the integer art table whose renormalised matrix is nearest the wanted one (the page's model findA)."""
    A = [int(rint(v * 256)) for v in mul3(Pt, MINV)]
    for i in range(3):
        A[4 * i] = A[4 * i] + 256 - (A[3 * i] + A[3 * i + 1] + A[3 * i + 2])

    def error(T: Any) -> Any:
        """Return how far a table's matrix is from the wanted one."""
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


# ---- the page's lm ----
def seqsum(a: Any) -> Any:
    """A sum in index order, as a JavaScript loop adds."""
    return float(np.cumsum(a)[-1]) if len(a) else 0.0


def solve(A: Any, b: Any, n: Any) -> Any:
    """Solve A d = b in place by Cholesky; return False when A is not positive definite."""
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


def lm(
    fun: Any,
    x0: Any,
    lo: Any,
    hi: Any,
    max_nfev: Any,
    cheap_from: Any = None,
    on_iteration: Any = None,
) -> Any:
    """Minimise half the sum of the squares of `fun` within the bounds (the page's lm lm); return x, the cost and the evaluations."""
    n = len(x0)
    lo, hi = list(map(float, lo)), list(map(float, hi))
    x = [min(max(float(v), lo[j]), hi[j]) for j, v in enumerate(x0)]
    r = fun(np.array(x), False)
    cost = seqsum(r * r) / 2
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
            rt = fun(np.array(x), cheap_from is not None and j >= cheap_from)
            x[j] = xj
            J.append((rt - r) / h)
        g = [seqsum(J[a] * r) for a in range(n)]
        JtJ = [[0.0] * n for _ in range(n)]
        for a in range(n):
            for b in range(a + 1):
                JtJ[a][b] = JtJ[b][a] = seqsum(J[a] * J[b])
        free = [
            j
            for j in range(n)
            if not ((x[j] <= lo[j] and g[j] > 0) or (x[j] >= hi[j] and g[j] < 0))
        ]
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
            rn = fun(np.array(xn), False)
            cn = seqsum(rn * rn) / 2
            nfev += 1
            if cn < cost:
                step = size = 0.0
                for j in range(n):
                    dx = xn[j] - x[j]
                    step += dx * dx
                    size += x[j] * x[j]
                done = cost - cn < 1e-8 * cost or math.sqrt(step) < 1e-8 * (
                    1e-8 + math.sqrt(size)
                )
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


# ---- the page's fit ----
def curves_of(p: Any) -> Any:
    """Return the three 1,024-point tone curves of 16 knots per channel (the page's fit curvesOf)."""
    out = []
    for c in range(3):
        ys, s = [], 0.0
        for k in range(KN):
            q = p[c * KN + k]
            s += q * q
            ys.append(min(s, 1023))
        out.append(interp(np.arange(CURVE_POINTS, dtype=float), KX, np.array(ys)))
    return out


def knots_of(G: Any) -> Any:
    """Return the 16 knots per channel of three tone curves (the page's fit knotsOf)."""
    out = []
    for curve in G:
        prev = 0.0
        for x in KX:
            y = float(tab(np.asarray(curve, float), np.array([x]))[0])
            out.append(math.sqrt(max(y - prev, 1e-3)))
            prev = y
    return out


def p_of(o: Any) -> Any:
    """Return the applied matrix (/128) of six off-diagonals (×128)."""
    a, b, c, d, e, f = o
    return [v / 128 for v in (128 - a - b, a, b, c, 128 - c - d, d, e, f, 128 - e - f)]


def off(P: Any) -> Any:
    """Return the six off-diagonals of a matrix."""
    return [P[i] for i in (1, 2, 3, 5, 6, 7)]


def load_model(data: Any, fw: Any) -> Any:
    """Return the model of the model data and the firmware's tables."""
    return {
        "xv": np.array(data["Xv"], float),
        "K": data["K"],
        "satPerGain": data["satPerGain"],
        "clamp": data["clamp"],
        "base": np.array(fw["base"], float),
        "ident": np.array(fw["identity"], float),
        "regions": regions_of(fw["regions"]),
    }


def target_rgb(cube: Any, jpg: Any) -> Any:
    """Return the LUT's target (8-bit RGB) of each patch: the LUT applied to Natural's JPEG."""
    return np.array(
        [
            [min(max(v, 0), 1) * 255 for v in apply_cube(cube, *(jpg[i] / 255))]
            for i in range(len(jpg))
        ]
    )


def target_lab(cube: Any, jpg: Any) -> Any:
    """Return the LUT's target (Lab) of each patch: the LUT applied to Natural's JPEG."""
    rgb = target_rgb(cube, jpg)
    return np.stack(srgb_to_lab(rgb[:, 0], rgb[:, 1], rgb[:, 2]), 1)


def bright_warm(lab: Any) -> Any:
    """Return which Lab colours are bright saturated warm ones (L* over 65, chroma 50 or more, hue 345 to 105):
    the reds, oranges and yellows that photographers saw clip or look too strong."""
    C = hypot(lab[:, 1], lab[:, 2])
    h = (atan2(lab[:, 2], lab[:, 1]) * (180 / PI) + 360) % 360
    return (lab[:, 0] > 65) & (C >= 50) & ((h >= 345) | (h < 105))


def red_clip(predicted: Any, target: Any) -> float:
    """Return the percentage of patches whose predicted red reaches 255 where the LUT's red does not."""
    free = target[:, 0] < 254.5
    return (
        100 * float((free & (predicted[:, 0] >= 254.5)).sum()) / max(int(free.sum()), 1)
    )


def fit_lut(
    data: Any,
    fw: Any,
    cube: Any,
    settings: Any,
    progress: Any = None,
) -> Any:
    """Fit a LUT as a film simulation (the page's fit fitLut); return the stages as the look file stores them, and the costs.
    ``base``: the best fit without Natural's 12-region table, when the best one of all keeps the table on.
    """
    m = load_model(data, fw)
    pt = data["patches"]
    u, jpg = np.array(pt["u"], float).reshape(-1, 3), np.array(
        pt["jpg"], float
    ).reshape(-1, 3)
    kind, weight = pt["kind"], np.array(pt["weight"], float)
    n = len(kind)
    target = target_lab(cube, jpg)
    chroma = sorted(float(v) for v in hypot(target[:, 1], target[:, 2]))
    p = 0.99 * (n - 1)
    i = math.floor(p)
    mono = chroma[i] + (p - i) * (chroma[min(i + 1, n - 1)] - chroma[i]) < 3
    # the grays: the dark, middle and light third of the test RAW's ramp, and the colors that Natural shows with a chroma below 5
    jl, ja, jb = srgb_to_lab(jpg[:, 0], jpg[:, 1], jpg[:, 2])
    is_ramp = np.array(kind) == KIND_GRAY_RAMP
    third = np.where(is_ramp, np.minimum(np.floor(3 * jl / 100), 2), -1)
    # the photo score: each patch weighs as much as its color fills photographs; the rest of the ramp has weight 0
    sel = np.flatnonzero((weight > 0) | is_ramp)
    sw, us, ts = np.sqrt(weight[sel]), u[sel], target[sel]
    groups = [
        *((third[sel] == k).astype(float) for k in range(3)),
        np.where(ja * ja + jb * jb < 25, weight, 0.0)[sel],
    ]
    bright_ramp = (is_ramp & (target[:, 0] > HIGHLIGHT_L))[sel].astype(float)

    cache: dict[str, Any] = {}

    def unpack(p: Any) -> Any:
        """Return the stages of a parameter vector."""
        return (
            curves_of(p),
            p[I_SAT],
            [p[I_S + k] for k in range(6)],
            [0.0] + [p[I_H + k] for k in range(1, 6)],
            p_of([p[I_P + k] for k in range(6)]),
        )

    lo = [0.0] * (3 * KN) + [0.0 if mono else 0.6] + [-40] * 6 + [-20] * 6 + [-64] * 6
    hi = [40.0] * (3 * KN) + [1.5] + [40] * 6 + [20] * 6 + [64] * 6
    sq = [math.sqrt(XK[i] - XK[i - 1]) for i in (1, 2, 3, 4, 7, 8, 9, 10)]
    LO = lo + [v * math.sqrt(0.35) for v in sq] * 2
    HI = hi + [v * math.sqrt(1.6) for v in sq] * 2

    def curve_res(G: Any) -> Any:
        """Return the smoothness residuals of the tone curves."""
        return [
            0.05 * (c[32 * j + 64] - 2 * c[32 * j + 32] + c[32 * j])
            for c in G
            for j in range(30)
        ]

    def gray_misses(L: Any, miss: Any) -> list[float]:
        """Return the misses of the grays, each as a part of its limit: the mean error of the ramp's thirds and of the near-gray
        colors of photographs, and how far the near-white grays are too light or too dark.
        """
        shift = seqsum((L - ts[:, 0]) * bright_ramp) / max(seqsum(bright_ramp), 1e-12)
        return [
            seqsum(miss * w) / max(seqsum(w), 1e-12) / GRAY_LIMIT for w in groups
        ] + [abs(shift) / HIGHLIGHT_MISS]

    def patch_miss(rgb: Any) -> Any:
        """Return the color error of the patches and the misses of the grays."""
        L, a, b = srgb_to_lab(*rgb)
        miss = de2000(L, a, b, ts[:, 0], ts[:, 1], ts[:, 2], KL)
        return miss, gray_misses(L, miss)

    def patch_res(rgb: Any, wall: float) -> Any:
        """Return the weighted color error of the patches and the wall of the grays."""
        miss, grays_off = patch_miss(rgb)
        over = [wall * max(v - WALL_FROM, 0) for v in grays_off]
        return np.concatenate([sw * miss, over])

    def slope_diffs(ys: Any) -> Any:
        """Return the smoothness residuals of a chroma curve."""
        sl = [(ys[i + 1] - ys[i]) / (XK[i + 1] - XK[i]) for i in range(len(ys) - 1)]
        return [0.3 * (sl[i + 1] - sl[i]) for i in range(len(sl) - 1)]

    def res1(p: Any, cheap: Any, wall: float) -> Any:
        """Return the residuals of the first fit."""
        G, sat, S, H, P = unpack(p)
        if not cheap:
            cache["pre"] = render_pre(m, G, sat, S, H, P, us[:, 0], us[:, 1], us[:, 2])
        cb, cr = ys_of(p[I_Q : I_Q + 8]), ys_of(p[I_Q + 8 : I_Q + 16])
        r0, g0, b0 = cache["pre"]
        return np.concatenate(
            [
                patch_res(chroma_float(r0, g0, b0, cb, cr), wall),
                curve_res(G),
                [0.1 * p[I_S + k] for k in range(12)],
                slope_diffs(cb),
                slope_diffs(cr),
            ]
        )

    # two starts, both with the LUT's grays as tone curves: Natural's saturation, and the LUT's
    grays = [
        [
            min(max(1023 * apply_cube(cube, x / 1023, x / 1023, x / 1023)[c], 0), 1023)
            for x in range(CURVE_POINTS)
        ]
        for c in range(3)
    ]
    from_lut = (
        knots_of([np.maximum.accumulate(np.array(g)) for g in grays])
        + [0.05 if mono else 1.0]
        + [0.0] * 12
        + off([rint(v * 128) for v in M5300])
        + q_of(XK)
        + q_of(XK)
    )
    # the LUT's saturation: the mean chroma of the natural colors in the target against Natural's
    nat = np.array([k == 5 for k in kind])
    jl = np.stack(srgb_to_lab(jpg[:, 0], jpg[:, 1], jpg[:, 2]), 1)
    ratio = seqsum(hypot(target[nat, 1], target[nat, 2])) / max(
        seqsum(hypot(jl[nat, 1], jl[nat, 2])), 1e-9
    )
    saturated = list(from_lut)
    saturated[I_SAT] = 0.05 if mono else min(max(ratio, 0.6), 1.5)
    starts = [("LUT", from_lut), ("LUT saturation", saturated)]
    costs: dict[str, float] = {}
    grays_of: dict[str, float] = {}

    def run(name: str, p0: Any, wall: float = 0) -> Any:
        """Fit from a start with the present m: return the cost, the gray error, the stages as written and the parameters."""
        x0 = [min(max(v, LO[j] + 1e-6), HI[j] - 1e-6) for j, v in enumerate(p0)]
        x, _, _ = lm(
            lambda p, cheap: res1(p, cheap, wall),
            x0,
            LO,
            HI,
            settings["fitNfev"],
            I_Q,
            progress and (lambda nf, c: progress(name, nf, c)),
        )
        _, _, S, H, P = unpack(x)
        S, H = [rint(v) for v in S], [rint(v) for v in H]
        A = find_a(P)
        Pq = [v / 128 for v in renormalise(A)]
        cb = quantise(ys_of(x[I_Q : I_Q + 8]))
        cr = quantise(ys_of(x[I_Q + 8 : I_Q + 16]))

        def res2(p: Any, _cheap: Any) -> Any:
            """Return the residuals of the polish."""
            G = curves_of(p)
            r0, g0, b0 = render_pre(
                m, G, p[I_SAT], S, H, Pq, us[:, 0], us[:, 1], us[:, 2]
            )
            rgb = chroma_stored(r0, g0, b0, cb, cr)
            return np.concatenate(
                [patch_res(rgb, wall), curve_res(G), [0.1 * v for v in S + H]]
            )

        n0 = I_SAT + 1
        x2, cost, _ = lm(
            res2,
            x[:n0],
            LO[:n0],
            HI[:n0],
            100,
            None,
            progress and (lambda nf, c: progress(f"polish {name}", nf, c)),
        )
        costs[name] = cost
        gain = int(rint(x2[I_SAT] / m["satPerGain"]))
        done = curves_of(x2), gain, S, H, A, Pq, cb, cr
        r0, g0, b0 = render_pre(
            m,
            done[0],
            gain * m["satPerGain"],
            S,
            H,
            Pq,
            us[:, 0],
            us[:, 1],
            us[:, 2],
        )
        grays_of[name] = max(patch_miss(chroma_stored(r0, g0, b0, cb, cr))[1])
        return cost, grays_of[name], done, x, m["regions"]

    # from every start without Natural's 12-region table, then with it from where that fit ended
    regions = m["regions"]
    fits = []
    for name, p0 in starts:
        m["regions"] = []
        fits.append(run(name, p0))
        m["regions"] = regions
        fits.append(run(f"{name}, table", fits[-1][3]))

    def best(found: Any) -> Any:
        """Return the fit that the camera gets from ``found``, with the prediction of every patch and its score."""
        # when the grays of the lowest cost are visibly off, that fit goes on with the wall
        found, lowest = list(found), min(found, key=lambda f: f[0])
        if lowest[1] >= GRAY_MOST:
            m["regions"] = lowest[4]
            x = lowest[3]
            for wall in WALL_STEEP:
                found.append(run(f"grays, {wall}", x, wall))
                x = found[-1][3]
        # of the fits whose grays pass, the one with the lowest cost, and if none passes, the one with the smallest miss of the grays
        good = [f for f in found if f[1] < GRAY_MOST]
        chosen = (
            min(good, key=lambda f: f[0]) if good else min(found, key=lambda f: f[1])
        )
        _, gray, stages, _, m["regions"] = chosen
        G, gain, S, H, A, Pq, cb, cr = stages
        # the prediction of every patch with the values as written (the page's fit)
        r0, g0, b0 = render_pre(
            m, G, gain * m["satPerGain"], S, H, Pq, u[:, 0], u[:, 1], u[:, 2]
        )
        predicted = np.clip(np.stack(chroma_stored(r0, g0, b0, cb, cr), 1), 0, 255)
        pl, pa, pb = srgb_to_lab(predicted[:, 0], predicted[:, 1], predicted[:, 2])
        de = de2000(pl, pa, pb, target[:, 0], target[:, 1], target[:, 2])
        bright = (np.array(kind) == KIND_GRAY_RAMP) & (target[:, 0] > HIGHLIGHT_L)
        shift = (
            seqsum(pl[bright] - target[bright, 0]) / int(bright.sum())
            if bright.any()
            else 0.0
        )
        at_limit = (
            gain >= rint(hi[I_SAT] / m["satPerGain"])
            or any(abs(v) >= hi[I_S] for v in S)
            or any(abs(v) >= hi[I_H] for v in H)
        )
        return {
            "score": score(target, kind, de),
            "predicted": predicted,
            "de": de,
            "highlight_shift": shift,
            "at_limit": at_limit,
            "G": np.array(G),
            "gain": gain,
            "S": S,
            "H": H,
            "A": A,
            "P": Pq,
            "cb": cb,
            "cr": cr,
            "natural_regions": bool(m["regions"]),
            "gray": gray,
            "grays": grays_of,
            "mono": mono,
            "costs": costs,
        }

    # the best fit without the table goes along for a firmware that cannot read the table (look level 1)
    chosen = best(fits)
    if chosen["natural_regions"]:
        chosen["base"] = best([f for f in fits if not f[4]])
    return chosen


# ---- the page's groups ----
#: The patch kinds of the test RAW that stand for a photographer's colours (the page's groups KIND).
KIND_GRAY_RAMP, KIND_NATURAL, KIND_SKIN = 2, 5, 8
TEST_KINDS = (2, 3, 5, 6, 7, 8, 9)
#: The lightness (L*) above which a target colour counts as a highlight (the page's groups HIGHLIGHT_L).
HIGHLIGHT_L = 85


def _hue_in(h: float, lo: float, hi: float) -> bool:
    """Return whether a hue (degrees) is in the range lo to hi, which may wrap past 360."""
    return lo <= h < hi if lo < hi else (h >= lo or h < hi)


def _hue_group(lo: float, hi: float) -> Callable[[int, float, float, float], bool]:
    """Return the test of a hue group: a coloured target (chroma 10 or more) in the hue range."""
    return lambda _k, c, h, _l: c >= 10 and _hue_in(h, lo, hi)


#: The colour groups of the score (the page's groups GROUPS): id, label, and the test of kind, chroma, hue and lightness.
GROUPS: tuple[tuple[str, str, Callable[[int, float, float, float], bool]], ...] = (
    ("all", "All colors", lambda _k, _c, _h, _l: True),
    ("skin", "Skin tones", lambda k, _c, _h, _l: k == KIND_SKIN),
    ("neutrals", "Neutrals and grays", lambda _k, c, _h, _l: c < 5),
    ("reds", "Reds", _hue_group(345, 40)),
    ("oranges", "Oranges and yellows", _hue_group(40, 105)),
    ("greens", "Greens", _hue_group(105, 175)),
    ("blues", "Cyans and blues", _hue_group(175, 290)),
    ("magentas", "Magentas and purples", _hue_group(290, 345)),
    ("muted", "Muted colors", lambda _k, c, _h, _l: 5 <= c < 30),
    ("saturated", "Saturated colors", lambda _k, c, _h, _l: c >= 30),
    ("highlights", "Highlights", lambda _k, _c, _h, l: l > HIGHLIGHT_L),
)


def percentile(values: list[float], q: float) -> float:
    """Return the q-th percentile with linear interpolation (the page's groups percentile)."""
    if not values:
        return math.nan
    s = sorted(values)
    p = (q / 100) * (len(s) - 1)
    i = math.floor(p)
    return s[i] + (p - i) * (s[min(i + 1, len(s) - 1)] - s[i])


def grade_of(mean: float, p95: float) -> str:
    """Return the grade of natural colours: close, approximate or poor (the page's groups gradeOf)."""
    if mean < 1.5 and p95 < 3:
        return "close"
    if mean < 3 and p95 < 6:
        return "approximate"
    return "poor"


def _mean(values: list[float]) -> float:
    """Return the mean of values summed in order, or nan for none."""
    total = 0.0
    for v in values:
        total += v
    return total / len(values) if values else math.nan


def score(target: Any, kind: Any, de: Any) -> dict[str, Any]:
    """Score per-patch ΔE2000 against the target: the grade and each group (the page's groups score)."""
    natural: list[float] = []
    buckets: list[list[float]] = [[] for _ in GROUPS]
    for i, k in enumerate(kind):
        d = float(de[i])
        if not math.isfinite(d) or k not in TEST_KINDS:
            continue
        if k == KIND_NATURAL:
            natural.append(d)
        a, b = float(target[i, 1]), float(target[i, 2])
        c = math.hypot(a, b)
        h = (math.atan2(b, a) * 180 / math.pi + 360) % 360
        for j, (_, _, has) in enumerate(GROUPS):
            if has(k, c, h, float(target[i, 0])):
                buckets[j].append(d)
    nat = {"mean": _mean(natural), "p95": percentile(natural, 95)}
    return {
        "grade": grade_of(nat["mean"], nat["p95"]),
        "natural": nat,
        "groups": [
            {
                "id": g,
                "label": label,
                "n": len(v),
                "mean": _mean(v),
                "p95": percentile(v, 95),
            }
            for (g, label, _), v in zip(GROUPS, buckets)
            if v
        ],
    }


# ---- inputs and outputs ----
#: The settings that the settings file holds (the page's settings FitSettings).
SETTING_KEYS = ("fitNfev",)


def load_settings(path: Path) -> dict[str, Any]:
    """Return the fitter's settings from a settings file.

    Raises:
        ValueError: if the file lacks a setting or has one that the fitter does not know.
    """
    data = json.loads(path.read_text())
    settings = {k: v for k, v in data.items() if k not in ("about", "seconds")}
    if set(settings) != set(SETTING_KEYS):
        raise ValueError(f"{path}: the settings are {sorted(SETTING_KEYS)}")
    return settings


#: Stock firmware 1.6: where block 0 is loaded, and the tables that the model needs.
BLOCK0_BASE = 0x7E421020
NATURAL_REGIONS, REGION_WORDS = 0x7E76C3C8, 1514
BASE_GAMMA, IDENTITY = 0x7E74E9BC, 0x7E75B8F0


def firmware_tables(block0: bytes) -> dict[str, list[int]]:
    """Return the base gamma and the identity table (256 16-bit words each) and Natural's 12-region table of stock block 0's payload."""

    def table(address: int, words: int = 256) -> list[int]:
        """Return the words at an address of block 0."""
        at = address - BLOCK0_BASE
        return [
            int.from_bytes(block0[at + 2 * i : at + 2 * i + 2], "little")
            for i in range(words)
        ]

    return {
        "base": table(BASE_GAMMA),
        "identity": table(IDENTITY),
        "regions": table(NATURAL_REGIONS, REGION_WORDS),
    }


def save_fit(path: Path, fit: dict[str, Any], source: str) -> None:
    """Write a fit file that ``epm2mod look pack`` reads."""
    cb, cr = fit["cb"], fit["cr"]
    np.savez(
        path,
        G=fit["G"],
        gain=fit["gain"],
        S=np.array(fit["S"]),
        H=np.array(fit["H"]),
        A=np.array(fit["A"]).reshape(3, 3),
        P=np.array(fit["P"]).reshape(3, 3),
        Cb=np.array([cb["x"], cb["y"], cb["s"][:16]]),
        Cb_slope17=np.array(cb["s"]),
        Cr=np.array([cr["x"], cr["y"], cr["s"][:16]]),
        Cr_slope17=np.array(cr["s"]),
        natural_regions=fit["natural_regions"],
        lut=source,
        model="the page's lm",
    )
