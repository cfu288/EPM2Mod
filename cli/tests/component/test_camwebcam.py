"""Tests of the USB webcam (layer 3, ``camwebcam``) with the fake camera of ``fakecam``.

The test names match the emulator and fake-camera plan in experiments/2026-12-13-webcam-rebuild/DESIGN.md, section 4.
"""

from __future__ import annotations

import csv
import http.client
import inspect
import json
import struct
import threading
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

T = TypeVar("T")
from unittest import mock


from epm2mod import cammovie, camrecipes
from epm2mod import camwebcam as W
from epm2mod.camlink import StartError
from epm2mod.errors import UnavailableError

import support
from fake_encoder import SAMPLES_CACHED, Clock, FakeRam, FakeRecorder, StubDecoder
from featurecases import case


def session(
    seconds: float,
    unplug: tuple[float, float] | None = None,
    segment: float = W.SEGMENT,
) -> tuple[W.Report, list[str]]:
    """Run a webcam session on the fake camera for ``seconds`` fake s; ``unplug``: (from, to) with no camera."""
    ram, calls = FakeRam(), list[str]()
    clock = Clock(ram)
    report = W.Report()

    def wait(s: float) -> None:
        """Move time on; pull and put back the cable at the ``unplug`` times."""
        clock.wait(s)
        if unplug:
            ram.unplugged = unplug[0] <= clock() < unplug[1]

    def open_recorder() -> FakeRecorder:
        """The camera, unless it is unplugged."""
        if ram.unplugged:
            raise UnavailableError("no camera")
        return FakeRecorder(ram, clock, calls)

    W.run(
        open_recorder,
        StubDecoder(),
        W.Latest(),
        report,
        threading.Event(),
        seconds=seconds,
        say=lambda _: None,
        clock=clock,
        wait=wait,
        segment=segment,
    )
    return report, calls


class Reader(unittest.TestCase):
    """``find_samples`` and ``FrameReader`` follow the encoder."""

    def test_follows_and_counts(self) -> None:
        """Frames come out in order, each whole, none missed; a wrap of the ring loses nothing."""
        ram = FakeRam()
        clock = Clock(ram)
        ram.record(0.0)
        clock.wait(0.2)
        reader = W.FrameReader(ram.peek, cammovie.find_samples(ram.peek), clock)
        numbers: list[int] = []
        for _ in range(100):  # 10 s: the ring wraps about 7 times
            numbers += [f.number for f in reader.poll()]
            clock.wait(0.1)
        self.assertEqual(numbers, list(range(numbers[0], numbers[-1] + 1)))
        self.assertEqual(reader.missed, 0)

    def follow(self, ram: FakeRam, seconds: float, pace: float = 0.1) -> tuple[W.FrameReader, list[W.Frame]]:
        """Record and read for ``seconds`` fake s, polling every ``pace`` s."""
        clock = Clock(ram)
        ram.record(0.0)
        clock.wait(0.2)
        reader = W.FrameReader(ram.peek, cammovie.find_samples(ram.peek), clock)
        frames: list[W.Frame] = []
        for _ in range(round(seconds / pace)):
            frames += reader.poll()
            clock.wait(pace)
        return reader, frames

    def test_starts_at_any_frame(self) -> None:
        """Wherever the first poll finds the encoder, it gives frames at once. When it began at frame 60, the reader took
        that frame's address for an old one and waited 0.9 s (camera, webcam-19, 2026-12-29)."""
        for listed in (True, False):
            for first in range(50, 125):  # the newest frame at the first poll
                with self.subTest(listed=listed, first=first):
                    ram = FakeRam()
                    ram.frame_list = listed
                    clock = Clock(ram)
                    ram.record(0.0)
                    clock.wait((first - 0.5) / 30)
                    reader = W.FrameReader(ram.peek, cammovie.find_samples(ram.peek), clock)
                    reader.poll()
                    self.assertEqual(reader.cuts["stale"], 0)
                    self.assertGreaterEqual(reader.last, ram.number - 2)

    def assert_exact(self, ram: FakeRam, frames: list[W.Frame], first_lap: int = 0) -> None:
        """Every frame once, in order, and each the encoder's bytes exactly, after the first ``first_lap`` frames."""
        numbers = [f.number for f in frames]
        self.assertEqual(numbers, list(range(numbers[0], numbers[-1] + 1)))
        wrong = [f.number for f in frames[first_lap:] if f.data != ram.written[f.number]]
        self.assertEqual(wrong, [])

    def test_cuts_are_exact(self) -> None:
        """Each frame ends one byte before the next frame's delimiter, and before a wrap where the bytes stop
        changing: no byte after it, which Apple's decoder refuses (task 036)."""
        ram = FakeRam()
        reader, frames = self.follow(ram, 10.0)
        # the first poll's wrap has no earlier read of the bytes after its frame: the stream starts after it
        self.assertEqual(reader.cuts["long"], 0)
        self.assertLessEqual(reader.cuts["dropped"], 1)
        self.assertGreater(reader.cuts["wrap"], 5)
        self.assert_exact(ram, frames, first_lap=60)
        self.assertEqual(reader.missed, 0)

    @staticmethod
    def wrap_cut(
        frame: bytes, after: bytes, start: int, n: int, chance: bool, seen: bool
    ) -> tuple[W.FrameReader, bytes, int]:
        """Cut ``frame`` at a wrap, ``after`` behind it, against a copy of the ring whose bytes all differ from the
        frame's (but its last byte, with ``chance``). With ``seen``, a poll before the cut saw the frame's final byte
        count; at the cut the camera has cleared it, as it does about 20 ms before the next frame shows (wrap count
        notes 2026-12-19). Also returns the peeks and the clock's moves during the cut (0 each: it waits for
        nothing)."""
        now, shown, peeks = [0.0], [False], [0]

        def peek(address: int, length: int) -> bytes:
            peeks[0] += 1
            if address == cammovie.FRAME_LIST:
                return bytes(length)  # a firmware without the frame list
            table = bytearray(length)
            for k in range(cammovie.VIDEO_SAMPLES):
                struct.pack_into("<I", table, k * cammovie.SAMPLE_SIZE, cammovie.SAMPLE_CLASS)
                struct.pack_into("<I", table, k * cammovie.SAMPLE_SIZE + 0x70, cammovie.SAMPLE_SECOND)
            k = n % cammovie.VIDEO_SAMPLES * cammovie.SAMPLE_SIZE
            struct.pack_into("<II", table, k + 0x50, n % W.FRAME_WRAP, start)
            if shown[0]:
                struct.pack_into("<II", table, k + 0x64, len(frame), 1)
            return bytes(table)

        reader = W.FrameReader(peek, 0xA0300000, lambda: now[0])
        shown[0] = seen
        reader.poll()  # the poll before the cut: frame n is the newest, so nothing is cut yet
        shown[0] = False
        old = bytes(b ^ 0xFF for b in frame)
        if chance:
            old = old[:-1] + frame[-1:]
        reader._keep(start, old + after)
        peeks[0], then = 0, now[0]
        with mock.patch("time.sleep", side_effect=AssertionError("the reader slept at a wrap")):
            unit, _, _ = reader._cut(frame + after, start, {n: (start, 0), n + 1: (start - 0x200000, 0)}, n)
        return reader, unit or b"", peeks[0] + int(now[0] != then)

    def test_soak045_wrap_cuts(self) -> None:
        """Replay of soak 045's wrap cuts: 7 frames whose last byte equalled the old byte there were cut 1 byte short
        (VideoToolbox refused each, -12909). With the count an earlier poll saw, each ends at its byte count; with
        none, the cut stays where the copy shows it, and counts as a fallback. Neither reads or waits at the cut.

        Each case puts the frame and the 128 bytes the wrap probe read after it in front of a copy of the ring that
        matches the probe's record: the bytes after the frame as read, and the frame's last byte equal to the old one
        (the last case, a cut that was right, differs from the copy throughout)."""
        golden = Path(__file__).parents[1] / "golden"
        cases = json.loads((golden / "soak045-wrap-cuts.json").read_text())["cases"]
        blob, at = (golden / "soak045-wrap-cuts.h264").read_bytes(), 0
        shown, never = [], []
        for case in cases:
            frame, after = blob[at : at + case["bytes"]], bytes.fromhex(case["after"])
            at += case["bytes"]
            chance = case["cut"] < case["bytes"]
            reader, unit, waits = self.wrap_cut(frame, after, case["start"], case["number"], chance, True)
            shown.append(unit == frame)
            self.assertEqual((reader.cuts["awaited"], waits), (1, 0))
            reader, unit, waits = self.wrap_cut(frame, after, case["start"], case["number"], chance, False)
            never.append(len(unit))  # 045's cut: 1 byte short for the first 7
            self.assertEqual((reader.cuts["fallback"], waits), (1, 0))
        self.assertEqual(shown, [True] * len(cases))
        self.assertEqual(never, [case["cut"] for case in cases])

    def test_soak046_wrap_counts(self) -> None:
        """Replay of soak 046's 122 wrap cuts before its restart: a poll had seen the final byte count of 13 of them
        before the cut, always equal to the bytes cut there. The reader cuts those 13 at the count and the rest
        where the copy shows the end, and adds no delay at any wrap (046's rereads there raised the median gap
        before a wrap frame from 43 ms in soak 045 to 235 ms).

        The frames are stand-ins of each record's length whose last byte equals the old byte there, so only the
        count can end them exactly."""
        golden = Path(__file__).parents[1] / "golden"
        cases = json.loads((golden / "soak046-wrap-counts.json").read_text())["cases"]
        self.assertEqual((len(cases), sum(1 for c in cases if c["seen"])), (122, 13))
        cuts = {"awaited": 0, "fallback": 0}
        for case in cases:
            frame = W.AUD + bytes((case["number"] + k) % 255 + 1 for k in range(case["bytes"] - len(W.AUD)))
            reader, unit, waits = self.wrap_cut(
                frame, b"\x55" * 256, case["start"], case["number"], True, bool(case["seen"])
            )
            self.assertEqual(waits, 0)
            self.assertEqual(len(unit), case["bytes"] if case["seen"] else case["bytes"] - 1)
            for k in cuts:
                cuts[k] += reader.cuts[k]
        self.assertEqual(cuts, {"awaited": 13, "fallback": 109})

    def test_no_sleep_while_following(self) -> None:
        """The reader never sleeps: a wrap cut takes the polls' samples as they are (soak 046: waiting there for a
        count stalled the stream about every 3 s). It takes no sleep function, and never calls ``time.sleep``."""
        self.assertNotIn("sleep", inspect.signature(W.FrameReader).parameters)
        ram = FakeRam()
        clock = Clock(ram)
        ram.record(0.0)
        clock.wait(0.2)
        reader = W.FrameReader(ram.peek, cammovie.find_samples(ram.peek), clock)
        frames: list[W.Frame] = []
        for _ in range(100):
            with mock.patch("time.sleep", side_effect=AssertionError("the reader slept")):
                frames += reader.poll()
            clock.wait(0.1)  # outside the reader: the fake clock sleeps too
        self.assertGreater(reader.cuts["wrap"], 5)
        self.assert_exact(ram, frames, first_lap=60)

    def test_a_lagging_address(self) -> None:
        """A sample that shows the address of the frame 60 before (for up to 2 s on the camera) changes no cut: the
        frame before it ends at the next delimiter, and a frame after a wrap waits for its address."""
        ram = FakeRam()
        ram.lag = {n: 0.5 for n in range(70, 300, 13)}  # every 13th frame, after wraps too
        reader, frames = self.follow(ram, 10.0)
        self.assert_exact(ram, frames, first_lap=60)
        self.assertEqual(reader.missed, 0)

    def test_wrap_probe(self) -> None:
        """Each frame cut at a wrap leaves one probe record: the bytes after its end as read at the cut, the reader's
        copy of them, and the same bytes read again later; the frames are cut as without the probe."""
        ram = FakeRam()
        clock = Clock(ram)
        ram.record(0.0)
        clock.wait(0.2)
        reader = W.FrameReader(ram.peek, cammovie.find_samples(ram.peek), clock)
        frames: list[W.Frame] = []
        for _ in range(100):
            frames += reader.poll()
            reader.probe_again()
            clock.wait(0.1)
        # a frame cut by its final count can end at a wrap too; the first lap's dropped frame goes out to no one
        wrap = reader.cuts["wrap"] + reader.cuts["long"]
        self.assertTrue(wrap <= len(reader.wraps) <= wrap + reader.cuts["count"])
        done = [w for w in reader.wraps if w["at"] < clock() - 1]
        self.assertTrue(done)
        for w in done:
            self.assertIsNotNone(w["again"])
            self.assertEqual(len(bytes.fromhex(w["after"])), W.FrameReader.PROBE)
            if w["number"] in ram.written and w["how"] == "wrap":
                self.assertEqual(w["bytes"], len(ram.written[w["number"]]))
        self.assertTrue(any(w["copy"] for w in done))
        self.assertEqual([f for f in frames if f.data != ram.written[f.number]][60:], [])

    def test_wrap_probe_bounded(self) -> None:
        """The probe keeps at most WRAPS_KEPT records."""
        with mock.patch.object(W.FrameReader, "WRAPS_KEPT", 3):
            ram = FakeRam()
            clock = Clock(ram)
            ram.record(0.0)
            clock.wait(0.2)
            reader = W.FrameReader(ram.peek, cammovie.find_samples(ram.peek), clock)
            for _ in range(100):
                reader.poll()
                clock.wait(0.1)
        self.assertEqual(len(reader.wraps), 3)

    def test_final_counts(self) -> None:
        """A final byte count ends a frame before a wrap (the samples show it for about 1 frame in 10, task 036)."""
        ram = FakeRam()
        ram.counts = True
        reader, frames = self.follow(ram, 5.0)
        self.assertGreater(reader.cuts["count"], 0)
        self.assertEqual(reader.cuts["long"], 0)
        self.assert_exact(ram, frames)

    def test_behind_counts_missed(self) -> None:
        """A poll more than 60 frames late counts the lost frames."""
        ram = FakeRam()
        clock = Clock(ram)
        ram.record(0.0)
        clock.wait(0.2)
        reader = W.FrameReader(ram.peek, cammovie.find_samples(ram.peek), clock)
        reader.poll()
        clock.wait(3.0)
        reader.poll()
        self.assertGreater(reader.missed, 0)

    def test_new_recording(self) -> None:
        """After a restart the reader follows the new numbers from 1."""
        ram = FakeRam()
        clock = Clock(ram)
        ram.record(0.0)
        clock.wait(1.0)
        reader = W.FrameReader(ram.peek, cammovie.find_samples(ram.peek), clock)
        reader.poll()
        reader.new_recording()
        ram.record(clock())
        numbers: list[int] = []
        for _ in range(30):  # until the reader has seen the ring wrap and gives the held frames out
            clock.wait(0.1)
            numbers += [f.number for f in reader.poll()]
        # the new numbers, from 1, or from after the ring's first wrap when the reader never read the ring's top
        self.assertLess(numbers[0], 60)
        self.assertEqual(numbers, list(range(numbers[0], numbers[-1] + 1)))
        self.assertLessEqual(reader.cuts["dropped"], 1)

    def test_numbers_wrap_at_65536(self) -> None:
        """The encoder's frame numbers wrap at 65,536: the reader goes on with no frame lost (camera long3)."""
        ram = FakeRam()
        clock = Clock(ram)
        ram.record(0.0)
        ram.number = 65500  # about 1 s before the wrap
        clock.wait(0.2)
        reader = W.FrameReader(ram.peek, cammovie.find_samples(ram.peek), clock)
        numbers: list[int] = []
        for _ in range(40):  # 4 s, across the wrap
            numbers += [f.number for f in reader.poll()]
            clock.wait(0.1)
        self.assertGreater(numbers[-1], 65536)
        self.assertEqual(numbers, list(range(numbers[0], numbers[-1] + 1)))
        self.assertEqual(reader.missed, 0)

    def test_a_last_byte_like_the_old_one_is_cut_short(self) -> None:
        """Without a frame list, a frame before a wrap whose last byte equals the old byte there ends 1 byte short
        (soak 045 and 046): the case the frame list removes."""
        ram = FakeRam()
        ram.same_last = True
        _, frames = self.follow(ram, 5.0)
        short = [f.number for f in frames[60:] if f.data == ram.written[f.number][:-1]]
        self.assertGreater(len(short), 0)

    def test_frame_list_cuts_every_frame(self) -> None:
        """With the firmware's frame list every frame is cut at its listed size, wraps and lagging addresses too,
        and the bytes decide no cut."""
        ram = FakeRam()
        ram.frame_list = ram.same_last = True
        ram.lag = {n: 0.5 for n in range(70, 300, 13)}
        reader, frames = self.follow(ram, 10.0)
        self.assert_exact(ram, frames)
        self.assertGreater(len(frames), 250)
        self.assertEqual(reader.cuts["listed"], len(frames))
        self.assertEqual((reader.cuts["unlisted"], reader.cuts["wrap"], reader.cuts["dropped"]), (0, 0, 0))
        self.assertEqual(reader.missed, 0)

    def test_frame_list_with_a_lagging_slot(self) -> None:
        """A sample that still shows the frame 60 before, number and address, is no new recording: with the list the
        reader runs ahead of the samples, and that old number fell below the last frame given out - 60 (soak 047b:
        503 frames given out twice). Every frame goes out once, in order."""
        ram = FakeRam()
        ram.frame_list = True
        ram.lag_slot = {n: 0.1 for n in range(90, 300, 17)}
        reader, frames = self.follow(ram, 10.0, pace=1001 / 30000)
        self.assert_exact(ram, frames)
        self.assertGreater(len(frames), 250)
        self.assertEqual(reader.missed, 0)

    def test_frame_list_with_numbers_wrapping(self) -> None:
        """The list's frame numbers wrap at 65,536 as the samples' do."""
        ram = FakeRam()
        ram.frame_list = True
        clock = Clock(ram)
        ram.record(0.0)
        ram.number = 65500  # about 1 s before the wrap
        clock.wait(0.2)
        reader = W.FrameReader(ram.peek, cammovie.find_samples(ram.peek), clock)
        frames: list[W.Frame] = []
        for _ in range(40):
            frames += reader.poll()
            clock.wait(0.1)
        self.assertGreater(frames[-1].number, 65536)
        self.assert_exact(ram, frames)
        self.assertEqual(reader.cuts["unlisted"], 0)

    def test_frame_list_of_an_ended_recording(self) -> None:
        """After a restart the entries of the ended recording, which hold the same numbers, cut nothing."""
        ram = FakeRam()
        ram.frame_list = ram.same_last = True
        clock = Clock(ram)
        ram.record(0.0)
        clock.wait(0.2)
        reader = W.FrameReader(ram.peek, cammovie.find_samples(ram.peek), clock)
        for _ in range(20):
            reader.poll()
            clock.wait(0.1)
        ram.recording = False
        reader.new_recording()
        ram.record(clock())
        frames: list[W.Frame] = []
        for _ in range(40):
            clock.wait(0.1)
            frames += reader.poll()
        self.assert_exact(ram, frames)
        self.assertEqual(reader.cuts["unlisted"], 0)

    def test_a_list_that_does_not_move(self) -> None:
        """A list left in RAM by an earlier start (kept across power-off, also after a flash to a build without one)
        holds the magic word but never grows: the reader does not use it."""
        ram = FakeRam()
        listed = ram.mem[cammovie.FRAME_LIST]
        struct.pack_into("<II", listed, 0, cammovie.FRAME_LIST_MAGIC, 40)
        for k in range(8, 40):
            struct.pack_into("<IIII", listed, 8 + 16 * (k % 32), 0x63000000, 99, 0, k)
        reader, frames = self.follow(ram, 3.0)
        self.assertFalse(reader.has_list)
        self.assertEqual(reader.cuts["listed"], 0)
        self.assert_exact(ram, frames, first_lap=60)

    def test_no_frame_list(self) -> None:
        """A firmware without the list: the reader stops looking for it after ``LIST_TRIES`` polls."""
        ram = FakeRam()
        reader, _ = self.follow(ram, 2.0)
        self.assertFalse(reader.has_list)
        with mock.patch.object(W.FrameReader, "LIST_TRIES", 5):
            reader, _ = self.follow(FakeRam(), 2.0)
        self.assertEqual(reader.list_polls, 5)

    def replay(self, name: str) -> tuple[W.FrameReader, list[W.Frame], dict[int, bytes], dict[int, int], list[int]]:
        """Replay a soak's recorded polls (golden/NAME: the samples and list entries as each poll read them, each
        frame's bytes at its start) through a reader; return it, the frames it gave out, each frame's bytes, each
        frame's start, and the listed frames it did not give out at the poll that first listed them. Checks the
        list against the ring on the way: each entry ends one byte before the next frame's start."""
        rows = list(csv.DictReader((Path(__file__).parents[1] / "golden" / name).open()))
        size = {int(r["number"]): int(r["bytes_or_count"]) for r in rows if r["kind"] in "FL"}
        start = {int(r["number"]): int(r["start"], 0) for r in rows if r["kind"] == "L"}
        for r in rows:
            if r["kind"] == "S":
                start.setdefault(int(r["number"]), int(r["start"], 0))
        chained = [n for n in start if n + 1 in start and start[n + 1] > start[n] and n in size]
        self.assertEqual([n for n in chained if start[n] + size[n] + 1 != start[n + 1]], [])
        for r in rows:
            n, count = int(r["number"]), int(r["bytes_or_count"])
            if r["kind"] == "S" and r["final_or_index"] == "1" and count != size.get(n, count):
                self.assertTrue(count == 0 or count in [size.get(m) for m in range(n + 1, n + 120)], r)
        ram, ring = FakeRam(), 0xA5200000
        ram.mem[ring] = bytearray(0x400000)
        samples, listed = ram.mem[SAMPLES_CACHED + 0x40000000], ram.mem[cammovie.FRAME_LIST]
        written: dict[int, bytes] = {}
        polls: list[tuple[float, list[dict[str, str]]]] = []
        for r in rows[sum(r["kind"] == "F" for r in rows) :]:
            if not polls or polls[-1][0] != float(r["t"]):
                polls.append((float(r["t"]), []))
            polls[-1][1].append(r)
        now = [0.0]
        reader = W.FrameReader(ram.peek, SAMPLES_CACHED + 0x40000000, lambda: now[0])
        frames: list[W.Frame] = []
        late = []
        for t, changes in polls:
            now[0] = t
            for r in changes:
                n, slot = int(r["number"]), int(r["slot"])
                if n in size and n not in written:  # a frame its sample or the list shows: the encoder wrote it
                    body = W.AUD + struct.pack("<I", n | 0x01010101) + b"\x00\x00\x01\x41"
                    written[n] = body + bytes([0x55]) * (size[n] - len(body))
                    ram.mem[ring][start[n] - ring : start[n] - ring + size[n]] = written[n]
                if r["kind"] == "S":
                    at = slot * cammovie.SAMPLE_SIZE
                    struct.pack_into("<II", samples, at + 0x50, n, int(r["start"], 0))
                    struct.pack_into("<II", samples, at + 0x64, int(r["bytes_or_count"]), int(r["final_or_index"]))
                elif r["kind"] == "L":
                    struct.pack_into("<IIII", listed, 8 + 16 * slot, int(r["start"], 0), size[n], 0, n)
                else:
                    struct.pack_into("<II", listed, 0, cammovie.FRAME_LIST_MAGIC, int(r["final_or_index"]))
            out = reader.poll()
            frames += out
            given = {f.number for f in out}
            late += [int(r["number"]) for r in changes if r["kind"] == "L" and int(r["number"]) not in given]
        return reader, frames, written, start, late

    def test_soak047_replay(self) -> None:
        """Replay of soak 047's first 3.5 s on the camera (92 polls, golden/soak047-polls.csv from run/table.csv,
        list.csv and frames.csv): each sample and list entry as the polls read them, and each frame's bytes at its
        listed start. Every listed frame goes out at the poll that first lists it, at its listed size, wraps too (the
        camera's run gave them out a poll later and stalled at wraps, 47 ms against 36 ms). The list is the
        camera's truth: each entry ends one byte before the next frame's start; the samples' final counts that
        differ from it are 0 or a later frame's count (the camera clears the count, and its write-back cache shows
        a reused sample's count before its number).

        The first poll's samples reach back to frame 30, older than the list's 31 entries (59-89): frames 30-56 are
        overwritten (missed, as on the camera) and 57-58 are cut by the bytes (unlisted; 58 at the wrap, as on the
        camera: wrap 1, fallback 1)."""
        reader, frames, written, start, late = self.replay("soak047-polls.csv")
        self.assertEqual([f.number for f in frames], list(range(57, frames[-1].number + 1)))
        self.assertEqual([f.number for f in frames if f.data != written[f.number]], [])
        self.assertEqual(late, [])
        self.assertGreater(frames[-1].number, 160)
        self.assertGreaterEqual(sum(1 for f in frames if start.get(f.number + 1, start[f.number]) < start[f.number]), 2)
        self.assertEqual(
            {k: reader.cuts[k] for k in ("listed", "unlisted", "stale", "wrap", "fallback", "dropped")},
            {"listed": len(frames) - 2, "unlisted": 29, "stale": 0, "wrap": 1, "fallback": 1, "dropped": 0},
        )
        self.assertEqual(reader.missed, 27)

    def test_a_hole_in_the_first_read(self) -> None:
        """A frame of the first read's backlog that the camera overwrote meanwhile: the stream starts after it, as a decoder
        cannot use the frames before it (camera task 106 gave out 49, 50, 52)."""
        ram = FakeRam()
        ram.frame_list = True
        clock = Clock(ram)
        ram.record(0.0)
        clock.wait(0.9)
        first = cammovie.find_samples(ram.peek)
        table = cammovie.read_samples(ram.peek, first) or {}
        gone = sorted(table)[-8]
        at = table[gone][0]

        def peek(address: int, length: int) -> bytes:
            data = bytearray(ram.peek(address, length))
            for i in range(max(address, at), min(address + length, at + len(W.AUD))):
                data[i - address] = 0xEE
            return bytes(data)

        reader = W.FrameReader(peek, first, clock)
        numbers = [f.number for f in reader.poll()]
        reader.peek = ram.peek
        for _ in range(20):
            clock.wait(0.1)
            numbers += [f.number for f in reader.poll()]
        self.assertEqual(numbers, list(range(gone + 1, numbers[-1] + 1)))

    def test_soak047b_no_frame_twice(self) -> None:
        """Replay of soak 047b around its first replay (215460.9-215462.5 s, golden/soak047b-polls.csv): with the
        list the reader runs ahead of the samples, and one lagging sample (543 in a table of 547-606, after frame
        604 went out) looked like a new recording, so the camera's run sent 570-604 again. Every frame goes out
        once, in order, at the poll that first lists it."""
        reader, frames, written, _, late = self.replay("soak047b-polls.csv")
        numbers = [f.number for f in frames]
        self.assertEqual(numbers, sorted(set(numbers)))  # never twice, never back
        first = min(f.number for f in frames if f.number >= 572)  # the replay's first poll lists 572-602
        self.assertEqual(numbers[numbers.index(first) :], list(range(first, numbers[-1] + 1)))
        self.assertGreater(numbers[-1], 620)
        # the first poll's backlog (553-555, older than the list) is cut by the bytes of a ring the replay rebuilt
        self.assertEqual([f.number for f in frames if f.number >= first and f.data != written[f.number]], [])
        self.assertEqual([n for n in late if n >= first], [])

    def test_frame_checks(self) -> None:
        """FL1-FL5 pass on a reader that follows a list, and FL1 and FL4 fail on a frame given twice and a list
        entry that does not end where the next frame starts."""
        ram = FakeRam()
        ram.frame_list = True
        reader, frames = self.follow(ram, 20.0, pace=1001 / 30000)
        report: dict[str, Any] = {
            "frames": [(f.number, f.seen, f.seen + 0.01) for f in frames],
            "cuts": reader.cuts,
            "restarts": [],
            "chain": reader.chain,
            "wrap_numbers": reader.wrap_numbers,
            "decode_errors": 0,
        }
        with mock.patch.multiple(W, FL_CHAINED=100, FL_WRAPS=5):
            checks = {cid: (ok, why) for cid, ok, why in W.frame_checks(report)}
            self.assertEqual({cid for cid, (ok, _) in checks.items() if not ok}, set(), checks)
            self.assertGreater(reader.chain[0], 100)
            bad = dict(report, frames=report["frames"] + [report["frames"][-1]], chain=[reader.chain[0], 1])
            failed = {cid for cid, ok, _ in W.frame_checks(bad) if not ok}
        self.assertEqual(failed, {"FL1", "FL4"})

    def test_read_frame_list(self) -> None:
        """The newest 31 entries of the list (the oldest may be half written), from ``since`` on, cached addresses
        as uncached; None without the magic word."""
        ram = FakeRam()
        self.assertIsNone(cammovie.read_frame_list(ram.peek))
        raw = ram.mem[cammovie.FRAME_LIST]
        for k in range(40):
            entry = 8 + 16 * (k % cammovie.FRAME_LIST_ENTRIES)
            raw[entry : entry + 16] = (0x63000000 + 0x100 * k).to_bytes(4, "little") + bytes(8) + (
                1000 + k
            ).to_bytes(4, "little")
        raw[0:8] = cammovie.FRAME_LIST_MAGIC.to_bytes(4, "little") + (40).to_bytes(4, "little")
        count, entries = cammovie.read_frame_list(ram.peek) or (0, {})
        self.assertEqual(count, 40)
        self.assertEqual(sorted(entries), list(range(1009, 1040)))
        self.assertEqual(entries[1039][0], 0xA3000000 + 0x100 * 39)
        self.assertEqual(sorted((cammovie.read_frame_list(ram.peek, since=35) or (0, {}))[1]), list(range(1035, 1040)))

    def test_no_recording(self) -> None:
        """No samples in the heap: a refusal that names the cause."""
        ram = FakeRam()
        ram.mem[cammovie.HEAP][:] = bytes(len(ram.mem[cammovie.HEAP]))
        with self.assertRaisesRegex(UnavailableError, "does not record"):
            cammovie.find_samples(ram.peek)


class RestartTable(unittest.TestCase):
    """``RESTART``: every state with every event, each cell handled or ignored on purpose."""

    STATES = ("streaming", "ending", "starting")
    EVENTS = ("due", "photo", "camera ended", "ready", "frames", "give up")
    #: (state, event) -> (next state, actions); a missing cell is ignored: same state, no action.
    EXPECTED = {
        # a planned restart: the end press, then the start press once the camera is ready
        ("streaming", "due"): ("ending", ("end",)),
        # a photo ends the recording: the reader is told at once
        ("streaming", "photo"): ("ending", ("photo", "new recording")),
        ("streaming", "camera ended"): ("streaming", ("new recording", "resume")),
        # the reader is told of the new recording before its start press, so its frames come numbered from 1
        ("ending", "ready"): ("starting", ("new recording", "start")),
        ("ending", "give up"): ("streaming", ("new recording", "resume")),
        # any frames after the start press are the new recording's, wrapped numbers or not: the restart is done
        ("starting", "frames"): ("streaming", ("done",)),
        ("starting", "give up"): ("streaming", ("new recording", "resume")),
    }

    def test_every_cell(self) -> None:
        """Each of the 18 cells: the table's answer is the expected one; the rest change nothing."""
        for state in self.STATES:
            for event in self.EVENTS:
                with self.subTest(state=state, event=event):
                    got = W.RESTART.get((state, event), (state, ()))
                    self.assertEqual(got, self.EXPECTED.get((state, event), (state, ())))
        self.assertEqual(set(W.RESTART) - set(self.EXPECTED), set())

    def test_paths(self) -> None:
        """The paths a user's stream takes all come back to streaming: a planned restart, a photo, a restart the
        camera never started (give-up), and the old recording's last frames during the end."""
        paths = {
            "planned": ["due", "frames", "ready", "frames"],
            "photo": ["photo", "ready", "frames"],
            "no start": ["due", "ready", "give up"],
            "no ready": ["due", "frames", "give up"],
        }
        for name, events in paths.items():
            state = "streaming"
            for event in events:
                state = W.RESTART.get((state, event), (state, ()))[0]
            self.assertEqual(state, "streaming", name)


class Stream(unittest.TestCase):
    """``run`` with the fake recorder (W3, W4, W8, W9, W10, W14)."""

    def test_counts(self) -> None:
        """30 fps served, none missed, every frame whole (W3)."""
        report, _ = session(20.0)
        served = [r[2] for r in report.frames]
        fps = (len(served) - 1) / (served[-1] - served[0])
        self.assertGreater(fps, 29.5)
        self.assertEqual(report.missed, 0)
        self.assertEqual((report.width, report.height), (1920, 1080))

    def test_restart_gap(self) -> None:
        """A planned restart keeps reading through it: the gap is the camera's own, from frame 1 of the new
        recording (W4). The camera R1b lost 1 s of frames while a blocking restart stopped the reader.
        """
        report, calls = session(20.0, segment=6.0)
        self.assertEqual(calls.count("end"), 2)
        self.assertEqual(len(report.restarts), 2)
        # when the reader first saw each frame (the decode thread's serve time races the fake clock)
        seen = [r[1] for r in report.frames]
        gap = max(b - a for a, b in zip(seen, seen[1:]))
        # the camera's timeline (R1d): ready 0.77 s after the end press, recording 0.47 s after the start press;
        # the run adds at most a poll and a frame at each end (a frame is complete once the next one starts)
        self.assertLessEqual(gap, 0.77 + 0.47 + 2 * (W.PACE + 1001 / 30000) + 0.01)
        numbers = [r[0] for r in report.frames]
        after = [b for a, b in zip(numbers, numbers[1:]) if b < a]
        self.assertEqual(
            after, [1, 1]
        )  # each new recording is served from its first frame

    def test_restart_after_frame_32768(self) -> None:
        """A planned restart of a recording past frame 32,768 ends at the new recording's first frames, with no
        give-up and no second start press (soak 044, 2026-12-18: the reader numbered the new frame 1 as 65,537, the
        restart never ended and the give-up cost a 4.98 s gap)."""
        record = FakeRam.record
        starts: list[float] = []

        def late_record(ram: FakeRam, now: float) -> None:
            """The first recording starts at frame 36,000, as 044's restart came at frame 36,041."""
            record(ram, now)
            if not starts:
                ram.number = 36000
            starts.append(now)

        with mock.patch.object(FakeRam, "record", late_record):
            report, calls = session(12.0, segment=6.0)
        said = [text for _, text in report.lines]
        self.assertEqual(len(report.restarts), 1)
        self.assertEqual(calls.count("start again"), 1)
        self.assertNotIn("resume", calls)
        numbers = [r[0] for r in report.frames]
        self.assertEqual([b for a, b in zip(numbers, numbers[1:]) if b != a + 1], [1])
        self.assertLess(report.restarts[0] - 6.0, 2.0)
        self.assertIn("restart state: starting -> streaming (frames)", said)

    def test_replay_soak_044_restart(self) -> None:
        """The samples of the soak's planned restart, as the camera showed them (044, 2026-12-18, server time 1203.5 s
        to 1214 s, from run/table.csv: each sample's change, and each frame's size from run/frames.csv): the end
        press at 1206.55 s, the camera ready at 1207.92 s, the new recording's samples from 1208.26 s. The restart
        ends at its first frames, numbered from 1, with one start press and no give-up."""
        rows = list(csv.DictReader((Path(__file__).parents[1] / "golden" / "soak044-restart-samples.csv").open()))
        ram = FakeRam()
        ring = 0xA5200000
        ram.mem[ring] = bytearray(0x400000)
        address: dict[int, int] = {}  # the start each frame number was written at

        def advance(now: float) -> None:
            """Write each sample as it changed by ``now``, and each new frame's bytes at its start."""
            samples = ram.mem[SAMPLES_CACHED + 0x40000000]
            while rows and float(rows[0]["t"]) <= now:
                row = rows.pop(0)
                number, start, count, size = (int(row[k], 0) for k in ("number", "start", "count", "bytes"))
                at = int(row["slot"]) * cammovie.SAMPLE_SIZE
                struct.pack_into("<II", samples, at + 0x50, number, start)
                struct.pack_into("<II", samples, at + 0x64, count, int(count > 0))
                size = size or 64  # the last frame before the end press: no later start gives its size
                # a lagging sample shows the address of the frame 60 before: no new bytes there
                if start and address.get(number - cammovie.VIDEO_SAMPLES) != start:
                    address[number] = start
                    body = W.AUD + struct.pack("<I", number | 0x01010101) + b"\x00\x00\x01\x41"
                    body += bytes([0x55]) * (size - len(body))
                    ram.mem[ring][start - ring : start - ring + size] = body

        ram.advance = advance  # type: ignore[method-assign]
        ram.record = lambda now: setattr(ram, "recording", True)  # type: ignore[method-assign]
        clock, calls, report = Clock(ram), list[str](), W.Report()
        recorder = FakeRecorder(ram, clock, calls)
        recorder.ready_after = 1207.92 - 1206.55
        W.run(
            lambda: recorder,
            StubDecoder(),
            W.Latest(),
            report,
            threading.Event(),
            seconds=7.5,  # to 1211 s: before a second restart falls due
            say=lambda _: None,
            clock=clock,
            wait=clock.wait,
            segment=1206.55 - 1203.5,
        )
        self.assertEqual(calls.count("start again"), 1)
        self.assertNotIn("resume", calls)
        self.assertEqual(len(report.restarts), 1)
        self.assertLess(report.restarts[0] + 1203.5, 1208.6)  # the new samples' first frames came at 1208.26 s
        # from 1205 s: the session's first lap of the ring may drop a frame (``FrameReader``), as at any start
        numbers = [r[0] for r in report.frames if r[1] + 1203.5 > 1205.0]
        self.assertEqual([b for a, b in zip(numbers, numbers[1:]) if b != a + 1], [1])
        self.assertEqual(numbers[numbers.index(1) - 1], 36041)

    def test_no_restart_once_lifted(self) -> None:
        """With usb-tools-8 the run lifts the limit after the start and never restarts (W4: any length)."""
        with mock.patch.object(
            W, "MARGIN_FRAMES", 47850 - 300
        ):  # would be due after 300 frames
            report, calls = session(30.0)
        self.assertIn("lift", calls)
        self.assertEqual(calls.count("end"), 0)
        self.assertEqual(report.restarts, [])
        self.assertTrue(
            any(text.startswith("limit: lifted") for _, text in report.lines)
        )

    def test_restart_by_frames(self) -> None:
        """A firmware without nolimit: the restart comes MARGIN_FRAMES before the camera's frame limit."""
        with (
            mock.patch.object(
                W, "MARGIN_FRAMES", 47850 - 300
            ),  # due after 300 frames, about 10 s
            mock.patch.object(FakeRecorder, "refuse_lift", True),
        ):
            report, calls = session(16.0)
        self.assertEqual(calls.count("end"), 1)
        self.assertTrue(9.0 <= report.restarts[0] <= 13.0)

    def test_battery_every_minute(self) -> None:
        """One battery and one muxer line a snapshot, with the level and the power source from the battery task."""
        report, _ = session(130.0)
        lines = [(t, text) for t, text in report.lines if text.startswith("battery:")]
        # one battery line a snapshot: the stream is a heavy phase, every 30 s, and the midpoint (the end has none)
        snapshots = [x for x in report.samples if x["event"] != "end"]
        self.assertEqual(len(lines), len(snapshots))
        self.assertGreaterEqual(len(lines), 5)
        self.assertTrue(
            all(
                "level 100 %" in text and "source 0x200" in text
                for _, text in lines
            )
        )
        muxer = [text for _, text in report.lines if text.startswith("muxer:")]
        self.assertEqual(len(muxer), len(snapshots))
        self.assertRegex(muxer[-1], r"video \d+/53947 samples")  # the recording's count
        # the timer's snapshots come every heavy_every s (the midpoint snapshot falls between two of them)
        times = [x["at"] for x in report.samples if x["event"] == "interval"]
        step = W.SNAPSHOTS.heavy_every
        self.assertTrue(all(step - 1 <= b - a <= step + 1 for a, b in zip(times, times[1:])))

    def test_restart_survives_freed_samples(self) -> None:
        """Between two recordings the camera frees the samples: the run waits for the new ones, and logs each
        camera step, instead of treating the camera as gone (camera R1c, 2026-12-13)."""
        saved: dict[str, bytes] = {}
        ram_of: list[FakeRam] = []
        end, start = FakeRecorder.end_recording, FakeRecorder.start_recording

        def freeing_end(self: FakeRecorder) -> None:
            """The end press, and the samples gone."""
            end(self)
            region = self.ram.mem[SAMPLES_CACHED + 0x40000000]
            saved["samples"] = bytes(region)
            region[:] = bytes(len(region))
            ram_of.append(self.ram)

        def restoring_start(self: FakeRecorder) -> None:
            """The start press, and new samples."""
            self.ram.mem[SAMPLES_CACHED + 0x40000000][:] = saved["samples"]
            start(self)

        with (
            mock.patch.object(FakeRecorder, "end_recording", freeing_end),
            mock.patch.object(FakeRecorder, "start_recording", restoring_start),
        ):
            report, calls = session(12.0, segment=6.0)
        said = [text for _, text in report.lines]
        self.assertFalse(any(text.startswith("camera left") for text in said))
        self.assertEqual(len(report.restarts), 1)
        self.assertTrue(any(text.startswith("restart step:") for text in said))
        self.assertEqual(calls.count("start"), 1)  # no reconnect

    def test_wrap_probe_in_report(self) -> None:
        """The session's report holds a wrap probe record for every frame cut at a wrap, each read again."""
        report, _ = session(10.0, segment=5.0)
        self.assertGreaterEqual(len(report.wraps), 3)
        self.assertTrue(all(w["again"] is not None for w in report.wraps[:-1]))
        wrap = report.cuts["wrap"] + report.cuts["long"]
        self.assertTrue(wrap <= len(report.wraps) <= wrap + report.cuts["count"])

    def test_end(self) -> None:
        """The session ends with ``finish`` then ``close``; the skip count is in the report (W8)."""
        report, calls = session(2.0)
        self.assertEqual(calls[-2:], ["finish", "close"])
        self.assertEqual((report.ended, report.skipped), ("stopped", 7))

    def test_delay(self) -> None:
        """The median delay from a frame's first sight to its JPEG is at most 50 ms (W9)."""
        report, _ = session(5.0)
        delays = sorted(r[2] - r[1] for r in report.frames)
        self.assertLessEqual(delays[len(delays) // 2], 0.05)

    def test_samples_keep_the_gap_under_the_bound(self) -> None:
        """With each sample's reads taking their camera time (test_cammovie.Heap: 0.225 s with the heap by peek),
        the longest gap between two frames stays within W4's 0.5 s; with the heap by sc heapshow (0.46 s more) it
        does not, as on the camera (Mac run 024: 0.95 s)."""

        def gap(heap_s: float) -> float:
            heap = FakeRecorder.heap

            def slow_heap(rec: FakeRecorder) -> dict[str, int]:
                rec.clock.wait(heap_s)
                return heap(rec)

            def slow_temperature(rec: FakeRecorder) -> Any:
                rec.clock.wait(0.225 - 0.005)
                return temperature(rec)

            temperature = FakeRecorder.temperature
            with (
                mock.patch.object(FakeRecorder, "heap", slow_heap),
                mock.patch.object(FakeRecorder, "temperature", slow_temperature),
            ):
                report, _ = session(100.0)
            self.assertGreaterEqual(len(report.samples), 3)
            seen = [r[1] for r in report.frames]
            return max(b - a for a, b in zip(seen, seen[1:]))

        self.assertLessEqual(gap(0.005), W.GAP_MAX)
        self.assertGreater(gap(0.46), W.GAP_MAX)

    def test_reconnect(self) -> None:
        """The camera leaves for 5 s: the same run streams again, and starts the camera again (W10)."""
        report, calls = session(20.0, unplug=(5.0, 10.0))
        self.assertEqual(len(report.reconnects), 1)
        down, up = report.reconnects[0]
        self.assertLess(up - down, 20.0)
        self.assertEqual(calls.count("start"), 2)
        self.assertGreater(max(r[2] for r in report.frames), up)

    def test_resume(self) -> None:
        """When the camera ends the recording (a shutter press), the run starts it again."""
        ram, calls = FakeRam(), list[str]()
        clock = Clock(ram)

        def wait(s: float) -> None:
            """End the recording once, at 3 s."""
            clock.wait(s)
            if 3.0 <= clock() < 3.1:
                ram.recording = False

        W.run(
            lambda: FakeRecorder(ram, clock, calls),
            StubDecoder(),
            W.Latest(),
            W.Report(),
            threading.Event(),
            seconds=6.0,
            say=lambda _: None,
            clock=clock,
            wait=wait,
        )
        self.assertIn("resume", calls)

    def test_ctrl_c_ends_the_session_before_it_stops(self) -> None:
        """Ctrl-C in a caller with no stop handler (the e2e soak, run 065) ends the session with finish, so the camera
        stops recording and its settings come back, then the interrupt goes on to the caller."""
        ram, calls = FakeRam(), list[str]()
        clock = Clock(ram)

        def wait(s: float) -> None:
            clock.wait(s)
            if clock() >= 3.0:
                raise KeyboardInterrupt

        report = W.Report()
        with self.assertRaises(KeyboardInterrupt):
            W.run(
                lambda: FakeRecorder(ram, clock, calls),
                StubDecoder(),
                W.Latest(),
                report,
                threading.Event(),
                seconds=6.0,
                say=lambda _: None,
                clock=clock,
                wait=wait,
            )
        self.assertEqual(calls[-2:], ["finish", "close"])
        self.assertFalse(ram.recording)
        self.assertEqual(report.ended, "interrupted")
        self.assertTrue(any("settings written back" in text for _, text in report.lines))

    def test_an_error_in_the_session_still_restores(self) -> None:
        """The recording does not start again after the camera ended it (the 4 h run, 2026-12-13): the session ends
        with finish, so the camera's settings come back, before the run waits for the camera.
        """
        ram, calls = FakeRam(), list[str]()
        clock = Clock(ram)

        class Stuck(FakeRecorder):
            def resume(self) -> None:
                self.calls.append("resume")
                raise StartError("the camera did not start recording")

        def wait(s: float) -> None:
            clock.wait(s)
            if 3.0 <= clock() < 3.1:
                ram.recording = False  # the camera ends the recording

        report = W.Report()
        W.run(
            lambda: Stuck(ram, clock, calls),
            StubDecoder(),
            W.Latest(),
            report,
            threading.Event(),
            seconds=6.0,
            say=lambda _: None,
            clock=clock,
            wait=wait,
        )
        self.assertEqual(calls[calls.index("resume") + 1], "finish")
        self.assertTrue(
            any("settings written back" in text for _, text in report.lines)
        )

    def heat(
        self, readings: list[int], seconds: float = 200.0
    ) -> tuple[W.Report, list[str], BaseException | None]:
        """A session whose image sensor reads ``readings``, one a minute (and one at the start)."""
        ram, calls = FakeRam(), list[str]()
        clock = Clock(ram)

        def open_recorder() -> FakeRecorder:
            recorder = FakeRecorder(ram, clock, calls)
            recorder.sensor = list(readings)
            return recorder

        report = W.Report()
        try:
            W.run(
                open_recorder,
                StubDecoder(),
                W.Latest(),
                report,
                threading.Event(),
                seconds=seconds,
                say=lambda _: None,
                clock=clock,
                wait=clock.wait,
            )
        except UnavailableError as error:
            return report, calls, error
        return report, calls, None

    def test_temperature_is_sampled_at_start_each_minute_and_at_the_end(self) -> None:
        report, _, error = self.heat([0x200])
        self.assertIsNone(error)
        # the stream is a heavy phase: start, every 30 s, the midpoint, the end
        events = [s["event"] for s in report.samples]
        self.assertEqual(events[0], "start")
        self.assertEqual(events[-1], "end")
        self.assertIn("midpoint", events)
        self.assertEqual(events.count("interval"), 6)  # 30, 60 ... 180 s
        self.assertEqual({s["phase"] for s in report.samples}, {"stream"})
        first = report.samples[0]
        self.assertEqual(
            (first["sensor"], first["state"], first["warn"], first["lock"]),
            (0x200, "SAFE", 0xC5, 0xB0),
        )
        self.assertIn("vbat16", first)
        self.assertGreater(report.samples[2]["fps"], 29)
        self.assertLessEqual(
            report.samples[2]["gap"], W.PACE + 0.01
        )  # the fake reader polls every PACE s
        self.assertFalse(report.warning)
        self.assertTrue(
            any(text.startswith("temperature: body 0x1E0") for _, text in report.lines)
        )
        self.assertEqual(first["heap"]["middle_set"], 216)  # the heap's numbers next to the temperatures
        self.assertTrue(any(text.startswith("heap: small_bits 3200") for _, text in report.lines))

    def test_a_warning_is_shown_and_the_session_goes_on(self) -> None:
        report, calls, error = self.heat([0x200, 0xC0])
        self.assertIsNone(error)
        self.assertTrue(report.warning)
        self.assertEqual(report.ended, "stopped")
        self.assertEqual(calls.count("finish"), 1)

    @case("webcam", "When the camera gets too hot, the webcam ends the session before the camera switches itself off.", covers=["webcam/too-hot"])
    def test_near_lock_the_session_ends_cleanly_first(self) -> None:
        report, calls, error = self.heat([0x200, 0xC0, 0xB0 + W.LOCK_MARGIN])
        self.assertIsInstance(error, W.TooHot)
        self.assertEqual(report.ended, "too hot")
        self.assertEqual(
            calls[-2:], ["finish", "close"]
        )  # every restore, then the link given back
        self.assertIn("let it cool", str(error))

    def test_first_start_fails(self) -> None:
        """A camera that is not there at the start: the error goes to the caller (W11, exit 6 in the CLI)."""

        def missing() -> FakeRecorder:
            """No camera."""
            raise UnavailableError("no camera")

        with self.assertRaises(UnavailableError):
            W.run(missing, StubDecoder(), W.Latest(), W.Report(), threading.Event())

    def test_lines(self) -> None:
        """Every start, restart, reconnect and end is a timed line (W14)."""
        report, _ = session(16.0, unplug=(10.0, 12.0), segment=4.0)
        said = {text.split(":")[0] for _, text in report.lines}
        self.assertLessEqual(
            {"start", "restart", "reconnect", "end", "camera left"}, said
        )


class Http(unittest.TestCase):
    """``serve``: the page and the motion JPEG stream (W7)."""

    def test_early_client(self) -> None:
        """A client that connects before the first frame gets it when it comes, as one image/jpeg part."""
        latest, report = W.Latest(), W.Report()
        server = W.serve(latest, report, 0)
        self.addCleanup(server.shutdown)
        conn = http.client.HTTPConnection(
            "127.0.0.1", server.server_address[1], timeout=5
        )
        conn.request("GET", "/stream.mjpg", headers={"User-Agent": "OBS"})
        answer = conn.getresponse()
        self.assertIn("multipart/x-mixed-replace", answer.getheader("Content-Type", ""))
        latest.put(b"\xff\xd8frame\xff\xd9")
        head = answer.fp.readline() + answer.fp.readline() + answer.fp.readline()
        self.assertIn(b"image/jpeg", head)
        answer.fp.readline()
        self.assertEqual(answer.fp.read(9), b"\xff\xd8frame\xff\xd9")
        conn.close()

    def test_read_stream(self) -> None:
        """The built-in reader counts the parts it reads and stops when asked."""
        latest, report = W.Latest(), W.Report()
        server = W.serve(latest, report, 0)
        self.addCleanup(server.shutdown)
        stop, counts = threading.Event(), dict[str, int]()
        reader = threading.Thread(
            target=support.read_stream,
            args=(
                f"http://127.0.0.1:{server.server_address[1]}/stream.mjpg",
                stop,
                counts,
            ),
            daemon=True,
        )
        reader.start()
        end = (
            time.monotonic() + 10
        )  # a slow machine connects late: put frames until three are read
        while counts.get("parts", 0) < 3 and time.monotonic() < end:
            time.sleep(0.05)
            latest.put(b"\xff\xd8frame\xff\xd9")
        stop.set()
        latest.put(b"\xff\xd8")  # wakes the reader so it sees the stop
        reader.join(5)
        self.assertGreaterEqual(counts["parts"], 3)
        self.assertEqual(counts["errors"], 0)

    def test_h264_from_a_keyframe(self) -> None:
        """The camera extension's stream: each unit as its length, the mirror flag and the unit, from the last
        keyframe on; nothing before the first keyframe."""
        latest, report = W.Latest(), W.Report()
        server = W.serve(latest, report, 0)
        self.addCleanup(server.shutdown)
        key, p_frame = W.AUD + b"\x10\x00\x00\x01\x65key", W.AUD + b"\x10\x00\x00\x01\x41p"
        latest.add(p_frame)  # before any keyframe: left out
        latest.add(key)
        latest.add(p_frame)
        latest.mirror = True
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        connection.request("GET", "/stream.h264", headers={"User-Agent": W.CAMERA_DEVICE})
        response = connection.getresponse()
        self.assertEqual(response.status, 200)
        got = []
        for _ in range(2):
            length = int.from_bytes(response.read(4), "big")
            got.append((response.read(1), response.read(length)))
        self.assertEqual(got, [(b"\x01", key), (b"\x01", p_frame)])
        latest.add(key)  # a newer keyframe: the client goes on with it
        length = int.from_bytes(response.read(4), "big")
        self.assertEqual((response.read(1), response.read(length)), (b"\x01", key))
        connection.close()

    def test_h264_across_a_keyframe(self) -> None:
        """A client that wakes after a poll added frames and then a keyframe gets every one of them (soak 044: 1,904
        of 53,021 units never reached the camera extension, as it got only the units from the keyframe on)."""
        latest = W.Latest()
        key, p_frame = W.AUD + b"\x10\x00\x00\x01\x65key", W.AUD + b"\x10\x00\x00\x01\x41p"
        latest.add(key)
        count, _ = latest.units(0, 0) or (0, [])
        for unit in (p_frame, p_frame + b"2", key + b"2", p_frame + b"3"):  # one poll's frames
            latest.add(unit)
        self.assertEqual(latest.units(count, 0), (count + 4, [p_frame, p_frame + b"2", key + b"2", p_frame + b"3"]))
        for _ in range(W.Latest.RECENT):  # a client further behind starts again at the last keyframe
            latest.add(p_frame)
        got = latest.units(count, 0)
        assert got is not None
        self.assertEqual(got[1][0], key + b"2")

    def test_preview_path(self) -> None:
        """The menu bar's preview asks for /stream.mjpg?preview: it gets the stream (it got 404 before)."""
        latest, report = W.Latest(), W.Report()
        server = W.serve(latest, report, 0)
        self.addCleanup(server.shutdown)
        latest.put(b"\xff\xd8frame\xff\xd9")
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        connection.request("GET", "/stream.mjpg?preview")
        self.assertEqual(connection.getresponse().status, 200)
        connection.close()

    def test_jpegs_only_for_a_reader(self) -> None:
        """A session with no motion JPEG client decodes only until it knows the picture's size; every frame still
        goes to the camera extension's stream."""
        decoded: list[bytes] = []

        class Counting(StubDecoder):
            def jpegs(self, unit: bytes) -> list[tuple[bytes, int, int]]:
                decoded.append(unit)
                return super().jpegs(unit)

        ram, latest, report = FakeRam(), W.Latest(), W.Report()
        clock = Clock(ram)
        W.run(
            lambda: FakeRecorder(ram, clock, []), Counting(), latest, report, threading.Event(), seconds=3.0,
            say=lambda _: None, clock=clock, wait=clock.wait,
        )
        self.assertEqual(len(decoded), 1)
        self.assertGreater(latest.count, 30)  # from the first keyframe after the ring's first wrap
        self.assertEqual((report.width, report.height), (1920, 1080))

    def test_read_stream_waits_for_a_slow_start(self) -> None:
        """A first frame later than the read timeout was the 180 s run's one viewer error (2026-12-13: the first
        frame came 6.07 s after the start, the timeout was 5 s); the reader names the error's kind.
        """
        latest, report = W.Latest(), W.Report()
        server = W.serve(latest, report, 0)
        self.addCleanup(server.shutdown)
        stop, counts = threading.Event(), dict[str, int]()
        with mock.patch.object(support, "READ_TIMEOUT", 0.2):
            reader = threading.Thread(
                target=support.read_stream,
                args=(
                    f"http://127.0.0.1:{server.server_address[1]}/stream.mjpg",
                    stop,
                    counts,
                ),
                daemon=True,
            )
            reader.start()
            time.sleep(0.4)  # the first frame after the timeout
            for _ in range(30):
                time.sleep(0.05)
                latest.put(b"\xff\xd8frame\xff\xd9")
            stop.set()
            latest.put(b"\xff\xd8")
            reader.join(5)
        self.assertEqual(counts["errors"], 1)
        self.assertEqual(counts["error TimeoutError"], 1)
        self.assertGreater(counts["parts"], 0)  # it reconnected
        self.assertGreater(support.READ_TIMEOUT, 6.07)

    def test_page(self) -> None:
        """``/`` is a page with the stream only, on black."""
        server = W.serve(W.Latest(), W.Report(), 0)
        self.addCleanup(server.shutdown)
        conn = http.client.HTTPConnection(
            "127.0.0.1", server.server_address[1], timeout=5
        )
        conn.request("GET", "/")
        self.assertIn(b"/stream.mjpg", conn.getresponse().read())
        conn.close()


def h264(width: int, height: int, count: int) -> list[bytes]:
    """``count`` gray frames as H.264 access units (libx264 through PyAV)."""
    import fractions

    import av

    enc = av.CodecContext.create("libx264", "w")
    enc.width, enc.height, enc.pix_fmt = width, height, "yuv420p"
    enc.time_base = fractions.Fraction(1, 30)
    units = []
    for i in range(count):
        frame = av.VideoFrame(width, height, "yuv420p")
        frame.pts = i
        units += [bytes(p) for p in enc.encode(frame)]
    return units + [bytes(p) for p in enc.encode(None)]


class Decode(unittest.TestCase):
    """``Decoder``: H.264 in, JPEGs of the width asked out (W12)."""

    def test_width(self) -> None:
        """A 1920 x 1080 stream at --width 1280 gives 1280 x 720 JPEGs."""
        try:
            import av  # noqa: F401
            from PIL import Image
        except ImportError:
            self.skipTest("PyAV or Pillow not installed (uv sync --extra webcam)")
        import io

        decoder = W.Decoder(1280)
        out = [j for unit in h264(1920, 1080, 3) for j in decoder.jpegs(unit)]
        self.assertTrue(out)
        jpeg, width, height = out[0]
        self.assertEqual((width, height), (1920, 1080))
        self.assertEqual(Image.open(io.BytesIO(jpeg)).size, (1280, 720))


class PictureSize(unittest.TestCase):
    """The size without decoding: decoding the first picture took a Raspberry Pi 1 s, and frames were lost (camera task 105)."""

    def test_as_the_encoder_made_it(self) -> None:
        try:
            import av  # noqa: F401
        except ImportError:
            self.skipTest("PyAV is not installed (uv sync --extra webcam)")
        for size in ((1920, 1080), (1280, 720), (640, 480)):
            self.assertEqual(W.picture_size(h264(*size, 1)[0]), size)

    def test_of_the_camera(self) -> None:
        """The start of a recording (camera task 039). Its set has scaling lists, which libx264 leaves out."""
        unit = bytes.fromhex(
            "00000167640029ad9044464e10c200498c190c61ce1c03cc60c8630e70e01e6180a412618e1801230a0421cc29c28079850210e614e1"
            "403c9680780227e5c06dc181819000007d20001d4c0e8c0004e2000027103fffe346000271000013881ffff0a000")
        self.assertEqual(W.picture_size(unit), (1920, 1080))

    def test_none_without_the_size(self) -> None:
        """No set, and a set that is cut short."""
        cut = b"\x00\x00\x01\x67\x64\x00\x28\xac\x00"
        for unit in (b"", b"\x00\x00\x01\x65" + bytes(20), cut):
            self.assertIsNone(W.picture_size(unit))


class Mirror(unittest.TestCase):
    """Mirror flips the picture left to right in the stream itself, for every app (the menu bar app's Mirror)."""

    def test_mirror(self) -> None:
        """A frame dark on the left and light on the right comes out light on the left once mirrored."""
        try:
            import av
            from PIL import Image
        except ImportError:
            self.skipTest("PyAV or Pillow not installed (uv sync --extra webcam)")
        import io

        image = Image.new("RGB", (64, 32), "black")
        image.paste((255, 255, 255), (32, 0, 64, 32))
        frame = av.VideoFrame.from_image(image)
        decoder = W.Decoder(64)
        def left(jpeg: bytes) -> int:
            """The gray level near the left edge."""
            return int(Image.open(io.BytesIO(jpeg)).convert("L").getpixel((4, 16)))  # type: ignore[arg-type]
        self.assertLess(left(decoder._jpeg(frame)), 40)
        decoder.mirror = True
        self.assertGreater(left(decoder._jpeg(frame)), 215)
        self.assertGreater(left(decoder._jpeg(frame)), 215)  # the filter is made once and reused
        decoder.mirror = False
        self.assertLess(left(decoder._jpeg(frame)), 40)


class Verdicts(unittest.TestCase):
    """``verdicts`` decides each requirement from a saved report."""

    def good(self) -> dict[str, object]:
        """A report that passes: 1,100 s at 29.97 fps, no restart, gaps of one frame."""
        rows, t, n = [], 0.0, 0
        while t < 1100:
            n += 1
            rows.append((n, t - 0.02, t))
            t += 1001 / 30000
        return {
            "product": 0x012F,
            "width": 1920,
            "height": 1080,
            "frames": rows,
            "missed": 0,
            "restarts": [],
            "skipped": 2000,
            "free_before": 5,
            "free_after": 5,
            "switch_after": 0,
            "clients": {"127.0.0.1 OBS": 30000},
            "lines": [(0.0, "start: x"), (1100.0, "end: y")],
            "ended": "stopped",
        }

    def test_all_requested_photos_must_resume(self) -> None:
        report = self.good()
        report["requested_photos"] = 2
        for count in (0, 1, 2):
            report["photos"] = [[0.0, 4.0, True]] * count
            result = {name: ok for name, ok, _ in W.verdicts(report)}
            self.assertEqual(result["W13"], count == 2)

    def test_pass(self) -> None:
        """Every requirement passes on a good report."""
        self.assertEqual([v[0] for v in W.verdicts(self.good()) if not v[1]], [])

    def test_fail(self) -> None:
        """A long gap, a card write and Storage mode each fail their requirement."""
        bad = self.good()
        bad["product"], bad["free_after"] = 0x0122, 4
        rows = list(bad["frames"])  # type: ignore[call-overload]
        bad["frames"] = rows[:500] + [(n, s + 3, t + 3) for n, s, t in rows[500:]]
        failed = {v[0] for v in W.verdicts(bad) if not v[1]}
        self.assertLessEqual({"W2", "W4", "W5"}, failed)


class NoAdmin(unittest.TestCase):
    """W1: nothing in the webcam asks for admin rights."""

    def test_no_sudo(self) -> None:
        """No string of the module names sudo."""
        self.assertNotIn("sudo", inspect.getsource(W))


class Snapshot(unittest.TestCase):
    """A table wrap and a photo each produce a snapshot with its event; the default is one place a plan overrides."""

    def test_a_wrap_and_a_photo_each_snapshot(self) -> None:
        ram, calls = FakeRam(), list[str]()
        clock = Clock(ram)
        session, report = W.Session(), W.Report()

        def open_recorder() -> FakeRecorder:
            recorder = FakeRecorder(ram, clock, calls)
            recorder.table = 1500  # wraps after 50 s of frames
            return recorder

        def wait(s: float) -> None:
            clock.wait(s)
            if 70.0 <= clock() < 70.1:
                session.photo()

        W.run(open_recorder, StubDecoder(), W.Latest(), report, threading.Event(), seconds=100.0,
              say=lambda _: None, clock=clock, wait=wait, session=session)
        events = [s["event"] for s in report.samples]
        self.assertIn("wrap", events)
        self.assertIn("photo", events)
        self.assertEqual([s["phase"] for s in report.samples if s["event"] == "photo"], ["photo"])

    def test_no_side_effect_read_from_the_shutter_to_the_first_new_frame(self) -> None:
        # the run starts at 0 on the fake clock, so the report's times are the clock's. The photo lands on the run's midpoint and a heavy-phase timer tick: neither may read the camera in the
        # pause, so the camera's save and restart get the link to themselves; its snapshot follows the first frame
        ram, reads = FakeRam(), list[float]()
        clock = Clock(ram)
        session, report = W.Session(), W.Report()

        class Logged(FakeRecorder):
            def _read(self, value: T) -> T:
                reads.append(self.clock())
                return value

            def battery(self) -> str:
                return self._read(super().battery())

            def muxer(self) -> str:
                return self._read(super().muxer())

            def temperature(self) -> Any:
                return self._read(super().temperature())

            def heap(self) -> dict[str, int]:
                return self._read(super().heap())

            def frames_left(self) -> int:
                return self._read(super().frames_left())

            def lift_limit(self) -> bool:
                return self._read(super().lift_limit())

        def wait(s: float) -> None:
            clock.wait(s)
            if 49.9 <= clock() < 50.0:
                session.photo()

        W.run(lambda: Logged(ram, clock, list[str]()), StubDecoder(), W.Latest(), report, threading.Event(),
              seconds=100.0, say=lambda _: None, clock=clock, wait=wait, session=session)
        (asked, back, taken), = report.photos
        self.assertTrue(taken)
        assert back is not None
        inside = [t for t in reads if asked < t < back]
        self.assertEqual(inside, [])
        self.assertIn("midpoint", [s["event"] for s in report.samples])

    def test_a_plan_overrides_the_default(self) -> None:
        ram, calls = FakeRam(), list[str]()
        clock = Clock(ram)
        report = W.Report()
        plan = W.Snapshots(every=60.0, heavy_every=10.0, events=("start", "end"), features=("focus peaking",))
        W.run(lambda: FakeRecorder(ram, clock, calls), StubDecoder(), W.Latest(), report, threading.Event(),
              seconds=60.0, say=lambda _: None, clock=clock, wait=clock.wait, snapshots=plan)
        events = [s["event"] for s in report.samples]
        self.assertEqual(events.count("interval"), 5)  # 10 ... 50 s
        self.assertNotIn("midpoint", events)
        self.assertEqual(report.samples[0]["features"], ["focus peaking"])


class StopRule(unittest.TestCase):
    """The pin-time run's stop rule: two table wraps and a flat thermistor, or a FAIL at the 2 h cap."""

    @staticmethod
    def samples(minutes: int, body: object, wrap_every: int = 30) -> list[dict[str, object]]:
        """One sample a minute; the video count wraps every ``wrap_every`` minutes; ``body(m)`` is the raw thermistor."""
        return [
            {"at": 60.0 * m, "body": body(m), "video_samples": (m % wrap_every) * 1798 + 10}  # type: ignore[operator]
            for m in range(minutes + 1)
        ]

    def test_flat_after_two_wraps_passes(self) -> None:
        warm = lambda m: 0x200 - min(m, 40)  # warms for 40 min, then flat  # noqa: E731
        verdict, why = W.stop_rule(self.samples(61, warm), 61 * 60)
        self.assertEqual(verdict, "pass")
        self.assertIn("2 table wraps", why)

    def test_flat_but_one_wrap_goes_on(self) -> None:
        verdict, _ = W.stop_rule(self.samples(45, lambda m: 0x1E0), 45 * 60)
        self.assertEqual(verdict, "continue")

    def test_still_warming_goes_on_then_fails_at_the_cap(self) -> None:
        rising = lambda m: 0x200 - m // 3  # one count every 3 minutes  # noqa: E731
        self.assertEqual(W.stop_rule(self.samples(90, rising), 90 * 60)[0], "continue")
        verdict, why = W.stop_rule(self.samples(120, rising), W.STOP_CAP)
        self.assertEqual(verdict, "fail")
        self.assertIn("-0.33", why)  # the slope in counts a minute
        self.assertIn("cap", why)

    def test_the_flat_test_needs_fifteen_minutes(self) -> None:
        self.assertIsNone(W.raw_slope(self.samples(10, lambda m: 0x1E0)))
        self.assertEqual(W.raw_slope(self.samples(20, lambda m: 0x1E0)), 0.0)


class Refusal(unittest.TestCase):
    """A session the camera refuses, or whose battery reading turns, ends with a reason instead of looping (Mac run
    020, 2026-12-15: about 2,200 refused restarts in 1 h 45 min)."""

    def run_with(
        self, make: Callable[[FakeRam, Clock, list[str]], FakeRecorder], seconds: float = 400.0
    ) -> tuple[W.Report, list[str], BaseException | None]:
        """Run ``seconds`` fake s with the recorders ``make`` returns; the report, the calls and the error raised."""
        ram, calls = FakeRam(), list[str]()
        clock = Clock(ram)
        report, raised = W.Report(), None
        try:
            W.run(
                lambda: make(ram, clock, calls),
                StubDecoder(),
                W.Latest(),
                report,
                threading.Event(),
                seconds=seconds,
                say=lambda _: None,
                clock=clock,
                wait=clock.wait,
            )
        except UnavailableError as error:
            raised = error
        return report, calls, raised

    def test_refused_restarts_end_the_session(self) -> None:
        """After the camera left, it refuses each start: the session ends after START_REFUSALS starts."""
        starts = [0]

        class Refusing(FakeRecorder):
            def start(self) -> None:
                starts[0] += 1
                if starts[0] > 1:
                    raise camrecipes.NotInLiveView("no live view", {"gui": 0x6003}, "press the shutter button")
                super().start()

            def muxer(self) -> str:
                if starts[0] == 1 and self.clock() > 70:
                    raise UnavailableError("the camera left")
                return super().muxer()

        report, _, raised = self.run_with(Refusing)
        self.assertIsInstance(raised, camrecipes.NotInLiveView)
        self.assertEqual(starts[0], 1 + W.START_REFUSALS)
        self.assertEqual(report.ended, "refused")

    def test_a_level_that_turns_wrong_ends_the_session_once(self) -> None:
        """Mid-stream the level word reads 1 while vbat8 reads 0xD6: one BatteryLevelWrong, no restart, and each
        sample holds the level and the voltage."""

        class Turning(FakeRecorder):
            def battery(self) -> str:
                level = 1 if self.clock() > 100 else 100
                return f"level {level} %, vbat16 0x359, vbat8 0xD6"

        report, calls, raised = self.run_with(Turning)
        self.assertIsInstance(raised, cammovie.BatteryLevelWrong)
        self.assertEqual(report.ended, "battery level wrong")
        self.assertEqual(calls.count("start"), 1)
        self.assertEqual([s["battery_level"] for s in report.samples][:1], [100])
        self.assertEqual({s["vbat8"] for s in report.samples}, {0xD6})

    def test_an_unreadable_temperature_does_not_end_the_session(self) -> None:
        """Run 020 at 953 s: an answer with no 'tmp' ended a 943 s stream; now it is a "temperature: unknown" line."""

        class Garbled(FakeRecorder):
            def temperature(self) -> Any:
                if 50 < self.clock() < 70:
                    raise cammovie.ReplyError("no 'tmp' in the temperature answers")
                return super().temperature()

        report, calls, raised = self.run_with(Garbled, seconds=200.0)
        self.assertIsNone(raised)
        self.assertEqual(calls.count("start"), 1)
        self.assertTrue(any(t.startswith("temperature: unknown") for _, t in report.lines))


class Port(unittest.TestCase):
    """The stream's server frees its port at ``shutdown`` (Mac run 020: the tether could not bind 8484 after the
    soak)."""

    def test_shutdown_frees_the_port(self) -> None:
        """A second server takes the port of one that was shut down."""
        first = W.serve(W.Latest(), W.Report(), 0)
        port = first.server_address[1]
        first.shutdown()
        second = W.serve(W.Latest(), W.Report(), port)
        second.shutdown()


class Boundary(unittest.TestCase):
    """Layer 3 acts on the camera only through its ``Recorder`` (layer 2)."""

    def test_no_actions(self) -> None:
        """``camwebcam`` imports no primitive or recipe module and sends no key, live or shell line itself."""
        source = inspect.getsource(W)
        for word in ("camprim", "camrecipes", "ui_key", ".live(", ".shell(", "macptp"):
            self.assertNotIn(word, source)


if __name__ == "__main__":
    unittest.main()
