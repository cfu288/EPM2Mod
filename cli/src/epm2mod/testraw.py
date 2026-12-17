"""Read the camera's JPEG of the synthetic test RAW PB130001.ORF: the colour of each patch.

The test RAW is a grid of 96 × 72 flat patches of 48 × 48 raw pixels (its layout: manifest key ``lut_layout``). The
camera crops the picture and corrects the lens distortion, so the reader finds where each patch landed from the picture
itself, as the research reader of the film-portra experiment does:

1. It draws the brightness that the layout predicts, at a quarter of the size, and matches a 7 × 7-patch piece of it
   at every fourth row and column against the JPEG (normalised cross-correlation, with a sub-pixel peak).
2. It fits a smooth 5th-degree polynomial displacement to the matches, dropping outliers four times.
3. Each patch is the median of the central 20 × 20 JPEG pixels.

Needs numpy and Pillow.
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from .errors import Epm2ModError

#: The camera's Large JPEG, the nominal raw-to-JPEG crop offset, the matching size divisor and the window half-size.
JW, JH = 4608, 3456
OX, OY = 16, 8
DS = 4
WIN = 10
#: The raw value that the layout's brightness is scaled to.
UMAX = 3790.0

Floats = npt.NDArray[np.float64]


class NotTestRaw(Epm2ModError):
    """The JPEG is not the camera's Large JPEG of the test RAW (exit status 7, as for an input that does not fit)."""

    code = "not_test_raw"


@dataclass(frozen=True)
class Layout:
    """The test RAW's patches (the layout file).

    Attributes:
        pos: each patch's row and column.
        raw: each patch's raw RGB.
        kind: each patch's group (the research reader's ``kind``).
        model: the patches that the model data holds, in its order.
        patch, x0, y0, cols, rows: the patch size, the grid's raw offset, and its columns and rows.
        wb, matrix: the white balance and colour matrix the layout was made for.
    """

    pos: npt.NDArray[np.int64]
    raw: Floats
    kind: npt.NDArray[np.int64]
    model: npt.NDArray[np.int64]
    patch: int
    x0: int
    y0: int
    cols: int
    rows: int
    wb: Floats
    matrix: Floats


def load_layout(path: Path) -> Layout:
    """Return the layout of a layout file."""
    d: dict[str, Any] = json.loads(path.read_text())
    return Layout(
        np.array(d["pos"], np.int64),
        np.array(d["raw_rgb"], float),
        np.array(d["kind"], np.int64),
        np.array(d["model"], np.int64),
        int(d["P"]),
        int(d["X0"]),
        int(d["Y0"]),
        int(d["NC"]),
        int(d["NR"]),
        np.array(d["WB"], float),
        np.array(d["M"], float),
    )


def expected_luma(layout: Layout) -> Floats:
    """Return the rough brightness of each patch, 0 to 1, in nominal JPEG coordinates at 1/``DS`` scale."""
    u = layout.raw * layout.wb
    v = np.clip(u @ layout.matrix.T, 0, None) / UMAX
    y = np.clip(v @ np.array([0.299, 0.587, 0.114]), 0, 1) ** (1 / 2.2)
    grid = np.zeros((layout.rows, layout.cols))
    grid[layout.pos[:, 0], layout.pos[:, 1]] = y
    p = layout.patch // DS
    img = np.zeros((JH // DS, JW // DS))
    big = np.kron(grid, np.ones((p, p)))
    x0, y0 = (layout.x0 - OX) // DS, (layout.y0 - OY) // DS
    h, w = min(big.shape[0], img.shape[0] - y0), min(big.shape[1], img.shape[1] - x0)
    img[y0 : y0 + h, x0 : x0 + w] = big[:h, :w]
    return img


def poly_terms(x: Floats, y: Floats, degree: int = 5) -> Floats:
    """Return the terms of a 2-D polynomial of x and y, both scaled by half the JPEG's width."""
    xn, yn = (x - JW / 2) / (JW / 2), (y - JH / 2) / (JW / 2)
    return np.stack(
        [xn**i * yn**j for i in range(degree + 1) for j in range(degree + 1 - i)], -1
    )


def match(area: Floats, template: Floats) -> tuple[Floats, Floats]:
    """Return the normalised cross-correlation of the template at every position in the area (OpenCV's
    TM_CCOEFF_NORMED), computed with FFTs and running sums, and nothing else."""
    th, tw = template.shape
    t0 = template - template.mean()
    spectrum = np.fft.rfft2(area) * np.conj(np.fft.rfft2(t0, s=area.shape))
    corr = np.fft.irfft2(spectrum, s=area.shape)[
        : area.shape[0] - th + 1, : area.shape[1] - tw + 1
    ]
    total = np.pad(area, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    square = np.pad(area * area, ((1, 0), (1, 0))).cumsum(0).cumsum(1)

    def window(s: Floats) -> Floats:
        """The sum of each template-sized window."""
        return s[th:, tw:] - s[:-th, tw:] - s[th:, :-tw] + s[:-th, :-tw]

    n = th * tw
    var = np.maximum(window(square) - window(total) ** 2 / n, 0)
    denominator = np.sqrt(var * float((t0 * t0).sum()))
    return (
        np.where(denominator > 1e-12, corr / np.maximum(denominator, 1e-12), 0.0),
        var,
    )


def register(
    gray: Floats, layout: Layout, search: int = 96
) -> tuple[Any, dict[str, float]]:
    """Return the map from nominal to JPEG coordinates, and the statistics of the fit.

    Raises:
        NotTestRaw: when fewer than 60 control points match.
    """
    exp = expected_luma(layout)
    small = gray.reshape(JH // DS, DS, JW // DS, DS).mean((1, 3))
    p, s, half = layout.patch // DS, search // DS, (7 * (layout.patch // DS)) // 2
    points, shifts, scores = [], [], []
    for r in range(2, layout.rows, 4):
        for c in range(2, layout.cols, 4):
            cx = (layout.x0 - OX) // DS + c * p + p // 2
            cy = (layout.y0 - OY) // DS + r * p + p // 2
            if (
                cx - half < 0
                or cy - half < 0
                or cx + half >= exp.shape[1]
                or cy + half >= exp.shape[0]
            ):
                continue
            t = exp[cy - half : cy + half + 1, cx - half : cx + half + 1]
            ax0, ay0 = max(cx - half - s, 0), max(cy - half - s, 0)
            area = small[
                ay0 : min(cy + half + s + 1, small.shape[0]),
                ax0 : min(cx + half + s + 1, small.shape[1]),
            ]
            m, _ = match(area, t)
            iy, ix = np.unravel_index(int(np.argmax(m)), m.shape)
            fx = fy = 0.0
            if 0 < ix < m.shape[1] - 1 and 0 < iy < m.shape[0] - 1:
                left, mid, right = m[iy, ix - 1], m[iy, ix], m[iy, ix + 1]
                fx = 0.5 * (left - right) / (left - 2 * mid + right)
                left, mid, right = m[iy - 1, ix], m[iy, ix], m[iy + 1, ix]
                fy = 0.5 * (left - right) / (left - 2 * mid + right)
            points.append((cx * DS + DS / 2 - 0.5, cy * DS + DS / 2 - 0.5))
            shifts.append(
                ((ax0 + ix + fx + half - cx) * DS, (ay0 + iy + fy + half - cy) * DS)
            )
            scores.append(float(m[iy, ix]))
    pts: Floats = np.array(points)
    dsp: Floats = np.array(shifts)
    sc: Floats = np.array(scores)
    ok = sc > 0.5
    terms = poly_terms(pts[:, 0], pts[:, 1])
    for _ in range(4):
        if ok.sum() < 60:
            raise NotTestRaw(
                f"only {int(ok.sum())} of {len(pts)} control points match the test RAW"
            )
        cf = np.linalg.lstsq(terms[ok], dsp[ok], rcond=None)[0]
        res = np.hypot(*(terms @ cf - dsp).T)
        ok = (sc > 0.5) & (res < max(3.0, 3 * float(np.median(res[ok]))))
    if ok.sum() < 60:
        raise NotTestRaw(
            f"only {int(ok.sum())} of {len(pts)} control points match the test RAW"
        )
    stats = {
        "points": float(len(pts)),
        "used": float(ok.sum()),
        "rms": float(np.sqrt(np.mean(res[ok] ** 2))),
    }

    def to_jpeg(x: Floats, y: Floats) -> tuple[Floats, Floats]:
        """Map nominal JPEG coordinates to the JPEG's."""
        t = poly_terms(x, y)
        return x + t @ cf[:, 0], y + t @ cf[:, 1]

    return to_jpeg, stats


def decode(jpeg: bytes) -> npt.NDArray[np.uint8]:
    """Return the RGB pixels of a JPEG.

    Raises:
        NotTestRaw: when it is not a Large JPEG (4608 × 3456).
    """
    from PIL import Image

    with Image.open(io.BytesIO(jpeg)) as image:
        rgb = np.asarray(image.convert("RGB"))
    if rgb.shape[:2] != (JH, JW):
        raise NotTestRaw(
            f"the JPEG is {rgb.shape[1]} × {rgb.shape[0]}, not the {JW} × {JH} of Image quality LN (Large) with "
            "Image Aspect 4:3: develop the test RAW with those settings"
        )
    return rgb


def read(jpeg: bytes, layout: Layout) -> Floats:
    """Return the colour (8-bit RGB) of each patch of the layout in the camera's JPEG; NaN where a patch is outside.

    Raises:
        NotTestRaw: when the JPEG is not the test RAW's Large JPEG.
    """
    rgb = decode(jpeg)
    gray = (rgb.astype(float) @ np.array([0.299, 0.587, 0.114])) / 255
    to_jpeg, _ = register(gray, layout)
    xn = layout.x0 - OX + layout.pos[:, 1] * layout.patch + layout.patch / 2 - 0.5
    yn = layout.y0 - OY + layout.pos[:, 0] * layout.patch + layout.patch / 2 - 0.5
    xj, yj = to_jpeg(xn.astype(float), yn.astype(float))
    out = np.full((len(layout.pos), 3), np.nan)
    for i, (x, y) in enumerate(zip(np.round(xj).astype(int), np.round(yj).astype(int))):
        if x - WIN < 0 or y - WIN < 0 or x + WIN > JW or y + WIN > JH:
            continue
        out[i] = np.median(
            rgb[y - WIN : y + WIN, x - WIN : x + WIN].reshape(-1, 3).astype(float), 0
        )
    return out
