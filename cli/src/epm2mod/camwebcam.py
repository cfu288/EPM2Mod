"""Layer 3 of the camera API: the USB webcam (``epm2mod camera webcam``).

While the camera records a movie, its encoder writes each H.264 frame into RAM and notes it in one of 60 sample
objects (number, start address, byte count). ``FrameReader`` follows those samples with peek and cuts each frame
exactly. ``serve`` gives the frames as they are to the camera extension, which decodes them with the Mac's hardware
(``send_h264``), and as JPEGs (``Decoder``) to OBS or a browser as a motion JPEG stream, made only while one reads it. ``run`` keeps the
stream going: it restarts the recording before the camera's own end, starts it again when the camera ended it, and
opens the camera again after the cable was pulled. Every camera action goes through a ``Recorder`` (layer 2,
``cammovie``); this module only reads RAM.

Following the encoder in RAM is an idea from Mark One by Charlie Gleason (MIT,
https://github.com/superhighfives/mark-one); no Mark One code is copied here.
"""

from __future__ import annotations

import collections
import contextlib
import datetime
import fractions
import http.server
import json
import queue
import re
import statistics
import struct
import sys
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from .camlink import PEEK_MAX, StartError, Transport
from .camshell import deferred_signals
from .cammovie import (
    BATTERY_MIN,
    VIDEO_CAPACITY,
    VIDEO_SAMPLES,
    BatteryLevelWrong,
    CameraStateError,
    Firmware,
    LowBattery,
    ReplyError,
    battery_refusal,
    Temperature,
    WrongFirmware,
    check_firmware,
    find_samples,
    read_frame_list,
    read_samples,
)
from .errors import UnavailableError

Peek = Callable[[int, int], bytes]

#: The access unit delimiter that starts every frame of this encoder.
AUD = b"\x00\x00\x00\x01\x09"
#: The encoder's frame numbers count modulo this (camera long3 2026-12-13: 65,533 was followed by 12; the reader took
#: that for a new recording and lost 0.5 s).
FRAME_WRAP = 65536
#: Seconds from one poll's start to the next: one frame at 29.97 fps, so frames leave as evenly as they come (a 0.1 s
#: pace polled every 133 ms and sent about four frames at once, client gap p95 122 ms in camera task 036).
PACE = 1001 / 30000
#: The camera ends a recording at its frame limit (47,850 frames, about 26.6 min; camera recend2 2026-12-13: count
#: 47,880, limit 47,850, the byte total 1.29 x 2^31 with no effect). A planned restart comes this many frames before
#: it, read every ``FRAMES_CHECK`` s. A ``segment`` above 0 restarts by time instead, for short gap probes.
MARGIN_FRAMES = 1800  # 60 s at 29.97 fps
#: Fewer frames left than this: the limit is the camera's own, and the run lifts it (usb-tools-8 nolimit sets
#: 7,158,278, 66 h).
LIFTED = 1_000_000
#: How often the run logs the battery (s): the level word and the power source, by peek. No voltage is read while the
#: level is full, because the shell's pwr vbat races the battery task (``MovieRecorder.battery``).
BATTERY_CHECK = 60.0
#: The session reports a controller keeps in its folder (``Controller.reports``), the newest.
REPORTS_KEEP = 20


@dataclass(frozen=True)
class Snapshots:
    """When a run snapshots its side effects (``sample``): every ``every`` s, every ``heavy_every`` s during a heavy
    phase, and at each event of ``events``. Each snapshot carries the event that triggered it (``interval`` for the
    timer), the phase and the features the plan turned on. A run's plan overrides this default (``run``).
    """

    every: float = 60.0
    heavy_every: float = 30.0
    #: The phases snapshotted densely: the stream itself, and a photo taken during it.
    heavy: tuple[str, ...] = ("stream", "photo")
    events: tuple[str, ...] = (
        "start",
        "end",
        "wrap",
        "photo",
        "restart",
        "reconnect",
        "state",
        "midpoint",
    )
    #: Features the plan turned on (focus peaking, Level Gauge): tagged on each snapshot.
    features: tuple[str, ...] = ()


#: The default every run takes.
SNAPSHOTS = Snapshots()


#: W4: the longest gap between two served frames of a run with no restart (0.29 s in the camera runs of 2026-12-13,
#: outside the restarts).
GAP_MAX = 0.5
FRAMES_CHECK = 5.0
SEGMENT = 0.0
#: A planned restart: with no new recording this long after the end press, the run starts it as after any end.
RESTART_GIVE_UP = 8.0
#: W13: the longest picture pause for a photo during the stream (s). From the full press to live view is 2.88 s of
#: camera time (T3 2026-12-13: 4.08 s and 4.23 s in all); the webcam design note, section 9.
PHOTO_PAUSE_MAX = 5.0
#: No frame for this long: ask the recorder whether the camera ended the recording (a shutter press does).
STALL = 0.5
#: A stream with no new frame for this long (s) is paused on the page: a photo or a restart.
PAUSED_AFTER = 1.0
#: After the last video app and OBS close the stream, the session stops this many seconds later, unless one opens it
#: again: a mainstream webcam goes off when the last app closes it, and an app switch does not restart the camera.
IDLE_STOP = 10.0
#: Seconds between tries to open the camera again after it left USB.
RETRY = 1.0
#: How many starts in a row the camera may refuse (a CameraStateError) before the session ends with that reason.
START_REFUSALS = 3
#: The errors that end the session at once: a restart cannot help.
FINAL = (LowBattery, BatteryLevelWrong)


class Recorder(Protocol):
    """What ``run`` needs from layer 2: one camera session that records the movie feeding the encoder."""

    #: The session's link (a tether run sends its calls on it, ``Session``).
    link: Transport

    def peek(self, address: int, length: int) -> bytes:
        """Read camera RAM."""

    def photo(self) -> bool:
        """End the recording and take a photo; return True when it was taken and the card is idle again."""

    def start(self) -> None:
        """Open our session with card writes off, wait for live view and start recording."""

    def end_recording(self) -> None:
        """Press the movie key to end the recording (the first half of a planned restart)."""

    def start_recording(self) -> None:
        """Press the movie key to start a recording, and return at once (the second half)."""

    def ready(self) -> bool:
        """Return True when the camera takes a start press: live view and the movie task ready (peeks only)."""

    def running(self) -> bool:
        """Return True while the camera records."""

    def frames_left(self) -> int:
        """Return how many frames the recording may still make before the camera ends it (peeks only)."""

    def lift_limit(self) -> bool:
        """Lift the recording's frame limit (usb-tools-9 nolimit); return True if the camera took it."""

    def nolimit(self) -> int:
        """Send nolimit mode 0 and return the camera's answer: 0x2005 on a firmware without it (``check_firmware``)."""

    def temperature(self) -> Temperature:
        """The camera's temperatures (layer 2 reads them)."""

    def heap(self) -> dict[str, int]:
        """The system heap's bitmaps as numbers: each pool's bits, set bits and longest run of clear bits."""

    def battery(self) -> str:
        """The battery level and raw voltage in one short line."""

    def muxer(self) -> str:
        """The muxer's table counts and the skipped writes in one short line."""

    def trace(self) -> str:
        """The camera's state in one short line, read with peeks only (logged at each change during a restart)."""

    def resume(self) -> None:
        """Start recording again after the camera ended it (a photo, its own limit)."""

    def finish(self) -> tuple[int, int]:
        """Stop recording, end our session; return (movie writes skipped, the switch word after)."""

    def free_bytes(self) -> int:
        """Return the card's free bytes."""

    def close(self) -> None:
        """Give the link back."""


class Jpegs(Protocol):
    """What ``run`` needs from a decoder (``Decoder``, or a stand-in in the tests)."""

    def jpegs(self, unit: bytes) -> list[tuple[bytes, int, int]]:
        """Decode one access unit; return (JPEG, width, height) per frame out."""

    def skip(self) -> None:
        """Units are left out from now on: start again at the next keyframe."""


def keyframe(unit: bytes) -> bool:
    """True for an access unit with an IDR slice: a decoder can start there."""
    i = unit.find(b"\x00\x00\x01")
    while 0 <= i < len(unit) - 3:
        if unit[i + 3] & 0x1F == 5:
            return True
        i = unit.find(b"\x00\x00\x01", i + 3)
    return False


def picture_size(unit: bytes) -> tuple[int, int] | None:
    """The width and height in an access unit's sequence parameter set (H.264, 7.3.2.1.1), without decoding a picture. None
    without one, or in 4:4:4 color, which the camera does not send."""
    start = unit.find(b"\x00\x00\x01")
    while 0 <= start < len(unit) - 7 and unit[start + 3] & 0x1F != 7:
        start = unit.find(b"\x00\x00\x01", start + 3)
    if not 0 <= start < len(unit) - 7:
        return None
    end = unit.find(b"\x00\x00\x01", start + 3)
    body = unit[start + 4 : end if end > 0 else start + 260]
    profile = body[0]
    bits = "".join(f"{b:08b}" for b in body[3:].replace(b"\x00\x00\x03", b"\x00\x00"))
    at = 0

    def fixed(count: int) -> int:
        """The next ``count`` bits."""
        nonlocal at
        at += count
        return int(bits[at - count : at], 2)

    def number() -> int:
        """The next Exp-Golomb number."""
        nonlocal at
        zeros = bits.index("1", at) - at
        at += zeros
        return fixed(zeros + 1) - 1

    def signed() -> int:
        """The next signed Exp-Golomb number: 1, -1, 2, -2 and so on."""
        n = number()
        return (n + 1) // 2 if n % 2 else -(n // 2)

    try:
        number()  # the set's id
        if profile in (100, 110, 122, 244):
            if number() == 3:  # 4:4:4
                return None
            number(), number(), fixed(1)  # the bit depths, the bypass
            if fixed(1):  # scaling lists: six of 16 numbers, two of 64
                for length in (16,) * 6 + (64,) * 2:
                    last = following = 8 * fixed(1)
                    for _ in range(length):
                        if following:
                            following = (last + signed()) % 256
                            last = following or last
        number()  # the length of the frame number
        order = number()
        if order == 0:
            number()
        elif order == 1:
            fixed(1), number(), number()
            for _ in range(number()):
                number()
        number(), fixed(1)  # the reference frames, gaps allowed
        across, down, frames = number() + 1, number() + 1, fixed(1)
        if not frames:
            fixed(1)
        fixed(1)
        left, right, top, bottom = (
            [number() for _ in range(4)] if fixed(1) else (0, 0, 0, 0)
        )
    except ValueError:  # the set is cut short
        return None
    field = 2 - frames
    return 16 * across - 2 * (left + right), field * (16 * down - 2 * (top + bottom))


@dataclass
class Frame:
    """One H.264 access unit: the encoder's frame number, its bytes, and when a poll first read it."""

    number: int
    data: bytes
    seen: float


class FrameReader:
    """Follows the encoder's samples: each ``poll`` returns the frames completed since the last one, cut exactly.

    Frame n is complete once frame n + 1 started. The samples give each frame's start, but a sample's address can lag
    its number by up to 2 s (1 frame in 108, camera task 036: the encoder writes the samples through the CPU cache,
    as Mark One found), so the reader takes the frame boundaries from the bytes. Every frame starts with a delimiter,
    and the next frame starts one byte after the frame ends: a frame ends one byte before the first delimiter after
    its start. Where the encoder wrapped to the start of its ring, no delimiter follows the frame: it ends where the
    bytes stop differing from what the reader read there before (``ram``); its final byte count, where an earlier
    poll saw it (``counts``), settles the last byte. A firmware that keeps a frame list (``read_frame_list``) gives
    each finished frame's start and exact size: the reader gives each listed frame out at the first poll that lists
    it, and cuts by the bytes only a frame the list no longer holds (``unlisted``, after a stall of the reader). A
    frame that
    no longer starts with a delimiter was overwritten before it was read: it counts in ``missed``. A new recording
    numbers its frames from 1 again, while the samples it has not reached yet still hold the old recording's frames
    (camera, runseg): call ``new_recording`` before the recording starts again, and the reader leaves those out.

    The boundary checks follow Mark One by Charlie Gleason (MIT): a delimiter search for the frame's end, and a copy of
    the ring to tell new bytes from old.
    """

    #: Bytes after a frame cut at the ring's wrap that the wrap probe keeps (``wraps``), and when it reads them again
    #: (s after the cut). At most ``WRAPS_KEPT`` records a session: 2,048 records of about 3 KB, more than 50 min.
    PROBE, PROBE_AGAIN, WRAPS_KEPT = 512, 0.1, 2048
    #: The wrap frames ``wrap_numbers`` keeps: about 9 h of a recording (a wrap every 36 frames).
    WRAPS_LISTED = 32768

    #: The bytes of the ring the reader keeps a copy of, centred on the first frame it reads (the camera's ring is
    #: about 2.8 MB, camera task 036).
    RAM = 0x800000

    #: Polls without the frame list's magic word before the reader stops looking for it (about 10 s at 30 polls a
    #: second): a build without the list costs one more peek a poll only that long.
    LIST_TRIES = 300

    def __init__(
        self,
        peek: Peek,
        first: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Follow the samples at ``first`` with ``peek``; nothing is read yet."""
        self.peek, self.first, self.clock = peek, first, clock
        self.last = 0  # the number of the last frame given out; 0 before the first poll
        self.missed = 0
        self.sizes: list[int] = []
        self.stale: set[tuple[int, int]] = set()
        #: Where frame ``last`` + 1 starts (None: not known), and True when a delimiter there showed it.
        self.next: int | None = None
        self.sure = False
        #: The ring's start, where the frame after a wrap starts; the first wrap shows it.
        self.base: int | None = None
        #: How each frame's end was found: listed (the firmware's frame list), next (the next frame's delimiter),
        #: wrap (the copy of the ring), count (the sample's final count), long (none of them: the frame keeps the
        #: bytes after it); stale (polls that waited because a sample still held an address given out before);
        #: dropped (a frame of the first poll's backlog with no end to find: the stream starts after it). At a wrap
        #: where the copy cannot settle the last byte: awaited (cuts at the count an earlier poll saw, ``counts``)
        #: and fallback (cuts at the copy's end, no count seen). With a frame list: unlisted (a frame it did not
        #: hold at its start, cut by the bytes instead).
        self.cuts = dict.fromkeys(
            (
                "listed",
                "next",
                "wrap",
                "count",
                "long",
                "stale",
                "dropped",
                "awaited",
                "fallback",
                "unlisted",
            ),
            0,
        )
        #: The frame list's entries at the last poll, numbered as ``table`` (frame -> start, bytes); True once the
        #: firmware showed a list; the polls that looked for it; the count from which its entries are this
        #: recording's.
        self.listed: dict[int, tuple[int, int]] = {}
        self.has_list, self.list_polls, self.list_since = False, 0, 0
        #: For the frame list's checks (``frame_checks``): the last listed frame given out (number, start, size);
        #: [entries that end one byte before the next listed frame starts, entries that do not]; the listed frames
        #: after which the encoder wrapped (at most ``WRAPS_LISTED``).
        self.last_listed: tuple[int, int, int] | None = None
        self.chain = [0, 0]
        self.wrap_numbers: list[int] = []
        self.list_first: int | None = (
            None  # the count at the first read, until it moves
        )
        #: The frames read before the reader saw the ring's first wrap: they go out with the frames after it, or not
        #: at all when nothing shows where that wrap's frame ends (its bytes after it were never read).
        self.held: list[Frame] = []
        #: Frames are held until the first wrap: at a session's start only (``new_recording`` ends it).
        self.holding = True
        #: The first bytes of each frame given out, by address: a sample that still points there is stale.
        self.given: dict[int, tuple[int, bytes]] = {}
        #: The bytes last read at each address from ``low`` (``known`` 1 where read): the frames cut, and the old
        #: bytes after a frame before a wrap.
        self.low = 0
        self.ram = bytearray()
        self.known = bytearray()
        #: The wrap probe (soak 044: all 6 frames VideoToolbox refused were cut at a wrap, some bytes too long or too
        #: short): one record per frame cut at a wrap, with the ``PROBE`` bytes after its end as read at the cut, the
        #: reader's copy of them, which of those it had read, and the same bytes read again ``PROBE_AGAIN`` s later
        #: (``probe_again``, called after the frames went out).
        self.wraps: list[dict[str, Any]] = []
        #: The final byte counts the polls saw, by frame number: (start address, count). The camera shows a count
        #: for one table read and clears it before the next frame shows, so a wrap cut, which waits for the next
        #: frame, can only use one seen earlier (wrap count notes, 2026-12-19; reading again at the cut stalled each
        #: wrap by about 200 ms in soak 046 and found none).
        self.counts: dict[int, tuple[int, int]] = {}

    def new_recording(self) -> None:
        """Note the samples as they are now: the next recording's frames are the ones that differ.

        Raises:
            UnavailableError: The link failed.
        """
        table = read_samples(self.peek, self.first) or {}
        self.stale = {(n, v[0]) for n, v in table.items()}
        self.last, self.next, self.sure = 0, None, False
        found = read_frame_list(self.peek)
        self.list_since = found[0] if found else 0
        self.counts = {}
        if self.held or self.given:
            # a restart or a photo during the session: its frames go out at once, the ended recording's held ones not
            self.holding, self.held = False, []

    def poll(self) -> list[Frame]:
        """Return the frames completed since the last poll, oldest first.

        Raises:
            UnavailableError: The link failed, or the samples moved (``find_samples`` again).
        """
        table = read_samples(self.peek, self.first)
        if table is None:
            raise UnavailableError("the encoder's samples moved")
        seen = self.clock()
        table = {n: v for n, v in table.items() if (n, v[0]) not in self.stale}
        listed = self._frame_list(table)
        if self.last:
            # the encoder numbers frames modulo 65,536 (camera long3 2026-12-13: 65,533 then 12): count on from last
            table = {self._unwrap(n): v for n, v in table.items()}
            listed = {self._unwrap(n): v for n, v in listed.items()}
        self.listed = listed
        if not table:
            return []
        # numbers that fell far behind the last frame given out: a recording that ``new_recording`` was not told
        # of. The list shows it, the samples may only lag: a sample can still show the frame 60 before, and with the
        # list the reader runs ahead of the samples (soak 047b: 15 false restarts sent 503 frames twice)
        shown = listed if self.has_list else table
        if (
            self.last > VIDEO_SAMPLES
            and shown
            and min(shown) < self.last - VIDEO_SAMPLES
        ):
            table = {n: v for n, v in table.items() if n < self.last - VIDEO_SAMPLES}
            listed = {n: v for n, v in listed.items() if n < self.last - VIDEO_SAMPLES}
            self.listed = listed
            self.last, self.next, self.sure = 0, None, False
            self.counts = {}
            if not table:
                return []  # the new recording's samples show at a later poll
        newest = max(table)
        self.counts.update((n, v) for n, v in table.items() if v[1])
        first = not self.last
        if first:
            self.last = (
                min(table) - 1
            )  # from the recording's first frame, its IDR frame
        elif self.last < min(table) - 1:
            self.missed += min(table) - 1 - self.last
            self.last, self.next, self.sure = min(table) - 1, None, False
        frames: list[Frame] = []
        # the bytes read in this poll from address ``at``, of which the first ``keep`` are kept (``_keep``)
        at, data, keep = 0, b"", 0
        n = self.last + 1
        # a listed frame is complete with its start and size known: it needs neither its next frame nor its sample,
        # whose address lags through the CPU cache (soak 047: a poll later, more at a wrap)
        while n in listed or (n < newest and n in table and n + 1 in table):
            entry = listed.get(n)
            sure, start = self.sure, entry[0] if entry else self._start(table, n)
            if start is None:
                # its sample still holds the address of the frame 60 before: read it at a later poll
                self.cuts["stale"] += 1
                break
            need = entry[1] if entry else len(AUD) + 1
            if not at <= start <= at + len(data) - need:
                self._keep(at, data[:keep])
                at, keep = start, 0
                data = self._read(
                    start,
                    (
                        self._run(listed, n)
                        if entry
                        else self._ahead(table, n, start, newest)
                    ),
                )
            dropped = self.cuts["dropped"]
            unit: bytes | None
            if entry:
                unit, after, used = self._listed(data[start - at :], listed, n)
            else:
                if self.has_list:
                    self.cuts["unlisted"] += 1
                unit, after, used = self._cut(data[start - at :], start, table, n)
            if unit is None:
                self._keep(at, data[:keep])
                at, data, keep = start, self._read(start, self._cap()), 0
                unit, after, used = self._cut(data, start, table, n, final=True)
                if self.cuts["dropped"] > dropped:
                    # their stream would break at this frame: start after it
                    frames.clear()
                    self.held.clear()
            if (
                not sure
                and not entry
                and unit
                and (after is None or after[0] != table[n + 1][0])
            ):
                # a start no delimiter showed needs its end where the next sample says: else it may be another frame
                if self.given:
                    self.cuts["stale"] += 1
                    break
                unit, after, used = b"", None, 0  # the first poll: leave it out
            keep = start - at + used
            self.last = n
            self.next, self.sure = after if after else (None, False)
            if unit and unit.startswith(AUD):
                frames.append(Frame(n, unit, seen))
                self.sizes.append(len(unit))
                self.given[start] = (n, unit[:64])
                if len(self.given) > 2 * VIDEO_SAMPLES:
                    del self.given[next(iter(self.given))]
            elif self.cuts["dropped"] == dropped:
                self.missed += 1
                if first:  # as at ``dropped``: the stream starts after the hole
                    frames.clear()
                    self.held.clear()
            n += 1
        self._keep(at, data[:keep])
        self.counts = {k: v for k, v in self.counts.items() if k > self.last}
        del self.sizes[:-60]
        if self.last > VIDEO_SAMPLES:
            self.stale = set()  # the encoder has used every sample since
        self.held += frames
        self.holding = (
            self.holding
            and not self.has_list  # the list ends every frame: no wrap to wait for
            and self.base is None
            and len(self.held) <= 2 * VIDEO_SAMPLES
        )
        if self.holding:
            return (
                []
            )  # no wrap seen yet (a lap is about 36 frames): more than two laps held means none will come
        frames, self.held = self.held, []
        return frames

    def _start(self, table: dict[int, tuple[int, int]], n: int) -> int | None:
        """Where frame ``n`` starts: where a delimiter showed it; else the ring's start after a wrap, or its sample,
        whichever is not the stale address of the frame 60 before (None: neither)."""
        if self.sure:
            return self.next
        for start in (self.next, table[n][0]):
            if start is not None and not self._old(start, n):
                return start
        return None

    def _ahead(
        self, table: dict[int, tuple[int, int]], n: int, start: int, newest: int
    ) -> int:
        """How much to read from ``start``: through the next delimiter of every frame from ``n`` whose next sample
        lies after it, else the most a frame takes."""
        end = start
        while (
            n < newest
            and n + 1 in table
            and end < table[n + 1][0] <= end + VIDEO_CAPACITY + 1
        ):
            end, n = table[n + 1][0], n + 1
        return end - start + len(AUD) if end > start else self._cap()

    @staticmethod
    def _run(listed: dict[int, tuple[int, int]], n: int) -> int:
        """How much to read from listed frame ``n``'s start: through each listed frame that follows it in the ring."""
        start, end = listed[n][0], sum(listed[n])
        while n + 1 in listed and listed[n + 1][0] == end + 1:
            n += 1
            end = sum(listed[n])
        return end - start

    def _listed(
        self, data: bytes, listed: dict[int, tuple[int, int]], n: int
    ) -> tuple[bytes, tuple[int, bool] | None, int]:
        """Listed frame ``n`` from ``data`` (the bytes from its start), as ``_cut`` returns it: the next frame's start
        where the list holds it."""
        start, size = listed[n]
        if not data.startswith(AUD):
            return b"", None, 0  # overwritten before it was read
        self.cuts["listed"] += 1
        before = self.last_listed
        if before and before[0] == n - 1:
            if (
                start > before[1]
            ):  # the list's own check: the frame starts one byte after the one before ends
                self.chain[before[1] + before[2] + 1 != start] += 1
            elif len(self.wrap_numbers) < self.WRAPS_LISTED:
                self.wrap_numbers.append(
                    n - 1
                )  # the frame before the encoder wrapped to its ring's start
        self.last_listed = (n, start, size)
        after = listed.get(n + 1)
        return data[:size], (after[0], True) if after else None, size

    def _cap(self) -> int:
        """The most bytes a frame read without a known end takes: twice the largest recent frame."""
        return min(2 * max(self.sizes[-30:], default=0x60000), VIDEO_CAPACITY)

    def _cut(
        self,
        data: bytes,
        start: int,
        table: dict[int, tuple[int, int]],
        n: int,
        final: bool = False,
    ) -> tuple[bytes | None, tuple[int, bool] | None, int]:
        """Frame ``n`` from ``data`` (the bytes from its ``start``); where the next frame starts, with True when a
        delimiter there showed it (None: not known); and how many bytes of ``data`` to keep as read (``ram``).

        None for the frame when ``data`` does not show its end and ``final`` is False: read more.
        """
        if not data.startswith(AUD):
            return b"", None, 0  # overwritten: no end to find
        i = data.find(AUD, 1)
        if i > 0 and (
            i == table[n + 1][0] - start or self._new(start + i, data[i : i + 64])
        ):
            self.cuts["next"] += 1
            return data[: i - 1], (start + i, True), i
        count = table[n][1]
        if 0 < count < len(data):
            how, end = "count", count
        else:
            how, end = "wrap", self._new_end(start, data)
            if end >= len(data):
                if not final:
                    return None, None, 0
                if self.holding:
                    self._learn_base(table, n, start)
                    # the ring's first wrap the reader sees, its top never read (camera 036, 038 and 039: 1 frame
                    # each): nothing went out yet, so the stream starts after this frame, at a keyframe
                    self.cuts["dropped"] += 1
                    return b"", None, len(data)
                # nothing shows the end: the frame keeps what follows it
                self.cuts["long"] += 1
                unit = data[: i - 1] if i > 0 else data
                self._probe(n, "long", start, data, len(unit))
                return unit, None, len(unit)
        if how == "wrap" and data[end + 1 : end + 1 + len(AUD)] != AUD:
            # the copy cannot tell the frame's last byte from an equal old byte there (soak 045: 7 of 1,011 wrap
            # cuts 1 byte short): the camera's count can
            address, counted = self.counts.get(n, (0, 0))
            if address == start and 0 < counted < len(data):
                how, end = "count", counted
                self.cuts["awaited"] += 1
            else:
                self.cuts["fallback"] += 1
        self.cuts[how] += 1
        if data[end + 1 : end + 1 + len(AUD)] == AUD:
            return data[:end], (start + end + 1, True), end + 1
        self._learn_base(table, n, start)
        self._probe(n, how, start, data, end)
        # the encoder wrapped: the bytes after the frame stay as they are until the next lap
        return (
            data[:end],
            (self.base, False) if self.base is not None else None,
            len(data),
        )

    def _probe(self, n: int, how: str, start: int, data: bytes, end: int) -> None:
        """Record frame ``n``, cut at ``end`` bytes from ``start`` before a wrap, for the wrap probe: no peek here."""
        if self.has_list or len(self.wraps) >= self.WRAPS_KEPT:
            return  # the list gives every size: nothing to diagnose at a wrap
        at, o = start + end, start + end - self.low
        inside = self.ram and 0 <= o and o + self.PROBE <= self.RAM
        self.wraps.append(
            {
                "number": n,
                "how": how,
                "start": start,
                "bytes": end,
                "count": 0,
                "at": self.clock(),
                "after": data[end : end + self.PROBE].hex(),
                "copy": bytes(self.ram[o : o + self.PROBE]).hex() if inside else "",
                "known": bytes(self.known[o : o + self.PROBE]).hex() if inside else "",
                "again": None,
                "address": at,
            }
        )

    def probe_again(self) -> None:
        """Read again the bytes after each frame cut at a wrap ``PROBE_AGAIN`` s ago (one peek each).

        Raises:
            UnavailableError: The link failed.
        """
        for record in self.wraps[-8:]:
            if (
                record["again"] is None
                and self.clock() - record["at"] >= self.PROBE_AGAIN
            ):
                record["again"] = self._read(record["address"], self.PROBE).hex()
                table = read_samples(self.peek, self.first) or {}
                # the frame's final byte count, if its sample shows it by now
                record["count"] = table.get(record["number"] % FRAME_WRAP, (0, 0))[1]

    def _frame_list(
        self, table: dict[int, tuple[int, int]]
    ) -> dict[int, tuple[int, int]]:
        """The frame list's entries of this recording (``read_frame_list``); {} for a firmware without it.

        Raises:
            UnavailableError: The link failed.
        """
        if not self.has_list and self.list_polls >= self.LIST_TRIES:
            return {}
        self.list_polls += 1
        found = read_frame_list(self.peek, self.list_since)
        if found is None:
            return {}
        if not self.has_list:
            # RAM keeps a list across power-off, also under a build without one: a list counts once a sample shows its
            # newest frame at the same start, or once its count moves
            entries = found[1]
            newest = max(entries) if entries else None
            shown = (
                newest is not None
                and table.get(newest, (None, 0))[0] == entries[newest][0]
            )
            if not shown and self.list_first in (None, found[0]):
                self.list_first = found[0]
                return {}
            self.has_list = True
        return found[1]

    def _learn_base(
        self, table: dict[int, tuple[int, int]], n: int, start: int
    ) -> None:
        """After frame ``n`` (from ``start``) ended in a wrap: note where the next frame starts, the ring's start."""
        if (
            self.base is None
            and table[n + 1][0] < start
            and not self._old(table[n + 1][0], n + 1)
        ):
            self.base = table[n + 1][0]

    def _keep(self, at: int, data: bytes) -> None:
        """Note ``data`` as the bytes at ``at`` (the copy of the ring ``_new_end`` and ``_old`` compare with)."""
        if not data:
            return
        if not self.ram:
            self.low = max(0, at - self.RAM // 2)
            self.ram, self.known = bytearray(self.RAM), bytearray(self.RAM)
        o = at - self.low
        lo, hi = max(o, 0), min(o + len(data), self.RAM)
        if lo < hi:
            self.ram[lo:hi] = data[lo - o : hi - o]
            self.known[lo:hi] = b"\x01" * (hi - lo)

    def _new(self, at: int, data: bytes) -> bool:
        """True if ``data`` at ``at`` differs from the bytes read there before (all known)."""
        o = at - self.low
        if not self.ram or o < 0 or o + len(data) > self.RAM:
            return False
        return (
            0 not in self.known[o : o + len(data)]
            and self.ram[o : o + len(data)] != data
        )

    def _old(self, at: int, n: int) -> bool:
        """True if ``at``, frame ``n``'s address, is the stale one of its sample: frame ``n`` - 60 starts there, its
        first bytes unchanged."""
        if at not in self.given:
            return False  # also for frame 60, whose number - 60 is 0
        number, head = self.given[at]
        return number == n - VIDEO_SAMPLES and self._read(at, len(head)) == head

    def _unchanged(self, at: int, data: bytes) -> bool:
        """True if every byte of ``data`` at ``at`` was read there before, with the same value."""
        o = at - self.low
        if not self.ram or o < 0 or o + len(data) > self.RAM:
            return False
        return (
            0 not in self.known[o : o + len(data)]
            and self.ram[o : o + len(data)] == data
        )

    def _new_end(self, at: int, data: bytes) -> int:
        """Where the frame the encoder wrote last before it wrapped ends in ``data`` (read from ``at``): at the first
        64 bytes that are unchanged since the reader read them. ``len(data)`` when the bytes do not show it.

        A stray changed byte further on (one the reader never read) does not move the end.
        """
        o = at - self.low
        if not self.ram or o < 0 or o + len(data) > self.RAM:
            return len(data)
        for block in range(0, len(data) - 63, 64):
            if self._unchanged(at + block, data[block : block + 64]):
                end = block
                # a frame whose last byte equals the old byte there ends 1 byte short here: a seen count settles it
                while end > 0 and self._unchanged(at + end - 1, data[end - 1 : end]):
                    end -= 1
                return end
        return len(data)

    def _unwrap(self, n: int) -> int:
        """The frame number ``n`` (modulo ``FRAME_WRAP``) that lies nearest the last frame given out."""
        full = self.last - self.last % FRAME_WRAP + n
        if full < self.last - FRAME_WRAP // 2:
            full += FRAME_WRAP
        elif full > self.last + FRAME_WRAP // 2:
            full -= FRAME_WRAP
        return full

    def _read(self, start: int, length: int) -> bytes:
        """Read ``length`` bytes from ``start`` in pieces peek takes (even address and length)."""
        lo, hi = start & ~1, (start + length + 1) & ~1
        data = b"".join(
            self.peek(a, min(PEEK_MAX, hi - a)) for a in range(lo, hi, PEEK_MAX)
        )
        return data[start - lo : start - lo + length]


class Decoder:
    """H.264 access units in, JPEGs out, scaled to ``width`` with the camera's aspect (libavcodec through PyAV)."""

    def __init__(self, width: int) -> None:
        """Make a decoder with no frame threads, so no frame is held back.

        Raises:
            StartError: PyAV is not installed.
        """
        try:
            import av
        except ImportError:
            raise StartError(
                "PyAV is not installed: run `uv sync --extra webcam`"
            ) from None
        self.av: Any = av
        self.ctx = av.CodecContext.create("h264", "r")
        self.ctx.thread_count = 1
        self.width, self.started, self.count = width, False, 0
        self.errors = 0  # units the decoder refused
        self.encoder: Any = None
        #: Flip each frame left to right (the menu bar app's Mirror), for every app that shows the stream.
        self.mirror = False
        self.flip: Any = None

    def jpegs(self, unit: bytes) -> list[tuple[bytes, int, int]]:
        """Decode one access unit; return (JPEG, width, height) per frame out, none before the first IDR frame."""
        if not self.started:
            if not keyframe(unit):
                return []
            self.started = True
        try:
            frames = list(self.ctx.decode(self.av.Packet(unit)))
        except self.av.error.InvalidDataError:
            self.errors += 1
            return []
        return [(self._jpeg(f), f.width, f.height) for f in frames]

    def skip(self) -> None:
        """Units are left out from now on (no motion JPEG client): decode again from the next keyframe."""
        self.started = False

    def _jpeg(self, frame: Any) -> bytes:
        """One decoded frame as a JPEG ``width`` wide."""
        height = round(self.width * frame.height / frame.width / 2) * 2
        if self.encoder is None:
            self.encoder = self.av.CodecContext.create("mjpeg", "w")
            self.encoder.width, self.encoder.height = self.width, height
            self.encoder.pix_fmt = "yuvj420p"
            self.encoder.time_base = fractions.Fraction(1, 30)
            self.encoder.qmin = self.encoder.qmax = 3
        out = frame.reformat(width=self.width, height=height, format="yuvj420p")
        out.pts, self.count = self.count, self.count + 1
        out.time_base = self.encoder.time_base
        if self.mirror:
            if self.flip is None:
                self.flip = self.av.filter.Graph()
                source, sink = self.flip.add_buffer(template=out), self.flip.add(
                    "buffersink"
                )
                flip = self.flip.add("hflip")
                source.link_to(flip)
                flip.link_to(sink)
                self.flip.configure()
            self.flip.push(out)
            out = self.flip.pull()
        return b"".join(bytes(p) for p in self.encoder.encode(out))


class Latest:
    """The newest frames, for every client: the newest JPEG (``put``, ``wait``) for the motion JPEG clients, and the
    H.264 access units from the last keyframe on (``add``, ``units``) for the camera extension.
    """

    #: How many of the newest units a client that fell behind gets exactly (``units``): 2 s.
    RECENT = 60

    def __init__(self) -> None:
        """Start with no frame."""
        self.cond = threading.Condition()
        self.number, self.jpeg = 0, b""
        #: The units added so far, the last keyframe's unit and those after it, and the newest ``RECENT`` units.
        self.count, self.group = 0, list[bytes]()
        self.recent: collections.deque[bytes] = collections.deque(maxlen=self.RECENT)
        #: The motion JPEG clients now: the JPEGs are made only while there is one.
        self.readers = 0
        #: Flip the picture left to right: each unit sent to the camera extension says so (``send_h264``).
        self.mirror = False

    def clear(self) -> None:
        """Drop cached pictures without rewinding any reader's sequence."""
        with self.cond:
            self.jpeg = b""
            self.group.clear()
            self.recent.clear()

    def add(self, unit: bytes) -> None:
        """Add an access unit and wake the clients; none before the first keyframe, which nothing could decode."""
        with self.cond:
            if keyframe(unit):
                self.group = []
            elif not self.group:
                return
            self.group.append(unit)
            self.recent.append(unit)
            self.count += 1
            self.cond.notify_all()

    def units(self, after: int, timeout: float = 5.0) -> tuple[int, list[bytes]] | None:
        """Return (count, units) added after a client's ``after`` (0 for a new client), or None after ``timeout`` s.

        A client gets every unit it missed while ``RECENT`` holds them, across keyframes: the soak of 2026-12-18 lost
        1,904 of 53,021 units when a client given only the units from the last keyframe on woke after a poll that
        added a keyframe and the frames before it. A new client, or one further behind, gets the units from the last
        keyframe on.
        """
        with self.cond:
            if not self.cond.wait_for(
                lambda: bool(self.group) and self.count > after, timeout
            ):
                return None
            new = self.count - after
            if after and new <= len(self.recent):
                return self.count, list(self.recent)[-new:]
            return self.count, list(self.group)

    def put(self, jpeg: bytes) -> None:
        """Make ``jpeg`` the newest frame and wake the clients."""
        with self.cond:
            self.number, self.jpeg = self.number + 1, jpeg
            self.cond.notify_all()

    def wait(self, after: int, timeout: float = 5.0) -> tuple[int, bytes] | None:
        """Return (number, JPEG) of a frame newer than ``after``, or None after ``timeout`` s."""
        with self.cond:
            if not self.cond.wait_for(
                lambda: bool(self.jpeg) and self.number > after, timeout
            ):
                return None
            return self.number, self.jpeg


# Keep synchronization out of the JSON report.
_CLIENTS = threading.Lock()


@dataclass
class Report:
    """What a session measured, for ``--report`` and ``verdicts``. Times are seconds on the session's clock."""

    product: int = 0
    width: int = 0
    height: int = 0
    #: One row per frame given to the clients: encoder number, first seen, given out.
    frames: list[tuple[int, float, float]] = field(default_factory=list)
    #: Keep only about the newest this many rows of ``frames`` (None: all, for ``--report``); the app's server keeps
    #: enough for its rate and the minute samples (``state``, ``sample``).
    keep_frames: int | None = None
    missed: int = 0
    #: How the reader found each frame's end (``FrameReader.cuts``).
    cuts: dict[str, int] = field(default_factory=dict)
    restarts: list[float] = field(default_factory=list)
    reconnects: list[tuple[float, float]] = field(default_factory=list)
    skipped: int = 0
    free_before: int | None = None
    free_after: int | None = None
    switch_after: int | None = None
    #: Frames served to each HTTP client, by its address and User-Agent.
    clients: dict[str, int] = field(default_factory=dict)
    #: The stream's clients connected now, by the same key (the app's own preview asks with ``?preview``).
    active: dict[str, int] = field(default_factory=dict)
    lines: list[tuple[float, str]] = field(default_factory=list)
    ended: str = ""
    #: One row a minute, at the start and at the end: time, temperatures, the firmware's state, battery, rate, gap.
    samples: list[dict[str, Any]] = field(default_factory=list)
    #: The camera's heat warning came on during the session.
    warning: bool = False
    #: The wrap probe's records (``FrameReader.wraps``).
    wraps: list[dict[str, Any]] = field(default_factory=list)
    #: The frame list's checks (``FrameReader.chain``, ``wrap_numbers``) and the units the decoder could not
    #: decode (``Decoder.errors``), for ``frame_checks``.
    chain: list[int] = field(default_factory=lambda: [0, 0])
    wrap_numbers: list[int] = field(default_factory=list)
    decode_errors: int = 0
    #: One row per photo during the stream: asked, frames back (None: the stream did not come back), taken.
    photos: list[tuple[float, float | None, bool]] = field(default_factory=list)
    requested_photos: int = 0

    def reset(self) -> None:
        """Start a fresh report while keeping the clients still reading the stream."""
        with _CLIENTS:
            vars(self).update(
                vars(Report(active=self.active, keep_frames=self.keep_frames))
            )

    def snapshot(self) -> dict[str, Any]:
        """Copy the client maps while stream handlers cannot change them."""
        with _CLIENTS:
            return {
                **vars(self),
                "clients": self.clients.copy(),
                "active": self.active.copy(),
            }

    def save(self, path: Path) -> None:
        """Write the report as JSON."""
        path.write_text(json.dumps(self.snapshot(), indent=1) + "\n")


#: The frame list's soak criteria (the release test plan, FL1-FL5): at least this many entries checked against the
#: next frame's start, this many wrap frames, and the most the median gap before a wrap frame may exceed the others'.
FL_CHAINED, FL_WRAPS, FL_WRAP_GAP = 1000, 100, 0.010


def frame_checks(report: dict[str, Any]) -> list[tuple[str, bool, str]]:
    """Judge a saved report of a firmware with the frame list: FL1-FL5 of the release test plan.

    FL1: no frame number given out twice and none skipped, after the first frame (a restart starts the numbers
    again). FL2: no poll waited for a stale sample, and every frame after the first poll came from the list. FL3: the
    decoder refused no unit. FL4: every list entry checked ends one byte before the next listed frame starts (at
    least ``FL_CHAINED``). FL5: the median gap before a frame given out after a wrap is within ``FL_WRAP_GAP`` of the
    median gap before the others (at least ``FL_WRAPS`` wraps): a wrap frame is the last one before the encoder
    went back to its ring's start.

    Args:
        report: The JSON of ``Report.save`` or ``Report.snapshot``.

    Returns:
        (criterion, passed, what was measured) for FL1 to FL5.

    Example:
        >>> [v[0] for v in frame_checks(json.load(open(path))) if not v[1]]
        []

    Camera:
        None: reads a file. Soak 047c on usb-lcd-frames 2027.02.22 measured what these lines judge.
    """
    rows = report["frames"]
    numbers = [r[0] for r in rows]
    restarts = len(report["restarts"])
    back = [(a, b) for a, b in zip(numbers, numbers[1:]) if b <= a]
    holes = [(a, b) for a, b in zip(numbers, numbers[1:]) if b > a + 1]
    first_poll = sum(1 for r in rows if rows and r[1] == rows[0][1])
    cuts = report["cuts"]
    listed = cuts.get("listed", 0)
    chained, unchained = report.get("chain", [0, 0])
    wraps = set(report.get("wrap_numbers", []))
    before_wrap: list[float] = []
    other: list[float] = []
    for (n0, _, t0), (n1, _, t1) in zip(rows, rows[1:]):
        if (
            n1 == n0 + 1 and t1 > t0
        ):  # the gap before frame n1, which ends where the encoder wrapped
            (before_wrap if n1 in wraps else other).append(t1 - t0)
    gap_w = statistics.median(before_wrap) if before_wrap else 0.0
    gap_o = statistics.median(other) if other else 0.0
    errors = report.get("decode_errors", 0)
    return [
        (
            "FL1",
            len(back) <= restarts and not holes,
            f"{len(numbers)} frames, {len(back)} steps back ({restarts} restarts), holes {holes[:4]}",
        ),
        (
            "FL2",
            cuts.get("stale", 0) == 0 and listed + first_poll >= len(rows),
            f"listed {listed} + first poll {first_poll} of {len(rows)} given out, stale {cuts.get('stale', 0)}",
        ),
        ("FL3", errors == 0, f"{errors} units the decoder refused"),
        (
            "FL4",
            chained >= FL_CHAINED and unchained == 0,
            f"{chained} entries end one byte before the next frame, {unchained} do not",
        ),
        (
            "FL5",
            len(wraps) >= FL_WRAPS and gap_w - gap_o <= FL_WRAP_GAP,
            f"{len(wraps)} wraps; median gap before a wrap frame {1000 * gap_w:.1f} ms, others {1000 * gap_o:.1f} ms",
        ),
    ]


def verdicts(
    report: dict[str, Any], seconds: float = 1000.0
) -> list[tuple[str, bool, str]]:
    """Judge a saved report against the webcam's requirements (the design note of the webcam rebuild, section 1).

    Args:
        report: The JSON of ``Report.save``.
        seconds: The run length W4 needs (1,000 s; a short restart probe asks for less).

    Returns:
        (requirement id, passed, what was measured) for W2, W3, W4, W5, W7, W8, W9 and W14, and W13 when the run
        took photos.

    Example:
        >>> [v[0] for v in verdicts(json.load(open(path))) if not v[1]]
        []

    Camera:
        None: reads a file.
    """
    rows = report["frames"]
    served = [r[2] for r in rows]
    span = served[-1] - served[0] if len(served) > 1 else 0.0
    fps = (len(served) - 1) / span if span else 0.0
    gaps = [b - a for a, b in zip(served, served[1:])]
    gap = max(gaps, default=0.0)
    missed = report["missed"] / max(1, len(rows) + report["missed"])
    delay = statistics.median(r[2] - r[1] for r in rows) if rows else 1.0
    need = {"start", "end"}
    said = {text.split(":")[0] for _, text in report["lines"]}
    return [
        ("W2", report["product"] == 0x012F, f"USB product 0x{report['product']:04X}"),
        (
            "W3",
            (report["width"], report["height"]) == (1920, 1080)
            and fps >= 29.5
            and missed < 0.01,
            f"{report['width']} x {report['height']}, {fps:.2f} fps, {100 * missed:.2f} % missed",
        ),
        (
            "W4",
            span >= seconds and gap <= GAP_MAX and not report["restarts"],
            f"{span:.0f} s, longest gap {gap:.2f} s, {len(report['restarts'])} restarts",
        ),
        (
            "W5",
            report["free_before"] is not None
            and report["free_before"] == report["free_after"]
            and report["skipped"] > 0,
            f"free {report['free_before']} -> {report['free_after']}, {report['skipped']} writes skipped",
        ),
        (
            "W7",
            any(n > 0 for n in report["clients"].values()),
            f"clients {report['clients']}",
        ),
        (
            "W8",
            report["ended"] == "stopped" and report["switch_after"] == 0,
            f"ended {report['ended']!r}, switch word after {report['switch_after']}",
        ),
        ("W9", delay <= 0.05, f"median delay {1000 * delay:.0f} ms"),
        ("W14", need <= said, f"lines {sorted(said)}"),
    ] + _photo_verdicts(report.get("photos", []), report.get("requested_photos", 0))


def _photo_verdicts(
    photos: list[list[Any]], requested: int = 0
) -> list[tuple[str, bool, str]]:
    """W13 for a run with photos (``--tether``): each taken, and the stream back within ``PHOTO_PAUSE_MAX``."""
    if requested and len(photos) != requested:
        return [("W13", False, f"{len(photos)} of {requested} photos")]
    if not photos:
        return []
    pauses = [None if back is None else back - asked for asked, back, _ in photos]
    ok = all(taken for _, _, taken in photos) and all(
        p is not None and p <= PHOTO_PAUSE_MAX for p in pauses
    )
    shown = ", ".join("never" if p is None else f"{p:.2f} s" for p in pauses)
    return [("W13", ok, f"{len(photos)} photos, stream back after {shown}")]


PAGE = (
    b"<!doctype html><title>EPM2Mod webcam</title><style>html,body{margin:0;height:100%;background:#000}"
    b"img{width:100%;height:100%;object-fit:contain}</style><img src=/stream.mjpg>"
)
BOUNDARY = "epm2frame"
#: The User-Agent of the camera extension in EPM2Mod.app: Zoom, Meet or
#: FaceTime reads the stream through it, so it is not counted as OBS.
CAMERA_DEVICE = "EPM2Mod camera extension"
#: The start of the camera helper's sentence when no camera is on USB.
NO_CAMERA = "no Olympus camera"


def send_mjpeg(
    handler: http.server.BaseHTTPRequestHandler, latest: Latest, report: Report
) -> None:
    """Answer one request with the motion JPEG stream until the client leaves.

    A client that connects before the first frame waits for it. ``Report.clients`` counts the frames each client got.

    Args:
        handler: The request being answered.
        latest: Where the frames come from.
        report: Counts the frames.

    Camera:
        None: serves frames already read.
    """
    handler.send_response(200)
    handler.send_header(
        "Content-Type", f"multipart/x-mixed-replace; boundary={BOUNDARY}"
    )
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    with latest.cond:
        latest.readers += 1
    try:
        with _client(handler, report) as who:
            number = 0
            while True:
                got = latest.wait(number)
                if got is None:
                    continue
                number, jpeg = got
                handler.wfile.write(
                    f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpeg)}\r\n\r\n".encode()
                    + jpeg
                    + b"\r\n"
                )
                with _CLIENTS:
                    report.clients[who] = report.clients.get(who, 0) + 1
    finally:
        with latest.cond:
            latest.readers -= 1


def send_h264(
    handler: http.server.BaseHTTPRequestHandler, latest: Latest, report: Report
) -> None:
    """Answer one request with the H.264 stream until the client leaves: the camera extension decodes it.

    Each access unit goes out as its length (4 bytes, big-endian), a flags byte (1: mirror the picture) and the unit
    (Annex B, from a keyframe with its parameter sets on). ``Report.clients`` counts the units each client got.

    Args:
        handler: The request being answered.
        latest: Where the units come from.
        report: Counts the units.

    Camera:
        None: serves frames already read.
    """
    handler.send_response(200)
    handler.send_header("Content-Type", "application/octet-stream")
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    with _client(handler, report) as who:
        count = 0
        while True:
            got = latest.units(count)
            if got is None:
                continue
            count, units = got
            flags = bytes([latest.mirror])
            handler.wfile.write(
                b"".join(struct.pack(">I", len(u)) + flags + u for u in units)
            )
            with _CLIENTS:
                report.clients[who] = report.clients.get(who, 0) + len(units)


@contextlib.contextmanager
def _client(
    handler: http.server.BaseHTTPRequestHandler, report: Report
) -> Iterator[str]:
    """Count one stream client in ``Report.active`` while it reads, by its address and User-Agent; a client that
    leaves ends the stream quietly."""
    who = f"{handler.client_address[0]} {handler.headers.get('User-Agent', '')}".strip()
    if "preview" in handler.path:
        who += " (preview)"
    with _CLIENTS:
        report.clients.setdefault(who, 0)
        report.active[who] = report.active.get(who, 0) + 1
    try:
        yield who
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        with _CLIENTS:
            report.active[who] -= 1


def serve(
    latest: Latest,
    report: Report,
    port: int,
    answer: Callable[[http.server.BaseHTTPRequestHandler], None] | None = None,
) -> http.server.ThreadingHTTPServer:
    """Start the HTTP server on 127.0.0.1:``port`` in a thread and return it.

    ``/`` is a page that shows only the stream (an OBS Browser source). ``/stream.mjpg`` is the motion JPEG stream
    (an OBS Media Source): a client that connects before the first frame waits for it. ``/stream.h264`` is the H.264
    stream for the camera extension (``send_h264``).

    Args:
        latest: Where the frames come from.
        report: Counts the frames each client got (``Report.clients``).
        port: The TCP port.
        answer: Answers each stream request in place of ``send_mjpeg`` (``Controller.stream_to``: it sees each
            client open and close).

    Returns:
        The running server; ``shutdown()`` stops it and frees the port.

    Raises:
        OSError: The port is taken.

    Example:
        >>> server = serve(Latest(), Report(), 8484)

    Camera:
        None: serves frames already read.
    """

    class Handler(http.server.BaseHTTPRequestHandler):
        """One client."""

        def log_message(self, format: str, *args: Any) -> None:
            """Print nothing per request."""

        def do_GET(self) -> None:
            """Serve the page or the stream, to this computer's own names only."""
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            if host not in ("127.0.0.1", "localhost"):
                # a website that points its own name at 127.0.0.1 must not read the picture
                self.send_error(403)
                return
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.send_error(403)
                return
            if self.path == "/":
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(PAGE)))
                self.end_headers()
                self.wfile.write(PAGE)
                return
            if self.path.split("?")[0] not in ("/stream.mjpg", "/stream.h264"):
                self.send_error(404)
                return
            if answer is not None:
                answer(self)
            elif self.path.startswith("/stream.h264"):
                send_h264(self, latest, report)
            else:
                send_mjpeg(self, latest, report)

    server = _Server(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class _Server(http.server.ThreadingHTTPServer):
    """The stream's server: ``shutdown`` also closes the listening socket, so the next session can take the port (the
    2026-12-15 Mac run's tether could not bind 8484 after the soak's ``shutdown``)."""

    def shutdown(self) -> None:
        """Stop serving and free the port."""
        super().shutdown()
        self.server_close()


class Session:
    """The running stream as a tether run sees it (``camtether.Stream``): its link, when to keep quiet, its photos.

    ``photo`` comes from the tether's thread; the stream's thread takes the photo at its next poll.
    """

    def __init__(self) -> None:
        """No recorder yet: ``link`` is None until ``run`` has started one."""
        self.recorder: Recorder | None = None
        self.asked = threading.Event()
        #: True from a restart's end press, or a photo's, until the new recording's frames come.
        self.restarting = False

    def link(self) -> Transport | None:
        """The recorder's link; None while the stream reconnects."""
        recorder = self.recorder
        return None if recorder is None else recorder.link

    def quiet(self) -> bool:
        """True from ``photo`` until the frames come again, and during each restart."""
        return self.asked.is_set() or self.restarting or self.recorder is None

    def photo(self) -> None:
        """Ask the stream for a photo; ``quiet`` is True from now on until the stream is back."""
        self.asked.set()


def run(
    open_recorder: Callable[[], Recorder],
    decoder: Jpegs,
    latest: Latest,
    report: Report,
    stop: threading.Event,
    seconds: float = 0.0,
    say: Callable[[str], None] = print,
    clock: Callable[[], float] = time.monotonic,
    wait: Callable[[float], None] = time.sleep,
    segment: float = SEGMENT,
    session: Session | None = None,
    snapshots: Snapshots = SNAPSHOTS,
) -> None:
    """Stream until ``stop`` is set or ``seconds`` passed (0: no limit); write what happened into ``report``.

    After the camera left USB (an ``UnavailableError``), it opens the camera again every ``RETRY`` s and streams on.

    Args:
        open_recorder: Opens the camera and returns its recorder (layer 2).
        decoder: Turns access units into JPEGs.
        latest: Gets each JPEG.
        report: Gets each frame, restart, reconnect and line.
        stop: Ends the session when set.
        seconds: Run time, 0 for no limit.
        segment: 0 (default): restart ``MARGIN_FRAMES`` before the camera's frame limit; above 0: every ``segment``
            seconds, to measure the restart gap in a short run.
        say: Where the timed lines go (stderr).
        clock, wait: Time, for tests.
        session: Gets the running recorder, for a tether run alongside (``Session``).
        snapshots: When the side effects are snapshotted (``SNAPSHOTS`` unless the run's plan says otherwise).

    Raises:
        StartError: The first start failed: one sentence with the cause and the fix.
        KeyboardInterrupt: Ctrl-C, after the session ended (``finish``).

    Example:
        >>> run(lambda: cammovie.open_recorder(allow), Decoder(1920), Latest(), Report(), threading.Event())

    Camera:
        The loop of the 1,119 s run (camera-log usb-tools-5 on feat/usb-live-view).
    """
    began = clock()
    units: queue.Queue[Frame | None] = queue.Queue()

    def line(text: str) -> None:
        """Say ``text`` with its time and keep it in the report."""
        report.lines.append((clock() - began, text))
        say(f"{clock() - began:8.2f} {text}")

    def worker() -> None:
        """Serve each access unit in order to the camera extension, and its JPEG while a motion JPEG client reads: a decoder
        cannot skip a unit, so it starts again at a keyframe. With no client, no picture is decoded: the first one took a
        Raspberry Pi 1 s, and the camera overwrote the frames that it did not read meanwhile (camera task 105).
        """
        while (frame := units.get()) is not None:
            latest.add(frame.data)
            report.frames.append((frame.number, frame.seen - began, clock() - began))
            if report.keep_frames and len(report.frames) > 2 * report.keep_frames:
                del report.frames[: -report.keep_frames]
            if not latest.readers:
                if not report.width and (size := picture_size(frame.data)):
                    report.width, report.height = size
                if report.width:
                    decoder.skip()
                    continue
            for jpeg, width, height in decoder.jpegs(frame.data):
                latest.put(jpeg)
                report.width, report.height = width, height
            report.decode_errors = getattr(decoder, "errors", 0)

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    first, down, refused = True, 0.0, 0
    try:
        while not stop.is_set():
            try:
                recorder = open_recorder()
            except UnavailableError as error:
                if first:
                    raise
                if not down:
                    down = clock() - began
                    line(f"camera left: {error}; waiting for it")
                wait(RETRY)
                continue
            try:
                if report.free_before is None:
                    report.free_before = recorder.free_bytes()
                early: FrameReader | None
                try:  # the samples of an earlier recording are stale for this one
                    early = FrameReader(
                        recorder.peek, find_samples(recorder.peek), clock
                    )
                    early.new_recording()
                except UnavailableError:
                    early = None  # no samples yet: nothing stale
                recorder.start()
                refused = 0
                if session is not None:
                    session.recorder = recorder
                line(
                    "start: recording, card writes off"
                )  # _stream samples the temperature at once
                opening = "start"
                if down:
                    report.reconnects.append((down, clock() - began))
                    line("reconnect: streaming again")
                    opening = "reconnect"
                first, down = False, 0.0
                _stream(
                    recorder,
                    early,
                    units,
                    report,
                    stop,
                    began,
                    seconds,
                    line,
                    clock,
                    wait,
                    segment,
                    session,
                    snapshots,
                    opening,
                )
                with contextlib.suppress(TooHot, *FINAL):  # the session ends now anyway
                    sample(
                        recorder,
                        report,
                        recorder.battery(),
                        line,
                        clock() - began,
                        recorder.muxer(),
                        "end",
                        "stream",
                        snapshots.features,
                    )
                skipped, report.switch_after = recorder.finish()
                report.skipped += skipped
                report.free_after = recorder.free_bytes()
                report.ended = "stopped"
                line(f"end: recording stopped, {report.skipped} movie writes skipped")
            except KeyboardInterrupt:
                # Ctrl-C in a caller with no stop handler (the e2e soak, camera run 065, 2026-12-24): the camera went on
                # recording and setting 564 read 1 after it. End the session first, a second Ctrl-C held, then stop.
                report.ended = "interrupted"
                try:
                    with deferred_signals():
                        recorder.finish()
                    line(
                        "end: Ctrl-C; the session ended, the camera's settings written back"
                    )
                except (
                    Exception
                ) as late:  # the camera has gone: the journal restores at the next start
                    line(f"end: Ctrl-C; settings not written back now ({late})")
                raise
            except UnavailableError as error:
                # an error ended the session: end it and write the user's settings back while the camera still
                # answers (the 2026-12-13 4 h run ended on an error with nothing restored); when it does not, the
                # journal restores them at the next start
                try:
                    recorder.finish()
                    line(
                        "end: the session ended after an error, the camera's settings written back"
                    )
                except Exception as late:  # the camera has gone: nothing more to send
                    line(
                        f"end: settings not written back now ({late}); the next start restores them"
                    )
                if isinstance(error, TooHot):
                    report.ended = "too hot"
                if isinstance(error, CameraStateError):
                    refused += 1
                if isinstance(error, FINAL) or refused >= START_REFUSALS:
                    report.ended = (
                        "battery level wrong"
                        if isinstance(error, BatteryLevelWrong)
                        else (
                            "battery low"
                            if isinstance(error, LowBattery)
                            else "refused"
                        )
                    )
                    line(f"end: the session ends: {error}")
                if (
                    first
                    or isinstance(error, (TooHot, *FINAL))
                    or refused >= START_REFUSALS
                ):
                    raise
                down = clock() - began
                line(f"camera left: {error}; waiting for it")
                report.ended = "camera left"
            finally:
                if session is not None:
                    session.recorder, session.restarting = None, False
                recorder.close()
            if report.ended == "stopped":
                break
    finally:
        units.put(None)
        thread.join()


#: A restart of the recording, planned or for a photo, as a table: (state, event) -> (next state, actions). The states:
#: streaming; ending (the end press or the photo went out: the recording ends); starting (the start press went out).
#: The events: due (a planned restart is due), photo (asked), ready (the camera takes a start press), frames (the poll
#: gave frames), give up (``RESTART_GIVE_UP`` s after the end press), camera ended (no frame for ``STALL`` s and the
#: encoder stopped). ``_stream`` runs the actions in order; a pair not in the table changes nothing. Frame numbers are
#: no event: the reader is told of the new recording before its start press (``new recording``), so it numbers the
#: new recording's frames from 1, and the first frames after the start press end the restart. The soak of 2026-12-18
#: compared numbers instead, and with the old recording past frame 32,768 the reader took the new recording's frame 1
#: for 65,537 (a wrap): the restart never ended, and the give-up's second start press cost a 4.98 s gap.
RESTART: dict[tuple[str, str], tuple[str, tuple[str, ...]]] = {
    ("streaming", "due"): ("ending", ("end",)),
    ("streaming", "photo"): ("ending", ("photo", "new recording")),
    ("streaming", "camera ended"): ("streaming", ("new recording", "resume")),
    ("ending", "ready"): ("starting", ("new recording", "start")),
    ("ending", "give up"): ("streaming", ("new recording", "resume")),
    ("starting", "frames"): ("streaming", ("done",)),
    ("starting", "give up"): ("streaming", ("new recording", "resume")),
}


def _stream(
    recorder: Recorder,
    early: FrameReader | None,
    units: queue.Queue[Frame | None],
    report: Report,
    stop: threading.Event,
    began: float,
    seconds: float,
    line: Callable[[str], None],
    clock: Callable[[], float],
    wait: Callable[[float], None],
    every: float = SEGMENT,
    session: Session | None = None,
    snapshots: Snapshots = SNAPSHOTS,
    opening: str = "start",
) -> None:
    """Follow one recording session until ``stop`` or ``seconds``; restart and resume the recording as needed."""
    first = find_samples(recorder.peek)
    reader = (
        early
        if early and early.first == first
        else FrameReader(recorder.peek, first, clock)
    )
    reader.wraps = report.wraps  # the wrap probe's records go into the report
    reader.chain, reader.wrap_numbers = (
        report.chain,
        report.wrap_numbers,
    )  # so do the list's checks
    segment = last = clock()
    state = "streaming"  # of ``RESTART``
    ended = 0.0  # when the restart's end press (or photo) went out
    seen = ""  # the last camera state logged during a restart
    checked = clock()  # when the frame count was last read
    lift = True  # False once the camera refused nolimit
    powered = (
        clock() - snapshots.every
    )  # when the side effects were last snapshotted: the first poll does it
    counted: int | None = (
        None  # the video sample count at the last frame check (a drop is a table wrap)
    )
    midpoint = False  # the run's midpoint snapshot is taken

    def snap(event: str, phase: str) -> None:
        """One side-effect snapshot, when ``snapshots`` asks for its event (the timer's always)."""
        if event != "interval" and event not in snapshots.events:
            return
        battery, muxer = recorder.battery(), recorder.muxer()
        line(f"battery: {battery}")
        line(f"muxer: {muxer}")
        sample(
            recorder,
            report,
            battery,
            line,
            clock() - began,
            muxer,
            event,
            phase,
            snapshots.features,
        )

    photo: tuple[float, bool] | None = (
        None  # a photo's restart in progress: when it was asked, taken
    )
    resumed = {
        "give up": "the restart did not start the recording",
        "camera ended": "the camera ended the recording",
    }

    def act(event: str) -> None:
        """Move ``state`` on ``event`` (``RESTART``) and run the actions; log the change."""
        nonlocal state, ended, photo, segment, last
        was = state
        state, actions = RESTART.get((state, event), (state, ()))
        if state != was:
            line(f"restart state: {was} -> {state} ({event})")
        for action in actions:
            if action == "end":
                if session is not None:
                    session.restarting = True
                recorder.end_recording()
                ended = clock()
            elif action == "photo":
                # a photo is a planned restart with the shutter between the end press and the start press
                asked = clock()
                if session is not None:
                    session.restarting = True
                    session.asked.clear()
                taken = recorder.photo()
                line(f"photo: {'taken' if taken else 'not taken'}; recording again")
                photo, ended = (asked, taken), clock()
            elif action == "new recording":
                # the recording has ended: any frames from now on are the next one's, numbered from 1
                reader.new_recording()
            elif action == "start":
                # at once: a fixed wait here cost 1.4 s of picture (camera R1d 2026-12-13)
                recorder.start_recording()
            elif action == "resume":
                if photo is not None:
                    report.photos.append((photo[0] - began, None, photo[1]))
                    photo = None
                recorder.resume()
                line(f"resume: {resumed[event]}; recording again")
                segment = last = clock()
            elif action == "done":
                if photo is not None:
                    report.photos.append((photo[0] - began, clock() - began, photo[1]))
                    line(f"photo: streaming again after {clock() - photo[0]:.2f} s")
                    photo = None
                    snap("photo", "photo")
                else:
                    report.restarts.append(clock() - began)
                    line("restart: planned, before the camera's own end")
                    snap("restart", "stream")
                segment = clock()

    while not stop.is_set() and not (seconds and clock() - began >= seconds):
        if session is not None and session.asked.is_set() and state == "streaming":
            act("photo")
            continue
        due = False
        if state == "streaming" and every > 0:
            due = clock() - segment >= every
        elif state == "streaming" and clock() - checked >= FRAMES_CHECK:
            checked = clock()
            left = recorder.frames_left()
            count = _count(recorder.muxer(), "video")
            if counted is not None and count is not None and count < counted:
                snap("wrap", "stream")  # the muxer's table started again (webcam-5)
            counted = count
            if left < LIFTED and reader.last >= 30 and lift:
                # the camera sets the limit at each start, from the frame count 30 on it stays (camera code 0x7E6EDE08)
                if recorder.lift_limit():
                    line(f"limit: lifted (was {left} frames from the end)")
                    left = recorder.frames_left()
                else:
                    lift = False  # a firmware without nolimit: restart before the limit, as before
                    line(
                        "limit: not lifted by this firmware; the recording restarts before it"
                    )
            due = left <= MARGIN_FRAMES
        phase = "photo" if photo is not None else "stream"
        interval = (
            snapshots.heavy_every if phase in snapshots.heavy else snapshots.every
        )
        if state == "streaming" and clock() - powered >= interval:
            snap(opening if opening else "interval", phase)
            powered, opening = clock(), ""
        # never during a photo or restart: the camera saves and restarts with the link to itself; it comes after
        if (
            state == "streaming"
            and seconds
            and not midpoint
            and clock() - began >= seconds / 2
        ):
            midpoint = True
            snap("midpoint", phase)
        # the reader keeps polling through the restart: the samples hold only 2 s, and a restart that blocked the
        # reader for 5 s lost the new recording's first second (camera R1b 2026-12-13, frames 1-28)
        if due:
            act("due")
        elif state == "ending" and recorder.ready():
            act("ready")
        elif state != "streaming" and clock() - ended >= RESTART_GIVE_UP:
            act("give up")
        elif state == "streaming" and clock() - last > STALL and not recorder.running():
            act("camera ended")
        if state != "streaming" and (now := recorder.trace()) != seen:
            seen = now
            line(f"restart step: {now}")
        polled = clock()
        try:
            frames = reader.poll()
        except UnavailableError as error:
            if "moved" not in str(error):
                raise
            try:
                reader = _follow(recorder.peek, reader, clock)
            except UnavailableError as lost:
                # between two recordings the camera frees the samples and makes new ones: during a restart that
                # is a step, not a lost camera (camera R1c 2026-12-13: "0 video samples" ended the session)
                if state == "streaming" or "does not record" not in str(lost):
                    raise
                wait(PACE)
            continue
        for frame in frames:
            units.put(frame)
        if frames:
            last = clock()
            act("frames")
        reader.probe_again()  # after the frames went out
        report.missed, report.cuts = reader.missed, dict(reader.cuts)
        if session is not None:
            session.restarting = state != "streaming"
        wait(max(0.0, PACE - (clock() - polled)))


#: The image sensor's reading this close to its lock threshold (raw counts; the warn-to-lock span is 0x15 on this body,
#: about 5 C by the inferred model) ends the session before the camera switches itself off.
LOCK_MARGIN = 7


def _count(muxer: str, track: str) -> int | None:
    """A track's sample count from the muxer's line (``video 64/53947 samples``), or None."""
    found = re.search(rf"{track} (\d+)/\d+ samples", muxer)
    return int(found.group(1)) if found else None


#: The pin-time run's stop rule: at least ``STOP_WRAPS`` video table wraps, and the body thermistor flat over the last
#: ``FLAT_MINUTES`` (the least-squares slope of its raw counts under ``FLAT_SLOPE`` counts a minute: one count per ten
#: minutes); ``STOP_CAP`` s at most.
STOP_WRAPS, FLAT_MINUTES, FLAT_SLOPE, STOP_CAP = 2, 15, 0.1, 7200.0


def wraps(samples: list[dict[str, Any]]) -> int:
    """How often the video sample count fell from one sample to the next: the table wrapped (webcam-5)."""
    counts: list[int] = [
        s["video_samples"] for s in samples if s.get("video_samples") is not None
    ]
    return len([1 for a, b in zip(counts, counts[1:]) if b < a])


def raw_slope(
    samples: list[dict[str, Any]], minutes: float = FLAT_MINUTES
) -> float | None:
    """The least-squares slope of the raw body thermistor over the last ``minutes``, in counts a minute; None with
    fewer than 3 samples there or a span under ``minutes``."""
    if not samples:
        return None
    end = samples[-1]["at"]
    rows = [
        (s["at"] / 60, s["body"])
        for s in samples
        if s["at"] >= end - 60 * minutes and s.get("body") is not None
    ]
    if len(rows) < 3 or rows[-1][0] - rows[0][0] < minutes - 1:
        return None
    mean_t = sum(t for t, _ in rows) / len(rows)
    mean_v = sum(v for _, v in rows) / len(rows)
    spread = sum((t - mean_t) ** 2 for t, _ in rows)
    return (
        sum((t - mean_t) * (v - mean_v) for t, v in rows) / spread if spread else None
    )


def stop_rule(samples: list[dict[str, Any]], elapsed: float) -> tuple[str, str]:
    """Decide the pin-time run: ("continue", why), ("pass", why) or ("fail", why), from the samples alone.

    Pass: at least ``STOP_WRAPS`` table wraps and the thermistor flat (``raw_slope`` under ``FLAT_SLOPE`` in size).
    Fail: ``STOP_CAP`` reached first; the reason names the wraps and the slope.
    """
    count, slope = wraps(samples), raw_slope(samples)
    shown = "unknown" if slope is None else f"{slope:+.3f} counts a minute"
    why = f"{count} table wraps, thermistor slope over the last {FLAT_MINUTES} min {shown}"
    flat = slope is not None and abs(slope) < FLAT_SLOPE
    if count >= STOP_WRAPS and flat:
        return "pass", why
    if elapsed >= STOP_CAP:
        return "fail", why + f" at the {STOP_CAP:.0f} s cap"
    return "continue", why


class TooHot(StartError):
    """The camera is about to switch itself off from heat: the session ends first, with its restores."""


def sample(
    recorder: Recorder,
    report: Report,
    battery: str,
    line: Callable[[str], None],
    at: float,
    muxer: str = "",
    event: str = "interval",
    phase: str = "stream",
    features: tuple[str, ...] = (),
) -> None:
    """One temperature sample next to the battery and the muxer's table counts: logged, kept in ``report.samples`` with the last minute's frame
    rate and longest gap, and judged: WARNING is shown, a sensor near its lock threshold ends the session.

    Raises:
        TooHot: the sensor is within ``LOCK_MARGIN`` of the lock threshold, or the firmware says LOCK.
        LowBattery: the firmware's level fell below ``BATTERY_MIN`` and the voltage agrees.
        BatteryLevelWrong: the level fell below ``BATTERY_MIN`` while the voltage reads charged (``battery_refusal``).
        UnavailableError: the link failed.
    """
    reading: Temperature | None
    try:
        reading = recorder.temperature()
        line(f"temperature: {reading.line()}")
    except (
        ReplyError
    ) as error:  # an unreadable answer is not a reason to end the session
        reading = None
        line(f"temperature: unknown ({error})")
    heap = recorder.heap()
    line("heap: " + ", ".join(f"{k} {v}" for k, v in heap.items()))
    # the window since the last snapshot (a minute, half a minute in a heavy phase, or less at an event)
    since = report.samples[-1]["at"] if report.samples else at - BATTERY_CHECK
    seen = [r[1] for r in report.frames if r[1] >= since]
    gaps = [b - a for a, b in zip(seen, seen[1:])]
    vbat = re.search(r"vbat16 0x([0-9A-F]+)", battery)
    vbat8 = re.search(r"vbat8 0x([0-9A-F]+)", battery)
    level = re.search(r"level (\d+) %", battery)
    report.samples.append(
        {
            "at": round(at, 1),
            "body": reading and reading.body,
            "body_celsius": reading and reading.body_celsius,
            "sensor": reading and reading.sensor,
            "level": reading and reading.level,
            "state": reading and reading.state,
            "warn": reading and reading.warn,
            "lock": reading and reading.lock,
            # the firmware's battery level word and the voltage, each sample: a level that disagrees shows here
            "battery_level": int(level.group(1)) if level else None,
            "vbat16": int(vbat.group(1), 16) if vbat else None,
            "vbat8": int(vbat8.group(1), 16) if vbat8 else None,
            "fps": (
                round((len(seen) - 1) / (seen[-1] - seen[0]), 2)
                if len(seen) > 1 and seen[-1] > seen[0]
                else 0.0
            ),
            "gap": round(max(gaps, default=0.0), 3),
            "heap": heap,
            # the muxer's video and audio sample counts (a drop is a table wrap, webcam-5) and the reconnects so far
            "video_samples": _count(muxer, "video"),
            "audio_samples": _count(muxer, "audio"),
            "reconnects": len(report.reconnects),
            # what triggered this snapshot, the phase, the features the plan turned on
            "event": event,
            "phase": phase,
            "features": list(features),
        }
    )
    if level and int(level.group(1)) < BATTERY_MIN and not vbat8:
        line(
            "battery unknown: the level is low and vbat8 is unreadable; the session goes on"
        )
    elif level and vbat8 and int(level.group(1)) < BATTERY_MIN:
        refusal = battery_refusal(int(level.group(1)), int(vbat8.group(1), 16))
        line(f"battery: {refusal}; ending the session")
        raise refusal
    if reading is None:
        return
    if reading.state == "LOCK" or reading.sensor <= reading.lock + LOCK_MARGIN:
        line(
            "temperature: the sensor is near the camera's heat shutdown; ending the session first"
        )
        raise TooHot(
            "the camera became too hot, so the webcam stopped before the camera would switch itself off: let it "
            "cool for 30 minutes out of the sun, then select Start"
        )
    if reading.state == "WARNING" or reading.level >= 2:
        report.warning = True
    if len(report.samples) > 1 and report.samples[-2]["state"] != reading.state:
        report.samples[-1]["event"] = (
            "state" if event == "interval" else f"{event}, state"
        )


def _follow(peek: Peek, old: FrameReader, clock: Callable[[], float]) -> FrameReader:
    """A reader on the samples' new place that goes on from ``old``'s last frame and counts, with what it knows of
    the encoder's ring (the same ring): no wait for a wrap after a photo."""
    reader = FrameReader(peek, find_samples(peek), clock)
    reader.last, reader.missed, reader.cuts, reader.wraps = (
        old.last,
        old.missed,
        old.cuts,
        old.wraps,
    )
    reader.base, reader.low, reader.ram, reader.known = (
        old.base,
        old.low,
        old.ram,
        old.known,
    )
    return reader


class OnDemand:
    """A decoder made at the first motion JPEG client (OBS, the menu's preview), so a session that only the camera
    extension reads never needs PyAV, and the app never downloads it for one."""

    def __init__(
        self, make: Callable[[], Jpegs], latest: Latest, say: Callable[[str], None]
    ) -> None:
        """Call ``make`` when ``latest`` first has a reader; ``say`` gets the reason when it fails."""
        self.make, self.latest, self.say = make, latest, say
        self.decoder: Jpegs | None = None
        self.failed = False
        #: Flip each frame left to right, passed on to the decoder.
        self.mirror = False

    def jpegs(self, unit: bytes) -> list[tuple[bytes, int, int]]:
        """Decode one access unit once a motion JPEG client reads; before that, none."""
        if self.decoder is None:
            if self.failed or not self.latest.readers:
                return []
            try:
                self.decoder = self.make()
            except UnavailableError as error:
                # the camera extension's stream goes on; only the motion JPEG clients get no pictures
                self.failed = True
                self.say(f"motion JPEG: {error}")
                return []
        if isinstance(self.decoder, Decoder):
            self.decoder.mirror = self.mirror
        return self.decoder.jpegs(unit)

    def skip(self) -> None:
        """Units are left out from now on: the decoder starts again at the next keyframe."""
        if self.decoder is not None:
            self.decoder.skip()


class Controller:
    """One webcam session at a time, for the app: start, stop, its state, and its frames (``latest``).

    ``state`` is one of idle, starting, streaming, waiting (the camera left), stopping, stopped and error; with
    error, ``error`` is the sentence that says what to do.
    """

    def __init__(
        self,
        open_recorder: Callable[[], Recorder],
        make_decoder: Callable[[int], Jpegs],
        clock: Callable[[], float] = time.monotonic,
        wait: Callable[[float], None] = time.sleep,
        port: int = 8484,
        reports: Path | None = None,
    ) -> None:
        """Use ``open_recorder`` for each session and ``make_decoder(width)`` for its decoder, and serve the stream
        for OBS on 127.0.0.1:``port`` (0: any free port, for tests); nothing starts yet. ``reports``: the folder
        that gets each session's report when it ends (``save_report``); None: none is saved.
        """
        self.reports = reports
        #: The session's start in UTC, the name of its report file.
        self.started = ""
        self.open_recorder, self.make_decoder = open_recorder, make_decoder
        self.clock, self.wait = clock, wait
        self.latest, self.report = Latest(), Report(keep_frames=3600)  # 2 min at 30 fps
        #: The stream for OBS on ``STREAM_PORT``, from the first start on (one address for every session).
        self.port = port
        self.server: http.server.ThreadingHTTPServer | None = None
        self.status, self.error, self.width = "idle", "", 1920
        #: The kind of the error: "firmware" when the camera needs other firmware (the page offers the installer).
        self.problem = ""
        #: The firmware the sessions take, for the page's line before Start (``make_webcam`` sets this installer's).
        self.firmware = Firmware()
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.lock = threading.Lock()
        # Serialize camera ownership changes. The worker never needs this lock to finish.
        self.lifecycle = threading.RLock()
        #: The session's start on ``clock``, from its first line: how old its last frame is (``paused``).
        self.began: float | None = None
        #: Stream requests since the app started; a close stops the session only if no request came after it.
        self.opens = 0
        #: Why a video app may not start a session now ("" when it may): the app's other camera user.
        self.refuse: Callable[[], str] = lambda: ""
        #: A video app or OBS read this session: when the last one leaves, the session stops (``_idle_stop``).
        self.used = False
        #: Seconds from the last client's close to the stop (``IDLE_STOP``).
        self.grace = IDLE_STOP
        #: Why the last session stopped: "no app" when no app used the camera any more; "" for Stop.
        self.ended = ""
        #: The setup's camera check (``check``): status "" (not run), checking, ok or error, with the error's
        #: sentence and its kind (firmware, no-camera or "").
        self.checked: dict[str, str] = {"status": "", "error": "", "problem": ""}
        #: When a video app last opened the stream (``clock``), or None.
        self.last_call: float | None = None
        #: Flip the picture left to right (``set_mirror``), and the running session's decoder.
        self.mirror = False
        self.decoder: OnDemand | None = None

    def listen(self, tries: int = 1) -> bool:
        """Serve the stream from now on, so a video app that opens EPM2Mod E-PM2 starts a session (``_call``);
        False, with the error, when another program holds the address. ``tries``: attempts 0.5 s apart (the menu
        bar app frees the address when the app's launcher starts a server).
        """
        for attempt in range(tries):
            if self.server is not None:
                break
            try:
                self.server = serve(self.latest, self.report, self.port, self.stream_to)
            except OSError:
                if attempt + 1 < tries:
                    time.sleep(0.5)
                    continue
                self.status = "error"
                self.error = (
                    "another program already uses the webcam's address: quit any other EPM2Mod, then "
                    "open EPM2Mod again"
                )
                return False
        return True

    def stream_to(self, handler: http.server.BaseHTTPRequestHandler) -> None:
        """Send the stream to one client until it leaves, and follow its open and close (``_open``, ``_close``).

        The page's own preview (``?preview``) is not followed: it neither starts nor keeps a session.
        """
        send = send_h264 if handler.path.startswith("/stream.h264") else send_mjpeg
        if "preview" in handler.path:
            send(handler, self.latest, self.report)
            return
        agent = handler.headers.get("User-Agent", "")
        self._open(agent)
        try:
            send(handler, self.latest, self.report)
        finally:
            self._close(agent)

    def _open(self, agent: str) -> None:
        """A client opened the stream. The camera extension's request means a video app opened EPM2Mod E-PM2: start a
        session at the chosen size, unless one runs or the last one ended in an error (Try again on the page starts
        it). A Stop during the call does not come back here: the extension keeps its request open.
        """
        with self.lifecycle:
            self.opens += 1
            call = CAMERA_DEVICE in agent
            if call:
                self.last_call = self.clock()
            # a refusal for another camera user ("busy") is gone once that user is: the next open tries again
            if call and (self.status in ("idle", "stopped") or self.problem == "busy"):
                try:
                    self.start(self.width)
                except ValueError as error:
                    with self.lock:
                        self.status, self.error, self.problem = (
                            "error",
                            str(error),
                            "busy",
                        )
            self.used = True
            self.log(
                f"open: {'a video app' if call else 'OBS'} ({agent or 'no User-Agent'})"
            )

    def _close(self, agent: str) -> None:
        """A client closed the stream; when it was the last one, stop the session ``grace`` s later (``_idle_stop``)."""
        with self.lifecycle:
            state = self.state()
            self.log(
                f"close: {'a video app' if CAMERA_DEVICE in agent else 'OBS'} left, "
                f"{state['calls']} calls and {state['viewers']} viewers remain"
            )
            if self.used and state["calls"] + state["viewers"] == 0:
                threading.Thread(
                    target=self._idle_stop,
                    args=(self.opens, self.stop_event),
                    daemon=True,
                ).start()

    def _idle_stop(self, opens: int, session: threading.Event) -> None:
        """Stop the session that ran at the last close, if no client opened the stream in the ``grace`` s since and
        none reads it now."""
        if session.wait(
            self.grace
        ):  # real time, also in tests; a Stop meanwhile ends the wait
            return
        with self.lifecycle:
            # a client that opened just before the close (``opens`` already counted it) reads now: CI run 49949334102
            state = self.state()
            if (
                opens != self.opens
                or session is not self.stop_event
                or self.status not in ("starting", "streaming", "waiting")
                or state["calls"] + state["viewers"] > 0
            ):
                return
            self.log(
                f"auto-stop: no app used the camera for {self.grace:g} s; stopping, the camera's settings go back"
            )
            self.ended = "no app"
            self.stop()

    def set_mirror(self, on: bool) -> None:
        """Flip the picture left to right from now on, also in a running session."""
        self.mirror = self.latest.mirror = on
        if self.decoder is not None:
            self.decoder.mirror = on

    def check(self) -> None:
        """Check the camera for the setup in a thread: open it, read its firmware (peeks only) and close it. A running
        session passes at once.
        """
        with self.lifecycle, self.lock:
            refused = self.refuse()
            if refused:
                raise ValueError(refused)
            if self.checked["status"] == "checking":
                return
            if self.thread is not None and self.thread.is_alive():
                self.checked = {"status": "ok", "error": "", "problem": ""}
                return
            self.checked = {"status": "checking", "error": "", "problem": ""}
        threading.Thread(target=self._check, daemon=True).start()

    def _check(self) -> None:
        """The check of ``check``; its result goes to ``checked``."""
        try:
            recorder = self.open_recorder()
            try:
                check_firmware(recorder.peek, recorder.nolimit, self.firmware)
            finally:
                recorder.close()
            self.checked = {"status": "ok", "error": "", "problem": ""}
        except (UnavailableError, OSError) as error:
            problem = (
                "firmware"
                if isinstance(error, WrongFirmware)
                else "no-camera" if NO_CAMERA in str(error) else ""
            )
            self.checked = {"status": "error", "error": str(error), "problem": problem}

    def log(self, text: str) -> None:
        """One session line in the report (on the session's clock) and in the app's log (start.log)."""
        at = self.clock() - self.began if self.began is not None else 0.0
        self.report.lines.append((at, text))
        print(f"webcam: {at:8.2f} {text}", file=sys.stderr, flush=True)

    def choose(self, width: int) -> None:
        """The size the next session takes, also when a video app starts it; a running session keeps its own.

        Raises:
            ValueError: a width other than 1920, 1280 or 640.
        """
        if width not in (1920, 1280, 640):
            raise ValueError(f"width {width}: choose 1920, 1280 or 640")
        with self.lifecycle:
            if self.thread is None or not self.thread.is_alive():
                self.width = width

    def start(self, width: int = 1920) -> None:
        """Start a session in a thread; nothing happens while one runs.

        Raises:
            ValueError: an unsupported width or another camera owner.
        """
        if width not in (1920, 1280, 640):
            raise ValueError(f"width {width}: choose 1920, 1280 or 640")
        with self.lifecycle:
            if self.thread is not None and self.thread.is_alive():
                return
            refused = self.refuse()
            if refused:
                raise ValueError(refused)
            if self.checked["status"] == "checking":
                raise ValueError(
                    "The setup is checking the camera. Try again when it finishes."
                )
            self.latest.clear()
            self.stop_event = threading.Event()
            # the clients connected now stay counted: a call that opened the camera before this session reads it
            self.report.reset()
            with _CLIENTS:
                active = self.report.active.copy()
            self.width, self.began, self.ended = width, None, ""
            self.started = datetime.datetime.now(datetime.timezone.utc).strftime(
                "%Y-%m-%dT%H-%M-%SZ"
            )
            # a call or OBS reading already: its close stops this session too
            self.used = any(
                n and not who.endswith("(preview)") for who, n in active.items()
            )
            if not self.listen():
                return
            self.status, self.error, self.problem = "starting", "", ""
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def stop(self) -> None:
        """End the session (the recording stops, the card writes come back) and wait for it."""
        with self.lifecycle:
            with self.lock:
                thread = self.thread
                if thread is None or not thread.is_alive():
                    self.latest.clear()
                    return
                self.status = "stopping"
                self.stop_event.set()
            thread.join()

    def state(self) -> dict[str, Any]:
        """The session's state for the page: status, error, width, the frame rate of the last 2 s, the stream's
        address for OBS (``/stream.mjpg`` a Media Source, ``/`` a Browser Source), its viewers (OBS) and its calls
        (the camera for Zoom, Meet and FaceTime).
        """
        # Two seconds at 30 fps plus headroom, independent of the soak duration.
        recent = self.report.frames[-120:]
        rows = [r for r in recent if r[2] >= recent[-1][2] - 2.0]
        with _CLIENTS:
            active = self.report.active.copy()
        fps = (
            (len(rows) - 1) / (rows[-1][2] - rows[0][2])
            if len(rows) > 1 and rows[-1][2] > rows[0][2]
            else 0.0
        )
        return {
            "status": self.status,
            # the setup's camera check (``check``)
            "check": dict(self.checked),
            # why the last session stopped: "no app" (no app used the camera any more) or "" (Stop)
            "ended": self.ended,
            # the firmware date the webcam needs, and whether this installer writes it (the page's line before Start)
            "firmware": {
                "need": self.firmware.need,
                "installer": self.firmware.installer,
            },
            "error": self.error,
            "problem": self.problem,
            # the camera's heat warning is on (the session goes on); the last temperature sample
            "warning": self.report.warning,
            "temperature": self.report.samples[-1] if self.report.samples else None,
            # the body temperature of the session's last sample (about once a minute; inferred °C), for the menu
            "celsius": (
                self.report.samples[-1].get("body_celsius")
                if self.report.samples
                and self.status in ("starting", "streaming", "waiting")
                else None
            ),
            # the card's free bytes before and after the session, and the movie writes it skipped (card writes off)
            "free_before": self.report.free_before,
            "free_after": self.report.free_after,
            "skipped": self.report.skipped,
            "width": self.width,
            "mirror": self.mirror,
            "fps": round(fps, 1),
            # no frame for over a second while streaming: the camera saves a photo, or restarts its recording
            "paused": self.status == "streaming"
            and self.began is not None
            and bool(recent)
            and self.clock() - self.began - recent[-1][2] > PAUSED_AFTER,
            "address": (
                f"http://127.0.0.1:{self.server.server_address[1]}"
                if self.server is not None
                else f"http://127.0.0.1:{self.port}"
            ),
            "viewers": sum(
                n
                for who, n in active.items()
                if not who.endswith("(preview)") and CAMERA_DEVICE not in who
            ),
            # the camera for Zoom, Meet and FaceTime reading the stream: a call shows the picture
            "calls": sum(n for who, n in active.items() if CAMERA_DEVICE in who),
        }

    def _said(self, text: str) -> None:
        """Follow the session's timed lines into ``status``."""
        words = text.split(maxsplit=1)
        line = words[1] if len(words) > 1 else ""
        if self.began is None:
            with contextlib.suppress(ValueError, IndexError):
                self.began = self.clock() - float(words[0])
        if line.startswith(("start:", "reconnect:")):
            self.status = "streaming"
        elif line.startswith("camera left:") and self.status != "stopping":
            self.status = "waiting"

    def _run(self) -> None:
        """One session, until ``stop``; an error that ends it becomes ``error``."""
        try:
            width = self.width
            self.decoder = OnDemand(
                lambda: self.make_decoder(width), self.latest, self.log
            )
            self.set_mirror(self.mirror)
            run(
                self.open_recorder,
                self.decoder,
                self.latest,
                self.report,
                self.stop_event,
                say=self._said,
                clock=self.clock,
                wait=self.wait,
            )
            self.status = "stopped"
        except (UnavailableError, PermissionError) as error:
            self.status, self.error = "error", str(error)
            if isinstance(error, WrongFirmware):
                self.problem = "firmware"
            elif isinstance(error, TooHot):
                self.problem = "heat"
        finally:
            self.latest.clear()
            self.save_report()

    def save_report(self) -> None:
        """Write the ended session's state and report to ``reports``/<UTC start>.json and keep the newest
        ``REPORTS_KEEP``: a server that exits right after the session (the menu bar app's) loses neither.
        """
        if self.reports is None:
            return
        path = self.reports / f"{self.started}.json"
        self.log(f"report: {path}")
        try:
            self.reports.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(  # one row per frame and the wrap records stay out: a day of calls filled MBs
                    {
                        "state": self.state(),
                        "report": {
                            k: v
                            for k, v in self.report.snapshot().items()
                            if k not in ("frames", "wraps", "wrap_numbers")
                        },
                    }
                )
                + "\n"
            )
            for old in sorted(self.reports.glob("*.json"))[:-REPORTS_KEEP]:
                old.unlink()
        except OSError as error:
            print(f"webcam: report not saved: {error}", file=sys.stderr, flush=True)
