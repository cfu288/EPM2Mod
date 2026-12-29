"""The Debug Log row of Custom Menu J, for developers (docs/dev/logging.md)."""

from __future__ import annotations

from fanout import Profile
from feature_checks import UTILITY, alive, show_custom_menu, with_card
from featurecases import case
from featurelab import Lab

from epm2mod.testcases import EMULATOR

FILE = "/EPM2LOG.BIN"


def off(lab: Lab, p: Profile) -> None:
    """Debug Log Off."""
    show_custom_menu(lab)
    lab.ask("put", values={447: 0})


@case(
    "Debug Log",
    on=EMULATOR,
    not_on_camera="the camera writes the file only with no cable in",
    given=off,
    starts=with_card,
    covers=["debug_log/on-writes"],
)
def test_written_to_the_card(lab: Lab, p: Profile) -> None:
    """With Debug Log On, the camera writes EPM2LOG.BIN to the card."""
    lab.menu("Custom Menu", UTILITY, "Debug Log", choose="On")
    alive(lab)
    assert FILE in lab.ask("files"), "no EPM2LOG.BIN on the card"


@case(
    "Debug Log",
    on=EMULATOR,
    not_on_camera="the camera writes the file only with no cable in",
    given=off,
    starts=lambda p: with_card(p)
    and p.levels.get("Debug Log") != "On"
    and p.name != "test-camera",
    covers=["debug_log/off-no-file"],
)
def test_no_file_when_off(lab: Lab, p: Profile) -> None:
    """With Debug Log Off, the camera writes no log to the card."""
    alive(lab)
    lab.saw("files", [f for f in lab.ask("files") if "LOG" in f])
    assert FILE not in lab.ask("files"), "EPM2LOG.BIN on the card"


@case(
    "Debug Log",
    on=EMULATOR,
    not_on_camera="it needs the card out",
    given=off,
    starts=lambda p: not p.card,
    covers=["debug_log/no-card"],
)
def test_no_card(lab: Lab, p: Profile) -> None:
    """With no card in the camera, Debug Log On leaves the camera working."""
    lab.menu("Custom Menu", UTILITY, "Debug Log", choose="On")
    alive(lab)
