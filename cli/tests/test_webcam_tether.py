"""A tether run during a webcam stream (``camwebcam.Session`` with ``camtether.Tether``), on the fake cameras.

uv run python -m unittest discover -s cli/tests
"""

from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path

from epm2mod import camtether
from epm2mod import camwebcam as W

from fake_encoder import Clock, FakeRam, FakeRecorder, StubDecoder
from fakecam import FakeCamera


class Tethered(unittest.TestCase):
    """``Session``: a tether run on the stream's link (story S7, tether R11, camera run T3)."""

    def test_two_photos_during_the_stream(self) -> None:
        """Both photos land, the tether sends nothing while the stream is quiet, and the stream comes back within
        ``PHOTO_PAUSE_MAX`` on the timeline that camera run T3 measured."""
        ram, calls = FakeRam(), list[str]()
        clock = Clock(ram)
        camera = FakeCamera()
        session, report = W.Session(), W.Report()
        while_quiet: list[str] = []
        link = camera.link()

        class Watched:
            """The tether's view of the link: notes each call made while the stream is quiet."""

            def __getattr__(self, name: str) -> object:
                attr = getattr(link, name)
                if not callable(attr):
                    return attr

                def call(*args: object) -> object:
                    if session.quiet():
                        while_quiet.append(name)
                    return attr(*args)

                return call

        def open_recorder() -> FakeRecorder:
            """The fake recorder; its shutter is the fake camera's."""
            recorder = FakeRecorder(ram, clock, calls)
            recorder.link, recorder.shutter = Watched(), camera.shoot
            # T3 2026-12-13: the start key's 0.5 s hold, then the first frame 0.37 s after its release
            recorder.start_latency = 0.87
            return recorder

        with tempfile.TemporaryDirectory() as folder:
            tether = camtether.Tether(
                lambda: (_ for _ in ()).throw(
                    AssertionError("a stream run opens no link")
                ),
                Path(folder),
                say=lambda _: None,
                wait=lambda _: time.sleep(
                    0.002
                ),  # the stream's thread moves the fake time on
                clock=clock,
                stream=session,
            )
            tether.shots_asked = 2
            results: list[camtether.Report] = []
            thread = threading.Thread(
                target=lambda: results.append(tether.run(first_wait=None))
            )
            thread.start()
            W.run(
                open_recorder,
                StubDecoder(),
                W.Latest(),
                report,
                threading.Event(),
                seconds=40.0,
                say=lambda _: None,
                clock=clock,
                wait=clock.wait,
                session=session,
            )
            tether.stop()
            thread.join(10)
            landed = sorted(p.name for p in Path(folder).iterdir())
        self.assertEqual(len(landed), 4)  # both photos, JPEG and ORF
        self.assertEqual(while_quiet, [])
        self.assertEqual(calls.count("photo"), 2)
        self.assertEqual([taken for _, _, taken in report.photos], [True, True])
        for asked, back, _ in report.photos:
            assert back is not None
            self.assertLess(back - asked, W.PHOTO_PAUSE_MAX)
        self.assertEqual(
            report.restarts, []
        )  # a photo's restart is not a planned restart (W4)
        last_back = report.photos[-1][1]
        assert last_back is not None
        self.assertGreater(max(r[2] for r in report.frames), last_back + 5.0)
        self.assertTrue(all(ok for _, ok, _ in camtether.verdict(results[0], shoot=2)))
