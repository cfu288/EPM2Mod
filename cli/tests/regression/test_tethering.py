"""Tethered shooting on a Mac (docs/guide/tethered-shooting.md)."""

from __future__ import annotations

import webcamlab as web
from featurecases import CameraCase, camera

from epm2mod import camtether


@camera(
    "tethering",
    seconds=65,
    shutter=2,
    shares="tethered photos",
    uses=("screen over USB",),
    mac=True,
)
def test_photos_land(c: CameraCase) -> None:
    """Each photo that I take with the shutter button lands in my folder on the Mac, whole and once."""
    photos = c.once("tethered photos", web.two_tethered_photos).photos
    c.check("the files", camtether.verdict(photos, count=2))
