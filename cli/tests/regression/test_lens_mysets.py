"""Mysets by Lens: a lens linked to a Myset switches it on (GitHub issue 187).

``# covers`` names the transitions of experiments/2026-12-26-lens-myset/NOTES.md, section 2, that a case checks.
"""

from __future__ import annotations

import json
import struct
import tempfile
from pathlib import Path

from fanout import Profile
from feature_checks import (
    FN,
    FN_FUNCTION,
    MOVIE_BUTTON,
    MYSET1,
    PASM_DIALS,
    in_pasm,
    left,
    ready,
)
from featurecases import emulator
from featurelab import DIALS, Lab, NoRow
from support import ROOT
from test_mysets import (
    MYSET1_DIAL,
    MYSETS_FOR_IAUTO,
    SAVED,
    choose,
    give,
    nothing_happens,
)
from test_mysets import is_on as settings_are_on

ROW, ON = 37, 1
#: The camera's lens (attached, its model, its focal lengths) and the store of the links (gen/myset/lens.s): four links, the
#: last lens, the Myset that a lens switched on, and the signature.
PRESENT, MODEL, FOCAL, STORE, SIZE = 0x604F651E, 0x604F67B0, 0x604F67DC, 0x60404400, 44
LAST, HELD, SIGNATURE = 32, 36, b"MLN1"
#: The lens task runs POST when a lens is attached or taken off, and all that follows is the camera's own code: the app
#: event, the GUI event and the mode handler. The lab has no lens task, so the press of INFO in live view runs POST. 9 is the program counter.
INFO_HANDLER, POST, MODE_HANDLER, PC = 0x7ECE325E, 0x7E520C91, 0x7ECD5270, 9
#: The app event task has taken an event {code, value}, and has looked at it: a1 is its address.
EVENT_TAKEN, EVENT_READ, LENS_EVENT = 0x7E96DD79, 0x7E96DD81, 0x04060060
#: The GUI state (u16) that the mode handler returns from; in 0x5B02 the camera waits for the next shot of an interval.
GUI_STATE, INTERVAL, LIVE_VIEW = 0xBE4FD096, 0x5B02, 0x5100
#: The GUI states of a real sleep, in the camera's own log: asleep, and three on the way back to live view
#: (experiments/2026-12-26-lens-myset/NOTES.md, 2.4).
SLEEP = (0x2002, 0x0002, 0x1000, 0x1003)
#: What the lens rule calls to have the mode handler change the mode.
ASK_MODE = 0x7ECD363D
#: The Myset badge of live view: data-model block 37, byte 6 (0 none, 2 to 5 = My1 to My4).
BADGE_BLOCK, BADGE = 37, 6
#: The log's switch (2 = Off) and the routine that writes a record; its first argument is the event's id.
LOG_ON, EVENTS = 0xBE4FD042, {2835, 2836, 2837}
#: Lens models: the id's first four bytes, the widest and the longest focal length.
Lens = tuple[int, int, int]
L17: Lens = (0x10020000, 17, 17)
L45: Lens = (0x10070000, 45, 45)
ZOOM: Lens = (0x10140000, 40, 150)
NO_LENS: Lens = (0, 0, 0)


# ---- set-ups


def link(lab: Lab, links: dict[int, Lens]) -> None:
    """The row On, with these links and no lens seen before."""
    seed(lab, links)
    lab.ask("put", values={ROW: ON})


def seed(
    lab: Lab,
    links: dict[int, Lens],
    last: int = 0,
    held: int = 0,
    sign: bytes = SIGNATURE,
) -> None:
    """The store's bytes."""
    store = b"".join(struct.pack("<IHH", *links.get(n, NO_LENS)) for n in range(1, 5))
    lab.ask("poke", at=STORE, bytes=[*store, *struct.pack("<II", last, held), *sign])


def linked(lab: Lab, p: Profile) -> None:
    """17mm linked to Myset1 and 45mm to Myset2; Myset3 has no link; Fn on Myset1. The mode screen does not offer the
    Mysets, so that only the lens keeps Myset2 on."""
    ready(lab, p)
    give(lab, 1, 2, 3, fn=1)
    link(lab, {1: L17, 2: L45})


def linked_in_its_mode(lab: Lab, p: Profile) -> None:
    """As linked, in iAUTO, ART, SCN or movie mode."""
    lab.live_view()
    give(lab, 1, 2, 3)
    link(lab, {1: L17, 2: L45})


def unlinked(lab: Lab, p: Profile) -> None:
    """Mysets 1 and 2 saved, no link, the row Off, the 17mm attached."""
    ready(lab, p)
    give(lab, 1, 2)
    lab.ask("poke", at=STORE, bytes=[0] * SIZE)
    lab.ask("put", values={ROW: 0})
    attach(lab, L17)


def with_17(lab: Lab, p: Profile) -> None:
    """As linked, with the 17mm attached: Myset1 is on."""
    linked(lab, p)
    attach(lab, L17)
    is_on(lab, 1)


# ---- what the photographer does and sees


def put_on(lab: Lab, lens: Lens) -> None:
    """The lens is on the camera; the camera is not told."""
    lab.ask("poke", at=MODEL, bytes=[*struct.pack("<I", lens[0])])
    lab.ask("poke", at=FOCAL, bytes=[*struct.pack("<HH", *lens[1:])])
    lab.ask("poke", at=PRESENT, bytes=[int(lens is not NO_LENS), 0])


def is_on(lab: Lab, n: int) -> None:
    """Myset n is on: the mode, the settings that only it has, and the badge."""
    settings_are_on(lab, n)
    lab.until(lambda: lab.ask("block", n=BADGE_BLOCK)[BADGE] == n + 1)
    badge = lab.ask("block", n=BADGE_BLOCK)[BADGE]
    lab.saw("badge", badge)
    assert badge == n + 1, f"Myset{n} is on, and the badge is {badge}"


def lens_event(lab: Lab, gui: int | None = None) -> None:
    """The lens task says that the lens changed, in live view. ``gui``: the GUI state that the mode handler finds."""
    lab.live_view()
    lab.ask("watch", at=INFO_HANDLER, name="lens", set={PC: POST})
    write = {} if gui is None else {GUI_STATE: [*struct.pack("<H", gui)]}
    lab.ask("watch", at=MODE_HANDLER, name="mode handler", write=write)
    lab.ask("events")
    lab.key("INFO", 1500)
    seen = [e[0] for e in lab.ask("events")]
    assert "lens" in seen, "no lens event"
    assert "mode handler" in seen, "the lens event did not reach the mode handler"


def lens_event_elsewhere(lab: Lab, gui: int | None = None) -> None:
    """The same with a menu or playback on the screen: the app event task takes the lens event for a key press. ``gui``:
    the GUI state that it finds."""
    lab.ask("watch", at=EVENT_READ, name="event")
    lab.ask("events")
    lab.key("DOWN", 600)
    at = next(e[4] for e in lab.ask("events") if e[0] == "event")
    write = {at: [*struct.pack("<II", LENS_EVENT, 0)]}
    if gui is not None:
        write[GUI_STATE] = [*struct.pack("<H", gui)]
    lab.ask("watch", at=EVENT_TAKEN, name="lens", write=write)
    lab.key("DOWN", 1500)


def attach(lab: Lab, lens: Lens, removal: bool = True) -> None:
    """Take the lens off and attach this one, in live view. ``removal``: the camera sees that the lens is off."""
    if removal:
        put_on(lab, NO_LENS)
        lens_event(lab)
    put_on(lab, lens)
    lens_event(lab)


def start(lab: Lab, lens: Lens) -> None:
    """Switch the camera off, and on with this lens."""
    with tempfile.TemporaryDirectory() as folder:
        state = Path(folder) / "state.json"
        lab.ask("off", file=str(state))
        lab.start |= {"state": str(state)}
        lab.ask("boot", **lab.start)
        lab.ask("events")
        lab.ask("watch", at=ASK_MODE, name="mode asked for")
        for _ in range(lab.start_ms // 50):
            put_on(lab, lens)
            lab.ask("run", ms=50)


def stored(lab: Lab) -> bytes:
    """The bytes of the store."""
    return bytes(lab.ask("peek", at=STORE, n=SIZE))


def links(lab: Lab) -> list[int]:
    """The lens model linked to each Myset."""
    store = stored(lab)
    found = [struct.unpack_from("<I", store, 8 * n)[0] for n in range(4)]
    lab.saw("links", [hex(x) for x in found])
    return found


def still(lab: Lab, dial: int) -> None:
    """The shooting mode did not change."""
    lab.ask("run", ms=1500)
    lab.saw("mode dial", lab.dial())
    assert lab.dial() == dial, f"mode dial {dial} -> {lab.dial()}"


def page(lab: Lab, n: int) -> None:
    """Shooting Menu 1, Reset/Myset, Myset n: its page."""
    lab.open_menu("Shooting Menu 1")
    lab.select("Reset/Myset")
    lab.key("RIGHT")
    lab.select(f"Myset{n}")
    lab.key("RIGHT")


def pick(lab: Lab, n: int, entry: str) -> None:
    """OK on an entry of the page of Myset n, then back to live view."""
    page(lab, n)
    lab.select(entry)
    lab.key("OK", 1500)
    lab.live_view()


def leave(lab: Lab) -> int:
    """Fn, which has Myset1, leaves it: the mode dial's state then."""
    lab.key(FN, 1500)
    dial = lab.dial()
    assert dial in PASM_DIALS, f"Fn did not leave the Myset: mode dial {dial}"
    return dial


def set_row(lab: Lab, *values: str) -> None:
    """Shooting Menu 1, Reset/Myset, Mysets by Lens: each value in turn. The menu stays open."""
    lab.open_menu("Shooting Menu 1")
    lab.select("Reset/Myset")
    lab.key("RIGHT")
    lab.select("Mysets by Lens")
    for value in values:
        lab.key("RIGHT")
        lab.select(value)
        lab.key("OK", 600)


def symbol(name: str) -> int:
    """The address of a routine of the feature."""
    spec = json.loads((ROOT / "data/specs/myset-lens.json").read_text())
    return int(spec["_symbols"][name], 16)


def row(lab: Lab, *values: str) -> None:
    """Mysets by Lens: each value in turn, then back to live view."""
    set_row(lab, *values)
    lab.live_view()


def reset(lab: Lab, kind: str) -> None:
    """Shooting Menu 1, Reset/Myset, Reset, Full or Basic, Yes."""
    lab.open_menu("Shooting Menu 1")
    lab.select("Reset/Myset")
    lab.key("RIGHT")
    lab.select("Reset")
    lab.key("RIGHT")
    lab.select(kind)
    lab.key("OK", 800)
    lab.key("OK", 800)
    lab.key("UP", 300)  # from No to Yes
    lab.key("OK", 5000)


# ---- a lens is attached


# covers: lens_mysets/attach-linked, lens_mysets/attach-over-lens-myset
@emulator("Mysets by Lens", given=linked, when=in_pasm, new=True)
def test_a_linked_lens_switches_its_myset_on(lab: Lab, p: Profile) -> None:
    """When I attach the 17mm its Myset switches on, and when I change to the 45mm that lens's Myset does."""
    attach(lab, L17)
    is_on(lab, 1)
    attach(lab, L45)
    is_on(lab, 2)


# covers: lens_mysets/attach-over-chosen-myset, lens_mysets/choose-other-myset
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_a_linked_lens_replaces_a_myset_i_chose(lab: Lab, p: Profile) -> None:
    """A Myset that I choose on the mode screen stays, until I attach a linked lens."""
    lab.ask("put", values={MYSETS_FOR_IAUTO: ON})
    choose(lab, 3)
    is_on(lab, 3)
    lab.key("MENU", 600)
    lab.live_view()
    is_on(lab, 3)
    attach(lab, L45)
    is_on(lab, 2)


# covers: lens_mysets/attach-unlinked
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_a_lens_with_no_link_changes_nothing(lab: Lab, p: Profile) -> None:
    """When I attach a lens with no link, the Myset that is on stays on."""
    attach(lab, ZOOM)
    is_on(lab, 1)


# covers: lens_mysets/attach-already-on
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_my_changes_stay_when_its_myset_is_on(lab: Lab, p: Profile) -> None:
    """When its Myset is already on, attaching the lens keeps what I changed in the Myset."""
    lab.ask("put", values={2: 0})
    attach(lab, L17)
    lab.saw("exposure compensation", lab.ask("get", id=2))
    assert lab.dial() == MYSET1_DIAL and lab.ask("get", id=2) == 0


# covers: lens_mysets/attach-in-other-mode, lens_mysets/attach-in-movie-mode
@emulator(
    "Mysets by Lens", given=linked_in_its_mode, when=lambda p: not in_pasm(p), new=True
)
def test_the_myset_waits_for_pasm(lab: Lab, p: Profile) -> None:
    """In iAUTO, ART, SCN and movie mode nothing happens; the Myset switches on when I go to P."""
    dial = lab.dial()
    put_on(lab, L17)
    lab.key("MENU", 600)
    lab.live_view()
    still(lab, dial)
    lab.mode("P")
    lab.live_view()
    is_on(lab, 1)


def waiting(lab: Lab, p: Profile) -> None:
    """As linked, the 17mm's Myset1 left by hand, and the camera in ART."""
    with_17(lab, p)
    leave(lab)
    lab.mode("ART")
    lab.live_view()


# covers: lens_mysets/swaps-while-waiting
@emulator("Mysets by Lens", given=waiting, when=in_pasm, new=True)
def test_the_lens_that_is_on_in_p_decides(lab: Lab, p: Profile) -> None:
    """In ART I attach the 45mm and then the 17mm again. In P the 17mm's Myset switches on, seen or not that a lens was
    off."""
    for removal in (False, True):
        for lens in (L45, L17):
            attach(lab, lens, removal=removal)
            still(lab, DIALS["ART"])
        lab.mode("P")
        lab.live_view()
        is_on(lab, 1)
        leave(lab)
        lab.mode("ART")
        lab.live_view()


# covers: lens_mysets/attach-in-interval
@emulator("Mysets by Lens", given=linked, when=in_pasm, new=True)
def test_not_between_two_shots_of_an_interval(lab: Lab, p: Profile) -> None:
    """The mode handler can run between two shots of interval shooting. The lens's Myset waits for the end."""
    lab.live_view()
    dial = lab.dial()
    put_on(lab, L17)
    lens_event(lab, INTERVAL)
    still(lab, dial)
    lens_event(lab)
    is_on(lab, 1)


# covers: lens_mysets/attach-outside-live-view
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_the_lens_event_closes_the_menu(lab: Lab, p: Profile) -> None:
    """I attach the 45mm with a menu open: the camera goes back to live view by itself, and Myset2 is on."""
    lab.open_menu("Shooting Menu 1")
    put_on(lab, L45)
    lens_event_elsewhere(lab)
    lab.saw("GUI state", hex(lab.ask("gui")))
    assert lab.ask("gui") == LIVE_VIEW
    is_on(lab, 2)


# covers: lens_mysets/reattach-outside-live-view
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_off_and_on_again_in_playback(lab: Lab, p: Profile) -> None:
    """I leave the Myset, and in playback I take the 17mm off and put it back. The Myset switches on in live view."""
    dial = leave(lab)
    for again in (False, True):
        lab.key("PLAY", 1500)
        assert lab.ask("gui") >> 12 == 3, "no playback"
        if again:
            for lens in (NO_LENS, L17):
                put_on(lab, lens)
                lens_event_elsewhere(lab)
            assert lab.ask("gui") >> 12 == 3, "the lens event ended playback"
        lab.key("PLAY", 1500)
        assert lab.ask("gui") == LIVE_VIEW
        if not again:
            still(lab, dial)
    is_on(lab, 1)


def in_playback(lab: Lab, *lenses: Lens) -> None:
    """In playback, each lens in turn, with its event."""
    lab.key("PLAY", 1500)
    assert lab.ask("gui") >> 12 == 3, "no playback"
    for lens in lenses:
        put_on(lab, lens)
        lens_event_elsewhere(lab)


# covers: lens_mysets/off-in-playback
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_off_in_playback_after_the_lens_came_back(lab: Lab, p: Profile) -> None:
    """I leave the Myset, take the 17mm off and put it back in playback, and switch off there. The camera starts in its
    Myset."""
    leave(lab)
    in_playback(lab, NO_LENS, L17)
    start(lab, L17)
    is_on(lab, 1)


# covers: lens_mysets/reattach-while-off
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_off_with_no_lens_and_on_with_the_same(lab: Lab, p: Profile) -> None:
    """I leave the Myset, take the 17mm off in playback, switch off, and put it back before the start: the mode stays."""
    dial = leave(lab)
    in_playback(lab, NO_LENS)
    start(lab, L17)
    still(lab, dial)


# covers: lens_mysets/swaps-while-waiting
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_swaps_in_playback_with_no_removal_seen(lab: Lab, p: Profile) -> None:
    """In playback I attach the 45mm and then the 17mm again, and the camera does not say that a lens was off. In live view
    the 17mm's Myset switches on."""
    leave(lab)
    in_playback(lab, L45, L17)
    lab.key("PLAY", 1500)
    is_on(lab, 1)


# covers: lens_mysets/wake-same-lens, lens_mysets/wake-other-lens
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_a_lens_that_goes_in_sleep(lab: Lab, p: Profile) -> None:
    """If the camera says in sleep that the lens is gone, the same lens after it changes nothing, and another lens brings
    its Myset."""
    # the lab does not sleep: in playback, the lens event finds the GUI state of sleep
    dial = leave(lab)
    for lens, gui in (*((L17, state) for state in SLEEP), (L45, SLEEP[0])):
        lab.key("PLAY", 1500)
        put_on(lab, NO_LENS)
        lens_event_elsewhere(lab, gui)
        lab.key("PLAY", 1500)
        put_on(lab, lens)
        lens_event(lab)
        if lens is L17:
            lab.saw("GUI state of the event", hex(gui))
            still(lab, dial)
    is_on(lab, 2)


# covers: lens_mysets/unlinked-while-waiting
@emulator("Mysets by Lens", given=waiting, when=in_pasm, new=True)
def test_an_unlinked_lens_last_while_waiting(lab: Lab, p: Profile) -> None:
    """In ART I attach the 45mm and then a lens with no link: in P nothing happens."""
    attach(lab, L45, removal=False)
    attach(lab, ZOOM, removal=False)
    lab.mode("P")
    lab.live_view()
    still(lab, DIALS["P"])


# covers: lens_mysets/off-while-waiting
@emulator("Mysets by Lens", given=waiting, when=in_pasm, new=True)
def test_switched_off_while_waiting(lab: Lab, p: Profile) -> None:
    """In ART I attach the 45mm and then the 17mm, and switch off. After the start, P has the 17mm's Myset."""
    attach(lab, L45, removal=False)
    attach(lab, L17, removal=False)
    start(lab, L17)
    lab.live_view()
    still(lab, DIALS["ART"])
    lab.mode("P")
    lab.live_view()
    is_on(lab, 1)


# covers: lens_mysets/attach-outside-live-view
@emulator("Mysets by Lens", given=linked, when=in_pasm, new=True)
def test_the_myset_waits_for_live_view(lab: Lab, p: Profile) -> None:
    """When I attach the lens with a menu open, its Myset switches on when I am back in live view."""
    dial = lab.dial()
    lab.open_menu("Shooting Menu 1")
    put_on(lab, L17)
    still(lab, dial)
    lab.live_view()
    is_on(lab, 1)


# covers: lens_mysets/reattach-same-lens, lens_mysets/left-by-hand, lens_mysets/leave-by-button
@emulator("Mysets by Lens", given=linked, when=in_pasm, new=True)
def test_a_myset_i_left_stays_off_until_i_attach_the_lens(lab: Lab, p: Profile) -> None:
    """Fn leaves the lens's Myset and brings my settings back; the Myset returns when I attach the lens again."""
    dial, before = lab.dial(), lab.table()
    attach(lab, L17)
    is_on(lab, 1)
    lab.key(FN, 1500)
    left(lab, dial, before)
    lens_event(lab)
    still(lab, dial)
    attach(lab, L17)
    is_on(lab, 1)


# covers: lens_mysets/leave-by-button
@emulator("Mysets by Lens", given=linked, when=in_pasm, new=True)
def test_the_movie_button_leaves_the_myset(lab: Lab, p: Profile) -> None:
    """The movie button on Myset1 leaves the Myset that the 17mm switched on, and switches it on again."""
    give(lab, 1, 2, 3, movie=1)
    dial, before = lab.dial(), lab.table()
    attach(lab, L17)
    is_on(lab, 1)
    lab.key(MOVIE_BUTTON, 1500)
    left(lab, dial, before)
    lab.key(MOVIE_BUTTON, 1500)
    is_on(lab, 1)


# covers: lens_mysets/attach-over-chosen-myset
@emulator("Mysets by Lens", given=linked, when=in_pasm, new=True)
def test_a_lens_replaces_a_myset_from_fn(lab: Lab, p: Profile) -> None:
    """With Myset1 on by Fn, attaching the 45mm switches to Myset2."""
    lab.key(FN, 1500)
    is_on(lab, 1)
    attach(lab, L45)
    is_on(lab, 2)


# covers: lens_mysets/attach-linked
@emulator("Mysets by Lens", given=linked, when=in_pasm, new=True)
def test_the_fourth_myset(lab: Lab, p: Profile) -> None:
    """A lens linked to Myset4 switches Myset4 on, and it stays on through the menu."""
    give(lab, 4)
    link(lab, {4: ZOOM})
    attach(lab, ZOOM)
    is_on(lab, 4)
    lab.open_menu("Shooting Menu 1")
    lab.live_view()
    is_on(lab, 4)


# covers: lens_mysets/leave-on-mode-screen
@emulator("Mysets by Lens", given=linked, when=in_pasm, new=True)
def test_the_mode_screen_leaves_the_myset(lab: Lab, p: Profile) -> None:
    """MENU, then OK, leaves the lens's Myset: the shooting mode and my settings from before come back and stay."""
    dial, before = lab.dial(), lab.table()
    attach(lab, L17)
    is_on(lab, 1)
    lab.key("MENU", 600)
    lab.key("OK", 1500)
    left(lab, dial, before)
    still(lab, dial)


# covers: lens_mysets/other-myset-button
@emulator("Mysets by Lens", given=linked, when=in_pasm, new=True)
def test_fn_on_another_myset_does_nothing(lab: Lab, p: Profile) -> None:
    """With the 45mm's Myset2 on, Fn set to Myset1 does nothing."""
    attach(lab, L45)
    is_on(lab, 2)
    nothing_happens(lab, FN)


# covers: lens_mysets/attach-row-off, lens_mysets/row-off-while-on, lens_mysets/row-off-keeps-links,
# lens_mysets/row-on-attached-lens
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_the_row_off_and_on(lab: Lab, p: Profile) -> None:
    """With Mysets by Lens Off the Myset stays on, a lens changes nothing and the links stay; On selects at once."""
    row(lab, "Off")
    is_on(lab, 1)
    attach(lab, L45)
    is_on(lab, 1)
    assert links(lab)[:2] == [L17[0], L45[0]]
    row(lab, "On")
    is_on(lab, 2)


# covers: lens_mysets/row-on-attached-lens
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_on_selects_the_lens_that_stayed_on(lab: Lab, p: Profile) -> None:
    """I leave the Myset by hand. Off, then On with the same lens selects it, also in one visit to the menu."""
    dial = leave(lab)
    row(lab, "Off")
    still(lab, dial)
    row(lab, "On")
    is_on(lab, 1)
    dial = leave(lab)
    row(lab, "Off", "On")
    is_on(lab, 1)


# covers: lens_mysets/start-after-row-on
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_on_and_a_restart_in_the_menu(lab: Lab, p: Profile) -> None:
    """Off, then On, and the camera is switched off in the menu: it starts in the attached lens's Myset."""
    leave(lab)
    set_row(lab, "Off", "On")
    start(lab, L17)
    is_on(lab, 1)


# covers: lens_mysets/row-off-neutral
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_off_writes_nothing(lab: Lab, p: Profile) -> None:
    """With Mysets by Lens Off, a lens change, a menu and a restart change no byte of the store and write no record."""
    lab.ask("poke", at=LOG_ON, bytes=[1])
    row(lab, "Off")
    leave(lab)
    lab.live_view()
    before = stored(lab)
    lab.ask("watch", at=symbol("log_put"), name="record")
    lab.ask("events")
    attach(lab, L45)
    page(lab, 1)
    lab.live_view()
    seen = [e[1] for e in lab.ask("events") if e[0] == "record"]
    start(lab, ZOOM)
    lab.saw("records", seen)
    assert not EVENTS & set(seen), seen
    assert stored(lab) == before


# covers: lens_mysets/row-off-while-on
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_a_lens_myset_stays_on_after_off_until_i_leave_it(lab: Lab, p: Profile) -> None:
    """After Off the lens's Myset2 stays on. Once I left it, a Myset that no button has does not stay, as without the
    feature."""
    attach(lab, L45)
    row(lab, "Off")
    is_on(lab, 2)
    lab.mode("P")
    lab.live_view()
    assert struct.unpack_from("<I", stored(lab), HELD)[0] == 0


# ---- start


# covers: lens_mysets/start-same-lens, lens_mysets/start-other-unlinked
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_a_start_changes_nothing(lab: Lab, p: Profile) -> None:
    """I leave the Myset and restart: with the same lens, and then with one with no link, the mode stays."""
    lab.key(FN, 1500)
    dial = lab.dial()
    assert dial in PASM_DIALS, dial
    start(lab, L17)
    still(lab, dial)
    lens_event(lab)
    still(lab, dial)
    start(lab, ZOOM)
    still(lab, dial)


# covers: lens_mysets/start-same-lens
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_the_lens_myset_stays_after_a_restart(lab: Lab, p: Profile) -> None:
    """The lens's Myset2, which no button has, is still on after a restart with the same lens. The rule does not ask for
    it again."""
    # the camera loads the Myset that is on at each start, without this feature too
    attach(lab, L45)
    is_on(lab, 2)
    start(lab, L45)
    is_on(lab, 2)
    assert "mode asked for" not in [e[0] for e in lab.ask("events")]


# covers: lens_mysets/start-other-linked
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_a_start_with_another_lens(lab: Lab, p: Profile) -> None:
    """I change the lens while the camera is off, and it starts in the new lens's Myset."""
    start(lab, L45)
    is_on(lab, 2)


# covers: lens_mysets/start-no-lens-then-same, lens_mysets/start-no-lens-then-other
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_a_start_with_no_lens(lab: Lab, p: Profile) -> None:
    """After a start with no lens, the lens from before changes nothing, and another linked lens selects its Myset."""
    lab.key(FN, 1500)
    dial = lab.dial()
    start(lab, NO_LENS)
    put_on(lab, L17)
    lens_event(lab)
    still(lab, dial)
    start(lab, NO_LENS)
    put_on(lab, L45)
    lens_event(lab)
    is_on(lab, 2)


# ---- the links


@emulator("Mysets by Lens", given=with_17, new=True, when=in_pasm)
def test_the_list_shows_the_lens(lab: Lab, p: Profile) -> None:
    """The row of a linked Myset shows the lens: "Set 17mm" and "Set 40-150mm", the word in the menu language."""
    link(lab, {1: L17, 2: ZOOM})
    lab.open_menu("Shooting Menu 1")
    lab.select("Reset/Myset")
    lab.key("RIGHT", 800)
    texts = lab.ask("texts")
    shown = [texts[value] for _, _, value in lab.rows()[1:4]]
    lab.saw("rows Myset1 to 3", shown)
    word = texts[610]
    start = f"{word} " if len(word) < 5 else ""
    assert shown == [f"{start}17mm", f"{start}40-150mm", word]


# covers: lens_mysets/link, lens_mysets/link-attached-lens
@emulator("Mysets by Lens", given=unlinked, when=in_pasm, new=True)
def test_link_lens(lab: Lab, p: Profile) -> None:
    """Link Lens stores the lens, sets Mysets by Lens to On, and the Myset switches on in live view."""
    pick(lab, 1, "Link Lens")
    assert links(lab) == [L17[0], 0, 0, 0]
    assert lab.ask("get", id=ROW) == ON
    is_on(lab, 1)


# covers: lens_mysets/link-moves, lens_mysets/link-replaces
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_a_link_moves_and_replaces(lab: Lab, p: Profile) -> None:
    """Linking the 17mm to Myset2 takes it from Myset1 and replaces Myset2's 45mm."""
    pick(lab, 2, "Link Lens")
    assert links(lab) == [0, L17[0], 0, 0]
    is_on(lab, 2)


# covers: lens_mysets/unlink-while-on
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_unlink_lens(lab: Lab, p: Profile) -> None:
    """Unlink Lens removes the link; the Myset stays on, and the lens no longer selects it."""
    pick(lab, 1, "Unlink Lens")
    assert links(lab) == [0, L45[0], 0, 0]
    is_on(lab, 1)
    lab.key(FN, 1500)
    dial = lab.dial()
    attach(lab, L17)
    still(lab, dial)


# covers: lens_mysets/set-keeps-link
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_set_keeps_the_link(lab: Lab, p: Profile) -> None:
    """Saving the settings in a linked Myset again keeps its link, and the lens brings the new settings."""
    lab.ask("put", values={2: 85})
    pick(lab, 1, "Set")
    assert links(lab) == [L17[0], L45[0], 0, 0]
    leave(lab)
    lab.ask("put", values={2: 0})
    attach(lab, L17)
    lab.saw("exposure compensation", lab.ask("get", id=2))
    assert lab.dial() == MYSET1_DIAL and lab.ask("get", id=2) == 85


# covers: lens_mysets/reset-removes-link, lens_mysets/reset-while-on
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_reset_removes_the_link(lab: Lab, p: Profile) -> None:
    """Reset on the Myset that is on removes its data and its link; the mode stays until I leave it."""
    pick(lab, 1, "Reset")
    assert links(lab) == [0, L45[0], 0, 0]
    assert lab.ask("get", id=1004) == 0
    still(lab, MYSET1_DIAL)


@emulator("Mysets by Lens", given=unlinked, when=in_pasm, new=True)
def test_link_lens_needs_a_lens_and_a_saved_myset(lab: Lab, p: Profile) -> None:
    """The page has no Link Lens for a Myset with no data, nor with no lens attached."""
    for n, lens in ((3, L17), (1, NO_LENS)):
        put_on(lab, lens)
        page(lab, n)
        try:
            lab.select("Link Lens")
        except NoRow:
            pass
        else:
            raise AssertionError(f"Link Lens on Myset{n} with lens {lens}")
        lab.live_view()


# covers: lens_mysets/swap-on-page
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_the_page_acts_on_the_lens_it_showed(lab: Lab, p: Profile) -> None:
    """The page shows Unlink Lens for the 17mm, or Link Lens for the zoom. If I change the lens before OK, nothing
    changes."""
    row(lab, "On")
    for shown, now, entry in (
        (L17, ZOOM, "Unlink Lens"),
        (ZOOM, L17, "Link Lens"),
        (L17, NO_LENS, "Unlink Lens"),
    ):
        put_on(lab, shown)
        page(lab, 1)
        lab.select(entry)
        put_on(lab, now)
        lab.key("OK", 1500)
        assert links(lab) == [L17[0], L45[0], 0, 0], entry
        lab.live_view()


# covers: lens_mysets/reset-full
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_reset_full(lab: Lab, p: Profile) -> None:
    """Reset, Full empties the store at once and sets Mysets by Lens to Off. No link comes back with a Myset saved later."""
    assert links(lab)[:2] == [L17[0], L45[0]]
    reset(lab, "Full")
    lab.saw("store", stored(lab).hex())
    assert stored(lab) == bytes(SIZE)
    assert lab.ask("get", id=ROW) == 0
    lab.live_view()
    lab.mode("P")
    give(lab, 1, 2, fn=1)
    lab.ask("put", values={ROW: ON})
    attach(lab, L17)
    still(lab, DIALS["P"])


# covers: lens_mysets/reset-basic
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_reset_basic(lab: Lab, p: Profile) -> None:
    """Reset, Basic keeps the links and Mysets by Lens On."""
    lab.ask("put", values={2: 85})
    reset(lab, "Basic")
    lab.live_view()
    assert lab.ask("get", id=2) == 0, "Reset, Basic did not run"
    assert links(lab) == [L17[0], L45[0], 0, 0]
    assert lab.ask("get", id=ROW) == ON


# covers: lens_mysets/link
@emulator("Mysets by Lens", given=unlinked, when=in_pasm, new=True)
def test_the_focal_length_belongs_to_the_lens(lab: Lab, p: Profile) -> None:
    """Link Lens takes the focal lengths and the model in one look at the lens."""
    page(lab, 1)
    lab.select("Link Lens")
    late = {FOCAL: [*struct.pack("<HH", 17, 42)]}  # written just before that look
    lab.ask("watch", at=symbol("LENSNOW"), name="look", write=late)
    lab.key("OK", 1500)
    link_1 = struct.unpack_from("<IHH", stored(lab))
    lab.saw("the link of Myset1", link_1)
    assert link_1 == (L17[0], 17, 42)


# ---- a store that this firmware did not write


# covers: lens_mysets/no-links-yet
@emulator("Mysets by Lens", given=unlinked, when=in_pasm, new=True)
def test_on_with_no_link_writes_nothing(lab: Lab, p: Profile) -> None:
    """With Mysets by Lens On and no link made yet, lens changes, a menu and a restart change no byte of the store. The
    first link then works."""
    lab.ask("put", values={ROW: ON})
    for lens in (L45, L17):
        attach(lab, lens)
        lab.open_menu("Shooting Menu 1")
        lab.live_view()
    start(lab, L45)
    lens_event(lab)
    lab.saw("store", stored(lab).hex())
    assert stored(lab) == bytes(SIZE)
    pick(lab, 2, "Link Lens")
    is_on(lab, 2)


#: What the store's bytes can be on a camera that never had the feature. The Myset that is on is Myset1 (16).
GARBAGE = {
    "zeros": bytes(SIZE),
    "0xFF": b"\xff" * SIZE,
    "links, and the Myset that is on": struct.pack(
        "<IHHIHHIHHIHHII4s", *L17, *L17, *L45, *L17, L17[0], 16, b"\0" * 4
    ),
}


# covers: lens_mysets/store-not-signed
@emulator("Mysets by Lens", given=unlinked, when=in_pasm, new=True)
def test_a_store_that_is_not_signed(lab: Lab, p: Profile) -> None:
    """Whatever the bytes are, no Myset has a link, no lens selects one, and a Myset that no button has does not stay on."""
    for name, data in GARBAGE.items():
        lab.ask("poke", at=STORE, bytes=[*data])
        lab.ask("put", values={ROW: 0, FN_FUNCTION: MYSET1})
        lab.key(FN, 1500)
        is_on(lab, 1)
        lab.ask("put", values={FN_FUNCTION: 0})
        lab.open_menu("Shooting Menu 1")
        lab.live_view()
        lab.saw(name, lab.dial())
        assert lab.dial() in PASM_DIALS, f"{name}: the Myset stayed on"
        assert stored(lab) == data, f"{name}: the store changed with the row Off"
        lab.open_menu("Shooting Menu 1")
        lab.select("Reset/Myset")
        lab.key("RIGHT", 800)
        texts = lab.ask("texts")
        assert [texts[v] for _, _, v in lab.rows()[1:3]] == [texts[610]] * 2, name
        lab.live_view()
        lab.ask("put", values={ROW: ON})
        dial = lab.dial()
        attach(lab, L17)
        still(lab, dial)
        assert stored(lab) == data, f"{name}: the store changed with no link made"
