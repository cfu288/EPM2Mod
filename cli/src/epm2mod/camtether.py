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
import json
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import camprim, camrecipes
from .camlink import BUILD, NOT_SUPPORTED, OK, StartError, Transport
from .errors import UnavailableError

#: The file types of a photo, by ``--only``.
KINDS = {"both": (".JPG", ".ORF"), "jpeg": (".JPG",), "raw": (".ORF",)}
#: How often the watcher looks (s).
POLL = 1.0
#: The longest wait for a computer shot's files (s); then the shot counts as lost.
SHOT_WAIT = 30.0
#: The longest time from a shot to its last file written (s): the pass threshold of R6.
LATENCY_MAX = 10.0
#: How many times the start asks for objsync while it answers "not now" (0x2019).
START_TRIES = 10
#: How long a reconnect waits for the camera (s), and how many reconnects in a row, with no good poll between
#: them, end the run: a file that never reads in full must not retry for ever.
RECONNECT_WAIT, RECONNECT_TRIES = 300.0, 5


class CameraGone(UnavailableError):
    """The camera did not come back within ``RECONNECT_WAIT``, or the link failed ``RECONNECT_TRIES`` times in a
    row (exit status 6)."""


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
    shots: list[dict[str, Any]] = field(default_factory=list)
    reconnects: int = 0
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
        self.seen, self.free = set(), None
        # a stale list at the start gave old photos as new (POC tether run 2): the start needs a fresh one
        for _ in range(START_TRIES):
            answer = self._sync()
            if answer == OK:
                break
            if answer == NOT_SUPPORTED:
                raise StartError(
                    f"this camera's firmware has no objsync: flash {BUILD}"
                )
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
            if info.folder or not info.name.upper().endswith(self.kinds):
                continue
            if key in self.baseline or key in self.taken:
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


def save(folder: Path, name: str, data: bytes) -> Path | None:
    """Write ``data`` into ``folder`` as ``name`` through a ``.part`` file; return the path, or None when a file
    there already holds these bytes. A file of that name with other bytes is kept, and this one gets ``-2``,
    ``-3``."""
    path, n = folder / name, 1
    while path.exists():
        if path.read_bytes() == data:
            return None
        n += 1
        path = folder / f"{Path(name).stem}-{n}{Path(name).suffix}"
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    part.replace(path)
    return path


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
) -> Report:
    """Tether until ``shoot`` computer shots have landed, ``count`` photos have landed, or Ctrl-C.

    Args:
        open_link: Opens the camera's link; raises ``StartError`` while no camera answers.
        folder: Where the files go.
        shoot: Photos to take from the computer, one after another (0: none).
        count: Stop after this many photos (by file name without its suffix) have landed.
        only: ``both``, ``jpeg`` or ``raw``.
        settings: Settings to set over the cable for the run (info id to value); the old values are written back
            at the end (``camrecipes.settings_for``).
        say: Gets one line per file and per event.
        wait: Sleeps.
        clock: Seconds.

    Returns:
        The ``Report``.

    Raises:
        StartError: the first link could not open, or the camera does not shoot for this computer.
        CameraGone: the camera did not come back after the link failed.
        SettingNotSet: a setting did not take.
        KeyboardInterrupt: Ctrl-C; the settings are written back and the link is closed first.

    Example:
        >>> run(open_mtp, Path("~/tether"), shoot=3)

    Camera:
        The rules of ``camrecipes.sync_objects`` and ``take_photo``; POC tether runs 2 and 3 (2026-12-13).
    """
    folder.mkdir(parents=True, exist_ok=True)
    report = Report(started=clock())
    cam = camrecipes.Cam(open_link(), say=say, wait=wait, clock=clock)
    watcher = Watcher(cam, report, only)
    try:
        camrecipes.start_shooting(cam)
        with camrecipes.settings_for(cam, settings or {}):
            report.settings = {str(k): v for k, v in (settings or {}).items()}
            watcher.start()
            say(f"tethering into {folder}; the card had {len(watcher.baseline)} files")
            _loop(cam, watcher, open_link, folder, report, shoot, count)
    finally:
        with contextlib.suppress(UnavailableError, OSError):
            cam.link.close()
    return report


def _loop(
    cam: camrecipes.Cam,
    watcher: Watcher,
    open_link: Callable[[], Transport],
    folder: Path,
    report: Report,
    shoot: int,
    count: int | None,
) -> None:
    """Shoot and land files until the run's end (``run``).

    Raises:
        CameraGone: the link failed ``RECONNECT_TRIES`` times in a row, or the camera did not come back.
    """
    stems: set[str] = set()
    shot_at: float | None = None
    failures = 0
    while True:
        if shoot and shot_at is None and len(report.shots) < shoot:
            camrecipes.take_photo(cam)
            shot_at = cam.clock()
            report.shots.append({"at": round(shot_at - report.started, 3)})
            cam.say(f"photo {len(report.shots)} of {shoot} taken")
        try:
            landed = _land(watcher, folder, report, cam.say)
        except UnavailableError as error:
            failures += 1
            if failures > RECONNECT_TRIES:
                raise CameraGone(
                    f"the link failed {failures} times in a row ({error}): switch the camera off and on"
                ) from None
            report.reconnects += 1
            report.note(cam.clock(), "reconnect", why=str(error))
            cam.say(f"the camera left ({error}): waiting for it")
            _reopen(cam, watcher, open_link)
            continue
        failures = 0
        stems |= {Path(p.name).stem for p in landed}
        if shot_at is not None and landed:
            report.shots[-1]["latency_s"] = round(cam.clock() - shot_at, 3)
            report.shots[-1]["files"] = [p.name for p in landed]
            shot_at = None
        elif shot_at is not None and cam.clock() - shot_at > SHOT_WAIT:
            report.shots[-1]["lost"] = True
            shot_at = None
        if count is not None and len(stems) >= count:
            return
        if shoot and len(report.shots) == shoot and shot_at is None:
            return
        cam.wait(POLL)


def _land(
    watcher: Watcher, folder: Path, report: Report, say: Callable[[str], None]
) -> list[Photo]:
    """Poll once and write each new file; return those written.

    Raises:
        UnavailableError: the link failed.
    """
    landed = []
    for photo in watcher.poll():
        data = watcher.fetch(photo)
        path = save(folder, photo.name, data)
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
        landed.append(photo)
    return landed


def _reopen(
    cam: camrecipes.Cam, watcher: Watcher, open_link: Callable[[], Transport]
) -> None:
    """Close the old link, then open one again until the camera answers, and start shooting on it.

    Raises:
        CameraGone: no camera answered within ``RECONNECT_WAIT``.
    """
    with contextlib.suppress(UnavailableError, OSError):
        cam.link.close()
    start = cam.clock()
    while True:
        try:
            cam.link = open_link()
            camrecipes.start_shooting(cam)
            watcher.start(cam.link)
            return
        except (StartError, UnavailableError) as error:
            if cam.clock() - start > RECONNECT_WAIT:
                raise CameraGone(
                    f"the camera did not come back in {RECONNECT_WAIT:.0f} s ({error}): connect it, then run again"
                ) from None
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
    stems = {Path(n).stem for n in names}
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
        checks.append((f"{count} photos", len(stems) >= count, f"{len(stems)} landed"))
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
