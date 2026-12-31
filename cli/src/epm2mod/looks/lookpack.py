"""Make look files for the SD card from the fit files (the web site's export script makes the film records with it).

A look list (such as ``RepoPaths.card_looks``) names, for each menu entry, a fit file
and the name of the look::

    {"looks": [{"entry": "Pop Art", "name": "Portra", "fit": "PATH OF THE FIT FILE"}, ...]}

A fit with tone curves (``G``) gives a colour look; a fit with an art matrix
and two tone tables (``A``, ``T``, ``L``) gives a black-and-white look. The
tone curves of a colour look are the fit's curves rounded and kept rising. The
camera makes each tone table from them as the film generator does
(``camera_table``), so a look loaded from the card gives the same tables as a
look built into the firmware.

This module needs numpy.
"""

from __future__ import annotations

import base64
import dataclasses
import struct
import zipfile
import zlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ..errors import BuildError, LookFileError
from ..fileio import read_json
from ..paths import RepoPaths, is_repo_relative
from .lookfile import (
    CURVE_MAX,
    encode_record,
    CURVE_POINTS,
    MENU_ENTRIES,
    TABLE_ENTRIES,
    ColourLook,
    Look,
    MonoLook,
)

_I16 = (-0x8000, 0x7FFF)


#: A fit file: arrays by name.
Fit = Mapping[str, NDArray[Any]]
_CHROMA_KNOTS = 16
#: How many slope bytes each chroma curve stores: Cb, then Cr.
_CHROMA_SLOPES = {"Cb": 17, "Cr": 16}
_CHROMA_SLOPE_ARRAY = 17


def _array(fit: Fit, key: str, where: str) -> NDArray[Any]:
    """Return an array of a fit file, or raise if it is not there."""
    try:
        return fit[key]
    except KeyError:
        raise BuildError(f"{where}: the fit has no '{key}'") from None


def whole_numbers(
    values: NDArray[Any], count: int, low: int, high: int, what: str, where: str
) -> list[int]:
    """Return ``count`` whole numbers in ``low..high`` from a fit array.

    Raises:
        BuildError: if the array has another size, holds a value that is not a
            finite whole number, or holds a value outside the range.
    """
    try:
        array = np.asarray(values, dtype=np.float64).ravel()
    except (TypeError, ValueError):
        raise BuildError(f"{where}: {what} must be numbers") from None
    if (
        array.size != count
        or not np.all(np.isfinite(array))
        or not np.array_equal(array, np.round(array))
    ):
        raise BuildError(f"{where}: {what} must be {count} whole numbers")
    numbers = [int(value) for value in array]
    if any(not low <= number <= high for number in numbers):
        raise BuildError(f"{where}: {what} must be in {low}..{high}")
    return numbers


def chroma_record(fit: Fit, where: str) -> bytes:
    """Return the 97-byte chroma-curve record of a fit.

    The record is x[16], y[16], slope[17] for Cb, then x[16], y[16], slope[16]
    for Cr. The first stored curve is Cb (measured: NOTES section 44).
    """
    parts: list[int] = []
    for name, slopes in _CHROMA_SLOPES.items():
        knots = _array(fit, name, where)
        if knots.ndim != 2 or knots.shape[0] < 2:
            raise BuildError(f"{where}: '{name}' must hold an x row and a y row")
        slope_key = f"{name}_slope17"
        stored = whole_numbers(
            _array(fit, slope_key, where),
            _CHROMA_SLOPE_ARRAY,
            0,
            255,
            f"'{slope_key}'",
            where,
        )
        parts += whole_numbers(knots[0], _CHROMA_KNOTS, 0, 255, f"'{name}' x", where)
        parts += whole_numbers(knots[1], _CHROMA_KNOTS, 0, 255, f"'{name}' y", where)
        parts += stored[:slopes]
    return bytes(parts)


def load_fit(path: Path) -> dict[str, NDArray[Any]]:
    """Return the arrays of a fit file.

    Raises:
        BuildError: if the file is missing or is not a numpy ``.npz`` archive
            of plain arrays.
    """
    try:
        with path.open("rb") as handle:
            loaded = np.load(handle)
            if not isinstance(loaded, np.lib.npyio.NpzFile):
                raise BuildError(f"{path}: is not a numpy .npz archive")
            with loaded as archive:
                arrays = {key: archive[key] for key in archive.files}
        for key, value in arrays.items():
            if not isinstance(value, np.ndarray):
                raise BuildError(f"{path}: '{key}' is not a numpy array")
        return arrays
    except (
        OSError,
        ValueError,
        EOFError,
        NotImplementedError,
        zipfile.BadZipFile,
        zlib.error,
    ) as error:
        raise BuildError(f"{path}: cannot be read as a fit file: {error}") from None


def colour_look(fit: Fit, slot: int, name: str, where: str) -> ColourLook:
    """Return the colour look of a fit with tone curves.

    Raises:
        BuildError: if the fit lacks an array or holds values that do not fit.
        LookFileError: if the look does not fit the file format.
    """
    try:
        curves = np.asarray(_array(fit, "G", where), dtype=np.float64)
    except (TypeError, ValueError):
        raise BuildError(f"{where}: 'G' must be numbers") from None
    if curves.shape != (3, CURVE_POINTS) or not np.all(np.isfinite(curves)):
        raise BuildError(f"{where}: 'G' must be 3 curves of {CURVE_POINTS} numbers")
    rising = np.clip(np.round(np.maximum.accumulate(curves, axis=1)), 0, CURVE_MAX)
    return ColourLook(
        slot=slot,
        name=name,
        gain=whole_numbers(_array(fit, "gain", where), 1, 0, 0xFFFF, "'gain'", where)[
            0
        ],
        saturation=tuple(
            whole_numbers(_array(fit, "S", where), 6, *_I16, "'S'", where)
        ),
        hue=tuple(whole_numbers(_array(fit, "H", where), 6, *_I16, "'H'", where)),
        matrix=tuple(whole_numbers(_array(fit, "A", where), 9, *_I16, "'A'", where)),
        chroma=chroma_record(fit, where),
        curves=tuple(tuple(int(v) for v in curve) for curve in rising),
        natural_regions=bool(fit.get("natural_regions", False)),
    )


def mono_look(fit: Fit, slot: int, name: str, where: str) -> MonoLook:
    """Return the black-and-white look of a fit with ``A``, ``T`` and ``L``.

    Raises:
        BuildError: if the fit lacks an array or holds values that do not fit.
        LookFileError: if the look does not fit the file format.
    """

    def table(key: str) -> tuple[int, ...]:
        """Return a 256-entry tone table of the fit."""
        values = _array(fit, key, where)
        return tuple(
            whole_numbers(values, TABLE_ENTRIES, 0, CURVE_MAX, f"'{key}'", where)
        )

    matrix = whole_numbers(_array(fit, "A", where), 9, *_I16, "'A'", where)
    return MonoLook(slot, name, tuple(matrix), table("T"), table("L"))


def look_of_fit(fit: Fit, entry: str, name: str, where: str) -> Look:
    """Return the look of a fit for a menu entry: colour if it has tone curves.

    Raises:
        BuildError: if the entry is not an art-filter menu entry or the fit is wrong.
        LookFileError: if the look does not fit the file format.
    """
    if entry not in MENU_ENTRIES:
        raise BuildError(f"'{entry}' is not an art-filter menu entry")
    slot = MENU_ENTRIES.index(entry)
    if "G" in fit:
        return colour_look(fit, slot, name, where)
    return mono_look(fit, slot, name, where)


def load_list(paths: RepoPaths, path: Path) -> list[Look]:
    """Return the looks of a look list, in its order.

    Raises:
        BuildError: if the list or a fit file is wrong.
        LookFileError: if a look does not fit the file format.
    """
    raw: Any = read_json(path, BuildError)
    looks = raw.get("looks") if isinstance(raw, dict) else None
    if not isinstance(looks, list):
        raise BuildError(f"{path}: a look list is an object with a list 'looks'")
    result = []
    for number, item in enumerate(looks, start=1):
        where = f"{path}, look {number}"
        if not isinstance(item, dict) or set(item) != {"entry", "name", "fit"}:
            raise BuildError(f"{where}: needs exactly 'entry', 'name' and 'fit'")
        entry, name, fit = item["entry"], item["name"], item["fit"]
        if not all(isinstance(text, str) for text in (entry, name, fit)):
            raise BuildError(f"{where}: 'entry', 'name' and 'fit' are texts")
        if not is_repo_relative(fit):
            raise BuildError(f"{where}: 'fit' must be a path inside the repository")
        try:
            result.append(look_of_fit(load_fit(paths.resolve(fit)), entry, name, fit))
        except LookFileError as error:
            raise LookFileError(f"{where}: {error}") from None
    return result


@dataclass(frozen=True)
class CatalogueFilm:
    """A fitted film that a look file can hold (``RepoPaths.catalogue``).

    Attributes:
        id: the short name used on the command line, for example ``velvia``.
        name: the name the camera shows, at most 16 characters.
        film: the film's full name.
        kind: what kind of film it is, in a few words (for example "Slide").
        medium: how the film was simulated.
        fits: paths of the fit files, relative to the repository root, oldest first: revision n is the n-th.
        note: a remark for the list (its accuracy, or how it was fitted), or "".
        license: the license of a film whose source has its own terms, or "" when the general credit covers it.
    """

    id: str
    name: str
    film: str
    kind: str
    medium: str
    fits: tuple[str, ...]
    note: str
    license: str


def load_catalogue(paths: RepoPaths) -> dict[str, CatalogueFilm]:
    """Return the fitted films of the catalogue (``RepoPaths.catalogue``) by id, in file order.

    Raises:
        BuildError: if the catalogue is missing or malformed.
    """
    raw: Any = read_json(paths.catalogue, BuildError)
    films = raw.get("films") if isinstance(raw, dict) else None
    if not isinstance(films, list):
        raise BuildError(f"{paths.catalogue}: an object with a list 'films'")
    out: dict[str, CatalogueFilm] = {}
    texts = {"id", "name", "film", "kind", "medium", "note", "license"}
    keys = {*texts, "fits"}
    for item in films:
        if not isinstance(item, dict) or set(item) != keys:
            raise BuildError(f"{paths.catalogue}: each film has exactly {sorted(keys)}")
        if not all(isinstance(item[k], str) for k in texts):
            raise BuildError(f"{paths.catalogue}: every field but 'fits' is a text")
        fits = item["fits"]
        if (
            not isinstance(fits, list)
            or not fits
            or not all(isinstance(fit, str) for fit in fits)
        ):
            raise BuildError(f"{paths.catalogue}: 'fits' is a list of paths")
        film = CatalogueFilm(**{**item, "fits": tuple(fits)})
        if film.id in out or not all(is_repo_relative(fit) for fit in film.fits):
            raise BuildError(f"{paths.catalogue}: '{film.id}' twice, or a bad fit path")
        out[film.id] = film
    return out


def web_data(paths: RepoPaths) -> dict[str, Any]:
    """Return the films and slots of the film records (``RepoPaths.film_records``, read by ``records.load``); the
    records' third part, ``firmware``, is ``releasing.firmware_list``.

    ``films``: the catalogue, each film with the look record (1,708 bytes, base64) of each revision, oldest first, for
    slot 0 under the film's name.
    ``slots``: the twelve ART entries in menu order, with the Olympus art filter that each one keeps when a look
    file names no film for it.

    Raises:
        BuildError: if the catalogue is wrong.
    """
    catalogue = load_catalogue(paths)
    films = []
    for film in catalogue.values():
        records = []
        for revision, fit in enumerate(film.fits, start=1):
            look = look_of_fit(
                load_fit(paths.resolve(fit)), MENU_ENTRIES[0], film.name, fit
            )
            if not isinstance(look, ColourLook):
                raise BuildError(f"{fit}: a catalogue film needs tone curves")
            record = encode_record(dataclasses.replace(look, revision=revision))
            records.append(base64.b64encode(record).decode("ascii"))
        films.append(
            {
                "id": film.id,
                "name": film.name,
                "film": film.film,
                "kind": film.kind,
                "medium": film.medium,
                "note": film.note,
                "license": film.license,
                "records": records,
            }
        )
    slots = [
        {"art": number, "entry": entry}
        for number, entry in enumerate(MENU_ENTRIES, start=1)
    ]
    return {"films": films, "slots": slots}


def camera_table(curve: tuple[int, ...], default: bytes) -> bytes:
    """Return the tone table the camera makes from a curve and a default table.

    Entry k is the curve at the default table's entry k, kept rising.
    """
    values = struct.unpack(f"<{TABLE_ENTRIES}H", default)
    out, top = [], 0
    for value in values:
        top = max(top, curve[min(value, CURVE_MAX)])
        out.append(top)
    return struct.pack(f"<{TABLE_ENTRIES}H", *out)
