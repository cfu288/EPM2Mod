"""The helpers of the webcam and screen cases (webcamlab.py): the soak's stop rule, the card's files and the USB
screen."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

import pytest

from fake_encoder import Clock, FakeLink, FakeRam
from fakecam import FakeCamera
import webcamlab as T

from epm2mod import camempty, cammovie, camrecipes, camwebcam, macptp



def soak_report() -> dict[str, Any]:
    """A soak that passes: 1,100 s at 29.97 fps, then flat temperature samples over two table wraps."""
    rows, t, n = [], 0.0, 0
    while t < 1100:
        n += 1
        rows.append((n, t - 0.02, t))
        t += 1001 / 30000
    samples = [
        {"at": s, "body": 500.0, "video_samples": ((i % 20) + 1) * 50}
        for i, s in enumerate(range(0, 3600, 60))
    ]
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
        "samples": samples,
    }


def test_the_empty_movie_check_sees_a_file_that_no_start_would_delete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The check of 2026-12-25 read the MTP list, which has no 0-byte file of this connection, and passed."""
    ram = FakeRam()
    link = FakeLink(ram, Clock(ram))
    monkeypatch.setattr(macptp, "JOURNAL", tmp_path / "camera-restore.json")
    link.live(1)
    before = T.empty_movies(link)
    assert [m[0] for m in before] == ["PC120001.MOV", "PC120003.MOV"]
    cam = camrecipes.Cam(link, say=lambda _: None, wait=link.clock.wait, clock=link.clock)
    session = cammovie.MovieRecorder(link, cam)
    session.journal = macptp.JOURNAL
    session.start()
    session.finish()
    assert T.stray_movies(link, before) == []
    (tmp_path / camempty.NOTES).unlink()  # as a session that does not note its file
    listed = [n for n, (_, size) in T.movies(link).items() if size == 0]
    assert listed == ["PC120001.MOV", "PC120003.MOV"]  # what the old check saw
    assert len(T.stray_movies(link, before)) == 1


class Soak(unittest.TestCase):
    """The soak's RULE."""




    def test_rule_is_judged_on_the_samples_the_stop_read(self) -> None:
        """Mac run 024: the judge stopped on "pass"; the two end samples after the stop moved the slope over
        FLAT_SLOPE. RULE keeps the stop's verdict; without a saved decision every sample counts."""
        report = soak_report()
        stopped = len(report["samples"])
        verdict, why = camwebcam.stop_rule(report["samples"], 3600.0)
        self.assertEqual(verdict, "pass")
        last = report["samples"][-1]
        report["samples"] += [dict(last, at=last["at"] + 6, body=520.0, event=e) for e in ("midpoint", "end")]
        self.assertEqual(camwebcam.stop_rule(report["samples"], 3606.0)[0], "continue")
        stop = {"verdict": verdict, "why": why, "samples": stopped, "elapsed": 3600.0}
        rule = dict((cid, (ok, text)) for cid, ok, text in T.soak_checks(report, stop))["RULE"]
        self.assertEqual(rule, (True, why))
        self.assertFalse(dict((c, ok) for c, ok, _ in T.soak_checks(report))["RULE"])







class ClearNewFiles(unittest.TestCase):
    """021 to 027 left their tether photos on the card (60 files to 87): a webcam check's end deletes its new files."""

    def test_refused_refresh_cannot_authorize_deletion(self) -> None:
        with mock.patch.object(T.camrecipes, "sync_objects", return_value=0x2019), mock.patch.object(
            T.camprim, "object_handles"
        ) as handles, self.assertRaisesRegex(RuntimeError, "0x2019"):
            T.clear_new_files(mock.Mock(), set(), Path("."))
        handles.assert_not_called()

    def test_new_files_go_once_copied_and_older_files_stay(self) -> None:
        from fakecam import FakeCamera

        camera = FakeCamera({"P1010001.JPG": b"old"})
        link = camera.link()
        before = set(T.card_files(link))
        camera.card.update({"P1010002.JPG": b"jpeg", "P1010002.ORF": b"raw!"})
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "P1010002.JPG").write_bytes(b"jpeg")  # the tether's copy; the ORF has none and is copied
            self.assertEqual(T.clear_new_files(link, before, folder), [])
            self.assertEqual((folder / "P1010002.ORF").read_bytes(), b"raw!")
        self.assertEqual(sorted(camera.card), ["P1010001.JPG"])




class ToUsbScreen(unittest.TestCase):
    """Before the USB update the camera restarts with the cable in and must come back at its USB screen."""

    def run_step(self, after: int) -> tuple[FakeCamera, int]:
        """From live view left by a webcam session (0x5100), a restart that lands on GUI state ``after``."""
        camera = FakeCamera()
        camera.usb, camera.settings[82], camera.flash[82], camera.gui = "mtp", [4, 4], 4, 0x5100
        restart = camera.restart

        def restart_to(gui: int = after) -> None:
            restart()
            camera.gui = gui

        camera.restart = restart_to  # type: ignore[method-assign]
        with mock.patch.object(camrecipes, "SWITCH_POLL", 0):
            state = T.to_usb_screen(SimpleNamespace(opener=camera.open), [].append)  # type: ignore[arg-type]
        return camera, state

    def test_the_usb_screen_after_the_restart(self) -> None:
        camera, state = self.run_step(0x6005)
        self.assertEqual(state, 0x6005)
        link = camera.connected
        assert link is not None
        self.assertEqual(camera.usb, "mtp")
        self.assertTrue(link.closed)
        self.assertEqual(link.lived, [])  # no live 3 or live 1, which leave the USB screen

    def test_live_view_fails_the_check(self) -> None:
        with self.assertRaises(pytest.fail.Exception) as raised:
            self.run_step(0x5100)
        self.assertIn("0x5100", str(raised.exception))
