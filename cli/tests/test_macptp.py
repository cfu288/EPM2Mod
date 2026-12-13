"""Tests of the macOS MTP link (``epm2mod.macptp``) against a stand-in helper (fake_ptp_helper.py), on any system.

    uv run python -m unittest discover -s cli/tests
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import ROOT  # noqa: E402

from epm2mod import camlink, camlive, camshell, camtether, macptp  # noqa: E402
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

    def test_the_look_pack_is_written_into_the_root_and_replaces_the_old_one(self) -> None:
        link, proc = helper()
        first = camlink.put_file(link, "EPM2LOOK.BIN", b"L" * 100)
        second = camlink.put_file(link, "EPM2LOOK.BIN", b"K" * 20528)
        files = camlink.card_files(link)["files"]
        self.assertEqual(camlink.find_file(link, "EPM2LOOK.BIN"), second)
        link.close()
        self.assertNotEqual(first, second)
        self.assertEqual(files["EPM2LOOK.BIN"], 20528)
        log = proc.stderr.read().decode() if proc.stderr else ""
        self.assertIn(f"100b [{first}]", log)

    def test_the_test_raw_goes_into_a_picture_folder_and_not_into_the_root(self) -> None:
        link, _ = helper()
        folder = camlink.picture_folder(link)
        handle = camlink.put_file(link, camlink.CHECK_RAW, b"R" * 1000, folder)
        self.assertEqual(camlink.find_file(link, camlink.CHECK_RAW, folder), handle)
        with self.assertRaises(PermissionError):
            camlink.put_file(link, camlink.CHECK_RAW, b"R" * 1000)  # the card's root
        with self.assertRaises(PermissionError):
            camlink.put_file(link, camlink.LOOK_PACK, b"L" * 10, folder)  # the look pack belongs in the root
        link.close()

    def test_writes_outside_the_writable_files_send_nothing(self) -> None:
        link, proc = helper()
        session = link.live_session
        refused: list[Callable[[], object]] = [
            lambda: camlink.put_file(link, "OTHER.BIN", b"x"),  # another name
            lambda: camlink.put_file(link, "EPM2LOOK.BIN", b"x" * 0x10001),  # too big
            lambda: link.write(camlink.SEND_OBJECT_INFO, [0x10001, 2], camlink._dataset("EPM2LOOK.BIN", 9)),  # a folder
            lambda: link.write(camlink.SEND_OBJECT_INFO, [0x10001, camlink.ROOT_FOLDER], camlink._dataset("A.JPG", 9)),
            lambda: link.write(camlink.SEND_OBJECT, [], b"x"),  # no SendObjectInfo before
        ]
        for write in refused:
            with self.assertRaises(PermissionError):
                write()
        self.assertIsNone(session.pending)
        link.close()
        log = proc.stderr.read().decode() if proc.stderr else ""
        self.assertNotIn("100c", log)
        self.assertNotIn("100d", log)

    def test_the_controls_over_mtp(self) -> None:
        link, _ = helper()
        controls = camlive.Controls(link, ALLOW, wait=lambda s: None)
        self.assertEqual(controls.focus()["lines"], list(camlive.HALF))
        link.close()

    def test_a_photo_found_by_its_event_when_the_object_list_stays(self) -> None:
        link, proc = helper()
        heard: list[str] = []
        watcher = camtether.Watcher(link, heard.append)
        self.assertEqual(watcher.poll(), [])  # the card as it is: nothing new
        link.shell("ui key skey 257 1")
        self.assertEqual(watcher.poll(), [camtether.Photo(1, 5, "P3.JPG", 3000, "event")])
        photo, data = watcher.fetch(1)
        link.close()
        self.assertEqual((data[:2], data[-2:], len(data)), (b"\xff\xd8", b"\xff\xd9", 3000))
        self.assertEqual(heard, ["PTP event 0x4002 ['0x5']"])
        sent = proc.stderr.read().decode() if proc.stderr else ""
        self.assertIn("101b [5, 2048, 1048576]", sent)  # in pieces, the helper sends 1024 bytes at a time

    def test_a_helper_from_before_tethering_is_not_asked_for_events(self) -> None:
        link, proc = helper("old")
        self.assertEqual(link.events(), (b"", []))
        link.close()
        sent = proc.stderr.read().decode() if proc.stderr else ""
        self.assertNotIn("0000 []", sent)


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

    def test_the_shipped_helper_is_copied_and_swiftc_is_for_developers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp, "EPM2Mod")
            shipped = Path(tmp, "ptp_helper")
            shipped.write_bytes(b"universal")
            built: list[list[str]] = []

            def run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                built.append(argv)
                Path(argv[-1]).write_bytes(b"compiled")
                return subprocess.CompletedProcess(argv, 0, "", "")

            with mock.patch.multiple(macptp, HOME=home, HELPER=home / "ptp_helper", SHIPPED=shipped), \
                    mock.patch.object(macptp, "blocked", lambda path: False), \
                    mock.patch.object(subprocess, "run", run):
                self.assertEqual(macptp.helper_binary(rebuild=True).read_bytes(), b"universal")
                self.assertTrue(os.access(home / "ptp_helper", os.X_OK))
                self.assertEqual(built, [])  # no swiftc
                with mock.patch.object(macptp, "blocked", lambda path: True):  # quarantined, not notarized
                    self.assertEqual(macptp.helper_binary(rebuild=True).read_bytes(), b"compiled")
                self.assertEqual(built[0][0], "swiftc")
                shipped.unlink()
                built.clear()
                macptp.helper_binary(rebuild=True)
                self.assertEqual(built[0][0], "swiftc")  # a checkout: the developer path

    def test_install_over_a_loaded_agent_waits_until_it_is_gone(self) -> None:
        # a fake launchctl: bootout takes two more prints to let go, and bootstrap fails with 5 while it holds on
        fake = """#!/bin/sh
state="$FAKE_STATE"
case "$1" in
  print) n=$(cat "$state"); [ "$n" = gone ] && exit 113; [ "$n" -gt 0 ] && echo $((n - 1)) > "$state"
         [ "$n" = 1 ] && echo gone > "$state"; exit 0 ;;
  bootout) [ "$(cat "$state")" = gone ] && exit 3; echo 2 > "$state"; echo bootout >> "$state.log" ;;
  bootstrap) [ "$(cat "$state")" = gone ] || { echo "Bootstrap failed: 5: Input/output error" >&2; exit 5; }
             echo 0 > "$state"; echo bootstrap >> "$state.log" ;;
esac
"""
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir, home = Path(tmp, "bin"), Path(tmp, "EPM2Mod")
            bin_dir.mkdir()
            (bin_dir / "launchctl").write_text(fake)
            (bin_dir / "launchctl").chmod(0o755)
            state = Path(tmp, "state")
            state.write_text("0\n")  # loaded and running
            env = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_STATE": str(state)}
            with mock.patch.dict(os.environ, env), mock.patch.object(sys, "platform", "darwin"), \
                    mock.patch.multiple(macptp, HOME=home, PLIST=Path(tmp, "agent.plist")), \
                    mock.patch.object(macptp, "helper_binary", lambda rebuild=False: home / "ptp_helper"), \
                    mock.patch.object(time, "sleep", lambda s: None):
                for _ in range(2):  # twice: the second install finds the agent of the first loaded
                    done = macptp.agent_install()
            self.assertIn(f"loaded {macptp.LABEL}", done[-1])
            self.assertEqual(Path(tmp, "state.log").read_text().split(), ["bootout", "bootstrap"] * 2)

    def test_the_agent_plist(self) -> None:
        text = macptp.PLIST_TEXT.format(label=macptp.LABEL, binary="/x/ptp_helper", socket="/x/s.sock", log="/x/l")
        self.assertIn("<string>serve</string>", text)
        self.assertIn("Aqua", text)  # the login session, where ImageCaptureCore sees cameras


if __name__ == "__main__":
    unittest.main()
