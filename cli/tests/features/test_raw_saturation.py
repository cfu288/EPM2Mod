"""Saturation on the Custom1 and Custom2 strips of RAW Data Edit (experiments/2026-12-30-raw-edit-saturation/NOTES.md)."""

from __future__ import annotations

import base64
import struct
import tempfile
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from fanout import Profile
from feature_checks import FN, FN_FUNCTION, MYSET1, in_pasm, log_on, ready, with_card
from featurecases import CameraCase, case
from featurelab import Lab
from PIL import Image, ImageStat
from test_mysets import SAVED, is_on
from test_raw_art_bkt import (
    ART_BKT,
    ART_ENTRIES,
    CURSOR,
    CUSTOM1,
    CUSTOM1_MODE,
    PIN_HOLE,
    playback,
)
from test_raw_sharpness import CURRENT, CUSTOM2, DEVELOPS, ROW, no_display

from epm2mod import camrecipes, camrun
from epm2mod.testcases import CAMERA, EMULATOR

FEATURE = "Saturation in RAW Data Edit"
#: The Saturation of Custom1 and of Custom2: unsigned bytes that hold the value plus 1, because their default is 1.
SATURATION = {CUSTOM1: 446, CUSTOM2: 550}
NATURAL = 2
#: ART 6 of the card "raw looks": the film simulation Kodachrome.
FILM = 105
#: The saturation of the Picture Mode in use.
IN_USE = 59
#: Where the camera keeps the two color gains of the picture that it develops (V lab, the notes).
GAINS = 0x60504454
#: Load Looks: 0 is On.
LOAD_LOOKS = 449
#: Where the two gains are of the film simulations in ART 6 and ART 1 (card-looks), of Watercolor (ART 12) and of ART 2.
PAIRS = {FILM: 0x7E4E3A00, 100: 0x7E4D4000, 120: 0x7E7696F0}
ART2 = 0x7E76969C
#: The image stage that reads the gains of the Picture Mode, its end, and the art code of a film simulation in ART 6.
STAGE, STAGE_END, FILM_CODE = 0x7E56DC71, 0x7E56DD9B, 92
#: Why the emulator's cases do not run on the camera.
TWIN = "it needs a RAW and a stand-in for the image engine; Saturation in RAW Data Edit.film_simulation does it on the camera"


def byte(value: int) -> int:
    """How the setting keeps a Saturation."""
    return value + 1 & 0xFF


def on_row(row: int, mode: int = PIN_HOLE, looks: bool = False, **values: int):  # type: ignore[no-untyped-def]
    """A set-up: playback, with the cursor of RAW Data Edit on ``row``; the strips open on Saturation, Custom1 has the
    Picture Mode ``mode``, and ``custom1`` and ``custom2`` are the slots' Saturation."""

    def given(lab: Lab, p: Profile) -> None:
        lab.ask(
            "put",
            values={
                CUSTOM1_MODE: mode,
                LOAD_LOOKS: int(not looks),
                ROW[CUSTOM1]: SATURATION[CUSTOM1],
                ROW[CUSTOM2]: SATURATION[CUSTOM2],
                SATURATION[CUSTOM1]: byte(values.get("custom1", 0)),
                SATURATION[CUSTOM2]: byte(values.get("custom2", 0)),
            },
        )
        playback(lab, p)
        for _ in range(ART_BKT - row):
            lab.key("UP")

    return given


def logged(lab: Lab, p: Profile) -> None:
    """A set-up: the cursor on Custom1 as ``on_row``, with Debug Log On since then (``playback``: not from the start)."""
    on_row(CUSTOM1)(lab, p)
    lab.live_view()
    log_on(lab)
    for key, wait in (("PLAY", 1500), ("OK", 900), ("OK", 1500)):
        lab.key(key, wait)
    for _ in range(CUSTOM1 - lab.ask("get", id=CURSOR)):
        lab.key("DOWN")


def saturation(jpeg: bytes) -> int:
    """The saturation that the camera developed a JPEG with (Olympus's CameraSettings tag 0x0503)."""
    note = jpeg.index(b"OLYMPUS\0II")

    def value(folder: int, wanted: int) -> int:
        """The value or the place of a tag in a folder of the maker note."""
        (rows,) = struct.unpack_from("<H", jpeg, note + folder)
        for n in range(rows):
            tag, _, _, v = struct.unpack_from("<HHII", jpeg, note + folder + 2 + 12 * n)
            if tag == wanted:
                return int(v)
        raise AssertionError(f"no tag {wanted:#x}")

    at = note + value(value(12, 0x2020), 0x0503)
    return int(struct.unpack_from("<h", jpeg, at)[0])


def values(lab: Lab) -> list[int]:
    """The Saturation of Custom1 and of Custom2."""
    return [(lab.ask("get", id=i) + 128) % 256 - 129 for i in SATURATION.values()]


def develop(lab: Lab, jpegs: int = 1) -> list[int]:
    """OK for the preview, then Yes; the saturation that each new JPEG records."""
    lab.key("OK", 8000)
    lab.key("OK", 15000)
    made = sorted(f for f in lab.ask("files") if f.endswith(".JPG"))
    found = [saturation(base64.b64decode(lab.ask("file", path=f))) for f in made]
    lab.saw("saturation of the JPEGs", found)
    assert len(found) == jpegs
    return found


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=on_row(CUSTOM1, custom2=1),
    starts=with_card,
    covers=["raw_saturation/step", "raw_saturation/limit"],
)
def test_the_keys(lab: Lab, p: Profile) -> None:
    """RIGHT and LEFT on the row Saturation of Custom1 go from -2 to +2, and Custom2 keeps its own value."""
    lab.key("RIGHT")
    lab.key("RIGHT RIGHT RIGHT")
    most = values(lab)
    lab.key("LEFT LEFT LEFT LEFT LEFT")
    lab.saw("Custom1 and Custom2", (most, values(lab)))
    assert (most, values(lab)) == ([2, 1], [-2, 1])


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=on_row(CUSTOM1, custom1=-2),
    starts=no_display,
    covers=["raw_saturation/develop"],
)
def test_a_film_simulation(lab: Lab, p: Profile) -> None:
    """A JPEG that I develop with Custom1 and a film simulation has the Saturation of Custom1."""
    assert develop(lab) == [-2]


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=on_row(CUSTOM1),
    starts=no_display,
    covers=["raw_saturation/develop"],
)
def test_zero(lab: Lab, p: Profile) -> None:
    """At 0, a JPEG that I develop with a film simulation has the saturation of before: 0."""
    assert develop(lab) == [0]


def pair(lab: Lab, at: int = PAIRS[FILM]) -> tuple[int, ...]:
    """The two gains of an ART entry at an address: by default those of the film simulation."""
    return struct.unpack("<2H", lab.peek(at, 4))


def gains(lab: Lab) -> tuple[int, ...]:
    """What the image stage made from the two gains of the last development."""
    return struct.unpack("<2h", lab.peek(GAINS, 4))


def staged(gain: tuple[int, ...]) -> tuple[int, int]:
    """What the image stage makes from two gains."""
    return gain[0] * 144 >> 8, gain[1] * 182 >> 8


STAGE_ONLY = "it reads the gains that the emulator's image stage gets"


def strength(lab: Lab, modes: Iterable[int]) -> None:
    """Each step of Saturation changes the color gains of these Picture Modes by 10 percent, 0 leaves them, and each preview
    leaves the ART entry as it was."""
    for mode in modes:
        at = PAIRS[mode]
        lab.ask("put", values={CUSTOM1_MODE: mode})
        zero = pair(lab, at)
        seen = {}
        for value in (0, -2, -1, 1, 2, 0):
            lab.ask("put", values={SATURATION[CUSTOM1]: byte(value)})
            lab.key(
                "OK", 3000
            )  # a preview that is not ready has the gains of the last value
            seen[value] = gains(lab)
            assert pair(lab, at) == zero
            # not 2000: there the screen task of the lab stops, on webcam-19 at 2001 too
            lab.key("MENU", 2050)
        lab.saw(f"gains of the Picture Mode {mode}", seen)
        assert min(zero) > 100 and seen[0] == staged(zero)
        for value, found in seen.items():
            for gain, plain in zip(found, staged(zero), strict=True):
                assert abs(gain - plain * (10 + value) / 10) <= 1.5


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw looks",
    given=on_row(CUSTOM1, FILM, looks=True),
    starts=no_display,
    covers=["raw_saturation/develop"],
)
def test_color_strength(lab: Lab, p: Profile) -> None:
    """With a film simulation, each step of Saturation changes the color gains by 10 percent, 0 leaves them, and each
    preview leaves the film simulation as it was."""
    strength(lab, [FILM])


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw looks",
    given=on_row(CUSTOM1, FILM, looks=True),
    # where the gains are depends on the filter alone, and test_color_strength runs the same code from every start
    starts=lambda p: no_display(p) and p.levels.get("shooting mode", "P") == "P",
    covers=["raw_saturation/develop"],
)
def test_color_strength_in_other_entries(lab: Lab, p: Profile) -> None:
    """The same with a film simulation in ART 1 and with an Olympus filter."""
    strength(lab, [mode for mode in PAIRS if mode != FILM])


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw looks",
    given=on_row(CUSTOM1, FILM, looks=True, custom1=2),
    starts=no_display,
    covers=["raw_saturation/next"],
)
def test_the_next_pictures(lab: Lab, p: Profile) -> None:
    """After I develop with Custom1 at +2, [Current] with the same film simulation, live view and the next photo have the
    film simulation's own colors. My Picture Mode is at +2 too, so that the camera sees the same two values again.
    """
    own = pair(lab)
    lab.key("OK", 8000)
    strong = gains(lab)
    lab.key("MENU", 2000)
    lab.key("UP", 800)
    lab.ask("put", values={111: FILM, IN_USE: 2})
    lab.key("OK", 8000)
    current = gains(lab)
    lab.key("MENU", 2000)
    lab.live_view()
    # the lab takes no pictures: run the stage as live view and a photo do
    d = lab.ask(
        "piece", at=STAGE, to=STAGE_END, regs={1: FILM_CODE, 4: 0x18000, 5: 0x18002}
    )
    lab.saw("own, Custom1, [Current], the stage", (own, strong, current, d[1:3]))
    assert staged(own) != strong and staged(own) == current == (d[1], d[2])


def halfway(lab: Lab) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """OK for a preview that stops for 4 s in the image stage: the film simulation's gains before it and in it."""
    own = pair(lab)
    lab.ask("slow", at=STAGE, ms=4000)
    lab.key("OK", 500)
    during = pair(lab)
    assert during != own
    return own, during


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera="it needs a development that stops halfway",
    card="raw looks",
    given=on_row(CUSTOM1, FILM, looks=True, custom1=2),
    starts=no_display,
    covers=["raw_saturation/stop"],
)
def test_a_key_during_a_development(lab: Lab, p: Profile) -> None:
    """When I press MENU, PLAY and the shutter button while a development runs, the film simulation has its own colors
    after it."""
    own, _ = halfway(lab)
    for key in ("MENU", "PLAY", "S1"):
        lab.key(key, 200)
    lab.ask("run", ms=8000)
    assert pair(lab) == own


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera="it needs a development that fails",
    card="raw looks",
    given=on_row(CUSTOM1, FILM, looks=True, custom1=2),
    starts=no_display,
    covers=["raw_saturation/stop"],
)
def test_a_failed_development(lab: Lab, p: Profile) -> None:
    """When a development fails, the film simulation has its own colors after it."""
    own, _ = halfway(lab)
    # the answer of the development, on its way to RAW Data Edit: error 9
    lab.ask("watch", at=0x7E50698E, name="failed", set={0: 9})
    lab.ask("run", ms=8000)
    assert pair(lab) == own


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera="it switches the camera off",
    card="raw looks",
    given=on_row(CUSTOM1, FILM, looks=True, custom1=2),
    starts=no_display,
    covers=["raw_saturation/stop"],
)
def test_power_off_during_a_development(lab: Lab, p: Profile) -> None:
    """When I switch the camera off while a development runs, the film simulation has its own colors before the camera is
    off, and after the next start."""
    own, _ = halfway(lab)
    lab.key("POWER", 8000)
    off = pair(lab)
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json")
    assert (off, pair(lab)) == (own, own)


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=on_row(CURRENT, custom1=2, custom2=2),
    starts=with_card,
    covers=["raw_saturation/current"],
)
def test_current(lab: Lab, p: Profile) -> None:
    """A JPEG that I develop with [Current] does not get the Saturation of the slots."""
    mine = lab.ask("get", id=IN_USE)
    assert develop(lab) == [mine]


def bracket(lab: Lab, p: Profile) -> None:
    """A set-up: Natural with its own saturation at +2, one ART BKT entry On, the cursor on ART BKT."""
    on = list(ART_ENTRIES)[1]
    lab.ask("put", values={111: NATURAL, IN_USE: 2, SATURATION[CUSTOM1]: byte(2)})
    lab.ask("put", values={363: 0, **{i: int(i == on) for i in ART_ENTRIES}})
    playback(lab, p)
    lab.ask("put", values={IN_USE: 2})


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=STAGE_ONLY,
    card="raw",
    given=bracket,
    starts=no_display,
    covers=["raw_saturation/art-bkt"],
)
def test_art_bkt(lab: Lab, p: Profile) -> None:
    """In ART BKT, an ART entry gets neither the saturation of my Picture Mode nor that of a slot. The JPEG records that of
    my Picture Mode, as Olympus's firmware does."""
    assert develop(lab, 2) == [2, 2]
    assert gains(lab) == staged(pair(lab, ART2))


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera=TWIN,
    card="raw",
    given=logged,
    starts=no_display,
    covers=["raw_saturation/preview"],
)
def test_a_new_preview(lab: Lab, p: Profile) -> None:
    """After I change Saturation, OK makes a new preview with the new value. The log shows each step."""
    mine = SATURATION[CUSTOM1]
    with lab.expect_event("raw_sat_row", setting=mine, value=0):
        lab.key("RIGHT")
    with lab.expect_event("raw_sat_use", setting=mine, value=0):
        lab.key("OK", 8000)
    lab.key("MENU", 1500)  # back to the strip
    with lab.expect_event("raw_sat_set", setting=mine, value=-1):
        lab.key("LEFT")
    with lab.expect_event("raw_sat_gain", used=253, now=281):
        with lab.expect_event("raw_sat_use", setting=mine, value=-1):
            lab.key("OK", 8000)


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera="it needs the camera switched off and on",
    starts=with_card,
    covers=["raw_saturation/off-on"],
)
def test_kept(lab: Lab, p: Profile) -> None:
    """The Saturation of both slots is there after I switch the camera off and on."""
    lab.ask("put", values={SATURATION[CUSTOM1]: byte(2), SATURATION[CUSTOM2]: byte(-2)})
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json")
    assert values(lab) == [2, -2]


def reset(lab: Lab, basic: bool) -> None:
    """Shooting Menu 1, Reset/Myset, Reset with Full or Basic, Yes, and back to live view."""
    lab.menu("Shooting Menu 1", "Reset/Myset")
    lab.press("RIGHT")
    lab.select("Reset")
    if not basic:
        lab.press("RIGHT")
        lab.select("Full")
        lab.press("OK")
    lab.press("OK UP")
    lab.press("OK")
    lab.live_view()
    lab.ask("settle", ms=1500, quiet=500)


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera="it resets the camera",
    starts=in_pasm,
    covers=["raw_saturation/reset"],
)
def test_reset(lab: Lab, p: Profile) -> None:
    """Reset Basic leaves both values, and Reset Full sets them to 0."""
    lab.ask("put", values={SATURATION[CUSTOM1]: byte(2), SATURATION[CUSTOM2]: byte(-2)})
    reset(lab, basic=True)
    basic = values(lab)
    reset(lab, basic=False)
    lab.saw("after Reset Basic and Reset Full", (basic, values(lab)))
    assert (basic, values(lab)) == ([2, -2], [0, 0])


@case(
    FEATURE,
    on=EMULATOR,
    new=True,
    not_on_camera="it writes a saved Myset into the store",
    given=ready,
    covers=["raw_saturation/myset"],
)
def test_myset(lab: Lab, p: Profile) -> None:
    """Loading a Myset leaves the Saturation of both slots, whatever the Myset was saved with."""
    lab.save_myset(1, SAVED[1] | {SATURATION[CUSTOM1]: 0, SATURATION[CUSTOM2]: 0})
    lab.ask("put", values={SATURATION[CUSTOM1]: byte(2), SATURATION[CUSTOM2]: byte(-2)})
    lab.ask("put", values={FN_FUNCTION: MYSET1})
    lab.press(FN)
    is_on(lab, 1)
    assert values(lab) == [2, -2]


def color(path: str) -> float:
    """How strong the colors of a photo are, on average: the distance of Cb and Cr from gray."""
    _, cb, cr = Image.open(path).convert("YCbCr").split()
    return float(
        sum(
            ImageStat.Stat(c.point([abs(v - 128) for v in range(256)])).mean[0]
            for c in (cb, cr)
        )
    )


def recorded(path: str) -> int | None:
    """``saturation`` of a file; None for a rehearsal's photo, which has no maker note."""
    jpeg = Path(path).read_bytes()
    return saturation(jpeg) if b"OLYMPUS\0II" in jpeg else None


def take_jpegs(
    c: CameraCase, count: int, press: Callable[[], object], keep: bool = False
) -> list[dict[str, Any]]:
    """The JPEGs that ``press`` develops. The camera first goes back to live view: while a menu or a photo shows, it deletes
    no file for the computer (gen/playback-cable/PLAN.md). ``keep``: they stay on the card until the case ends.
    """

    def act() -> None:
        """The development, then live view."""
        press()
        camrun.to_live_view(c.env.link, c.lab.wait, camrun.PACE)

    return c.take(count, act, keep, ("JPG",))


def developed(c: CameraCase, slot: int, settings: list[int]) -> list[dict[str, Any]]:
    """Develop the card's last picture, a RAW, with a slot at each Saturation; the JPEGs. After a save the camera offers
    Reset, which goes back to the list with the same RAW and the same row."""
    c.wrote |= {CURSOR, 159, 681}

    def press() -> None:
        """The menu's way to RAW Data Edit and the row; for each value OK for the preview, Yes, and Reset."""
        camrecipes.to_raw_data_edit(c.env.cam)
        steps = slot - c.lab.ask("get", id=CURSOR)
        for _ in range(abs(steps)):
            c.lab.press("DOWN" if steps > 0 else "UP")
        for n, setting in enumerate(settings):
            c.put({SATURATION[slot]: byte(setting)})
            if n:
                c.lab.press("OK")  # Reset
            c.lab.press("OK")
            c.lab.wait(DEVELOPS)
            c.lab.press("OK")  # Yes
            c.lab.wait(DEVELOPS)

    photos = take_jpegs(c, len(settings), press)
    used = [(r["args"]["setting"], r["args"]["value"]) for r in c.log("raw_sat_use")]
    # a value can have two records: one of the preview, one of the JPEG
    c.measure(
        "the log",
        list(dict.fromkeys(used)),
        [(SATURATION[slot], v) for v in settings],
    )
    c.measure(
        "saturation of the JPEGs", [recorded(p["path"]) for p in photos], settings
    )
    return photos


@case(
    FEATURE,
    on=CAMERA,
    seconds=190,
    shutter=1,
    uses=("film simulations",),
    card="raw",
    covers=["raw_saturation/develop"],
    camera_only=("the log", "saturation of the JPEGs", "color rises"),
)
def test_film_simulation(c: CameraCase) -> None:
    """One RAW, developed with Custom1 and a film simulation at -2, 0 and +2, has stronger colors each time."""
    c.start({10: 4, 111: 2, 363: 0, CUSTOM1_MODE: PIN_HOLE, 511: 0})
    c.take(1, keep=True)
    seen = [color(p["path"]) for p in developed(c, CUSTOM1, [-2, 0, 2])]
    c.notes["color at -2, 0 and +2"] = seen
    c.measure("color rises", seen[0] < seen[1] < seen[2], True)


@case(
    FEATURE,
    on=CAMERA,
    seconds=90,
    shutter=1,
    card="raw",
    covers=["raw_saturation/develop"],
    camera_only=("the log", "saturation of the JPEGs"),
)
def test_custom2(c: CameraCase) -> None:
    """A JPEG that I develop with Custom2 has the Saturation of Custom2, not of Custom1."""
    c.start(
        {10: 4, 111: 2, 363: 0, SATURATION[CUSTOM1]: byte(2), 510: PIN_HOLE, 512: 0}
    )
    c.take(1, keep=True)
    developed(c, CUSTOM2, [-1])
