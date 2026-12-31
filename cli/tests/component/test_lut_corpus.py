"""The Python LUT fitter keeps every test LUT within fixed limits, region by region.

Each LUT of web/packages/ui/src/test/luts (read as the page reads it: an F-Log2C LUT is converted) is fitted on a
made-up camera: made-up tone tables in place of Olympus's, and each patch's JPEG colour as neutral stages give it, as
fit.test.ts does. The patches are the dense gray ramp, the skin series and every 16th other patch of
data/films/lut-model.json. The fit is the twin of the page's (test_lut_parity.py), so these limits hold for both.

Regions, ΔE2000 mean against the LUT applied to the patch: natural colours, skin, highlights (target L* above 85),
neutrals (target chroma below 5), saturated colours (target chroma 30 or more), the L* miss of the gray ramp's
near-white patches, bright saturated warm colours (target L* over 65, chroma 50 or more, red to yellow; every patch),
and the percentage of patches whose red reaches 255 where the LUT's does not. A limit is
the value of the fit that set it plus 0.1 (0.3 L* for the miss): a fitter change that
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
#: red clip %). Measured on 2026-12-13 with the fitter of that time, plus 0.1 (0.3 L*, 1 percentage point of red clip).
#: The F-Log2C row is from 2026-12-30, when its conversion changed.
LIMITS: dict[str, tuple[float, ...]] = {
    "bleach-bypass.cube": (0.37, 0.29, 0.15, 0.18, 0.74, 0.31, 2.22, 1.00),
    "bright-desaturating.cube": (0.54, 0.72, 0.16, 0.20, 0.91, 0.35, 2.12, 1.21),
    "colour-pop-red.cube": (1.13, 1.06, 0.37, 0.73, 4.37, 0.34, 0.10, 1.00),
    "cross-process.cube": (0.20, 0.20, 0.17, 0.14, 0.21, 0.37, 1.41, 1.22),
    "dimmed-white.cube": (0.19, 0.15, 0.13, 0.14, 0.25, 0.31, 1.45, 1.00),
    "dimmed-white_F-Log2C.cube": (0.34, 0.33, 0.42, 0.35, 0.58, 0.45, 0.89, 1.00),
    "faded-matte.cube": (0.22, 0.23, 0.11, 0.20, 0.44, 0.31, 1.64, 1.00),
    "hue-rotate-20.cube": (0.65, 0.23, 0.13, 0.19, 1.25, 0.31, 7.62, 1.00),
    "identity.cube": (0.14, 0.14, 0.10, 0.11, 0.21, 0.30, 0.28, 1.00),
    "mono-red-filter.cube": (0.34, 0.16, 0.12, 0.20, 0.10, 0.30, 0.10, 1.00),
    "pink-highlights.cube": (0.15, 0.17, 0.14, 0.12, 0.27, 0.32, 0.50, 1.00),
    "split-tone.cube": (0.22, 0.20, 0.14, 0.14, 0.42, 0.30, 0.64, 1.00),
    "teal-orange.cube": (2.09, 0.66, 0.80, 1.10, 4.33, 0.33, 7.38, 1.11),
    "velvia-like.cube": (0.45, 0.36, 0.50, 0.30, 0.43, 0.50, 4.11, 1.00),
    "vivid.cube": (0.42, 0.34, 0.17, 0.18, 0.67, 0.30, 3.49, 1.22),
}

#: The regions that are over LIMITS since the fitter follows the colors of photographs, with the same margins: these are
#: strong colors that photographs hardly have, and grays that stay within GRAY_L.
#: Two LUTs that are not in this folder miss gray limits on the camera, both of the RawTherapee collection. Kodak Elite 100 XPRO: the
#: light third of its gray ramp is off by 1.57 (limit 1.40, today's fit 1.40), and its photo score goes from 2.00 to 1.78.
#: Polaroid Time Zero: its near-grays are off by 1.34 (limit 1.30, today's fit 1.30), and its photo score goes from 1.21 to 0.96
#: (experiments/2026-12-30-lut-natural-table/NOTES.md, section 6).
OVER: dict[str, dict[str, float]] = {
    "bleach-bypass.cube": {"highlights": 0.43, "neutrals": 0.33, "saturated": 1.88, "gray L*": 0.82, "red clip %": 3.68},
    "bright-desaturating.cube": {"highlights": 0.76, "neutrals": 0.60, "saturated": 1.34, "gray L*": 1.35},
    "colour-pop-red.cube": {
        "natural": 2.62,
        "skin": 2.52,
        "highlights": 1.95,
        "neutrals": 2.25,
        "saturated": 8.55,
        "gray L*": 1.96,
    },
    "dimmed-white_F-Log2C.cube": {"bright warm": 1.33},
    "hue-rotate-20.cube": {"neutrals": 0.33, "saturated": 2.01},
    "split-tone.cube": {"highlights": 0.31, "gray L*": 0.64, "bright warm": 1.37},
    "teal-orange.cube": {"highlights": 1.00, "saturated": 5.14},
    "velvia-like.cube": {"saturated": 0.76},
    "vivid.cube": {"bright warm": 3.97},
}
#: The most that near-white grays may be too light or too dark, in L*: from there the website says that highlights differ.
GRAY_L = fit_lut_lm.HIGHLIGHT_MISS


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

    def test_no_raised_limit_lets_light_grays_be_visibly_off(self) -> None:
        for name, over in OVER.items():
            for region, limit in over.items():
                self.assertGreater(limit, LIMITS[name][REGIONS.index(region)], f"{name} {region}")
            self.assertLess(over.get("gray L*", 0), GRAY_L, name)

    def test_every_region_of_every_test_lut_is_within_its_limit(self) -> None:
        with ProcessPoolExecutor() as pool:
            got = dict(zip([p.name for p in LUTS], pool.map(regions, LUTS)))
        print(f"\n{'LUT':28s}" + "".join(f"{r:>16s}" for r in REGIONS))
        failures = []
        for name, values in got.items():
            limits = LIMITS.get(name, (0.0,) * len(REGIONS))
            cells = []
            for region, value, limit in zip(REGIONS, values, limits):
                limit = OVER.get(name, {}).get(region, limit)
                cells.append(f"{value:7.2f} / {limit:5.2f}" + ("!" if value > limit else " "))
                if value > limit:
                    failures.append(f"{name} {region}: {value:.2f} over {limit:.2f}")
            print(f"{name:28s}" + "".join(f"{c:>16s}" for c in cells))
        self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
