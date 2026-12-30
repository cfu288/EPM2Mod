"""ART BKT in RAW Data Edit (docs/guide/art-bkt.md)."""

from __future__ import annotations

import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from fanout import Profile
from feature_checks import with_card
from featurecases import NO_FILM, CameraCase, case
from featurelab import Lab

from epm2mod.testcases import CAMERA, EMULATOR

#: The settings of the ART BKT entries, ART1 to ART12 -> the Picture Mode of each.
ART_ENTRIES = dict(zip((*range(414, 425), 469), (*range(100, 110), 119, 120)))
#: RAW Data Edit's cursor (setting 527), two of its rows, and the Picture Mode of its row Custom1 (ART 6).
CURSOR, CUSTOM1, ART_BKT = 527, 1, 3
CUSTOM1_MODE, PIN_HOLE = 509, 105


def playback(lab: Lab, p: Profile) -> None:
    """The camera started with a RAW on the card, in RAW Data Edit. Two limits of the lab, not of the camera: with the Debug
    Log On from the start it develops nothing, and playback's histogram display waits for ever for the picture.
    """
    lab.ask("put", values={27: 0, 447: 0})
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json")
    lab.ask("engine")
    lab.live_view()
    for key, wait in (("PLAY", 1500), ("OK", 900), ("OK", 1500)):
        lab.key(key, wait)
    # the setting keeps the row of the last development: it does not follow the cursor
    for _ in range((ART_BKT - lab.ask("get", id=CURSOR)) % 4):
        lab.key("DOWN")


def with_entries(*entries: int):  # type: ignore[no-untyped-def]
    """A set-up: these ART BKT entries On, and then ``playback``."""

    def given(lab: Lab, p: Profile) -> None:
        lab.ask(
            "put",
            values={111: 2, 363: 0, **{i: int(i in entries) for i in ART_ENTRIES}},
        )
        playback(lab, p)

    return given


def develop(lab: Lab) -> int:
    """OK on ART BKT, then Yes; the number of new JPEGs."""
    lab.key("OK", 8000)
    lab.key("OK", 15000)
    files = [f for f in lab.ask("files") if f.endswith(".JPG")]
    lab.saw("JPEGs", len(files))
    return len(files)


@case(
    "ART BKT in RAW Data Edit",
    on=EMULATOR,
    not_on_camera="it counts the files with a stand-in for the image engine; ART BKT in RAW Data Edit.bracket_names develops them on the camera",
    card="raw",
    given=with_entries(414, 415),
    starts=with_card,
    covers=["raw_art_bkt/yes"],
)
def test_a_jpeg_for_each_film(lab: Lab, p: Profile) -> None:
    """ART BKT turns one RAW into a JPEG in my Picture Mode and one for each film simulation that is On."""
    # the lab fails every third save of a session (emulator/artbkt-test), so this is the most it can show
    assert develop(lab) == 3, "not 3 JPEGs"


@case(
    "ART BKT in RAW Data Edit",
    on=EMULATOR,
    not_on_camera="it counts the files with a stand-in for the image engine; ART BKT in RAW Data Edit.bracket_names develops them on the camera",
    card="raw",
    given=with_entries(),
    starts=with_card,
    covers=["raw_art_bkt/no-entry"],
)
def test_no_film_on(lab: Lab, p: Profile) -> None:
    """With no film simulation On, ART BKT makes the one JPEG in my Picture Mode."""
    assert develop(lab) == 1, "not 1 JPEG"


def developed(c: CameraCase, row: str, films: list[str]) -> None:
    """Take a RAW, develop it with a row of RAW Data Edit, and measure the film of each JPEG and that it is of this RAW."""
    raw = c.take(1, keep=True)
    c.require("a RAW", bool(raw) and raw[0]["name"].endswith(".ORF"), raw)
    # a JPEG that the camera develops keeps the time of its RAW (camera, 2026-12-15 to 2026-12-25)
    time = raw[0]["taken"]
    c.require("the time in the RAW", bool(time), raw)
    c.wrote |= {CURSOR, 159, 681}
    mine = [f for f in c.lab.files() if f.name.endswith(".ORF")][-1]
    want: list[Mapping[str, Any]] = [{"film": n, "taken": time} for n in films]
    c.photo(
        "the film of each JPEG, and the time of my RAW",
        want,
        lambda: c.lab.develop(mine, {}, row),
        ("JPG",),
    )


@case(
    "ART BKT in RAW Data Edit",
    on=CAMERA,
    seconds=75,
    shutter=1,
    uses=("film simulations",),
    card="raw",
    covers=["raw_art_bkt/names", "camera_api/develop"],
)
def test_bracket_names(c: CameraCase) -> None:
    """Each JPEG of ART BKT has the name of its film simulation."""
    entries = list(ART_ENTRIES)[:1]  # the lab fails each third save of a session
    c.start({10: 4, 111: 2, 363: 0, **{i: int(i in entries) for i in ART_ENTRIES}})
    films = [c.film(ART_ENTRIES[i]) for i in entries]
    developed(c, "ART BKT", [NO_FILM, *films])


@case(
    "ART BKT in RAW Data Edit",
    on=CAMERA,
    seconds=100,
    shutter=1,
    uses=("film simulations",),
    card="raw",
    covers=["raw_art_bkt/custom1", "camera_api/develop"],
)
def test_custom1_name(c: CameraCase) -> None:
    """A RAW that I develop with Custom1 becomes a JPEG with the name of Custom1's film simulation."""
    c.start({10: 4, 111: 2, 363: 0, CUSTOM1_MODE: PIN_HOLE, 511: 0})
    developed(c, "Custom1", [c.film(PIN_HOLE)])
