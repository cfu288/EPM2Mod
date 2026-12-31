"""The webcam in the local app: ``camwebcam.Controller`` and the server's webcam calls (story S2, check W16)."""

from __future__ import annotations

import contextlib
import http.client
import io
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from fake_encoder import Clock, FakeRam, FakeRecorder, StubDecoder

from support import ROOT
from test_serve import Running

from epm2mod import camwebcam as W
from epm2mod import macptp, serve
from epm2mod.errors import UnavailableError
from epm2mod.paths import RepoPaths
from featurecases import case


def until(check: object, seconds: float = 10.0) -> None:
    """Wait until ``check()`` is true."""
    end = time.monotonic() + seconds
    while not check():  # type: ignore[operator]
        if time.monotonic() > end:
            raise AssertionError("not reached")
        time.sleep(0.01)


def controller(missing: bool = False) -> tuple[W.Controller, FakeRam]:
    """A controller over the fake camera; ``missing``: no camera plugged in."""
    ram, calls = FakeRam(), list[str]()
    clock = Clock(ram)

    def open_recorder() -> FakeRecorder:
        """The camera, or none."""
        if missing or ram.unplugged:
            raise UnavailableError(
                "no Olympus camera in USB mode MTP: switch it off, plug the cable in, switch it on"
            )
        return FakeRecorder(ram, clock, calls)

    return (
        W.Controller(
            open_recorder,
            lambda width: StubDecoder(),
            clock=clock,
            wait=clock.wait,
            port=0,
        ),
        ram,
    )


class Controller(unittest.TestCase):
    """Every state the page shows."""

    def test_start_stream_stop(self) -> None:
        """idle, then streaming with a frame rate, then stopped."""
        webcam, _ = controller()
        self.assertEqual(webcam.state()["status"], "idle")
        webcam.start(1280)
        until(
            lambda: webcam.state()["status"] == "streaming"
            and webcam.state()["fps"] > 0
        )
        webcam.stop()
        self.assertEqual(webcam.state()["status"], "stopped")

    @case("webcam", "When I pull the cable and plug it in again, the app streams again by itself.", covers=["webcam/cable-out"])
    def test_unplugged_then_back(self) -> None:
        """The camera leaves: waiting; it comes back: streaming again."""
        webcam, ram = controller()
        webcam.start()
        until(lambda: webcam.state()["status"] == "streaming")
        ram.unplugged = True
        until(lambda: webcam.state()["status"] == "waiting")
        ram.unplugged = False
        until(lambda: webcam.state()["status"] == "streaming")
        webcam.stop()

    @case("webcam", "With no camera plugged in, the app says what to do.", covers=["webcam/no-camera"])
    def test_no_camera_says_what_to_do(self) -> None:
        """No camera at the start: error, with the sentence."""
        webcam, _ = controller(missing=True)
        webcam.start()
        until(lambda: webcam.state()["status"] == "error")
        self.assertIn("plug the cable in", webcam.state()["error"])

    def test_one_address_for_obs(self) -> None:
        """The stream for OBS has one address for every session (a Stop and Start need no new OBS setup); another
        site's name for this computer gets 403."""
        webcam, _ = controller()
        webcam.start()
        until(lambda: webcam.state()["status"] == "streaming")
        address = webcam.state()["address"]
        port = int(address.rsplit(":", 1)[1])
        for host, want in ((f"127.0.0.1:{port}", 200), ("evil.example:80", 403)):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/stream.mjpg", headers={"Host": host})
            self.assertEqual(conn.getresponse().status, want)
            conn.close()
        webcam.stop()
        webcam.start()
        until(lambda: webcam.state()["status"] == "streaming")
        self.assertEqual(webcam.state()["address"], address)
        webcam.stop()

    def test_the_first_motion_jpeg_client_makes_the_decoder(self) -> None:
        """A session makes no decoder (so no PyAV download) until a motion JPEG client reads the stream; then it
        makes one, at the session's size, and the client gets pictures."""
        webcam, _ = controller()
        made: list[int] = []
        webcam.make_decoder = lambda width: made.append(width) or StubDecoder()  # type: ignore[func-returns-value]
        webcam.start(1280)
        until(lambda: webcam.state()["status"] == "streaming")
        time.sleep(0.3)
        self.assertEqual(made, [])
        port = int(webcam.state()["address"].rsplit(":", 1)[1])
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/stream.mjpg", headers={"Host": f"127.0.0.1:{port}"})
        answer = conn.getresponse()
        self.assertEqual(answer.status, 200)
        while not answer.fp.readline().lower().startswith(b"content-length:"):
            pass
        conn.close()
        self.assertEqual(made, [1280])
        webcam.stop()

    @case("webcam", "When another EPM2Mod already streams, the app says so.", covers=["webcam/address-in-use"])
    def test_port_in_use_says_so(self) -> None:
        """Another program on the port: error, naming it, and no session starts."""
        import socket

        with socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen()
            webcam, _ = controller()
            webcam.port = taken.getsockname()[1]
            webcam.start()
            self.assertEqual(webcam.state()["status"], "error")
            self.assertIn(
                "another program already uses the webcam's address",
                webcam.state()["error"],
            )
            self.assertNotIn("port", webcam.state()["error"])  # X24
            self.assertIsNone(webcam.thread)

    def test_wrong_firmware_is_a_firmware_problem(self) -> None:
        """A camera with other firmware: error, with the kind the page uses to offer the installer."""
        from epm2mod import cammovie

        def wrong() -> FakeRecorder:
            raise cammovie.WrongFirmware(
                "this camera runs Olympus's firmware, which has no webcam: install it"
            )

        webcam = W.Controller(wrong, lambda width: StubDecoder(), port=0)
        webcam.start()
        until(lambda: webcam.state()["status"] == "error")
        self.assertEqual(webcam.state()["problem"], "firmware")
        webcam.stop()

    def test_setup_check(self) -> None:
        """B2: the setup's check passes a webcam firmware, makes no decoder (no PyAV download for a setup), closes the
        camera and starts no session; another firmware is a firmware problem; no camera is a no-camera problem."""
        from epm2mod import cammovie

        label = ["2027.02.04"]  # webcam-2
        answer = [0x2019]  # nolimit with no session: a webcam firmware
        closed: list[bool] = []

        class Camera:
            """A camera that answers the label peek and nolimit."""

            def peek(self, address: int, length: int) -> bytes:
                assert address == cammovie.LABEL
                return label[0].encode("utf-16-le")[:length].ljust(length, b"\x00")

            def nolimit(self) -> int:
                return answer[0]

            def close(self) -> None:
                closed.append(True)

        made: list[int] = []
        webcam = W.Controller(Camera, lambda width: made.append(width) or StubDecoder(), port=0)  # type: ignore[arg-type, func-returns-value]
        webcam.check()
        until(lambda: webcam.state()["check"]["status"] != "checking")
        self.assertEqual(webcam.state()["check"]["status"], "ok")
        self.assertEqual((made, closed, webcam.state()["status"]), ([], [True], "idle"))
        label[0], answer[0] = "2026.11.20", 0x2005  # a build before usb-tools-9
        webcam.check()
        until(lambda: webcam.state()["check"]["status"] != "checking")
        self.assertEqual(webcam.state()["check"]["problem"], "firmware")
        missing, _ = controller(missing=True)
        missing.check()
        until(lambda: missing.state()["check"]["status"] != "checking")
        self.assertEqual(missing.state()["check"]["problem"], "no-camera")

    def test_a_video_app_starts_it(self) -> None:
        """A4: the camera extension's request starts a session at the chosen size while none runs; a Stop with the
        call still open does not restart it; a request after an error does not either."""
        webcam, _ = controller()
        self.assertTrue(webcam.listen())
        webcam.choose(640)
        port = int(webcam.state()["address"].rsplit(":", 1)[1])

        def call() -> http.client.HTTPConnection:
            """A video app opens EPM2Mod E-PM2: the extension asks for the stream and keeps the request open."""
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request(
                "GET",
                "/stream.mjpg",
                headers={"Host": "127.0.0.1", "User-Agent": W.CAMERA_DEVICE},
            )
            return conn

        first = call()
        until(lambda: webcam.state()["status"] == "streaming")
        self.assertEqual(webcam.width, 640)
        until(lambda: webcam.state()["calls"] == 1)
        webcam.stop()
        time.sleep(0.2)
        self.assertEqual(webcam.state()["status"], "stopped")
        first.close()
        webcam.status = "error"
        second = call()
        time.sleep(0.2)
        self.assertEqual(webcam.state()["status"], "error")
        second.close()

    def call(self, webcam: W.Controller, agent: str = W.CAMERA_DEVICE) -> http.client.HTTPResponse:
        """A client opens the stream and reads its first part; ``close()`` on the answer is the app closing it."""
        port = int(webcam.state()["address"].rsplit(":", 1)[1])
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", "/stream.mjpg", headers={"Host": "127.0.0.1", "User-Agent": agent})
        answer = conn.getresponse()
        answer.fp.readline()
        return answer

    def test_stops_when_the_last_app_closes(self) -> None:
        """A video app opens the camera, then closes it: after the grace period the session stops by itself, with the
        restore, and the state says no app used it; the report has the open, close and auto-stop lines."""
        webcam, _ = controller()
        webcam.grace = 0.2
        webcam.listen()
        answer = self.call(webcam)
        until(lambda: webcam.state()["status"] == "streaming" and webcam.state()["calls"] == 1)
        answer.close()
        until(lambda: webcam.state()["status"] == "stopped")
        self.assertEqual(webcam.state()["ended"], "no app")
        self.assertEqual(webcam.report.ended, "stopped")  # the normal end: recording stopped, settings back
        lines = [text for _, text in webcam.report.lines]
        for start in ("open: a video app", "close: a video app left, 0 calls", "auto-stop:", "end: recording stopped"):
            self.assertTrue(any(line.startswith(start) for line in lines), start)

    def test_a_refused_app_stops_it_too(self) -> None:
        """macOS refused the app (033): the extension's request opens and closes before any picture; the session it
        started still stops after the grace period."""
        webcam, _ = controller()
        webcam.grace = 0.2
        webcam.listen()
        port = int(webcam.state()["address"].rsplit(":", 1)[1])
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/stream.mjpg", headers={"Host": "127.0.0.1", "User-Agent": W.CAMERA_DEVICE})
        conn.close()
        until(lambda: webcam.state()["status"] == "stopped")
        self.assertEqual(webcam.state()["ended"], "no app")

    def test_an_open_during_a_close_keeps_it(self) -> None:
        """A second app's request is counted open, but not yet reading, when the first app's close is handled (CI run
        49949334102): it reads by the end of the grace period, so the session goes on."""
        webcam, _ = controller()
        webcam.grace = 0.3
        webcam.listen()
        first = self.call(webcam)
        until(lambda: webcam.state()["status"] == "streaming")
        webcam._open(W.CAMERA_DEVICE)  # the second app's open, before its stream counts it
        first.close()
        until(lambda: any(text.startswith("close:") for _, text in webcam.report.lines))
        webcam.report.active[f"127.0.0.1 {W.CAMERA_DEVICE}"] += 1  # now it reads
        time.sleep(1.0)
        self.assertEqual(webcam.state()["status"], "streaming")
        webcam.report.active[f"127.0.0.1 {W.CAMERA_DEVICE}"] -= 1
        webcam.stop()

    def test_an_app_switch_keeps_it(self) -> None:
        """One app closes and another opens within the grace period: the session goes on; a running OBS keeps it."""
        webcam, _ = controller()
        webcam.grace = 0.5
        webcam.listen()
        first = self.call(webcam)
        until(lambda: webcam.state()["status"] == "streaming")
        first.close()
        second = self.call(webcam)
        time.sleep(1.0)
        self.assertEqual(webcam.state()["status"], "streaming")
        obs = self.call(webcam, "OBS")
        second.close()
        time.sleep(1.0)
        self.assertEqual(webcam.state()["status"], "streaming")
        self.assertFalse(any("auto-stop" in text for _, text in webcam.report.lines))
        obs.close()
        until(lambda: webcam.state()["status"] == "stopped")

    def test_start_with_no_app_waits_for_one(self) -> None:
        """Start pressed before any app opens the camera (the user then chooses it in the call): no auto-stop; a Stop
        is "" in ``ended``; a new Start after Stop is not stopped by a close of the earlier session."""
        webcam, _ = controller()
        webcam.grace = 0.1
        webcam.start()
        until(lambda: webcam.state()["status"] == "streaming")
        time.sleep(0.5)
        self.assertEqual(webcam.state()["status"], "streaming")
        webcam.stop()
        self.assertEqual(webcam.state()["ended"], "")

    def test_paused_without_frames(self) -> None:
        """A6: streaming with the last frame over a second old reads as paused."""
        webcam, _ = controller()
        webcam.start()
        until(lambda: webcam.state()["status"] == "streaming" and webcam.report.frames)
        self.assertFalse(webcam.state()["paused"])
        assert webcam.began is not None
        webcam.began -= 5.0
        self.assertTrue(webcam.state()["paused"])
        webcam.stop()

    def test_size_waits_for_the_next_session(self) -> None:
        """A10: a running session keeps its size; the choice is checked."""
        webcam, _ = controller()
        webcam.start(1280)
        webcam.choose(640)
        self.assertEqual(webcam.width, 1280)
        webcam.stop()
        webcam.choose(640)
        self.assertEqual(webcam.width, 640)
        with self.assertRaises(ValueError):
            webcam.choose(1000)

    def test_width_is_checked(self) -> None:
        """Only the three widths."""
        webcam, _ = controller()
        with self.assertRaises(ValueError):
            webcam.start(1000)


class Server(unittest.TestCase):
    """``/api/webcam`` and ``/webcam/stream.mjpg``."""

    def setUp(self) -> None:
        """An app with the fake webcam."""
        self.folder = tempfile.TemporaryDirectory()
        static = Path(self.folder.name)
        (static / "index.html").write_text("<!doctype html>")
        self.webcam, _ = controller()
        self.server = Running(
            serve.App(
                RepoPaths(ROOT),
                static=static,
                list_cards=lambda: [],
                webcam=self.webcam,
            )
        )

    def tearDown(self) -> None:
        """Stop the webcam and the server."""
        self.webcam.stop()
        self.server.close()
        self.folder.cleanup()

    def test_start_then_stream_then_stop(self) -> None:
        """Start, a JPEG part from the stream (no token, as OBS), stop."""
        status, _ = self.server.request(
            "POST", "/api/webcam", {"action": "start", "width": 640}
        )
        self.assertEqual(status, 202)
        until(
            lambda: json.loads(self.server.request("GET", "/api/webcam")[1])["status"]
            == "streaming"
        )
        conn = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=5)
        conn.request(
            "GET",
            "/webcam/stream.mjpg",
            headers={"Host": f"127.0.0.1:{self.server.port}"},
        )
        answer = conn.getresponse()
        self.assertEqual(answer.status, 200)
        self.assertIn(b"image/jpeg", answer.fp.readline() + answer.fp.readline())
        state = json.loads(self.server.request("GET", "/api/webcam")[1])
        self.assertEqual(
            state["viewers"], 1
        )  # OBS counts; the page's own preview would not
        answer.close()
        conn.close()
        call = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=5)
        call.request(
            "GET",
            "/webcam/stream.mjpg",
            headers={"Host": f"127.0.0.1:{self.server.port}", "User-Agent": W.CAMERA_DEVICE},
        )
        reply = call.getresponse()
        reply.fp.readline()
        until(lambda: json.loads(self.server.request("GET", "/api/webcam")[1])["calls"] == 1)
        until(lambda: json.loads(self.server.request("GET", "/api/webcam")[1])["viewers"] == 0)  # OBS left; not OBS
        reply.close()
        call.close()
        self.server.request("POST", "/api/webcam", {"action": "stop"})
        until(
            lambda: json.loads(self.server.request("GET", "/api/webcam")[1])["status"]
            == "stopped"
        )

    def test_the_report_has_the_temperature_samples(self) -> None:
        """``/api/webcam/report`` gives the session's report, with its samples, to a caller with the token."""
        self.server.request("POST", "/api/webcam", {"action": "start"})
        until(
            lambda: self.webcam.status == "streaming"
            and bool(self.webcam.report.samples)
        )
        status, body = self.server.request("GET", "/api/webcam/report")
        self.assertEqual(status, 200)
        report = json.loads(body)
        self.assertEqual(report["samples"][0]["state"], "SAFE")
        self.assertEqual(
            self.server.request("GET", "/api/webcam/report", token=False)[0], 403
        )

    def test_needs_the_token_and_an_action(self) -> None:
        """No token: 403; no action: 400."""
        self.assertEqual(
            self.server.request(
                "POST", "/api/webcam", {"action": "start"}, token=False
            )[0],
            403,
        )
        self.assertEqual(
            self.server.request("POST", "/api/webcam", {"action": "dance"})[0], 400
        )

    def test_celsius(self) -> None:
        """The last sample's body temperature while a session runs; none without a session."""
        self.webcam.report.samples.append({"at": 60.0, "body_celsius": 31.4})
        self.assertIsNone(self.webcam.state()["celsius"])
        self.webcam.status = "streaming"
        self.assertEqual(self.webcam.state()["celsius"], 31.4)
        self.webcam.status = "stopped"

    def test_mirror(self) -> None:
        """POST mirror sets it, also for the next session; the state shows it."""
        status, body = self.server.request("POST", "/api/webcam", {"action": "mirror", "on": True})
        self.assertEqual((status, json.loads(body)["mirror"]), (202, True))
        self.server.request("POST", "/api/webcam", {"action": "mirror", "on": False})
        self.assertFalse(self.webcam.mirror)

    def test_menubar_calls_do_not_keep_it_alive(self) -> None:
        """B1: the menu bar app's calls (its header) leave the page's last call and page_seen as they were."""
        app = self.server.app
        app.last_seen = 0.0
        status, _ = self.server.request("GET", "/api/webcam", headers={serve.MENUBAR_HEADER: "menubar"})
        self.assertEqual((status, app.last_seen, app.page_seen), (200, 0.0, False))
        self.server.request("GET", "/api/webcam")
        self.assertTrue(app.page_seen)

    def test_a_recent_call_is_not_idle(self) -> None:
        """A video app opened the camera less than CALL_HOLD s ago (a session that ended in an error): not idle."""
        app = self.server.app
        app.last_seen = 0.0
        self.webcam.last_call = 1000.0
        self.assertFalse(app.idle(1000.0 + serve.CALL_HOLD - 1, limit=10))
        self.assertTrue(app.idle(1000.0 + serve.CALL_HOLD + 1, limit=10))

    def test_streaming_is_never_idle(self) -> None:
        """The app does not close itself while the webcam streams."""
        self.server.request("POST", "/api/webcam", {"action": "start"})
        until(lambda: self.webcam.status == "streaming")
        self.assertFalse(self.server.app.idle(time.monotonic() + 3600))


class Close(unittest.TestCase):
    """Close the installer ends the webcam's session, so the camera's settings come back (story S2), and unloads the
    camera agent."""

    def test_closing_the_app_stops_the_webcam(self) -> None:
        import threading
        from unittest import mock

        webcam, _ = controller()
        apps: list[serve.App] = []
        real = serve.App

        def app(*args: object, **kwargs: object) -> serve.App:
            made = real(*args, **kwargs)  # type: ignore[arg-type]
            apps.append(made)
            return made

        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "index.html").write_text("<!doctype html>")
            paths = mock.Mock(app=Path(folder))
            with (
                mock.patch.object(serve, "make_webcam", return_value=webcam),
                mock.patch.object(serve, "app_owns_agent", return_value=True),
                mock.patch.object(macptp, "agent_uninstall", return_value=[]) as unloaded,
                mock.patch.object(
                    serve,
                    "App",
                    side_effect=lambda paths, webcam, device: app(
                        RepoPaths(ROOT), static=Path(folder), webcam=webcam
                    ),
                ),
            ):
                quiet = io.StringIO()

                def run() -> None:
                    with contextlib.redirect_stdout(quiet):
                        serve.serve(paths, browser=False)

                running = threading.Thread(target=run)
                running.start()
                until(lambda: bool(apps))
                webcam.start()
                until(lambda: webcam.status == "streaming")
                apps[0].quit.set()
                running.join(15)
        self.assertFalse(running.is_alive())
        self.assertEqual(webcam.status, "stopped")
        unloaded.assert_called_once_with()  # the app's quit unloads the camera agent

    def test_a_start_with_tethering_beats_a_video_app_that_is_open(self) -> None:
        """``--tether``: the run holds the camera before the stream's address answers, and the server's end stops it."""
        import threading
        from unittest import mock

        from fakecam import FakeCamera

        webcam, _ = controller()
        camera = FakeCamera({})
        apps: list[serve.App] = []
        users: list[str] = []
        real, listen = serve.App, webcam.listen

        def app(paths: object, webcam: W.Controller, device: object) -> serve.App:
            apps.append(real(RepoPaths(ROOT), static=Path(folder), webcam=webcam, open_camera=camera.link))
            return apps[-1]

        def first(tries: int = 1) -> bool:
            users.append(apps[0].camera_user())  # who has the camera when a video app can first ask
            return listen(tries)

        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "index.html").write_text("<!doctype html>")
            with (
                mock.patch.object(serve, "make_webcam", return_value=webcam) as made,
                mock.patch.object(serve, "app_owns_agent", return_value=False),
                mock.patch.object(serve, "TETHER_AVAILABLE", True),
                mock.patch.object(serve.macptp, "JOURNAL", Path(folder) / "restore.json"),
                mock.patch.object(webcam, "listen", first),
                mock.patch.object(serve, "App", side_effect=app),
            ):

                def run() -> None:
                    with contextlib.redirect_stdout(io.StringIO()):
                        paths = mock.Mock(app=Path(folder))
                        serve.serve(paths, background=True, tether=Path(folder) / "Shoot", only="raw")

                running = threading.Thread(target=run)
                running.start()
                try:
                    until(lambda: bool(users))
                    until(lambda: apps[0].tether is not None and apps[0].tether.status == "connected")
                    webcam._open(W.CAMERA_DEVICE)
                    self.assertEqual((webcam.problem, webcam.thread), ("busy", None))
                finally:
                    apps[0].quit.set()
                    running.join(20)
        self.assertFalse(running.is_alive())
        self.assertFalse(made.call_args.kwargs["listen"])
        self.assertEqual(users, ["tether"])
        run_ = apps[0].tether
        assert run_ is not None
        self.assertEqual((run_.only, run_.status), ("raw", "stopped"))
        self.assertTrue(camera.connected and camera.connected.closed)



class Reports(unittest.TestCase):
    """Each session's report is saved when it ends, so it outlives a server that exits right after (camera task 035)."""

    def newest(self, folder: str) -> dict[str, Any]:
        """The newest saved report."""
        files = sorted(Path(folder).glob("*.json"))
        self.assertTrue(files)
        loaded: dict[str, Any] = json.loads(files[-1].read_text())
        return loaded

    def test_auto_stop_then_exit_saves_a_complete_report(self) -> None:
        """A video app closes the camera, the auto-stop begins and the server exits at once: the report holds the
        whole session (ended no app, free bytes before and after, the end line)."""
        import threading
        from unittest import mock

        webcam, _ = controller()
        webcam.grace = 0.2
        apps: list[serve.App] = []
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as saved:
            webcam.reports = Path(saved)
            (Path(folder) / "index.html").write_text("<!doctype html>")
            real = serve.App

            def made(webcam: W.Controller) -> serve.App:
                apps.append(real(RepoPaths(ROOT), static=Path(folder), webcam=webcam))
                return apps[-1]

            with (
                mock.patch.object(serve, "make_webcam", return_value=webcam),
                mock.patch.object(serve, "app_owns_agent", return_value=False),
                mock.patch.object(
                    serve,
                    "App",
                    side_effect=lambda paths, webcam, device: made(webcam),
                ),
            ):

                def run() -> None:
                    with contextlib.redirect_stdout(io.StringIO()):
                        serve.serve(mock.Mock(app=Path(folder)), browser=False, background=True)

                running = threading.Thread(target=run)
                running.start()
                until(lambda: bool(apps))
                try:
                    webcam.listen()  # make_webcam's listen
                    answer = Controller.call(self, webcam)  # type: ignore[arg-type]
                    until(lambda: webcam.state()["status"] == "streaming")
                    answer.close()
                    until(lambda: any(t.startswith("auto-stop:") for _, t in webcam.report.lines))
                finally:
                    apps[0].quit.set()  # the server exits while the auto-stop runs, as in task 035
                    running.join(15)
            self.assertFalse(running.is_alive())
            data = self.newest(saved)
        self.assertEqual(data["state"]["status"], "stopped")
        self.assertEqual(data["state"]["ended"], "no app")
        report = data["report"]
        self.assertIsNotNone(report["free_before"])
        self.assertEqual(report["free_before"], report["free_after"])
        lines = [text for _, text in report["lines"]]
        for start in ("open: a video app", "auto-stop:", "end: recording stopped", "report: "):
            self.assertTrue(any(line.startswith(start) for line in lines), start)

    def test_an_error_saves_a_report(self) -> None:
        """No camera: the session ends in an error, and its report is saved with the error."""
        webcam, _ = controller(missing=True)
        with tempfile.TemporaryDirectory() as saved:
            webcam.reports = Path(saved)
            webcam.start()
            until(lambda: webcam.state()["status"] == "error")
            assert webcam.thread is not None
            webcam.thread.join(5)
            data = self.newest(saved)
        self.assertEqual(data["state"]["status"], "error")
        self.assertIn("plug the cable in", data["state"]["error"])

    def test_keeps_the_newest(self) -> None:
        """Older reports go: the folder keeps the newest ``REPORTS_KEEP``."""
        webcam, _ = controller()
        with tempfile.TemporaryDirectory() as saved:
            webcam.reports = Path(saved)
            for n in range(W.REPORTS_KEEP + 5):
                (Path(saved) / f"2026-01-01T00-00-{n:02d}Z.json").write_text("{}")
            webcam.started = "2026-12-16T13-27-43Z"
            webcam.save_report()
            names = sorted(path.name for path in Path(saved).glob("*.json"))
        self.assertEqual(len(names), W.REPORTS_KEEP)
        self.assertEqual(names[0], "2026-01-01T00-00-06Z.json")
        self.assertEqual(names[-1], "2026-12-16T13-27-43Z.json")


class Firmware(unittest.TestCase):
    """The installer's own build counts when it is a webcam build; the sentence says what to install."""

    def test_the_release_build_and_its_date(self) -> None:
        from dataclasses import replace

        from epm2mod import cammovie

        paths = RepoPaths(ROOT)
        webcam = replace(
            paths.build("webcam-2"), label="2026.12.20"
        )  # a release stamps its own date
        firmware = serve.webcam_firmware(webcam)
        self.assertTrue(firmware.installer)
        self.assertEqual(
            firmware.need, "2026.12.20"
        )  # the name comes from the shipped build (X5)
        self.assertIn(
            "write EPM2Mod 2026.12.20 to the card with this installer", firmware.fix
        )
        other = serve.webcam_firmware(paths.pinned_build())
        if not cammovie.webcam_build(paths.pinned_build().specs):
            self.assertEqual(other, cammovie.Firmware())
            self.assertFalse(other.installer)
            self.assertNotIn("webcam-2", other.fix)


class Signals(unittest.TestCase):
    def test_windows_has_no_sighup(self) -> None:
        """Windows: SIGTERM only, and no error (the installer must start there; CI windows-2025 2026-12-13)."""
        from types import SimpleNamespace
        from unittest import mock

        handled: list[int] = []
        windows = SimpleNamespace(
            SIGTERM=15, signal=lambda number, handler: handled.append(number)
        )
        app = mock.Mock()
        with mock.patch.object(serve, "signal", windows):
            serve.stop_on_signals(app)
        self.assertEqual(handled, [15])


class NoWebcam(unittest.TestCase):
    """A folder that cannot drive a camera says so."""

    def test_macos_only(self) -> None:
        """Another system gets no webcam this round; macOS with a checkout does."""
        from unittest import mock

        with mock.patch.object(serve.sys, "platform", "linux"):
            self.assertIsNone(serve.make_webcam(RepoPaths(ROOT)))
        with mock.patch.object(serve.sys, "platform", "darwin"), mock.patch.object(
            macptp, "end_stale", return_value=[]
        ) as ended, mock.patch.object(macptp, "agent_start", return_value=[]) as started:
            with mock.patch.dict(serve.os.environ, {"EPM2MOD_APP": ""}):
                self.assertIsNotNone(serve.make_webcam(RepoPaths(ROOT)))
            # a server from a checkout (the camera runs over ssh) leaves the agent and other servers alone
            ended.assert_not_called()
            started.assert_not_called()
            with mock.patch.dict(serve.os.environ, {"EPM2MOD_APP": "/Applications/EPM2Mod.app"}):
                self.assertIsNotNone(serve.make_webcam(RepoPaths(ROOT)))
        ended.assert_called_once_with()
        started.assert_called_once_with()

    def test_unavailable(self) -> None:
        """status unavailable."""
        with tempfile.TemporaryDirectory() as folder:
            server = Running(
                serve.App(RepoPaths(ROOT), static=Path(folder), list_cards=lambda: [])
            )
            try:
                self.assertEqual(
                    json.loads(server.request("GET", "/api/webcam")[1])["status"],
                    "unavailable",
                )
            finally:
                server.close()


class CameraLifecycle(unittest.TestCase):
    """Run the real HTTP handlers over memory streams, without binding a port."""

    def setUp(self) -> None:
        self.camera, _ = controller()
        self.app = serve.App(RepoPaths(ROOT), static=ROOT, webcam=self.camera)
        self.addCleanup(self.camera.stop)
        listen = mock.patch.object(self.camera, "listen", return_value=True)
        listen.start()
        self.addCleanup(listen.stop)

    def request(self, path: str, action: str = "", site: str = "") -> bytes:
        """Pass an HTTP request through the app or the standalone stream handler."""
        handler = type("Local", (serve.Handler,), {"app": self.app, "port": 8484})
        if path.startswith("/stream."):
            with mock.patch.object(W, "_Server") as server:
                W.serve(self.camera.latest, self.camera.report, 8484, self.camera.stream_to)
                handler = server.call_args.args[1]
        body = json.dumps({"action": action}) if action else ""
        method = "POST" if action else "GET"
        headers = f"Sec-Fetch-Site: {site}\r\n" if site else ""
        raw = (
            f"{method} {path} HTTP/1.0\r\nHost: localhost:8484\r\n{headers}"
            f"X-EPM2-Token: {self.app.token}\r\nContent-Length: {len(body)}\r\n\r\n{body}"
        )
        sock = mock.Mock()
        sock.makefile.return_value = io.BytesIO(raw.encode())
        output = bytearray()
        sock.sendall.side_effect = output.extend
        handler(sock, ("127.0.0.1", 1), mock.Mock())
        return bytes(output)

    def test_all_stream_routes(self) -> None:
        for path in ("/webcam/stream.mjpg", "/stream.mjpg", "/stream.h264"):
            with self.subTest(path=path), mock.patch.object(self.camera, "stream_to") as send:
                self.assertIn(b"403", self.request(path, site="cross-site"))
                send.assert_not_called()
                self.request(path, site="same-origin")
                self.request(path)
                self.assertEqual(send.call_count, 2)

    @case("tethering", "While I tether from the app, the webcam does not take the camera.", covers=["tethering/video-app"])
    def test_tether_excludes_explicit_and_automatic_start_and_setup(self) -> None:
        self.app.tether = mock.Mock(status="connected")
        for action in ("start", "check"):
            self.assertIn(b"Tethered shooting", self.request("/api/webcam", action))
        self.camera._open(W.CAMERA_DEVICE)
        self.assertEqual(self.camera.problem, "busy")
        self.assertIsNone(self.camera.thread)

    def test_setup_excludes_both_starts_and_tether(self) -> None:
        release = threading.Event()
        with mock.patch.object(self.camera, "_check", side_effect=release.wait), mock.patch.object(
            serve, "TETHER_AVAILABLE", True
        ):
            try:
                self.assertIn(b"202", self.request("/api/webcam", "check"))
                self.assertIn(b"checking", self.request("/api/webcam", "start"))
                self.camera._open(W.CAMERA_DEVICE)
                self.assertIsNone(self.camera.thread)
                with self.assertRaisesRegex(ValueError, "using the camera"):
                    self.app.tether_start({"folder": str(ROOT)})
            finally:
                release.set()

    def test_open_during_idle_shutdown_restarts(self) -> None:
        camera = self.camera
        camera.grace = 0
        camera.start()
        until(lambda: camera.status == "streaming")
        entered, release = threading.Event(), threading.Event()
        stop = camera.stop

        def slow_stop() -> None:
            entered.set()
            release.wait(5)
            stop()

        with mock.patch.object(camera, "stop", slow_stop):
            old = camera.stop_event
            idle = threading.Thread(target=camera._idle_stop, args=(camera.opens, old))
            idle.start()
            self.assertTrue(entered.wait(5))
            opening = threading.Thread(target=camera._open, args=(W.CAMERA_DEVICE,))
            opening.start()
            release.set()
            idle.join(5)
            opening.join(5)
        self.assertIsNot(old, camera.stop_event)
        until(lambda: camera.status == "streaming")

    def test_stop_forgets_both_formats_and_readers_resume(self) -> None:
        camera = self.camera
        latest = camera.latest
        key = b"\x00\x00\x01\x65"
        camera.start()
        until(lambda: camera.status == "streaming")
        latest.put(b"old")
        latest.add(key)
        camera.stop()
        number, count = latest.number, latest.count
        self.assertIsNone(latest.wait(0, 0))
        self.assertIsNone(latest.units(0, 0))
        latest.put(b"between")
        latest.add(key)
        with mock.patch.object(W, "run", side_effect=lambda *args, **kw: camera.stop_event.wait(5)):
            camera.start()
            self.assertIsNone(latest.wait(0, 0))
            self.assertIsNone(latest.units(0, 0))
            latest.put(b"new")
            latest.add(key + b"new")
            for after in (0, number):
                self.assertEqual(latest.wait(after, 0), (number + 2, b"new"))
            for after in (0, count):
                self.assertEqual(latest.units(after, 0), (count + 2, [key + b"new"]))
            camera.stop()

    def test_client_snapshot_and_bounded_fps(self) -> None:
        report = self.camera.report
        report.frames = [(i, i / 30, i / 30) for i in range(10000)]
        report.frames[0] = (0, 0, 99999)
        handler = mock.Mock(path="/stream.h264", client_address=("local", 1), headers={"User-Agent": W.CAMERA_DEVICE})
        with W._client(handler, report):
            snapshot = report.snapshot()
            self.assertEqual(self.camera.state()["calls"], 1)
        self.assertEqual(self.camera.state()["calls"], 0)
        self.assertEqual(sum(snapshot["active"].values()), 1)
        self.assertEqual(self.camera.state()["fps"], 30)
        self.assertEqual(len(report.frames), 10000)


if __name__ == "__main__":
    unittest.main()
