"""The camera checks that need hands: they stay in every report, skipped, until the test rig can do them."""

from __future__ import annotations

import pytest

RIG = "needs the rig"


def test_tch() -> None:
    """A touch on a Myset row of the mode screen loads that Myset, on the camera."""
    pytest.skip(f"{RIG}: a touch on the screen")


def test_lbl() -> None:
    """The label over iAUTO names the Myset that is on, after each touch."""
    pytest.skip(f"{RIG}: a touch on the screen")


def test_usb_card_safe() -> None:
    """With Debug Log On, the camera writes nothing to the card after a USB session, so a card the computer changed
    is not damaged when the cable is pulled."""
    pytest.skip(f"{RIG}: the card moved from the camera to a card reader by hand")


def test_lut() -> None:
    """A look pack made from a LUT gives in-camera JPEGs that match the LUT's own rendering."""
    pytest.skip(
        "needs card writes over USB: the look pack and the card script must be put on the card"
    )
