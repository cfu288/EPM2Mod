"""Layer 1 against the allow-list: one primitive per allowed line, each sending only what the allow-list allows."""

from __future__ import annotations

import json
import re
import unittest
from collections.abc import Sequence

import fakecam
from support import ROOT

from epm2mod import camprim, camshell

DATA = json.loads((ROOT / "data" / "cam" / "allow.json").read_text())


class Link:
    """A link that records what it is asked to send."""

    def __init__(self) -> None:
        """Nothing sent yet."""
        self.guard = camshell.Guard(camshell.AllowList.load(DATA))
        self.sent: list[object] = []

    def shell(self, line: str) -> str:
        """Record the line; answer like a settings read."""
        self.sent.append(line)
        return "value:0"

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        """Record the operation."""
        self.sent.append((code, list(params)))
        return 0x2001, b""


class Coverage(unittest.TestCase):
    """Every allowed entry has exactly one primitive, and each primitive sends its own entry."""

    def test_every_entry_has_a_primitive(self) -> None:
        """The registry's lines equal the allow-list's lines."""
        cable = [e["line"] for e in DATA["lines"] if "EPM2S<grab>" not in e["line"]]  # grabs: card scripts only
        self.assertEqual(sorted(camprim.LINES), sorted(cable))

    def test_each_sends_its_line(self) -> None:
        """Each primitive with its sample arguments sends one line that matches its entry and passes the guard."""
        subs = camshell.placeholders(DATA)
        for entry, (fn, sample) in camprim.LINES.items():
            with self.subTest(entry=entry):
                link = Link()
                if entry.startswith("file memdump"):
                    camprim.file_cd(link)  # the guard's order rule: a dump goes into the card's root
                    link.sent.clear()
                fn(link, *sample)
                self.assertEqual(len(link.sent), 1)
                rx = re.escape(entry)
                for name, sub in subs.items():
                    rx = rx.replace(re.escape(name), sub)
                self.assertRegex(str(link.sent[0]), rx + r"\Z")

    def test_each_is_documented(self) -> None:
        """Each primitive's docstring has the typed sections."""
        for entry, (fn, _) in camprim.LINES.items():
            with self.subTest(entry=entry):
                for part in ("Args:", "Returns:", "Raises:", "Example:", "Camera:"):
                    self.assertIn(part, fn.__doc__ or "")

    def test_refused_value_sends_nothing(self) -> None:
        """A setting value the allow-list does not hold raises and sends nothing."""
        link = Link()
        with self.assertRaises(PermissionError):
            camprim.app_set_camerainfo(link, 447, 7)
        self.assertEqual(link.sent, [])


class DeleteObject(unittest.TestCase):
    """DeleteObject goes out as one operation with one handle."""

    def test_sends_one_handle(self) -> None:
        """0x100B with the handle, after GetObjectInfo shows a file."""
        link = Objects(folder=False)
        self.assertEqual(camprim.delete_object(link, 0x51), 0x2001)  # type: ignore[arg-type]
        self.assertEqual(link.sent, [(0x1008, [0x51]), (0x100B, [0x51])])

    def test_refuses_a_folder(self) -> None:
        """A folder is never deleted (camera run 042: DeleteObject on 103OLYMP took its JPEGs): nothing is sent."""
        link = Objects(folder=True)
        with self.assertRaises(PermissionError):
            camprim.delete_object(link, 0x51)  # type: ignore[arg-type]
        self.assertEqual(link.sent, [(0x1008, [0x51])])


class Objects(Link):
    """A link whose GetObjectInfo answers one file or one folder."""

    def __init__(self, folder: bool) -> None:
        """The object is a folder or a file."""
        super().__init__()
        self.folder = folder

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        """Record the operation; GetObjectInfo answers the object."""
        super().read(code, params)
        if code == 0x1008:
            return 0x2001, fakecam.object_info("103OLYMP" if self.folder else "P1010001.JPG", 0, self.folder)
        return 0x2001, b""


class NoLimit(unittest.TestCase):
    """nolimit goes out as mode 0 only."""

    def test_mode_0_only(self) -> None:
        """0x948A with [0, 0, 0]; the table modes are refused by the allow check."""
        link = Link()
        self.assertEqual(camprim.nolimit(link), 0x2001)  # type: ignore[arg-type]
        self.assertEqual(link.sent, [(0x948A, [0, 0, 0])])
        self.assertFalse(camprim.allowed_op(0x948A, [1, 0xA0400000, 0]))


class Serial(unittest.TestCase):
    """The camera's serial from GetDeviceInfo; "" for every answer that names no camera."""

    def test_answers(self) -> None:
        """The last string of the DeviceInfo; zeros (the emulator's), nothing, a cut answer and an error are ""."""
        whole = fakecam.device_info("ABC123456")
        for answer, serial in (
            ((0x2001, whole), "ABC123456"),
            ((0x2001, fakecam.device_info("00000000")), ""),
            ((0x2001, fakecam.device_info("")), ""),
            ((0x2001, whole[:60]), ""),
            ((0x2001, b""), ""),
            ((0x2005, b""), ""),
        ):
            link = Link()
            link.read = lambda code, params, answer=answer: answer  # type: ignore[method-assign,misc]
            self.assertEqual(camprim.camera_serial(link), serial)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
