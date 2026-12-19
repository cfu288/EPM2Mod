"""Layers 1 and 2 of the camera API for the movie recording that feeds the USB webcam.

Layer 1, at the top: the encoder's memory words, read with peek only (``find_samples``, ``read_samples``,
``media_state``, ``write_switch``). Layer 2, below: ``MovieRecorder``, which checks the camera's
state before each action and waits for each result, and raises a ``camrecipes.CameraStateError`` subclass with the
words it read when the camera cannot do what was asked. Each rule names its camera record. The records are on
feat/usb-live-view and feat/camera-api: the camera log of usb-tools-2 to usb-tools-6 and
the usb-live-view experiment notes (section 10 and the camera results of 2026-12-13).
"""

from __future__ import annotations

import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable, Sequence
from typing import Literal

from . import camprim, camrecipes
from .camlink import (
    END_SESSION,
    NOT_SUPPORTED,
    PEEK_MAX,
    REPLUG,
    WRITES_OFF,
    StartError,
    Transport,
)
from .camprim import Key
from .camprim import (
    ReplyError as ReplyError,
)  # an unreadable answer, which layer 3 tolerates
from .camrecipes import Cam
from .camrecipes import (
    CameraStateError as CameraStateError,
)  # layer 3 counts refused starts
from .camrecipes import Temperature as Temperature  # the reading layer 3 logs
from .camshell import deferred_signals
from .errors import UnavailableError

Peek = Callable[[int, int], bytes]

# --- layer 1: memory words

#: The AV framework's media sample: class word, second interface word (+0x70), size. The video encoder's 60 samples
#: hold this capacity at +0x5C. +0x50: frame number; +0x58: frame start; +0x64: byte count, final when
#: +0x68 is 1; the next frame starts one byte after the count (500 of 500 frames, camera task 036, 2026-12-16).
#: Camera 2026-12-11 (the frame-source notes on feat/usb-live-view).
SAMPLE_CLASS, SAMPLE_SECOND, SAMPLE_SIZE = 0x7F02FDA8, 0x7F02FD84, 0xF4
VIDEO_SAMPLES, VIDEO_CAPACITY = 60, 0xBF440
#: The framework heap: one word, then 7-word entries {request, blocks, smallest, largest, pool, first, last}.
HEAP = 0xA02C02A0
#: The media state the movie start check reads: an override (0xFFFF: none), then the card's state. A movie starts
#: only at 0xF000; 0x1001 is no card (boot lab; 0xF000 on the camera 2026-12-11).
MEDIA_OVERRIDE, MEDIA_STATE = 0xA02B1FA4, 0xA02B1FA0
MEDIA_READY = 0xF000
#: MOV_TASK's state number and its state function, words (4) and (0) of its context: 2 ready, 5 starting,
#: 6 recording, 10 ended (camera 2026-12-12, movx3 and movx5 on feat/usb-live-view).
MOV_STATE, MOV_FUNCTION = 0xA05B03D0, 0xA05B03CC
#: MOV_TASK ready for a new recording: state 2 in its ready function (camera R1d 2026-12-13: 0.6 s after the end
#: press, 0.2 s before the GUI returned to 0x5300).
MOV_READY, MOV_FN_READY = 2, 0x7E6C48D0
#: The recorder's frame count and frame limit: the camera ends a recording when the count reaches the limit
#: (camera recend2 2026-12-13: ended at 1,608 s, count 47,880, limit 47,850, with the byte total at 1.29 x 2^31).
FRAMES, FRAME_LIMIT = 0xA05B1D7C, 0xA05B1D44
#: The firmware's frame list (the spec frame-list; uncached view): a magic word, the count of frames added, then
#: ``FRAME_LIST_ENTRIES`` entries {address, bytes, 90 kHz timestamp, frame number}, frame k of the count at entry
#: k % ``FRAME_LIST_ENTRIES``. The Video Encode handler adds each frame as it ends; builds without it never write the
#: magic word there.
FRAME_LIST, FRAME_LIST_MAGIC, FRAME_LIST_ENTRIES = 0xBE4F7200, 0x54534C46, 32
#: usb-tools' card-write switch: 0 off, else 1 + the movie writes skipped (the card-write notes, camera-log usb-tools-5).
WRITE_SWITCH = 0xBF0EB7FC


def _word(peek: Peek, address: int) -> int:
    """One little-endian 32-bit word."""
    value: int = struct.unpack("<I", peek(address, 4))[0]
    return value


def find_samples(peek: Peek) -> int:
    """Return the address of the video encoder's first sample object in the framework heap.

    Args:
        peek: Camera RAM reader, (address, length) -> bytes.

    Returns:
        The address of the first of the 60 video samples.

    Raises:
        UnavailableError: No row of 60 video samples: the camera has not recorded since it started.

    Example:
        >>> hex(find_samples(link.peek))
        '0xa02e1234'

    Camera:
        Heap 0xA02C02A0 and sample class 0x7F02FDA8; camera 2026-12-11 (87 samples on the heap while recording).
    """
    words = struct.unpack("<449I", peek(HEAP, 4 * 449))
    spans = [
        (words[1 + 7 * k + 5], words[1 + 7 * k + 6])
        for k in range(64)
        if words[1 + 7 * k] and 0x60000000 <= words[1 + 7 * k + 5] < 0x68000000
    ]
    if not spans:
        raise UnavailableError("the camera does not record: no movie heap")
    lo = (min(a for a, _ in spans) + 0x40000000) & ~3
    hi = (max(b for _, b in spans) + 0x40000004) & ~3
    tag, found = struct.pack("<I", SAMPLE_CLASS), set()
    for at in range(lo, hi, PEEK_MAX):
        data = peek(at, min(PEEK_MAX, hi - at))
        i = data.find(tag)
        while 0 <= i <= len(data) - SAMPLE_SIZE:
            if (
                i % 4 == 0
                and struct.unpack_from("<I", data, i + 0x70)[0] == SAMPLE_SECOND
                and struct.unpack_from("<I", data, i + 0x5C)[0] == VIDEO_CAPACITY
            ):
                found.add(at + i)
            i = data.find(tag, i + 4)
    for first in sorted(found):
        if all(first + k * SAMPLE_SIZE in found for k in range(VIDEO_SAMPLES)):
            return first
    raise UnavailableError(
        f"the camera does not record: {len(found)} video samples, not a row of {VIDEO_SAMPLES}"
    )


def read_samples(peek: Peek, first: int) -> dict[int, tuple[int, int]] | None:
    """Return frame number -> (start address, byte count or 0) of the 60 samples at ``first``, in one peek.

    Args:
        peek: Camera RAM reader.
        first: The address ``find_samples`` returned.

    Returns:
        The table, or None when ``first`` no longer holds the samples.

    Raises:
        UnavailableError: The link failed.

    Example:
        >>> read_samples(link.peek, first)[1201]
        (2737840128, 0)

    Camera:
        Fields +0x50, +0x58, +0x64 and +0x68 of each sample; camera 2026-12-11.
    """
    raw = peek(first, VIDEO_SAMPLES * SAMPLE_SIZE)
    table: dict[int, tuple[int, int]] = {}
    for k in range(VIDEO_SAMPLES):
        at = k * SAMPLE_SIZE
        if (
            struct.unpack_from("<I", raw, at)[0] != SAMPLE_CLASS
            or struct.unpack_from("<I", raw, at + 0x70)[0] != SAMPLE_SECOND
        ):
            return None
        number, start = struct.unpack_from("<II", raw, at + 0x50)
        count, done = struct.unpack_from("<II", raw, at + 0x64)
        if 0x40000000 <= start < 0x80000000:
            start += 0x40000000  # the uncached view, as peek reads it
        if (
            0xA0000000 <= start < 0xC0000000
        ):  # number 0 is a frame too: the numbers wrap at 65,536
            table[number] = (start, count if done == 1 else 0)
    return table


def read_frame_list(
    peek: Peek, since: int = 0
) -> tuple[int, dict[int, tuple[int, int]]] | None:
    """Return the frame list's count and frame number -> (start address, byte count) of its entries, in one peek.

    Only the entries added from the ``since``-th frame on are given (a count ``read_frame_list`` returned before a new
    recording), and never the oldest one, which the camera may be writing over.

    Args:
        peek: Camera RAM reader.
        since: The count before which entries are left out.

    Returns:
        (count, entries), or None when the firmware keeps no frame list (no magic word).

    Raises:
        UnavailableError: The link failed.

    Example:
        >>> read_frame_list(link.peek)
        (5120, {5089: (2773050640, 48195), ...})
    """
    raw = peek(FRAME_LIST, 8 + 16 * FRAME_LIST_ENTRIES)
    magic, count = struct.unpack_from("<II", raw)
    if magic != FRAME_LIST_MAGIC:
        return None
    entries: dict[int, tuple[int, int]] = {}
    for k in range(max(since, count - FRAME_LIST_ENTRIES + 1), count):
        start, size, _, number = struct.unpack_from(
            "<IIII", raw, 8 + 16 * (k % FRAME_LIST_ENTRIES)
        )
        if 0x40000000 <= start < 0x80000000:
            start += 0x40000000  # the uncached view, as peek reads it
        entries[number] = (start, size)
    return count, entries


#: The muxer's track objects: class words, then the sample capacity, chunk capacity, sample count and chunk count at
#: +396..+408 (code 0x7EEAE2C0 and 0x7EEB116A; webcam-2 on the camera: video [53,947, 3,597, 64, 5] 2 s in).
TRACK_CLASSES = {0x7F030DBC: "video", 0x7F030F04: "audio"}
TRACK_TABLE = 396


def find_tracks(peek: Peek) -> dict[str, int]:
    """Return the muxer's video and audio track objects in the movie heap, by name (uncached addresses).

    A track is its class word followed, at +396..+408, by counts within their capacities.

    Args:
        peek: Camera RAM reader.

    Returns:
        "video" and "audio" to the address of each found; a missing name was not found.

    Raises:
        UnavailableError: The link failed.

    Example:
        >>> find_tracks(link.peek)
        {'video': 2692595584, 'audio': 2692596896}

    Camera:
        webcam-2, 2026-12-13: video 0xA07DBF80, audio 0xA07DC4A0.
    """
    words = struct.unpack("<449I", peek(HEAP, 4 * 449))
    found: dict[str, int] = {}
    for k in range(64):
        first, last = words[1 + 7 * k + 5], words[1 + 7 * k + 6]
        if not (words[1 + 7 * k] and 0x60000000 <= first < 0x68000000):
            continue
        lo, hi = (first + 0x40000000) & ~3, (last + 0x40000004) & ~3
        for at in range(lo, hi, PEEK_MAX):
            data = peek(at, min(PEEK_MAX, hi - at))
            for cls, name in TRACK_CLASSES.items():
                i = data.find(struct.pack("<I", cls))
                while i >= 0:
                    if i % 4 == 0 and i + TRACK_TABLE + 16 <= len(data):
                        cap, chunks, n, c = struct.unpack_from(
                            "<4I", data, i + TRACK_TABLE
                        )
                        if 0 < cap < 10_000_000 and n <= cap and c <= chunks:
                            found.setdefault(name, at + i)
                    i = data.find(struct.pack("<I", cls), i + 4)
    return found


def media_state(peek: Peek) -> int:
    """Return the media state the movie start check reads: 0xF000 card ready, 0x1001 no card.

    Example:
        >>> hex(media_state(link.peek))
        '0xf000'

    Camera:
        0xA02B1FA4 (override) and 0xA02B1FA0, read by isTakeEnable 0x7EA928E6; 0xF000 on the camera 2026-12-11.
    """
    override = _word(peek, MEDIA_OVERRIDE) & 0xFFFF
    return override if override != 0xFFFF else _word(peek, MEDIA_STATE) & 0xFFFF


def write_switch(peek: Peek) -> int:
    """Return usb-tools' card-write switch: 0 off, else 1 + the movie writes skipped.

    Example:
        >>> write_switch(link.peek)
        2332

    Camera:
        0xBF0EB7FC (usb-tools-3 and later); 2,331 writes skipped in the 1,119 s run (camera-log usb-tools-5).
    """
    return _word(peek, WRITE_SWITCH)


# --- layer 2: the recorder


class CardNotReady(CameraStateError):
    """The media state is not 0xF000: no card, a full card or a locked card. No movie key was pressed."""


class LowBattery(CameraStateError):
    """The battery is below ``BATTERY_MIN`` % and its voltage agrees: the session would end in the middle."""


class BatteryLevelWrong(CameraStateError):
    """The firmware's battery level is below ``BATTERY_MIN`` % while the voltage reads full: the level word is latched
    wrong, and the firmware refuses the shutter until the camera restarts (camera 2026-12-15: ``pwr level`` 1 with
    vbat8 0xD6; ``prm psave 8`` + ``file reboot`` gave 100 with the same vbat)."""


#: The GUI states where the movie key starts a recording: still live view, and live view while shooting for the
#: computer. A press on the USB screen froze the camera (camera-log usb-tools-2).
LIVE_VIEW, PC_LIVE_VIEW, FOCUSING, AFTER_SHOT = 0x5100, 0x5300, 0x5101, 0x5302
RECORD_STATES = (LIVE_VIEW, PC_LIVE_VIEW)
#: The lowest battery level a session starts with (%).
BATTERY_MIN = 10
#: The lowest vbat8 a charged battery reads: this camera read level 100 at vbat8 0xB7 (2026-12-13). A level below
#: ``BATTERY_MIN`` with vbat8 at or above this disagrees with the voltage. How often an unreadable level is read again.
VBAT8_CHARGED, BATTERY_READS = 0xB7, 3
#: The longest wait for live view after live 0x101 (s); the camera came up in under 3 s in the MTP runs (I).
LIVE_WAIT = 10.0
#: How long the movie key is held, as a hand does, and the time the camera ignores it after a stop (Mark One on the
#: E-M5; the restarts of the camera-log usb-tools-5 runseg took 1.50 to 1.53 s with it).
HOLD, REC_READY = 0.5, 1.5
#: How long the encoder gets to show a new frame after a start press, and to stay still after a stop press (s).
START_WATCH, STOP_WATCH = 3.0, 1.0


def check_battery(cam: Cam) -> None:
    """Refuse a start on a low battery, and only on readings that agree: the level word and the voltage.

    The level word is peeked from the battery task's RAM (``camrecipes.read_power``): no shell answer to garble, and
    no A/D read that races the task. Only a level below ``BATTERY_MIN`` is checked against the voltage (``low_vbat8``).
    With no voltage the session goes on with a "battery unknown" line: vbat8 has no measured low threshold yet.

    Raises:
        LowBattery: the level and the voltage are both low.
        BatteryLevelWrong: the level is low while the voltage reads charged.
        UnavailableError: the link failed.
    """
    level = camrecipes.read_power(cam).level
    if level >= BATTERY_MIN:
        return
    vbat8 = low_vbat8(cam)
    if vbat8 is None:
        cam.say(f"battery unknown: level {level} % and no vbat8; the session goes on")
        return
    raise battery_refusal(level, vbat8)


def low_vbat8(cam: Cam) -> int | None:
    """``pwr vbat``'s vbat8, read only once the level word is already below ``BATTERY_MIN``; None when unreadable.

    The shell read skips the battery task's lock and could hand the task a wrong sample. The task's level only goes
    down, and here it is already low, so this read cannot latch anything new.
    """
    for _ in range(BATTERY_READS):
        try:
            return camrecipes.read_battery(cam).vbat8
        except camprim.ReplyError:
            continue
    return None


def battery_refusal(level: int, vbat8: int) -> LowBattery | BatteryLevelWrong:
    """The error for a level below ``BATTERY_MIN``: BatteryLevelWrong when ``vbat8`` reads charged, else LowBattery."""
    if vbat8 >= VBAT8_CHARGED:
        return BatteryLevelWrong(
            "the camera reports an empty battery while its battery is charged",
            {"pwr level": level, "vbat8": vbat8},
            "switch the camera off and on again, then start again",
        )
    return LowBattery(
        "battery low",
        {"pwr level": level, "vbat8": vbat8},
        "the camera does not charge over USB: unplug the cable, take the battery out, charge it in the "
        "camera's charger and put it back",
    )


class MovieRecorder:
    """The recording that feeds the webcam, over one link: the ``camwebcam.Recorder`` of a real camera.

    Every key press and its release go out together (``deferred_signals``), each with a timed line (``say``).
    """

    def __init__(
        self,
        link: Transport,
        cam: Cam | None = None,
        kept: dict[str, int] | None = None,
    ) -> None:
        """Use ``link``; nothing is sent yet. ``kept`` holds what the first session of a run read before it changed
        it (Debug Log), so a later session after a reconnect writes back the user's value, not its own.
        """
        self.link = link
        self.cam = cam or Cam(link)
        self.first = 0  # the encoder's samples, once a recording made them
        self.tracks: dict[str, int] = (
            {}
        )  # the muxer's track objects, found once a recording made them
        self.kept = {} if kept is None else kept
        #: The firmware the session takes (``check_firmware``).
        self.firmware = Firmware()
        #: The image sensor's (lock, warn, attention) thresholds, once read.
        self.thresholds: tuple[int, int, int] | None = None
        #: Where the user's values wait while a session runs (``JOURNAL_SETTINGS``), so the next start writes them
        #: back after a session that ended without its restore (a killed app, a pulled cable); None: no file.
        self.journal: Path | None = None
        #: True once this session compared the heap peek with ``sc heapshow`` (``heap``).
        self.heap_checked = False
        #: How many times this session sent the backlight off (``keep_dark``).
        self.darks = 0

    # the Recorder protocol

    def peek(self, address: int, length: int) -> bytes:
        """Read camera RAM (0x9484 peek).

        Raises:
            UnavailableError: The link failed.
        """
        return camprim.peek(self.link, address, length)

    def start(self) -> None:
        """Open our session with card writes off, check the camera, and start recording.

        Raises:
            LowBattery: below ``BATTERY_MIN`` %, and the voltage agrees (``check_battery``).
            BatteryLevelWrong: the level is below ``BATTERY_MIN`` % while the voltage reads charged.
            camrecipes.NotInLiveView: no shooting live view within ``LIVE_WAIT`` s.
            CardNotReady: no card, or a card the camera cannot record to.
            camrecipes.CardBusy: the camera still writes a photo.
            WrongFirmware: the camera's firmware has no webcam (``check_firmware``).
            StartError: the firmware has no live operation, or no recording started.
            UnavailableError: the link failed.
        """
        check_firmware(self.peek, self.nolimit, self.firmware)
        answer = camprim.live(self.link, 1 | WRITES_OFF)
        if answer != 0x2001:
            raise StartError(
                f"live answered 0x{answer:04X}: flash the usb-tools-6 build and plug the camera in again"
            )
        self._say(
            "live 0x101: our session, shooting with the cable in, card writes off"
        )
        # first, so a start the camera refuses below still gives back what a killed session left
        self._restore_journal()
        check_battery(self.cam)
        self._mode("after live 0x101")
        self._keep_user_values()
        self._debug_log_on()
        self._screen_dim()
        self._rec_view_off()
        self.delete_empty_movies()
        self._wait_state(RECORD_STATES, LIVE_WAIT)
        self._press_start("start")
        self._mode("recording")
        # after the first frames: an off sent before live view came up did not hold (owner, 2026-12-18)
        self.keep_dark()

    def keep_dark(self) -> None:
        """Switch the monitor's backlight off (``sdk api A11 0``); layer 3 calls this again every ``DARK_EVERY`` s.

        The screen never went dark in a session that sent the off once, right after live 0x101 (owner, 2026-12-18),
        though an off sent in live view after a session made it dark (owner, 22:28 UTC). Inferred cause: A11 sends the display
        brightness codes 15 (off) and 16 (on) through api_disp_Disp_Set_Brightness_Ext (0x7E67B6D2), and the
        camera's own brightness writes (0x7E6785B8, from the display device 0x7EB8D304 and the Backlit LCD level
        0x7E68D92D) set a level 0-14 on the same display, so a write when live view or a recording starts replaces
        the off. The firmware is not changed here, so the session sends the off again.

        Raises:
            UnavailableError: the link failed.
        """
        answer = camprim.backlight(self.link, 0).strip().replace("\n", " / ")
        self.darks += 1
        if self.darks == 1 or "API_SUCCESS" not in answer:
            self._say(f"screen: backlight off ({self.darks}): {answer}")

    def nolimit(self) -> int:
        """Send nolimit mode 0 (0x948A); return the camera's answer: 0x2005 on a firmware without the operation.

        Raises:
            UnavailableError: the link failed.
        """
        return camprim.nolimit(self.link)

    def end_recording(self) -> None:
        """Press the movie key to end the recording, the first half of a planned restart.

        Raises:
            UnavailableError: the link failed.
        """
        self._press("stop (planned restart)")

    def start_recording(self) -> None:
        """Press the movie key to start a recording and return at once; the run sees the new frames.

        Raises:
            CardNotReady: the media state is not ``MEDIA_READY``.
            UnavailableError: the link failed.
        """
        if (media := media_state(self.peek)) != MEDIA_READY:
            raise CardNotReady(
                "the camera has no card it can use (none, full or locked)",
                {"media state": media},
                "the camera needs a card to stream, though the webcam saves nothing to it: unplug the cable, switch "
                "the camera off, put in a card with free space, then plug the cable back in, switch "
                "the camera on, and on its USB screen press up or down to MTP, then press OK",
            )
        if (state := camprim.gui_state(self.link)) not in RECORD_STATES:
            raise camrecipes.NotInLiveView(
                "no start press",
                {"GUI state": state},
                "the run starts the recording once live view is back",
            )
        self._press("start (planned restart)")

    def photo(self) -> bool:
        """Take a photo during the stream: press the shutter fully while the recording runs (the photo ends the
        recording), wait for the card, and go back to live view. The run then starts the next recording, as after a
        planned restart.

        Returns:
            True when the photo was taken; False when the camera did not take it or stayed on its shot screen
            (the reason is logged; the run's restart then starts the recording or gives up and resumes).

        Raises:
            UnavailableError: the link failed.

        Camera:
            Story S7: shutter presses during movie-key recordings caused no hang (results-13) and paused the POC
            stream 3.23 s and 3.61 s (POC run 1, camera 2026-12-13). An end press first made the pause 4.51 s and
            4.40 s (T3, 2026-12-13): its 0.5 s hold and the wait for live view after it. Photos save with card writes
            off, which skips only the movie writer (POC runs 1-3).
        """
        try:
            camrecipes.take_photo(self.cam)
            self._back_to_live()
        except camrecipes.CameraStateError as error:
            self._say(f"photo: {error}")
            return False
        self._say("photo: taken, card idle, live view")
        return True

    def ready(self) -> bool:
        """Return True when a start press starts a recording: GUI 0x5100 or 0x5300 and MOV_TASK ready.

        Raises:
            UnavailableError: the link failed.

        Camera:
            R1d 2026-12-13: after the end press GUI 0x5302 and MOV_TASK 10, 11, then 2 in 0x7E6C48D0 at +0.59 s
            and GUI 0x5300 at +0.77 s; a start press then gave 0x5301, MOV_TASK 5 and 6 (recording) 0.47 s later.
        """
        return (
            camprim.gui_state(self.link) in RECORD_STATES
            and _word(self.peek, MOV_STATE) == MOV_READY
            and _word(self.peek, MOV_FUNCTION) == MOV_FN_READY
        )

    def running(self) -> bool:
        """Return True when the encoder made a frame in the last ``camrecipes.POLL`` * 4 s.

        Raises:
            UnavailableError: the link failed.
        """
        before = self._entries()
        self.cam.wait(camrecipes.POLL * 4)
        return bool(self._entries() - before)

    def frames_left(self) -> int:
        """Return how many frames the recording may still make before the camera ends it (peeks only).

        Raises:
            UnavailableError: the link failed.
        """
        return _word(self.peek, FRAME_LIMIT) - _word(self.peek, FRAMES)

    def lift_limit(self) -> bool:
        """Lift the recording's frame limit with usb-tools-8's nolimit; return True if the camera took it.

        Raises:
            UnavailableError: the link failed.
        """
        answer = camprim.nolimit(self.link)
        self._say(
            f"nolimit: 0x{answer:04X}, frame limit {_word(self.peek, FRAME_LIMIT)}"
        )
        return answer == 0x2001

    def muxer(self) -> str:
        """The muxer's tables and the card-write switch in one short line (peeks only), so every long run shows whether
        a full table (53,947 video samples, about 1,800 s) changes anything. The muxer's stopped flag (its element
        +92) is not read: where the element lies is not known.

        Raises:
            UnavailableError: the link failed.
        """
        if not self.tracks:
            self.tracks = find_tracks(self.peek)
        parts = []
        for name in ("video", "audio"):
            at = self.tracks.get(name)
            if at:
                cap, chunks, n, c = struct.unpack(
                    "<4I", self.peek(at + TRACK_TABLE, 16)
                )
                parts.append(f"{name} {n}/{cap} samples, {c}/{chunks} chunks")
            else:
                parts.append(f"{name} not found")
        return (
            ", ".join(parts) + f", writes skipped {max(0, write_switch(self.peek) - 1)}"
        )

    def battery(self) -> str:
        """The battery task's level word and power source in one short line (``camrecipes.read_power``, by peek);
        vbat8 is added only when the level is below ``BATTERY_MIN`` (``low_vbat8``).

        Raises:
            UnavailableError: the link failed.
        """
        power = camrecipes.read_power(self.cam)
        line = f"level {power.level} %, source 0x{power.source:X}"
        if (
            power.level < BATTERY_MIN
        ):  # already low: the one read that cannot latch anything (low_vbat8)
            vbat8 = low_vbat8(self.cam)
            line += f", vbat8 0x{vbat8:X}" if vbat8 is not None else ", vbat8 unknown"
        return line

    def heap(self) -> dict[str, int]:
        """The system heap's bitmaps as numbers (``camrecipes.read_heap``, one peek). The first call of a session
        also reads ``sc heapshow`` and logs whether the two agree: it comes before the stream's first frame read.

        Raises:
            UnavailableError: the link failed.
        """
        counts = camrecipes.read_heap(self.cam)
        if not self.heap_checked:
            self.heap_checked = True
            try:
                shell = camrecipes.heap_counts(camprim.sc_heapshow(self.link))
            except camprim.ReplyError as error:
                self._say(f"heap: sc heapshow unreadable ({error}); not compared")
                return counts
            differ = {
                k: (v, shell.get(k)) for k, v in counts.items() if shell.get(k) != v
            }
            self._say(
                "heap: the peek matches sc heapshow"
                if not differ
                else f"heap: the peek differs from sc heapshow (peek, shell): {differ}"
            )
        return counts

    def temperature(self) -> camrecipes.Temperature:
        """The camera's temperatures (``camrecipes.read_temperature``); the sensor's thresholds are read once.

        Raises:
            UnavailableError: the link failed.
        """
        reading = camrecipes.read_temperature(self.cam, self.thresholds)
        self.thresholds = (reading.lock, reading.warn, reading.attention)
        return reading

    def trace(self) -> str:
        """The GUI state, MOV_TASK's state and state function, and the media-writing flag, in one short line.

        Raises:
            UnavailableError: the link failed.
        """
        state = _word(self.peek, MOV_STATE)
        function = _word(self.peek, MOV_FUNCTION)
        writing = _word(self.peek, camprim.MEDIA_WRITING)
        return (
            f"GUI 0x{camprim.gui_state(self.link):04X}, MOV_TASK {state} at 0x{function:08X}, "
            f"card writing {writing}"
        )

    def resume(self) -> None:
        """Start recording again after the camera ended it: back to live view first, then the movie key.

        After a shot the camera is in 0x5302, and one movie press takes it to 0x5300 without recording (results-13
        run 1); a half press ends focusing (0x5101).

        Raises:
            camrecipes.NotInLiveView: no live view within ``LIVE_WAIT`` s.
            camrecipes.CardBusy: the camera still writes the photo after ``camrecipes.CARD_WAIT`` s.
            StartError: the recording did not start.
            UnavailableError: the link failed.
        """
        self._back_to_live()
        self._press_start("start (the camera ended the recording)")

    def _back_to_live(self) -> None:
        """Wait for the card, then leave the shot screen or end focusing, and wait for live view.

        Raises:
            camrecipes.NotInLiveView: no live view within ``LIVE_WAIT`` s.
            camrecipes.CardBusy: the camera still writes the photo after ``camrecipes.CARD_WAIT`` s.
            UnavailableError: the link failed.
        """
        if not camrecipes.wait_card_idle(self.cam):
            raise camrecipes.CardBusy(
                "no movie key", {"media writing": 1}, "wait until the photo is saved"
            )
        state = camprim.gui_state(self.link)
        if state == AFTER_SHOT:
            self._press("leave the shot screen")
        elif state == FOCUSING:
            self._keys(Key.SHUTTER_HALF, "end focusing")
        self._wait_state(RECORD_STATES, LIVE_WAIT)

    def finish(self) -> tuple[int, int]:
        """Stop recording if it runs, end our session; return (movie writes skipped, switch word after).

        Raises:
            UnavailableError: the link failed.
        """
        if self.running():
            self._press("stop (end of the session)")
            self.cam.wait(STOP_WATCH)
        self._mode("at the end")
        self._rec_view_back()
        self._screen_back()
        self._debug_log_back()
        self._delete_own_movies()
        if self.journal is not None:
            self.journal.unlink(
                missing_ok=True
            )  # everything is back: nothing for the next start to restore
        skipped = max(0, write_switch(self.peek) - 1)
        camprim.live(self.link, END_SESSION)
        after = write_switch(self.peek)
        self._say(
            f"live 0x200: session ended, {skipped} movie writes skipped, switch word {after}"
        )
        return skipped, after

    def free_bytes(self) -> int:
        """Return the card's free bytes (GetStorageInfo).

        Raises:
            UnavailableError: the link failed.
        """
        return camprim.free_bytes(self.link)

    def close(self) -> None:
        """Give the link back."""
        self.link.close()

    def delete_empty_movies(self) -> list[str]:
        """Delete every 0-byte .MOV file on the card; keep every other file. Return the names deleted.

        Each recording with card writes off leaves a 0-byte MOV. The MTP list shows a session's new files only after
        the next connection, so the files this deletes are those of earlier sessions; at the start of each session
        the list is fresh.

        Raises:
            camrecipes.CardBusy: the camera still writes to the card.
            UnavailableError: the link failed or the camera refused a delete (the files after it are kept).

        Camera:
            The POC's cleanup at a session start deleted 50 empty MOV files and kept the 2 real movies (camera
            2026-12-13, card read in Storage mode afterwards); new MOVs do not show over MTP in the same session
            (results of 2026-12-13, run 4).
        """
        if not camrecipes.wait_card_idle(self.cam):
            raise camrecipes.CardBusy(
                "no delete", {"media writing": 1}, "wait until the photo is saved"
            )
        deleted = []
        for handle in sorted(camprim.object_handles(self.link)):
            info = camprim.object_info(self.link, handle)
            if info.folder or info.size or not info.name.upper().endswith(".MOV"):
                continue
            answer = camprim.delete_object(self.link, handle)
            if answer != 0x2001:
                raise UnavailableError(
                    f"card: {info.name} not deleted (answer 0x{answer:04X}): delete it on the camera"
                )
            deleted.append(info.name)
        self._say(
            f"card: {len(deleted)} empty movie files deleted"
            + (f" ({', '.join(deleted)})" if deleted else "")
            + "; every other file kept"
        )
        return deleted

    # the steps

    def _delete_own_movies(self) -> None:
        """Delete the 0-byte MOVs this session's recordings left, while live still holds our session.

        The movie writer's gate (segment 1, 0x7E6D70C2) skips the writes, not the file's creation, so each writes-off
        recording leaves a 0-byte MOV; objsync puts it in the MTP list, which shows a session's new files only after
        the next connection. A failure is one line: the next start deletes the file (``delete_empty_movies``).

        Raises:
            UnavailableError: the link failed.
        """
        try:
            answer = camrecipes.sync_objects(self.cam)
        except camrecipes.CardBusy as error:
            self._say(
                f"card: the session's empty movie files kept ({error}); the next start deletes them"
            )
            return
        if answer != 0x2001:
            self._say(
                f"card: objsync answered 0x{answer:04X}, the session's empty movie files kept; the next start "
                "deletes them"
            )
            return
        try:
            self.delete_empty_movies()
        except (camrecipes.CardBusy, UnavailableError) as error:
            self._say(f"card: {error}; the next start deletes the rest")

    def _debug_log_on(self) -> None:
        """Set Debug Log On for the session, so the firmware's USB events reach the log; keep the user's value.

        Raises:
            camrecipes.SettingNotSet: the camera read back another value.
            UnavailableError: the link failed.
        """
        camrecipes.write_setting(self.cam, camrecipes.DEBUG_LOG, 1)
        self._say(f"Debug Log On for the session (it was {self.kept['debug log']})")

    def _debug_log_back(self) -> None:
        """Write the user's Debug Log value back (at the end of the session).

        Raises:
            camrecipes.SettingNotSet: the camera read back another value.
            UnavailableError: the link failed.
        """
        if "debug log" in self.kept:
            camrecipes.write_setting(
                self.cam, camrecipes.DEBUG_LOG, self.kept["debug log"]
            )
            self._say(f"Debug Log written back to {self.kept['debug log']}")

    def _save_journal(self) -> None:
        """Write the user's values (``kept``) to ``journal`` before the session runs with its own."""
        if self.journal is None:
            return
        values = {
            name: self.kept[name] for name in JOURNAL_SETTINGS if name in self.kept
        }
        self.journal.parent.mkdir(parents=True, exist_ok=True)
        self.journal.write_text(json.dumps(values) + "\n")

    def _restore_journal(self) -> None:
        """Write back the values a session left in ``journal`` when it ended without its restore; one line each.

        Raises:
            UnavailableError: the link failed.
        """
        if self.journal is None or not self.journal.is_file():
            return
        try:
            left = json.loads(self.journal.read_text())
        except (OSError, ValueError):
            left = {}
        for name, value in left.items():
            info = JOURNAL_SETTINGS.get(name)
            if info is None or not isinstance(value, int):
                continue
            try:
                camrecipes.write_setting(self.cam, info, value)
                self._say(
                    f"restore: {name} back to {value}, which a session that did not end left"
                )
            except (camrecipes.SettingNotSet, PermissionError) as error:
                self._say(
                    f"restore: {name} not written back to {value} ({error}): set it on the camera's menu"
                )
        self.journal.unlink(missing_ok=True)

    def _mode(self, when: str) -> None:
        """Log the shooting mode in use (setting 24, both stores) and the P/A/S/M mode (43); the first read is kept.

        Lab 2026-12-13 on webcam-2 (the top menu's items): 24 is 7 in iAUTO, 9 in SCN, 76 in the movie mode, 3 in P and
        70 in ART; a write of 24 changes the value but not the camera's mode. The camera's Debug Log showed 24 = 76 at
        every start after the webcam sessions (2026-12-13): these lines show which step of a session sets it.

        Raises:
            UnavailableError: the link failed.
        """
        stored = camprim.get_setting(self.link, MODE_IN_USE, stored=True)
        current = camprim.get_setting(self.link, MODE_IN_USE, stored=False)
        dial = camprim.get_setting(self.link, SHOOTING_MODE, stored=True)
        self.kept.setdefault("mode in use", stored)
        named = MODE_NAMES.get(current, "unknown")
        self._say(
            f"mode {when}: in use {current} ({named}), stored {stored}, P/A/S/M {dial}; "
            f"{self.kept['mode in use']} at the first start"
        )

    def _rec_view_off(self) -> None:
        """Set Rec View Off for the session, the user's value kept: after a photo the camera then goes back to live
        view at once, not after showing the picture, and the stream starts the next recording sooner.

        Raises:
            camrecipes.SettingNotSet: the camera read back another value.
            UnavailableError: the link failed.
        """
        camrecipes.write_setting(self.cam, camrecipes.REC_VIEW, camrecipes.REC_VIEW_OFF)
        self._say(f"Rec View Off for the session (it was {self.kept['rec view']})")

    def _rec_view_back(self) -> None:
        """Write the user's Rec View value back (at the end of the session).

        Raises:
            camrecipes.SettingNotSet: the camera read back another value.
            UnavailableError: the link failed.
        """
        if "rec view" in self.kept:
            camrecipes.write_setting(
                self.cam, camrecipes.REC_VIEW, self.kept["rec view"]
            )
            self._say(f"Rec View written back to {self.kept['rec view']}")

    def _keep_user_values(self) -> None:
        """Read the user's values of ``JOURNAL_SETTINGS`` once per run and write them to ``journal`` before the session
        changes any of them, so a session killed at any later step leaves them for the next start to write back.

        Raises:
            UnavailableError: the link failed.
        """
        for name, info in JOURNAL_SETTINGS.items():
            if name not in self.kept:
                self.kept[name] = camprim.get_setting(self.link, info, stored=True)
        self._save_journal()

    def _screen_dim(self) -> None:
        """Dim the monitor (setting 31 to -7, the user's value kept) until the backlight goes off (``keep_dark``): the
        camera does not charge over USB, so the screen is battery the webcam does not need.

        Raises:
            camrecipes.SettingNotSet: the camera read back another brightness.
            UnavailableError: the link failed.
        """
        brightness = camrecipes.MONITOR_BRIGHTNESS
        camrecipes.write_setting(
            self.cam, brightness, camrecipes.DIM_MONITOR[brightness]
        )
        self._say(
            f"screen: brightness {camrecipes.DIM_MONITOR[brightness]} (was {self.kept['brightness']})"
        )

    def _screen_back(self) -> None:
        """Switch the backlight on and write the user's brightness back; say so if the camera did not confirm the light.

        Raises:
            camrecipes.SettingNotSet: the camera read back another brightness.
            UnavailableError: the link failed.
        """
        answer = camprim.backlight(self.link, 1)
        lit = "API_SUCCESS" in answer
        if "brightness" in self.kept:
            camrecipes.write_setting(
                self.cam, camrecipes.MONITOR_BRIGHTNESS, self.kept["brightness"]
            )
        self._say(
            f"screen: backlight on ({'confirmed' if lit else 'NOT confirmed: switch the camera off and on'}), "
            f"brightness back to {self.kept.get('brightness')}, {self.darks} backlight offs sent"
        )

    def _say(self, text: str) -> None:
        """One line with the clock's time, so a run log shows how long each step took."""
        self.cam.say(f"[{self.cam.clock():.2f}] {text}")

    def _wait_state(self, states: tuple[int, ...], wait_for: float) -> None:
        """Wait until the GUI state is one of ``states``.

        Raises:
            camrecipes.NotInLiveView: not within ``wait_for`` s; nothing was pressed.
        """
        end = self.cam.clock() + wait_for
        while (state := camprim.gui_state(self.link)) not in states:
            if self.cam.clock() >= end:
                raise camrecipes.NotInLiveView(
                    "no shooting live view",
                    {"GUI state": state},
                    "switch the camera off, plug the cable in, switch it on, and choose MTP if it asks",
                )
            self.cam.wait(camrecipes.POLL)

    def _press_start(self, why: str) -> None:
        """Check the card, press the movie key, and wait for the encoder; one more press if it did not start.

        Raises:
            CardNotReady: the media state is not ``MEDIA_READY``.
            camrecipes.CardBusy: the camera still writes to the card.
            StartError: no frame came within ``START_WATCH`` s of the second press.
        """
        if (media := media_state(self.peek)) != MEDIA_READY:
            raise CardNotReady(
                "the camera has no card it can use (none, full or locked)",
                {"media state": media},
                "the camera needs a card to stream, though the webcam saves nothing to it: unplug the cable, switch "
                "the camera off, put in a card with free space, then plug the cable back in, switch "
                "the camera on, and on its USB screen press up or down to MTP, then press OK",
            )
        if not camrecipes.wait_card_idle(self.cam):
            raise camrecipes.CardBusy(
                "no movie key", {"media writing": 1}, "wait until the photo is saved"
            )
        self.tracks = {}  # a new recording makes new track objects
        for attempt in range(2):
            before = self._entries()
            self._press(why if not attempt else f"{why}, again")
            end = self.cam.clock() + START_WATCH
            while self.cam.clock() < end:
                if self._entries() - before:
                    return
                self.cam.wait(camrecipes.POLL * 2)
            self.cam.wait(REC_READY)
        raise StartError("the camera did not start recording: " + REPLUG)

    def _entries(self) -> set[tuple[int, int]]:
        """The samples' (frame number, start) pairs now, finding the samples once a recording made them.

        A new frame is a pair that was not there before. The highest number is no sign: a new recording numbers
        from 1 while the samples it has not reached keep the old recording's numbers for 2 s (camera R1 2026-12-13:
        waiting for the highest number to change made a planned restart take 5.28 s).
        """
        if not self.first:
            try:
                self.first = find_samples(self.peek)
            except UnavailableError:
                return set()
        table = read_samples(self.peek, self.first)
        if table is None:  # the samples moved
            self.first = 0
            return set()
        return {(n, v[0]) for n, v in table.items()}

    def _press(self, why: str) -> None:
        """Press and release the movie key."""
        self._keys(Key.MOVIE, why)

    def _keys(self, key: Key, why: str) -> None:
        """Press ``key``, hold ``HOLD`` s, release; one line with both answers."""
        answers = []
        with deferred_signals():
            for level in (0, 1):
                answers.append(camprim.ui_key(self.link, key, _level(level)).strip())
                if not level:
                    self.cam.wait(HOLD)
        self._say(f"key {int(key)} ({why}): {' / '.join(a or '-' for a in answers)}")


def _level(value: int) -> Literal[0, 1]:
    """A key level as ``camprim.ui_key`` takes it."""
    return 0 if value == 0 else 1


#: The settings a session changes and writes back, by their name in ``kept``.
JOURNAL_SETTINGS = {
    "debug log": camrecipes.DEBUG_LOG,
    "brightness": camrecipes.MONITOR_BRIGHTNESS,
    "rec view": camrecipes.REC_VIEW,
}
#: The shooting mode in use (setting 24) and the P/A/S/M mode (43); 24's values for the top menu's items (lab
#: 2026-12-13, webcam-2: each item chosen with MENU and OK, then 24 read in both stores).
MODE_IN_USE, SHOOTING_MODE = 24, 43
MODE_NAMES = {
    7: "iAUTO",
    9: "SCN",
    76: "movie",
    3: "P",
    4: "A",
    5: "S",
    6: "M",
    70: "ART",
}
#: The build label (YYYY.MM.DD in UTF-16) that the build label spec writes into the Firmware screen's text 0x7EBB2FEC + 30,
#: read in the uncached view (lab 2026-12-13, webcam-2: both views read 2027.02.04 in the webcam rebuild's label lab).
LABEL, LABEL_BYTES = 0xBEBB300A, 20
#: The builds with the webcam's firmware side (usb-tools-9 or later: card writes off, live, nolimit), by label. A
#: test checks it against every build description (``webcam_build``). The webcam's own check asks the camera instead
#: (``check_firmware``), so a later build works without a new entry here.
WEBCAM_LABELS = {
    "2027.02.03": "usb-tools-9",
    "2027.02.04": "webcam-2",
    "2027.02.05": "usb-tools-10",
    "2027.02.06": "webcam-3",
    "2027.02.07": "webcam-5",
    "2027.02.08": "usb-tools-11",
    "2027.02.09": "webcam-6",
    "2027.02.10": "usb-tools-12",
    "2027.02.11": "webcam-7",
    "2027.02.15": "webcam-7-pin-hole-wb",
    "2027.02.21": "usb-lcd",
    "2027.02.22": "usb-lcd-frames",
    "2027.02.25": "webcam-8",
    "2027.02.26": "webcam-9",
    "2027.02.27": "webcam-10",
}
#: The firmware a camera needs for the webcam when the installer's own build has none: the pinned webcam build, so the
#: page never names a candidate that is not camera-tested (a candidate's label is still accepted above).
WEBCAM_LABEL = "2027.02.15"
WEBCAM_BUILD = WEBCAM_LABELS[WEBCAM_LABEL]


def webcam_build(specs: Sequence[str]) -> bool:
    """Return True for a build whose specs give the webcam's firmware side (usb-tools-9 or later)."""
    return any(re.search(r"usb-tools-(9|[1-9]\d)\.json$", spec) for spec in specs)


@dataclass(frozen=True)
class Firmware:
    """What to tell a camera whose firmware has no webcam."""

    #: The firmware date to name (the camera's Setup Menu > Firmware shows it), and whether this installer writes it.
    need: str = WEBCAM_LABEL
    installer: bool = False

    @property
    def fix(self) -> str:
        """What to do, in the user's words."""
        if self.installer:
            return (
                f"write EPM2Mod {self.need} to the card with this installer, update the camera from the card as its "
                "steps show, then plug the camera in again"
            )
        return (
            f"the webcam needs EPM2Mod {self.need} or a later webcam firmware (Setup Menu > Firmware shows the date), "
            "which this installer does not write yet"
        )


class WrongFirmware(StartError):
    """The camera's firmware has no webcam."""


def firmware_label(peek: Callable[[int, int], bytes]) -> str | None:
    """The camera's EPM2Mod build label (``2027.02.04``), or None for a firmware without one (Olympus's own).

    Raises:
        StartError: the firmware has no peek operation.
        UnavailableError: the link failed.
    """
    text = peek(LABEL, LABEL_BYTES).decode("utf-16-le", "replace")
    return text if re.fullmatch(r"\d{4}\.\d{2}\.\d{2}", text) else None


def check_firmware(
    peek: Callable[[int, int], bytes],
    nolimit: Callable[[], int],
    firmware: Firmware = Firmware(),
) -> str | None:
    """Return the camera's build label (None for a build without one) when its firmware has the webcam's side.

    The check asks the camera, not a list of labels: nolimit (0x948A) came with usb-tools-9, together with the card
    writes off and live that the webcam needs. Sent with no session of ours it stores nothing and answers 0x2019; a
    firmware without it answers 0x2005 (``camprim.nolimit``).

    Raises:
        WrongFirmware: Olympus's firmware, a build before usb-tools-9, or a firmware without USB operations: the
            sentence says what to install (``firmware.fix``).
        UnavailableError: the link failed.
    """
    try:
        label = firmware_label(peek)
        has = nolimit() != NOT_SUPPORTED
    except StartError:
        raise WrongFirmware(
            f"this camera's firmware has no webcam: {firmware.fix}"
        ) from None
    if not has:
        named = f"EPM2Mod {label}" if label else "Olympus's firmware"
        raise WrongFirmware(
            f"this camera runs {named}, which has no webcam: {firmware.fix}"
        )
    return label


def open_recorder(
    open_link: Callable[[], Transport],
    say: Callable[[str], None],
    kept: dict[str, int] | None = None,
    firmware: Firmware | None = None,
    journal: Path | None = None,
) -> MovieRecorder:
    """Open the camera and return its recorder; nothing is sent beyond the link's own start. Pass the same ``kept``
    to every session of one run.

    Example:
        >>> recorder = open_recorder(lambda: macptp.open_mtp(allow), print)

    Camera:
        As ``MovieRecorder``.
    """
    link = open_link()
    recorder = MovieRecorder(link, Cam(link, say=say), kept)
    if firmware is not None:
        recorder.firmware = firmware
    recorder.journal = journal
    return recorder


#: A normal 1080p movie: at least this many bytes per second recorded (the camera's 1080p is about 2.5 MB/s, 20 Mb/s).
MOVIE_BYTES_PER_S = 1_000_000


def movie_verdicts(
    size: int, seconds: float, data: bytes
) -> list[tuple[str, bool, str]]:
    """Judge a movie the camera recorded with its card writes on (the normal-movie safety check).

    Args:
        size: The file's size from its object information.
        seconds: How long it was recorded.
        data: The file's bytes as read back.

    Returns:
        (check, passed, what was measured) for the size per second, the read-back length and the QuickTime boxes.

    Example:
        >>> [v[0] for v in movie_verdicts(len(mov), 20.0, mov) if not v[1]]
        []

    Camera:
        None: judges bytes already read.
    """
    rate = size / seconds if seconds else 0.0
    return [
        (
            "size",
            rate >= MOVIE_BYTES_PER_S,
            f"{size} B in {seconds:.1f} s = {rate / 1e6:.2f} MB/s",
        ),
        ("read back", len(data) == size, f"{len(data)} of {size} B read"),
        ("ftyp", data[4:8] == b"ftyp", f"bytes 4-8 {data[4:8]!r}"),
        (
            "moov",
            b"moov" in data,
            "a moov box " + ("found" if b"moov" in data else "missing"),
        ),
    ]
