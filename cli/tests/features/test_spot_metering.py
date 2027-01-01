"""Spot metering at the AF target (docs/guide/spot-metering.md)."""

from __future__ import annotations

import math
from pathlib import Path

from fanout import Profile
from feature_checks import EXPOSURE, S_AF, focus_mode, show_custom_menu
from featurecases import ON_CAMERA, CameraCase, NotRun, case
from featurelab import Lab

from epm2mod.cammenu import NoRow
from epm2mod.testcases import CAMERA, EMULATOR

#: Metering (1: spot), the kind of spot metering (0 Spot, 1 Hilight, 2 Shadow), and the rows' settings.
METERING, SPOT_KIND = 1, 607
SPOT, HILIGHT, SHADOW = (0, 593), (1, 402), (2, 621)
#: The spot zone builder's hook, the stock routine it ends in, and the words it reads (gen/spot-core/spot.s).
SPOT_HOOK, SPOT_ZONES = 0x7E690920, 0x7E690A62
SENSOR_MODE, TAKE_FOCUS = 0x605A7254, 0x60515FA8
#: The AF target at the top left, in single-target AF, and how many cells of the light meter it is from the center.
TOP_LEFT, AWAY = 0, -115


def at_a_target(lab: Lab, p: Profile) -> None:
    """Spot metering, a single AF target at the top left, and every row Off."""
    show_custom_menu(lab)
    focus_mode(lab, S_AF)
    rows = {row: 0 for _, row in (SPOT, HILIGHT, SHADOW)}
    lab.ask("put", values={METERING: 1, 40: 0, 85: TOP_LEFT, 241: 0, **rows})


def moved(lab: Lab, kind: tuple[int, int], on: bool) -> int:
    """How many cells the metered spot is from the center, with a kind of spot metering and its row."""
    grid, focus = 0x00019000, 0x00019800
    lab.ask("put", values={SPOT_KIND: kind[0], kind[1]: int(on)})
    lab.ask("poke", at=focus, bytes=[0] * 64)
    lab.ask("poke", at=SENSOR_MODE, bytes=[0] * 4)
    lab.ask("poke", at=TAKE_FOCUS, bytes=list(focus.to_bytes(4, "little")))
    regs = lab.ask("piece", at=SPOT_HOOK, to=SPOT_ZONES, regs={4: grid, 5: 0x7E7DA8E8})
    cells = (regs[4] - grid) // 2
    lab.saw("cells from the center", cells)
    return int(cells)


@case(
    "spot metering",
    on=EMULATOR,
    not_on_camera="it gives the firmware a light level at each target; spot metering.exposure_follows_the_af_target measures it on the camera",
    given=at_a_target,
    covers=["spot_metering/spot"],
)
def test_spot(lab: Lab, p: Profile) -> None:
    """With its row On, Spot meters at my AF target."""
    assert moved(lab, SPOT, True) == AWAY, "the spot is not at the target"


@case(
    "spot metering",
    on=EMULATOR,
    not_on_camera="it gives the firmware a light level at each target; spot metering.exposure_follows_the_af_target measures it on the camera",
    given=at_a_target,
    covers=["spot_metering/spot-hilight"],
)
def test_spot_hilight(lab: Lab, p: Profile) -> None:
    """With its row On, Spot Hilight meters at my AF target."""
    assert moved(lab, HILIGHT, True) == AWAY, "the spot is not at the target"


@case(
    "spot metering",
    on=EMULATOR,
    not_on_camera="it gives the firmware a light level at each target; spot metering.exposure_follows_the_af_target measures it on the camera",
    given=at_a_target,
    covers=["spot_metering/spot-shadow"],
)
def test_spot_shadow(lab: Lab, p: Profile) -> None:
    """With its row On, Spot Shadow meters at my AF target."""
    assert moved(lab, SHADOW, True) == AWAY, "the spot is not at the target"


@case(
    "spot metering",
    on=EMULATOR,
    not_on_camera="it gives the firmware a light level at each target; spot metering.exposure_follows_the_af_target measures it on the camera",
    given=at_a_target,
    covers=["spot_metering/row-off"],
)
def test_center_when_off(lab: Lab, p: Profile) -> None:
    """With its row Off, Spot meters in the center, as Olympus's own."""
    assert moved(lab, SPOT, False) == 0, "the spot is not in the center"


def all_targets(lab: Lab, p: Profile) -> None:
    """As ``at_a_target``, with all AF targets in use."""
    at_a_target(lab, p)
    lab.ask("put", values={40: 2})


@case(
    "spot metering",
    on=EMULATOR,
    not_on_camera="it gives the firmware a light level at each target; spot metering.exposure_follows_the_af_target measures it on the camera",
    given=all_targets,
    covers=["spot_metering/all-targets"],
)
def test_center_with_all_targets(lab: Lab, p: Profile) -> None:
    """With All Targets, Spot meters in the center."""
    assert moved(lab, SPOT, True) == 0, "the spot is not in the center"


def grayed(p: Profile) -> bool:
    """The start settings in a mode where Olympus's own Metering row is gray."""
    return p.dial in ("iAUTO", "SCN", "movie")


def in_a_grayed_mode(lab: Lab, p: Profile) -> None:
    """The Custom Menu shown; the camera, which starts in P, goes to SCN."""
    show_custom_menu(lab)
    if p is ON_CAMERA:
        lab.mode("SCN")


@case(
    "spot metering",
    on=(EMULATOR, CAMERA),
    seconds=70,
    given=show_custom_menu,
    starts=lambda p: not grayed(p),
    covers=[
        "spot_metering/row-stores",
        "camera_api/menu",
        "camera_api/open-menu",
        "camera_api/select",
        "camera_api/rows",
        "camera_api/ids",
        "camera_api/page",
        "camera_api/block",
        "camera_api/live-view",
    ],
)
def test_the_row_stores_on(lab: Lab, p: Profile) -> None:
    """The row Spot of Spot Metering keeps On."""
    lab.ask("put", values={SPOT[1]: 0})
    lab.menu("Custom Menu", EXPOSURE, "Spot Metering", "Spot", choose="On")
    lab.saw("setting", lab.ask("get", id=SPOT[1]))
    assert lab.ask("get", id=SPOT[1]) == 1, "the row did not store On"


@case(
    "spot metering",
    on=(EMULATOR, CAMERA),
    seconds=90,
    given=in_a_grayed_mode,
    starts=lambda p: grayed(p) or p is ON_CAMERA,
    covers=["spot_metering/gray"],
)
def test_gray_in_automatic_modes(lab: Lab, p: Profile) -> None:
    """The row Spot Metering is gray in iAUTO, SCN and movie mode, as Olympus's own Metering row."""
    try:
        lab.menu("Custom Menu", EXPOSURE, "Spot Metering")
    except NoRow:
        return
    raise AssertionError(f"the row is not gray in {p.dial}")


#: The first AF target of the case (setting 85), the middle one, and how many the setting names.
MIDDLE, TARGETS = 17, 35
#: How much the light at the two targets must differ (EV), and the least change of the exposure that follows it.
CONTRAST, FOLLOWED = 1.0, 0.33
#: The middle target of the first photo is darker than this (EV) only when the room is: -1.5 to -2.6 in 18 passes, -4.9 at
#: night with no lamp.
TOO_DARK = -3.5
#: A part of the picture is black or white below and above these levels; the most of it at a target.
BLACK, WHITE, LOST = 8, 250, 0.1


def light(photo: Path) -> dict[int, float]:
    """The light at each AF target in a JPEG, in EV, with the JPEG's gamma taken as 2.2; no target in a black or a white
    part, where the picture says nothing. The places are the camera's own (gen/spot-core/spot.s): five targets to a column,
    72 pixels apart in a frame of 640 x 480, each with a window of 4 x 4 cells of 33.3 x 25 pixels.
    """
    from PIL import Image

    picture = Image.open(photo).convert("L")
    w, h = picture.size[0] / 640, picture.size[1] / 480
    out = {}
    for target in range(TARGETS):
        x, y = 103 + 72 * (target // 5), 95 + 72 * (target % 5)
        box = int((x - 66) * w), int((y - 50) * h), int((x + 66) * w), int((y + 50) * h)
        levels = picture.crop(box).histogram()
        all_of_it = sum(levels)
        if sum(levels[: BLACK + 1]) + sum(levels[WHITE:]) > LOST * all_of_it:
            continue
        mean = sum(n * (v / 255) ** 2.2 for v, n in enumerate(levels)) / all_of_it
        out[target] = math.log2(mean)
    return out


def second_target(at: dict[int, float], first: int) -> int:
    """The target to compare ``first`` with: the brightest one, as its photo is the shortest, or the darkest one when no
    target is brighter by ``CONTRAST``."""
    brightest = max(at, key=lambda t: at[t])
    return (
        brightest
        if at[brightest] - at[first] >= CONTRAST
        else min(at, key=lambda t: at[t])
    )


@case(
    "spot metering",
    on=CAMERA,
    seconds=47,
    shutter=2,
    covers=["spot_metering/spot"],
)
def test_exposure_follows_the_af_target(c: CameraCase) -> None:
    """With Spot On, the exposure of my photo follows the AF target."""
    c.start(
        {
            593: 1,
            METERING: 1,
            SPOT_KIND: 0,
            40: 0,
            85: MIDDLE,
            6: 2048,  # ISO 800: in a dim room each photo takes a quarter of the time at ISO 200
            2: 0,
            111: 2,
            363: 0,
        }
    )
    one = c.take(1)
    if not one or "path" not in one[0]:
        raise NotRun("no photo at the first target")
    at = light(Path(one[0]["path"]))
    c.notes["light at the targets (EV)"] = {t: round(ev, 1) for t, ev in at.items()}
    c.require("light at the middle target", MIDDLE in at, "black or white")
    # with too little light the first photo is at the longest time already, and the second cannot differ
    lit = f"{at[MIDDLE]:.1f} EV"
    c.require("the middle target is not too dark", at[MIDDLE] >= TOO_DARK, lit)
    second = second_target(at, MIDDLE)
    c.notes["second target"] = second
    brighter = at[second] - at[MIDDLE]
    c.notes["light at the second target against the first (EV)"] = round(brighter, 2)
    found = f"{brighter:.2f} EV"
    c.require(
        f"a scene with {CONTRAST} EV between the targets",
        abs(brighter) >= CONTRAST,
        found,
    )
    c.put({85: second})
    two = c.take(1)
    if not two:
        raise NotRun("no photo at the second target")
    darker = math.log2(one[0]["seconds"] / two[0]["seconds"])
    c.notes["less exposure at the second target (EV)"] = round(darker, 2)
    follows = darker * brighter > 0 and abs(darker) >= FOLLOWED
    c.measure("the exposure follows the target", follows, True)
