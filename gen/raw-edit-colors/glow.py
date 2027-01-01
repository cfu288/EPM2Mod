"""The numbers of the edit Mist, for GLOW in develop.s and for its Python copy (mist.py in
experiments/2026-12-31-raw-edit-aspect-date/scripts). Change them here only, then run mkspec.py.

They are fitted to five pairs of photos with and without a Black Pro-Mist 1/4, which is High (the last section of
experiments/2026-12-31-raw-edit-aspect-date/NOTES.md). The numbers for longer lenses are not measured.
"""

import struct

#: The photo's weight of 256 at Low and High. The layer has the rest. High is the filter 1/4, Low is half of it.
LOW, FULL = 213, 171
#: The layer is BLUR / 256 of the blurred photo and a part of the mean of the whole photo: (MEAN + BRIGHT * mean / 128) / 256. A bright scene gets more haze.
BLUR, MEAN, BRIGHT = 136, 65, 75
#: The color of the layer, which keeps the photo as colorful as it is (the real filter fades colors by 15 to 25 % in daylight): PLACE / 256 of the
#: place itself and AROUND / 256 of the blurred photo. Beside a light in the dark COLOR / 256 more of that for each step that the place is darker than
#: its surroundings, or the surroundings darker than DARK, whichever is less: the halo has the color of its lamp.
PLACE, AROUND, DARK, COLOR = 150, 105, 96, 10
#: From the brightness KEEP on, the brightness of the layer is more and more that of the photo, 1 / 128 for each step, so white stays white.
KEEP = 80
#: The focal length in mm from which the second and the third row are used. A lens that gives none has the first row.
FROM = (40, 85)
#: How much of the next pixel the smoothing pass takes, in 1/32, for each range of focal lengths
ROWS = (9, 6, 4)
ROW = 2


def row(focal):
    """The smoothing for a focal length in mm, 0 = not known."""
    return ROWS[sum(focal >= f for f in FROM)]


def tables():
    """The rows as the camera has them: the pass and a 0."""
    assert all(0 < r < 32 for r in ROWS) and 128 <= FULL < LOW < 256
    return {"MIST": b"".join(struct.pack("2B", r, 0) for r in ROWS)}


def fields():
    """The numbers in the text of develop.s."""
    names = ("LOW", "FULL", "BLUR", "MEAN", "BRIGHT", "PLACE", "AROUND", "DARK", "COLOR", "KEEP")
    return {"mist_" + n.lower(): globals()[n] for n in names} | {"mist_long": FROM[0], "mist_longer": FROM[1], "mist_row": ROW}
