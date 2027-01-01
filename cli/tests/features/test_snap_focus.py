"""Preset MF on Fn (docs/guide/snap-focus.md)."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path

from cameralab import CameraLab
from fanout import Profile
from feature_checks import (
    FN,
    FN_FUNCTION,
    INTERVAL_WAIT,
    MF,
    MOVIE_BUTTON,
    MOVIE_FUNCTION,
    MYSET1,
    PASM_DIALS,
    PRESET_MF,
    S_AF,
    TIME_LAPSE,
    alive,
    changed,
    focus_mode,
    in_pasm,
    left,
    ready,
    spec,
)
from featurecases import ON_CAMERA, CameraCase, NotRun, case
from featurelab import Lab, eventually

from epm2mod.cammenu import DIALS
from epm2mod.testcases import CAMERA, EMULATOR

#: setting 451 -> the distance Preset MF sends the lens to, in mm.
DISTANCES = {0: 2000, 6: 1000}
#: The tag of the focus mode in use.
IN_USE = 0xC021


def attach(lab: Lab, late: int = 0) -> None:
    """A lens that goes where Preset MF sends it. It answers after ``late`` ms."""
    at = spec("snap-focus")
    asks = [at["LG"], spec("snap-focus-2")["LG2"]]
    lab.ask("lens", ask=asks, reply=at["CB"], focal=17, late=late)


def a_lens(lab: Lab, p: Profile) -> None:
    """Preset MF on Fn, and a lens that goes where it is sent. On the camera, the case before can have left Preset MF on, and
    Fn would then switch it off."""
    ready(lab, p)
    lab.ask("put", values={FN_FUNCTION: PRESET_MF})
    attach(lab)
    if p is ON_CAMERA and lab.ask("peek", at=STATE, n=1)[0]:
        lab.press(FN)
        off = lab.until(lambda: not lab.ask("peek", at=STATE, n=1)[0])
        assert off, "Preset MF is still on from the case before"
        focus_mode(lab, MF)  # as every case starts


def a_lens_in_autofocus(lab: Lab, p: Profile) -> None:
    """As ``a_lens``. The camera, which starts in MF, goes to S-AF."""
    a_lens(lab, p)
    if p is ON_CAMERA:
        focus_mode(lab, S_AF)


def from_autofocus(p: Profile) -> bool:
    """The start settings with an autofocus mode."""
    return p.levels.get("focus mode") != "MF"


@case(
    "snap focus",
    on=EMULATOR,
    not_on_camera="snap focus.lens_goes_to_the_distance measures it with a real lens",
    given=a_lens,
    covers=["snap_focus/fn-moves-lens"],
)
def test_the_lens_is_sent_to_my_distance(lab: Lab, p: Profile) -> None:
    """Fn sends the lens to my Preset MF distance."""
    want = DISTANCES[lab.ask("get", id=451)]
    lab.press(FN)
    lab.until(lambda: lab.ask("peek", at=STATE, n=1)[0] in (1, 2))
    state = lab.ask("peek", at=STATE, n=16)
    target, reached = (int.from_bytes(state[i : i + 4], "little") for i in (8, 12))
    lab.saw("sent to and reached (mm)", (target, reached))
    # 1: the check of the distance waits for the next refreshes of live view, which the lab does not have in S and M
    assert state[0] in (1, 2), f"Preset MF shows an error: state {state[0]}"
    assert (
        target == reached == want
    ), f"sent to {target} mm, reached {reached} mm, not {want}"


@case(
    "snap focus",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=a_lens,
    covers=["snap_focus/fn-mf"],
)
def test_fn_switches_to_mf(lab: Lab, p: Profile) -> None:
    """Fn switches the camera to manual focus."""
    lab.press(FN)
    lab.until(lambda: lab.ask("tag", tag=IN_USE) == MF)
    lab.saw("focus mode in use", lab.ask("tag", tag=IN_USE))
    assert lab.ask("tag", tag=IN_USE) == MF, "the camera is not in MF"


@case(
    "snap focus",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=a_lens_in_autofocus,
    starts=from_autofocus,
    covers=["snap_focus/fn-back"],
)
def test_fn_again_brings_my_autofocus_back(lab: Lab, p: Profile) -> None:
    """Fn again brings my AF mode back."""
    if lab.ask("get", id=291) == MF:
        raise NotRun("the camera starts in MF")
    dial, before = lab.dial(), lab.table()
    lab.press(FN)
    if not lab.until(lambda: lab.ask("tag", tag=IN_USE) == MF):
        raise NotRun("Fn did not switch to MF")
    lab.press(FN)
    left(lab, dial, before)


def in_mf(lab: Lab, p: Profile) -> None:
    """Preset MF on Fn, and AF Mode MF."""
    a_lens(lab, p)
    focus_mode(lab, MF)


@case(
    "snap focus",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=in_mf,
    covers=["snap_focus/fn-back-from-mf"],
)
def test_from_mf_it_goes_to_autofocus(lab: Lab, p: Profile) -> None:
    """When I was in MF already, Fn again goes to autofocus, as Olympus's own MF function does."""
    lab.press(FN)
    on = lab.until(lambda: lab.ask("peek", at=STATE, n=1)[0] == 2)
    assert on, "Preset MF is not on"
    lab.press(FN)
    lab.until(lambda: lab.ask("tag", tag=IN_USE) != MF)
    lab.saw("focus mode in use", lab.ask("tag", tag=IN_USE))
    assert lab.ask("tag", tag=IN_USE) != MF, "the camera stays in MF"


def movie_mode(lab: Lab, p: Profile) -> None:
    """Preset MF on Fn, in movie mode."""
    a_lens(lab, p)
    lab.mode("movie")


@case(
    "snap focus",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=movie_mode,
    covers=["snap_focus/movie-mode"],
)
def test_nothing_in_movie_mode(lab: Lab, p: Profile) -> None:
    """Preset MF does nothing in movie mode."""
    dial, before = lab.dial(), lab.table()
    lab.key(FN, 1500)
    left(lab, dial, before)


def waiting(lab: Lab, p: Profile) -> None:
    """Preset MF on Fn, and interval shooting waiting for the shutter button."""
    a_lens(lab, p)
    lab.menu(*TIME_LAPSE, choose="On")
    assert lab.ask("gui") >> 8 == INTERVAL_WAIT, "interval shooting does not wait"


@case(
    "snap focus",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=waiting,
    starts=lambda p: in_pasm(p) and p.clock,
    new=True,
    covers=["snap_focus/interval-waits"],
)
def test_fn_does_nothing_while_interval_shooting_waits(lab: Lab, p: Profile) -> None:
    """Fn does nothing while interval shooting waits, as Olympus's own MF function, so my AF mode stays."""
    dial, before = lab.dial(), lab.table()
    for _ in range(2):
        lab.key(FN, 1500)
        after = lab.dial(), changed(before, lab.table())
        lab.saw("mode dial and settings after the press", after)
        assert after == (dial, ""), f"mode dial {dial} -> {after[0]}; {after[1]}"


# ---- what ends Preset MF, and what brings it back


def in_p(lab: Lab, p: Profile) -> None:
    """Preset MF on Fn, in P, and the movie button on Myset1, which has S-AF."""
    a_lens(lab, p)
    if lab.dial() != DIALS["P"]:
        lab.mode("P")
    lab.ask("put", values={999 + n: 0 for n in range(1, 9)})
    lab.save_myset(1, {291: S_AF, 677: 0})
    lab.ask("put", values={MOVIE_FUNCTION: MYSET1})


def in_p_in_autofocus(lab: Lab, p: Profile) -> None:
    """As ``in_p``. The camera, which starts in MF, goes to S-AF."""
    in_p(lab, p)
    if p is ON_CAMERA:
        focus_mode(lab, S_AF)


@eventually
def is_on(lab: Lab) -> None:
    """Preset MF is on: the camera is in MF, and the lens has reached my distance."""
    state, mode = lab.ask("peek", at=STATE, n=1), lab.ask("tag", tag=IN_USE)
    at = int.from_bytes(bytes(lab.ask("peek", at=LENS_AT, n=4)), "little")
    want = DISTANCES[lab.ask("get", id=451)]
    if isinstance(lab, CameraLab) and abs(at - want) <= want / 4:
        at = want  # a real lens stops near the distance
    got = {"state": state[0], "the lens is at (mm)": at, "focus mode in use": mode}
    lab.saw("Preset MF", got)
    on = {"state": 2, "the lens is at (mm)": want, "focus mode in use": MF}
    assert got == on, f"Preset MF is not on: {got}, not {on}"


@eventually
def is_off(lab: Lab) -> None:
    """Preset MF is off."""
    assert lab.ask("peek", at=STATE, n=1) == [0], "Preset MF is still on"


def af_mode(lab: Lab) -> list[int]:
    """My AF mode: AF Mode, S-AF+MF and C-AF+TR."""
    return [lab.ask("get", id=i) for i in (291, 672, 677)]


def off_and_on(lab: Lab) -> None:
    """Switch the camera off and on with its lens."""
    with tempfile.TemporaryDirectory() as folder:
        state = Path(folder) / "state.json"
        lab.restart(state, ready=lambda: attach(lab), settled=True)


def a_myset_and_back(lab: Lab) -> None:
    """Load Myset1 with the movie button and leave it with the next press."""
    lab.press(MOVIE_BUTTON)
    assert lab.until(lambda: lab.dial() not in PASM_DIALS), "Myset1 is not on"
    own = lab.until(lambda: lab.ask("tag", tag=IN_USE) != MF)
    assert own, "Myset1's own AF mode is not in use"
    lab.press(MOVIE_BUTTON)
    assert lab.until(lambda: lab.dial() in PASM_DIALS), "Myset1 is still on"


def another_mode_and_back(lab: Lab, mode: str) -> None:
    """Change to another shooting mode and back to P."""
    lab.mode(mode)
    lab.mode("P")


#: What Preset MF comes back after.
KEPT: dict[str, Callable[[Lab], None]] = {
    "off and on": off_and_on,
    "a Myset": a_myset_and_back,
    "SCN": lambda lab: another_mode_and_back(lab, "SCN"),
}


def comes_back(lab: Lab, after: str) -> None:
    """Fn switches Preset MF on. It is on again after ``after``, and Fn brings the AF mode from before it back."""
    mine = af_mode(lab)
    lab.press(FN)
    is_on(lab)
    KEPT[after](lab)
    is_on(lab)
    lab.press(FN)
    is_off(lab)
    if mine[0] == MF:  # then it goes to autofocus: test_from_mf_it_goes_to_autofocus
        back = lab.until(lambda: af_mode(lab)[0] == S_AF)
    else:
        back = lab.until(lambda: af_mode(lab) == mine)
    lab.saw("my AF mode before and after", (mine, af_mode(lab)))
    assert back, f"my AF mode {mine} -> {af_mode(lab)}"


@case(
    "snap focus",
    on=EMULATOR,
    not_on_camera="it needs the camera switched off and on",
    given=in_p,
    new=True,
    covers=["snap_focus/off-on"],
)
def test_it_comes_back_after_off_and_on(lab: Lab, p: Profile) -> None:
    """When I switch the camera off and on, Preset MF is on again, and Fn brings my AF mode back."""
    comes_back(lab, "off and on")


@case(
    "snap focus",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=in_p,
    new=True,
    covers=["snap_focus/myset", "mysets/preset-mf"],
)
def test_it_comes_back_after_a_myset(lab: Lab, p: Profile) -> None:
    """When I load a Myset and leave it, Preset MF is on again, and Fn brings my AF mode back."""
    comes_back(lab, "a Myset")


@case(
    "snap focus",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=in_p,
    new=True,
    covers=["snap_focus/scn-and-back"],
)
def test_it_comes_back_after_scn(lab: Lab, p: Profile) -> None:
    """When I change to SCN and back, Preset MF is on again, and Fn brings my AF mode back."""
    comes_back(lab, "SCN")


# ---- the moment of the press. Live view looks at the mode, its settings and the mark in each refresh, about every 66 ms,
# and a mode change writes them one after the other. The start settings do not matter here, so two starts are enough.


def two_starts(p: Profile) -> bool:
    """One start in autofocus and one in MF."""
    return p.name in ("stock", "pair-01")


@case(
    "snap focus",
    on=EMULATOR,
    not_on_camera="it needs a lens that answers at a chosen moment",
    given=in_p,
    starts=two_starts,
    new=True,
    covers=["snap_focus/myset"],
)
def test_a_myset_at_the_moment_the_lens_arrives(lab: Lab, p: Profile) -> None:
    """When I load a Myset in the moment that the lens reaches my distance, Preset MF is on again after the Myset."""
    lab.press(FN)
    for ms in range(0, 10, 2):
        is_on(lab)
        lab.ask("run", ms=ms)
        a_myset_and_back(lab)
    is_on(lab)


#: Where the firmware has locked the settings to load those of a mode. Set_CameraInfo writes nothing until it unlocks them.
LOCKED = 0x7E700B1A


@case(
    "snap focus",
    on=EMULATOR,
    not_on_camera="it needs a slower firmware",
    given=in_p,
    starts=two_starts,
    new=True,
    covers=["snap_focus/myset"],
)
def test_a_quick_second_press_leaves_the_myset(lab: Lab, p: Profile) -> None:
    """When I load a Myset and leave it at once, Preset MF is on again, also when the camera loads the settings slowly."""
    lab.press(FN)
    is_on(lab)
    lab.ask("slow", at=LOCKED, ms=60)
    for ms in range(60, 240, 30):
        lab.key(MOVIE_BUTTON, ms)
        assert lab.dial() not in PASM_DIALS, "Myset1 is not on"
        lab.key(MOVIE_BUTTON, 1500)
        assert lab.dial() in PASM_DIALS, "Myset1 is still on"
        is_on(lab)


@case(
    "snap focus",
    on=EMULATOR,
    not_on_camera="it needs a lens that answers at a chosen moment",
    given=in_p,
    starts=two_starts,
    new=True,
    covers=["snap_focus/myset", "snap_focus/scn-and-back", "snap_focus/off-on"],
)
def test_a_change_while_the_lens_moves(lab: Lab, p: Profile) -> None:
    """When I load a Myset, change to SCN or switch the camera off while the lens still moves, Preset MF is on again after it."""
    for after in ("a Myset", "SCN", "off and on"):
        attach(lab, late=1500)
        lab.key(FN, 200)
        state = lab.ask("peek", at=STATE, n=16)
        assert (state[0], state[12]) == (1, 0xFE), "the lens does not move"
        KEPT[after](lab)
        lab.ask("run", ms=1500)
        attach(lab)
        alive(
            lab
        )  # live view draws its panel again, and the refreshes check the distance
        is_on(lab)
        lab.press(FN)
        is_off(lab)
        focus_mode(lab, MF if p.levels.get("focus mode") == "MF" else S_AF)


@case(
    "snap focus",
    on=EMULATOR,
    not_on_camera="it needs the camera switched off and on",
    given=in_p,
    starts=two_starts,
    new=True,
    covers=["snap_focus/late-lens", "snap_focus/myset", "snap_focus/scn-and-back"],
)
def test_a_change_before_the_lens_answers(lab: Lab, p: Profile) -> None:
    """When I switch the camera on and change the mode before the lens answers, Preset MF is on after it, with the lens."""
    mine = af_mode(lab)
    for after in ("a Myset", "SCN"):
        lab.press(FN)
        is_on(lab)
        with tempfile.TemporaryDirectory() as folder:
            lab.restart(Path(folder) / "state.json")
        KEPT[after](lab)
        attach(lab)
        alive(lab)
        is_on(lab)
        lab.press(FN)
        is_off(lab)
        if mine[0] != MF:
            assert af_mode(lab) == mine, f"my AF mode {mine} -> {af_mode(lab)}"
        focus_mode(lab, mine[0])


def ends_after(lab: Lab, mode: str) -> None:
    """Preset MF, then another shooting mode and back: my AF mode is there again."""
    mine = af_mode(lab)
    lab.press(FN)
    is_on(lab)
    another_mode_and_back(lab, mode)
    is_off(lab)
    lab.saw("my AF mode before and after", (mine, af_mode(lab)))
    assert af_mode(lab) == mine, f"my AF mode {mine} -> {af_mode(lab)}"


@case(
    "snap focus",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=in_p,
    new=True,
    covers=["snap_focus/pasm-change"],
)
def test_it_ends_in_another_mode(lab: Lab, p: Profile) -> None:
    """When I change from P to A and back, Preset MF is off, and my AF mode is back."""
    ends_after(lab, "A")


@case(
    "snap focus",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=in_p_in_autofocus,
    starts=from_autofocus,
    new=True,
    covers=["snap_focus/movie-and-back"],
)
def test_it_ends_in_movie_mode(lab: Lab, p: Profile) -> None:
    """When I change to movie mode and back, Preset MF is off, and my AF mode is back."""
    ends_after(lab, "movie")


@case(
    "snap focus",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=in_p,
    starts=lambda p: not from_autofocus(p) or p is ON_CAMERA,
    new=True,
    covers=["snap_focus/movie-and-back-mf"],
)
def test_from_mf_it_stays_on_through_movie_mode(lab: Lab, p: Profile) -> None:
    """When I was in MF before the press, Preset MF is still on after movie mode, with the lens at my distance."""
    lab.press(FN)
    is_on(lab)
    another_mode_and_back(lab, "movie")
    is_on(lab)


def my_own_mf(lab: Lab, p: Profile) -> None:
    """As ``in_p``, with AF Mode MF."""
    in_p(lab, p)
    focus_mode(lab, MF)


@case(
    "snap focus",
    on=EMULATOR,
    not_on_camera="it needs the camera switched off and on",
    given=my_own_mf,
    new=True,
    covers=["snap_focus/own-mf"],
)
def test_my_own_mf_is_left_alone(lab: Lab, p: Profile) -> None:
    """In my own MF, no start, Myset or mode change moves the lens or switches Preset MF on."""

    def watch() -> None:
        attach(lab)
        lab.ask("watch", at=spec("snap-focus")["DRIVE"], name="the lens is sent")

    watch()
    lab.ask("events")
    a_myset_and_back(lab)
    for mode in ("SCN", "A", "movie"):
        another_mode_and_back(lab, mode)
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json", ready=watch)
    lab.ask("run", ms=1000)
    sent, mode = lab.ask("events"), lab.ask("tag", tag=IN_USE)
    lab.saw("moves of the lens, focus mode in use", (sent, mode))
    assert not sent, "the lens was moved"
    assert mode == MF, f"focus mode {mode} is in use, not MF"
    assert lab.ask("peek", at=STATE, n=1) == [0], "Preset MF is on"


@case(
    "snap focus",
    on=EMULATOR,
    not_on_camera="it needs the lens off and on",
    given=in_p,
    new=True,
    covers=["snap_focus/late-lens"],
)
def test_it_waits_for_the_lens_after_off_and_on(lab: Lab, p: Profile) -> None:
    """When I switch the camera on without a lens, it stays in MF without an error. With the lens, Preset MF is on."""
    lab.press(FN)
    is_on(lab)
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json")
    state, mode = lab.ask("peek", at=STATE, n=1)[0], lab.ask("tag", tag=IN_USE)
    lab.saw("without a lens: state, focus mode in use", (state, mode))
    assert (state, mode) == (0, MF)
    attach(lab)
    alive(lab)  # live view draws its panel again, as with any press
    is_on(lab)


#: Preset MF's state: byte 0 (1 or 2: on; more: an error such as no lens), the target and the reached distance in mm.
STATE = 0xBE4FD0A8
#: The lens's distance in mm (gen/snap-focus/snap.s OBJDST). ``STATE`` has the one at the lens's reply, and a real lens still
#: moves then (camera task 104).
LENS_AT = 0x604F6588


@case(
    "snap focus",
    on=CAMERA,
    seconds=60,
    covers=["snap_focus/fn-moves-lens"],
)
def test_lens_goes_to_the_distance(c: CameraCase) -> None:
    """Fn moves my real lens to 2 m."""
    lab = c.lab
    c.start({291: 0, 451: 0, 47: 621})
    lab.press(FN)
    lab.until(
        lambda: bool(c.log("snap_check"))
    )  # the firmware's own look at the lens, some refreshes after its reply
    sent, seen = c.log("snap_drive"), c.log("snap_check")
    c.require("the lens takes the distance", bool(sent and seen), [sent, seen])
    c.notes["before the move (mm)"] = sent[-1]["args"]["obj_dst"]
    at = seen[-1]["args"]["obj_dst"]
    c.notes["the lens's distance (mm)"] = at
    want = DISTANCES[0]
    c.measure("the lens is within a quarter of 2 m", abs(at - want) <= want / 4, True)
    lab.press(FN)
    lab.until(lambda: bool(lab.ask("get", id=25) != MF))
