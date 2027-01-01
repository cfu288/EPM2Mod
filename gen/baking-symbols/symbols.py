"""The two symbols of the box in RAW Data Edit, a loaf and a bicycle with bread, as the letter font stores a letter.

A letter is 32 pixels high. Each pixel has one of four levels: 0 is clear and 3 is solid. The data is a header and then runs:
the level in the upper 2 bits of a byte, and the length less 1 in the lower 6 (V, read from the letters of the font).
"""

import math

import numpy as np
from PIL import Image, ImageDraw

WIDTH, HEIGHT = 44, 32
SCALE = 16


def drawing(name):
    """The levels of the pixels of a symbol, drawn large and made small."""
    big = Image.new("L", (WIDTH * SCALE, HEIGHT * SCALE))
    d = ImageDraw.Draw(big)

    def at(points):
        return [(x * SCALE, y * SCALE) for x, y in points]

    def line(points, width, level=255):
        d.line(at(points), fill=level, width=round(width * SCALE), joint="curve")
        for x, y in points[:: len(points) - 1]:
            r = width / 2
            d.ellipse(at([(x - r, y - r), (x + r, y + r)]), fill=level)

    if name == "loaf":
        d.rounded_rectangle(at([(3, 14), (41, 28)]), 6 * SCALE, fill=255)
        d.ellipse(at([(5, 10), (39, 27)]), fill=255)
        for x in (13, 22, 31):
            line([(x - 2.5, 18.5), (x + 2.5, 13.5)], 2, 0)
            line(
                [
                    (x + 1.2 * math.sin(s / 7 * 2 * math.pi), 8 - s)
                    for s in np.arange(0, 7.1, 0.25)
                ],
                1.4,
            )
    else:
        for x in (10, 32):
            d.ellipse(
                at([(x - 7.5, 13), (x + 7.5, 28)]),
                outline=255,
                width=round(1.8 * SCALE),
            )
        line([(10, 20.5), (16, 11), (27.5, 11), (20.5, 20.5), (10, 20.5)], 1.8)
        line([(20.5, 20.5), (15, 8)], 1.8)
        line([(12, 8), (18, 8)], 2.2)
        line([(32, 20.5), (27, 7.5), (24, 7.5)], 1.8)
        d.polygon(at([(29, 8.6), (43.5, 8.6), (42, 14), (30.5, 14)]), fill=255)
        for x in (30.9, 36.7):
            line([(x, 6), (x + 3.8, 2.6)], 3)
        line([(29, 7.9), (43.5, 7.9)], 0.9, 0)
    small = np.asarray(big.resize((WIDTH, HEIGHT), Image.Resampling.BOX))
    return np.rint(small / 85).astype(np.uint8)


def encode(image):
    """A symbol as the font stores a letter: 4 bytes of header, then runs that end with the line."""
    h, w = image.shape
    out = bytearray(((h - 1) & 255, (h - 1) >> 8 | ((w - 1) & 15) << 4, (w - 1) >> 4, 9))
    for row in image.tolist():
        x = 0
        while x < w:
            n = x
            while n < w and row[n] == row[x]:
                n += 1
            out.append(row[x] << 6 | n - x - 1)
            x = n
    return bytes(out + b"\0" * (-len(out) % 4))


def decode(raw):
    """The levels of the pixels of an encoded letter."""
    h, w = (raw[0] | (raw[1] & 15) << 8) + 1, (raw[1] >> 4 | raw[2] << 4) + 1
    assert raw[3] == 9
    out, at = [], 4
    while len(out) < w * h:
        out += [raw[at] >> 6] * ((raw[at] & 63) + 1)
        at += 1
    return np.array(out[: w * h], np.uint8).reshape(h, w)
