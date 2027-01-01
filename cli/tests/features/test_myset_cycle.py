"""Myset Cycle on Fn: one press for the next saved Myset (experiments/2026-12-14-myset-cycle/NOTES.md)."""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

import webcamlab as web
from cameralab import CameraLab
from fanout import Profile
from feature_checks import (
    FN,
    FN_FUNCTION,
    FN_ROW,
    INTERVAL_WAIT,
    MF,
    MOVIE_BUTTON,
    MYSET1,
    PASM_DIALS,
    PRESET_MF,
    S_AF,
    changed,
    focus_mode,
    in_pasm,
    left,
    log_on,
    ready,
)
from featurecases import CameraCase, case
from featurelab import Lab
from test_mysets import (
    MYSET1_DIAL,
    MYSETS_FOR_IAUTO,
    as_reset_without_a_myset,
    give,
    is_on,
    leaves,
    my_own_settings,
    nothing_happens,
)
from test_snap_focus import IN_USE, attach

from epm2mod import cammovie, camprim, camrecipes
from epm2mod.camera import HOLD, TEXT_TABLE, card_flags
from epm2mod.testcases import CAMERA, EMULATOR

#: Every case here needs this spec, and a build can have Mysets without it (testcases.absent_cases).
SPECS = ("myset-cycle",)
#: The function code of Myset Cycle in settings 47 and 48, and the texts of its name and its help.
CYCLE = 2255
TEXTS = {
    1487: "Myset Cycle",
    1489: "Press for the next saved Myset.\r\nAfter the last one, a press\r\nreturns to your earlier mode.",
}
#: The firmware's movie task: its state number (cammovie.MOV_STATE, cached): 2 ready, 5 a movie starts, 6 it records,
#: 10 and 11 it ends.
MOVIE_STATE, MOVIE_STATES = 0x605B03D0, (5, 6, 10, 11)
#: Setting 111, the Picture Mode; the first ART entry.
PICTURE_MODE, ART1 = 111, 100
BUTTONS = ("Custom Menu", "Button/Dial", "Button Function")


# ---- set-ups


def cycle(
    lab: Lab, p: Profile, *mysets: int, movie: int = 0, screen: bool = False
) -> None:
    """These Mysets saved, before Fn gets Myset Cycle, and the Debug Log On."""
    ready(lab, p)
    give(lab, *mysets, movie=movie, screen=screen)
    lab.ask("put", values={FN_FUNCTION: CYCLE})
    log_on(lab)


def on_cycle(lab: Lab, p: Profile) -> None:
    """Myset1, Myset2 and Myset4 saved, and Fn on Myset Cycle."""
    cycle(lab, p, 1, 2, 4)


def in_myset2(lab: Lab, p: Profile) -> None:
    """Myset2 on, by two presses of Fn."""
    on_cycle(lab, p)
    step(lab, 1)
    step(lab, 2)


# ---- what the photographer does and sees


def step(lab: Lab, n: int) -> None:
    """A press of Fn loads Myset n."""
    lab.press(FN)
    is_on(lab, n)


def refused(lab: Lab, why: str) -> None:
    """Fn changes neither the shooting mode nor a setting, and the log says why."""
    dial, before = lab.dial(), lab.table()
    with lab.expect_event("myset_cycle", outcome=why):
        lab.press(FN)
    after = lab.dial(), changed(before, lab.table())
    lab.saw("mode dial and settings after the press", after)
    assert after == (dial, ""), f"mode dial {dial} -> {after[0]}; {after[1]}"


def text(lab: Lab, number: int) -> str:
    """A text of the menu language in use."""

    def word(at: int) -> int:
        return int.from_bytes(bytes(lab.ask("peek", at=at, n=4)), "little")

    found = bytes(lab.ask("peek", at=word(word(TEXT_TABLE) + 4 * number), n=200))
    return found.decode("utf-16-le", "replace").split("\0")[0]


def hold(lab: Lab, seconds: float) -> None:
    """Hold Fn down, and release it."""
    if isinstance(lab, CameraLab):
        lab.card_free()
        camprim.ui_key(lab.link, camprim.Key.FN, 0)
        lab.wait(seconds)
        camprim.ui_key(lab.link, camprim.Key.FN, 1)
    else:
        lab.ask("down", name=FN)
        lab.ask("run", ms=round(1000 * seconds))
        lab.ask("up", name=FN)
    lab.ask("run", ms=1500)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=120,
    given=on_cycle,
    new=True,
    covers=["myset_cycle/first", "myset_cycle/next", "myset_cycle/back"],
)
def test_fn_goes_through_my_saved_mysets(lab: Lab, p: Profile) -> None:
    """Each press of Fn loads my next saved Myset, and the press after the last one brings my settings back."""
    dial, before = lab.dial(), lab.table()
    for n, outcome in ((1, "into"), (2, "next"), (4, "next")):
        with lab.expect_event("myset_cycle", outcome=outcome):
            lab.press(FN)
        is_on(lab, n)
    with lab.expect_event("myset_cycle", outcome="back"):
        lab.press(FN)
    left(lab, dial, before)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=on_cycle,
    new=True,
    covers=["myset_cycle/choose"],
)
def test_choose_myset_cycle_for_fn(lab: Lab, p: Profile) -> None:
    """Button Function, Fn Function offers Myset Cycle, with its name and its help in every menu language."""
    lab.ask("put", values={FN_FUNCTION: 2000})
    lab.menu(*BUTTONS, FN_ROW, choose="Myset Cycle")
    lab.live_view()
    got = lab.ask("get", id=FN_FUNCTION)
    lab.saw("Fn Function", got)
    assert got == CYCLE, f"Fn Function is {got}"
    texts = {i: text(lab, i) for i in TEXTS}
    assert texts == TEXTS, texts


def in_an_art_entry(lab: Lab, p: Profile) -> None:
    """Fn Function Off, and an ART entry as the Picture Mode. Its rules take effect at a change of the shooting mode."""
    on_cycle(lab, p)
    lab.ask("put", values={FN_FUNCTION: 2000})
    for dial in ("A", "P"):
        lab.ask("put", values={PICTURE_MODE: ART1})
        lab.mode(dial)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=120,
    given=in_an_art_entry,
    new=True,
    covers=["myset_cycle/choose"],
)
def test_choose_myset_cycle_with_a_film_simulation(lab: Lab, p: Profile) -> None:
    """Fn Function offers Myset Cycle also while my Picture Mode is an ART entry, where a film simulation is."""
    lab.menu(*BUTTONS, FN_ROW, choose="Myset Cycle")
    lab.live_view()
    got = lab.ask("get", id=FN_FUNCTION)
    lab.saw("Fn Function", got)
    assert got == CYCLE, f"Fn Function is {got}"


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=on_cycle,
    new=True,
    covers=["mysets/long-press"],
)
def test_a_long_press_is_one_step(lab: Lab, p: Profile) -> None:
    """Fn held for two seconds loads one Myset, as a short press does."""
    hold(lab, 2)
    is_on(lab, 1)


def all_on_screen(lab: Lab, p: Profile) -> None:
    """As ``on_cycle``, with the Mysets on the mode screen."""
    cycle(lab, p, 1, 2, 4, screen=True)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=120,
    given=all_on_screen,
    new=True,
    covers=["myset_cycle/from-screen"],
)
def test_fn_goes_on_from_the_mode_screen(lab: Lab, p: Profile) -> None:
    """Fn goes on from a Myset that I chose on the mode screen, and then brings my settings back."""
    dial, before = lab.dial(), lab.table()
    lab.myset(2)
    is_on(lab, 2)
    lab.live_view()
    step(lab, 4)
    lab.press(FN)
    left(lab, dial, before)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=120,
    given=all_on_screen,
    new=True,
    covers=["mysets/screen-off"],
)
def test_the_mode_screen_leaves_the_cycle(lab: Lab, p: Profile) -> None:
    """MENU, OK leaves a Myset that Fn loaded with Myset Cycle, and brings my settings back."""
    dial, before = lab.dial(), lab.table()
    step(lab, 1)
    step(lab, 2)
    lab.press("MENU")
    lab.press("OK")
    left(lab, dial, before)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=120,
    given=in_myset2,
    new=True,
    covers=["mysets/menu-playback", "mysets/fn-reassigned"],
)
def test_the_myset_stays_until_fn_gets_another_function(lab: Lab, p: Profile) -> None:
    """A Myset that Myset Cycle loaded stays on after a menu, and giving Fn another function leaves it."""
    lab.open_menu("Shooting Menu 1")
    lab.live_view()
    lab.ask("run", ms=1500)
    is_on(lab, 2)
    lab.menu(*BUTTONS, FN_ROW, choose="Preset MF")
    lab.live_view()
    lab.until(lambda: lab.dial() in PASM_DIALS)
    lab.saw("mode dial", lab.dial())
    assert lab.dial() in PASM_DIALS, f"Myset2 is still on: mode dial {lab.dial()}"


def myset1_on_movie_button(lab: Lab, p: Profile) -> None:
    """As ``on_cycle``, with Myset1 on the movie button."""
    cycle(lab, p, 1, 2, 4, movie=1)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=120,
    given=myset1_on_movie_button,
    new=True,
    covers=["myset_cycle/other-button", "mysets/other-myset-on"],
)
def test_fn_goes_on_from_the_movie_button(lab: Lab, p: Profile) -> None:
    """Fn goes on from the Myset that the movie button loaded. The movie button then does nothing, until its Myset is on."""
    lab.press(MOVIE_BUTTON)
    is_on(lab, 1)
    step(lab, 2)
    nothing_happens(lab, MOVIE_BUTTON, "refused_wrong_mode")


@case(
    "mysets",
    on=EMULATOR,
    not_on_camera="it needs the camera switched off and on",
    given=in_myset2,
    new=True,
    covers=["mysets/off-on"],
)
def test_the_cycle_goes_on_after_a_restart(lab: Lab, p: Profile) -> None:
    """When I switch the camera off and on, the Myset is still on, and Fn goes on from there."""
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json", settled=True)
    is_on(lab, 2)
    step(lab, 4)
    leaves(lab, FN)


def preset_mf_on(lab: Lab, p: Profile) -> None:
    """Preset MF on, by Fn, from S-AF in P. Then Fn gets Myset Cycle."""
    cycle(lab, p, 1)
    if not isinstance(lab, CameraLab):
        attach(lab)
    focus_mode(lab, S_AF)
    lab.ask("put", values={FN_FUNCTION: PRESET_MF})
    lab.press(FN)
    assert lab.until(lambda: lab.ask("tag", tag=IN_USE) == MF), "Preset MF is not on"
    lab.menu(*BUTTONS, FN_ROW, choose="Myset Cycle")
    lab.live_view()
    assert lab.ask("tag", tag=IN_USE) == MF, "Preset MF went off with Fn's function"


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=150,
    given=preset_mf_on,
    new=True,
    covers=["mysets/preset-mf"],
)
def test_preset_mf_comes_back_after_the_cycle(lab: Lab, p: Profile) -> None:
    """Preset MF is on again after the last Myset, and Fn set to Preset MF brings my autofocus back."""
    step(lab, 1)
    leaves(lab, FN)
    assert lab.until(lambda: lab.ask("tag", tag=IN_USE) == MF), "Preset MF is off"
    lab.ask("put", values={FN_FUNCTION: PRESET_MF})
    lab.press(FN)
    lab.until(lambda: lab.ask("tag", tag=IN_USE) == S_AF)
    lab.saw("focus mode in use", lab.ask("tag", tag=IN_USE))
    assert lab.ask("tag", tag=IN_USE) == S_AF, "the autofocus is not back"


def my_own_cycle(lab: Lab, p: Profile) -> None:
    """My own settings, Myset1 and Myset2 saved, and Fn on Myset Cycle."""
    my_own_settings(lab, p)
    give(lab, 1, 2)
    lab.ask("put", values={FN_FUNCTION: CYCLE})


@case(
    "mysets",
    on=EMULATOR,
    not_on_camera="it compares with a second start from the same saved state",
    given=my_own_cycle,
    new=True,
    covers=["mysets/reset-basic-row-off"],
)
def test_reset_basic_in_the_cycle(lab: Lab, p: Profile) -> None:
    """Reset, Basic with a Myset on by Myset Cycle leaves the Myset and gives the default settings."""

    def load() -> None:
        """Myset2, by two presses."""
        step(lab, 1)
        step(lab, 2)

    as_reset_without_a_myset(lab, 2, load)


# ---- refusals


def none_to_cycle(lab: Lab, p: Profile) -> None:
    """No Myset saved, and Fn on Myset Cycle."""
    cycle(lab, p)


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=none_to_cycle,
    new=True,
    covers=["mysets/unsaved"],
)
def test_fn_does_nothing_without_a_saved_myset(lab: Lab, p: Profile) -> None:
    """Myset Cycle does nothing when I saved no Myset."""
    refused(lab, "refused_none_saved")


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=180,
    given=on_cycle,
    new=True,
    covers=["mysets/iauto-art-scn"],
)
def test_the_cycle_starts_only_from_my_modes(lab: Lab, p: Profile) -> None:
    """Myset Cycle does nothing in iAUTO, ART and SCN."""
    for mode in ("iAUTO", "ART", "SCN"):
        lab.mode(mode)
        lab.live_view()
        nothing_happens(lab, FN)


def cycle_in_movie_mode(lab: Lab, p: Profile) -> None:
    """Fn on Myset Cycle, in movie mode."""
    on_cycle(lab, p)
    lab.mode("movie")


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=180,
    given=cycle_in_movie_mode,
    new=True,
    covers=["mysets/movie-mode"],
)
def test_no_cycle_in_movie_mode(lab: Lab, p: Profile) -> None:
    """Myset Cycle does nothing in movie mode."""
    nothing_happens(lab, FN)


def cycle_waits(lab: Lab, p: Profile) -> None:
    """Fn on Myset Cycle, and interval shooting waiting for the shutter button."""
    on_cycle(lab, p)
    lab.menu("Shooting Menu 2", "Time Lapse Settings", choose="On")
    assert lab.ask("gui") >> 8 == INTERVAL_WAIT, "interval shooting does not wait"


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=180,
    given=cycle_waits,
    starts=lambda p: in_pasm(p) and p.clock,
    new=True,
    covers=["mysets/interval-waits"],
)
def test_no_cycle_while_interval_shooting_waits(lab: Lab, p: Profile) -> None:
    """Myset Cycle does nothing while interval shooting waits for the shutter button."""
    nothing_happens(lab, FN)


def cycle_in_menu(lab: Lab, p: Profile) -> None:
    """Fn on Myset Cycle, with the full menu open."""
    on_cycle(lab, p)
    lab.open_menu("Shooting Menu 1")


@case(
    "mysets",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=cycle_in_menu,
    new=True,
    covers=["mysets/menu-open"],
)
def test_no_cycle_in_the_menu(lab: Lab, p: Profile) -> None:
    """Myset Cycle does nothing while the menu is open."""
    nothing_happens(lab, FN)


@case(
    "mysets",
    on=EMULATOR,
    not_on_camera="it sets the firmware's own flags in memory",
    given=in_myset2,
    new=True,
)
def test_no_cycle_while_the_card_is_in_use(lab: Lab, p: Profile) -> None:
    """Myset Cycle does nothing while the camera writes a photo or a computer copies a file, and goes on after that."""
    for at in card_flags(lab).values():
        lab.ask("poke", at=at, bytes=[1, 0, 0, 0])
        refused(lab, "refused_checks")
        lab.ask("poke", at=at, bytes=[0, 0, 0, 0])
    step(lab, 4)


@case(
    "mysets",
    on=EMULATOR,
    not_on_camera="it sets the firmware's own state in memory; mysets.fn_does_nothing_while_a_movie_records records one",
    given=on_cycle,
    new=True,
    covers=["mysets/movie-records"],
)
def test_no_cycle_while_a_movie_starts_or_ends(lab: Lab, p: Profile) -> None:
    """Myset Cycle does nothing from the start of a movie until it is saved, and works after that."""
    ready_state = lab.ask("peek", at=MOVIE_STATE, n=4)
    for state in MOVIE_STATES:
        lab.ask("poke", at=MOVIE_STATE, bytes=[state, 0, 0, 0])
        refused(lab, "refused_movie")
    lab.ask("poke", at=MOVIE_STATE, bytes=ready_state)
    step(lab, 1)


@case(
    "mysets",
    on=EMULATOR,
    not_on_camera="it sets the firmware's own state in memory; mysets.fn_does_nothing_while_a_movie_records records one",
    given=on_cycle,
    new=True,
    covers=["mysets/movie-records"],
)
def test_no_myset_while_a_movie_starts_or_ends(lab: Lab, p: Profile) -> None:
    """Fn on Myset1 does nothing from the start of a movie until it is saved, and works after that."""
    lab.ask("put", values={FN_FUNCTION: MYSET1})
    ready_state = lab.ask("peek", at=MOVIE_STATE, n=4)
    for state in MOVIE_STATES:
        lab.ask("poke", at=MOVIE_STATE, bytes=[state, 0, 0, 0])
        refused(lab, "refused_movie")
    lab.ask("poke", at=MOVIE_STATE, bytes=ready_state)
    step(lab, 1)
    leaves(lab, FN)


@case(
    "mysets",
    on=CAMERA,
    seconds=100,
    movie=True,
    covers=["mysets/movie-records"],
)
def test_fn_does_nothing_while_a_movie_records(c: CameraCase) -> None:
    """Fn on Myset Cycle does nothing right after the movie button and while the movie records, and the movie is saved whole."""
    link, cam, lab = c.env.link, c.env.cam, c.lab
    have = [n for n in range(1, 5) if lab.ask("get", id=999 + n) == 1]
    c.start({**cammovie.RECORD_SETTINGS, FN_FUNCTION: CYCLE, MYSETS_FOR_IAUTO: 0})
    if not have:  # with no Myset saved, Fn would do nothing anyway
        c.wrote |= {1000, 1004}
        lab.menu("Shooting Menu 1", "Reset/Myset", "Myset1", choose="Set")
        lab.live_view()
    before = web.movies(link)
    recorder = cammovie.MovieRecorder(link, cam)
    recorder._wait_state(cammovie.RECORD_STATES, cammovie.LIVE_WAIT)
    recorder._rearm()  # live view was open before the button got this function
    dial = lab.dial()

    def leave() -> None:
        """End a movie that still records, and go to P when Fn loaded a Myset after all."""
        if recorder.running():
            recorder._press("stop (a movie)")
            camrecipes.wait_card_idle(cam, 30.0)
        if lab.dial() != dial:
            lab.mode("P")

    c.ways_back.append(leave)

    def press(key: camprim.Key) -> None:
        """A short press, without the wait for the card that ``lab.press`` has."""
        camprim.ui_key(link, key, 0)
        lab.wait(HOLD)
        camprim.ui_key(link, key, 1)

    c.env.expect(1, ("MOV",))
    # the GUI shows the movie up to half a second after the press (cammovie.py, R1d), so Fn follows at once
    press(camprim.Key.MOVIE)
    began = time.monotonic()
    press(camprim.Key.FN)
    # the first frame can come more than a second after the press
    c.require("the movie records", lab.until(recorder.running, 10), "no new frame")
    c.measure("mode dial after Fn at the start", lab.dial(), dial)
    lab.wait(2)
    press(camprim.Key.FN)
    lab.wait(2)
    c.measure("mode dial after Fn in the movie", lab.dial(), dial)
    c.measure("the movie still records", recorder.running(), True)
    recorder._press("stop (a movie)")
    took = time.monotonic() - began
    press(camprim.Key.FN)
    lab.wait(1)
    c.measure("mode dial after Fn at the end", lab.dial(), dial)
    lab.until(lambda: len(web.movies(link)) > len(before), 30)
    camrecipes.wait_card_idle(cam, 30.0)
    new = {n: v for n, v in web.movies(link).items() if n not in before}
    c.measure("new movies", len(new), 1)
    moved = c.env.move({handle: (name, size) for name, (handle, size) in new.items()})
    for name, copy in moved.items():
        c.check(
            "the movie",
            cammovie.movie_verdicts(new[name][1], took, copy.read_bytes()),
        )
