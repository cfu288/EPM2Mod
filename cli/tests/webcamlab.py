"""What the camera cases of the webcam, tethering and the screen over USB share: the sessions through the shipped code,
the card's files, and the backlight's state read during a session. The stream runs on Linux too; only the app's webcam
needs a Mac (``serve.make_webcam``).
"""

from __future__ import annotations

import contextlib
import socket
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

import envs
from envs import Env
from featurelab import event_words

from epm2mod import (
    camempty,
    camlink,
    cammovie,
    camprim,
    camrecipes,
    camrun,
    camscreen,
    camshot,
    camshell,
    camtether,
    camwebcam,
)
from epm2mod.camera import Camera


def _free_port() -> int:
    """A port no program listens on now: the menu bar app holds the webcam's own 8484 (camera task 050)."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


#: The webcam's stream port in these checks (a free one, so the menu bar app may keep 8484), and the app's port.
PORT = _free_port()
#: The longest wait for a webcam session to start (s): the first start of the app also installs PyAV.
START_WAIT = 180.0


def say(lines: list[str]) -> Any:
    """A ``say`` that keeps each line with its time."""
    return lambda text: lines.append(f"{time.monotonic():.1f} {text}")


def soak_checks(
    report: dict[str, Any], stop: dict[str, Any] | None = None
) -> list[tuple[str, bool, str]]:
    """The release test plan's soak criteria of a saved soak report: W2-W9 and W14 (``camwebcam.verdicts``), RULE.

    RULE is judged on the samples that the stop decision read (``stop``: the judge's decision as saved, with its
    sample count and elapsed time); the samples the session adds after the stop are kept but do not change it (Mac
    run 024: the end samples turned a pass into "continue"). With no decision, on all the samples.
    """
    samples = report["samples"]
    rule = (
        camwebcam.stop_rule(samples[: stop["samples"]], stop["elapsed"])
        if stop
        else camwebcam.stop_rule(samples, samples[-1]["at"] if samples else 0.0)
    )
    return [v for v in camwebcam.verdicts(report) if v[0] != "W13"] + [
        ("RULE", rule[0] == "pass", rule[1])
    ]


def empty_movies(link: Any) -> list[camempty.Movie]:
    """The 0-byte MOV files on the card, from objsync's own scan of it. The MTP list, which this read before, leaves
    out every file of size 0 that came since the camera was plugged in, so it passed with such files on the card
    (camera 2026-12-25)."""
    cam = camrecipes.Cam(link)
    Camera(cam).sync()  # until it answers: the scan asks once
    found = camempty.scan(cam)
    if found is None:
        raise RuntimeError("the camera did not scan its card")
    return found


def noted_movies(link: Any) -> list[camempty.Movie]:
    """The empty movies of this camera's sessions that the first start after a new connection deletes."""
    from epm2mod import macptp

    return camempty.noted(macptp.JOURNAL, camprim.camera_serial(link))


def stray_movies(link: Any, before: list[camempty.Movie]) -> list[str]:
    """The empty movies that came since ``before`` and that no later start would delete."""
    known = [*before, *noted_movies(link)]
    return [m[0] for m in empty_movies(link) if m not in known]


def to_usb_screen(env: Env, say: Any, case: Any = None) -> int:
    """Restart the camera with the cable in (``camrecipes.restart_camera``): with USB Mode MTP it comes back at its
    USB screen, the only screens the flash uploads from (``camrecipes.PC_SCREENS``). Live 0x200 alone leaves live
    view up after a webcam session (camera tasks 054-056). Our session is not opened again after the restart: live 1
    leaves the USB screen (``camrun``), and the flash reads the screen without it. ``case`` counts its shots across the
    restart (``CameraCase.restarts``).

    Returns:
        The GUI state after the restart.

    Raises:
        pytest.fail: the camera is not at a PC screen.
    """
    cam = camrecipes.Cam(env.opener("mtp"), say=say)  # type: ignore[attr-defined]
    camrecipes.open_session(cam)
    back: list[Any] = []

    def reopen(mode: str) -> None:
        """The new link, kept here: a None answer stops ``restart_camera`` from opening our session on it."""
        back.append(env.opener(mode))  # type: ignore[attr-defined]

    def restart() -> Any:
        """The restart; the new link."""
        camrecipes.restart_camera(cam, "mtp", reopen)
        return back[-1]

    if case is None:
        restart()
    else:
        case.restarts(cam.link, restart)
    link = back[-1]
    state = camprim.gui_state(link)
    link.close()
    if state not in camrecipes.PC_SCREENS:
        pytest.fail(
            f"after the restart the camera shows GUI state 0x{state:04X}, not its USB screen (0x6003 to 0x6005): "
            "the flash would refuse it, so nothing was flashed"
        )
    return state


#: The frame list's RAM and the bytes around it that no other code may write (the list is 0xBE4F7200-0xBE4F7408).
LIST_RAM, LIST, LIST_END = (0xBE4F7198, 0xBE4F9000), 0xBE4F7200, 0xBE4F7408


def list_ram(link: Any) -> bytes:
    """The frame list's RAM and its neighbours, by peek."""
    lo, hi = LIST_RAM
    return b"".join(
        camprim.peek(link, a, min(0x800, hi - a)) for a in range(lo, hi, 0x800)
    )


def list_ram_check(before: bytes, after: bytes) -> tuple[str, bool, str]:
    """FL6: no word outside the list changed between the two reads, and the list's magic word is set."""
    lo = LIST_RAM[0]
    outside = [
        hex(lo + i)
        for i in range(0, len(after), 4)
        if after[i : i + 4] != before[i : i + 4] and not LIST <= lo + i < LIST_END
    ]
    magic = int.from_bytes(after[LIST - lo : LIST - lo + 4], "little")
    return (
        "FL6",
        not outside and magic == cammovie.FRAME_LIST_MAGIC,
        f"words changed outside the list: {len(outside)} {outside[:4]}; magic 0x{magic:08X}",
    )


def movies(link: Any) -> dict[str, tuple[int, int]]:
    """The card's MOV files over MTP: name -> (handle, size)."""
    camera = Camera(camrecipes.Cam(link))
    camera.sync()
    files = [f for f in camera.files() if f.name.upper().endswith(".MOV")]
    return {f.name: (f.handle, f.size) for f in files}


#: The Backlit LCD time the screen check sets (s; setting 161), and how long it reads the timer after each event.
SCREEN_BACKLIT, SCREEN_WATCH = 8, 13.0
#: The webcam session of the screen case: its longest length (s), and the seconds in which it may still light the screen
#: by itself after its start.
SCREEN_SESSION, SCREEN_START = 120, 10.0
#: The longest wait for the screen to go dark: the Backlit LCD time and ``camscreen.SLACK``, and a margin that the
#: judge then fails (s).
SCREEN_DARK = 15.0


class ScreenWatch:
    """The backlight's state every ``EVERY`` s and the Debug Log's records, by phase, on whatever link is open.

    It only peeks, from its own thread; the link's lock makes each peek one whole exchange. The log's rings hold 512
    records and live view fills them in under a minute, so they are read every ``LOG_EVERY`` s.
    """

    EVERY, LOG_EVERY = 0.25, 3.0

    def __init__(self, words: Any) -> None:
        """No link and no phase yet; ``words`` decodes the Debug Log."""
        self.words = words
        self.samples: list[tuple[float, str, int, int]] = []
        self.records: dict[str, list[dict[str, Any]]] = {}
        self.presses: list[tuple[str, float | None, float | None]] = []
        self.phase, self.lost, self.error = "", 0, ""
        self.now = (0.0, 0, 0)
        self.link: Any = None
        self.seen: list[int] | None = None
        self.lock = threading.RLock()
        self.began = self.logged = time.monotonic()
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _loop(self) -> None:
        """Sample until ``stop``; a link that ends drops out until ``use`` gives the next one."""
        while not self.stopped.wait(self.EVERY):
            with self.lock:
                if self.link is None:
                    continue
                try:
                    now = time.monotonic()  # when the reading started: see ``until``
                    held, lit = camscreen.read_light(self.link)
                    self.now = (now, held, lit)
                    self.samples.append(
                        (round(now - self.began, 2), self.phase, held, lit)
                    )
                    if now - self.logged >= self.LOG_EVERY:
                        self._log()
                except (
                    Exception
                ) as error:  # the session closed its link: the next phase brings one
                    self.link, self.error = None, f"{type(error).__name__}: {error}"

    def start_at(self, link: Any) -> None:
        """Count the log's records from here on: what the rings overwrote of earlier work is no loss of this test."""
        self.seen = camrun.Rings(link, self.words).seen

    def _log(self) -> None:
        """Add the records written since the last read to this phase."""
        rings = camrun.Rings(self.link, self.words)
        if self.seen is not None:
            # a count below the cursor: the ring started again, so all of it is new (as camrun.read_log)
            rings.seen = [s if s <= n else 0 for s, n in zip(self.seen, rings.seen)]
        self.records.setdefault(self.phase, []).extend(rings.poll())
        self.seen, self.logged = rings.seen, time.monotonic()
        self.lost += rings.lost

    def use(self, link: Any, phase: str = "") -> Any:
        """Read ``link`` from now on (None: none), in ``phase`` when it is given; return it."""
        with self.lock:
            if self.link is not None:
                with contextlib.suppress(Exception):
                    self._log()
            self.link, self.phase = link, phase or self.phase
        return link

    def until(self, lit: int, timeout: float) -> float | None:
        """Wait until a reading that starts after this call has the backlight ``lit`` (dark: held off too); the
        seconds it took, None after ``timeout``."""
        start = time.monotonic()
        while time.monotonic() - start < timeout:
            read, held, now = self.now
            if read >= start and now == lit and held == 1 - lit:
                return round(time.monotonic() - start, 1)
            time.sleep(self.EVERY / 2)
        return None

    def wrote(self, action: int, timeout: float) -> bool:
        """Wait until the Debug Log of this phase has the ``usb_screen`` record ``action``. The backlight cannot show the end
        of a session: usb-screen looks every 0.5 s, and until then the screen is as dark as in the session.
        """
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self.lock:
                if self.link is None:
                    return False
                self.logged = 0.0  # the thread reads the log with its next reading
                found = camscreen.screen_records(self.records.get(self.phase, []))
            if action in [a for a, _, _ in found]:
                return True
            time.sleep(self.EVERY)
        return False

    def press(self, link: Any, name: str, lit: Any = lambda: None) -> None:
        """Press the shutter button halfway over the cable, and time the light and the dark after it; ``lit`` runs
        between the two."""
        start = time.monotonic()
        with (
            camshell.deferred_signals()
        ):  # a press without its release leaves the button held
            camrecipes.press_key(link, camprim.Key.SHUTTER_HALF, time.sleep, 0.25)
        on = self.until(1, 5.0)
        lit()
        off = None if on is None else self.until(0, SCREEN_DARK)
        if off is not None:
            off = round(time.monotonic() - start, 1)
        self.presses.append((name, on, off))

    def stop(self) -> None:
        """End the thread."""
        self.use(None)
        self.stopped.set()
        self.thread.join()


def webcam(
    env: Env,
    lines: list[str],
    steps: Callable[[camwebcam.Session, list[Any], threading.Event], None],
    use: Callable[[Any], Any] = lambda link: link,
) -> camwebcam.Report:
    """A webcam session as the shipped command runs it, with ``steps`` (the session, its links, its stop event) in a thread
    of their own once the stream runs; their end stops the session. ``use`` gets each link.
    """
    from epm2mod import macptp

    report, stop, session = camwebcam.Report(), threading.Event(), camwebcam.Session()
    links: list[Any] = []

    def open_link() -> Any:
        """The session's own link."""
        links.append(use(env.same(camlink.connect(env.allow, "mtp"))))  # type: ignore[attr-defined]
        return links[-1]

    def drive() -> None:
        """Wait for the stream, then the steps."""
        try:
            end = time.monotonic() + START_WAIT
            while session.quiet() and time.monotonic() < end and not stop.is_set():
                time.sleep(0.2)
            steps(session, links, stop)
        except Exception as error:  # the judge fails on what is missing
            lines.append(f"webcam steps: {type(error).__name__}: {error}")
        finally:
            stop.set()

    driver = threading.Thread(target=drive, daemon=True)
    driver.start()
    try:
        camwebcam.run(
            lambda: cammovie.open_recorder(
                open_link, say(lines), journal=macptp.JOURNAL
            ),
            camwebcam.Decoder(1920),
            camwebcam.Latest(),
            report,
            stop,
            seconds=SCREEN_SESSION,
            say=say(lines),
            session=session,
        )
    finally:
        stop.set()
        driver.join(60)
    return report


def webcam_screen(
    env: Env, watch: ScreenWatch, lines: list[str], folder: Path
) -> tuple[camwebcam.Report, camtether.Report]:
    """A webcam session with a quiet start, a half press, the computer's photo into ``folder`` and another half press, each
    after the screen is dark; the reports of the stream and of the photo."""
    photos: list[camtether.Report] = []

    def steps(
        session: camwebcam.Session, links: list[Any], stop: threading.Event
    ) -> None:
        """What the photographer does during the session."""
        run = camtether.Tether(
            lambda: links[-1], folder, say=say(lines), stream=session
        )
        photos.append(run.report)
        runner = threading.Thread(target=lambda: run.run(count=1), daemon=True)
        runner.start()
        try:
            stop.wait(SCREEN_START)
            watch.use(watch.link, "webcam")
            watch.press(links[-1], "webcam")
            watch.use(watch.link, "photo")
            run.shoot()
            end = time.monotonic() + 40
            while time.monotonic() < end and (
                session.quiet() or not run.report.completed
            ):
                time.sleep(0.2)
            watch.until(0, SCREEN_DARK)
            watch.use(watch.link, "after the photo")
            watch.press(links[-1], "after the photo")
        finally:
            run.stop()
            runner.join(30)

    report = webcam(env, lines, steps, lambda link: watch.use(link, "webcam start"))
    return report, photos[0] if photos else camtether.Report(0.0)


def tether(
    env: Env,
    folder: Path,
    photos: int,
    lines: list[str],
    before: Callable[[Any], None] = lambda link: None,
    use: Callable[[Any], Any] = lambda link: link,
) -> camtether.Report:
    """Tethered shooting as ``epm2mod camera tether`` runs it, with ``photos`` presses of the shutter button, each after
    the photo before it has landed in ``folder``. ``before`` runs once the camera shoots; ``use`` gets each link.
    """
    links: list[Any] = []

    def open_link() -> Any:
        """The run's own link."""
        links.append(use(env.same(camlink.connect(env.allow, "mtp"))))  # type: ignore[attr-defined]
        return links[-1]

    run = camtether.Tether(open_link, folder, say=say(lines))

    def shoot() -> None:
        """The run; its error is in ``run.error``."""
        with contextlib.suppress(Exception):
            run.run(count=photos)

    runner = threading.Thread(target=shoot, daemon=True)
    runner.start()
    try:
        end = time.monotonic() + 60
        while run.status == camtether.WAITING and time.monotonic() < end:
            time.sleep(0.2)
        if run.status == camtether.CONNECTED:
            before(links[-1])
            for n in range(photos):
                camrecipes.take_photo(camrecipes.Cam(links[-1]))
                end = time.monotonic() + 60
                while len(run.report.completed) <= n and time.monotonic() < end:
                    time.sleep(0.2)
            runner.join(60)
    finally:
        run.stop()
        runner.join(60)
    lines.append(f"tether: {run.status}, error {run.error}")
    return run.report


# ---- what several camera cases look at (featurecases.CameraCase.once)


@dataclass
class ScreenSession:
    """A session with the screen watched: the records and readings, and what the computer got."""

    watch: ScreenWatch
    stream: camwebcam.Report | None = None
    photos: camtether.Report | None = None
    #: What live view showed after the session (``live_view_after``).
    after: str = ""


def photo_in_a_webcam_session(c: Any) -> ScreenSession:
    """A webcam session with a press, a photo from the Mac and a press after it, and the time after it, with the screen watched."""
    c.start({camscreen.BACKLIT_LCD: SCREEN_BACKLIT})
    c.env.expect(1)
    watch = ScreenWatch(event_words(c.env.env.build))
    folder = envs.REPORTS / "cases" / "webcam-photo"
    lines: list[str] = []
    done = ScreenSession(watch)
    try:
        with c.released():
            done.stream, done.photos = webcam_screen(c.env.env, watch, lines, folder)
            link = watch.use(c.env.env.opener("mtp"), "after")
            watch.wrote(camscreen.ON_END, SCREEN_START)
            watch.until(0, SCREEN_DARK)
            watch.use(None)
            link.close()
    finally:
        watch.stop()
    c.notes["the last lines"] = lines[-3:]
    return done


#: The part of each video page that is read: its middle. Live view draws the two pages in turn.
VIDEO_PAGES, VIDEO_PART = camshot.PAGES, (0x78000, 0x10000)


def has_picture(link: Any) -> bool:
    """Whether live view has a picture: False when a video page holds one value (camera 2026-12-28)."""
    start, size = VIDEO_PART
    parts = [link.peek(page + start, size) for page in VIDEO_PAGES]
    # every other byte is brightness; the noise of the sensor gives a dark room more than 3 values
    return min(len(set(p[::2])) for p in parts) > 3


def live_view_after(env: Any) -> str:
    """What live view shows 3 s after another program ended its session: "a picture" or "black"
    (``has_picture``). The link sends no live, which brings the picture back (camera 2026-12-28).
    """
    link = env.opener("mtp")
    try:
        time.sleep(3)
        return "a picture" if has_picture(link) else "black"
    finally:
        link.close()


def two_tethered_photos(c: Any) -> ScreenSession:
    """Tethered shooting that starts with a dark screen, a press, and two photos with the shutter button."""
    c.start({camscreen.BACKLIT_LCD: SCREEN_BACKLIT})
    c.env.expect(2)
    watch = ScreenWatch(event_words(c.env.env.build))
    folder = envs.REPORTS / "cases" / "tethering"
    lines: list[str] = []
    done = ScreenSession(watch)

    def dark_then_press(link: Any) -> None:
        """What happens before the photos."""
        watch.until(0, SCREEN_DARK)
        watch.press(link, "tether")

    try:
        with c.released():
            dark = watch.use(c.env.env.opener("mtp"), "before")
            watch.start_at(dark)
            watch.until(0, SCREEN_DARK)
            watch.use(None)
            dark.close()
            done.photos = tether(
                c.env.env,
                folder,
                2,
                lines,
                dark_then_press,
                lambda link: watch.use(link, "tether"),
            )
            done.after = live_view_after(c.env.env)
    finally:
        watch.stop()
    c.notes["the last lines"] = lines[-3:]
    return done
