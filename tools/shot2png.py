"""shot2png.py DIR N OUT.png: one stop of a camera script that copies the whole screen to the card, as a full screenshot
(docs/dev/camera-scripts.md).

It reads DIR/EPM2SnA.BIN and B (the drawn planes and their palettes), and the picture behind them from E and F (the two
video pages and the display driver's state, which names the page that shows). Without E it takes the JPEG file that D
holds, which is the picture behind a menu. Without both, the back is a flat gray. The output's first line says which.
epm2mod.camshot has the format of A, B, E and F.
"""

import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from epm2mod import camshot
from grab2png import page

#: Where part F starts, and where part D holds the JPEG file.
PART_F, JPEG_AT = 0xA0505F40, 0xAC800


def shot(folder, n, out):
    def part(letter):
        path = Path(folder) / ("EPM2S%s%s.BIN" % (n, letter))
        return path.read_bytes() if path.exists() else b""

    back, says = camshot.GRAY, "a flat gray"
    if any(video := part("E")):
        at = camshot.SHOWN - PART_F
        shown = int.from_bytes(part("F")[at : at + 4], "little")
        page_n = camshot.PAGES.index(shown) if shown in camshot.PAGES else 0
        back = video[page_n * camshot.PAGE_SIZE :][: camshot.PAGE_VISIBLE]
        says = "video page %d" % page_n
    elif (at := (menu := part("D")).find(b"\xff\xd8\xff", JPEG_AT)) >= 0:
        back = np.asarray(
            Image.open(io.BytesIO(menu[at:]))
            .convert("RGB")
            .resize((camshot.W, camshot.H), Image.BILINEAR)
        )
        says = "the JPEG of part D"
    camshot.image(camshot.compose(page(part("A"), 0), part("B"), back)).save(out)
    print("%s\npicture: %s" % (out, says))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    shot(*sys.argv[1:])
