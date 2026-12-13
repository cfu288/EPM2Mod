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
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

from . import camprim, camrecipes
from .camlink import HIGH, LOW, PEEK_MAX, StartError, Transport
from .camlive import PAGES, Profile, Report
from .camprim import (  # the state words, here for the experiment scripts and tests too
    GUI_STATE,
    HEAP,
    LIMIT,
    LINE_WAIT,
    MEDIA_OVERRIDE,
    MEDIA_STATE,
    MOV_CONTEXT,
    MOV_ENDED,
    MOV_ENDING,
    MOV_FN_READY,
    MOV_FN_RECORDING,
    MOV_READY,
    MOV_RECORDING,
    MOV_STARTING,
    MOV_STATE,
    RING_ENTRY,
    SAMPLE_CLASS,
    SAMPLE_SECOND,
    SAMPLE_SIZE,
    STOP_WORDS,
    VIDEO_CAPACITY,
    VIDEO_SAMPLES,
    find_samples,
    sample_row,
)
from .camrecipes import (
    AFTER_SHOT,
    FOCUSING,
    LIVE_VIEWS,
    MOV_READY_WAIT,
    POLL,
    STILL_RECORDING,
)
from .camshell import SETUP
from .errors import UnavailableError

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
#: The movie task's own start and stop (`mov exec`, factory shell): MOV_CMD_RECORD_START / END go straight to
#: MOV_TASK, below the GUI, so no GUI state, half press or wait after a photo is needed (camera 2026-12-12, movx1:
#: started from the PC screen, 30 fps, stopped). The rules of each state are in ``camprim`` and ``camrecipes``.
DIRECT = camrecipes.DIRECT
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
        return {
            n: (v.start, v.count, v.final)
            for n, v in camprim.video_samples(self.peek, self.first).items()
        }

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


#: The card's media state when a movie can start, and with no card (boot lab).
MEDIA_READY, NO_CARD = 0xF000, 0x1001
#: The longest recording the recorder allows (1740 s), when the limit word holds nothing sensible.
LIMIT_MAX = 1740
#: How long before the recorder's limit the computer restarts the recording.
MARGIN = 30.0
#: After a stop, the camera ignores the movie button for about 1 to 1.5 s (Mark One, on the E-M5).
REC_READY = 1.5
#: A half press and its release.
HALF = tuple(camrecipes.key_line(press) for press in camrecipes.HALF)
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


def check_card(link: Transport) -> None:
    """Raise when the camera's start check would refuse a movie.

    Raises:
        StartError: no card, or a card the camera cannot record to now.
    """
    state = camprim.media_state(link)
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
    frames = camprim.recorder_limit(link)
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
        #: What the layer 2 recipes use; its log is ``presses``: (time, why) of each movie command and press.
        self.cam = camrecipes.Cam(link, say, wait, clock)
        self.presses = self.cam.log
        #: Set by a control that may have ended the recording (a photo does): the run checks the encoder at once.
        self.nudge = threading.Event()
        #: Held by ``photo`` and by the run's restarts, so that neither runs inside the other.
        self.busy = threading.Lock()
        #: Set while the stream runs; cleared by ``photo`` until the first frame after the restart (``run``). A
        #: tether read waits for it, so it does not slow the restart.
        self.flowing = threading.Event()
        self.flowing.set()
        #: The photos taken, and how many of them a restart has followed (``run`` sets ``flowing`` when equal).
        self.photos_taken = self.restarted_after = 0
        #: (start, end) clock times of each pause that ``photo`` made in a `mov exec` recording.
        self.photo_pauses: list[tuple[float, float]] = []
        #: True when live switched the card writes off: ``stop`` then reads how many writes the camera skipped.
        self.writes_off = False
        #: The card's objects when this session started with the writes off (``camrecipes.card_snapshot``); None
        #: until then, or when the camera did not list them: then no file is deleted.
        self.card_start: camrecipes.CardSnapshot | None = None
        self.skipped: int | None = None

    def photo(self, take: Callable[[], list[str]]) -> list[str]:
        """Take a photo with ``take`` (the key presses); return their answers.

        During a `mov exec` recording the photo is not taken into the running recording: on usb-tools-6 every photo
        taken while a `mov exec` recording ran left the camera hanging (2026-12-12, teth6, movx6, mflag2), while
        photos during button-started recordings worked. So the recording is ended first with the stock two-stage end
        (``camrecipes.stop_recording``, which waits for MOV_TASK's state 2), the photo is taken, the camera's save is
        waited out with peeks only (``camrecipes.wait_card_idle``), and the recording is started again. A
        button-started recording keeps the old way (the photo ends it, ``resume`` starts it again).

        Raises:
            StartError: the recording did not end (no photo is taken), the save did not end, or it did not start
                again.
        """
        with self.busy:
            self.photos_taken += 1
            self.flowing.clear()
            if not (self.recording and self.started_direct):
                return take()
            before = self.clock()
            self.recording, self.restart_at = False, 0.0
            self.say("a photo during a mov exec recording: ending the recording first")
            if not camrecipes.stop_recording(self.cam):
                raise StartError(
                    "the camera did not end the recording before the photo, so no photo was taken: run again"
                )
            answers = take()
            if not camrecipes.wait_card_idle(self.cam):
                raise StartError(
                    "the camera still saves the photo: the recording is not started again; wait, then run again"
                )
            self._direct_start("again after the photo")
            self.restarted_after = self.photos_taken
            self.tidy(keep_newest=True)
            self.photo_pauses.append((before, self.clock()))
            self.say(f"the photo paused the stream for {self.clock() - before:.1f} s")
            return answers

    def press(self, why: str) -> None:
        """Press and release the movie button, as a hand press does; say each line and its answer.

        Raises:
            UnavailableError: as the link.
        """
        camrecipes.press_movie_button(self.cam, why)

    def command(self, why: str) -> bool:
        """Send the movie task's own start (``camrecipes.send_start``) or stop (``camrecipes.stop_recording``);
        True when the camera took it. ``answer`` keeps the start's answer.

        Raises:
            UnavailableError: as the link.
        """
        self.answer = ""
        if why == "stop":
            return camrecipes.stop_recording(self.cam)
        reply = camrecipes.send_start(self.cam)
        self.answer = reply.text if reply else ""
        return reply is not None and camrecipes.START in reply.text

    def _stop_after_failed_start(self) -> None:
        """End a start that the movie task took while the encoder did not run; a refusal is said, not raised, so
        that the caller's error about the start is the one reported.

        Raises:
            UnavailableError: as the link.
        """
        try:
            self.command("stop")
        except camrecipes.CameraStateError as error:
            self.say(str(error))

    def schedule(self) -> None:
        """Set ``restart_at`` before the recorder's limit, and within ``DIRECT_MAX`` for a direct recording."""
        left = seconds_left(self.link)
        self.restart_at = self.clock() + max(left - MARGIN, left / 2)
        if self.started_direct:
            self.restart_at = min(self.restart_at, self.clock() + self.segment)
            self.skips_at_start = self.skip_count()

    def skip_count(self) -> int:
        """The movie writes the camera skipped in this session (0 with the card writes on)."""
        return max(camprim.card_write_switch(self.link) - 1, 0)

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
                # not sent: the allow-list refused the line (a movie task that is not ready raises in send_start)
                raise StartError(
                    "the movie task's start was refused: check the allow-list, then run again"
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
        if self.writes_off and self.card_start is None:
            try:
                self.card_start = camrecipes.card_snapshot(self.cam)
            except UnavailableError as error:
                self.say(
                    f"card: its files were not listed ({error}): no empty movie file will be deleted"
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
                if state not in LIVE_VIEWS:
                    self.say(
                        f"GUI state 0x{state:04X}, not live view (0x5100 or 0x5300): pressing start anyway"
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
                self._stop_after_failed_start()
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
        except camrecipes.CameraStateError as error:
            self.say(
                str(error)
            )  # nothing was sent; the encoder check below says whether it still records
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
                self.tidy(keep_newest=False)
                return
        self.say(
            "the encoder still writes 5 s after the stop press: the recording goes on; press the movie button "
            "on the camera"
        )

    def tidy(self, keep_newest: bool) -> None:
        """With the card writes off, delete the empty movie files this session left (each start leaves one):
        ``camrecipes.delete_empty_movies``. A failure is said, and the stream goes on.

        Raises:
            PermissionError: the guard refused an operation (a bug: nothing is sent).
        """
        if not self.writes_off or self.card_start is None:
            return
        try:
            camrecipes.delete_empty_movies(self.cam, self.card_start, keep_newest)
        except UnavailableError as error:
            self.say(f"card: the empty movie files were not deleted: {error}")

    def count_skips(self) -> None:
        """With the card writes off, read and say how many movie writes the camera skipped (usb-tools-3)."""
        if not self.writes_off:
            return
        word = camprim.card_write_switch(self.link)
        self.skipped = word - 1 if word else None
        self.say(
            f"the camera skipped {self.skipped} movie writes: nothing was written to the card"
            if word
            else "the card-write switch was off: the movie may have been written to the card"
        )

    def ready(self, wait_for: float = READY_WAIT) -> int:
        """Bring the camera to plain live view (``LIVE_VIEWS``) before a movie press; return the state
        (``camrecipes.return_to_live_view``)."""
        return camrecipes.return_to_live_view(self.cam, wait_for)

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
            f"the recording stopped by itself (GUI state 0x{camprim.gui_state(self.link):04X}): starting it again"
        )
        self.recording = False
        if self.started_direct:
            words = camrecipes.stop_words(self.cam)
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
        """Start with the movie task's own command and check the encoder (``resume``).

        Raises:
            StartError: the camera did not take the start, or the encoder did not run; that start is stopped.
        """
        if not camrecipes.start_after_stop(self.cam):
            raise StartError(
                f"the camera did not take the movie task's start {when}: run again"
            )
        self._check_started(when)

    def _check_started(self, when: str) -> None:
        """After a direct start: find the stream and check that the encoder runs, then schedule the restart.

        Raises:
            StartError: the encoder did not run; that start is stopped.
        """
        self.recording = True
        try:
            self._find()
        except UnavailableError:
            self.base = 0
        if not (self.base and self._starts_within(1.0)):
            self.recording = False
            self._stop_after_failed_start()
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
            camrecipes.restart_segment(self.cam)
            self._check_started("again after its restart")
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
        word = camprim.stream_address(link)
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
                else:
                    recorder.restarted_after = (
                        recorder.photos_taken
                    )  # the photo did not end it
                if restart is None and clock() - last_unit[0] > LOST_READER:
                    say(
                        "the encoder runs but no frame came: following its stream again"
                    )
                    ring = reader(recorder, say)
                    decoder.started = False
                    last_unit[0] = clock()
                last_check[0] = clock()
            if restart is not None:
                before = clock()
                with recorder.busy:
                    restart()
                    recorder.restarted_after = recorder.photos_taken
                    recorder.tidy(keep_newest=True)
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
                if recorder.restarted_after == recorder.photos_taken:
                    recorder.flowing.set()  # the first frame after the restart: tether reads may go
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
