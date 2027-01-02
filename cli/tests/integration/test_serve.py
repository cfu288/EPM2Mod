"""Tests of the local app, ``epm2mod.serve``.

    uv run --directory cli pytest tests/integration/test_serve.py

``EndToEndTests`` needs the stock firmware file and is skipped without it.
"""

from __future__ import annotations

import http.client
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import support  # noqa: E402
from support import ROOT, write_manifest  # noqa: E402

from epm2mod import camdevice, camera_steps, camtether, cards, cli, pipeline, serve, stock  # noqa: E402
from epm2mod.builds import pinned_description  # noqa: E402
from epm2mod.cardio import Content, Planned  # noqa: E402
from epm2mod.cards import Card  # noqa: E402
from epm2mod.errors import BuildError  # noqa: E402
from epm2mod.hashing import sha256_bytes  # noqa: E402
from epm2mod.looks import lookfile, records  # noqa: E402
from epm2mod.paths import MANIFEST, RepoPaths  # noqa: E402

PATHS = RepoPaths(ROOT)
HAVE_STOCK = stock.stock_path(PATHS, stock.EPM2_V16).is_file()


class Running:
    """An app's server on a free port, in a thread."""

    def __init__(self, app: serve.App) -> None:
        self.app = app
        self.httpd = serve.server(app)
        self.port = self.httpd.server_port
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()

    def request(
        self,
        method: str,
        path: str,
        body: Any = None,
        headers: dict[str, str] | None = None,
        token: bool = True,
    ) -> tuple[int, bytes]:
        """Send a request; the token and Host are this server's unless changed."""
        sent = {"Host": f"127.0.0.1:{self.port}"}
        if token:
            sent["X-EPM2-Token"] = self.app.token
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            sent["Content-Type"] = "application/json"
        sent.update(headers or {})
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            connection.request(method, path, body=data, headers=sent)
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def wait(self) -> dict[str, Any]:
        """Return the state of the last job when it is done."""
        for _ in range(3000):
            status, data = self.request("GET", "/api/job")
            state = json.loads(data)
            if state and state["done"]:
                return dict(state)
            time.sleep(0.02)
        raise AssertionError("the job did not end")


def outcome(files: dict[str, bytes], films: bool) -> pipeline.Outcome:
    """Return the outcome of a job that made ``files``, by their path on the card."""
    roles = {"DCOLYMP/E1019999.BIN": "firmware", "EPM2LOOK.BIN": "films"}
    return pipeline.Outcome(
        tuple(
            Planned(Path(name), roles[name], Content.of(data), False)
            for name, data in files.items()
        ),
        steps=tuple(
            camera_steps.flash_steps(
                films=films, firmware="Body : 1.6", art_shows="Portra 400 in ART 1."
            )
        ),
    )


class FakeRunner:
    """A job runner that records its arguments and returns fixed files."""

    def __init__(self) -> None:
        self.calls: list[tuple[list[str], Path | None]] = []
        self.release = threading.Event()
        self.release.set()

    def __call__(self, paths, choices, card, log, step, no_stabilizer, own):  # type: ignore[no-untyped-def]
        self.calls.append((choices, card))
        self.no_stabilizer = no_stabilizer
        log("1/5 stock firmware: ok")
        step(1)
        self.release.wait(10)
        if choices == ["ART3=c200"]:
            raise BuildError("the card is full")
        files = {"DCOLYMP/E1019999.BIN": b"firmware", "EPM2LOOK.BIN": b"x"}
        return outcome(files, True)


class ServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        static = Path(self.folder.name) / "app"
        static.mkdir()
        (static / "index.html").write_text("<!doctype html><title>app</title>")
        (static / "app.js").write_text("console.log(1)")
        (Path(self.folder.name) / "secret.txt").write_text("secret")
        self.card = Card(Path(self.folder.name) / "card", "CARD", 32, 16)
        self.runner = FakeRunner()
        app = serve.App(
            PATHS,
            static=static,
            list_cards=lambda: [self.card],
            job_runner=self.runner,
        )
        self.server = Running(app)
        self.out = io.StringIO()
        self.quiet = redirect_stdout(self.out)
        self.quiet.__enter__()

    def tearDown(self) -> None:
        self.quiet.__exit__(None, None, None)
        self.server.close()
        self.folder.cleanup()

    def test_the_page_and_its_files_are_served(self) -> None:
        status, data = self.server.request("GET", "/", token=False)
        self.assertEqual((status, data[:15]), (200, b"<!doctype html>"))
        status, data = self.server.request("GET", "/app.js", token=False)
        self.assertEqual((status, data), (200, b"console.log(1)"))
        for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/missing.js"):
            status, data = self.server.request("GET", path, token=False)
            self.assertEqual(status, 404, path)
            self.assertNotIn(b"secret", data)

    def test_the_api_needs_the_token_and_this_host(self) -> None:
        status, data = self.server.request("GET", "/api/build")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data)["name"], pinned_description(PATHS).name)
        for kwargs in (
            {"token": False},
            {"headers": {"X-EPM2-Token": "wrong"}},
            {"headers": {"Host": "evil.example:80"}},
            {"headers": {"Host": f"evil.example:{self.server.port}"}},
            {"headers": {"Origin": "https://evil.example"}},
        ):
            status, _ = self.server.request("GET", "/api/cards", **kwargs)  # type: ignore[arg-type]
            self.assertEqual(status, 403, kwargs)
        status, _ = self.server.request(
            "GET", "/", token=False, headers={"Host": "evil.example"}
        )
        self.assertEqual(status, 403)
        status, _ = self.server.request("OPTIONS", "/api/make")
        self.assertEqual(status, 403)
        status, _ = self.server.request(
            "GET", "/api/build", headers={"Host": f"localhost:{self.server.port}"}
        )
        self.assertEqual(status, 200)

    def test_a_job_makes_the_files_and_the_zip(self) -> None:
        status, data = self.server.request("GET", "/api/zip")
        self.assertEqual(status, 404)
        status, data = self.server.request(
            "POST",
            "/api/make",
            {"firmware": "epm2mod", "choices": ["ART2=velvia"], "card": None},
        )
        self.assertEqual(status, 202, data)
        state = self.server.wait()
        self.assertEqual(
            (state["error"], state["sha256"]), (None, sha256_bytes(b"firmware"))
        )
        self.assertEqual(
            [step["id"] for step in state["camera_steps"]][-2:],
            ["load-films", "check-art"],
        )
        self.assertEqual(len(state["slots"]), 12)  # the fake job's look pack has no film
        self.assertEqual(
            state["slots"][5], {"art": 6, "entry": "Pin Hole", "film": None}
        )
        self.assertEqual(state["lines"], ["1/5 stock firmware: ok"])
        self.assertEqual((state["step"], state["steps"]), (1, 5))
        self.assertEqual(self.runner.calls, [(["ART2=velvia"], None)])
        status, data = self.server.request("GET", "/api/zip")
        self.assertEqual(status, 200)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(
                archive.namelist(), ["DCOLYMP/E1019999.BIN", "EPM2LOOK.BIN"]
            )
            self.assertEqual(archive.read("DCOLYMP/E1019999.BIN"), b"firmware")
        self.assertFalse(self.runner.no_stabilizer)

    def test_no_stabilizer_reaches_the_install_only_with_epm2mod(self) -> None:
        body = {"firmware": "epm2mod", "choices": [], "card": None}
        status, data = self.server.request(
            "POST", "/api/make", {**body, "no_stabilizer": True}
        )
        self.assertEqual(status, 202, data)
        self.server.wait()
        self.assertTrue(self.runner.no_stabilizer)
        for wrong in ({"firmware": "original"}, {"no_stabilizer": "yes"}):
            with self.subTest(wrong=wrong):
                status, _ = self.server.request(
                    "POST", "/api/make", {**body, "no_stabilizer": True, **wrong}
                )
                self.assertEqual(status, 400)

    def test_the_card_list_marks_a_camera_card(self) -> None:
        _, data = self.server.request("GET", "/api/cards")
        self.assertIs(json.loads(data)[0]["camera"], False)
        (self.card.path / "DCIM" / "100OLYMP").mkdir(parents=True)
        _, data = self.server.request("GET", "/api/cards")
        self.assertIs(json.loads(data)[0]["camera"], True)

    def test_a_listed_card_is_used_and_an_unlisted_one_refused(self) -> None:
        status, data = self.server.request("GET", "/api/cards")
        self.assertEqual(json.loads(data)[0]["path"], str(self.card.path))
        for card in ("/", str(Path(self.folder.name)), 3):
            status, data = self.server.request(
                "POST",
                "/api/make",
                {"firmware": "epm2mod", "choices": [], "card": card},
            )
            self.assertEqual(status, 400, card)
        self.assertEqual(self.runner.calls, [])
        status, _ = self.server.request(
            "POST",
            "/api/make",
            {"firmware": "epm2mod", "choices": [], "card": str(self.card.path)},
        )
        self.assertEqual(status, 202)
        self.server.wait()
        self.assertEqual(self.runner.calls, [([], self.card.path)])

    def test_the_original_firmware_runs_the_restore(self) -> None:
        calls: list[Path | None] = []

        def restore(paths, card, log, step):  # type: ignore[no-untyped-def]
            calls.append(card)
            step(1)
            step(2)
            return outcome({"DCOLYMP/E1019999.BIN": b"stock"}, False)

        self.server.app.run_restore = restore
        status, _ = self.server.request(
            "POST", "/api/make", {"firmware": "original", "choices": [], "card": None}
        )
        self.assertEqual(status, 202)
        state = self.server.wait()
        self.assertEqual(
            (state["firmware"], state["step"], state["steps"], state["files"]),
            ("original", 2, 2, ["DCOLYMP/E1019999.BIN"]),
        )
        self.assertEqual((calls, self.runner.calls), ([None], []))

    def test_films_only_runs_the_film_file_job(self) -> None:
        calls: list[tuple[list[str], Path | None, records.Firmware]] = []

        def films(paths, choices, card, firmware, own):  # type: ignore[no-untyped-def]
            calls.append((choices, card, firmware))
            return outcome({"EPM2LOOK.BIN": b"looks"}, True)

        self.server.app.run_films = films
        status, _ = self.server.request(
            "POST",
            "/api/make",
            {
                "firmware": "films",
                "choices": ["ART2=velvia"],
                "card": None,
                "camera_firmware": "2026.12.11",
            },
        )
        self.assertEqual(status, 202)
        state = self.server.wait()
        self.assertEqual(
            (state["firmware"], state["step"], state["steps"], state["files"]),
            ("films", 1, 1, ["EPM2LOOK.BIN"]),
        )
        self.assertEqual((calls, self.runner.calls),
            ([(["ART2=velvia"], None, records.Firmware("2026.12.11", 1))], []),
        )

    def test_ping_keeps_it_alive_and_quit_stops_it(self) -> None:
        app = self.server.app
        app.last_seen = 0.0
        self.assertTrue(app.idle(1000.0, limit=10))
        status, _ = self.server.request("GET", "/api/ping")
        self.assertEqual(status, 200)
        self.assertFalse(app.idle(app.last_seen + 5, limit=10))
        status, _ = self.server.request("GET", "/api/ping", token=False)
        self.assertEqual(status, 403)
        self.assertFalse(app.quit.is_set())
        status, _ = self.server.request("POST", "/api/quit", token=False)
        self.assertEqual(status, 403)
        self.assertFalse(app.quit.is_set())
        status, _ = self.server.request("POST", "/api/quit")
        self.assertEqual(status, 200)
        self.assertTrue(app.quit.is_set())

    def test_a_running_job_is_never_idle(self) -> None:
        self.runner.release.clear()
        status, _ = self.server.request(
            "POST", "/api/make", {"firmware": "epm2mod", "choices": [], "card": None}
        )
        self.assertEqual(status, 202)
        self.assertFalse(self.server.app.idle(10**9, limit=10))
        self.runner.release.set()
        self.server.wait()

    def test_wrong_requests_are_refused(self) -> None:
        for body in (
            {"firmware": "epm2mod", "choices": ["ART2=velvia"]},
            {"firmware": "epm2mod", "choices": ["ART2=nofilm"], "card": None},
            {
                "firmware": "epm2mod",
                "choices": ["ART2=velvia", "ART2=c200"],
                "card": None,
            },
            {"firmware": "epm2mod", "choices": "ART2=velvia", "card": None},
            [],
            {"firmware": "films", "choices": ["ART2=velvia"], "card": None},
            {
                "firmware": "films",
                "choices": ["ART2=velvia"],
                "card": None,
                "camera_firmware": "2026.11.18",
            },
            {
                "firmware": "epm2mod",
                "choices": [],
                "card": None,
                "camera_firmware": "2026.12.11",
            },
        ):
            status, _ = self.server.request("POST", "/api/make", body)
            self.assertEqual(status, 400, body)
        status, _ = self.server.request(
            "POST", "/api/make", None, headers={"Content-Type": "text/plain"}
        )
        self.assertEqual(status, 415)
        self.assertEqual(self.runner.calls, [])

    def test_one_job_at_a_time_and_errors_are_reported(self) -> None:
        self.runner.release.clear()
        body = {"firmware": "epm2mod", "choices": ["ART3=c200"], "card": None}
        status, _ = self.server.request("POST", "/api/make", body)
        self.assertEqual(status, 202)
        status, data = self.server.request("POST", "/api/make", body)
        self.assertEqual(status, 400)
        self.assertIn(b"being made", data)
        self.runner.release.set()
        state = self.server.wait()
        self.assertEqual(state["error"], "the card is full")
        status, _ = self.server.request("GET", "/api/zip")
        self.assertEqual(status, 404)


class TetherTests(unittest.TestCase):
    """The page's tether calls, over the made-up camera of fakecam.py."""

    def setUp(self) -> None:
        from fakecam import FakeCamera

        self.folder = tempfile.TemporaryDirectory()
        self.camera = FakeCamera({"P1010001.JPG": b"old"})
        app = serve.App(
            PATHS, static=Path(self.folder.name), open_camera=self.camera.link, on_usb=lambda: False
        )
        self.server = Running(app)
        self.journal = Path(self.folder.name) / "camera-restore.json"
        journal = mock.patch.object(serve.macptp, "JOURNAL", self.journal)
        journal.start()
        self.addCleanup(journal.stop)
        available = mock.patch.object(serve, "TETHER_AVAILABLE", True)
        available.start()
        self.addCleanup(available.stop)

    def tearDown(self) -> None:
        if self.server.app.tether:
            self.server.app.tether.stop()
        self.server.close()
        self.folder.cleanup()

    def state(self) -> dict[str, Any]:
        status, data = self.server.request("GET", "/api/tether")
        self.assertEqual(status, 200)
        return dict(json.loads(data))

    def until(self, key: str, value: object) -> None:
        for _ in range(3000):
            if self.state()[key] == value:
                return
            time.sleep(0.01)
        raise AssertionError(f"{key} never {value}: {self.state()}")

    def test_start_shoot_and_stop(self) -> None:
        self.assertEqual(self.state()["status"], "idle")
        target = Path(self.folder.name) / "Capture"
        status, _ = self.server.request("POST", "/api/tether/start", {"folder": str(target), "only": "jpeg"})
        self.assertEqual(status, 202)
        self.until("status", "connected")
        status, _ = self.server.request("POST", "/api/tether/start", {"folder": str(target)})
        self.assertEqual(status, 400)  # one run at a time
        self.assertFalse(self.server.app.idle(time.monotonic() + 1e6))
        self.assertEqual(self.server.request("POST", "/api/tether/shoot")[0], 200)
        self.until("photos", 1)
        self.assertEqual(sorted(p.name for p in target.iterdir()), ["P1010101.JPG"])
        self.assertEqual(self.server.request("POST", "/api/tether/stop")[0], 200)
        self.until("status", "stopped")
        self.assertEqual(self.server.request("POST", "/api/tether/stop")[0], 200)
        self.assertEqual(self.server.request("POST", "/api/tether/shoot")[0], 409)

    def test_stop_forgets_an_ended_run(self) -> None:
        """The menu bar app's OK on an error."""
        folder = Path(self.folder.name) / "file"
        folder.write_text("")
        self.server.request("POST", "/api/tether/start", {"folder": str(folder / "Shoot")})
        self.until("status", "failed")
        self.assertIn("is gone", self.state()["error"])
        self.server.request("POST", "/api/tether/stop")
        self.assertEqual(self.state()["status"], "idle")

    def test_the_server_s_end_closes_the_camera(self) -> None:
        self.server.request("POST", "/api/tether/start", {"folder": str(Path(self.folder.name) / "Capture")})
        self.until("status", "connected")
        self.server.app.tether_end()
        assert self.server.app.tether is not None
        self.assertEqual(self.server.app.tether.status, "stopped")
        self.assertTrue(self.camera.connected and self.camera.connected.closed)

    def test_a_start_restores_what_a_killed_run_left(self) -> None:
        """A killed `camera tether --raw-jpeg --debug-log` left its settings: the page's Start puts the owner's back."""
        self.camera.settings.update({10: [1, 1], 22: [1, 1], 447: [1, 1]})
        left = {"image quality": [5, 5], "raw with jpeg": [0, 0], "debug log": [0, 0]}
        self.journal.write_text(json.dumps({self.camera.serial: left}))
        self.server.request("POST", "/api/tether/start", {"folder": str(Path(self.folder.name) / "Capture")})
        self.until("status", "connected")
        self.assertEqual([self.camera.settings[i] for i in (10, 22, 447)], [[5, 5], [0, 0], [0, 0]])
        self.assertFalse(self.journal.exists())

    def test_only_on_macos(self) -> None:
        with mock.patch.object(serve, "TETHER_AVAILABLE", False):
            status, data = self.server.request("POST", "/api/tether/start", {"folder": "/tmp/x"})
        self.assertEqual((status, json.loads(data)["error"]), (400, "tethering works on macOS only"))

    def test_wrong_starts_are_refused(self) -> None:
        for body in ({}, {"folder": "relative/path"}, {"folder": "/tmp/x", "only": "tiff"}):
            with self.subTest(body=body):
                self.assertEqual(self.server.request("POST", "/api/tether/start", body)[0], 400)


class MessageTests(unittest.TestCase):
    def test_common_errors_say_what_to_do(self) -> None:
        from epm2mod.errors import CardError, DownloadError

        cases = [
            (
                BuildError(
                    "/Volumes/X/DCOLYMP/E1019999.BIN: cannot be written: Permission denied"
                ),
                "card is locked",
            ),
            (
                BuildError("E1019999.BIN: cannot be written: No space left on device"),
                "card is full",
            ),
            (
                CardError("/Volumes/X: has no DCIM folder. Format the card"),
                "Format the card in the camera",
            ),
            (DownloadError("download failed: timed out"), "internet connection"),
        ]
        for error, words in cases:
            self.assertIn(words, serve.plain_message(error))
            self.assertIn("Try again", serve.plain_message(error))
        self.assertEqual(
            serve.plain_message(BuildError("something else")), "something else"
        )


class CommandTests(unittest.TestCase):
    def test_serve_needs_the_built_page(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (write_manifest(Path(folder), app="app") / "app").mkdir()
            with redirect_stderr(io.StringIO()) as err:
                argv = ["--project", folder, "serve", "--no-browser"]
                self.assertEqual(cli.main(argv), 6)
            self.assertIn("npm run build:app", err.getvalue())


def sandbox(folder: Path) -> RepoPaths:
    """Return a repository whose files are the checkout's, with its own ``build`` folder."""
    for entry in ROOT.iterdir():
        if entry.name not in ("build", MANIFEST):
            (folder / entry.name).symlink_to(entry)
    return RepoPaths(write_manifest(folder))


def stand_in_card(folder: Path) -> Path:
    """Return a folder made to look like a camera card: a DCIM folder in it."""
    (folder / "DCIM").mkdir(parents=True)
    return folder


@support.needs(HAVE_STOCK, support.STOCK_NEEDED)
class EndToEndTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        top = Path(self.folder.name)
        (top / "repo").mkdir()
        self.paths = sandbox(top / "repo")
        self.app_card = stand_in_card(top / "app-card")
        self.cli_card = stand_in_card(top / "cli-card")
        listed = os.pathsep.join(str(card) for card in (self.app_card, self.cli_card))
        env = mock.patch.dict(
            os.environ,
            {cards.TEST_CARDS_ENV: listed},
        )
        env.start()
        self.addCleanup(env.stop)

    def cli(self, *argv: str) -> int:
        """Run the command line in the sandbox project."""
        return cli.main(["--project", str(self.paths.root), *argv])

    def files(self, card: Path) -> list[str]:
        """Return the files on a card, relative to it."""
        return sorted(
            p.relative_to(card).as_posix() for p in card.rglob("*") if p.is_file()
        )

    def test_restore_writes_the_original_firmware(self) -> None:
        (self.app_card / "DCOLYMP").mkdir()
        (self.app_card / "DCOLYMP" / "E1019999.BIN").write_bytes(b"old build")
        steps: list[int] = []
        done = serve.run_restore(
            self.paths, self.app_card, lambda line: None, steps.append
        )
        self.assertEqual(
            (done.files[0].content.sha256, steps), (stock.EPM2_V16.sha256, [1, 2])
        )
        on_card = (self.app_card / "DCOLYMP" / "E1019999.BIN").read_bytes()
        self.assertEqual(on_card, stock.read_stock(PATHS, stock.EPM2_V16))
        self.assertEqual(done.file_data()["DCOLYMP/E1019999.BIN"], on_card)
        out = Path(self.folder.name)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(self.cli("restore", "-o", str(out / "x.BIN")), 0)
            with self.assertRaises(SystemExit):
                self.cli("restore")
        self.assertEqual((out / "x.BIN").read_bytes(), on_card)

    def test_films_only_writes_what_films_set_writes(self) -> None:
        choices = ["ART2=velvia", "ART6=double-x"]
        newest = records.released(self.paths)[-1]
        done = serve.run_films(self.paths, choices, self.app_card, newest)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            films = [word for choice in choices for word in ("--film", choice)]
            argv = ["films", "set", "--card", str(self.cli_card), *films]
            self.assertEqual(self.cli(*argv), 0)
        name = lookfile.CARD_NAME
        on_card = (self.cli_card / name).read_bytes()
        self.assertEqual((self.app_card / name).read_bytes(), on_card)
        self.assertEqual(self.files(self.app_card), [name])
        zipped = serve.run_films(self.paths, choices, None, newest)
        self.assertEqual(zipped.file_data(), {name: on_card})
        self.assertEqual(
            zipped.steps[0].text, f"Copy {name} from the zip to the top of the SD card."
        )

    def test_the_app_writes_what_the_command_line_writes(self) -> None:
        choices = ["ART2=velvia", "ART6=double-x", "ART12=vision3-500t"]
        lines: list[str] = []
        steps: list[int] = []
        done = serve.run_job(
            self.paths, choices, self.app_card, lines.append, steps.append
        )
        self.assertEqual(steps, [1, 2, 3, 4, 5])
        self.assertEqual(
            done.files[0].content.sha256, pinned_description(self.paths).sha256
        )
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            films = [word for choice in choices for word in ("--film", choice)]
            argv = ["install", "--card", str(self.cli_card), *films]
            self.assertEqual(self.cli(*argv), 0)
        names = ["DCOLYMP/E1019999.BIN", lookfile.CARD_NAME]
        for name in names:
            self.assertEqual(
                (self.app_card / name).read_bytes(), (self.cli_card / name).read_bytes()
            )
            self.assertEqual(
                done.file_data()[name], (self.cli_card / name).read_bytes()
            )
        self.assertEqual(self.files(self.app_card), names)

    def test_a_card_written_again_changes_only_its_own_two_files(self) -> None:
        """New, the same again, another firmware in its place, then the firmware only."""
        photo, pack = "DCIM/100OLYMP/P1010001.ORF", lookfile.CARD_NAME
        firmware = "DCOLYMP/E1019999.BIN"
        (self.app_card / photo).parent.mkdir()
        (self.app_card / photo).write_bytes(b"a photo")
        before: dict[str, bytes] = {}
        for choices, no_stabilizer, changed in (
            (["ART2=velvia"], False, {firmware, pack}),
            (["ART2=velvia"], False, set()),
            (["ART2=velvia"], True, {firmware}),
            (["ART2=tri-x"], True, {pack}),
            ([], False, {firmware}),
        ):
            with self.subTest(choices=choices, no_stabilizer=no_stabilizer):
                done = serve.run_job(
                    self.paths,
                    choices,
                    self.app_card,
                    lambda line: None,
                    lambda n: None,
                    no_stabilizer,
                )
                names = self.files(self.app_card)
                now = {name: (self.app_card / name).read_bytes() for name in names}
                self.assertEqual(names, sorted([photo, firmware, pack]))
                self.assertEqual(now[photo], b"a photo")
                differ = {name for name in names if now[name] != before.get(name)}
                self.assertEqual(differ - {photo}, changed)
                written = {
                    file.path.relative_to(self.app_card).as_posix()
                    for file in done.files
                    if not file.unchanged
                }
                self.assertEqual(written, changed)
                app = serve.App(self.paths, static=Path(self.folder.name))
                card = next(c for c in app.cards() if c["path"] == str(self.app_card))
                label = pinned_description(self.paths).label
                self.assertEqual(card["firmware"], label)
                before = now

    def test_with_no_film_install_and_make_write_the_firmware_only(self) -> None:
        serve.run_job(self.paths, [], self.app_card, lambda line: None, lambda n: None)
        pinned = pinned_description(self.paths).name
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(self.cli("install", "--card", str(self.cli_card)), 0)
            self.assertEqual(self.cli("build", "make", pinned), 0)
        name = "DCOLYMP/E1019999.BIN"
        self.assertEqual(self.files(self.cli_card), [name])
        self.assertEqual(self.files(self.app_card), [name])
        self.assertEqual(self.files(self.paths.output), [name, f"{pinned}.BIN"])
        self.assertEqual(
            (self.app_card / name).read_bytes(), (self.cli_card / name).read_bytes()
        )
        self.assertEqual(
            (self.paths.output / name).read_bytes(),
            (self.cli_card / name).read_bytes(),
        )


if __name__ == "__main__":
    unittest.main()


class LabelLink:
    """A link that answers the build label's peek with ``label`` (``None``: a firmware without peek) and nolimit with
    ``nolimit``."""

    def __init__(self, label: str | None, nolimit: int, opened: list[str]) -> None:
        self.label, self.nolimit, self.closed = label, nolimit, False
        opened.append("open")

    def peek(self, address: int, length: int) -> bytes:
        from epm2mod.camlink import StartError

        if self.label is None:
            raise StartError("no peek")
        return self.label.encode("utf-16-le")[:length].ljust(length, b"\0")

    def read(self, code: int, params: list[int]) -> tuple[int, bytes]:
        assert code == 0x948A
        return self.nolimit, b""

    def close(self) -> None:
        self.closed = True


class CameraLabelTests(unittest.TestCase):
    """``label`` of ``GET /api/tether``: the connected camera's build label, for the Film simulations tool."""

    def app(self, label: str | None, on_usb: list[bool]) -> tuple[serve.App, list[str]]:
        opened: list[str] = []
        app = serve.App(
            PATHS,
            static=Path(tempfile.gettempdir()),
            open_camera=lambda: LabelLink(label, 0x2019, opened),
            on_usb=lambda: on_usb[0],
        )
        available = mock.patch.object(serve, "TETHER_AVAILABLE", True)
        available.start()
        self.addCleanup(available.stop)
        return app, opened

    def settled(self, app: serve.App) -> str | None:
        app.camera_label()
        for _ in range(500):
            if not app.reading:
                break
            time.sleep(0.01)
        return app.camera_label()

    def test_the_label_is_read_once_per_plug_in(self) -> None:
        usb = [True]
        app, opened = self.app("2026.11.20", usb)
        self.assertEqual(self.settled(app), "2026.11.20")
        self.assertEqual(opened, ["open"])
        usb[0] = False
        self.assertIsNone(app.camera_label())
        usb[0] = True
        self.assertEqual(self.settled(app), "2026.11.20")
        self.assertEqual(opened, ["open", "open"])

    def test_no_label_and_no_camera(self) -> None:
        app, _ = self.app(None, [True])
        self.assertEqual(self.settled(app), "")
        app, opened = self.app("2027.02.15", [False])
        self.assertIsNone(app.camera_label())
        self.assertEqual(opened, [])

    def test_no_read_while_the_webcam_has_the_camera_or_off_macos(self) -> None:
        app, opened = self.app("2026.11.20", [True])
        app.webcam = mock.Mock(thread=None, checked={"status": "checking"})
        self.assertIsNone(app.camera_label())
        app.webcam = mock.Mock(thread=mock.Mock(is_alive=lambda: True))
        self.assertIsNone(app.camera_label())
        app.webcam = None
        with mock.patch.object(serve, "TETHER_AVAILABLE", False):
            self.assertIsNone(app.camera_label())
        self.assertEqual(opened, [])

    def test_a_start_waits_for_the_read_and_a_stop_starts_none(self) -> None:
        """Start Tethering in the menu while the page reads the label, and OK on an error, then Start again."""
        app, _ = self.app("2026.11.20", [True])
        app.reading = True
        threading.Timer(0.3, lambda: setattr(app, "reading", False)).start()
        with mock.patch.object(app, "_tether_run"):
            self.assertEqual(app.tether_start({"folder": tempfile.gettempdir()})["status"], "waiting")
        app.tether = None
        running = Running(app)
        self.addCleanup(running.close)
        self.assertEqual(json.loads(running.request("POST", "/api/tether/stop")[1]), {"ok": True})
        self.assertFalse(app.reading)


class WebcamStateTests(unittest.TestCase):
    """``GET /api/webcam`` in the setup: step 1 follows the camera on the bus (experiments/2026-12-16-menubar)."""

    def app(self, usb: list[bool], macos: int = 15) -> serve.App:
        app = serve.App(
            PATHS,
            static=Path(tempfile.gettempdir()),
            on_usb=lambda: usb[0],
            device=camdevice.Device(None, macos),
        )
        webcam = mock.Mock(lock=threading.Lock(), checked={"status": "ok", "error": "", "problem": ""}, thread=None)
        webcam.state = lambda: {"check": dict(webcam.checked)}
        app.webcam = webcam
        return app

    def test_camera_leaves_and_comes_back(self) -> None:
        """A passed check stays while the camera is there; it is cleared when the camera leaves and stays cleared
        when it comes back, so the page checks it again."""
        usb = [True]
        app = self.app(usb)
        self.assertEqual(
            app.webcam_state(), {"check": {"status": "ok", "error": "", "problem": ""}, "camera": True, "user": "", "tether": None}
        )
        usb[0] = False
        self.assertEqual(app.webcam_state()["check"]["status"], "")
        self.assertFalse(app.webcam_state()["camera"])
        usb[0] = True
        self.assertEqual(
            app.webcam_state(), {"check": {"status": "", "error": "", "problem": ""}, "camera": True, "user": "", "tether": None}
        )
        app.tether = mock.Mock(status="connected", state=lambda: {"status": "connected", "photos": 3})
        state = app.webcam_state()
        self.assertEqual((state["user"], state["tether"]), ("tether", {"status": "connected", "photos": 3}))
        self.assertIsNone(app.label)  # the menu bar app's call opens no camera

    def test_a_running_check_and_old_macos_are_left_alone(self) -> None:
        """A check that is running is not cleared; before macOS 13 the bus is not read."""
        app = self.app([False])
        assert app.webcam is not None
        app.webcam.checked = {"status": "checking", "error": "", "problem": ""}
        self.assertEqual(app.webcam_state()["check"]["status"], "checking")
        self.assertEqual(app.webcam_state()["user"], "webcam")  # the menu bar app leaves the camera alone
        old = self.app([False], macos=12)
        self.assertEqual(old.webcam_state(), {"check": {"status": "ok", "error": "", "problem": ""}})


class CameraOwnerTests(unittest.TestCase):
    """One camera user at a time, and a page's Close does not end a call (state-machine review F6, F8)."""

    def app(self) -> serve.App:
        webcam = mock.Mock(lifecycle=threading.RLock(), thread=None, status="idle", checked={"status": ""}, last_call=None)
        app = serve.App(PATHS, static=Path(tempfile.gettempdir()), on_usb=lambda: True, webcam=webcam)
        available = mock.patch.object(serve, "TETHER_AVAILABLE", True)
        available.start()
        self.addCleanup(available.stop)
        return app

    def test_no_tether_run_during_a_webcam_session(self) -> None:
        app = self.app()
        assert app.webcam is not None
        app.webcam.thread = mock.Mock(is_alive=lambda: True)
        with self.assertRaisesRegex(ValueError, "The webcam is using the camera"):
            app.tether_start({"folder": tempfile.gettempdir()})

    def test_no_webcam_session_during_a_tether_run(self) -> None:
        app = self.app()
        assert app.webcam is not None
        self.assertEqual(app.webcam.refuse(), "")
        app.tether = mock.Mock(status=next(iter(camtether.RUNNING)))
        self.assertIn("Tethered shooting is using the camera", app.webcam.refuse())

    def test_close_keeps_a_call(self) -> None:
        """A page's quit with a session running: the server stays and ends after the session; the menu bar app's
        quit and a quit with nothing running stop it."""
        app = self.app()
        assert app.webcam is not None
        app.webcam.thread = mock.Mock(is_alive=lambda: True)
        running = Running(app)
        self.addCleanup(running.close)
        status, body = running.request("POST", "/api/quit")
        self.assertEqual((status, json.loads(body)["stays"]), (200, "webcam"))
        self.assertFalse(app.quit.is_set())
        self.assertFalse(app.page_seen)
        running.request("POST", "/api/quit", headers={serve.MENUBAR_HEADER: "menubar"})
        self.assertTrue(app.quit.is_set())
