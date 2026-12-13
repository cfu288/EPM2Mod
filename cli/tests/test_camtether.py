"""Tests of tethering (``epm2mod.camtether`` and ``epm2mod camera tether``), without a camera.

    uv run python -m unittest discover -s cli/tests

``Card`` is a ``camlink.Transport`` whose read operations answer from a made-up card, as the camera's PTP object
operations do; ``shoot`` adds a photo's files to it.
"""

from __future__ import annotations

import contextlib
import io
import json
import struct
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import ROOT  # noqa: E402

from epm2mod import camlink, camlive, camprim, camrecipes, camshell, camtether, cli  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402

ALLOW = camshell.AllowList.load(json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8")))


def object_info(kind: int, size: int, name: str) -> bytes:
    """A PTP ObjectInfo dataset with the fields ``camlink`` reads."""
    units = (name + "\0").encode("utf-16-le")
    return struct.pack("<IHHI", 0x10001, kind, 0, size) + bytes(26) + struct.pack("<IHII", 1, 0, 0, 0) + bytes(
        [len(units) // 2]
    ) + units


class Card:
    """A ``camlink.Transport`` with a card: one folder, ``files`` by handle, every read kept."""

    def __init__(self, partial: bool = True) -> None:
        self.files: dict[int, tuple[str, bytes]] = {}
        self.listed = True  # False: GetObjectHandles keeps the list of the start, as the camera does over MTP
        self.start: set[int] = set()
        self.pending = b""
        self.partial = partial
        self.objsync = False  # True: the firmware has objsync (usb-tools-6), which lists the card again
        self.short = 0  # how many objsync calls answer 0x2019 first
        #: The media-writing flag's next reads (1 while a photo is saved); 0 once they are used up.
        self.flag: list[int] = []
        #: The flag reads and the objsync calls, in order.
        self.order: list[str] = []
        self.reads: list[int] = []
        self.writes: list[tuple[int, list[int]]] = []
        self.lives: list[int] = []
        self.lines: list[str] = []
        self.closed = False
        self.lock = threading.Lock()

    def shoot(self, name: str, size: int, event: bool = False) -> int:
        """Add a file; with ``event``, an ObjectAdded event for it."""
        with self.lock:
            handle = 100 + len(self.files)
            self.files[handle] = (name, bytes([handle % 256]) * size)
            if event:
                self.pending += struct.pack("<IHHII", 16, 4, camtether.OBJECT_ADDED, 0, handle)
            return handle

    def write(self, code: int, params: Sequence[int]) -> int:
        with self.lock:
            self.writes.append((code, list(params)))
            if code == camlink.DELETE_OBJECT and params[0] in self.files:
                del self.files[params[0]]
                self.start.discard(params[0])
                return camlink.OK
            return 0x2009 if code == camlink.DELETE_OBJECT else camlink.NOT_SUPPORTED

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        with self.lock:
            self.reads.append(code)
            if code == 0x1004:
                return camlink.OK, struct.pack("<II", 1, 0x10001)
            if code == 0x1005:  # GetStorageInfo: the free bytes fall with each file
                used = sum(len(d) for _, d in self.files.values())
                return camlink.OK, struct.pack("<HHHQQ", 4, 2, 0, 1 << 30, (1 << 30) - used) + bytes(8)
            if code == camlink.OBJSYNC:
                self.order.append("objsync")
                if not self.objsync:
                    return camlink.NOT_SUPPORTED, b""
                if self.short:
                    self.short -= 1
                    return camlink.BUSY, b""  # a scan came back short: the camera kept the list
                self.start = set(self.files)
                return camlink.OK, b""
            if code == 0x1007:
                handles = sorted(self.files) if self.listed else sorted(self.start)
                return camlink.OK, struct.pack(f"<{len(handles) + 1}I", len(handles), *handles)
            if code == 0x1008:
                if params[0] not in self.files:
                    return 0x2009, b""  # Invalid_ObjectHandle
                name, data = self.files[params[0]]
                return camlink.OK, object_info(0x3801, len(data), name)
            if code == camtether.GET_PARTIAL and self.partial:
                handle, offset, most = params
                return camlink.OK, self.files[handle][1][offset : offset + most]
            if code == camtether.GET_OBJECT:
                return camlink.OK, self.files[params[0]][1]
            return camlink.NOT_SUPPORTED, b""

    def events(self) -> tuple[bytes, list[int]]:
        with self.lock:
            raw, self.pending = self.pending, b""
        return raw, []

    def peek(self, address: int, length: int) -> bytes:
        if address == camprim.MEDIA_WRITING:
            value = self.flag.pop(0) if self.flag else 0
            self.order.append(f"flag {value}")
            return struct.pack("<I", value)[:length]
        nodes = {camlink.LIST_ROOT: 0xA06DECD8, 0xA06DECD8 + 12: 0x606E0000, 0xA06E0000: camlink.LIVE}
        nodes[camprim.GUI_STATE] = 0x5100  # live view: a photo may go
        return struct.pack("<I", nodes.get(address, 0))[:length].ljust(length, b"\0")

    def live(self, parameter: int) -> int:
        self.lives.append(parameter)
        return camlink.OK

    def has_op(self, code: int) -> bool:
        return code == camlink.LIVE

    def shell(self, line: str) -> str:
        self.lines.append(line)
        if line == "ui key skey 257 1":
            self.shoot("P1010002.JPG", 3000)
            self.shoot("P1010002.ORF", 9000)
        return "Level : 00000064\n" if line == "pwr level" else ""

    def close(self) -> None:
        self.closed = True


class WatcherTests(unittest.TestCase):
    def test_new_photos_from_the_object_list(self) -> None:
        card = Card()
        card.shoot("P1010001.JPG", 10)
        watcher = camtether.Watcher(card, lambda text: None)
        self.assertEqual(watcher.poll(), [])  # what was on the card stays there
        card.shoot("P1010002.JPG", 3 * camtether.CHUNK + 5)
        card.shoot("P1010003.MOV", 0)  # a movie is not a photo
        card.shoot("P1010002.ORF", 20)
        found = watcher.poll()
        self.assertEqual([(p.number, p.name, p.found) for p in found], [(1, "P1010002.JPG", "list"), (2, "P1010002.ORF", "list")])
        _, data = watcher.fetch(1)
        self.assertEqual(len(data), 3 * camtether.CHUNK + 5)
        self.assertEqual(card.reads.count(camtether.GET_PARTIAL), 4)  # 1 MiB pieces: a stream goes on between them
        self.assertEqual(watcher.listing(1)["photos"][0]["name"], "P1010002.ORF")

    def test_an_event_finds_what_the_list_does_not_show(self) -> None:
        card = Card()
        card.listed = False
        heard: list[str] = []
        watcher = camtether.Watcher(card, heard.append)
        watcher.poll()
        card.shoot("P1010002.JPG", 10, event=True)
        self.assertEqual([p.found for p in watcher.poll()], ["event"])
        self.assertEqual(len(heard), 1)

    def test_objsync_when_the_free_space_changed(self) -> None:
        card = Card()
        card.listed, card.objsync = False, True
        card.start = {card.shoot("P1010001.JPG", 10)}
        watcher = camtether.Watcher(card, lambda text: None)
        watcher.poll()
        self.assertEqual(watcher.poll(), [])
        self.assertEqual(card.reads.count(camlink.OBJSYNC), 1)  # the start's; nothing changed since: no rebuild
        card.files[500] = ("P1010002.JPG", b"x" * 10)  # a handle the next-handle probe does not reach
        card.short = 1
        self.assertEqual(watcher.poll(), [])  # 0x2019: asked again at the next poll, with no new free space
        self.assertEqual([(p.handle, p.found) for p in watcher.poll()], [(500, "list")])
        self.assertEqual(card.reads.count(camlink.OBJSYNC), 3)

    def test_no_objsync_while_the_photo_is_saved(self) -> None:
        # usb-tools-6, camera teth6: an objsync sent while a photo was saved froze the camera
        card = Card()
        card.listed, card.objsync = False, True
        watcher = camtether.Watcher(card, lambda text: None)
        watcher.cam.wait = lambda seconds: None
        watcher.poll()
        card.order.clear()
        card.shoot("P1010002.JPG", 10)  # the free space changes while the camera saves it
        card.flag = [1, 1, 0, 1, 0, 0]
        watcher.poll()
        self.assertEqual(
            card.order, ["flag 1", "flag 1", "flag 0", "flag 1", "flag 0", "flag 0", "objsync"]
        )  # one 0 is not enough: two in a row

    def test_a_save_that_does_not_end_puts_the_objsync_off(self) -> None:
        card = Card()
        card.listed, card.objsync = False, True
        said: list[str] = []
        watcher = camtether.Watcher(card, said.append)
        watcher.cam.wait = lambda seconds: None
        watcher.poll()
        card.order.clear()
        card.shoot("P1010002.JPG", 10)
        card.flag = [1] * 400  # longer than the card wait
        self.assertEqual(watcher.poll(), [])
        self.assertNotIn("objsync", card.order)
        self.assertTrue(any("objsync: not sent" in line for line in said), said)
        card.flag = []
        self.assertEqual([p.name for p in watcher.poll()], ["P1010002.JPG"])  # asked again once the card is idle
        self.assertEqual(card.order.count("objsync"), 1)

    def test_a_stale_list_at_the_start_is_built_again_first(self) -> None:
        # camera tether run on 6d8b75e9: over MTP four photos of earlier runs came as new after the first objsync
        card = Card()
        card.listed, card.objsync = False, True
        for name in ("PC120123.JPG", "PC120124.JPG"):
            card.shoot(name, 10)  # on the card, but not in the camera's stale list
        watcher = camtether.Watcher(card, lambda text: None)
        self.assertEqual(watcher.poll(), [])  # the start: objsync, then the baseline
        self.assertEqual(card.reads.index(camlink.OBJSYNC) < card.reads.index(0x1007), True)
        card.shoot("P1010002.JPG", 10)
        self.assertEqual([p.name for p in watcher.poll()], ["P1010002.JPG"])

    def test_no_poll_on_the_link_from_the_shutter_to_the_first_frame(self) -> None:
        # camera tether run 2026-12-13: the poll's objsync and reads during the restart made it 0.9 s to 1.3 s longer
        card = Card()
        card.objsync = True
        watcher = camtether.Watcher(card, lambda text: None)
        watcher.cam.wait = lambda seconds: None
        stream = threading.Event()
        stream.set()
        watcher.stream = stream
        watcher.poll()
        stream.clear()  # the shutter: ``Recorder.photo``
        card.shoot("P1010002.JPG", 10, event=True)
        sent = len(card.reads), len(card.order)
        self.assertEqual(watcher.poll(), [])
        self.assertEqual((len(card.reads), len(card.order)), sent)  # no read, no peek, no objsync
        stream.set()  # the first frame after the restart
        self.assertEqual([p.name for p in watcher.poll()], ["P1010002.JPG"])
        self.assertEqual(card.reads[sent[0]], 0x1004)  # the poll starts only now
        self.assertIn(camlink.OBJSYNC, card.reads[sent[0] :])

    def test_no_photo_read_before_the_stream_runs_again(self) -> None:
        card = Card()
        watcher = camtether.Watcher(card, lambda text: None)
        watcher.poll()
        card.shoot("P1010002.JPG", 10, event=True)
        self.assertEqual(len(watcher.poll()), 1)
        flowing = threading.Event()  # what ``camera live`` gives: the recorder's first frame after the restart
        watcher.stream = flowing
        got: list[bytes] = []
        thread = threading.Thread(target=lambda: got.append(watcher.fetch(1)[1]))
        thread.start()
        time.sleep(0.2)
        self.assertNotIn(camtether.GET_PARTIAL, card.reads)  # the restart runs: no read yet
        flowing.set()
        thread.join(5)
        self.assertEqual(got, [card.files[100][1]])

    def test_the_next_handle_when_neither_list_nor_event_shows_it(self) -> None:
        card = Card()
        card.listed = False
        card.shoot("P1010001.JPG", 10)
        card.start = {100}
        watcher = camtether.Watcher(card, lambda text: None)
        watcher.poll()
        card.shoot("P1010002.JPG", 10)
        card.shoot("P1010002.ORF", 10)
        self.assertEqual([(p.handle, p.found) for p in watcher.poll()], [(101, "next"), (102, "next")])

    def test_a_reconnect_adds_no_copies(self) -> None:
        card = Card()
        watcher = camtether.Watcher(card, lambda text: None)
        watcher.poll()
        card.shoot("P1010002.JPG", 10)
        self.assertEqual(len(watcher.poll()), 1)
        name, data = card.files.pop(100)
        card.files[500] = (name, data)  # the camera numbered its objects again
        watcher.rebase()
        watcher.poll()
        self.assertEqual(watcher.poll(), [])
        self.assertEqual(len(watcher.photos), 1)

    def test_a_photo_is_read_at_its_size_now(self) -> None:
        card = Card()
        watcher = camtether.Watcher(card, lambda text: None)
        watcher.poll()
        handle = card.shoot("P1010002.JPG", 10)
        watcher.poll()
        card.files[handle] = ("P1010002.JPG", b"y" * 25)  # it grew after it was listed
        _, data = watcher.fetch(1)
        self.assertEqual(data, b"y" * 25)

    def test_getobject_when_the_camera_has_no_getpartialobject(self) -> None:
        card = Card(partial=False)
        handle = card.shoot("P1010002.JPG", 10)
        self.assertEqual(camtether.read_object(card, handle, 10), bytes([handle]) * 10)
        self.assertIn(camtether.GET_OBJECT, card.reads)

    def test_only_read_operations_reach_the_camera(self) -> None:
        # T3: a tether cannot remove or change a file; the session refuses DeleteObject and SendObject
        session = camlink.LiveSession(mock.Mock())
        for code, params in ((0x100B, [1, 0]), (0x100D, []), (0x1009, [1, 2])):
            with self.subTest(code=hex(code)), self.assertRaises(PermissionError):
                session.request(code, params)
        self.assertTrue({camtether.GET_OBJECT, camtether.GET_PARTIAL} <= set(camlink.READ_OPS))

    def test_a_file_of_the_same_name_is_kept(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(camtether.save(folder, "P1.JPG", b"a").name, "P1.JPG")
            self.assertEqual(camtether.save(folder, "P1.JPG", b"a").name, "P1.JPG")  # the same photo again
            self.assertEqual(camtether.save(folder, "P1.JPG", b"b").name, "P1-2.JPG")
            self.assertEqual((folder / "P1.JPG").read_bytes(), b"a")
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["P1-2.JPG", "P1.JPG"])

    def test_events_are_parsed_one_after_another(self) -> None:
        raw = struct.pack("<IHHII", 16, 4, 0x4002, 0, 7) + struct.pack("<IHHI", 12, 4, 0xC108, 0)
        self.assertEqual(camtether.events(raw), [(0x4002, [7]), (0xC108, [])])
        self.assertEqual(camtether.event_handles(raw), [7])


class PullTests(unittest.TestCase):
    def test_through_a_live_server(self) -> None:
        card = Card()
        watcher = camtether.Watcher(card, lambda text: None)
        httpd = camlive.server(camlive.Latest(), 0, camlive.Controls(card, ALLOW, wait=lambda s: None), None, watcher)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        said: list[str] = []
        try:
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp, "shots")
                camtether.ask(base, "/api/photos?after=0")  # the card as it is
                threading.Timer(0.3, lambda: card.shoot("P1010002.JPG", 2 * camtether.CHUNK + 1)).start()
                written = camtether.pull(base, folder, said.append, every=0.1, until=lambda: any(folder.glob("*.JPG")))
                self.assertEqual(written, 1, said)
                self.assertEqual((folder / "P1010002.JPG").stat().st_size, 2 * camtether.CHUNK + 1)
                self.assertFalse(list(folder.glob("*.part")))
                with self.assertRaises(UnavailableError):
                    camtether.ask(base, "/api/photos/9")  # no such photo
        finally:
            httpd.shutdown()
            httpd.server_close()


class EmptyMovieTests(unittest.TestCase):
    """With the card writes off each start leaves a 0-byte .MOV (camera 2026-12-13): only the session's go."""

    def setUp(self) -> None:
        self.card = Card()
        self.said: list[str] = []
        self.cam = camrecipes.Cam(self.card, self.said.append, wait=lambda seconds: None)
        self.old_empty = self.card.shoot("PC120001.MOV", 0)  # an empty movie file from before the session
        self.card.shoot("PC120002.JPG", 10)

    def test_only_the_sessions_empty_movie_files_are_deleted(self) -> None:
        start = camrecipes.card_snapshot(self.cam)
        mine = self.card.shoot("PC130003.MOV", 0)
        self.card.shoot("PC130004.MOV", 20)  # a movie with data
        self.card.shoot("PC130005.JPG", 0)  # not a movie
        deleted = camrecipes.delete_empty_movies(self.cam, start, keep_newest=False)
        self.assertEqual(deleted, ["PC130003.MOV"])
        self.assertEqual(self.card.writes, [(camlink.DELETE_OBJECT, [mine])])
        self.assertIn(self.old_empty, self.card.files)
        self.assertEqual(
            sorted(name for name, _ in self.card.files.values()),
            ["PC120001.MOV", "PC120002.JPG", "PC130004.MOV", "PC130005.JPG"],
        )
        self.assertTrue(any("deleted PC130003.MOV" in line for line in self.said), self.said)
        self.assertTrue(any("kept PC130004.MOV" in line for line in self.said), self.said)
        self.assertTrue(any("kept PC130005.JPG" in line for line in self.said), self.said)

    def test_a_file_from_before_under_a_new_handle_is_kept(self) -> None:
        start = camrecipes.card_snapshot(self.cam)
        name, data = self.card.files.pop(self.old_empty)
        self.card.files[999] = (name, data)  # objsync numbered it again
        self.assertEqual(camrecipes.delete_empty_movies(self.cam, start, keep_newest=False), [])
        self.assertEqual(self.card.writes, [])

    def test_the_running_recordings_file_is_kept(self) -> None:
        start = camrecipes.card_snapshot(self.cam)
        self.card.shoot("PC130003.MOV", 0)
        self.card.shoot("PC130004.MOV", 0)  # the new recording's, after a restart
        self.assertEqual(camrecipes.delete_empty_movies(self.cam, start, keep_newest=True), ["PC130003.MOV"])
        self.assertTrue(any("kept PC130004.MOV" in line for line in self.said), self.said)

    def test_a_failed_delete_raises(self) -> None:
        start = camrecipes.card_snapshot(self.cam)
        self.card.shoot("PC130003.MOV", 0)
        self.card.write = lambda code, params: 0x200F  # type: ignore[method-assign]  # write protected
        with self.assertRaises(camrecipes.DeleteFailed):
            camrecipes.delete_empty_movies(self.cam, start, keep_newest=False)


class CommandTests(unittest.TestCase):
    def run_cli(self, *argv: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = cli.main(["--project", str(ROOT), *argv])
        return status, out.getvalue() + err.getvalue()

    def test_without_camera_live_it_opens_the_camera_and_serves_the_photo_control(self) -> None:
        card = Card()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(camlink, "open_link", lambda allow, transport="auto": card):
            folder, stop = Path(tmp, "shots"), Path(tmp, "stop")

            def shoot() -> None:
                """Press the page's photo control, then stop once both files came."""
                port = 18484
                for _ in range(100):
                    with contextlib.suppress(OSError, UnavailableError):
                        camtether.ask(f"http://127.0.0.1:{port}", "/api/photos?after=0", timeout=1)
                        break
                    time.sleep(0.05)
                request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/photo", b"{}", {"Content-Type": "application/json"}, method="POST"
                )
                urllib.request.urlopen(request, timeout=5).read()
                for _ in range(100):
                    if len(list(folder.glob("P1010002.*"))) == 2:
                        break
                    time.sleep(0.05)
                stop.touch()

            thread = threading.Thread(target=shoot)
            thread.start()
            status, text = self.run_cli("camera", "tether", str(folder), "--port", "18484", "--stop-file", str(stop))
            thread.join()
            names = sorted(p.name for p in folder.iterdir())
        self.assertEqual(status, 0, text)
        self.assertEqual(names, ["P1010002.JPG", "P1010002.ORF"], text)
        self.assertEqual(card.lives, [1])  # shooting with the cable in, no movie: the card writes stay on
        self.assertEqual(card.lines[-len(camlive.PHOTO) :], list(camlive.PHOTO))
        self.assertTrue(card.closed)
        self.assertIn("wrote 2 files", text)


if __name__ == "__main__":
    unittest.main()
