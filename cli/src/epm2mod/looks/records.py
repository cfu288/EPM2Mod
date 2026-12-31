"""The film records (``RepoPaths.film_records``).

The one list of films that look files are packed from: by ``epm2mod install`` and ``epm2mod films set``, the local app and the web site
(which reads the same file). Each film has the look records (1,708 bytes, base64) of its revisions, oldest first, for
slot 0 under the film's name; a look file sets the slot and packs, for each film, the newest record that the camera's
firmware reads (``lookfile.pack``). ``firmware`` gives the final releases with their look level. ``slots`` gives the twelve ART entries in menu
order, with the Olympus art filter that each entry keeps when the file names no film for it.

``lookpack.web_data`` makes the file from the fit files (the web site's export script); a test fails when it is
out of date. This module needs only the standard library.
"""

from __future__ import annotations

import base64
import binascii
import dataclasses
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..errors import BuildError, LookFileError, RefusedError, UsageError
from ..fileio import read_json
from ..label import check_label
from .lookfile import (
    LEVEL_BASE,
    LEVEL_NATURAL_REGIONS,
    MENU_ENTRIES,
    ColourLook,
    Look,
    decode_record,
    pack,
)

if TYPE_CHECKING:
    from ..builds import BuildDescription
    from ..catalogue import Locator


@dataclass(frozen=True)
class Film:
    """A film that a look file can hold.

    Attributes:
        id: the short name used on the command line, for example ``velvia``.
        name: the name the camera shows, at most 16 characters.
        film: the film's full name.
        kind: what kind of film it is, in a few words (for example "Slide").
        medium: how the film was simulated.
        note: a remark for the list (its accuracy, or how it was fitted), or "".
        license: the license of a film whose source has its own terms, for example "CC BY-NC-SA 4.0"; "" when the
            general credit covers it.
        looks: the film's revisions, oldest first, in slot 0 under ``name``.
    """

    id: str
    name: str
    film: str
    kind: str
    medium: str
    note: str
    license: str
    looks: tuple[ColourLook, ...]

    def look_for(self, level: int) -> ColourLook | None:
        """Return the newest revision that a firmware of look level ``level`` reads, or None."""
        return next((x for x in reversed(self.looks) if x.level <= level), None)


@dataclass(frozen=True)
class Firmware:
    """A firmware that look packs are made for.

    Attributes:
        label: the date the camera's Firmware screen shows, for example ``2026.12.29``.
        level: its look level (``lookfile.LEVEL_BASE``), or 0 when it is older than every final release.
    """

    label: str
    level: int


@dataclass(frozen=True)
class Slot:
    """An ART entry of the camera's menu.

    Attributes:
        art: the entry's number in the camera's menus, 1 to 12.
        entry: the entry's stock Olympus name: the art filter it keeps when no look is loaded.
    """

    art: int
    entry: str


@dataclass(frozen=True)
class Records:
    """The content of the film records.

    Attributes:
        films: the films by id, in file order.
        slots: the twelve ART entries, in menu order.
        firmware: the final releases, oldest first.
    """

    films: dict[str, Film]
    slots: tuple[Slot, ...]
    firmware: tuple[Firmware, ...]


_TEXTS = ("id", "name", "film", "kind", "medium", "note", "license")


def _film(item: Any, where: str) -> Film:
    """Return one film of the file.

    Raises:
        BuildError: if the item is malformed or its record is not a valid look.
    """
    if not isinstance(item, dict) or set(item) != {*_TEXTS, "records"}:
        raise BuildError(f"{where}: needs exactly {sorted({*_TEXTS, 'records'})}")
    if not all(isinstance(item[key], str) for key in _TEXTS):
        raise BuildError(f"{where}: every field but 'records' is a text")
    if not isinstance(item["records"], list) or not item["records"]:
        raise BuildError(f"{where}: 'records' is a list of records")
    looks = []
    for revision, record in enumerate(item["records"], start=1):
        try:
            look = decode_record(base64.b64decode(record, validate=True))
        except (TypeError, binascii.Error, LookFileError) as error:
            raise BuildError(f"{where}: a bad record ({error})") from None
        if not isinstance(look, ColourLook) or (
            (look.slot, look.name, look.revision) != (0, item["name"], revision)
        ):
            raise BuildError(
                f"{where}: record {revision} is not that revision for slot 0 under '{item['name']}'"
            )
        looks.append(look)
    return Film(**{key: item[key] for key in _TEXTS}, looks=tuple(looks))


def _firmware(raw: Any, where: str) -> tuple[Firmware, ...]:
    """Return the final releases of the file.

    Raises:
        BuildError: if the list is malformed or empty, or its dates or levels do not rise.
    """
    if not isinstance(raw, list) or not raw:
        raise BuildError(f"{where}: 'firmware' is a list of releases")
    found: list[Firmware] = []
    for item in raw:
        if not isinstance(item, dict) or set(item) != {"label", "level"}:
            raise BuildError(f"{where}: a release needs 'label' and 'level'")
        release = Firmware(check_label(item["label"], where), item["level"])
        if type(release.level) is not int or release.level < LEVEL_BASE:
            raise BuildError(f"{where}: {release.label}: 'level' is a number from 1")
        if found and not (
            found[-1].label < release.label and found[-1].level <= release.level
        ):
            raise BuildError(
                f"{where}: {release.label} does not follow {found[-1].label}"
            )
        found.append(release)
    return tuple(found)


def load(paths: Locator) -> Records:
    """Return the film records, from the file the locator names.

    Raises:
        BuildError: if the file is missing or malformed.
    """
    path = paths.film_records_file()
    raw: Any = read_json(path, BuildError)
    if not isinstance(raw, dict) or set(raw) != {"firmware", "films", "slots"}:
        raise BuildError(f"{path}: an object with 'firmware', 'films' and 'slots'")
    if not isinstance(raw["films"], list) or not isinstance(raw["slots"], list):
        raise BuildError(f"{path}: 'films' and 'slots' are lists")
    films: dict[str, Film] = {}
    for number, item in enumerate(raw["films"], start=1):
        film = _film(item, f"{path}, film {number}")
        if film.id in films:
            raise BuildError(f"{path}: film '{film.id}' twice")
        if film.id == OLYMPUS:
            raise BuildError(f"{path}: '{OLYMPUS}' is not a film's name")
        films[film.id] = film
    slots = []
    for number, item in enumerate(raw["slots"], start=1):
        if not isinstance(item, dict) or set(item) != {"art", "entry"}:
            raise BuildError(f"{path}, slot {number}: needs 'art' and 'entry'")
        if number > len(MENU_ENTRIES) or item["art"] != number:
            raise BuildError(f"{path}, slot {number}: 'art' must be {number}")
        if item["entry"] != MENU_ENTRIES[number - 1]:
            raise BuildError(f"{path}, slot {number}: a wrong entry")
        slots.append(Slot(number, item["entry"]))
    if len(slots) != len(MENU_ENTRIES):
        raise BuildError(f"{path}: {len(MENU_ENTRIES)} slots")
    return Records(films, tuple(slots), _firmware(raw["firmware"], str(path)))


def level_of_specs(specs: Sequence[str]) -> int:
    """Return the look level of a build with these specs."""
    natural = any(re.search(r"/natural-regions(-\d+)?\.json$", spec) for spec in specs)
    return LEVEL_NATURAL_REGIONS if natural else LEVEL_BASE


def firmware_of_build(build: BuildDescription) -> Firmware:
    """Return the firmware of a build: its label, and the look level that its specs give."""
    return Firmware(build.label or "", level_of_specs(build.specs))


def firmware_of_label(records: Records, label: str, own: Firmware) -> Firmware:
    """Return the firmware of a camera whose Firmware screen shows ``label``; ``own`` is the build of this tool.

    A label that is neither a final release nor ``own`` is a test build, or a release that this tool does not know
    yet. It gets the level of the newest firmware known here up to its date. A release after that one reads at least as
    much. A test build may read less: then the colors differ slightly, because the camera ignores the bytes it does not
    know, and it refuses a file of another format version.
    """
    known = sorted((*records.firmware, own), key=lambda firmware: firmware.label)
    before = [firmware.level for firmware in known if firmware.label <= label]
    return Firmware(label, before[-1] if label >= records.firmware[0].label else 0)


def newest_firmware(records: Records, own: Firmware) -> Firmware:
    """Return the newest firmware that this tool knows: its own build, or a later final release."""
    return max(own, records.firmware[-1], key=lambda firmware: firmware.label)


def check_firmware(firmware: Firmware) -> None:
    """Refuse a firmware that is older than every final release.

    Raises:
        RefusedError: if it is.
    """
    if firmware.level < LEVEL_BASE:
        raise RefusedError(
            f"EPM2Mod {firmware.label} is too old for these film simulations. Update the camera's firmware first.",
            override="--firmware",
        )


#: In a choice, in place of a film id: the slot keeps its Olympus art filter (``ART6=olympus``).
OLYMPUS = "olympus"

#: A choice on the command line: ART<n>=<film id>, or ART<n>=olympus.
_CHOICE = re.compile(r"^ART(\d{1,2})=([a-z0-9-]+)$", re.IGNORECASE)


def is_choice(text: str) -> bool:
    """Return True if a command-line argument is a choice like ``ART2=velvia``."""
    return _CHOICE.match(text) is not None


def looks_of_choices(
    records: Records, choices: Sequence[str], firmware: Firmware
) -> list[Look]:
    """Return the looks of choices like ``ART2=velvia`` for a camera with ``firmware``, in the order given.

    ART<n> is the art filter's number in the camera's menus (1 to 12); the film is an id of the records. The camera
    shows the film's own name. A choice like ``ART6=olympus`` gives no look: the slot keeps its Olympus art filter,
    as a slot that no choice names does.

    Raises:
        UsageError: if a choice is malformed, names an unknown film or an ART number twice. The message of an
            unknown film lists the valid names and ``olympus``.
        RefusedError: if the firmware is too old for the look packs, or for a film.
    """
    check_firmware(firmware)
    looks: list[Look] = []
    seen: set[int] = set()
    for text in choices:
        match = _CHOICE.match(text)
        if match is None:
            raise UsageError(
                f"'{text}': write ART<1-12>=<film>, for example ART2=velvia"
            )
        number, film_id = int(match.group(1)), match.group(2).lower()
        if not 1 <= number <= len(MENU_ENTRIES):
            raise UsageError(f"'{text}': the ART number is 1 to {len(MENU_ENTRIES)}")
        if number in seen:
            raise UsageError(f"'{text}': ART{number} is named twice")
        seen.add(number)
        if film_id == OLYMPUS:
            continue
        if film_id not in records.films:
            raise UsageError(
                f"'{text}': no film '{film_id}'. The films: "
                + ", ".join(records.films)
                + f". Write {OLYMPUS} to keep the slot's Olympus art filter"
            )
        film = records.films[film_id]
        look = film.look_for(firmware.level)
        if look is None:
            raise RefusedError(
                f"{film.film} does not work with EPM2Mod {firmware.label}. Update the camera's firmware first, or "
                "choose another film simulation.",
                override="--firmware",
            )
        looks.append(dataclasses.replace(look, slot=number - 1))
    return looks


def pack_choices(
    paths: Locator, choices: Sequence[str], firmware: Firmware
) -> tuple[bytes, list[Look]]:
    """Return the look file of choices like ``ART2=velvia`` for a camera with ``firmware``, and its looks.

    The one way the command line (``epm2mod install``, ``epm2mod films set``) and the local app (``epm2mod serve``)
    pack a look file from choices.

    Raises:
        BuildError: if the records are wrong.
        UsageError, RefusedError: as ``looks_of_choices``.
    """
    looks = looks_of_choices(load(paths), choices, firmware)
    return pack(looks), looks
