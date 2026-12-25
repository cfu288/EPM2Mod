"""Disable IBIS (docs/guide/disable-ibis.md)."""

from __future__ import annotations

from fanout import Profile
from featurecases import emulator
from featurelab import GRAY, Lab


@emulator("Disable IBIS")
def test_image_stabilizer_is_gray(lab: Lab, p: Profile) -> None:
    """With Disable IBIS, Image Stabilizer is gray in the menu."""
    lab.open_menu("Shooting Menu 2")
    gray = [s == GRAY for i, s, _ in lab.rows() if lab.texts[i] == "Image Stabilizer"]
    assert gray == [True], "Image Stabilizer is not gray"
