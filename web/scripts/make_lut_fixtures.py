"""Write the test LUTs of web/packages/ui/src/test/luts: one per kind of LUT that photographers reported as hard to fit,
and the creative looks of experiments/2026-11-22-lut-import (make_luts.py there, without colour-science, 17 points).

    uv run python web/scripts/make_lut_fixtures.py [--check]

--check writes nothing and fails when a committed file differs from what this script makes (tools/ci.sh runs it).

The fitter tests (fit.test.ts, cli/tests/component/test_lut_symptoms.py) read them. Each LUT is a formula, so the files are
the same on every run.
"""

import sys
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[1] / "packages" / "ui" / "src" / "test" / "luts"
LUMA = np.array([0.2126, 0.7152, 0.0722])
#: --check: collect the names of the files that differ, instead of writing them.
CHECK = "--check" in sys.argv[1:]
stale: list[str] = []


def grid(n: int) -> np.ndarray:
    """Return the RGB input of a 3-D LUT of n points per side, red fastest, as .cube files list them."""
    v = np.linspace(0, 1, n)
    b, g, r = np.meshgrid(v, v, v, indexing="ij")
    return np.stack([r, g, b], -1).reshape(-1, 3)


def saturate(rgb: np.ndarray, s: np.ndarray | float) -> np.ndarray:
    """Move each colour away from its gray (the luma of the encoded values) by the factor s."""
    y = (rgb @ LUMA)[:, None]
    return y + (rgb - y) * s


def shoulder(v: np.ndarray) -> np.ndarray:
    """Return v below 0.55, then a soft roll-off to 0.9 at white (229.5 of 255)."""
    t = np.clip((v - 0.55) / 0.45, 0, 1)
    return np.where(v < 0.55, v, 0.55 + 0.35 * (1 - (1 - t) ** 2))


#: Linear Rec. 709 to linear F-Gamut C, by rows (cube.ts TO_GAMUT).
TO_FGAMUT_C = np.array(
    [
        [0.5170690241, 0.4129346756, 0.0699963002],
        [0.0886171617, 0.8092631497, 0.1021196886],
        [0.0177500401, 0.1094476209, 0.8728023391],
    ]
)


def velvia_like(rgb: np.ndarray) -> np.ndarray:
    """Return the Velvia-like look: 1.15 contrast around middle gray, then 1.6 saturation."""
    return saturate(np.clip(0.5 + (rgb - 0.5) * 1.15, 0, 1), 1.6)


def from_flog2c(code: np.ndarray) -> np.ndarray:
    """Return the sRGB colour of F-Log2C code values, not clipped (F-Log2 C Data Sheet Ver.1.0, section 2-3)."""
    a, b, c, d, e, f = 5.555556, 0.064829, 0.245281, 0.384316, 8.799461, 0.092864
    lin = np.where(code >= 0.100686685370811, (10 ** ((code - d) / c) - b) / a, (code - f) / e)
    rec709 = lin @ np.linalg.inv(TO_FGAMUT_C).T
    mag = np.abs(rec709)
    return np.sign(rec709) * np.where(mag <= 0.0031308, 12.92 * mag, 1.055 * mag ** (1 / 2.4) - 0.055)


WHITE = np.array([0.95047, 1.0, 1.08883])
TO_XYZ = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.072175], [0.0193339, 0.119192, 0.9503041]])


def decode(v: np.ndarray) -> np.ndarray:
    """Return linear light of sRGB values."""
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def encode(v: np.ndarray) -> np.ndarray:
    """Return sRGB values of linear light, clipped to 0 to 1."""
    v = np.clip(v, 0, 1)
    return np.where(v <= 0.0031308, 12.92 * v, 1.055 * v ** (1 / 2.4) - 0.055)


def lch(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return CIELAB lightness, chroma and hue (radians) of sRGB colours (D65)."""
    t = decode(rgb) @ TO_XYZ.T / WHITE
    f = np.where(t > 216 / 24389, np.cbrt(t), (24389 / 27 * t + 16) / 116)
    L, a, b = 116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])
    return L, np.hypot(a, b), np.arctan2(b, a)


def rgb_of(L: np.ndarray, C: np.ndarray, h: np.ndarray) -> np.ndarray:
    """Return sRGB colours of CIELAB lightness, chroma and hue, clipped to 0 to 1."""
    fy = (L + 16) / 116
    f = np.stack([fy + C * np.cos(h) / 500, fy, fy - C * np.sin(h) / 200], 1)
    t = np.where(f > 6 / 29, f**3, (116 * f - 16) * 27 / 24389) * WHITE
    return encode(t @ np.linalg.inv(TO_XYZ).T)


def s_curve(x: np.ndarray, k: float) -> np.ndarray:
    """Return contrast around 0.5 with the ends fixed."""
    return np.clip(0.5 + (x - 0.5) * (1 + k) - k * 4 * (x - 0.5) ** 3, 0, 1)


def luma(x: np.ndarray) -> np.ndarray:
    """Return the luma of encoded values, as a column."""
    return (x @ LUMA)[:, None]


def teal_orange(x: np.ndarray) -> np.ndarray:
    """Pull hues toward orange (60 degrees) or teal (220 degrees), with more chroma."""
    L, C, h = lch(x)
    d = np.degrees(h) % 360
    t = np.where(np.abs(((d - 60 + 180) % 360) - 180) < np.abs(((d - 220 + 180) % 360) - 180), 60.0, 220.0)
    return rgb_of(L, C * 1.15, np.radians(d + 0.45 * (((t - d + 180) % 360) - 180)))


def colour_pop_red(x: np.ndarray) -> np.ndarray:
    """Keep the colour of reds only."""
    L, C, h = lch(x)
    d = np.degrees(h) % 360
    return rgb_of(L, C * np.clip(1 - np.abs(((d - 30 + 180) % 360) - 180) / 30, 0, 1), h)


LOOKS = {
    "teal-orange": teal_orange,
    "bleach-bypass": lambda x: s_curve(0.5 * x + 0.5 * luma(x), 0.5),
    "faded-matte": lambda x: 0.07 + 0.86 * s_curve(0.85 * x + 0.15 * luma(x), 0.2),
    "split-tone": lambda x: x + (1 - luma(x)) ** 2 * [-0.03, 0.0, 0.06] + luma(x) ** 2 * [0.05, 0.01, -0.05],
    "mono-red-filter": lambda x: np.repeat(s_curve(encode(decode(x) @ np.array([0.6, 0.32, 0.08])), 0.3)[:, None], 3, 1),
    "hue-rotate-20": lambda x: rgb_of(*lch(x)[:2], lch(x)[2] + np.radians(20)),
    "colour-pop-red": colour_pop_red,
    "cross-process": lambda x: np.stack(
        [s_curve(x[:, 0], 0.6), s_curve(x[:, 1], 0.25) ** 0.95, 0.12 + 0.7 * s_curve(x[:, 2], -0.3)], 1
    ),
    "vivid": lambda x: s_curve(rgb_of(lch(x)[0], lch(x)[1] * 1.4, lch(x)[2]), 0.25),
}


def write(name: str, rows: np.ndarray, size: int, one_d: bool, clip: bool = True) -> None:
    """Write a .cube file of the rows, clipped to 0 to 1 unless `clip` is false."""
    head = f"# {name}: written by web/scripts/make_lut_fixtures.py\nLUT_{'1' if one_d else '3'}D_SIZE {size}\n"
    body = "".join(f"{r:.5f} {g:.5f} {b:.5f}\n" for r, g, b in (np.clip(rows, 0, 1) if clip else rows))
    path = OUT / f"{name}.cube"
    if not CHECK:
        path.write_text(head + body)
    elif not path.exists() or path.read_text() != head + body:
        stale.append(path.name)


def main() -> None:
    """Write the test LUTs."""
    OUT.mkdir(parents=True, exist_ok=True)
    ramp = np.repeat(np.linspace(0, 1, 65)[:, None], 3, 1)
    write("identity", ramp, 65, True)
    write("dimmed-white", shoulder(ramp), 65, True)
    rgb = grid(17)
    y = (rgb @ LUMA)[:, None]
    write("pink-highlights", rgb + np.array([0.03, -0.01, 0.01]) * np.clip((y - 0.8) / 0.2, 0, 1), 17, False)
    write("bright-desaturating", saturate(rgb, 1.3 - 0.9 * y**2), 17, False)
    write("velvia-like", velvia_like(rgb), 17, False)
    for name, look in LOOKS.items():
        write(name, look(rgb), 17, False)
    # the dimmed white as a LUT for F-Log2C footage: the page converts it back to sRGB input
    write("dimmed-white_F-Log2C", shoulder(from_flog2c(grid(33))), 33, False, clip=False)
    if stale:
        sys.exit(f"{OUT} differs from make_lut_fixtures.py: {', '.join(stale)}. Run it without --check to write them")


if __name__ == "__main__":
    main()
