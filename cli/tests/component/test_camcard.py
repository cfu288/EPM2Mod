"""Tests of the card file writes over MTP (``camcard``) with a fake camera that answers 0x948B as cardw.s does."""

from __future__ import annotations

import json
import re
import unittest

from epm2mod import camcard as C
from epm2mod.errors import UnavailableError

from support import ROOT

#: cardw.s's allow-list, as the camera matches it: '#' a digit, '?' a character other than '\' and 0.
ALLOW = [
    r"C:\\DCOLYMP\\E1019999\.BIN",
    r"C:\\EPM2LOOK\.BIN",
    r"C:\\EPM2CMD\.BIN",
    r"C:\\DCIM\\\d{3}[^\\]{5}\\LUTC9999\.ORF",
]


class CardCamera:
    """0x948B cardwrite as cardw.s answers it: open (an allow-list path), data, close; a card of ``room`` bytes."""

    def __init__(self, room: int = 10**9) -> None:
        self.card: dict[str, bytes] = {}
        self.open: str | None = None
        self.buf = b""
        self.room = room
        self.sent: list[tuple[int, int]] = []

    def request(self, code, params, send=None, receive=False, limit=0):  # noqa: ANN001, ANN201 (a PtpLink)
        assert code == C.CARD_WRITE and len(params) == 1 and send is not None
        mode = params[0]
        self.sent.append((mode, len(send)))
        if mode == C.OPEN:
            path = send[:63].decode("ascii")
            entry = next((k for k, rx in enumerate(ALLOW) if re.fullmatch(rx, path)), None)
            if entry is None:
                return C.BAD_PARAMETER, [], b""
            self.card.pop(path, None)
            self.open, self.buf = path, b""
            return C.OK, [entry], b""
        if mode == C.REMOVE:
            path = send.decode("ascii")
            if not any(re.fullmatch(rx, path) for rx in ALLOW):
                return C.BAD_PARAMETER, [], b""
            self.card.pop(path, None)  # fileif_remove answers 0 for a missing file too (lab)
            return C.OK, [0], b""
        if not send:  # the Mac helper sends no data phase for empty data: the camera waits for one (camera 2026-12-23)
            raise UnavailableError("the camera did not answer within 15 s")
        if self.open is None or mode not in (C.DATA, C.CLOSE):
            return C.BAD_PARAMETER, [], b""
        if mode == C.DATA:
            take = send[: max(0, self.room - len(self.buf))]
            self.buf += take
            if len(take) < len(send):  # a short write: the camera closes the file
                self.card[self.open], self.open = self.buf, None
                return C.GENERAL_ERROR, [], b""
            return C.OK, [len(self.buf)], b""
        self.card[self.open], self.open = self.buf, None
        return C.OK, [len(self.buf)], b""


class WriteFile(unittest.TestCase):
    def test_a_file_arrives_in_pieces(self) -> None:
        cam, data = CardCamera(), bytes(range(256)) * 1000
        C.write_file(cam, "DCOLYMP/E1019999.BIN", data, piece=0x8000)
        self.assertEqual(cam.card[r"C:\DCOLYMP\E1019999.BIN"], data)
        self.assertEqual([m for m, _ in cam.sent], [1] + [2] * 8 + [3])

    def test_each_path_of_the_list(self) -> None:
        for name in ("EPM2LOOK.BIN", "EPM2CMD.BIN", "DCOLYMP/E1019999.BIN", "DCIM/100OLYMP/LUTC9999.ORF"):
            cam = CardCamera()
            C.write_file(cam, name, b"x" * 10)
            self.assertEqual(list(cam.card.values()), [b"x" * 10], name)

    def test_a_path_off_the_list_is_not_sent(self) -> None:
        for name in ("EVIL.BIN", "DCIM/100OLYMP/P1010001.JPG", "DCIM/10OLYMPX/LUTC9999.ORF", "DCIM/../EPM2LOOK.BIN", "EPM2LOOK.BIN/X"):
            cam = CardCamera()
            with self.assertRaises(C.CardWriteError):
                C.write_file(cam, name, b"x")
            self.assertEqual(cam.sent, [], name)

    def test_a_full_card_is_an_error_named_for_the_user(self) -> None:
        cam = CardCamera(room=100)
        with self.assertRaisesRegex(C.CardWriteError, "missing, locked or full"):
            C.write_file(cam, "EPM2LOOK.BIN", b"y" * 300, piece=64)

    def test_remove_takes_only_listed_paths(self) -> None:
        cam = CardCamera()
        C.write_file(cam, "EPM2LOOK.BIN", b"pack")
        self.assertTrue(C.remove(cam, "EPM2LOOK.BIN"))
        self.assertEqual(cam.card, {})
        self.assertTrue(C.remove(cam, "EPM2LOOK.BIN"))  # no such file: still none
        with self.assertRaises(C.CardWriteError):
            C.remove(cam, "DCIM/100OLYMP/P1010001.JPG")
        self.assertNotIn((C.REMOVE, len(b"C:\\DCIM\\100OLYMP\\P1010001.JPG")), cam.sent)

    def test_the_host_and_camera_lists_agree(self) -> None:
        source = (ROOT / "gen" / "usb-card-write" / "cardw.s").read_text()
        block = source[source.index("allow:"):source.index("dcolymp:")]
        camera = [p.replace("\\\\", "\\") for p in re.findall(r'\.asciz\s+"([^"]+)"', block)]
        host = [C.camera_path(n) for n in ("DCOLYMP/E1019999.BIN", "EPM2LOOK.BIN", "EPM2CMD.BIN")]
        self.assertEqual(camera[:3], host)
        self.assertEqual(camera[3], r"C:\DCIM\###?????\LUTC9999.ORF")

    def test_labels_match_the_builds(self) -> None:
        """Every build with usb-card-write is in LABELS under its own label, and no other build is."""
        builds = {}
        for path in sorted((ROOT / "data" / "builds").glob("*.json")):
            doc = json.loads(path.read_text())
            if any(
                re.search(r"/usb-card-write(-\d+)?\.json$", s) for s in doc.get("specs", [])
            ):
                builds[doc["label"]] = path.stem
        self.assertEqual(builds, C.LABELS)


if __name__ == "__main__":
    unittest.main()


class InstallOverUsb(unittest.TestCase):
    """``install --camera`` and ``script stage --camera`` write their files through the camera, on webcam-9 only."""

    def run_with(self, label: str) -> CardCamera:
        import contextlib
        import threading
        from types import SimpleNamespace
        from unittest import mock

        from epm2mod import cammovie, camconnect, cli

        cam = CardCamera()
        text = label.encode("utf-16-le")
        link = SimpleNamespace(
            wrap=cam, lock=threading.Lock(), peek=lambda a, n: text if a == cammovie.LABEL else bytes(n)
        )
        with mock.patch.object(camconnect, "connected", lambda data: contextlib.nullcontext(link)):
            cli._write_over_usb(SimpleNamespace(locator=None), [("DCOLYMP/E1019999.BIN", b"F" * 70000)])
        return cam

    def test_webcam_9_takes_the_firmware_file(self) -> None:
        cam = self.run_with("2027.02.26")
        self.assertEqual(cam.card[r"C:\DCOLYMP\E1019999.BIN"], b"F" * 70000)

    def test_an_older_build_gets_nothing(self) -> None:

        with self.assertRaisesRegex(UnavailableError, "2027.02.26 or later"):
            self.run_with("2027.02.25")
