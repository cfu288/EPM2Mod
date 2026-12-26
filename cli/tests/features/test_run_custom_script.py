"""Run Custom Script, the developer's row of Custom Menu J (docs/dev/camera-scripts.md)."""

from __future__ import annotations

from fanout import Profile
from feature_checks import UTILITY, show_custom_menu
from featurecases import NotRun, case
from featurelab import SELECTED, Lab

from epm2mod.testcases import EMULATOR

#: The high byte of the menu's GUI state.
MENU = 0x57
#: The exposure compensation (setting 2) that the card's script sets.
SET = 170


def before(lab: Lab, p: Profile) -> None:
    """The Custom Menu shown, and the exposure compensation at 0."""
    show_custom_menu(lab)
    lab.ask("put", values={2: 0})


def run_script(lab: Lab) -> bool:
    """Run Custom Script On, and close the menu; whether the script did its step."""
    lab.menu("Custom Menu", UTILITY, "Run Custom Script")
    lab.key("RIGHT")
    lab.select("On")
    lab.key("OK", 600)
    # two presses close the menu; then the script starts, and it presses the keys: another one of mine would disturb it
    for _ in range(2):
        lab.key("MENU", 1000)
    done = lab.until(lambda: bool(lab.ask("get", id=2) == SET), 10)
    lab.saw("exposure compensation", lab.ask("get", id=2))
    return done


@case(
    "Run Custom Script",
    on=EMULATOR,
    card="script",
    given=before,
    covers=["run_custom_script/run"],
)
def test_runs_the_script(lab: Lab, p: Profile) -> None:
    """Run Custom Script runs the script on my card."""
    assert run_script(lab), "the script did not set the exposure compensation"


@case(
    "Run Custom Script",
    on=EMULATOR,
    card="script",
    given=before,
    new=True,
    covers=["run_custom_script/end"],
)
def test_ends_on_the_firmware_screen(lab: Lab, p: Profile) -> None:
    """After the script, the camera shows its Firmware row."""
    if not run_script(lab):
        raise NotRun("the script did not run")

    def here() -> list[str]:
        """The selected row of the menu page."""
        return [lab.texts[i] for i, state, _ in lab.rows() if state == SELECTED]

    lab.until(lambda: lab.ask("gui") >> 8 == MENU and here() == ["Firmware"], 15)
    lab.saw("the menu row at the end", here())
    assert here() == ["Firmware"], f"the script ended at {here()}"


@case(
    "Run Custom Script",
    on=EMULATOR,
    card="unstamped script",
    given=before,
    covers=["run_custom_script/unchecked"],
)
def test_refuses_an_unchecked_script(lab: Lab, p: Profile) -> None:
    """A script that the computer did not check for this firmware does not run."""
    assert not run_script(lab), "the script ran"


@case(
    "Run Custom Script",
    on=EMULATOR,
    given=before,
    covers=["run_custom_script/no-script"],
)
def test_no_script_on_the_card(lab: Lab, p: Profile) -> None:
    """With no script on the card, the camera works on."""
    assert not run_script(lab), "a script ran"
