"""``epm2mod lut convert`` and ``lut tune``: the result object, the warnings, the refusal, and the rule of tune.

    uv run python -m unittest discover -s cli/tests -p test_lutcmd.py
"""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import support
from PIL import Image

from epm2mod import lutcmd, lutfit

LUTS = support.ROOT / "web" / "packages" / "ui" / "src" / "test" / "luts"
TABLES = {
    "base": [round(1023 * (i / 255) ** (1 / 2.2)) for i in range(256)],
    "identity": [4 * i for i in range(256)],
    "regions": [0] * lutfit.REGION_WORDS,  # no region is on
}


def small_model(step: int = 64) -> dict:
    """Return the model data with every `step`-th patch."""
    data = json.loads((support.ROOT / "data" / "films" / "lut-model.json").read_text())
    p = data["patches"]
    keep = range(0, len(p["kind"]), step)
    data["patches"] = {key: [v for i in keep for v in p[key][3 * i : 3 * i + 3]] for key in ("u", "jpg")} | {
        key: [p[key][i] for i in keep] for key in ("kind", "weight")
    }
    return data


def fit_of(groups: list[tuple[str, float]], shift: float = 0.0, at_limit: bool = False) -> dict:
    """Return a fit with the given group means, as result_of reads it."""
    return {
        "score": {
            "grade": "close",
            "natural": {"mean": 0.5, "p95": 1.0},
            "groups": [{"id": g, "label": g.title(), "n": 9, "mean": m, "p95": m * 2} for g, m in groups],
        },
        "highlight_shift": shift,
        "at_limit": at_limit,
    }


def gray_lut(curve) -> str:
    """Return a made-up 1-D .cube LUT that maps every gray through `curve`."""
    return "LUT_1D_SIZE 33\n" + "".join(f"{curve(i / 32):.5f} " * 3 + "\n" for i in range(33))


def hald_png(level: int, curve) -> bytes:
    """Return a HaldCLUT .png of the level that maps each channel through `curve`."""
    n = level * level
    i = np.arange(n**3)
    rgb = np.stack([i % n, i // n % n, i // (n * n)], 1) / (n - 1)
    picture = io.BytesIO()
    pixels = np.round(255 * np.vectorize(curve)(rgb)).astype(np.uint8).reshape(level**3, level**3, 3)
    Image.fromarray(pixels).save(picture, "PNG")
    return picture.getvalue()


class Result(unittest.TestCase):
    def test_a_fit_within_the_camera_has_no_warnings(self) -> None:
        result = lutcmd.result_of("a.cube", None, fit_of([("all", 0.8), ("skin", 1.2)], shift=-1.9), 3.0, None)
        self.assertEqual(result.warnings, ())
        self.assertEqual([r.over for r in result.regions], [False, False])
        self.assertEqual(result.to_json()["regions"][1]["id"], "skin")

    def test_the_page_notes_and_each_region_over_its_limit_are_warnings(self) -> None:
        result = lutcmd.result_of("a.cube", None, fit_of([("all", 0.8), ("reds", 3.0)], 2.6, True), 3.0, None)
        self.assertEqual(
            result.warnings,
            (
                "Highlights come out lighter than in your LUT.",
                lutcmd.CANNOT_REACH,
                "Reds: 3.0 on average, noticeably different from your LUT.",
            ),
        )
        self.assertTrue(result.regions[1].over)

    def test_a_lut_that_may_be_for_log_footage_is_fitted_with_a_warning(self) -> None:
        # a high-contrast look has the grays of a log LUT, so neither is refused
        text = gray_lut(lambda v: min(max((v - 0.15) / 0.5, 0), 1))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "HiBW.cube"
            path.write_text(text)
            with mock.patch.object(lutfit, "fit_lut", return_value=fit_of([("all", 0.8)])):
                warned = lutcmd.convert(path, {}, {}, {})
                sure = lutcmd.convert(path, {}, {}, {}, finished=True)
        self.assertEqual(warned.warnings, (lutcmd.MAYBE_LOG.format(name="HiBW.cube"),))
        self.assertEqual(sure.warnings, ())

    def test_a_log_lut_is_converted_only_when_its_name_gives_the_curve(self) -> None:
        text = (LUTS / "dimmed-white_F-Log2C.cube").read_text()
        self.assertIsNone(lutcmd.read("Look.cube", text)[1])
        self.assertEqual(lutcmd.read("Look_F-Log2C.cube", text)[1], "F-Log2C")
        self.assertIsNone(lutcmd.read("Look.cube", text, finished=True)[1])

    def test_looks_for_finished_pictures_are_taken_whatever_their_grays(self) -> None:
        # the gray curves of the RawTherapee collection's Portra 400 2 (middle gray 0.62), BleachBypass1 (middle gray
        # and above to white), CrispWarm (the darkest tenth to black) and a bright look like FujifilmCameraProfiles'
        for curve in (
            lambda v: v**0.69,
            lambda v: min(v / 0.49, 1),
            lambda v: max(v - 0.12, 0) / 0.88,
            lambda v: v**0.55,
        ):
            self.assertIsNone(lutcmd.read("Look.cube", gray_lut(curve))[1])

    def test_a_fujifilmcameraprofiles_lut_for_a_linear_tone_curve_is_refused_by_name_or_header(self) -> None:
        plain = gray_lut(lambda v: v)
        header = "# sRGB\n# github.com/abpy/FujifilmCameraProfiles\n" + plain
        for name, text in (("nostalgic neg_sRGB.cube", plain), ("velvia_DisplayP3.cube", plain), ("Mine.cube", header)):
            with self.assertRaises(lutcmd.LutError) as caught:
                lutcmd.read(name, text)
            self.assertEqual(str(caught.exception), lutcmd.REFUSED_LINEAR.format(name=name) + lutcmd.OVERRIDE)
            lutcmd.read(name, text, finished=True)
        # its conversions are for finished pictures; a renamed file is not recognised
        lutcmd.read("Provia to Classic Neg sRGB.cube", header)
        lutcmd.read("Mine.cube", plain)

    def test_a_file_that_is_not_a_cube_lut_is_refused(self) -> None:
        with self.assertRaises(lutcmd.LutError):
            lutcmd.read("photo.cube", "LUT_3D_SIZE 2\n0 0 0\n")

    def test_a_haldclut_picture_is_read_with_the_level_from_its_size(self) -> None:
        cube, converted = lutcmd.read_hald("Identity.png", hald_png(2, lambda v: v))
        self.assertIsNone(converted)
        self.assertEqual(cube[1]["size"], 4)
        for rgb in ((0, 0, 0), (1, 0, 0), (0.2, 0.5, 0.9), (1, 1, 1)):
            np.testing.assert_allclose(lutfit.apply_cube(cube, *rgb), rgb, atol=1e-6)

    def test_a_haldclut_for_a_linear_tone_curve_is_refused_by_name(self) -> None:
        data = hald_png(4, lambda v: v**0.55)
        with self.assertRaises(lutcmd.LutError) as caught:
            lutcmd.read_hald("provia_sRGB.png", data)
        self.assertEqual(str(caught.exception), lutcmd.REFUSED_LINEAR.format(name="provia_sRGB.png") + lutcmd.OVERRIDE)
        lutcmd.read_hald("provia_sRGB.png", data, finished=True)

    def test_a_picture_that_is_not_a_haldclut_is_refused(self) -> None:
        picture = io.BytesIO()
        Image.new("RGB", (10, 10)).save(picture, "PNG")
        for data, reason in ((picture.getvalue(), "10 × 10 pixels; " + lutfit.HALD_SIZES), (b"text", "not a picture")):
            with self.assertRaises(lutcmd.LutError) as caught:
                lutcmd.read_hald("photo.png", data)
            self.assertEqual(str(caught.exception), f"photo.png is not a HaldCLUT: {reason}")

    def test_convert_fits_scores_and_writes_the_fit_file(self) -> None:
        settings = lutfit.load_settings(support.ROOT / "data" / "films" / "lut-fit-settings.json")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "fit.npz"
            result = lutcmd.convert(LUTS / "identity.cube", small_model(), TABLES, settings, out)
            self.assertEqual(set(np.load(out).files) >= {"G", "gain", "S", "H", "A", "Cb", "Cr"}, True)
        self.assertEqual(result.fit_file, str(out))
        self.assertIn("all", [r.id for r in result.regions])


class Rule(unittest.TestCase):
    NOISE = {"a": {"natural": 0.05, "skin": 0.05}, "b": {"natural": 0.05, "skin": 0.05}}

    @staticmethod
    def m(natural: float, skin: float, rest: float = 0.0) -> dict[str, float]:
        """Return the metrics of one LUT."""
        return {"natural": natural, "skin": skin, "highlights": rest, "gray tint": rest, "bright warm": 0.0, "red clip": 0.0}

    def test_bright_warm_colours_and_red_clipping_count_in_the_sum(self) -> None:
        clipped = {**self.m(1.0, 1.0), "bright warm": 4.0, "red clip": 20.0}
        scores = {
            "base": {"a": clipped, "b": clipped},
            "redder": {"a": {**clipped, "bright warm": 3.0, "red clip": 5.0}, "b": clipped},
        }
        choice = lutcmd.choose(scores, self.NOISE)
        self.assertEqual(choice.winner, "redder")
        self.assertAlmostEqual(dict((r[0], r[2]) for r in choice.rows)["redder"], 2 * 2 + 3 + 4 + 0.1 * 25)

    def test_the_lowest_sum_among_the_passing_configurations_wins(self) -> None:
        scores = {
            "base": {"a": self.m(1.0, 1.0, 1.0), "b": self.m(1.0, 1.0, 1.0)},
            "better": {"a": self.m(1.04, 1.0, 0.5), "b": self.m(0.9, 1.0, 0.5)},
            "worse": {"a": self.m(1.2, 1.0, 1.0), "b": self.m(1.0, 1.0, 1.0)},
        }
        choice = lutcmd.choose(scores, self.NOISE)
        self.assertEqual(choice.winner, "better")
        self.assertEqual([r[1] for r in choice.rows], [True, True, False])
        self.assertEqual(choice.rows[2][3], "a natural 1.00 to 1.20")

    def test_a_lower_sum_does_not_win_when_one_lut_gets_worse_beyond_its_noise(self) -> None:
        scores = {
            "base": {"a": self.m(1.0, 1.0, 1.0), "b": self.m(1.0, 1.0, 1.0)},
            "lower": {"a": self.m(0.5, 0.5, 0.0), "b": self.m(1.0, 1.12, 0.0)},
        }
        self.assertEqual(lutcmd.choose(scores, self.NOISE).winner, "base")

    def test_red_clipping_may_not_move_from_one_lut_to_another(self) -> None:
        clipped = {**self.m(1.0, 1.0), "red clip": 2.6}
        scores = {
            "base": {"a": clipped, "b": self.m(1.0, 1.0)},
            "moved": {"a": {**clipped, "red clip": 1.0}, "b": {**self.m(1.0, 1.0), "red clip": 0.3}},
        }
        choice = lutcmd.choose(scores, self.NOISE)
        self.assertEqual(choice.winner, "base")
        self.assertEqual(choice.rows[1][3], "b red clip 0.00 to 0.30")

    def test_a_change_too_small_to_see_does_not_block_a_lower_sum(self) -> None:
        scores = {
            "base": {"a": self.m(1.0, 1.0, 1.0), "b": self.m(1.0, 1.0, 1.0)},
            "lower": {"a": self.m(1.08, 1.0, 0.0), "b": self.m(1.0, 1.0, 0.0)},
        }
        self.assertEqual(lutcmd.choose(scores, self.NOISE).winner, "lower")

    def test_a_configuration_slower_than_the_limit_does_not_win(self) -> None:
        scores = {
            "base": {"a": self.m(1.0, 1.0, 1.0), "b": self.m(1.0, 1.0, 1.0)},
            "better": {"a": self.m(1.0, 1.0, 0.5), "b": self.m(1.0, 1.0, 0.5)},
        }
        times = {"better": 61.0, "base": 59.0}
        choice = lutcmd.choose(scores, self.NOISE, times.__getitem__)
        self.assertEqual(choice.winner, "base")
        self.assertEqual(choice.rows[1][1:], (False, 6.0, "61 s per fit, over 60 s", 61.0))
        self.assertIsNone(lutcmd.choose(scores, self.NOISE, lambda _: 90.0).winner)

    def test_only_configurations_that_pass_the_scores_are_timed(self) -> None:
        scores = {
            "base": {"a": self.m(1.0, 1.0, 1.0), "b": self.m(1.0, 1.0, 1.0)},
            "worse": {"a": self.m(1.5, 1.0, 0.0), "b": self.m(1.0, 1.0, 0.0)},
        }
        timed: list[str] = []
        lutcmd.choose(scores, self.NOISE, lambda name: timed.append(name) or 1.0)
        self.assertEqual(timed, ["base"])

    def test_the_jitter_is_the_same_for_a_seed(self) -> None:
        cube = lutfit.parse_cube((LUTS / "velvia-like.cube").read_text())
        a, b = lutcmd.jitter(cube, 1), lutcmd.jitter(cube, 1)
        self.assertTrue(np.array_equal(a[1]["data"], b[1]["data"]))
        self.assertLessEqual(float(np.abs(a[1]["data"] - cube[1]["data"]).max()), lutcmd.NOISE_STEP)

    def test_the_settings_file_has_every_setting_and_the_grid_starts_with_base(self) -> None:
        settings = lutfit.load_settings(support.ROOT / "data" / "films" / "lut-fit-settings.json")
        self.assertEqual(sorted(settings), sorted(lutfit.SETTING_KEYS))
        self.assertEqual(lutcmd.GRID[0], ("base", {}))
        self.assertEqual(sorted(lutcmd.OFF), sorted(lutfit.SETTING_KEYS))


if __name__ == "__main__":
    unittest.main()
