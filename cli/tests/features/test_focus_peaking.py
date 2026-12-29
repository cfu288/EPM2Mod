"""Focus peaking (docs/guide/focus-peaking.md)."""

from __future__ import annotations

import time

from cameralab import CameraLab
from fanout import Profile
from feature_checks import S_AF, alive, focus_mode, show_custom_menu
from featurecases import MF, CameraCase, case
from featurelab import Lab

from epm2mod.testcases import CAMERA, EMULATOR

#: The end of the live-view parameters' refresh, where the peaking latch runs, and where that routine returns to.
LATCH, LATCH_END = 0x7E6ECF91, 0x7E6C33F5
#: The latch's words: lines on, and their color.
LINES, OFF, RED = 0x602BE8C4, 1, 2


def in_mf(lab: Lab, p: Profile) -> None:
    """Peaking Red, and AF Mode MF, which takes effect at a change of the shooting mode."""
    show_custom_menu(lab)
    focus_mode(lab, MF)
    lab.ask("put", values={458: RED})


def in_af(lab: Lab, p: Profile) -> None:
    """Peaking Red, and S-AF."""
    show_custom_menu(lab)
    focus_mode(lab, S_AF)
    lab.ask("put", values={458: RED})


def lines(lab: Lab) -> tuple[int, int]:
    """What the next refresh of live view asks for: (lines on, their color)."""
    # A rehearsal of the camera case drives the emulator through a stand-in cable, whose lab it is.
    emulator: Lab | None = (
        getattr(lab.link, "lab", None) if isinstance(lab, CameraLab) else lab
    )
    if emulator:
        emulator.ask("piece", at=LATCH, to=LATCH_END, stack={32: LATCH_END})
    else:
        time.sleep(0.5)  # a camera refreshes live view by itself
    on, _, _, color = lab.ask("peek", at=LINES, n=4)
    lab.saw("lines on, color", (on, color))
    return on, color


@case(
    "focus peaking",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=in_mf,
    covers=["focus_peaking/mf-on"],
)
def test_lines_in_mf(lab: Lab, p: Profile) -> None:
    """In MF, live view has the peaking lines in the color I chose."""
    assert lines(lab) == (1, RED), "no red lines"


@case(
    "focus peaking",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=in_mf,
    covers=["focus_peaking/menu"],
)
def test_lines_after_a_menu(lab: Lab, p: Profile) -> None:
    """The lines are there again after I open and close a menu."""
    alive(lab)
    assert lines(lab)[0] == 1, "no lines"


@case(
    "focus peaking",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=in_af,
    covers=["focus_peaking/autofocus"],
)
def test_no_lines_in_autofocus(lab: Lab, p: Profile) -> None:
    """With autofocus, live view has no lines."""
    assert lines(lab)[0] == 0, "lines in S-AF"


def off_in_mf(lab: Lab, p: Profile) -> None:
    """Peaking Off, in MF."""
    in_mf(lab, p)
    lab.ask("put", values={458: OFF})


@case(
    "focus peaking",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=off_in_mf,
    covers=["focus_peaking/peaking-off"],
)
def test_no_lines_when_off(lab: Lab, p: Profile) -> None:
    """With Peaking Off, live view has no lines in MF."""
    assert lines(lab)[0] == 0, "lines with Peaking Off"


#: How long the cases watch live view (s), the least peaking records (one per 8 frames: 38 in 30 s on 2026-12-11) and
#: the most film_stage records in that time (one per change; one per frame was the fault that GATE of release-1 found).
WATCH, LEAST, MOST = 6, 3, 24


def watch(c: CameraCase) -> dict[str, int]:
    """Live view with the lines on for ``WATCH`` s: the new records of each kind."""
    c.start({458: RED})
    c.require("MF", c.lab.ask("get", id=25) == MF, c.lab.ask("get", id=25))
    before = {name: len(c.log(name)) for name in ("pk_stats", "film_stage")}
    for _ in range(WATCH):
        c.lab.wait(1)
        c.log("")
    return {name: len(c.log(name)) - n for name, n in before.items()}


@case(
    "focus peaking",
    on=CAMERA,
    seconds=25,
    shares="watch",
    camera_only=("lines drawn",),
    covers=["focus_peaking/mf-on"],
)
def test_lines_on_live_view(c: CameraCase) -> None:
    """In MF the camera draws the peaking lines on real live view all the time."""
    found = c.once("watch", watch)
    c.notes["records"] = found
    c.measure(
        f"lines drawn at least {LEAST} times in {WATCH} s",
        found["pk_stats"] >= LEAST,
        True,
    )


@case(
    "focus peaking",
    on=CAMERA,
    seconds=0,
    shares="watch",
    covers=["focus_peaking/log"],
)
def test_the_log_is_not_flooded(c: CameraCase) -> None:
    """While the lines are on, the Debug Log does not fill with the same record."""
    found = c.once("watch", watch)
    c.notes["records"] = found
    c.measure(
        f"at most {MOST} film_stage records in {WATCH} s",
        found["film_stage"] <= MOST,
        True,
    )
