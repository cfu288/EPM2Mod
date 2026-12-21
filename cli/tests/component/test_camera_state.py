"""``epm2mod camera state`` and ``camera wait usb``: the camera's USB mode, label, screen and battery, read by peek."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakecam import FakeCamera  # noqa: E402

from epm2mod import camconnect, camlink, cammovie, camshell, cli  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]


def camera_with(label: bytes, usb: str = "mtp") -> FakeCamera:
    """A made-up camera in USB mode ``usb`` whose firmware label reads ``label``."""
    camera = FakeCamera()
    camera.usb = usb
    camera.gui = 0x5100
    camera.memory[cammovie.LABEL] = label
    return camera


class CameraState(unittest.TestCase):
    def run_cli(self, camera: FakeCamera, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        products = [{"mtp": camshell.MTP_PID, "storage": camshell.PID}[camera.usb]]
        with mock.patch.object(
            camlink, "connect", lambda allow, mode, restart=True: camera.open(mode)
        ), mock.patch.object(
            camconnect, "usb_products", lambda: products
        ), contextlib.redirect_stdout(
            out
        ), contextlib.redirect_stderr(
            io.StringIO()
        ):
            status = cli.main(["--project", str(ROOT), "camera", "state", *argv])
        return status, out.getvalue()

    def test_reads_the_label_screen_and_battery_and_only_peeks(self) -> None:
        camera = camera_with("2027.02.15".encode("utf-16-le"))
        status, out = self.run_cli(camera)
        self.assertEqual(status, 0)
        self.assertIn("usb: mtp", out)
        self.assertIn("label: 2027.02.15", out)
        self.assertIn("webcam-7-pin-hole-wb", out)
        self.assertIn("gui: 0x5100", out)
        self.assertIn("battery: 100 %", out)
        link = camera.connected
        assert link is not None
        self.assertTrue(link.closed)
        self.assertFalse([e for e in link.log if e[0] in ("shell", "live", "read")])

    def test_json(self) -> None:
        status, out = self.run_cli(
            camera_with("2027.02.15".encode("utf-16-le")), "--json"
        )
        doc = json.loads(out)
        self.assertEqual((status, doc["label"], doc["usb"]), (0, "2027.02.15", "mtp"))
        self.assertIn("webcam-7-pin-hole-wb", doc["builds"])

    def test_expect_build_passes_on_its_label(self) -> None:
        camera = camera_with("2027.02.15".encode("utf-16-le"))
        self.assertEqual(
            self.run_cli(camera, "--expect-build", "webcam-7-pin-hole-wb")[0], 0
        )

    def test_expect_build_fails_on_another_label(self) -> None:
        camera = camera_with("2027.02.09".encode("utf-16-le"))
        self.assertEqual(
            self.run_cli(camera, "--expect-build", "webcam-7-pin-hole-wb")[0],
            cli.DIFFERS,
        )

    def test_olympus_firmware_has_no_label(self) -> None:
        status, out = self.run_cli(camera_with(b"\xff" * 20))
        self.assertEqual(status, 0)
        self.assertIn("label: none", out)

    def test_storage_opens_nothing_and_cannot_prove_a_build(self) -> None:
        camera = camera_with(b"", usb="storage")
        status, out = self.run_cli(camera, "--expect-build", "webcam-7-pin-hole-wb")
        self.assertEqual(status, cli.DIFFERS)
        self.assertIn("usb: storage", out)
        self.assertIsNone(camera.connected)


class WaitUsb(unittest.TestCase):
    def setUp(self) -> None:
        self.now = [0.0]

    def wait(self, seconds: float) -> None:
        self.now[0] += seconds

    def test_waits_until_the_mode_shows(self) -> None:
        seen = iter([[], [camshell.PID], [], [camshell.MTP_PID]])
        got = camconnect.wait_usb(
            "mtp", 10, lambda: next(seen), self.wait, lambda: self.now[0]
        )
        self.assertEqual((got, self.now[0]), ("mtp", 1.5))

    def test_any_and_none(self) -> None:
        clock = lambda: self.now[0]  # noqa: E731
        self.assertEqual(
            camconnect.wait_usb("any", 1, lambda: [camshell.PID], self.wait, clock),
            "storage",
        )
        self.assertEqual(
            camconnect.wait_usb("none", 1, lambda: [], self.wait, clock), "none"
        )

    def test_a_timeout_names_the_mode_seen(self) -> None:
        with pytest.raises(UnavailableError, match="within 2 s: it is storage"):
            camconnect.wait_usb(
                "mtp", 2, lambda: [camshell.PID], self.wait, lambda: self.now[0]
            )

    def test_the_command(self) -> None:
        out = io.StringIO()
        with mock.patch.object(
            camconnect, "usb_products", lambda: [camshell.MTP_PID]
        ), contextlib.redirect_stdout(out):
            status = cli.main(
                ["--project", str(ROOT), "camera", "wait", "usb", "--mode", "mtp"]
            )
        self.assertEqual((status, out.getvalue().strip()), (0, "mtp"))


if __name__ == "__main__":
    unittest.main()
