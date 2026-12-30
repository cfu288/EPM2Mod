"""Film simulations and Load Looks (docs/guide/film-looks.md)."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from fanout import Profile
from feature_checks import UTILITY, alive, show_custom_menu, with_card
from featurecases import NO_FILM, CameraCase, case
from featurelab import Lab

from epm2mod.testcases import CAMERA, EMULATOR

#: The film simulations of the card's look pack (``Bench.card``), by ART entry.
PACK = ("Portra 400", "Gold 200", "Superia 400", "Kodachrome")


def load(lab: Lab) -> list[str]:
    """Load Looks, Load; the texts of the firmware that changed."""
    # with interval shooting on, the firmware loads the texts of Preset MF 3.4 s after the start (webcam-18)
    lab.ask("run", ms=lab.start_ms)
    before = lab.ask("texts")
    lab.menu("Custom Menu", UTILITY, "Load Looks", choose="Load")
    lab.ask("run", ms=2500)
    new = [t for t, old in zip(lab.ask("texts"), before) if t != old]
    lab.saw("texts that changed", new)
    return new


@case(
    "film simulations",
    on=EMULATOR,
    not_on_camera="camera API.looks_load_and_go_back loads a look pack on the camera and puts the old one back",
    card="looks",
    given=show_custom_menu,
    starts=with_card,
    covers=["film_simulations/load"],
)
def test_load_looks(lab: Lab, p: Profile) -> None:
    """Load Looks puts the film simulations of my look pack in the ART menu."""
    new = load(lab)
    assert set(PACK) <= set(new), f"not in the menu: {set(PACK) - set(new)}"


def loaded_pack(lab: Lab, p: Profile) -> None:
    """A look pack loaded."""
    show_custom_menu(lab)
    assert PACK[0] in load(lab), "the look pack did not load"


@case(
    "film simulations",
    on=EMULATOR,
    not_on_camera="it needs the card out",
    card="looks",
    given=loaded_pack,
    starts=with_card,
    covers=["film_simulations/card-out", "film_simulations/off-on"],
)
def test_they_stay_without_the_card(lab: Lab, p: Profile) -> None:
    """The film simulations are still there when I start the camera without the card."""
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json", card=None)
    texts = lab.ask("texts")
    lab.saw("in the ART menu", [n for n in PACK if n in texts])
    assert set(PACK) <= set(texts), "a film simulation is gone"


def unchanged(lab: Lab) -> None:
    """Load Looks changes no name of the ART menu, and the camera works on."""
    new = load(lab)
    assert not set(new) & set(PACK) and len(new) <= 1, f"changed: {new}"
    alive(lab)


@case(
    "film simulations",
    on=EMULATOR,
    not_on_camera="camera API.looks_load_and_go_back loads a look pack on the camera and puts the old one back",
    given=show_custom_menu,
    covers=["film_simulations/no-file"],
)
def test_no_look_pack(lab: Lab, p: Profile) -> None:
    """Without a look pack, Load Looks changes no film simulation."""
    unchanged(lab)


@case(
    "film simulations",
    on=EMULATOR,
    not_on_camera="camera API.looks_load_and_go_back loads a look pack on the camera and puts the old one back",
    card="damaged looks",
    given=show_custom_menu,
    starts=with_card,
    covers=["film_simulations/damaged"],
)
def test_damaged_look_pack(lab: Lab, p: Profile) -> None:
    """With a damaged look pack, Load Looks changes no film simulation."""
    unchanged(lab)


#: The settings that switch the ART BKT entries ART1 to ART12, and the Picture Mode of each entry.
ENTRIES = dict(zip((*range(414, 425), 469), (*range(100, 110), 119, 120)))
#: Olympus's own names of the ART entries: a photo with one of these records no film name.
FILTERS = {
    "Pop Art", "Soft Focus", "Pale&Light Color", "Light Tone", "Grainy Film", "Pin Hole", "Diorama", "Cross Process",
    "Gentle Sepia", "Dramatic Tone", "Key Line", "Watercolor",
}  # fmt: skip
PIN_HOLE = 105


def loaded(c: CameraCase) -> dict[int, str]:
    """{setting of the ART BKT entry: film name} of the entries that hold a film simulation."""
    names = dict(zip(ENTRIES, c.lab.looks()))
    return {entry: name for entry, name in names.items() if name not in FILTERS}


def bracket(c: CameraCase) -> tuple[dict[int, str], list[dict[str, Any]]]:
    """One press with ART BKT On for ART 6 and up to two other film simulations: the films by entry, and the photos: the
    Picture Mode's, then one for each entry. The cases of the bracket share it."""
    films = loaded(c)
    pin = next(i for i, mode in ENTRIES.items() if mode == PIN_HOLE)
    others = [i for i in films if i != pin][:2]
    both = pin in films and len(others) == 2
    c.require("film simulations in ART 6 and in two other entries", both, films)
    films = {i: films[i] for i in sorted((*others, pin))}
    c.start({111: 2, 363: 0, **{i: int(i in films) for i in ENTRIES}})
    c.wrote |= {406, 159, 681}
    c.lab.menu("Shooting Menu 2", "Bracketing", "ART BKT", choose="On")
    return films, c.take(1 + len(films))


@case(
    "film simulations",
    on=CAMERA,
    seconds=68,
    shutter=1,
    shares="bracket",
    uses=("ART BKT in RAW Data Edit",),
    card="looks",
    covers=[
        "film_simulations/art-bkt-shot",
        "camera_api/looks",
        "camera_api/new-files",
    ],
)
def test_bracket_names(c: CameraCase) -> None:
    """Each JPEG of an ART BKT shot has the name of its film simulation."""
    films, photos = c.once("bracket", bracket)
    got = [p.get("film") for p in photos]
    c.measure("the film of each JPEG", got, [NO_FILM, *films.values()])


@case(
    "film simulations",
    on=CAMERA,
    seconds=0,
    shutter=1,
    shares="bracket",
    uses=("ART BKT in RAW Data Edit",),
    card="looks",
    covers=["film_simulations/art6"],
)
def test_pin_hole_white_balance(c: CameraCase) -> None:
    """A film simulation in ART 6, Pin Hole's place, has the same white balance as in another place."""
    films, photos = c.once("bracket", bracket)
    c.require(
        "a JPEG for each film simulation", len(photos) == 1 + len(films), len(photos)
    )
    levels = [p.get("white balance") for p in photos]
    c.measure("the white balance of each JPEG", levels, levels[:1] * len(levels))
