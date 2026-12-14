"""``epm2mod lut convert`` and ``lut tune``: the result object, the warnings, the refusal, and the rule of tune.

    uv run python -m unittest discover -s cli/tests -p test_lutcmd.py
"""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import support

from epm2mod import lutcmd, lutfit

LUTS = support.ROOT / "web" / "packages" / "ui" / "src" / "test" / "luts"
TABLES = {"base": [round(1023 * (i / 255) ** (1 / 2.2)) for i in range(256)], "identity": [4 * i for i in range(256)]}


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

    def test_a_log_lut_of_an_unknown_curve_is_refused_with_one_sentence(self) -> None:
        text = (LUTS / "dimmed-white_F-Log2C.cube").read_text()
        with self.assertRaises(lutcmd.LutError) as caught:
            lutcmd.read("Look.cube", text)
        self.assertEqual(str(caught.exception), lutcmd.REFUSED.format(name="Look.cube"))
        self.assertEqual(lutcmd.read("Look_F-Log2C.cube", text)[1], "F-Log2C")

    def test_a_file_that_is_not_a_cube_lut_is_refused(self) -> None:
        with self.assertRaises(lutcmd.LutError):
            lutcmd.read("photo.cube", "LUT_3D_SIZE 2\n0 0 0\n")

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
