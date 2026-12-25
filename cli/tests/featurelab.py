"""The boot lab for a feature check: start an image from any settings table, find menu rows by their text, press keys.

with Lab(image, state=state) as lab:
    lab.menu("Custom Menu", "Button/Dial", "Button Function", "Function", choose="Myset1")
    lab.key("CUSTOM2")
    assert lab.dial() == 53
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from types import TracebackType
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "emulator"))
import emuenv  # type: ignore[import-not-found]  # noqa: E402

from epm2mod import camlink, camrun, camscript, camshell, scriptlab  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402
from epm2mod.eventlog import load_dictionary  # noqa: E402
from epm2mod.paths import RepoPaths  # noqa: E402
from support import ROOT  # noqa: E402
from fakecam import ALLOW, device_info  # noqa: E402

#: GUI states (their high byte) with live view on: shooting, movie mode, the wait of interval shooting
LIVE_VIEW = (0x51, 0x53, 0x5B)
#: The mode screen's places (the first byte of data-model block 99).
SETUP_PLACE = 10
PLACES = {"ART": 2, "iAUTO": 3, "SCN": 4, "movie": 5, "P": 6, "A": 7, "S": 8, "M": 9}
COLUMN = range(6, 10)  # P, A, S, M: one column
#: The mode dial's state for each shooting mode.
DIALS = {"P": 1, "A": 2, "S": 3, "M": 4, "movie": 10, "SCN": 42, "iAUTO": 49, "ART": 51}
#: The states of a menu row.
GRAY, NORMAL, SELECTED = 0, 1, 2
#: page block -> (first row, row size, rows at most, offset of the state, of the text id, of the value's text id)
ROWS = {
    15: (4, 36, 8, 2, 4, 0),
    36: (76, 38, 12, 6, 10, 12),
    57: (76, 38, 12, 6, 12, 0),
}
PICKER = 38


class LabStopped(Exception):
    """The emulated camera faulted or refused a request."""


class NoRow(Exception):
    """A menu page has no such row, or the row is gray."""


class Lab:
    """One emulated camera, started and in live view. ``texts``: the English texts by id, which rows are named by."""

    def __init__(
        self,
        image: Path,
        texts: list[str] | None = None,
        start_ms: int = 3500,
        **boot: Any,
    ) -> None:
        """Start an image; ``boot`` is the lab server's boot request (state, card, rtc)."""
        env = dict(os.environ, OM_EMU_MODEL="E101", OM_EMU_DIR=emuenv.require_om_emu())
        self.process = subprocess.Popen(
            emuenv.tool_command("lab-serve.mjs"),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            env=env,
        )
        self.texts = texts or []
        self.start = {"bin": str(image), **boot}
        self.start_ms = start_ms
        self.ask("boot", **self.start)
        self.ask("run", ms=start_ms)

    def __enter__(self) -> Lab:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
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

    def restart(self, state: Path, **changes: Any) -> None:
        """Switch the camera off and on; ``changes`` replace parts of the start (a card, the clock)."""
        self.ask("off", file=str(state))
        self.start |= {"state": str(state), **changes}
        self.ask("boot", **self.start)
        self.ask("run", ms=self.start_ms)

    def key(self, names: str, after: int = 400) -> None:
        """Press and release each key of the space-separated ``names``."""
        for name in names.split():
            self.ask("key", name=name, after=after)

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
            self.key("MENU", 600)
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
            self.key("UP" if up else "DOWN")
        raise NoRow(f"no row {text}: {[self.texts[i] for i in seen]}")

    def open_menu(self, tab: str) -> None:
        """From live view, open the full menu with the cursor on a tab's rows."""
        self.live_view()
        self.key("MENU", 600)
        for _ in range(8):
            if self.ask("block", n=99)[0] == SETUP_PLACE:
                break
            self.key("RIGHT")
        else:
            raise NoRow("the mode screen has no SETUP")
        self.key("OK", 600)
        if any(state == SELECTED for _, state, _ in self.rows()):
            self.key("LEFT")
        for _ in range(8):
            b = self.ask("block", n=15)
            if self.texts[b[0] | b[1] << 8] == tab:
                break
            self.key("DOWN")
        else:
            raise NoRow(f"the menu has no tab {tab}")
        self.key("RIGHT")

    def place(self, name: str) -> None:
        """From live view, open the mode screen and move to a shooting mode's place (iAUTO's holds the Mysets)."""
        want = PLACES[name]
        self.live_view()
        self.key("MENU", 600)
        for _ in range(12):
            here = self.ask("block", n=99)[0]
            if here == want:
                return
            both = here in COLUMN and want in COLUMN
            self.key(("DOWN" if here < want else "UP") if both else "RIGHT")
        raise NoRow(f"the mode screen does not reach {name}")

    def mode(self, name: str) -> None:
        """Choose a shooting mode on the mode screen from live view."""
        self.place(name)
        self.key("OK", 900)
        if name in ("ART", "SCN"):
            self.key("OK", 900)
        self.live_view()

    def menu(self, tab: str, *rows: str, choose: str | None = None) -> None:
        """Go to a row by its texts from live view; with ``choose``, set that value and go back to live view."""
        self.open_menu(tab)
        for i, row in enumerate(rows):
            self.select(row)
            if i + 1 < len(rows) or choose is not None:
                self.key("RIGHT")
        if choose is not None:
            self.select(choose)
            self.key("OK", 600)
            self.live_view()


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


class Halfway(Exception):
    """A script stops here, as when the cable comes out."""


def run_script(link: LabLink, build: str, name: str, stop: int | None = None) -> str:
    """Run tools/release-test/NAME.src by the cable runner, to ``stop`` percent of its steps when given; '' when it ran
    as asked, else why not. Its photo checks need a real camera, so no verdict is read here.
    """
    repo = RepoPaths(ROOT)
    form = camscript.Format.load(json.loads(repo.location("script_tables").read_text()))
    source = ROOT / "tools" / "release-test" / f"{name}.src"
    test = camscript.parse(source.read_text(), form)
    words = load_dictionary(scriptlab.build_events(repo, repo.build(build)))

    def on_op(i: int) -> None:
        if stop is not None and i >= len(test.ops) * stop // 100:
            raise Halfway

    try:
        run, notes = camrun.run(link, test, form, words, wait=link.wait, on_op=on_op)
    except Halfway:
        return ""
    return "" if run.status == 0 else str(notes.stopped)


def row(value: int) -> list[int]:
    """One value in all four columns of the settings table."""
    return [value] * 4
