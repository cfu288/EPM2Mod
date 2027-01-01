"""The boot lab for a feature check: start an image from any settings table, find menu rows by their text, press keys.

with Lab(image, state=state) as lab:
    lab.menu("Custom Menu", "Button/Dial", "Button Function", "Function", choose="Myset1")
    lab.key("CUSTOM2")
    assert lab.dial() == 53
"""

from __future__ import annotations

import contextlib
import functools
import json
import os
import struct
import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from types import TracebackType
from typing import Any, Concatenate, ParamSpec

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "emulator"))
import emuenv  # type: ignore[import-not-found]  # noqa: E402

from epm2mod import camlink, camprim, camrun, camshell, scriptlab  # noqa: E402
from epm2mod.cammenu import Menu  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402
from epm2mod.eventlog import Dictionary, load_dictionary  # noqa: E402
from epm2mod.paths import RepoPaths  # noqa: E402
from support import ROOT  # noqa: E402
from fakecam import ALLOW, STORAGE, device_info, object_info  # noqa: E402

P = ParamSpec("P")
ARROWS = ("UP", "DOWN", "LEFT", "RIGHT")
#: ``Lab.press`` holds a key for ``HOLD`` ms: the firmware reads the keys every 10 ms. The GUI has handled the key when it does
#: nothing for this long (ms). On 5000 presses its pauses within one key were at most 30 after an arrow and 138 after another
#: key (webcam-18, 2026-12-27). What the GUI does later, 380 ms and more after the press, is on a timer.
HOLD, QUIET_ARROW, QUIET = 60, 50, 150
#: The longest that ``Lab.press`` waits for that (ms).
MOST = 1500
#: The same after the start, whose last change of a setting is at 400 ms.
QUIET_START = 300


class LabStopped(Exception):
    """The emulated camera faulted or refused a request."""


def serve() -> subprocess.Popen[str]:
    """Start a lab server (emulator/boot/lab-serve.mjs)."""
    env = dict(os.environ, OM_EMU_MODEL="E101", OM_EMU_DIR=emuenv.require_om_emu())
    return subprocess.Popen(
        emuenv.tool_command("lab-serve.mjs"),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env=env,
    )


class Lab(Menu):
    """One emulated camera, started and in live view. ``texts``: the English texts by id, which rows are named by."""

    #: The build's Debug Log dictionary (``event_words``), for ``expect_event``.
    words: Dictionary | None = None

    def __init__(
        self,
        image: Path,
        texts: list[str] | None = None,
        start_ms: int = 3500,
        server: subprocess.Popen[str] | None = None,
        settled: bool = False,
        **boot: Any,
    ) -> None:
        """Start an image; ``boot`` is the lab server's boot request (state, card, rtc). ``server``: a running lab server
        (``serve``), which the caller ends; else the lab has its own. ``settled``: go on when the GUI is up and quiet, and
        not only after ``start_ms``."""
        self.own = server is None
        self.process = server or serve()
        self.texts = texts or []
        #: what a check read and judged, for its report and for the comparison with the last release
        self.measured: list[str] = []
        self.start = {"bin": str(image), **boot}
        self.start_ms = start_ms
        self.ask("fresh")
        self.ask("boot", **self.start)
        self.started(settled)

    def __enter__(self) -> Lab:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        if self.own:
            self.process.kill()
            self.process.communicate()

    def ask(self, op: str, **args: Any) -> Any:
        """Send one request of emulator/boot/lab-serve.mjs and return its answer."""
        assert self.process.stdin and self.process.stdout
        self.process.stdin.write(json.dumps({"op": op, **args}) + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise LabStopped(f"{op}: the emulator ended")
        answer = json.loads(line)
        if "error" in answer:
            raise LabStopped(f"{op}: {answer['error']}")
        return answer["ok"]

    def gui(self) -> int:
        """The GUI state."""
        return int(self.ask("gui"))

    def block(self, n: int) -> list[int]:
        """The bytes of a block of the menu's data."""
        return list(self.ask("block", n=n))

    def page(self) -> tuple[int, list[int]]:
        """The block of the menu page that shows, and its bytes."""
        block, data = self.ask("page")
        return int(block), list(data)

    def peek(self, at: int, n: int) -> bytes:
        """The camera's memory."""
        return bytes(self.ask("peek", at=at, n=n))

    def save_myset(self, n: int, values: Mapping[int, int]) -> None:
        """Save Myset n: the settings now with ``values`` over them."""
        self.ask("myset", n=n, values=dict(values))

    def saw(self, what: str, value: object) -> None:
        """Keep a value that a check judged (``measured``)."""
        self.measured.append(f"{what}: {value}")

    def started(self, settled: bool = False) -> None:
        """Let a camera that was just switched on start."""
        if settled:
            self.ask("settle", ms=self.start_ms, quiet=QUIET_START)
        else:
            self.ask("run", ms=self.start_ms)

    def restart(
        self,
        state: Path,
        ready: Callable[[], Any] | None = None,
        settled: bool = False,
        **changes: Any,
    ) -> None:
        """Switch the camera off and on; ``changes`` replace parts of the start (a card, the clock), and ``ready`` sets up
        the new start before it runs (a lens). ``settled``: as for a new lab. Leave it out for a check that nothing happens
        after the start."""
        self.ask("off", file=str(state))
        self.start |= {"state": str(state), **changes}
        self.ask("boot", **self.start)
        if ready:
            ready()
        self.started(settled)

    def flash_state(self, state: Path) -> None:
        """Write to ``state`` what a start finds after a restart with no power-off."""
        self.ask("flash", file=str(state))

    def until(self, done: Callable[[], bool], timeout: float = 3.0) -> bool:
        """Let the camera run until ``done`` holds; False after ``timeout`` s of its time."""
        for _ in range(round(timeout / 0.2)):
            if done():
                return True
            self.ask("run", ms=200)
        return done()

    def log_link(self) -> camlink.Transport:
        """The link that the Debug Log's rings are read over."""
        return LabLink(self, Path())

    @contextlib.contextmanager
    def expect_event(self, event: str, **fields: object) -> Iterator[None]:
        """Do the block, then wait until the firmware has written a Debug Log record of ``event`` with these ``fields``.
        Use it when the screen shows no effect, such as for a key that the firmware refuses::

            with lab.expect_event("myset_press", outcome="refused_never_saved"):
                lab.key("CUSTOM2", 0)
        """
        assert self.words, "this lab has no log dictionary (Lab.words)"
        rings = camrun.Rings(self.log_link(), self.words)
        yield
        seen: list[dict[str, Any]] = []

        def came() -> bool:
            for args in (r["args"] for r in rings.poll() if r["event"] == event):
                parts = [a for a in args.values() if isinstance(a, dict)]
                record = functools.reduce(dict.__or__, parts, args)
                seen.append({k: record.get(k) for k in fields})
            return fields in seen

        found = self.until(came)
        assert found, f"no {event} record with {fields}, only {seen}"

    def key(self, names: str, after: int = 400) -> None:
        """Press and release each key of the space-separated ``names``, and wait for ``after`` ms. A check that a key does
        nothing needs this wait, unless the firmware logs the refusal (``expect_event``).
        """
        for name in names.split():
            self.ask("key", name=name, after=after)

    def press(self, names: str, opens: Iterable[int] = ()) -> None:
        """As ``key``, but go on as soon as the GUI has handled each key: for a key whose effect the next step sees or waits
        for (``until``, ``eventually``). It takes no time to wait, because a guessed one is too short on a slow camera.
        ``opens``: the page blocks of which the key opens one. The GUI can pause before it does, so wait for it too.
        """
        for name in names.split():
            quiet = QUIET_ARROW if name in ARROWS else QUIET
            ask = {"hold": HOLD, "after": MOST, "quiet": quiet, "opens": [*opens]}
            self.ask("key", name=name, **ask)

    def table(self) -> dict[int, list[int]]:
        """Every setting: id -> current, stored, bank 0 and bank 1 value."""
        return {int(k): v for k, v in self.ask("table").items()}

    def dial(self) -> int:
        """The mode dial's state: 1-4 P, A, S, M, 49 iAUTO, 51 ART, 10 movie, 53-56 Myset1-4."""
        return int(self.ask("dial"))


def eventually(
    check: Callable[Concatenate[Lab, P], None],
) -> Callable[Concatenate[Lab, P], None]:
    """Make a check of a key's effect try again until it passes, as long as ``Lab.until`` waits: how soon the camera acts on
    a key differs. The last try's failure is the check's. Not for a check that nothing happens, which passes too soon.
    """

    @functools.wraps(check)
    def tries(lab: Lab, /, *args: P.args, **kwargs: P.kwargs) -> None:
        seen = len(lab.measured)

        def passes() -> bool:
            del lab.measured[seen:]
            try:
                check(lab, *args, **kwargs)
            except AssertionError:
                return False
            return True

        if not lab.until(passes):
            del lab.measured[seen:]
            check(lab, *args, **kwargs)

    return tries


class LabLink:
    """A ``camlink.Transport`` to a lab: the camera layers' shell lines, memory reads and restarts reach the firmware in
    the emulator. The lab has no USB: ``read`` answers the serial, and the names of the files that the firmware has on its
    card, without their sizes.
    """

    def __init__(self, lab: Lab, scratch: Path, serial: str = "LAB000001") -> None:
        self.lab, self.scratch, self.serial = lab, scratch, serial
        self.guard = camshell.Guard(ALLOW, may_grab=True)
        self.sent: list[str] = []
        self.names: list[str] = (
            []
        )  #: the files on the lab's card in the order that the list got them
        #: raise a link error at this many lines from now (a cable pulled halfway); None: never
        self.fail_after: int | None = None

    def wait(self, seconds: float) -> None:
        """Let the camera run for ``seconds`` of its own time."""
        self.lab.ask("run", ms=round(1000 * seconds))

    def shell(self, line: str) -> str:
        """Send a line to the firmware's own shell. ``file reboot`` starts the camera again from its flash."""
        if self.fail_after is not None:
            self.fail_after -= 1
            if self.fail_after < 0:
                raise UnavailableError("the cable is out")
        self.sent.append(line)
        if line == "file reboot":
            self.lab.flash_state(self.scratch / "reboot.json")
            self.lab.start["state"] = str(self.scratch / "reboot.json")
            self.lab.ask("boot", **self.lab.start)
            self.lab.ask("run", ms=self.lab.start_ms)
            raise UnavailableError("the camera left USB")
        return str(self.lab.ask("shell", line=line))

    def peek(self, address: int, length: int) -> bytes:
        """Memory, at the cached address of the uncached view."""
        at = address - 0x40000000 if 0xA0000000 <= address < 0xB0000000 else address
        return bytes(self.lab.ask("peek", at=at, n=length))

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        """The camera's DeviceInfo, its list of files, which is always fresh, and the delete of a file."""
        if code == 0x1001:
            return camlink.OK, device_info(self.serial)
        if code == 0x1008:
            return camlink.OK, object_info(self.names[params[0] - 1], 0)
        files = {
            f.rpartition("/")[2]: f for f in self.lab.ask("files") if "/DCIM/" in f
        }
        if code == camprim.DELETE_OBJECT:  # the firmware's own file functions remove it
            folder, _, name = files[self.names[params[0] - 1]].rpartition("/")
            for line in (f"file cd {folder}", f"file rm {name}"):
                assert "status = 0x0000" in self.lab.ask("shell", line=line), line
            self.wait(0.5)
            self.names[params[0] - 1] = ""
            return camlink.OK, b""
        assert code in (camlink.OBJSYNC, 0x1004, 0x1007), hex(code)
        if code == 0x1004:
            return camlink.OK, struct.pack("<II", 1, STORAGE)
        # a file of the root is in no camera's list
        self.names += sorted(files.keys() - {*self.names})
        there = [n for n, name in enumerate(self.names, 1) if name]
        return camlink.OK, (
            struct.pack(f"<{len(there) + 1}I", len(there), *there)
            if code == 0x1007
            else b""
        )

    def live(self, parameter: int) -> int:
        """The lab's session is always open."""
        return camlink.OK

    def events(self) -> bytes:
        """The lab lists no files."""
        return b""

    def new_session(self) -> None:
        """The lab has no USB session."""

    def close(self) -> None:
        """Nothing to give back."""


def event_words(build: str) -> Dictionary:
    """The Debug Log's dictionary of a build."""
    repo = RepoPaths(ROOT)
    return load_dictionary(scriptlab.build_events(repo, repo.build(build)))


def row(value: int) -> list[int]:
    """One value in all four columns of the settings table."""
    return [value] * 4
