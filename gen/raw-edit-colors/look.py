"""The constants of date.s: how the light of the date falls off, the bars of the digits, and the curve between codes and linear light.

The target is film.py in experiments/2026-12-31-raw-edit-aspect-date/scripts, with halo = 1.
"""

import numpy as np

HIGH = 96  # pixels
CORE, EDGE, HALO = (0.95, 0.55, 0.22), (0.50, 0.17, 0.03), (0.20, 0.035, 0.012)  # linear light in red, green and blue
REACH = 64  # pixels: no light from here on
#: x, y, width and height of the bars a to g between the ends of their middle lines, in pixels
GAP, WIDE = 11, 51
BARS = (
    (GAP, 0, WIDE - 2 * GAP, 0), (WIDE, GAP, 0, 26), (WIDE, 48 + GAP, 0, 26), (GAP, HIGH, WIDE - 2 * GAP, 0),
    (0, 48 + GAP, 0, 26), (0, GAP, 0, 26), (GAP, 48, WIDE - 2 * GAP, 0),
)  # fmt: skip
SEGMENTS = (0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F)
CUBIC = (3018, 4987, 259)  # of 8192, for a code of 256; at 255 it is 8191 or a little less


def roots():
    """The square root of the light, as a byte, in steps of 2 pixels, for red, green and blue."""
    d = np.arange(0, REACH + 1, 2) / HIGH
    core, edge, halo = np.exp(-((d / 0.075) ** 2.4)), np.exp(-((d / 0.125) ** 2)), np.exp(-d / 0.16) * np.clip(1 - d / 1.2, 0, 1) ** 2
    light = np.outer(core, CORE) + np.outer((edge - core).clip(0), EDGE) + np.outer(halo, HALO)
    out = np.round(np.sqrt(np.minimum(light, 1)) * 255).astype(int)
    out[-1] = 0
    return out


def fields():
    """What date.s takes by name."""
    return {f"cubic{3 - k}": v for k, v in enumerate(CUBIC)}


def data():
    """The tables of date.s."""
    row = lambda values: ",".join(map(str, values))  # noqa: E731
    return "\n".join((
        "ROOTS: .byte " + row(roots().flatten()),
        "STROKES: .byte " + row(sum(BARS, ())),
        "SEGMENTS: .byte " + row(SEGMENTS),
    ))  # fmt: skip
