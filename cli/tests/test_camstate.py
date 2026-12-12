"""Tests of the camera's state preconditions (``epm2mod.camstate``) and of the link that applies them, without a camera.

    uv run python -m unittest cli/tests/test_camstate.py

``Words`` is the camera's memory as peeks see it; the link tests run ``camlink.PtpTransport`` over
``test_camlive.FakeCamera`` (the Olympus SCSI wrapper), so a refused line is shown to send nothing.
"""

from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_camlive import ALLOW, FakeCamera, storage  # noqa: E402

from epm2mod import camlink, camprim, camshell, camstate  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402

READY = {camprim.MOV_STATE: 2, camprim.MOV_CONTEXT: camprim.MOV_FN_READY}
RECORDING = {camprim.MOV_STATE: 6, camprim.MOV_CONTEXT: camprim.MOV_FN_RECORDING}
ENDED = {camprim.MOV_STATE: 10, camprim.MOV_CONTEXT: camprim.MOV_ENDED}


class Words:
    """The camera's memory as peeks see it, and a clock."""

    def __init__(self, words: dict[int, int]) -> None:
        self.words, self.now = dict(words), 100.0
        self.fail = False

    def peek(self, address: int, length: int) -> bytes:
        if self.fail:
            raise UnavailableError("this camera's firmware has no USB live view")
        return struct.pack("<I", self.words.get(address, 0))[:length]

    def rules(self) -> camstate.Preconditions:
        return camstate.Preconditions(self.peek, clock=lambda: self.now)


class RuleTests(unittest.TestCase):
    def test_a_start_only_in_state_2_with_the_ready_function(self) -> None:
        self.assertIsNone(Words(READY).rules().check("mov exec 1"))
        why = Words(RECORDING).rules().check("mov exec 1")
        self.assertIn("state 2", why or "")
        self.assertIn("read MOV_TASK state 6, function 0x7E6C506C", why or "")
        wrong_function = Words({camprim.MOV_STATE: 2, camprim.MOV_CONTEXT: camprim.MOV_FN_RECORDING})
        self.assertIsNotNone(wrong_function.rules().check("mov exec 1"))  # camera movx5: both words must agree

    def test_an_end_only_in_state_6_or_10_with_its_function(self) -> None:
        self.assertIsNone(Words(RECORDING).rules().check("mov exec 2"))  # the first end
        self.assertIsNone(Words(ENDED).rules().check("mov exec 2"))  # the second end
        why = Words(READY).rules().check("mov exec 2")
        self.assertIn("read MOV_TASK state 2", why or "")
        ending = Words({camprim.MOV_STATE: 10, camprim.MOV_CONTEXT: camprim.MOV_ENDING})
        self.assertIsNotNone(ending.rules().check("mov exec 2"))  # movx3: a second end too early

    def test_nothing_but_peeks_while_the_card_is_written_and_2_s_after(self) -> None:
        cam = Words({**READY, camprim.MEDIA_WRITING: 1})
        rules = cam.rules()
        for line in ("mov exec 1", "app Get_CameraInfo 2", None):
            self.assertIn("reads 1", rules.check(line) or "", line)
        cam.words[camprim.MEDIA_WRITING] = 0
        cam.now += 1.0
        self.assertIn("cleared 1.00 s ago", rules.check("app Get_CameraInfo 2") or "")
        cam.now += 1.5
        self.assertIsNone(rules.check("app Get_CameraInfo 2"))
        self.assertIsNone(rules.check("mov exec 1"))

    def test_no_start_while_a_photo_is_pending(self) -> None:
        cam = Words(READY)
        rules = cam.rules()
        rules.sent(camstate.FULL_PRESS)
        cam.now += 1.0
        self.assertIn("a photo is pending", rules.check("mov exec 1") or "")
        self.assertIsNone(rules.check("app Get_CameraInfo 2"))  # other lines are not held for it
        cam.words[camprim.MEDIA_WRITING] = 1
        rules.observe(camprim.MEDIA_WRITING, struct.pack("<I", 1))  # a peek of the recipe's wait saw the save
        cam.words[camprim.MEDIA_WRITING] = 0
        cam.now += 2.5
        self.assertIsNone(rules.check("mov exec 1"))
        rules.sent(camstate.FULL_PRESS)
        cam.now += camstate.PHOTO_WAIT
        self.assertIsNone(rules.check("mov exec 1"))  # a photo whose save was never seen holds the start 5 s

    def test_no_photo_into_a_direct_recording(self) -> None:
        cam = Words(READY)
        rules = cam.rules()
        rules.sent("mov exec 1")
        cam.words.update(RECORDING)
        for line in ("ui key skey 257 0", "sdk api M06 0 1 0 2 3 11"):
            why = rules.check(line)
            self.assertIn("started with `mov exec 1` is running", why or "", line)
            self.assertIn("state 6", why or "")
        self.assertIsNone(rules.check("ui key skey 256 0"))  # a half press focuses only
        cam.words.update(READY)  # the recipe ended it first
        self.assertIsNone(rules.check("ui key skey 257 0"))
        cam.words.update(RECORDING)
        self.assertIsNone(rules.check("ui key skey 257 0"))  # a recording started by the button afterwards

    def test_a_photo_into_a_button_recording_is_allowed(self) -> None:
        rules = Words(RECORDING).rules()
        self.assertIsNone(rules.check("ui key skey 257 0"))

    def test_a_link_without_peek(self) -> None:
        cam = Words(READY)
        cam.fail = True
        rules = cam.rules()
        self.assertIn("cannot be read", rules.check("mov exec 1") or "")
        self.assertIsNone(rules.check("app Get_CameraInfo 2"))

    def test_the_power_off_line_is_never_sent(self) -> None:
        self.assertEqual(camshell.Guard(ALLOW).check("sdk api A02 1 3"), "on the never-send list")


class LinkTests(unittest.TestCase):
    def camera(self, words: dict[int, int]) -> tuple[FakeCamera, camlink.PtpTransport]:
        camera = FakeCamera(lambda: 0, {})
        camera.words.update(words)
        return camera, storage(camera)

    def test_every_path_to_the_shell_is_checked_and_sends_nothing(self) -> None:
        camera, link = self.camera(RECORDING)
        with self.assertRaises(PermissionError) as caught:
            link.shell("mov exec 1")
        self.assertIn("needs MOV_TASK state 2", str(caught.exception))
        with self.assertRaises(PermissionError):
            link.shell_session.run("mov exec 1")  # the path of `camera run` and `camera snapshot`
        self.assertEqual([code for code, _ in camera.requests if code == camshell.SHELL], [])

    def test_a_camera_run_script_reports_the_refusal(self) -> None:
        camera, link = self.camera(RECORDING)
        said: list[str] = []
        steps = camshell.parse_script("send mov exec 1\n")
        status = camshell.run_script(steps, camshell.Guard(ALLOW), link.shell_session.run, said.append)
        self.assertEqual(status, camshell.REFUSED)
        self.assertTrue(any("REFUSED" in line and "state 2" in line for line in said), said)

    def test_no_live_or_read_while_the_card_is_written(self) -> None:
        camera, link = self.camera({camprim.MEDIA_WRITING: 1})
        sent = len(camera.requests)
        for call in (lambda: link.live(camlink.END_SESSION), lambda: link.read(0x1004, [])):
            with self.assertRaises(PermissionError) as caught:
                call()
            self.assertIn("0xA02B0D08 reads 1", str(caught.exception))
        self.assertEqual([code for code, _ in camera.requests[sent:] if code != camlink.PEEK], [])

    def test_the_link_refuses_a_photo_into_its_direct_recording(self) -> None:
        camera, link = self.camera(READY)
        link.shell("mov exec 1")
        camera.words.update(RECORDING)
        sent = len([code for code, _ in camera.requests if code == camshell.SHELL])
        with self.assertRaises(PermissionError) as caught:
            link.shell("ui key skey 257 0")
        self.assertIn("a recording started with `mov exec 1` is running", str(caught.exception))
        self.assertEqual(len([code for code, _ in camera.requests if code == camshell.SHELL]), sent)

    def test_an_allowed_line_goes_through(self) -> None:
        camera, link = self.camera(READY)
        link.shell("mov exec 1")
        self.assertIn(camshell.SHELL, [code for code, _ in camera.requests])


if __name__ == "__main__":
    unittest.main()
