"""The feature checks' camera (featurelab.Lab) on a real E-PM2 over the cable: the same menus, keys and reads.

``CameraLab`` answers the requests of ``Lab`` through a ``camlink.Transport``, so a camera case uses the helpers of the
emulator cases (``menu``, ``mode``, ``key``, ``holds``). A menu row is found by its text id in the menu's own data, and
no step waits a guessed time: ``press`` waits until the screen or the menu's data change, and then until they stay the same
for two reads. A check waits for a key's other effects (``until``, ``eventually``).
``featurelab.LabLink`` puts the same code on the firmware in the emulator, where the cases are rehearsed.
"""

from __future__ import annotations

import json
import struct
import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from featurelab import MODE_SCREEN, PICKER, ROWS, SELECTED, Lab, LabStopped, NoRow

from epm2mod import cammovie, camprim, camrecipes, camrestore, camrun
from epm2mod.camlink import Transport

#: The menu's data model (lab-serve.mjs MODEL) and the uncached view that peek reads.
MODEL, UNCACHED = 0x602B5EB8, 0x40000000
KEYS = {
    "OK": camprim.Key.OK,
    "UP": camprim.Key.UP,
    "DOWN": camprim.Key.DOWN,
    "LEFT": camprim.Key.LEFT,
    "RIGHT": camprim.Key.RIGHT,
    "MENU": camprim.Key.MENU,
    "INFO": camprim.Key.INFO,
    "CUSTOM2": camprim.Key.FN,
    "CUSTOM1": camprim.Key.MOVIE,
}
#: The data blocks a menu page can show, the one opened last first.
PAGES = (PICKER, 57, 36, 15)
#: How long a key is held; the least time after it, two reads apart, and the most until the camera is still (s).
HOLD, QUICK, STILL = 0.12, 0.3, 10.0
#: The longest that ``press`` waits for the first change of the screen (s). A key can change nothing there, as Fn does.
CHANGE = 2.0
#: Before a press of Fn, the card is free for this long; the longest wait for that (s). The flags of ``card_flags`` rise only
#: after the shutter: camera, probe 087, both were 0 with the GUI at 0x5101 when Fn went down, and Fn was refused.
FREE_FOR, CARD_FREE = 1.0, 30.0
#: The function of the movie button (setting 48), and its first value that is a Myset.
MOVIE_FUNCTION, MYSET1 = 48, 2263
#: The tag of the settings in use, which Reset/Myset copies into a Myset.
WORK = 0x8B64
#: 1 while a computer copies or deletes a file, and a short time after (stock 1.6, 0x7E974A85).
USB_FILE = 0x602B1FA8
#: The firmware's media object: word 0x78 of it leads to its state, whose word 0x20 is 1 while a photo is written
#: (stock 1.6, 0x7E97A35E).
MEDIA = 0x602B1FF0
#: The ids of the English menu texts that the camera cases name (tests/integration/test_camera_cases.py compares them
#: with the firmware's).
TEXT_IDS: dict[str, list[int]] = json.loads(
    (Path(__file__).with_name("settings") / "text-ids.json").read_text()
)


def _english() -> list[str]:
    """The list of texts by id that ``Lab`` names rows by, with only the texts of ``TEXT_IDS``."""
    texts = [""] * (1 + max(i for ids in TEXT_IDS.values() for i in ids))
    for text, ids in TEXT_IDS.items():
        for i in ids:
            texts[i] = text
    return texts


def card_flags(lab: Lab) -> dict[str, int]:
    """What uses the card -> the address of the flag that is 1 meanwhile. With one of them 1, stock starts none of the button
    functions Myset1 to Myset4, one-touch WB, flash/drive and Live Guide, and the press is lost (its check 0x7ECD1D04;
    emulator; Myset1 on the camera, probe 087)."""

    def word(at: int) -> int:
        return int.from_bytes(bytes(lab.ask("peek", at=at, n=4)), "little")

    flags = {"a file command over USB": USB_FILE}
    if (media := word(MEDIA)) and (state := word(media + 0x78)):
        flags["a photo"] = state + 0x20
    return flags


class CameraLab(Lab):
    """A camera on ``link``, in live view with our session open."""

    def __init__(
        self,
        link: Transport,
        wait: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Use the open link; ``wait`` and ``clock`` are the camera's time (the emulator's in a rehearsal)."""
        self.link, self.wait, self.clock = link, wait, clock
        self.texts = _english()
        self.measured: list[str] = []
        self.shown = 15
        self.replaced_all = False  #: this case may change any setting: see ``mode``

    def __exit__(self, *_: object) -> None:
        """The link is its owner's."""

    def log_link(self) -> Transport:
        """The camera's own link."""
        return self.link

    def peek(self, at: int, n: int) -> bytes:
        """RAM at a cached address, through the uncached view; an odd start is read from the even one before it."""
        odd = at & 1
        at += UNCACHED if at < 0x80000000 else 0
        return camprim.peek(self.link, at - odd, n + odd)[odd:]

    def word(self, at: int) -> int:
        """One 32-bit word."""
        return int.from_bytes(self.peek(at, 4), "little")

    def block(self, n: int) -> list[int]:
        """The bytes of a block of the menu's data model; empty when it has none."""
        table = self.word(self.word(MODEL) + 8)
        entry = self.peek(table + 16 * n + 8, 8)
        at, size = (int.from_bytes(entry[i : i + 4], "little") for i in (0, 4))
        return list(self.peek(at, size)) if at and 0 < size <= 4096 else []

    def ask(self, op: str, **args: Any) -> Any:
        """The requests of lab-serve.mjs that a camera can answer."""
        if op == "gui":
            return camprim.gui_state(self.link)
        if op == "block":
            return self.block(args["n"])
        if op == "page":
            return self.shown, self.block(self.shown)
        if op == "peek":
            return list(self.peek(args["at"], args["n"]))
        if op == "get":
            return camprim.get_setting(self.link, args["id"], stored=False)
        if op == "dial":
            return self.dial()
        if op == "put":
            for info, value in args["values"].items():
                stored = int(info) <= camrestore.LAST_STORED
                if int(info) in camrestore.FLAGS:
                    self.granted([f"app Set_CameraInfo {info} {value}"])
                    continue
                for column in (False, True)[: 1 + stored]:
                    camprim.set_setting(self.link, int(info), value, column)
            if (
                MOVIE_FUNCTION in args["values"]
                and camprim.gui_state(self.link) in cammovie.RECORD_STATES
            ):
                # The camera asks which button records when live view opens. Without this, a press on Myset1 also starts
                # a movie (camera task 104, probes B and G). After the menu it asks by itself (probe H).
                camprim.live(self.link, 1)
                self.wait(cammovie.REARM)
            return None
        if op == "tag":
            at, size = self.data(args["tag"])
            return int.from_bytes(self.peek(at, size), "little")
        if op == "myset":
            return self.save_myset(args["n"], args["values"])
        if op == "lens":
            return None  # the camera has a real one
        if op == "run":
            return self.wait(args["ms"] / 1000)
        raise LabStopped(f"{op}: only the emulator can do this")

    def mode(self, name: str) -> None:
        """As ``Lab.mode``. iAUTO, ART, SCN and movie mode bring settings of their own, as a Myset does."""
        self.replaced_all |= name not in ("P", "A", "S", "M")
        super().mode(name)

    def granted(self, lines: list[str]) -> None:
        """Send lines that only save a Myset, past the allow-list. The case's restore writes the old values back."""
        self.link.guard.granted = frozenset(lines)
        try:
            for line in lines:
                camprim.shell(self.link, line)
        finally:
            self.link.guard.granted = frozenset()

    def data(self, tag: int) -> tuple[int, int]:
        """Where the values of a tag of the settings store are, and the size of one."""
        entry = self.peek(camrestore.TAGS + 8 * (tag >> 4), 8)
        assert int.from_bytes(entry[:2], "little") == tag, f"no tag {tag:04X}"
        return int.from_bytes(entry[4:], "little"), (
            4 if tag & 4 else 2 if tag & 2 else 1
        )

    def save_myset(self, n: int, values: Mapping[int, int]) -> None:
        """Save Myset n as lab-serve.mjs ``myset`` does: the settings now with ``values`` over them. Only what differs is
        written, and the flags that say it is saved come last."""
        self.replaced_all = True
        size = 2 * (camrestore.LAST_STORED + 1)

        def read(at: int) -> list[int]:
            """One block of values."""
            return list(struct.unpack(f"<{size}I", self.peek(at, 4 * size)))

        want, start = read(self.data(WORK)[0]), self.data(camrestore.MYSETS)[0]
        for info, value in {**values, 57: 0}.items():
            want[info] = value & 0xFFFFFFFF
        for bank in (n, n + 4):
            if bank > 4:
                want[109] = 0
            have = read(start + 4 * size * bank)
            lines = [
                f"prm setval {size * bank + i:04x}{camrestore.MYSETS:04x} {new:x}"
                for i, (old, new) in enumerate(zip(have, want))
                if old != new
            ]
            self.granted(lines)
            assert read(start + 4 * size * bank) == want, f"Myset{n} was not written"
        self.ask("put", values={999 + n: 1, 1003 + n: 1})

    def table(self) -> dict[int, list[int]]:
        """Every setting, as ``Lab.table``."""
        answer = camprim.app_tool_getmodeinfo(self.link)
        rows = [x[2:].split(",") for x in answer.split() if x.startswith("@D")]
        return {int(r[0]): [int(v) for v in r[1:5]] for r in rows}

    def dial(self) -> int:
        """The mode dial's state."""
        answer = camprim.prm_getval_dial(self.link)
        return int(answer.split("=")[-1].split("(")[0], 16)

    def screen(self) -> tuple[Any, ...]:
        """What tells one screen from another: the GUI state, the menu's data, the mode screen's place."""
        gui = camprim.gui_state(self.link)
        if gui != camrecipes.MENU_STATE:
            return (gui,)
        # only the first byte of the mode screen: another one changes before the cursor moves (emulator, 2026-12-29)
        place = tuple(self.block(MODE_SCREEN)[:1])
        return (gui, *(tuple(self.block(n)) for n in PAGES), place)

    def card_free(self) -> None:
        """Wait until the last photo is saved and no computer uses the card: for ``FREE_FOR`` s the GUI shows no shot under
        way (``camrun.recording``) and each of ``card_flags`` is 0.

        Raises:
            LabStopped: it is still in use after ``CARD_FREE`` s.
        """
        start = since = self.clock()
        while self.clock() - since < FREE_FOR:
            self.wait(QUICK)
            using = [why for why, at in card_flags(self).items() if self.word(at)]
            if not using and camrun.recording(self.link):
                using = ["a shot"]
            if using:
                since = self.clock()
                if since - start >= CARD_FREE:
                    raise LabStopped(
                        f"Fn not pressed: {' and '.join(using)} used the card for {CARD_FREE:.0f} s"
                    )

    def key(self, names: str, after: int = 400) -> None:
        """Press and release each key, wait for ``after`` ms, and then until the camera shows the same screen twice."""
        for name in names.split():
            self._key(name, lambda _: self.wait(max(QUICK, after / 1000)))

    def press(self, names: str, opens: Iterable[int] = ()) -> None:
        """As ``key``, but wait until the screen changes (``CHANGE`` s at most): two reads alike can also mean that the camera
        has not acted on the key yet (camera task 105)."""
        for name in names.split():
            self._key(name, self._changed)

    def _changed(self, before: tuple[Any, ...]) -> None:
        """Wait until the screen is another one than ``before``."""
        self.wait(QUICK)
        self.until(lambda: self.screen() != before, CHANGE)

    def _key(self, name: str, acted: Callable[[tuple[Any, ...]], None]) -> None:
        """Press and release a key, wait with ``acted``, which gets the screen from before, and then until the camera shows the
        same screen twice (``STILL`` s at most). Fn, and the movie button with a Myset on it, wait for the card first
        (``card_free``).
        """
        if name == "CUSTOM2" or (
            name == "CUSTOM1" and self.ask("get", id=MOVIE_FUNCTION) >= MYSET1
        ):
            self.card_free()
        before = self.screen()
        for level in (0, 1):
            if name == "PLAY":  # its own entry of the allow-list
                camprim.ui_key_playback(self.link, level)
            else:
                camprim.ui_key(self.link, KEYS[name], level)
            self.wait(HOLD if level == 0 else 0)
        acted(before)
        start, last = self.clock(), self.screen()
        while self.clock() - start < STILL:
            self.wait(QUICK)
            now = self.screen()
            if now == last:
                break
            last = now
        if len(before) == len(last) > 1:
            self.shown = next(
                (p for i, p in enumerate(PAGES, 1) if before[i] != last[i]),
                self.shown,
            )

    def select(self, text: str) -> None:
        """As ``Lab.select``. A page whose data are as they were when it last showed gives no sign that it opened, so the
        page that lists the text is taken."""
        ids = {i for i, t in enumerate(self.texts) if t == text}
        assert ids, f"{text!r} is not in tests/settings/text-ids.json"
        for page in PAGES:
            b = self.block(page)
            if page == PICKER:
                listed = {b[2] | b[3] << 8} if len(b) > 3 else set()
            else:
                first, size, most, _, at, _ = ROWS[page]
                listed = {
                    b[i + at] | b[i + at + 1] << 8
                    for i in range(
                        first, min(first + most * size, len(b) - at - 1), size
                    )
                }
            if ids & listed:
                self.shown = page
                break
        # a page can list its rows before it marks one: without this, DOWN went to an empty page (camera task 105)
        self.until(lambda: any(state == SELECTED for _, state, _ in self.rows()), 3.0)
        super().select(text)

    def restart(
        self, state: Path, ready: Any = None, settled: bool = False, **changes: Any
    ) -> None:
        """No camera case switches the camera off."""
        raise LabStopped("restart: only the emulator can do this")

    def until(self, done: Callable[[], bool], timeout: float = 8.0) -> bool:
        """Wait until ``done`` holds; False after ``timeout`` s."""
        start = self.clock()
        while not done():
            if self.clock() - start >= timeout:
                return False
            self.wait(QUICK)
        return True


__all__ = ["CameraLab", "NoRow", "TEXT_IDS", "card_flags"]
