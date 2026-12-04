#!/usr/bin/env python3
"""Run the still shutter's time chain in the function harness, on stock and on stock + data/specs/ss-8000.json.

    uv run python experiments/2026-12-04-ss-8000/scripts/time_chain.py > experiments/2026-12-04-ss-8000/results/time-chain.txt

Three stock functions run as they are:
  1. 0x7E695679(Tv, no flash record): the cap before the time is made;
  2. 0x7E69B34C(Tv): Tv -> microseconds;
  3. 0x7E513C93(request): the shutter driver's handler for a timed exposure, up to the entry of the timer
     writer 0x7E51018F. Stand-ins: the allocator 0x7E51470B (returns a buffer), the fill 0x7E500D73 (the buffer
     is zero already) and the timer writer itself, which only records the sequence it is given. So the hardware
     registers at 0x9A300000 are not written: the harness has no timing unit and no shutter.
The driver's parameter block (pointer at RAM 0x604F48C8) is a zero buffer with the offset OFFSET at +40 and the
lead time at +44; the offset of a real camera is calibration data and is not known (NOTES.md).
"""
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "emulator"))
import omemu  # noqa: E402
import patchblock  # noqa: E402
from omemu import DATA  # noqa: E402

REQ, SEQ, PRM = DATA, DATA + 0x100, DATA + 0x200
TVS = (0x0B00, 0x0BAA, 0x0C00, 0x0C55, 0x0CAA, 0x0D00, 0x0E00)


def s32(v):
    return v - (1 << 32) if v & (1 << 31) else v


def handler(emu, us, offset, lead=0):
    emu.write(REQ, struct.pack("<IB", us, 0) + bytes(59))
    emu.write(SEQ, bytes(72))
    emu.write(PRM, bytes(40) + struct.pack("<ih", offset, lead) + bytes(78))
    emu.write(0x604F48C8, struct.pack("<I", PRM))
    seen = {}

    def writer(e, g):
        seen["seq"] = e.read(g["a0"], 72)
        return {}

    stubs = {0x7E51470B: lambda e, g: {"a0": SEQ}, 0x7E500D73: lambda e, g: {}, 0x7E51018F: writer}
    emu.call(0x7E513C93, {"a0": REQ}, stubs=stubs, frame=(0, 0), trace=False)
    q = seen["seq"]
    n, word = q[8], struct.unpack_from("<I", q, 12)[0]
    t = struct.unpack_from("<2i", q, 16)
    return f"steps {n} output word {word:#04x} times {t[0]}, {t[1]} us step codes {q[51]},{q[52]}"


def table(image, title):
    print("#", title)
    with omemu.Emu() as emu:
        emu.load(image)
        for tv in TVS:
            cap = emu.call(0x7E695679, {"d0": tv, "a0": 0}, stubs={0x7E426D4B: lambda e, g: {"d0": 0}}, trace=False)
            cap = cap["regs"]["d0"] & 0xFFFF
            us = emu.call(0x7E69B34C, {"d0": cap}, trace=False)["regs"]["d0"]
            print(f"Tv {tv:04x} -> cap {cap:04x} -> {us} us")
            for off in (0, -100, -122, -200, 100):
                print(f"    offset {off:5d}: delay {us + off:5d}: {handler(emu, us, off)}")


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
