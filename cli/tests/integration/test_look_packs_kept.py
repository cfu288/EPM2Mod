"""What a look pack of a camera or a card holds, and that no LUT of the user is lost (``records.held``, ``pipeline._keep_own``)."""

from __future__ import annotations

import base64
import dataclasses
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parents[1])]
from epm2mod import cards, serve  # noqa: E402
from epm2mod.looks import lookfile, records  # noqa: E402
from epm2mod.paths import RepoPaths  # noqa: E402
from test_serve import sandbox, stand_in_card  # noqa: E402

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
                first = records.held(KNOWN, pack, LEVEL_1)[0]
                self.assertEqual((first.choice, first.own), (film["id"], False))

    def test_an_older_look_has_an_update_only_for_a_firmware_that_reads_it(
        self,
    ) -> None:
        known, pack = refitted("velvia"), lookfile.pack([look("velvia", 1)])
        for firmware, update in ((LEVEL_1, False), (LEVEL_2, True)):
            first = records.held(known, pack, firmware)[0]
            self.assertEqual((first.choice, first.update), ("velvia", update))

    def test_what_is_not_in_the_records_is_the_users_own(self) -> None:
        later = look("velvia", 5, gain=99, revision=9)
        found = records.held(KNOWN, lookfile.pack([OWN_LUT, NAMESAKE, later]), LEVEL_1)
        self.assertEqual([x.art for x in found if x.own], [3, 4, 5])
        self.assertEqual([x.choice for x in found if x.look is None], ["olympus"] * 9)
        self.assertFalse(any(x.update for x in found))

    def test_a_choice_carries_an_own_look_over_as_it_is(self) -> None:
        for own in (OWN_LUT, look("velvia", 5, gain=99, revision=9)):
            held = records.held(KNOWN, lookfile.pack([own]), LEVEL_1)[own.slot]
            choices = [f"ART9={held.choice}", "ART1=velvia"]
            got = records.looks_of_choices(KNOWN, choices, LEVEL_2, {held.choice: own})
            self.assertEqual(got[0], dataclasses.replace(own, slot=8))


class CardTests(unittest.TestCase):
    """The look pack on a card when another one is written."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        (Path(folder.name) / "repo").mkdir()
        self.paths = sandbox(Path(folder.name) / "repo")
        self.card = stand_in_card(Path(folder.name) / "card")
        env = mock.patch.dict(os.environ, {cards.TEST_CARDS_ENV: str(self.card)})
        env.start()
        self.addCleanup(env.stop)

    def write(self, old: bytes, choices: list[str], **own: lookfile.Look) -> list[str]:
        """Put ``old`` on the card, write a pack of the choices, and return the look packs on the card."""
        (self.card / "EPM2LOOK.BIN").write_bytes(old)
        names = {key.replace("_", "-"): value for key, value in own.items()}
        done = serve.run_films(self.paths, choices, self.card, LEVEL_1, names)
        packs = sorted(path.name for path in self.card.glob("EPM2LOOK*"))
        self.assertEqual(done.kept is not None, len(packs) > 1)
        return packs

    def test_an_own_lut_that_the_new_pack_lacks_stays_on_the_card(self) -> None:
        old = lookfile.pack([OWN_LUT])
        for _ in range(2):  # the same pack again makes no second copy
            packs = self.write(old, ["ART1=velvia"])
            self.assertEqual(packs, ["EPM2LOOK-1.BIN", "EPM2LOOK.BIN"])
        self.assertEqual((self.card / "EPM2LOOK-1.BIN").read_bytes(), old)
        other = lookfile.pack([NAMESAKE])
        self.assertEqual(len(self.write(other, ["ART1=velvia"])), 3)
        self.assertEqual((self.card / "EPM2LOOK-1.BIN").read_bytes(), old)

    def test_a_pack_that_cannot_be_read_stays_too(self) -> None:
        self.assertEqual(len(self.write(b"EPLK of a later format", ["ART1=velvia"])), 2)

    def test_nothing_is_copied_when_nothing_is_lost(self) -> None:
        self.assertEqual(
            len(self.write(lookfile.pack([look("velvia", 1)]), ["ART1=tri-x"])), 1
        )
        held = records.held(KNOWN, lookfile.pack([OWN_LUT]), LEVEL_1)[2]
        own = {held.choice.replace("-", "_"): OWN_LUT}
        packs = self.write(lookfile.pack([OWN_LUT]), [f"ART8={held.choice}"], **own)
        self.assertEqual(packs, ["EPM2LOOK.BIN"])


class AppTests(unittest.TestCase):
    """What the page learns of a look pack."""

    def test_the_entries_and_the_users_own_records(self) -> None:
        app = serve.App(PATHS, static=Path(tempfile.gettempdir()))
        found = app.looks_in(lookfile.pack([look("velvia", 1), OWN_LUT]))
        slots = found["slots"]
        self.assertEqual(
            [(x["art"], x["film"], x["record"] is None) for x in slots[:3]],
            [(1, "Velvia", True), (2, None, True), (3, "My LUT", False)],
        )
        self.assertEqual(app.own, {slots[2]["choice"]: OWN_LUT})
        self.assertEqual(app.looks_in(None), {})
        self.assertEqual(app.looks_in(b"no look pack")["slots"], [])
        self.assertEqual(len(app.looks_in(lookfile.pack([]))["slots"]), 12)


if __name__ == "__main__":
    unittest.main()
