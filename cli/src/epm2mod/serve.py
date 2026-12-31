"""The local app (``epm2mod serve``): a page on this computer that makes the firmware and the film file.

The page calls the same functions as the command line, so it makes the same files and shows the same camera steps:
``pipeline.install`` (``epm2mod install``) and ``pipeline.restore`` (``epm2mod restore``), with the steps of
``camera_steps``. The result goes to an SD card from ``cards.cards`` or into a zip laid out as on the card.

Who can use it: the server listens on 127.0.0.1 only. Each API call needs the random token of the page's URL in the
header ``X-EPM2-Token``, and a Host header of ``127.0.0.1:PORT`` or ``localhost:PORT``. Another website can't send
that header without a CORS preflight, which this server never allows, and a DNS-rebinding page sends another Host.
A card path that ``cards.cards`` does not list is refused, so the page can't write to a fixed disk.

API (JSON):

- ``GET /api/build``: the pinned build (name, what, sha256, label, and level: ``records.firmware_of_build``).
- ``GET /api/cards``: the cards plugged in, each with ``firmware``: the label in its update file, or null.
- ``POST /api/make`` with ``{"firmware": "epm2mod", "original" or "films", "choices": ["ART2=velvia", ...], "card": PATH or
  null}``, and optionally ``"no_stabilizer": true`` with ``epm2mod`` (the variant for a camera whose image stabilizer
  is broken, ``pipeline.install``). With ``films``, ``"camera_firmware": "2026.12.29"`` is the label of the camera's
  firmware (``records.firmware_of_label``), and a film simulation that it cannot read is refused. This starts a job. No choices: no film file. ``original`` is Olympus's own firmware (``pipeline.restore``), with
  no choices. ``films`` is the film file only (``pipeline.set_films``). One job at a time; a wrong request, or one while a job runs, gets 400 and the reason.
- ``GET /api/job``: the last job: its progress lines, and when it is done, the error or the result with the camera
  steps (``camera_steps``).
- ``GET /api/zip``: the files of the last finished job, as a zip.
- ``GET /api/ping``: the page is still open. ``POST /api/quit``: stop the server.
- ``GET /api/webcam``: the webcam's state (``camwebcam.Controller.state``; status ``unavailable`` when this folder
  cannot drive a camera). ``POST /api/webcam`` with ``{"action": "start", "width": 1920}``, ``{"action": "stop"}``
  or ``{"action": "size", "width": 1280}`` (the size of the next session, also one a video app starts).
- ``GET /api/webcam/report``: the session's report (``camwebcam.Report``), for a test run's record.
- ``GET /api/camera-device``: the switch of the camera "EPM2Mod E-PM2" for Zoom, Meet and FaceTime
  (``camdevice.Device.state``). ``POST /api/camera-device`` with ``{"action": "on"}``, ``{"action": "off"}`` or
  ``{"action": "settings"}`` (open System Settings where the user allows it).
- ``GET /webcam/stream.mjpg``: the webcam's motion JPEG stream, for the page and for OBS (no token: OBS sends none;
  the Host must still be this server).
- ``GET /api/tether``: the tether run (``camtether.Tether.state``), or ``{"status": "idle", "folder": ""}``, with
  ``supported``: the connected camera runs a build with tethering (``App.tether_supported``), and ``label``: its
  build label (None: no camera or not read yet; '': none, as Olympus's firmware).
  ``POST /api/tether/start`` with ``{"folder": PATH, "only": "both", "jpeg" or "raw"}``: start one, which waits for
  the camera. ``POST /api/tether/shoot``: one photo from the computer. ``POST /api/tether/stop``: end it, or
  forget one that has ended.
  ``POST /api/tether/choose``: the folder picked in the system's dialog (macOS), or 501. ``POST /api/tether/open``:
  show the run's folder in the system's file manager.

The server stops by itself on ``POST /api/quit`` (the page's Close the installer), or when no page has called it for
``IDLE_SECONDS`` and no job runs (the page was closed).

Every other path is a file of the built app page (``RepoPaths.app``, ``npm run build:app``).
"""

from __future__ import annotations

import base64
import contextlib
import hmac
import functools
import io
import json
import mimetypes
import os
import secrets
import signal
import subprocess
import sys
import threading
import time
import webbrowser
import zipfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import MappingProxyType
from typing import Any
from urllib.parse import urlsplit

from . import camdevice, cammovie, camwebcam, macptp
from . import camtether
from . import cards as card_list
from .builds import BuildDescription
from .catalogue import Locator
from .errors import (
    BuildError,
    CardError,
    CheckError,
    DownloadError,
    Epm2ModError,
    LookFileError,
    UnavailableError,
)
from .cardio import FILMS, FIRMWARE
from .fileio import Log
from .label import check_label, label_of_file
from .looks import lookfile, records
from .pipeline import STEPS, Outcome, install, restore, set_films

#: How long the server waits for the page before it stops. Browsers slow timers in background tabs to one a minute.
IDLE_SECONDS = 180.0
#: How long a server the menu bar app started (``serve --background``) stays with nothing to do, until a page calls it.
BACKGROUND_IDLE = 30.0
#: A video app opened the camera this recently: the server stays (a session that ended in an error keeps no thread).
CALL_HOLD = 15.0
#: The header of the menu bar app's calls: they do not keep a server alive as a page does.
MENUBAR_HEADER = "X-EPM2-Client"

#: The largest request body: a list of twelve choices and a path.
_MAX_BODY = 16 * 1024


@dataclass
class Job:
    """One run of ``install`` or ``restore``.

    Attributes:
        number: counts the jobs of this server, from 1.
        firmware: ``epm2mod``, ``original``, or ``films`` (only the film file).
        steps: the number of steps of the job.
        lines: the progress lines so far.
        step: the last step of ``make`` that ended, 0 to ``pipeline.STEPS``.
        done: True when the job has ended.
        error: the message of the error that ended it, or None.
        sha256: the firmware's SHA-256, when it is made.
        card: the card the files went to, or None.
        files: the files for the card, by their path on the card.
        camera_steps: the steps on the camera, when the job is done.
        slots: what each of the 12 ART slots holds after Load Looks (``Outcome.slots``), when the job is done.
        no_stabilizer: True for the firmware with Disable IBIS.
        kept: the new name of the look pack that was on the card, or None (``Outcome.kept``).
    """

    number: int
    firmware: str = "epm2mod"
    steps: int = STEPS
    lines: list[str] = field(default_factory=list)
    step: int = 0
    done: bool = False
    error: str | None = None
    sha256: str | None = None
    card: str | None = None
    files: dict[str, bytes] = field(default_factory=dict)
    camera_steps: list[dict[str, Any]] = field(default_factory=list)
    slots: list[dict[str, Any]] = field(default_factory=list)
    no_stabilizer: bool = False
    kept: str | None = None

    def state(self) -> dict[str, Any]:
        """Return what the page shows of the job."""
        return {
            "job": self.number,
            "firmware": self.firmware,
            "lines": list(self.lines),
            "step": self.step,
            "steps": self.steps,
            "done": self.done,
            "error": self.error,
            "sha256": self.sha256,
            "card": self.card,
            "files": sorted(self.files),
            "camera_steps": list(self.camera_steps),
            "slots": list(self.slots),
            "no_stabilizer": self.no_stabilizer,
            "kept": self.kept,
        }


def run_job(
    paths: Locator,
    choices: list[str],
    card: Path | None,
    log: Log,
    step: Callable[[int], None],
    no_stabilizer: bool = False,
    own: Mapping[str, lookfile.Look] = MappingProxyType({}),
) -> Outcome:
    """Make the pinned build's firmware and the film file, and write them to a card if one is given (``install``).

    Args:
        paths: the locator.
        choices: choices like ``ART2=velvia``; none for no film file.
        card: the top folder of the SD card, or None for the files only.
        log: where progress lines go.
        step: called with each step as it ends (``pipeline.STEPS``).
        no_stabilizer: True for the variant for a camera whose image stabilizer is broken.
        own: the looks that are not in the records, by their name in a choice.

    Raises:
        Epm2ModError: if a step fails (the message is for the user).
    """
    return install(
        paths, card, choices, log=log, step=step, no_stabilizer=no_stabilizer, own=own
    )


def plain_message(error: Epm2ModError) -> str:
    """Return what a user who doesn't code should do about an error of a job.

    The common causes get a sentence with the next step; any other error keeps the build tool's message.
    """
    text = str(error)
    if "Permission denied" in text or "Read-only file system" in text:
        return (
            "The card is locked. Take it out, slide the switch on its side toward the metal contacts, "
            "put it back, then select Try again."
        )
    if "No space left" in text:
        return "The card is full. Make room on it, then select Try again."
    if "holds a folder" in text:
        return "The card's DCOLYMP folder holds a folder. Move it away, then select Try again."
    if "has no DCIM folder" in text:
        return "Format the card in the camera first, then select Try again."
    if isinstance(error, CheckError) and "gives back" in text:
        return (
            "The card did not keep the files. Use another card, then select Try again."
        )
    if isinstance(error, CardError) and "not an SD card" in text:
        return "Put the SD card back in this computer, then select Try again."
    if isinstance(error, DownloadError):
        return "Olympus's firmware could not be downloaded. Check the internet connection, then select Try again."
    return text


def run_restore(
    paths: Locator,
    card: Path | None,
    log: Log,
    step: Callable[[int], None],
) -> Outcome:
    """Get Olympus's original firmware, and write it to a card if one is given (``epm2mod restore``).

    Raises:
        Epm2ModError: if a step fails (the message is for the user).
    """
    return restore(paths, card, log=log, step=step)


def run_films(
    paths: Locator,
    choices: list[str],
    card: Path | None,
    firmware: records.Firmware,
    own: Mapping[str, lookfile.Look] = MappingProxyType({}),
) -> Outcome:
    """Make only the film file, and write it to a card if one is given (``epm2mod films set``).

    Raises:
        Epm2ModError: if a step fails (the message is for the user).
    """
    return set_films(paths, choices, firmware, card=card, own=own)


def zip_files(files: dict[str, bytes]) -> bytes:
    """Return a zip of the files, by their path on the card."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(name, data)
    return out.getvalue()


class App:
    """The state of the local app: the token, the build and the last job."""

    def __init__(
        self,
        paths: Locator,
        static: Path | None = None,
        list_cards: Callable[[], list[card_list.Card]] = card_list.cards,
        job_runner: Callable[..., Outcome] = run_job,
        restore_runner: Callable[..., Outcome] = run_restore,
        films_runner: Callable[..., Outcome] = run_films,
        webcam: camwebcam.Controller | None = None,
        open_camera: Callable[[], Any] | None = None,
        device: camdevice.Device | None = None,
        on_usb: Callable[[], bool] | None = None,
    ) -> None:
        """Make the app for a locator; the token is new and random. ``static``: the app page, default the locator's."""
        self.paths = paths
        self.static = paths.app if static is None else static
        self.list_cards = list_cards
        self.run = job_runner
        self.run_restore = restore_runner
        self.run_films = films_runner
        self.token = secrets.token_urlsafe(24)
        self.description = paths.pinned_build()
        self.firmware = records.firmware_of_build(self.description)
        self.job: Job | None = None
        self.lock = threading.Lock()
        #: Opens the camera's link for a tether run; default: the macOS MTP link with the checkout's allow-list.
        self.open_camera = open_camera or self._open_mtp
        self.tether: camtether.Tether | None = None
        self.tether_thread: threading.Thread | None = None
        #: An E-PM2 in USB mode MTP is on the bus (no connection); default ``macptp.camera_on_usb``.
        self.on_usb = on_usb or self._on_usb
        #: The build label read from the camera on the bus: None not read on this plug-in, '' none or unreadable.
        self.label: str | None = None
        #: The looks that are not in the records, read from a card since the start, by their name in a choice.
        self.own: dict[str, lookfile.Look] = {}
        #: That camera's firmware has tethering; read with the label.
        self.tethers = False
        self.reading = False
        self.last_seen = time.monotonic()
        #: A page has called the server (the menu bar app's calls do not count).
        self.page_seen = False
        self.quit = threading.Event()
        #: The webcam, or None when this folder cannot drive a camera (no allow-list in its manifest).
        self.webcam = webcam
        self.camera_lock = webcam.lifecycle if webcam else threading.RLock()
        #: The camera for Zoom, Meet and FaceTime; default: none (unavailable).
        self.device = device or camdevice.Device(None, 0)
        if webcam is not None:
            # a video app does not start a session while a tether run holds the camera
            webcam.refuse = lambda: (
                "Tethered shooting is using the camera: stop it in EPM2Mod, then reopen the video app"
                if self.camera_user() == "tether"
                else (
                    "Reading the camera firmware. Try again shortly."
                    if self.reading
                    else ""
                )
            )

    def _open_mtp(self) -> Any:
        """The camera over MTP (``macptp.open_mtp``), with the project's shell allow-list.

        Raises:
            StartError: no camera, not macOS, or no helper.
        """
        from . import camconnect

        return camconnect.open_link(self.paths)[1]

    @staticmethod
    def _on_usb() -> bool:
        """``macptp.camera_on_usb``."""
        from . import macptp

        return macptp.camera_on_usb()

    def webcam_state(self) -> dict[str, Any]:
        """``GET /api/webcam``: the webcam's state with ``camera``, an E-PM2 in USB mode MTP on the bus, and ``user``,
        what holds the camera (``camera_user``: the menu bar app watches the screen only while it is ""), and
        ``tether``, the tether run's state or None. Where the
        webcam can be set up (macOS 13 or later), the setup's check follows the camera: when it leaves the bus, a
        finished check is cleared, so the setup asks for the camera again."""
        webcam = self.webcam
        assert webcam is not None
        if self.device.macos < 13:
            return webcam.state()
        usb = self.on_usb()
        with webcam.lock:
            if not usb and webcam.checked["status"] in ("ok", "error"):
                webcam.checked = {"status": "", "error": "", "problem": ""}
        return {
            **webcam.state(),
            "camera": usb,
            "user": self.camera_user(),
            # the menu bar app asks only here: ``tether_state`` opens the camera to read its label
            "tether": self.tether.state() if self.tether is not None else None,
        }

    def tether_state(self) -> dict[str, Any]:
        """The tether run's state, or idle with no folder; ``supported`` is False where tethering is not offered."""
        if self.tether is None:
            state: dict[str, Any] = {"status": "idle", "folder": "", "only": "both"}
        else:
            state = self.tether.state()
        supported = self.tether_supported()
        # the camera's build label for the Film simulations tool: None not read or no camera, '' none
        return {**state, "supported": supported, "label": self.label}

    def tether_supported(self) -> bool:
        """Return True when the connected camera runs a build with tethering (experiments/2026-12-17-app-menu).

        A tether run already proves the build; while a webcam session holds the camera it is not offered. Otherwise the camera is asked
        once per plug-in, in a thread, while nothing else holds it; until then the answer is False. A firmware with
        nolimit (usb-tools-9 or later) also has objsync, which tethering needs. The label does not say it: a release
        carries its own date.
        """
        if not TETHER_AVAILABLE:
            return False
        if self.tether is not None and self.tether.status in camtether.RUNNING:
            return True
        if self.camera_user() == "webcam":
            # the webcam holds the camera: tethering is not offered, and the label is not read meanwhile
            return False
        if not self.on_usb():
            # shortcut: a replug between two page polls (3 s) keeps the label; a firmware update takes longer
            self.label = None
            return False
        with self.camera_lock:
            start = self.label is None and not self.reading and not self.camera_user()
            self.reading = self.reading or start
        if start:
            threading.Thread(target=self._read_label, daemon=True).start()
        return self.label is not None and self.tethers

    def _read_label(self) -> None:
        """Open the camera, read its build label and whether it has tethering, close it. A camera that did not open is read
        again at the next call."""
        from . import camrecipes
        from .camera import Camera

        try:
            link = self.open_camera()
        except (UnavailableError, OSError):
            self.reading = False
            return
        try:
            label, self.tethers = Camera(camrecipes.Cam(link)).firmware()
            self.label = label
        except (UnavailableError, PermissionError):
            pass
        finally:
            with contextlib.suppress(Exception):
                link.close()
            self.reading = False

    def camera_user(self) -> str:
        """What holds the camera now: ``webcam`` (a session), ``tether`` (a run), or "" (nothing). One owner at a
        time: a tether run does not start during a session, and a video app does not start one during a run.
        """
        webcam = self.webcam
        if webcam is not None and (
            (webcam.thread is not None and webcam.thread.is_alive())
            or webcam.checked["status"] == "checking"
        ):
            return "webcam"
        if self.tether is not None and self.tether.status in camtether.RUNNING:
            return "tether"
        return ""

    def tether_start(self, body: Any) -> dict[str, Any]:
        """Start a tether run from the body of ``POST /api/tether/start``.

        Raises:
            ValueError: a bad body, a run is going, or the webcam uses the camera.
        """
        if not TETHER_AVAILABLE:
            raise ValueError("tethering works on macOS only")
        if not isinstance(body, dict) or not isinstance(body.get("folder"), str):
            raise ValueError("give the folder")
        only = body.get("only", "both")
        if only not in camtether.KINDS:
            raise ValueError("only is both, jpeg or raw")
        folder = Path(body["folder"]).expanduser()
        if not folder.is_absolute():
            raise ValueError("the folder needs its full path")
        with self.camera_lock:
            if self.reading:
                raise ValueError("Reading the camera firmware. Try again shortly.")
            if self.tether is not None and self.tether.status in camtether.RUNNING:
                raise ValueError("tethering runs already: stop it first")
            if self.camera_user() == "webcam":
                raise ValueError(
                    "The webcam is using the camera. Close the video app or select Stop in the menu bar, then try again."
                )
            self.tether = camtether.Tether(
                self.open_camera,
                folder,
                only,
                say=lambda _: None,
                journal=macptp.JOURNAL,
            )
            tether = self.tether
            self.tether_thread = threading.Thread(
                target=self._tether_run, args=(tether,), daemon=True
            )
            self.tether_thread.start()
        return tether.state()

    def tether_stop(self) -> None:
        """Stop the tether run; forget one that has ended, with its error."""
        if self.tether is not None and self.tether.status in camtether.RUNNING:
            self.tether.stop()
        else:
            self.tether = None

    def tether_end(self, wait: float = 15.0) -> None:
        """At the server's end: stop the run and wait until it has closed the camera, at most ``wait`` s."""
        if self.tether is not None and self.tether_thread is not None:
            self.tether.stop()
            self.tether_thread.join(wait)

    @staticmethod
    def _tether_run(tether: camtether.Tether) -> None:
        """Run ``tether``; its error shows in its state."""
        with contextlib.suppress(Exception):
            tether.run(first_wait=None)

    def idle(self, now: float, limit: float = IDLE_SECONDS) -> bool:
        """Return True if no page has called the server for ``limit`` seconds and no job or tether run runs."""
        running = self.job is not None and not self.job.done
        running = running or (
            self.tether is not None and self.tether.status in camtether.RUNNING
        )
        streaming = self.webcam is not None and self.webcam.status in (
            "starting",
            "streaming",
            "waiting",
        )
        if self.webcam is not None:
            streaming = streaming or self.webcam.checked["status"] == "checking"
            called = self.webcam.last_call
            streaming = streaming or (called is not None and now - called < CALL_HOLD)
        return not running and not streaming and now - self.last_seen > limit

    def build(self) -> dict[str, Any]:
        """Return the pinned build."""
        return {
            "name": self.description.name,
            "what": self.description.what,
            "sha256": self.description.sha256,
            "label": self.firmware.label,
            "level": self.firmware.level,
        }

    @functools.cached_property
    def catalog(self) -> records.Records:
        """The film records."""
        return records.load(self.paths)

    def looks_in(self, pack: bytes) -> list[dict[str, Any]]:
        """Return the 12 entries of a look pack, or none when this app cannot read it.

        Keep its looks that are not in the records, so a choice can name them.
        """
        try:
            entries = records.held(self.catalog, pack)
        except LookFileError:
            entries = []
        slots = []
        for held, slot in zip(entries, self.catalog.slots):
            record = None
            if held.own and held.look is not None:
                self.own[held.choice] = held.look
                record = base64.b64encode(lookfile.encode_record(held.look)).decode()
            slots.append(
                {
                    "art": held.art,
                    "entry": slot.entry,
                    "film": held.look.name if held.look else None,
                    "choice": held.choice,
                    "record": record,
                }
            )
        return slots

    def card_looks(self, card: Path) -> list[dict[str, Any]] | None:
        """``looks_in`` for the look pack on a card, None when it has none."""
        try:
            with open(card / FILMS, "rb") as file:
                return self.looks_in(file.read(lookfile.MAX_FILE_BYTES + 1))
        except OSError:
            return None

    def cards(self) -> list[dict[str, Any]]:
        """Return the cards plugged in."""
        return [
            {
                "path": str(card.path),
                "name": card.name,
                "size": card.size,
                "free": card.free,
                "label": card_list.describe(card),
                "camera": card_list.is_camera_card(card.path),
                "firmware": label_of_file(card.path / FIRMWARE),
                "looks": self.card_looks(card.path),
            }
            for card in self.list_cards()
        ]

    def start(self, body: Any) -> Job:
        """Start a job from the body of ``POST /api/make``.

        Raises:
            BuildError: if the body is wrong, the card is not listed, or a job runs.
        """
        keys = {"firmware", "choices", "card"}
        optional = {"no_stabilizer", "camera_firmware"}
        if not isinstance(body, dict) or not keys <= set(body) <= keys | optional:
            raise BuildError(
                "the request needs 'firmware', 'choices' and 'card', and may have 'no_stabilizer' or 'camera_firmware'"
            )
        firmware, choices, card = body["firmware"], body["choices"], body["card"]
        no_stabilizer = body.get("no_stabilizer", False)
        if firmware not in ("epm2mod", "original", "films"):
            raise BuildError("'firmware' is 'epm2mod', 'original' or 'films'")
        if not isinstance(no_stabilizer, bool) or (
            no_stabilizer and firmware != "epm2mod"
        ):
            raise BuildError(
                "'no_stabilizer' is true or false, and true only for 'epm2mod'"
            )
        if (firmware == "films") != ("camera_firmware" in body):
            raise BuildError("'camera_firmware' goes with 'films', and only with it")
        if firmware == "original" and choices:
            raise BuildError("Olympus's original firmware takes no film simulations")
        if not isinstance(choices, list) or not all(
            isinstance(choice, str) and records.is_choice(choice) for choice in choices
        ):
            raise BuildError("'choices' is a list like ['ART2=velvia']")
        target = None
        if card is not None:
            listed = {str(found.path): found.path for found in self.list_cards()}
            if not isinstance(card, str) or card not in listed:
                raise BuildError(
                    "Put the SD card back in this computer, then select Refresh."
                )
            target = listed[card]
        reads = self.firmware
        if choices:
            if firmware == "films":
                label = check_label(body["camera_firmware"], "'camera_firmware'")
                releases = records.released(self.paths)
                reads = records.firmware_of_label(releases, label, self.firmware)
            records.looks_of_choices(self.catalog, choices, reads, self.own)
        with self.lock:
            if self.job is not None and not self.job.done:
                raise BuildError("The firmware is being made. Wait for it to end.")
            job = Job(
                (self.job.number + 1) if self.job else 1,
                firmware=firmware,
                steps={"epm2mod": STEPS, "original": 2, "films": 1}[firmware],
                card=card,
                no_stabilizer=no_stabilizer,
            )
            self.job = job
        threading.Thread(
            target=self._work,
            args=(job, choices, target, no_stabilizer, reads),
            daemon=True,
        ).start()
        return job

    def _work(
        self,
        job: Job,
        choices: list[str],
        card: Path | None,
        no_stabilizer: bool,
        reads: records.Firmware,
    ) -> None:
        """Run a job and record its end; ``reads`` is the firmware that ``films`` is for. Its lines also go to the terminal."""

        def step(number: int) -> None:
            """Record the end of a step of ``make``."""
            job.step = number

        def log(line: str) -> None:
            """Keep a progress line for the page and print it."""
            job.lines.append(line)
            print(line, flush=True)

        try:
            if job.firmware == "original":
                outcome = self.run_restore(self.paths, card, log, step)
            elif job.firmware == "films":
                outcome = self.run_films(
                    self.paths, choices, card, reads, dict(self.own)
                )
                step(1)
            else:
                outcome = self.run(
                    self.paths, choices, card, log, step, no_stabilizer, dict(self.own)
                )
            job.sha256 = outcome.files[0].content.sha256
            job.files = outcome.file_data()
            job.camera_steps = [item.to_json() for item in outcome.steps]
            job.slots = outcome.slots()
            job.kept = outcome.kept.name if outcome.kept else None
        except Epm2ModError as error:
            job.error = plain_message(error)
            print(f"error: {error}", flush=True)
        except Exception as error:  # the page must learn that the job ended
            job.error = f"an unexpected error: {error!r}"
            print(job.error, flush=True)
        finally:
            job.done = True


class Handler(BaseHTTPRequestHandler):
    """The requests of the page."""

    app: App
    port: int
    server_version = "epm2mod"

    def log_message(self, format: str, *args: Any) -> None:
        """Keep the terminal for the progress lines: requests are not logged."""

    def _send(
        self, status: int, data: bytes, kind: str, extra: dict[str, str] | None = None
    ) -> None:
        """Send a response."""
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status: int, value: Any) -> None:
        """Send a JSON response."""
        self._send(status, json.dumps(value).encode(), "application/json")

    def _host_ok(self) -> bool:
        """Return True if the Host (and an Origin, if sent) is this server."""
        hosts = {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}
        origin = self.headers.get("Origin")
        if origin is not None and urlsplit(origin).netloc not in hosts:
            return False
        return self.headers.get("Host") in hosts

    def _api_ok(self) -> bool:
        """Return True if the request carries the token."""
        sent = self.headers.get("X-EPM2-Token", "")
        return hmac.compare_digest(sent.encode(), self.app.token.encode())

    def _refused(self) -> bool:
        """Answer a request from elsewhere with 403 and return True."""
        path = urlsplit(self.path).path
        if self._host_ok() and (not path.startswith("/api/") or self._api_ok()):
            if path.startswith("/api/") and not self.headers.get(MENUBAR_HEADER):
                self.app.last_seen = time.monotonic()
                self.app.page_seen = True
            return False
        self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        return True

    def do_OPTIONS(self) -> None:
        """Refuse every CORS preflight."""
        self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})

    def do_GET(self) -> None:
        """Answer the API's GET requests and the files of the page."""
        if self._refused():
            return
        path = urlsplit(self.path).path
        app = self.app
        if path == "/api/build":
            self._json(HTTPStatus.OK, app.build())
        elif path == "/api/cards":
            self._json(HTTPStatus.OK, app.cards())
        elif path == "/api/ping":
            self._json(HTTPStatus.OK, {"ok": True})
        elif path == "/api/webcam":
            if app.webcam is None:
                self._json(
                    HTTPStatus.OK,
                    {
                        "status": "unavailable",
                        "error": "this folder cannot drive a camera over USB",
                    },
                )
            else:
                self._json(HTTPStatus.OK, app.webcam_state())
        elif path == "/api/webcam/report" and app.webcam is not None:
            # the session's report as ``camera webcam --report`` writes it: frames, lines, samples (camera run A1)
            self._json(HTTPStatus.OK, app.webcam.report.snapshot())
        elif path == "/api/camera-device":
            self._json(HTTPStatus.OK, app.device.state())
        elif path == "/webcam/stream.mjpg" and app.webcam is not None:
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.send_error(403)
                return
            app.webcam.stream_to(self)
        elif path == "/api/tether":
            self._json(HTTPStatus.OK, app.tether_state())
        elif path == "/api/job":
            self._json(HTTPStatus.OK, app.job.state() if app.job else None)
        elif path == "/api/zip":
            job = app.job
            if job is None or not job.done or job.error is not None:
                self._json(HTTPStatus.NOT_FOUND, {"error": "no files made yet"})
                return
            self._send(
                HTTPStatus.OK,
                zip_files(job.files),
                "application/zip",
                {"Content-Disposition": 'attachment; filename="EPM2Mod-card.zip"'},
            )
        elif path.startswith("/api/"):
            self._json(HTTPStatus.NOT_FOUND, {"error": "no such call"})
        else:
            self._file(path)

    def do_POST(self) -> None:
        """Answer ``POST /api/make``, the tether calls and ``POST /api/quit``."""
        if self._refused():
            return
        path = urlsplit(self.path).path
        if path == "/api/quit":
            app = self.app
            if app.camera_user() and not self.headers.get(MENUBAR_HEADER):
                # a page's Close: a video call or a tether run on this server goes on, and the server ends after it
                app.page_seen, app.last_seen = False, 0.0
                self._json(HTTPStatus.OK, {"ok": True, "stays": app.camera_user()})
                return
            app.quit.set()
            self._json(HTTPStatus.OK, {"ok": True})
            return
        if path == "/api/webcam":
            self._webcam()
            return
        if path == "/api/camera-device":
            self._camera_device()
            return
        tether = self.app.tether
        if path == "/api/tether/stop":
            self.app.tether_stop()
            self._json(HTTPStatus.OK, self.app.tether_state())
            return
        if path == "/api/tether/shoot":
            if tether is None or tether.status not in camtether.RUNNING:
                self._json(HTTPStatus.CONFLICT, {"error": "tethering is not running"})
                return
            tether.shoot()
            self._json(HTTPStatus.OK, tether.state())
            return
        if path == "/api/tether/open":
            if tether is None:
                self._json(HTTPStatus.CONFLICT, {"error": "tethering has not started"})
            elif open_folder(tether.folder):
                self._json(HTTPStatus.OK, {"ok": True})
            else:
                self._json(HTTPStatus.NOT_FOUND, {"error": "the folder is not there"})
            return
        if path == "/api/tether/choose":
            folder = choose_folder()
            if folder is None:
                self._json(
                    HTTPStatus.NOT_IMPLEMENTED,
                    {"error": "the folder dialog is on macOS only"},
                )
            else:
                self._json(HTTPStatus.OK, {"folder": folder})
            return
        if path not in ("/api/make", "/api/tether/start"):
            self._json(HTTPStatus.NOT_FOUND, {"error": "no such call"})
            return
        if self.headers.get_content_type() != "application/json":
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "send JSON"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if not 0 < length <= _MAX_BODY:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "a body of 1 to 16 KB"})
            return
        try:
            body = json.loads(self.rfile.read(length))
            if path == "/api/tether/start":
                self._json(HTTPStatus.ACCEPTED, self.app.tether_start(body))
                return
            job = self.app.start(body)
        except (ValueError, Epm2ModError) as error:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        self._json(HTTPStatus.ACCEPTED, job.state())

    def _webcam(self) -> None:
        """Answer ``POST /api/webcam``: start or stop the webcam."""
        webcam = self.app.webcam
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = (
                json.loads(self.rfile.read(length)) if 0 < length <= _MAX_BODY else {}
            )
        except ValueError:
            body = {}
        if webcam is None:
            self._json(
                HTTPStatus.NOT_FOUND,
                {"error": "this folder cannot drive a camera over USB"},
            )
            return
        action = body.get("action") if isinstance(body, dict) else None
        try:
            if action == "start":
                webcam.start(int(body.get("width", 1920)))
            elif action == "stop":
                threading.Thread(target=webcam.stop, daemon=True).start()
            elif action == "size":
                webcam.choose(int(body.get("width", 1920)))
            elif action == "check":
                webcam.check()
            elif action == "mirror":
                webcam.set_mirror(body.get("on") is True)
            else:
                raise ValueError("send an action: start, stop, size, check or mirror")
        except (ValueError, TypeError) as error:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        self._json(HTTPStatus.ACCEPTED, webcam.state())

    def _camera_device(self) -> None:
        """Answer ``POST /api/camera-device``: switch the camera for Zoom, Meet and FaceTime, or open System Settings."""
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = (
                json.loads(self.rfile.read(length)) if 0 < length <= _MAX_BODY else {}
            )
        except ValueError:
            body = {}
        action = body.get("action") if isinstance(body, dict) else None
        device = self.app.device
        try:
            if action in ("on", "off"):
                self._json(HTTPStatus.ACCEPTED, device.turn(action == "on"))
            elif action == "settings":
                device.open_settings()
                self._json(HTTPStatus.OK, device.state())
            elif action in ("menubar-on", "menubar-off"):
                self._json(HTTPStatus.OK, device.menubar(action == "menubar-on"))
            elif action == "remove":
                # the webcam ends first, so the camera's settings come back before the camera goes
                if self.app.webcam is not None:
                    self.app.webcam.stop()
                device.menubar(False)
                self._json(HTTPStatus.ACCEPTED, device.turn(False))
            else:
                raise ValueError(
                    "send an action: on, off, settings, menubar-on, menubar-off or remove"
                )
        except ValueError as error:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})

    def _file(self, path: str) -> None:
        """Send a file of the page; ``/`` is ``index.html``."""
        root = self.app.static.resolve()
        name = "index.html" if path in ("", "/") else path.lstrip("/")
        target = (root / name).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            self._json(HTTPStatus.NOT_FOUND, {"error": "no such file"})
            return
        kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self._send(HTTPStatus.OK, target.read_bytes(), kind)


#: Tethering is offered on macOS only (the ImageCaptureCore helper); Windows and Linux are notes for later.
TETHER_AVAILABLE = sys.platform == "darwin"


def open_folder(folder: Path) -> bool:
    """Show ``folder`` in Finder; return False when it is not there."""
    if not folder.is_dir():
        return False
    subprocess.Popen(["open", str(folder)])
    return True


def choose_folder(
    run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> str | None:
    """Return the folder picked in macOS's folder dialog, "" when cancelled, or None when there is no dialog."""
    if sys.platform != "darwin":
        return None
    answer = run(
        [
            "osascript",
            "-e",
            'POSIX path of (choose folder with prompt "Where should the photos go?")',
        ],
        capture_output=True,
        text=True,
    )
    return answer.stdout.strip().rstrip("/") if answer.returncode == 0 else ""


def server(app: App, port: int = 0) -> ThreadingHTTPServer:
    """Return the server of an app on 127.0.0.1 (a free port if ``port`` is 0)."""

    class Bound(Handler):
        """The handler of this app's server."""

    Bound.app = app
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Bound)
    Bound.port = httpd.server_port
    return httpd


def page_url(app: App, httpd: ThreadingHTTPServer) -> str:
    """Return the address of the page, with its token."""
    return f"http://127.0.0.1:{httpd.server_port}/#token={app.token}"


def app_owns_agent() -> bool:
    """Return True for the Mac app's server (the app's launcher sets ``EPM2MOD_APP``).

    That server ends earlier servers and helpers and loads the camera agent at its start, and unloads the agent at
    its end. A server started from a checkout (the camera runs over ssh) leaves the agent as it is: an agent loaded
    from ssh saw no camera (``macptp``, 2026-12-12).
    """
    return sys.platform == "darwin" and bool(os.environ.get("EPM2MOD_APP"))


def make_webcam(
    paths: Locator, width: int | None = None, listen: bool = True
) -> camwebcam.Controller | None:
    """The app's webcam over USB mode MTP on macOS, from a checkout or a release folder; None on another system.

    The camera's allow-list is read at each start (``paths.cam_allow``, which a release's manifest names), and the
    video decoder comes from ``webcam_decoder``. ``listen`` False: a video app gets no answer until the caller listens.
    """
    from . import camconnect, macptp
    from .camlink import StartError

    if sys.platform != "darwin":
        return None  # this round the webcam is built and tested for macOS only (owner, 2026-12-13)
    if app_owns_agent():
        # an earlier start that is still running holds the camera: end it before this one listens and opens it
        for line in macptp.end_stale():
            print(f"camera: {line}", flush=True)
        # the app owns the camera agent: loaded now with this install's helper, unloaded when the server ends
        try:
            for line in macptp.agent_start():
                print(f"camera: {line}", flush=True)
        except StartError as error:
            print(
                f"camera: the agent did not start ({error}); a helper of this server opens the camera",
                flush=True,
            )
    firmware = webcam_firmware(paths.pinned_build())

    def open_link() -> Any:
        """The camera over MTP with the shipped allow-list."""
        return camconnect.open_link(paths)[1]

    def said(line: str) -> None:
        """A camera step, in the session's report and the server's log: what was set, and what was restored."""
        webcam.log(f"camera: {line}")

    webcam = camwebcam.Controller(
        # the camera's steps go to the report and the server's log (start.log in a release)
        lambda: cammovie.open_recorder(
            open_link,
            said,
            firmware,
            macptp.JOURNAL,
        ),
        webcam_decoder,
        # each session's report, for a test or a look after the server ended (camera task 035)
        reports=macptp.HOME / "webcam-reports",
    )
    webcam.firmware = firmware
    if width is not None:
        webcam.choose(width)
    if listen:
        # from now on, a video app that opens EPM2Mod E-PM2 starts the webcam with no Start press
        webcam.listen(tries=10)
    return webcam


def webcam_firmware(build: BuildDescription) -> cammovie.Firmware:
    """What to tell a camera whose firmware has no webcam: this installer's own build when it is a webcam build (a
    release's build carries the release's date as its label), else the pinned webcam firmware.
    """
    if not cammovie.webcam_build(build.specs):
        return cammovie.Firmware()
    return cammovie.Firmware(build.label or cammovie.WEBCAM_LABEL, installer=True)


#: PyAV for the webcam's decoder, pinned with the sha256 of each wheel (a release installs it on the first start).
PYAV_REQUIREMENTS = Path(__file__).with_name("webcam-requirements.txt")
#: The file in the PyAV folder that holds the sha256 of the ``PYAV_REQUIREMENTS`` it was installed from.
PYAV_STAMP = "requirements.sha256"


def webcam_decoder(width: int) -> camwebcam.Decoder:
    """``camwebcam.Decoder(width)``; in a release folder, install PyAV first when it is missing or was installed from
    another ``PYAV_REQUIREMENTS`` (an app update that changed the pin).

    A release's start script names its uv (``EPM2MOD_UV``) and the folder for PyAV (``EPM2MOD_PYAV``); uv installs
    only the wheels whose sha256 ``PYAV_REQUIREMENTS`` lists, and the folder keeps that file's sha256 in
    ``PYAV_STAMP``.

    Raises:
        StartError: PyAV is missing and could not be installed.
    """
    import hashlib
    import importlib
    import os
    import shutil

    from .camlink import StartError

    folder = os.environ.get("EPM2MOD_PYAV")
    uv = os.environ.get("EPM2MOD_UV")
    if folder and folder not in sys.path:
        sys.path.insert(0, folder)
    if not (uv and folder):
        try:
            importlib.import_module("av")
        except ImportError:
            raise StartError(
                "PyAV is not installed: run `uv sync --extra webcam`"
            ) from None
        return camwebcam.Decoder(width)
    want = hashlib.sha256(PYAV_REQUIREMENTS.read_bytes()).hexdigest()
    stamp = Path(folder) / PYAV_STAMP
    if not stamp.is_file() or stamp.read_text().strip() != want:
        # the wheels of another pin go first, so no file of the old version is left beside the new one
        shutil.rmtree(folder, ignore_errors=True)
        done = subprocess.run(
            [
                uv,
                "pip",
                "install",
                "--quiet",
                "--require-hashes",
                "--python",
                sys.executable,
                "--target",
                folder,
                "-r",
                str(PYAV_REQUIREMENTS),
            ],
            capture_output=True,
            text=True,
        )
        importlib.invalidate_caches()
        if done.returncode != 0:
            raise StartError(
                "the webcam's video decoder (PyAV, about 30 MB) did not download: check the internet connection, "
                "then start again"
            )
        stamp.write_text(want)
    return camwebcam.Decoder(width)


def stop_on_signals(app: App) -> None:
    """Stop the server as Close the installer does when the Mac app quits or the Terminal window closes (SIGTERM,
    SIGHUP); Windows has no SIGHUP."""
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: app.quit.set())


def serve(
    paths: Locator,
    port: int = 0,
    browser: bool = True,
    background: bool = False,
    width: int | None = None,
    mirror: bool = False,
    tether: Path | None = None,
    only: str = "both",
) -> None:
    """Run the local app until the process is stopped.

    ``background`` (the menu bar app's start): no browser, and the server ends ``BACKGROUND_IDLE`` s after its work
    until a page calls it. ``width``: the picture size a video app's session takes; ``mirror``: flip it left to right.
    ``tether``: start a tether run into this folder, which copies ``only`` (``camtether.KINDS``).

    Raises:
        UnavailableError: if the app page is not built.
    """
    if not (paths.app / "index.html").is_file():
        raise UnavailableError(
            f"{paths.app}: the app page is not built: npm ci && npm run build:app"
        )
    # with a tether run, listen after its start: a video app that is open must not take the camera first
    webcam = make_webcam(paths, width, listen=tether is None)
    if webcam is not None:
        webcam.set_mirror(mirror)
    app = App(paths, webcam=webcam, device=camdevice.make_device())
    if tether is not None:
        app.tether_start({"folder": str(tether.absolute()), "only": only})
        if webcam is not None:
            webcam.listen(tries=10)
    httpd = server(app, port)
    url = page_url(app, httpd)
    print(f"EPM2Mod is open in your browser: {url}", flush=True)
    print(
        "Leave this window open while you use the page. It stops when you select Close the installer.",
        flush=True,
    )
    if browser and not background:
        webbrowser.open(url)
    if not background:
        # the user opened the app: bring the webcam's parts up to this build (a menu bar app's start is a call)
        threading.Thread(target=app.device.launch, daemon=True).start()

    def watch() -> None:
        """Stop the server on Close the installer, or when the page has been gone for ``IDLE_SECONDS``."""
        while not app.quit.wait(5.0) and not app.idle(
            time.monotonic(),
            BACKGROUND_IDLE if background and not app.page_seen else IDLE_SECONDS,
        ):
            pass
        httpd.shutdown()

    threading.Thread(target=watch, daemon=True).start()
    if threading.current_thread() is threading.main_thread():
        stop_on_signals(app)
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()
        app.tether_end()
        if app.webcam is not None:
            # end the camera session: the card writes come back and Debug Log, brightness and Rec View are restored
            app.webcam.stop()
            if app_owns_agent():
                # the camera agent ends with the app, so no helper outlives it (owner's Mac, 2026-12-16)
                from . import macptp

                for line in macptp.agent_uninstall():
                    print(f"camera: {line}", flush=True)
    print("The installer has closed.", flush=True)
