"""The numbers of the edit Mist, for GLOW in develop.s and for its Python copy (mist.py in
experiments/2026-12-31-raw-edit-aspect-date/scripts). Change them here only, then run mkspec.py.

The first row comes near one night photo through a Black Pro-Mist 1/4, a lens of 25 mm on this camera (experiments/2026-12-31-mist-target/NOTES.md),
and keeps the color of the surfaces in six photos of this camera (the last section of experiments/2026-12-31-raw-edit-aspect-date/NOTES.md).
The two rows for longer lenses are not measured.
"""

import struct

#: A pixel is a lamp above START, by the strongest of R, G and B, and only as far as it is over twice its wide surroundings. GAIN / 64 for each step more.
START, GAIN = 185, 600
#: The weight of a pixel for the color of its lamp: PALE for white, up to 255 more for a pure color. Together 255 at most.
PALE, PURE = 20, 235
#: The veil beside everything bright: VEIL / 128 of the light that the wide surroundings have more than the place itself. TOE keeps it low in black.
VEIL, TOE = 64, 30
#: The focal length in mm from which the second and the third row are used. A lens that gives none has the first row.
FROM = (40, 85)
#: A row for each range of focal lengths: how much of the next pixel a smoothing pass takes, in 1/32, for the glow of a lamp and the place itself, and
#: for the wide surroundings (two passes); the strength of the glow, its half point (255 = full light), and the weights of Low and High of 256
ROWS = (
    (14, (5, 5), 170, 48, 126, 252),
    (10, (4, 4), 170, 48, 126, 252),
    (7, (3, 3), 170, 48, 126, 252),
)
ROW = 10
#: Cb and Cr in each of R, G and B, in 1/32, and R, G and B in each of Y, Cb and Cr, in 1/128
TO_RGB, FROM_RGB = (0, 45, -11, -23, 57, 0), (38, 75, 15, -21, -43, 64, 64, -54, -10)


def row(focal):
    """The row for a focal length in mm, 0 = not known."""
    return ROWS[sum(focal >= f for f in FROM)]


def tables():
    """The rows as the camera has them (pass and 0, two passes and 0, strength, half point, Low, High, 0), and the two matrices."""
    out = b""
    for glow, wide, strong, half, low, high in ROWS:
        assert all(0 < x < 32 for x in (glow, *wide)) and len(wide) == 2 and half
        out += struct.pack("10B", glow, 0, *wide, 0, strong, half, low, high, 0)
    assert PALE + PURE <= 255
    return {"MIST": out, "TO_RGB": struct.pack("6b", *TO_RGB), "FROM_RGB": struct.pack("9b", *FROM_RGB)}


def fields():
    """The numbers in the text of develop.s."""
    names = ("START", "GAIN", "PALE", "PURE", "VEIL", "TOE")
    return {"mist_" + n.lower(): globals()[n] for n in names} | {"mist_long": FROM[0], "mist_longer": FROM[1], "mist_row": ROW}
