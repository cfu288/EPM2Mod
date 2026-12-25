"""The environments a check runs in: the boot lab (``emulator``) and the E-PM2 over the cable (``camera``). A check asks for
what it needs with ``env.need(...)``, and an environment without it skips the check with its reason.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from epm2mod import camprim, camrecipes, camrestore, camshell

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
REPORTS = ROOT / "build" / "test-reports" / "e2e"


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

    def close(self) -> None:
        """End the environment's link."""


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
    can = {"cam": "", "script": "the camera runs no gate tool"}

    def __init__(self, build: str, link: Any = None) -> None:
        """Open the link (or use ``link``: the self-check's fake camera), start our session, refuse another build."""
        from epm2mod import camlink, camshell, cammovie

        super().__init__(build)
        self.allow = camshell.AllowList.load(
            json.loads((ROOT / "data" / "cam" / "allow.json").read_text())
        )
        self.lock = threading.Lock()
        #: what happened and when, for the flight log
        self.marks: list[dict[str, Any]] = []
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
        #: the settings at the session's start: close() puts every difference back (SIGINT included). The file is there
        #: until then, so ``epm2mod camera restore FILE`` puts the camera back after a session that was killed
        self.start_state = self.state()
        REPORTS.mkdir(parents=True, exist_ok=True)
        if left := sorted(REPORTS.glob("camera-state-*.json")):
            print(
                f"An earlier session did not put the camera back: epm2mod camera restore {left[-1]}",
                file=sys.__stderr__,
            )
        stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
        self.state_file = REPORTS / f"camera-state-{stamp}.json"
        self.state_file.write_text(json.dumps(self.start_state))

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

    def abandon(self) -> None:
        """Give up a session whose link is lost: nothing can be put back over it. Its state file stays, and the message
        at the next session's start names it."""
        if self.flight is not None:
            self.flight.stop()
        with contextlib.suppress(Exception):
            self.link.close()
        self.link = None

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
        if self.cam.link is not link:  # the restart made a new link
            self.link = self.cam.link
            camrecipes.start_shooting(self.cam)
        return result.lines()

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
            lines = self.restore(self.start_state)
            if not any(line.startswith(camrestore.LEFT) for line in lines):
                self.state_file.unlink(missing_ok=True)
            try:
                with self.lock:
                    camrecipes.to_menu_place(self.cam, *self.menu_place)  # type: ignore[arg-type]
                lines.append(
                    f"menu place: back to tab {self.menu_place[0]}, row {self.menu_place[1]}"
                )
            except camrecipes.WalkError as error:
                lines.append(
                    f"menu place: {camrestore.LEFT} ({error}): open MENU and leave it where you want it"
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
    "emulator": EmulatorEnv,
    "camera": CameraEnv,
}
#: The environment of each level when --env is not given.
DEFAULT = {"integration": "emulator", "e2e": "camera"}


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


def settings_table(answer: str) -> dict[int, str]:
    """{info id: values} of an ``app tool getmodeinfo`` answer (``@D<id>,<current>,<stored>,...``)."""
    return {
        int(m[1]): m[2]
        for m in re.finditer(r"^@D(\d+),(-?\d+(?:,-?\d+)*)\s*$", answer, re.M)
    }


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
