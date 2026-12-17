"""``epm2mod camera label``: the running firmware's build label, read by peek over USB mode MTP."""

from __future__ import annotations

import contextlib
import io
import unittest
from pathlib import Path
from unittest import mock

from epm2mod import cammovie, cli, macptp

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
        with mock.patch.object(macptp, "open_mtp", lambda allow: link), contextlib.redirect_stdout(out):
            status = cli.main(["--project", str(ROOT), "camera", "label"])
        return status, out.getvalue().strip()

    def test_prints_the_label_and_only_peeks(self) -> None:
        link = Link("2027.02.15".encode("utf-16-le"))
        self.assertEqual(self.run_cli(link), (0, "2027.02.15"))
        self.assertEqual(link.peeks, [(cammovie.LABEL, cammovie.LABEL_BYTES)])
        self.assertTrue(link.closed)

    def test_olympus_firmware_has_none(self) -> None:
        self.assertEqual(self.run_cli(Link(b"\xff" * 20)), (0, "none"))


if __name__ == "__main__":
    unittest.main()
