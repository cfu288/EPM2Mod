"""Replay a live run's sample table (camera task 036) against a FrameReader, with the run's real frame bytes.

The run recorded every table read (table.csv: the 60 samples as each poll saw them, lagging addresses included) and
every frame the reader cut (frames.csv, frames.h264). This rebuilds the camera's video ring over time: at each
recorded poll, every frame whose number the poll showed is in RAM at its final address with its exact bytes, and the
byte after each frame keeps what was there before. Then it runs ``camwebcam.FrameReader`` poll by poll and compares
each frame it gives out with the exact frame.

The exact frames: a frame ends one byte before the next frame's start (500 of 500 frames with a final count in the
run), or at its final count, or, before a wrap, where the run's own reads show the bytes after it unchanged. Their
proof is that VideoToolbox decodes all of them (``exact.h264``, run.sh on a Mac).

Usage: uv run python replay_reader.py RUN_DIR [OUT_DIR]   (from a checkout's cli/, so epm2mod is the branch's)
Prints one JSON line with the counts and PASS or FAIL (exit 1: a cut long, not exact, repeated or out of order); with OUT_DIR, writes OUT_DIR/exact.h264 (the exact frames) and
OUT_DIR/reader.h264 (the frames the reader gave out), each as whole keyframe groups only.
"""

import collections
import csv
import json
import random
import struct
import sys
from pathlib import Path

from epm2mod import camwebcam as W
from epm2mod.cammovie import SAMPLE_CLASS, SAMPLE_SECOND, SAMPLE_SIZE, VIDEO_CAPACITY, VIDEO_SAMPLES

FAILED = False
FIRST = 0xA0300000  # where the fake samples lie
LOW, SPAN = 0xA5000000, 0x800000  # the fake RAM around the ring


def load(run: Path):  # type: ignore[no-untyped-def]
    """The polls (time, 60 rows), each number's samples as seen, and each cut (number, address, bytes)."""
    polls: dict[float, list[tuple[int, int, int, int]]] = collections.defaultdict(list)
    for r in csv.DictReader((run / "table.csv").open()):
        polls[float(r["t"])].append((int(r["number"]), int(r["start"]), int(r["count"]), int(r["final"])))
    raw = (run / "frames.h264").read_bytes()
    cuts, at = [], 0
    for r in csv.DictReader((run / "frames.csv").open()):
        size = int(r["bytes"])
        cuts.append((int(r["number"]), float(r["seen"]), raw[at : at + size]))
        at += size
    return polls, cuts


def exact_frames(polls, cuts):  # type: ignore[no-untyped-def]
    """Number -> (address, exact bytes) for every frame the run read whole, and how each end was found."""
    seen: dict[int, collections.Counter[int]] = collections.defaultdict(collections.Counter)
    count: dict[int, int] = {}
    for t in sorted(polls):
        for n, start, c, f in polls[t]:
            seen[n][start] += 1
            if f == 1 and c:
                count[n] = c
    # a frame's address is the one most reads showed: a sample's address can lag its number, and the next lap's
    # address can show before the next lap's number
    final = {n: c.most_common(1)[0][0] for n, c in seen.items()}
    ring = bytearray(SPAN)
    known = bytearray(SPAN)
    frames: dict[int, tuple[int, bytes]] = {}
    how = collections.Counter()
    for n, seen, data in cuts:
        start = {row[0]: row[1] for row in polls[seen]}[n]
        o = start - LOW
        if start == final.get(n) and data.startswith(W.AUD) and n + 1 in final:
            gap = final[n + 1] - start - 1
            if 0 < gap <= VIDEO_CAPACITY and gap <= len(data):
                frames[n], why = (start, data[:gap]), "next"
            elif n in count and count[n] <= len(data):
                frames[n], why = (start, data[: count[n]]), "count"
            else:  # before a wrap: the frame ends at the first 64 bytes unchanged since they were read
                same = lambda i: known[o + i] and ring[o + i] == data[i]  # noqa: E731
                end = next((b for b in range(0, len(data) - 63, 64) if all(same(b + k) for k in range(64))), len(data))
                while end < len(data) and end and same(end - 1):
                    end -= 1
                frames[n], why = ((start, data[:end]), "wrap") if end < len(data) else (None, "unknown")
                if frames[n] is None:
                    del frames[n]
            how[why] += 1
        ring[o : o + len(data)] = data
        known[o : o + len(data)] = b"\x01" * len(data)
    # frames the run did not read whole at their final address: a stand-in of the right length, to compare with none
    stand_in: dict[int, tuple[int, bytes]] = {}
    rng = random.Random(1)
    for n in sorted(final):
        if n not in frames and n + 1 in final:
            gap = final[n + 1] - final[n] - 1
            size = gap if 0 < gap <= VIDEO_CAPACITY else count.get(n, 80000)
            stand_in[n] = (final[n], W.AUD + rng.randbytes(size - len(W.AUD)).replace(b"\x00\x00", b"\x00\x01"))
    return frames, how, stand_in


def table_bytes(rows: list[tuple[int, int, int, int]]) -> bytes:
    """The 60 samples as the camera holds them, from one poll's rows."""
    out = bytearray(VIDEO_SAMPLES * SAMPLE_SIZE)
    for k, (n, start, c, f) in enumerate(rows):
        at = k * SAMPLE_SIZE
        struct.pack_into("<I", out, at, SAMPLE_CLASS)
        struct.pack_into("<I", out, at + 0x70, SAMPLE_SECOND)
        struct.pack_into("<I", out, at + 0x5C, VIDEO_CAPACITY)
        struct.pack_into("<II", out, at + 0x50, n, start)
        struct.pack_into("<II", out, at + 0x64, c, f)
    return bytes(out)


def replay(polls, frames, stand_in):  # type: ignore[no-untyped-def]
    """Run a FrameReader over the polls; return the frames it gave out and the reader."""
    rng = random.Random(36)
    ram = bytearray(rng.randbytes(SPAN))
    # an earlier recording's frames in the ring, so old delimiters lie where the new frames have not reached
    for n in sorted(frames)[-200:]:
        start, data = frames[n]
        ram[start - LOW : start - LOW + len(data)] = data
    state = {"table": b""}

    def peek(address: int, length: int) -> bytes:
        if FIRST <= address < FIRST + len(state["table"]):
            return state["table"][address - FIRST : address - FIRST + length]
        return bytes(ram[address - LOW : address - LOW + length])

    reader = W.FrameReader(peek, FIRST, lambda: 0.0)
    out, written = [], 0
    for t in sorted(polls):
        rows = polls[t]
        newest = max(n for n, *_ in rows)
        for n in range(written + 1, newest + 1):
            if n in frames or n in stand_in:
                start, data = frames[n] if n in frames else stand_in[n]
                ram[start - LOW : start - LOW + len(data)] = data
        written = max(written, newest)
        state["table"] = table_bytes(rows)
        out += reader.poll()
    return out, reader


def main() -> None:
    run = Path(sys.argv[1])
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    polls, cuts = load(run)
    frames, how, stand_in = exact_frames(polls, cuts)
    got, reader = replay(polls, frames, stand_in)
    numbers = [f.number for f in got]
    result = collections.Counter()
    for f in got:
        want = frames.get(f.number)
        if want is None:
            result["no exact frame to compare"] += 1
        elif f.data == want[1]:
            result["exact"] += 1
        elif f.data.startswith(want[1]):
            result["too long"] += 1
        elif want[1].startswith(f.data):
            result["too short"] += 1
        else:
            result["different"] += 1
    span = range(min(frames), max(frames))
    print(json.dumps({
        "exact frames": len(frames), "exact by": dict(how), "given out": len(got),
        "repeated": len(numbers) - len(set(numbers)), "in order": numbers == sorted(numbers),
        "not given out": sum(1 for n in span if n in frames and n not in set(numbers)),
        "cuts": dict(result), "reader": reader.cuts, "missed": reader.missed,
    }))
    bad = (
        reader.cuts["long"] or len(numbers) != len(set(numbers)) or numbers != sorted(numbers)
        or set(result) - {"exact", "no exact frame to compare"}
    )
    global FAILED
    FAILED = bool(bad)
    print("FAIL: a cut is long, not exact, repeated or out of order" if bad else "PASS: every cut exact, none long")
    if dest:
        # whole keyframe groups only, so a frame missing from the records cannot break the frames after it
        dest.mkdir(parents=True, exist_ok=True)
        given = {f.number: f.data for f in got if f.number in frames}
        for name, units in (("exact.h264", {n: d for n, (_, d) in frames.items()}), ("reader.h264", given)):
            groups, group = [], []
            for n in range(min(units), max(units) + 1):
                if n in units and keyframe(units[n]):
                    group = [units[n]]
                    groups.append(group)
                elif n in units and group:
                    group.append(units[n])
                else:
                    if groups and groups[-1] is group:
                        groups.pop()
                    group = []
            (dest / name).write_bytes(b"".join(b"".join(g) for g in groups))
            print(f"{name}: {len(groups)} keyframe groups, {sum(map(len, groups))} frames")


def keyframe(unit: bytes) -> bool:
    """True for an access unit with an IDR slice."""
    return any(unit[i + 3] & 0x1F == 5 for i in range(len(unit) - 3) if unit[i : i + 3] == b"\x00\x00\x01")


if __name__ == "__main__":
    main()
    sys.exit(1 if FAILED else 0)
