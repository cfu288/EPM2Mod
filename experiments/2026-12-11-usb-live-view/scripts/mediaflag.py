"""mediaflag.py OUT [--stream]: measure on the camera whether the media-writing word covers a photo's save, with
peeks only while the camera saves.

    uv run python experiments/2026-12-11-usb-live-view/scripts/mediaflag.py OUT
    uv run python experiments/2026-12-11-usb-live-view/scripts/mediaflag.py OUT --stream

macOS, camera in USB mode MTP, firmware usb-tools-6 or later (live 3; usb-tools-5: live 0x101), card in, through the
launch agent (`macptp.open_mtp`). Camera just switched on, in P mode, RAW+JPEG.

Without --stream:
1. live 3 (our session only, no shooting; else live 0x101), the card's free bytes (GetStorageInfo, before), the GUI
   state and the word 0x602B0D08 (MediaCtrl::isMediaWriting's flag, ``camprim.MEDIA_WRITING``).
2. One photo through the allowed key lines (half, full, release). Then only peeks for 15 s, every 20 ms: the flag
   and the GUI state; nothing else is sent during the save.
3. The free bytes again, then an aborted shot (a half press and its release), with peeks for 5 s.

With --stream (both freezes of 2026-12-12 came during a `mov exec` recording):
1. live 0x101 (shooting, the movie writes off), a recording started with ``camrecipes.start_recording`` (only in
   MOV_TASK state 2 with the ready function), 5 s of it, then the photo.
2. Only peeks every 20 ms (the flag, the GUI state, MOV_TASK's state and function, MOVREC's state function and
   state) until the flag reads 0 and all six words have stayed the same for 2 s, at most 30 s.
3. The two-stage end (``camrecipes.stop_recording``) only when MOV_TASK is in state 6 with the recording function and
   MOVREC is in its normal recording state (0x7E6EE2D5, "stFunc_state_record_normal"); otherwise nothing is sent and
   the recording is left as it is. No card listing over PTP: the owner checks the card in USB mode Storage.

Every non-peek operation is said before it is sent. Every line goes to OUT/mediaflag.log as it is printed, and
OUT/mediaflag.json is written again after each step, so a hang keeps the timeline. When an operation fails or times
out, nothing more is sent (not even live 0x200): the last state read is said and the script ends; closing the link
still ends the agent's client, which makes ImageCaptureCore close its session. Research code: exit status 0 when
every step answered, 3 when the camera stopped answering.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from epm2mod import camlink, camprim, camrecipes, camshell, macptp
from epm2mod.errors import UnavailableError

ROOT = Path(__file__).resolve().parents[3]
PERIOD, PHOTO_WINDOW, HALF_WINDOW = 0.02, 15.0, 5.0
#: MOVREC's state function and state number (uncached), and its normal recording state function.
MOVREC_FN, MOVREC_STATE, MOVREC_RECORDING = 0xA05B1F48, 0xA05B1F4C, 0x7E6EE2D5
#: --stream: how long the six words must stay the same with the flag at 0, and the longest watch (s).
STREAM_QUIET, STREAM_CAP = 2.0, 30.0
LOG: list[Path] = []
T0 = time.monotonic()


def say(text: str) -> None:
    """Print a line with the seconds since the start and append it to OUT/mediaflag.log at once."""
    line = f"{time.monotonic() - T0:8.3f} s  {text}"
    print(line, flush=True)
    with LOG[0].open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def save(out: Path, doc: dict[str, Any]) -> None:
    """Write OUT/mediaflag.json as it is now."""
    (out / "mediaflag.json").write_text(json.dumps(doc, indent=1))


def stretches(changes: list[tuple[Any, ...]], index: int, value: int) -> list[tuple[float, float | None]]:
    """(from, to) of each run of ``value`` in column ``index`` of the changes; to is None if it still held."""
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


def watch(link: camlink.Transport, seconds: float, t0: float) -> list[tuple[float, int, int]]:
    """(time from t0, flag, GUI state) at each change, peeked every PERIOD for ``seconds``; each change is said."""
    changes: list[tuple[float, int, int]] = []
    last = None
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        now = (int(camprim.media_writing(link)), camprim.gui_state(link))
        if now != last:
            changes.append((round(time.monotonic() - t0, 3), *now))
            say(f"+{changes[-1][0]:6.3f} s: flag {now[0]}, GUI 0x{now[1]:04X}")
            last = now
        time.sleep(PERIOD)
    return changes


def words(link: camlink.Transport) -> tuple[int, int, int, int, int, int]:
    """The flag, the GUI state, MOV_TASK's state and function, MOVREC's function and state (peeks only)."""
    return (
        int(camprim.media_writing(link)),
        camprim.gui_state(link),
        camprim.mov_task_state(link),
        camprim.mov_task_function(link),
        camprim.word(link, MOVREC_FN),
        camprim.word(link, MOVREC_STATE),
    )


def describe(w: tuple[int, ...]) -> str:
    """The six words of ``words`` in one line."""
    return (f"flag {w[0]}, GUI 0x{w[1]:04X}, MOV_TASK {w[2]} fn 0x{w[3]:08X}, MOVREC fn 0x{w[4]:08X} "
            f"state {w[5]}")


def stream_watch(link: camlink.Transport, t0: float, last: list[tuple[int, ...]]) -> list[tuple[Any, ...]]:
    """Each change of ``words``, peeked every PERIOD until the flag reads 0 and nothing changed for STREAM_QUIET s,
    at most STREAM_CAP s; each change is said, and the last words read are kept in ``last``."""
    changes: list[tuple[Any, ...]] = []
    seen, still_since = None, time.monotonic()
    while time.monotonic() - t0 < STREAM_CAP:
        now = words(link)
        last[:] = [now]
        if now != seen:
            changes.append((round(time.monotonic() - t0, 3), *now))
            say(f"+{changes[-1][0]:6.3f} s: {describe(now)}")
            seen, still_since = now, time.monotonic()
        elif not now[0] and time.monotonic() - still_since >= STREAM_QUIET:
            break
        time.sleep(PERIOD)
    return changes


def press(link: camlink.Transport, presses: tuple[camrecipes.KeyPress, ...], what: str) -> float:
    """Say, then send key presses 0.25 s apart; return the time of the last one."""
    say(f"sending: {what}")
    for i, key in enumerate(presses):
        if i:
            time.sleep(0.25)
        link.shell(camrecipes.key_line(key))
    return time.monotonic()


def still(link: camlink.Transport) -> bool:
    """True when the flag reads 0 and ``words`` stay the same for STREAM_QUIET s (peeks only, at most STREAM_CAP)."""
    t0 = time.monotonic()
    seen, since = None, t0
    while time.monotonic() - t0 < STREAM_CAP:
        now = words(link)
        if now != seen or now[0]:
            seen, since = now, time.monotonic()
        elif time.monotonic() - since >= STREAM_QUIET:
            return True
        time.sleep(PERIOD)
    say(f"not still after {STREAM_CAP:.0f} s: {describe(words(link))}")
    return False


def stream(link: camlink.Transport, out: Path, doc: dict[str, Any], last: list[tuple[int, ...]]) -> bool:
    """The --stream run; True when the session may be ended with live 0x200 (the camera is still)."""
    cam = camrecipes.Cam(link, say=say)
    say("sending: live 0x101")
    code = link.live(1 | camlink.WRITES_OFF)
    doc["live"] = f"live 0x101 -> 0x{code:04X}"
    say(doc["live"])
    say(f"before: {describe(words(link))}")
    say("sending: the guarded movie start (mov exec 1)")
    if not camrecipes.start_recording(cam):
        doc["start"] = "not started"
        say("the recording did not start: no photo is taken")
        save(out, doc)
        return True
    time.sleep(5)
    t0 = press(link, camrecipes.PHOTO, "the photo (half, full, release)")
    changes = stream_watch(link, t0, last)
    doc["stream"] = changes
    doc["stream_flag"] = stretches(changes, 1, 1)
    doc["stream_saving_gui"] = stretches(changes, 2, camprim.SAVING_PHOTO)
    doc["mov_task_states"] = [(c[0], c[3]) for c in changes]
    say(f"the flag was 1 during {doc['stream_flag']} s; GUI 0x5302 during {doc['stream_saving_gui']} s")
    say(f"MOV_TASK's state over time: {doc['mov_task_states']}")
    save(out, doc)
    if not still(link):
        doc["end"] = "left: the camera did not keep still"
        say("nothing more is sent: the recording and the session are left")
        save(out, doc)
        return False
    w = words(link)
    if w[2] == camprim.MOV_RECORDING and w[3] == camprim.MOV_FN_RECORDING and w[4] == MOVREC_RECORDING:
        say(f"sending: the guarded two-stage end ({describe(w)})")
        doc["end"] = f"two-stage end: {camrecipes.stop_recording(cam)}"
    else:
        doc["end"] = f"left: {describe(w)}"
        say("no end is sent: MOV_TASK or MOVREC is not in a state that takes it; the recording is left")
    say(f"end: {doc['end']}")
    save(out, doc)
    return still(link)


def plain(link: camlink.Transport, out: Path, doc: dict[str, Any]) -> bool:
    """The run without --stream; True when the session may be ended with live 0x200."""
    say("sending: live 3")
    code = link.live(camlink.OPEN_ONLY)
    doc["live"] = f"live 3 -> 0x{code:04X}"
    if code != camlink.OK:
        say("sending: live 0x101")
        code = link.live(1 | camlink.WRITES_OFF)
        doc["live"] += f"; live 0x101 -> 0x{code:04X}"
    say(doc["live"])
    say("sending: GetStorageInfo")
    doc["free_before"] = camlink.free_bytes(link)
    say(f"before: flag {int(camprim.media_writing(link))}, GUI 0x{camprim.gui_state(link):04X}, free "
        f"{doc['free_before']} B")
    t0 = press(link, camrecipes.PHOTO, "the photo (half, full, release)")
    photo = watch(link, PHOTO_WINDOW, t0)
    doc["photo"], doc["photo_flag"] = photo, stretches(photo, 1, 1)
    doc["photo_saving_gui"] = stretches(photo, 2, camprim.SAVING_PHOTO)
    save(out, doc)
    say("sending: GetStorageInfo")
    doc["free_after"] = camlink.free_bytes(link)
    say(f"photo: the flag was 1 during {doc['photo_flag']} s (from the release); GUI 0x5302 during "
        f"{doc['photo_saving_gui']} s; free space {doc['free_before'] - doc['free_after']} B less")
    t1 = press(link, camrecipes.HALF, "a half press and its release")
    half = watch(link, HALF_WINDOW, t1)
    doc["half"], doc["half_flag"] = half, stretches(half, 1, 1)
    say(f"aborted shot: the flag was 1 during {doc['half_flag']} s")
    save(out, doc)
    return True


def main() -> int:
    """Run the probe."""
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    LOG.append(out / "mediaflag.log")
    allow = camshell.AllowList.load(json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8")))
    doc: dict[str, Any] = {}
    last: list[tuple[int, ...]] = []
    link = macptp.open_mtp(allow)
    status = 0
    try:
        end = stream(link, out, doc, last) if "--stream" in sys.argv else plain(link, out, doc)
        if end:
            say("sending: live 0x200 (the end of our session)")
            link.live(camlink.END_SESSION)
    except (UnavailableError, OSError) as error:
        doc["stopped"] = str(error)
        say(f"stopped, nothing more is sent: {error}")
        if last:
            say(f"the last state read: {describe(last[0])}")
        status = 3
    finally:
        save(out, doc)
        link.close()
    return status


if __name__ == "__main__":
    sys.exit(main())
