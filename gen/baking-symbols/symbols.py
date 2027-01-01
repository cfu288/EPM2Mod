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
        d.rounded_rectangle(at([(6, 15), (38, 28)]), 6 * SCALE, fill=255)
        d.ellipse(at([(8, 11), (36, 27)]), fill=255)
        for x in (15.5, 22, 28.5):
            line([(x - 1.5, 19.5), (x + 1.5, 15.7)], 1.8, 0)
        for x in (15, 22, 29):
            line(
                [
                    (x + 1.2 * math.sin((9 - y) / 7 * 2 * math.pi), y)
                    for y in np.arange(9, 1.9, -0.25)
                ],
                1.4,
            )
    else:
        # the round loaf, then the basket in front of the handlebar
        d.ellipse(at([(31, 2), (41, 14)]), fill=255)
        for x in (33.5, 37.5):
            line([(x, 6.3), (x + 1.4, 4.2)], 1.2, 0)
        d.rectangle(at([(27, 8), (44, 16)]), fill=0)
        d.rectangle(at([(30, 9), (42, 10.5)]), fill=255)
        d.polygon(at([(31, 10), (41, 10), (40, 14), (32, 14)]), fill=255)
        for x in (11.5, 32.5):
            d.ellipse(
                at([(x - 7.5, 15), (x + 7.5, 30)]),
                outline=255,
                width=round(1.8 * SCALE),
            )
        line([(11.5, 22.5), (17.7, 12.6), (29.2, 12.6), (22.5, 22.5), (11.5, 22.5)], 1.7)
        line([(22.5, 22.5), (16.7, 9)], 1.7)
        line([(13.7, 9), (19.7, 9)], 2.2)
        line([(32.5, 22.5), (27.7, 7.4), (24.5, 7.1)], 1.7)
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
