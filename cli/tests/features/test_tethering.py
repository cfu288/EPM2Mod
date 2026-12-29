"""Tethered shooting on a Mac (docs/guide/tethered-shooting.md)."""

from __future__ import annotations

import webcamlab as web
from fanout import Profile
from featurecases import Bench, CameraCase, boot_lab, case

from epm2mod import camtether
from epm2mod.testcases import CAMERA, EMULATOR


@case(
    "tethering",
    on=CAMERA,
    seconds=65,
    shutter=2,
    shares="tethered photos",
    uses=("screen over USB",),
    cable=True,
    covers=["tethering/photo"],
)
def test_photos_land(c: CameraCase) -> None:
    """Each photo that I take with the shutter button lands in my folder on the computer, whole and once, and the camera's screen
    shows live view when I stop."""
    done = c.once("tethered photos", web.two_tethered_photos)
    c.check("the files", camtether.verdict(done.photos, count=2))
    c.measure("live view after tethering", done.after, "a picture")


def lab(bench: Bench) -> list[str]:
    """ON/OFF with the cable in and with no cable, by the firmware alone (gen/usb-onoff/onoff.s)."""
    return boot_lab(bench, "usb-onoff", str(bench.image), bench.state(Profile("stock")))


@case(
    "tethering",
    on=EMULATOR,
    not_on_camera="it needs the cable out and in",
    tool="usb-onoff",
    lines=("P1 ", "P2 "),
    needs=("P0 ",),
    covers=["tethering/on-off"],
)
def test_rule_on_off(bench: Bench) -> list[str]:
    """With the cable in, a press of ON/OFF does not stop my photos, and the Debug Log records it."""
    return lab(bench)


@case(
    "tethering",
    on=EMULATOR,
    not_on_camera="it needs the cable out and in",
    tool="usb-onoff",
    lines=("P3 ", "P4 "),
    needs=("P0 ",),
    covers=["tethering/cable-out"],
)
def test_rule_switches_off(bench: Bench) -> list[str]:
    """The camera still switches off when the cable comes out, and by ON/OFF with no cable."""
    return lab(bench)
