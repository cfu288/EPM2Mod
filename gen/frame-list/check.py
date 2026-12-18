"""Run frame-list's F_LIST in the function emulator as the Video Encode handler calls it, frame after frame, as in a
movie. Exit status 0 when every call does the leaf's stores, returns 0 with the stack balanced and the handler's
other registers kept, and the list holds each frame as the webcam reader (``cammovie.read_frame_list``) reads it.

    uv run python gen/frame-list/check.py

The boot lab records no movie (emulator/om-emu/docs/e101-boot-spec.md), so the frames are made here: 100 frames of a
ring that wraps, sizes and offsets of each kind, numbers that wrap at 65,536, and RAM that holds the fill and a
stray count at the start (the count must start at 0). The call site's displacement is checked against F_LIST in the built image.
"""

import json
import os
import random
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen"))
sys.path.insert(0, os.path.join(ROOT, "emulator"))
import common as C  # noqa: E402
import omemu  # noqa: E402
from epm2mod import cammovie as M  # noqa: E402

SITE, CODE, LIST_U = 0x7EEA8CAD, 0x7EE3CE00, 0xBE4F7200
SAMPLE = 0x602E0000                       # a sample in the framework heap (cached view)
RING, RING_SIZE = 0xA5400000, 0x2B0000    # the encoder's buffer (uncached view, as the camera's samples hold it)


def main():
    """Call F_LIST once a frame; print each failure and a summary."""
    desc = json.load(open(os.path.join(ROOT, "data", "builds", "usb-lcd-frames.json")))
    blk, _ = C.image(desc["specs"])
    site = blk[SITE - C.BASE:SITE - C.BASE + 7]
    fails = []
    if site[0] != 0xDD or (SITE + struct.unpack("<i", site[1:5])[0]) & 0xFFFFFFFF != CODE or site[5:] != b"\0\0":
        fails.append("the call site 0x%08X does not call F_LIST,[],0: %s" % (SITE, site.hex()))
    rng = random.Random(7)
    frames, at, count0 = [], 0, 0  # the first frame starts the count at 0
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "block0.bin")
        open(path, "wb").write(blk)
        with omemu.Emu() as emu:
            emu.load(path)
            emu.write(LIST_U, struct.pack("<II", 0x5A5A5A5A, 0x5A5A6303))  # RAM's fill and a count: no list yet
            if M.read_frame_list(emu.read) is not None:
                fails.append("a list before the first frame")
            for k in range(100):
                size = rng.choice([900, 30000, 48195, 180000])
                offset = rng.choice([0, 0, 2, 64])
                if at + offset + size + 1 > RING_SIZE:
                    at = 0                     # the encoder wraps to the ring's start
                number = (65520 + k) % 65536
                sample = bytearray(0xF4)
                struct.pack_into("<I", sample, 24, 3003 * (k + 1))
                struct.pack_into("<I", sample, 80, number)
                struct.pack_into("<I", sample, 88, RING + at)
                struct.pack_into("<III", sample, 96, 0xEEEEEEEE, 0xEEEEEEEE, 0)
                emu.write(SAMPLE, sample)
                regs = {"d0": offset, "d1": size, "a0": SAMPLE, "d2": 0x22222222, "d3": 0x33333333,
                        "a3": 0xA3A3A3A3}
                try:
                    r = emu.call(CODE, regs, frame=(0, 0))
                except omemu.EmuError as e:
                    fails.append("frame %d: %s" % (k, e))
                    break
                got = r["regs"]
                stored = struct.unpack("<III", emu.read(SAMPLE + 96, 12))
                if stored != (offset, size, 1):
                    fails.append("frame %d: sample +96/+100/+104 %s, want %s" % (k, stored, (offset, size, 1)))
                if got["d0"] != 0 or any(got[r_] != regs[r_] for r_ in ("d2", "d3", "a3")):
                    fails.append("frame %d: d0 %#x, d2 d3 a3 %#x %#x %#x" % (k, got["d0"], got["d2"], got["d3"],
                                                                         got["a3"]))
                frames.append((number, RING + at + offset, size, 3003 * (k + 1)))
                at += offset + size + 1
                raw = emu.read(LIST_U, 8 + 16 * M.FRAME_LIST_ENTRIES)
                magic, count = struct.unpack_from("<II", raw)
                slot = 8 + 16 * ((count0 + k) % M.FRAME_LIST_ENTRIES)
                entry = struct.unpack_from("<IIII", raw, slot)
                want = (frames[-1][1], size, 3003 * (k + 1), number)
                if magic != M.FRAME_LIST_MAGIC or count != count0 + k + 1 or entry != want:
                    fails.append("frame %d: magic %#x count %#x entry %s, want count %#x entry %s"
                                 % (k, magic, count, entry, count0 + k + 1, want))
                listed = (M.read_frame_list(emu.read, since=count0) or (0, {}))[1]
                newest = {n: (a, s) for n, a, s, _ in frames[-(M.FRAME_LIST_ENTRIES - 1):]}
                if listed != newest:
                    fails.append("frame %d: the reader reads %d entries, want the newest %d"
                                 % (k, len(listed), len(newest)))
    for line in fails:
        print("FAIL", line)
    print("%s %d frames, %d failures (the list wrapped %d times)"
          % ("FAIL" if fails else "PASS", len(frames), len(fails), len(frames) // M.FRAME_LIST_ENTRIES))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
