"""The numbers of the edit Mist, for GLOW in develop.s and for its Python copy (mist.py in
experiments/2026-12-31-raw-edit-aspect-date/scripts). Change them here only, then run mkspec.py.

The first row comes near one night photo through a Black Pro-Mist 1/4, a lens of 25 mm on this camera (experiments/2026-12-31-mist-target/NOTES.md),
and leaves the sky and the flowers of three photos of this camera as they are (the last section of experiments/2026-12-31-raw-edit-aspect-date/NOTES.md).
The two rows for longer lenses are not measured.
"""

import struct

#: The glow starts above START, by the strongest of R, G and B. GAIN / 64 for each step more, so it is full at 255.
START, GAIN = 150, 300
#: A pixel is a light only as far as it is over its surroundings (the smoothing of the haze): they count AROUND times, 1 or 2. So a wide
#: bright area, such as a sky or a flower, is none.
AROUND = 2
#: The weight of a pixel for the color of its light: PALE for white, up to 255 more for a pure color. Together 255 at most.
PALE, PURE = 20, 235
#: The focal length in mm from which the second and the third row are used. A lens that gives none has the first row.
FROM = (40, 85)
#: A row for each range of focal lengths: the smoothing passes of the glow and of the haze (one or two; how much of the next pixel, in 1/32), the
#: strength of the glow, its half point (255 = full light), the strength of the haze, and the weights of Low and High of 256
ROWS = (
    ((16,), (5, 5), 150, 64, 165, 126, 252),
    ((12,), (4, 4), 150, 64, 165, 126, 252),
    ((8,), (3, 3), 150, 64, 165, 126, 252),
)
ROW = 12
#: Cb and Cr in each of R, G and B, in 1/32, and R, G and B in each of Y, Cb and Cr, in 1/128
TO_RGB, FROM_RGB = (0, 45, -11, -23, 57, 0), (38, 75, 15, -21, -43, 64, 64, -54, -10)


def row(focal):
    """The row for a focal length in mm, 0 = not known."""
    return ROWS[sum(focal >= f for f in FROM)]


def tables():
    """The rows as the camera has them (passes and 0, passes and 0, strength, half point, strength, Low, High, 0), and the two matrices."""
    out = b""
    for glow, haze, strong, half, weak, low, high in ROWS:
        assert all(1 <= len(p) <= 2 and all(0 < x < 32 for x in p) for p in (glow, haze))
        out += struct.pack("12B", *(*glow, 0, 0)[:3], *(*haze, 0, 0)[:3], strong, half, weak, low, high, 0)
    assert PALE + PURE <= 255 and AROUND in (1, 2) and all(r[3] for r in ROWS)
    return {"MIST": out, "TO_RGB": struct.pack("6b", *TO_RGB), "FROM_RGB": struct.pack("9b", *FROM_RGB)}


def fields():
    """The numbers in the text of develop.s."""
    names = ("START", "GAIN", "PALE", "PURE")
    return {"mist_" + n.lower(): globals()[n] for n in names} | {"mist_long": FROM[0], "mist_longer": FROM[1], "mist_row": ROW, "mist_around": 9 - AROUND}
