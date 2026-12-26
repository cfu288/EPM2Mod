"""Light Box in playback (docs/guide/light-box.md)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from fanout import Profile
from feature_checks import INFO_SETTINGS, show_custom_menu, with_card
from featurecases import CameraCase, case
from featurelab import Lab

from epm2mod.testcases import CAMERA, EMULATOR, RELEASE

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
    card="raws",
    given=show_custom_menu,
    starts=with_card,
    covers=["light_box/info-skips-box"],
)
def test_info_skips_the_light_box_when_off(lab: Lab, p: Profile) -> None:
    """With its row Off, INFO in playback does not show the Light Box."""
    lab.menu(*INFO_SETTINGS, "@A011@ Info", "Light Box", choose="Off")
    assert LIGHT_BOX not in displays(lab), "INFO shows the Light Box"


PLAYBACK = 0x3000


@case(
    "Light Box",
    on=CAMERA,
    when=RELEASE,
    seconds=52,
    card="raws and a movie",
    covers=["light_box/two-photos"],
)
def test_two_photos(c: CameraCase) -> None:
    """The Light Box shows two of my photos side by side."""
    names = [name.upper() for name in c.env.names()]
    photos = {n[:-4] for n in names if n.endswith((".JPG", ".ORF"))}
    c.require("two photos on the card", len(photos) >= 2, len(photos))
    movies = sum(n.endswith(".MOV") for n in names)
    c.start({257: 1})
    c.wrote |= {27}
    c.lab.key("PLAY", 1500)
    c.lab.until(lambda: bool(c.lab.ask("gui") == PLAYBACK))
    c.require("playback", c.lab.ask("gui") == PLAYBACK, hex(c.lab.ask("gui")))
    c.lab.until(lambda: any(c.env.halves()))  # a picture of 15 MB takes its time
    # a movie has no Light Box, only two displays that take turns: go back to the newest photo
    c.notes["displays"] = files = []
    for _ in range(movies + 1):
        seen = [c.lab.ask("get", id=27)]
        files.append(seen)
        while seen[-1] != LIGHT_BOX and seen[-1] not in seen[:-1]:
            c.lab.key("INFO", 900)
            c.lab.until(lambda: bool(c.lab.ask("get", id=27) != seen[-1]), 4)
            seen.append(c.lab.ask("get", id=27))
        if seen[-1] == LIGHT_BOX:
            break
        c.lab.key("LEFT", 1500)
    c.measure("INFO shows the Light Box", files[-1][-1] == LIGHT_BOX, True)
    c.lab.until(lambda: all(c.env.halves()))
    c.measure("a picture on the left and on the right", c.env.halves(), [True, True])
