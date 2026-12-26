"""Preset MF on Fn (docs/guide/snap-focus.md)."""

from __future__ import annotations

from fanout import Profile
from feature_checks import (
    FN,
    FN_FUNCTION,
    MF,
    PRESET_MF,
    TIME_LAPSE,
    focus_mode,
    left,
    ready,
    spec,
)
from featurecases import CameraCase, NotRun, case
from featurelab import Lab

from epm2mod.testcases import CAMERA, EMULATOR, RELEASE

#: setting 451 -> the distance Preset MF sends the lens to, in mm.
DISTANCES = {0: 2000, 6: 1000}
#: The tag of the focus mode in use.
IN_USE = 0xC021


def a_lens(lab: Lab, p: Profile) -> None:
    """Preset MF on Fn, and a lens that goes where it is sent."""
    ready(lab, p)
    lab.ask("put", values={FN_FUNCTION: PRESET_MF})
    at = spec("snap-focus")
    lab.ask("lens", ask=at["LG"], reply=at["CB"], focal=17)


def from_autofocus(p: Profile) -> bool:
    """The start settings with an autofocus mode."""
    return p.levels.get("focus mode") != "MF"


@case("snap focus", on=EMULATOR, given=a_lens, covers=["snap_focus/fn-moves-lens"])
def test_the_lens_is_sent_to_my_distance(lab: Lab, p: Profile) -> None:
    """Fn sends the lens to my Preset MF distance."""
    want = DISTANCES[lab.ask("get", id=451)]
    lab.key(FN, 1500)
    state = lab.ask("peek", at=STATE, n=16)
    target, reached = (int.from_bytes(state[i : i + 4], "little") for i in (8, 12))
    lab.saw("sent to and reached (mm)", (target, reached))
    # 1: the check of the distance waits for the next refreshes of live view, which the lab does not have in S and M
    assert state[0] in (1, 2), f"Preset MF shows an error: state {state[0]}"
    assert (
        target == reached == want
    ), f"sent to {target} mm, reached {reached} mm, not {want}"


@case("snap focus", on=EMULATOR, given=a_lens, covers=["snap_focus/fn-mf"])
def test_fn_switches_to_mf(lab: Lab, p: Profile) -> None:
    """Fn switches the camera to manual focus."""
    lab.key(FN, 1500)
    lab.saw("focus mode in use", lab.ask("tag", tag=IN_USE))
    assert lab.ask("tag", tag=IN_USE) == MF, "the camera is not in MF"


@case(
    "snap focus",
    on=EMULATOR,
    given=a_lens,
    starts=from_autofocus,
    covers=["snap_focus/fn-back"],
)
def test_fn_again_brings_my_autofocus_back(lab: Lab, p: Profile) -> None:
    """Fn again brings my AF mode back."""
    if lab.ask("get", id=291) == MF:
        raise NotRun("the camera starts in MF")
    dial, before = lab.dial(), lab.table()
    lab.key(FN, 1500)
    if lab.ask("tag", tag=IN_USE) != MF:
        raise NotRun("Fn did not switch to MF")
    lab.key(FN, 1500)
    left(lab, dial, before)


def in_mf(lab: Lab, p: Profile) -> None:
    """Preset MF on Fn, and AF Mode MF."""
    a_lens(lab, p)
    focus_mode(lab, MF)


@case("snap focus", on=EMULATOR, given=in_mf, covers=["snap_focus/fn-back-from-mf"])
def test_from_mf_it_goes_to_autofocus(lab: Lab, p: Profile) -> None:
    """When I was in MF already, Fn again goes to autofocus, as Olympus's own MF function does."""
    lab.key(FN, 1500)
    lab.key(FN, 1500)
    lab.saw("focus mode in use", lab.ask("tag", tag=IN_USE))
    assert lab.ask("tag", tag=IN_USE) != MF, "the camera stays in MF"


def movie_mode(lab: Lab, p: Profile) -> None:
    """Preset MF on Fn, in movie mode."""
    a_lens(lab, p)
    lab.mode("movie")


@case("snap focus", on=EMULATOR, given=movie_mode, covers=["snap_focus/movie-mode"])
def test_nothing_in_movie_mode(lab: Lab, p: Profile) -> None:
    """Preset MF does nothing in movie mode."""
    dial, before = lab.dial(), lab.table()
    lab.key(FN, 1500)
    left(lab, dial, before)


def in_c_af_while_waiting(lab: Lab, p: Profile) -> None:
    """Preset MF on Fn, with C-AF, while interval shooting waits."""
    show = lab.dial()
    lab.ask("put", values={FN_FUNCTION: PRESET_MF})
    at = spec("snap-focus")
    lab.ask("lens", ask=at["LG"], reply=at["CB"], focal=17)
    assert show in (1, 2, 3, 4) and lab.ask("get", id=482) == 1, "no interval wait"


@case(
    "snap focus",
    on=EMULATOR,
    given=in_c_af_while_waiting,
    only_known=True,
    covers=["snap_focus/interval-waits"],
)
def test_c_af_comes_back_after_interval_shooting(lab: Lab, p: Profile) -> None:
    """Preset MF and back while interval shooting waits keeps my C-AF."""
    before = lab.table()
    lab.key(FN, 1500)
    lab.key(FN, 1500)
    lab.menu(*TIME_LAPSE, choose="Off")
    now = lab.table()
    lab.saw("AF Mode", now[291][:2])
    assert now[291][1] == before[291][1], f"AF Mode {before[291][:2]} -> {now[291][:2]}"


#: Preset MF's state: byte 0 (1 or 2: on; more: an error such as no lens), the target and the reached distance in mm.
STATE = 0xBE4FD0A8


@case(
    "snap focus",
    on=CAMERA,
    when=RELEASE,
    seconds=20,
    covers=["snap_focus/fn-moves-lens"],
)
def test_lens_goes_to_the_distance(c: CameraCase) -> None:
    """Fn moves my real lens to 2 m."""
    lab = c.lab
    c.start({291: 0, 451: 0, 47: 621})
    lab.key(FN, 1000)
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
    lab.key(FN, 1000)
    lab.until(lambda: bool(lab.ask("get", id=25) != MF))
