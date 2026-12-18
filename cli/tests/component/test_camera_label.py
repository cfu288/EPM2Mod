"""``epm2mod camera label`` and ``camera battery`` over USB mode MTP, on any system (``camlink.connect``)."""

from __future__ import annotations

import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakecam import FakeCamera  # noqa: E402

from epm2mod import cammovie, camlink, cli  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]


class Link:
    """A link that answers peek with ``memory`` at the label's address, and records that it was closed."""

    def __init__(self, memory: bytes) -> None:
        self.memory, self.peeks, self.closed = memory, [], False

    def peek(self, address: int, length: int) -> bytes:
        self.peeks.append((address, length))
        return self.memory[:length]

    def close(self) -> None:
        self.closed = True


class CameraLabel(unittest.TestCase):
    def run_cli(self, link: Link) -> tuple[int, str]:
        out = io.StringIO()
        modes: list[str] = []

        def connect(_allow: object, mode: str) -> Link:
            modes.append(mode)
            return link

        with mock.patch.object(camlink, "connect", connect), contextlib.redirect_stdout(out):
            status = cli.main(["--project", str(ROOT), "camera", "label"])
        self.assertEqual(modes, ["mtp"])
        return status, out.getvalue().strip()

    def test_prints_the_label_and_only_peeks(self) -> None:
        link = Link("2027.02.15".encode("utf-16-le"))
        self.assertEqual(self.run_cli(link), (0, "2027.02.15"))
        self.assertEqual(link.peeks, [(cammovie.LABEL, cammovie.LABEL_BYTES)])
        self.assertTrue(link.closed)

    def test_olympus_firmware_has_none(self) -> None:
        self.assertEqual(self.run_cli(Link(b"\xff" * 20)), (0, "none"))


class CameraBattery(unittest.TestCase):
    def test_reads_the_battery_over_mtp(self) -> None:
        camera = FakeCamera()
        camera.usb = "mtp"
        out = io.StringIO()
        with mock.patch.object(
            camlink, "connect", lambda _allow, mode: camera.open(mode)
        ), contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            status = cli.main(["--project", str(ROOT), "camera", "battery"])
        self.assertEqual(status, 0)
        self.assertEqual(out.getvalue().strip(), "level 100 %, vbat16 0x2DF, vbat8 0xB7")


class LinuxMtp(unittest.TestCase):
    def test_mtp_on_linux_takes_the_usb_interface_without_the_mac_helper(self) -> None:
        opened: list[bool] = []

        def open_camera(mtp: bool) -> tuple[object, object]:
            opened.append(mtp)
            return mock.Mock(), lambda: None

        with mock.patch.object(sys, "platform", "linux"), mock.patch.object(
            camlink.camshell, "open_camera", open_camera
        ):
            link = camlink.connect(mock.Mock(), "mtp")
        self.assertEqual(opened, [True])
        self.assertIsNotNone(link)


if __name__ == "__main__":
    unittest.main()
