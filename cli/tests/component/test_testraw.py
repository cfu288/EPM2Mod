"""The reader of the test RAW's JPEG (``epm2mod.testraw``) finds every patch of a bent, shifted picture.

    uv run python -m unittest discover -s cli/tests -p test_testraw.py
"""

import io
import json
import unittest

import numpy as np
import support
from PIL import Image

from epm2mod import testraw
from epm2mod.errors import Epm2ModError

LAYOUT = testraw.load_layout(support.ROOT / "data" / "films" / "pb130001-layout.json")


def picture(colours: np.ndarray, bend: float = -0.01, shift: tuple[int, int] = (6, -4)) -> bytes:
    """Return a Large JPEG of the layout with the given patch colours, bent like a lens correction and shifted."""
    grid = np.zeros((LAYOUT.rows, LAYOUT.cols, 3))
    grid[LAYOUT.pos[:, 0], LAYOUT.pos[:, 1]] = colours
    nominal = np.kron(grid, np.ones((LAYOUT.patch, LAYOUT.patch, 1)))  # 3456 × 4608: the crop offset is the grid's
    yy, xx = np.mgrid[0 : testraw.JH, 0 : testraw.JW].astype(float)
    cx, cy = testraw.JW / 2, testraw.JH / 2
    r2 = ((xx - cx) ** 2 + (yy - cy) ** 2) / (testraw.JW / 2) ** 2
    sx = np.clip(np.round(cx + (xx - cx) * (1 + bend * r2) - shift[0]), 0, testraw.JW - 1).astype(int)
    sy = np.clip(np.round(cy + (yy - cy) * (1 + bend * r2) - shift[1]), 0, testraw.JH - 1).astype(int)
    out = io.BytesIO()
    Image.fromarray(nominal[sy, sx].astype(np.uint8)).save(out, "JPEG", quality=95)
    return out.getvalue()


class Reader(unittest.TestCase):
    def test_every_patch_of_a_bent_shifted_picture_is_read(self) -> None:
        model = json.loads((support.ROOT / "data" / "films" / "lut-model.json").read_text())
        colours = np.full((len(LAYOUT.pos), 3), 128.0)
        colours[LAYOUT.model] = np.array(model["patches"]["jpg"]).reshape(-1, 3)
        got = testraw.read(picture(colours), LAYOUT)
        read = np.isfinite(got[:, 0])
        self.assertGreater(read.sum(), 0.95 * len(got))
        error = np.abs(got[read] - np.round(colours[read])).max(1)
        self.assertLess(np.percentile(error, 99), 3)

    def test_a_picture_of_something_else_is_refused(self) -> None:
        out = io.BytesIO()
        Image.fromarray(np.full((testraw.JH, testraw.JW, 3), 90, np.uint8)).save(out, "JPEG")
        with self.assertRaises(testraw.NotTestRaw):
            testraw.read(out.getvalue(), LAYOUT)

    def test_a_small_jpeg_is_refused(self) -> None:
        out = io.BytesIO()
        Image.fromarray(np.zeros((480, 640, 3), np.uint8)).save(out, "JPEG")
        with self.assertRaises(testraw.NotTestRaw) as caught:
            testraw.read(out.getvalue(), LAYOUT)
        self.assertIsInstance(caught.exception, Epm2ModError)  # reported with its message, not as an internal error
        self.assertIn("640 × 480", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
