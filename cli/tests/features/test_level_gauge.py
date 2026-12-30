"""The Level Gauge screen (docs/guide/level-gauge.md)."""

from __future__ import annotations

import math
import struct

from fanout import Profile
from feature_checks import INFO_SETTINGS, show_custom_menu
from featurecases import CameraCase, case
from featurelab import Lab

from epm2mod.testcases import CAMERA, EMULATOR

#: The value of setting 28 on the Level Gauge screen.
GAUGE = 11


def screens(lab: Lab) -> set[int]:
    """The live view screens that INFO goes through."""
    shown = set()
    for _ in range(8):
        before = lab.ask("get", id=28)
        lab.press("INFO")
        lab.until(lambda: lab.ask("get", id=28) != before)
        shown.add(lab.ask("get", id=28))
    lab.saw("screens", sorted(shown))
    return shown


@case(
    "level gauge",
    on=(EMULATOR, CAMERA),
    seconds=110,
    given=show_custom_menu,
    covers=["level_gauge/info-reaches-gauge"],
)
def test_info_reaches_the_gauge(lab: Lab, p: Profile) -> None:
    """With its row On, INFO reaches the Level Gauge in live view."""
    lab.menu(*INFO_SETTINGS, "LV-Info", "Level Gauge", choose="On")
    assert GAUGE in screens(lab), "INFO never shows the gauge"


@case(
    "level gauge",
    on=(EMULATOR, CAMERA),
    seconds=80,
    given=show_custom_menu,
    covers=["level_gauge/info-skips-gauge"],
)
def test_info_skips_the_gauge_when_off(lab: Lab, p: Profile) -> None:
    """With its row Off, INFO does not show the Level Gauge."""
    lab.menu(*INFO_SETTINGS, "LV-Info", "Level Gauge", choose="Off")
    assert GAUGE not in screens(lab), "INFO shows the gauge"


#: The tilt sensor's last 10 corrected readings, x, y and z (32 bits each), as the gauge's task keeps them (found in the
#: emulator on 2026-12-25 from the readings it was given). At rest a reading is 1 g long: 900 to 1065 on a camera that day.
READINGS, COUNT, G = 0x6041A054, 10, 1024


def readings(c: CameraCase) -> list[tuple[int, ...]]:
    """The task's readings as (x, y, z)."""
    raw = bytes(c.lab.ask("peek", at=READINGS, n=12 * COUNT))
    words = struct.unpack(f"<{3 * COUNT}i", raw)
    return list(zip(words[:COUNT], words[COUNT : 2 * COUNT], words[2 * COUNT :]))


@case(
    "level gauge",
    on=CAMERA,
    seconds=30,
    camera_only=("new readings",),
    covers=["level_gauge/tilt"],
)
def test_follows_the_tilt_sensor(c: CameraCase) -> None:
    """The Level Gauge follows the camera's own tilt sensor."""
    c.start({273: 1})
    c.wrote |= {28}
    # INFO at least once: setting 28 can name the gauge while its task does not run, after a write over USB (camera task 104)
    for _ in range(8):
        before = c.lab.ask("get", id=28)
        c.lab.press("INFO")
        c.lab.until(lambda: c.lab.ask("get", id=28) != before)
        if c.lab.ask("get", id=28) == GAUGE:
            break
    c.require(
        "the gauge's screen", c.lab.ask("get", id=28) == GAUGE, c.lab.ask("get", id=28)
    )
    first = readings(c)
    fresh = c.lab.until(lambda: readings(c) != first)
    found = readings(c)
    force = [round(math.hypot(*r) / G, 2) for r in found]
    c.notes["the last reading (x, y, z)"] = found[-1]
    c.notes["gravity in each reading (g)"] = force
    real = [f for f in force if 0.85 < f < 1.15]
    c.measure("new readings, each of 1 g", (fresh, len(real)), (True, COUNT))
