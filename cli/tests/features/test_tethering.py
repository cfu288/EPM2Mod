"""Tethered shooting on a Mac (docs/guide/tethered-shooting.md)."""

from __future__ import annotations

import webcamlab as web
from featurecases import CameraCase, case

from epm2mod import camtether
from epm2mod.testcases import CAMERA, RELEASE


@case(
    "tethering",
    on=CAMERA,
    when=RELEASE,
    seconds=65,
    shutter=2,
    shares="tethered photos",
    uses=("screen over USB",),
    mac=True,
    covers=["tethering/photo"],
)
def test_photos_land(c: CameraCase) -> None:
    """Each photo that I take with the shutter button lands in my folder on the Mac, whole and once, and the camera's screen
    shows live view when I stop."""
    done = c.once("tethered photos", web.two_tethered_photos)
    c.check("the files", camtether.verdict(done.photos, count=2))
    c.measure("live view after tethering", done.after, "a picture")
