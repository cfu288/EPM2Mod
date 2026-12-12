"""The Python LUT fitter keeps a LUT's dimmed white, as the TypeScript one does (fit.test.ts, "fitLut on reported LUTs"),
and reads a LUT for F-Log2C footage as the page does (lut.test.ts, "readLut").

A photographer reported a harsh highlight roll-off after fitting a LUT whose white is below 255. Both fitters had
started only from neutral tone curves and kept the camera's white, 1.1 L* lighter than the LUT's near-white grays on
this made-up camera. They now also start from the LUT's own grays. The made-up camera has made-up tone tables in
place of Olympus's and gives each patch the JPEG colour that neutral stages give it, as fit.test.ts does. The patches
are every patch of the dense gray ramp and every 64th other patch of data/films/lut-model.json.

    uv run python -m unittest discover -s cli/tests -p test_lut_symptoms.py
"""

import json
import sys
import unittest

import numpy as np
import support

WEB = support.ROOT / "web"
sys.path.insert(0, str(WEB / "scripts"))
import fit_lut_lm  # noqa: E402

TABLES = {"base": [round(1023 * (i / 255) ** (1 / 2.2)) for i in range(256)], "identity": [4 * i for i in range(256)]}
GRAY_RAMP = 2
#: The lightness (L*) above which a target is a near-white gray (groups.ts HIGHLIGHT_L).
HIGHLIGHT_L = 85


def made_up_data() -> tuple[dict, dict]:
    """Return the made-up camera's model and its model data for the gray-rich patches."""
    data = json.loads((support.ROOT / "data" / "films" / "lut-model.json").read_text())
    p = data["patches"]
    keep = [i for i, k in enumerate(p["kind"]) if k == GRAY_RAMP or i % 64 == 0]
    u = np.array(p["u"], float).reshape(-1, 3)[keep]
    model = fit_lut_lm.load_model(data, TABLES)
    P = [v / 128 for v in fit_lut_lm.renormalise([256, 0, 0, 0, 256, 0, 0, 0, 256])]
    G = [np.arange(fit_lut_lm.CURVE_POINTS, dtype=float)] * 3
    rgb = fit_lut_lm.render_pre(model, G, 1.0, [0] * 6, [0] * 6, P, u[:, 0], u[:, 1], u[:, 2])
    jpg = np.clip(np.stack(rgb, 1), 0, 255)
    data["patches"] = {
        "u": u.ravel().tolist(),
        "jpg": jpg.ravel().tolist(),
        "kind": [p["kind"][i] for i in keep],
        "weight": [p["weight"][i] for i in keep],
    }
    return model, data


class DimmedWhite(unittest.TestCase):
    def test_the_fit_keeps_the_near_white_grays_of_the_lut(self) -> None:
        model, data = made_up_data()
        cube = fit_lut_lm.parse_cube((WEB / "packages" / "ui" / "src" / "test" / "luts" / "dimmed-white.cube").read_text())
        fit = fit_lut_lm.fit_lut(data, TABLES, cube, fast=True)
        u = np.array(data["patches"]["u"], float).reshape(-1, 3)
        sat = fit["gain"] * model["satPerGain"]
        pre = fit_lut_lm.render_pre(model, fit["G"], sat, fit["S"], fit["H"], fit["P"], u[:, 0], u[:, 1], u[:, 2])
        rgb = np.clip(np.stack(fit_lut_lm.chroma_stored(*pre, fit["cb"], fit["cr"]), 1), 0, 255)
        lightness = fit_lut_lm.srgb_to_lab(rgb[:, 0], rgb[:, 1], rgb[:, 2])[0]
        target = fit_lut_lm.target_lab(cube, np.array(data["patches"]["jpg"], float).reshape(-1, 3))
        bright = (np.array(data["patches"]["kind"]) == GRAY_RAMP) & (target[:, 0] > HIGHLIGHT_L)
        self.assertGreater(bright.sum(), 50)
        self.assertLess(abs(float((lightness[bright] - target[bright, 0]).mean())), 0.5)


class LogInput(unittest.TestCase):
    LUTS = WEB / "packages" / "ui" / "src" / "test" / "luts"

    def errors(self, name: str) -> tuple[float, float]:
        """Read the F-Log2C test LUT under `name`; return its largest gray and its mean colour miss of the dimmed white."""
        cube = fit_lut_lm.read_lut(name, (self.LUTS / "dimmed-white_F-Log2C.cube").read_text())[0]
        reference = fit_lut_lm.parse_cube((self.LUTS / "dimmed-white.cube").read_text())

        def diff(r: float, g: float, b: float) -> float:
            got, want = fit_lut_lm.apply_cube(cube, r, g, b), fit_lut_lm.apply_cube(reference, r, g, b)
            return max(abs(x - y) for x, y in zip(got, want))

        grays = max(diff(i / 32, i / 32, i / 32) for i in range(33))
        v = [(i + 0.5) / 8 for i in range(8)]
        colours = [diff(r, g, b) for r in v for g in v for b in v]
        return grays, sum(colours) / len(colours)

    def test_an_f_log2c_lut_is_converted_to_srgb_input(self) -> None:
        text = (self.LUTS / "dimmed-white_F-Log2C.cube").read_text()
        self.assertFalse(fit_lut_lm.for_finished_pictures(fit_lut_lm.parse_cube(text)))
        cube, _, converted = fit_lut_lm.read_lut("dimmed-white_F-Log2C.cube", text)
        self.assertEqual(converted, "F-Log2C")
        self.assertTrue(fit_lut_lm.for_finished_pictures(cube))
        grays, colours = self.errors("dimmed-white_F-Log2C.cube")
        self.assertLess(grays, 0.05)
        self.assertLess(colours, 0.04)

    def test_the_name_gives_the_primaries(self) -> None:
        grays, colours = self.errors("dimmed-white_F-Log2.cube")
        self.assertLess(grays, 0.05)
        self.assertGreater(colours, 0.1)

    def test_a_log_lut_of_an_unknown_curve_is_left_as_it_is(self) -> None:
        text = (self.LUTS / "dimmed-white_F-Log2C.cube").read_text()
        cube, _, converted = fit_lut_lm.read_lut("dimmed-white.cube", text)
        self.assertIsNone(converted)
        self.assertFalse(fit_lut_lm.for_finished_pictures(cube))


if __name__ == "__main__":
    unittest.main()
