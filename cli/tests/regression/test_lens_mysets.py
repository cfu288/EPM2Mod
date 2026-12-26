"""Mysets by Lens: a lens linked to a Myset switches it on (GitHub issue 187).

``# covers`` names the transitions of experiments/2026-12-26-lens-myset/NOTES.md, section 2, that a case checks.
"""

from __future__ import annotations

import struct
import tempfile
from pathlib import Path

from fanout import Profile
from feature_checks import FN, PASM_DIALS, in_pasm, left, ready
from featurecases import emulator
from featurelab import DIALS, Lab, NoRow
from test_mysets import MYSET1_DIAL, SAVED, choose, give, is_on, nothing_happens

ROW, ON = 37, 1
#: The camera's lens: attached, its model and its focal lengths; and the store of the links (gen/myset/lens.s).
PRESENT, MODEL, FOCAL, STORE = 0x604F651E, 0x604F67B0, 0x604F67DC, 0x60404400
#: The press of INFO in live view runs the first; the case puts the handler of the camera's lens event in its place, because the
#: lab has no lens to attach. 9 is the program counter.
INFO_HANDLER, LENS_HANDLER, PC = 0x7ECE325E, 0x7ECD524A, 9
#: Lens models: the id's first four bytes, the widest and the longest focal length.
Lens = tuple[int, int, int]
L17: Lens = (0x10020000, 17, 17)
L45: Lens = (0x10070000, 45, 45)
ZOOM: Lens = (0x10140000, 40, 150)
NO_LENS: Lens = (0, 0, 0)


# ---- set-ups


def link(lab: Lab, links: dict[int, Lens]) -> None:
    """The row On, with these links and no lens seen before."""
    store = b"".join(struct.pack("<IHH", *links.get(n, NO_LENS)) for n in range(1, 5))
    lab.ask("poke", at=STORE, bytes=[*store, *bytes(8)])
    lab.ask("put", values={ROW: ON})


def linked(lab: Lab, p: Profile) -> None:
    """17mm linked to Myset1 and 45mm to Myset2; Myset3 has no link; Fn on Myset1."""
    ready(lab, p)
    give(lab, 1, 2, 3, fn=1, screen=True)
    link(lab, {1: L17, 2: L45})


def linked_in_its_mode(lab: Lab, p: Profile) -> None:
    """As linked, in iAUTO, ART, SCN or movie mode."""
    lab.live_view()
    give(lab, 1, 2, 3)
    link(lab, {1: L17, 2: L45})


def unlinked(lab: Lab, p: Profile) -> None:
    """Mysets 1 and 2 saved, no link, the row Off, the 17mm attached."""
    ready(lab, p)
    give(lab, 1, 2, screen=True)
    lab.ask("poke", at=STORE, bytes=[0] * 40)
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


def lens_event(lab: Lab) -> None:
    """The camera's lens event, in live view."""
    lab.live_view()
    lab.ask("watch", at=INFO_HANDLER, name="lens", set={PC: LENS_HANDLER})
    lab.ask("events")
    lab.key("INFO", 1500)
    assert any(e[0] == "lens" for e in lab.ask("events")), "no lens event"


def attach(lab: Lab, lens: Lens) -> None:
    """Take the lens off and attach this one, in live view."""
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
        for _ in range(lab.start_ms // 50):
            put_on(lab, lens)
            lab.ask("run", ms=50)


def links(lab: Lab) -> list[int]:
    """The lens model linked to each Myset."""
    store = bytes(lab.ask("peek", at=STORE, n=32))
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


def row(lab: Lab, value: str) -> None:
    """Shooting Menu 1, Reset/Myset, Mysets by Lens: On or Off, then back to live view."""
    lab.open_menu("Shooting Menu 1")
    lab.select("Reset/Myset")
    lab.key("RIGHT")
    lab.select("Mysets by Lens")
    lab.key("RIGHT")
    lab.select(value)
    lab.key("OK", 600)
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
    lab.live_view()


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


# covers: lens_mysets/leave-on-mode-screen
@emulator("Mysets by Lens", given=linked, when=in_pasm, new=True)
def test_the_mode_screen_leaves_the_myset(lab: Lab, p: Profile) -> None:
    """MENU, then OK on another shooting mode, leaves the lens's Myset and it stays off."""
    attach(lab, L17)
    is_on(lab, 1)
    lab.mode("P")
    lab.live_view()
    still(lab, DIALS["P"])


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
    """The lens's Myset2, which no button has, is still on after a restart with the same lens."""
    attach(lab, L45)
    is_on(lab, 2)
    start(lab, L45)
    is_on(lab, 2)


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
    """Saving the settings in a linked Myset again keeps its link."""
    pick(lab, 1, "Set")
    assert links(lab) == [L17[0], L45[0], 0, 0]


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


# covers: lens_mysets/reset-full
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_reset_full(lab: Lab, p: Profile) -> None:
    """Reset, Full sets Mysets by Lens to Off, and the links do not come back with a Myset that I save later."""
    reset(lab, "Full")
    lab.saw("row", lab.ask("get", id=ROW))
    assert lab.ask("get", id=ROW) == 0
    lab.mode("P")
    lab.ask("put", values={ROW: ON})
    attach(lab, L17)
    still(lab, DIALS["P"])
    pick(lab, 1, "Set")
    attach(lab, L17)
    still(lab, DIALS["P"])


# covers: lens_mysets/reset-basic
@emulator("Mysets by Lens", given=with_17, when=in_pasm, new=True)
def test_reset_basic(lab: Lab, p: Profile) -> None:
    """Reset, Basic keeps the links and Mysets by Lens On."""
    lab.ask("put", values={2: 85})
    reset(lab, "Basic")
    assert lab.ask("get", id=2) == 0, "Reset, Basic did not run"
    assert links(lab) == [L17[0], L45[0], 0, 0]
    assert lab.ask("get", id=ROW) == ON
