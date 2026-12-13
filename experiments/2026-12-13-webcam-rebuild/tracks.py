"""One camera session that proves webcam-2's two lifts in about 2 minutes (RECORDING-END.md 6 and 7.4). macOS, USB
mode MTP, webcam-2 flashed, battery charged. No hands; peeks and nolimit only besides the normal start and end.

    uv run python experiments/2026-12-13-webcam-rebuild/tracks.py OUT.jsonl

1. limit:   nolimit mode 0 after 30 frames. Pass: answer 0x2001, frame limit 7,158,278.
2. tracks:  finds the muxer's video and audio track objects; logs capacity, chunk capacity, count and chunks.
3. reset:   mode 2 presets the video table 60 samples short of full; 1 s later mode 1 empties it. Pass: the counts
            restart near 0 and new frames keep coming for 15 s (the cap, 2 s after the preset, did not end it).
4. control: mode 2 again, no reset. Pass: the recording ends within 10 s (the encoder stops: the table was the cap),
            with the stop words logged.
"""

import json
import struct
import sys
import time
from pathlib import Path

from epm2mod import cammovie, camprim, camshell, macptp

ROOT = Path(__file__).resolve().parents[2]
out = Path(sys.argv[1]).open("w")
allow = camshell.AllowList.load(json.loads((ROOT / "data/cam/allow.json").read_text()))
recorder = cammovie.open_recorder(lambda: macptp.open_mtp(allow), print)
link = recorder.link
began = time.monotonic()
STOP = {"stop_cause": 0xA02ADFF4, "avsca_stop_word": 0xA0730810, "movrec_state": 0xA05B1F4C}


def word(address):
    """One word through the layer-1 peek."""
    return struct.unpack("<I", camprim.peek(link, address, 4))[0]


def table(at):
    """capacity, chunk capacity, count, chunks of a track."""
    return list(struct.unpack("<4I", camprim.peek(link, at + cammovie.TRACK_TABLE, 16)))


def log(kind, **fields):
    """One JSON line with the time, also printed."""
    row = {"t": round(time.monotonic() - began, 2), "kind": kind, **fields}
    out.write(json.dumps(row) + "\n")
    out.flush()
    print(row, flush=True)


verdict = {}
try:
    recorder.start()
    log("started", battery=int(camprim.pwr_level(link).split(":")[-1].strip(), 16))
    while word(cammovie.FRAMES) < 30:
        time.sleep(0.2)
    answer = camprim.nolimit(link)
    limit = word(cammovie.FRAME_LIMIT)
    verdict["limit"] = answer == 0x2001 and limit == 7158278
    log("1 limit", answer=hex(answer), frame_limit=limit)
    tracks = cammovie.find_tracks(recorder.peek)
    video, audio = tracks.get("video", 0), tracks.get("audio", 0)
    log("2 tracks", video=hex(video), audio=hex(audio), video_table=table(video) if video else None,
        audio_table=table(audio) if audio else None)
    verdict["tracks"] = bool(video)
    if video:
        log("3 preset", answer=hex(camprim.nolimit(link, 2, video, 0)), video_table=table(video))
        time.sleep(1.0)
        log("3 reset", answer=hex(camprim.nolimit(link, 1, video, audio)), video_table=table(video))
        start = word(cammovie.FRAMES)
        time.sleep(15.0)
        later = word(cammovie.FRAMES)
        # the counts must restart from 0: at most the frames made since the reset (camera 2026-12-13 on webcam-2: the
        # table read 555 after 450 frames, so the muxer had written its own count back over the reset)
        verdict["reset"] = later - start > 300 and recorder.running() and table(video)[2] <= later - start + 60
        log("3 after 15 s", frames_made=later - start, video_table=table(video), running=recorder.running())
        log("4 preset again", answer=hex(camprim.nolimit(link, 2, video, 0)), video_table=table(video))
        end = time.monotonic() + 10
        while time.monotonic() < end and recorder.running():
            pass
        stopped = not recorder.running()
        verdict["control"] = stopped
        log("4 control", ended=stopped, video_table=table(video), **{k: word(a) for k, a in STOP.items()})
finally:
    try:
        skipped, after = recorder.finish()
        log("finished", skipped=skipped, switch_after=after)
    finally:
        recorder.close()
    log("verdict", **verdict)
    print("PASS" if verdict and all(verdict.values()) else "FAIL", verdict)
