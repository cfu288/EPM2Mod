"""Tests of the movie recipes (``cammovie``, layers 1 and 2) with the fake camera of ``fake_encoder``.

The golden transcript ``golden/webcam-transcripts.json`` holds what a session sends, in order; update it only after a
camera run shows the new sequence works (write it with ``EPM2MOD_GOLDEN=write``).
"""

from __future__ import annotations

import json
import os
import re
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock


from epm2mod import cammovie as M
from epm2mod import camempty, camlink, camprim, camrecipes, camshell
from epm2mod import camwebcam as W

from fake_encoder import Clock, FakeLink, FakeRam
from support import ROOT
from featurecases import case

#: The fake camera's values that a session changes (its button and movie quality are right already), as the journal has them.
OWNER = {
    "debug log": [0, 0],
    "brightness": [0, 0],
    "rec view": [5, 5],
}
GOLDEN = Path(__file__).parents[1] / "golden" / "webcam-transcripts.json"


def camera() -> tuple[FakeLink, M.MovieRecorder, list[str]]:
    """A fake camera on its USB screen and a recorder on it; the list gets the recorder's lines."""
    ram = FakeRam()
    clock = Clock(ram)
    link = FakeLink(ram, clock)
    said: list[str] = []
    cam = camrecipes.Cam(link, say=said.append, wait=clock.wait, clock=clock)
    return link, M.MovieRecorder(link, cam), said


class Session(unittest.TestCase):
    """A whole session: start, a planned restart, finish."""

    def test_golden(self) -> None:
        """What the session sends equals the golden transcript."""
        link, rec, _ = camera()
        rec.start()
        rec.end_recording()
        link.clock.wait(M.REC_READY)
        rec.start_recording()
        link.clock.wait(1.0)
        skipped, after = rec.finish()
        rec.close()
        self.assertGreater(skipped, 0)
        self.assertEqual(after, 0)
        sent = [list(row) for row in link.log]
        if os.environ.get("EPM2MOD_GOLDEN") == "write":
            GOLDEN.parent.mkdir(exist_ok=True)
            GOLDEN.write_text(json.dumps({"start, restart, finish": sent}, indent=1) + "\n")
        self.assertEqual(sent, json.loads(GOLDEN.read_text())["start, restart, finish"])

    def test_lines(self) -> None:
        """Every press and the session's end is a line (W14)."""
        _, rec, said = camera()
        rec.start()
        rec.finish()
        self.assertTrue(any("key 4617 (start)" in line for line in said))
        self.assertTrue(any("live 0x200" in line for line in said))

    def test_start_ends_at_the_first_new_frame(self) -> None:
        """Starting again returns as soon as the new recording's first frame is in the samples.

        The new recording numbers from 1 while the old numbers stay in the samples it has not reached; waiting for
        the highest number to change cost 2 s more on the camera (R1, 2026-12-13).
        """
        link, rec, _ = camera()
        link.start_latency = 0.5
        rec.start()
        link.clock.wait(30.0)  # a recording long past its 60th frame
        link.ram.recording = False  # the camera ended it
        began = link.clock()
        rec.resume()
        took = link.clock() - began
        self.assertLessEqual(took, M.HOLD + link.start_latency + 0.3)
        self.assertIn(1, M.read_samples(link.peek, rec.first) or {})

    def test_second_press(self) -> None:
        """A start press the camera ignores gets one more press."""
        link, rec, said = camera()
        link.ignore_presses = 1
        rec.start()
        self.assertTrue(rec.running())
        self.assertTrue(any("again" in line for line in said))


class Card(unittest.TestCase):
    """The settings and the mode around the session."""

    def test_debug_log_on_then_back(self) -> None:
        """Debug Log is On while the session runs and the user's value (Off) after it."""
        link, rec, _ = camera()
        rec.start()
        self.assertEqual(link.settings[447], 1)
        rec.finish()
        self.assertEqual(link.settings[447], 0)

    @case("webcam", "With a firmware that has no webcam, it says so and changes nothing.", covers=["webcam/wrong-firmware"])
    def test_wrong_firmware(self) -> None:
        """A firmware without nolimit (before usb-tools-9): no live session; the sentence names the build to flash."""
        for label, named in (("2027.01.23", "EPM2Mod 2027.01.23"), ("\x00" * 10, "Olympus's firmware")):
            link, rec, _ = camera()
            link.label, link.old_firmware = label, True
            with self.assertRaises(M.WrongFirmware) as raised:
                rec.start()
            self.assertIn(named, str(raised.exception))
            self.assertIn(f"EPM2Mod {M.WEBCAM_LABEL}", str(raised.exception))  # the date, not a build name (X5)
            self.assertFalse(any(kind == "live" for kind, _ in link.log))

    def test_any_label_with_the_webcam_firmware(self) -> None:
        """The check asks the camera, not a label list: a build label no list holds (a later build) starts."""
        link, rec, _ = camera()
        link.label = "2099.01.01"
        rec.start()
        self.assertTrue(any(kind == "live" for kind, _ in link.log))

    def test_a_session_asks_for_the_dark_screen(self) -> None:
        """live 0x101 (no movie on the card) is what keeps the camera's screen off (gen/usb-screen/scrn.s): the webcam
        sends no other start (live 3 only opens our session), and no wake request of its own."""
        link, rec, _ = camera()
        rec.start()
        self.assertEqual({p for kind, p in link.log if kind == "live"}, {"0x3", "0x101"})
        self.assertNotIn(("read", hex(camprim.SCREEN_WAKE)), link.log)
        rec.finish()

    def test_the_named_firmware_is_the_pinned_build(self) -> None:
        """The date the page names is the pinned build's, never a candidate's."""
        pinned = json.loads((ROOT / "data" / "pinned-build.json").read_text())["build"]
        self.assertEqual(M.WEBCAM_LABEL, json.loads((ROOT / pinned).read_text())["label"])
        self.assertEqual(M.Firmware().need, M.WEBCAM_LABEL)
        self.assertTrue(M.webcam_build(["data/specs/usb-tools-10.json"]))
        self.assertFalse(M.webcam_build(["data/specs/usb-tools-8.json", "data/specs/log-menu-4.json"]))

    def test_mode_logged_at_each_step(self) -> None:
        """The shooting mode in use is logged after live, once recording, and at the end, with the first value kept
        (the camera showed the movie mode, 76, after the sessions of 2026-12-13)."""
        link, rec, said = camera()
        rec.start()
        link.settings[24] = 76  # as the camera's Debug Log showed
        rec.finish()
        modes = [line for line in said if "] mode " in line]
        self.assertEqual(len(modes), 3)
        self.assertIn("mode after live 0x101: in use 3 (P)", modes[0])
        self.assertIn("mode at the end: in use 76 (movie)", modes[2])
        self.assertIn("3 at the first start", modes[2])

    @case("webcam", "When the webcam dies in the middle of a stream, its next start puts my settings back.", covers=["webcam/program-dies"])
    def test_a_killed_session_is_restored_at_the_next_start(self) -> None:
        """A session that never reached its end leaves its journal; the next start writes the user's values back
        first, with a line each, and its own end removes the journal."""
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            journal = Path(folder) / "camera-restore.json"
            link, rec, _ = camera()
            rec.journal = journal
            rec.start()  # then the app is killed: no finish
            self.assertEqual((link.settings[447], link.settings[31], link.settings[19]), (1, -7, 0))
            self.assertEqual(json.loads(journal.read_text()), {link.serial: OWNER})
            said: list[str] = []
            again = M.MovieRecorder(
                link,
                camrecipes.Cam(link, say=said.append, wait=link.clock.wait, clock=link.clock),
            )
            again.journal = journal
            again.start()
            restored = [line for line in said if "] restore: " in line]
            self.assertEqual(len(restored), 4)  # what is restored, then a line for each value
            self.assertIn("rec view back to 5", restored[3])
            again.finish()
            self.assertEqual((link.settings[447], link.settings[31], link.settings[19]), (0, 0, 5))
            self.assertFalse(journal.exists())

    def test_the_journal_is_restored_before_a_refused_start(self) -> None:
        """SH9.6: a start the camera refuses (here a low battery) still writes back what a killed session left, as
        the first step after live, so the restore does not wait for a start that succeeds."""
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            journal = Path(folder) / "camera-restore.json"
            link, rec, _ = camera()
            rec.journal = journal
            rec.start()  # then the app is killed: no finish
            link.battery = 5
            said: list[str] = []
            again = M.MovieRecorder(
                link,
                camrecipes.Cam(link, say=said.append, wait=link.clock.wait, clock=link.clock),
            )
            again.journal = journal
            with self.assertRaises(M.LowBattery):
                again.start()
            self.assertEqual((link.settings[447], link.settings[31], link.settings[19]), (0, 0, 5))
            self.assertEqual(len([line for line in said if "] restore: " in line]), 4)
            self.assertFalse(journal.exists())

    def test_the_site_names_the_firmware_the_webcam_needs(self) -> None:
        """X1: the site's webcam line names the firmware the webcam needs."""
        site = (ROOT / "web" / "apps" / "site" / "src" / "features.ts").read_text()
        self.assertIn("Requires EPM2Mod firmware.", site)

    def test_x5_x21_x23_x24_the_sentences_name_one_next_action(self) -> None:
        """No build name, no "flash", no "step 1", no "start again", no internal names; the charger for a low
        battery."""
        link, rec, _ = camera()
        link.battery = 5
        with self.assertRaises(M.LowBattery) as low:
            rec.start()
        self.assertIn("take the battery out, charge it in the camera's charger", str(low.exception))
        link, rec, _ = camera()
        link.media = 0x1001
        with self.assertRaises(M.CardNotReady) as card:
            rec.start()
        texts = [str(low.exception), str(card.exception), M.Firmware().fix, M.Firmware(need="2026.12.20", installer=True).fix]
        for text in texts:
            for word in ("webcam-2", "flash", "step 1", "start again", "helper", "ImageCaptureCore", "port"):
                self.assertNotIn(word, text)
        self.assertIn("with this installer", texts[3])

    def test_rec_view_off_then_back(self) -> None:
        """Rec View is Off while the session runs, so a photo goes back to live view at once; the user's value
        (0.5 s) after it, read back in both stores."""
        link, rec, said = camera()
        rec.start()
        self.assertEqual(link.settings[19], 0)
        rec.finish()
        self.assertEqual(link.settings[19], 5)
        self.assertTrue(any("end: rec view back to 5" in line for line in said))

    def test_the_session_sends_no_backlight_command(self) -> None:
        """The firmware switches the backlight over USB itself (usb-screen, webcam-10): a session sends no
        `sdk api A11`; it only dims the brightness and writes it back."""
        link, rec, said = camera()
        rec.start()
        rec.end_recording()
        rec.start_recording()
        rec.finish()
        self.assertEqual([line for kind, line in link.log if kind == "shell" and "A11" in line], [])
        self.assertTrue(any("brightness back to 0" in line for line in said))

    def test_user_values_journaled_before_any_write(self) -> None:
        """A session killed at its first write still leaves the user's values for the next start (the brightness
        that read -7 in every session since 2026-12-15)."""
        with tempfile.TemporaryDirectory() as folder:
            link, rec, _ = camera()
            rec.journal = Path(folder) / "camera-restore.json"
            original = link.shell

            def killed(line: str) -> str:
                if line.startswith(("app Set_CameraUserInfo", "app Set_CameraInfo")):
                    raise KeyboardInterrupt  # the app is killed at the session's first setting write
                return original(line)

            link.shell = killed  # type: ignore[method-assign]
            with self.assertRaises(KeyboardInterrupt):
                rec.start()
            self.assertEqual(json.loads(rec.journal.read_text()), {link.serial: OWNER})

    def test_brightness_dim_then_back(self) -> None:
        """The brightness is -7 during the session and the user's value after it."""
        link, rec, _ = camera()
        rec.start()
        self.assertEqual(link.settings[31], -7)
        rec.finish()
        self.assertEqual(link.settings[31], 0)

    def test_debug_log_kept_across_reconnect(self) -> None:
        """A session after a reconnect writes back the first session's value, not its own."""
        with tempfile.TemporaryDirectory() as folder:
            link, rec, _ = camera()
            rec.journal = Path(folder) / "camera-restore.json"
            rec.start()  # the cable comes out here: no finish
            again = M.MovieRecorder(link, rec.cam)
            again.journal = rec.journal
            again.start()
            again.finish()
            self.assertEqual(link.settings[447], 0)


class Sessions(unittest.TestCase):
    """Sessions of one program after another, with the files they keep in a folder of their own."""

    def setUp(self) -> None:
        """A journal in a folder of its own."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.journal = Path(tmp.name) / "camera-restore.json"

    def session(self, link: FakeLink) -> tuple[M.MovieRecorder, list[str]]:
        """A new program's recorder on ``link``, with the same journal; and its lines."""
        said: list[str] = []
        cam = camrecipes.Cam(link, say=said.append, wait=link.clock.wait, clock=link.clock)
        rec = M.MovieRecorder(link, cam)
        rec.journal = self.journal
        return rec, said


class OwnerSettings(Sessions):
    """The recording starts whatever the owner's movie button and movie quality are, and both come back."""

    def records_and_comes_back(self, *owners: dict[int, int]) -> None:
        """From each of these settings the session records, the button never does its other function, and the owner's
        values are back after it."""
        for owner in owners:
            link, _, _ = camera()
            link.settings.update(owner)
            before = dict(link.settings)
            rec, _ = self.session(link)
            rec.start()
            self.assertTrue(rec.running(), owner)
            rec.finish()
            self.assertEqual((link.settings, link.other_function), (before, 0), owner)
            self.assertFalse(self.journal.exists(), owner)

    @case("webcam", "With another function on my movie button, the webcam records, and the button is as I set it after.", covers=["webcam/movie-button-function"])
    def test_a_reassigned_button_records_and_comes_back(self) -> None:
        """◉ Function Magnify (camera 2026-12-25), and Off."""
        self.records_and_comes_back({48: 2267}, {48: 0})

    def test_the_button_is_rec_before_live_view_opens(self) -> None:
        """The first press records: the camera asks about the button only as live view opens (camera 2026-12-26)."""
        link, _, _ = camera()
        link.settings[48] = 2267
        rec, said = self.session(link)
        rec.start()
        self.assertFalse(any("again" in line for line in said))

    def test_live_view_that_was_open_with_the_button_on_magnify(self) -> None:
        """As after tethered shooting: a live in live view makes the camera ask again."""
        link, _, _ = camera()
        link.settings[48] = 2267
        link.live(1)
        rec, _ = self.session(link)
        rec.start()
        self.assertTrue(rec.running())

    def test_a_press_that_records_nothing_asks_again_before_the_second(self) -> None:
        link, rec, said = camera()
        with mock.patch.object(link, "_ask"):  # the camera has not asked since the button was another one
            link.armed = False
            with self.assertRaises(camlink.StartError):
                rec.start()
        self.assertEqual(sum("asks again" in line for line in said), 1)
        rec.start()
        self.assertTrue(rec.running())

    @case("webcam", "After the webcam, my movie button does again what I set, with the cable still in.", covers=["webcam/movie-button-function"])
    def test_the_button_after_a_session(self) -> None:
        """A press on Magnify records no movie on the card."""
        link, _, _ = camera()
        link.settings[48] = 2267
        rec, _ = self.session(link)
        rec.start()
        rec.finish()
        link.shell("ui key skey 4617 0")
        self.assertEqual((link.ram.recording, link.other_function, link.switch), (False, 1, 0))

    @case("webcam", "With a Motion JPEG movie quality, the webcam records, and the quality is as I set it after.", covers=["webcam/motion-jpeg"])
    def test_a_motion_jpeg_quality_records_and_comes_back(self) -> None:
        self.records_and_comes_back({45: 4, 405: 1}, {45: 3})

    def test_the_shot_screen_is_left_with_a_reassigned_button(self) -> None:
        """The press that leaves the shot screen comes after the button is REC, at a start and at a resume."""
        link, _, _ = camera()
        link.settings[48] = 2267
        link.gui, link.live_keeps_shot_screen = 0x5302, True
        rec, _ = self.session(link)
        rec.start()
        self.assertTrue(rec.photo())
        link.gui = 0x5302
        rec.resume()
        self.assertTrue(rec.running())
        self.assertEqual(link.other_function, 0)

    def test_a_kill_leaves_the_button_to_the_next_start(self) -> None:
        """A new link has not read 2267 or 15130 (a value the allow-list does not list); the journal gives it back."""
        for button in (2267, 15130):
            with self.subTest(button):
                link, _, _ = camera()
                link.settings[48] = button
                self.session(link)[0].start()  # then the app is killed
                self.assertEqual(link.settings[48], 44)
                link.guard = camshell.Guard(link.guard.allow)
                again, said = self.session(link)
                again.start()
                self.assertTrue(any(f"restore: movie button back to {button}" in line for line in said))
                again.finish()
                self.assertEqual((link.settings[48], link.other_function), (button, 0))
                self.assertFalse(self.journal.exists())

    @case("webcam", "The settings of one camera are never written to another one.", covers=["webcam/program-dies"])
    def test_a_journal_is_never_written_to_another_camera(self) -> None:
        """A session killed on one camera waits in the file while another camera has its own sessions, a killed one
        too; each camera gets its own values (2026-12-25: the second camera got the first one's brightness)."""
        first, second = camera()[0], camera()[0]
        first.settings[31] = 3
        second.serial, second.settings[31] = "ABC000002", 5
        self.session(first)[0].start()  # killed
        rec, said = self.session(second)
        rec.start()
        self.assertFalse([line for line in said if "restore" in line])
        rec.finish()
        self.assertEqual(second.settings[31], 5)
        self.session(second)[0].start()  # killed too
        self.assertEqual(sorted(json.loads(self.journal.read_text())), [first.serial, second.serial])
        for link, brightness in ((first, 3), (second, 5)):
            rec, _ = self.session(link)
            rec.start()
            rec.finish()
            self.assertEqual(link.settings[31], brightness)
        self.assertFalse(self.journal.exists())

    def test_an_unknown_camera_s_values_are_said_and_never_written(self) -> None:
        """A journal from before the serials, and one of a camera that gives no serial: one line, nothing written."""
        nameless = camera()[0]
        nameless.serial, nameless.settings[31] = "", -3
        self.session(nameless)[0].start()  # killed
        for text in ('{"debug log": 0, "brightness": -3, "rec view": 20}', self.journal.read_text()):
            self.journal.write_text(text)
            link, _, _ = camera()
            before = dict(link.settings)
            rec, said = self.session(link)
            rec.start()
            self.assertEqual(len([line for line in said if "unknown camera" in line and "brightness -3" in line]), 1)
            self.assertEqual(list(json.loads(self.journal.read_text())), [link.serial])
            rec.finish()
            self.assertEqual(link.settings, before)

    @case("tethering", "What a killed tethering run changed goes back when I start the webcam next.", covers=["tethering/program-dies"])
    def test_what_a_killed_tethering_run_left_goes_back(self) -> None:
        """The restore file is one for both: a webcam start writes back the image quality that tethering changed."""
        link, _, _ = camera()
        link.settings.update({10: 1, 22: 1})
        self.journal.write_text(json.dumps({link.serial: {"image quality": [5, 5], "raw with jpeg": [0, 0]}}))
        rec, _ = self.session(link)
        rec.start()
        self.assertEqual((link.settings[10], link.settings[22]), (5, 0))
        rec.finish()
        self.assertFalse(self.journal.exists())

    def test_a_broken_journal_does_not_stop_a_start(self) -> None:
        """Not JSON, not an object, or values of the wrong shape: the start goes on, and writes no such value."""
        for text in ("{", "[1]", '{"ABC000001": {"brightness": "x", "rec view": [1], "other": [1, 1]}, "b": 1.5}'):
            with self.subTest(text):
                self.journal.write_text(text)
                link, _, _ = camera()
                before = dict(link.settings)
                rec, _ = self.session(link)
                rec.start()
                rec.finish()
                self.assertEqual(link.settings, before)

    def test_a_value_that_does_not_go_back_stays_in_the_journal(self) -> None:
        """The camera keeps the session's button at the end: the error says so, and the next start writes it back."""
        link, _, _ = camera()
        link.settings[48] = 2267
        rec, _ = self.session(link)
        rec.start()
        original = link.shell
        link.shell = lambda line: "value:44" if "Info 48" in line else original(line)  # type: ignore[method-assign]
        with self.assertRaises(camrecipes.SettingNotSet):
            rec.finish()
        self.assertEqual(json.loads(self.journal.read_text()), {link.serial: {"movie button": [2267, 2267]}})
        link.shell = original  # type: ignore[method-assign]
        again, _ = self.session(link)
        again.start()
        again.finish()
        self.assertEqual(link.settings[48], 2267)

    def test_a_start_refused_before_the_restore_keeps_the_journal(self) -> None:
        """The wrong firmware, or a camera that refuses live: the run's finish leaves the waiting values alone."""
        link, _, _ = camera()
        self.session(link)[0].start()  # killed
        waiting = self.journal.read_text()
        link.old_firmware = True
        rec, _ = self.session(link)
        with self.assertRaises(M.WrongFirmware):
            rec.start()
        rec.finish()
        self.assertEqual(self.journal.read_text(), waiting)

    @case("webcam", "When the camera does not start to record, the webcam says what to change on it.", covers=["webcam/no-recording"])
    def test_no_recording_says_what_to_change_on_the_camera(self) -> None:
        """A camera that takes every press and records nothing (Panorama): the sentence names the mode to choose."""
        link, _, _ = camera()
        link.ignore_presses = 9
        rec, _ = self.session(link)
        with self.assertRaisesRegex(camlink.StartError, "choose P in the top menu.*Multiple Exposure.*unplug"):
            rec.start()


class EmptyMovies(Sessions):
    """A session's own 0-byte MOVs leave the card at the first start after a new connection; nothing else does."""

    #: What the fake's card holds before any session: two empty movies and a real one.
    BEFORE = ["PC120001.MOV", "PC120002.MOV", "PC120003.MOV"]

    def run_session(self, link: FakeLink, finish: bool = True) -> list[str]:
        """A session with a planned restart, so two recordings; its lines."""
        rec, said = self.session(link)
        rec.start()
        rec.end_recording()
        link.clock.wait(M.REC_READY)
        rec.start_recording()
        link.clock.wait(1.0)
        if finish:
            rec.finish()
        return said

    @case("webcam", "No empty movie of a webcam session stays on my card after the next connection.", covers=["webcam/empty-movie-removed"])
    def test_the_card_holds_no_file_of_a_session_after_the_next_connection(self) -> None:
        """Two sessions on one connection (their files are in no list: camera 2026-12-25), then a new connection."""
        link, _, _ = camera()
        said = self.run_session(link)
        self.assertTrue(any("card: 2 empty movie files of this session" in line for line in said))
        said = self.run_session(link)
        self.assertTrue(any("card: 0 empty movie files of earlier sessions deleted" in line for line in said))
        self.assertEqual(len(link.files()), 7)
        link.replug()
        rec, said = self.session(link)
        rec.start()
        self.assertTrue(any("card: 4 empty movie files of earlier sessions deleted" in line for line in said))
        self.assertEqual(link.files()[:3], self.BEFORE)
        self.assertEqual(len(link.files()), 4)  # and the file of the recording that runs
        first_key = next(i for i, (_, l) in enumerate(link.log[::-1]) if l.startswith("ui key skey 4617"))
        self.assertGreater(next(i for i, (k, _) in enumerate(link.log[::-1]) if k == "delete"), first_key)

    def test_a_killed_session_s_files_leave_the_card_too(self) -> None:
        """No finish noted them: the next start knows them by its scan, with and without a new connection between."""
        for replug_first in (True, False):
            with self.subTest(replug_first):
                link, _, _ = camera()
                self.run_session(link, finish=False)
                if not replug_first:
                    link.ram.recording = False
                    self.run_session(link)
                link.replug()
                rec, _ = self.session(link)
                rec.start()
                rec.finish()
                link.replug()
                self.session(link)[0].start()
                link.ram.recording = False
                self.assertEqual(link.files()[:3], self.BEFORE)
                self.assertEqual(len(link.files()), 4)

    @case("webcam", "The webcam never deletes a movie of mine that has the name of an empty one.", covers=["webcam/empty-movie-removed"])
    def test_a_noted_name_is_deleted_only_when_it_is_that_empty_file(self) -> None:
        """Another card: a movie of the noted name with bytes, two files of that name, or other times stay."""
        for case in ("bytes", "twice", "times"):
            link, _, _ = camera()
            self.run_session(link)
            name = link.unlisted[0][0]
            link.replug()
            handle = next(h for h, f in link.card.items() if f[0] == name)
            if case == "bytes":
                link.card[handle] = (name, 5000)
            elif case == "twice":
                link.card[99] = (name, 0)
            else:
                notes = self.journal.with_name(camempty.NOTES)
                doc = json.loads(notes.read_text())
                doc[link.serial]["own"] = [[n, a + 1, b] for n, a, b in doc[link.serial]["own"]]
                notes.write_text(json.dumps(doc))
            self.session(link)[0].start()
            self.assertIn(name, [n for n, _ in link.card.values()], case)

    def test_after_a_kill_another_card_keeps_its_empty_movies(self) -> None:
        """The killed session's first file is not on this card, so nothing on it is taken for that session's."""
        link, _, _ = camera()
        self.run_session(link, finish=False)
        link.replug()
        link.card = {1: ("PA010009.MOV", 0)}
        self.session(link)[0].start()
        self.assertIn("PA010009.MOV", link.files())

    def test_no_scan_deletes_and_notes_nothing(self) -> None:
        """objsync answers busy: the session goes on, and every file stays."""
        link, _, _ = camera()
        read = link.read
        link.read = lambda code, params: (0x2019, b"") if code == 0x9489 else read(code, params)  # type: ignore[method-assign]
        rec, said = self.session(link)
        rec.start()
        rec.finish()
        self.assertTrue(any("card: not scanned" in line for line in said))
        self.assertFalse(any(k == "delete" for k, _ in link.log))


class Ready(unittest.TestCase):
    """When a start press may go out after an end press (camera R1d 2026-12-13)."""

    def test_states(self) -> None:
        """Ready only in live view with MOV_TASK ready; the start press refuses otherwise and sends nothing."""
        link, rec, _ = camera()
        link.gui = 0x5300
        self.assertTrue(rec.ready())
        link.gui, link.mov_state = 0x5302, 10
        self.assertFalse(rec.ready())
        link.gui, link.mov_state = 0x5300, 11
        self.assertFalse(rec.ready())
        link.gui = 0x5302
        with self.assertRaises(camrecipes.NotInLiveView):
            rec.start_recording()
        self.assertFalse(any(line.startswith("ui key skey 4617") for _, line in link.log))


class Muxer(unittest.TestCase):
    """The muxer line reads the tables with peeks only."""

    def test_no_tracks_in_the_fake(self) -> None:
        """The fake has no muxer: both tracks not found, the skipped writes counted."""
        link, rec, _ = camera()
        rec.start()
        line = rec.muxer()
        self.assertIn("video not found", line)
        self.assertIn("writes skipped", line)
        self.assertFalse(any(kind == "shell" and "muxer" in text for kind, text in link.log))


class MovieCheck(unittest.TestCase):
    """movie_verdicts judges a normal movie."""

    def mov(self, size: int) -> bytes:
        """A made-up QuickTime file of ``size`` bytes: ftyp first, moov at the end."""
        head = b"\x00\x00\x00\x14ftypqt  \x00\x00\x00\x00qt  "
        tail = b"\x00\x00\x00\x08moov"
        return head + bytes(size - len(head) - len(tail)) + tail

    def test_good(self) -> None:
        """50 MB in 20 s with both boxes passes."""
        mov = self.mov(50_000_000)
        self.assertEqual([v[0] for v in M.movie_verdicts(len(mov), 20.0, mov) if not v[1]], [])

    def test_bad(self) -> None:
        """A 0-byte movie fails size and the boxes; a short read fails the read-back."""
        self.assertEqual({v[0] for v in M.movie_verdicts(0, 20.0, b"") if not v[1]}, {"size", "ftyp", "moov"})
        mov = self.mov(30_000_000)
        failed = {v[0] for v in M.movie_verdicts(len(mov), 20.0, mov[: len(mov) // 2]) if not v[1]}
        self.assertIn("read back", failed)


class Refusals(unittest.TestCase):
    """W11: each cause is its own error, and no movie key goes out."""

    def pressed(self, link: FakeLink) -> bool:
        """True if the movie key was sent."""
        return any(line.startswith("ui key skey 4617") for _, line in link.log)

    @case("webcam", "When the camera does not get to live view, the webcam says so and presses no button.", covers=["webcam/no-live-view"])
    def test_not_live_view(self) -> None:
        """A camera that stays on its USB screen: NotInLiveView."""
        link, rec, _ = camera()
        link.live = lambda parameter: 0x2001  # type: ignore[method-assign]
        with self.assertRaises(camrecipes.NotInLiveView):
            rec.start()
        self.assertFalse(self.pressed(link))

    @case("webcam", "With no card in the camera, the webcam says so and does not start.", covers=["webcam/no-card"])
    def test_no_card(self) -> None:
        """Media state 0x1001: CardNotReady."""
        link, rec, _ = camera()
        link.media = 0x1001
        with self.assertRaises(M.CardNotReady):
            rec.start()
        self.assertFalse(self.pressed(link))

    @case("webcam", "With a low battery, the webcam says so and does not start.", covers=["webcam/battery-low-start"])
    def test_low_battery(self) -> None:
        """Battery 5 %: LowBattery."""
        link, rec, _ = camera()
        link.battery = 5
        with self.assertRaises(M.LowBattery):
            rec.start()
        self.assertFalse(self.pressed(link))

    def test_old_firmware(self) -> None:
        """A firmware without live: StartError naming the build."""
        link, rec, _ = camera()
        link.live = lambda parameter: 0x2005  # type: ignore[method-assign]
        with self.assertRaisesRegex(camlink.StartError, "usb-tools-6"):
            rec.start()
        self.assertFalse(self.pressed(link))


class BatteryGate(unittest.TestCase):
    """The start's battery check acts only on readings that agree (Mac runs 020 and 021, 2026-12-15)."""

    def test_no_unlocked_read_while_the_level_is_full(self) -> None:
        """A whole session with a full level sends no pwr vbat and no pwr tmp: they call bchk_ad_read without the
        battery task's semaphore 5 and may give the task the sample that latched its level at 1 (Mac run 020)."""
        link, rec, _ = camera()
        rec.start()
        rec.battery()
        rec.temperature()
        rec.end_recording()
        link.clock.wait(M.REC_READY)
        rec.start_recording()
        rec.finish()
        sent = [line for kind, line in link.log if kind == "shell"]
        self.assertNotIn("pwr vbat", sent)
        self.assertNotIn("pwr tmp", sent)
        self.assertNotIn("pwr level", sent)  # the level is peeked too

    def test_the_voltage_is_read_once_the_level_is_low(self) -> None:
        """A low level word: one pwr vbat read, which cannot latch anything new, and the line carries vbat8."""
        link, rec, _ = camera()
        link.battery, link.vbat8 = 5, 0x90
        self.assertEqual(rec.battery(), "level 5 %, source 0x200, vbat8 0x90")

    def test_a_level_that_disagrees_with_the_voltage(self) -> None:
        """Run 020: level 1 with vbat8 0xD6: BatteryLevelWrong (restart the camera), not "battery low"."""
        link, rec, _ = camera()
        link.battery, link.vbat8 = 1, 0xD6
        with self.assertRaises(M.BatteryLevelWrong) as wrong:
            rec.start()
        self.assertNotIn("battery low", str(wrong.exception))
        self.assertIn("switch the camera off and on", str(wrong.exception))
        self.assertFalse(self.pressed(link))

    def test_a_low_level_with_a_low_voltage(self) -> None:
        """Level 5 with vbat8 0x90: LowBattery."""
        link, rec, _ = camera()
        link.battery, link.vbat8 = 5, 0x90
        with self.assertRaises(M.LowBattery):
            rec.start()

    @staticmethod
    def pressed(link: FakeLink) -> bool:
        """True if the movie key was sent."""
        return any(line.startswith("ui key skey 4617") for _, line in link.log)


#: What one link exchange costs on the camera (Mac run 024, 2026-12-15, the session's line times): a shell line up to
#: 0.065 s (the temperature, one peek and two shell lines, came 0.06-0.13 s after the battery), sc heapshow up to
#: 0.46 s; a peek 0.005 s (I: the battery and the muxer, about 4 peeks, logged within 0.01 s).
PEEK_S, SHELL_S, HEAPSHOW_S = 0.005, 0.065, 0.46


class TimedLink(FakeLink):
    """The fake camera with each exchange taking its camera time on the fake clock."""

    def peek(self, address: int, length: int) -> bytes:
        """A peek, after its time."""
        self.clock.wait(PEEK_S)
        return super().peek(address, length)

    def shell(self, line: str) -> str:
        """A shell line, after its time."""
        self.clock.wait(HEAPSHOW_S if line == "sc heapshow" else SHELL_S)
        return super().shell(line)


class Heap(unittest.TestCase):
    """The heap sample is one peek, so a sample does not hold the link that the stream reads (W4, Mac run 024)."""

    def test_one_check_against_sc_heapshow_then_peeks_only(self) -> None:
        link, rec, said = camera()
        rec.start()
        before = len(link.log)
        first, second = rec.heap(), rec.heap()
        self.assertEqual(first, second)
        self.assertEqual((first["small_bits"], first["large_bits"], first["middle_bits"]), (3200, 64, 512))
        self.assertEqual([e for e in link.log[before:] if e[0] == "shell"], [("shell", "sc heapshow")])
        self.assertTrue(any(s.endswith("heap: the peek matches sc heapshow") for s in said), said)

    def test_the_peek_reads_the_bitmaps_where_sc_heapshow_prints_them_from(self) -> None:
        link, rec, said = camera()
        words = list(range(1, 101)) + [0, 0, 0x0F, 0xF0, 0] + [0x80000001] * 16
        link.ram.mem[camrecipes.HEAP_BITMAPS] = bytearray(struct.pack(f"<{len(words)}I", *words))
        got = rec.heap()
        self.assertEqual((got["large_set"], got["middle_set"]), (8, 32))
        self.assertTrue(any(s.endswith("heap: the peek matches sc heapshow") for s in said), said)

    def test_a_sample_holds_the_link_well_under_the_gap_bound(self) -> None:
        """One sample's reads (battery, muxer, temperature, heap) at camera costs: under W4's bound less two polls.
        With sc heapshow for the heap it was about 0.68 s here, and the camera's stream gap 0.95 s."""
        ram = FakeRam()
        clock = Clock(ram)
        link = TimedLink(ram, clock)
        rec = M.MovieRecorder(link, camrecipes.Cam(link, say=lambda _: None, wait=clock.wait, clock=clock))
        rec.start()
        rec.heap()  # the session's one check against sc heapshow, before the stream's first frame read
        began = clock()
        rec.battery(), rec.muxer(), rec.temperature(), rec.heap()
        cost = clock() - began
        print(f"one sample holds the link {cost:.3f} s")
        self.assertLessEqual(cost, W.GAP_MAX - 2 * W.PACE)


class Live(unittest.TestCase):
    """Back to live view after a shot."""

    def test_after_shot(self) -> None:
        """In 0x5302 one movie press returns to 0x5300, a second starts the recording (results-13 run 1)."""
        link, rec, _ = camera()
        rec.start()
        link.ram.recording, link.gui = False, 0x5302
        rec.resume()
        presses = [line for _, line in link.log if line == "ui key skey 4617 0"]
        self.assertEqual(len(presses), 3)
        self.assertTrue(rec.running())

    @case("webcam", "The webcam starts from the photo review screen.", covers=["webcam/start-from-shot-screen"])
    def test_start_on_the_shot_screen(self) -> None:
        """A start on the shot screen 0x5302 (left by a killed session, camera run 062) leaves it with one movie
        press and records; it does not refuse with "no shooting live view"."""
        link, rec, _ = camera()
        link.live_keeps_shot_screen = True
        link.gui = 0x5302
        rec.start()
        presses = [line for _, line in link.log if line == "ui key skey 4617 0"]
        self.assertEqual(len(presses), 2)
        self.assertTrue(rec.running())

    def test_photo(self) -> None:
        """A photo: the shutter during the recording and no end press; the card's save waited out, live view, and
        no recording until the run's start press; on T3's timeline the camera is ready 2.7 s after the call
        (story S7)."""
        link, rec, _ = camera()
        rec.start()
        began = link.clock()
        self.assertTrue(rec.photo())
        took = link.clock() - began
        keys = [line for _, line in link.log if line.startswith("ui key")]
        self.assertEqual(keys.count("ui key skey 4617 0"), 1)  # the start of rec.start only
        self.assertIn("ui key skey 257 0", keys)
        self.assertFalse(rec.running())
        self.assertTrue(rec.ready())
        self.assertLess(took, 0.75 + 1.94 + 0.2)  # the shutter levels, the save, the polls

    def test_photo_not_in_live_view(self) -> None:
        """Not in live view: no shutter key, False."""
        link, rec, _ = camera()
        rec.start()
        link.gui = 0x6003
        self.assertFalse(rec.photo())
        self.assertNotIn(("shell", "ui key skey 257 0"), link.log)


if __name__ == "__main__":
    unittest.main()
