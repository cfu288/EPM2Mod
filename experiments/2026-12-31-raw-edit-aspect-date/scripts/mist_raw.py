"""Make the synthetic RAW for the camera case of Mist: four lamps in the dark, white in the middle, three with a colored edge.

    uv run --with numba python experiments/2026-12-31-raw-edit-aspect-date/scripts/mist_raw.py OUT.ORF

Without OUT.ORF it prints what mist.py gives beside each lamp at High, for a camera without a tone curve of its own.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "2026-12-30-raw-edit-hsl" / "scripts")]
import make_raw as K  # noqa: E402  isort:skip
import mist as M  # noqa: E402  isort:skip

NIGHT, WHITE, CORE, EDGE = 14, 400, 150, 60
#: the middle in RAW pixels and the color of the edge, as sRGB
LAMPS = {
    "white": ((900, 900), (190, 190, 190)),
    "blue": ((3700, 900), (30, 60, 255)),
    "red": ((900, 2600), (255, 40, 30)),
    "green": ((3700, 2600), (30, 230, 60)),
}


def rgb() -> np.ndarray:
    """The picture as 8-bit sRGB numbers."""
    out = np.full((K.H, K.W, 3), float(NIGHT))
    yy, xx = np.ogrid[: K.H, : K.W]
    for (x, y), color in LAMPS.values():
        away = np.hypot(xx - x, yy - y)
        out[away < CORE + EDGE] = color
        out[away < CORE] = WHITE
    return out


def forecast() -> None:
    """Y, Cb and Cr that Mist High adds beside each lamp, 40 to 80 pixels from its edge, in JPEG pixels."""
    ycc = np.clip(rgb(), 0, 255)[8 : 8 + 3456, 16 : 16 + 4608] @ M.TO_YCC.T + [0, 128, 128]
    fit = lambda a, size: np.stack(  # noqa: E731
        [np.asarray(Image.fromarray(a[..., k].astype(np.float32)).resize(size, Image.Resampling.BOX if size[0] < 999 else Image.Resampling.BILINEAR)) for k in range(3)],
        2,
    )
    layer, top, count = M.mist(np.clip(np.rint(fit(ycc, (160, 120))), 0, 255).astype(int))
    print("brightest", top, "pixels", count)
    new = M.rgb(ycc + M.G.row(0)[-1] / 256 * (fit(layer, (4608, 3456)) - [0, 128, 128])) @ M.TO_YCC.T + [0, 128, 128]
    for name, ((x, y), _) in LAMPS.items():
        for what, dx in (("beside", CORE + EDGE + 40), ("farther", CORE + EDGE + 120), ("middle", -20)):
            box = np.s_[y - 8 - 20 : y - 8 + 20, x - 16 + dx : x - 16 + dx + 40]
            print(name, what, (new[box] - ycc[box]).mean((0, 1)).round(1))
    print("far", abs(new - ycc)[1650:1800, 2200:2400].max().round(1))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        K.rgb = rgb
        K.main(Path(sys.argv[1]))
    else:
        forecast()
