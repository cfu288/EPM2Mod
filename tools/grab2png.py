"""grab2png.py PLANES PALETTES OUT [--video R,G,B]: a screen grab's two card files as PNG files.

PLANES is EPM2SnA.BIN (`file memdump` of 0xBE1F4200, 2,150,400 bytes: the two pages of each drawn plane) and PALETTES is
EPM2SnB.BIN (0x605AFAF4, 1,184 bytes). It writes OUT-p0.png and OUT-p1.png, one per page, over a flat color (--video,
default 176,176,176) in place of the picture behind the planes. epm2mod.camshot has the format.
"""

import sys
from pathlib import Path

from epm2mod import camshot


def page(planes, n):
    """The visible parts of page n of the three planes, as camshot.compose takes them."""
    if len(planes) != camshot.PLANES_SIZE:
        sys.exit(
            "the planes have %d bytes, not %d" % (len(planes), camshot.PLANES_SIZE)
        )
    starts = (
        at + n * size
        for at, size in zip(
            (0, 2 * camshot.P8, 2 * camshot.P8 + 2 * camshot.P4),
            (camshot.P8, camshot.P4, camshot.P4),
        )
    )
    return b"".join(
        planes[at : at + size] for at, (_, size) in zip(starts, camshot.VISIBLE)
    )


def main(argv):
    if len(argv) not in (3, 5) or (len(argv) == 5 and argv[3] != "--video"):
        sys.exit(__doc__)
    planes, palettes = Path(argv[0]).read_bytes(), Path(argv[1]).read_bytes()
    color = [int(v) for v in argv[4].split(",")] if len(argv) == 5 else camshot.GRAY
    for n in (0, 1):
        out = "%s-p%d.png" % (argv[2], n)
        camshot.image(camshot.compose(page(planes, n), palettes, color)).save(out)
        print(out)


if __name__ == "__main__":
    main(sys.argv[1:])
