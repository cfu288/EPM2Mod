"""The environments a check runs in: the fake camera (``fake``), the boot lab (``emulator``) and the E-PM2 over the
cable (``camera``). Environments are fixtures, not levels: a check asks for what it needs with ``env.need(...)``,
and an environment without it skips the check with its reason, so one check runs wherever it can be expressed.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import re
import shutil
import sys
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from epm2mod import camcard, camprim, camrecipes, camshell
from epm2mod.errors import UnavailableError

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "tools" / "release-test"
#: The release look pack's film simulations (tools/release-test/README.md, the release test's look pack).
RELEASE_FILMS = {
    "ART1": "portra-400",
    "ART2": "velvia",
    "ART4": "gold-200",
    "ART5": "superia-400",
    "ART6": "nostalgic-neg",
    "ART7": "classic-neg",
    "ART8": "bleach-bypass",
}


BUILDS = ROOT / "data" / "builds"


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


#: Where the camera checks save each run's raw records (verdicts are recomputed from them).
REPORTS = ROOT / "build" / "test-reports" / "e2e"
#: What each release run may change (shutter, settings, pictures), by its key in expected.json.
EXPECTED: dict[str, Any] = json.loads(
    (Path(__file__).parent / "e2e" / "expected.json").read_text()
)
RUN_KEYS = {
    "release-1": "run1",
    "release-2": "run2",
    "release-3": "run3",
    "regression-shipped": "regression",
    "regression-lss": "lss",
    "stress-1": "stress1",
    "stress-2": "stress2",
}


@dataclass
class ScriptResult:
    """One script's run: passed, its output, and the criteria whose expectations are left to the camera."""

    passed: bool
    output: str
    camera_only: set[str] = field(default_factory=set)
    #: criterion -> PASS or FAIL with the measured value, where the run gives one verdict per criterion (the camera)
    verdicts: dict[str, str] = field(default_factory=dict)
    #: the emulator's lab run folder (its card after the run: cardout/), for the screen copies to compare with
    lab: Path | None = None
    #: the run's end status (0: it ran to its end), on the camera; the record keeps it for ``release record``
    status: int | None = None


class Env:
    """One environment. ``cam`` is the recipe context where there is one; ``build`` the build under test."""

    name = "none"
    #: capability -> "" when present, else why it is missing. cam: keys, settings and the GUI state through a
    #: camrecipes.Cam; photos: the card's new files; script: a card script run with its Debug Log read back.
    can: dict[str, str] = {}

    def __init__(self, build: str) -> None:
        """Remember the build; a subclass opens its link."""
        self.build = build
        self.cam: camrecipes.Cam | None = None
        #: the event snapshots since the session started (``mark``); the side-effect fixture takes each check's
        self.marks: list[dict[str, Any]] = []
        #: pictures taken by checks outside the camera scripts (PHOTO), which FLOW adds to the scripts' own
        self.shots = 0
        #: the card's free bytes when ``files`` was read, on the camera
        self.free_before = 0

    def need(self, *capabilities: str) -> camrecipes.Cam:
        """Skip the running check unless this environment has every capability; return its ``cam`` (if any)."""
        for c in capabilities:
            why = self.can.get(c, f"no {c}")
            if why:
                pytest.skip(f"{self.name}: {why}")
        return self.cam  # type: ignore[return-value]

    def snapshot(self) -> dict[str, Any]:
        """The side effects this environment can read now: the camera's state, card and counters."""
        return {}

    def owner_s(self) -> float:
        """The seconds so far that waited for the owner, which no time budget counts; only a camera waits."""
        return 0.0

    def mark(self, event: str) -> None:
        """A snapshot at an event (a photo, a step, a reconnect, a temperature state change), for the report."""
        self.marks.append({"t": time.time(), "event": event, **self.snapshot()})

    def table(self) -> dict[int, str]:
        """The settings table now (``settings_table``), where the environment has one."""
        return {}

    def restore(self, before: dict[int, str]) -> list[str]:
        """Write back every setting that differs from ``before`` (``restore_table``); one line per setting."""
        return []

    def close(self) -> None:
        """End the environment's link."""


class FakeEnv(Env):
    """The made-up E-PM2 of ``fakecam.py``: settings, keys, photos and the card, as the camera records show them."""

    name = "fake"
    can = {
        "cam": "",
        "photos": "",
        "script": "the fake camera does not model the firmware's features (Mysets, Load Looks, Preset MF)",
    }

    def __init__(self, build: str) -> None:
        """Make the fake camera with an empty card and open a link to it."""
        from fakecam import FakeCamera

        super().__init__(build)
        self.camera = FakeCamera()
        self.link = self.camera.link()
        self.cam = camrecipes.Cam(self.link, say=lambda _: None, wait=lambda _: None)

    def snapshot(self) -> dict[str, Any]:
        """GUI state, settings, card files, free bytes and the raw sensor temperature."""
        return {
            "gui": hex(camprim.gui_state(self.link)),
            "settings": {k: list(v) for k, v in self.camera.settings.items()},
            "card": {n: len(d) for n, d in sorted(self.camera.card.items())},
            "free": self.camera.free,
            "temperature_raw": self.camera.sensor,
        }

    def new_files(self, before: set[str]) -> list[str]:
        """The card's files that were not in ``before``, once the camera has finished writing."""
        for _ in range(50):  # the save takes a few link calls
            if not camprim.media_writing(self.link):
                break
        return sorted(set(self.camera.card) - before)

    def files(self) -> set[str]:
        """The card's files now."""
        return set(self.camera.card)


class EmulatorEnv(Env):
    """The boot lab: the gate tools and ``epm2mod script check``, on the build's Disable IBIS image."""

    name = "emulator"
    can = {
        "cam": "the boot lab has no cable link",
        "photos": "the boot lab has no picture pipeline",
        "script": "",
    }

    def __init__(self, build: str) -> None:
        """Remember the build; the script results are kept for the session (one lab run per script)."""
        super().__init__(build)
        self.results: dict[str, ScriptResult] = {}
        self.scratch = Path(tempfile.mkdtemp(prefix="epm2-emulator-"))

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

    def looks(self) -> Path:
        """The release look pack (release test NOTES section 1), made once."""
        pack = self.scratch / "EPM2LOOK.BIN"
        if not pack.exists():
            films = [f"--film={slot}={film}" for slot, film in RELEASE_FILMS.items()]
            made = self.tool("epm2mod", "films", "set", "-o", str(pack), *films)
            assert made.returncode == 0, made.stdout + made.stderr
        return pack

    def run_script(self, name: str) -> ScriptResult:
        """``epm2mod script check`` of tools/release-test/NAME.src, its build line set to this build."""
        if name not in self.results:
            text = (SCRIPTS / f"{name}.src").read_text()
            lines = [x for x in text.split("\n") if not x.startswith("build ")]
            at = next(i for i, x in enumerate(lines) if x.startswith("test "))
            source = self.scratch / f"{name}.src"
            source.write_text(
                "\n".join(
                    lines[: at + 1] + [f"build    {self.build}"] + lines[at + 1 :]
                )
            )
            done = self.tool(
                "epm2mod",
                "script",
                "check",
                str(source),
                "--build",
                self.build,
                "--disable-ibis",
                "--looks",
                str(self.looks()),
            )
            output = done.stdout + done.stderr
            camera = (
                set(
                    re.findall(
                        r"\[([A-Z][A-Z0-9]*)\]",
                        output.split("left to the camera:", 1)[-1].split("\n", 1)[0],
                    )
                )
                if "left to the camera:" in output
                else set()
            )
            labs = re.findall(r"^lab run: .* in (\S+)$", output, re.M)
            self.results[name] = ScriptResult(
                done.returncode == 0,
                output,
                camera,
                lab=Path(labs[0]) if labs else None,
            )
        return self.results[name]

    def close(self) -> None:
        """Remove the scratch folder."""
        shutil.rmtree(self.scratch, ignore_errors=True)


def _modeinfo(table: dict[int, str]) -> str:
    """``table`` as the camera's answer to ``app tool getmodeinfo``, for the guard to learn its values."""
    rows = "".join(f"@D{i},{v}\n" for i, v in sorted(table.items()))
    return f"@S\n{rows}@E\n"


class Recorded:
    """A camera link that keeps the last command sent on it (``last``: op, args, sent and ended times) for the flight
    recorder. Peeks are not commands here: the runner peeks the GUI state between every two of them. The recorder
    reads through ``inner``, so its own peeks change nothing here."""

    def __init__(self, inner: Any) -> None:
        """Wrap ``inner``, a ``camlink.Transport``."""
        object.__setattr__(self, "inner", inner)
        object.__setattr__(self, "last", {})

    def __getattr__(self, name: str) -> Any:
        """The inner link's attribute; its commands record themselves in ``last`` first."""
        value = getattr(self.inner, name)
        if name not in ("live", "shell", "read", "close"):
            return value

        def sent(*args: Any) -> Any:
            last = {"op": name, "args": args, "sent": round(time.time(), 3)}
            object.__setattr__(self, "last", last)
            try:
                return value(*args)
            finally:
                last["ended"] = round(time.time(), 3)

        return sent

    def __setattr__(self, name: str, value: Any) -> None:
        """Set it on the inner link (the layers set its state there)."""
        setattr(self.inner, name, value)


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


#: The owner's taps after run 1 (experiments/2026-12-09-release-test/NOTES.md section 9), one step per line.
TAPS_STEPS = (
    "Unplug the USB cable from the camera.",
    "Switch the camera off, then on.",
    "Do the five taps of the release test notes, section 9.",
    "Switch the camera off. Plug the cable back in. Switch the camera on. On its USB screen, press up or down to "
    "MTP, then press OK.",
)
#: The owner's go after the taps (camflash.ask_owner: y or yes only).
TAPS_QUESTION = (
    "Are the five taps done, and is the camera back on the cable in MTP? Type y if so"
)
#: The longest wait for the cable to be pulled, and then for the camera to come back on it in MTP (s).
TAPS_WAIT = 1800.0
#: The longest wait to reopen the link when the taps fail with the camera still on the cable (s).
TAPS_REOPEN = 60.0


def tell(text: str, tty: str = "/dev/tty") -> None:
    """Write ``text`` on the terminal, past pytest's capture (the question of ``camflash.ask_owner`` goes there too);
    to stderr with no terminal."""
    try:
        with open(tty, "w") as out:
            out.write(text + "\n")
    except OSError:
        print(text, file=sys.__stderr__)


class CameraEnv(Env):
    """The E-PM2 over the cable, on the machine it is plugged into: the cable runner, with our session in USB mode MTP
    shooting from the computer (live 1) so the camera shows still live view, keys and the shell answer. The camera is
    found in either USB mode (``camlink.connect_any``); a check that needs the other mode switches to it with the cable
    left in (``switch``, ``camrecipes.usb_switch``).
    """

    name = "camera"
    can = {"cam": "", "photos": "", "script": ""}

    def __init__(self, build: str, link: Any = None) -> None:
        """Open the link (or use ``link``: the self-check's fake camera), start our session, refuse another build."""
        from epm2mod import camlink, camshell, cammovie

        super().__init__(build)
        self.allow = camshell.AllowList.load(
            json.loads((ROOT / "data" / "cam" / "allow.json").read_text())
        )
        self.lock = threading.Lock()
        self.switches = 0
        self.link: Any
        try:
            self.mode, opened = (
                ("mtp", link) if link else camlink.connect_any(self.allow)
            )
            self.link = Recorded(opened)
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
        self.setup_read = local_setup()
        self.started = time.monotonic()
        #: the seconds the camera sat at its USB screen, out of live view (``at_usb_screen``): live view excludes them
        self.usb_screen_s = 0.0
        #: the seconds the taps took, from the owner's steps to the camera's return
        self.taps_s = 0.0
        self.connects = 1
        #: why the session stopped early (the taps failed), or "": the later checks skip with it
        self.halted = ""
        self.found = self.mode  # the USB mode the session gives back at its end
        self.switch("mtp")
        self.recover_battery()
        camrecipes.start_shooting(self.cam)
        if not link and (why := clock_unset(camprim.sdk_api(self.link, "E01"))):
            self.flight.stop()  # type: ignore[union-attr]
            with contextlib.suppress(Exception):
                camprim.live(self.link, 0x200)
            self.link.close()
            pytest.exit(f"camera: {why}", returncode=2)
        #: the full menu's remembered place at the session's start: close() puts it back (the walks and the
        #: menu-home step before each script move it)
        self.menu_place = camrecipes.menu_cursor(self.cam)
        #: the settings table at the session's start: close() writes every difference back (SIGINT included)
        self.start_table = self.table()
        #: the counters at the session's start (shutter, card files): the whole session's FLOW starts here
        self.start = self.snapshot()
        self.scratch = Path(tempfile.mkdtemp(prefix="epm2-camera-"))
        self.results: dict[str, ScriptResult] = {}
        #: the settings table before and after each script (SETS)
        self.tables: dict[str, tuple[str, str]] = {}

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

    def opener(self, mode: str) -> Any:
        """A new link in USB mode ``mode`` (``camlink.connect``)."""
        from epm2mod import camlink

        link = camlink.connect(self.allow, mode)
        return None if link is None else Recorded(link)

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
            self.mode, self.link, self.switches = mode, link, self.switches + 1
            self.cam = camrecipes.Cam(link, say=self.said.append) if link else None
        self.mark(f"usb in {mode}")

    def look_pack(self) -> Path:
        """The release look pack (release test NOTES section 1), made once in the reports folder."""
        pack = REPORTS / "EPM2LOOK.BIN"
        if not pack.exists():
            films = [f"--film={slot}={film}" for slot, film in RELEASE_FILMS.items()]
            REPORTS.mkdir(parents=True, exist_ok=True)
            made = subprocess.run(
                ["uv", "run", "epm2mod", "films", "set", "-o", str(pack), *films],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            assert made.returncode == 0, made.stdout + made.stderr
        return pack

    def owner_s(self) -> float:
        """The seconds of the taps and at the USB screen, where the lit-screen question waits."""
        return self.taps_s + self.usb_screen_s

    @contextlib.contextmanager
    def at_usb_screen(self) -> Iterator[None]:
        """Count the block's time as USB screen time, not live view: the caller has read a PC screen
        (``camrecipes.PC_SCREENS``) before it. The flash's lit-screen question waited 10.8 h there (release run 064).
        """
        start = time.monotonic()
        try:
            yield
        finally:
            self.usb_screen_s += time.monotonic() - start

    @contextlib.contextmanager
    def released(self) -> Iterator[None]:
        """Close our link while a check runs the shipped CLI or app, which opens its own; open it again after.

        The side-effect snapshots pause meanwhile: the CLI's and the app's own reports hold the samples.
        """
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

    def taps(
        self,
        ask: Callable[[str], bool],
        say: Callable[[str], None] = tell,
        products: Callable[[], list[int]] | None = None,
        wait: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> dict[str, Any]:
        """Give the camera to the owner for the taps with the cable out, and take it back at its USB screen.

        Our link is closed first (the pull would drop it). Then: the owner's steps (``TAPS_STEPS``) on the
        terminal; a wait until the bus shows no camera; the owner's go (``ask``, no time limit); a wait for the camera
        in MTP; the GUI state, read before our session opens again (live 1 leaves the USB screen); then live view, as
        after ``released``. Each wait is ``TAPS_WAIT`` s at most.

        Returns:
            What happened: ``go`` (the owner's answer), ``gui`` (the state on its return), ``out_s`` and ``back_s``
            (seconds from the steps to the pull and to the return).

        Raises:
            UnavailableError: the cable was not pulled, or the camera did not come back in MTP, in time. On any
                failure ``halted`` says why, and the link is open again when the camera is still on the cable in MTP.
        """
        from epm2mod import camconnect, camrun

        self.mark("taps: link released")
        with self.lock:
            # each ring's count now: the taps' records are the ones after it (the rings outlive the restarts, 056 R3)
            cursor = camrun.Rings(self.link, self.words).seen
            with contextlib.suppress(Exception):  # the link may be gone already
                camprim.live(self.link, 0x200)
            with contextlib.suppress(Exception):
                self.link.close()
            self.link, self.cam = None, None
        for number, step in enumerate(TAPS_STEPS, 1):
            say(f"OWNER (taps) step {number}: {step}")
        start = clock()
        try:
            try:
                camconnect.wait_usb("none", TAPS_WAIT, products, wait, clock)
            except UnavailableError as error:
                raise UnavailableError(
                    f"the cable was never pulled out in {TAPS_WAIT / 60:.0f} min, so the taps were not done "
                    f"({error})"
                ) from error
            out_s = round(clock() - start, 1)
            self.mark("taps: cable out")
            say("taps: the cable is out")
            go = ask(TAPS_QUESTION)
            camconnect.wait_usb("mtp", TAPS_WAIT, products, wait, clock)
            link = camconnect.open_when_ready(
                self.opener, "mtp", TAPS_WAIT, wait, clock
            )
            gui = camprim.gui_state(link)
            # the taps' Debug Log before anything else: live view's records would overwrite the 512-record rings (056)
            log, _, lost = camrun.read_log(link, self.words, (cursor[0], cursor[1]))
            REPORTS.mkdir(parents=True, exist_ok=True)
            (REPORTS / "taps-log.json").write_text(
                json.dumps(
                    {"cursor": cursor, "lost": lost, "records": log}, default=str
                )
            )
        except Exception as error:
            # the later checks would each fail on the closed link (056 attempt 4: 74 failures); close() still restores
            self.halted = f"the session stopped at the taps: {error}"
            if self.link is None and camconnect.usb_mode(products) == "mtp":
                with contextlib.suppress(Exception):
                    link = camconnect.open_when_ready(
                        self.opener, "mtp", TAPS_REOPEN, wait, clock
                    )
                    self._take_back(link, camprim.gui_state(link))
            raise
        finally:
            self.taps_s += clock() - start
        self._take_back(link, gui)
        return {
            "go": go,
            "gui": gui,
            "out_s": out_s,
            "back_s": round(clock() - start, 1),
            "log": log,
            "log_lost": lost,
        }

    def _take_back(self, link: Any, gui: int) -> None:
        """Make ``link`` the session's link after the taps, and start live view on it at the USB screen."""
        with self.lock:
            self.link = link
            self.cam = camrecipes.Cam(link, say=self.said.append)
            self.connects += 1
        self.mark(f"taps: cable in, GUI state 0x{gui:04X}")
        if gui in camrecipes.PC_SCREENS:
            with self.lock:
                camrecipes.start_shooting(self.cam)
            self.mark("link back")

    def snapshot(self) -> dict[str, Any]:
        """Temperature (raw, sensor level, state), battery, heap, shutter count, card free space, GUI state, live-view
        minutes and USB connects (the settings table: before and after a script, ``settings``). Empty while the link
        is released or in a mode without a shell.
        """
        with self.lock:
            return self._snapshot() if self.link is not None else {}

    def _snapshot(self) -> dict[str, Any]:
        """The snapshot, on the open link."""
        t = camrecipes.read_temperature(self.cam)  # type: ignore[arg-type]
        # by peek: the shell's pwr vbat races the battery task and can latch its level at 1 (Mac run 020)
        b = camrecipes.read_power(self.cam)  # type: ignore[arg-type]
        counters = dict(
            re.findall(
                r"API_MAINTENANCE_(\w+)\s+0x([0-9A-Fa-f]+)",
                camprim.shell(self.link, "sdk api l06"),
            )
        )
        return {
            "gui": hex(camprim.gui_state(self.link)),
            "temperature": {
                "body_raw": t.body,
                "sensor_raw": t.sensor,
                "level": t.level,
                "state": t.state,
            },
            "battery": {"level": b.level, "source": b.source, "ch13": b.ch13},
            "heap": camrecipes.read_heap(self.cam),  # type: ignore[arg-type]
            "shutter": int(counters["RELEASE"], 16) if "RELEASE" in counters else None,
            "flashes": int(counters["STROBE"], 16) if "STROBE" in counters else None,
            "free": camprim.free_bytes(self.link),
            "card_files": len(camprim.object_handles(self.link)),
            "live_view_min": round(
                (time.monotonic() - self.started - self.usb_screen_s) / 60, 2
            ),
            "usb_screen_min": round(self.usb_screen_s / 60, 2),
            "usb_connects": self.connects,
            "usb_switches": self.switches,
            "setup": self.setup_read,
        }

    def files(self) -> set[str]:
        """The card's file names now, folders left out; the free bytes are kept for ``new_files``."""
        with self.lock:
            self.free_before = camprim.free_bytes(self.link)
            infos = [
                camprim.object_info(self.link, h)
                for h in camprim.object_handles(self.link)
            ]
        return {i.name for i in infos if not i.folder}

    def new_files(self, before: set[str], timeout: float = 30.0) -> list[str]:
        """The card's files that were not in ``before``, moved into the report folder ``photo`` so the card ends as it
        started. As in tethering (``camtether``), objsync is sent only once the free bytes have changed and the card
        is idle: a sync sent before the save listed nothing (release run 056, try 2)."""
        folder = REPORTS / "photo"
        folder.mkdir(parents=True, exist_ok=True)
        new: list[str] = []
        end = time.monotonic() + timeout
        with self.lock:
            while not new and time.monotonic() < end:
                time.sleep(0.5)
                if camprim.free_bytes(self.link) == self.free_before:
                    continue  # the save has not started
                try:
                    if camrecipes.sync_objects(self.cam) != 0x2001:  # type: ignore[arg-type]
                        continue
                except camrecipes.CardBusy:
                    continue
                for handle in camprim.object_handles(self.link):
                    info = camprim.object_info(self.link, handle)
                    if info.folder or info.name in before:
                        continue
                    keep_and_delete(
                        self.link, handle, info.size, evidence_path(folder, info.name)
                    )
                    new.append(info.name)
        return sorted(new)

    def settings(self) -> str:
        """The whole settings table (``app tool getmodeinfo``)."""
        return camprim.app_tool_getmodeinfo(self.link)

    def table(self) -> dict[int, str]:
        """The settings table now; empty while the link is released or in a mode without a shell."""
        with self.lock:
            return settings_table(self.settings()) if self.link is not None else {}

    def restore(self, before: dict[int, str]) -> list[str]:
        """Write back every setting that differs from ``before``, a table read from this camera; one line each."""
        if not before or self.link is None:
            return []
        with self.lock:
            # a reopened link's guard has not seen ``before`` (the taps, a switch): teach it, as restore_from does
            self.link.guard.learn("app tool getmodeinfo", _modeinfo(before))
            return restore_table(self.link, before)

    def restore_from(self, record: Path) -> None:
        """Make ``close`` write back the table before the run of a saved record (``REPORTS/NAME.json``): its values
        were read from this camera, so the guard may write them back. Another camera's record ends the session.
        """
        saved = json.loads(record.read_text())
        if saved.get("camera") != camprim.camera_serial(self.link):
            self.close()
            pytest.exit(
                f"{record}: not a record of the connected camera, so nothing of it is written",
                returncode=2,
            )
        table = {int(k): v for k, v in saved["before"]["table"].items()}
        self.link.guard.learn("app tool getmodeinfo", _modeinfo(table))
        self.start_table = table

    def run_script(self, name: str) -> ScriptResult:
        """Run tools/release-test/NAME.src over the cable with the Debug Log On; one verdict per criterion."""
        from epm2mod import camrun, camscript, paths, scriptlab
        from epm2mod.eventlog import load_dictionary

        if name not in self.results:
            repo = paths.RepoPaths(ROOT)
            form = camscript.Format.load(
                json.loads(repo.location("script_tables").read_text())
            )
            source = (SCRIPTS / f"{name}.src").read_text()
            test = camscript.parse(source, form)
            words = load_dictionary(
                scriptlab.build_events(repo, repo.build(self.build))
            )
            # the ids the script writes, both stores, are written back after it (a Myset bank or the shooting mode
            # is not: the scripts that change those say so in their `changes` line)
            written = sorted(
                {o.args[0] for o in test.ops if o.kind in ("set", "setc")} - {43}
            )
            saved = {
                i: (
                    camprim.get_setting(self.link, i, True),
                    camprim.get_setting(self.link, i, False),
                )
                for i in written
            }
            # the scripts' key paths start from Shooting Menu 1's tab, wherever the last script left the menu; a
            # session left in playback leaves it first (e2e run 2, 018: regression-lss stopped at 0x3000 from release-3)
            first = len(self.said)
            camrun.to_live_view(self.link, time.sleep, camrun.PACE)
            camrecipes.to_menu_home(self.cam)  # type: ignore[arg-type]
            menu_home = self.said[first:]
            before = {"table": settings_table(self.settings()), **self.snapshot()}
            handles = camprim.object_handles(self.link)
            card = [camprim.object_info(self.link, h).name for h in handles]
            card += root_files(self.link)
            write = lambda file, data: camcard.write_file(
                self.link.wrap, file, data
            )  # noqa: E731
            read = lambda file: card_file(self.link, file)  # noqa: E731
            lines, restore = prepare_card(
                name,
                card,
                camcard.can_write(lambda a, n: camprim.peek(self.link, a, n)),
                write,
                {"EPM2LOOK.BIN": self.look_pack().read_bytes()},
                read,
                lambda file: camcard.remove(self.link.wrap, file),
            )
            menu_home += lines
            before["card"] = sorted(card)
            try:
                with camrecipes.settings_for(self.cam, {camrecipes.DEBUG_LOG: 1}):  # type: ignore[arg-type]
                    steps = {i: o.step for i, o in enumerate(test.ops)}
                    run, notes = camrun.run(
                        self.link,
                        test,
                        form,
                        words,
                        on_op=lambda i: (
                            self.mark(f"{name} step {steps[i]}")
                            if i == 0 or steps[i] != steps[i - 1]
                            else None
                        ),
                    )
            finally:
                for i, (stored, current) in saved.items():
                    camprim.set_setting(self.link, i, stored, True)
                    camprim.set_setting(self.link, i, current, False)
                after_table = settings_table(self.settings())
                # every other setting the run changed (by keys and menus) goes back too: SETS still sees after_table
                restored = restore_table(self.link, before["table"])
                back, exact = restore_card(
                    restore, write, read
                )  # the card's files removed for the run
                menu_home += back
            camrecipes.sync_objects(self.cam)  # type: ignore[arg-type]  # the run's photos join the list
            after = {"table": after_table, **self.snapshot()}
            photos, kept = self.photos(
                name,
                sorted(camprim.object_handles(self.link) - handles),
                before["card"],
            )
            # the grabs are in the card's root, which the MTP list never holds: the runner read them by peek
            for file, data in notes.grabs.items():
                (REPORTS / name / file).write_bytes(data)
                photos.append(
                    {
                        "name": file,
                        "size": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                        "read": "peek",
                    }
                )
            # the raw record is saved first; every verdict is computed from the saved file
            record = {
                "script": name,
                "build": self.build,
                "camera": camprim.camera_serial(self.link),
                "source": source,
                "results": {i: vars(r) for i, r in run.results.items()},
                "end_state": run.end_state,
                "status": run.status,
                "events": run.events,
                "notes": run.notes,
                "before": before,
                "after": after,
                "photos": photos,
                "kept": kept,
                "restored": restored,
                "card_restored": {"files": sorted(restore), "exact": exact},
                "cable": {
                    "menu_home": menu_home,
                    "lines": notes.lines,
                    "stopped": notes.stopped,
                    "stopped_op": notes.stopped_op,
                },
            }
            path = REPORTS / f"{name}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record, indent=1, default=str))
            saved_record = json.loads(path.read_text())
            per = recompute(saved_record, saved_record["source"])
            for cid in per:
                if per[cid] == "NO RECORD" and saved_record["cable"]["stopped"]:
                    per[cid] = (
                        f"NO RECORD: the run stopped, {saved_record['cable']['stopped']}"
                    )
            events = [e for step in saved_record["events"].values() for e in step]
            want = EXPECTED.get(RUN_KEYS.get(name, ""), {})
            if (
                MYSET_BANKS in test.changes
            ):  # its Myset saves and resets change the banks' state
                want = {**want, "settings": [*want.get("settings", []), *BANK_STATE]}
            for cid, why in invariance(
                saved_record["before"], saved_record["after"], want, events
            ).items():
                per[cid] = "PASS" if not why else f"FAIL: {why}"
            for (script, cid), check in PHOTO_CHECKS.items():
                if script == name:
                    why = check(saved_record["photos"])
                    if why:
                        per[cid] = f"FAIL: {why}"
            for (script, cid), (file, present) in CARD_NEEDS.items():
                if (
                    script == name
                    and (file in saved_record["before"]["card"]) != present
                ):
                    per[cid] = (
                        f"SKIP: the run needs {file} {'on' if present else 'off'} the card, and this firmware writes "
                        "and removes no card file over MTP: the card runner's run prepares the card"
                    )
            if not saved_record.get("card_restored", {}).get("exact", True):
                per["CARD"] = (
                    "FAIL: a card file removed for the run did not read back byte-exact after it went back"
                )
            for cid, stop in SCREEN_CHECKS.get(name, {}).items():
                why = grabs_saved(saved_record, stop)
                per[cid] = f"FAIL: {why}" if why else per.get(cid, "PASS")
            worn = budget(
                BUDGETS.get(name, Budget("")),
                saved_record["before"],
                saved_record["after"],
            )
            per["WEAR"] = "PASS" if not worn else "FAIL: " + "; ".join(worn)
            text = "\n".join(
                menu_home
                + notes.lines
                + ([notes.stopped] if notes.stopped else [])
                + run.notes
            )
            # the cable's lines go to the terminal for every run, passed or not, so a pass is recorded with them
            print(f"{name}: the cable's lines\n{text}", file=sys.__stderr__)
            self.results[name] = ScriptResult(
                run.status == 0, text, set(), per, status=run.status
            )
        return self.results[name]

    def photos(
        self, name: str, new: list[int], card: list[str]
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """Move the run's new files over MTP into the report folder (``keep_and_delete``: the card ends as it started,
        e2e run 2, 018: six photos stayed); each with its name, size and, for a JPEG, its EXIF ImageDescription (the
        film simulation's name), ISO and exposure time (s). A folder, and an object whose name was on the card before
        the run (``card``), is never touched: camera run 042 deleted the new folder 103OLYMP and the 130 JPEGs in it.
        Returns the photos and the objects kept on the card, each as "NAME: why".
        """
        from PIL import Image

        out = []
        folder = REPORTS / name
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob(
            "EPM2S*.BIN"
        ):  # an earlier session's grabs must not stand in for this run's
            old.unlink()
        kept = []
        for handle in new:
            info = camprim.object_info(self.link, handle)
            if info.folder or info.name in card:
                kept.append(
                    f"{info.name}: {'a folder' if info.folder else 'on the card before the run'}"
                )
                continue
            entry: dict[str, Any] = {
                "handle": handle,
                "name": info.name,
                "size": info.size,
            }
            copy = evidence_path(folder, info.name)
            entry["deleted"] = (
                keep_and_delete(self.link, handle, info.size, copy) == 0x2001
            )
            if info.name.upper().endswith(".JPG"):
                exif = Image.open(copy).getexif()
                entry["description"] = str(exif.get(0x010E, "")).strip()
                entry["iso"] = exif.get_ifd(0x8769).get(0x8827)
                exposure = exif.get_ifd(0x8769).get(0x829A)
                entry["exposure"] = None if exposure is None else float(exposure)
            out.append(entry)
        return out, kept

    def close(self) -> None:
        """Write back the session's start table (``restore.txt`` in REPORTS lists what was done), end our session and
        the link, and give the camera back in the USB mode it was found in. A Ctrl-C during it waits until it ends:
        run 065 got two, seconds apart."""
        with camshell.deferred_signals():
            self._close()

    def _close(self) -> None:
        """``close``, with the signals as they come."""
        if self.flight is not None:
            self.flight.stop()
        if self.link is None:
            return
        if self.mode == "mtp":
            lines = self.restore(self.start_table)
            try:
                with self.lock:
                    camrecipes.to_menu_place(self.cam, *self.menu_place)  # type: ignore[arg-type]
                lines.append(
                    f"menu place: back to tab {self.menu_place[0]}, row {self.menu_place[1]}"
                )
            except camrecipes.WalkError as error:
                lines.append(
                    f"menu place: not put back ({error}): restore by hand, open MENU and leave it where you want it"
                )
            REPORTS.mkdir(parents=True, exist_ok=True)
            (REPORTS / "restore.txt").write_text("".join(f"{x}\n" for x in lines))
            print(
                "camera settings at the end: "
                + ("\n  ".join(["", *lines]) if lines else "as at the start"),
                file=sys.__stderr__,
            )
        if self.found != self.mode:
            self.switch(self.found)  # the restart ends our session
            if self.link is not None:
                self.link.close()
            return
        try:
            camprim.live(self.link, 0x200)
        finally:
            self.link.close()


ENVS: dict[str, type[Env]] = {
    "fake": FakeEnv,
    "emulator": EmulatorEnv,
    "camera": CameraEnv,
}
#: The environment of each level when --env is not given.
DEFAULT = {"component": "fake", "integration": "emulator", "e2e": "camera"}


# ---- what a camera run is judged by, beside each script's own criteria


#: Firmware errors that stock code logs on a working camera: the two every start logs (DMA copies with a cached
#: address: release test), and 0x2300023E at each shot over USB: STB_EXTERNAL's hot shoe poll 0x7E5DD174 (caller
#: 0x7E5DD25B, arg 0x0C) logs it when the flash module's state u16 0x6054AC64 is 0 (stopped), which the shot's
#: RESTART makes it read (firmware; e2e runs 004b and 2, 2026-12-14, nothing on the hot shoe).
STOCK_ERRORS = {0x19000C02, 0x19000C03, 0x2300023E}


def taps_tch(events: list[dict[str, Any]]) -> str:
    """TCH from the taps' Debug Log records (experiments/2026-12-09-release-test/NOTES.md section 9): '' or why not.
    In any order of taps: each ``picked`` myset_touch has mode 16 + cell, and the next myset_screen record is the
    choice of that mode; an ``other_place`` or ``elsewhere`` touch changes nothing itself (no myset_mode record before
    the next myset_screen record); picks of two or more rows, and one ``other_place`` on P, A, S or M (code 45-48)
    whose next myset_screen record is the stock choice of that mode (9-12)."""
    seq = [
        e
        for e in events
        if e.get("event") in ("myset_touch", "myset_screen", "myset_mode")
    ]
    why: list[str] = []
    cells: set[int] = set()
    stock = False
    for i, e in enumerate(seq):
        if e["event"] != "myset_touch":
            continue
        what, mode = e["args"]["what"], e["args"]["touch"]["mode"]
        after = seq[i + 1 :]
        screen = next((x for x in after if x["event"] == "myset_screen"), None)
        before = after[: after.index(screen)] if screen else after
        choice = (
            screen["args"]["what"]
            if screen and screen["args"]["what"].get("kind") == "choice"
            else None
        )
        at = f"myset_touch seq {e.get('seq')}"
        if what["result"] == "picked":
            cells.add(what["cell"])
            if mode != 16 + what["cell"]:
                why.append(
                    f"{at}: row {what['cell']} gave mode {mode}, expected {16 + what['cell']}"
                )
            if choice is None or choice["mode"] != mode:
                why.append(
                    f"{at}: the next mode screen record is not the choice of mode {mode}"
                )
        elif what["result"] in ("other_place", "elsewhere"):
            if any(x["event"] == "myset_mode" for x in before):
                why.append(f"{at}: a mode change before the mode screen's own record")
            if (
                what["result"] == "other_place"
                and 45 <= what["code"] <= 48
                and choice
                and choice["mode"] == what["code"] - 36
            ):
                stock = True
    if len(cells) < 2:
        why.append(f"picks of {len(cells)} different rows, expected 2 or more")
    if not stock:
        why.append("no tap on P, A, S or M that ends in the stock choice of that mode")
    return "; ".join(why)


def taps_list(events: list[dict[str, Any]]) -> str:
    """LIST from the taps' Debug Log records (release-test NOTES section 9): '' or why not. The state comes from the
    myset_mode records (dial 53-56 = Myset1-4, 1-4 = P, A, S, M) and the mode screen's choices (16-19 = Myset1-4,
    9-12 = P, A, S, M). Each myset_list record after a known state marks it (list.mode). The list is drawn with the
    cursor on another place (list.entry not 3) while a Myset is on, after one was left, and with none on; and one
    ``picked`` touch while the last list had the cursor elsewhere is followed by the choice of that Myset.
    """
    state: int | None = None
    left = False
    why: list[str] = []
    seen = {"on": 0, "left": 0, "none": 0}
    entry: int | None = None
    picked = 0
    for i, e in enumerate(events):
        kind = e.get("event")
        if kind == "myset_mode":
            mode = e["args"]["mode"]
            left = mode["last"] in range(53, 57) and mode["dial"] not in range(53, 57)
            dial = mode["dial"]
            state = (
                dial - 37
                if dial in range(53, 57)
                else dial + 8 if dial in range(1, 5) else None
            )
        elif kind == "myset_screen" and e["args"]["what"].get("kind") == "choice":
            chosen = e["args"]["what"]["mode"]
            if state in range(16, 20) and chosen not in range(16, 20):
                left = True
            state = chosen
        elif kind == "myset_list":
            got = e["args"]["list"]
            entry = got["entry"]
            if state is not None and got["mode"] != state:
                why.append(
                    f"myset_list seq {e.get('seq')}: the mode is {state}, the list marks mode {got['mode']}"
                )
            if state is not None and entry != 3:
                seen[
                    "on" if state in range(16, 20) else "left" if left else "none"
                ] += 1
        elif (
            kind == "myset_touch"
            and e["args"]["what"]["result"] == "picked"
            and entry not in (None, 3)
        ):
            mode = e["args"]["touch"]["mode"]
            screen = next(
                (x for x in events[i + 1 :] if x.get("event") == "myset_screen"), None
            )
            if (
                screen
                and screen["args"]["what"].get("kind") == "choice"
                and screen["args"]["what"]["mode"] == mode
            ):
                picked += 1
    for k, text in (
        ("on", "while a Myset is on"),
        ("left", "after a Myset was left"),
        ("none", "with no Myset on"),
    ):
        if not seen[k]:
            why.append(f"no list drawn with the cursor elsewhere {text}")
    if not picked:
        why.append("no row picked and loaded with the cursor on another place")
    return "; ".join(why)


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


def local_setup() -> dict[str, Any]:
    """The machine the camera is plugged into, read from it: host OS, Python, and the camera's USB bus and ports."""
    import platform

    setup: dict[str, Any] = {
        "os": platform.platform(),
        "python": platform.python_version(),
    }
    try:
        import libusb_package
        import usb.core

        dev = usb.core.find(
            idVendor=0x07B4, backend=libusb_package.get_libusb1_backend()
        )
        if dev is not None:
            setup["usb"] = {
                "bus": dev.bus,
                "ports": list(dev.port_numbers or ()),
                "speed": dev.speed,
                "product": dev.idProduct,
            }
    except Exception as error:  # no USB backend: the setup says so
        setup["usb"] = f"not read: {error}"
    return setup


def _saved_run(record: dict[str, Any], source: str) -> tuple[Any, Any]:
    """The parsed script and the ``Run`` of a saved run record (``Run`` as JSON)."""
    from epm2mod import camscript, paths

    repo = paths.RepoPaths(ROOT)
    form = camscript.Format.load(json.loads(repo.location("script_tables").read_text()))
    run = camscript.Run(
        results={int(k): camscript.Result(**v) for k, v in record["results"].items()},
        end_state=record["end_state"],
        status=record["status"],
        events={int(k): v for k, v in record["events"].items()},
        notes=record["notes"],
    )
    return camscript.parse(source, form), run


#: The Debug Log's ISO events. Their code writes them only while LOGON is 1 (gen/iso-low/isolog.s), and log-pc-off
#: sets LOGON 3 at the first USB state of a session: a cable run never logs them (e2e run 2, 2026-12-15: 0 of them;
#: the card run of 2026-12-10 logged 4 iso_frame). A cable run leaves their expectations out, and the photos' EXIF
#: judges those criteria instead (``PHOTO_CHECKS``); a card run (``epm2mod script read``) keeps them.
USB_UNLOGGED = frozenset(
    {"iso_exposure", "iso_exposure_gain", "iso_frame", "iso_frame_tone"}
)


#: Known firmware defects in a script's Debug Log records, declared as W13 is: (script, criterion) -> (the
#: expectation, why). The criterion is judged without that expectation, so its other checks stay strict; the
#: expectation alone is the verdict ``"CID record"``, which ``checks.criterion`` reports as an expected failure.
KNOWN_RECORDS = {
    ("release-2", "FN"): (
        "event myset_press press.myset == 1 press.outcome == off",
        "known firmware defect, in code byte-identical to the shipped v2026.12.11 Mysets: myset_press reads 'before'"
        " after the leave, so the leave's record can say no_change before=1 (camera run 061b, 2026-12-23) while the"
        " leave itself is right (myset_mode 53 to 1, 43, 111, 458 and 451 restored: FN's gets)",
    ),
}


def recompute(record: dict[str, Any], source: str) -> dict[str, str]:
    """The verdict per criterion of a cable run, from a saved run record (``Run`` as JSON) and its script source: the
    verdicts of a camera run come only from what was saved. Expectations on ``USB_UNLOGGED`` events are left out, and
    each ``KNOWN_RECORDS`` expectation is judged on its own, as ``"CID record"``.
    """
    from epm2mod import camscript

    test, run = _saved_run(record, source)
    test.expects = [
        e for e in test.expects if not (e.kind == "event" and e.args[0] in USB_UNLOGGED)
    ]
    known = set()
    for (script, cid), (text, _) in KNOWN_RECORDS.items():
        for e in test.expects:
            if script == test.name and e.text == text and cid in e.criteria:
                e.criteria = tuple(c for c in e.criteria if c != cid) + (
                    f"{cid} record",
                )
                known.add(f"{cid} record")
    test.criteria += tuple(sorted(known))
    return dict(camscript.verdicts(test, run)[1])


def invariance(
    before: dict[str, Any],
    after: dict[str, Any],
    want: dict[str, Any],
    events: list[dict[str, Any]],
) -> dict[str, str]:
    """SHUT, SETS, CARD and LOG of one run: '' for each that holds, else what differs.

    ``before`` and ``after`` hold the snapshots and the settings tables (``table``: {id: values}); ``want`` is the
    run's entry of cli/tests/e2e/expected.json (shutter, settings, pictures); ``events`` the run's log records.
    """
    out = {}
    rise = (after["shutter"] or 0) - (before["shutter"] or 0)
    shots = want.get("shutter", 0) if isinstance(want.get("shutter"), int) else rise
    out["SHUT"] = (
        "" if rise == shots else f"the shutter count rose by {rise}, expected {shots}"
    )
    # the current and stored values (columns 1 and 2) only: the flash copies (3 and 4) follow them when the camera
    # saves (inferred: each took the stored value), which no script line does (e2e run 2: 21 ids in column 3 alone)
    changed = sorted(
        i
        for i in set(before["table"]) | set(after["table"])
        if (before["table"].get(i) or "").split(",")[:2]
        != (after["table"].get(i) or "").split(",")[:2]
    )
    # a saved record's table has string keys (JSON), the declared ids are numbers
    extra = [i for i in changed if int(i) not in set(want.get("settings", []))]
    out["SETS"] = (
        ""
        if not extra
        else "changed and not declared: "
        + ", ".join(
            f"{i} ({before['table'].get(i)} -> {after['table'].get(i)})" for i in extra
        )
    )
    files = after["card_files"] - before["card_files"]
    pictures = want.get("pictures", 0) + want.get("orf_count", 0)
    out["CARD"] = (
        ""
        if files <= pictures + len(want.get("dumps", [])) + 2
        else f"{files} files new, expected at most {pictures}"
    )
    errors = [e["args"].get("code") for e in events if e.get("event") == "fw_error"]
    errors = [
        c
        for c in errors
        if (int(c, 16) if isinstance(c, str) else c) not in STOCK_ERRORS
    ]
    gaps = [e for e in events if e.get("marker") == "gap"]
    out["LOG"] = "; ".join(
        ([f"firmware errors: {errors}"] if errors else [])
        + ([f"{len(gaps)} gap markers"] if gaps else [])
    )
    return out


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


def settings_table(answer: str) -> dict[int, str]:
    """{info id: values} of an ``app tool getmodeinfo`` answer (``@D<id>,<current>,<stored>,...``)."""
    return {
        int(m[1]): m[2]
        for m in re.finditer(r"^@D(\d+),(-?\d+(?:,-?\d+)*)\s*$", answer, re.M)
    }


#: The Myset "Set" flags: 1000-1003 for banks 1-4 and 1004-1007 for banks 5-8, Myset n is 999 + n and 1003 + n; one
#: save in Reset/Myset sets both to 1, a Reset sets both to 0 (V firmware 0x7E700E89, tag 0x8981:
#: experiments/2026-12-04-myset-latch/FEASIBILITY.md 4.1; V lab 2026-12-14 on webcam-7). Not in the allow-list's
#: settings: restore_table sets them by the menu save, which also fills the bank.
BANK_STATE = range(1000, 1008)
#: The ``changes`` entry of a script that saves or resets Mysets: BANK_STATE may change (SETS). e2e run 2 (2026-12-14):
#: release-1 saved Myset4 on a camera whose Mysets stress-1 had reset, and 1003 and 1007 went from 0 to 1.
MYSET_BANKS = "Myset banks"
#: Settings that the suite does not write back by a Set, and what to do on the camera when restore_table could not.
#: 43, the shooting mode, follows the mode screen (run_script leaves it out too); BANK_STATE goes back by keys.
BY_HAND = {
    43: "set the shooting mode again on the camera",
    **{
        i: "save the Mysets again: MENU > SETUP > Shooting Menu 1 > Reset/Myset > Myset1 to Myset4 > RIGHT > Set > OK"
        for i in BANK_STATE
    },
}
#: The shooting modes (setting 43) whose mode screen has SETUP one RIGHT away: P, A, S and M.
PASM = (3, 4, 5, 6)
#: The wait after each key of a Myset path, s (lab 2026-12-14: 0.7 s saved every time; the scripts' pace is 0.6 s).
MYSET_PACE = 0.7


def myset_keys(n: int, save: bool) -> list[camprim.Key]:
    """The keys from still live view to save (Set) or reset Myset ``n`` and back: MENU, SETUP, Shooting Menu 1, its
    second row Reset/Myset, Myset n, RIGHT, Set or Reset, MENU twice. Needs P, A, S or M, Mysets for iAUTO Off and a
    card in (release-1 and stress-1 on the camera; lab 2026-12-14 on webcam-7: with no card Reset/Myset is the first
    row)."""
    k = camprim.Key
    pick = [k.OK] if save else [k.DOWN, k.OK]
    return [
        k.MENU,
        k.RIGHT,
        k.OK,
        k.RIGHT,
        k.DOWN,
        k.OK,
        *[k.DOWN] * n,
        k.RIGHT,
        *pick,
        k.MENU,
        k.MENU,
    ]


def restore_mysets(
    link: Any,
    before: dict[int, str],
    now: dict[int, str],
    wait: Callable[[float], None] = time.sleep,
) -> str:
    """Save or reset each Myset whose flags (BANK_STATE) differ from ``before`` by the Reset/Myset keys, so the flags
    read as before; '' when the keys were sent, else why not. ``wait`` sleeps (seconds) after each key. A save stores
    the camera's settings at that moment, which restore_table has written back: a Myset's own settings from before
    are in no table and no cable line reads them.
    """
    from epm2mod import camrun

    numbers = [
        n
        for n in range(1, 5)
        if any(before.get(i) != now.get(i) for i in (999 + n, 1003 + n))
    ]
    if not numbers:
        return ""

    def press(keys: list[camprim.Key]) -> None:
        for key in keys:
            camprim.ui_key(link, key, 0)
            wait(camrun.HOLD)
            camprim.ui_key(link, key, 1)
            wait(MYSET_PACE)

    if camrun.to_live_view(link, wait, MYSET_PACE)[0] != camrun.STILL_LIVE_VIEW:
        return "no still live view for the Reset/Myset keys"
    # MENU, OK leaves a Myset if one is on, as the scripts' start does
    press([camprim.Key.MENU, camprim.Key.OK])
    mode = camprim.get_setting(link, 43, stored=False)
    if mode not in PASM:
        return f"the shooting mode is {mode}, not P, A, S or M, so the Reset/Myset keys were not sent"
    iauto = [camprim.get_setting(link, 442, stored) for stored in (True, False)]
    # Mysets for iAUTO Off: the stock mode screen, as for the scripts' saves
    for stored in (True, False):
        camprim.set_setting(link, 442, 0, stored)
    for n in numbers:
        press(myset_keys(n, before.get(999 + n, "").split(",")[0] == "1"))
    for stored, value in zip((True, False), iauto):
        camprim.set_setting(link, 442, value, stored)
    return ""


def restore_table(
    link: Any, before: dict[int, str], wait: Callable[[float], None] = time.sleep
) -> list[str]:
    """Write back each current and stored value (columns 1 and 2) that differs from ``before``, an ``app tool
    getmodeinfo`` table read from this camera, stored value first as the cable runner's ``set``; then read the table
    again. The Myset flags (BANK_STATE) go back by the Reset/Myset keys after the other settings (restore_mysets). One
    line per setting that differed: restored, its flash copies only (columns 3 and 4, which no cable line writes), or
    to restore by hand and how. ``[]`` when nothing differed.
    """
    now = settings_table(camprim.app_tool_getmodeinfo(link))
    differ = sorted(i for i in before if i in now and before[i] != now[i])
    why: dict[int, str] = {}
    for i in differ:
        want, have = before[i].split(","), now[i].split(",")
        for column, stored in ((1, True), (0, False)):
            if want[column] == have[column] or i in why:
                continue
            if i in BY_HAND:
                why[i] = BY_HAND[i]
                continue
            try:
                camprim.set_setting(link, i, int(want[column]), stored)
            except PermissionError as error:
                why[i] = f"set it on the camera ({error})"
    refused = restore_mysets(link, before, now, wait)
    for i in BANK_STATE:
        if i in why and refused:
            why[i] += f" ({refused})"
    after = settings_table(camprim.app_tool_getmodeinfo(link)) if differ else now
    lines = []
    for i in differ:
        was = f"{now[i]} -> {before[i]}"
        if i in BANK_STATE and after.get(i) == before[i]:
            lines.append(
                f"{i}: restored by the Reset/Myset keys; a Myset saved there holds the settings written back ({was})"
            )
        elif after.get(i) == before[i]:
            lines.append(f"{i}: restored ({was})")
        elif after.get(i, "").split(",")[:2] == before[i].split(",")[:2]:
            lines.append(
                f"{i}: restored; its flash copies differ, which no cable line writes ({after.get(i)}, was {before[i]})"
            )
        else:
            lines.append(
                f"{i}: restore by hand: {why.get(i, 'the write did not hold')} ({after.get(i)}, was {before[i]})"
            )
    return lines


@dataclass
class Budget:
    """What a camera check may wear, and what it gives back for it (the benefit line in the report)."""

    benefit: str
    shutter: int = 0
    flashes: int = 0
    replugs: int = 0
    live_view_min: float = 10.0


def budget(
    declared: Budget, before: dict[str, Any], after: dict[str, Any]
) -> list[str]:
    """What the run wore beyond ``declared``: one line per counter, empty when it kept to it."""
    used = {
        "shutter": (after.get("shutter") or 0) - (before.get("shutter") or 0),
        "flashes": (after.get("flashes") or 0) - (before.get("flashes") or 0),
        "replugs": (after.get("usb_connects") or 0) - (before.get("usb_connects") or 0),
        "live_view_min": (after.get("live_view_min") or 0)
        - (before.get("live_view_min") or 0),
    }
    return [
        f"{k}: used {v}, budget {getattr(declared, k)}"
        for k, v in used.items()
        if v > getattr(declared, k)
    ]


#: The film simulations of the release look pack that the scripts' photos must name (EXIF ImageDescription):
#: release-2's three new ones, release-3's Custom1 (ART6), regression-shipped's ART BKT entries ART1 and ART2.
LOOK_NAMES = ("Nostalgic Neg.", "Classic Neg.", "Bleach Bypass")
RAW_NAME = "Nostalgic Neg."
#: The ISO of release-3's RAW (``set 6 1536``), which RAW Data Edit's JPEG records.
RAW_ISO = 200
#: LSS: the first JPEG with Lowest S/S Setting Auto in the room's light is at ISO 400 or more (the script's iso_frame
#: test, Sv 0x0700); the second, at 60", keeps ISO 200 and a longer exposure.
LSS_AUTO_ISO, LSS_BASE_ISO = 400, 200
ABK_NAMES = ("Portra 400", "Velvia")


def _look(photos: list[dict[str, Any]]) -> str:
    """LOOK: each new film simulation names one of the run's JPEGs."""
    found = {p.get("description") for p in photos}
    missing = sorted(set(LOOK_NAMES) - found)
    return (
        f"names missing: {missing}; found {sorted(str(f) for f in found)}"
        if missing
        else ""
    )


def _raw(photos: list[dict[str, Any]]) -> str:
    """RAW: the one JPEG of the run (RAW Data Edit's) names Custom1's film simulation."""
    jpegs = [p for p in photos if "description" in p]
    if len(jpegs) != 1:
        return f"{len(jpegs)} JPEGs, expected 1 (the development)"
    return (
        ""
        if jpegs[0]["description"] == RAW_NAME and jpegs[0].get("iso") == RAW_ISO
        else f"ImageDescription {jpegs[0]['description']!r} and ISO {jpegs[0].get('iso')}, expected {RAW_NAME!r} "
        f"and {RAW_ISO}"
    )


def _lss(photos: list[dict[str, Any]]) -> str:
    """LSS: the run's first two JPEGs, Lowest S/S Setting Auto then 60": ISO Auto rises in the first and stays at ISO
    200 in the second, whose shutter is slower."""
    jpegs = [p for p in photos if "iso" in p][:2]
    if len(jpegs) != 2:
        return f'{len(jpegs)} JPEGs, expected 2 (Auto, then 60")'
    auto, slow = jpegs
    ok = (
        (auto["iso"] or 0) >= LSS_AUTO_ISO
        and slow["iso"] == LSS_BASE_ISO
        and (slow.get("exposure") or 0) > (auto.get("exposure") or 0)
    )
    return (
        ""
        if ok
        else f"ISO {auto['iso']} then {slow['iso']}, exposure {auto.get('exposure')} then {slow.get('exposure')} s: "
        f"expected ISO {LSS_AUTO_ISO} or more, then {LSS_BASE_ISO} with a longer exposure"
    )


def _abk(photos: list[dict[str, Any]]) -> str:
    """ABK: after the run's ORF, ART BKT develops 3 JPEGs (the Picture Mode, ART1, ART2), each named once."""
    orf = max(
        (i for i, p in enumerate(photos) if p["name"].upper().endswith(".ORF")),
        default=None,
    )
    if orf is None:
        return "no ORF in the run"
    names = [p.get("description") for p in photos[orf + 1 :] if "description" in p]
    wrong = [n for n in ABK_NAMES if names.count(n) != 1]
    if len(names) != 1 + len(ABK_NAMES) or wrong:
        return f"{len(names)} JPEGs after the ORF ({names}), expected {1 + len(ABK_NAMES)} with {list(ABK_NAMES)} once each"
    return ""


#: The screen copies that must equal the emulator's replay, by script: criterion -> the stop of its dump. The camera
#: run checks that it saved them (``grabs_saved``); tests/integration/test_screen_copies.py compares them with the
#: replay on any machine with the emulator, from the saved files and record.
SCREEN_CHECKS = {"release-1": {"HLP": 6, "STK": 7}}
#: The lengths of a screen grab's parts A and B (data/cam/allow.json).
GRAB_LENGTHS = {"A": 2150400, "B": 1184}


def grabs_saved(record: dict[str, Any], stop: int) -> str:
    """'' when the run saved parts A and B of grab ``stop`` with their lengths and sha256, else what is missing."""
    got = {p["name"]: p for p in record.get("photos", [])}
    out = []
    for part, length in GRAB_LENGTHS.items():
        entry = got.get(f"EPM2S{stop}{part}.BIN")
        if entry is None or "sha256" not in entry:
            out.append(f"EPM2S{stop}{part}.BIN not read back")
        elif entry["size"] != length:
            out.append(
                f"EPM2S{stop}{part}.BIN has {entry['size']} bytes, expected {length}"
            )
    return "; ".join(out)


def same_screen(camera: Path, lab: Path, stop: int) -> str:
    """'' when the dumps EPM2S<stop>A/B.BIN of the camera and the lab give equal pictures (tools/grab2png.py), else
    what differs."""
    from PIL import Image, ImageChops

    pictures = []
    for folder, tag in ((camera, "c"), (lab, "l")):
        a, b = folder / f"EPM2S{stop}A.BIN", folder / f"EPM2S{stop}B.BIN"
        if not (a.is_file() and b.is_file()):
            return f"stop {stop}: no dump in {folder}"
        out = Path(tempfile.mkdtemp()) / tag
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools" / "grab2png.py"),
                str(a),
                str(b),
                str(out),
            ],
            check=True,
            capture_output=True,
        )
        pictures.append([Image.open(f"{out}-p{n}.png").convert("RGB") for n in (0, 1)])
    for n, (c, r) in enumerate(zip(*pictures)):
        box = ImageChops.difference(c, r).getbbox()
        if box:
            return f"stop {stop} page {n}: pixels differ in {box}"
    return ""


#: The card files a criterion needs on the card (True) or off it (False), by (script, criterion): stress-2's MISSING
#: loads looks with no EPM2LOOK.BIN; in e2e run 1 the card held the release look pack, and Load Looks applied it.
CARD_NEEDS = {
    ("stress-2", "MISSING"): ("EPM2LOOK.BIN", False),
    ("release-2", "LOOK"): ("EPM2LOOK.BIN", True),
    ("regression-shipped", "LOOK"): ("EPM2LOOK.BIN", True),
}


def prepare_card(
    script: str,
    card: list[str],
    can_write: bool,
    write: Any,
    files: dict[str, bytes],
    read: Any = None,
    remove: Any = None,
) -> tuple[list[str], dict[str, bytes]]:
    """Make the card hold each file of ``CARD_NEEDS`` that ``script`` needs there, and lack each it needs off it, over
    MTP with the camera's own file write and remove (``camcard``, webcam-9 and later) when ``can_write``.

    A file to put on is written from ``files``. A file to take off is read first (``read``: its bytes) and removed
    (``remove``); ``restore_card`` writes it back after the run. ``card`` follows each change.

    Returns:
        One line per file, and {file: bytes} of the files to write back after the run.
    """
    lines: list[str] = []
    restore: dict[str, bytes] = {}
    for (name, _), (file, present) in CARD_NEEDS.items():
        if name != script or (file in card) == present:
            continue
        if not can_write:
            lines.append(
                f"{file}: {'not on' if present else 'on'} the card, and this firmware writes no card file"
            )
        elif present:
            write(file, files[file])
            card.append(file)
            lines.append(f"{file}: written over MTP ({len(files[file])} bytes)")
        else:
            data = read(file)
            if not remove(file):
                lines.append(f"{file}: the camera did not remove it (a locked card?)")
                continue
            restore[file] = data
            card.remove(file)
            lines.append(
                f"{file}: read ({len(data)} bytes) and removed over MTP for the run"
            )
    return lines, restore


def restore_card(
    restore: dict[str, bytes], write: Any, read: Any
) -> tuple[list[str], bool]:
    """Write back the files ``prepare_card`` removed, and read each back; True when every one is byte-exact."""
    lines, exact = [], True
    for file, data in restore.items():
        write(file, data)
        back = read(file)
        same = back == data
        exact = exact and same
        lines.append(
            f"{file}: written back over MTP, read back {'byte-exact' if same else 'DIFFERENT'}"
        )
    return lines, exact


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
    assert size <= cluster, f"{file}: {size} bytes span clusters, and only one is read"
    found = re.search(r"LBA:\s*(\d+)", camprim.file_rawread_c(link, first, 0))
    assert found, f"{file}: the camera gave no LBA for cluster {first}"
    data = bytearray()
    for sector in range(int(found[1]), int(found[1]) + (size + 511) // 512):
        answer = camprim.file_rawread(link, sector)
        assert "status = 0x0000" in answer, f"{file}: sector {sector}: {answer[:80]}"
        for row in re.findall(
            r"^[0-9a-fA-F]{4} \| ((?:[0-9a-fA-F]{2} +){15}[0-9a-fA-F]{2})", answer, re.M
        ):
            data += bytes.fromhex(row)
    assert len(data) >= size, f"{file}: {len(data)} of {size} bytes read"
    return bytes(data[:size])


#: The checks of a run's photos, by (script, criterion): each gives '' or what differs.
PHOTO_CHECKS: dict[tuple[str, str], Any] = {
    ("release-2", "LOOK"): _look,
    ("release-3", "RAW"): _raw,
    ("regression-shipped", "ABK"): _abk,
    ("regression-shipped", "LSS"): _lss,
    ("regression-lss", "LSS"): _lss,
}


#: The time budget (min) of one e2e run without its ``slow`` tests; the time the owner takes is not counted.
RUN_MINUTES = 45.0

#: The time (min) each fast test of tests/e2e may take, by its unit (a camera script, else the test's name). Each is
#: the most of camera runs 062 to 065 (2026-12-22 to 2026-12-24), rounded up. A new test declares its time here, and
#: the sum stays within RUN_MINUTES (tests/component/test_e2e_time.py); a test that does not fit is marked ``slow``.
#: A plain run leaves out the tests marked ``slow`` and ``person``, so they declare none.
MINUTES = {
    "photo": 0.5,  # with the opening of the session
    "setting_back": 0.1,
    "unsaved": 0.1,
    "release-1": 7.5,
    "release-2": 6.0,
    "release-3": 3.5,
    "regression-shipped": 5.5,
    "regression-lss": 2.5,
    "stress-1": 5.0,
    "stress-2": 2.5,
    "label": 0.1,
    "flow": 0.1,
    "tether": 2.5,
    "photo_pause": 0.0,  # reads the file that tether saved
    "photo_steps": 2.0,
    "photo_steps_pause": 0.0,  # reads the file that photo_steps saved
    "normal_movie": 1.0,
    "crash_restore": 2.0,
    "screen": 3.5,  # computed from its waits (3.1 with the 2.0 measured before the presses), not measured
}


#: What each camera script may wear, and why it is worth it.
BUDGETS = {
    "release-1": Budget(
        "proves the Myset release's mode screen, saves and loads",
        shutter=1,
        # 8.80 min (e2e run 2 part 2) is the most of its runs (part 1 8.31, 017 8.21), plus 20 %
        live_view_min=11,
    ),
    "release-2": Budget(
        "proves Fn, the record button, Preset MF and Load Looks",
        shutter=1,
        live_view_min=8,
    ),
    "release-3": Budget(
        "proves RAW Data Edit names the film simulation", shutter=1, live_view_min=6
    ),
    "regression-shipped": Budget(
        "proves every feature shipped before the Myset release still works",
        shutter=3,
        live_view_min=8,
    ),
    "regression-lss": Budget(
        "proves Lowest S/S Setting alone", shutter=2, live_view_min=4
    ),
    "stress-1": Budget(
        "proves the Myset buttons refuse unsaved and conflicting Mysets",
        shutter=0,
        # 4.78 min (e2e run 2 part 5) is the most of its runs (part 6, sealed, 4.76), plus 20 %
        live_view_min=6,
    ),
    "soak": Budget(
        "proves the webcam runs past the table wraps until the heat is flat",
        live_view_min=125,
    ),
    "tether": Budget(
        "proves a photo from the computer during the stream lands, and measures the pause (W13)",
        shutter=2,
        live_view_min=4,
    ),
    "photo": Budget(
        "proves a shutter press over the cable saves a JPEG and an ORF (PHOTO)",
        shutter=1,
    ),
    "photo_steps": Budget(
        "times each step of 3 photos from the computer during the stream (W13)",
        shutter=3,
        live_view_min=3,
    ),
    "stress-2": Budget(
        "proves Preset MF's mode guards and Load Looks without a look pack",
        shutter=0,
        live_view_min=5,
    ),
    "screen": Budget(
        "proves the screen goes dark and lights over USB with no session, tethered and in a webcam session",
        shutter=2,  # the computer's photo in the webcam session, the photographer's while tethering
        replugs=1,  # the cable-in restart to MTP
        live_view_min=5,
    ),
    "taps": Budget(
        "proves the touches on the mode screen load and leave the Mysets (TCH, LIST)",
        replugs=1,  # the owner's cable pull and plug-in
        live_view_min=30,  # the owner's time: the session's clock runs on while the cable is out
    ),
    "usb_update": Budget(
        "proves the firmware update over USB in MTP (MTP1-MTP3) on a lit screen (SCRUP, SCR5)",
        flashes=1,
        replugs=1,  # the update's restart
        live_view_min=3,  # run alone: the session's opening and end, around the USB screen's own time
    ),
}
