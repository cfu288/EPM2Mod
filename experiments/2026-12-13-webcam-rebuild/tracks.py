"""Camera probe for webcam-1 (RECORDING-END.md 6 and 7.4, P-T1): nolimit works, and where the muxer's sample tables
stand. macOS, USB mode MTP, webcam-1 flashed. No hands, peeks only besides the normal start and nolimit.

    uv run python experiments/2026-12-13-webcam-rebuild/tracks.py OUT.jsonl [SECONDS]

It starts a recording as the webcam does, sends nolimit once the frame count is 30 or more, and logs the answer
and the frame limit (expected 0x2001 and 7,158,278). Then it scans the movie heap for the two track objects (class
words 0x7F030DBC video, 0x7F030F04 audio) and logs, every 5 s for SECONDS (default 120), each track's capacity
(+396 samples, +400 chunks) and counts (+404, +408), the frame count and the battery.
"""

import json
import struct
import sys
import time
from pathlib import Path

from epm2mod import cammovie, camprim, camshell, macptp

ROOT = Path(__file__).resolve().parents[2]
CLASSES = {0x7F030DBC: "video", 0x7F030F04: "audio"}
out = Path(sys.argv[1]).open("w")
limit = float(sys.argv[2]) if len(sys.argv) > 2 else 120.0
allow = camshell.AllowList.load(json.loads((ROOT / "data/cam/allow.json").read_text()))
recorder = cammovie.open_recorder(lambda: macptp.open_mtp(allow), print)
link = recorder.link
began = time.monotonic()


def word(address):
    """One word through the layer-1 peek."""
    return struct.unpack("<I", camprim.peek(link, address, 4))[0]


def log(kind, **fields):
    """One JSON line with the time, also printed."""
    row = {"t": round(time.monotonic() - began, 2), "kind": kind, **fields}
    out.write(json.dumps(row) + "\n")
    out.flush()
    print(row, flush=True)


def spans():
    """The movie heap's blocks (cammovie.find_samples reads the same table), as uncached ranges."""
    words = struct.unpack("<449I", camprim.peek(link, cammovie.HEAP, 4 * 449))
    for k in range(64):
        first, last = words[1 + 7 * k + 5], words[1 + 7 * k + 6]
        if words[1 + 7 * k] and 0x60000000 <= first < 0x68000000:
            yield (first + 0x40000000) & ~3, (last + 0x40000004) & ~3


def scan():
    """Each track object found: class word at +0 and plausible counters at +396..+408."""
    found = {}
    for lo, hi in spans():
        for at in range(lo, hi, 0x200000):
            data = camprim.peek(link, at, min(0x200000, hi - at))
            for cls, name in CLASSES.items():
                i = data.find(struct.pack("<I", cls))
                while i >= 0:
                    if i % 4 == 0 and i + 412 <= len(data):
                        cap, chunks, n, c = struct.unpack_from("<4I", data, i + 396)
                        if 0 < cap < 10_000_000 and n <= cap and c <= chunks:
                            found.setdefault(name, at + i)
                    i = data.find(struct.pack("<I", cls), i + 4)
    return found


try:
    recorder.start()
    while word(cammovie.FRAMES) < 30:
        time.sleep(0.2)
    lifted = recorder.lift_limit()
    log("nolimit", taken=lifted, frame_limit=word(cammovie.FRAME_LIMIT), frames=word(cammovie.FRAMES))
    tracks = scan()
    log("tracks", **{k: hex(v) for k, v in tracks.items()})
    while time.monotonic() - began < limit:
        time.sleep(5.0)
        row = {"frames": word(cammovie.FRAMES), "frame_limit": word(cammovie.FRAME_LIMIT),
               "battery": int(camprim.pwr_level(link).split(":")[-1].strip(), 16)}
        for name, at in tracks.items():
            row[name] = struct.unpack("<4I", camprim.peek(link, at + 396, 16))
        log("poll", **row)
finally:
    try:
        skipped, after = recorder.finish()
        log("finished", skipped=skipped, switch_after=after)
    finally:
        recorder.close()
