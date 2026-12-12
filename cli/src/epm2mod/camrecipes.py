"""Layer 2 of the camera API: proven sequences of ``camprim`` calls, each with bounded waits.

A recipe takes a ``Cam``: the link, ``say`` (one output line), ``wait`` and ``clock``, and ``log``, which gets the
time and the reason of each start, first end and ``press_movie_button`` press. A recipe's "Proof" names the camera run of the
same lines in the same order; these functions themselves have not run on a camera. The movie recipes keep the movie task's rules (camera 2026-12-12, movx1 to movx5):
a start only in state 2 with the ready function, a first end only in state 6 with the recording function, a second
end only in state 10 with ``MOV_ENDED``; in any other state the camera drops the command and the line never answers.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Literal

from . import camprim
from .camlink import StartError, Transport
from .camprim import (
    MOV_ENDED,
    MOV_FN_READY,
    MOV_FN_RECORDING,
    MOV_READY,
    MOV_RECORDING,
    MOV_STARTING,
    Key,
    LensInfo,
    MovReply,
    ReplyError,
)
from .camshell import DUMP_FILE, Guard, deferred_signals
from .errors import UnavailableError


@dataclass
class Cam:
    """What a recipe uses: the link, where it says what it sent, how it waits and its clock."""

    link: Transport
    say: Callable[[str], None] = print
    wait: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    #: (clock time, why) of each start, first end and ``press_movie_button`` press sent.
    log: list[tuple[float, str]] = field(default_factory=list)


def _oneline(text: str) -> str:
    """An answer on one line, or ``(no answer)``."""
    return text.strip().replace("\n", " | ") or "(no answer)"


# --- the movie task

#: The longest wait for MOV_TASK to reach the state a command needs (s); the command is not sent before it.
MOV_READY_WAIT = 10.0
#: How often a wait looks at the camera (s).
POLL = 0.05
#: MOVREC's answer to a start while it still runs a recording: its request check 0x7E6ED2E2 takes only RECORD_END
#: and answers anything else with this (camera 2026-12-12, movx4: `mov exec 1` after a photo; MOV_TASK was in
#: state 2 and went on to 6 with no frames).
STILL_RECORDING = "MOV_RET_UNDEF_COMMAND"
START, END = "MOV_CMD_RECORD_START", "MOV_CMD_RECORD_END"


def movie_ready(cam: Cam, wait_for: float = MOV_READY_WAIT) -> bool:
    """True once MOV_TASK is in state 2 with the ready function, looked at every ``POLL`` for ``wait_for``."""
    link, waited = cam.link, 0.0
    while (state := camprim.mov_task_state(link)) != MOV_READY or (
        camprim.mov_task_function(link)
    ) != MOV_FN_READY:
        if waited >= wait_for:
            cam.say(
                f"the movie task is in state {state}, not 2 (ready), function "
                f"0x{camprim.mov_task_function(link):08X}, after {wait_for:.0f} s"
            )
            return False
        cam.wait(POLL)
        waited += POLL
    if waited:
        cam.say(f"the movie task was ready after {waited:.2f} s")
    return True


def past_start(cam: Cam, wait_for: float = MOV_READY_WAIT) -> int:
    """MOV_TASK's state once it is not 5 (starting), or 5 after ``wait_for``."""
    waited = 0.0
    while (
        state := camprim.mov_task_state(cam.link)
    ) == MOV_STARTING and waited < wait_for:
        cam.wait(POLL)
        waited += POLL
    return state


def _mov_exec(cam: Cam, why: str, n: Literal[1, 2]) -> MovReply | None:
    """Send ``mov exec n`` (Ctrl-C waits for it) once the card is idle (``wait_card_idle``) and say it; None when it
    was not sent (the card stayed busy, or the guard refused it)."""
    if not wait_card_idle(cam):
        cam.say(
            f"movie task ({why}): mov exec {n} not sent, the camera still writes to the card"
        )
        return None
    sent = cam.clock()
    with deferred_signals():
        try:
            reply = camprim.mov_exec(cam.link, n)
        except PermissionError as error:
            cam.say(f"movie task ({why}): {error}")
            return None
    cam.say(
        f"movie task ({why}): mov exec {n} -> {_oneline(reply.text)} ({cam.clock() - sent:.2f} s)"
    )
    cam.log.append((cam.clock(), why))
    return reply


def send_start(cam: Cam) -> MovReply | None:
    """Send the movie task's start once it is ready (``movie_ready``); None when it was not sent.

    Raises:
        UnavailableError: as the link, or when the line gets no answer in ``camprim.LINE_WAIT`` s.
    """
    if not movie_ready(cam):
        return None
    return _mov_exec(cam, "start", 1)


def start_recording(cam: Cam) -> bool:
    """Start a movie recording with the movie task's own command; True when the movie task took it.

    Proof: camera 2026-12-12 (movx1, c4314440).
    """
    reply = send_start(cam)
    return reply is not None and START in reply.text


def second_end(cam: Cam) -> bool:
    """The stock stop's second end: sent once MOV_TASK waits for it in state 10 with ``MOV_ENDED``; True once
    MOV_TASK is ready again.

    Raises:
        UnavailableError: as the link.
    """
    waited, link = 0.0, cam.link
    while (
        at := camprim.mov_task_function(link)
    ) != MOV_ENDED or camprim.mov_task_state(link) != 10:
        if waited >= MOV_READY_WAIT:
            cam.say(
                f"movie task (stop): the second end not sent, the state function is 0x{at:08X}, not "
                f"0x{MOV_ENDED:08X}, after {MOV_READY_WAIT:.0f} s"
            )
            return False
        cam.wait(POLL)
        waited += POLL
    if not wait_card_idle(cam):
        cam.say(
            "movie task (second end): not sent, the camera still writes to the card"
        )
        return False
    sent = cam.clock()
    with deferred_signals():
        reply = camprim.mov_exec(link, 2)
    cam.say(
        f"movie task (second end, after {waited:.2f} s): mov exec 2 -> {_oneline(reply.text)} "
        f"({cam.clock() - sent:.2f} s)"
    )
    return END in reply.text and movie_ready(cam)


def stop_recording(cam: Cam) -> bool:
    """End a recording as the stock stop does: the first end in state 6 with the recording function (after waiting
    out state 5), then ``second_end``. True when both ends were taken and MOV_TASK is ready again.

    Proof: camera 2026-12-12 (movx3, 7fcbf8d3).

    Raises:
        UnavailableError: as the link.
    """
    if (
        past_start(cam) != MOV_RECORDING
        or camprim.mov_task_function(cam.link) != MOV_FN_RECORDING
    ):
        state = camprim.mov_task_state(cam.link)
        cam.say(
            f"movie task (stop): not sent, the movie task is in state {state} (no recording to end)"
        )
        return False
    reply = _mov_exec(cam, "stop", 2)
    if reply is None or END not in reply.text:
        return False
    return second_end(cam)


def finish_end(cam: Cam) -> None:
    """Before a start after the encoder stopped by itself: run what is left of the stock end, so that MOV_TASK is in
    state 2.

    Raises:
        UnavailableError: as the link.
    """
    if past_start(cam) == MOV_RECORDING:
        cam.say("the movie task still records: ending it first")
        stop_recording(cam)
    elif camprim.mov_task_function(cam.link) == MOV_ENDED:
        cam.say("the movie task waits for the second end: sending it")
        second_end(cam)


def start_after_stop(cam: Cam) -> bool:
    """Start a recording after one ended (by itself or by a stop): finish its end, start, and when MOVREC still ran
    the old recording (after a photo), end it as the stock stop does and start again. True when started.

    Proof: camera 2026-12-12 (movx4).
    """
    finish_end(cam)
    reply = send_start(cam)
    if reply is None or START not in reply.text:
        return False
    if STILL_RECORDING in reply.text:
        cam.say("the recorder still ran the old recording: ending it first")
        return stop_recording(cam) and start_recording(cam)
    return True


def restart_segment(cam: Cam) -> None:
    """End the recording and start a new one (a new movie file): ``stop_recording``, then ``start_after_stop`` at
    once. After both ends MOV_TASK is in state 2 and the encoder has stopped, so there is nothing to wait out. After a
    failed end nothing more is sent.

    Proof: camera 2026-12-12 (run1000: a restart every 600 s; run1100: the start at once after both ends).

    Raises:
        StartError: the end or the start was not taken.
    """
    if not stop_recording(cam):
        # nothing more is sent: a start now could meet a movie task that does not answer it
        raise StartError(
            "the camera did not end the recording cleanly: switch the camera off and on, then run again"
        )
    if not start_after_stop(cam):
        raise StartError(
            "the camera did not take the movie task's start again after its restart: run again"
        )


def stop_words(cam: Cam) -> dict[str, int]:
    """MOVREC's stop words and MOV_TASK's function and state, said in one line (when a recording stopped by itself)."""
    got = camprim.movrec_stop_words(cam.link)
    got["MOV_TASK function"], got["MOV_TASK state"] = (
        camprim.mov_task_function(cam.link),
        camprim.mov_task_state(cam.link),
    )
    cam.say("stop words: " + ", ".join(f"{k} 0x{v:X}" for k, v in got.items()))
    return got


# --- keys

#: A half press and its release; a photo (as the card runner takes one, 2026-12-07).
KeyPress = tuple[Key, Literal[0, 1]]
#: A press and release of the movie button.
MOVIE_PRESS: tuple[KeyPress, ...] = ((Key.MOVIE, 0), (Key.MOVIE, 1))
HALF: tuple[KeyPress, ...] = ((Key.SHUTTER_HALF, 0), (Key.SHUTTER_HALF, 1))
PHOTO: tuple[KeyPress, ...] = (
    (Key.SHUTTER_HALF, 0),
    (Key.SHUTTER_FULL, 0),
    (Key.SHUTTER_FULL, 1),
    (Key.SHUTTER_HALF, 1),
)


def key_line(press: KeyPress) -> str:
    """The shell line of a key level (``camprim.ui_key``)."""
    return f"ui key skey {int(press[0])} {press[1]}"


def press_keys(cam: Cam, presses: Iterable[KeyPress], gap: float = 0.25) -> list[str]:
    """Send key levels ``gap`` s apart, never cut in half by Ctrl-C; return the answers.

    Proof: camera 2026-12-12 (a photo during ``camera live``).
    """
    answers = []
    with deferred_signals():
        for i, (key, bit) in enumerate(presses):
            if i:
                cam.wait(gap)
            answers.append(camprim.ui_key(cam.link, key, bit).text.strip())
    return answers


def focus(cam: Cam) -> list[str]:
    """A half press of the shutter button: the camera focuses."""
    return press_keys(cam, HALF)


def take_photo(cam: Cam) -> list[str]:
    """A full press of the shutter button: the camera takes a photo, written to the card as usual."""
    return press_keys(cam, PHOTO)


def press_movie_button(cam: Cam, why: str) -> None:
    """Press and release the movie button as a hand does (0.5 s held); say each line and its answer.

    Proof: camera 2026-12-11.
    """
    with deferred_signals():
        for level in (0, 1):
            event = camprim.ui_key(cam.link, Key.MOVIE, 0 if level == 0 else 1)
            line = key_line((Key.MOVIE, level))
            cam.say(f"movie button ({why}): {line} -> {_oneline(event.text)}")
            if not level:
                cam.wait(0.5)
    cam.log.append((cam.clock(), why))


#: Still-shooting live view; the state while the camera focuses (half press: its event list has no button events,
#: camera runner-2 run); after a photo taken while recording, which a movie press leaves without recording (MTP run).
LIVE_VIEW, FOCUSING, AFTER_SHOT = 0x5100, 0x5101, 0x5302


def return_to_live_view(cam: Cam, wait_for: float) -> int:
    """Bring the camera to plain live view (GUI state ``LIVE_VIEW``) within ``wait_for`` s; return the state.

    In ``FOCUSING`` a half press and its release end it; in ``AFTER_SHOT`` one movie press leaves it without
    recording (camera, MTP runs 2026-12-12).
    """
    waited, sent = 0.0, False
    while (state := camprim.gui_state(cam.link)) != LIVE_VIEW and waited < wait_for:
        if not sent and state in (FOCUSING, AFTER_SHOT):
            if state == FOCUSING:
                presses, why = HALF, "a half press and its release"
            else:
                presses = MOVIE_PRESS
                why = "the movie button, to leave the photo"
            cam.say(f"GUI state 0x{state:04X}: {why}, to return to live view")
            with deferred_signals():
                for key, bit in presses:
                    camprim.ui_key(cam.link, key, bit)
                    cam.wait(0.3)
                    waited += 0.3
            sent = True
            continue
        cam.wait(POLL)
        waited += POLL
    return state


# --- settings


class UsbMode(IntEnum):
    """USB Mode (setting 82): Storage mounts as a disk at once; Auto shows the camera's USB screen."""

    STORAGE = 0
    AUTO = 255


def read_setting(cam: Cam, info: int, stored: bool = False) -> int:
    """A setting's current value, or its stored value. Proof: camera-1, 2026-12-07."""
    if stored:
        return camprim.get_camera_user_info(cam.link, info)
    return camprim.get_camera_info(cam.link, info)


def set_setting(cam: Cam, info: int, value: int) -> int:
    """Write a setting as a menu change does (stored, then current) and read the stored value back.

    Proof: camera, the arm scripts of every release run.

    Raises:
        PermissionError: a value that the allow-list does not list for ``info`` and that was not read in this run.
        ReplyError: the value read back differs.
    """
    camprim.set_camera_user_info(cam.link, info, value)
    camprim.set_camera_info(cam.link, info, value)
    got = camprim.get_camera_user_info(cam.link, info)
    if got != value:
        raise ReplyError(f"setting {info}: wrote {value}, read back {got}")
    return got


def set_usb_mode(cam: Cam, mode: UsbMode) -> int:
    """Set USB Mode. Storage: the camera connects as a disk without its USB screen. Proof: camera 2026-12-11."""
    return set_setting(cam, 82, int(mode))


def enable_debug_log(cam: Cam) -> int:
    """Switch the Debug Log On (setting 447); the log is written after the next power cycle. Proof: myset-panel-11."""
    return set_setting(cam, 447, 1)


def snapshot_settings(cam: Cam) -> dict[int, tuple[int, ...]]:
    """The settings table: id -> (current, stored, bank 0, bank 1, unknown). Proof: camera 2026-12-07."""
    return camprim.getmodeinfo(cam.link)


def restore_settings(
    cam: Cam,
    saved: Mapping[int, Sequence[int]],
    ids: Iterable[int],
    guard: Guard,
) -> None:
    """Write back the stored and current values (columns 2 and 1 of ``saved``, a ``snapshot_settings`` table) of
    ``ids``; each stored value is read back.

    ``guard`` is the link's guard (``PtpTransport.guard``): it is told that the values were read from this camera, so
    it lets them be written back, as ``recall`` does in ``camera run``. Only ids of ``settings`` in the allow-list can be
    written. Take the snapshot in an earlier connection: a restore straight after the reads in the same connection
    stopped with a stale status tag (camera 2026-12-11).

    Raises:
        PermissionError, ReplyError: as ``set_setting``.
    """
    for info in ids:
        current, stored = saved[info][0], saved[info][1]
        guard.learn(f"app Get_CameraUserInfo {info}", f"value:{stored}")
        guard.learn(f"app Get_CameraInfo {info}", f"value:{current}")
        camprim.set_camera_user_info(cam.link, info, stored)
        camprim.set_camera_info(cam.link, info, current)
        got = camprim.get_camera_user_info(cam.link, info)
        if got != stored:
            raise ReplyError(f"setting {info}: wrote {stored}, read back {got}")


# --- reads


@dataclass(frozen=True)
class Battery:
    """The battery: level in percent, and the voltage as raw 16-bit and 8-bit ADC readings (not volts)."""

    level: int
    vbat16: int
    vbat8: int


def read_battery(cam: Cam) -> Battery:
    """The battery level and voltage. Proof: camera 2026-12-07 (snapshot)."""
    vbat16, vbat8 = camprim.pwr_vbat(cam.link)
    return Battery(camprim.pwr(cam.link, "level"), vbat16, vbat8)


def read_shutter_count(cam: Cam) -> int:
    """The number of pictures the camera has taken (RELEASE of ``sdk api l06``). Proof: every release run."""
    count = camprim.counters(camprim.sdk_api(cam.link, "l06")).get("RELEASE")
    if count is None:
        raise ReplyError("'sdk api l06': no RELEASE counter in the answer")
    return count


def read_lens(cam: Cam) -> LensInfo:
    """The mounted lens's identity. Proof: camera-3, 2026-12-07."""
    return camprim.lens_confdata(cam.link, "lens")


# --- the card

#: A card sector's size.
SECTOR = 512


def dump_memory(cam: Cam, address: int, length: int) -> bytes:
    """Read ``length`` bytes of block 0's RAM from ``address`` through a card file: ``file cd /``, ``file memdump``,
    the file's cluster from ``file ls -l``, then ``file rawread -c`` for each sector. Once per connection (the guard
    allows one memdump per run).

    Proof: camera-2, 2026-12-07 (the camera shell guide, Dump a memory range).

    Raises:
        PermissionError: a range or a length that the allow-list does not allow, or a second dump.
        ReplyError: a status other than 0 or no file of that size.
    """
    camprim.file_cd_root(cam.link)
    status = camprim.file_memdump(cam.link, address, length)
    if status:
        raise ReplyError(f"file memdump: status 0x{status:04X}")
    entry = next(
        (
            e
            for e in camprim.file_ls(cam.link)
            if e.name == DUMP_FILE and e.size == length
        ),
        None,
    )
    if entry is None:
        raise ReplyError(f"file ls -l: no {DUMP_FILE} of {length} bytes")
    data = b""
    for sector in range(math.ceil(length / SECTOR)):
        read = camprim.file_rawread_cluster(cam.link, entry.cluster, sector)
        if read.status:
            raise ReplyError(
                f"file rawread -c {entry.cluster} {sector}: status 0x{read.status:04X}"
            )
        data += read.data
    if len(data) < length:
        raise ReplyError(f"file rawread: {len(data)} of {length} bytes")
    return data[:length]


#: Where the build label sits (UTF-16LE from 0x7EBB2FEC); the recipe reads it from 0x7EBB2FFA, 82 bytes.
LABEL_AT, LABEL_LENGTH = 0x7EBB2FFA, 82


def read_build_label(cam: Cam) -> str:
    """The firmware's build label (``EPM2Mod ...``), to check that a flash took. Proof: camera 2026-12-07."""
    raw = dump_memory(cam, LABEL_AT, LABEL_LENGTH)
    return raw.decode("utf-16-le", errors="replace").split("\0")[0].strip()


#: The ON/OFF button's two event words (boot lab 2026-12-12). They run the stock power-off only with no cable: with
#: the cable in, on the USB screen (lab) and in a live session (camera 2026-12-12, usb-tools-6), they and the button
#: itself do nothing.
POWER_EVENTS = (0x0200000C, 0x0201000C)
#: The SDK's shutDown (``sdk api A02``, 0x7E9A1752 calls CameraCommon's method +4): mode 1 normal, reason 6 force.
#: Reason 3 (USB) is refused while connected: API_ERROR_FAIL on the lab's USB screen and on the camera in a live
#: session (usb-tools-6, MTP, 2026-12-12).
SHUTDOWN = ("A02", "1 6")


def power_off(cam: Cam, card_wait: float = 30.0) -> None:
    """Switch the camera off with the SDK's normal shutdown (``SHUTDOWN``), the computer-connected route: the stock
    power-off copies the settings into their flash banks (columns 3 and 4 of ``snapshot_settings``). The link goes
    away; send nothing more on it.

    Not sent while a movie records (MOV_TASK state 6: stop it first) or while the card is written.

    Proof: boot lab 2026-12-12 (the power-off lab of the USB live view notes): `sdk api A02 1 6` ran the column copy
    0x7E706B75 twice and the flash write 0x7E451B69 with no cable and on the USB screen (GUI 0x6003), the shell
    stopped answering, and the next start read setting 22's column 3 changed. On the USB screen reasons 1 and 3 (and
    mode 2) answered API_ERROR_FAIL, and on the camera `sdk api A02 1 3` in a live session answered API_ERROR_FAIL and
    the camera stayed on (usb-tools-6, 2026-12-12). The card close is not modelled. `1 6` is not yet camera-tested.

    Raises:
        StartError: a recording runs, the card was still written after ``card_wait`` s, or the camera refused.
    """
    if camprim.mov_task_state(cam.link) == MOV_RECORDING:
        raise StartError(
            "a movie is recording: stop it before switching the camera off"
        )
    if not wait_card_idle(cam, card_wait):
        raise StartError(
            f"the card was still being written after {card_wait:.0f} s: the camera stays on"
        )
    cam.say("switching the camera off (sdk api A02 1 6: normal shutdown, force)")
    with deferred_signals():
        try:
            reply = camprim.sdk_api(cam.link, *SHUTDOWN)
        except (UnavailableError, ReplyError):
            # the lab's shell gave no answer once the shutdown ran: the camera is going off
            cam.say("no answer to the shutdown: the camera is switching off")
            return
    if "API_ERROR_FAIL" in reply.words:
        raise StartError(
            "the camera refused the shutdown in this state (API_ERROR_FAIL): it stays on"
        )


#: The longest ``wait_card_idle`` of the movie recipes (s): a photo's save takes 4 to 8 s (camera, MTP runs
#: 2026-12-12).
CARD_WAIT = 15.0


def wait_card_idle(cam: Cam, timeout: float = CARD_WAIT) -> bool:
    """True once the camera does not write a photo to the card (``camprim.media_writing``), looked at with peek every
    ``POLL`` for at most ``timeout`` s; nothing is sent to the shell meanwhile. False after ``timeout`` (said): the
    caller then sends nothing. The GUI state is not a condition yet: a `mov exec` start in GUI state 0x5302 worked
    (camera movx4), and whether the flag covers the whole save is still to be measured with a peek-only camera probe.

    Why: on usb-tools-6 a card scan (objsync) and a `mov exec` sent while the camera saved a photo each left the camera
    frozen until its battery was pulled (camera 2026-12-12, teth6 and movx6).
    """
    waited, link = 0.0, cam.link
    while camprim.media_writing(link):
        if waited >= timeout:
            cam.say(
                f"the camera still writes to the card after {timeout:.0f} s (writing word "
                f"{int(camprim.media_writing(link))}, GUI state 0x{camprim.gui_state(link):04X})"
            )
            return False
        cam.wait(POLL)
        waited += POLL
    if waited:
        cam.say(f"the card was idle after {waited:.2f} s")
    return True
