"""Camera probe P1 (RECORDING-END.md): what ends a writes-off recording. macOS, USB mode MTP, usb-tools-6. No hands.

    uv run python experiments/2026-12-13-webcam-rebuild/recend.py OUT.jsonl [SECONDS]

It starts one recording as the webcam does (live 0x101, the movie key), with no planned restart, then only peeks:
every 5 s it logs the recorder's byte total, frame count and frame limit, MOV_TASK's state, the card-write switch
and the GUI state, until the camera ends the recording itself or SECONDS (default 1800) pass. At the end it reads
the stop words, ends the session as the webcam does, and prints the byte total against 2^31. Each poll also logs
the battery level (`pwr level`); the probe stops at once when the battery is below BATTERY_MIN at the start, because
a run that ends with an empty battery tells nothing (camera 2026-12-13: a run ended at 453 s in GUI state 0x2004).
"""

import json
import struct
import sys
import time
from pathlib import Path

from epm2mod import cammovie, camprim, camrecipes, camshell, macptp

ROOT = Path(__file__).resolve().parents[2]
WORDS = {
    "bytes": 0xA05B1ED4,  # stream_write's byte total, skipped writes included (RECORDING-END.md row C)
    "frames": 0xA05B1D7C,
    "frame_limit": 0xA05B1D44,
    "mov_task_state": 0xA05B03D0,
    "mov_task_function": 0xA05B03CC,
    "write_switch": 0xBF0EB7FC,
}
STOP = {
    "movrec_function": 0xA05B1F48,
    "movrec_state": 0xA05B1F4C,
    "stop_cause": 0xA02ADFF4,  # byte 0: 3 error, 4 buffer overflow, 5 time limit
    "avsca_stop_word": 0xA0730810,
}

#: The battery level (%) the probe needs at the start: about 30 min of recording with the cable in (I: several
#: long runs emptied a charged battery on 2026-12-13).
BATTERY_MIN = 80
out = Path(sys.argv[1]).open("w")
limit = float(sys.argv[2]) if len(sys.argv) > 2 else 1800.0
allow = camshell.AllowList.load(json.loads((ROOT / "data/cam/allow.json").read_text()))
recorder = cammovie.open_recorder(lambda: macptp.open_mtp(allow), print)
link = recorder.link


def words(table):
    """Each word of ``table``, by name, through the layer-1 peek."""
    return {name: struct.unpack("<I", camprim.peek(link, a, 4))[0] for name, a in table.items()}


def battery():
    """The battery: level in % and the raw voltage vbat16 (``camrecipes.read_battery``)."""
    return camrecipes.read_battery(recorder.cam)


def log(kind, **fields):
    """One JSON line with the time, also printed."""
    row = {"t": round(time.monotonic() - began, 2), "kind": kind, **fields}
    out.write(json.dumps(row) + "\n")
    out.flush()
    print(row, flush=True)


began = time.monotonic()
try:
    recorder.start()
    b = battery()
    log("started", battery=b.level, vbat16=b.vbat16)
    if b.level < BATTERY_MIN:
        print(f"battery {b.level} %, below {BATTERY_MIN} %: charge it, then run the probe again", flush=True)
        sys.exit(2)
    stopped_reads = 0
    while time.monotonic() - began < limit:
        time.sleep(5.0)
        row = words(WORDS)
        row["gui_state"] = camprim.gui_state(link)
        b = battery()
        row["battery"], row["vbat16"] = b.level, b.vbat16
        running = recorder.running()
        log("poll", running=running, **row)
        stopped_reads = 0 if running else stopped_reads + 1
        if stopped_reads >= 2:
            break
    end = words(WORDS) | words(STOP)
    end["stop_cause"] &= 0xFF
    ratio = end["bytes"] / 2**31
    log("end", ended_by="camera" if stopped_reads >= 2 else "time limit", bytes_over_2_31=round(ratio, 4), **end)
    print(
        f"\nelapsed {time.monotonic() - began:.0f} s, byte total {end['bytes']} = {ratio:.4f} x 2^31, "
        f"frames {end['frames']}, stop cause {end['stop_cause']}, AVSCA stop word {end['avsca_stop_word']}"
    )
finally:
    try:
        skipped, after = recorder.finish()
        log("finished", skipped=skipped, switch_after=after)
    finally:
        recorder.close()
