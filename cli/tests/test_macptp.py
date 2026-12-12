"""Tests of the macOS MTP link (``epm2mod.macptp``) against a stand-in helper (fake_ptp_helper.py), on any system.

    uv run python -m unittest discover -s cli/tests
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import ROOT  # noqa: E402

from epm2mod import camlink, camlive, camshell, macptp  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402

ALLOW = camshell.AllowList.load(json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8")))
FAKE = str(Path(__file__).with_name("fake_ptp_helper.py"))


def helper(*argv: str) -> tuple[camlink.PtpTransport, subprocess.Popen[bytes]]:
    """A transport over the stand-in helper."""
    proc = subprocess.Popen(
        [sys.executable, FAKE, *argv], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    assert proc.stdin is not None and proc.stdout is not None
    stdin = proc.stdin

    def close() -> None:
        stdin.close()
        proc.wait(10)

    return macptp.over(proc.stdout, stdin, close, ALLOW), proc


class MtpTests(unittest.TestCase):
    def test_peek_live_ops_and_shell_through_the_helper(self) -> None:
        link, proc = helper()
        self.assertEqual(link.peek(0xBE421020, 4), bytes.fromhex("78563412"))
        self.assertTrue(link.has_op(camlink.LIVE))  # read from the op list, not from GetDeviceInfo
        self.assertFalse(link.has_op(0x9488))
        self.assertEqual(link.live(1 | camlink.WRITES_OFF), camlink.OK)
        self.assertIn("Level : 00000064", link.shell("pwr level"))
        with self.assertRaises(PermissionError):
            link.shell("pwr off")  # the guard of the Storage path: nothing sent
        with self.assertRaises(PermissionError):
            link.peek(0x7E421020, 4)  # cached view: refused before the helper
        link.close()
        sent = proc.stderr.read().decode() if proc.stderr else ""
        self.assertNotIn("pwr off", sent)
        self.assertNotIn("1002", sent.split())  # ImageCaptureCore opens the session, not us

    def test_start_sentences(self) -> None:
        with self.assertRaises(camlink.StartError) as caught:
            helper("fail", "no Olympus camera in USB mode MTP: connect it")
        self.assertIn("USB mode MTP", str(caught.exception))

    def test_a_helper_that_stops(self) -> None:
        link, proc = helper()
        proc.kill()
        proc.wait()
        with self.assertRaises(UnavailableError):
            link.peek(0xBE421020, 4)

    def test_the_card_through_ptp(self) -> None:
        link, _ = helper()
        listing = camlink.card_files(link)
        link.close()
        self.assertEqual(listing["files"], {"DCIM/100OLYMP/P1.JPG": 5000, "DCIM/100OLYMP/P2.MOV": 0})
        self.assertEqual(listing["free"], 1 << 30)

    def test_the_controls_over_mtp(self) -> None:
        link, _ = helper()
        controls = camlive.Controls(link, ALLOW, wait=lambda s: None)
        self.assertEqual(controls.focus()["lines"], list(camlive.HALF))
        link.close()


class ChoiceTests(unittest.TestCase):
    def test_the_usb_product_picks_the_link(self) -> None:
        for product, platform, want in [
            (camlink.MTP_PRODUCT, "linux", "mtp"),
            (camlink.STORAGE_PRODUCT, "linux", "storage"),
            (None, "darwin", "mtp"),
            (None, "linux", "storage"),
        ]:
            with self.subTest(product=product, platform=platform), mock.patch.object(
                camlink, "usb_product", lambda: product
            ), mock.patch.object(sys, "platform", platform), mock.patch.object(
                macptp, "open_mtp", lambda allow: "mtp"
            ), mock.patch.object(
                camlink, "open_storage", lambda allow: "storage"
            ):
                self.assertEqual(camlink.open_link(ALLOW), want)
        with mock.patch.object(camlink, "open_storage", lambda allow: "storage"):
            self.assertEqual(camlink.open_link(ALLOW, "storage"), "storage")

    def test_not_macos(self) -> None:
        with mock.patch.object(sys, "platform", "linux"), self.assertRaises(camlink.StartError):
            macptp.open_mtp(ALLOW)

    def test_the_agent_plist(self) -> None:
        text = macptp.PLIST_TEXT.format(label=macptp.LABEL, binary="/x/ptp_helper", socket="/x/s.sock", log="/x/l")
        self.assertIn("<string>serve</string>", text)
        self.assertIn("Aqua", text)  # the login session, where ImageCaptureCore sees cameras


if __name__ == "__main__":
    unittest.main()
