"""Lowest S/S Setting (docs/guide/lowest-shutter-speed.md)."""

from __future__ import annotations

import math

from fanout import Profile
from feature_checks import EXPOSURE, show_custom_menu
from featurecases import CameraCase, NotRun, case
from featurelab import Lab

from epm2mod.testcases import CAMERA, EMULATOR


def exposure(lab: Lab, dial: int, light: int, iso: int = 0) -> tuple[int, int]:
    """The shutter speed and ISO (1/256 EV) that Olympus's still exposure routine 0x7E693D00 picks in P or A with ISO
    Auto (0) or an ISO (Sv), f/4 or wider, at a light value, with the camera's own settings. Its arguments are those of
    experiments/2026-11-17-auto-iso-min-shutter/scripts/expcal.py; the lab answers for the lens and the flash.
    """

    def halves(at: int, *values: int) -> None:
        lab.ask(
            "poke", at=at, bytes=[b for v in values for b in (v & 255, v >> 8 & 255)]
        )

    base = 0x00019000
    arg, mode, wanted, bv, p16, still, p24, lens, aperture = (
        base + 0x100 * i for i in range(9)
    )
    lab.ask("poke", at=base, bytes=[0] * 0x900)
    words = (mode, wanted, bv, 0, p16, still, p24)
    halves(arg, *(h for w in words for h in (w & 0xFFFF, w >> 16)))
    lab.ask("poke", at=mode + 3, bytes=[dial])
    sync = lab.ask("tag", tag=0x94BA)
    halves(mode + 16, sync, 0, 0x0900, 0x0600, 0x0600)
    halves(wanted, 0x0600, iso, 0x0400, 0, 0, 85, 0, 0)
    halves(bv, *[light] * 6)
    halves(aperture, 0, 0x02B0, 0x0900)
    # `call 0x7E693D00,[d2,d3,a2,a3],68`, as its callers write it, and a stop after it
    call = base + 0xF00
    distance = (0x7E693D00 - call).to_bytes(4, "little")
    lab.ask("poke", at=call, bytes=[0xDD, *distance, 0xF0, 68, 0xCA, 0])
    lab.ask(
        "piece",
        at=call,
        to=call + 7,
        regs={4: arg},
        stubs={
            0x7E51FD09: [0, lens],
            0x7E53840B: [34, 0],
            0x7E51F366: [0, aperture],
            0x7E5224D5: [0, 0],
            0x7E5E2976: [sync, 0],
            0x7E426D4B: [0, 0],
            0x7E550957: [0, 0],
        },
    )
    got = lab.ask("peek", at=still, n=6)
    return got[2] | got[3] << 8, got[4] | got[5] << 8


#: A light (1/256 EV) where Olympus's Auto goes below 1/250 and ISO Auto still has room to rise.
LIGHT = 0x300


#: 1/250 s in the row's list and as Tv, and Tv of 1/3 EV more; ISO 200 as Sv.
LIMIT, TV, NEXT, ISO_200 = 43, 0x800, 0x856, 0x600
#: The shooting modes as the exposure routine names them.
P, A = 3, 4


def iso_auto(lab: Lab, p: Profile) -> None:
    """ISO Auto, in a light where Olympus's own exposure is slower than 1/250 s."""
    show_custom_menu(lab)
    lab.ask("put", values={6: 0, 653: 0})
    for mode in (P, A):
        assert exposure(lab, mode, LIGHT)[0] < TV, "the light gives 1/250 s"


@case(
    "lowest shutter speed",
    on=(EMULATOR, CAMERA),
    seconds=60,
    given=show_custom_menu,
    covers=["lowest_shutter_speed/row-stores"],
)
def test_the_row_stores_my_limit(lab: Lab, p: Profile) -> None:
    """The row Lowest S/S Setting keeps the shutter speed that I choose."""
    lab.ask("put", values={653: 0})
    lab.menu("Custom Menu", EXPOSURE, "Lowest S/S Setting")
    lab.key("RIGHT")
    lab.key("UP")
    lab.key("OK", 600)
    lab.live_view()
    lab.saw("setting 653", lab.ask("get", id=653))
    assert lab.ask("get", id=653) > 0, "the row did not store a shutter speed"


def holds(lab: Lab, mode: int) -> None:
    """At the limit the shutter speed is 1/250 s and the ISO above 200."""
    lab.ask("put", values={653: LIMIT})
    shutter, iso = exposure(lab, mode, LIGHT)
    lab.saw("Tv and Sv at the limit", (round(shutter / 256, 2), round(iso / 256, 2)))
    assert TV <= shutter < NEXT, f"Tv {shutter / 256:.2f}, not 8"
    assert iso > ISO_200, f"the ISO did not rise ({iso:#x})"


@case(
    "lowest shutter speed",
    on=EMULATOR,
    not_on_camera="it gives the firmware a light level; lowest shutter speed.iso_rises_at_the_limit measures a photo on the camera",
    given=iso_auto,
    covers=["lowest_shutter_speed/limit-p"],
)
def test_limit_in_p(lab: Lab, p: Profile) -> None:
    """In P the shutter speed stays at my limit, and the ISO rises instead."""
    holds(lab, P)


@case(
    "lowest shutter speed",
    on=EMULATOR,
    not_on_camera="it gives the firmware a light level; lowest shutter speed.iso_rises_at_the_limit measures a photo on the camera",
    given=iso_auto,
    covers=["lowest_shutter_speed/limit-a"],
)
def test_limit_in_a(lab: Lab, p: Profile) -> None:
    """In A the shutter speed stays at my limit, and the ISO rises instead."""
    holds(lab, A)


@case(
    "lowest shutter speed",
    on=EMULATOR,
    not_on_camera="it gives the firmware a light level; lowest shutter speed.iso_rises_at_the_limit measures a photo on the camera",
    given=iso_auto,
    covers=["lowest_shutter_speed/auto"],
)
def test_auto_is_as_olympus(lab: Lab, p: Profile) -> None:
    """With the row on Auto, the shutter speed goes as low as Olympus's own."""
    shutter, _ = exposure(lab, P, LIGHT)
    lab.saw("Tv", round(shutter / 256, 2))
    assert shutter < TV, f"Tv {shutter / 256:.2f}"


@case(
    "lowest shutter speed",
    on=EMULATOR,
    not_on_camera="it gives the firmware a light level; lowest shutter speed.iso_rises_at_the_limit measures a photo on the camera",
    given=iso_auto,
    covers=["lowest_shutter_speed/fixed-iso"],
)
def test_no_limit_with_a_fixed_iso(lab: Lab, p: Profile) -> None:
    """With an ISO that I set myself, the limit does nothing."""
    lab.ask("put", values={6: ISO_200, 653: LIMIT})
    shutter, iso = exposure(lab, P, LIGHT, ISO_200)
    lab.saw("Tv and Sv", (round(shutter / 256, 2), round(iso / 256, 2)))
    assert shutter < TV, f"the limit holds at ISO 200: Tv {shutter / 256:.2f}"


#: The row's list: 1 is 60", 39 is 1/100, and each step is 1/3 EV; 55 is 1/4000.
SLOWEST, HUNDREDTH, FASTEST = 1, 39, 55
BASE_ISO = 200


@case(
    "lowest shutter speed",
    on=CAMERA,
    seconds=47,
    shutter=2,
    covers=["lowest_shutter_speed/limit-p"],
)
def test_iso_rises_at_the_limit(c: CameraCase) -> None:
    """With a limit faster than the light allows, my photo has that shutter speed at a higher ISO."""
    c.start({6: 0, 653: SLOWEST, 2: 0, 111: 2, 363: 0})
    slow = c.take(1)
    seconds = slow[0].get("seconds") if slow else None
    if not seconds:
        raise NotRun("no photo at the light's own shutter speed")
    c.notes["without a limit"] = {k: slow[0][k] for k in ("seconds", "iso")}
    # 1 EV to 1 1/3 EV faster than the light gives at ISO 200: ISO Auto must reach it below its own High Limit
    limit = HUNDREDTH + 3 + math.ceil(3 * math.log2(1 / (100 * seconds)))
    c.require("light: a slower shutter than 1/2000", limit <= FASTEST, f"{seconds} s")
    c.put({653: limit})
    fast = c.take(1)
    if not fast:
        raise NotRun("no photo at the limit")
    want = 1 / (100 * 2 ** ((limit - HUNDREDTH) / 3))
    c.notes["limit (s)"] = round(want, 5)
    off = abs(math.log2(fast[0]["seconds"] / want))
    c.notes["at the limit"] = {k: fast[0][k] for k in ("seconds", "iso")}
    c.measure(
        "my shutter speed, and an ISO above 200",
        (off < 0.2, fast[0]["iso"] > BASE_ISO),
        (True, True),
    )
