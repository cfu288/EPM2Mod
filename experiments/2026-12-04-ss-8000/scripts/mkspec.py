#!/usr/bin/env python3
"""Write data/specs/ss-8000.json: the still shutter-speed limit 1/4000 s -> 1/8000 s in S and M.

    uv run python experiments/2026-12-04-ss-8000/scripts/mkspec.py

Four immediates 3072 (Tv 0x0C00 = 1/4000 s) become 3328 (Tv 0x0D00 = 1/8000 s). Each edit has the length of the
stock instruction; there is no new code and no hook. All four are in segment 1 (the exposure module is there).
Research code: see ../NOTES.md, "Design".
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
OLD, NEW = 3072, 3328
# address, opcode byte of `mov imm16,REG`, note
SITES = [
    (0x7E695474, 0x2C, "0x7E695444, the shutter range of exp_cal_still: `mov 3072,d0` is the fastest speed stored at "
     "result +36 for a still without flash; api_rec_Get_ShutterRange (0x7E688708) gives it to the step functions of "
     "setting 4 (0x7E7012D3, 0x7E701359), so it is the limit of the arrow pad in S and M. The flash branch "
     "(mode +16, X-Sync) and the movie branch (1/30 to 1/4000 s, 0x7E695455) are not changed"),
    (0x7E694532, 0x24, "0x7E6944D5, the Tv corner resolver of the program line (P, A, S, scenes): `mov 3072,a0` is the "
     "upper limit of clamp 0x7E6A8EA4 for every corner, also the user's shutter speed in S (mark 0x9B00). The P and "
     "A records hold 0x0C00 as a table value (0x7E7DB508), so P and A stay at 1/4000 s"),
    (0x7E694691, 0x24, "0x7E69464B, the manual path (M): `mov 3072,a0`, the upper limit of the user's shutter speed"),
    (0x7E6956B4, 0x2D, "0x7E695679, the limit before the time is made (called by 0x7E63642D of the still time chain): "
     "`mov 3072,d1` is the cap without flash. With flash the cap stays min(flash state, X-Sync)"),
]


def main():
    raw = open(os.path.join(ROOT, STOCK), "rb").read()
    b0 = oetool.parse(raw)[0][0]["payload"]
    ops = []
    for addr, opc, note in SITES:
        old = bytes([opc]) + struct.pack("<H", OLD)
        new = bytes([opc]) + struct.pack("<H", NEW)
        got = b0[addr - BASE:addr - BASE + 3]
        assert got == old, "stock bytes at %#X are %s, expected %s" % (addr, got.hex(), old.hex())
        ops.append({"type": "bytes", "block": 0, "offset": "%#x" % (addr - BASE), "expect": old.hex(),
                    "new": new.hex(), "_addr": "%#X" % addr, "_note": note})
    spec = {
        "name": "ss-8000",
        "description": "Candidate, not camera-tested: shutter speeds up to 1/8000 s (Tv 0x0D00) in S and M with the "
        "mechanical shutter. Four `mov 3072` immediates (1/4000 s) become 3328: the shutter range of exp_cal_still, "
        "the Tv clamp of the program line, the Tv clamp of the manual path, and the cap before the time in "
        "microseconds is made. The setting's value lists already end at 0x0D00 (0x7E849322, 0x7E849398, 0x7E8493E8). "
        "P and A keep 1/4000 s, flash sync, bulb and movie are not changed. 12 bytes in segment 1, no new code, no "
        "hook. See experiments/2026-12-04-ss-8000/NOTES.md.",
        "base": STOCK,
        "base_sha256": STOCK_SHA,
        "ops": ops,
    }
    out = os.path.join(ROOT, "data", "specs", "ss-8000.json")
    with open(out, "w") as fh:
        json.dump(spec, fh, indent=1)
        fh.write("\n")
    print("wrote", os.path.relpath(out, ROOT), len(ops), "ops,", 3 * len(ops), "bytes")


if __name__ == "__main__":
    main()
