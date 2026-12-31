"""The pictures of the strip that the camera does not have: 21:9 and 65:24 in Olympus's box for a ratio, DATE over OFF or ON, and MIST over
OFF, LOW or HIGH.

A picture has one palette number for each pixel. Normal ones are gray, those of the selected value are green from line to line.
The format and the table of all pictures: experiments/2026-11-15-films-contiguous/scripts/pictures.py.
"""

import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFont

#: The camera finds a picture at TABLE + 4 x its number, without a limit. All 2,704 numbers of the table can be in use: screens name the empty
#: ones too, for pictures that other cameras have. Ours are behind it, so that no screen of Olympus asks for them: their words are
#: where the data of HOST was, the picture of our row Grain.
TABLE, RUN_TIME, HOST = 0x2CD024, 0xBFA26844, 0x446
FIRST = 0xF0D6
NAMES = ("21:9", "65:24", "DATE OFF", "DATE ON", "MIST OFF", "MIST LOW", "MIST HIGH")
#: each picture twice, for the normal and for the selected value
NORMAL, CHOSEN = (
    {name: at + k for k, name in enumerate(NAMES)}
    for at in (FIRST, FIRST + len(NAMES))
)
#: The widths of the lower word, for the normal and for the selected value
WIDE = {"OFF": (27, 36), "ON": (19, 25), "LOW": (30, 40), "HIGH": (34, 45)}
#: Two numbers with the same picture, each with its own copy of 41 KB. Both get the first copy. HOST's data and ours go into the second.
KEEP, SPARE = 0x3D2, 0x62C
BOXES, AUTO = (0x1DC, 0x1D7), (
    0x16F,
    0x170,
)  # Olympus's 16:9 and WB AUTO, normal and selected
CLEAR, SOFT, SHADOW, BLACK, DARK = 0, 18, 17, 16, 0x6C  # DARK = between black and green
SCALE = 8


def offset(pointer):
    """The block offset of a run-time pointer of the picture data."""
    return pointer - (0xBF759820 if pointer < 0xBFA4BE20 else 0xBF314220)


def record(data, number):
    """The record of a picture, and the block offset of its data."""
    at = offset(struct.unpack_from("<I", data, TABLE + 4 * number)[0])
    fields = struct.unpack_from("<4H4I", data, at)
    return fields, offset(fields[6])


def pixels(data, number):
    """The palette numbers of a picture."""
    fields, at = record(data, number)
    return decode(data[at : at + 4 + -(-fields[5] // 8) * 8])


def decode(raw):
    """The palette numbers of an encoded picture."""
    h, w = (raw[0] | (raw[1] & 15) << 8) + 1, (raw[1] >> 4 | raw[2] << 4) + 1
    assert raw[3] == 3
    out = []
    for at in range(4, len(raw), 8):
        value = struct.unpack_from("<Q", raw, at)[0]
        for k in range(6):
            token = value >> 10 * k & 1023
            out += [token >> 2] * ((token & 3) + 1)
    return np.array(out[: w * h], np.uint8).reshape(h, w)


def encode(image):
    """A picture in format 3: runs of 1 to 4 pixels, six in each 8 bytes."""
    h, w = image.shape
    flat, tokens, k = image.ravel().tolist(), [], 0
    while k < len(flat):
        n = 1
        while n < 4 and k + n < len(flat) and flat[k + n] == flat[k]:
            n += 1
        tokens.append(flat[k] << 2 | n - 1)
        k += n
    tokens += [0] * (-len(tokens) % 6)
    head = bytes(((h - 1) & 255, (h - 1) >> 8 | ((w - 1) & 15) << 4, (w - 1) >> 4, 3))
    return head + b"".join(
        struct.pack("<Q", sum(t << 10 * i for i, t in enumerate(tokens[k : k + 6])))
        for k in range(0, len(tokens), 6)
    )


def word(text, width, height, bold):
    """How much of each pixel the text covers, as large as asked for."""
    font = ImageFont.load_default(40 * SCALE)
    big = Image.new("L", (400 * SCALE, 80 * SCALE))
    ImageDraw.Draw(big).text(
        (20 * SCALE, 10 * SCALE), text, 255, font, stroke_width=bold
    )
    return (
        np.asarray(
            big.crop(big.getbbox()).resize((width, height), Image.Resampling.BOX)
        )
        / 255
    )


def gradient(image):
    """The green of each line."""
    out = []
    for line in image:
        greens = [
            v for v in line.tolist() if v > 100 and v not in (0x6C, 0x6D, 0x6E, 0x6F)
        ]
        out.append(
            max(set(greens), key=greens.count) if greens else out[-1] if out else 0x6A
        )
    return np.array(out, np.uint8)


def digits(text, high, digit, colon, gap, bold):
    """The text with a width for each digit and one for the colon, all as high as a digit."""
    font = ImageFont.load_default(40 * SCALE)
    parts = []
    for letter in text:
        big = Image.new("L", (80 * SCALE, 80 * SCALE))
        ImageDraw.Draw(big).text(
            (20 * SCALE, 10 * SCALE), letter, 255, font, stroke_width=bold
        )
        tall = Image.new("L", big.size)
        ImageDraw.Draw(tall).text(
            (20 * SCALE, 10 * SCALE), "0", 255, font, stroke_width=bold
        )
        (left, _, right, _), (start, top, end, bottom) = big.getbbox(), tall.getbbox()
        wide = (
            colon
            if letter == ":"
            else round(digit * min(1, (right - left) / (end - start)))
        )
        cell = big.crop((left, top, right, bottom)).resize(
            (wide, high), Image.Resampling.BOX
        )
        parts += [np.asarray(cell) / 255, np.zeros((high, gap))]
    return np.hstack(parts[:-1])


def ratio(data, text, chosen):
    """The text in Olympus's box, with the room to its sides that 16:9 has or more."""
    out = pixels(data, BOXES[chosen]).copy()
    x0, x1, y0, y1 = (6, 58, 9, 39) if chosen else (4, 45, 7, 30)
    ground = gradient(out)
    for y in range(y0, y1):
        out[y, x0:x1] = ground[y] if chosen else 4
    high, digit, colon, gap = (21, 9, 3, 1) if chosen else (15, 7, 2, 1)
    if len(text) == 4:
        digit, gap = digit + 1, gap + 1
    cover = digits(text, high, digit, colon, gap, 12)
    put(out, cover, (x0 + x1 - cover.shape[1]) // 2, (y0 + y1 - high) // 2, chosen)
    return out


def put(out, cover, x, y, chosen):
    """Black text on the box."""
    part = out[y : y + cover.shape[0], x : x + cover.shape[1]]
    for least, value in (
        ((0.2, DARK), (0.6, BLACK)) if chosen else ((0.2, 5), (0.45, 6), (0.7, BLACK))
    ):
        part[cover > least] = value


def grown(mask, by):
    """The mask and all pixels up to ``by`` away."""
    out = mask.copy()
    for dy in range(-by, by + 1):
        for dx in range(-by, by + 1):
            if dx * dx + dy * dy <= by * by + 1:
                out |= np.roll(mask, (dy, dx), (0, 1))
    return out


def words(data, text, chosen):
    """The first word over the second one, light with a black edge as in WB AUTO."""
    name, value = text.split()
    out = np.zeros_like(pixels(data, AUTO[chosen]))
    h, w = out.shape
    cover = np.zeros(out.shape)
    for line, y, (wide, high) in (
        ((name, 5, (50, 16)), (value, 27, (WIDE[value][1], 16)))
        if chosen
        else ((name, 4, (38, 12)), (value, 21, (WIDE[value][0], 12)))
    ):
        x = (w - wide) // 2
        cover[y : y + high, x : x + wide] = word(line, wide, high, 11)
    edge = grown(cover > 0.2, 2)
    out[np.roll(edge, (1, 1), (0, 1))] = SHADOW
    out[edge] = BLACK
    light = (
        np.repeat(gradient(pixels(data, AUTO[1]))[:, None], w, 1)
        if chosen
        else np.full(out.shape, 4, np.uint8)
    )
    for least, value in ((0.2, DARK),) if chosen else ((0.2, 6), (0.45, 5)):
        out[cover > least] = value
    out[cover > 0.6] = light[cover > 0.6]
    return out


def edits(data):
    """The changes of block 1: (offset, new bytes or (offset, size) of the bytes to copy, note)."""

    def at(number):
        """The block offset of the word in the record of a picture that says where its data is."""
        return offset(struct.unpack_from("<I", data, TABLE + 4 * number)[0]) + 16

    (kept, keep), (fields, spare), (host, old) = (
        record(data, k) for k in (KEEP, SPARE, HOST)
    )
    size = fields[5]
    assert (
        fields[:6] == kept[:6]
        and data[keep : keep + size] == data[spare : spare + size]
    )
    assert host[6] == RUN_TIME + 4 * FIRST and host[5] >= 4 * 2 * len(NAMES)
    check = pixels(data, BOXES[0])
    assert np.array_equal(decode(encode(check)), check)
    moved = host[5] + -host[5] % 4  # HOST's data comes first
    new, table = b"", []
    for chosen in (0, 1):
        for name in NAMES:
            image = (words if " " in name else ratio)(data, name, chosen)
            raw = encode(image)
            h, w = image.shape
            here = fields[6] + moved + len(new)
            new += raw + struct.pack("<4H4I", 14, w, h, 8, 0, len(raw), here, 0)
            table.append(here + len(raw))
    assert moved + len(new) <= size
    return [
        (at(SPARE), struct.pack("<I", kept[6]), "picture 0x%X -> the data of picture 0x%X, which is the same" % (SPARE, KEEP)),
        (spare, (old, moved), "in the place that this frees: the data of picture 0x%X" % HOST),
        (spare + moved, new, "behind it the new pictures: %s, and the same for the selected value" % ", ".join(NAMES)),
        (at(HOST), struct.pack("<I", fields[6]), "picture 0x%X -> its data in the new place" % HOST),
        (old, struct.pack("<%dI" % len(table), *table), "where that data was: the pointers of the new pictures, which are the numbers 0x%X to 0x%X" % (FIRST, FIRST + len(table) - 1)),
    ]  # fmt: skip
