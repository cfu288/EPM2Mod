"""Run Custom Script, the developer's row of Custom Menu J (docs/dev/camera-scripts.md)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from fanout import Profile
from feature_checks import (
    FN,
    FN_FUNCTION,
    MYSET1,
    UTILITY,
    in_pasm,
    show_custom_menu,
)
from featurecases import NotRun, case
from featurelab import Lab

from epm2mod.cammenu import PICKER, ROWS, SELECTED
from epm2mod.testcases import EMULATOR

#: The high byte of the menu's GUI state.
MENU = 0x57
#: The exposure compensation (setting 2) that the card's script sets.
SET = 170


#: The setting with the shooting mode in use.
IN_USE = 24


def in_every_mode(p: Profile) -> bool:
    """The start settings in every shooting mode but movie mode, in which no script starts."""
    return p.dial != "movie"


def in_p(p: Profile) -> bool:
    """The start settings in P, from which the script's keys choose movie mode."""
    return p.dial == "P"


def as_released(p: Profile) -> bool:
    """The start settings for which the last release has a result."""
    return not p.levels


def before(lab: Lab, p: Profile) -> None:
    """The Custom Menu shown, and the exposure compensation at 0."""
    show_custom_menu(lab)
    lab.ask("put", values={2: 0})


def run_script(lab: Lab) -> bool:
    """Run Custom Script On, and close the menu; whether the script did its step."""
    lab.menu("Custom Menu", UTILITY, "Run Custom Script")
    lab.press("RIGHT", opens=[*ROWS, PICKER])
    lab.select("On")
    lab.press("OK")
    # two presses close the menu; then the script starts, and it presses the keys: another one of mine would disturb it
    for _ in range(2):
        lab.key("MENU", 1000)
    done = lab.until(lambda: bool(lab.ask("get", id=2) == SET), 10)
    lab.saw("exposure compensation", lab.ask("get", id=2))
    return done


@case(
    "Run Custom Script",
    on=EMULATOR,
    not_on_camera="the end of a script starts the camera again, which ends the session over the cable",
    card="script",
    given=before,
    starts=as_released,
    covers=["run_custom_script/run"],
)
def test_runs_the_script(lab: Lab, p: Profile) -> None:
    """Run Custom Script runs the script on my card."""
    assert run_script(lab), "the script did not set the exposure compensation"


def ends_on_firmware(lab: Lab) -> None:
    """The menu is open with the cursor on Firmware, and then MENU goes back to live view."""

    def here() -> list[str]:
        """The selected row of the menu page."""
        return [lab.texts[i] for i, state, _ in lab.rows() if state == SELECTED]

    lab.until(lambda: lab.ask("gui") >> 8 == MENU and here() == ["Firmware"], 20)
    lab.saw("the menu row at the end", here())
    assert here() == ["Firmware"], f"the script ended at {here()}"
    lab.live_view()


def keeps_the_mode(lab: Lab, ran: bool = True) -> None:
    """Run Custom Script On: the script on the card runs, or not. Then the Firmware screen shows, and the shooting mode
    is as before."""
    mode = lab.dial(), lab.ask("get", id=IN_USE)
    if run_script(lab) != ran:
        raise NotRun("the script did not run" if ran else "a script ran")
    ends_on_firmware(lab)
    after = lab.dial(), lab.ask("get", id=IN_USE)
    lab.saw("shooting mode, in use", after)
    assert after == mode, f"shooting mode {after}, before {mode}"


@case(
    "Run Custom Script",
    on=EMULATOR,
    not_on_camera="the end of a script starts the camera again, which ends the session over the cable",
    card="script",
    given=before,
    starts=as_released,
    new=True,
    covers=["run_custom_script/end"],
)
def test_ends_on_the_firmware_screen(lab: Lab, p: Profile) -> None:
    """After the script, the camera shows its Firmware row and keeps my shooting mode."""
    keeps_the_mode(lab)


@case(
    "Run Custom Script",
    on=EMULATOR,
    not_on_camera="the end of a script starts the camera again, which ends the session over the cable",
    card="script",
    given=before,
    starts=in_every_mode,
    new=True,
    covers=["run_custom_script/end", "run_custom_script/other-mode"],
)
def test_ends_well_in_every_mode(lab: Lab, p: Profile) -> None:
    """In every shooting mode but movie, the camera shows its Firmware row after the script and keeps the mode."""
    keeps_the_mode(lab)


def myset_on(lab: Lab, p: Profile) -> None:
    """Myset1 on, by Fn: it holds S."""
    before(lab, p)
    lab.ask("put", values={1000 + n: 0 for n in range(8)})
    lab.save_myset(1, {2: 0, 24: 5, 43: 5, 447: 1, 448: 0})
    lab.ask("put", values={FN_FUNCTION: MYSET1})
    lab.key(FN, 1500)
    assert lab.dial() == 53, f"Myset1 is not on: mode dial {lab.dial()}"


@case(
    "Run Custom Script",
    on=EMULATOR,
    not_on_camera="the end of a script starts the camera again, which ends the session over the cable",
    card="script",
    given=myset_on,
    starts=in_pasm,
    new=True,
    covers=["run_custom_script/in-myset"],
)
def test_keeps_the_myset(lab: Lab, p: Profile) -> None:
    """With a Myset on, the camera shows its Firmware row after the script, and the Myset stays on."""
    keeps_the_mode(lab)


@case(
    "Run Custom Script",
    on=EMULATOR,
    not_on_camera="the end of a script starts the camera again, which ends the session over the cable",
    given=before,
    starts=in_every_mode,
    new=True,
    covers=["run_custom_script/no-script-screen"],
)
def test_shows_the_firmware_screen_without_a_script(lab: Lab, p: Profile) -> None:
    """With no script on the card, the camera shows its Firmware row and keeps my shooting mode."""
    keeps_the_mode(lab, ran=False)


@case(
    "Run Custom Script",
    on=EMULATOR,
    not_on_camera="the end of a script starts the camera again, which ends the session over the cable",
    card="script into movie mode",
    given=before,
    starts=in_p,
    new=True,
    covers=["run_custom_script/ends-in-movie-mode"],
)
def test_ends_from_movie_mode(lab: Lab, p: Profile) -> None:
    """After a script that ends in movie mode, the camera shows its Firmware row and stays in movie mode."""
    run_script(lab)
    assert lab.until(lambda: lab.dial() == 10), f"mode dial {lab.dial()}, not movie"
    ends_on_firmware(lab)
    assert lab.dial() == 10, f"mode dial {lab.dial()}, not movie"


def with_stand_in_pictures(lab: Lab, p: Profile) -> None:
    """The camera started with the lab's stand-in for playback's pictures."""
    before(lab, p)
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json", noPictures=True)
    before(lab, p)


@case(
    "Run Custom Script",
    on=EMULATOR,
    not_on_camera="the end of a script starts the camera again, which ends the session over the cable",
    card="script into playback",
    given=with_stand_in_pictures,
    starts=in_pasm,
    new=True,
    covers=["run_custom_script/ends-in-playback"],
)
def test_ends_from_playback(lab: Lab, p: Profile) -> None:
    """After a script that ends in playback, the camera shows its Firmware row and keeps my shooting mode."""
    keeps_the_mode(lab)


@case(
    "Run Custom Script",
    on=EMULATOR,
    not_on_camera="the end of a script starts the camera again, which ends the session over the cable",
    card="unstamped script",
    given=before,
    starts=as_released,
    covers=["run_custom_script/unchecked"],
)
def test_refuses_an_unchecked_script(lab: Lab, p: Profile) -> None:
    """A script that the computer did not check for this firmware does not run."""
    assert not run_script(lab), "the script ran"


@case(
    "Run Custom Script",
    on=EMULATOR,
    not_on_camera="the end of a script starts the camera again, which ends the session over the cable",
    given=before,
    starts=as_released,
    covers=["run_custom_script/no-script"],
)
def test_no_script_on_the_card(lab: Lab, p: Profile) -> None:
    """With no script on the card, the camera works on."""
    assert not run_script(lab), "a script ran"
