"""Tests of layer 2 of the camera API (``epm2mod.camrecipes``), without a camera.

    uv run python -m unittest cli/tests/test_camrecipes.py

The movie recipes run against ``test_camh264.RecCamera``, which models the movie task's states as the camera showed
them (2026-12-12) and fails a test when a command is sent in a state that does not take it. The others run against
``test_camprim.ScriptLink``, with the real guard.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_camh264 import RecCamera  # noqa: E402
from test_camprim import ScriptLink  # noqa: E402

from epm2mod import camlink, camprim, camrecipes  # noqa: E402
from epm2mod.camprim import Key  # noqa: E402
from epm2mod.camrecipes import Cam  # noqa: E402


def cam_of(link: RecCamera) -> Cam:
    """A ``Cam`` on the fake camera, with its clock and its said lines."""
    return Cam(link, say=link.said.append, wait=link.wait, clock=lambda: link.clock)


class MovieTests(unittest.TestCase):
    START, STOP = ["mov exec 1"], ["mov exec 2"]

    def test_start_and_the_two_ends(self) -> None:
        link = RecCamera()
        cam = cam_of(link)
        self.assertTrue(camrecipes.start_recording(cam))
        self.assertTrue(link.writing)
        self.assertTrue(camrecipes.stop_recording(cam))
        self.assertEqual(link.lines, self.START + self.STOP * 2)
        self.assertEqual(link.task_state(), 2)
        self.assertEqual([why for _, why in cam.log], ["start", "stop"])

    def test_no_start_while_the_movie_task_is_busy(self) -> None:
        link = RecCamera()
        link.mov_state = 10
        cam = cam_of(link)
        with self.assertRaises(camrecipes.RecordingNotReady) as caught:
            camrecipes.start_recording(cam)
        self.assertEqual(caught.exception.read, {"MOV_TASK state": 10, "MOV_TASK function": camprim.MOV_ENDING})
        self.assertEqual(link.lines, [])
        self.assertTrue(any("not 2 (ready)" in line for line in link.said), link.said)
        self.assertAlmostEqual(link.clock, camrecipes.MOV_READY_WAIT, delta=0.1)  # a bounded wait

    def test_no_end_without_a_recording(self) -> None:
        link = RecCamera()
        with self.assertRaises(camrecipes.RecordingNotReady) as caught:
            camrecipes.stop_recording(cam_of(link))
        self.assertIn("MOV_TASK state 0x2", str(caught.exception))
        self.assertEqual(link.lines, [])

    def test_no_second_end_when_the_first_never_finishes(self) -> None:
        link = RecCamera()
        cam = cam_of(link)
        camrecipes.start_recording(cam)
        link.end_waits = 10**6
        with self.assertRaises(camrecipes.RecordingNotReady) as caught:
            camrecipes.stop_recording(cam)
        self.assertEqual(caught.exception.read["MOV_TASK state"], 10)
        self.assertEqual(link.lines, self.START + self.STOP)

    def test_no_start_or_photo_outside_live_view(self) -> None:
        for gui in (0x6003, 0x1001):  # the USB screen, the start-up screen
            link = ScriptLink(words={camprim.GUI_STATE: gui, camprim.MOV_STATE: 2, camprim.MOV_CONTEXT: camprim.MOV_FN_READY})
            for recipe in (camrecipes.start_recording, camrecipes.take_photo):
                with self.subTest(gui=gui, recipe=recipe.__name__):
                    with self.assertRaises(camrecipes.NotInLiveView) as caught:
                        recipe(Cam(link, wait=lambda s: None))
                    self.assertEqual(caught.exception.read, {"GUI state": gui})
                    self.assertEqual(link.lines, [])

    def test_restart_segment(self) -> None:
        link = RecCamera()
        cam = cam_of(link)
        camrecipes.start_recording(cam)
        camrecipes.restart_segment(cam)
        self.assertTrue(link.writing)
        self.assertEqual(link.lines, self.START + self.STOP * 2 + self.START)

    def test_restart_segment_sends_nothing_after_a_failed_end(self) -> None:
        link = RecCamera()
        cam = cam_of(link)
        camrecipes.start_recording(cam)
        link.end_waits = 10**6
        with self.assertRaises(camlink.StartError) as caught:
            camrecipes.restart_segment(cam)
        self.assertIn("switch the camera off and on", str(caught.exception))
        self.assertEqual(link.lines, self.START + self.STOP)

    def test_a_start_after_a_photo_ends_the_old_recording_first(self) -> None:
        link = RecCamera()
        link.direct_photo = True
        cam = cam_of(link)
        camrecipes.start_recording(cam)
        for press in camrecipes.PHOTO:
            camprim.ui_key(link, *press)
        self.assertTrue(camrecipes.start_after_stop(cam))
        self.assertTrue(link.writing)
        movie = [line for line in link.lines if line.startswith("mov exec")]
        self.assertEqual(movie, self.START * 2 + self.STOP * 2 + self.START)

    def test_no_photo_into_a_direct_recording(self) -> None:
        link = RecCamera()
        cam = cam_of(link)
        self.assertTrue(camrecipes.start_recording(cam))
        sent = len(link.lines)
        with self.assertRaises(camrecipes.DirectRecordingActive) as caught:
            camrecipes.take_photo(cam)
        self.assertIn("MOV_TASK state 0x6", str(caught.exception))
        self.assertIn("end the recording first", caught.exception.todo)
        self.assertEqual(len(link.lines), sent)  # nothing sent
        self.assertTrue(camrecipes.stop_recording(cam))
        camrecipes.take_photo(cam)  # after the two-stage end the photo goes
        self.assertEqual(link.lines[-len(camrecipes.PHOTO) :], [camrecipes.key_line(k) for k in camrecipes.PHOTO])

    def test_a_photo_into_a_button_recording_goes(self) -> None:
        link = RecCamera()
        cam = cam_of(link)
        camrecipes.press_movie_button(cam, "start")
        self.assertTrue(link.writing)
        camrecipes.take_photo(cam)
        self.assertEqual(link.lines[-len(camrecipes.PHOTO) :], [camrecipes.key_line(k) for k in camrecipes.PHOTO])

    def test_no_start_while_a_photo_is_pending(self) -> None:
        link = RecCamera()
        cam = cam_of(link)
        camrecipes.take_photo(cam)
        with self.assertRaises(camrecipes.PhotoPending):
            camrecipes.start_recording(cam)  # the save was never seen and the photo was just now
        self.assertNotIn("mov exec 1", link.lines)
        saved = RecCamera()
        saved.save_time = 1.25  # the camera's save (mflag1): the flag goes to 1 and back
        cam = cam_of(saved)
        camrecipes.take_photo(cam)
        self.assertTrue(camrecipes.start_recording(cam))
        self.assertGreaterEqual(saved.clock, 1.25)

    def test_the_movie_button(self) -> None:
        link = RecCamera()
        cam = cam_of(link)
        camrecipes.press_movie_button(cam, "start")
        self.assertEqual(link.lines, RecCamera.PRESS)
        self.assertTrue(link.writing)
        self.assertEqual(sum("movie button (start)" in line for line in link.said), 2)

    def test_live_view_after_a_photo(self) -> None:
        link = RecCamera()
        link.after_shot = True
        state = camrecipes.return_to_live_view(cam_of(link), 2.0)
        self.assertEqual(state, camrecipes.LIVE_VIEW)
        self.assertEqual(link.lines, RecCamera.PRESS)


class KeyTests(unittest.TestCase):
    def test_photo_focus_and_keys(self) -> None:
        link = ScriptLink(words={camprim.GUI_STATE: camrecipes.LIVE_VIEW})
        waits: list[float] = []
        cam = Cam(link, wait=waits.append)
        camrecipes.take_photo(cam)
        camrecipes.focus(cam)
        camrecipes.press_keys(cam, [(Key.MENU, 0), (Key.MENU, 1)])
        self.assertEqual(
            link.lines,
            [
                "ui key skey 256 0",
                "ui key skey 257 0",
                "ui key skey 257 1",
                "ui key skey 256 1",
                "ui key skey 256 0",
                "ui key skey 256 1",
                "ui key skey 137 0",
                "ui key skey 137 1",
            ],
        )
        self.assertEqual(waits, [0.25] * 5)


def settings_camera(values: dict[int, list[int]]) -> ScriptLink:
    """A camera whose settings ``values`` (id -> [current, stored]) answer Get and Set."""

    def answer(line: str) -> str:
        m = re.fullmatch(r"app (Get|Set)_Camera(User)?Info (\d+)(?: (-?\d+))?", line)
        if not m:
            return "value:0\n"
        column = 1 if m[2] else 0
        info = int(m[3])
        if m[1] == "Set":
            values.setdefault(info, [0, 0])[column] = int(m[4])
        return f"value:{values.get(info, [0, 0])[column]}\n"

    return ScriptLink(answer)


class SettingTests(unittest.TestCase):
    def test_set_and_read_back(self) -> None:
        values: dict[int, list[int]] = {}
        link = settings_camera(values)
        cam = Cam(link)
        self.assertEqual(camrecipes.set_usb_mode(cam, camrecipes.UsbMode.STORAGE), 0)
        self.assertEqual(
            link.lines,
            ["app Set_CameraUserInfo 82 0", "app Set_CameraInfo 82 0", "app Get_CameraUserInfo 82"],
        )
        camrecipes.enable_debug_log(cam)
        self.assertEqual(values[447], [1, 1])
        self.assertEqual(camrecipes.read_setting(cam, 447, stored=True), 1)

    def test_a_read_back_that_differs(self) -> None:
        link = ScriptLink(lambda line: "value:0\n")
        with self.assertRaises(camprim.ReplyError):
            camrecipes.set_setting(Cam(link), 447, 1)

    def test_snapshot_and_restore(self) -> None:
        values = {6: [1621, 1621], 2: [-85, -85]}
        table = "@S\n@D2,-85,-85,-85,0,0\n@D6,1621,1621,0,0,0\n@E\n"
        link = ScriptLink(lambda line: table)
        saved = camrecipes.snapshot_settings(Cam(link))
        values.update({6: [0, 0], 2: [0, 0]})
        later = settings_camera(values)  # a new connection: a guard that has read nothing
        with self.assertRaises(PermissionError):
            camprim.set_camera_info(later, 2, -85)
        camrecipes.restore_settings(Cam(later), saved, [2, 6], later.guard)
        self.assertEqual(values, {6: [1621, 1621], 2: [-85, -85]})


class ReadTests(unittest.TestCase):
    def test_battery_count_and_lens(self) -> None:
        answers = {
            "pwr vbat": "vbat16 : 00000334\nvbat8  : 000000CD\n",
            "pwr level": "Level : 00000064\n",
            "sdk api l06": "API_SUCCESS\nMaintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_RELEASE   0x0000339E\n",
            "lens confdata lens": "LENS_INFO_CONFDATA\nid            = 0 0 14 10 0 0\nserial_number = X\nfirm_version  = 1004\n",
        }
        cam = Cam(ScriptLink(answers.__getitem__))
        self.assertEqual(camrecipes.read_battery(cam), camrecipes.Battery(100, 0x334, 0xCD))
        self.assertEqual(camrecipes.read_shutter_count(cam), 0x339E)
        self.assertEqual(camrecipes.read_lens(cam).firmware, 1004)

    def test_wait_card_idle(self) -> None:
        words = {camprim.MEDIA_WRITING: 1}
        now = [0.0]

        def wait(seconds: float) -> None:
            now[0] += seconds
            if now[0] >= 0.15:
                words[camprim.MEDIA_WRITING] = 0

        link = ScriptLink(words=words)
        cam = Cam(link, wait=wait, clock=lambda: now[0])
        self.assertTrue(camrecipes.wait_card_idle(cam))
        self.assertAlmostEqual(now[0], 0.15 + camrecipes.POLL)  # two reads of 0 in a row, one poll apart
        reads = iter([1, 0, 1, 0, 0])  # a single 0 between two 1s does not end the save

        class Flicker(ScriptLink):
            def peek(self, address: int, length: int) -> bytes:
                return bytes([next(reads)]).ljust(length, b"\0")

        flicker = Cam(Flicker(), wait=lambda s: None)
        self.assertTrue(camrecipes.wait_card_idle(flicker))
        self.assertEqual(list(reads), [])
        self.assertEqual(link.lines, [])  # only peeks while the card is written
        busy = ScriptLink(words={camprim.MEDIA_WRITING: 1})
        self.assertFalse(camrecipes.wait_card_idle(Cam(busy, wait=lambda s: None), timeout=1))
        self.assertEqual(busy.lines, [])

    def test_no_movie_command_while_a_photo_is_saved(self) -> None:
        link = ScriptLink(words={camprim.MEDIA_WRITING: 1, camprim.MOV_STATE: 2, camprim.MOV_CONTEXT: camprim.MOV_FN_READY})
        with self.assertRaises(camrecipes.CardBusy) as caught:
            camrecipes.start_recording(Cam(link, wait=lambda s: None))
        self.assertIn("media-writing flag 0x1", str(caught.exception))
        self.assertEqual(caught.exception.read, {"media-writing flag": 1})
        self.assertEqual(link.lines, [])

    def test_power_off_over_usb_is_refused_and_sends_nothing(self) -> None:
        # camera 2026-12-12: with the cable in, A02 1 3 was refused and A02 1 6 left the camera half shut down
        link = ScriptLink(words={camprim.MOV_STATE: 2})
        with self.assertRaises(camlink.StartError) as caught:
            camrecipes.power_off(Cam(link, wait=lambda s: None))
        self.assertIn("unplug the USB cable", str(caught.exception))
        self.assertEqual(link.lines, [])

def card(memory: bytes, length: int, cluster: int = 46273) -> ScriptLink:
    """A camera whose memdump writes ``memory`` into EPM2MEM.BIN and whose rawread reads it back."""

    def answer(line: str) -> str:
        if line == "file cd /":
            return "sd: /\n"
        if line.startswith("file memdump"):
            return "status = 0x0000\n"
        if line == "file ls -l":
            return (
                "attr cluster  size     YYYY/MM/DD HH:MM:SS  name\n"
                f"0x20 {cluster:8d} {length:8d} 2026/12/ 7  7:40:46  EPM2MEM.BIN\n"
            )
        sector = int(line.split()[-1])
        data = memory[512 * sector : 512 * sector + 512].ljust(512, b"\0")
        rows = "".join(
            f"{16 * r:04x} | " + " ".join(f"{b:02x}" for b in data[16 * r : 16 * r + 16]) + "\n" for r in range(32)
        )
        return f"LBA: 1\nstatus = 0x0000\n{rows}"

    return ScriptLink(answer)


class CardTests(unittest.TestCase):
    def test_dump_memory(self) -> None:
        memory = bytes(range(256)) * 4
        link = card(memory, 1024)
        self.assertEqual(camrecipes.dump_memory(Cam(link), 0x7E47B368, 1024), memory)
        self.assertEqual(
            link.lines,
            [
                "file cd /",
                "file memdump EPM2MEM.BIN 7e47b368 1024",
                "file ls -l",
                "file rawread -c 46273 0",
                "file rawread -c 46273 1",
            ],
        )
        with self.assertRaises(PermissionError):  # one memdump per run
            camrecipes.dump_memory(Cam(link), 0x7E47B368, 1024)

    def test_read_build_label(self) -> None:
        label = "EPM2Mod 2026.11.20".encode("utf-16-le")
        link = card(label.ljust(82, b"\0"), 82)
        self.assertEqual(camrecipes.read_build_label(Cam(link)), "EPM2Mod 2026.11.20")
        self.assertIn("file memdump EPM2MEM.BIN 7ebb2ffa 82", link.lines)


if __name__ == "__main__":
    unittest.main()
