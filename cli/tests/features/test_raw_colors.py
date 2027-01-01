"""Edits of eight colors, Grain, Mist and All Edits on the Custom1 and Custom2 strips of RAW Data Edit
(experiments/2026-12-30-raw-edit-colors/NOTES.md)."""

from __future__ import annotations

import contextlib
import hashlib
import io
import lzma
import re
import struct
import tempfile
import zlib
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
from envs import REPORTS, ROOT
from fanout import Profile
from feature_checks import FN, FN_FUNCTION, MYSET1, in_pasm, log_on, ready, spec
from featurecases import CameraCase, case
from featurelab import Lab
from PIL import Image, ImageStat
from test_camera_api import api
from test_mysets import SAVED, is_on
from test_raw_art_bkt import (
    ART_BKT,
    CURSOR,
    CUSTOM1,
    CUSTOM1_MODE,
    LIST_SHOWS,
    PHOTO_SHOWS,
    PIN_HOLE,
    STRIP_SHOWS,
    playback,
    shows,
    to_list,
    to_raw_edit,
    until_shown,
)
from test_raw_saturation import SATURATION, reset, take_jpegs
from test_raw_sharpness import CUSTOM2, DEVELOPS, ROW, SHARP, no_display

from epm2mod import camprim, camrecipes, camrun
from epm2mod.looks import lookfile, records
from epm2mod.lutcheck import DEVELOP
from epm2mod.paths import RepoPaths
from epm2mod.testcases import CAMERA, EMULATOR

FEATURE = "Color, grain and mist in RAW Data Edit"
CUSTOM2_MODE = 510
NATURAL, I_ENHANCE, FILM, DRAMATIC_TONE = 2, 7, 100, 109
NO_EFFECT = "No effect in this mode"
#: Where the settings store has the two arrays with the edits of Custom1 and Custom2, and the bytes of one.
ARRAYS = {CUSTOM1: 0x603A0E38 + 8 * 0x5F0 + 4, CUSTOM2: 0x603A0E38 + 8 * 0x5F1 + 4}
ARRAY = 63
#: The rows' settings: Color to All Edits. The place of a value in the array: 3 for each color, then grain and mist.
COLOR, HUE, PURITY, LUMINANCE, GRAIN, MIST, ALL_EDITS = range(15059, 15066)
BLUE, GRAIN_AT, MIST_AT, OFF_AT = 5, 24, 25, 26
#: The weight of the photo with Mist Off (0 = no mist), Low and High (gen/raw-edit-colors/glow.py).
MIST_WEIGHTS = (0, 213, 171)
#: Date Stamp of Custom1; that of Custom2 follows. Both are at the end of Custom2's array.
DATE, DATE_AT = 15122, 56
ASPECT, DATE_ORDER = 515, 20
#: Each row's setting on the strip of Custom1, in order (the first one after the last).
STRIP = (501, 495, 497, 499, 515, SHARP[1], SATURATION[1], *range(COLOR, ALL_EDITS), 15122, ALL_EDITS, 517, 519, 513, 509)  # fmt: skip
#: The setting with the first value of Custom1, the hue of red.
FIRST = 15003
#: Setting 293 is 60 after Reset Full, and the first use of a strip clears the arrays then.
CLEARED = 293
#: The words that name the camera's color tables, 52 bytes apart, and that of the film simulations.
TABLES = (*range(0x7E78B884, 0x7E78B884 + 52 * 32, 52), 0x7EE40728)
#: The passes of Star Light and of Soft Focus, which make the grain and the mist.
PASSES = ((0x7E856DC8, 16), (0x7E857E5C, 84))
#: The image stage that a development goes through, and the word with the color table that it uses, plus 336.
STAGE, IN_USE = 0x7E56B932, 0x6050E08C + 884
#: Edits for the tests: the 24 color values, a grain, and Mist High.
EDITS = [(7 * n) % 15 - 7 for n in range(24)] + [5, 2]
#: The sha256 of the color table for EDITS, from the Python copy of the firmware's code (scripts/arcs.py of the experiment).
TABLE = "4d7005cb4784f202ade26e9fd11df34066273661ed6202be90d790278a53265c"


def colors(**values: tuple[int, int, int]) -> list[int]:
    """The 26 edits with (hue, saturation, luminance) for each color that is named."""
    names = ("red", "orange", "yellow", "green", "aqua", "blue", "purple", "magenta")
    return [v for name in names for v in values.get(name, (0, 0, 0))] + [0, 0]


#: An edit for each way to work with Natural's own color regions: they stay, or region 9 (pale yellow-green) goes before the others, or
#: the edit replaces them because its own borders would show. The sha256 of its color table in Natural, from arcs.py.
WAYS = {
    "kept": (colors(blue=(0, 0, -7)), "ca06843e76ac5216dea706c9c878e71208286c38b8de512e1d913e98e1b5c99c"),
    "region 9 first": (
        colors(yellow=(0, 5, 0), green=(0, 5, 0)), "2a66a4ce33b5d00f0b20bec4a5217cf8e50b384d92d00deef304ebd1f4a08c92",
    ),
    "replaced": (
        colors(blue=(0, 0, -7), aqua=(-7, 0, 5)), "25d32a206166febc340a55353a7d9cf470abf6ad184cc5c58869c3b6554f6426",
    ),
}  # fmt: skip
#: Orange Saturation +1 and Yellow Saturation -7 in Natural.
ONE_STEP = "09e2dc5be63b21077c74d9bdebad5b6cdb733ce9f798344193edb0503e74a3f9"
#: The first of them in a film simulation, which has no regions of its own.
NO_REGIONS = "b4e580da85b98ecd3d11c7a643d2cb7b934536869919d1bd70d65e8e01c27bd6"
#: Not 0: the film simulation in ART 1 keeps the color regions of Natural (gen/natural-regions).
KEEPS_REGIONS = 0x7E4D4091
TWIN = "it needs a RAW and a stand-in for the image engine; Color, grain and mist in RAW Data Edit.edits does it on the camera"
#: Memory that nothing uses, for a take of our own
TAKE = 0x64000000
STAGE_ONLY = "it reads the numbers that the emulator's image stage gets"


def signed(values: bytes) -> list[int]:
    """Bytes as signed values."""
    return list(struct.unpack(f"{len(values)}b", values))


def edits(lab: Lab, slot: int = CUSTOM1) -> list[int]:
    """The 24 color values, the grain, the mist, and 1 when All Edits is Off."""
    (at,) = struct.unpack("<I", lab.peek(ARRAYS[slot], 4))
    return signed(lab.peek(at, OFF_AT + 1))


def store(lab: Lab, slot: int, values: list[int]) -> None:
    """Give a slot values, as its rows do."""
    (at,) = struct.unpack("<I", lab.peek(ARRAYS[slot], 4))
    lab.ask("poke", at=at, bytes=[v & 255 for v in values])


def dates(lab: Lab) -> list[int]:
    """Date Stamp of Custom1 and Custom2: 1 = On."""
    (at,) = struct.unpack("<I", lab.peek(ARRAYS[CUSTOM2], 4))
    return list(lab.peek(at + DATE_AT, 2))


def words(lab: Lab) -> bytes:
    """What a development with edits changes for its time."""
    return b"".join(lab.peek(at, n) for at, n in (*((t, 4) for t in TABLES), *PASSES))


def said(lab: Lab, row: int) -> str:
    """The text of a row, which the camera writes to its RAM."""
    cell = spec("raw-edit-colors")["CELLS"] + 64 * row
    return lab.peek(cell, 64).decode("utf-16-le", "replace").split("\0")[0]


def on_row(row: int, mode: int = PIN_HOLE, looks: bool = False, **values: list[int]):  # type: ignore[no-untyped-def]
    """A set-up: playback, with the cursor of RAW Data Edit on ``row``; the strips open on Color, Custom1 has the
    Picture Mode ``mode`` and Custom2 Vivid, and ``custom1`` and ``custom2`` are the slots' edits.
    """

    def given(lab: Lab, p: Profile) -> None:
        lab.ask(
            "put",
            values={
                CUSTOM1_MODE: mode,
                CUSTOM2_MODE: 1,
                449: int(not looks),
                CLEARED: 0,
                ROW[CUSTOM1]: COLOR,
                ROW[CUSTOM2]: COLOR,
            },
        )
        store(lab, CUSTOM1, values.get("custom1", [0] * ARRAY))
        store(lab, CUSTOM2, values.get("custom2", [0] * ARRAY))
        playback(lab, p)
        for _ in range(ART_BKT - row):
            lab.key("UP")

    return given


def moved(lab: Lab, old: int) -> bool:
    """True when the cursor of Custom1's strip is on another row than ``old``."""
    return bool(lab.ask("get", id=ROW[CUSTOM1]) != old)


def to(lab: Lab, row: int) -> None:
    """DOWN on the open strip of Custom1 until the cursor is on the row of a setting."""
    for _ in STRIP:
        here = lab.ask("get", id=ROW[CUSTOM1])
        if here == row:
            return
        lab.key("DOWN")
        lab.until(partial(moved, lab, here))
    raise AssertionError(f"no row {row}")


# ``go_to``, ``at_row``, ``at_row_logged`` and ``at_row_dated`` are for the emulator's cases. Camera cases reach ``to``, ``on_row``,
# ``logged`` and ``dated`` by their names, so a change there makes their results old: put each two together after the release.
def go_to(lab: Lab, row: int) -> None:
    """The shorter way on the open strip of Custom1 to the row of a setting."""
    here = lab.ask("get", id=ROW[CUSTOM1])
    down = (STRIP.index(row) - STRIP.index(here)) % len(STRIP)
    key, steps = min(("DOWN", down), ("UP", len(STRIP) - down), key=lambda way: way[1])
    for _ in range(steps % len(STRIP)):
        here = lab.ask("get", id=ROW[CUSTOM1])
        lab.press(key)
        assert lab.until(partial(moved, lab, here)), f"{key} did not leave row {here}"
    assert lab.ask("get", id=ROW[CUSTOM1]) == row


def at_row(row: int, mode: int = PIN_HOLE, looks: bool = False, **values: list[int]):  # type: ignore[no-untyped-def]
    """A set-up: as ``on_row``, with ``to_raw_edit``."""

    def given(lab: Lab, p: Profile) -> None:
        slots = {CUSTOM1_MODE: mode, CUSTOM2_MODE: 1, ROW[CUSTOM1]: COLOR, ROW[CUSTOM2]: COLOR}  # fmt: skip
        lab.ask("put", values={CURSOR: row, CLEARED: 0, **slots})
        store(lab, CUSTOM1, values.get("custom1", [0] * ARRAY))
        store(lab, CUSTOM2, values.get("custom2", [0] * ARRAY))
        to_raw_edit(lab, looks)

    return given


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=at_row(CUSTOM1),
    starts=no_display,
    covers=["raw_colors/rows"],
)
def test_the_rows(lab: Lab, p: Profile) -> None:
    """The strip of Custom1 has Sharpness, Saturation, Color, Hue, Saturation of the color, Luminance, Grain, Mist,
    Date Stamp and All Edits between the aspect ratio and Noise Filter, and Custom2 has the same.
    """
    shows(lab, "RIGHT", STRIP_SHOWS)
    seen = []
    for _ in STRIP:
        seen.append(lab.ask("get", id=ROW[CUSTOM1]))
        lab.press("DOWN")
        lab.until(partial(moved, lab, seen[-1]))
    lab.saw("rows", seen)
    first = STRIP.index(COLOR)
    assert seen == [*STRIP[first:], *STRIP[:first]]
    texts = [said(lab, n) for n in range(5)]
    assert texts == ["Red: H0 S0 L0", "Red Hue", "Red Saturation", "Red Luminance", "Grain"]  # fmt: skip


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=at_row(CUSTOM1, custom2=EDITS),
    starts=no_display,
    covers=["raw_colors/step", "raw_colors/limit"],
)
def test_the_keys(lab: Lab, p: Profile) -> None:
    """The rows Hue, Saturation and Luminance change the chosen color alone, from -7 to +7, Grain goes from 0 to 7,
    and Mist from Off to High. The Color row shows the values. Custom2 keeps its own."""
    shows(lab, "RIGHT", STRIP_SHOWS)
    lab.press("RIGHT " * BLUE)
    go_to(lab, HUE)
    lab.press("RIGHT " * 9)
    go_to(lab, LUMINANCE)
    lab.press("LEFT " * 9)
    lab.saw("text", said(lab, 0))
    assert said(lab, 0) == "Blue: H+7 S0 L-7" and said(lab, 3) == "Blue Luminance"
    go_to(lab, GRAIN)
    lab.press("LEFT")
    lab.press("RIGHT " * 9)
    go_to(lab, MIST)
    lab.press("LEFT")
    lab.press("RIGHT " * 4)
    want = [0] * 27
    want[3 * BLUE], want[3 * BLUE + 2] = 7, -7
    want[GRAIN_AT], want[MIST_AT] = 7, 2
    lab.saw("Custom1 and Custom2", (edits(lab), edits(lab, CUSTOM2)))
    assert edits(lab) == want
    assert edits(lab, CUSTOM2)[:26] == EDITS


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=lambda lab, p: at_row_logged(lab, p, [0] * 25 + [7]),
    starts=no_display,
    covers=["raw_colors/mist-old"],
)
def test_a_mist_of_an_older_build(lab: Lab, p: Profile) -> None:
    """A slot with the value 7 of raw-edit-colors-8 develops with High. LEFT goes to Low, then to Off."""
    shows(lab, "RIGHT", STRIP_SHOWS)
    with lab.expect_event(
        "raw_edit_start",
        weight={"raw": "0x00AB0000", "grain": 0, "mist": MIST_WEIGHTS[2]},
    ):
        shows(lab, "OK", LIST_SHOWS, ms=8000)
    shows(lab, "MENU", STRIP_SHOWS)
    seen = []
    go_to(lab, MIST)
    for _ in range(3):
        lab.press("LEFT")
        seen.append(edits(lab)[MIST_AT])
    lab.saw("Mist", seen)
    assert seen == [1, 0, 0]


def mist_row(lab: Lab) -> int:
    """The row of the table of Mist that the last development used, one for each range of focal lengths."""
    syms = spec("raw-edit-colors")
    (at,) = struct.unpack("<I", lab.peek(syms["MIST_AT"], 4))
    return int(at - syms["MIST"]) // 2


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw",
    given=at_row(CUSTOM1, custom1=[0] * 25 + [1]),
    starts=no_display,
    covers=["raw_colors/mist-focal"],
)
def test_mist_and_the_focal_length(lab: Lab, p: Profile) -> None:
    """The glow of Mist takes its width from the focal length in the RAW: under 40 mm, from 40 mm, and from 85 mm. A RAW without one, as from a lens
    without contacts, develops as one under 40 mm.
    """
    find = spec("raw-edit-colors")["MIST_ROW"]
    seen = {}
    for mm, parts in {"17": (17, 1), "39.9": (399, 10), "42": (42, 1), "84": (84, 1), "150": (1500, 10), "none": (0, 0)}.items():  # fmt: skip
        lab.ask("poke", at=TAKE + 0x950, bytes=list(struct.pack("<2I", *parts)))
        lab.ask("piece", at=find, to=TAKE, regs={7: TAKE}, stack={0: TAKE})
        seen[mm] = mist_row(lab)
    lab.saw("the rows", seen)
    assert seen == {"17": 0, "39.9": 0, "42": 1, "84": 1, "150": 2, "none": 0}
    shows(lab, "OK", LIST_SHOWS, ms=8000)
    assert mist_row(lab) == 0  # the RAW of the test is from 17 mm


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=at_row(CUSTOM1),
    starts=no_display,
    covers=["raw_colors/ratio"],
)
def test_the_ratios(lab: Lab, p: Profile) -> None:
    """The Aspect row has the camera's five ratios in their order, then 21:9 and 65:24. From the last one RIGHT goes to 4:3, as before."""
    lab.ask("put", values={ASPECT: 1})
    shows(lab, "RIGHT", STRIP_SHOWS)
    go_to(lab, ASPECT)
    seen = []
    for key in ("RIGHT",) * 7 + ("LEFT",):
        lab.press(key)
        seen.append(lab.ask("get", id=ASPECT))
    lab.saw("ratios", seen)
    assert seen == [3, 2, 4, 9, 7, 8, 1, 8]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=at_row(CUSTOM1),
    starts=no_display,
    covers=["raw_colors/date"],
)
def test_the_date_row(lab: Lab, p: Profile) -> None:
    """Date Stamp is Off until I switch it On, and Custom2 has its own."""
    shows(lab, "RIGHT", STRIP_SHOWS)
    go_to(lab, DATE)
    seen = [dates(lab)]
    for key in ("RIGHT", "LEFT", "RIGHT"):
        lab.press(key)
        seen.append(dates(lab))
    lab.saw("Date Stamp of Custom1 and Custom2", seen)
    assert seen == [[0, 0], [1, 0], [0, 0], [1, 0]]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=at_row(CUSTOM1, custom1=EDITS),
    starts=no_display,
    covers=["raw_colors/off", "raw_colors/on"],
)
def test_all_edits(lab: Lab, p: Profile) -> None:
    """All Edits Off sets every edit of the slot to 0, Sharpness, Saturation and Date Stamp too, and leaves the aspect ratio. On
    brings them back. A new value while it is Off brings them back too, and the step counts from the old value.
    """
    more = (SHARP[1], SATURATION[1])
    lab.ask("put", values={more[0]: -2, more[1]: 3, ASPECT: 8})
    shows(lab, "RIGHT", STRIP_SHOWS)
    go_to(lab, DATE)
    lab.press("RIGHT")
    go_to(lab, ALL_EDITS)

    def now() -> tuple[list[int], list[int], list[int]]:
        return edits(lab), [lab.ask("get", id=i) for i in more], dates(lab)

    found = []
    for key in ("LEFT", "RIGHT", "LEFT"):
        lab.press(key)
        found.append(now())
    lab.saw("Off, On, Off", found)
    off, on = ([0] * 26 + [1], [0, 1], [0, 0]), ([*EDITS, 0], [-2, 3], [1, 0])
    assert found == [off, on, off]
    assert lab.ask("get", id=ASPECT) == 8
    found = []
    for row, key in ((HUE, "RIGHT"), (HUE, "LEFT"), (HUE, "LEFT"), (SHARP[1], "RIGHT"), (DATE, "RIGHT")):  # fmt: skip
        go_to(lab, row)
        lab.press(key)
        found.append(now())
        go_to(lab, ALL_EDITS)
        lab.press("LEFT")
        assert now() == off
    lab.saw("a key while All Edits is Off", found)
    # the hue of red goes from -7 to -6, back, and stays there
    one = ([-6, *EDITS[1:], 0], *on[1:])
    sharp = (on[0], [-1, 3], [1, 0])
    assert found == [one, on, on, sharp, sharp]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=at_row(CUSTOM1, DRAMATIC_TONE, custom1=EDITS),
    starts=no_display,
    covers=["raw_colors/no-effect"],
)
def test_dramatic_tone(lab: Lab, p: Profile) -> None:
    """With Dramatic Tone in the slot, the Color row says that the color edits have no effect."""
    shows(lab, "RIGHT", STRIP_SHOWS)
    lab.saw("text", said(lab, 0))
    assert said(lab, 0) == NO_EFFECT


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=at_row(CUSTOM1, I_ENHANCE, custom1=EDITS),
    starts=no_display,
    covers=["raw_colors/no-effect"],
)
def test_i_enhance(lab: Lab, p: Profile) -> None:
    """With i-Enhance in the slot, the Color row says that the color edits have no effect."""
    shows(lab, "RIGHT", STRIP_SHOWS)
    lab.saw("text", said(lab, 0))
    assert said(lab, 0) == NO_EFFECT


def halfway(lab: Lab) -> tuple[bytes, bytes, bytes]:
    """OK for a preview that stops for 4 s in the image stage. The words before it and in it, and its color table."""
    own = words(lab)
    lab.ask("slow", at=STAGE, ms=4000)
    lab.key("OK", 500)
    lab.ask("slow", at=STAGE, ms=0)  # only this one sleeps: some modes run it again
    during = words(lab)
    (at,) = struct.unpack("<I", during[:4])
    return own, during, lab.peek(at, 3028)


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw looks",
    given=at_row(CUSTOM1, FILM, looks=True, custom1=EDITS),
    starts=no_display,
    covers=["raw_colors/develop", "raw_colors/next"],
)
def test_the_color_table(lab: Lab, p: Profile) -> None:
    """A development with a film simulation uses the color table of the slot's edits. After it [Current] with the same film
    simulation has the camera's own again, and so do live view and a photo, which read the same words.
    """
    own, during, table = halfway(lab)
    lab.saw("sha256 of the table", hashlib.sha256(table).hexdigest())
    assert len(set(struct.unpack("<33I", during[:132]))) == 1  # in every Picture Mode
    assert hashlib.sha256(table).hexdigest() == TABLE
    until_shown(lab, LIST_SHOWS, ms=20000)
    mine = lab.peek(IN_USE, 4)
    assert words(lab) == own
    shows(lab, "MENU", LIST_SHOWS)
    lab.press("UP")
    lab.ask("put", values={111: FILM})
    shows(lab, "OK", LIST_SHOWS, ms=8000)
    current = lab.peek(IN_USE, 4)
    assert current != mine
    assert struct.unpack("<I", current)[0] - 336 in struct.unpack("<33I", own[:132])
    assert words(lab) == own


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw",
    given=at_row(CUSTOM2, custom2=EDITS),
    starts=no_display,
    covers=["raw_colors/develop"],
)
def test_custom2(lab: Lab, p: Profile) -> None:
    """A development with Custom2 uses the color table of Custom2's edits, not of Custom1's."""
    _, _, table = halfway(lab)
    assert hashlib.sha256(table).hexdigest() == TABLE


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw",
    given=at_row(CUSTOM1, NATURAL, custom1=WAYS["kept"][0]),
    starts=no_display,
    covers=["raw_colors/ways"],
)
def test_regions_kept(lab: Lab, p: Profile) -> None:
    """An edit of blue in Natural leaves all color regions of Natural on."""
    _, _, table = halfway(lab)
    lab.saw("sha256 of the table", hashlib.sha256(table).hexdigest())
    assert hashlib.sha256(table).hexdigest() == WAYS["kept"][1]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw",
    given=at_row(CUSTOM1, NATURAL, custom1=WAYS["region 9 first"][0]),
    starts=no_display,
    covers=["raw_colors/ways"],
)
def test_region_9_first(lab: Lab, p: Profile) -> None:
    """An edit of yellow and green in Natural keeps Natural's regions but one, and puts region 9 before the others."""
    _, _, table = halfway(lab)
    lab.saw("sha256 of the table", hashlib.sha256(table).hexdigest())
    assert hashlib.sha256(table).hexdigest() == WAYS["region 9 first"][1]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw",
    given=at_row(CUSTOM1, NATURAL, custom1=WAYS["replaced"][0]),
    starts=no_display,
    covers=["raw_colors/ways"],
)
def test_regions_replaced(lab: Lab, p: Profile) -> None:
    """An edit whose borders would show next to Natural's regions replaces them."""
    _, _, table = halfway(lab)
    lab.saw("sha256 of the table", hashlib.sha256(table).hexdigest())
    assert hashlib.sha256(table).hexdigest() == WAYS["replaced"][1]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw",
    given=at_row(CUSTOM1, NATURAL, custom1=colors(orange=(0, 1, 0), yellow=(0, -7, 0))),
    starts=no_display,
    covers=["raw_colors/one-step"],
)
def test_neighbors_with_opposite_signs(lab: Lab, p: Profile) -> None:
    """Orange Saturation +1 next to Yellow Saturation -7 leaves the effect of Yellow between the two."""
    _, _, table = halfway(lab)
    lab.saw("sha256 of the table", hashlib.sha256(table).hexdigest())
    assert hashlib.sha256(table).hexdigest() == ONE_STEP


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw looks",
    given=at_row(CUSTOM1, FILM, looks=True, custom1=WAYS["kept"][0]),
    starts=no_display,
    covers=["raw_colors/ways"],
)
def test_film_without_regions(lab: Lab, p: Profile) -> None:
    """In a film simulation, which has no color regions, the edit works alone."""
    _, _, table = halfway(lab)
    lab.saw("sha256 of the table", hashlib.sha256(table).hexdigest())
    assert hashlib.sha256(table).hexdigest() == NO_REGIONS


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw looks",
    given=at_row(CUSTOM1, FILM, looks=True, custom1=WAYS["kept"][0]),
    starts=no_display,
    covers=["raw_colors/ways"],
)
def test_film_with_regions(lab: Lab, p: Profile) -> None:
    """In a film simulation that keeps the color regions of Natural, the edit leaves them on."""
    lab.ask("poke", at=KEEPS_REGIONS, bytes=[1])
    _, _, table = halfway(lab)
    lab.saw("sha256 of the table", hashlib.sha256(table).hexdigest())
    assert hashlib.sha256(table).hexdigest() == WAYS["kept"][1]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw",
    given=at_row(CUSTOM1, NATURAL, custom2=EDITS),
    starts=no_display,
    covers=["raw_colors/neutral"],
)
def test_neutral(lab: Lab, p: Profile) -> None:
    """With every value of the slot at 0, a development changes nothing in the camera, whatever the other slot has."""
    own, during, _ = halfway(lab)
    assert own == during


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera="it needs a development that stops halfway",
    card="raw",
    given=at_row(CUSTOM1, custom1=EDITS),
    starts=no_display,
    covers=["raw_colors/stop"],
)
def test_a_key_during_a_development(lab: Lab, p: Profile) -> None:
    """When I press MENU, PLAY and the shutter button while a development runs, the camera has its own colors after it."""
    own, during, _ = halfway(lab)
    assert during != own
    for key in ("MENU", "PLAY", "S1"):
        lab.key(key, 200)
    until_shown(lab, LIST_SHOWS, ms=20000)
    assert words(lab) == own


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera="it needs a development that fails",
    card="raw",
    given=at_row(CUSTOM1, custom1=EDITS),
    starts=no_display,
    covers=["raw_colors/stop"],
)
def test_a_failed_development(lab: Lab, p: Profile) -> None:
    """When a development fails, the camera has its own colors after it."""
    own, during, _ = halfway(lab)
    assert during != own
    # the answer of the development, on its way to RAW Data Edit: error 9
    lab.ask("watch", at=0x7E50698E, name="failed", set={0: 9})
    until_shown(lab, PHOTO_SHOWS, ms=25000)
    assert words(lab) == own


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera="it switches the camera off",
    card="raw",
    given=at_row(CUSTOM1, custom1=EDITS),
    starts=no_display,
    covers=["raw_colors/stop"],
)
def test_power_off_during_a_development(lab: Lab, p: Profile) -> None:
    """When I switch the camera off while a development runs, it has its own colors before it is off and after the next
    start."""
    own, during, _ = halfway(lab)
    assert during != own
    lab.key("POWER", 8000)
    off = words(lab)
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json")
    assert (off, words(lab)) == (own, own)


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw",
    given=at_row(ART_BKT, custom1=EDITS, custom2=EDITS),
    starts=no_display,
    covers=["raw_colors/next"],
)
def test_art_bkt(lab: Lab, p: Profile) -> None:
    """ART BKT has no edit of a slot."""
    own, during, _ = halfway(lab)
    until_shown(lab, LIST_SHOWS, ms=20000)
    assert own == during == words(lab)


def logged(lab: Lab, p: Profile, values: list[int] = EDITS) -> None:
    """A set-up: the cursor on Custom1 with edits, and Debug Log On since then (``playback``: not from the start)."""
    on_row(CUSTOM1, custom1=values)(lab, p)
    lab.live_view()
    log_on(lab)
    for key, wait in (("PLAY", 1500), ("OK", 900), ("OK", 1500)):
        lab.key(key, wait)
    for _ in range(CUSTOM1 - lab.ask("get", id=CURSOR)):
        lab.key("DOWN")


def at_row_logged(lab: Lab, p: Profile, values: list[int] = EDITS) -> None:
    """A set-up: the cursor on Custom1 with edits, and Debug Log On since then (``playback``: not from the start)."""
    at_row(CUSTOM1, custom1=values)(lab, p)
    lab.live_view()
    log_on(lab)
    to_list(lab)


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=at_row_logged,
    starts=no_display,
    covers=["raw_colors/preview"],
)
def test_a_new_preview(lab: Lab, p: Profile) -> None:
    """OK makes a new preview after I change a value of any color, and none when I changed nothing. The log shows the edits,
    the grain with both signs and the mist."""
    shows(lab, "RIGHT", STRIP_SHOWS)
    with (
        lab.expect_event(
            "raw_edit_start",
            weight={"raw": "0x00AB003C", "grain": 60, "mist": 171},
        ),
        lab.expect_event("raw_edit_table", way="replaced", why="too many arcs"),
    ):
        with lab.expect_event("raw_edit_add", weight=-60):
            with lab.expect_event("raw_edit_add", weight=85):
                with lab.expect_event("raw_edit_end", result=0):
                    shows(lab, "OK", LIST_SHOWS, ms=8000)
    shows(lab, "MENU", STRIP_SHOWS)
    lab.ask("watch", at=STAGE, name="stage")
    lab.ask("events")
    lab.key("OK", 8000)
    again = stages(lab.ask("events"))
    shows(lab, "MENU", STRIP_SHOWS)
    with lab.expect_event("raw_edit_set", place=15003, value=EDITS[0] + 1):
        go_to(lab, HUE)
        lab.key("RIGHT")
    new = stages(shows(lab, "OK", LIST_SHOWS, ms=8000))
    lab.saw("stages without and with a new value", (again, new))
    assert not again


def stages(events: list[list[Any]]) -> int:
    """How often the image stage ran."""
    return sum(e[0] == "stage" for e in events)


#: The area with the date: pixels, and where it starts from the lower right corner of the crop.
AREA, CORNER = (900, 224), (200 + 764 + 64, 200 + 96 + 64)
#: The emulator has no image hardware, so the pass gets no picture. This is one of 4608 x 3456 pixels, Y Cb Y Cr, in memory that nothing uses.
PICTURE, LINE = 0x64000000, 2 * 4608
#: A gray area of it, and the sha256 of the area with the date of the RAW, 2026-11-09, from the model in date_check.py of the experiment.
GRAY = bytes((120, 127, 120, 126))
DATED = {
    "26 11  9": "89336377a8be4860a50d3366b7a518635615d31286c6e725a7402760077728e1",
    " 9 11 26": "a4be7ce6e81fb6ab282ba35f355d841eab228abb55d694dae2e86f550bdac6cb",
    "11  9 26": "2e9d9bb0e46b07cdc9ae310ed3979ced33be6082d053b8aff0e0ec8eac2674ae",
}


def stamped(
    lab: Lab, size: tuple[int, int], events: list[tuple[str, dict[str, Any]]]
) -> str:
    """OK for a preview with the date on a gray picture, for a crop of ``size``. The sha256 of the date's area after it."""
    at = (
        PICTURE
        + LINE * ((3456 + size[1]) // 2 - CORNER[1])
        + 2 * ((4608 + size[0]) // 2 - CORNER[0])
    )
    for y in range(AREA[1]):
        lab.ask("poke", at=at + LINE * y, bytes=list(GRAY * (AREA[0] // 2)))
    # SIZED: the pass has the address of the picture in d3
    lab.ask(
        "watch", at=spec("raw-edit-colors")["SIZED"], name="picture", set={3: PICTURE}
    )
    own = words(lab)
    with contextlib.ExitStack() as after:
        for name, fields in events:
            after.enter_context(lab.expect_event(name, **fields))
        shows(lab, "OK", LIST_SHOWS, ms=200000)
    assert words(lab) == own
    return hashlib.sha256(
        b"".join(lab.peek(at + LINE * y, 2 * AREA[0]) for y in range(AREA[1]))
    ).hexdigest()


def dated(order: int, ratio: int, custom1: list[int]):  # type: ignore[no-untyped-def]
    """A set-up: Date Stamp On, with the camera's order of year, month and day, the ratio and the edits of Custom1, and Debug Log On."""

    def given(lab: Lab, p: Profile) -> None:
        logged(lab, p)
        store(lab, CUSTOM1, custom1)
        store(lab, CUSTOM2, [0] * DATE_AT + [1, 0])
        lab.ask("put", values={DATE_ORDER: order, ASPECT: ratio})

    return given


def at_row_dated(order: int, ratio: int, custom1: list[int]):  # type: ignore[no-untyped-def]
    """A set-up: Date Stamp On, with the camera's order of year, month and day, the ratio and the edits of Custom1, and Debug Log On."""

    def given(lab: Lab, p: Profile) -> None:
        at_row_logged(lab, p)
        store(lab, CUSTOM1, custom1)
        store(lab, CUSTOM2, [0] * DATE_AT + [1, 0])
        lab.ask("put", values={DATE_ORDER: order, ASPECT: ratio})

    return given


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw",
    given=at_row_dated(0, 1, [0] * 27),
    starts=no_display,
    covers=["raw_colors/date"],
)
def test_the_date_alone(lab: Lab, p: Profile) -> None:
    """With Date Stamp On and every other edit at 0, the date is in the lower right corner: year, month, day."""
    done = (
        ("raw_edit_start", {"grain": 0, "mist": 0}),
        ("raw_edit_date", {"step": "ready"}),
        ("raw_edit_end", {"result": 0}),
    )
    got = stamped(lab, (4608, 3456), list(done))
    lab.saw("sha256 of the area", got)
    assert got == DATED["26 11  9"]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw",
    given=at_row_dated(1, 8, [0] * 24 + [5, 2, 0]),
    starts=no_display,
    covers=["raw_colors/date", "raw_colors/ratio"],
)
def test_the_date_with_grain_and_mist(lab: Lab, p: Profile) -> None:
    """The date goes into the corner of a 65:24 crop, in the camera's order day, month, year, beside Grain and Mist."""
    done = (
        ("raw_edit_crop", {"ratio": 8, "height": 1704}),
        ("raw_edit_start", {"grain": 60, "mist": 171}),
        ("raw_edit_date", {"step": "ready"}),
        ("raw_edit_add", {"weight": 85}),
        ("raw_edit_end", {"result": 0}),
    )
    got = stamped(lab, (4608, 1704), list(done))
    lab.saw("sha256 of the area", got)
    assert got == DATED[" 9 11 26"]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw",
    given=at_row_dated(2, 7, [0] * 27),
    starts=no_display,
    covers=["raw_colors/date", "raw_colors/ratio"],
)
def test_the_date_in_a_wide_crop(lab: Lab, p: Profile) -> None:
    """The date goes into the corner of a 21:9 crop, in the camera's order month, day, year."""
    done = ("raw_edit_crop", {"ratio": 7, "height": 1976}), ("raw_edit_date", {"step": "ready"})  # fmt: skip
    got = stamped(lab, (4608, 1976), list(done))
    lab.saw("sha256 of the area", got)
    assert got == DATED["11  9 26"]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=at_row_dated(0, 1, [0] * 27),
    starts=no_display,
    covers=["raw_colors/date"],
)
def test_the_date_waits_for_the_picture(lab: Lab, p: Profile) -> None:
    """The camera starts the first effect while the hardware still makes the picture. The date comes after that: its first record names
    the place in the picture, and the second one says ready."""
    lab.ask(
        "put", values={CUSTOM1_MODE: NATURAL}
    )  # an art filter would run before the date
    # the hardware's message "done"; bits 0-15 stand for the picture. Then the routine that draws
    lab.ask("watch", at=0x7E72A93C, name="done")
    lab.ask("watch", at=spec("raw-edit-colors")["SIZED"], name="date")
    with lab.expect_event("raw_edit_date", step="ready"):
        events = shows(lab, "OK", LIST_SHOWS, ms=8000)
    seen = [n for n, d0, *_ in events if n == "date" or n == "done" and d0 & 0xFFFF]
    lab.saw("the order", seen)
    assert seen == ["done", "date"]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=at_row_logged,
    starts=no_display,
    covers=["raw_colors/preview"],
)
def test_a_new_preview_with_the_date(lab: Lab, p: Profile) -> None:
    """OK makes a new preview after I switch Date Stamp On, and after I change the ratio."""
    shows(lab, "RIGHT", STRIP_SHOWS)
    shows(lab, "OK", LIST_SHOWS, ms=8000)
    lab.key("MENU", 1500)
    lab.ask("watch", at=STAGE, name="stage")
    found = []
    for row, key in ((DATE, "RIGHT"), (ASPECT, "LEFT")):
        go_to(lab, row)
        with lab.expect_event("raw_edit_set", place=DATE, value=1) if row == DATE else contextlib.nullcontext():  # fmt: skip
            lab.key(key)
        found.append(stages(shows(lab, "OK", LIST_SHOWS, ms=8000)))
        shows(lab, "MENU", STRIP_SHOWS)
    lab.saw("stages after each change", found)
    assert all(found)


def both(lab: Lab) -> list[list[int]]:
    """The edits of Custom1 and Custom2, and Date Stamp of each."""
    return [*(edits(lab, slot)[:26] for slot in (CUSTOM1, CUSTOM2)), dates(lab)]


def given_both(lab: Lab) -> list[list[int]]:
    """Give both slots edits, each its own; what they are."""
    lab.ask("put", values={CLEARED: 0})
    store(lab, CUSTOM1, EDITS)
    store(lab, CUSTOM2, EDITS[::-1] + [0] * (DATE_AT - 26) + [1, 1])
    return [EDITS, EDITS[::-1], [1, 1]]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera="it needs the camera switched off and on",
    covers=["raw_colors/off-on"],
)
def test_kept(lab: Lab, p: Profile) -> None:
    """The edits of both slots are there after I switch the camera off and on."""
    mine = given_both(lab)
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json")
    assert both(lab) == mine


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera="it resets the camera",
    card="raw",
    starts=lambda p: in_pasm(p) and no_display(p),
    covers=["raw_colors/reset"],
)
def test_reset(lab: Lab, p: Profile) -> None:
    """Reset Basic leaves the edits of both slots. After Reset Full they are 0 when I open RAW Data Edit's strip."""
    mine = given_both(lab)
    reset(lab, basic=True)
    assert both(lab) == mine and lab.ask("get", id=CLEARED) == 0
    reset(lab, basic=False)
    lab.ask("put", values={CURSOR: CUSTOM1})
    to_raw_edit(lab, again=True)
    shows(lab, "RIGHT", STRIP_SHOWS)
    lab.saw("after Reset Full", both(lab))
    assert both(lab) == [[0] * 26, [0] * 26, [0, 0]]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera="it writes a saved Myset into the store",
    given=ready,
    covers=["raw_colors/myset"],
)
def test_myset(lab: Lab, p: Profile) -> None:
    """Loading a Myset leaves the edits of both slots."""
    lab.save_myset(1, SAVED[1])
    mine = given_both(lab)
    lab.ask("put", values={FN_FUNCTION: MYSET1})
    lab.press(FN)
    is_on(lab, 1)
    assert both(lab) == mine and lab.ask("get", id=CLEARED) == 0


# ---- on the camera: each case brings its own RAW, a synthetic picture (make_raw.py of raw-edit-hsl)

RAW = Path(__file__).with_name("raw_colors.ORF.xz")
#: The same for Mist: a chart with four lamps in the dark (mist_raw.py in experiments/2026-12-31-raw-edit-aspect-date/scripts).
LAMPS_RAW = Path(__file__).with_name("raw_mist.ORF.xz")
#: Their middles in JPEG pixels, measured: the camera's correction of the lens moves them by up to 30 pixels.
LAMPS = {
    "white": (566, 473),
    "blue": (1698, 504),
    "red": (2787, 505),
    "green": (3910, 478),
}
#: The only name under which the camera takes a RAW over USB.
CARD_RAW = "LUTC9999.ORF"
#: Areas of the picture in JPEG pixels (left, top, right, bottom), without their borders.
AREAS = {
    "blue": (120, 400, 300, 500),
    "yellow": (2030, 400, 2130, 500),
    "between orange and yellow": (1800, 400, 1900, 500),
    "sky": (184, 662, 734, 772),
    "skin": (184, 932, 2214, 1042),
    "leaves": (2424, 932, 4454, 1042),
    "dark gray": (184, 1592, 884, 2192),
    "gray": (1124, 1592, 1824, 2192),
    "white": (1124, 2492, 1824, 3192),
}
#: The pixels of the Natural development at 0 with the firmware before the edits (raw-edit-probe-1 and -2, 2026-12-30).
NEUTRAL = "e7ea9c42fe8f919e6fd95dc80fe8320097a8095017f1f165d759977f521c009b"

Look = dict[str, tuple[float, ...]]


def bring_raw(c: CameraCase, raw: Path = RAW) -> None:
    """Write the RAW to the card, where it is the last picture, and restart, because playback lists it only then."""
    env = getattr(c.env, "env", None)
    if env is None:  # the emulator's card has a RAW already
        c.take(1, keep=True)
        c.shutter += 1  # its stand-in for the RAW
        return
    camera = env.camera
    # not the newest folder: after number 9999 the camera saves in the next one, which stays there, empty, for the next case
    there = c.lab.files()
    folders = [f.folder for f in there if re.fullmatch(r"\d{3}[^/\\]{5}", f.folder)]
    c.require("a picture on the card", bool(folders), folders[-1:])
    path = f"{max(folders)}/{CARD_RAW}"
    c.require("no RAW of the test beside it", path not in [f.path for f in there], path)  # fmt: skip
    env.expect(1, ("ORF",))
    camera.write_card([(f"DCIM/{path}", lzma.decompress(raw.read_bytes()))])
    restart_camera(c)
    env.own({f.handle: (f.path, f.size) for f in c.lab.files() if f.path == path})


def restart_camera(c: CameraCase) -> None:
    """Restart the camera, which then lists every file of the card in playback, and go to live view."""
    env = c.env.env

    def restart() -> Any:
        """The restart; the new link."""
        with c.released():
            cam = camrecipes.Cam(env.opener("mtp"), say=lambda _: None)
            again = camrecipes.restart_camera(cam, "mtp", env.opener)
            assert again is not None
            again.close()
        return c.env.link

    c.restarts(c.env.link, restart)
    c.lab.live_view()


def weights(starts: list[dict[str, Any]]) -> list[dict[str, int]]:
    """The weights of the grain and the mist in ``raw_edit_start`` records, each once: a preview and its JPEG have a
    record each."""
    found: list[dict[str, int]] = []
    for args in (r["args"] for r in starts):
        weight = {k: args["weight"][k] for k in ("grain", "mist")}
        if weight not in found:
            found.append(weight)
    return found


#: Seconds for a preview: the longest one took 1.13 s on the camera (2026-12-31).
PREVIEW = 4


def developed(
    c: CameraCase,
    jobs: list[tuple[list[int], bool]],
    more: Sequence[dict[int, int]] = (),
    keep: bool = False,
) -> list[str]:
    """Develop the RAW with Custom1 for each (edits, All Edits); the JPEGs. The slot has its own edits back at the end. ``more``:
    other settings for each job. ``keep``: the JPEGs stay on the card until the case ends, and none comes back.
    """
    c.wrote |= {CURSOR, 159, 681, ROW[CUSTOM1], SHARP[1], SATURATION[1]}
    lab = c.lab
    mine = edits(lab)
    c.require("All Edits of Custom1 is On", not mine[OFF_AT], mine)

    def give(values: list[int]) -> None:
        """Store these 26 values in Custom1."""
        now = edits(lab)
        c.put({FIRST + n: v for n, v in enumerate(values) if v != now[n]})

    logged: list[list[dict[str, int]]] = []

    def press() -> None:
        """The menu's way to Custom1; for each job its edits, OK for the preview, Yes, and Reset. All Edits Off is a key."""
        camrecipes.to_raw_data_edit(c.env.cam)
        steps = CUSTOM1 - lab.ask("get", id=CURSOR)
        for _ in range(abs(steps)):
            lab.press("DOWN" if steps > 0 else "UP")
        for n, (want, on) in enumerate(jobs):
            give(want)
            if more:
                c.put(more[n])
            if n:
                lab.press("OK")  # Reset
            if not on:
                lab.press("RIGHT")
                to(lab, ALL_EDITS)
                lab.key("LEFT")
                assert lab.until(lambda: edits(lab) == [0] * OFF_AT + [1])
            before = len(c.log("raw_edit_start"))
            lab.press("OK")
            lab.wait(PREVIEW)
            lab.press("OK")  # Yes
            lab.wait(DEVELOPS)
            logged.append(weights(c.log("raw_edit_start")[before:]))

    c.put({CLEARED: 0})
    c.ways_back.append(lambda: c.put(dict(enumerate([*mine[:26], 0], FIRST))))
    photos = take_jpegs(c, len(jobs), press, keep)
    date = [bool(m.get(DATE)) for m in more] or [False] * len(jobs)
    want = [
        [{"grain": 12 * v[GRAIN_AT], "mist": MIST_WEIGHTS[v[MIST_AT]]}]
        * (on and (any(v) or d))
        for (v, on), d in zip(jobs, date)
    ]
    c.measure("the log", logged, want)
    steps = [r["args"]["date"]["step"] for r in c.log("raw_edit_date")]
    dates = sum(on and d for (_, on), d in zip(jobs, date))
    c.measure(
        "steps of the date", steps, ["started", "ready"] * dates
    )  # any other step is a photo without its date
    c.measure("results in the log", {r["args"]["result"] for r in c.log("raw_edit_end")} <= {0}, True)  # fmt: skip
    return [] if keep else [p["path"] for p in photos]


def look(path: str) -> Look:
    """The mean Y, Cb, Cr of each area, and the deviation of Y in the gray one."""
    with Image.open(path) as photo:
        photo.draft("YCbCr", photo.size)
        found: Look = {}
        for name, box in AREAS.items():
            stat = ImageStat.Stat(photo.crop(box).convert("YCbCr"))
            found[name] = tuple(stat.mean)
            if name == "gray":
                found["noise"] = (stat.stddev[0],)
    return found


def pixels(path: str) -> str:
    """The sha256 of a JPEG's own pixels."""
    with Image.open(path) as photo:
        photo.draft("YCbCr", photo.size)
        return hashlib.sha256(photo.tobytes()).hexdigest()


#: The dark blue at the left end of the picture's sunset. "blue" in AREAS is pale, and a film simulation turns it to violet.
DARK_BLUE = (2380, 662, 2520, 772)


def light(path: str) -> float:
    """The mean Y of the dark blue area."""
    with Image.open(path) as photo:
        photo.draft("YCbCr", photo.size)
        return ImageStat.Stat(photo.crop(DARK_BLUE).convert("YCbCr")).mean[0]


def limits(c: CameraCase, what: str, value: float, low: float, high: float) -> None:
    """Measure that a number is between two limits."""
    c.notes[what] = round(value, 2)
    c.measure(f"{what}: {low} to {high}", low <= value <= high, True)


def only(**values: int) -> list[int]:
    """Edits with these values alone: ``blue`` the luminance of blue, ``grain``, ``mist``."""
    out = [0] * 26
    out[3 * BLUE + 2] = values.get("blue", 0)
    out[GRAIN_AT], out[MIST_AT] = values.get("grain", 0), values.get("mist", 0)
    return out


#: The measures that the emulator cannot give, because it develops no picture.
PICTURES = (
    *AREAS,
    "noise",
    "light",
    "the glow",
    "the pixels",
    "the edits",
    "color",
    "crop",
    "the date",
    "playback",
)


@case(
    FEATURE,
    on=CAMERA,
    seconds=400,
    uses=("film simulations",),
    card="raw",
    covers=["raw_colors/develop"],
    camera_only=PICTURES,
)
def test_edits(c: CameraCase) -> None:
    """One RAW, developed with a film simulation: Blue Luminance -7 darkens blue, a sky less, and leaves skin, leaves and grays. Grain 5
    adds noise and keeps the brightness.
    """
    c.start({**DEVELOP, 363: 0, CUSTOM1_MODE: PIN_HOLE, 511: 0})
    bring_raw(c)
    jobs = [only(), only(blue=-7), only(grain=5)]
    paths = developed(c, [(j, True) for j in jobs])
    zero, blue, grain = map(look, paths)
    # the model: -26 at this place (NOTES.md, section 9)
    limits(c, "blue, light", light(paths[1]) - light(paths[0]), -30, -10)
    limits(c, "sky, light", blue["sky"][0] - zero["sky"][0], -15, -5)
    for name in ("skin", "leaves", "gray", "dark gray"):
        most = max(abs(a - b) for a, b in zip(blue[name], zero[name]))
        limits(c, f"{name}, change by the edit of blue", most, 0, 1.5)
    noise = max(0, grain["noise"][0] ** 2 - zero["noise"][0] ** 2) ** 0.5
    limits(c, "noise of the grain", noise, 5, 10)
    limits(c, "light of the grain", grain["gray"][0] - zero["gray"][0], -1.5, 1.5)


@case(
    FEATURE,
    on=CAMERA,
    seconds=300,
    new=True,
    card="raw",
    covers=["raw_colors/mist"],
    camera_only=PICTURES,
)
def test_mist(c: CameraCase) -> None:
    """A chart developed with Mist Off and High: a lamp in the dark glows in the color of its edge, the dark gets lighter and a
    gray surface darker. A white surface stays, and the middle of a small lamp gets a little darker.
    """
    c.start({**DEVELOP, 111: NATURAL, 363: 0, CUSTOM1_MODE: NATURAL, 511: 0})
    bring_raw(c, LAMPS_RAW)
    before, after = developed(c, [(only(), True), (only(mist=2), True)])
    places = {n: (x + 165, y) for n, (x, y) in LAMPS.items()}
    places |= {f"middle of {n}": at for n, at in LAMPS.items()}
    places |= {"dark": (4540, 3390), "gray": (2450, 1205), "white pane": (800, 1432)}
    boxes = [(x - 20, y - 20, x + 20, y + 20) for x, y in places.values()]
    off, high = means(before, boxes), means(after, boxes)
    change = {n: [b - a for a, b in zip(*x)] for n, *x in zip(places, off, high)}
    c.notes["Y, Cb and Cr that Mist adds"] = {
        n: [round(v, 1) for v in x] for n, x in change.items()
    }
    # mist.py gives 23.9 for the white lamp, Cb +5.9 for the blue, Cr +6.0 for the red, Cb -4.7 and Cr -6.8 for the green one, +8.7 in
    # the dark, -16.1 on the gray surface, and -8 to -26 in the middle of the lamps
    limits(c, "the glow, light of the white lamp", change["white"][0], 12, 32)
    tint = max(map(abs, change["white"][1:]))
    limits(c, "the glow, color of the white lamp", tint, 0, 2)
    limits(c, "the glow, Cb of the blue lamp", change["blue"][1], 2, 8)
    limits(c, "the glow, Cr of the red lamp", change["red"][2], 2, 9)
    limits(c, "the glow, Cr of the green lamp", change["green"][2], -11, -3)
    limits(c, "the glow, Cb of the green lamp", change["green"][1], -8, -2)
    limits(c, "the glow, the dark gets lighter", change["dark"][0], 4, 13)
    limits(c, "the glow, the gray surface gets darker", change["gray"][0], -24, -8)
    tint = max(abs(v) for n in ("dark", "gray") for v in change[n][1:])
    limits(c, "the glow, the color of the dark and the gray surface", tint, 0, 2)
    middle = [change[f"middle of {n}"][0] for n in LAMPS]
    limits(c, "the glow, light of the darkest middle of a lamp", min(middle), -38, 0)
    most = max(map(abs, change["white pane"]))
    limits(c, "the glow, the change of a white surface", most, 0, 3)


def means(path: str, boxes: Sequence[tuple[int, int, int, int]]) -> list[list[float]]:
    """The mean Y, Cb and Cr of areas of a JPEG."""
    with Image.open(path) as photo:
        photo.draft("YCbCr", photo.size)
        return [ImageStat.Stat(photo.crop(b).convert("YCbCr")).mean for b in boxes]


def ways(c: CameraCase, mode: int, expected: list[str]) -> None:
    """Develop the RAW in a Picture Mode at 0 and with the three edits of WAYS. The log has the way of each, and the colors that an
    edit does not name change by less than 1.5 of 255, or 4 when the edit replaces Natural's regions.
    """
    c.start({**DEVELOP, 111: NATURAL, 363: 0, CUSTOM1_MODE: mode, 511: 0})
    bring_raw(c)
    # a film simulation that keeps the regions has no edit that replaces them here: Natural has it
    names = [n for n in WAYS if n != "replaced" or n in expected]
    jobs = [only(), *(WAYS[n][0] for n in names)]
    paths = developed(c, [(j, True) for j in jobs])
    zero, *others = map(look, paths)
    found = [r["args"]["build"]["way"] for r in c.log("raw_edit_table")]
    # an edit can have two records: one of the preview, one of the JPEG
    c.measure("the ways", sorted(set(found)), sorted(set(expected)))
    blue = ("skin", "leaves", "yellow", "gray", "dark gray")
    unnamed = (blue, ("blue", "sky", "skin", "gray", "dark gray"), blue)
    for way, photo, areas, most in zip(names, others, unnamed, (1.5, 1.5, 4)):
        for area in areas:
            change = max(abs(a - b) for a, b in zip(photo[area], zero[area]))
            limits(c, f"{area}, change by the edit for {way}", change, 0, most)
    first = others[1]
    limits(c, "blue, light", light(paths[1]) - light(paths[0]), -30, -10)
    limits(c, "leaves, blue", first["leaves"][1] - zero["leaves"][1], -25, -5)


@case(
    FEATURE,
    on=CAMERA,
    seconds=300,
    card="raw",
    covers=["raw_colors/ways"],
    camera_only=PICTURES,
)
def test_the_ways_in_natural(c: CameraCase) -> None:
    """In Natural, an edit leaves the colors that it does not name, whether Natural's own color regions stay, region 9 goes first, or
    the edit replaces them."""
    ways(c, NATURAL, list(WAYS))


@case(
    FEATURE,
    on=CAMERA,
    seconds=300,
    uses=("film simulations",),
    card="raw looks",
    covers=["raw_colors/ways"],
    camera_only=PICTURES,
)
def test_the_ways_in_a_film_simulation(c: CameraCase) -> None:
    """In a film simulation, the same three edits leave the colors that they do not name."""
    ways(c, FILM, ["no regions", "replaced"])


@case(
    FEATURE,
    on=CAMERA,
    seconds=300,
    card="raw",
    covers=["raw_colors/one-step"],
    camera_only=PICTURES,
)
def test_one_step_of_a_neighbor(c: CameraCase) -> None:
    """With Yellow Saturation at -7, one step of Orange Saturation from 0 to +1 changes the colors between the two by one step too,
    and leaves the effect of Yellow there."""
    c.start({**DEVELOP, 111: NATURAL, 363: 0, CUSTOM1_MODE: NATURAL, 511: 0})
    bring_raw(c)
    jobs = [colors(), *(colors(yellow=(0, -7, 0), orange=(0, n, 0)) for n in (0, 1))]
    zero, yellow, both = map(look, developed(c, [(j, True) for j in jobs]))
    name = "between orange and yellow"
    # Cb and Cr. The model: +23 and -15 by the edit of yellow, then -3 and +2 by the step. It was -20 and +14 before raw-edit-colors-4.
    limits(c, f"{name}, blue by the edit", yellow[name][1] - zero[name][1], 12, 34)
    limits(c, f"{name}, blue by the step", both[name][1] - yellow[name][1], -6, 0)
    limits(c, f"{name}, red by the step", both[name][2] - yellow[name][2], 0, 5)
    limits(c, "yellow, blue by the step", both["yellow"][1] - yellow["yellow"][1], -1.5, 1.5)  # fmt: skip


def with_regions() -> bytes:
    """A look pack with Portra 400 in ART 1 that keeps the color regions of Natural."""
    release = records.Firmware("2026.12.29", lookfile.LEVEL_BASE)
    pack, _ = records.pack_choices(RepoPaths(ROOT), ["ART1=portra-400"], release)
    data = bytearray(pack)
    data[lookfile.HEADER_BYTES + 161] = 1
    data[12:16] = struct.pack("<I", zlib.crc32(data[16:]))
    return bytes(data)


@case(
    FEATURE,
    on=CAMERA,
    seconds=300,
    uses=("film simulations",),
    card="raw",
    covers=["raw_colors/ways"],
    camera_only=PICTURES,
)
def test_the_ways_with_regions(c: CameraCase) -> None:
    """In a film simulation that keeps the color regions of Natural, the first two edits work as in Natural. My film simulations are
    back after it."""
    if getattr(c.env, "env", None) is None:  # the emulator's card gets no file over USB
        c.env.link.lab.ask("poke", at=KEEPS_REGIONS, bytes=[1])
    else:
        camera = api(c.lab)
        old = camera.load_looks(with_regions())
        REPORTS.mkdir(parents=True, exist_ok=True)
        # for load_looks, when the camera does not come through this case
        (REPORTS / "before-the-ways-EPM2LOOK.BIN").write_bytes(old)

        def back() -> None:
            camera.load_looks(old)

        c.ways_back.append(back)
    ways(c, FILM, ["kept", "region 9 first"])


@case(
    FEATURE,
    on=CAMERA,
    seconds=300,
    uses=("film simulations",),
    card="raw",
    covers=["raw_colors/neutral", "raw_colors/off", "raw_colors/on"],
    camera_only=PICTURES,
)
def test_neutral_and_off(c: CameraCase) -> None:
    """With every value at 0 in Natural, the JPEG has the pixels that the camera made before it had the edits. All Edits Off
    gives the same pixels, and the edits themselves give others."""
    c.start({**DEVELOP, 111: NATURAL, 363: 0, CUSTOM1_MODE: NATURAL, 511: 0})
    bring_raw(c)
    some = only(blue=-3, grain=2, mist=1)
    zero, edited, off = map(pixels, developed(c, [(only(), True), (some, True), (some, False)]))  # fmt: skip
    c.measure("the pixels at 0", zero, NEUTRAL)
    c.measure("the pixels with All Edits Off", off, NEUTRAL)
    c.measure("the edits change the picture", edited != zero, True)


@case(
    FEATURE,
    on=CAMERA,
    seconds=300,
    shutter=2,
    uses=("film simulations",),
    card="raw",
    covers=["raw_colors/next"],
    camera_only=PICTURES,
)
def test_the_next_photo(c: CameraCase) -> None:
    """After I develop a RAW with edits and Saturation, the next photo with the same film simulation has the colors of the
    photo before."""
    c.start(
        {
            **DEVELOP,
            10: 1,
            22: 0,
            111: FILM,
            363: 1,
            CUSTOM1_MODE: FILM,
            511: 0,
        }
    )
    (before,) = c.take(1)
    c.lab.live_view()
    bring_raw(c)
    c.put({SATURATION[1]: 3})
    some = [7 * (n % 3 == 1) for n in range(24)] + [0, 0]
    developed(c, [(some, True)])
    c.lab.live_view()
    (after,) = c.take(1)
    means = []
    for photo in (before, after):
        with Image.open(photo["path"]) as picture:
            means.append(ImageStat.Stat(picture.convert("YCbCr")).mean)
    most = max(abs(a - b) for a, b in zip(*means))
    limits(c, "color of the next photo, change", most, 0, 3)


#: The date of the RAW, 2026-11-09, in the camera's three orders (setting 20).
DATE_TEXTS = dict(enumerate(("26 11  9", " 9 11 26", "11  9 26")))
#: The middle of each of a digit's seven bars, right of and below the digit's corner, and the bars of each digit as bits.
BARS = ((26, 0), (51, 24), (51, 72), (26, 96), (0, 72), (0, 24), (26, 48))
DIGITS = (0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F)


def area(photo: Image.Image, box: tuple[int, int, int, int]) -> Any:
    """A part of a JPEG as numbers. The whole photo as numbers would take most of the memory of the computer at the camera."""
    return np.asarray(photo.crop(box)).astype(int)


def cropped(
    c: CameraCase, what: str, photo: Image.Image, whole: Image.Image, height: int
) -> None:
    """Measure that a JPEG is the middle of the 4:3 picture ``whole`` at this height, also in its EXIF size."""
    exif = photo.getexif().get_ifd(0x8769)
    sizes = [photo.size, (exif.get(0xA002), exif.get(0xA003))]
    c.measure(f"crop to {what}, size", sizes, [(4608, height)] * 2)
    if photo.size == (4608, height):  # a strip on the left, where no date is
        top = (3456 - height) // 2
        off = np.abs(area(photo, (512, 0, 1024, height)) - area(whole, (512, top, 1024, top + height)))  # fmt: skip
        limits(
            c,
            f"crop to {what}, difference from the 4:3 picture",
            float(off.mean()),
            0,
            1,
        )


def date_is_there(
    c: CameraCase,
    what: str,
    photo: Image.Image,
    whole: Image.Image,
    text: str,
    height: int = 3456,
) -> None:
    """Measure each bar of the date, 200 pixels from the lower right corner: a lit one is bright, another one is as in the 4:3
    picture ``whole``, which has no date."""
    c.measure(f"the date in {what}: size", photo.size, (4608, height))
    if photo.size != (4608, height):
        return  # the emulator's pictures are small
    left, high = 4608 - 1024, 384
    end = (3456 + height) // 2
    picture = area(photo, (left, height - high, 4608, height))
    plain = area(whole, (left, end - high, 4608, end))
    wrong = []
    for n, digit in enumerate(text):
        bits = 0 if digit == " " else DIGITS[int(digit)]
        for k, (right, down) in enumerate(BARS):
            x = round(1024 - 964 + 101.75 * n + right + 0.07 * (96 - down))
            y = high - 296 + down
            now, old = (
                p[y - 2 : y + 3, x - 2 : x + 3, 1].mean() for p in (picture, plain)
            )
            if not (now > 150 if bits >> k & 1 else abs(now - old) < 40):
                wrong.append([n, k, round(now), round(old)])
    c.measure(f"the date in {what}: bars that are wrong", wrong, [])


def development(aspect: int, date: int) -> dict[int, int]:
    """The settings of Custom1 beside its edits."""
    return {ASPECT: aspect, DATE: date}


def no_date_after(c: CameraCase) -> None:
    """Give Date Stamp of Custom1 its own value back at the end of the case."""
    own = dates(c.lab)[0]
    c.ways_back.append(lambda: c.put({DATE: own}))


@case(
    FEATURE,
    on=CAMERA,
    seconds=540,
    new=True,
    card="raw",
    covers=["raw_colors/ratio", "raw_colors/date"],
    camera_only=PICTURES,
)
def test_the_date_and_the_crops(c: CameraCase) -> None:
    """One RAW, developed in 4:3, 21:9 and 65:24 with Date Stamp and no other edit, then in 4:3 with Grain alone and with Mist
    alone beside it: each JPEG is the middle of the photo at its ratio, and the date of the RAW is in its lower right corner.
    """
    c.start({**DEVELOP, 111: NATURAL, 363: 0, CUSTOM1_MODE: NATURAL, 511: 0})
    no_date_after(c)
    bring_raw(c)
    dated = (  # what, ratio, height, edits
        ("4:3", 1, 3456, only()),
        ("21:9", 7, 1976, only()),
        ("65:24", 8, 1704, only()),
        ("4:3 with grain", 1, 3456, only(grain=2)),
        ("4:3 with mist", 1, 3456, only(mist=1)),
    )
    jobs = [(only(), True), *((edit, True) for *_, edit in dated)]
    more = [development(1, 0), *(development(ratio, 1) for _, ratio, *_ in dated)]
    first, *paths = developed(c, jobs, more)
    times = [r["time_us"] for r in c.log("raw_edit_date")]
    c.notes["ms for a date"] = [round((b - a) / 1000) for a, b in zip(times[::2], times[1::2])]  # fmt: skip
    text = DATE_TEXTS[c.lab.ask("get", id=DATE_ORDER)]
    whole = Image.open(first)
    for (what, _, height, _), path in zip(dated, paths):
        with Image.open(
            path
        ) as photo:  # one decoding for each photo: it takes seconds at the camera
            if height < 3456:
                cropped(c, what, photo, whole, height)
            date_is_there(c, what, photo, whole, text, height)


def likeness(screen: Any, photo: Any) -> float:
    """How alike the upper part of a 720 x 480 screen and a photo are, 1 = the same; the screen's text is on its lower part. The display
    is 16:9, so it stretches the 720 pixels, and a wide photo fills them."""
    high = round(480 * 16 / 9 * photo.height / photo.width)
    top = (480 - high) // 2
    want = np.asarray(photo.resize((720, high)), float)[: 180 - top]
    return float(np.corrcoef(want.flat, screen[top:180].flat)[0, 1])


@case(
    FEATURE,
    on=CAMERA,
    seconds=280,
    new=True,
    card="raw",
    covers=["raw_colors/ratio"],
    camera_only=PICTURES,
)
def test_playback_of_a_crop(c: CameraCase) -> None:
    """After a restart, playback opens on the 65:24 JPEG and shows it whole, with black above it."""
    # 27: playback shows the photo without the histogram, which covers its middle
    c.start({**DEVELOP, 111: NATURAL, 363: 0, CUSTOM1_MODE: NATURAL, 511: 0, 27: 0})
    no_date_after(c)
    bring_raw(c)
    before = {f.path for f in c.lab.files()}
    developed(c, [(only(), True)], [development(8, 1)], keep=True)
    here = getattr(c.env, "env", None) is not None  # else the emulator
    if here:
        new = [f for f in c.lab.files() if f.path not in before]
        c.measure("new files", [f.path[-3:].upper() for f in new], ["JPG"])
        photo = Image.open(io.BytesIO(api(c.lab).read_file(new[0])))
        photo.draft(
            "L", (1152, 426)
        )  # a quarter: the whole one takes minutes at the camera
        restart_camera(c)
    c.lab.press("PLAY")
    c.lab.wait(4)
    name = c.env.screenshot(c.lab)
    c.notes["screen"] = name
    if here:
        screen = np.asarray(Image.open(REPORTS / "cases" / name).convert("L"), float)
        limits(c, "playback, likeness of the screen and the photo", likeness(screen, photo.convert("L")), 0.9, 1)  # fmt: skip
        c.measure("playback, black above the photo", float(np.median(screen[4:90, 100:620])) < 25, True)  # fmt: skip


#: The rows of JPEG Edit that refuse a wide picture.
WIDE_REFUSED = {"Trimming": 2, "Aspect": 3, "Resize": 7}


@case(
    FEATURE,
    on=CAMERA,
    seconds=720,
    new=True,
    card="raw",
    covers=["raw_colors/ratio", "raw_colors/date"],
    camera_only=PICTURES,
)
def test_jpeg_edit_and_an_upright_photo(c: CameraCase) -> None:
    """JPEG Edit refuses a 65:24 JPEG: Trimming and Aspect say The Image Cannot Be Edited, and Resize has each size in gray (a person
    looks at the screens in the notes). After Rotate in playback, a RAW is an upright photo, and its date is along the long side.
    """
    c.start({**DEVELOP, 111: NATURAL, 363: 0, CUSTOM1_MODE: NATURAL, 511: 0, 27: 0})
    no_date_after(c)
    bring_raw(c)
    env = getattr(c.env, "env", None)  # None in the emulator
    before = {f.path for f in c.lab.files()} if env else set()
    developed(c, [(only(), True)], [development(8, 0)], keep=True)
    if env:
        restart_camera(c)  # playback opens on the JPEG then
    for name, row in WIDE_REFUSED.items():
        c.lab.live_view()
        c.lab.press("PLAY")
        c.lab.wait(3)
        c.lab.press("OK OK" + " DOWN" * row)
        c.notes[f"{name}, before OK"] = c.env.screenshot(c.lab)
        # the message stays for about a second, and lab.press waits longer
        camrecipes.press_key(c.env.link, camprim.Key.OK, c.lab.wait)
        c.notes[f"{name}, after OK"] = c.env.screenshot(c.lab)
        c.lab.wait(2)
        c.notes[f"{name}, 2 s later"] = c.env.screenshot(c.lab)
    if env:
        # the camera deletes no file from a menu, and live_view can press MENU once too often, which opens the mode screen
        camrun.to_live_view(c.env.link, c.lab.wait, camrun.PACE)
        jpeg = {
            f.handle: (f.path, f.size)
            for f in c.lab.files()
            if f.path not in before and f.path.endswith("JPG")
        }
        env.move(jpeg)
        restart_camera(c)  # the RAW is the last picture again
    else:
        c.lab.live_view()
    c.lab.press("PLAY")
    c.lab.wait(3)
    c.lab.press("OK DOWN DOWN DOWN DOWN OK")
    c.lab.wait(2)
    c.lab.press("UP")
    c.lab.wait(2)
    c.notes["Rotate"] = c.env.screenshot(c.lab)
    c.lab.press("OK")
    c.lab.wait(2)
    c.lab.live_view()
    (path,) = developed(c, [(only(), True)], [development(1, 1)])
    with Image.open(path) as photo:
        c.measure("the date, orientation tag", photo.getexif().get(0x112), 8)
        text = DATE_TEXTS[c.lab.ask("get", id=DATE_ORDER)]
        date_is_there(c, "an upright photo", photo, photo, text)
