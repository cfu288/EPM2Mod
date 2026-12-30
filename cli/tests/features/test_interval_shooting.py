"""Time Lapse Settings (docs/guide/interval-shooting.md)."""

from __future__ import annotations

import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from fanout import Profile
from feature_checks import (
    INTERVAL_WAIT,
    TIME_LAPSE,
    alive,
    in_pasm,
    left,
    ready,
    show_custom_menu,
)
from featurecases import ON_CAMERA, CameraCase, case
from featurelab import Lab

from epm2mod import camrecipes
from epm2mod.cammenu import DIALS, GRAY
from epm2mod.testcases import CAMERA, EMULATOR


def can_wait(p: Profile) -> bool:
    """The start settings from which interval shooting can start: P, A, S or M, with the clock set."""
    return in_pasm(p) and p.clock


def off(lab: Lab, p: Profile) -> None:
    """Time Lapse Settings Off."""
    ready(lab, p)
    lab.ask("put", values={482: 0})


def on(lab: Lab, p: Profile) -> None:
    """Time Lapse Settings On: the camera waits for the shutter button."""
    off(lab, p)
    lab.menu(*TIME_LAPSE, choose="On")
    assert lab.ask("gui") >> 8 == INTERVAL_WAIT, "the camera does not wait"


def gray(lab: Lab) -> bool:
    """Whether the row Time Lapse Settings is gray or absent."""
    lab.open_menu("Shooting Menu 2")
    rows = [s for i, s, _ in lab.rows() if lab.texts[i] == "Time Lapse Settings"]
    lab.live_view()
    lab.saw("the row's state", rows)
    return not [s for s in rows if s != GRAY]


@case(
    "interval shooting",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=off,
    starts=can_wait,
    covers=["interval_shooting/on"],
)
def test_on_waits_for_the_shutter_button(lab: Lab, p: Profile) -> None:
    """With Time Lapse Settings On, the camera waits for the shutter button."""
    lab.menu(*TIME_LAPSE, choose="On")
    lab.saw("GUI state", hex(lab.ask("gui")))
    assert lab.ask("gui") == 0x5B00, f"GUI state 0x{lab.ask('gui'):04X}"


@case(
    "interval shooting",
    on=(EMULATOR, CAMERA),
    seconds=60,
    given=off,
    starts=can_wait,
    covers=["interval_shooting/off"],
)
def test_off_brings_my_settings_back(lab: Lab, p: Profile) -> None:
    """Time Lapse Settings Off brings back what On had changed, such as the drive mode."""
    dial, before = lab.dial(), lab.table()
    lab.menu(*TIME_LAPSE, choose="On")
    lab.menu(*TIME_LAPSE, choose="Off")
    left(lab, dial, before)


@case(
    "interval shooting",
    on=(EMULATOR, CAMERA),
    seconds=70,
    given=on,
    starts=can_wait,
    covers=["interval_shooting/mode-ends", "camera_api/mode"],
)
def test_another_mode_ends_it(lab: Lab, p: Profile) -> None:
    """A change to iAUTO ends the wait."""
    lab.ask("put", values={442: 0})
    lab.mode("iAUTO")
    lab.saw("Time Lapse Settings", lab.ask("get", id=482))
    assert lab.ask("gui") >> 8 != INTERVAL_WAIT, "the camera still waits"


@case(
    "interval shooting",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=show_custom_menu,
    starts=lambda p: not in_pasm(p) or p is ON_CAMERA,
    covers=["interval_shooting/other-modes"],
)
def test_not_in_other_modes(lab: Lab, p: Profile) -> None:
    """Time Lapse Settings cannot be set in iAUTO, ART, SCN and movie mode."""
    if p is ON_CAMERA:  # it starts in P
        lab.ask("put", values={442: 0})
        lab.mode("SCN")
    assert gray(lab), "the row can be set"


@case(
    "interval shooting",
    on=EMULATOR,
    not_on_camera="it needs a camera whose clock is not set",
    given=show_custom_menu,
    starts=lambda p: in_pasm(p) and not p.clock,
    covers=["interval_shooting/no-clock"],
)
def test_not_without_the_clock(lab: Lab, p: Profile) -> None:
    """Time Lapse Settings cannot be set while the camera's clock is not set."""
    assert gray(lab), "the row can be set"


#: Setting 43 for each of P, A, S and M.
MODES = {"P": 3, "A": 4, "S": 5, "M": 6}


def shooting_mode(lab: Lab) -> tuple[int, int]:
    """The shooting mode of the mode dial's last P, A, S or M, and the mode in use."""
    return lab.ask("get", id=43), lab.ask("get", id=24)


def start_with_it_on(lab: Lab, clock: bool) -> None:
    """Start the camera with Time Lapse Settings stored On, as after a power loss in the wait."""
    # the Mysets off the mode screen, so that its place iAUTO is iAUTO
    lab.ask("load", table={482: [1] * 4, 442: [0] * 4})
    with tempfile.TemporaryDirectory() as folder:
        file = str(Path(folder) / "state.json")
        lab.ask("state", file=file)
        start = lab.start | {"state": file}
        lab.ask("boot", **(start if clock else start | {"rtc": None}))
    lab.ask("run", ms=lab.start_ms)


def starts_normally(lab: Lab, mode: tuple[int, int]) -> None:
    """Live view shows in this shooting mode with Time Lapse Settings Off, and the keys work in the next modes too."""
    lab.live_view()
    after = shooting_mode(lab)
    lab.saw("shooting mode, in use", after)
    assert after == mode, f"shooting mode, in use {after}, before {mode}"
    assert lab.ask("gui") == 0x5100, f"GUI state 0x{lab.ask('gui'):04X}"
    # a change of the mode reads the stored settings again: the row stays Off
    for name in ("A", "iAUTO", "P"):
        lab.mode(name)
        assert lab.dial() == DIALS[name], f"the mode dial is {lab.dial()}, not {name}"
        assert lab.ask("get", id=482) == 0, f"Time Lapse Settings is On in {name}"
    alive(lab)


@case(
    "interval shooting",
    on=EMULATOR,
    not_on_camera="it needs a camera whose clock is not set",
    only_alone=True,
    new=True,
    covers=["interval_shooting/lost-clock"],
)
def test_lost_clock(lab: Lab, p: Profile) -> None:
    """With Time Lapse Settings On and the clock lost, the camera starts in my shooting mode."""
    starts_normally(lab, (MODES[p.dial],) * 2)


@case(
    "interval shooting",
    on=EMULATOR,
    not_on_camera="it needs a camera whose clock is not set",
    only_alone=True,
    new=True,
    covers=["interval_shooting/lost-clock"],
)
def test_lost_clock_in_s(lab: Lab, p: Profile) -> None:
    """With Time Lapse Settings On and the clock lost, the camera starts in S when S is my shooting mode."""
    starts_normally(lab, (MODES[p.dial],) * 2)


@case(
    "interval shooting",
    on=EMULATOR,
    not_on_camera="it needs a camera whose clock is not set",
    given=on,
    starts=can_wait,
    new=True,
    covers=["interval_shooting/lost-clock"],
)
def test_a_lost_clock_ends_the_wait(lab: Lab, p: Profile) -> None:
    """When the power goes while the camera waits and the clock is lost, it starts in my shooting mode, and the row is
    Off."""
    mode = shooting_mode(lab)
    start_with_it_on(lab, clock=False)
    starts_normally(lab, mode)


@case(
    "interval shooting",
    on=EMULATOR,
    not_on_camera="it needs a power cut while the camera waits",
    given=on,
    starts=can_wait,
    new=True,
    covers=["interval_shooting/start-with-clock"],
)
def test_a_start_with_the_clock_keeps_it(lab: Lab, p: Profile) -> None:
    """When the power goes while the camera waits and the clock is set, it starts in my shooting mode with the row On."""
    mode = shooting_mode(lab)
    start_with_it_on(lab, clock=True)
    after = shooting_mode(lab)
    lab.saw("shooting mode, in use", after)
    assert lab.ask("get", id=482) == 1, "Time Lapse Settings is Off"
    assert lab.ask("gui") >> 8 == INTERVAL_WAIT, "the camera does not wait"
    assert after == mode, f"shooting mode, in use {after}, before {mode}"


FRAMES = 3


def sequence(c: CameraCase) -> list[dict[str, Any]]:
    """Set 3 frames at 1 s and press the shutter button once; the photos. The cases of the sequence share it."""
    c.start({483: FRAMES, 484: 0, 485: 1, 486: 0})
    c.wrote |= {482, 487, 489}
    # by its row: only then does the camera take back what it changed for the sequence, such as Rec View
    c.ways_back.append(lambda: c.lab.menu(*TIME_LAPSE, choose="Off"))
    c.lab.menu(*TIME_LAPSE, choose="On")
    c.require(
        "the wait for the shutter button",
        c.lab.ask("gui") == 0x5B00,
        hex(c.lab.ask("gui")),
    )

    # two errors belong to that change (featurecases.screen_change). Stock was not seen to write them; its code for them is
    # the same, byte for byte
    c.leaves_for_usb_screen = True

    def press() -> None:
        """One press, and the wait for the end of the sequence. To ask for new files in it (objsync) throws the camera to its
        USB screen (camera, 2026-12-25)."""
        camrecipes.take_photo(c.env.cam)
        ended = c.lab.until(lambda: bool(c.log("iv_end")), 30)
        c.notes["the sequence ended"] = ended

    return c.take(FRAMES, press)


@case(
    "interval shooting",
    on=CAMERA,
    seconds=60,
    shutter=FRAMES,
    shares="sequence",
    covers=["interval_shooting/start"],
)
def test_takes_my_number_of_frames(c: CameraCase) -> None:
    """I set 3 frames, press the shutter button once, and get 3 photos."""
    made = c.once("sequence", sequence)
    c.measure("photos", len(made), FRAMES)


@case(
    "interval shooting",
    on=CAMERA,
    seconds=0,
    shutter=FRAMES,
    shares="sequence",
    covers=["interval_shooting/interval"],
)
def test_keeps_my_interval(c: CameraCase) -> None:
    """The photos of a sequence are at least my interval of 1 s apart."""
    made = c.once("sequence", sequence)
    c.require("the photos of the sequence", len(made) == FRAMES, len(made))
    form = "%Y:%m:%d %H:%M:%S"
    times = [datetime.strptime(p["taken"], form) for p in made if p.get("taken")]
    gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
    c.notes["seconds between the photos"] = gaps
    c.measure("photos less than 1 s apart", [g for g in gaps if g < 1], [])
