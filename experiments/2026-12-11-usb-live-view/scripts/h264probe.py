"""h264probe.py OUT: read-only look for the H.264 movie stream while the camera records (build usb-tools-1 or later).

Reads the table words 0xA05B25A4 and 0xA05B256C (the AV work area's entry, HD-SOURCE.md), then 4 MiB from the
work area's start 0xA52B2400 twice, 0.5 s apart. Prints the words, the number of H.264 start codes and the NAL types
found in each read, and how many 64 KiB blocks changed between the reads. Writes both reads to OUT/ring-a.bin and
OUT/ring-b.bin for decoding on the computer.
"""

import struct
import sys
import time
from collections import Counter
from pathlib import Path

from epm2mod import camlive, camshell

BASE, SIZE, BLOCK = 0xA52B2400, 4 * 1024 * 1024, 64 * 1024
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)


def nals(data: bytes) -> Counter[int]:
    """Count the NAL unit types after each 00 00 01 start code."""
    found: Counter[int] = Counter()
    at = data.find(b"\x00\x00\x01")
    while at != -1 and at + 3 < len(data):
        found[data[at + 3] & 0x1F] += 1
        at = data.find(b"\x00\x00\x01", at + 3)
    return found


session, close = camshell.open_camera()
try:
    live = camlive.LiveSession(session.wrap)
    for word in (0xA05B25A4, 0xA05B256C):
        print(f"word 0x{word:08X} = 0x{struct.unpack('<I', live.peek(word, 4))[0]:08X}")
    reads = []
    for name in ("a", "b"):
        data = b"".join(live.peek(BASE + at, camlive.PEEK_MAX) for at in range(0, SIZE, camlive.PEEK_MAX))
        (out / f"ring-{name}.bin").write_bytes(data)
        reads.append(data)
        kinds = nals(data)
        print(f"read {name}: {sum(kinds.values())} start codes; NAL types {dict(sorted(kinds.items()))}")
        time.sleep(0.5)
    changed = sum(reads[0][i : i + BLOCK] != reads[1][i : i + BLOCK] for i in range(0, SIZE, BLOCK))
    print(f"{changed} of {SIZE // BLOCK} blocks of 64 KiB changed in 0.5 s")
finally:
    close()
