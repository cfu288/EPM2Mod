"""Layer 3: tethering. Each photo the camera takes during the session lands in a folder on this computer.

``Watcher`` finds the photo files that reach the card after the session's start. Over MTP the camera's object list
holds only the files of the connection's start (camera log 2026-12-12-usb-tools-5, D1), so when the card's free
bytes change, or an ObjectAdded event comes, the watcher asks for objsync (``camrecipes.sync_objects``, which waits
for an idle card first). A file whose name and size were on the card at the start is never new.

``run`` is ``epm2mod camera tether``: it opens the link, starts shooting, takes ``shoot`` photos from the computer
or waits for presses of the camera's shutter button, writes each new file, opens the link again after a pulled
cable, and keeps a report. Only read operations and the shutter keys are sent: nothing on the card changes.
"""

from __future__ import annotations

import contextlib
import errno
import json
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

from . import camjournal, camprim, camrecipes
from .camlink import NOT_SUPPORTED, OK, StartError, Transport
from .errors import FileError, UnavailableError

#: The file types of a photo, by ``--only``.
KINDS = {"both": (".JPG", ".ORF"), "jpeg": (".JPG",), "raw": (".ORF",)}
#: How often the watcher looks (s).
POLL = 1.0
#: The longest wait for a computer shot's files (s); then the shot counts as lost.
SHOT_WAIT = 30.0
#: The longest time from a shot to its last file written (s): the pass threshold of R6.
LATENCY_MAX = 10.0
#: How many polls apart the run reads the camera's image quality again (``camrecipes.picture_quality``).
QUALITY_EVERY = 10
#: How often a run notes the camera's temperatures (s), and how close to the lock threshold (raw counts) it ends first.
TEMPERATURE_EVERY, TEMPERATURE_LOCK_MARGIN = 60.0, 7
#: How many times the start asks for objsync while it answers "not now" (0x2019).
START_TRIES = 10
#: How long a reconnect waits for the camera (s), and how many reconnects in a row, with no good poll between
#: them, end the run: a file that never reads in full must not retry for ever.
RECONNECT_WAIT, RECONNECT_TRIES = 300.0, 5


class CameraGone(UnavailableError):
    """The link failed during a shutter press or exceeded the reconnect limits."""


@dataclass(frozen=True)
class Photo:
    """One file of a photo on the card: its handle, name, size and how it was found (``event`` or ``list``)."""

    handle: int
    name: str
    size: int
    found: str


@dataclass
class Report:
    """What a run did, for its verdict and the camera log (``--report``)."""

    started: float
    baseline: list[tuple[str, int]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    files: list[dict[str, Any]] = field(default_factory=list)
    completed: list[str] = field(default_factory=list)
    shots: list[dict[str, Any]] = field(default_factory=list)
    reconnects: int = 0
    #: Each setting written back at the end: info id, the saved and the read-back (stored, current), ok.
    settings_restored: list[dict[str, Any]] = field(default_factory=list)
    #: The new photo files not written because ``only`` leaves their type out.
    skipped: list[str] = field(default_factory=list)
    settings: dict[str, int] = field(default_factory=dict)

    def note(self, t: float, event: str, **values: Any) -> None:
        """Add one event at time ``t``."""
        self.events.append({"t": round(t, 3), "event": event, **values})


class Watcher:
    """The photo files that reach the card after ``start``, through one link at a time."""

    def __init__(
        self,
        cam: camrecipes.Cam,
        report: Report,
        only: str = "both",
        quiet: Callable[[], bool] = lambda: False,
    ) -> None:
        """Use ``cam``'s link; ``quiet()`` true (a stream restarting) means send nothing now."""
        self.cam, self.report, self.kinds, self.quiet = cam, report, KINDS[only], quiet
        self.baseline: set[tuple[str, int]] = set()
        self.taken: set[tuple[str, int]] = set()
        self.seen: set[int] = set()
        self.free: int | None = None
        #: The file that is being copied now.
        self.copying: str | None = None
        #: The serial of the camera the run began with: the baseline and the settings are that camera's.
        self.serial = ""

    def start(self, link: Transport | None = None) -> None:
        """Begin on the card as it is (a new link after a reconnect keeps the baseline and what was taken).

        Raises:
            CardBusy: the card stayed busy; call again.
            StartError: a firmware without objsync, or objsync answered "not now" ``START_TRIES`` times.
            UnavailableError: the link failed.
        """
        first = link is None
        if link is not None:
            self.cam.link = link
        else:
            self.serial = camprim.camera_serial(self.cam.link)
        self.seen, self.free = set(), None
        # a stale list at the start gave old photos as new (POC tether run 2): the start needs a fresh one
        for _ in range(START_TRIES):
            answer = self._sync()
            if answer == OK:
                break
            if answer == NOT_SUPPORTED:
                raise StartError(camrecipes.NO_TETHERING)
            self.cam.wait(POLL)
        else:
            raise StartError(
                f"objsync answered 0x{answer:04X} {START_TRIES} times: switch the camera off and on"
            )
        self.free = camprim.free_bytes(self.cam.link)
        if first:
            for handle in camprim.object_handles(self.cam.link):
                info = camprim.object_info(self.cam.link, handle)
                if not info.folder:
                    self.baseline.add((info.name, info.size))
                self.seen.add(handle)
            self.report.baseline = sorted(self.baseline)

    def _sync(self) -> int:
        """objsync once the card is idle; return its answer (0x2001: the camera listed the new files).

        Raises:
            CardBusy: the card stayed busy.
            UnavailableError: the link failed.
        """
        answer = camrecipes.sync_objects(self.cam)
        self.report.note(self.cam.clock(), "objsync", answer=f"0x{answer:04X}")
        return answer

    def poll(self) -> list[Photo]:
        """Return the new photo files since the last poll.

        Raises:
            UnavailableError: the link failed.
        """
        if self.quiet():
            return []
        added = camprim.added_handles(self.cam.link)
        free = camprim.free_bytes(self.cam.link)
        if added or free != self.free:
            try:
                if self._sync() == OK:
                    self.free = free
            except camrecipes.CardBusy as error:
                self.report.note(self.cam.clock(), "refused", why=str(error))
                return []
        new = []
        for handle in sorted(camprim.object_handles(self.cam.link) - self.seen):
            self.seen.add(handle)
            info = camprim.object_info(self.cam.link, handle)
            key = (info.name, info.size)
            if info.folder or key in self.baseline or key in self.taken:
                continue
            if not info.name.upper().endswith(self.kinds):
                if info.name.upper().endswith(KINDS["both"]):
                    self.report.skipped.append(
                        info.name
                    )  # a photo file of a type not kept
                continue
            new.append(
                Photo(
                    handle, info.name, info.size, "event" if handle in added else "list"
                )
            )
        return new

    def fetch(self, photo: Photo) -> bytes:
        """Read a photo file at its size now.

        Raises:
            UnavailableError: the link failed, or fewer bytes came than the file has.
        """
        size = camprim.object_info(self.cam.link, photo.handle).size
        data = camprim.read_object(self.cam.link, photo.handle, size)
        if len(data) != size:
            raise UnavailableError(f"{photo.name}: {len(data)} of {size} bytes came")
        return data


def incoming(folder: Path) -> Path:
    """The hidden folder beside ``folder`` where a file is written before it moves in: on the same volume, so the
    link is atomic, and outside the folder, so an editor that watches it (Capture One's Hot Folder,
    Lightroom's Auto Import) never sees a file that is not whole."""
    return folder.parent / f".{folder.name}.incoming"


def save(folder: Path, name: str, data: bytes) -> Path | None:
    """Write ``data`` into ``folder`` as ``name``, whole in one link; return the path, or None when a file there
    already holds these bytes. A file of that name with other bytes is kept, and this one gets ``-2``, ``-3``.
    """
    if (
        not name
        or name != Path(name).name
        or ".." in name
        or "\x00" in name
        or "\\" in name
    ):
        raise ValueError("invalid camera filename")
    temp = incoming(folder)
    temp.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=temp) as part:
        part.write(data)
        part.flush()
        path, n = folder / name, 1
        while True:
            try:
                path.hardlink_to(part.name)
                return path
            except FileExistsError:
                if (
                    not path.is_symlink()
                    and path.is_file()
                    and path.read_bytes() == data
                ):
                    return None
                n += 1
                path = folder / f"{Path(name).stem}-{n}{Path(name).suffix}"


#: The states of a tether run, as ``Tether.state`` gives them.
WAITING, CONNECTED, RECONNECTING, STOPPED, FAILED = (
    "waiting",
    "connected",
    "reconnecting",
    "stopped",
    "failed",
)
#: The states in which a run holds or waits for the camera.
RUNNING = (WAITING, CONNECTED, RECONNECTING)


class Stream(Protocol):
    """A running webcam stream that tethering rides along with: it owns the link and the recording."""

    def link(self) -> Transport | None:
        """The stream's link now; None while the stream reconnects."""

    def quiet(self) -> bool:
        """True while the stream restarts its recording, and from a photo's press until its frames come again:
        tethering sends nothing then (R11; a tether read during the restart made the pause 1.3 s longer, POC run 3).
        """

    def photo(self) -> None:
        """Take a photo the stream's way: it ends the recording, the camera saves the photo, the stream resumes."""


class Tether:
    """One tether run: ``run`` holds the link in one thread; ``shoot``, ``stop`` and ``state`` may come from others
    (the installer page's server)."""

    def __init__(
        self,
        open_link: Callable[[], Transport],
        folder: Path,
        only: str = "both",
        settings: Mapping[int, int] | None = None,
        say: Callable[[str], None] = print,
        wait: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        stream: Stream | None = None,
        journal: Path | None = None,
    ) -> None:
        """Tether into ``folder``; ``settings`` (info id to value) are set over the cable for the run and written
        back at its end (``camrecipes.settings_for``). With ``stream``, the run rides along with a webcam stream:
        it uses the stream's link (``open_link`` is not used), takes photos through it, keeps quiet while it says so,
        and neither starts shooting, sets settings nor closes the link. ``journal`` is the restore file
        (``camjournal``): a killed session's settings go back at the start, and this run's wait there.
        """
        self.stream = stream
        if stream is not None:
            open_link = self._stream_link
            settings = {}
        self.open_link, self.folder, self.only = open_link, folder, only
        self.settings = dict(settings or {})
        self.say, self.wait, self.clock = say, wait, clock
        self.journal = journal if stream is None else None  # a stream restores its own
        self.report = Report(started=clock())
        self.status = WAITING
        self.error: str | None = None
        #: The camera's heat warning came on during the run; the image sensor's thresholds, once read.
        self.warning = False
        self.thresholds: tuple[int, int, int] | None = None
        self.shots_asked = 0
        #: Which files the camera saves for a photo (``camrecipes.picture_quality``), once connected.
        self.camera_saves: str | None = None
        #: When the link failed last (clock seconds).
        self.lost_at = 0.0
        self.stopping = threading.Event()
        self.watcher: Watcher | None = None
        #: How many shots from the computer the camera could not take, and whether its menu or playback, which
        #: refused the last one, still shows.
        self.shots_refused = 0
        self.menu_open = False

    def shoot(self) -> None:
        """Take one more photo from the computer (the run takes them one after another)."""
        self.shots_asked += 1

    def stop(self) -> None:
        """End the run at its next poll; the settings are written back and the link closed."""
        self.stopping.set()

    def state(self) -> dict[str, Any]:
        """What the page shows: the status, the folder, the error, the photos and files received, the last file."""
        last = self.report.files[-1]["path"] if self.report.files else None
        return {
            "status": self.status,
            "folder": str(self.folder),
            "only": self.only,
            "error": self.error,
            "warning": self.warning,
            "photos": len(self.report.completed),
            "files": len(self.report.files),
            "camera_saves": self.camera_saves,
            "skipped": len(self.report.skipped),
            "last_skipped": self.report.skipped[-1] if self.report.skipped else None,
            "last": last,
            "shots_waiting": self.shots_asked
            - self.shots_refused
            - len(self.report.shots),
            "menu_open": self.menu_open,
            "copying": self.watcher.copying if self.watcher is not None else None,
            # Stop was asked for, and the run has not ended yet
            "stopping": self.stopping.is_set() and self.status in RUNNING,
            # while reconnecting: the seconds left before the run gives up
            "wait_left": (
                round(max(0.0, RECONNECT_WAIT - (self.clock() - self.lost_at)))
                if self.status == RECONNECTING
                else None
            ),
        }

    def run(self, count: int | None = None, first_wait: float | None = 0.0) -> Report:
        """Tether until ``count`` photos have landed, every shot asked for (``shoot``) has landed when ``count``
        is None and shots were asked before the run, ``stop``, or Ctrl-C.

        Args:
            count: Stop after this many photos (by file name without its suffix) have landed.
            first_wait: How long to wait for the camera at the start (s); None: until ``stop``.

        Returns:
            The ``Report``.

        Raises:
            StartError: no camera answered within ``first_wait``, or the camera does not shoot for this computer.
            CameraGone: the camera did not come back after the link failed.
            SettingNotSet: a setting did not take.
            KeyboardInterrupt: Ctrl-C; the settings are written back and the link is closed first.

        Example:
            >>> Tether(open_mtp, Path("~/tether")).run(count=3)

        Camera:
            The rules of ``camrecipes.sync_objects`` and ``take_photo``; POC tether runs 2 and 3 (2026-12-13).
        """
        try:
            self._run(count, first_wait)
            self.status = STOPPED
        except KeyboardInterrupt:
            self.status = STOPPED
            raise
        except BaseException as error:
            self.status, self.error = FAILED, str(error) or type(error).__name__
            raise
        return self.report

    def _run(self, count: int | None, first_wait: float | None) -> None:
        """``run``'s work.

        Raises:
            StartError: as ``run``.
            CameraGone: as ``run``.
        """
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise FileError(_no_folder(self.folder, error)) from error
        until_shots = self.shots_asked > 0 and count is None
        cam = camrecipes.Cam(
            self._first_link(first_wait), self.say, self.wait, self.clock
        )
        if cam.link is None:
            return  # stopped before a camera came
        quiet = self.stream.quiet if self.stream is not None else (lambda: False)
        watcher = self.watcher = Watcher(cam, self.report, self.only, quiet)
        restored: list[camrecipes.Restore] = []
        serial, waiting = "", dict[str, camjournal.Pair]()
        try:
            if self.stream is None:
                _start(cam)
                serial = camprim.camera_serial(cam.link)
                left = camjournal.restore(cam, self.journal, serial, self.say)
                waiting = self._owner_values(cam) | left
                camjournal.keep(self.journal, serial, waiting)
            with camrecipes.settings_for(cam, self.settings) as restored:
                self.report.settings = {str(k): v for k, v in self.settings.items()}
                if self.settings.get(camrecipes.RAW_WITH_JPEG) == 1:
                    self.camera_saves = "both"
                with contextlib.suppress(UnavailableError, PermissionError):
                    self.camera_saves = camrecipes.picture_quality(cam)
                watcher.start()
                self.status = CONNECTED
                self.say(
                    f"tethering into {self.folder}; the card had {len(watcher.baseline)} files"
                )
                self._loop(cam, watcher, count, until_shots)
        finally:
            # settings_for fills the list when its block ends, the error case too
            self.report.settings_restored = [asdict(r) | {"ok": r.ok} for r in restored]
            if waiting:  # what did not go back waits for the next start
                back = {r.info: r.saved for r in restored if r.ok}
                camjournal.keep(
                    self.journal,
                    serial,
                    {
                        name: value
                        for name, value in waiting.items()
                        if back.get(camjournal.SETTINGS[name]) != value
                    },
                )
            if self.stream is None:  # a stream's link is the stream's to close
                with contextlib.suppress(UnavailableError, OSError):
                    cam.link.close()

    def _owner_values(self, cam: camrecipes.Cam) -> dict[str, camjournal.Pair]:
        """The camera's values that the run's ``settings`` replace, by their name in the restore file.

        Raises:
            UnavailableError: the link failed.
        """
        found = {}
        for name, info in camjournal.SETTINGS.items():
            if info in self.settings:
                value = (
                    camprim.get_setting(cam.link, info, stored=True),
                    camprim.get_setting(cam.link, info, stored=False),
                )
                if value != (self.settings[info],) * 2:
                    found[name] = value
        return found

    def _stream_link(self) -> Transport:
        """The stream's link.

        Raises:
            StartError: the stream has no link now (it reconnects).
        """
        assert self.stream is not None
        link = self.stream.link()
        if link is None:
            raise StartError("the webcam stream has no camera now")
        return link

    def _temperature(self, cam: camrecipes.Cam) -> bool:
        """Note the camera's temperatures; return True when the run must end before the camera's heat shutdown
        (then ``error`` says why). A WARNING sets ``warning``; the run goes on."""
        try:
            reading = camrecipes.read_temperature(cam, self.thresholds)
        except (UnavailableError, PermissionError):
            return False  # the next poll's own reads report a lost link
        self.thresholds = (reading.lock, reading.warn, reading.attention)
        self.report.note(
            cam.clock() - self.report.started,
            "temperature",
            body=reading.body,
            body_celsius=reading.body_celsius,
            sensor=reading.sensor,
            level=reading.level,
            state=reading.state,
            warn=reading.warn,
            lock=reading.lock,
        )
        cam.say(f"temperature: {reading.line()}")
        if (
            reading.state == "LOCK"
            or reading.sensor <= reading.lock + TEMPERATURE_LOCK_MARGIN
        ):
            self.error = "the camera is too hot: let it cool for 30 minutes out of the sun, then start again"
            return True
        if reading.state == "WARNING" or reading.level >= 2:
            self.warning = True
        return False

    def _first_link(self, first_wait: float | None) -> Any:
        """The first link, waiting for the camera up to ``first_wait`` (None: until ``stop``); None when stopped.

        Raises:
            StartError: no camera answered within ``first_wait``.
        """
        start = self.clock()
        while True:
            try:
                link = self.open_link()
                self.error = None
                return link
            except StartError as error:
                self.error = str(error)  # the page shows why it still waits
                waited = self.clock() - start
                if first_wait is not None and waited >= first_wait:
                    raise
            if self.stopping.is_set():
                self.error = None  # no failure: the user stopped the wait
                return None
            self.wait(POLL)

    def _loop(
        self,
        cam: camrecipes.Cam,
        watcher: Watcher,
        count: int | None,
        until_shots: bool,
    ) -> None:
        """Shoot and land files until the run's end.

        Raises:
            CameraGone: the link failed ``RECONNECT_TRIES`` times in a row, or the camera did not come back.
        """
        report = self.report
        files: dict[str, dict[str, str]] = {}
        completed: set[str] = set()
        paired: set[str] = set()
        shot_stem: str | None = None
        processed = 0
        shot_at: float | None = None
        failures = 0
        polls = 0
        sampled = -TEMPERATURE_EVERY  # the first poll samples the temperature
        while not self.stopping.is_set():
            polls += 1
            if (
                self.stream is None
                and shot_at is None
                and cam.clock() - sampled >= TEMPERATURE_EVERY
            ):
                # a webcam stream samples it itself; here once a minute, and never during a photo's save
                sampled = cam.clock()
                if self._temperature(cam):
                    break
            if polls % QUALITY_EVERY == 0 and shot_at is None:
                # the photographer may change the image quality on the camera during the run
                with contextlib.suppress(UnavailableError, PermissionError):
                    self.camera_saves = camrecipes.picture_quality(cam)
            if self.menu_open:
                with contextlib.suppress(UnavailableError, PermissionError):
                    self.menu_open = (
                        camprim.gui_state(cam.link) not in camrecipes.LIVE_VIEW_STATES
                    )
            if (
                shot_at is None
                and len(report.shots) + self.shots_refused < self.shots_asked
            ):
                if self.stream is not None:
                    self.stream.photo()
                else:
                    try:
                        camrecipes.take_photo(cam)
                    except camrecipes.NotInLiveView:
                        if until_shots:
                            raise  # a run for these shots alone cannot do its work
                        self.shots_refused, self.menu_open = (
                            self.shots_refused + 1,
                            True,
                        )
                        continue
                    except (StartError, PermissionError, camprim.ReplyError):
                        raise
                    except (UnavailableError, OSError) as error:
                        raise CameraGone(
                            "the camera was disconnected while taking a photo: check the card before you take it "
                            f"again ({error})"
                        ) from error
                shot_stem = None
                shot_at = cam.clock()
                report.shots.append({"at": round(shot_at - report.started, 3)})
                cam.say(f"photo {len(report.shots)} of {self.shots_asked} taken")
            try:
                _land(watcher, self.folder, report, cam.say)
            except UnavailableError as error:
                failures += 1
                if failures > RECONNECT_TRIES:
                    raise CameraGone(
                        f"the link failed {failures} times in a row: switch the camera off and on, then start again ({error})"
                    ) from None
                report.reconnects += 1
                report.note(cam.clock(), "reconnect", why=str(error))
                cam.say(f"the camera left ({error}): waiting for it")
                self.status, self.lost_at = RECONNECTING, cam.clock()
                if not _reopen(
                    cam, watcher, self.open_link, self.stopping, self.stream is None
                ):
                    return  # stopped while the camera was away
                self.status = CONNECTED
                continue
            failures = 0
            # Include files saved before a later transfer failed and the link reopened.
            for row in report.files[processed:]:
                path = Path(row["name"])
                stem = path.stem
                if stem not in files:
                    files[stem] = {}
                    if self.only == "both" and self.camera_saves == "both":
                        paired.add(stem)
                    if shot_at is not None and shot_stem is None:
                        shot_stem = stem
                files[stem][path.suffix.upper()] = path.name
                if stem not in completed and (
                    stem not in paired
                    or all(ext in files[stem] for ext in KINDS["both"])
                ):
                    completed.add(stem)
                    report.completed.append(stem)
                    if shot_at is not None and stem == shot_stem:
                        shot = report.shots[-1]
                        shot["latency_s"] = round(row["t"] - shot["at"], 3)
                        shot["files"] = list(files[stem].values())
                        shot_at = None
            processed = len(report.files)
            if shot_at is not None and cam.clock() - shot_at > SHOT_WAIT:
                report.shots[-1]["lost"] = True
                shot_at = None
            if count is not None and len(report.completed) >= count:
                return
            if (
                until_shots
                and len(report.shots) == self.shots_asked
                and shot_at is None
            ):
                return
            cam.wait(POLL)


def command_settings(raw_jpeg: bool, debug_log: bool) -> dict[int, int]:
    """Return the settings ``camera tether`` sets over the cable for its run, written back at the end.

    ``raw_jpeg`` sets RAW+JPEG, ``debug_log`` Debug Log On. The monitor's brightness stays as the user set it: the
    photographer composes on that screen.
    """
    settings: dict[int, int] = {}
    if raw_jpeg:
        settings |= camrecipes.RAW_AND_JPEG
    if debug_log:
        settings[camrecipes.DEBUG_LOG] = 1
    return settings


def run(
    open_link: Callable[[], Transport],
    folder: Path,
    shoot: int = 0,
    count: int | None = None,
    only: str = "both",
    settings: Mapping[int, int] | None = None,
    say: Callable[[str], None] = print,
    wait: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    journal: Path | None = None,
) -> Report:
    """Tether from the command line: ``shoot`` computer shots, or until ``count`` photos, or Ctrl-C (``Tether``).

    Args:
        open_link: Opens the camera's link; raises ``StartError`` while no camera answers.
        folder: Where the files go.
        shoot: Photos to take from the computer, one after another (0: none).
        count: Stop after this many photos (by file name without its suffix) have landed.
        only: ``both``, ``jpeg`` or ``raw``.
        settings: Settings to set over the cable for the run.
        say: Gets one line per file and per event.
        wait: Sleeps.
        clock: Seconds.
        journal: The restore file (``camjournal``).

    Returns:
        The ``Report``.

    Raises:
        StartError: the camera is not there, or does not shoot for this computer.
        CameraGone: the camera did not come back after the link failed.
        SettingNotSet: a setting did not take.
        KeyboardInterrupt: Ctrl-C.

    Example:
        >>> run(open_mtp, Path("~/tether"), shoot=3)

    Camera:
        As ``Tether.run``.
    """
    tether = Tether(
        open_link, folder, only, settings, say, wait, clock, journal=journal
    )
    tether.shots_asked = shoot
    return tether.run(count)


def _land(
    watcher: Watcher, folder: Path, report: Report, say: Callable[[str], None]
) -> None:
    """Poll once and record each file as soon as it is written.

    Raises:
        UnavailableError: the link failed.
        FileError: the folder is gone, its disk is full, or it takes no files.
    """
    for photo in watcher.poll():
        watcher.copying = photo.name
        try:
            data = watcher.fetch(photo)
            try:
                path = save(folder, photo.name, data)
            except OSError as error:
                raise FileError(
                    f"{_no_folder(folder, error)}: {photo.name} and any later photos were not copied. They are still "
                    "on the camera's card"
                ) from error
        finally:
            watcher.copying = None
        # taken only once written: a file whose read failed is read again after the reconnect
        watcher.taken.add((photo.name, photo.size))
        if path is None:
            continue
        clock = watcher.cam.clock
        report.files.append(
            {
                **asdict(photo),
                "written": len(data),
                "path": str(path),
                "t": round(clock() - report.started, 3),
            }
        )
        say(f"{path} ({len(data)} bytes, found by {photo.found})")


def _no_folder(folder: Path, error: OSError) -> str:
    """Why ``folder`` takes no file, in a few words."""
    if error.errno == errno.ENOSPC:
        return f'the disk with the folder "{folder.name}" is full'
    if not folder.is_dir():
        return f'the folder "{folder.name}" is gone'
    return f'EPM2Mod cannot write in the folder "{folder.name}"'


def _start(cam: camrecipes.Cam) -> None:
    """Start shooting (live 1) and light the camera's screen once, as a button press does: the camera may have
    switched it off while it waited on its USB screen.

    From webcam-16 the camera then keeps its own Backlit LCD time and wake; webcam-10 to webcam-15 switch the screen
    off again after that time, and older firmware answers 0x2005 and never switches it off.

    Raises:
        StartError, NotInLiveView, UnavailableError: as ``camrecipes.start_shooting``.
    """
    camrecipes.start_shooting(cam)
    camprim.screen_wake(cam.link)


def _reopen(
    cam: camrecipes.Cam,
    watcher: Watcher,
    open_link: Callable[[], Transport],
    stopping: threading.Event,
    own: bool = True,
) -> bool:
    """Close the old link, then open one again until the same camera answers, and start shooting on it. Another
    camera is not the one this run waits for: its old photos would land as new, and it would get the first camera's
    settings at the end. Return False when ``stopping`` ended the wait.

    Raises:
        CameraGone: the camera did not answer within ``RECONNECT_WAIT``.
    """
    if own:  # a stream's link is the stream's to close and to start
        with contextlib.suppress(UnavailableError, OSError):
            cam.link.close()
    start = cam.clock()
    while True:
        try:
            link = open_link()
            if camprim.camera_serial(link) != watcher.serial:
                if own:
                    link.close()
                raise StartError("another camera is connected")
            cam.link = link
            if own:
                _start(cam)
            watcher.start(cam.link)
            return True
        except (StartError, UnavailableError) as error:
            if stopping.is_set():
                return False
            if cam.clock() - start > RECONNECT_WAIT:
                raise CameraGone(
                    f"the camera did not come back within {RECONNECT_WAIT / 60:.0f} minutes: any photos you took after "
                    "the disconnect are on the camera's card"
                ) from error
            cam.wait(POLL)


def verdict(
    report: Report, shoot: int = 0, count: int | None = None
) -> list[tuple[str, bool, str]]:
    """Return each check of the run with its result: (name, passed, detail).

    Args:
        report: The run's report.
        shoot: The computer shots asked for.
        count: The photos asked for.

    Returns:
        One tuple per check; every check passes on a good run.
    """
    names = [f["name"] for f in report.files]
    keys = {(f["name"], f["size"]) for f in report.files}
    checks = [
        (
            "complete files",
            all(f["written"] == f["size"] for f in report.files),
            f"{len(names)} files",
        ),
        ("no duplicates", len(names) == len(set(names)), ", ".join(sorted(names))),
        (
            "no photo from before",
            not keys & set(map(tuple, report.baseline)),
            f"{len(report.baseline)} at start",
        ),
    ]
    if shoot:
        late = [s.get("latency_s") for s in report.shots]
        checks.append(
            ("all shots landed", len(late) == shoot and None not in late, str(late))
        )
        checks.append(
            (
                f"latency at most {LATENCY_MAX:.0f} s",
                all(x is not None and x <= LATENCY_MAX for x in late),
                str(late),
            )
        )
    if count is not None:
        checks.append(
            (
                f"{count} photos",
                len(report.completed) >= count,
                f"{len(report.completed)} landed",
            )
        )
    if report.settings:
        restored = report.settings_restored
        back = {str(r["info"]) for r in restored if r["ok"]}
        detail = "; ".join(
            f"{r['info']}: saved {tuple(r['saved'])}, read back {r['read_back'] and tuple(r['read_back'])}"
            for r in restored
        )
        checks.append(
            (
                "settings restored",
                back == set(report.settings),
                detail or "none written back",
            )
        )
    return checks


def write_report(
    report: Report, path: Path, checks: list[tuple[str, bool, str]]
) -> None:
    """Write the report and its checks as JSON."""
    doc = {
        **asdict(report),
        "checks": [{"name": n, "pass": p, "detail": d} for n, p, d in checks],
    }
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
