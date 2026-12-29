"""Mysets on Fn, the movie button and the mode screen (docs/guide/mysets.md)."""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path

from cameralab import card_flags
from fanout import Profile
from feature_checks import (
    FN,
    FN_FUNCTION,
    FN_ROW,
    INTERVAL_WAIT,
    MF,
    MOVIE_BUTTON,
    MOVIE_FUNCTION,
    MYSET1,
    PASM_DIALS,
    changed,
    in_pasm,
    left,
    log_on,
    ready,
)
from featurecases import CameraCase, NotRun, case
from featurelab import DIALS, Lab, eventually

from epm2mod import camrecipes
from epm2mod.testcases import CAMERA, EMULATOR

#: What the cases save in each Myset: exposure compensation, WB, AF target, highlight, shooting mode (3 P, 4 A, 5 S).
SAVED: dict[int, dict[int, int]] = {
    1: {2: 170, 9: 1, 85: 31, 384: 2, 43: 4},
    2: {2: -170, 9: 2, 85: 12, 384: -2, 43: 3},
    3: {2: 85, 9: 1, 85: 12, 384: 0, 43: 5},
    4: {2: -85, 9: 0, 85: 31, 384: 1, 43: 4},
}
MYSETS_FOR_IAUTO, ON = 442, 1
#: The mode that the mode screen's place of iAUTO offers: 16 to 19 for Myset1 to Myset4.
OFFERED = 0x7F00E0DC
#: The GUI state of live view; a recording has another one.
LIVE_VIEW = 0x5100
#: The mode dial's state with Myset1 on; the others follow it.
MYSET1_DIAL = 53
#: The rows that EPM2Mod adds to a Myset: setting and saved value.
ADDED = {
    "Peaking": (458, 3),
    "Preset MF distance": (451, 6),
    "Lowest S/S Setting": (653, 39),
    "Spot": (593, 1),
    "Spot Hilight": (402, 1),
    "Spot Shadow": (621, 1),
}


# ---- set-ups


def give(
    lab: Lab, *mysets: int, fn: int = 0, movie: int = 0, screen: bool = False
) -> None:
    """Exactly these Mysets saved, as ``SAVED``; Fn and the movie button on a Myset; the Mysets on the mode screen."""
    lab.ask("put", values={999 + n: 0 for n in range(1, 9)})
    for n in mysets:
        lab.ask("myset", n=n, values=SAVED[n])
    values = {MYSETS_FOR_IAUTO: int(screen)}
    if fn:
        values[FN_FUNCTION] = MYSET1 + fn - 1
    values[MOVIE_FUNCTION] = MYSET1 + movie - 1 if movie else 44
    lab.ask("put", values=values)


def on_fn(lab: Lab, p: Profile) -> None:
    """Myset1 saved, and Fn on it."""
    ready(lab, p)
    give(lab, 1, fn=1)


def on_movie_button(lab: Lab, p: Profile) -> None:
    """Myset1 saved, and the movie button on it."""
    ready(lab, p)
    give(lab, 1, movie=1)


def on_screen(lab: Lab, p: Profile) -> None:
    """All four Mysets saved, on the mode screen."""
    ready(lab, p)
    give(lab, 1, 2, 3, 4, screen=True)


def fn_pressed(lab: Lab, p: Profile) -> None:
    """Myset1 on, by Fn."""
    on_fn(lab, p)
    lab.press(FN)
    is_on(lab, 1)


def on_screen_and_fn(lab: Lab, p: Profile) -> None:
    """Myset1 and Myset2 saved, on the mode screen, and Fn on Myset1."""
    ready(lab, p)
    give(lab, 1, 2, fn=1, screen=True)


# ---- what the photographer does and sees


@eventually
def is_on(lab: Lab, n: int) -> None:
    """Myset n is on, with what was saved in it."""
    dial, got = lab.dial(), {i: lab.ask("get", id=i) for i in SAVED[n]}
    lab.saw(f"Myset{n}", f"mode dial {dial}, settings {got}")
    assert dial == MYSET1_DIAL + n - 1, f"Myset{n} is not on: mode dial {dial}"
    assert got == SAVED[n], f"Myset{n} is on with {got}, saved {SAVED[n]}"


def choose(lab: Lab, n: int) -> None:
    """Load Myset n from the mode screen, in the place of iAUTO."""
    lab.place("iAUTO")
    for _ in range(4):
        if lab.ask("peek", at=OFFERED, n=1)[0] == 15 + n:
            break
        lab.press("DOWN")
    lab.press("OK")


def nothing_happens(lab: Lab, key: str, refused: str = "") -> None:
    """A press of the button changes neither the shooting mode nor a setting. ``refused``: the outcome that the firmware
    logs for the press. Without one, the press does not reach the Myset code, so only a fixed wait is left.
    """
    dial, before = lab.dial(), lab.table()
    if refused:
        with lab.expect_event("myset_press", outcome=refused):
            lab.key(key, 0)
    else:
        lab.key(key, 1500)
    after = lab.dial(), changed(before, lab.table())
    lab.saw("mode dial and settings after the press", after)
    assert after == (dial, ""), f"mode dial {dial} -> {after[0]}; {after[1]}"


def leaves(lab: Lab, key: str) -> None:
    """A press of the button leaves the Myset."""
    lab.press(key)
    lab.until(lambda: lab.dial() in PASM_DIALS)
    lab.saw("mode dial after the press", lab.dial())
    assert lab.dial() in PASM_DIALS, f"the Myset is still on: mode dial {lab.dial()}"


def there_and_back(lab: Lab, key: str) -> None:
    """One press switches to Myset1, and the next brings everything back."""
    dial, before = lab.dial(), lab.table()
    lab.press(key)
    is_on(lab, 1)
    lab.press(key)
    left(lab, dial, before)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=on_fn,
    covers=["mysets/fn-on", "mysets/fn-off"],
)
def test_fn(lab: Lab, p: Profile) -> None:
    """Fn loads the Myset I chose, and Fn again brings my settings back."""
    there_and_back(lab, FN)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=on_movie_button,
    covers=["mysets/movie-button-on", "mysets/movie-button-off"],
)
def test_movie_button(lab: Lab, p: Profile) -> None:
    """The movie button loads the Myset I chose, and pressing it again brings my settings back."""
    there_and_back(lab, MOVIE_BUTTON)
    lab.saw("GUI state", lab.ask("gui"))
    assert (
        lab.ask("gui") == LIVE_VIEW
    ), f"not in live view: GUI state {lab.ask('gui'):#x}"


@case("mysets", on=(EMULATOR, CAMERA), seconds=90, given=ready, covers=["mysets/save"])
def test_save(lab: Lab, p: Profile) -> None:
    """Reset/Myset, Set saves my settings and my shooting mode in the Myset."""
    lab.mode("A")
    lab.ask("put", values={i: v for i, v in SAVED[1].items() if i != 43})
    lab.menu("Shooting Menu 1", "Reset/Myset", "Myset1", choose="Set")
    lab.live_view()
    lab.mode("P")
    lab.ask("put", values={2: 0, 9: 0, 85: 17, 384: 0, FN_FUNCTION: MYSET1})
    lab.press(FN)
    is_on(lab, 1)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=120,
    given=on_screen,
    covers=["mysets/screen-on"],
)
def test_load_on_the_mode_screen(lab: Lab, p: Profile) -> None:
    """A Myset that I choose on the mode screen loads with what I saved in it, its shooting mode included."""
    for n in SAVED:
        choose(lab, n)
        is_on(lab, n)
        lab.live_view()


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=on_screen,
    covers=["mysets/screen-off"],
)
def test_leave_on_the_mode_screen(lab: Lab, p: Profile) -> None:
    """MENU, OK leaves the Myset and brings my settings back."""
    dial, before = lab.dial(), lab.table()
    choose(lab, 2)
    if not lab.until(lambda: lab.dial() == MYSET1_DIAL + 1):
        raise NotRun(f"Myset2 did not load: mode dial {lab.dial()}")
    lab.live_view()
    lab.press("MENU")
    lab.press("OK")
    left(lab, dial, before)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=on_screen_and_fn,
    covers=["mysets/screen-on-fn-off"],
)
def test_fn_leaves_a_myset_from_the_mode_screen(lab: Lab, p: Profile) -> None:
    """Fn leaves a Myset that I chose on the mode screen, and brings my settings back."""
    dial, before = lab.dial(), lab.table()
    choose(lab, 1)
    is_on(lab, 1)
    lab.press(FN)
    left(lab, dial, before)


@case(
    "mysets",
    on=EMULATOR,
    not_on_camera="it needs a tap on the screen",
    given=on_screen,
    covers=["mysets/touch-on"],
)
def test_touch(lab: Lab, p: Profile) -> None:
    """A tap on a Myset's row of the mode screen loads that Myset."""
    height = 394 // 4
    lab.place("iAUTO")
    lab.ask("touch", code=42, x=180, y=480 - height * 4 + height * 2 + height // 2)
    lab.press("OK")
    is_on(lab, 3)


def two_saved(lab: Lab, p: Profile) -> None:
    """Myset2 and Myset4 saved, on the mode screen."""
    ready(lab, p)
    give(lab, 2, 4, screen=True)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=two_saved,
    covers=["mysets/screen-lists-saved"],
)
def test_only_saved_mysets_are_offered(lab: Lab, p: Profile) -> None:
    """The mode screen offers only the Mysets that I saved."""
    lab.place("iAUTO")
    offered = set()
    for _ in range(4):
        offered.add(lab.ask("peek", at=OFFERED, n=1)[0] - 15)
        lab.press("DOWN")
    lab.live_view()
    lab.saw("offered", sorted(offered))
    assert offered == {2, 4}, f"saved 2 and 4, offered {sorted(offered)}"


def none_saved(lab: Lab, p: Profile) -> None:
    """No Myset saved, with Mysets for iAUTO On."""
    ready(lab, p)
    give(lab, screen=True)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=none_saved,
    covers=["mysets/screen-none-saved"],
)
def test_iauto_is_there_without_a_myset(lab: Lab, p: Profile) -> None:
    """With no Myset saved, iAUTO is in its place on the mode screen."""
    lab.mode("iAUTO")
    lab.saw("mode dial", lab.dial())
    assert lab.dial() == DIALS["iAUTO"], f"iAUTO did not load: mode dial {lab.dial()}"


def added_saved(lab: Lab, p: Profile) -> None:
    """The added rows saved in Myset1 by Reset/Myset, with other values after it, and Fn on it."""
    ready(lab, p)
    give(lab)
    lab.ask("put", values=dict(ADDED.values()))
    lab.menu("Shooting Menu 1", "Reset/Myset", "Myset1", choose="Set")
    lab.live_view()
    lab.ask(
        "put",
        values={i: 2 if i == 458 else 0 for i, _ in ADDED.values()}
        | {FN_FUNCTION: MYSET1},
    )


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=added_saved,
    covers=["mysets/added-rows"],
)
def test_added_rows_are_saved(lab: Lab, p: Profile) -> None:
    """A Myset keeps the rows that EPM2Mod adds, such as Peaking and Lowest S/S Setting."""
    lab.press(FN)
    want = {name: v for name, (_, v) in ADDED.items()}
    lab.until(lambda: added(lab) == want)
    lab.saw("in the Myset", got := added(lab))
    assert got == want, f"loaded {got}"


def added(lab: Lab) -> dict[str, int]:
    """The values of the rows that EPM2Mod adds."""
    return {name: lab.ask("get", id=i) for name, (i, _) in ADDED.items()}


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=fn_pressed,
    covers=["mysets/change-dropped"],
)
def test_change_inside_a_myset_is_dropped(lab: Lab, p: Profile) -> None:
    """What I change while a Myset is on is gone the next time I load it."""
    lab.ask("put", values={i: v for i, v in SAVED[2].items() if i != 43})
    lab.press(FN)
    assert lab.until(lambda: lab.dial() in PASM_DIALS), "the Myset is still on"
    lab.press(FN)
    is_on(lab, 1)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=fn_pressed,
    covers=["mysets/fn-reassigned"],
)
def test_another_fn_function_leaves_the_myset(lab: Lab, p: Profile) -> None:
    """With Mysets for iAUTO Off, giving Fn another function leaves the Myset."""
    lab.menu(
        "Custom Menu", "Button/Dial", "Button Function", FN_ROW, choose="Preset MF"
    )
    lab.ask("run", ms=1500)
    lab.saw("mode dial", lab.dial())
    assert lab.dial() in PASM_DIALS, f"Myset1 is still on: mode dial {lab.dial()}"


def on_both_buttons(lab: Lab, p: Profile) -> None:
    """Myset1 on both buttons, and on by Fn."""
    ready(lab, p)
    give(lab, 1, fn=1, movie=1)
    lab.press(FN)
    is_on(lab, 1)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=on_both_buttons,
    covers=["mysets/fn-reassigned-other-button"],
)
def test_the_myset_stays_while_a_button_has_it(lab: Lab, p: Profile) -> None:
    """Giving Fn another function keeps the Myset on while the movie button still has it, and that button leaves it."""
    lab.menu(
        "Custom Menu", "Button/Dial", "Button Function", FN_ROW, choose="Preset MF"
    )
    lab.ask("run", ms=1500)
    is_on(lab, 1)
    lab.live_view()
    leaves(lab, MOVIE_BUTTON)


@case(
    "mysets",
    on=EMULATOR,
    not_on_camera="it needs the camera switched off and on",
    given=fn_pressed,
    covers=["mysets/off-on"],
)
def test_the_myset_stays_after_a_restart(lab: Lab, p: Profile) -> None:
    """When I switch the camera off and on, the Myset is still on, and Fn leaves it."""
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json", settled=True)
    is_on(lab, 1)
    leaves(lab, FN)


# ---- refusals


def on_an_unsaved_myset(lab: Lab, p: Profile) -> None:
    """Fn on Myset1, which was never saved."""
    ready(lab, p)
    give(lab, 2, fn=1)
    log_on(lab)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=on_an_unsaved_myset,
    covers=["mysets/unsaved"],
)
def test_fn_ignores_an_unsaved_myset(lab: Lab, p: Profile) -> None:
    """Fn does nothing when its Myset was never saved."""
    nothing_happens(lab, FN, "refused_never_saved")


def in_movie_mode(lab: Lab, p: Profile) -> None:
    """Myset1 on Fn, in movie mode."""
    on_fn(lab, p)
    lab.mode("movie")


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=180,
    given=in_movie_mode,
    covers=["mysets/movie-mode"],
)
def test_fn_does_nothing_in_movie_mode(lab: Lab, p: Profile) -> None:
    """Fn on a Myset does nothing in movie mode."""
    nothing_happens(lab, FN)


def the_other_myset_on(lab: Lab, p: Profile) -> None:
    """Myset1 on Fn, and Myset2 on, by the movie button."""
    ready(lab, p)
    give(lab, 1, 2, fn=1, movie=2)
    log_on(lab)
    lab.press(MOVIE_BUTTON)
    is_on(lab, 2)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=the_other_myset_on,
    covers=["mysets/other-myset-on"],
)
def test_fn_does_not_replace_the_other_myset(lab: Lab, p: Profile) -> None:
    """While the movie button's Myset is on, Fn does not load its own."""
    nothing_happens(lab, FN, "refused_wrong_mode")


def waiting(lab: Lab, p: Profile) -> None:
    """Myset1 on Fn, and interval shooting waiting for the shutter button."""
    on_fn(lab, p)
    lab.menu("Shooting Menu 2", "Time Lapse Settings", choose="On")
    assert lab.ask("gui") >> 8 == INTERVAL_WAIT, "interval shooting does not wait"


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=180,
    given=waiting,
    starts=lambda p: in_pasm(p) and p.clock,
    covers=["mysets/interval-waits"],
)
def test_fn_does_nothing_while_interval_shooting_waits(lab: Lab, p: Profile) -> None:
    """Fn on a Myset does nothing while interval shooting waits for the shutter button."""
    nothing_happens(lab, FN)


def menu_open(lab: Lab, p: Profile) -> None:
    """Myset1 on Fn, with the full menu open."""
    on_fn(lab, p)
    lab.open_menu("Shooting Menu 1")


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=menu_open,
    covers=["mysets/menu-open"],
)
def test_fn_does_nothing_in_the_menu(lab: Lab, p: Profile) -> None:
    """Fn on a Myset does nothing while the menu is open."""
    nothing_happens(lab, FN)


@case(
    "mysets",
    on=EMULATOR,
    not_on_camera="it sets the firmware's own flags in memory",
    given=fn_pressed,
)
def test_fn_does_nothing_while_the_card_is_in_use(lab: Lab, p: Profile) -> None:
    """Fn does nothing while the camera writes a photo or a computer copies a file, and works after that."""
    flags = card_flags(lab)
    assert len(flags) == 2, flags
    for at in flags.values():
        lab.ask("poke", at=at, bytes=[1, 0, 0, 0])
        nothing_happens(lab, FN)
        lab.ask("poke", at=at, bytes=[0, 0, 0, 0])
        leaves(lab, FN)
        lab.press(FN)
        is_on(lab, 1)


# ---- Reset, Basic with a Myset on

#: The nine banks of settings: bank 0 holds the settings from before a Myset, 1 to 8 the saved Mysets.
BANKS, BANK_BYTES = 0x85D4, 4 * 2 * 701


def reset_basic(lab: Lab) -> None:
    """Shooting Menu 1, Reset/Myset, Reset with Basic, Yes, and back to live view."""
    lab.menu("Shooting Menu 1", "Reset/Myset")
    lab.press("RIGHT")
    lab.select("Reset")
    lab.press("OK UP")
    lab.press("OK")
    lab.live_view()
    lab.ask("settle", ms=1500, quiet=500)


def saved_mysets(lab: Lab) -> list[int]:
    """The bytes of the saved Mysets, and which are saved."""
    at = int.from_bytes(
        lab.ask("peek", at=0x603A0E38 + 8 * (BANKS >> 4) + 4, n=4), "little"
    )
    banks: list[int] = lab.ask("peek", at=at + BANK_BYTES, n=8 * BANK_BYTES)
    return banks + [lab.ask("get", id=i) for i in range(1000, 1008)]


def as_reset_without_a_myset(lab: Lab, n: int, load: Callable[[], None]) -> None:
    """Reset Basic with Myset n on leaves the camera as Reset Basic with no Myset on does, now and after off and on, and
    keeps the saved Mysets. ``load`` puts the Myset on."""
    with tempfile.TemporaryDirectory() as folder:
        start, after = Path(folder) / "start.json", Path(folder) / "after.json"
        lab.restart(start, settled=True)
        mine = lab.dial(), lab.table()
        reset_basic(lab)
        want = lab.dial(), lab.table()
        assert want[0] == mine[0] and changed(mine[1], want[1]), "nothing was reset"
        lab.restart(after, settled=True)
        want_on = lab.dial(), lab.table()
        # the same start again, now with the Myset on
        lab.start["state"] = str(start)
        lab.ask("boot", **lab.start)
        lab.started(settled=True)
        load()
        assert lab.until(
            lambda: lab.dial() == MYSET1_DIAL + n - 1
        ), f"Myset{n} is not on"
        lab.live_view()
        mysets = saved_mysets(lab)
        reset_basic(lab)
        got = lab.dial(), lab.table()
        lab.saw("mode dial after Reset Basic", got[0])
        assert got[0] == want[0], f"mode dial {got[0]}, with no Myset on {want[0]}"
        differ = changed(want[1], got[1])
        assert not differ, f"not as with no Myset on: {differ}"
        assert saved_mysets(lab) == mysets, "a saved Myset changed"
        lab.restart(after, settled=True)
        got = lab.dial(), lab.table()
        assert got[0] == want_on[0], f"mode dial {got[0]} after off and on"
        differ = changed(want_on[1], got[1])
        assert not differ, f"after off and on not as with no Myset on: {differ}"
    # the Myset still loads with what was saved
    lab.ask("put", values={FN_FUNCTION: MYSET1 + n - 1})
    lab.press(FN)
    is_on(lab, n)


def my_own_settings(lab: Lab, p: Profile) -> None:
    """My settings, which are neither the defaults nor what the Mysets hold."""
    ready(lab, p)
    lab.ask("put", values={2: 256, 9: 3, 384: 3} | {i: v for i, v in ADDED.values()})


def reset_on_fn(lab: Lab, p: Profile) -> None:
    """My own settings, Myset1 saved, and Fn on it."""
    my_own_settings(lab, p)
    give(lab, 1, fn=1)


@case(
    "mysets",
    on=EMULATOR,
    not_on_camera="it compares with a second start from the same saved state",
    given=reset_on_fn,
    new=True,
    covers=["mysets/reset-basic-row-off"],
)
def test_reset_basic_with_a_myset_on(lab: Lab, p: Profile) -> None:
    """Reset, Basic with a Myset on by Fn leaves the Myset and gives the default settings."""
    as_reset_without_a_myset(lab, 1, lambda: lab.press(FN))


def reset_on_movie_button(lab: Lab, p: Profile) -> None:
    """My own settings, Myset3 saved, and the movie button on it."""
    my_own_settings(lab, p)
    give(lab, 3, movie=3)


@case(
    "mysets",
    on=EMULATOR,
    not_on_camera="it compares with a second start from the same saved state",
    given=reset_on_movie_button,
    new=True,
)
def test_reset_basic_with_a_myset_on_by_the_movie_button(lab: Lab, p: Profile) -> None:
    """Reset, Basic with a Myset on by the movie button leaves the Myset and gives the default settings."""
    as_reset_without_a_myset(lab, 3, lambda: lab.press(MOVIE_BUTTON))


def reset_on_screen(lab: Lab, p: Profile) -> None:
    """My own settings, and Myset2, saved in P, on the mode screen."""
    my_own_settings(lab, p)
    give(lab, 2, screen=True)


@case(
    "mysets",
    on=EMULATOR,
    not_on_camera="it compares with a second start from the same saved state",
    given=reset_on_screen,
    new=True,
    covers=["mysets/reset-basic-row-on"],
)
def test_reset_basic_with_a_myset_on_by_the_mode_screen(lab: Lab, p: Profile) -> None:
    """Reset, Basic with a Myset on by the mode screen leaves the Myset and gives the default settings."""
    as_reset_without_a_myset(lab, 2, lambda: choose(lab, 2))


# ---- on the camera

#: The middle one of the 35 AF targets (setting 85).
MIDDLE_TARGET = 17


@case(
    "mysets",
    on=CAMERA,
    seconds=53,
    shutter=1,
    uses=("film simulations",),
    covers=["mysets/photo"],
)
def test_photo_in_a_myset(c: CameraCase) -> None:
    """A photo that I take with a Myset on has the film simulation and the exposure that I saved in it."""
    lab = c.lab
    have = [n for n in range(1, 5) if lab.ask("get", id=999 + n) == 1]
    # one saved in MF first: another needs light for its autofocus
    usable = [n for n in have if c.myset(n)[43] in (3, 4)]
    usable.sort(key=lambda n: c.myset(n)[291] != MF)
    c.start({MYSETS_FOR_IAUTO: 0, 111: 100, 363: 1, 2: 170})
    if usable:
        n = usable[0]
    else:
        free = [n for n in range(1, 5) if n not in have]
        c.require("a free Myset, or one saved in P or A", bool(free), free)
        n = free[0]
        c.wrote |= {999 + n, 1003 + n}
        lab.menu("Shooting Menu 1", "Reset/Myset", f"Myset{n}", choose="Set")
    values: Mapping[int, int] = c.myset(n)
    c.put({111: 2, 363: 0, 2: 0 if values[2] else 170, FN_FUNCTION: MYSET1 + n - 1})

    def leave() -> None:
        """Fn again, when the Myset is still on."""
        if lab.dial() == MYSET1_DIAL + n - 1:
            lab.press(FN)
            lab.until(lambda: lab.dial() != MYSET1_DIAL + n - 1)

    c.ways_back.append(leave)
    before = lab.ask("get", id=337)
    lab.press(FN)
    lab.until(lambda: lab.dial() == MYSET1_DIAL + n - 1)
    c.require("Fn loads the Myset", lab.dial() == MYSET1_DIAL + n - 1, lab.dial())
    loaded = lab.ask("get", id=337)
    c.put({40: 0, 85: MIDDLE_TARGET})
    c.wrote.add(337)
    if camrecipes.picture_quality(c.env.cam) == "raw":
        c.put({10: 1})  # the film and the exposure are read in a JPEG
    want = {"film": c.film(values[111]), "bias": round(values[2] / 256, 1)}
    c.photo("the photo in the Myset", [want])
    c.measure("the Magnify frame after Fn", loaded, before, True)
    # The camera moves this frame to the AF target when a photo's autofocus locks, and only then: 14 of 14 photos (camera,
    # webcam-19, 2026-12-29). That is stock code (0x7EA353AB) and depends on the light, so do not judge it here
    c.notes["the Magnify frame after the photo"] = lab.ask("get", id=337)
