"""mediaflag.py OUT: measure on the camera whether the media-writing word covers a photo's whole save, with peeks only.

    uv run python experiments/2026-12-11-usb-live-view/scripts/mediaflag.py OUT
    uv run python experiments/2026-12-11-usb-live-view/scripts/mediaflag.py OUT --stream [--objsync]

macOS, camera in USB mode MTP, firmware usb-tools-6 or later (live 3; usb-tools-5: live 0x101), card in, through the
launch agent (`macptp.open_mtp`). Camera just switched on, in P mode, RAW+JPEG if the owner wants the ORF timed too.

1. live 3 (our session only, no shooting; else live 0x101), the card's free bytes (GetStorageInfo, before), the GUI
   state and the word 0x602B0D08 (MediaCtrl::isMediaWriting's flag, ``camprim.MEDIA_WRITING``).
2. One photo through the allowed key lines (half, full, release). Then only peeks for 15 s, every 20 ms: the flag,
   and the GUI state; nothing else is sent (no file listing, no free-space read, during the save).
3. The free bytes again (after the 15 s, when the save is over).
4. An aborted shot: a half press and its release, no full press; peeks for 5 s.
5. live 0x200 ends the session.

It prints each change of the flag and of the GUI state with its time from the full press, the time the flag was 1
in each stretch (one stretch per file if the camera sets it for the ORF and the JPEG apart), and whether the flag
was set and cleared by the aborted shot. Writes OUT/mediaflag.json. A shell line after the photo is sent only after
the 15 s of peeks. Research code: exit status 0 when every step answered.

With --stream (both freezes of 2026-12-12 came during a `mov exec` recording): live 0x101 (shooting, the movie writes
off), a recording started with ``camrecipes.start_recording`` (only in MOV_TASK state 2 with the ready function), 5 s
of it, then the photo; then only peeks every 20 ms (the flag, the GUI state, MOV_TASK's state and function, MOVREC's
state function and state) until the flag has read 0 for 2 s, at most 30 s. Then the two-stage end
(``camrecipes.stop_recording``) only when MOV_TASK is in state 6 with the recording function and MOVREC is in its
normal recording state (0x7E6EE2D5, "stFunc_state_record_normal"); otherwise the recording is left as it is and the
script says so. Last, the card's PTP object list (files of this connection only); with --objsync, after the flag read
0 and the recording ended, objsync first (0x9489, usb-tools-6 and later) so that the photo's files are listed.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from epm2mod import camlink, camprim, camrecipes, camshell, macptp

ROOT = Path(__file__).resolve().parents[3]
PERIOD, PHOTO_WINDOW, HALF_WINDOW = 0.02, 15.0, 5.0


def watch(link: camlink.Transport, seconds: float, t0: float) -> list[tuple[float, int, int]]:
    """(time from t0, flag, GUI state) at each change, peeked every PERIOD for ``seconds``."""
    changes: list[tuple[float, int, int]] = []
    last = None
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        now = (int(camprim.media_writing(link)), camprim.gui_state(link))
        if now != last:
            changes.append((round(time.monotonic() - t0, 3), *now))
            last = now
        time.sleep(PERIOD)
    return changes


def stretches(changes: list[tuple[float, int, int]], index: int, value: int) -> list[tuple[float, float | None]]:
    """(from, to) of each run of ``value`` in column ``index``; to is None if it still held at the end."""
    out: list[tuple[float, float | None]] = []
    start = None
    for change in changes:
        if change[index] == value and start is None:
            start = change[0]
        elif change[index] != value and start is not None:
            out.append((start, change[0]))
            start = None
    if start is not None:
        out.append((start, None))
    return out


#: MOVREC's state function and state number (uncached), and its normal recording state function.
MOVREC_FN, MOVREC_STATE, MOVREC_RECORDING = 0xA05B1F48, 0xA05B1F4C, 0x7E6EE2D5
STREAM_QUIET, STREAM_CAP = 2.0, 30.0


def stream_watch(link: camlink.Transport, t0: float) -> list[tuple[float, int, int, int, int, int, int]]:
    """(time, flag, GUI, MOV_TASK state, MOV_TASK function, MOVREC function, MOVREC state) at each change, peeked
    every PERIOD until the flag has read 0 for STREAM_QUIET s, at most STREAM_CAP s."""
    changes: list[tuple[float, int, int, int, int, int, int]] = []
    last, quiet_since = None, time.monotonic()
    while time.monotonic() - t0 < STREAM_CAP:
        now = (
            int(camprim.media_writing(link)),
            camprim.gui_state(link),
            camprim.mov_task_state(link),
            camprim.mov_task_function(link),
            camprim.word(link, MOVREC_FN),
            camprim.word(link, MOVREC_STATE),
        )
        if now != last:
            changes.append((round(time.monotonic() - t0, 3), *now))
            last = now
        if now[0]:
            quiet_since = time.monotonic()
        elif time.monotonic() - quiet_since >= STREAM_QUIET:
            break
        time.sleep(PERIOD)
    return changes


def stream(link: camlink.Transport, doc: dict[str, Any], objsync: bool) -> None:
    """The --stream run (see the module text)."""
    cam = camrecipes.Cam(link)
    code = link.live(1 | camlink.WRITES_OFF)
    doc["live"] = f"live 0x101 -> 0x{code:04X}"
    print(doc["live"], flush=True)
    if not camrecipes.start_recording(cam):
        doc["start"] = "not started"
        print("the recording did not start: no photo is taken", flush=True)
        return
    time.sleep(5)
    t0 = press(link, camrecipes.PHOTO)
    changes = stream_watch(link, t0)
    doc["stream"] = changes
    doc["stream_flag"] = stretches([(c[0], c[1], c[2]) for c in changes], 1, 1)
    doc["stream_saving_gui"] = stretches([(c[0], c[1], c[2]) for c in changes], 2, camprim.SAVING_PHOTO)
    for t, flag, gui, state, fn, rec_fn, rec_state in changes:
        print(f"stream +{t:6.3f} s: flag {flag}, GUI 0x{gui:04X}, MOV_TASK {state} fn 0x{fn:08X}, "
              f"MOVREC fn 0x{rec_fn:08X} state {rec_state}")
    print(f"stream: the flag was 1 during {doc['stream_flag']} s; GUI 0x5302 during {doc['stream_saving_gui']} s",
          flush=True)
    if camprim.media_writing(link):
        doc["end"] = "left: the flag still read 1 after 30 s"
        print("the flag still reads 1 after 30 s: nothing more is sent, the recording is left", flush=True)
        return
    state, fn = camprim.mov_task_state(link), camprim.mov_task_function(link)
    rec = camprim.word(link, MOVREC_FN)
    if state == camprim.MOV_RECORDING and fn == camprim.MOV_FN_RECORDING and rec == MOVREC_RECORDING:
        doc["end"] = f"two-stage end: {camrecipes.stop_recording(cam)}"
    else:
        doc["end"] = f"left: MOV_TASK state {state} fn 0x{fn:08X}, MOVREC fn 0x{rec:08X}"
        print(f"the recording is left as it is ({doc['end']}): no end is sent", flush=True)
        return
    print(f"end: {doc['end']}", flush=True)
    if objsync and link.has_op(camlink.OBJSYNC) and not camprim.media_writing(link):
        code, _ = link.read(camlink.OBJSYNC, [])
        doc["objsync"] = f"0x{code:04X}"
        print(f"objsync -> 0x{code:04X}", flush=True)


def press(link: camlink.Transport, presses: tuple[camrecipes.KeyPress, ...]) -> float:
    """Send key presses 0.25 s apart; return the time of the last one."""
    for i, key in enumerate(presses):
        if i:
            time.sleep(0.25)
        link.shell(camrecipes.key_line(key))
    return time.monotonic()


def main() -> int:
    """Run the probe."""
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    with_stream, objsync = "--stream" in sys.argv, "--objsync" in sys.argv
    allow = camshell.AllowList.load(json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8")))
    link = macptp.open_mtp(allow)
    doc: dict[str, Any] = {}
    try:
        if with_stream:
            stream(link, doc, objsync)
            if not camprim.media_writing(link):
                listing = camlink.card_files(link)
                doc["card"] = listing["files"]
                photos = sorted(k for k in listing["files"] if k.upper().endswith((".JPG", ".ORF")))
                print(f"card (PTP object list): {len(photos)} photo files, the last: {photos[-4:]}", flush=True)
            (out / "mediaflag-stream.json").write_text(json.dumps(doc, indent=1))
            return 0
        code = link.live(camlink.OPEN_ONLY)
        doc["live"] = f"live 3 -> 0x{code:04X}"
        if code != camlink.OK:
            code = link.live(1 | camlink.WRITES_OFF)
            doc["live"] += f"; live 0x101 -> 0x{code:04X}"
        print(doc["live"], flush=True)
        doc["free_before"] = camlink.free_bytes(link)
        doc["before"] = {"flag": int(camprim.media_writing(link)), "gui": f"0x{camprim.gui_state(link):04X}"}
        print(f"before: {doc['before']}, free {doc['free_before']} B", flush=True)
        t0 = press(link, camrecipes.PHOTO)  # the time of the release, after the full press
        photo = watch(link, PHOTO_WINDOW, t0)
        doc["free_after"] = camlink.free_bytes(link)
        doc["photo"] = photo
        doc["photo_flag"] = stretches(photo, 1, 1)
        doc["photo_saving_gui"] = stretches(photo, 2, camprim.SAVING_PHOTO)
        t1 = press(link, camrecipes.HALF)
        half = watch(link, HALF_WINDOW, t1)
        doc["half"] = half
        doc["half_flag"] = stretches(half, 1, 1)
    finally:
        try:
            link.live(camlink.END_SESSION)
        finally:
            link.close()
    for t, flag, gui in doc["photo"]:
        print(f"photo +{t:6.3f} s: flag {flag}, GUI 0x{gui:04X}")
    print(f"photo: the flag was 1 during {doc['photo_flag']} s (from the release); GUI 0x5302 during "
          f"{doc['photo_saving_gui']} s; free space {doc['free_before'] - doc['free_after']} B less")
    print(f"photo: {len(doc['photo_flag'])} stretch(es) of the flag (two would be one per file: ORF and JPEG)")
    for t, flag, gui in doc["half"]:
        print(f"half press +{t:6.3f} s: flag {flag}, GUI 0x{gui:04X}")
    held = [s for s in doc["half_flag"] if s[1] is None]
    print(f"aborted shot: the flag was 1 during {doc['half_flag']} s; still 1 at the end: {bool(held)}")
    (out / "mediaflag.json").write_text(json.dumps(doc, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
