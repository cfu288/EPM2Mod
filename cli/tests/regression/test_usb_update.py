"""The firmware update over USB (epm2mod camera flash): what the camera does. The computer's side is in
tests/component/test_camera_flash.py, and the update itself, which needs a person, in tests/on_request/test_install_update.py.
"""

from __future__ import annotations

from featurecases import Bench, boot_lab, probe


def update_lab(bench: Bench) -> list[str]:
    """The first steps of an update over USB in the firmware."""
    return boot_lab(bench, "usb-flash-screen", str(bench.image), blocks=True)


@probe(
    "USB update",
    "usb-flash-screen",
    "the write after a passed check",
    "no backlight-off call on the way",
)
def test_lit_before_the_write(bench: Bench) -> list[str]:
    """The camera lights its screen before it writes the new firmware."""
    return update_lab(bench)


@probe("USB update", "usb-flash-screen", "the write before a check")
def test_no_write_before_the_check(bench: Bench) -> list[str]:
    """The camera refuses to write a firmware that it did not check."""
    return update_lab(bench)
