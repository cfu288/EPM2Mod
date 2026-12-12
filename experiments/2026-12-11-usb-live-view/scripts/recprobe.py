"""recprobe.py OUT: start live view, confirm it runs, press the movie button, read the H.264 area, stop (usb-tools-1+).

One USB session, read-only except two key presses. It stops before any key press unless two reads of the video pages
0.5 s apart differ (live view running): on 2026-12-11 a movie button press on the USB screen froze the camera in a
recording at 00:00:00 until its battery came out. After the presses it reads the table words 0xA05B25A4 and
0xA05B256C and 4 MiB of the AV work area twice, 0.5 s apart, then presses the movie button again to stop.
Writes OUT/ring-a.bin and OUT/ring-b.bin; prints the start codes, NAL types and changed blocks.
"""

import struct
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from epm2mod import camlive, camshell

BASE, SIZE, BLOCK = 0xA52B2400, 4 * 1024 * 1024, 64 * 1024
MOVIE = "4617"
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


def eject() -> None:
    """Unmount the camera's card on macOS right before the session opens (macOS remounts it after each session)."""
    for volume in Path("/Volumes").glob("*/DCOLYMP"):
        subprocess.run(["diskutil", "unmount", str(volume.parent)], capture_output=True)


def press(shell: camshell.Session, key: str) -> None:
    """Press and release one key, as a hand press does."""
    for level in ("0", "1"):
        answer = shell.run(f"ui key skey {key} {level}")
        print(f"ui key skey {key} {level}: {answer.strip().splitlines()[-1] if answer.strip() else ''}")
        time.sleep(0.5)


eject()
session, close = camshell.open_camera()
try:
    live = camlive.LiveSession(session.wrap)
    print(camlive.start_shooting(live))
    running = False
    for _ in range(20):  # up to 10 s for live view to start
        time.sleep(0.5)
        a = live.peek(camlive.PAGES[0], 65536)
        time.sleep(0.5)
        b = live.peek(camlive.PAGES[0], 65536)
        if a != b:
            running = True
            break
    if not running:
        print("live view did not start: no key pressed")
        sys.exit(3)
    print("live view runs: pressing the movie button")
    press(session, MOVIE)
    time.sleep(2)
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
    press(session, MOVIE)
finally:
    close()
