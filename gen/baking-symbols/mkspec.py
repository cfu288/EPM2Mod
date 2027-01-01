"""Write data/specs/baking-symbols.json and data/builds/next-release-4.json: a loaf before "Baking", and a bicycle with bread before
"Out for delivery".

    uv run python gen/baking-symbols/mkspec.py

Each menu language has a letter font of its own. The font of English has no letter at U+0080 and U+0081, and no text has them.
The symbols become these two letters, so the box draws them as it draws the words. Everything is in block 1: no code changes.
Addresses and evidence: experiments/2027-01-01-baking-message/NOTES.md, section 7.
"""

import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
for _p in ("gen/lss-menu", "gen/raw-edit-colors", "gen"):
    sys.path.insert(0, os.path.join(ROOT, _p))
import common as C  # noqa: E402
import icons  # noqa: E402
import symbols  # noqa: E402
from blob import BLOCK1_LOAD, Blob  # noqa: E402

NAME, BASE_BUILD, BUILD, LABEL = "baking-symbols", "baking-1", "next-release-4", "2027.04.21"
#: Text number: (its letter, the symbol, the words)
MESSAGES = {1386: (0x80, "loaf", "Baking"), 1421: (0x81, "bicycle", "Out for delivery")}
#: The entries of block 1 with the texts and the font of English, and where the camera loads a font
ENGLISH, FONT, FONT_RUN = 8, 42, 0xBFEC5020
#: In the font: the letters U+0000 to U+00FF, 8 bytes each: {u16 width, u16 height, u32 address of the data}
LETTERS = 0x27D4


def main():
    """Write the spec and the build description."""
    with open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")) as fh:
        desc = json.load(fh)
    (_, stock), (_, b1) = C.image([]), C.image(desc["specs"])
    blob = Blob(stock, ENGLISH)
    assert blob.code == "enu"
    font = struct.unpack_from("<I", stock, 16 * FONT)[0] - BLOCK1_LOAD
    width, height, a = struct.unpack_from("<HHI", stock, font + LETTERS + 8 * ord("B"))
    letter = symbols.decode(stock[font + a - FONT_RUN :][:1024])
    assert letter.shape == (height, width) == (symbols.HEIGHT, 14), "not the letter B"
    for tid in range(1970):
        assert not {"\x80", "\x81"} & set(blob.text(tid)), tid

    # behind the pictures of raw-edit-colors, in the second copy of a picture that it freed
    fields, spare = icons.record(stock, icons.SPARE)
    end = spare + fields[5]
    at = spare + max(k for k in range(fields[5]) if stock[spare + k] != b1[spare + k]) + 1
    at += -(fields[6] + at - spare) % 4
    ops = []
    for tid, (char, name, words) in MESSAGES.items():
        image = symbols.drawing(name)
        raw = symbols.encode(image)
        assert (symbols.decode(raw) == image).all() and at + len(raw) <= end
        cell = font + LETTERS + 8 * char
        assert b1[cell : cell + 8] == bytes(8)
        ops += [
            {"type": "hashed-bytes", "block": 1, "offset": "0x%X" % at, "size": len(raw),
             "expect_sha256": hashlib.sha256(b1[at : at + len(raw)]).hexdigest(), "new": raw.hex(),
             "_note": "behind the pictures of raw-edit-colors: the %s, %d x %d pixels" % (name, *image.shape[::-1])},
            {"type": "bytes", "block": 1, "offset": "0x%X" % cell, "expect": bytes(8).hex(),
             "new": struct.pack("<HHI", *image.shape[::-1], fields[6] + at - spare).hex(),
             "_note": "the font of English: the empty letter U+%04X -> the %s" % (char, name)},
        ]  # fmt: skip
        at += len(raw)
        text = "%c %s" % (char, words)
        assert len(text) <= len(blob.text(tid)) and Blob(b1, ENGLISH).text(tid) == words
        off = blob.offset(tid)
        new = text.encode("utf-16-le") + b"\0\0"
        ops.append(
            {"type": "bytes", "block": 1, "offset": "0x%X" % off, "expect": b1[off : off + len(new)].hex(), "new": new.hex(),
             "_note": "English text %d: %r -> the %s, then the same words" % (tid, words, name)}
        )  # fmt: skip
    print("pictures: %d B left behind them" % (end - at))
    C.spec(
        NAME,
        "Two symbols in the box of RAW Data Edit, with English as the menu language: a loaf before \"Baking\" and a bicycle with bread "
        "before \"Out for delivery\". They are two letters, U+0080 and U+0081, that the letter font of English did not have. Only block 1 "
        "changes. Needs the specs of data/builds/%s.json before it. experiments/2027-01-01-baking-message/NOTES.md, section 7." % BASE_BUILD,
        ops,
    )  # fmt: skip
    desc["specs"].append("data/specs/%s.json" % NAME)
    desc["what"] = desc["what"].replace(desc["label"], LABEL) + (
        "; a loaf and a bicycle before the two messages in RAW Data Edit (data/specs/%s.json)"
        % NAME
    )
    desc["label"] = LABEL
    C.write_build(BUILD, desc)


if __name__ == "__main__":
    main()
