"""Count a live run's cuts against the camera's own frame boundaries (camera tasks 036 and 038).

A frame's true start is the address most of the run's table reads showed for its number; a frame that does not end
in a wrap ends one byte before the next frame's start. A cut is over-long when it holds more (036: every cut held
the byte after the frame), and repeated when its number came before. Frames that end in a wrap are counted apart:
only a decoder shows whether they are exact (run.sh's vtbench on OUT.h264).

Usage: uv run --no-project python check_live_cuts.py RUN_DIR [OUT.h264]
Prints one JSON line; with OUT.h264, writes the run's frames from the first keyframe on.
"""

import collections
import csv
import json
import sys
from pathlib import Path

CAPACITY = 0xBF440


def main() -> None:
    run = Path(sys.argv[1])
    seen: dict[int, collections.Counter[int]] = collections.defaultdict(collections.Counter)
    for r in csv.DictReader((run / "table.csv").open()):
        seen[int(r["number"])][int(r["start"])] += 1
    start = {n: c.most_common(1)[0][0] for n, c in seen.items()}
    raw = (run / "frames.h264").read_bytes()
    units, at = [], 0
    for r in csv.DictReader((run / "frames.csv").open()):
        units.append((int(r["number"]), raw[at : at + int(r["bytes"])]))
        at += int(r["bytes"])
    out = collections.Counter()
    numbers = [n for n, _ in units]
    for n, data in units:
        gap = start.get(n + 1, 0) - start.get(n, 0) - 1
        if n not in start or n + 1 not in start:
            out["no boundary known"] += 1
        elif not 0 < gap <= CAPACITY:
            out["before a wrap (decoder decides)"] += 1
        elif len(data) == gap:
            out["exact"] += 1
        elif len(data) > gap:
            out["over-long"] += 1
        else:
            out["short"] += 1
    result = {
        "frames": len(units),
        "repeated": len(numbers) - len(set(numbers)),
        "in order": numbers == sorted(numbers),
        "multi-frame units": sum(1 for _, d in units if d.count(b"\x00\x00\x00\x01\x09") > 1),
        **out,
    }
    report = run / "report.json"
    if report.exists():
        data = json.loads(report.read_text())
        result.update(cuts=data.get("cuts"), missed=data.get("missed"))
    print(json.dumps(result))
    if len(sys.argv) > 2:
        key = next(i for i, (_, d) in enumerate(units) if any(
            d[i + 3] & 0x1F == 5 for i in range(len(d) - 3) if d[i : i + 3] == b"\x00\x00\x01"))
        Path(sys.argv[2]).write_bytes(b"".join(d for _, d in units[key:]))


if __name__ == "__main__":
    main()
