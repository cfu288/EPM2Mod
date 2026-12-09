"""grab2png.py PLANES PALETTES OUT [--video R,G,B]: a screen grab's two card files as PNG files. Research code.

PLANES is EPM2SnA.BIN (`file memdump` of 0xBE1F4200, 2,150,400 bytes: page 0 and 1 of the 8-bit plane, 896 x 600
bytes each; then page 0 and 1 of the shade plane and of the frame plane, 4 bits a pixel, 448 x 600 bytes each).
PALETTES is EPM2SnB.BIN (0x605AFAF4, 1,184 bytes: the 8-bit plane's 128 palette words at 0, the shade plane's 16 at
512). It writes OUT-p0.png and OUT-p1.png, one per page: a dump does not hold which page the display shows.
The picture is composed as the emulator composes its screenshots (emulator/om-emu/emu/src/boot/e101screen.mjs):
720 x 480, the planes over a flat color (--video, default 176,176,176) in place of the video plane, which a dump
of these ranges does not hold. A palette word is A << 24 | Cr << 16 | Cb << 8 | Y, A 0 to 15.
shortcut: the frame plane's palette is in no RAM copy. Its index 7 is transparent (the firmware clears the plane
with it); a pixel of another index is drawn magenta and counted. Give it its palette when a screen that draws
frames (live view) is grabbed.
"""

import struct
import sys
import zlib

W, H, ROWS = 720, 480, 600
P8, P4 = 896 * ROWS, 448 * ROWS


def colors(words):
    out = []
    for v in words:
        a, cr, cb, y = (v >> 24) & 15, ((v >> 16) & 255) - 128, ((v >> 8) & 255) - 128, v & 255
        rgb = (y + 1.402 * cr, y - 0.344 * cb - 0.714 * cr, y + 1.772 * cb)
        out.append(([min(255, max(0, int(c))) for c in rgb], a / 15))
    return out


def page(planes, pal8, pal4b, n, video):
    # video: one color, or (shot2png.py) the picture behind, a list of W * H pixels
    rgb = [list(px) for px in video] if len(video) == W * H else [list(video) for _ in range(W * H)]
    frames = 0
    p4a, p4b, p8 = (2 * P8 + 2 * P4 + n * P4, 2 * P8 + n * P4, n * P8)
    for y in range(H):
        for x in range(W):
            nib = planes[p4a + y * 448 + (x >> 1)]
            if (nib >> 4 if x & 1 else nib & 15) != 7:
                frames += 1
                rgb[y * W + x] = [255, 0, 255]
            nib = planes[p4b + y * 448 + (x >> 1)]
            for c, a in (pal4b[nib >> 4 if x & 1 else nib & 15], pal8[planes[p8 + y * 896 + x] & 127]):
                if a:
                    px = rgb[y * W + x]
                    rgb[y * W + x] = [int(px[i] * (1 - a) + c[i] * a) for i in range(3)]
    return rgb, frames


def png(rgb):
    raw = b"".join(b"\0" + bytes(v for px in rgb[y * W:(y + 1) * W] for v in px) for y in range(H))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))  # noqa: E731
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def main(argv):
    if len(argv) not in (3, 5) or (len(argv) == 5 and argv[3] != "--video"):
        sys.exit(__doc__)
    planes, pals = open(argv[0], "rb").read(), open(argv[1], "rb").read()
    if len(planes) != 2 * P8 + 4 * P4 or len(pals) < 576:
        sys.exit("grab2png: %s has %d bytes (2150400 expected) or %s has %d (1184 expected)" % (argv[0], len(planes), argv[1], len(pals)))
    video = [int(v) for v in argv[4].split(",")] if len(argv) == 5 else [176, 176, 176]
    pal8, pal4b = colors(struct.unpack_from("<128I", pals, 0)), colors(struct.unpack_from("<16I", pals, 512))
    for n in (0, 1):
        rgb, frames = page(planes, pal8, pal4b, n, video)
        with open("%s-p%d.png" % (argv[2], n), "wb") as fh:
            fh.write(png(rgb))
        print("%s-p%d.png%s" % (argv[2], n, " (%d frame-plane pixels drawn magenta)" % frames if frames else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
