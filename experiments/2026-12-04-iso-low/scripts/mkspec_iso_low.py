#!/usr/bin/env python3
"""Write data/specs/iso-low.json: ISO LOW (ISO 100) for stills, as the E-PL6 1.4 has it.

    uv run python experiments/2026-12-04-iso-low/scripts/mkspec_iso_low.py

Research code (NOTES.md in this folder). Every edit changes existing bytes of block 0, except one new list of 40
bytes and one new list of 672 bytes over dead debug strings in segment 1's data (0x7E7DF7EC-0x7E7DFAB4). Each edit asserts the stock bytes it replaces. No new code.

Sv is the firmware's ISO value, 256 * log2(ISO / 3.125): ISO 200 = 0x0600, ISO 100 = 0x0500.
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import oetool  # noqa: E402

BASE = 0x7E421020
STOCK = "firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN"
STOCK_SHA = "34d339ac3986ba8c10f494dbe2e4ae8f143ebf5bbfaa356e3ff9b7f40fc3e300"

# The ISO lists of the settings table (segment 1 data). Sv values, then the numbers the screens show
# (0 = Auto, 2 = the text LOW, else the ISO number).
SV_THIRD = [0, 0x500] + [0x600 + 256 * (i // 3) + (0, 0x55, 0xAA)[i % 3] for i in range(22)]   # Auto, LOW, 200 ... 25600
SV_FULL = [0, 0x500] + [0x600 + 256 * i for i in range(8)]                         # Auto, LOW, 200 ... 25600
NUM_THIRD = [0, 2, 200, 250, 320, 400, 500, 640, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000, 5000, 6400, 8000,
             10000, 12800, 16000, 20000, 25600]
NUM_FULL = [0, 2, 200, 400, 800, 1600, 3200, 6400, 12800, 25600]

SV_THIRD_AT = 0x7E849412     # the stock 1/3 EV list (23 values); the new one runs 2 bytes into the stock 1 EV list
SV_FULL_OLD = 0x7E849440     # the stock 1 EV list (9 values): no longer referenced
NUM_THIRD_AT = 0x7E83FB68    # the stock 1/3 EV numbers (23 words); the new list runs 4 bytes into the stock 1 EV numbers
NUM_FULL_OLD = 0x7E83FBC4    # the stock 1 EV numbers (9 words): its last 32 bytes take the new 1 EV Sv list
SV_FULL_AT = 0x7E83FBC8      # new 1 EV Sv list, 20 bytes, inside the old 1 EV numbers
NUM_FULL_AT = 0x7E7DF7EC     # new 1 EV numbers, 40 bytes, in the dead strings 0x7E7DF7EA-0x7E7DFD18 (segment 1 data)
MENU_ITEMS_OLD = 0x7F006B9C  # the stock picker items of the ISO list of Custom Menu E (23 items of 28 bytes)
MENU_ITEMS_AT = 0x7E7DF814   # the new 24 items, 672 bytes, in the same dead strings, up to 0x7E7DFAB4
MENU_DESC = 0x7F00BF4C       # list descriptor of list 6: {u16 6, u16 items, u32 0, u32 1, items address}
REC_THIRD, REC_FULL = 0x7E84A710, 0x7E84A724   # list records: {values, numbers, u16 bytes, u16 2, ...}


def u16(vals):
    return struct.pack("<%dH" % len(vals), *vals)


def u32(vals):
    return struct.pack("<%dI" % len(vals), *vals)


def main():
    raw = open(os.path.join(ROOT, STOCK), "rb").read()
    b0 = oetool.parse(raw)[0][0]["payload"]
    ops = []

    def op(addr, old_hex, new, note):
        old = bytes.fromhex(old_hex)
        got = b0[addr - BASE:addr - BASE + len(old)]
        assert got == old, "stock bytes at %#X are %s, expected %s" % (addr, got.hex(), old_hex)
        assert len(new) == len(old), hex(addr)
        ops.append({"type": "bytes", "block": 0, "offset": "%#X" % (addr - BASE), "expect": old.hex(), "new": new.hex(),
                    "_addr": "%#X" % addr, "_note": note})

    def stock(addr, n):
        return b0[addr - BASE:addr - BASE + n].hex()

    # --- the lists ---------------------------------------------------------------------------------------------
    assert SV_THIRD == [0, 0x500, 0x600, 0x655, 0x6AA, 0x700, 0x755, 0x7AA, 0x800, 0x855, 0x8AA, 0x900, 0x955, 0x9AA,
                        0xA00, 0xA55, 0xAAA, 0xB00, 0xB55, 0xBAA, 0xC00, 0xC55, 0xCAA, 0xD00]
    old_third = u16(SV_THIRD[:1] + SV_THIRD[2:]) + u16([0])            # 23 stock values + the 0 that starts the 1 EV list
    op(SV_THIRD_AT, old_third.hex(), u16(SV_THIRD),
       "ISO list, 1/3 EV steps: Auto, LOW (Sv 0x0500), 200 ... 25600 (24 values; E-PL6 1.4 0x7E84A26E). It grows by "
       "one value over the first word of the stock 1 EV list, which moves")
    old_num_third = u32(NUM_THIRD[:1] + NUM_THIRD[2:]) + u32([0])
    op(NUM_THIRD_AT, old_num_third.hex(), u32(NUM_THIRD),
       "the numbers shown for that list: 0 (Auto), 2 (the text LOW), 200 ... 25600 (E-PL6 0x7E8409BC). It grows by one "
       "word over the first word of the stock 1 EV numbers, which move")
    old_tail = u32(NUM_FULL[2:])[:20]
    assert old_tail == u32([200, 400, 800, 1600, 3200])
    op(SV_FULL_AT, old_tail.hex(), u16(SV_FULL),
       "ISO list, 1 EV steps: Auto, LOW, 200 ... 25600 (10 values; E-PL6 0x7E84A29E), in the bytes of the stock 1 EV "
       "numbers 200 ... 3200, which no record points to any more")
    op(NUM_FULL_AT, stock(NUM_FULL_AT, 40), u32(NUM_FULL),
       "the numbers shown for the 1 EV list: 0, 2, 200 ... 25600 (E-PL6 0x7E840A1C). 40 bytes over the first format "
       "strings of the exp debug printers (segment 1 data 0x7E7DF7EA-0x7E7DFD18), whose only readers "
       "data/specs/lss-core.json overwrites")
    op(REC_THIRD + 8, "2e00", u16([2 * len(SV_THIRD)]), "list record of the 1/3 EV list: 46 -> 48 bytes of values")
    op(REC_FULL, u32([SV_FULL_OLD, NUM_FULL_OLD]).hex() + "1200", u32([SV_FULL_AT, NUM_FULL_AT]) + u16([2 * len(SV_FULL)]),
       "list record of the 1 EV list: the new places of its values and numbers, 18 -> 20 bytes of values")

    # --- the ISO picker of the live control (segment 3 code): its own counts and number lists ---------------------
    op(0x7EE004B7, "8a09fcdefcf9007f", bytes.fromhex("8a0a") + bytes.fromhex("fcde") + u32([NUM_FULL_AT]),
       "ISO picker 0x7EE00464, ISO Step 1 EV: `mov 9,d2` -> 10 items, and its number list -> the list above (the "
       "E-PL6 has an equal copy in segment 3, 0x7F01112C)")
    op(0x7EE004C1, "8a17fcde20fa007f", bytes.fromhex("8a18") + bytes.fromhex("fcde") + u32([NUM_THIRD_AT]),
       "ISO picker, ISO Step 1/3 EV: `mov 23,d2` -> 24 items, and its number list -> the list above (E-PL6 0x7F011154)")

    # --- the ISO list of Custom Menu E (list 6): its 28-byte picker items, one per number ------------------------------
    # The page takes each row's text from the item whose value is the row's number. Stock has 23 items (Auto, 200 ...)
    # at 0x7F006B9C, with other lists before and after. The E-PL6 has 24 (0x7F0082B0), with LOW after Auto.
    old_items = b0[MENU_ITEMS_OLD - BASE:MENU_ITEMS_OLD - BASE + 23 * 28]
    auto = old_items[:28]
    assert struct.unpack("<BBHHHIIiII", auto) == (0, 2, 71, 0, 0, 0, 2000, 0, 0xC0, 0xC5), "the Auto item"
    low = auto[:2] + u16([1955]) + auto[4:16] + struct.pack("<i", 2) + auto[20:]   # text 1955 "LOW", value 2
    op(MENU_ITEMS_AT, stock(MENU_ITEMS_AT, 24 * 28), auto + low + old_items[28:],
       "picker items of the ISO list of Custom Menu E: Auto, LOW (text 1955, value 2), 200 ... 25600: the 23 stock "
       "items of 0x7F006B9C with the E-PL6's LOW item after Auto (E-PL6 0x7F0082B0). 672 bytes over dead format "
       "strings of the exp debug printers, after the 1 EV numbers")
    op(MENU_DESC, "06001700" + "00000000" + "01000000" + u32([MENU_ITEMS_OLD]).hex(),
       u16([6, 24]) + u32([0, 1, MENU_ITEMS_AT]),
       "list descriptor of list 6 (ISO): 23 -> 24 items, at the new place (E-PL6 0x7F00D67C)")

    # --- the floor of ISO 200 becomes ISO 100, where the E-PL6 has it so --------------------------------------------
    def floor(addr, old_hex, new_hex, note):
        op(addr, old_hex, bytes.fromhex(new_hex), note)

    floor(0x7E6944C1, "2d0006", "2d0005", "ISO corner resolver 0x7E694474 of the exposure program: the clamp of the ISO to "
          "0x0600...0x0D00 starts at 0x0500 (E-PL6 0x7E694CB0). The fallback Default at 0x7E69449E stays ISO 200")
    floor(0x7E695492, "fac80006", "fac80005", "ISO bracketing range 0x7E695483: the low frame's floor, cmp (E-PL6 0x7E695C81)")
    floor(0x7E695498, "2f0006", "2f0005", "the same floor, mov (E-PL6 0x7E695C87)")
    floor(0x7E69552C, "fac90006", "fac90005", "ISO bracketing range, the second floor at the end, cmp: the E-PL6 has "
          "removed this test; with 0x0500 it never fires, because the first floor is 0x0500")
    floor(0x7E695532, "2d0006", "2d0005", "the same second floor, mov")
    floor(0x7E6972D0, "faca0006", "faca0005", "exposure helper 0x7E697278: Sv floor, cmp (E-PL6 0x7E697AAB)")
    floor(0x7E6972E6, "fac90006", "fac90005", "the same helper, second cmp (E-PL6 0x7E697AC1)")
    floor(0x7E6972EC, "2c0006", "2c0005", "the same helper, mov (E-PL6 0x7E697AC7)")
    # Spot Hilight 0x7E6A3033 (-1536 -> -1792 in the E-PL6) and Spot Shadow 0x7E6A30E3 (1536 -> 1280) stay stock:
    # spot metering at the AF target (data/specs/spot-core-2.json) is camera-tested on the stock values.
    floor(0x7E7106DC, "fac80006", "fac80005", "still recording 0x7E7106B9: the floor of the low ISO-bracketing frame, cmp "
          "(E-PL6 0x7E710F94)")
    floor(0x7E7106E2, "2c0006", "2c0005", "the same floor, mov (E-PL6 0x7E710F9A)")
    floor(0x7E710828, "2c0006", "2c0005", "still recording 0x7E7107C9: the base ISO that the frame's ISO is compared "
          "with (E-PL6 0x7E7110E0)")
    floor(0x7E5D198B, "2d0006", "2d0005", "flash exposure 0x7E5D18FD: the ISO floor in d1 (the E-PL6 keeps 0x0500 in a2 "
          "for the same three uses, 0x7E5D1F09)")

    spec = {
        "name": "iso-low",
        "description": "ISO LOW (about ISO 100) for stills, as the E-PL6 1.4 has it: the ISO lists of both ISO Step "
                       "settings get the value Sv 0x0500 between Auto and 200, shown as LOW (text 1955, which the stock "
                       "label table already maps from the number 2); the live control's ISO picker gets the longer "
                       "lists; and the floor of ISO 200 becomes ISO 100 in the exposure program's ISO clamp, ISO "
                       "bracketing, flash exposure and the still pipeline's ISO terms, "
                       "at the 12 immediates where the E-PL6 differs from the E-PM2. Not taken from the E-PL6: the Spot Hilight and Spot Shadow "
                       "immediates (0x7E6A3033, 0x7E6A30E3); the "
                       "third ISO corner of 44 exposure program records (0x0600 -> 0x0500), with which ISO Auto falls "
                       "to LOW in very bright light; the fallback Default at 0x7E69449E; the LOW state of two "
                       "information displays (0x7ED9DF71, 0x7ED0C58C), so they show 100. The ISO list of Custom Menu E gets "
                       "the E-PL6's LOW item. 712 new bytes in segment 1's data "
                       "(0x7E7DF7EC-0x7E7DFAB4, dead debug strings); the rest edits existing bytes. Needs data/specs/lss-core.json, "
                       "which removes the only readers of those strings. See experiments/2026-12-04-iso-low/NOTES.md.",
        "base": STOCK,
        "base_sha256": STOCK_SHA,
        "ops": ops,
    }
    out = os.path.join(ROOT, "data", "specs", "iso-low.json")
    with open(out, "w") as f:
        json.dump(spec, f, indent=1)
        f.write("\n")
    print("wrote", os.path.relpath(out, ROOT), len(ops), "ops,", sum(len(o["new"]) // 2 for o in ops), "bytes")


if __name__ == "__main__":
    main()
