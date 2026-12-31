"""The Python LUT fitter keeps every test LUT within fixed limits, region by region.

Each LUT of web/packages/ui/src/test/luts (read as the page reads it: an F-Log2C LUT is converted) is fitted on a
made-up camera: made-up tone tables in place of Olympus's, and each patch's JPEG colour as neutral stages give it, as
fit.test.ts does. The patches are the dense gray ramp, the skin series and every 16th other patch of
data/films/lut-model.json. The fit is the twin of the page's (test_lut_parity.py), so these limits hold for both.

Regions, ΔE2000 mean against the LUT applied to the patch: natural colours, skin, highlights (target L* above 85),
neutrals (target chroma below 5), saturated colours (target chroma 30 or more), the L* miss of the gray ramp's
near-white patches, bright saturated warm colours (target L* over 65, chroma 50 or more, red to yellow; every patch),
and the percentage of patches whose red reaches 255 where the LUT's does not. A limit is the value of the fit that set it plus 0.1 (0.3 L* for the miss): a fitter change that
makes any region worse by more fails here, and the table of all regions is printed.

    uv run python -m unittest discover -s cli/tests -p test_lut_corpus.py
"""

import json
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import support

WEB = support.ROOT / "web"
sys.path.insert(0, str(WEB / "scripts"))
import fit_lut_lm  # noqa: E402

TABLES = {
    "base": [round(1023 * (i / 255) ** (1 / 2.2)) for i in range(256)],
    "identity": [4 * i for i in range(256)],
    "regions": [0] * 1514,  # no region is on
}
LUTS = sorted((WEB / "packages" / "ui" / "src" / "test" / "luts").glob("*.cube"))
TEST_KINDS = [2, 3, 5, 6, 7, 8, 9]
REGIONS = ("natural", "skin", "highlights", "neutrals", "saturated", "gray L*", "bright warm", "red clip %")

#: The most each region may reach, per LUT: (natural, skin, highlights, neutrals, saturated, gray L* miss, bright warm,
#: red clip %). Measured with the settings of data/films/lut-fit-settings.json on 2026-12-31, plus 0.1 (0.3 L*, 1 percentage
#: point of red clip). The fit follows the colors of photographs, so a LUT may miss a color that photographs hardly have.
LIMITS: dict[str, tuple[float, ...]] = {
    "bleach-bypass.cube": (0.41, 0.37, 0.43, 0.33, 1.88, 0.82, 2.01, 3.68),
    "bright-desaturating.cube": (0.64, 0.54, 0.76, 0.60, 1.34, 1.35, 1.64, 1.11),
    "colour-pop-red.cube": (2.64, 2.31, 3.06, 2.56, 8.99, 4.90, 0.10, 1.00),
    "cross-process.cube": (0.20, 0.18, 0.14, 0.17, 0.20, 0.31, 1.48, 1.22),
    "dimmed-white.cube": (0.19, 0.18, 0.13, 0.15, 0.30, 0.31, 1.49, 1.00),
    "dimmed-white_F-Log2C.cube": (0.38, 0.28, 0.47, 0.40, 0.63, 0.52, 1.33, 1.00),
    "faded-matte.cube": (0.19, 0.21, 0.14, 0.16, 0.38, 0.30, 1.58, 1.00),
    "hue-rotate-20.cube": (0.74, 0.30, 0.22, 0.33, 2.01, 0.46, 6.48, 1.00),
    "identity.cube": (0.16, 0.13, 0.11, 0.12, 0.23, 0.30, 0.24, 1.00),
    "mono-red-filter.cube": (0.35, 0.17, 0.12, 0.23, 0.10, 0.32, 0.10, 1.00),
    "pink-highlights.cube": (0.14, 0.16, 0.15, 0.13, 0.36, 0.36, 0.54, 1.00),
    "split-tone.cube": (0.19, 0.18, 0.31, 0.16, 0.37, 0.64, 1.37, 1.11),
    "teal-orange.cube": (2.00, 0.74, 1.00, 1.15, 5.14, 0.31, 4.00, 1.11),
    "velvia-like.cube": (0.47, 0.37, 0.50, 0.30, 0.76, 0.58, 3.92, 1.11),
    "vivid.cube": (0.39, 0.31, 0.21, 0.24, 0.69, 0.36, 3.97, 1.22),
}


def made_up_data() -> tuple[dict, dict]:
    """Return the made-up camera's model and its model data."""
    data = json.loads((support.ROOT / "data" / "films" / "lut-model.json").read_text())
    p = data["patches"]
    keep = [i for i, k in enumerate(p["kind"]) if k in (2, 8) or i % 16 == 0]
    u = np.array(p["u"], float).reshape(-1, 3)[keep]
    model = fit_lut_lm.load_model(data, TABLES)
    P = [v / 128 for v in fit_lut_lm.renormalise([256, 0, 0, 0, 256, 0, 0, 0, 256])]
    G = [np.arange(fit_lut_lm.CURVE_POINTS, dtype=float)] * 3
    rgb = fit_lut_lm.render_pre(model, G, 1.0, [0] * 6, [0] * 6, P, u[:, 0], u[:, 1], u[:, 2])
    data["patches"] = {
        "u": u.ravel().tolist(),
        "jpg": np.clip(np.stack(rgb, 1), 0, 255).ravel().tolist(),
        "kind": [p["kind"][i] for i in keep],
        "weight": [p["weight"][i] for i in keep],
    }
    return model, data


def regions(path: Path) -> tuple[float, ...]:
    """Fit the LUT file and return its regions (REGIONS order)."""
    model, data = made_up_data()
    cube = fit_lut_lm.read_lut(path.name, path.read_text())[0]
    fit = fit_lut_lm.fit_lut(data, TABLES, cube)
    u = np.array(data["patches"]["u"], float).reshape(-1, 3)
    sat = fit["gain"] * model["satPerGain"]
    pre = fit_lut_lm.render_pre(model, fit["G"], sat, fit["S"], fit["H"], fit["P"], u[:, 0], u[:, 1], u[:, 2])
    rgb = np.clip(np.stack(fit_lut_lm.chroma_stored(*pre, fit["cb"], fit["cr"]), 1), 0, 255)
    L, a, b = fit_lut_lm.srgb_to_lab(rgb[:, 0], rgb[:, 1], rgb[:, 2])
    target_rgb = fit_lut_lm.target_rgb(cube, np.array(data["patches"]["jpg"], float).reshape(-1, 3))
    target = np.stack(fit_lut_lm.srgb_to_lab(target_rgb[:, 0], target_rgb[:, 1], target_rgb[:, 2]), 1)
    de = fit_lut_lm.de2000(L, a, b, target[:, 0], target[:, 1], target[:, 2])
    kind = np.array(data["patches"]["kind"])
    test = np.isin(kind, TEST_KINDS)
    chroma = np.hypot(target[:, 1], target[:, 2])
    near_white = (kind == 2) & (target[:, 0] > 85)
    mean = lambda mask: float(de[mask].mean()) if mask.any() else 0.0  # noqa: E731
    return (
        mean(kind == 5),
        mean(kind == 8),
        mean(test & (target[:, 0] > 85)),
        mean(test & (chroma < 5)),
        mean(test & (chroma >= 30)),
        abs(float((L[near_white] - target[near_white, 0]).mean())) if near_white.any() else 0.0,
        mean(fit_lut_lm.bright_warm(target)),
        fit_lut_lm.red_clip(rgb, target_rgb),
    )


class Corpus(unittest.TestCase):
    def test_every_test_lut_has_limits(self) -> None:
        self.assertEqual(sorted(LIMITS), [p.name for p in LUTS])

    def test_every_region_of_every_test_lut_is_within_its_limit(self) -> None:
        with ProcessPoolExecutor() as pool:
            got = dict(zip([p.name for p in LUTS], pool.map(regions, LUTS)))
        print(f"\n{'LUT':28s}" + "".join(f"{r:>16s}" for r in REGIONS))
        failures = []
        for name, values in got.items():
            limits = LIMITS.get(name, (0.0,) * len(REGIONS))
            cells = []
            for region, value, limit in zip(REGIONS, values, limits):
                cells.append(f"{value:7.2f} / {limit:5.2f}" + ("!" if value > limit else " "))
                if value > limit:
                    failures.append(f"{name} {region}: {value:.2f} over {limit:.2f}")
            print(f"{name:28s}" + "".join(f"{c:>16s}" for c in cells))
        self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
