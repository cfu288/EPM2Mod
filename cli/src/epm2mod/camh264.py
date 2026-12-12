"""USB live view from the movie encoder's H.264 stream (``epm2mod camera live``, the default source).

While the camera records a movie, its encoder writes the H.264 stream (Annex B, an access unit delimiter before each
frame) into the start of the AV work area, whose address the pool table's word ``RING_ENTRY`` holds (0xA52B2400 on
the camera, 2026-12-11); at the end of the video part it starts again at the beginning. Two readers follow it with
peek. ``Samples`` reads the encoder's own record of each frame (its 60 video sample objects: number, start, size;
camera-tested 2026-12-11) and is used whenever they are found. ``Ring`` is the fallback: no write pointer is known,
so it keeps a copy of every byte it read (``mirror``) and takes as new only the bytes that differ from that copy.

``Recorder`` confirms that live view runs (the pages change), checks the card, presses the movie button, and presses
it once more at the end, whatever ends the session: a press on the camera's USB screen froze the camera in a
recording until its battery came out (camera, 2026-12-11). Before the recorder's own limit (about 26 minutes) it
stops and starts the recording again. With usb-tools-3 and live's writes-off bit, the recording writes nothing to
the card.

The decoder is libavcodec through PyAV, one frame at a time with no frame threads, so a frame is out as soon as its
access unit is in. Following the stream in RAM while the camera records is an idea from Mark One by Charlie Gleason
(MIT, https://github.com/superhighfives/mark-one); no Mark One code is copied here.
"""

from __future__ import annotations

import contextlib
import fractions
import queue
import re
import struct
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

from .camlink import HIGH, LOW, PEEK_MAX, WRITES_OFF_WORD, StartError, Transport
from .camlive import PAGES, Profile, Report
from .camshell import SETUP, deferred_signals
from .errors import UnavailableError

#: The pool table's entry of id 89, "AV middle Work": its address (the stream's start).
RING_ENTRY = 0xA05B25A4
#: How much of the work area the computer follows: access units reached 0x2A3200 at 1080p and audio followed from
#: about 0x372300 (camera, 2026-12-11); a larger frame may end past 0x300000, so the span reaches up to the audio.
RING_SPAN = 0x370000
#: When no byte has changed at the reader's place for this long, the writer is somewhere else (it started a lap at
#: another place, or a frame was missed): the reader looks for it from the span's start (``Ring._resync``).
LOST = 0.15
#: The access unit delimiter that starts every frame of this encoder (NAL 9 after a 4-byte start code).
AUD = b"\x00\x00\x00\x01\x09"
#: How many bytes after a delimiter tell a new frame from an old one: the delimiter and the PPS (55 bytes) repeat in
#: every frame, the SEI and the slice data after them do not.
TELL = 128
#: A poll makes one read past what it has: at least READ_MIN, twice what the writer added since the poll before, at
#: most READ_MAX. A peek costs about 20 ms plus 1 ms per 11 KB (camera, 2026-12-11), so small reads fall behind the
#: writer (1.5 MB/s) and a read of READ_MAX takes about 1.3 frame times.
READ_MIN, READ_MAX = 0x20000, 0x40000
#: The camera's frame time (29.97 fps).
PERIOD = 1001 / 30000
#: How long after its estimated capture a frame is shown: polls bring units in bursts, so frames are spread out
#: again over up to this much time. Within P5 (300 ms) with the rest of the path.
PACE = 0.1
#: The movie button (key 4617 of the shell allow-list).
MOVIE = "ui key skey 4617 {}"
#: The movie task's own start and stop (`mov exec`, factory shell): MOV_CMD_RECORD_START / END go straight to
#: MOV_TASK, below the GUI, so no GUI state, half press or wait after a photo is needed (camera 2026-12-12, movx1:
#: started from the PC screen, 30 fps, stopped). Each answer prints the command's name.
DIRECT = {
    "start": ("mov exec 1", "MOV_CMD_RECORD_START"),
    "stop": ("mov exec 2", "MOV_CMD_RECORD_END"),
}
#: MOV_TASK's state number (word (4) of its context 0x605B03CC; uncached view). Its command dispatcher 0x7E6C3FD8 hands
#: a pending RECORD_START to 0x7E6C590D, which starts a recording only in state 2 (movie live view) and otherwise
#: drops the command without an answer, so the shell line that sent it waits for ever (camera 2026-12-12, movx2:
#: `mov exec 1` 0.3 s after an end hung the camera's USB). RECORD_END (0x7E6C58D4) acts in 6 (recording) and 10
#: (ending), is held in 5 (starting) and is dropped in every other state; a stop is sent only in 6. 2 -> 5 (0x7E6C590D) -> 6 (0x7E6C5050) -> 10 ->
#: 11 -> 2 (0x7E6C57C7).
MOV_STATE, MOV_READY, MOV_STARTING, MOV_RECORDING = 0xA05B03D0, 2, 5, 6
#: The longest wait for MOV_TASK to reach state 2 before a start (s); a start is never sent before it.
MOV_READY_WAIT = 10.0
#: MOV_TASK's state function (word (0) of its context; uncached view). The stock stop (TAKE 0x7E597A19) sends
#: RECORD_END twice: the first ends the recording (0x7E6C52CB forwards it to MOVREC, 0x7E6C5542 waits for MOVREC and
#: answers), after which MOV_TASK waits in ``MOV_ENDED`` (state 10) for the second, which 0x7E6C576B forwards again
#: and 0x7E6C5797 answers before state 2. A second end sent while the function is still 0x7E6C5542 (also state 10)
#: takes the first one's place, and the first line never answers (camera 2026-12-12, movx3: one end left it in 10).
MOV_CONTEXT, MOV_ENDED, MOV_ENDING = 0xA05B03CC, 0x7E6C5758, 0x7E6C5542
#: MOVREC's answer to a start while it still runs a recording: its request check 0x7E6ED2E2 takes only RECORD_END
#: and answers anything else with this (camera 2026-12-12, movx4: `mov exec 1` after a photo; MOV_TASK was in
#: state 2 and went on to 6 with no frames).
STILL_RECORDING = "MOV_RET_UNDEF_COMMAND"
#: MOV_TASK's state functions that go with state 2 (ready: 0x7E6C57C7, 0x7E6C5890) and 6 (recording: 0x7E6C5050).
#: The acceptors read only the state number, which the command loop also sets by itself (THROUGH_START writes 1 at
#: once), so a command is sent only when both words agree (camera movx5: function 0x7E6C506C with state 1 after a
#: recording stopped by itself).
MOV_FN_READY, MOV_FN_RECORDING = 0x7E6C48D0, 0x7E6C506C
#: Read and said whenever a recording stops by itself: MOVREC's state function and number (0x605B1F48/4C), its stop
#: cause byte 0x602ADFF4 (3 error, 4 buffer overflow, 5 time limit: 0x7E6EED69, 0x7E6EED7D, 0x7E6EE006), and the
#: QT callback's stop word 0x60730810 (1 after an AVSCA error, overflow or stop result, 0x7E6D8900).
STOP_WORDS = {
    "MOVREC function": (0xA05B1F48, 4),
    "MOVREC state": (0xA05B1F4C, 4),
    "MOVREC stop cause (byte 0)": (0xA02ADFF4, 4),
    "AVSCA stop word": (0xA0730810, 4),
}
#: The longest a `mov exec` line may take before the Recorder gives up on it (it answered within 0.6 s on the camera).
LINE_WAIT = 15.0
#: A direct recording is restarted after at most this long (``Recorder.segment``): one stopped by itself after
#: 780 s (camera run1000, 2026-12-12: about 2 GiB of movie data at 21.5 Mb/s, the size of a file with 32-bit
#: offsets; cause not yet read), and the restart after such a stop wedged the camera (movx5). The camera itself
#: splits its own recordings into files the same way.
DIRECT_MAX = 600.0
#: ... or once the movie writes since the start (each 1 MiB, ulWriteSize; counted by the card-write switch) pass this.
SEGMENT_BYTES = 3 << 29  # 1.5 GiB
WRITE_SIZE = 1 << 20
#: How often ``due`` reads the write count (s).
SEGMENT_CHECK = 5.0
#: A decoded frame later than this past its time to be shown is skipped: two frame times at 30 fps.
STALE = 0.066


def nal_types(unit: bytes) -> set[int]:
    """The NAL unit types in ``unit``."""
    return {
        unit[m.start() + 3] & 0x1F
        for m in re.finditer(b"\x00\x00\x01", unit)
        if m.start() + 3 < len(unit)
    }


class Ring:
    """Follows the encoder through the ring with ``read(offset, length)``: ``sync`` once, then ``poll``."""

    def __init__(
        self,
        read: Callable[[int, int], bytes],
        span: int = RING_SPAN,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Use ``read`` for the ring's bytes, from offset 0 (the work area's start) to ``span``."""
        self.read, self.span, self.clock = read, span, clock
        self.mirror = bytearray(span)
        self.at = 0
        #: The bytes from ``at`` that the writer has finished (they come before a byte it changed): not read again.
        self.pending = b""
        #: When the delimiter at ``at`` was first seen; ``stamps``: that time for each unit of the last poll.
        self.started = 0.0
        self.stamps: list[float] = []
        #: How many new bytes the last poll found: the next read is twice that (READ_MIN to READ_MAX); ``reach``:
        #: the end of the changed bytes seen so far (ring offset).
        self.lead = self.reach = 0
        #: When the last new byte was seen; how often the writer started again at the beginning, and how often the
        #: reader had to look for it (``LOST``); ``events``: a line for each of those, since the caller last took them.
        self.last_new = 0.0
        self.wraps = self.resyncs = 0
        #: Where the writer starts a lap: the beginning, until a resync finds it starting elsewhere.
        self.restart = 0
        self.events: list[str] = []

    def _read(self, offset: int, length: int) -> bytes:
        """Read up to ``span`` in pieces that peek takes (even addresses and lengths, at most ``PEEK_MAX``)."""
        end = min(offset + length, self.span)
        lo, hi = offset & ~1, min((end + 1) & ~1, self.span)
        data = b"".join(
            self.read(a, min(PEEK_MAX, hi - a)) for a in range(lo, hi, PEEK_MAX)
        )
        return data[offset - lo : end - lo]

    def sync(self, wait: Callable[[float], None] = time.sleep) -> None:
        """Find where the writer is: the newest delimiter that changed between two reads of the whole ring.

        Raises:
            UnavailableError: when no frame changed (the camera does not record).
        """
        first = self._read(0, self.span)
        wait(0.3)
        second = self._read(0, self.span)
        new = [
            m.start()
            for m in re.finditer(re.escape(AUD), second)
            if second[m.start() : m.start() + TELL]
            != first[m.start() : m.start() + TELL]
        ]
        if not new:
            raise UnavailableError(
                "no H.264 frames are written: the movie recording did not start"
            )
        # the newest is the one before the largest gap, counted round the ring
        gaps = [
            (new[(i + 1) % len(new)] - new[i]) % self.span or self.span
            for i in range(len(new))
        ]
        self.at = new[gaps.index(max(gaps))]
        # before the writer: as now; from it on: the older read, so that what is written meanwhile counts as new
        self.pending = b""
        self.reach = self.at
        self.started = self.last_new = self.clock()
        self.mirror[: self.at] = second[: self.at]
        self.mirror[self.at :] = first[self.at :]

    def _new_aud(self, buf: bytes) -> int | None:
        """The first delimiter after the start of ``buf`` (read at ``at``) that the writer has put there since."""
        for m in re.finditer(re.escape(AUD), buf):
            q = m.start()
            if q == 0:
                continue
            if q + TELL > len(buf):
                return None  # too little after it to tell yet
            if buf[q : q + TELL] != self.mirror[self.at + q : self.at + q + TELL]:
                return q
        return None

    def _take(self, unit: bytes) -> bytes:
        """Keep ``unit`` (read at ``at``) in the mirror and move past it."""
        self.mirror[self.at : self.at + len(unit)] = unit
        self.at = (self.at + len(unit)) % self.span
        return unit

    def _changed_to(self, buf: bytes) -> int:
        """The end of the last byte of ``buf`` (read at ``at``) that differs from the mirror, or 0."""
        old = memoryview(self.mirror)[self.at : self.at + len(buf)]
        new = memoryview(buf)
        end = len(buf)
        while (
            end > 0
        ):  # 4 KiB blocks from the end, then byte by byte in the block that differs
            lo = max(0, end - 0x1000)
            if new[lo:end] != old[lo:end]:
                return (
                    next(i for i in range(end - 1, lo - 1, -1) if buf[i] != old[i]) + 1
                )
            end = lo
        return 0

    def poll(self) -> list[bytes]:
        """Return the access units completed since the last poll, oldest first, with one read of the ring (two when
        the writer may have started again at the beginning); ``stamps`` gets when each unit's delimiter was first
        seen."""
        out: list[bytes] = []
        self.stamps = []
        buf, reach = self.pending, self.reach
        if self.at + len(buf) < self.span:
            size = min(READ_MAX, max(READ_MIN, 2 * self.lead))
            buf += self._read(self.at + len(buf), size)
        seen = self.clock()
        changed = self._changed_to(buf)
        # new bytes: past the end of what the poll before saw changed
        self.lead = max(0, self.at + changed - reach)
        self.reach = max(reach, self.at + changed)
        if self.lead:
            self.last_new = seen
        while (q := self._new_aud(buf)) is not None:
            out.append(self._take(buf[:q]))
            self.stamps.append(self.started)
            self.started = seen
            buf, changed = buf[q:], max(0, changed - q)
        if not out and not self.lead and self.at != self.restart and self._wrapped():
            # nothing new after the frame at ``at`` in this read, and a new frame at the beginning: the frame was
            # complete when it was read, and ends with the last byte that changed
            out.append(self._take(buf[:changed]))
            self.stamps.append(self.started)
            self.events.append(f"wrap at 0x{self.at:06X}")
            self.wraps += 1
            self.at = self.reach = self.restart
            self.started, buf, changed = seen, b"", 0
            self.last_new = seen
        elif not out and seen - self.last_new > LOST:
            self._resync()
            return out
        # less 4 KiB, in case the writer writes a block out of order
        self.pending = buf[: max(0, changed - 0x1000)]
        return out

    def _resync(self) -> None:
        """Look for the writer from the span's start, a read at a time, and go on from the first frame written since
        the reader last saw that place. When the writer is found below the reader, it started a lap there: the next
        laps are looked for there first (``restart``)."""
        before = self.at
        self.resyncs += 1
        for lo in range(0, self.span, READ_MAX):
            part = self._read(lo, READ_MAX + TELL)
            new = [
                lo + m.start()
                for m in re.finditer(re.escape(AUD), part)
                if m.start() < READ_MAX
                and part[m.start() : m.start() + TELL]
                != self.mirror[lo + m.start() : lo + m.start() + TELL]
            ]
            if new:
                self.at = new[0]
                if self.at < before:
                    self.restart = self.at
                now = self.clock()
                self.pending, self.reach, self.started, self.last_new = (
                    b"",
                    self.at,
                    now,
                    now,
                )
                self.events.append(f"resync from 0x{before:06X} to 0x{self.at:06X}")
                return
        self.last_new = self.clock()
        self.events.append(f"resync from 0x{before:06X}: no new frame")

    def _wrapped(self) -> bool:
        """True when a new frame starts where the writer starts its laps (``restart``: the beginning, or where a
        resync found it)."""
        head = self._read(self.restart, TELL)
        return head.startswith(AUD) and head != bytes(
            self.mirror[self.restart : self.restart + TELL]
        )


#: The media sample class of the AV framework (its first word) and its second interface (word +0x70); one sample is
#: 0xF4 bytes (FUN_7ee9ee69, FUN_7ee9efa3; camera, 2026-12-11: 87 on the heap while recording).
SAMPLE_CLASS, SAMPLE_SECOND, SAMPLE_SIZE = 0x7F02FDA8, 0x7F02FD84, 0xF4
#: The video encoder's samples: 60 in a row, each with this placeholder capacity at +0x5C (camera, 2026-12-11; the
#: audio samples have 0x1E00). +0x50: the frame number; +0x58: where the frame starts (uncached view); while the
#: frame is in flight +0x64 holds its byte count plus 1 and +0x68 is 1.
VIDEO_SAMPLES, VIDEO_CAPACITY = 60, 0xBF440
#: The framework heap (FUN_7eec5f4a, FUN_7eec6065): a word at HEAP, then 7-word entries {largest request, blocks,
#: smallest, largest, pool, first byte, last byte} until a 0 word.
HEAP = 0xA02C02A0


def find_samples(peek: Callable[[int, int], bytes]) -> int:
    """Return the address of the video encoder's first sample object, found in the framework heap.

    Raises:
        UnavailableError: when the heap holds no row of 60 video samples (the camera does not record).
    """
    words = struct.unpack(
        "<449I", peek(HEAP, 4 * 449)
    )  # the set-up word and up to 64 entries
    ends = [
        (words[1 + 7 * k + 5], words[1 + 7 * k + 6])
        for k in range(64)
        if words[1 + 7 * k] and 0x60000000 <= words[1 + 7 * k + 5] < 0x68000000
    ]
    if not ends:
        raise UnavailableError(
            "the framework heap is not set up: the movie recording did not start"
        )
    lo, hi = min(a for a, _ in ends) + 0x40000000, max(b for _, b in ends) + 0x40000001
    lo, hi = lo & ~3, (hi + 3) & ~3
    video = []
    for at in range(lo, hi, PEEK_MAX):
        data = peek(at, min(PEEK_MAX, hi - at))
        i = data.find(struct.pack("<I", SAMPLE_CLASS))
        while 0 <= i <= len(data) - SAMPLE_SIZE:
            if (
                i % 4 == 0
                and struct.unpack_from("<I", data, i + 0x70)[0] == SAMPLE_SECOND
                and struct.unpack_from("<I", data, i + 0x5C)[0] == VIDEO_CAPACITY
            ):
                video.append(at + i)
            i = data.find(struct.pack("<I", SAMPLE_CLASS), i + 4)
    for first in video:
        if all(first + k * SAMPLE_SIZE in video for k in range(VIDEO_SAMPLES)):
            return first
    raise UnavailableError(
        f"no row of {VIDEO_SAMPLES} video samples in the framework heap ({len(video)} found): the movie "
        "recording did not start"
    )


def sample_row(peek: Callable[[int, int], bytes], first: int) -> bool:
    """True when ``first`` still starts ``VIDEO_SAMPLES`` video sample objects (their class words), in one peek."""
    raw = peek(first, VIDEO_SAMPLES * SAMPLE_SIZE)
    return all(
        struct.unpack_from("<I", raw, k * SAMPLE_SIZE)[0] == SAMPLE_CLASS
        and struct.unpack_from("<I", raw, k * SAMPLE_SIZE + 0x70)[0] == SAMPLE_SECOND
        for k in range(VIDEO_SAMPLES)
    )


class Samples:
    """Follows the video encoder's frames through its own sample objects (``find_samples``).

    Each poll reads the 60 samples in one peek. Frame n is complete once the encoder has started frame n + 1; it
    runs from its sample's start address to the next frame's, or, when the next frame starts the ring again, for its
    byte count (when the sample still holds it) or at most ``wrap_max`` bytes (the decoder ignores what follows a
    frame's last slice). Complete frames that lie next to each other are read in one peek. A frame whose bytes no
    longer start with a delimiter was overwritten before it was read: it is skipped and counted in ``missed``.
    """

    def __init__(
        self,
        peek: Callable[[int, int], bytes],
        first: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Use ``peek`` (camera memory) and the samples from ``first``."""
        self.peek, self.first, self.clock = peek, first, clock
        self.last = 0  # the number of the last frame given out (0: none yet)
        #: False until the first poll that found samples (it starts at the newest frame).
        self.following = False
        self.missed = 0
        self.sizes: list[int] = []
        self.stamps: list[float] = []
        #: The encoder's number of each frame of the last poll.
        self.numbers: list[int] = []
        self.wraps = self.resyncs = 0  # for the --profile line, as Ring has them
        self.events: list[str] = []

    def _table(self) -> dict[int, tuple[int, int, int]]:
        """Frame number -> (start address, byte count + 1 or 0, in-flight flag), from one peek of the samples."""
        raw = self.peek(self.first, VIDEO_SAMPLES * SAMPLE_SIZE)
        table = {}
        for k in range(VIDEO_SAMPLES):
            at = k * SAMPLE_SIZE
            number, start = (
                struct.unpack_from("<I", raw, at + 0x50)[0],
                struct.unpack_from("<I", raw, at + 0x58)[0],
            )
            count, final = struct.unpack_from("<II", raw, at + 0x64)
            if number and 0x40000000 <= start < 0x80000000:
                start += 0x40000000
            if number and 0xA0000000 <= start < 0xC0000000:
                table[number] = (start, count if final == 1 else 0, final)
        return table

    def _read(self, start: int, length: int) -> bytes:
        """Read ``length`` bytes from ``start`` in pieces that peek takes."""
        lo, hi = start & ~1, (start + length + 1) & ~1
        data = b"".join(
            self.peek(a, min(PEEK_MAX, hi - a)) for a in range(lo, hi, PEEK_MAX)
        )
        return data[start - lo : start - lo + length]

    def poll(self) -> list[bytes]:
        """Return the frames completed since the last poll, oldest first; ``stamps`` gets when each was seen."""
        table = self._table()
        seen = self.clock()
        self.stamps, self.numbers = [], []
        if not table:
            return []
        if self.last and min(table) < self.last - VIDEO_SAMPLES:
            # a new recording numbers its frames from 1 again, while the samples it has not reached yet still hold
            # the old recording's numbers: follow the new numbers only
            self.events.append(
                f"a new recording: frame numbers start again after {self.last}"
            )
            table = {n: v for n, v in table.items() if n < self.last - VIDEO_SAMPLES}
            # from the new recording's first frame (camera runseg: starting at its newest lost frames 1-15, 0.5 s)
            self.last = min(table) - 1
        newest = max(table)
        if not self.following:
            self.following = True
            self.last = newest - 1  # start with the newest complete frame
        elif self.last < min(table) - 1:
            self.events.append(
                f"behind: frames {self.last + 1}-{min(table) - 1} were reused before they were read"
            )
            self.missed += min(table) - 1 - self.last
            self.last = min(table) - 1
        spans: list[tuple[int, int]] = []  # (frame number, length)
        for n in range(self.last + 1, newest):
            if n not in table or n + 1 not in table:
                break
            start, count, _ = table[n]
            following = table[n + 1][0]
            if following > start:
                length = following - start
            else:
                self.wraps += 1
                cap = 2 * max(self.sizes[-30:], default=0x40000)
                length = count - 1 if count > 1 else min(cap, VIDEO_CAPACITY)
            spans.append((n, length))
        out: list[bytes] = []
        i = 0
        while i < len(spans):
            # frames that lie one after another: one read
            j = i
            while (
                j + 1 < len(spans)
                and table[spans[j][0]][0] + spans[j][1] == table[spans[j + 1][0]][0]
            ):
                j += 1
            start = table[spans[i][0]][0]
            data = self._read(start, sum(length for _, length in spans[i : j + 1]))
            at = 0
            for n, length in spans[i : j + 1]:
                unit = data[at : at + length]
                at += length
                self.last = n
                if not unit.startswith(AUD):
                    self.missed += 1
                    self.events.append(f"frame {n} was overwritten before it was read")
                    continue
                out.append(unit)
                self.stamps.append(seen)
                self.numbers.append(n)
                self.sizes.append(length)
            i = j + 1
        del self.sizes[:-60]
        return out


#: The JPEG quantizer scale of the frames (libavcodec's MJPEG encoder: 2 best to 31 worst; 3 is about Pillow's 85).
QSCALE = 3


class Decoder:
    """H.264 access units in, JPEGs out: from the first IDR frame on, scaled to ``width`` keeping the aspect.

    Both directions are libavcodec through PyAV: an MJPEG encoder takes the decoded YUV frame as it is, which is
    about three times faster than converting it to RGB for Pillow (12 against 32 ms a 1920 x 1080 frame).
    """

    def __init__(self, width: int) -> None:
        """Make a decoder with no frame threads (no frames held back).

        Raises:
            UnavailableError: when PyAV is not installed.
        """
        try:
            import av
        except ImportError:
            raise UnavailableError(f"PyAV is not installed: {SETUP}") from None
        self.av: Any = av
        self.ctx = av.CodecContext.create("h264", "r")
        self.ctx.thread_count = 1
        self.width, self.started = width, False
        self.encoder: Any = None
        self.count = 0

    def jpegs(self, unit: bytes) -> list[bytes]:
        """Decode one access unit; return a JPEG per frame out (none before the first IDR or on a broken unit)."""
        return [self.jpeg(frame) for frame in self.frames(unit)]

    def frames(self, unit: bytes) -> list[Any]:
        """Decode one access unit; return the frames out (none before the first IDR or on a broken unit)."""
        if not self.started:
            if 5 not in nal_types(unit):
                return []
            self.started = True
        try:
            return list(self.ctx.decode(self.av.Packet(unit)))
        except self.av.error.InvalidDataError:
            return []

    def jpeg(self, frame: Any) -> bytes:
        """One decoded frame as a JPEG, ``width`` wide."""
        height = round(self.width * frame.height / frame.width / 2) * 2
        if self.encoder is None or (self.encoder.width, self.encoder.height) != (
            self.width,
            height,
        ):
            self.encoder = self.av.CodecContext.create("mjpeg", "w")
            self.encoder.width, self.encoder.height = self.width, height
            self.encoder.pix_fmt = "yuvj420p"
            self.encoder.time_base = fractions.Fraction(1, 30)
            self.encoder.qmin = self.encoder.qmax = QSCALE
        out = frame.reformat(width=self.width, height=height, format="yuvj420p")
        out.pts = self.count
        self.count += 1
        return b"".join(bytes(packet) for packet in self.encoder.encode(out))

    def measure(self, frame: Any) -> tuple[int, int, float]:
        """A decoded frame's width, height and mean luma (``luma``)."""
        return frame.width, frame.height, luma(frame)


def luma(frame: Any) -> float:
    """The mean luma (0-255) of the middle third of a decoded frame, from a sparse grid of its pixels."""
    plane = frame.planes[0]
    data = memoryview(plane)
    width, height, stride = plane.width, plane.height, plane.line_size
    rows = range(height // 3, 2 * height // 3, max(1, height // 30))
    total = count = 0
    for y in rows:
        line = data[y * stride + width // 3 : y * stride + 2 * width // 3 : 16]
        total += sum(line)
        count += len(line)
    return total / max(count, 1)


def live_view_runs(
    link: Transport, wait: Callable[[float], None] = time.sleep, tries: int = 20
) -> bool:
    """True when a video page changes within ``tries`` half seconds (live view runs, not the USB screen)."""
    for _ in range(tries):
        before = link.peek(PAGES[0], 0x10000)
        wait(0.5)
        if link.peek(PAGES[0], 0x10000) != before:
            return True
    return False


#: The media state words of the movie start check (``isTakeEnable`` 0x7EA928E6 reads them through 0x7E974B15): the
#: override (0xFFFF: none), then the card's state. A movie starts only at 0xF000; 0x1001 is no card (boot lab).
MEDIA_OVERRIDE, MEDIA_STATE, MEDIA_READY, NO_CARD = (
    0xA02B1FA4,
    0xA02B1FA0,
    0xF000,
    0x1001,
)
#: The recorder's frame limit, field (40) of its context (frames; 47850 on the camera, 2026-12-11).
LIMIT = 0xA05B1D44
#: The longest recording the recorder allows (1740 s), when the limit word holds nothing sensible.
LIMIT_MAX = 1740
#: How long before the recorder's limit the computer restarts the recording.
MARGIN = 30.0
#: After a stop, the camera ignores the movie button for about 1 to 1.5 s (Mark One, on the E-M5).
REC_READY = 1.5
#: The card runner's copy of the GUI state (log-menu's state block 0xBE4FD040 + 86, set at each change of state; the
#: card runner is in every usb-tools build), and the state group of still-shooting live view.
GUI_STATE, LIVE_VIEW = 0xBE4FD096, 0x5100
#: The GUI state while the camera focuses (half press): its event list has no button events (camera runner-2 run).
FOCUSING = 0x5101
#: The GUI state after a photo taken while recording, which a movie press leaves without recording (MTP run).
AFTER_SHOT = 0x5302
#: A half press and its release.
HALF = ("ui key skey 256 0", "ui key skey 256 1")
#: How often the computer looks at the GUI state and the encoder while it starts a recording again (seconds).
POLL = 0.05
#: The longest wait for live view before a start press, the time the encoder gets to start after a press, and the
#: start presses tried, when the recording stopped by itself.
READY_WAIT, START_WATCH, RESUME_PRESSES = 2.0, 0.6, 3
#: The longest wait for live view after the camera ended a recording by itself: after a photo the camera stays in
#: GUI state 0x5302 for 4 to 8 s while it saves the photo, a half press does not end it, and a start press there is
#: ignored (MTP runs, 2026-12-12).
AFTER_PHOTO = 15.0
#: How long the stream may bring no frame before the computer checks whether the recording still runs (seconds).
STALL = 0.5
#: With the encoder running, how long without a frame before the reader is set up again (seconds).
LOST_READER = 3.0


def media_state(link: Transport) -> int:
    """The media state the movie start check reads: the override when it is set, else the card's."""
    override: int = struct.unpack("<I", link.peek(MEDIA_OVERRIDE, 4))[0] & 0xFFFF
    if override != 0xFFFF:
        return override
    state: int = struct.unpack("<I", link.peek(MEDIA_STATE, 4))[0] & 0xFFFF
    return state


def check_card(link: Transport) -> None:
    """Raise when the camera's start check would refuse a movie.

    Raises:
        StartError: no card, or a card the camera cannot record to now.
    """
    state = media_state(link)
    if state == NO_CARD:
        raise StartError(
            "there is no card in the camera: put one in (the movie recorder needs a card, even though a live view "
            "session writes nothing to it)"
        )
    if state != MEDIA_READY:
        raise StartError(
            f"the camera cannot record a movie to its card now (media state 0x{state:04X}): check that the card is "
            "not locked or full, then run again"
        )


def seconds_left(link: Transport) -> float:
    """How long the recorder lets the recording that just started run: its frame limit, in seconds."""
    frames: int = struct.unpack("<I", link.peek(LIMIT, 4))[0]
    if not 0 < frames <= LIMIT_MAX * 30:
        return float(LIMIT_MAX)
    return frames * PERIOD


class Recorder:
    """The camera's movie recording, which feeds the encoder: start it, stop it, restart it before its limit.

    A recording is started and stopped with the movie task's own commands (``DIRECT``); when the camera does not
    take them, with the movie button, as a hand does (``direct`` is then False). Every line is said with its time
    (``say``). ``stop`` stops exactly once for each ``start``, and a press and its release are never cut in half by
    Ctrl-C (``camshell.deferred_signals``).
    """

    def __init__(
        self,
        link: Transport,
        say: Callable[[str], None] = print,
        wait: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        direct: bool = True,
        segment: float = DIRECT_MAX,
    ) -> None:
        """Use ``link``; nothing is sent yet. ``direct`` False: the movie button only. ``segment``: the longest a
        direct recording runs before a planned restart (s)."""
        self.link, self.say, self.wait, self.clock = link, say, wait, clock
        self.direct = direct
        self.segment = segment
        #: The card-write switch's count when the running recording started, and when ``due`` last read it.
        self.skips_at_start, self.checked = 0, 0.0
        #: The last answer of ``command``.
        self.answer = ""
        #: True when the running recording was started with ``DIRECT``: it is stopped the same way.
        self.started_direct = False
        self.recording = False
        self.base = 0
        self.samples_at = 0
        #: When the running recording must be restarted (``clock`` time), from the recorder's limit.
        self.restart_at = 0.0
        self.presses: list[tuple[float, str]] = []
        #: Set by a control that may have ended the recording (a photo does): the run checks the encoder at once.
        self.nudge = threading.Event()
        #: True when live switched the card writes off: ``stop`` then reads how many writes the camera skipped.
        self.writes_off = False
        self.skipped: int | None = None

    def press(self, why: str) -> None:
        """Press and release the movie button, as a hand press does; say each line and its answer.

        Raises:
            UnavailableError: as the link.
        """
        with deferred_signals():
            for level in (0, 1):
                line = MOVIE.format(level)
                answer = self.link.shell(line).strip().replace("\n", " | ")
                self.say(f"movie button ({why}): {line} -> {answer or '(no answer)'}")
                if not level:
                    self.wait(0.5)
        self.presses.append((self.clock(), why))

    def movie_state(self) -> int:
        """MOV_TASK's state number (``MOV_STATE``)."""
        state: int = struct.unpack("<I", self.link.peek(MOV_STATE, 4))[0]
        return state

    def movie_ready(self, wait_for: float = MOV_READY_WAIT) -> bool:
        """True once MOV_TASK is in state 2, where it takes a start, looked at every ``POLL`` for ``wait_for``."""
        waited = 0.0
        while (state := self.movie_state()) != MOV_READY or (
            at := self.movie_function()
        ) != MOV_FN_READY:
            if waited >= wait_for:
                self.say(
                    f"the movie task is in state {state}, not 2 (ready), function 0x{self.movie_function():08X}, "
                    f"after {wait_for:.0f} s"
                )
                return False
            self.wait(POLL)
            waited += POLL
        if waited:
            self.say(f"the movie task was ready after {waited:.2f} s")
        return True

    def _past_start(self, wait_for: float = MOV_READY_WAIT) -> int:
        """MOV_TASK's state once it is not 5 (starting), or 5 after ``wait_for``."""
        waited = 0.0
        while (state := self.movie_state()) == MOV_STARTING and waited < wait_for:
            self.wait(POLL)
            waited += POLL
        return state

    def command(self, why: str) -> bool:
        """Send the movie task's own start or stop (``DIRECT[why]``); True when the camera took it.

        A start is sent only once MOV_TASK is in state 2, and a stop only in state 6 (``MOV_STATE``), after waiting
        out state 5 (a stop sent there is held until 6, and for ever if the start never ends): in any other state
        the camera drops the command and the shell line never answers. Neither sent: False.

        Raises:
            UnavailableError: as the link.
        """
        line, name = DIRECT[why]
        self.answer = ""
        if why == "start" and not self.movie_ready():
            return False
        if why == "stop" and (
            self._past_start() != MOV_RECORDING
            or self.movie_function() != MOV_FN_RECORDING
        ):
            state = self.movie_state()
            self.say(
                f"movie task (stop): not sent, the movie task is in state {state} (no recording to end)"
            )
            return False
        sent = self.clock()
        with deferred_signals():
            try:
                answer = self.timed_shell(line)
            except PermissionError as error:
                self.say(f"movie task ({why}): {error}")
                return False
        self.say(
            f"movie task ({why}): {line} -> {answer.strip().replace(chr(10), ' | ') or '(no answer)'} "
            f"({self.clock() - sent:.2f} s)"
        )
        self.presses.append((self.clock(), why))
        self.answer = answer
        if name not in answer:
            return False
        if why == "stop":
            return self._second_end(line, name)
        return True

    def finish_end(self) -> None:
        """Before a start after the encoder stopped by itself: run what is left of the stock end (both ends from
        state 6, the second from ``MOV_ENDED``), so that MOV_TASK is in state 2.

        Raises:
            UnavailableError: as the link.
        """
        if self._past_start() == MOV_RECORDING:
            self.say("the movie task still records: ending it first")
            self.command("stop")
        elif self.movie_function() == MOV_ENDED:
            self.say("the movie task waits for the second end: sending it")
            self._second_end(*DIRECT["stop"])

    def _second_end(self, line: str, name: str) -> bool:
        """The stock stop's second RECORD_END (``MOV_ENDED``): sent once MOV_TASK waits for it, then state 2.

        Raises:
            UnavailableError: as the link.
        """
        waited = 0.0
        while (at := self.movie_function()) != MOV_ENDED or self.movie_state() != 10:
            if waited >= MOV_READY_WAIT:
                self.say(
                    f"movie task (stop): the second end not sent, the state function is 0x{at:08X}, not "
                    f"0x{MOV_ENDED:08X}, after {MOV_READY_WAIT:.0f} s"
                )
                return False
            self.wait(POLL)
            waited += POLL
        sent = self.clock()
        with deferred_signals():
            answer = self.timed_shell(line)
        self.say(
            f"movie task (second end, after {waited:.2f} s): {line} -> "
            f"{answer.strip().replace(chr(10), ' | ') or '(no answer)'} ({self.clock() - sent:.2f} s)"
        )
        return name in answer and self.movie_ready()

    def timed_shell(self, line: str) -> str:
        """``link.shell(line)`` from a thread, at most ``LINE_WAIT`` s: the camera drops a movie command it does not
        take, and its shell line then never answers.

        Raises:
            UnavailableError: no answer in time (the camera answers no USB operation until it is switched off), or
                as the link.
        """
        result: dict[str, Any] = {}

        def send() -> None:
            """Send the line; keep its answer or its error."""
            try:
                result["answer"] = self.link.shell(line)
            except BaseException as error:  # handed to this thread
                result["error"] = error

        worker = threading.Thread(target=send, daemon=True)
        worker.start()
        worker.join(LINE_WAIT)
        if worker.is_alive():
            raise UnavailableError(
                f"the camera did not answer {line!r} in {LINE_WAIT:.0f} s: its shell is blocked; switch the camera "
                "off (pull the battery if it does not switch off), then run again"
            )
        if "error" in result:
            raise result["error"]
        answer: str = result["answer"]
        return answer

    def stop_words(self) -> dict[str, int]:
        """The words of ``STOP_WORDS`` and MOV_TASK's two, said in one line (when a recording stopped by itself)."""
        got = {
            name: struct.unpack("<I", self.link.peek(a, n))[0]
            for name, (a, n) in STOP_WORDS.items()
        }
        got["MOV_TASK function"], got["MOV_TASK state"] = (
            self.movie_function(),
            self.movie_state(),
        )
        self.say("stop words: " + ", ".join(f"{k} 0x{v:X}" for k, v in got.items()))
        return got

    def schedule(self) -> None:
        """Set ``restart_at`` before the recorder's limit, and within ``DIRECT_MAX`` for a direct recording."""
        left = seconds_left(self.link)
        self.restart_at = self.clock() + max(left - MARGIN, left / 2)
        if self.started_direct:
            self.restart_at = min(self.restart_at, self.clock() + self.segment)
            self.skips_at_start = self.skip_count()

    def skip_count(self) -> int:
        """The movie writes the camera skipped in this session (0 with the card writes on)."""
        word: int = struct.unpack("<I", self.link.peek(WRITES_OFF_WORD, 4))[0]
        return max(word - 1, 0)

    def due(self, now: float) -> bool:
        """True when the running recording should be restarted now: its time (``restart_at``), or, for a direct
        recording, ``SEGMENT_BYTES`` of movie writes since it started (read every ``SEGMENT_CHECK`` s).
        """
        if self.restart_at and now >= self.restart_at:
            return True
        if (
            not (self.started_direct and self.recording and self.writes_off)
            or now - self.checked < SEGMENT_CHECK
        ):
            return False
        self.checked = now
        written = (self.skip_count() - self.skips_at_start) * WRITE_SIZE
        if written >= SEGMENT_BYTES:
            self.say(
                f"{written / (1 << 30):.2f} GiB of movie data in this recording: restarting it"
            )
            return True
        return False

    def movie_function(self) -> int:
        """MOV_TASK's state function (``MOV_CONTEXT``)."""
        at: int = struct.unpack("<I", self.link.peek(MOV_CONTEXT, 4))[0]
        return at

    def toggle(self, why: str) -> None:
        """Start or stop once: with ``DIRECT`` for a direct recording (or a start while ``direct``), else with the
        movie button. A start the camera does not take as a command falls back to the button for this session.

        Raises:
            UnavailableError: as the link.
        """
        if why == "start" and self.direct:
            if self.command("start"):
                self.started_direct = True
                return
            if not self.answer:
                # not sent: the movie task was not ready; the button would act on it the same way
                raise StartError(
                    "the camera's movie task is not ready to record: switch the camera off and on, then run again"
                )
            self.say(
                "the camera did not take the movie task's start: using the movie button instead"
            )
            self.direct = False
        if why == "stop" and self.started_direct:
            self.command("stop")
            return
        self.started_direct = False
        self.press(why)

    def progress(self) -> bytes:
        """What changes while the encoder runs: the samples table, else the stream's span, else nothing."""
        if self.samples_at:
            return self.link.peek(self.samples_at, VIDEO_SAMPLES * SAMPLE_SIZE)
        if self.base:
            return b"".join(
                self.link.peek(self.base + at, min(PEEK_MAX, RING_SPAN - at))
                for at in range(0, RING_SPAN, PEEK_MAX)
            )
        return b""

    def encoder_runs(self, within: float = 1.0) -> bool:
        """True when the encoder's output changes within ``within`` seconds."""
        before = self.progress()
        self.wait(within)
        return self.progress() != before

    def _find(self) -> None:
        """Find the stream's start and the samples of the recording that runs (they appear when it starts).

        A row found earlier in the session is kept while it still holds 60 video samples (one peek): searching the
        heap again took about 4 s over MTP (camera run1100, a 5.4 s gap at a restart); the reader notices the new
        recording by its frame numbers starting again.
        """
        self.base = ring_base(self.link, self.wait)
        if self.samples_at and sample_row(self.link.peek, self.samples_at):
            return
        self.samples_at = 0
        for _ in range(6):
            try:
                self.samples_at = find_samples(self.link.peek)
                return
            except UnavailableError:
                self.wait(0.5)

    def start(self) -> int:
        """Start a recording once live view runs; return the stream's start.

        A recording that already runs (one that an earlier session left, when its cable was pulled) is stopped
        first, so the new one starts with this session's card setting.

        Raises:
            StartError: live view does not start, no card, or the recording does not start.
        """
        if not live_view_runs(self.link, self.wait):
            raise StartError(
                "live view did not start within 10 s, so the movie button was not pressed: switch the camera off "
                "and on, then run again"
            )
        with contextlib.suppress(UnavailableError):
            self._find()
            if self.encoder_runs():
                self.say("a recording is already running: stopping it first")
                self.recording, self.started_direct = True, self.direct
                self.stop()
        check_card(self.link)
        for attempt in range(2):
            if not self.direct:
                state = self.ready()
                if state != LIVE_VIEW:
                    self.say(
                        f"GUI state 0x{state:04X}, not live view 0x5100: pressing start anyway"
                    )
            self.toggle("start")
            self.recording = True
            try:
                self._find()
            except UnavailableError:
                self.base = 0
            if self.base and self.encoder_runs(1.5):
                break
            if self.started_direct:
                # the movie task took the start but the encoder does not run: end that start, and do not send a
                # second one into it
                self.say(
                    "the encoder did not start after the movie task's start: stopping it"
                )
                self.recording = False
                self.command("stop")
                raise StartError(
                    "the camera did not start recording: check that the card is not full and the camera is not "
                    "in a mode without movies, then run again"
                )
            if attempt:
                self.recording = False  # no recording runs: nothing to stop
                raise StartError(
                    "the camera did not start recording after two starts: check that the card is not full and "
                    "the camera is not in a mode without movies, then run again"
                )
            # the press came too soon after a stop, so the camera ignored it: one more (Mark One, E-M5)
            self.recording = False
            self.wait(REC_READY)
        left = seconds_left(self.link)
        self.restart_at = self.clock() + max(left - MARGIN, left / 2)
        if self.started_direct:
            self.restart_at = min(self.restart_at, self.clock() + self.segment)
            self.skips_at_start = self.skip_count()
        if left < 120:
            self.say(
                f"the camera stops each recording after {left:.0f} s (the card is almost full): the picture "
                "pauses briefly at each restart"
            )
        return self.base

    def stop(self) -> None:
        """Stop once, then check that the encoder stopped. Does nothing when no recording runs.

        Raises:
            UnavailableError: when the stop fails (the cable is out): it is said, and not repeated.
        """
        if not self.recording:
            return
        self.recording = False
        try:
            self.toggle("stop")
        except UnavailableError as error:
            self.say(
                f"the stop press could not be sent: {error}. With the cable pulled the camera ends the recording "
                "itself, and a recording it left running is stopped at the next connection"
            )
            raise
        for check in range(10):
            if not self.encoder_runs(0.5):
                self.say(
                    f"recording stopped: the encoder writes no more ({check + 1} checks)"
                )
                self.count_skips()
                return
        self.say(
            "the encoder still writes 5 s after the stop press: the recording goes on; press the movie button "
            "on the camera"
        )

    def count_skips(self) -> None:
        """With the card writes off, read and say how many movie writes the camera skipped (usb-tools-3)."""
        if not self.writes_off:
            return
        word: int = struct.unpack("<I", self.link.peek(WRITES_OFF_WORD, 4))[0]
        self.skipped = word - 1 if word else None
        self.say(
            f"the camera skipped {self.skipped} movie writes: nothing was written to the card"
            if word
            else "the card-write switch was off: the movie may have been written to the card"
        )

    def gui_state(self) -> int:
        """The camera's GUI state, as the card runner keeps it (u16 at ``GUI_STATE``; still-shooting live view is
        0x51xx)."""
        state: int = struct.unpack("<H", self.link.peek(GUI_STATE, 2))[0]
        return state

    def ready(self, wait_for: float = READY_WAIT) -> int:
        """Bring the camera to plain live view (GUI state ``LIVE_VIEW``) before a movie press; return the state.

        Two states hold it elsewhere, over MTP (camera 2026-12-12). After live it came up in 0x5101, the state while
        it focuses, whose event list has no button events: a half press and its release ends it. After a photo
        taken while recording it stayed in 0x5302 for more than 15 s, a half press did not end it, and a movie press
        took it to 0x5100 without starting a recording: so in 0x5302 the movie button is pressed once to leave it.
        """
        waited, sent = 0.0, False
        while (state := self.gui_state()) != LIVE_VIEW and waited < wait_for:
            if not sent and state in (FOCUSING, AFTER_SHOT):
                if state == FOCUSING:
                    lines, why = HALF, "a half press and its release"
                else:
                    lines, why = (
                        MOVIE.format(0),
                        MOVIE.format(1),
                    ), "the movie button, to leave the photo"
                self.say(f"GUI state 0x{state:04X}: {why}, to return to live view")
                with deferred_signals():
                    for line in lines:
                        self.link.shell(line)
                        self.wait(0.3)
                        waited += 0.3
                sent = True
                continue
            self.wait(POLL)
            waited += POLL
        return state

    def _starts_within(self, seconds: float) -> bool:
        """True when the encoder's output changes within ``seconds``, looked at every ``POLL``."""
        before, waited = self.progress(), 0.0
        while waited < seconds:
            self.wait(POLL)
            waited += POLL
            if self.progress() != before:
                return True
        return False

    def resume(self) -> None:
        """Start the recording again after the camera ended it by itself (a photo ends a movie, camera 2026-12-12).

        The camera ignores the movie button while it finishes the photo (a start press 1 s after a photo was
        ignored, camera run 1b), so each press waits until the GUI state is still-shooting live view again (at most
        ``READY_WAIT``), then the encoder is watched for ``START_WATCH``. Before a second press the whole stream is
        compared too, so a recording that started where the samples do not show it is not stopped by mistake.

        Raises:
            StartError: the recording did not start again within ``RESUME_PRESSES`` presses.
        """
        self.say(
            f"the recording stopped by itself (GUI state 0x{self.gui_state():04X}): starting it again"
        )
        self.recording = False
        if self.started_direct:
            words = self.stop_words()
            cause = words["MOVREC stop cause (byte 0)"] & 0xFF
            if cause in (3, 4):
                # an AVSCA error or overflow: the restart after one wedged the camera (movx5); nothing more is sent
                raise StartError(
                    f"the camera's recorder stopped with an error (cause {cause}): switch the camera off and on, "
                    "then run again"
                )
            self._direct_start("again after it stopped by itself")
            return
        for attempt in range(RESUME_PRESSES):
            state = self.ready(AFTER_PHOTO)
            if self._starts_within(
                POLL
            ):  # the press that left the photo may have started the recording
                self.recording = True
                break
            self.say(f"GUI state 0x{state:04X}: pressing start")
            self.press("start")
            self.recording = True
            if self._starts_within(START_WATCH):
                break
            samples, self.samples_at = self.samples_at, 0
            started = self.encoder_runs(
                0.2
            )  # the whole stream, in case the samples moved
            self.samples_at = samples
            if started:
                break
            self.recording = False
            if attempt == RESUME_PRESSES - 1:
                raise StartError(
                    "the camera did not start recording again after it stopped by itself: run again"
                )
        if not self.samples_at and not self.base:
            self._find()
        left = seconds_left(self.link)
        self.restart_at = self.clock() + max(left - MARGIN, left / 2)

    def _direct_start(self, when: str) -> None:
        """Start with the movie task's own command and check the encoder (``resume`` and ``restart``).

        Raises:
            StartError: the camera did not take the start, or the encoder did not run; that start is stopped.
        """
        self.finish_end()
        if not self.command("start"):
            raise StartError(
                f"the camera did not take the movie task's start {when}: run again"
            )
        if STILL_RECORDING in self.answer:
            # MOVREC still ran the old recording (after a photo): end it as the stock stop does, then start again
            self.say("the recorder still ran the old recording: ending it first")
            if not self.command("stop") or not self.command("start"):
                raise StartError(
                    f"the camera did not take the movie task's start {when}: run again"
                )
        self.recording = True
        try:
            self._find()
        except UnavailableError:
            self.base = 0
        if not (self.base and self._starts_within(1.0)):
            self.recording = False
            self.command("stop")
            raise StartError(f"the camera did not start recording {when}: run again")
        self.schedule()

    def restart(self) -> None:
        """Stop and start again before the recorder's limit ends the recording by itself, as fast as the camera
        allows: one stop press, ``REC_READY``, one start press (one more if the camera ignored it).

        Raises:
            StartError: the recording did not start again.
        """
        self.say("restarting the recording before the camera's limit")
        self.recording = False
        if self.started_direct:
            if not self.command("stop"):
                # nothing more is sent: a start now could meet a movie task that does not answer it
                raise StartError(
                    "the camera did not end the recording cleanly: switch the camera off and on, then run again"
                )
            # both ends answered and MOV_TASK is in state 2: the encoder has stopped, start at once
            self._direct_start("again after its restart")
            return
        self.press("stop")
        for attempt in range(2):
            self.wait(REC_READY)
            self.press("start")
            self.recording = True
            self._find()
            if self.encoder_runs(0.3):
                break
            if attempt:
                raise StartError(
                    "the camera did not start recording again after its restart: run again"
                )
            self.recording = False
        left = seconds_left(self.link)
        self.restart_at = self.clock() + max(left - MARGIN, left / 2)


@contextlib.contextmanager
def recording(recorder: Recorder) -> Iterator[Recorder]:
    """Record while the block runs: ``start`` first, ``stop`` at the end, whatever ends the block.

    After the stop, the camera gets ``CLOSE_FILE`` to finish the movie file before the caller closes the session.
    """
    recorder.start()
    try:
        yield recorder
    finally:
        try:
            recorder.stop()
        finally:
            recorder.wait(CLOSE_FILE)


#: After the encoder stops, the time the camera gets to finish the movie file on the card before the session ends.
CLOSE_FILE = 3.0


def ring_base(link: Transport, wait: Callable[[float], None] = time.sleep) -> int:
    """The stream's start from the pool table, read until the recording has made it (up to 5 s).

    Raises:
        UnavailableError: when the table holds no address.
    """
    for _ in range(10):
        word: int = struct.unpack("<I", link.peek(RING_ENTRY, 4))[0]
        if 0x40000000 <= word < LOW:
            word += 0x40000000
        if LOW <= word and word + RING_SPAN <= HIGH:
            return word
        wait(0.5)
    raise UnavailableError(
        f"the pool table word 0x{RING_ENTRY:08X} holds no address: the movie recording did not start"
    )


def reader(
    recorder: Recorder,
    say: Callable[[str], None] = print,
) -> Samples | Ring:
    """The way to follow the stream: the encoder's own samples when the heap holds them, else the ring compared
    with what was read (``Ring``)."""
    link = recorder.link
    if recorder.samples_at:
        say(f"following the encoder's own frame samples at 0x{recorder.samples_at:08X}")
        return Samples(link.peek, recorder.samples_at)
    base = recorder.base
    say(
        f"no frame samples found: following the ring at 0x{base:08X} by comparing what was read"
    )
    ring = Ring(lambda at, n: link.peek(base + at, n))
    ring.sync(recorder.wait)
    return ring


def run(
    recorder: Recorder,
    put: Callable[[int, bytes, float], None],
    decoder: Decoder,
    frames: int = 0,
    say: Callable[[str], None] = print,
    clock: Callable[[], float] = time.monotonic,
    profile: Profile | None = None,
    wait: Callable[[float], None] = time.sleep,
    report: Report | None = None,
    ring: Samples | Ring | None = None,
) -> tuple[int, float]:
    """Follow the recording and give each decoded frame's JPEG to ``put(index, jpeg, captured)`` (``captured``: the
    ``clock`` time its access unit was read); ``frames`` 0 runs until interrupted.

    Polls run on this thread; decoding and JPEG encoding on a worker thread, which takes every access unit (a
    decoder cannot skip one). Every 2 s it says the frame rate. Before the recorder's limit, the recording is
    restarted and the stream followed again. ``ring`` is the reader to start with (default: ``reader``). Returns
    the frames given to ``put`` and the seconds.
    """
    show = profile is not None
    profile = profile or Profile()
    report = report or Report()
    units: queue.Queue[tuple[bytes, float, int] | None] = queue.Queue()
    ring = ring or reader(recorder, say)
    last_put = [0.0]
    last_unit = [clock()]
    last_check = [0.0]
    done = threading.Event()
    failed: list[BaseException] = []
    count = [0]

    def worker() -> None:
        """Decode and encode until None comes or enough frames are out."""
        try:
            while (item := units.get()) is not None:
                unit, captured, number = item
                at = clock()
                out = decoder.frames(unit)
                decoded = clock()
                profile.note("decode", decoded - at)
                # every unit is decoded (the next ones need it), but a frame later than STALE past its time to be
                # shown is not made a JPEG, so a slow computer drops frames instead of falling behind
                if not out or decoded - (captured + PACE) > STALE:
                    profile.dropped += 1
                    report.dropped += 1
                    continue
                for frame in out:
                    jpeg = decoder.jpeg(frame)
                    profile.note("encode", clock() - decoded)
                    profile.encode += clock() - at
                    profile.encoded += 1
                    # shown at its estimated capture plus PACE: frames a burst brought come out evenly
                    early = captured + PACE - clock()
                    if early > 0:
                        wait(early)
                    now = clock()
                    if last_put[0]:
                        profile.note("put gap", now - last_put[0])
                    last_put[0] = now
                    put(count[0], jpeg, captured)
                    width, height, level = decoder.measure(frame)
                    report.served(number, now, (width, height), level)
                    count[0] += 1
                if frames and count[0] >= frames:
                    break
        except BaseException as error:  # noqa: B902 - handed to the polling thread
            failed.append(error)
        done.set()

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    start = last = clock()
    shown = 0
    total = 0
    stamp = 0.0
    try:
        while not done.is_set():
            restart = None
            if recorder.due(clock()):
                restart = recorder.restart
            elif recorder.recording and (
                recorder.nudge.is_set()
                or clock() - last_unit[0] > STALL
                and clock() - last_check[0] > STALL
            ):
                # no frame for a while, or a photo was taken: if the encoder stopped, the camera ended the
                # recording (a photo does), so start it again at once
                recorder.nudge.clear()
                if not recorder.encoder_runs(0.3):
                    restart = recorder.resume
                elif clock() - last_unit[0] > LOST_READER:
                    say(
                        "the encoder runs but no frame came: following its stream again"
                    )
                    ring = reader(recorder, say)
                    decoder.started = False
                    last_unit[0] = clock()
                last_check[0] = clock()
            if restart is not None:
                before = clock()
                restart()
                report.restarts.append((before, clock()))
                if not (
                    isinstance(ring, Samples) and ring.first == recorder.samples_at
                ):
                    ring = reader(recorder, say)
                # else the same samples: Samples.poll sees the new recording's numbers start again
                decoder.started = False  # the new stream starts with its own IDR
                last_unit[0] = clock()
            at = clock()
            got = ring.poll()
            now = clock()
            profile.read += now - at
            profile.note("poll", now - at)
            # when each unit was first seen; a ring that does not say: one frame time apart, the last one now
            seen = getattr(ring, "stamps", None) or [
                now - (len(got) - 1 - i) * PERIOD for i in range(len(got))
            ]
            numbers = getattr(ring, "numbers", None) or [0] * len(got)
            if got:
                last_unit[0] = now
            for i, unit in enumerate(got):
                profile.reads += 1
                total += len(unit)
                # at least a frame time after the unit before (a poll that sees several at once spreads them out
                # again), and never later than now
                stamp = min(now, max(seen[i], stamp + PERIOD))
                units.put((unit, stamp, numbers[i]))
            report.missed = getattr(ring, "missed", 0)
            profile.frame_bytes = total // max(profile.reads, 1)
            if not got:
                wait(0.005)
            now = clock()
            if now - last >= 2:
                rate = (count[0] - shown) / (now - last)
                ring_line = ""
                events = getattr(ring, "events", [])
                if show:
                    ring_line = (
                        f"; wraps {ring.wraps}, resyncs {ring.resyncs}"
                        + "".join(f"; {event}" for event in events)
                    )
                events.clear()
                say(
                    f"{rate:.1f} fps"
                    + (
                        f", {profile.line()}; {profile.gaps()}{ring_line}"
                        if show
                        else ""
                    )
                )
                last, shown = now, count[0]
    finally:
        units.put(None)
        if done.is_set() or failed:
            thread.join(5)
    if failed:
        raise failed[0]
    return count[0], clock() - start
