"""Light Box in playback (docs/guide/light-box.md)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from cardrun import CardRun
from fanout import Profile
from feature_checks import INFO_SETTINGS, show_custom_menu, with_card
from featurecases import case
from featurelab import Lab

from epm2mod import camshot
from epm2mod.testcases import CAMERA, CARD, EMULATOR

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
    not_on_camera="the cable changes playback; a card script runs Light Box.two_photos with no cable",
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
    not_on_camera="the cable changes playback; a card script runs Light Box.two_photos with no cable",
    card="raws",
    given=show_custom_menu,
    starts=with_card,
    covers=["light_box/info-skips-box"],
)
def test_info_skips_the_light_box_when_off(lab: Lab, p: Profile) -> None:
    """With its row Off, INFO in playback does not show the Light Box."""
    lab.menu(*INFO_SETTINGS, "@A011@ Info", "Light Box", choose="Off")
    assert LIGHT_BOX not in displays(lab), "INFO shows the Light Box"


#: The two video pages that playback draws in turn, as the script copies them (part E): 1,024 pixels of 2 bytes a row, of
#: which the display shows 720 x 480. The word of the picture resizer that holds the page it drew last (0x605060A4), in the
#: copy of its job (part F). Camera runs of 2026-12-11 and 2026-12-27.
PAGES, PAGE_BYTES, ROW = camshot.PAGES[0], camshot.PAGE_SIZE, 2048
PAGE_WORD = camshot.SHOWN - 0xA0505F40
#: The outer pixels on each side that a 4:3 photo on the whole display leaves black, and that the Light Box fills.
OUTER = 88


def halves(job: bytes, pages: bytes) -> list[bool]:
    """Whether the left and the right half of the display hold a picture up to the edge.

    shortcut: one 3:2 or 16:9 photo on the whole display also reaches both edges, so setting 27 has to be ``LIGHT_BOX`` too.
    """
    page = int.from_bytes(job[PAGE_WORD : PAGE_WORD + 4], "little") - PAGES
    if page not in (0, PAGE_BYTES):
        return [False, False]
    out = []
    for x in (0, 720 - OUTER):
        starts = [page + y * ROW + 2 * x for y in range(120, 360, 8)]
        seen = {byte for at in starts for byte in pages[at : at + 2 * OUTER]}
        out.append(len(seen) > 16)
    return out


@case("Light Box", on=CAMERA, when=CARD, covers=["light_box/two-photos"])
def test_two_photos(c: CardRun) -> None:
    """The Light Box shows two of my photos side by side."""
    c.measure("INFO shows the Light Box", c.value(27) == LIGHT_BOX, True)
    shown = halves(c.file("EPM2S1F.BIN"), c.file("EPM2S1E.BIN"))
    c.measure("a picture on the left and on the right", shown, [True, True])
