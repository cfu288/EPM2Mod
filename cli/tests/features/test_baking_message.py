"""The two messages in RAW Data Edit's box and the row Baking Message (experiments/2027-01-01-baking-message/NOTES.md)."""

from __future__ import annotations

import struct
import tempfile
from collections.abc import Callable
from pathlib import Path

from fanout import Profile
from feature_checks import (
    FN,
    FN_FUNCTION,
    MYSET1,
    UTILITY,
    in_pasm,
    ready,
    show_custom_menu,
    with_card,
)
from featurecases import CameraCase, case
from featurelab import Lab
from PIL import Image, ImageChops
from test_myset_cycle import text
from test_mysets import SAVED, is_on
from test_raw_art_bkt import (
    ART_BKT,
    ART_ENTRIES,
    BOX_SHOWS,
    CURSOR,
    CUSTOM1,
    LIST_SHOWS,
    PANEL,
    PHOTO_SHOWS,
    shows,
    to_raw_edit,
    until_shown,
)
from test_raw_saturation import reset, take_jpegs
from test_raw_sharpness import CURRENT, DEVELOPS, no_display

from epm2mod import camrecipes
from epm2mod.testcases import CAMERA, EMULATOR

FEATURE = "Messages in RAW Data Edit"
#: The row's setting: 0 is On.
MESSAGE, ON, OFF = 531, 0, 1
ROW = ("Custom Menu", UTILITY, "Baking Message")
LANGUAGE, JAPANESE, ENGLISH, SPANISH = 1009, 0, 1, 4
#: The letters U+0080 and U+0081 of the English font are the loaf and the bicycle (gen/baking-symbols).
BUSY, BAKING, DELIVERY = "Busy", "\x80 Baking", "\x81 Out for delivery"
#: The two letters in the font that the camera loads for English: {u16 width, u16 height, u32 address}.
LETTERS, SIZE = 0xBFEC5020 + 0x27D4 + 8 * 0x80, [44, 32]
#: The id of Olympus's "Busy", and the data-model block of the box: its text id, then how far the bar is.
BUSY_ID, BOX = 1364, 27
#: The box at PANEL: d0 is its number and d1 its form, which is 2 from a menu. Form 1 is "Picture Error", which has no text
#: of the block BOX.
BOXES = ([4, 0], [4, 2])
#: The image stage, where a development can be made to wait (test_raw_saturation), and its answer to RAW Data Edit.
STAGE, ANSWER = 0x7E56DC71, 0x7E50698E
#: Why the emulator's cases do not run on the camera.
TWIN = "it needs a RAW and a stand-in for the image engine; Messages in RAW Data Edit.on_the_camera does it on the camera"
#: The rows of JPEG Edit, by their place.
SHADOW_ADJ, ASPECT, BLACK_WHITE, RESIZE = 0, 3, 4, 7


def box(lab: Lab) -> str:
    """The text that the box had last."""
    b = lab.block(BOX)
    return text(lab, b[0] | b[1] << 8)


def symbols(lab: Lab) -> list[list[int]]:
    """The width and height of the loaf and of the bicycle in the font in use."""
    raw = bytes(lab.ask("peek", at=LETTERS, n=16))
    return [list(struct.unpack_from("<2H", raw, at)) for at in (0, 8)]


def boxes(lab: Lab, key: str, ms: int, ends: bool = True) -> list[str]:
    """Press a key and let the camera run: the texts of the box while it showed, without repeats. It ends 300 ms after
    another panel showed, and fails when none shows in ``ms``. ``ends`` False: it lasts ``ms``.
    """
    lab.ask("watch", at=PANEL, name="panel")
    lab.ask("events")
    lab.ask("key", name=key, after=50)
    seen: list[str] = []
    left = ms // 50
    while left > 0:
        panels = [e[1:3] for e in lab.ask("events") if e[0] == "panel"]
        if any(p in BOXES for p in panels):
            seen.append(box(lab))
        if ends and any(p[0] != BOX_SHOWS for p in panels):
            left, ends = 7, False
        lab.ask("run", ms=50)
        left -= 1
    assert not ends, f"no other panel than the box in {ms} ms"
    return list(dict.fromkeys(seen))


def develop(lab: Lab) -> list[list[str]]:
    """OK for the preview, then Yes: the texts of the box during each."""
    found = [boxes(lab, "OK", 8000), boxes(lab, "OK", 15000)]
    lab.saw("the box during the preview and the save", found)
    return found


def raw_edit(row: int = CURRENT, message: int = ON, language: int = ENGLISH):  # type: ignore[no-untyped-def]
    """A set-up: RAW Data Edit of the card's RAW, with the cursor on ``row``."""

    def given(lab: Lab, p: Profile) -> None:
        lab.ask("put", values={i: int(i == 414) for i in ART_ENTRIES})
        again = lab.ask("get", id=LANGUAGE) != language  # a start loads its font
        lab.ask("put", values={MESSAGE: message, LANGUAGE: language, CURSOR: row})
        to_raw_edit(lab, again=again, raw_after="LEFT")

    return given


def jpeg_edit(lab: Lab, row: int) -> list[str]:
    """From the JPEG in playback: a row of JPEG Edit with its second choice, saved; the texts of the box."""
    for _ in range(2):
        shows(lab, "OK", LIST_SHOWS)
    lab.press("DOWN " * row)
    found = []
    if row in (ASPECT, RESIZE):  # a list of ratios or sizes first
        found += boxes(lab, "OK", 3000)
        lab.press("DOWN")
    if row == ASPECT:  # the frame of the cut
        found += boxes(lab, "OK", 3000)
    found += boxes(lab, "OK", 6000) + boxes(lab, "OK", 8000)
    lab.saw("the box in JPEG Edit", found)
    return found


def jpegs(lab: Lab) -> int:
    """How many JPEGs are on the card."""
    return sum(f.endswith(".JPG") for f in lab.ask("files"))


@case(FEATURE, on=EMULATOR, new=True, not_on_camera=TWIN, card="raw jpeg", given=raw_edit(), starts=no_display,
      covers=["baking_message/preview", "baking_message/save"])  # fmt: skip
def test_the_messages(lab: Lab, p: Profile) -> None:
    """RAW Data Edit shows a loaf and "Baking" while it makes the preview, then a bicycle and "Out for delivery" while it saves
    the JPEG."""
    assert develop(lab) == [[BAKING], [DELIVERY]]
    assert symbols(lab) == [SIZE, SIZE]
    assert jpegs(lab) == 2, "no new JPEG"


@case(FEATURE, on=EMULATOR, new=True, not_on_camera=TWIN, card="raw jpeg", given=raw_edit(CUSTOM1), starts=no_display,
      covers=["baking_message/preview", "baking_message/save"])  # fmt: skip
def test_custom1(lab: Lab, p: Profile) -> None:
    """A RAW that I develop with Custom1 shows the two messages too."""
    assert develop(lab) == [[BAKING], [DELIVERY]]


@case(FEATURE, on=EMULATOR, new=True, not_on_camera=TWIN, card="raw jpeg", given=raw_edit(ART_BKT), starts=no_display,
      covers=["baking_message/art-bkt"])  # fmt: skip
def test_art_bkt(lab: Lab, p: Profile) -> None:
    """ART BKT says "Baking" for the first preview, and "Out for delivery" from Yes until the last JPEG is saved."""
    assert develop(lab) == [[BAKING], [DELIVERY]]


@case(FEATURE, on=EMULATOR, new=True, not_on_camera=TWIN, card="raw jpeg", given=raw_edit(message=OFF), starts=no_display,
      covers=["baking_message/off"])  # fmt: skip
def test_off(lab: Lab, p: Profile) -> None:
    """With Baking Message Off, RAW Data Edit says "Busy" both times."""
    assert develop(lab) == [[BUSY], [BUSY]]


def own_text(lab: Lab) -> None:
    """The box has the language's own "Busy" both times, and that is not English."""
    own = text(lab, BUSY_ID)
    lab.saw("the language's text", own)
    assert own != BUSY and develop(lab) == [[own], [own]]
    assert SIZE not in symbols(lab), "the font of English is loaded"


@case(FEATURE, on=EMULATOR, new=True, not_on_camera=TWIN, card="raw jpeg", given=raw_edit(language=JAPANESE), starts=no_display,
      covers=["baking_message/language"])  # fmt: skip
def test_japanese(lab: Lab, p: Profile) -> None:
    """With Japanese as the menu language, the box keeps the camera's own text."""
    own_text(lab)


@case(FEATURE, on=EMULATOR, new=True, not_on_camera=TWIN, card="raw jpeg", given=raw_edit(language=SPANISH), starts=no_display,
      covers=["baking_message/language"])  # fmt: skip
def test_spanish(lab: Lab, p: Profile) -> None:
    """With Spanish as the menu language, the box keeps the camera's own text."""
    own_text(lab)


@case(FEATURE, on=EMULATOR, new=True, not_on_camera="it needs the camera switched off and on", given=show_custom_menu,
      starts=with_card, covers=["baking_message/row"])  # fmt: skip
def test_the_row(lab: Lab, p: Profile) -> None:
    """Custom Menu J has Baking Message. It is On until I choose Off, and my choice stays after the camera was off."""
    found = [lab.ask("get", id=MESSAGE)]
    for choice in ("Off", "On"):
        lab.menu(*ROW, choose=choice)
        with tempfile.TemporaryDirectory() as folder:
            lab.restart(Path(folder) / "state.json")
        found.append(lab.ask("get", id=MESSAGE))
    lab.saw("at first, then after Off and after On with a restart", found)
    assert found == [ON, OFF, ON]


def in_playback(lab: Lab, p: Profile) -> None:
    """A set-up: the card's JPEG in playback."""
    raw_edit()(lab, p)
    leave(lab)


def _jpeg_edit(row: int, name: str) -> Callable[[Lab, Profile], None]:
    def test(lab: Lab, p: Profile) -> None:
        assert set(jpeg_edit(lab, row)) == {BUSY}
        assert jpegs(lab) == 2, "no new JPEG"

    test.__name__ = f"test_jpeg_edit_{name}"
    test.__doc__ = f"JPEG Edit, {name.replace('_', ' ')} says Busy."
    made: Callable[[Lab, Profile], None] = case(
        FEATURE, on=EMULATOR, new=True, not_on_camera=TWIN, card="raw jpeg", given=in_playback, starts=no_display,
        covers=["baking_message/elsewhere"],
    )(test)  # fmt: skip
    return made


test_jpeg_edit_shadow_adj = _jpeg_edit(SHADOW_ADJ, "shadow_adj")
test_jpeg_edit_aspect = _jpeg_edit(ASPECT, "aspect")
test_jpeg_edit_black_and_white = _jpeg_edit(BLACK_WHITE, "black_and_white")
test_jpeg_edit_resize = _jpeg_edit(RESIZE, "resize")


@case(FEATURE, on=EMULATOR, new=True, not_on_camera=TWIN, card="raw jpeg", given=raw_edit(), starts=no_display,
      covers=["baking_message/after"])  # fmt: skip
def test_after_a_saved_edit(lab: Lab, p: Profile) -> None:
    """After a RAW edit that I saved, JPEG Edit says "Busy"."""
    develop(lab)
    shows(lab, "MENU", BOX_SHOWS)  # the lab cannot show the new JPEG: Picture Error
    shows(lab, "LEFT", PHOTO_SHOWS)  # the new JPEG shows; before it is the card's own
    assert set(jpeg_edit(lab, SHADOW_ADJ)) == {BUSY}


def leave(lab: Lab) -> None:
    """From the list of RAW Data Edit to the card's JPEG in playback."""
    shows(lab, "MENU", LIST_SHOWS)
    for key in ("MENU", "RIGHT"):
        shows(lab, key, PHOTO_SHOWS)


@case(FEATURE, on=EMULATOR, new=True, not_on_camera=TWIN, card="raw jpeg", given=raw_edit(), starts=no_display,
      covers=["baking_message/after"])  # fmt: skip
def test_after_no_at_the_preview(lab: Lab, p: Profile) -> None:
    """After a RAW edit that I left with No at the preview, JPEG Edit says "Busy"."""
    assert boxes(lab, "OK", 8000) == [BAKING]
    lab.press("DOWN")
    shows(lab, "OK", LIST_SHOWS)
    leave(lab)
    assert set(jpeg_edit(lab, SHADOW_ADJ)) == {BUSY}


@case(FEATURE, on=EMULATOR, new=True, not_on_camera="it needs a slower development", card="raw jpeg", given=raw_edit(),
      starts=no_display, covers=["baking_message/preview"])  # fmt: skip
def test_a_slow_development(lab: Lab, p: Profile) -> None:
    """A preview that takes 4 s longer shows "Baking" until it is ready, and then I can save the JPEG."""
    lab.ask("slow", at=STAGE, ms=4000)
    assert boxes(lab, "OK", 500, ends=False) == [BAKING]
    lab.ask(
        "slow", at=STAGE, ms=0
    )  # the development sleeps now, and must go on with its own registers
    until_shown(lab, LIST_SHOWS, ms=20000)
    assert boxes(lab, "OK", 15000) == [DELIVERY]
    assert jpegs(lab) == 2, "no new JPEG"


@case(FEATURE, on=EMULATOR, new=True, not_on_camera="it needs a development that fails", card="raw jpeg", given=raw_edit(),
      starts=no_display, covers=["baking_message/after"])  # fmt: skip
def test_after_a_failed_edit(lab: Lab, p: Profile) -> None:
    """After a RAW edit that failed, JPEG Edit says "Busy"."""
    lab.ask("slow", at=STAGE, ms=4000)
    assert boxes(lab, "OK", 500, ends=False) == [BAKING]
    lab.ask("watch", at=ANSWER, name="failed", set={0: 9})  # error 9
    # in iAUTO the stage runs three times, 4 s longer each
    until_shown(lab, PHOTO_SHOWS, ms=25000)
    assert jpegs(lab) == 1, "the edit did not fail"
    lab.ask("watch", at=ANSWER, name="answers")
    lab.ask("slow", at=STAGE, ms=0)
    shows(lab, "RIGHT", PHOTO_SHOWS)
    assert set(jpeg_edit(lab, SHADOW_ADJ)) == {BUSY}


@case(FEATURE, on=EMULATOR, new=True, not_on_camera="it erases the card", card="raw jpeg", starts=with_card,
      covers=["baking_message/elsewhere"])  # fmt: skip
def test_all_erase(lab: Lab, p: Profile) -> None:
    """Card Setup, All Erase says "Busy"."""
    if lab.ask("get", id=LANGUAGE) != ENGLISH:
        lab.ask("put", values={LANGUAGE: ENGLISH})
        with tempfile.TemporaryDirectory() as folder:
            lab.restart(Path(folder) / "state.json", settled=True)
    lab.menu("Shooting Menu 1", "Card Setup")
    lab.key("OK OK UP", 1000)
    found = boxes(lab, "OK", 6000)
    lab.saw("the box", found)
    assert found == [BUSY]
    assert not [f for f in lab.ask("files") if f.endswith((".JPG", ".ORF"))]


@case(FEATURE, on=EMULATOR, new=True, not_on_camera="it resets the camera", starts=in_pasm,
      covers=["baking_message/reset"])  # fmt: skip
def test_reset(lab: Lab, p: Profile) -> None:
    """Reset Basic and Reset Full leave Baking Message as I set it."""
    lab.ask("put", values={MESSAGE: OFF})
    found = []
    for basic in (True, False):
        reset(lab, basic)
        found.append(lab.ask("get", id=MESSAGE))
    lab.saw("after Reset Basic and Reset Full", found)
    assert found == [OFF, OFF]


@case(FEATURE, on=EMULATOR, new=True, not_on_camera="it writes a saved Myset into the store", given=ready,
      covers=["baking_message/myset"])  # fmt: skip
def test_myset(lab: Lab, p: Profile) -> None:
    """Loading a Myset leaves Baking Message as it is, whatever it was when I saved the Myset."""
    lab.save_myset(1, SAVED[1] | {MESSAGE: ON})
    lab.ask("put", values={MESSAGE: OFF, FN_FUNCTION: MYSET1})
    lab.press(FN)
    is_on(lab, 1)
    assert lab.ask("get", id=MESSAGE) == OFF


@case(FEATURE, on=CAMERA, seconds=260, shutter=1, card="raw",
      covers=["baking_message/preview", "baking_message/save", "baking_message/off", "baking_message/row"],
      camera_only=("the box", "the symbols", "the pictures"))  # fmt: skip
def test_on_the_camera(c: CameraCase) -> None:
    """RAW Data Edit shows my two messages, and "Busy" after I choose Off in the menu. The picture is the same."""
    c.start({10: 4, 111: 2, 363: 0})
    c.take(1, keep=True)
    c.wrote |= {CURSOR, 159, 681, MESSAGE}
    c.ways_back.append(lambda: c.lab.menu(*ROW, choose="On"))
    made, said = [], []
    for choice in ("On", "Off"):
        c.lab.menu(*ROW, choose=choice)

        def press() -> None:
            """The menu's way to RAW Data Edit and Current; OK for the preview, then Yes. The box's text stays in memory."""
            camrecipes.to_raw_data_edit(c.env.cam)
            for _ in range(c.lab.ask("get", id=CURSOR)):
                c.lab.press("UP")
            for _ in range(2):
                c.lab.press("OK")
                c.lab.wait(DEVELOPS)
                said.append(box(c.lab))

        made += take_jpegs(c, 1, press)
    c.measure("the box", said, [BAKING, DELIVERY, BUSY, BUSY])
    c.measure("the symbols", symbols(c.lab), [SIZE, SIZE])
    with Image.open(made[0]["path"]) as on, Image.open(made[1]["path"]) as off:
        c.measure("the pictures", ImageChops.difference(on, off).getbbox(), None)
