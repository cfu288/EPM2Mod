"""The environments a check runs in: the boot lab (``emulator``) and the E-PM2 over the cable (``camera``). A check asks for
what it needs with ``env.need(...)``, and an environment without it skips the check with its reason.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, NoReturn

import pytest

from epm2mod import (
    camcard,
    camempty,
    camlink,
    camprim,
    camrecipes,
    camrestore,
    camrun,
    camshell,
    macptp,
)
from epm2mod.errors import Epm2ModError, UnavailableError
from epm2mod.fileio import write_json

ROOT = Path(__file__).resolve().parents[2]
#: The ``measure`` fixture: (what, measured, expected).
Measure = Callable[[str, Any, Any], None]


BUILDS = ROOT / "data" / "builds"


def pinned() -> str:
    """The pinned build's name."""
    pin = json.loads((ROOT / "data" / "pinned-build.json").read_text())
    return Path(pin["build"]).stem


def build_of_label(label: str | None) -> tuple[str, str]:
    """(the build description whose label the camera reports, '') or ('', why there is none or more than one)."""
    names = sorted(
        f.stem
        for f in BUILDS.glob("*.json")
        if label and json.loads(f.read_text()).get("label") == label
    )
    if len(names) == 1:
        return names[0], ""
    if not names:
        return (
            "",
            f"the camera runs {label or 'no EPM2Mod build'}, which no build description in data/builds has",
        )
    return (
        "",
        f"the camera runs {label}, the label of {', '.join(names)}: name the one it runs with --build",
    )


def build_check(build: str, label: str | None) -> str:
    """'' when the camera's label ``label`` is the one of build description ``build``, else why not."""
    path = BUILDS / f"{build}.json"
    if not path.is_file():
        return f"no build description data/builds/{build}.json"
    want = json.loads(path.read_text()).get("label")
    return (
        ""
        if label == want
        else f"the camera runs {label or 'no EPM2Mod build'}, not {build} ({want})"
    )


#: Where the camera cases save their files: photos, reports, the flight log.
REPORTS = ROOT / "build" / "test-reports" / "camera"
#: The settings that a session found, until they are back on the camera, and where a session before 2026-12-26 kept them.
STATE_FILES = "camera-state-*.json"
OLD_REPORTS = ROOT / "build" / "test-reports" / "e2e"
#: Before the name of a state file: its copy while the next session starts (``after_a_kill``).
EARLIER = "earlier-"
#: The longest wait for a camera whose link was lost (s).
RECONNECT = 60.0
#: How long a camera that was stopped in a case must write nothing before its card is looked at (s).
QUIET = 2.0


class Env:
    """One environment. ``cam`` is the recipe context where there is one; ``build`` the build under test."""

    name = "none"
    #: capability -> "" when present, else why it is missing. cam: the camera over the cable; script: the gate tools.
    can: dict[str, str] = {}

    def __init__(self, build: str) -> None:
        """Remember the build; a subclass opens its link."""
        self.build = build
        self.cam: camrecipes.Cam | None = None

    def need(self, *capabilities: str) -> camrecipes.Cam:
        """Skip the running check unless this environment has every capability; return its ``cam`` (if any)."""
        for c in capabilities:
            why = self.can.get(c, f"no {c}")
            if why:
                pytest.skip(f"{self.name}: {why}")
        return self.cam  # type: ignore[return-value]

    def close(self) -> list[str]:
        """End the environment's link; what the tests left changed, one line each."""
        return []


class EmulatorEnv(Env):
    """The boot lab: the gate tools, on the build's Disable IBIS image."""

    name = "emulator"
    can = {"cam": "the boot lab has no cable link", "script": ""}

    def tool(
        self, *args: str, timeout: float = 1800
    ) -> subprocess.CompletedProcess[str]:
        """Run a command of the checkout (``uv run ...``) from the repository root; return its result."""
        return subprocess.run(
            ["uv", "run", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=timeout,
        )


class Recorded:
    """A camera link that keeps the last command sent on it (``last``: op, args, sent and ended times) for the flight
    recorder. Peeks are not commands here: the runner peeks the GUI state between every two of them. The recorder
    reads through ``inner``, so its own peeks change nothing here."""

    def __init__(self, inner: Any, down: list[str] | None = None) -> None:
        """Wrap ``inner``, a ``camlink.Transport``."""
        object.__setattr__(self, "inner", inner)
        object.__setattr__(self, "last", {})
        #: the keys that are down, in the order of their presses: one list for all links of a session (``down``)
        object.__setattr__(self, "down", [] if down is None else down)

    def __getattr__(self, name: str) -> Any:
        """The inner link's attribute; its commands record themselves in ``last`` first."""
        value = getattr(self.inner, name)
        if name not in ("live", "shell", "read", "close"):
            return value

        def sent(*args: Any) -> Any:
            last = {"op": name, "args": args, "sent": round(time.time(), 3)}
            object.__setattr__(self, "last", last)
            key = re.fullmatch(r"ui key (.*) ([01])", str(args[0]) if args else "")
            if name == "shell" and key and key[2] == "0":
                self.down.append(key[1])  # before it is sent: a stop may come after
            try:
                answer = value(*args)
                if name == "shell" and key and key[2] == "1" and key[1] in self.down:
                    self.down.remove(
                        key[1]
                    )  # a stop before the camera had it: the key is still down
                return answer
            finally:
                last["ended"] = round(time.time(), 3)

        return sent

    def __setattr__(self, name: str, value: Any) -> None:
        """Set it on the inner link (the layers set its state there)."""
        setattr(self.inner, name, value)


def let_go(link: Any) -> None:
    """Release the keys that a stopped step holds (``Recorded.down``)."""
    for key in reversed(list(link.down)):
        camprim.shell(link, f"ui key {key} 1")


#: What the flight recorder peeks each second: name -> (uncached address, bytes). V = the firmware code that reads or
#: writes the word (stock 1.6, block 0), I = its meaning inferred from that code.
FLIGHT_WORDS = {
    "gui": (camprim.GUI_STATE, 2),
    "media_writing": (camprim.MEDIA_WRITING, 4),
    # TAKE_FUNC_CP's state word 0x6051629C (V: written by TAKE_FUNC_CP 0x7E5996F8, e.g. 0x7E5996B9, 0x7E5998D1)
    "take_func_cp": (0xA051629C, 4),
    # the battery check's words 0x60503A38-47; +2 the level `pwr level` prints (V: 0x7E53A340 reads 0x60503A3A)
    "battery": (0xA0503A38, 16),
    # the power block 0x604154E0-503: +4 a byte the power path reads (V: 0x7E45D41A), +6 the power-on factor
    # (V: 0x7E45D407), +0x18 to +0x23 the image sensor's temperature state and readings (V: `per ccdtemp`,
    # 0x7E45DCFA-0x7E45DD99)
    "power": (0xA04154E0, 0x24),
    # the value the firmware logs as "SLEEP TIMER(%d)" (V: stored at 0x602B205C by 0x7E997D16; I: the sleep setting)
    "sleep_timer": (0xA02B205C, 4),
    # 1 = the camera refuses the shutter (V: 0x7E969AA1 reads it for 0x7E98849B); live view was black too until a restart
    # (camera 2026-12-28)
    "shutter_refused": (0xA02B0D10, 4),
    # the high byte (0x60503AD1) is 1 after the stabilizer reported a failure (V: set by 0x7E53E1E0 and 0x7E53E24A). A peek
    # needs an even address
    "stabilizer_damage": (0xA0503AD0, 2),
}


class FlightRecorder:
    """The host's record of the camera's last state before a drop: while a camera session is open, a thread samples
    every ``PERIOD`` s and appends one JSON line to ``path``, flushed at once, so the file outlives the camera.

    Each line: the time, the last command sent (``Recorded.last``) and the suite's last mark (the script step), then
    the ``FLIGHT_WORDS`` and the Debug Log records written to the RAM rings since the last sample, decoded. Peeks only:
    no shell line, so no ``live`` (over MTP only a shell line needs live first). A sample skips the camera while the
    link is released or busy (``CameraEnv.lock``: a USB switch, a snapshot), and reads only the GUI and the write
    flag while the camera writes a photo. A failed read is written as the line's ``error`` and the thread goes on: a
    drop shows as the first error line after the last good one.
    """

    PERIOD = 1.0

    def __init__(self, env: CameraEnv, path: Path, words: Any) -> None:
        """Open ``path`` for appending and start sampling ``env``'s link; ``words`` decodes the Debug Log."""
        path.parent.mkdir(parents=True, exist_ok=True)
        self.env, self.path, self.words = env, path, words
        self.file = path.open("a", encoding="utf-8")
        self.rings: Any = None
        self.rings_link: Any = None
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _loop(self) -> None:
        """Sample until ``stop``."""
        while not self.stopped.wait(self.PERIOD):
            self.sample()

    def _read(self, link: Any) -> dict[str, Any]:
        """The words and the new log records, on ``link`` (the inner link: not counted as commands)."""
        from epm2mod import camrun

        out: dict[str, Any] = {}
        for name, (address, length) in FLIGHT_WORDS.items():
            data = camprim.peek(link, address, length)
            value = int.from_bytes(data, "little")
            out[name] = (
                hex(value) if name == "gui" else value if length <= 4 else data.hex()
            )
            if name == "media_writing" and value:
                return out  # the camera writes a photo: nothing more until it ends
        if (
            self.rings_link is not link
        ):  # a new link (a USB switch, a released link back): count from now
            self.rings, self.rings_link = camrun.Rings(link, self.words), link
        out["log"] = self.rings.poll()
        out["log_lost"] = self.rings.lost
        return out

    def sample(self) -> dict[str, Any]:
        """Take one sample, append it to the file and flush it; return it."""
        link = self.env.link
        out: dict[str, Any] = {
            "t": round(time.time(), 3),
            "last": dict(getattr(link, "last", {})),
            "mark": self.env.marks[-1]["event"] if self.env.marks else "",
        }
        if link is None:
            out["skipped"] = "link released"
        elif not self.env.lock.acquire(blocking=False):
            out["skipped"] = "link busy"
        else:
            try:
                out.update(self._read(getattr(link, "inner", link)))
            except (
                Exception
            ) as error:  # a lost link is the record's point, not a crash of the session
                out["error"] = f"{type(error).__name__}: {error}"
            finally:
                self.env.lock.release()
        self.file.write(json.dumps(out, default=str) + "\n")
        self.file.flush()
        return out

    def stop(self) -> None:
        """End the thread and close the file."""
        self.stopped.set()
        self.thread.join()
        self.file.close()


def tell(text: str, tty: str = "/dev/tty") -> None:
    """Write ``text`` on the terminal, past pytest's capture (the question of ``camflash.ask_owner`` goes there too);
    to stderr with no terminal."""
    try:
        with open(tty, "w") as out:
            out.write(text + "\n")
    except OSError:
        print(text, file=sys.__stderr__)


class AnotherCamera(Epm2ModError):
    """The camera on the cable is not the one of this session. Nothing was written on it."""


#: The files of one shot, by what ``camrecipes.picture_quality`` says of the camera's image quality.
FILES_OF = {"both": ("JPG", "ORF"), "raw": ("ORF",), "jpeg": ("JPG",)}


#: MOV_TASK's states (cammovie.MOV_STATE) in which a movie is not whole on the card yet: 5 starts, 6 records, 10 and 11
#: close the file. In 10 the card is idle and the refresh answers "done", without the movie (camera 2026-12-26, 5 of 8).
MOVIE_OPEN = (5, 6, 10, 11)


def sync(cam: camrecipes.Cam) -> None:
    """Bring the camera's list up to the card, once a movie is closed. An old list says nothing about which files are new.
    0x2019 is "not now, ask again", which the camera answers for some seconds after a movie.
    """
    from epm2mod import cammovie

    for _ in range(30):
        state = camprim.peek(cam.link, cammovie.MOV_STATE, 4)
        if int.from_bytes(state, "little") not in MOVIE_OPEN:
            break
        cam.wait(0.5)
    else:
        raise RuntimeError("the camera is still recording or closing a movie")
    for _ in range(10):
        answer = camrecipes.sync_objects(cam)
        if answer == camlink.OK:
            return
        cam.wait(1.0)
    raise RuntimeError(f"cannot refresh the camera's list of files: 0x{answer:04X}")


class CameraEnv(Env):
    """The E-PM2 over the cable, on the machine it is plugged into: the cable runner, with our session in USB mode MTP
    shooting from the computer (live 1) so the camera shows still live view, keys and the shell answer. The camera is
    found in either USB mode (``camlink.connect_any``); a check that needs the other mode switches to it with the cable
    left in (``switch``, ``camrecipes.usb_switch``).
    """

    name = "camera"
    can = {"cam": "", "script": "the camera runs no gate tool"}

    def __init__(self, build: str, link: Any = None) -> None:
        """Open the link (or use ``link``: the self-check's fake camera), start our session, refuse another build. What stops it after its first change on the camera puts the camera back (``close``)."""
        from epm2mod import cammovie

        super().__init__(build)
        self.allow = camshell.AllowList.load(
            json.loads((ROOT / "data" / "cam" / "allow.json").read_text())
        )
        self.lock = threading.Lock()
        #: what happened and when, for the flight log
        self.marks: list[dict[str, Any]] = []
        self.link: Any
        #: the keys that a stopped step holds, whatever link it pressed them on (``Recorded``)
        self.down: list[str] = []
        try:
            self.mode, opened = (
                ("mtp", link) if link else camlink.connect_any(self.allow)
            )
            self.link = Recorded(opened, self.down)
        except (
            Exception
        ) as error:  # no camera, no agent, no USB backend: every camera check says why
            pytest.exit(
                f"camera: no camera link ({error}); plug the camera in",
                returncode=2,
            )
        #: what the recipes said in this session (the menu-place steps); each script's record keeps its own lines
        self.said: list[str] = []
        self.cam = camrecipes.Cam(self.link, say=self.said.append)
        if link and build:  # the self-check's fake camera runs the build it is given
            label = json.loads((BUILDS / f"{build}.json").read_text()).get("label")
        else:
            label = cammovie.firmware_label(self.link.peek)
        found, why = (
            (build, build_check(build, label)) if build else build_of_label(label)
        )
        if why:
            self.link.close()
            pytest.exit(f"camera: {why}", returncode=2)
        self.build = found
        #: the build that a firmware update case installs (its description), or None
        self.installs: Any = None
        #: the flight recorder (``FlightRecorder``), on the camera only: the self-check's fake camera has none
        self.flight: FlightRecorder | None = None
        #: the Debug Log's dictionary for this build (the flight recorder, the taps' log); the fake camera sets its own
        self.words: Any = None
        if not link:
            from epm2mod import paths, scriptlab
            from epm2mod.eventlog import load_dictionary

            repo = paths.RepoPaths(ROOT)
            stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
            self.words = load_dictionary(
                scriptlab.build_events(repo, repo.build(found))
            )
            self.flight = FlightRecorder(
                self, REPORTS / f"flight-{stamp}.jsonl", self.words
            )
        self.found = self.mode  # the USB mode the session gives back at its end
        #: the files in the camera's list when a case began, by object, and the link they came from
        self.listed: dict[int, tuple[str, int]] = {}
        self.listed_on: Any = None
        #: what the case that runs has on the card (``begin``); None between the cases
        self.made: dict[str, Any] | None = None
        #: the names of the photos and movies that left the card
        self.moved: list[str] = []
        #: what the owner should know although it stops nothing, for the session's report
        self.told: list[str] = []
        #: the files that stay on the card, because nobody knows whose they are or the camera kept them. The later cases
        #: count them as there before
        self.strays: list[str] = []
        #: ``whole_card`` at the session's start
        self.start_card: tuple[Counter[str], int] | None = None
        #: the file with what the session must put back. It is there before the first change and until all is back, so
        #: ``epm2mod camera restore FILE`` puts the camera back after a session that was killed
        self.state_file: Path | None = None
        self.serial = camprim.camera_serial(self.link)
        if not self.serial:
            self._refuse(
                "the camera did not say its serial number, so the session cannot know it again: plug it in again"
            )
        if why := self.unfinished():
            self._refuse(why)
        #: the full menu's remembered place at the session's start: close() puts it back (the walks and the
        #: menu-home step before each script move it)
        self.menu_place = camrecipes.menu_cursor(self.cam)
        #: the settings at the session's start, which stay the truth until they are back, also after a lost link: close() puts
        #: every difference back (SIGINT included)
        self.start_state = camrestore.read(self.link, self.mode)
        #: the owner's USB Mode: current, stored and the two bank copies. In the session it is MTP
        self.usb_row = self.start_state["settings"].get(str(camrecipes.USB_MODE))
        REPORTS.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
        handle, name = tempfile.mkstemp(
            ".json", f"camera-state-{stamp}-{self.serial[-3:]}-", REPORTS
        )
        os.close(handle)
        self.state_file = Path(name)
        try:
            self.save()
            self.switch("mtp")
            self.recover_battery()
            camrecipes.start_shooting(self.cam)
            if not link and (why := clock_unset(camprim.sdk_api(self.link, "E01"))):
                pytest.exit(f"camera: {why}", returncode=2)
            # in live view, and with the Mysets, which Storage does not read
            self.start_state = self.state()
            self.start_card = self.whole_card()
            self.save()
        except BaseException:
            for line in self.close():
                print(line, file=sys.__stderr__)
            raise

    def _refuse(self, why: str) -> NoReturn:
        """End the session before its first change on the camera."""
        self.close()
        pytest.exit(f"camera: {why}", returncode=2)

    def save(self) -> None:
        """Keep on the disk what the session must put back, with the USB mode and the menu's place that it found."""
        assert self.state_file is not None
        settings = dict(self.start_state["settings"])
        if self.usb_row:
            settings[str(camrecipes.USB_MODE)] = self.usb_row
        document = {**self.start_state, "settings": settings, "made": self.made}
        write_json(
            self.state_file,
            {**document, "usb": self.found, "menu": list(self.menu_place)},
        )

    def unfinished(self) -> str:
        """Why an earlier session on this camera did not put it back, or "". A new snapshot would take what that session
        left for the owner's settings. The file of a session whose camera is as it was is removed. New photos stop nothing,
        because the owner may have taken them since: they are named (``told``).
        """
        files = [*OLD_REPORTS.glob(STATE_FILES), *REPORTS.glob(STATE_FILES)]
        for file in sorted(files, key=lambda f: f.name):
            left: list[str] = []
            photos: list[str] = []
            try:
                saved = json.loads(file.read_text())
                if not saved.get("serial"):
                    return (
                        f"{file} is of an earlier session and does not name its camera, so it may be this one. Check the "
                        "camera's settings by hand, then delete the file"
                    )
                if saved["serial"] != self.serial:
                    continue  # another camera
                now = camrestore.read(self.link, self.mode)
                camrestore.check_same(saved, now)
                if not now.get("mysets"):  # USB mode Storage does not read them
                    saved["mysets"] = None
                left = differs(saved, now)
                if (made := saved.get("made")) is not None:
                    there = {n.upper() for n in root_files(self.link)}
                    left += [n for n in made["root"] if n.upper() in there]
                    names = Counter(name for name, _ in self.files().values())
                    was = Counter(name for name, _ in made["before"])
                    photos = sorted((names - was).elements())
            except (Epm2ModError, ValueError, KeyError) as error:
                left = [str(error)]
            new = ""
            if photos:
                new = (
                    f"New on the card since an earlier session that did not end, yours or a test's: {some(photos)}. "
                    "Remove those that you do not want"
                )
            if left:
                return (
                    f"an earlier session did not put this camera back: {some(left)}. Put the settings back "
                    f"with: epm2mod camera restore {file}. Remove a test's file from the card. If all is as you want it, "
                    f"delete {file}{'. ' + new if new else ''}"
                )
            if new:
                self.told.append(new)
            file.unlink()
        return ""

    def mark(self, event: str) -> None:
        """Note an event with its time."""
        self.marks.append({"t": time.time(), "event": event})

    def recover_battery(self) -> None:
        """Restart the camera with the cable in when its battery level word disagrees with the voltage.

        The firmware latched the level at 1 while vbat8 read 0xD6 (Mac run 020, 2026-12-15) and then refused the
        shutter; ``prm psave 8`` with ``file reboot`` brought it back to 100. Both readings go in the marks.
        """
        from epm2mod import cammovie

        if self.cam is None:  # Storage with no shell here: nothing to read
            return
        cam = self.cam
        level = camrecipes.read_power(
            cam
        ).level  # by peek: no A/D read that races the battery task
        if level >= cammovie.BATTERY_MIN:
            return
        vbat8 = cammovie.low_vbat8(
            cam
        )  # the level is already low: this read cannot latch anything new
        if vbat8 is None or vbat8 < cammovie.VBAT8_CHARGED:
            return
        self.mark(f"battery level {level} with vbat8 0x{vbat8:X}: restart")
        with self.lock:
            self.link = camrecipes.restart_camera(cam, "mtp", self.opener)
            self.cam = camrecipes.Cam(self.link, say=self.said.append)
        self.mark(f"battery after the restart: {camrecipes.read_power(self.cam)}")

    def alive(self) -> bool:
        """The link still answers."""
        try:
            camprim.gui_state(self.link)
        except Exception:
            return False
        return True

    def recover(self) -> list[str]:
        """The link was lost: open it again, to the same camera only, and put back what the session found; what did not
        go back. The settings read at the session's start stay the truth: a case may have changed the camera since.
        """
        with self.lock:
            if self.link is not None:
                with contextlib.suppress(Exception):
                    self.link.close()
                self.link = None
            end = time.monotonic() + RECONNECT
            while True:
                try:
                    link = self.opener("mtp")
                    break
                except AnotherCamera as error:
                    return [f"{error}: plug in the first one"]
                except Exception as error:
                    if time.monotonic() > end:
                        return [f"the camera did not come back: {error}"]
                time.sleep(min(1.0, RECONNECT))
            self.link, self.mode = link, "mtp"
            self.cam = camrecipes.Cam(link, say=self.said.append)
            try:
                camrecipes.start_shooting(self.cam)
            except Exception as error:
                return [f"the camera did not come back: {error}"]
        self.mark("link back after it was lost")
        return self.back()

    def reset(self) -> list[str]:
        """A case left the camera changed: restart it over USB, and put back what the session found; what did not go back. The
        files that stay are in ``strays``. The restart comes first, from any screen: one screen ends only with it
        (``camrun.REMOVE_CABLE``)."""
        try:
            with self.lock:
                let_go(self.link)
                self.link = camrecipes.restart_camera(self.cam, "mtp", self.opener)  # type: ignore[arg-type]
                self.cam = camrecipes.Cam(self.link, say=self.said.append)
                camrecipes.start_shooting(self.cam)
        except Exception as error:
            return [f"the camera did not restart: {error}"]
        self.mark("full reset")
        return self.back()

    def opener(self, mode: str) -> Any:
        """A new link in USB mode ``mode`` (``camlink.connect``) to the camera of this session (``same``). Every link after
        the first one comes from here: after a restart, a released link and a lost one.
        """
        link = camlink.connect(self.allow, mode)
        return None if link is None else Recorded(self.same(link), self.down)

    def same(self, link: Any) -> Any:
        """``link``, when it goes to the camera of this session; else it is closed, with nothing written on that camera.

        Raises:
            AnotherCamera: the camera has another serial number.
            UnavailableError: it did not say its serial number.
        """
        serial = camprim.camera_serial(link)
        if serial and serial == self.serial:
            return link
        with contextlib.suppress(Exception):
            link.close()
        if not serial:
            raise UnavailableError("the camera did not say its serial number")
        raise AnotherCamera("another camera came back, and nothing was written on it")

    def switch(self, mode: str) -> None:
        """Switch the camera to USB mode ``mode`` with the cable left in; nothing when it is in that mode.

        Over MTP our session is open again after the switch; in Storage the link is None where this computer has no
        shell there (macOS without root), and the checks that need the cable skip.
        """
        if mode == self.mode:
            return
        self.mark(f"usb switch to {mode}")
        with self.lock:
            link = camrecipes.usb_switch(
                self.cam, self.mode, mode, self.opener  # type: ignore[arg-type]
            )
            self.mode, self.link = mode, link
            self.cam = camrecipes.Cam(link, say=self.said.append) if link else None
        self.mark(f"usb in {mode}")

    @contextlib.contextmanager
    def released(self) -> Iterator[None]:
        """Close our link while a check runs the shipped CLI or app, which opens its own; open it again after."""
        from epm2mod import camprim

        self.recover_battery()
        self.mark("link released")
        with self.lock:
            with contextlib.suppress(Exception):  # the link may be gone already
                camprim.live(self.link, 0x200)
            self.link.close()
            self.link = None
        try:
            yield
        finally:
            with self.lock:
                self.link = self.opener("mtp")
                if self.cam is None:
                    self.cam = camrecipes.Cam(self.link, say=self.said.append)
                else:  # the same Cam: a settings_for block around this one writes back over the new link
                    self.cam.link = self.link
                camrecipes.start_shooting(self.cam)
            self.mark("link back")

    def state(self) -> dict[str, Any]:
        """The settings, the Mysets and the shooting mode now (``camrestore.read``); empty while the link is released or in a mode without a shell."""
        with self.lock:
            return camrestore.read(self.link, "mtp") if self.link is not None else {}

    def restore(self, before: dict[str, Any]) -> list[str]:
        """Put everything back as in ``before``, an earlier ``state``; one line per setting that differed."""
        if not before or self.link is None:
            return []
        with self.lock:
            return self._restore(before)

    def _restore(self, before: dict[str, Any]) -> list[str]:
        """``restore``, with the lock held."""
        assert self.cam is not None
        states = camrestore.state_ids(ROOT / "data" / "cam" / "restore.tsv")
        link = self.cam.link = self.link
        # only the write lines that ran on a camera before (camrestore.ORDINARY), and the mode by keys; EPM2_RESTORE=all: every line
        ordinary = os.environ.get("EPM2_RESTORE") != "all"
        result = camrestore.restore(
            self.cam, before, "mtp", states, self.opener, ordinary
        )
        held_is_left(result)
        if self.cam.link is not link:  # the restart made a new link
            self.link = self.cam.link
            camrecipes.start_shooting(self.cam)
        return result.lines()

    def files(self, fresh: bool = False) -> dict[int, tuple[str, int]]:
        """The files in the camera's list: object -> (name, size). Those of before the case are read once; ``fresh``: all are
        read now."""
        known = self.listed if self.listed_on is self.link and not fresh else {}
        out = {}
        for handle in camprim.object_handles(self.link):
            if handle not in known:
                info = camprim.object_info(self.link, handle)
                if info.folder:
                    continue
            out[handle] = known.get(handle) or (info.name, info.size)
        return out

    def whole_card(self) -> tuple[Counter[str], int]:
        """(the names of the files with bytes in them, the free bytes), once two readings 2 s apart are the same: a file can
        come into the camera's list late.

        Raises:
            RuntimeError: they still differ after 20 s.
        """
        last = None
        for _ in range(10):
            sync(self.cam)  # type: ignore[arg-type]
            self.listed, self.listed_on = self.files(), self.link
            now = (
                Counter(name for name, size in self.listed.values() if size),
                camprim.free_bytes(self.link),
            )
            if now == last:
                return now
            last = now
            self.cam.wait(2.0)  # type: ignore[union-attr]
        raise RuntimeError("the card still changes")

    def card_differs(self) -> list[str]:
        """What is on the card now and was not at the session's start, or is gone; ``strays`` that are named already do not
        come again."""
        if self.start_card is None:  # the session stopped before it changed the camera
            return []
        (was, had), (now, free) = self.start_card, self.whole_card()
        out = []
        if new := sorted((now - was).elements()):
            out.append(f"new since the session's start: {some(new)}")
        if gone := sorted((was - now).elements()):
            out.append(f"gone since the session's start: {some(gone)}")
        if not out and free < had and not self.strays:
            out.append(
                f"{had - free} bytes less are free than at the session's start, and the camera lists no new file"
            )
        known = " ".join(self.strays)
        return [x for x in out if x not in known]

    def begin(self) -> None:
        """A case begins. ``made`` is what it may have on the card, until ``end``: the files that were there ``before`` it,
        in the picture folders and in the ``root_before``; ``to_come``, how many shots or movies it makes now and has not
        found yet, each with a file of each of the ``kinds``; ``found``, those that are its own by that number; ``root``, what it writes there by name.
        """
        sync(self.cam)  # type: ignore[arg-type]
        self.listed, self.listed_on = self.files(), self.link
        self.made = {
            "before": sorted([n, s] for n, s in self.listed.values()),
            "root_before": sorted(root_files(self.link)),
            "to_come": 0,
            "kinds": [],
            "found": [],
            "root": {},
        }
        self.save()

    def expect(self, shots: int, kinds: Sequence[str] = ()) -> None:
        """The case makes this many shots or movies now. Only that number tells them from the owner's. The files of one shot
        have one name, and an ending for each of ``kinds``: as the camera's image quality is now, when a case names none.
        """
        assert self.made is not None, "no case runs"
        quality = "" if kinds else camrecipes.picture_quality(self.cam)  # type: ignore[arg-type]
        self.made["to_come"] = shots
        self.made["kinds"] = sorted(kinds or FILES_OF[quality])
        self.save()

    def write_card_file(self, name: str, data: bytes) -> None:
        """Write a file into the card's root; ``clear`` removes it, also when the write stops halfway.

        Raises:
            FileExistsError: the card has one of that name, which is the owner's.
            RuntimeError: the camera's list of the root may not be whole, so nobody knows. Nothing was written.
        """
        assert self.made is not None, "no case runs"
        if name.upper() in {n.upper() for n in whole_root(self.link)}:
            raise FileExistsError(name)
        self.made["root"][name] = {"data": data.hex(), "whole": False}
        self.save()
        with self.link.lock:  # the flight recorder reads on this link too
            camcard.write_file(self.link.wrap, name, data)
        self.made["root"][name]["whole"] = True
        self.save()

    def own(self, new: dict[int, tuple[str, int]]) -> None:
        """Take these new files for the case's own: they must be as many shots as it makes, each with all of its files.

        Raises:
            AssertionError: they are not, or one has the name of a file from before the case. None of them may be removed.
        """
        assert self.made is not None, "no case runs"
        unknown = [f for f in new.values() if list(f) not in self.made["found"]]
        names = some(sorted(name for name, _ in new.values()))
        shots: dict[str, list[str]] = {}
        for name, _ in unknown:
            stem, _, kind = name.rpartition(".")
            shots.setdefault(stem, []).append(kind.upper())
        whole = all(sorted(found) == self.made["kinds"] for found in shots.values())
        if unknown and (len(shots) != self.made["to_come"] or not whole):
            raise AssertionError(
                f"the test made {self.made['to_come']} shots or movies ({'+'.join(self.made['kinds'])}) and other files are "
                f"new, so nobody knows whose they are and none was removed: {names}"
            )
        if twice := {n for n, _ in new.values()} & {n for n, _ in self.made["before"]}:
            raise AssertionError(
                f"a file from before the test has this name too, so none was removed: {some(sorted(twice))}"
            )
        if unknown:
            self.made["found"] += [list(f) for f in unknown]
            self.made["to_come"] = 0
            self.save()

    def other_card(self) -> str:
        """Why the card is not the one from before the case: a file of then is missing; or ""."""
        assert self.made is not None, "no case runs"
        now = Counter(name for name, _ in self.files(fresh=True).values())
        # an empty movie of a webcam session goes at the next start of the webcam
        was = Counter(name for name, size in self.made["before"] if size)
        gone = sorted((was - now).elements())
        gone += sorted(set(self.made["root_before"]) - set(root_files(self.link)))
        return (
            f"files from before the test are missing, so this may be another card and nothing was removed: {some(gone)}"
            if gone
            else ""
        )

    def move(self, new: dict[int, tuple[str, int]]) -> dict[str, Path]:
        """Move the case's own photos and movies off the card: name -> its verified copy in the reports folder.

        Raises:
            AssertionError: they may not be the case's (``own``), or the card is another one: none was removed.
            RuntimeError: the camera did not remove one, or its copy was not whole.
        """
        if not new:
            return {}
        self.own(new)
        if why := self.other_card():
            raise AssertionError(why)
        out = {}
        for handle, (name, size) in sorted(new.items()):
            copy = evidence_path(REPORTS / "cases", name)
            answer = keep_and_delete(self.link, handle, size, copy)
            if answer != camlink.OK:
                raise RuntimeError(
                    f"{name}: it is still on the card (answer 0x{answer:04X})"
                )
            out[name] = copy
            self.moved.append(name)
        return out

    def clear(self) -> tuple[list[str], list[str]]:
        """Take what the case left off the card: (the names of the photos and movies taken, what stays with the reason). When
        it is not sure whose a file is, it stays.
        """
        if self.made is None:
            return [], []
        left: list[str] = []
        first = len(self.moved)
        try:
            sync(self.cam)  # type: ignore[arg-type]
            if self.made["root"] and (why := self.other_card()):
                return [], [why]
            for name in list(self.made["root"]):
                if why := self._remove_root(name):
                    left.append(f"{name}: {why}")
                else:
                    del self.made["root"][name]
            before = Counter(name for name, _ in self.made["before"])
            # the empty movies of webcam sessions go at the next start of the webcam
            webcam = {m[0] for m in camempty.noted(macptp.JOURNAL, self.serial)}
            files = self.files()
            names = Counter(name for name, _ in files.values())
            new = {
                handle: (name, size)
                for handle, (name, size) in files.items()
                if names[name] > before[name] and (size or name not in webcam)
            }
            self.move(new)
        except Exception as error:
            left.append(f"the files that the last case made: {error}")
        return self.moved[first:], left

    def end(self) -> None:
        """The case is over, and nothing of it is on the card."""
        self.made = None
        self.save()

    def _remove_root(self, name: str) -> str:
        """Remove a file that ``write_card_file`` wrote from the card's root; why not, or "". A part of its bytes, or none,
        counts as the test's only when the write did not end."""
        assert self.made is not None
        entry = self.made["root"][name]
        data = bytes.fromhex(entry["data"])
        there = {n.upper(): n for n in root_files(self.link)}
        if name.upper() not in there:
            return ""
        got = card_file(self.link, name)
        if got != data and (entry["whole"] or not data.startswith(got)):
            return "it holds other bytes than the test wrote, so it stays"
        with self.link.lock:
            camcard.remove(self.link.wrap, name)
        still = name.upper() in {n.upper() for n in root_files(self.link)}
        return "it is still there" if still else ""

    def back(self) -> list[str]:
        """Put the camera back as the session found it: the settings, the card and the menu's place. What did not go back,
        one line each; ``restore.txt`` in REPORTS lists what was done."""
        lines: list[str] = []

        def rest() -> list[str]:
            """The camera at rest in live view: a case that was stopped may hold a key, or a photo may be under way."""
            let_go(self.link)
            quiet = waited = 0.0
            while self.made is not None and quiet < QUIET and waited < camrun.SHOT_WAIT:
                self.cam.wait(camrun.POLL)  # type: ignore[union-attr]
                waited += camrun.POLL
                quiet = 0.0 if camrun.recording(self.link) else quiet + camrun.POLL
            # live view of the movie mode is at rest too
            if camprim.gui_state(self.link) >> 8 != camrestore.MOVIE_LIVE_VIEW >> 8:
                camrun.to_live_view(self.link, self.cam.wait, camrun.PACE)  # type: ignore[union-attr]
            return []

        def card() -> list[str]:
            """The files of the case that was stopped or failed. One that stays is named and no longer the case's."""
            taken, left = self.clear()
            copies = f"with a copy in {REPORTS / 'cases'}"
            if taken:
                self.told.append(
                    f"the session's end took these off the card, {copies}: {', '.join(taken)}"
                )
            done = [f"off the card, {copies}: {x}" for x in taken]
            if self.made is not None:
                self.end()
            if not left:
                left = self.card_differs()
            self.strays += left
            return done + [f"on the card: {x}" for x in left]

        def menu() -> list[str]:
            """The full menu's remembered place. It leaves the menu by a half press, and in the user's S-AF that can move
            the Magnify frame (setting 337), so the settings go back once more."""
            with self.lock:
                camrecipes.to_menu_place(self.cam, *self.menu_place)  # type: ignore[arg-type]
            tab, row = self.menu_place
            again = [x for x in self.restore(self.start_state) if x not in lines]
            return [f"menu place: back to tab {tab}, row {row}", *again]

        def compare() -> list[str]:
            """What the owner would find changed, whatever the steps before it said."""
            known = " ".join(x for x in lines if x.startswith(camrestore.LEFT))
            rest = differs(self.start_state, self.state())
            return [
                f"{camrestore.LEFT}: {x}"
                for x in rest
                if x.rsplit(" ", 3)[0] not in known
            ]

        for what, step in (
            ("live view", rest),
            ("the settings", lambda: self.restore(self.start_state)),
            ("card", card),
            ("menu place", menu),
            ("the comparison", compare),
        ):
            try:
                lines += step()
            except Exception as error:
                lines.append(f"{camrestore.LEFT}: {what} ({error})")
        REPORTS.mkdir(parents=True, exist_ok=True)
        (REPORTS / "restore.txt").write_text("".join(f"{x}\n" for x in lines))
        return [x for x in lines if x.startswith(camrestore.LEFT)]

    def close(self) -> list[str]:
        """Put the camera back (``back``), end our session and the link, and give the camera back in the USB mode it was
        found in; what did not go back. A Ctrl-C during it waits until it ends: run 065 got two, seconds apart.
        """
        with camshell.deferred_signals():
            if self.flight is not None:
                self.flight.stop()
            if self.state_file is None:  # nothing was changed
                with contextlib.suppress(Exception):
                    camprim.live(self.link, 0x200)
                with contextlib.suppress(Exception):
                    self.link.close()
                return []
            left = self.back() if self.alive() else self.recover()
            if self.link is not None:
                try:
                    self._end()
                except Exception as error:
                    left.append(f"{camrestore.LEFT}: USB mode {self.found} ({error})")
            if left:
                left.append(
                    f"to put the settings back: epm2mod camera restore {self.state_file}"
                )
            else:
                self.state_file.unlink(missing_ok=True)
                print(
                    "camera settings at the end: as at the start", file=sys.__stderr__
                )
            return left

    def _end(self) -> None:
        """End our session and the link, in the USB mode that the camera was found in. An owner's USB Mode that asks at each
        plug-in (Auto) is written back with no restart: the camera asks again at the next one.
        """
        try:
            if self.found != self.mode:
                value = camrecipes.USB_CLASSES[self.found][0]
                if self.usb_row and self.usb_row[:2] != [value, value]:
                    for stored, want in zip((False, True), self.usb_row):
                        camprim.set_setting(
                            self.link, camrecipes.USB_MODE, want, stored
                        )
                    camrestore.save(self.link)
                else:
                    self.switch(self.found)  # the restart ends our session
                    return
            camprim.live(self.link, 0x200)
        finally:
            if self.link is not None:
                self.link.close()


def some(names: list[str]) -> str:
    """The first five of them, and how many more there are."""
    more = f" and {len(names) - 5} more" if len(names) > 5 else ""
    return ", ".join(names[:5]) + more


def held_is_left(result: camrestore.Result) -> None:
    """Count a value that the restore did not send as one that is not back. Not the camera's own copies for other shooting
    modes (``mcon``), as in ``differs``."""
    mine = [x for x in result.held if ": mcon " not in x]
    result.held = [x for x in result.held if x not in mine]
    result.left += [f"{x} (the restore does not send this line)" for x in mine]


def differs(saved: Mapping[str, Any], now: Mapping[str, Any]) -> list[str]:
    """The settings, Mysets and shooting mode that are not as in ``saved``. Not the camera's own copies for other shooting
    modes, and not what it changes by itself (data/cam/restore.tsv)."""
    own = camrestore.state_ids(ROOT / "data" / "cam" / "restore.tsv")
    return [
        f"{c.what} {c.want} -> {c.now}"
        for c in camrestore.changes(saved, now, {})
        if c.info not in own and not c.line.startswith("mcon ")
    ]


#: Firmware errors that stock code logs on a working camera: the two every start logs (DMA copies with a cached
#: address: release test), and 0x2300023E at each shot over USB: STB_EXTERNAL's hot shoe poll 0x7E5DD174 (caller
#: 0x7E5DD25B, arg 0x0C) logs it when the flash module's state u16 0x6054AC64 is 0 (stopped), which the shot's
#: RESTART makes it read (firmware; e2e runs 004b and 2, 2026-12-14, nothing on the hot shoe).
STOCK_ERRORS = {0x19000C02, 0x19000C03, 0x2300023E}


def clock_unset(answer: str) -> str:
    """'' when ``sdk api E01`` answered a set clock, else why the session cannot start. Without a clock the firmware
    turns Time Lapse Settings off and grays its row, so regression-shipped's IV keys land on Flash RC Mode (release
    run 056: the battery pull reset the clock, E01 answered 0000/00/00 00:00:00 API_ERROR_FAIL).
    """
    if "API_SUCCESS" in answer and "0000/00/00" not in answer:
        return ""
    return (
        "the camera's clock is not set (sdk api E01: "
        + " / ".join(answer.strip().splitlines())
        + "): set the date and time on the camera, then start the suite again"
    )


def evidence_path(folder: Path, name: str) -> Path:
    """Keep earlier evidence and reject camera names that could escape the folder."""
    if (
        not name
        or Path(name).name != name
        or ".." in name
        or "\x00" in name
        or "\\" in name
    ):
        raise ValueError("invalid camera filename")
    path = folder / name
    if path.exists() or path.is_symlink():
        path = Path(tempfile.mkdtemp(dir=folder)) / name
    return path


def keep_and_delete(link: Any, handle: int, size: int, path: Path) -> int:
    """Copy one file of the card into ``path`` (the record), then delete it from the card, as every other e2e test
    puts the card back (e2e run 2: the normal movie left a 42 MB movie on the owner's card); return DeleteObject's
    answer. The file stays on the card (answer 0) when the copy is short or the saved copy's sha256 differs from the
    bytes read; ``camprim.delete_object`` refuses a folder."""
    data = camprim.read_object(link, handle, size)
    path.parent.mkdir(parents=True, exist_ok=True)
    if len(data) != size:
        return 0
    try:
        with path.open("xb") as output:
            output.write(data)
    except FileExistsError:
        return 0
    if hashlib.sha256(path.read_bytes()).digest() != hashlib.sha256(data).digest():
        return 0
    return camprim.delete_object(link, handle)


def root_files(link: Any) -> list[str]:
    """The files of the card's root (``file ls -l``), which the camera's MTP list never holds (e2e camera run 2,
    2026-12-14: EPM2LOOK.BIN, which Load Looks applied, and the run's screen grabs were not in it).
    """
    camprim.shell(link, "file cd /")
    return re.findall(
        r"^0x[0-9A-Fa-f]{2}\s.*\s([^\s/]+)\s*$", camprim.file_ls_l(link), re.M
    )


def whole_root(link: Any) -> list[str]:
    """``root_files``, when the camera read all of the root: its list ends with status 0, and a second one is the same."""
    camprim.shell(link, "file cd /")
    lists = [camprim.file_ls_l(link).rstrip() for _ in range(2)]
    if lists[0] != lists[1] or not lists[0].endswith("status = 0x0000"):
        raise RuntimeError(
            f"the camera's list of the card's root is not whole, so nothing was written: {lists[0][-60:]!r}"
        )
    # the rows as ``root_files`` reads them, from the list that was checked
    return re.findall(r"^0x[0-9A-Fa-f]{2}\s.*\s([^\s/]+)\s*$", lists[0], re.M)


def webcam_movies(serial: str) -> list[str]:
    """What the session's report says of the empty movies that the webcam left on the card. The camera lists them only after
    the next plug-in, and then the webcam's next start deletes them (``camempty``)."""
    names = [m[0] for m in camempty.noted(macptp.JOURNAL, serial)]
    if not names:
        return []
    return [
        "empty movies of the webcam that stay on the card until it starts again after the next plug-in: "
        + ", ".join(names)
    ]


def after_a_kill(start: Callable[[], CameraEnv]) -> CameraEnv:
    """Start a session, and compare the camera with the file of a killed one once more. ``CameraEnv.unfinished`` looks before
    the first change, when USB mode Storage does not give the Mysets, and it does not look at the menu's place. While a
    difference is left, the file stays.
    """
    # shortcut: this belongs in ``unfinished``, which each camera case's hash holds; move it when all of them are due anyway
    copies: dict[Path, Path] = {}
    for folder in (OLD_REPORTS, REPORTS):
        for copy in folder.glob(f"{EARLIER}{STATE_FILES}"):  # killed here
            file = copy.with_name(copy.name.removeprefix(EARLIER))
            copy.unlink() if file.exists() else copy.rename(file)
        for file in folder.glob(STATE_FILES):
            copies[file] = Path(shutil.copy(file, file.with_name(EARLIER + file.name)))
    try:
        env = start()
        for file, copy in copies.items():
            saved = json.loads(copy.read_text())
            if saved.get("serial") != env.serial:
                continue
            row = {str(camrecipes.USB_MODE): env.usb_row}
            now = {**env.start_state, "settings": env.start_state["settings"] | row}
            left = differs(saved, now)
            if "menu" in saved and saved["menu"] != list(env.menu_place):
                tab, place = saved["menu"]
                left.append(f"the menu opened at tab {tab}, row {place}")
            if left:
                for line in env.close():
                    print(line, file=sys.__stderr__)
                pytest.exit(
                    f"camera: an earlier session did not put this camera back: {some(left)}. Put the settings back with: "
                    f"epm2mod camera restore {file}. If all is as you want it, delete {file}",
                    returncode=2,
                )
    except BaseException:
        for file, copy in copies.items():
            if not file.exists():
                copy.rename(file)
        raise
    finally:
        for copy in copies.values():
            copy.unlink(missing_ok=True)
    return env


def card_file(link: Any, file: str) -> bytes:
    """The bytes of a file of the card's root, read by the camera's shell, as camera run 060 (2026-12-22) read
    EPM2LOG.BIN: the MTP list never holds a root file (``root_files``). ``file ls -l`` gives the file's first cluster
    and size, and a folder's row the cluster size; ``file rawread -c CLUSTER 0`` the cluster's first sector (its
    ``LBA:``); ``file rawread`` each sector."""
    camprim.shell(link, "file cd /")
    rows = re.findall(
        r"^0x[0-9A-Fa-f]{2}\s+(\d+)\s+(\d+)\s.*\s(\S+)\s*$",
        camprim.file_ls_l(link),
        re.M,
    )
    files = {name.upper(): (int(first), int(size)) for first, size, name in rows}
    if file.upper() not in files:
        raise AssertionError(f"{file} is not on the card")
    first, size = files[file.upper()]
    cluster = next(int(size) for _, size, name in rows if name.endswith("/"))
    # shortcut: one cluster only (no FAT chain read); EPM2LOOK.BIN is 11988 bytes, a cluster 131072 on the camera
    if not size:
        return b""
    assert size <= cluster, f"{file}: {size} bytes span clusters, and only one is read"
    found = re.search(r"LBA:\s*(\d+)", camprim.file_rawread_c(link, first, 0))
    assert found, f"{file}: the camera gave no LBA for cluster {first}"
    data = bytearray()
    for sector in range(int(found[1]), int(found[1]) + (size + 511) // 512):
        for _ in range(3):  # a lost row of the answer would shift all that follows
            answer = camprim.file_rawread(link, sector)
            assert (
                "status = 0x0000" in answer
            ), f"{file}: sector {sector}: {answer[:80]}"
            rows = re.findall(
                r"^[0-9a-fA-F]{4} \| ((?:[0-9a-fA-F]{2} +){15}[0-9a-fA-F]{2})",
                answer,
                re.M,
            )
            if len(rows) == 32:
                break
        else:
            raise AssertionError(
                f"{file}: sector {sector}: {len(rows)} of 32 rows read"
            )
        data += bytes.fromhex(" ".join(rows))
    return bytes(data[:size])
