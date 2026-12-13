"""Tests of USB live view (``epm2mod.camlive`` and ``epm2mod camera live``), without a camera.

    uv run python -m unittest discover -s cli/tests

``FakeCamera`` answers the Olympus SCSI wrapper as the camera does (``camshell.Wrap``): it reads each PTP request,
answers peek from a memory map that holds the op list, the shown-page word and two video pages, and answers live
with a set code. ``FakeLink`` is a ``camlink.Transport`` with a memory map and canned shell answers.
"""

from __future__ import annotations

import contextlib
import http.client
import io
import json
import struct
import sys
import tempfile
import threading
import time
import unittest
from collections.abc import Callable, Sequence
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import ROOT  # noqa: E402

from epm2mod import camlink, camlive, camprim, camshell, cli  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402

try:
    from PIL import Image
except ImportError:  # pragma: no cover - Pillow is in the dev group
    Image = None  # type: ignore[assignment]

PAGE0, PAGE1 = camlive.PAGES


def page_of(y: int, cb: int, cr: int) -> bytes:
    """A video page's 480 lines, with one YUYV colour in the image and 0xEE after it on each line."""
    line = bytes([y, cb, y, cr]) * (camlive.WIDTH // 2)
    return (line + b"\xee" * (camlive.STRIDE - len(line))) * camlive.HEIGHT


class FakeCamera:
    """Both bulk endpoints of a camera with usb-tools: ``out`` and ``inn`` for ``camshell.Wrap``."""

    def __init__(self, shown: Callable[[], int], pages: dict[int, bytes], live: int = 0x2001) -> None:
        self.shown, self.pages, self.live = shown, pages, live
        # the op list: root 0xA06DECD8, nodes {op, ..., next @12} at 0x606E0000 + 32 i (cached addresses)
        ops = [0x1001, 0x9117, camlink.PEEK, camlink.LIVE]
        nodes = [0x606E0000 + 32 * i for i in range(len(ops))]
        self.words = {camlink.LIST_ROOT: 0xA06DECD8, 0xA06DECD8 + 12: nodes[0]}
        for i, (op, node) in enumerate(zip(ops, nodes)):
            self.words[node + 0x40000000] = op | 1 << 16
            self.words[node + 0x40000000 + 12] = nodes[i + 1] if i + 1 < len(nodes) else 0
        self.requests: list[tuple[int, list[int]]] = []
        self.pending: list[bytes] = []
        self.command = (0, 0, 0)  # (n, size, tag) of the last CBW
        self.answer = (0x2001, b"")
        self.out, self.inn = self, self

    def memory(self, address: int, length: int) -> bytes:
        """The bytes at an uncached address."""
        if address == camlive.SHOWN and length == 4:
            return struct.pack("<I", self.shown())
        if length == 4 and address in self.words:
            return struct.pack("<I", self.words[address])
        for base, data in self.pages.items():
            if base <= address and address + length <= base + 0x180000:
                return data[address - base : address - base + length].ljust(length, b"\0")
        return bytes(length)

    def write(self, data: bytes) -> int:
        if data[:4] == b"USBC":
            tag, size = struct.unpack_from("<II", data, 4)
            self.command = (data[15] & 0x0F, size, tag)
            if self.command[0] != 0:
                self.pending = self.reads()
            return len(data)
        length, _, code, _ = struct.unpack_from("<IHHI", data)
        params = [struct.unpack_from("<I", data, 12 + 4 * i)[0] for i in range((length - 12) // 4)]
        self.requests.append((code, params))
        if code == camlink.PEEK:
            self.answer = (0x2001, self.memory(params[0], params[1]))
        elif code == camlink.LIVE:
            self.answer = (self.live, b"")
        else:
            self.answer = (0x2001, b"")
        self.pending = [self.csw()]
        return len(data)

    def csw(self) -> bytes:
        return b"USBS" + struct.pack("<IIB", self.command[2], 0, 0)

    def reads(self) -> list[bytes]:
        """What the camera sends for the last CBW: its data, then the status block."""
        n, data = self.command[0], self.answer[1]
        if n == 4:
            return [struct.pack("<IHHII", 16, 2, 0, 0, 12 + len(data)), self.csw()]
        if n == 2:
            return [struct.pack("<IHHI", 12 + len(data), 2, 0, 0) + data, self.csw()]
        if n == 3:
            return [struct.pack("<IHHI", 12, 3, self.answer[0], 0), self.csw()]
        return [self.csw()]

    def read(self, size: int, timeout: int = 0) -> bytes:
        return self.pending.pop(0)


def storage(camera: FakeCamera, allow: camshell.AllowList | None = None) -> camlink.PtpTransport:
    """A Storage link over the fake camera's endpoints."""
    wrap = camshell.Wrap(camera.out, camera.inn)
    return camlink.PtpTransport(
        camlink.LiveSession(wrap), camshell.Session(wrap), camshell.Guard(allow or ALLOW), lambda: None
    )


ALLOW = camshell.AllowList.load(json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8")))


class FakeLink:
    """A ``camlink.Transport``: camera memory from ``memory``, shell answers from ``answers``, every call kept."""

    def __init__(self, memory: Callable[[int, int], bytes] | None = None, live: int = 0x2001) -> None:
        #: by default zeros, with the GUI state of live view (0x5100) so that a photo may go
        self.memory = memory or (
            lambda address, length: (b"\x00\x51" if address == camprim.GUI_STATE else b"").ljust(length, b"\0")
        )
        self.live_answer = live
        self.ops = {camlink.PEEK, camlink.LIVE}
        self.answers: dict[str, str] = {"pwr level": "Level : 00000064\n"}
        self.lines: list[str] = []
        self.lives: list[int] = []
        self.guard = camshell.Guard(ALLOW)
        self.closed = False

    def peek(self, address: int, length: int) -> bytes:
        assert camlink.peek_allowed(address, length), (hex(address), length)
        return self.memory(address, length)

    def live(self, parameter: int) -> int:
        self.lives.append(parameter)
        return self.live_answer

    def has_op(self, code: int) -> bool:
        return code in self.ops

    def write(self, code: int, params: Sequence[int], data: bytes | None = None) -> int:
        return 0x2005  # no card operations

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        return self.objects(code, list(params)) if hasattr(self, "objects") else (0x2005, b"")

    def events(self) -> tuple[bytes, list[int]]:
        return b"", []

    def shell(self, line: str) -> str:
        why = self.guard.check(line)
        if why:
            raise PermissionError(why)
        self.lines.append(line)
        answer = self.answers.get(line, "")
        self.guard.learn(line, answer)
        return answer

    def close(self) -> None:
        self.closed = True


def pages_memory(shown: int, pages: dict[int, bytes]) -> Callable[[int, int], bytes]:
    """Camera memory with the shown-page word and the video pages."""

    def memory(address: int, length: int) -> bytes:
        if address == camlive.SHOWN:
            return struct.pack("<I", shown)
        for base, data in pages.items():
            if base <= address < base + 0x180000:
                return data[address - base : address - base + length].ljust(length, b"\0")
        return bytes(length)

    return memory


class GuardTests(unittest.TestCase):
    def test_only_open_close_peek_and_live(self) -> None:
        camera = FakeCamera(lambda: PAGE0, {})
        live = camlink.LiveSession(camshell.Wrap(camera.out, camera.inn))
        for code, params in [
            (0x902B, [15, 1]),
            (0x902A, [47]),
            (0x9485, [0xA0000000, 4]),
            (camlink.GATHER, [PAGE0, 1, 4, 4]),
            (camlink.LIVE, [0]),
            (camlink.LIVE, [4]),
            (camlink.LIVE, [0x201]),
            (camlink.LIVE, []),
        ]:
            with self.assertRaises(PermissionError):
                live.request(code, params)
        self.assertEqual(camera.requests, [])
        for parameter in camlink.LIVE_PARAMETERS:
            live.request(camlink.LIVE, [parameter])
        self.assertEqual([p[0] for _, p in camera.requests], list(camlink.LIVE_PARAMETERS))

    def test_peek_takes_only_what_the_camera_takes(self) -> None:
        link = storage(FakeCamera(lambda: PAGE0, {}))
        for address, length in [
            (0xBE421021, 64),  # odd
            (0x7E421020, 64),  # cached
            (0x00001000, 64),
            (0xBE421020, 0),
            (0xBE421020, 0x200001),
            (0xBFFFFFF0, 0x20),  # past 0xC0000000
        ]:
            with self.assertRaises(PermissionError):
                link.peek(address, length)
        self.assertTrue(camlink.peek_allowed(0xBFFFFFFE, 2))

    def test_scripts_cannot_send_peek_or_live(self) -> None:
        camera = FakeCamera(lambda: PAGE0, {})
        shell = camshell.Session(camshell.Wrap(camera.out, camera.inn))
        for code in (camlink.PEEK, camlink.LIVE):
            with self.assertRaises(PermissionError):
                shell.request(code, [1])

    def test_a_shell_line_outside_the_allow_list_is_not_sent(self) -> None:
        camera = FakeCamera(lambda: PAGE0, {})
        link = storage(camera)
        for line in ("pwr off", "file format", "app Set_CameraInfo 2 999"):
            with self.assertRaises(PermissionError):
                link.shell(line)
        self.assertEqual(camera.requests, [])

    def test_the_op_list_is_read_with_peek_only(self) -> None:
        camera = FakeCamera(lambda: PAGE0, {})
        link = storage(camera)
        self.assertTrue(link.has_op(camlink.LIVE))
        self.assertFalse(link.has_op(0x9999))
        self.assertEqual({c for c, _ in camera.requests}, {camlink.PEEK})

    def test_a_firmware_without_peek(self) -> None:
        camera = FakeCamera(lambda: PAGE0, {})
        link = storage(camera)
        with mock.patch.object(camera, "memory", side_effect=AssertionError):
            camera.write = mock.MagicMock(wraps=camera.write)  # type: ignore[method-assign]
        with mock.patch.object(link.live_session, "request", lambda code, params: (0x2005, [], b"")):
            with self.assertRaises(camlink.StartError) as caught:
                link.peek(PAGE0, 4)
        self.assertIn(camlink.BUILD, str(caught.exception))


class OpenTests(unittest.TestCase):
    def test_macos_without_root_is_a_developer_path(self) -> None:
        with mock.patch.object(sys, "platform", "darwin"), mock.patch("os.geteuid", lambda: 501):
            with self.assertRaises(camlink.StartError) as caught:
                camlink.open_storage(ALLOW)
        self.assertIn("developer-only", str(caught.exception))

    def test_another_usb_mode(self) -> None:
        with mock.patch.object(sys, "platform", "linux"), mock.patch.object(camlink, "other_usb_mode", lambda: 0x0130):
            with self.assertRaises(camlink.StartError) as caught:
                camlink.open_storage(ALLOW)
        self.assertIn("choose Storage", str(caught.exception))


class StartTests(unittest.TestCase):
    """F2: each failed start is one sentence with the fix, before anything changes on the camera."""

    def test_writes_off_by_default(self) -> None:
        link = FakeLink()
        camlive.start_session(link, say=lambda t: None)
        self.assertEqual(link.lives, [1 | camlink.WRITES_OFF])
        link = FakeLink()
        camlive.start_session(link, save_movie=True, say=lambda t: None)
        self.assertEqual(link.lives, [1])

    def test_each_cause(self) -> None:
        def no_live() -> FakeLink:
            link = FakeLink()
            link.ops = {camlink.PEEK}
            return link

        def battery() -> FakeLink:
            link = FakeLink()
            link.answers["pwr level"] = "Level : 00000005\n"
            return link

        for name, link, words in [
            ("no live op", no_live(), camlink.BUILD),
            ("low battery", battery(), "battery is at 5 %"),
            ("usb-tools-2", FakeLink(live=camlink.BAD_PARAMETER), "--save-movie"),
            ("no PC object", FakeLink(live=camlink.BUSY), "switch the camera off and on"),
        ]:
            with self.subTest(name), self.assertRaises(camlink.StartError) as caught:
                camlive.start_session(link, say=lambda t: None)
            self.assertIn(words, str(caught.exception))
            self.assertNotIn("\n", str(caught.exception))
        link = battery()
        with self.assertRaises(camlink.StartError):
            camlive.start_session(link, say=lambda t: None)
        self.assertEqual(link.lives, [1 | camlink.WRITES_OFF])  # read after live: over MTP the shell needs it


class FrameTests(unittest.TestCase):
    def test_the_shown_page_is_read_and_cropped(self) -> None:
        camera = FakeCamera(lambda: PAGE1, {PAGE0: page_of(0, 0, 0), PAGE1: page_of(200, 90, 160)})
        frame = camlive.read_frame(storage(camera))
        self.assertEqual(frame, bytes([200, 90, 200, 160]) * (camlive.LIVE_WIDTH * camlive.HEIGHT // 2))
        peeks = [p for c, p in camera.requests if c == camlink.PEEK]
        self.assertEqual(peeks, [[camlive.SHOWN, 4], [PAGE1, camlive.FRAME_BYTES], [camlive.SHOWN, 4]])

    def test_a_page_change_during_the_read_reads_again(self) -> None:
        words = iter([PAGE0, PAGE1, PAGE1])
        camera = FakeCamera(lambda: next(words), {PAGE0: page_of(0, 0, 0), PAGE1: page_of(99, 128, 128)})
        frame = camlive.read_frame(storage(camera))
        assert frame is not None
        self.assertEqual(frame[:4], bytes([99, 128, 99, 128]))

    def test_a_word_that_names_no_video_page_reads_the_pages_in_turn(self) -> None:
        # camera, 2026-12-11: with the cable in the word read 0 or the USB screen's 0xBE016000 during live view
        link = FakeLink(pages_memory(0xBE016000, {PAGE0: page_of(10, 128, 128), PAGE1: page_of(20, 128, 128)}))
        first = camlive.read_frame(link)
        second = camlive.read_frame(link)
        assert first is not None and second is not None
        self.assertNotEqual(first[:1], second[:1])

    def test_reads_never_wait_for_the_encoder(self) -> None:
        link = FakeLink(pages_memory(PAGE0, {PAGE0: page_of(60, 128, 128)}))
        gate = threading.Event()
        got: list[int] = []

        def slow_jpeg(yuyv: bytes, quality: int = 85, size: tuple[int, int] = (640, 480)) -> bytes:
            gate.wait(5)  # the encoder is stuck until the reader has read ten frames
            return b"jpeg"

        profile = camlive.Profile()
        reads = [0]
        real = camlive.read_frame

        def counting(*args: object) -> bytes | None:
            reads[0] += 1
            if reads[0] == 10:
                gate.set()
            return real(*args)  # type: ignore[arg-type]

        with mock.patch.object(camlive, "jpeg", slow_jpeg), mock.patch.object(camlive, "read_frame", counting):
            count, _ = camlive.run(link, lambda i, f, c: got.append(i), frames=2, say=lambda t: None, profile=profile)
        self.assertEqual((count, got), (2, [0, 1]))
        self.assertGreaterEqual(reads[0], 10)
        self.assertGreater(profile.dropped, 0)


@unittest.skipIf(Image is None, "Pillow is not installed")
class JpegTests(unittest.TestCase):
    def test_colour_and_size(self) -> None:
        # full-range BT.601: Y 128, Cb 128, Cr 255 is a strong red
        data = camlive.jpeg(bytes([128, 128, 128, 255]) * (camlive.WIDTH * camlive.HEIGHT // 2))
        image = Image.open(io.BytesIO(data)).convert("RGB")
        self.assertEqual(image.size, (640, 480))
        r, g, b = image.getpixel((320, 240))  # type: ignore[misc]
        self.assertGreater(r, 220)
        self.assertLess(g, 60)
        data = camlive.jpeg(bytes([90, 128, 90, 128]) * (camlive.LIVE_WIDTH * camlive.HEIGHT // 2), size=camlive.PAGE_SIZES[960])
        with Image.open(io.BytesIO(data)) as image:
            self.assertEqual(image.size, (960, 720))


class ReportTests(unittest.TestCase):
    def test_dropped_share_and_gaps_across_a_restart(self) -> None:
        report = camlive.Report()
        t = 100.0
        for n in range(1, 301):  # recording 1: frames 1-300, frame 150 missing
            if n != 150:
                report.served(n, t, (1920, 1080), 50.0)
            t += 1 / 30
        report.restarts.append((t, t + 1.5))
        t += 1.5
        for n in range(1, 101):  # recording 2 starts again at 1
            report.served(n, t, (1920, 1080), 50.0)
            t += 1 / 30
        s = report.summary()
        self.assertEqual(s["encoded"], 400)
        self.assertAlmostEqual(s["dropped_share"], 1 / 400)
        self.assertEqual(s["gaps_over_2s"], 0)
        self.assertEqual(s["restarts"], 1)
        self.assertAlmostEqual(s["restart_gaps"][0], 1.5 + 1 / 30, places=3)
        self.assertEqual(s["size"], [1920, 1080])
        self.assertIn("0.25 % dropped", report.lines()[0])

    def test_delays_from_the_screen_changes(self) -> None:
        clock = [1000.0]
        report = camlive.Report(clock=lambda: clock[0])
        epoch_offset = time.time() - clock[0]
        level, t = 20.0, 1000.0
        changes = [1000.5 + k for k in range(6)]
        for k in range(200):  # 30 fps; the picture follows each change 0.2 s later
            t = 1000.0 + k / 30
            white = sum(t >= c + 0.2 for c in changes) % 2 == 1
            report.served(k + 1, t, (1920, 1080), 220.0 if white else 20.0)
        for k, c in enumerate(changes):
            report.mark(c + epoch_offset, (k + 1) % 2)
        delays = report.delays()
        self.assertEqual(len(delays), 6)
        for d in delays:
            self.assertAlmostEqual(d, 0.2, delta=0.04)


class ControlTests(unittest.TestCase):
    def test_offer_set_and_refuse(self) -> None:
        link = FakeLink()
        link.answers.update({f"app Get_CameraInfo {i}": f"value:{v}\n" for i, v in ((2, -85), (43, 3), (9, 0))})
        controls = camlive.Controls(link, ALLOW, wait=lambda s: None)
        offered = {c["id"]: c for c in controls.offer()["settings"]}
        self.assertEqual(set(offered), set(camlive.CONTROLS))
        self.assertIn(-85, offered[2]["values"])  # the value read now may be written back
        self.assertIn(170, offered[2]["values"])  # a value of the allow-list
        answer = controls.set(2, 170)
        self.assertEqual(answer["value"], 170)
        self.assertIn("app Set_CameraInfo 2 170", link.lines)
        sent = len(link.lines)
        with self.assertRaises(PermissionError):
            controls.set(2, 999)  # not in the allow-list, never read: nothing sent
        with self.assertRaises(PermissionError):
            controls.set(6, 0)  # not offered
        self.assertEqual(len(link.lines), sent)

    def test_photo_and_focus(self) -> None:
        link = FakeLink()
        controls = camlive.Controls(link, ALLOW, wait=lambda s: None)
        controls.photo()
        controls.focus()
        self.assertEqual(link.lines, list(camlive.PHOTO) + list(camlive.HALF))


@unittest.skipIf(Image is None, "Pillow is not installed")
class ServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.latest, self.report = camlive.Latest(), camlive.Report()
        self.link = FakeLink()
        self.httpd = camlive.server(self.latest, 0, camlive.Controls(self.link, ALLOW, wait=lambda s: None), self.report)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.frame = camlive.jpeg(bytes([90, 128, 90, 128]) * (camlive.WIDTH * camlive.HEIGHT // 2))
        self.latest.put(0, self.frame, time.monotonic())

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()

    def ask(
        self, path: str, body: dict[str, object] | None = None, host: str = "127.0.0.1", headers: dict[str, str] | None = None
    ) -> http.client.HTTPResponse:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        sent = {"Host": f"{host}:{self.port}"}
        if body is not None:
            sent["Content-Type"] = "application/json"
        sent |= headers or {}
        conn.request("GET" if body is None else "POST", path, body=None if body is None else json.dumps(body), headers=sent)
        return conn.getresponse()

    def test_the_pages(self) -> None:
        clean = self.ask("/").read()
        self.assertIn(b'fetch("/frame.jpg?after="', clean)
        self.assertNotIn(b'id="bar"', clean)  # nothing over the picture in OBS
        self.assertIn(b'id="bar"', self.ask("/controls").read())
        self.assertIn(b"/api/mark", self.ask("/latency").read())

    def test_one_frame_and_the_stream(self) -> None:
        answer = self.ask("/frame.jpg")
        self.assertEqual((answer.status, answer.read()), (200, self.frame))
        self.assertEqual(answer.getheader("X-Frame-Number"), "1")
        answer = self.ask("/stream.mjpg")
        self.assertIn("multipart/x-mixed-replace", answer.getheader("Content-Type") or "")
        head = answer.readline() + answer.readline() + answer.readline() + answer.readline()
        self.assertIn(b"--frame", head)
        self.assertEqual(answer.read(len(self.frame)), self.frame)
        answer.close()

    def test_a_page_of_an_earlier_server_run_gets_frames_at_once(self) -> None:
        start = time.monotonic()
        answer = self.ask("/frame.jpg?after=9000")
        self.assertEqual((answer.status, answer.read()), (200, self.frame))
        self.assertLess(time.monotonic() - start, 1)

    def test_controls(self) -> None:
        answer = self.ask("/api/setting", {"id": 9, "value": 1})
        self.assertEqual(answer.status, 200, answer.read())
        self.assertIn("app Set_CameraInfo 9 1", self.link.lines)
        answer = self.ask("/api/setting", {"id": 9, "value": 77})
        self.assertEqual(answer.status, 400)
        self.assertIn("neither seen", json.loads(answer.read())["error"])
        self.assertEqual(self.ask("/api/photo", {}).status, 200)
        self.assertEqual(self.link.lines[-4:], list(camlive.PHOTO))

    def test_a_post_from_another_website_is_refused(self) -> None:
        sent = len(self.link.lines)
        self.assertEqual(self.ask("/api/photo", {}, headers={"Origin": "https://attacker.example"}).status, 403)
        self.assertEqual(self.ask("/api/photo", {}, headers={"Content-Type": "text/plain"}).status, 403)
        self.assertEqual(self.ask("/frame.jpg", host="attacker.example").status, 403)
        self.assertEqual(len(self.link.lines), sent)

    def test_a_screen_change(self) -> None:
        self.assertEqual(self.ask("/api/mark", {"t": time.time(), "level": 1}).status, 200)
        self.assertEqual(len(self.report.marks), 1)


@unittest.skipIf(Image is None, "Pillow is not installed")
class CommandTests(unittest.TestCase):
    def run_cli(self, *argv: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = cli.main(["--project", str(ROOT), *argv])
        return status, out.getvalue() + err.getvalue()

    def test_pages_into_a_folder(self) -> None:
        link = FakeLink(pages_memory(PAGE0, {PAGE0: page_of(120, 128, 128)}))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(camlink, "open_link", lambda allow, transport="auto": link):
            status, text = self.run_cli("camera", "live", "--source", "pages", "--frames", "3", "--out", tmp)
            names = sorted(p.name for p in Path(tmp).iterdir())
        self.assertEqual(status, 0, text)
        self.assertEqual(names, ["frame-0001.jpg", "frame-0002.jpg", "frame-0003.jpg"])
        self.assertIn("wrote 3 frames", text)
        self.assertTrue(link.closed)
        self.assertEqual(link.lives, [1 | camlink.WRITES_OFF])

    def test_a_stop_file_stops_the_session(self) -> None:
        link = FakeLink(pages_memory(PAGE0, {PAGE0: page_of(120, 128, 128)}))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(camlink, "open_link", lambda allow, transport="auto": link):
            stop = Path(tmp, "stop")
            threading.Timer(1.5, stop.touch).start()
            start = time.monotonic()
            status, text = self.run_cli(
                "camera", "live", "--source", "pages", "--port", "0", "--stop-file", str(stop)
            )
        self.assertEqual(status, 0, text)
        self.assertLess(time.monotonic() - start, 10)
        self.assertTrue(link.closed)
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "stop").touch()
            status, text = self.run_cli("camera", "live", "--stop-file", str(Path(tmp, "stop")))
        self.assertEqual(status, 2, text)

    def test_bad_arguments_open_nothing(self) -> None:
        with mock.patch.object(camlink, "open_link", side_effect=AssertionError("opened")):
            for argv in (["--frames", "0"], ["--out", "x"], ["--size", "1920", "--source", "pages"], ["--size", "800"],
                         ["--save-movie", "--source", "pages"]):
                status, text = self.run_cli("camera", "live", *argv)
                self.assertEqual(status, 2, text)

    def test_a_failed_start_is_one_line_and_exit_6(self) -> None:
        link = FakeLink(live=camlink.BAD_PARAMETER)
        with mock.patch.object(camlink, "open_link", lambda allow, transport="auto": link):
            status, text = self.run_cli("camera", "live", "--source", "pages", "--frames", "1")
        self.assertEqual(status, 6, text)
        self.assertIn(camlink.BUILD, text)
        self.assertTrue(link.closed)

    def test_a_pulled_cable_waits_for_the_camera(self) -> None:
        memory = pages_memory(PAGE0, {PAGE0: page_of(120, 128, 128)})
        calls = [0]

        def pulled(address: int, length: int) -> bytes:
            calls[0] += 1
            if calls[0] > 20:
                raise UnavailableError("the camera did not answer within 5 s")
            return memory(address, length)

        links = [FakeLink(pulled), FakeLink(memory)]
        opened: list[FakeLink] = []

        def open_storage(allow: camshell.AllowList, transport: str = "auto") -> FakeLink:
            if len(opened) == 1 and not getattr(open_storage, "missed", False):
                open_storage.missed = True  # type: ignore[attr-defined]
                raise camlink.StartError("no camera 07b4:012e")  # unplugged for a moment
            opened.append(links[len(opened)])
            return opened[-1]

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(camlink, "open_link", open_storage), \
                mock.patch.object(time, "sleep", lambda s: None):
            status, text = self.run_cli("camera", "live", "--source", "pages", "--frames", "40", "--out", tmp)
        self.assertEqual(status, 0, text)
        self.assertIn("link was lost", text)
        self.assertIn("streaming again: movies recorded on the camera now are not saved", text)
        self.assertEqual(len(opened), 2)
        self.assertTrue(all(link.closed for link in opened))


if __name__ == "__main__":
    unittest.main()
