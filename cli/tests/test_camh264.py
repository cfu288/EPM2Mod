"""Tests of the H.264 source of USB live view (``epm2mod.camh264``), without a camera.

    uv run python -m unittest discover -s cli/tests

``Encoder`` writes made-up access units into a ring as the camera's movie encoder does (camera, 2026-12-11): each
starts with the access unit delimiter and the same PPS; at the end of the video part the writer starts again at the
beginning, over the frames of the last lap.
"""

from __future__ import annotations

import json
import random
import threading
import time
from collections.abc import Callable, Sequence
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import ROOT  # noqa: E402  (puts cli/src on the path)

from epm2mod import camh264, camlink, camlive, camprim, camrecipes, camshell  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402

PPS = b"\x00\x00\x00\x01\x68" + bytes(range(44))


class NoRecorder:
    """A recorder that never restarts: the run follows only the reader it is given."""

    restart_at = 0.0
    recording = False
    photos_taken = restarted_after = 0
    flowing = threading.Event()

    def due(self, now: float) -> bool:
        return False


def follow_run(
    ring: object,
    put: Callable[[int, bytes, float], None],
    width: int,
    frames: int,
    say: Callable[[str], None],
) -> tuple[int, float]:
    """``camh264.run`` on ``ring`` with ``camh264.Decoder(width)`` (a test patches it), no recorder."""
    decoder = camh264.Decoder(width)
    if not hasattr(decoder, "measure"):
        decoder.measure = lambda frame: (0, 0, 0.0)  # type: ignore[method-assign]
    return camh264.run(NoRecorder(), put, decoder, frames, say=say, ring=ring)  # type: ignore[arg-type]  # the same 49 bytes in every frame, as on the camera


class Encoder:
    """A ring of ``span`` bytes that the writer fills with frames, starting over before ``limit``."""

    def __init__(
        self, span: int = 0x40000, limit: int = 0x30000, seed: int = 1
    ) -> None:
        self.span, self.limit, self.rng = span, limit, random.Random(seed)
        self.ring = bytearray(span)
        self.at = 0
        self.restart = 0  # where the writer starts again
        self.written: list[bytes] = []
        self.number = 0
        self.lap()  # an old lap, so the ring is full of old frames and old delimiters

    def frame(self, size: int | None = None) -> bytes:
        """One access unit: delimiter, PPS, SEI with a counter, slice with no start code inside, ending in 0x80."""
        self.number += 1
        size = size or self.rng.randrange(2000, 9000)
        body = self.rng.randbytes(size).replace(b"\x00", b"\x01") + b"\x80"
        idr = self.number % 15 == 1
        sei = b"\x00\x00\x01\x06\x01\x09" + bytes([self.number & 0xFF]) * 9
        return (
            b"\x00\x00\x00\x01\x09\x30"
            + PPS
            + sei
            + (b"\x00\x00\x01\x65" if idr else b"\x00\x00\x01\x41")
            + body
        )

    def write(self, unit: bytes, part: float = 1.0) -> None:
        """Write ``unit`` (or its first ``part``) at the writer's place; start over when it would pass ``limit``."""
        if self.at + len(unit) > self.limit:
            self.at = self.restart
        n = int(len(unit) * part)
        self.ring[self.at : self.at + n] = unit[:n]
        if part == 1.0:
            self.at += len(unit)
            self.written.append(unit)

    def lap(self) -> None:
        while True:
            before = self.at
            self.write(self.frame())
            if self.at < before:  # started over
                break

    def read(self, offset: int, length: int) -> bytes:
        assert offset % 2 == 0 and length % 2 == 0 and 0 < length <= camlink.PEEK_MAX, (
            offset,
            length,
        )
        return bytes(self.ring[offset : offset + length])


def follow(enc: Encoder) -> camh264.Ring:
    ring = camh264.Ring(enc.read, span=enc.span)

    def meanwhile(_: float) -> None:
        for _ in range(3):
            enc.write(enc.frame())

    ring.sync(wait=meanwhile)
    return ring


class RingTests(unittest.TestCase):
    def test_frames_come_whole_and_in_order(self) -> None:
        enc = Encoder()
        ring = follow(enc)
        mark = len(enc.written)
        for _ in range(5):
            enc.write(enc.frame())
        got = ring.poll()
        # the newest frame of the sync is first, the last frame written waits for the next delimiter
        self.assertEqual(got, enc.written[mark - 1 : mark + 4])

    def test_across_the_wrap(self) -> None:
        enc = Encoder()
        ring = follow(enc)
        seen: list[bytes] = []
        start = len(enc.written) - 1
        for _ in range(80):  # more than two laps
            enc.write(enc.frame())
            seen += ring.poll()
        # the frame before the writer starts again ends with the last byte that changed: when its last bytes
        # happen to equal the old ones there, they are missing (a few bytes of the last slice, in 1 of 256 wraps)
        for got, want in zip(seen, enc.written[start : start + len(seen)]):
            self.assertTrue(want.startswith(got) and len(want) - len(got) <= 2)
        self.assertGreater(len(seen), 75)

    def test_a_frame_half_written_waits(self) -> None:
        enc = Encoder()
        ring = follow(enc)
        ring.poll()
        unit = enc.frame()
        enc.write(unit, part=0.5)
        # the frame before it is complete now; the half-written one waits
        self.assertEqual(ring.poll(), [enc.written[-1]])
        self.assertEqual(ring.poll(), [])
        enc.write(unit)
        enc.write(enc.frame())
        self.assertEqual(ring.poll()[-1], unit)

    def test_one_read_per_poll_and_finished_bytes_not_read_again(self) -> None:
        enc = Encoder()
        ring = follow(enc)
        ring.poll()
        reads: list[tuple[int, int]] = []
        inner = ring.read

        def counting(offset: int, length: int) -> bytes:
            reads.append((offset, length))
            return inner(offset, length)

        ring.read = counting
        unit = enc.frame(size=40000)
        starts = []
        for part in (
            0.25,
            0.5,
            0.75,
            1.0,
        ):  # the frame is written while the computer polls
            enc.write(unit, part=part)
            before = len(reads)
            ring.poll()
            self.assertEqual(len(reads) - before, 1)  # one peek a poll
            starts.append(reads[-1][0])
        self.assertEqual(
            starts, sorted(starts)
        )  # each read starts past what the writer had finished
        self.assertGreater(starts[-1], starts[0] + 20000)
        enc.write(enc.frame())
        self.assertEqual(ring.poll()[-1], unit)

    def test_a_frame_longer_than_a_read(self) -> None:
        enc = Encoder(span=0x200000, limit=0x180000)
        ring = follow(enc)
        ring.poll()
        big = enc.frame(size=3 * camh264.READ_MIN)
        enc.write(big)
        enc.write(enc.frame())
        got: list[bytes] = []
        for _ in range(10):  # the reads grow with what is new: a few polls
            got += ring.poll()
        self.assertEqual(got[-1], big)

    def test_no_recording(self) -> None:
        enc = Encoder()
        with self.assertRaises(UnavailableError):
            camh264.Ring(enc.read, span=enc.span).sync(wait=lambda _: None)


class RunTests(unittest.TestCase):
    def test_a_slow_encoder_skips_frames_instead_of_falling_behind(self) -> None:
        import time
        from unittest import mock

        class Units:
            """A ring that completes a frame every 5 ms."""

            n = 0

            def poll(self) -> list[bytes]:
                time.sleep(0.005)
                self.n += 1
                return [b"unit %d" % self.n]

        class Slow:
            """Decodes at once, but takes 50 ms per JPEG."""

            def __init__(self, width: int) -> None:
                pass

            def frames(self, unit: bytes) -> list[bytes]:
                return [unit]

            def jpeg(self, frame: bytes) -> bytes:
                time.sleep(0.05)
                return frame

        ages: list[float] = []
        with mock.patch.object(camh264, "Decoder", Slow):
            count, _ = follow_run(
                Units(),
                lambda i, f, captured: ages.append(time.monotonic() - captured),
                640,
                frames=10,
                say=lambda t: None,
            )
        self.assertEqual(count, 10)
        # shown PACE after capture, plus at most STALE late and one JPEG: never the whole queue
        self.assertLess(max(ages), camh264.PACE + camh264.STALE + 0.06, ages)


class BurstTests(unittest.TestCase):
    def test_units_that_come_in_bursts_are_all_shown(self) -> None:
        import time
        from unittest import mock

        class Bursts:
            """A ring that gives 3 units at once every 100 ms, as one poll of the camera does."""

            n = 0

            def poll(self) -> list[bytes]:
                time.sleep(0.1)
                self.n += 3
                return [b"unit %d" % k for k in range(self.n - 3, self.n)]

        class Fast:
            """Decodes and encodes at once."""

            def __init__(self, width: int) -> None:
                pass

            def frames(self, unit: bytes) -> list[bytes]:
                return [unit]

            def jpeg(self, frame: bytes) -> bytes:
                return frame

        shown: list[bytes] = []
        with mock.patch.object(camh264, "Decoder", Fast):
            follow_run(
                Bursts(),
                lambda i, f, captured: shown.append(f),
                640,
                frames=9,
                say=lambda t: None,
            )
        self.assertEqual(shown, [b"unit %d" % k for k in range(9)])

    def test_a_burst_comes_out_evenly(self) -> None:
        import time
        from unittest import mock

        class Bursts:
            """3 units at once every 100 ms: 30 frames a second, in bursts."""

            n = 0

            def poll(self) -> list[bytes]:
                time.sleep(0.1)
                self.n += 3
                return [b"unit %d" % k for k in range(self.n - 3, self.n)]

        class Fast:
            def __init__(self, width: int) -> None:
                pass

            def frames(self, unit: bytes) -> list[bytes]:
                return [unit]

            def jpeg(self, frame: bytes) -> bytes:
                return frame

        times: list[float] = []
        with mock.patch.object(camh264, "Decoder", Fast):
            follow_run(
                Bursts(),
                lambda i, f, captured: times.append(time.monotonic()),
                640,
                frames=15,
                say=lambda t: None,
            )
        gaps = [b - a for a, b in zip(times[3:], times[4:])]
        # without pacing the gaps are 0, 0, 100 ms; paced they are one frame time each
        self.assertLess(max(gaps), 0.06, gaps)
        self.assertGreater(min(gaps), 0.015, gaps)


class CostModelTests(unittest.TestCase):
    """A peek costs 20 ms plus 1 ms per 11 KB, and the encoder writes frames at 30 fps (camera, 2026-12-11)."""

    def follow(
        self, size: int, frames: int, change: Callable[[Encoder], None] | None = None
    ) -> tuple[list[float], camh264.Ring]:
        """Run the H.264 source against a writer thread; ``change`` alters how it wraps after 1.5 s."""
        import threading
        import time
        from unittest import mock

        enc = Encoder(span=0x400000, limit=0x2A0000)
        lock = threading.Lock()
        stop = threading.Event()
        start = time.monotonic()

        def writer() -> None:
            nxt = time.monotonic()
            while not stop.is_set():
                if change and time.monotonic() - start > 1.5:
                    change(enc)
                unit = enc.frame(size=size)
                for part in (0.5, 1.0):  # written in two halves over the frame time
                    with lock:
                        enc.write(unit, part=part)
                    nxt += camh264.PERIOD / 2
                    time.sleep(max(0.0, nxt - time.monotonic()))

        def peek(offset: int, length: int) -> bytes:
            time.sleep(0.020 + length / 11e6)
            with lock:
                return enc.read(offset, length)

        class Fast:
            def __init__(self, width: int) -> None:
                pass

            def frames(self, unit: bytes) -> list[bytes]:
                return [unit]

            def jpeg(self, frame: bytes) -> bytes:
                return frame

        threading.Thread(target=writer, daemon=True).start()
        try:
            ring = camh264.Ring(peek)
            ring.sync()
            times: list[float] = []
            with mock.patch.object(camh264, "Decoder", Fast):
                follow_run(
                    ring,
                    lambda i, f, c: times.append(time.monotonic()),
                    640,
                    frames=frames,
                    say=lambda t: None,
                )
        finally:
            stop.set()
        return times, ring

    def test_keeps_up_with_the_camera(self) -> None:
        times, ring = self.follow(46000, 120)
        gaps = [b - a for a, b in zip(times[10:], times[11:])]
        self.assertGreater(len(times) / (times[-1] - times[0]), 27)
        self.assertLess(max(gaps), 0.1, sorted(gaps)[-5:])
        self.assertGreater(ring.wraps, 0)

    def test_a_writer_that_starts_its_laps_elsewhere_is_found_again(self) -> None:
        # on the camera, after about 28 s, the reader lost the writer for 0.65-2.3 s once a lap (2026-12-11): a lap
        # that starts at another place than the beginning does that to a reader that only looks at the beginning
        def elsewhere(enc: Encoder) -> None:
            enc.restart = 0x20000

        times, ring = self.follow(75000, 150, elsewhere)
        gaps = [b - a for a, b in zip(times[10:], times[11:])]
        self.assertEqual(ring.resyncs, 1)  # found once, then each lap at its new start
        self.assertEqual(ring.restart, 0x20000)
        self.assertLess(max(gaps), 0.3, sorted(gaps)[-5:])
        self.assertEqual(sum(gap > 0.1 for gap in gaps), 1)


class SampleCamera:
    """Camera memory while it records, built from the camera's own layout (data/camera-samples.json, run samp2 of
    2026-12-11): the framework heap's entries, its 87 sample objects at their addresses, and the ring at 0xA52B2400.
    ``frame()`` writes the next frame into the ring as the encoder does (starting again at the ring's beginning
    before ``limit``) and fills that frame's video sample: number at +0x50, start at +0x58 (uncached), capacity
    0xBF440 at +0x5C, and, while the frame is in flight (``keep`` frames), its byte count + 1 at +0x64 and 1 at +0x68.
    """

    RING = 0xA52B2400

    def __init__(self, limit: int = 0x2A0000, keep: int = 2, seed: int = 3) -> None:
        import json
        import struct

        from support import ROOT

        layout = json.loads(
            (ROOT / "cli" / "tests" / "data" / "camera-samples.json").read_text()
        )
        self.struct = struct
        self.regions: dict[int, bytearray] = {}
        heap = [layout["setup"]] + [w for e in layout["entries"] for w in e] + [0] * 7
        self.regions[camprim.HEAP] = bytearray(
            struct.pack(f"<{len(heap)}I", *heap) + bytes(4 * 449)
        )
        self.objects = [
            int(o["address"], 16) if isinstance(o["address"], str) else o["address"]
            for o in layout["objects"]
        ]
        lo = min(self.objects)
        self.heap_lo = lo
        self.regions[lo] = bytearray(max(self.objects) + camprim.SAMPLE_SIZE - lo)
        for o, address in zip(layout["objects"], self.objects):
            at = address - lo
            capacity = (
                int(o["capacity"], 16)
                if isinstance(o["capacity"], str)
                else o["capacity"]
            )
            struct.pack_into("<I", self.regions[lo], at, camprim.SAMPLE_CLASS)
            struct.pack_into("<I", self.regions[lo], at + 0x70, camprim.SAMPLE_SECOND)
            struct.pack_into("<I", self.regions[lo], at + 0x5C, capacity)
        self.video = sorted(
            a
            for a, o in zip(self.objects, layout["objects"])
            if (
                int(o["capacity"], 16)
                if isinstance(o["capacity"], str)
                else o["capacity"]
            )
            == camprim.VIDEO_CAPACITY
        )
        self.regions[self.RING] = bytearray(0x400000)
        self.limit, self.keep = limit, keep
        self.at = 0
        self.number = 0
        self.rng = random.Random(seed)
        self.written: dict[int, bytes] = {}
        self.peeks: list[tuple[int, int]] = []

    def frame(self, size: int | None = None) -> bytes:
        size = size or self.rng.randrange(40000, 90000)
        self.number += 1
        unit = (
            b"\x00\x00\x00\x01\x09\x30"
            + self.rng.randbytes(size).replace(b"\x00", b"\x01")
            + b"\x80"
        )
        if self.at + len(unit) > self.limit:
            self.at = 0
        ring = self.regions[self.RING]
        ring[self.at : self.at + len(unit)] = unit
        sample = self.video[(self.number - 1) % len(self.video)] - self.heap_lo
        objects = self.regions[self.heap_lo]
        self.struct.pack_into("<I", objects, sample + 0x50, self.number)
        self.struct.pack_into("<I", objects, sample + 0x58, self.RING + self.at)
        self.struct.pack_into("<II", objects, sample + 0x64, len(unit) + 1, 1)
        old = self.number - self.keep  # the muxer has written it: released
        if old > 0:
            released = self.video[(old - 1) % len(self.video)] - self.heap_lo
            self.struct.pack_into("<II", objects, released + 0x64, 0, 0)
        self.written[self.number] = unit
        self.at += len(unit)
        return unit

    def peek(self, address: int, length: int) -> bytes:
        assert (
            address % 2 == 0 and length % 2 == 0 and 0 < length <= camlink.PEEK_MAX
        ), (hex(address), length)
        self.peeks.append((address, length))
        out = bytearray(length)
        for base, data in self.regions.items():
            lo, hi = max(address, base), min(address + length, base + len(data))
            if lo < hi:
                out[lo - address : hi - address] = data[lo - base : hi - base]
        return bytes(out)


class SampleTests(unittest.TestCase):
    def test_the_samples_are_found_in_the_heap(self) -> None:
        cam = SampleCamera()
        for _ in range(3):
            cam.frame()
        self.assertEqual(camprim.find_samples(cam.peek), 0xA07E3144)

    def test_no_recording(self) -> None:
        cam = SampleCamera()
        regions = cam.regions[cam.heap_lo]
        for address in cam.video:  # no video samples yet
            regions[address - cam.heap_lo + 0x5C : address - cam.heap_lo + 0x60] = (
                bytes(4)
            )
        with self.assertRaises(UnavailableError):
            camprim.find_samples(cam.peek)

    def follow(
        self, cam: SampleCamera, frames: int, per_poll: int = 1
    ) -> tuple[list[bytes], camh264.Samples]:
        reader = camh264.Samples(cam.peek, camprim.find_samples(cam.peek))
        reader.poll()  # starts after the newest complete frame
        start = cam.number
        got: list[bytes] = []
        for _ in range(frames // per_poll):
            for _ in range(per_poll):
                cam.frame()
            got += reader.poll()
        return got[: frames - 1], reader

    def test_each_frame_exactly_and_in_order(self) -> None:
        cam = SampleCamera()
        for _ in range(3):
            cam.frame()
        first = cam.number
        got, reader = self.follow(cam, 120)  # three laps of the ring
        want = [cam.written[n] for n in range(first, first + len(got))]
        self.assertEqual(got, want)
        self.assertGreaterEqual(reader.wraps, 2)
        self.assertEqual(reader.missed, 0)

    def test_one_read_for_the_samples_and_one_for_the_frames(self) -> None:
        cam = SampleCamera()
        for _ in range(3):
            cam.frame()
        reader = camh264.Samples(cam.peek, camprim.find_samples(cam.peek))
        reader.poll()
        cam.frame()
        cam.frame()
        cam.frame()
        cam.peeks.clear()
        got = reader.poll()
        self.assertEqual(len(got), 3)
        self.assertEqual(
            len(cam.peeks), 2
        )  # the 60 samples, then the three frames at once

    def test_a_frame_before_the_ring_starts_again_without_its_count(self) -> None:
        cam = SampleCamera(
            keep=0
        )  # every sample released at once: no byte count to use
        for _ in range(3):
            cam.frame()
        first = cam.number
        got, reader = self.follow(cam, 60)
        for n, unit in zip(range(first, first + len(got)), got):
            self.assertTrue(
                unit.startswith(cam.written[n]), n
            )  # the frame, perhaps with bytes after it

    def test_a_new_recording_that_numbers_from_1_again(self) -> None:
        # after a photo ended the movie, the next recording's frames are 1, 2, ... while most samples still hold the
        # old recording's numbers (fake camera, 2026-12-12)
        cam = SampleCamera()
        for _ in range(200):
            cam.frame()
        reader = camh264.Samples(cam.peek, camprim.find_samples(cam.peek))
        reader.poll()
        cam.number = 0  # the new recording
        got: list[bytes] = []
        for _ in range(10):
            cam.frame()
            got += reader.poll()
        self.assertGreaterEqual(len(got), 7)
        self.assertEqual(got[-1], cam.written[cam.number - 1])

    def test_a_reader_that_falls_a_lap_behind_goes_on(self) -> None:
        cam = SampleCamera()
        for _ in range(3):
            cam.frame()
        reader = camh264.Samples(cam.peek, camprim.find_samples(cam.peek))
        reader.poll()
        for _ in range(100):  # more frames than samples, and more than the ring holds
            cam.frame()
        got = reader.poll()
        self.assertGreater(reader.missed, 0)
        for unit in got:
            self.assertTrue(unit.startswith(camh264.AUD))
        cam.frame()
        self.assertEqual(reader.poll(), [cam.written[cam.number - 1]])

    def test_keeps_up_with_the_camera(self) -> None:
        """A peek costs 20 ms plus 1 ms per 11 KB and the encoder writes 75 KB frames at 30 fps."""
        import threading
        import time
        from unittest import mock

        cam = SampleCamera()
        lock = threading.Lock()
        stop = threading.Event()
        for _ in range(3):
            cam.frame()

        def encoder() -> None:
            nxt = time.monotonic()
            while not stop.is_set():
                with lock:
                    cam.frame(size=75000)
                nxt += camh264.PERIOD
                time.sleep(max(0.0, nxt - time.monotonic()))

        def peek(address: int, length: int) -> bytes:
            time.sleep(0.020 + length / 11e6)
            with lock:
                return cam.peek(address, length)

        class Fast:
            def __init__(self, width: int) -> None:
                pass

            def frames(self, unit: bytes) -> list[bytes]:
                return [unit]

            def jpeg(self, frame: bytes) -> bytes:
                return frame

        threading.Thread(target=encoder, daemon=True).start()
        try:
            reader = camh264.Samples(peek, camprim.find_samples(peek))
            times: list[float] = []
            with mock.patch.object(camh264, "Decoder", Fast):
                follow_run(
                    reader,
                    lambda i, f, c: times.append(time.monotonic()),
                    640,
                    frames=150,
                    say=lambda t: None,
                )
        finally:
            stop.set()
        gaps = [b - a for a, b in zip(times[10:], times[11:])]
        self.assertGreater(len(times) / (times[-1] - times[0]), 28)
        self.assertLess(max(gaps), 0.1, sorted(gaps)[-5:])
        self.assertEqual(reader.missed, 0)


class RecCamera:
    """A ``camlink.Transport`` for the recorder: live view pages that change, the media state, the pool table, the
    recorder's limit, and the encoder, whose span changes at each wait from the start press until ``lag`` waits after
    the stop press. ``ignore`` start presses are ignored (the camera's 1-1.5 s after a stop). ``hook(line)`` runs
    before each shell line (to send a signal at that moment)."""

    BASE = 0xA52B2400
    PRESS = ["ui key skey 4617 0", "ui key skey 4617 1"]

    def __init__(
        self,
        live: bool = True,
        card: int = 0xF000,
        lag: int = 1,
        fail_stop: bool = False,
        running: bool = False,
        ignore: int = 0,
    ) -> None:
        self.live_view, self.card, self.lag, self.fail_stop, self.ignore = (
            live,
            card,
            lag,
            fail_stop,
            ignore,
        )
        self.lines: list[str] = []
        self.said: list[str] = []
        self.writing = running
        self.stop_in: int | None = None
        self.version = self.n = 0
        self.hook: Callable[[str], None] = lambda line: None
        self.guard = camshell.Guard(ALLOW)
        #: After a photo: the seconds the camera shows the photo and ignores the movie button (camera run 1b).
        self.lockout, self.busy, self.clock = 0.0, 0.0, 0.0
        #: The camera came up from live in 0x5101 and ignores buttons there until a half press is released (MTP run).
        self.focusing = False
        #: After a photo while recording the camera waits in 0x5302 until a movie press, which does not record.
        self.after_shot = False
        #: False: the camera does not take `mov exec` (its answer lacks the command's name).
        self.direct_ok = True
        #: True: `mov exec 1` is taken but the encoder never starts.
        self.ignore_direct = False
        #: Waits the movie task stays in state 10 after the encoder stopped (camera movx2: > 0.3 s).
        self.end_waits, self.ending = 3, 0
        #: True after the first end has finished: MOV_TASK waits in MOV_ENDED (state 10) for the second.
        self.ended = False
        #: After a photo during a `mov exec` recording: MOVREC still runs it while MOV_TASK is in state 2 (movx4);
        #: a start then gets MOV_RET_UNDEF_COMMAND and leaves MOV_TASK in state 6 with no frames (``hollow``).
        self.recorder_runs = self.hollow = False
        #: True: the photo leaves MOVREC running (movx4, a `mov exec` recording).
        self.direct_photo = False
        #: MOVREC's stop cause byte (0x602ADFF4), and a fixed MOV_TASK state function instead of the modelled one.
        self.cause: int = 0
        self.mov_function: int | None = None
        #: The card-write switch word (1 + the movie writes skipped).
        self.skips = 41
        #: A fixed MOV_TASK state number instead of the modelled one (None).
        self.mov_state: int | None = None
        #: How long a photo's save keeps MediaCtrl's writing flag at 1 (s; camera mflag1 2026-12-12: 1.24 s).
        self.save_time, self.flag_until = 0.0, 0.0
        #: The GUI state of live view: 0x5100, or 0x5300 while the camera shoots for the PC (MTP run 2026-12-12).
        self.live_state = 0x5100

    def task_state(self) -> int:
        """MOV_TASK's state number, as the camera's (or ``mov_state``)."""
        if self.mov_state is not None:
            return self.mov_state
        if (self.writing and self.stop_in is None) or self.hollow:
            return 6
        return 10 if self.writing or self.ending > 0 or self.ended else 2

    def peek(self, address: int, length: int) -> bytes:
        import struct

        if (
            address == camprim.MOV_STATE
        ):  # 6 recording, 10 while it ends and until the second end, 2 ready
            return struct.pack("<I", self.task_state())
        if address == 0xA02ADFF4:  # MOVREC's stop cause byte
            return struct.pack("<I", self.cause)
        if address == camprim.MOV_CONTEXT and self.mov_function is not None:
            return struct.pack("<I", self.mov_function)
        if address == camprim.MOV_CONTEXT:
            state = self.task_state()
            function = (
                (camprim.MOV_ENDED if self.ended else camprim.MOV_ENDING)
                if state == 10
                else 0x7E6C506C if state == 6 else 0x7E6C48D0
            )
            return struct.pack("<I", function)
        if address == camprim.MEDIA_WRITING:
            return struct.pack("<I", int(self.clock < self.flag_until))
        if address == camprim.GUI_STATE:
            state = (
                0x5302
                if self.after_shot
                else (
                    0x2B00
                    if self.busy > 0
                    else 0x5101 if self.focusing else self.live_state
                )
            )
            return struct.pack("<H", state)

        words = {
            camprim.RING_ENTRY: self.BASE,
            camprim.MEDIA_OVERRIDE: 0xFFFF,
            camprim.MEDIA_STATE: self.card,
            camprim.LIMIT: 47850,
            camlink.WRITES_OFF_WORD: self.skips,
        }
        if address in words:
            return struct.pack("<I", words[address]).ljust(length, b"\0")
        if self.BASE <= address < self.BASE + camh264.RING_SPAN:
            return bytes([self.version & 0xFF]) * length
        if address == camlive.PAGES[0]:
            self.n += 1
            return bytes([self.n & 0xFF if self.live_view else 0]) * length
        return bytes(length)  # no heap: the recorder follows the ring

    def live(self, parameter: int) -> int:
        return camlink.OK

    def has_op(self, code: int) -> bool:
        return True

    def write(self, code: int, params: Sequence[int]) -> int:
        """A card operation: to ``card_model`` when a test gives one, else not supported."""
        card = getattr(self, "card_model", None)
        return 0x2005 if card is None else int(card.write(code, params))

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        return (
            self.objects(code, list(params))
            if hasattr(self, "objects")
            else (0x2005, b"")
        )

    def events(self) -> tuple[bytes, list[int]]:
        return b"", []

    def shell(self, line: str) -> str:
        self.hook(line)
        assert self.guard.check(line) is None, line
        if self.fail_stop and self.lines and line.endswith(" 0") and self.writing:
            raise UnavailableError("the camera did not answer within 5 s")
        self.lines.append(line)
        if line.startswith("mov exec "):
            # camera 2026-12-12 (movx1): the answer names the command; 1 starts, 2 stops, in any GUI state
            if not self.direct_ok:
                return "mov_dbg_exec \n"
            state = self.task_state()
            # the camera drops a start outside state 2 and a first end outside 6 (the line would never answer); a
            # second end sent before the first one's wait is over (MOV_ENDING) takes the first one's answer
            assert (line == "mov exec 1" and state == 2) or (
                line == "mov exec 2" and (state == 6 or self.ended)
            ), (line, state, self.ended)
            if line == "mov exec 1" and self.recorder_runs:
                self.hollow = True
                return (
                    "mov_dbg_exec \n 00000001\nmov debug commands MOV_CMD_RECORD_START\n"
                    "[rec]->[mov]mov_rec_check_request write:MOV_RET_UNDEF_COMMAND: 00000010\n"
                )
            if line == "mov exec 2" and self.hollow:
                self.hollow = self.recorder_runs = False  # MOVREC's old recording ends with it
                self.ending = self.end_waits + 1
                return "mov_dbg_exec \n 00000002\nmov debug commands MOV_CMD_RECORD_END\n"
            if line == "mov exec 2" and self.ended:
                self.ended = False  # the second end: MOV_TASK goes back to state 2
                return (
                    "mov_dbg_exec \n 00000002\nmov debug commands MOV_CMD_RECORD_END\n"
                )
            if line == "mov exec 1":
                if self.ignore_direct:
                    self.mov_state = 5  # the start never ends
                if not self.writing and self.stop_in is None and not self.ignore_direct:
                    self.writing = True
                return "mov_dbg_exec \n 00000001\nmov debug commands MOV_CMD_RECORD_START\n"
            if self.writing and self.stop_in is None:
                self.stop_in = self.lag
            return "mov_dbg_exec \n 00000002\nmov debug commands MOV_CMD_RECORD_END\n"
        if line == "ui key skey 257 1":  # a photo ends a movie (camera, 2026-12-12)
            self.flag_until = self.clock + self.save_time
            self.recorder_runs = self.writing and self.direct_photo
            self.writing, self.stop_in, self.busy = False, None, self.lockout
            return ""
        if line == "ui key skey 256 1":
            self.focusing = False
        if line.startswith("ui key skey 25"):
            return ""
        if line.endswith(" 1"):
            if line == "ui key skey 4617 1" and self.after_shot:
                self.after_shot = False
                return "event = 00001209\nstate = 00000001\n"
            if not self.writing and self.stop_in is None:
                if self.busy > 0 or self.focusing:
                    pass  # the camera still finishes the photo: the press does nothing
                elif self.ignore:
                    self.ignore -= 1
                else:
                    self.writing = True
            elif self.writing and self.stop_in is None:
                self.stop_in = self.lag
        return "event = 00001209\nstate = 00000000\n"

    def close(self) -> None:
        pass

    def wait(self, seconds: float) -> None:
        self.clock += seconds
        self.busy -= seconds
        if self.writing:
            self.version += 1
            if self.stop_in is not None:
                self.stop_in -= 1
                if self.stop_in < 0:
                    self.writing, self.stop_in, self.ending = (
                        False,
                        None,
                        self.end_waits + 1,
                    )
        if self.ending > 0:
            self.ending -= 1
            if not self.ending:
                self.ended = True  # the first end has answered: the second is needed

    def recorder(self, direct: bool = False) -> camh264.Recorder:
        # the movie-button tests: the fallback for a camera that does not take `mov exec` (DirectTests: the default)
        return camh264.Recorder(
            self, say=self.said.append, wait=self.wait, direct=direct
        )

    def record(
        self, body: Callable[[camh264.Recorder], None], direct: bool = False
    ) -> None:
        with camh264.recording(self.recorder(direct)) as recorder:
            body(recorder)


ALLOW = camshell.AllowList.load(
    json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8"))
)


class RecorderTests(unittest.TestCase):
    """F1: every end presses the movie button once more and checks that the encoder stopped."""

    PRESS = RecCamera.PRESS

    def check(self, cam: RecCamera, presses: int = 2) -> None:
        self.assertEqual(cam.lines, self.PRESS * presses)
        self.assertFalse(cam.writing)
        self.assertTrue(any("recording stopped" in line for line in cam.said), cam.said)
        self.assertEqual(
            sum("(stop)" in line for line in cam.said), 2
        )  # each stop line and its answer is said

    def test_the_run_ends_by_itself(self) -> None:
        cam = RecCamera()
        cam.record(lambda r: self.assertGreater(r.restart_at, 0))
        self.check(cam)

    def test_ctrl_c_in_the_run(self) -> None:
        cam = RecCamera()

        def body(r: camh264.Recorder) -> None:
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            cam.record(body)
        self.check(cam)

    def test_a_signal_during_the_stop_press_waits_for_the_stop(self) -> None:
        import signal

        old = signal.signal(
            signal.SIGTERM, signal.default_int_handler
        )  # the command makes SIGTERM end as Ctrl-C
        try:
            cam = RecCamera()

            def term(line: str) -> None:
                if len(cam.lines) == 2:  # the stop press's first line
                    signal.raise_signal(signal.SIGTERM)

            cam.hook = term
            with self.assertRaises(
                KeyboardInterrupt
            ):  # delivered after the press and its release
                cam.record(lambda r: None)
        finally:
            signal.signal(signal.SIGTERM, old)
        self.assertEqual(cam.lines, self.PRESS * 2)

    def test_an_error_in_the_run(self) -> None:
        cam = RecCamera()

        def broken(r: camh264.Recorder) -> None:
            raise UnavailableError("a USB error")

        with self.assertRaises(UnavailableError):
            cam.record(broken)
        self.check(cam)

    def test_the_encoder_stops_late_or_not_at_all(self) -> None:
        cam = RecCamera(lag=3)
        cam.record(lambda r: None)
        self.check(cam)
        cam = RecCamera(lag=99)
        cam.record(lambda r: None)
        self.assertEqual(cam.lines, self.PRESS * 2)  # no third press
        self.assertTrue(any("still writes" in line for line in cam.said), cam.said)

    def test_a_failed_stop_press_is_said_and_not_repeated(self) -> None:
        cam = RecCamera(fail_stop=True)
        with self.assertRaises(UnavailableError):
            cam.record(lambda r: None)
        self.assertEqual(cam.lines, self.PRESS)
        self.assertTrue(
            any("stop press could not be sent" in line for line in cam.said), cam.said
        )

    def test_no_press_without_live_view_or_card(self) -> None:
        for cam, words in [
            (RecCamera(live=False), "live view did not start"),
            (RecCamera(card=camh264.NO_CARD), "no card"),
            (RecCamera(card=0x2000), "media state 0x2000"),
        ]:
            with self.subTest(words), self.assertRaises(camlink.StartError) as caught:
                cam.record(lambda r: None)
            self.assertIn(words, str(caught.exception))
            self.assertEqual(cam.lines, [])

    def test_a_camera_held_in_the_focusing_state_is_released_first(self) -> None:
        # MTP, camera 2026-12-12: after live the camera sat in 0x5101 and the movie button did nothing
        cam = RecCamera()
        cam.focusing = True
        cam.record(lambda r: self.assertTrue(cam.writing))
        self.assertEqual(cam.lines[:2], ["ui key skey 256 0", "ui key skey 256 1"])
        self.assertTrue(
            any("a half press and its release" in line for line in cam.said), cam.said
        )

    def test_after_a_photo_the_movie_button_leaves_the_photo_first(self) -> None:
        # MTP, camera 2026-12-12: after a photo the camera stayed in 0x5302; one movie press took it to 0x5100
        # without recording, and the next press recorded
        cam = RecCamera()
        recorder = cam.recorder()
        recorder.start()
        for line in camlive.PHOTO:
            cam.shell(line)
        cam.after_shot = True
        recorder.resume()
        self.assertTrue(cam.writing)
        self.assertFalse(cam.after_shot)
        self.assertEqual(
            cam.lines.count("ui key skey 4617 1"), 3
        )  # start, leave the photo, start
        self.assertTrue(
            any("to leave the photo" in line for line in cam.said), cam.said
        )

    def test_after_a_photo_over_mtp_the_start_follows_pc_live_view_at_once(self) -> None:
        # camera MTP run 2026-12-12 (d05b5f13): 0x5302 -> movie press -> 0x5300; the start waited 19 s for 0x5100
        cam = RecCamera()
        cam.live_state = camrecipes.PC_LIVE_VIEW
        recorder = cam.recorder()
        recorder.start()
        for line in camlive.PHOTO:
            cam.shell(line)
        cam.after_shot = True
        left: list[float] = []
        hook = cam.hook
        def hook_and_time(line: str) -> None:
            if line == "ui key skey 4617 1":
                left.append(cam.clock)
            hook(line)

        cam.hook = hook_and_time
        recorder.resume()
        self.assertTrue(cam.writing)
        leave, start = left[0], left[1]  # the press that leaves the photo, then the start
        self.assertLess(start - leave, 1.0 + 0.5)  # the press holds 0.5 s; the start within 1 s of 0x5300

    def test_a_recording_left_running_is_stopped_first(self) -> None:
        cam = RecCamera(running=True)
        cam.record(lambda r: self.assertTrue(cam.writing))
        self.assertEqual(cam.lines, self.PRESS * 3)  # stop the old one, start, stop
        self.assertTrue(any("already running" in line for line in cam.said), cam.said)

    def test_an_ignored_start_press_is_pressed_once_more(self) -> None:
        cam = RecCamera(ignore=1)
        cam.record(lambda r: self.assertTrue(cam.writing))
        self.assertEqual(cam.lines, self.PRESS * 3)
        cam = RecCamera(ignore=2)
        with self.assertRaises(camlink.StartError):
            cam.record(lambda r: None)
        self.assertEqual(cam.lines, self.PRESS * 2)
        recorder = RecCamera(ignore=2).recorder()
        with self.assertRaises(camlink.StartError):
            recorder.start()
        self.assertFalse(recorder.recording)  # a failed start leaves nothing to stop

    def test_the_skipped_writes_are_read_at_the_stop(self) -> None:
        cam = RecCamera()
        recorder = cam.recorder()
        recorder.writes_off = True
        with camh264.recording(recorder):
            pass
        self.assertEqual(recorder.skipped, 40)
        self.assertTrue(
            any("skipped 40 movie writes" in line for line in cam.said), cam.said
        )

    def test_restart_before_the_limit(self) -> None:
        cam = RecCamera()
        recorder = cam.recorder()
        recorder.start()
        self.assertAlmostEqual(
            recorder.restart_at - time.monotonic(),
            47850 * camh264.PERIOD - camh264.MARGIN,
            delta=5,
        )
        recorder.restart()
        self.assertTrue(cam.writing)
        recorder.stop()
        self.assertEqual(cam.lines, self.PRESS * 4)
        self.assertEqual(
            [why for _, why in recorder.presses], ["start", "stop", "start", "stop"]
        )


class DirectTests(unittest.TestCase):
    """The recording is started and stopped with `mov exec 1` and `mov exec 2`, whatever the GUI state."""

    START, STOP = ["mov exec 1"], ["mov exec 2"]

    def test_start_and_stop_send_one_line_each_and_no_button(self) -> None:
        cam = RecCamera()
        cam.focusing = (
            True  # 0x5101 after live (MTP): no half press is needed for the movie task
        )
        cam.record(lambda r: self.assertTrue(cam.writing), direct=True)
        self.assertEqual(
            cam.lines, self.START + self.STOP * 2
        )  # the stock stop's two ends
        self.assertFalse(cam.writing)
        self.assertEqual(cam.task_state(), 2)
        self.assertTrue(any("recording stopped" in line for line in cam.said), cam.said)

    def test_a_camera_without_mov_exec_falls_back_to_the_button(self) -> None:
        cam = RecCamera()
        cam.direct_ok = False
        cam.record(lambda r: self.assertTrue(cam.writing), direct=True)
        self.assertEqual(cam.lines, self.START + RecCamera.PRESS * 2)
        self.assertTrue(
            any("using the movie button" in line for line in cam.said), cam.said
        )

    def test_a_start_that_does_not_record_is_not_repeated(self) -> None:
        cam = RecCamera()
        cam.ignore_direct = True
        recorder = cam.recorder(direct=True)
        with self.assertRaises(camlink.StartError):
            recorder.start()
        self.assertEqual(
            cam.lines, self.START
        )  # a stop in state 5 would be held for ever: not sent
        self.assertFalse(recorder.recording)

    def test_a_photo_ends_a_direct_recording_first_and_starts_it_again_after_the_save(self) -> None:
        cam = RecCamera()
        cam.direct_photo, cam.save_time = True, 1.25  # the save of camera mflag1 (2026-12-12)
        took = {"mov exec 1": 0.32, "mov exec 2": 0.5}  # how long the camera took to answer (movx1, movx6)
        cam.hook = lambda line: setattr(cam, "clock", cam.clock + took.get(line, 0.0))
        recorder = camh264.Recorder(cam, say=cam.said.append, wait=cam.wait, clock=lambda: cam.clock, direct=True)
        with camh264.recording(recorder):
            controls = camlive.Controls(cam, ALLOW, wait=cam.wait)
            controls.around_photo = recorder.photo
            controls.photo()
            self.assertTrue(recorder.recording and cam.writing)
            movie = [line for line in cam.lines if line.startswith("mov exec")]
            self.assertEqual(movie, self.START + self.STOP * 2 + self.START)  # no line while the photo ran
            first_photo_line = cam.lines.index(camlive.PHOTO[0])
            self.assertLess(cam.lines.index("mov exec 2"), first_photo_line)
            self.assertGreater(len(cam.lines) - 1 - cam.lines[::-1].index("mov exec 1"), first_photo_line)
        (start, end), = recorder.photo_pauses
        print(f"the photo's pause in the fake camera with the camera's timings: {end - start:.2f} s")
        self.assertLess(end - start, 8.0)  # 6.4 s: 1.3 s of ends, 0.75 s of keys, 1 s of save, 3.3 s to the frames

    def test_after_a_photo_it_starts_again_with_one_line(self) -> None:
        cam = RecCamera()
        cam.after_shot = True  # 0x5302: the movie task does not care
        recorder = cam.recorder(direct=True)
        recorder.start()
        cam.writing = False  # the photo ended it
        recorder.resume()
        self.assertTrue(cam.writing)
        self.assertEqual(cam.lines, self.START * 2)

    def test_restart_before_the_limit_stops_and_starts_with_the_commands(self) -> None:
        cam = RecCamera()
        recorder = cam.recorder(direct=True)
        recorder.start()
        recorder.restart()
        self.assertTrue(cam.writing)
        recorder.stop()
        self.assertEqual(cam.lines, (self.START + self.STOP * 2) * 2)

    def test_a_recording_left_running_is_stopped_with_the_command(self) -> None:
        cam = RecCamera(running=True)
        cam.record(lambda r: self.assertTrue(cam.writing), direct=True)
        self.assertEqual(cam.lines, self.STOP * 2 + self.START + self.STOP * 2)

    def test_the_second_end_waits_for_the_first_ones_wait_to_end(self) -> None:
        # camera movx3: one end left MOV_TASK in state 10; a second end sent while 0x7E6C5542 still waits would take
        # the first one's answer (the fake asserts that neither happens, nor a start outside state 2)
        cam = RecCamera()
        cam.end_waits = 40  # 2 s of POLL waits in 0x7E6C5542
        recorder = cam.recorder(direct=True)
        recorder.start()
        recorder.restart()
        self.assertTrue(cam.writing)
        self.assertEqual(cam.lines, self.START + self.STOP * 2 + self.START)
        self.assertTrue(any("second end" in line for line in cam.said), cam.said)

    def test_no_second_end_when_the_movie_task_never_waits_for_it(self) -> None:
        cam = RecCamera()
        recorder = cam.recorder(direct=True)
        recorder.start()
        cam.end_waits = 10**6  # the first end never finishes
        recorder.stop()
        self.assertEqual(cam.lines, self.START + self.STOP)
        self.assertTrue(
            any("second end, after 10 s): not sent" in line for line in cam.said), cam.said
        )

    def test_no_start_is_sent_while_the_movie_task_stays_busy(self) -> None:
        cam = RecCamera()
        recorder = cam.recorder(direct=True)
        recorder.start()
        cam.writing, cam.mov_state = False, 10
        with self.assertRaises(camlink.StartError):
            recorder.resume()
        self.assertEqual(cam.lines, self.START)  # only the first start
        self.assertTrue(any("not 2 (ready)" in line for line in cam.said), cam.said)

    def test_no_stop_is_sent_when_no_recording_runs(self) -> None:
        cam = RecCamera()
        recorder = cam.recorder(direct=True)
        recorder.start()
        cam.writing = False  # the recording ended by itself: state 2
        recorder.stop()
        self.assertEqual(cam.lines, self.START)
        self.assertTrue(any("not sent" in line for line in cam.said), cam.said)

    def test_after_a_photo_the_old_recording_is_ended_before_the_start(self) -> None:
        # camera movx4: after a photo, `mov exec 1` got MOV_RET_UNDEF_COMMAND (MOVREC still ran the old recording)
        cam = RecCamera()
        cam.direct_photo = True
        recorder = cam.recorder(direct=True)
        recorder.start()
        for line in camlive.PHOTO:
            cam.shell(line)
        recorder.resume()
        self.assertTrue(cam.writing)
        self.assertEqual(
            [line for line in cam.lines if line.startswith("mov exec")],
            self.START * 2 + self.STOP * 2 + self.START,
        )
        self.assertTrue(any("still ran the old recording" in line for line in cam.said), cam.said)

    def test_a_start_finishes_an_end_the_camera_left_waiting(self) -> None:
        cam = RecCamera()
        recorder = cam.recorder(direct=True)
        recorder.start()
        cam.writing, cam.ended = False, True  # MOV_TASK waits in 0x7E6C5758 for the second end
        recorder.resume()
        self.assertTrue(cam.writing)
        self.assertEqual(cam.lines, self.START + self.STOP + self.START)
    def test_after_an_error_stop_nothing_is_sent_and_the_words_are_said(self) -> None:
        # camera movx5: after a recording stopped with an error, the restart wedged the camera
        cam = RecCamera()
        recorder = cam.recorder(direct=True)
        recorder.start()
        cam.writing, cam.cause = False, 4
        with self.assertRaises(camlink.StartError) as caught:
            recorder.resume()
        self.assertIn("switch the camera off and on", str(caught.exception))
        self.assertEqual(cam.lines, self.START)
        self.assertTrue(any(line.startswith("stop words:") for line in cam.said), cam.said)

    def test_no_start_when_the_state_number_and_function_disagree(self) -> None:
        # camera movx5: state 1 with the recording function 0x7E6C506C
        cam = RecCamera()
        cam.mov_function = camprim.MOV_FN_RECORDING  # state reads 2, the function does not
        recorder = cam.recorder(direct=True)
        with self.assertRaises(camlink.StartError) as caught:
            recorder.start()
        self.assertIsInstance(caught.exception, camrecipes.RecordingNotReady)
        self.assertIn("MOV_TASK function 0x7E6C506C", str(caught.exception))
        self.assertEqual(cam.lines, [])

    def test_a_line_that_never_answers_gives_up(self) -> None:
        cam = RecCamera()
        recorder = cam.recorder(direct=True)
        cam.hook = lambda line: time.sleep(1.0) if line.startswith("mov exec") else None
        with mock.patch.object(camprim, "LINE_WAIT", 0.2):
            with self.assertRaises(UnavailableError) as caught:
                recorder.start()
        self.assertIn("its shell is blocked", str(caught.exception))

    def test_a_direct_recording_is_restarted_within_ten_minutes(self) -> None:
        cam = RecCamera()
        recorder = cam.recorder(direct=True)
        recorder.start()
        self.assertLessEqual(recorder.restart_at - time.monotonic(), camh264.DIRECT_MAX + 1)
    def test_a_segment_restarts_after_its_bytes(self) -> None:
        # camera run1000: a recording stopped by itself after about 2 GiB; the planned restart comes at 1.5 GiB
        cam = RecCamera()
        recorder = cam.recorder(direct=True)
        recorder.writes_off = True
        recorder.start()
        self.assertFalse(recorder.due(cam.clock + 10))
        cam.skips += camh264.SEGMENT_BYTES // camh264.WRITE_SIZE
        self.assertTrue(recorder.due(cam.clock + 20))
        recorder.restart()
        self.assertTrue(cam.writing)
        self.assertFalse(recorder.due(cam.clock + 40))  # counted again from the new start
        self.assertEqual(cam.lines, self.START + self.STOP * 2 + self.START)

    def test_a_writes_off_session_deletes_the_empty_movie_files_at_its_start(self) -> None:
        from test_camtether import Card

        card = Card()
        card.shoot("PC120001.MOV", 0)  # left by an earlier session with the writes off
        card.shoot("PC120002.JPG", 10)
        cam = RecCamera()
        cam.objects, cam.card_model = card.read, card  # type: ignore[attr-defined]
        recorder = cam.recorder(direct=True)
        recorder.writes_off = True
        recorder.start()
        self.assertEqual(sorted(name for name, _ in card.files.values()), ["PC120002.JPG"])
        self.assertTrue(any("card: deleted PC120001.MOV" in line for line in cam.said), cam.said)
        self.assertLess(
            next(i for i, line in enumerate(cam.said) if "deleted PC120001.MOV" in line),
            next(i for i, line in enumerate(cam.said) if "mov exec 1" in line),
        )  # before the first recording

    def test_a_failed_delete_is_said_and_the_session_goes_on(self) -> None:
        from test_camtether import Card

        card = Card()
        cam = RecCamera()
        cam.objects, cam.card_model = card.read, card  # type: ignore[attr-defined]
        card.write = lambda code, params: 0x200F  # type: ignore[method-assign]
        card.shoot("PC130001.MOV", 0)
        recorder = cam.recorder(direct=True)
        recorder.writes_off = True
        recorder.start()  # does not raise
        self.assertTrue(recorder.recording)
        self.assertTrue(any("were not deleted" in line for line in cam.said), cam.said)

    def test_the_segment_time_is_configurable(self) -> None:
        cam = RecCamera()
        recorder = camh264.Recorder(cam, say=cam.said.append, wait=cam.wait, direct=True, segment=60.0)
        recorder.start()
        self.assertLessEqual(recorder.restart_at - time.monotonic(), 61)
    def test_a_restart_keeps_the_sample_row_it_found(self) -> None:
        # camera run1100: searching the heap again after a restart took about 4 s (a 5.4 s gap)
        import struct

        row = bytearray(camprim.VIDEO_SAMPLES * camprim.SAMPLE_SIZE)
        for k in range(camprim.VIDEO_SAMPLES):
            struct.pack_into("<I", row, k * camprim.SAMPLE_SIZE, camprim.SAMPLE_CLASS)
            struct.pack_into("<I", row, k * camprim.SAMPLE_SIZE + 0x70, camprim.SAMPLE_SECOND)
        cam = RecCamera()
        plain = cam.peek
        cam.peek = lambda a, n: bytes(row[:n]) if a == 0xA07E3144 else plain(a, n)  # type: ignore[method-assign,assignment]
        recorder = cam.recorder(direct=True)
        recorder.samples_at = 0xA07E3144
        before = cam.clock
        with mock.patch.object(camh264, "find_samples", side_effect=AssertionError("searched again")):
            recorder._find()
        self.assertEqual(recorder.samples_at, 0xA07E3144)
        self.assertLess(cam.clock - before, 0.5)
        self.assertFalse(camprim.sample_row(plain, 0xA07E3144))  # a row that is gone is searched for again
    def test_a_new_recording_is_followed_from_its_first_frame(self) -> None:
        # camera runseg: after each restart the first frame served was the new recording's 16th (0.5 s lost)
        import struct

        first, base, size = 0xA07E3144, 0xA52B2400, 0x100
        samples = bytearray(camprim.VIDEO_SAMPLES * camprim.SAMPLE_SIZE)

        def put(number: int) -> None:
            at = ((number - 1) % camprim.VIDEO_SAMPLES) * camprim.SAMPLE_SIZE
            struct.pack_into("<I", samples, at + 0x50, number)
            struct.pack_into("<I", samples, at + 0x58, base + (number % 1000) * size)

        def peek(address: int, length: int) -> bytes:
            if address == first:
                return bytes(samples[:length])
            block = camh264.AUD + bytes(size - len(camh264.AUD))  # a frame every ``size`` bytes
            offset = (address - base) % size
            return (block * (length // size + 2))[offset : offset + length]

        for n in range(1000, 1060):
            put(n)
        reader = camh264.Samples(peek, first)
        reader.poll()
        for n in range(1060, 1063):
            put(n)
        self.assertEqual(reader.poll() and reader.numbers[-1], 1061)
        for n in range(1, 6):  # the new recording overwrites the first samples
            put(n)
        got: list[int] = []
        for _ in range(3):
            reader.poll()
            got += reader.numbers
        self.assertEqual(got[0], 1)
        self.assertEqual(got, sorted(got))

class StallTests(unittest.TestCase):
    """A photo ends the recording on the camera: the run sees the encoder stop and starts it again at once."""

    def test_a_photo_ends_the_recording_and_it_starts_again(self) -> None:
        cam = RecCamera()
        recorder = cam.recorder()
        recorder.start()
        for line in camlive.PHOTO:
            cam.shell(line)
        self.assertFalse(cam.writing)
        recorder.resume()
        self.assertTrue(cam.writing)
        self.assertEqual(cam.lines.count("ui key skey 4617 1"), 2)

    def test_the_start_press_waits_for_live_view_after_a_photo(self) -> None:
        # camera run 1b: a start press 1 s after a photo did nothing; the model ignores presses for 1.2 s
        cam = RecCamera()
        cam.lockout = 1.2
        recorder = cam.recorder()
        recorder.start()
        for line in camlive.PHOTO:
            cam.shell(line)
        before = cam.clock
        recorder.resume()
        self.assertTrue(cam.writing)
        self.assertEqual(
            cam.lines.count("ui key skey 4617 1"), 2
        )  # the first start and one more, no wasted press
        self.assertLess(cam.clock - before, 2.0)  # the lockout, one press and the check

    def test_a_start_press_in_the_lockout_is_pressed_again(self) -> None:
        cam = RecCamera()
        recorder = cam.recorder()
        recorder.start()
        cam.writing, cam.ignore = False, 1
        recorder.resume()
        self.assertTrue(cam.writing)
        self.assertEqual(cam.lines.count("ui key skey 4617 1"), 3)

    def test_the_run_starts_a_stopped_recording_within_2_s(self) -> None:
        from unittest import mock

        class Recorder:
            """The camera stops recording after 15 frames; resume starts it again."""

            restart_at = 0.0
            busy = threading.Lock()

            def due(self, now: float) -> bool:
                return False
            recording = True
            photos_taken = restarted_after = 0

            def __init__(self) -> None:
                self.nudge = threading.Event()
                self.flowing = threading.Event()
                self.running = True
                self.resumed: list[float] = []

            def encoder_runs(self, within: float = 1.0) -> bool:
                time.sleep(within)
                return self.running

            def resume(self) -> None:
                self.resumed.append(time.monotonic())
                after.append((False, self.flowing.is_set()))  # the photo's last unit did not set it
                time.sleep(0.8)  # the start press and the encoder check
                self.running = True

        recorder = Recorder()
        after: list[tuple[bool, bool]] = []  # (restarted, flowing) at each poll after the photo

        class Units:
            n = 0

            def poll(self) -> list[bytes]:
                time.sleep(camh264.PERIOD)
                if not recorder.running:
                    return []
                self.n += 1
                if self.n == 15 and not recorder.resumed:
                    recorder.running = False  # a photo ended the recording; this unit is its last
                    recorder.photos_taken += 1
                    recorder.flowing.clear()
                if self.n > 15:
                    after.append((bool(recorder.resumed), recorder.flowing.is_set()))
                return [b"unit %d" % self.n]

        class Fast:
            def __init__(self, width: int) -> None:
                self.started = True

            def frames(self, unit: bytes) -> list[bytes]:
                return [unit]

            def jpeg(self, frame: bytes) -> bytes:
                return frame

            def measure(self, frame: bytes) -> tuple[int, int, float]:
                return (0, 0, 0.0)

        times: list[float] = []
        with mock.patch.object(camh264, "reader", lambda r, say: Units()):
            camh264.run(
                recorder,  # type: ignore[arg-type]
                lambda i, f, c: times.append(time.monotonic()),
                Fast(640),  # type: ignore[arg-type]
                frames=40,
                say=lambda t: None,
                ring=Units(),  # type: ignore[arg-type]
            )
        self.assertEqual(len(recorder.resumed), 1)
        gaps = [b - a for a, b in zip(times, times[1:])]
        self.assertLess(max(gaps), 2.0, sorted(gaps)[-3:])
        # a tether read waits for ``flowing``: clear from the photo, through its last unit, until the restart
        self.assertEqual(after[0], (False, False))
        self.assertEqual(after[1], (True, True))  # set again by the units after the restart
        self.assertTrue(recorder.flowing.is_set())

    def test_a_photo_nudges_the_run(self) -> None:
        link = RecCamera()
        controls = camlive.Controls(link, ALLOW, wait=lambda s: None)
        nudge = threading.Event()
        controls.on_photo = nudge.set
        controls.photo()
        self.assertTrue(nudge.is_set())


class TransferTests(unittest.TestCase):
    def test_a_signal_waits_until_the_transaction_ends(self) -> None:
        import signal
        import struct

        tag = 0x42424242
        text = b"x\0"
        head = struct.pack("<IHHI", 12 + len(text), 2, 0x902A, 0)
        reads = [b"USBS" + struct.pack("<IIB", tag + i, 0, 0) for i in range(4)]
        answers = [
            reads[0],
            head + struct.pack("<I", 12 + len(text)),
            reads[1],
            head + text,
            reads[2],
            struct.pack("<IHHI", 12, 3, 0x2001, 0),
            reads[3],
        ]

        class In:
            def __init__(self) -> None:
                self.n = 0

            def read(self, size: int, timeout: int = 0) -> bytes:
                self.n += 1
                if self.n == 3:  # in the middle: Ctrl-C
                    signal.raise_signal(signal.SIGINT)
                return answers.pop(0)

        class Out:
            def write(self, data: bytes) -> int:
                return len(data)

        old = signal.signal(signal.SIGINT, signal.default_int_handler)
        try:
            with self.assertRaises(KeyboardInterrupt):
                camshell.Wrap(Out(), In()).request(0x902A, [47], receive=True)  # type: ignore[arg-type]
        finally:
            signal.signal(signal.SIGINT, old)
        self.assertEqual(answers, [])  # the transaction was read to its end first


class DecoderTests(unittest.TestCase):
    def test_frames_from_an_encoded_stream(self) -> None:
        try:
            import av
        except ImportError:
            self.skipTest("PyAV is not installed")
        import io

        from PIL import Image

        out = io.BytesIO()
        container = av.open(out, "w", format="h264")
        stream = container.add_stream(
            "libx264", rate=30, options={"x264-params": "aud=1:bframes=0"}
        )
        stream.width, stream.height, stream.pix_fmt = 320, 180, "yuv420p"
        for i in range(8):
            frame = av.VideoFrame.from_image(Image.new("RGB", (320, 180), (i * 30, 100, 200)))  # type: ignore[no-untyped-call]
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)
        container.close()
        data = out.getvalue()
        units = [u for u in data.split(camh264.AUD) if u]
        decoder = camh264.Decoder(160)
        # a frame before the first IDR is skipped
        self.assertEqual(decoder.jpegs(camh264.AUD + units[1]), [])
        jpegs = [j for u in units for j in decoder.jpegs(camh264.AUD + u)]
        self.assertEqual(len(jpegs), 8)
        with Image.open(io.BytesIO(jpegs[0])) as first:
            self.assertEqual(first.size, (160, 90))
        decoder = camh264.Decoder(160)
        frames = [f for u in units for f in decoder.frames(camh264.AUD + u)]
        width, height, level = decoder.measure(frames[0])
        self.assertEqual((width, height), (320, 180))
        self.assertGreater(level, 0)


if __name__ == "__main__":
    unittest.main()
