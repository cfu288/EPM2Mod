"""Tests of the camera layers 0 to 2 (camlink, macptp, camprim, camrecipes) against made-up cameras.

    uv run python -m unittest discover -s cli/tests
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fakecam import FakeCamera  # noqa: E402
from support import ROOT  # noqa: E402

from epm2mod import camlink, camprim, camrecipes, camshell, macptp  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402

ALLOW = camshell.AllowList.load(json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8")))
FAKE = str(Path(__file__).with_name("fake_ptp_helper.py"))


def helper(*argv: str) -> tuple[camlink.PtpTransport, subprocess.Popen[bytes]]:
    """A transport over the stand-in helper process."""
    proc = subprocess.Popen(
        [sys.executable, FAKE, *argv], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    assert proc.stdin is not None and proc.stdout is not None
    stdin = proc.stdin

    def close() -> None:
        stdin.close()
        proc.wait(10)

    return macptp.over(proc.stdout, stdin, close, ALLOW), proc


class Sent:
    """A wrap that records each request and answers 0x2001."""

    def __init__(self) -> None:
        self.sent: list[int] = []

    def request(
        self, code: int, params: object, send: bytes | None = None, receive: bool = False, limit: int = 0
    ) -> tuple[int, list[int], bytes]:
        self.sent.append(code)
        return camlink.OK, [], b""


class OpCheck(unittest.TestCase):
    """``LiveSession`` sends only its ops, with their parameters (R13 of the tether design)."""

    def test_refusals_send_nothing(self) -> None:
        wrap = Sent()
        session = camlink.LiveSession(wrap)
        for code, params in [
            (camlink.PEEK, [0x7E421020, 4]),  # cached view
            (camlink.PEEK, [0xA0000001, 4]),  # odd
            (camlink.PEEK, [0xA0000000, camlink.PEEK_MAX + 2]),
            (camlink.LIVE, [7]),
            (0x100B, [3]),  # DeleteObject
            (0x100C, []),  # SendObjectInfo
            (0x1007, [1, 0]),  # a parameter short
        ]:
            with self.subTest(code=hex(code), params=params), self.assertRaises(PermissionError):
                session.request(code, params)
        self.assertEqual(wrap.sent, [])

    def test_read_ops_and_objsync_pass(self) -> None:
        wrap = Sent()
        session = camlink.LiveSession(wrap)
        session.request(camlink.OBJSYNC, [])
        session.request(0x101B, [3, 0, camprim.CHUNK])
        self.assertEqual(wrap.sent, [camlink.OBJSYNC, 0x101B])

    def test_events_parse(self) -> None:
        raw = bytes.fromhex("1000000004000240ffffffff05000000") + b"\x01"  # one event (transaction id, handle 5), a stray byte
        self.assertEqual(camlink.parse_events(raw), [(0x4002, [5])])


class Helper(unittest.TestCase):
    """The macOS link's frames, over the stand-in helper."""

    def test_peek_live_shell_and_events(self) -> None:
        link, proc = helper()
        self.assertEqual(camprim.peek_u16(link, 0xBE421020), 0x5678)
        self.assertEqual(camprim.live(link, 1), camlink.OK)
        self.assertIn("Level : 00000064", link.shell("pwr level"))
        with self.assertRaises(PermissionError):
            link.shell("pwr off")
        camprim.ui_key(link, camprim.Key.SHUTTER_FULL, 1)  # the stand-in adds P3.JPG and an ObjectAdded
        self.assertEqual(camprim.added_handles(link), [5])
        self.assertEqual(camprim.object_info(link, 5), camprim.ObjectInfo("P3.JPG", 3000, False))
        link.close()
        sent = proc.stderr.read().decode() if proc.stderr else ""
        self.assertNotIn("pwr off", sent)
        self.assertIn("9487 [512]", sent)  # close ended our session

    def test_product_and_one_session_end(self) -> None:
        link, proc = helper()
        self.assertEqual(link.product, 303)
        camprim.live(link, 1)
        camprim.live(link, camlink.END_SESSION)
        link.close()  # the session already ended: close sends no second end
        sent = proc.stderr.read().decode() if proc.stderr else ""
        self.assertEqual(sent.count("9487 [512]"), 1)

    def test_a_helper_without_events(self) -> None:
        link, _ = helper("old")
        self.assertEqual(link.events(), b"")
        link.close()

    def test_failure_sentence(self) -> None:
        with self.assertRaises(camlink.StartError) as caught:
            helper("fail", "no Olympus camera in USB mode MTP: connect it")
        self.assertIn("USB mode MTP", str(caught.exception))

    def test_a_helper_that_stops(self) -> None:
        link, proc = helper()
        proc.kill()
        proc.wait()
        with self.assertRaises(UnavailableError):
            camprim.gui_state(link)


def cam_for(camera: FakeCamera) -> tuple[camrecipes.Cam, list[float]]:
    """A recipe context with a made-up clock that each wait moves."""
    now = [0.0]

    def wait(s: float) -> None:
        now[0] += s

    return camrecipes.Cam(camera.link(), say=lambda _: None, wait=wait, clock=lambda: now[0]), now


class Recipes(unittest.TestCase):
    """The layer 2 rules."""

    def test_idle_needs_two_zero_reads(self) -> None:
        camera = FakeCamera(writing_reads=3)
        cam, _ = cam_for(camera)
        camera.shoot()
        self.assertTrue(camrecipes.wait_card_idle(cam))
        flags = [e[1] for e in cam.link.log if e[0] == "flag"]  # type: ignore[attr-defined]
        self.assertEqual(flags, [1, 1, 1, 0, 0])

    def test_idle_times_out(self) -> None:
        camera = FakeCamera(writing_reads=10_000)
        cam, now = cam_for(camera)
        camera.shoot()
        self.assertFalse(camrecipes.wait_card_idle(cam, timeout=1.0))
        self.assertGreaterEqual(now[0], 1.0)

    def test_photo_needs_live_view(self) -> None:
        camera = FakeCamera()
        camera.gui = 0x6003  # the USB screen
        cam, _ = cam_for(camera)
        with self.assertRaises(camrecipes.NotInLiveView):
            camrecipes.take_photo(cam)
        self.assertFalse([e for e in cam.link.log if e[0] == "shell"])  # type: ignore[attr-defined]

    def test_photo_sends_the_four_levels(self) -> None:
        camera = FakeCamera()
        cam, _ = cam_for(camera)
        camrecipes.take_photo(cam)
        lines = [e[1] for e in cam.link.log if e[0] == "shell"]  # type: ignore[attr-defined]
        self.assertEqual(lines, ["ui key skey 256 0", "ui key skey 257 0", "ui key skey 257 1", "ui key skey 256 1"])
        self.assertEqual(len(camera.pending), 2)


if __name__ == "__main__":
    unittest.main()
