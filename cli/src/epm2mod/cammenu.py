"""The camera's screens, by their names: a menu row, a shooting mode, live view.

``Menu`` holds the way through the screens, which goes by what the camera shows and not by a fixed list of keys.
``camera.Camera`` is a ``Menu`` over the cable, and the tests have one in the emulator.
"""

from __future__ import annotations

from collections.abc import Iterable

from .camrecipes import NotInLiveView
from .errors import Epm2ModError

#: GUI states (their high byte) with live view on: shooting, movie mode, the wait of interval shooting
LIVE_VIEW = (0x51, 0x53, 0x5B)
#: The mode screen's places (the first byte of data-model block 99). Keywords here and in ``DIALS``: ``codedeps`` takes the
#: string "movie" for a call of ``Camera.movie``, so each change of the movie code would make every camera case due.
SETUP_PLACE = 10
PLACES = dict(ART=2, iAUTO=3, SCN=4, movie=5, P=6, A=7, S=8, M=9)
COLUMN = range(6, 10)  # P, A, S, M: one column
RING = 6  # the columns of the mode screen, which RIGHT and LEFT go around: ART, iAUTO, SCN, movie, P to M, SETUP
#: The mode dial's state for each shooting mode.
DIALS = dict(P=1, A=2, S=3, M=4, movie=10, SCN=42, iAUTO=49, ART=51)
#: The states of a menu row.
GRAY, NORMAL, SELECTED = 0, 1, 2
#: page block -> (first row, row size, rows at most, offset of the state, of the text id, of the value's text id)
ROWS = {
    15: (4, 36, 8, 2, 4, 0),
    36: (76, 38, 12, 6, 10, 12),
    57: (76, 38, 12, 6, 12, 0),
}
PICKER = 38
MODE_SCREEN = 99
#: The Myset that the mode screen offers in the place of iAUTO: this byte less 15.
OFFERED = 0x7F00E0DC
#: The ids of the English menu texts that ``Camera`` finds rows by. To reach another row, add its text here;
#: a test compares the ids with the firmware's.
TEXT_IDS: dict[str, list[int]] = {
    "Reset/Myset": [225],
    "Myset1": [357, 604],
    "Myset2": [358, 605],
    "Myset Cycle": [1487],
    "Set": [610, 672, 1804, 1805, 1806, 1807],
    "Reset": [223, 581, 669, 951],
    "Shooting Menu 1": [737],
    "Shooting Menu 2": [494],
    "Bracketing": [76],
    "ART BKT": [710, 1699],
    "On": [198, 920],
    "Off": [191, 329, 907, 1371, 1495, 1621],
    "Time Lapse Settings": [1357],
    "Image Stabilizer": [147],
    "Level Gauge": [866],
    "LV-Info": [339, 1646],
    "Lowest S/S Setting": [1503],
    "Spot Metering": [1494],
    "Spot": [171],
    "@A024@/Info Settings": [149],
    "Disp/@A006@/PC": [108],
    "Exp/@A019@/ISO": [127],
    "Custom Menu": [527],
    "@A008@ Utility": [81],
    "Baking Message": [1813],
    "Button/Dial": [79],
    "Button Function": [96],
    "@A01E@Function": [1086],
    "Preset MF": [1354],
}


def texts_by_id() -> list[str]:
    """Return ``TEXT_IDS`` as ``Menu.texts``: the text of each id, "" for an id that it does not have."""
    texts = [""] * (1 + max(i for ids in TEXT_IDS.values() for i in ids))
    for text, ids in TEXT_IDS.items():
        for i in ids:
            texts[i] = text
    return texts


class NoRow(Epm2ModError):
    """A menu page has no such row, or the row is gray."""


class Menu:
    """The way through the camera's screens. A subclass reads the camera (``gui``, ``block``, ``page``, ``peek``) and
    presses keys (``press``)."""

    #: The English menu texts by id, which rows are named by.
    texts: list[str]

    def gui(self) -> int:
        """Return the GUI state integer indicating which screen shows."""
        raise NotImplementedError

    def block(self, n: int) -> list[int]:
        """Return the bytes of menu data block ``n``, or an empty list when it has none."""
        raise NotImplementedError

    def page(self) -> tuple[int, list[int]]:
        """Return a tuple of the block number and bytes for the menu page that shows."""
        raise NotImplementedError

    def peek(self, at: int, n: int) -> bytes:
        """Return ``n`` bytes from the camera's memory starting at address ``at``."""
        raise NotImplementedError

    def press(self, names: str, opens: Iterable[int] = ()) -> None:
        """Press the space-separated keys in ``names`` and wait until the camera has handled each.

        ``opens`` lists the data blocks of the menu page that a key can open. The emulator waits for one of them.
        """
        raise NotImplementedError

    def live_view(self) -> None:
        """Press MENU up to 8 times until live view shows.

        In ART and SCN, the camera starts on its list, which MENU leaves.

        Raises:
            NotInLiveView: live view does not show after 8 presses of MENU.
        """
        for _ in range(8):
            if self.gui() >> 8 in LIVE_VIEW:
                return
            self.press("MENU")
        raise NotInLiveView(
            "no live view after 8 presses of MENU",
            {"GUI state": self.gui()},
            "close the menu or the playback screen on the camera, then try again",
        )

    def rows(self) -> list[tuple[int, int, int]]:
        """Return the rows of the current menu page.

        Returns:
            Tuples of ``(text_id, state, value_id)`` for each row, with ``value_id`` as 0 when absent or on a picker.
        """
        block, b = self.page()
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

    def ids(self, text: str) -> set[int]:
        """Return the set of text IDs matching the English menu text ``text``.

        Raises:
            NoRow: ``texts`` does not contain ``text``.
        """
        found = {i for i, t in enumerate(self.texts) if t == text}
        if not found:
            raise NoRow(f"no text {text!r} (cammenu.TEXT_IDS has the known ones)")
        return found

    def select(self, text: str) -> None:
        """Move the cursor to the row, or the picker to the value, whose English text is ``text``.

        Presses UP or DOWN up to 90 times until the target is selected.

        Raises:
            NoRow: ``text`` is unknown, grayed out, or not found within 90 steps or one wrap.
        """
        ids = self.ids(text)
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
        """Open the full menu from live view and place the cursor on the rows of ``tab``.

        Raises:
            NoRow: the mode screen has no SETUP, or the menu has no ``tab``.
            NotInLiveView: live view does not show after 8 presses of MENU.
        """
        self.live_view()
        self.press("MENU", opens=[MODE_SCREEN])
        for _ in range(8):
            here = self.block(MODE_SCREEN)[0]
            if here == SETUP_PLACE:
                break
            self.press(_toward(here, SETUP_PLACE))
        else:
            raise NoRow("the mode screen has no SETUP")
        self.press("OK", opens=[15])
        if any(state == SELECTED for _, state, _ in self.rows()):
            self.press("LEFT")
        for _ in range(8):
            b = self.block(15)
            if self.texts[b[0] | b[1] << 8] == tab:
                break
            self.press("DOWN")
        else:
            raise NoRow(f"the menu has no tab {tab}")
        self.press("RIGHT")

    def place(self, name: str) -> None:
        """Open the mode screen from live view and move to shooting mode ``name``.

        The iAUTO place holds the Mysets.

        Raises:
            NoRow: the mode screen does not reach ``name`` within 12 steps.
            NotInLiveView: live view does not show after 8 presses of MENU.
        """
        want = PLACES[name]
        self.live_view()
        self.press("MENU", opens=[MODE_SCREEN])
        for _ in range(12):
            here = self.block(MODE_SCREEN)[0]
            if here == want:
                return
            if here in COLUMN and want in COLUMN:
                self.press("DOWN" if here < want else "UP")
            else:
                self.press(_toward(here, want))
        raise NoRow(f"the mode screen does not reach {name}")

    def mode(self, name: str) -> None:
        """Select shooting mode ``name`` on the mode screen from live view and return to live view.

        For ART and SCN, confirms the list selection with an extra OK press.

        Raises:
            NoRow: the mode screen does not reach ``name``.
            NotInLiveView: live view does not show after 8 presses of MENU.
        """
        self.place(name)
        self.press("OK")
        if name in ("ART", "SCN"):
            self.press("OK")
        self.live_view()

    def offered(self) -> int:
        """Return the Myset number currently offered on the mode screen.

        Assumes the mode screen is at iAUTO (via ``place("iAUTO")``).
        """
        return self.peek(OFFERED, 1)[0] - 15

    def myset(self, n: int) -> None:
        """Load Myset ``n`` from the mode screen, in the place of iAUTO.

        ``Mysets for iAUTO`` must be On, and Myset ``n`` saved.

        Raises:
            NoRow: the mode screen does not offer Myset ``n`` after 4 steps (it may not be saved).
            NotInLiveView: live view does not show after 8 presses of MENU.
        """
        self.place("iAUTO")
        for _ in range(4):
            if self.offered() == n:
                break
            self.press("DOWN")
        else:
            raise NoRow(f"the mode screen does not offer Myset{n}: is it saved?")
        self.press("OK")

    def menu(self, tab: str, *rows: str, choose: str | None = None) -> None:
        """Go from live view to a menu row by the English texts of its tab and rows.

        With ``choose`` is given, select that value, confirm with OK, and return to live view.

        Raises:
            NoRow: the menu has no such tab, row or value, or it is gray.
            NotInLiveView: live view does not show after 8 presses of MENU.
        """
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
