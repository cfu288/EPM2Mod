"""What a look pack on a card holds (``records.held``, ``App.looks_in``)."""

from __future__ import annotations

import base64
import dataclasses
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parents[1])]
from epm2mod import serve  # noqa: E402
from epm2mod.looks import lookfile, records  # noqa: E402
from epm2mod.paths import RepoPaths  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
PATHS = RepoPaths(ROOT)
KNOWN = records.load(PATHS)
LEVEL_1, LEVEL_2 = records.Firmware("2026.12.29", 1), records.Firmware("2027.01.05", 2)


def look(film: str, art: int, **changes: object) -> lookfile.ColourLook:
    """The newest look of a film for ART entry ``art``, with changes."""
    return dataclasses.replace(KNOWN.films[film].looks[-1], slot=art - 1, **changes)  # type: ignore[arg-type]


def refitted(film: str) -> records.Records:
    """The records with a second revision of a film, which needs look level 2."""
    old = KNOWN.films[film]
    new = dataclasses.replace(
        old.looks[-1], gain=old.looks[-1].gain + 5, natural_regions=True, revision=2
    )
    films = {**KNOWN.films, film: dataclasses.replace(old, looks=(*old.looks, new))}
    return dataclasses.replace(KNOWN, films=films)


OWN_LUT = look("portra-400", 3, name="My LUT", gain=77, revision=0)
NAMESAKE = look("portra-400", 4, gain=77, revision=0)


class HeldTests(unittest.TestCase):
    """The 12 entries of a look pack, against the records."""

    def test_every_film_of_the_last_release_is_known(self) -> None:
        old = subprocess.run(
            ["git", "show", "v2026.12.29:data/films/film-records.json"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        )
        for film in json.loads(old.stdout)["films"]:
            with self.subTest(film=film["id"]):
                record = base64.b64decode(film.get("record") or film["records"][-1])
                pack = lookfile.pack([lookfile.decode_record(record)])
                first = records.held(KNOWN, pack)[0]
                self.assertEqual((first.choice, first.own), (film["id"], False))

    def test_an_older_look_is_the_same_film_and_gets_the_best_record(self) -> None:
        known = refitted("velvia")
        held = records.held(known, lookfile.pack([look("velvia", 1)]))[0]
        self.assertEqual(held.choice, "velvia")
        for firmware, revision in ((LEVEL_1, 1), (LEVEL_2, 2)):
            got = records.looks_of_choices(known, ["ART1=velvia"], firmware)[0]
            assert isinstance(got, lookfile.ColourLook)
            self.assertEqual(got.revision, revision)

    def test_what_is_not_in_the_records_is_the_users_own(self) -> None:
        later = look("velvia", 5, gain=99, revision=9)
        found = records.held(KNOWN, lookfile.pack([OWN_LUT, NAMESAKE, later]))
        self.assertEqual([x.art for x in found if x.own], [3, 4, 5])
        self.assertEqual([x.choice for x in found if x.look is None], ["olympus"] * 9)

    def test_a_choice_carries_an_own_look_over_as_it_is(self) -> None:
        for own in (OWN_LUT, look("velvia", 5, gain=99, revision=9)):
            held = records.held(KNOWN, lookfile.pack([own]))[own.slot]
            choices = [f"ART9={held.choice}", "ART1=velvia"]
            got = records.looks_of_choices(KNOWN, choices, LEVEL_2, {held.choice: own})
            self.assertEqual(got[0], dataclasses.replace(own, slot=8))


class AppTests(unittest.TestCase):
    """What the page learns of a look pack."""

    def test_the_entries_and_the_users_own_records(self) -> None:
        app = serve.App(PATHS, static=Path(tempfile.gettempdir()))
        slots = app.looks_in(lookfile.pack([look("velvia", 1), OWN_LUT]))
        self.assertEqual(
            [(x["art"], x["film"], x["record"] is None) for x in slots[:3]],
            [(1, "Velvia", True), (2, None, True), (3, "My LUT", False)],
        )
        self.assertEqual(app.own, {slots[2]["choice"]: OWN_LUT})
        self.assertEqual(app.looks_in(b"no look pack"), [])
        self.assertEqual(len(app.looks_in(lookfile.pack([]))), 12)

    def test_an_entry_has_its_version_and_the_newest_that_the_firmware_reads(
        self,
    ) -> None:
        app = serve.App(PATHS, static=Path(tempfile.gettempdir()))
        app.catalog = refitted("velvia")
        pack = lookfile.pack([look("velvia", 1, revision=0), OWN_LUT])
        for firmware, newest in ((LEVEL_1, 1), (LEVEL_2, 2)):
            app.firmware = firmware
            slots = app.looks_in(pack)
            self.assertEqual(
                [(x["revision"], x["newest"]) for x in slots[:3]],
                [(1, newest), (0, 0), (0, 0)],
            )


if __name__ == "__main__":
    unittest.main()
