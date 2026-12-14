"""Tests of the converters of a camera script's screen dumps (tools/grab2png.py, tools/shot2png.py), on made-up input.

uv run python -m unittest discover -s cli/tests
"""

import struct
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import grab2png as G  # noqa: E402


class ScreenshotToolTests(unittest.TestCase):
    def test_shot2png_selftest(self) -> None:
        run = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "shot2png.py"), "--selftest"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            (run.returncode, run.stdout.strip()), (0, "selftest: pass"), run.stderr
        )

    def test_planes_over_the_picture(self) -> None:
        # page 0: one opaque white pixel of the 8-bit plane at (2, 1), one frame-plane pixel at (4, 0); the rest clear
        planes = bytearray(2 * G.P8 + 4 * G.P4)
        planes[2 * G.P8 + 2 * G.P4 :] = b"\x77" * (
            2 * G.P4
        )  # the frame plane: index 7, transparent
        planes[896 + 2] = 1
        planes[2 * G.P8 + 2 * G.P4 + 2] = 0x73  # x = 4: index 3
        pal8 = G.colors([0, 15 << 24 | 128 << 16 | 128 << 8 | 255] + [0] * 126)
        pal4 = G.colors([0] * 16)
        rgb, frames = G.page(bytes(planes), pal8, pal4, 0, [10, 20, 30])
        self.assertEqual(frames, 1)
        self.assertEqual(rgb[G.W + 2], [255, 255, 255])
        self.assertEqual(rgb[4], [255, 0, 255])
        self.assertEqual(rgb[0], [10, 20, 30])
        png = G.png(rgb)
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", png[16:24]), (G.W, G.H))


if __name__ == "__main__":
    unittest.main()
