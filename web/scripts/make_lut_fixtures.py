"""Write the test LUTs of web/packages/ui/src/test/luts: one per kind of LUT that photographers reported as hard to fit.

    uv run python web/scripts/make_lut_fixtures.py

The fitter tests (fit.test.ts, cli/tests/test_lut_symptoms.py) read them. Each LUT is a formula, so the files are
the same on every run.
"""

from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[1] / "packages" / "ui" / "src" / "test" / "luts"
LUMA = np.array([0.2126, 0.7152, 0.0722])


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


def write(name: str, rows: np.ndarray, size: int, one_d: bool) -> None:
    """Write a .cube file of the clipped rows."""
    head = f"# {name}: written by web/scripts/make_lut_fixtures.py\nLUT_{'1' if one_d else '3'}D_SIZE {size}\n"
    body = "".join(f"{r:.5f} {g:.5f} {b:.5f}\n" for r, g, b in np.clip(rows, 0, 1))
    (OUT / f"{name}.cube").write_text(head + body)


def main() -> None:
    """Write the five test LUTs."""
    OUT.mkdir(parents=True, exist_ok=True)
    ramp = np.repeat(np.linspace(0, 1, 65)[:, None], 3, 1)
    write("identity", ramp, 65, True)
    write("dimmed-white", shoulder(ramp), 65, True)
    rgb = grid(17)
    y = (rgb @ LUMA)[:, None]
    write("pink-highlights", rgb + np.array([0.03, -0.01, 0.01]) * np.clip((y - 0.8) / 0.2, 0, 1), 17, False)
    write("bright-desaturating", saturate(rgb, 1.3 - 0.9 * y**2), 17, False)
    write("velvia-like", saturate(np.clip(0.5 + (rgb - 0.5) * 1.15, 0, 1), 1.6), 17, False)


if __name__ == "__main__":
    main()
