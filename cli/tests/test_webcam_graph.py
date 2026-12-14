"""The webcam report's graph (tools/webcam-report/graph.py): its numbers, and the same PNG for the same report."""

from __future__ import annotations

import importlib.util
import math
import tempfile
import unittest
from pathlib import Path

from support import ROOT

SPEC = importlib.util.spec_from_file_location(
    "graph", ROOT / "tools" / "webcam-report" / "graph.py"
)
assert SPEC is not None and SPEC.loader is not None
graph = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(graph)
HAVE_MPL = importlib.util.find_spec("matplotlib") is not None


def report(minutes: int = 240, warm_to: int = 120) -> dict:
    """A fake run: the sensor warms and levels off, as a camera in a room would (lower raw is hotter)."""
    rows = []
    for m in range(minutes + 1):
        raw = 0x200 - int(warm_to * (1 - math.exp(-m / 60)))
        rows.append(
            {
                "at": m * 60.0,
                "body": 0x1F0,
                "body_celsius": graph.celsius(0x1F0),
                "sensor": raw,
                "level": 2 if raw <= 0xC5 else 0,
                "state": "WARNING" if raw <= 0xC5 else "SAFE",
                "warn": 0xC5,
                "lock": 0xB0,
                "vbat16": 0x340 - m // 4,
                "fps": 29.97,
                "gap": 0.05,
                "heap": {
                    "small_bits": 3200,
                    "small_set": 1332 + m,
                    "middle_bits": 512,
                    "middle_set": 216,
                    "large_bits": 64,
                    "large_set": 15,
                },
            }
        )
    return {"samples": rows}


class Numbers(unittest.TestCase):
    def test_the_model_and_the_thresholds(self) -> None:
        self.assertAlmostEqual(graph.celsius(0x200), 25.0, delta=0.1)
        s = graph.series(report())
        self.assertGreater(s["lock"], s["warn"])  # lower raw is hotter
        self.assertEqual(len(s["minutes"]), 241)

    def test_a_levelled_run_has_a_small_last_hour_slope_and_no_warning(self) -> None:
        r = report()
        s = graph.series(r)
        slope = graph.slope_last_hour(s["minutes"], s["sensor"])
        assert slope is not None
        self.assertLess(abs(slope), 1.0)
        self.assertFalse(s["warning"])
        self.assertIn("no heat warning", graph.summary(r))
        self.assertIn("an hour in the last hour", graph.summary(r))

    def test_a_hot_run_says_the_warning_came_on(self) -> None:
        self.assertIn(
            "the heat warning came on", graph.summary(report(warm_to=0x200 - 0xA0))
        )

    def test_the_heap_as_a_share_of_each_pool(self) -> None:
        heap = graph.series(report())["heap"]
        self.assertEqual(sorted(heap), ["large", "middle", "small"])
        self.assertAlmostEqual(heap["middle"][0], 100 * 216 / 512)
        self.assertGreater(heap["small"][-1], heap["small"][0])  # a trend shows

    def test_event_snapshots_are_marked(self) -> None:
        r = report()
        r["samples"][31]["event"] = "wrap"
        r["samples"][62]["event"] = "photo"
        self.assertEqual([e[2] for e in graph.series(r)["events"]], ["wrap", "photo"])

    def test_no_samples(self) -> None:
        self.assertEqual(
            graph.summary({"samples": []}), "no temperature samples in this report"
        )


@unittest.skipUnless(
    HAVE_MPL, "matplotlib: uv run tools/webcam-report/graph.py installs it"
)
class Picture(unittest.TestCase):
    def test_the_same_report_gives_the_same_png(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder) / "a.png", Path(folder) / "b.png"
            graph.draw(report(), a)
            graph.draw(report(), b)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            self.assertGreater(a.stat().st_size, 10_000)


if __name__ == "__main__":
    unittest.main()
