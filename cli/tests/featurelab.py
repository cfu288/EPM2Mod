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
import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator, Sequence
from pathlib import Path
from types import TracebackType
from typing import Any, Concatenate, ParamSpec

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "emulator"))
import emuenv  # type: ignore[import-not-found]  # noqa: E402

from epm2mod import camlink, camrun, camshell, scriptlab  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402
from epm2mod.eventlog import Dictionary, load_dictionary  # noqa: E402
from epm2mod.paths import RepoPaths  # noqa: E402
from support import ROOT  # noqa: E402
from fakecam import ALLOW, device_info  # noqa: E402

#: GUI states (their high byte) with live view on: shooting, movie mode, the wait of interval shooting
LIVE_VIEW = (0x51, 0x53, 0x5B)
#: The mode screen's places (the first byte of data-model block 99).
SETUP_PLACE = 10
PLACES = {"ART": 2, "iAUTO": 3, "SCN": 4, "movie": 5, "P": 6, "A": 7, "S": 8, "M": 9}
COLUMN = range(6, 10)  # P, A, S, M: one column
RING = 6  # the columns of the mode screen, which RIGHT and LEFT go around: ART, iAUTO, SCN, movie, P to M, SETUP
#: The mode dial's state for each shooting mode.
DIALS = {"P": 1, "A": 2, "S": 3, "M": 4, "movie": 10, "SCN": 42, "iAUTO": 49, "ART": 51}
#: The states of a menu row.
P = ParamSpec("P")
GRAY, NORMAL, SELECTED = 0, 1, 2
#: page block -> (first row, row size, rows at most, offset of the state, of the text id, of the value's text id)
ROWS = {
    15: (4, 36, 8, 2, 4, 0),
    36: (76, 38, 12, 6, 10, 12),
    57: (76, 38, 12, 6, 12, 0),
}
PICKER = 38
MODE_SCREEN = 99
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


class NoRow(Exception):
    """A menu page has no such row, or the row is gray."""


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


class Lab:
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

    def live_view(self) -> None:
        """Press MENU until live view shows. In ART and SCN the camera starts on its list, which MENU leaves."""
        for _ in range(8):
            if self.ask("gui") >> 8 in LIVE_VIEW:
                return
            self.press("MENU")
        raise LabStopped(f"no live view: GUI state 0x{self.ask('gui'):04X}")

    def rows(self) -> list[tuple[int, int, int]]:
        """The rows of the menu page: (text id, state, text id of the value beside it)."""
        block, b = self.ask("page")
        if block == PICKER:
            return [(b[2] | b[3] << 8, SELECTED, 0)]
        first, size, most, state, text, value = ROWS[block]
        most = b[2] if block == 15 else most
        found = []
        for at in range(first, first + most * size, size):
            if at + size > len(b):
                break
            word = [b[at + o] | b[at + o + 1] << 8 for o in (text, value)]
            if word[0]:
                found.append((word[0], b[at + state], word[1] if value else 0))
        return found

    def select(self, text: str) -> None:
        """Put the cursor on the row, or the picker on the value, whose English text is ``text``."""
        ids = {i for i, t in enumerate(self.texts) if t == text}
        assert ids, f"no text {text!r} in the firmware"
        seen: list[int] = []
        for _ in range(90):
            rows = self.rows()
            here = next((r[0] for r in rows if r[1] == SELECTED), 0)
            if here in ids:
                return
            if any(r[0] in ids and r[1] == GRAY for r in rows):
                raise NoRow(f"{text} is gray")
            if here in seen[:1] and len(seen) > 1:
                break
            seen.append(here)
            below = (
                [r[0] for r in rows[[r[1] for r in rows].index(SELECTED) :]]
                if here
                else []
            )
            listed = [r[0] for r in rows]
            up = ids & set(listed) and not ids & set(below)
            self.press("UP" if up else "DOWN")
        raise NoRow(f"no row {text}: {[self.texts[i] for i in seen]}")

    def open_menu(self, tab: str) -> None:
        """From live view, open the full menu with the cursor on a tab's rows."""
        self.live_view()
        self.press("MENU", opens=[MODE_SCREEN])
        for _ in range(8):
            here = self.ask("block", n=MODE_SCREEN)[0]
            if here == SETUP_PLACE:
                break
            self.press(_toward(here, SETUP_PLACE))
        else:
            raise NoRow("the mode screen has no SETUP")
        self.press("OK", opens=[15])
        if any(state == SELECTED for _, state, _ in self.rows()):
            self.press("LEFT")
        for _ in range(8):
            b = self.ask("block", n=15)
            if self.texts[b[0] | b[1] << 8] == tab:
                break
            self.press("DOWN")
        else:
            raise NoRow(f"the menu has no tab {tab}")
        self.press("RIGHT")

    def place(self, name: str) -> None:
        """From live view, open the mode screen and move to a shooting mode's place (iAUTO's holds the Mysets)."""
        want = PLACES[name]
        self.live_view()
        self.press("MENU", opens=[MODE_SCREEN])
        for _ in range(12):
            here = self.ask("block", n=MODE_SCREEN)[0]
            if here == want:
                return
            if here in COLUMN and want in COLUMN:
                self.press("DOWN" if here < want else "UP")
            else:
                self.press(_toward(here, want))
        raise NoRow(f"the mode screen does not reach {name}")

    def mode(self, name: str) -> None:
        """Choose a shooting mode on the mode screen from live view."""
        self.place(name)
        self.press("OK")
        if name in ("ART", "SCN"):
            self.press("OK")
        self.live_view()

    def menu(self, tab: str, *rows: str, choose: str | None = None) -> None:
        """Go to a row by its texts from live view; with ``choose``, set that value and go back to live view."""
        self.open_menu(tab)
        for i, row in enumerate(rows):
            self.select(row)
            if i + 1 < len(rows) or choose is not None:
                self.press("RIGHT", opens=[*ROWS, PICKER])
        if choose is not None:
            self.select(choose)
            self.press("OK")
            self.live_view()


def _column(place: int) -> int:
    """The column of a place of the mode screen, from the left."""
    return {SETUP_PLACE: 5}.get(place, min(place, COLUMN.start) - 2)


def _toward(here: int, want: int) -> str:
    """The arrow of the shorter way from one place of the mode screen to another."""
    right = (_column(want) - _column(here)) % RING
    return "RIGHT" if 2 * right <= RING else "LEFT"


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
    the emulator. The lab has no USB, card list or lens, so ``read`` answers only the serial.
    """

    def __init__(self, lab: Lab, scratch: Path, serial: str = "LAB000001") -> None:
        self.lab, self.scratch, self.serial = lab, scratch, serial
        self.guard = camshell.Guard(ALLOW, may_grab=True)
        self.sent: list[str] = []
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
            self.lab.ask("flash", file=str(self.scratch / "reboot.json"))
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
        """The camera's DeviceInfo; no other operation."""
        assert code == 0x1001, hex(code)
        return camlink.OK, device_info(self.serial)

    def live(self, parameter: int) -> int:
        """The lab's session is always open."""
        return camlink.OK

    def events(self) -> bytes:
        """The lab lists no files."""
        return b""

    def close(self) -> None:
        """Nothing to give back."""


def event_words(build: str) -> Dictionary:
    """The Debug Log's dictionary of a build."""
    repo = RepoPaths(ROOT)
    return load_dictionary(scriptlab.build_events(repo, repo.build(build)))


def row(value: int) -> list[int]:
    """One value in all four columns of the settings table."""
    return [value] * 4
