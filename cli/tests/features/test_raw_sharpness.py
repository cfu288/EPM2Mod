"""Sharpness on the Custom1 and Custom2 strips of RAW Data Edit (experiments/2026-12-30-raw-edit-sharpness/NOTES.md)."""

from __future__ import annotations

import base64
import struct
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fanout import Profile
from feature_checks import log_on, with_card
from featurecases import CameraCase, case
from featurelab import Lab
from PIL import Image, ImageChops, ImageStat
from test_raw_art_bkt import (
    CURSOR,
    CUSTOM1,
    CUSTOM1_MODE,
    LIST_SHOWS,
    PIN_HOLE,
    STRIP_SHOWS,
    bake,
    shows,
    to_list,
    to_raw_edit,
)

from epm2mod import camlink, camprim, camrecipes, camrun
from epm2mod.testcases import CAMERA, EMULATOR

FEATURE = "Sharpness in RAW Data Edit"
CURRENT, CUSTOM2 = 0, 2
#: The Sharpness of Custom1 and of Custom2, and the setting that keeps the row of each strip.
SHARP = {CUSTOM1: 632, CUSTOM2: 633}
ROW = {CUSTOM1: 528, CUSTOM2: 529}
#: Longer than the camera takes to develop or to save, in seconds: the longest wait of ``ok``. A key that comes too early makes
#: the case fail.
DEVELOPS = 10
#: The panel that the screen shows: a u16 that ShowPanelEx writes (V code 0x7EDC5D9E). 4 is a box with a message. While the camera
#: develops or saves in RAW Data Edit it shows one, and then the menu again (V emulator 2027-01-02).
PANEL_SHOWN, BOX = 0xA02BC650, 4
#: Why the emulator's cases do not run on the camera.
TWIN = "it needs a RAW and a stand-in for the image engine; Sharpness in RAW Data Edit.film_simulation does it on the camera"


def no_display(p: Profile) -> bool:
    """The start settings with a card and with playback's plain display (setting 27). From any other display the lab stops at
    0x801E when Custom1 develops, on webcam-19 too. The camera passes test_custom1_name on webcam-19.
    """
    return p.card and not p.settings.get(27, [0])[0]


def on_row(row: int, **values: int):  # type: ignore[no-untyped-def]
    """A set-up: playback, with the cursor of RAW Data Edit on ``row``; the strips open on Sharpness, Custom1 has an ART
    entry, and ``custom1`` and ``custom2`` are the slots' Sharpness."""

    def given(lab: Lab, p: Profile) -> None:
        lab.ask(
            "put",
            values={
                CURSOR: row,
                CUSTOM1_MODE: PIN_HOLE,
                ROW[CUSTOM1]: SHARP[CUSTOM1],
                ROW[CUSTOM2]: SHARP[CUSTOM2],
                SHARP[CUSTOM1]: values.get("custom1", 0),
                SHARP[CUSTOM2]: values.get("custom2", 0),
            },
        )
        to_raw_edit(lab)

    return given


def logged(lab: Lab, p: Profile) -> None:
    """A set-up: the cursor on Custom1 as ``on_row``, with Debug Log On since then (``playback``: not from the start)."""
    on_row(CUSTOM1)(lab, p)
    lab.live_view()
    log_on(lab)
    to_list(lab)


def sharpness(jpeg: bytes) -> int:
    """The sharpness that the camera developed a JPEG with (Olympus's CameraSettings tag 0x0506)."""
    note = jpeg.index(b"OLYMPUS\0II")

    def value(folder: int, wanted: int) -> int:
        """The value or the place of a tag in a folder of the maker note."""
        (rows,) = struct.unpack_from("<H", jpeg, note + folder)
        for n in range(rows):
            tag, _, _, v = struct.unpack_from("<HHII", jpeg, note + folder + 2 + 12 * n)
            if tag == wanted:
                return int(v)
        raise AssertionError(f"no tag {wanted:#x}")

    at = note + value(value(12, 0x2020), 0x0506)
    return int(struct.unpack_from("<h", jpeg, at)[0])


def values(lab: Lab) -> list[int]:
    """The Sharpness of Custom1 and of Custom2."""
    return [lab.ask("get", id=i) for i in SHARP.values()]


def develop(lab: Lab) -> int:
    """OK for the preview, then Yes; the sharpness that the new JPEG records."""
    bake(lab)
    (made,) = [f for f in lab.ask("files") if f.endswith(".JPG")]
    found = sharpness(base64.b64decode(lab.ask("file", path=made)))
    lab.saw("sharpness of the JPEG", found)
    return found


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=on_row(CUSTOM1, custom2=1),
    starts=with_card,
    covers=["raw_sharpness/step", "raw_sharpness/limit"],
)
def test_the_keys(lab: Lab, p: Profile) -> None:
    """RIGHT and LEFT on the row Sharpness of Custom1 go from -2 to +2, and Custom2 keeps its own value."""
    shows(lab, "RIGHT", STRIP_SHOWS)
    lab.press("RIGHT RIGHT RIGHT")
    most = values(lab)
    lab.press("LEFT LEFT LEFT LEFT LEFT")
    lab.saw("Custom1 and Custom2", (most, values(lab)))
    assert (most, values(lab)) == ([2, 1], [-2, 1])


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=on_row(CUSTOM1, custom1=2),
    starts=no_display,
    covers=["raw_sharpness/develop"],
)
def test_a_film_simulation(lab: Lab, p: Profile) -> None:
    """A JPEG that I develop with Custom1 and a film simulation has the Sharpness of Custom1."""
    assert develop(lab) == 2


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=on_row(CUSTOM1),
    starts=no_display,
    covers=["raw_sharpness/develop"],
)
def test_zero(lab: Lab, p: Profile) -> None:
    """At 0, a JPEG that I develop with a film simulation has the sharpness of before: 0."""
    assert develop(lab) == 0


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=on_row(CURRENT, custom1=2, custom2=2),
    starts=with_card,
    covers=["raw_sharpness/current"],
)
def test_current(lab: Lab, p: Profile) -> None:
    """A JPEG that I develop with [Current] does not get the Sharpness of the slots."""
    # the scene of the SCN start has sharpness -1, on webcam-19 too
    assert develop(lab) == (-1 if p.levels.get("shooting mode") == "SCN" else 0)


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=logged,
    starts=no_display,
    covers=["raw_sharpness/preview"],
)
def test_a_new_preview(lab: Lab, p: Profile) -> None:
    """After I change Sharpness, OK makes a new preview with the new value. The log shows each step."""
    with lab.expect_event("raw_sharp_row", setting=632, value=0):
        lab.key("RIGHT")
    with lab.expect_event("raw_sharp_use", setting=632, value=0):
        shows(lab, "OK", LIST_SHOWS, ms=8000)
    shows(lab, "MENU", STRIP_SHOWS)
    with lab.expect_event("raw_sharp_set", setting=632, value=-1):
        lab.key("LEFT")
    with lab.expect_event("raw_sharp_use", setting=632, value=-1):
        shows(lab, "OK", LIST_SHOWS, ms=8000)


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera="it needs the camera switched off and on",
    starts=with_card,
    covers=["raw_sharpness/off-on"],
)
def test_kept(lab: Lab, p: Profile) -> None:
    """The Sharpness of both slots is there after I switch the camera off and on."""
    lab.ask("put", values={SHARP[CUSTOM1]: 2, SHARP[CUSTOM2]: -2})
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json")
    assert values(lab) == [2, -2]


def detail(path: str) -> float:
    """How much neighboring pixels of a photo differ in brightness, on average."""
    picture = Image.open(path).convert("L")
    return float(
        ImageStat.Stat(
            ImageChops.difference(picture, ImageChops.offset(picture, 1, 0))
        ).mean[0]
    )


def ok(c: CameraCase, saves: bool = False, most: float = DEVELOPS) -> None:
    """Press OK in RAW Data Edit for the preview, or for Yes (``saves``). Wait until the camera's box came and went, and then for
    the new JPEG in its list; for ``most`` seconds at most, as when no box was seen."""
    cam = c.lab.cam
    before = camprim.object_handles(cam.link) if saves else set()
    seen, start = False, cam.clock()
    camrecipes.press_key(cam.link, camprim.Key.OK, cam.wait)
    while cam.clock() - start < most:
        shown = c.lab.peek(PANEL_SHOWN, 2) == BOX.to_bytes(2, "little")
        if seen and not shown:
            if not saves:
                return
            # objsync during a save can freeze the camera. The flag of the card stays 0 in these saves (V camera, camdevelop.py),
            # so the box is what says that the save has ended; the rest is as in Camera.new_files.
            if (
                not camrun.recording(cam.link)
                and camrecipes.sync_objects(cam) == camlink.OK
                and camprim.object_handles(cam.link) - before
            ):
                return
        seen = seen or shown
        cam.wait(camrecipes.POLL)


def developed(
    c: CameraCase,
    slot: int,
    settings: list[int],
    way: Callable[[camrecipes.Cam], None] = camrecipes.to_raw_data_edit,
) -> list[dict[str, Any]]:
    """Develop the card's last picture, a RAW, with a slot at each Sharpness; the JPEGs. ``way``: from live view to the list. After a save the camera offers Reset,
    which goes back to the list with the same RAW and the same row."""
    c.wrote |= {CURSOR, 159, 681}

    def press() -> None:
        """The way to RAW Data Edit and the row; for each value OK for the preview, Yes, and Reset."""
        way(c.env.cam)
        steps = slot - c.lab.ask("get", id=CURSOR)
        for _ in range(abs(steps)):
            c.lab.press("DOWN" if steps > 0 else "UP")
        for n, setting in enumerate(settings):
            c.put({SHARP[slot]: setting})
            if n:
                c.lab.press("OK")  # Reset
            ok(c)
            ok(c, saves=True)  # Yes
        # the computer can take the JPEGs off the card only when no menu shows (gen/playback-cable/PLAN.md)
        camrun.to_live_view(c.env.link, c.lab.wait, camrun.PACE)

    photos = c.take(len(settings), press, kinds=("JPG",))
    used = [(r["args"]["setting"], r["args"]["value"]) for r in c.log("raw_sharp_use")]
    # a value can have two records: one of the preview, one of the JPEG
    c.measure(
        "the log", list(dict.fromkeys(used)), [(SHARP[slot], v) for v in settings]
    )
    c.measure("sharpness of the JPEGs", [recorded(p["path"]) for p in photos], settings)
    return photos


def recorded(path: str) -> int | None:
    """``sharpness`` of a file; None for a rehearsal's photo, which has no maker note."""
    jpeg = Path(path).read_bytes()
    return sharpness(jpeg) if b"OLYMPUS\0II" in jpeg else None


@case(
    FEATURE,
    on=CAMERA,
    seconds=140,
    shutter=1,
    uses=("film simulations",),
    card="raw",
    covers=["raw_sharpness/develop"],
    camera_only=("the log", "sharpness of the JPEGs", "detail"),
)
def test_film_simulation(c: CameraCase) -> None:
    """One RAW, developed with Custom1 and a film simulation at -2 and at +2, shows more detail at +2."""
    c.start({10: 4, 111: 2, 363: 0, CUSTOM1_MODE: PIN_HOLE, 511: 0})
    c.take(1, keep=True)
    seen = [detail(p["path"]) for p in developed(c, CUSTOM1, [-2, 2])]
    c.notes["detail at -2 and +2"] = seen
    c.measure("detail rises", seen[0] < seen[1], True)


@case(
    FEATURE,
    on=CAMERA,
    seconds=90,
    shutter=1,
    card="raw",
    covers=["raw_sharpness/develop"],
    camera_only=("the log", "sharpness of the JPEGs"),
)
def test_custom2(c: CameraCase) -> None:
    """A JPEG that I develop with Custom2 has the Sharpness of Custom2, not of Custom1."""
    c.start({10: 4, 111: 2, 363: 0, SHARP[CUSTOM1]: 2, 510: PIN_HOLE, 512: 0})
    c.take(1, keep=True)
    developed(c, CUSTOM2, [-1])
