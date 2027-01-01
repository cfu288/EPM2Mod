"""Make the synthetic RAW for the camera case of Mist, a chart: four lamps in the dark, white in the middle, three with a colored edge; a window of
four panes; surfaces; and a ramp from black to white with dark lines.

    uv run --with numba python experiments/2026-12-31-raw-edit-aspect-date/scripts/mist_raw.py OUT.ORF

Without OUT.ORF it prints what mist.py gives at the places of the camera case, for a camera without a tone curve of its own.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "2026-12-30-raw-edit-hsl" / "scripts")]
import make_raw as K  # noqa: E402  isort:skip
import mist as M  # noqa: E402  isort:skip

NIGHT, WHITE, CORE, EDGE = 24, 400, 75, 45
#: the middle in RAW pixels and the color of the edge, as sRGB
LAMPS = {
    "white": ((600, 500), (190, 190, 190)),
    "blue": ((1700, 500), (30, 60, 255)),
    "red": ((2800, 500), (255, 40, 30)),
    "green": ((3900, 500), (30, 230, 60)),
}
#: x0, y0, x1, y1 in RAW pixels, and the color
AREAS = (
    ((300, 1100, 2000, 2200), 44), ((500, 1250, 1120, 1630), WHITE), ((1180, 1250, 1800, 1630), WHITE), ((500, 1690, 1120, 2070), WHITE),
    ((1180, 1690, 1800, 2070), WHITE), ((2400, 1100, 4300, 2200), 118), ((2520, 1200, 2880, 1600), 44), ((2970, 1200, 3330, 1600), 66),
    ((3420, 1200, 3780, 1600), 158), ((3870, 1200, 4230, 1600), 225), ((2520, 1700, 2880, 2100), (172, 128, 106)), ((2970, 1700, 3330, 2100), (176, 42, 42)),
    ((3420, 1700, 3780, 2100), (48, 66, 168)), ((3870, 1700, 4230, 2100), (66, 136, 66)),
)  # fmt: skip
RAMP = (300, 2450, 4300, 3250)
#: Places for the camera case, x and y of the middle in JPEG pixels: what has to change, and what has not
PLACES = {
    "beside the window": (1910, 1650), "dark surface": (2684, 1392), "gray surface": (3584, 1392), "red surface": (3134, 1892), "blue surface": (3584, 1892),
    "green surface": (4034, 1892), "far": (4540, 3390), "ramp, dark": (600, 3000), "ramp, bright": (3600, 3000),
}  # fmt: skip


def rgb() -> np.ndarray:
    """The picture as 8-bit sRGB numbers."""
    out = np.full((K.H, K.W, 3), float(NIGHT))
    for (x0, y0, x1, y1), color in AREAS:
        out[y0:y1, x0:x1] = color
    x0, y0, x1, y1 = RAMP
    out[y0:y1, x0:x1] = np.linspace(0, 255, x1 - x0)[None, :, None]
    for x in range(x0 + 150, x1, 250):
        out[y0 + 60 : y0 + 320, x : x + 16] = NIGHT
    yy, xx = np.ogrid[: K.H, : K.W]
    for (x, y), color in LAMPS.values():
        away = np.hypot(xx - x, yy - y)
        out[away < CORE + EDGE] = color
        out[away < CORE] = WHITE
    return out


def forecast() -> None:
    """How much Mist Low and High change Y, Cb and Cr beside each lamp, 20 to 60 JPEG pixels from its edge, and at PLACES."""
    picture = np.clip(rgb(), 0, 255)[8 : 8 + 3456, 16 : 16 + 4608]
    ycc = picture @ M.TO_YCC.T + [0, 128, 128]
    beside = {name: (x - 16 + CORE + EDGE + 40, y - 8) for name, ((x, y), _) in LAMPS.items()}
    for step, new in zip(("Low", "High"), M.steps(picture)):
        new = new @ M.TO_YCC.T + [0, 128, 128]
        for name, (x, y) in (beside | PLACES).items():
            box = np.s_[y - 20 : y + 20, x - 20 : x + 20]
            print(step, name, ycc[box].mean((0, 1)).round(), (new[box] - ycc[box]).mean((0, 1)).round(1))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        K.rgb = rgb
        K.main(Path(sys.argv[1]))
    else:
        forecast()
