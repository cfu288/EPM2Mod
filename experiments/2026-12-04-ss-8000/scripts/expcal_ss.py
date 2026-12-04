#!/usr/bin/env python3
"""Run exp_cal_still (0x7E693D00) in the function harness on stock and on stock + data/specs/ss-8000.json.

    uv run python experiments/2026-12-04-ss-8000/scripts/expcal_ss.py > experiments/2026-12-04-ss-8000/results/expcal.txt

Uses the harness of experiments/2026-11-17-auto-iso-min-shutter/scripts/expcal.py (its stand-ins are listed there).
Prints for each row the result's Tv, Av, Sv and the shutter range (result +36 fastest, +38 slowest), which
api_rec_Get_ShutterRange gives to the arrow pad. Program codes: 3 P, 4 A, 5 S, 6 M.
"""
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "experiments", "2026-11-17-auto-iso-min-shutter", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "emulator"))
import expcal  # noqa: E402
import omemu  # noqa: E402
import patchblock  # noqa: E402

ROWS = [
    ("S, user 1/8000, bright", dict(mode=5, tv_set=0x0D00, bv=0x0A00)),
    ("S, user 1/6400, bright", dict(mode=5, tv_set=0x0CAA, bv=0x0A00)),
    ("S, user 1/4000, bright", dict(mode=5, tv_set=0x0C00, bv=0x0A00)),
    ("S, user 1/8000, dim", dict(mode=5, tv_set=0x0D00, bv=0x0300)),
    ("S, user 1/8000, flash on", dict(mode=5, tv_set=0x0D00, bv=0x0A00, stb_onoff=1, strobe=1)),
    ("M, user 1/8000 f/4 ISO 200", dict(mode=6, tv_set=0x0D00, sv_set=0x0600, bv=0x0A00)),
    ("M, user 1/4000 f/4 ISO 200", dict(mode=6, tv_set=0x0C00, sv_set=0x0600, bv=0x0A00)),
    ("M, user 1/8000, flash on", dict(mode=6, tv_set=0x0D00, sv_set=0x0600, bv=0x0A00, stb_onoff=1, strobe=1)),
    ("M, user BULB", dict(mode=6, tv_set=0x8000, sv_set=0x0600, bv=0x0A00)),
    ("P, very bright (BV 13)", dict(mode=3, bv=0x0D00)),
    ("A at f/4, very bright (BV 13)", dict(mode=4, bv=0x0D00)),
    ("A at f/4, ISO 1600, very bright", dict(mode=4, sv_set=0x0900, bv=0x0D00)),
]


def table(image, title):
    print("#", title)
    with omemu.Emu() as emu:
        emu.load(image)
        for name, row in ROWS:
            _, o = expcal.run(emu, row)
            hi, lo = struct.unpack_from("<2h", emu.read(expcal.STILL, 56), 36)
            print(f"{name:32s} Tv {o['tv'] & 0xFFFF:04x} {expcal.tv_str(o['tv']):>7}  Av {o['av'] & 0xFFFF:04x}  "
                  f"Sv {o['sv'] & 0xFFFF:04x}  over={o['over']}  range fastest {hi & 0xFFFF:04x} "
                  f"{expcal.tv_str(hi):>7} slowest {lo & 0xFFFF:04x}" + ("  ERR" if o["errs"] else ""))


def main():
    table(omemu.check_stock(), "stock 1.6")
    tmp = tempfile.NamedTemporaryFile(suffix=".block0.bin", dir="/dev/shm", delete=False).name
    try:
        open(tmp, "wb").write(patchblock.patched_block0([os.path.join(ROOT, "data/specs/ss-8000.json")])[1])
        table(tmp, "stock 1.6 + data/specs/ss-8000.json")
    finally:
        os.unlink(tmp)


if __name__ == "__main__":
    main()
