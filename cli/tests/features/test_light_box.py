"""Light Box in playback (docs/guide/light-box.md)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from fanout import Profile
from feature_checks import INFO_SETTINGS, show_custom_menu, with_card
from featurecases import CameraCase, case
from featurelab import Lab
from test_playback_over_usb import photos, play

from epm2mod import camshot
from epm2mod.testcases import CAMERA, EMULATOR

#: The value of setting 27 on the Light Box display, and the INFO presses that pass every display of playback.
LIGHT_BOX, DISPLAYS = 11, 6


def displays(lab: Lab) -> set[int]:
    """The displays that INFO goes through in playback. The camera starts again first: three of Olympus's displays wait
    for the picture, which the lab does not decode, so they are off and the pictures are stand-ins.
    """
    lab.ask("put", values={27: 0, 254: 0, 255: 0, 256: 0})
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json", noPictures=True)
    lab.live_view()
    lab.key("PLAY", 1500)
    shown = set()
    for _ in range(DISPLAYS):
        lab.key("INFO", 900)
        shown.add(lab.ask("get", id=27))
    lab.saw("displays", sorted(shown))
    return shown


@case(
    "Light Box",
    on=EMULATOR,
    not_on_camera="it sets the row in the menu and switches the camera off and on; playback over USB.info_goes_through_the_displays has both rows on the camera",
    card="raws",
    given=show_custom_menu,
    starts=with_card,
    covers=["light_box/info-reaches-box"],
)
def test_info_reaches_the_light_box(lab: Lab, p: Profile) -> None:
    """With its row On, INFO in playback reaches the Light Box."""
    lab.menu(*INFO_SETTINGS, "@A011@ Info", "Light Box", choose="On")
    assert LIGHT_BOX in displays(lab), "INFO never shows the Light Box"


@case(
    "Light Box",
    on=EMULATOR,
    not_on_camera="it sets the row in the menu and switches the camera off and on; playback over USB.info_goes_through_the_displays has both rows on the camera",
    card="raws",
    given=show_custom_menu,
    starts=with_card,
    covers=["light_box/info-skips-box"],
)
def test_info_skips_the_light_box_when_off(lab: Lab, p: Profile) -> None:
    """With its row Off, INFO in playback does not show the Light Box."""
    lab.menu(*INFO_SETTINGS, "@A011@ Info", "Light Box", choose="Off")
    assert LIGHT_BOX not in displays(lab), "INFO shows the Light Box"


#: A video page has 1,024 pixels of 2 bytes a row, of which the display shows 720 x 480 (camera 2026-12-11 and 2026-12-27).
LINE = 2048
#: The outer pixels on each side that a 4:3 photo on the whole display leaves black, and that the Light Box fills.
OUTER = 88


def halves(page: bytes) -> list[bool]:
    """Whether the left and the right half of the display hold a picture up to the edge.

    shortcut: one 3:2 or 16:9 photo on the whole display also reaches both edges, so setting 27 has to be ``LIGHT_BOX`` too.
    """
    out = []
    for x in (0, 720 - OUTER):
        starts = [y * LINE + 2 * x for y in range(120, 360, 8)]
        seen = {byte for at in starts for byte in page[at : at + 2 * OUTER]}
        out.append(len(seen) > 16)
    return out


@case(
    "Light Box",
    on=CAMERA,
    seconds=60,
    uses=("playback over USB",),
    card="raws",
    camera_only=("a picture on the left",),
    covers=["light_box/two-photos"],
)
def test_two_photos(c: CameraCase) -> None:
    """The Light Box shows two of my photos side by side."""
    c.start({257: 1, 27: 0})
    photos(c, 2)
    play(c)
    for _ in range(DISPLAYS):
        c.lab.key("INFO", 1500)
        if c.lab.ask("get", id=27) == LIGHT_BOX:
            break
    c.measure("INFO shows the Light Box", c.lab.ask("get", id=27), LIGHT_BOX)
    shown: list[bool] = []

    def drawn() -> bool:
        """Both pictures are there."""
        shown[:] = halves(camshot.read(c.lab.peek)[2])
        return all(shown)

    c.lab.until(drawn, 10)
    c.notes["the page that the resizer drew last"] = hex(c.lab.word(camshot.SHOWN))
    c.measure("a picture on the left and on the right", shown, [True, True])
    c.lab.key("PLAY", 1500)
