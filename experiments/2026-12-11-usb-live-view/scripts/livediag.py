"""livediag.py OUT: read-only look at what the camera shows with the cable in (build usb-tools-1).

Prints the shown-page word 0xA0505F40 and writes both video pages, whatever the word says, as OUT/page0.png and
OUT/page1.png, so a black or missing live view can be told apart from a wrong page address.
"""

import struct
import sys
from pathlib import Path

from epm2mod import camlive, camshell

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
session, close = camshell.open_camera()
try:
    live = camlive.LiveSession(session.wrap)
    word = struct.unpack("<I", live.peek(camlive.SHOWN, 4))[0]
    print(f"shown-page word 0x{camlive.SHOWN:08X} = 0x{word:08X}")
    for n, page in enumerate(camlive.PAGES):
        raw = live.peek(page, camlive.FRAME_BYTES)
        rows = b"".join(raw[y * camlive.STRIDE : y * camlive.STRIDE + 2 * camlive.WIDTH] for y in range(camlive.HEIGHT))
        (out / f"page{n}.jpg").write_bytes(camlive.jpeg(rows))
        print(f"page {n} 0x{page:08X}: {sum(rows[::2]) / (len(rows) // 2):.1f} mean luma")
finally:
    close()
