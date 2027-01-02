"""Tests of the look file for the SD card: ``epm2mod.looks.lookfile``, ``records`` and ``lookpack``.

    uv run --directory cli pytest tests/component/test_lookfile.py

``lookpack`` needs numpy. ``RealFirmwareLookTests`` needs the stock firmware
file and is skipped without it.
"""

from __future__ import annotations

import dataclasses
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from collections.abc import Callable
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import support  # noqa: E402
from support import ROOT, write_manifest  # noqa: E402

from epm2mod import camconnect, cards, cli, stock  # noqa: E402
from epm2mod.container import ROW, scramble  # noqa: E402
from epm2mod.errors import BuildError, LookFileError, RefusedError, UnavailableError, UsageError  # noqa: E402
from epm2mod.hashing import sha256_bytes  # noqa: E402
from epm2mod.label import ADDRESS, label_of_file  # noqa: E402
from epm2mod.looks import lookfile, records  # noqa: E402
from epm2mod.looks.lookfile import ColourLook, MonoLook  # noqa: E402
from epm2mod.looks.records import Firmware  # noqa: E402
from epm2mod.looks.slots import BLOCK0_BASE  # noqa: E402
from epm2mod import testplan  # noqa: E402
from epm2mod.paths import RepoPaths  # noqa: E402

PATHS = RepoPaths(ROOT)
HAVE_STOCK = stock.stock_path(PATHS, stock.EPM2_V16).is_file()
try:
    import numpy as np

    from epm2mod.looks import lookpack, slots
    from epm2mod.container import parse

    HAVE_NUMPY = True
except ImportError:  # pragma: no cover
    HAVE_NUMPY = False

#: The look file of ``data/films/card-looks.json`` (the twelve looks of the pinned
#: films, all colour looks): the test vector of docs/reference/look-file-format.md.
CARD_LOOKS_SHA256 = "d566f667f563bf7f5f201f9603d50b7f3536d0886482b2561b311955c0e82598"

NEWEST = records.released(PATHS)[-1]

CURVE = tuple(min(1023, k + k // 2) for k in range(1024))
GREY = (77, 150, 29) * 3


def update_with(label: str) -> bytes:
    """Return a firmware file that holds ``label`` where an EPM2Mod build does; its header has the camera's values."""
    text = ADDRESS - BLOCK0_BASE
    row = text - text % ROW
    rows = bytearray(3 * ROW)
    rows[text - row : text - row + 2 * len(label)] = label.encode("utf-16-le")
    header = struct.pack("<8xII16x", 0x402C0000, 0xD7FFC0)
    return header + bytes(row) + scramble(bytes(rows))


def camera_label_with(usb_mode: Callable[[], str]) -> str | None:
    """Return the label of a camera in ``usb_mode`` whose link does not open."""
    busy = mock.Mock(side_effect=UnavailableError("busy"))
    with (
        mock.patch.object(camconnect, "usb_mode", usb_mode),
        mock.patch.object(camconnect, "connected", busy),
    ):
        return camconnect.camera_label.__wrapped__(PATHS)  # type: ignore[attr-defined]


def colour(slot: int = 2, **changes: object) -> ColourLook:
    """Return a valid colour look, with some fields changed."""
    chroma = bytes(range(16)) + bytes(16) + bytes(17) + bytes(range(16)) + bytes(32)
    look = ColourLook(
        slot=slot,
        name="Test",
        gain=300,
        saturation=(1, 2, 3, 4, 5, 6),
        hue=(-1, -2, -3, -4, -5, -6),
        matrix=(256, 0, 0, 0, 256, 0, 0, 0, 256),
        chroma=chroma,
        curves=(CURVE, CURVE, tuple(range(1024))),
    )
    return dataclasses.replace(look, **changes)  # type: ignore[arg-type]


def mono(slot: int = 4) -> MonoLook:
    """Return a valid black-and-white look."""
    return MonoLook(slot, "Mono", GREY, tuple(range(256)), tuple(range(0, 1024, 4)))


class CurveTests(unittest.TestCase):
    def test_a_curve_is_its_first_value_and_4_bit_steps(self) -> None:
        data = lookfile.encode_curve(CURVE)
        self.assertEqual(len(data), lookfile.CURVE_BYTES)
        self.assertEqual(data[:2], b"\0\0")
        # steps 1, 2 (low nibble first), 1, 2, ...
        self.assertEqual(data[2], 0x21)
        self.assertEqual(data[-1] >> 4, 0)
        self.assertEqual(lookfile.decode_curve(data), CURVE)

    def test_a_curve_that_falls_steps_too_far_or_leaves_10_bits_is_refused(
        self,
    ) -> None:
        for bad in (
            (5,) + (4,) * 1023,
            tuple(range(0, 16 * 1024, 16))[:1024],
            (1024,) * 1024,
            CURVE[:-1],
        ):
            with self.assertRaises(LookFileError):
                lookfile.encode_curve(bad)
        data = bytearray(lookfile.encode_curve(CURVE))
        data[-1] |= 0x10
        with self.assertRaises(LookFileError):
            lookfile.decode_curve(bytes(data))
        with self.assertRaises(LookFileError):
            lookfile.decode_curve(b"\xff\x03" + b"\x11" * 512)


class FileTests(unittest.TestCase):
    def test_round_trip_and_header(self) -> None:
        looks = [colour(), mono()]
        data = lookfile.pack(looks)
        self.assertEqual(len(data), 32 + 2 * 1708)
        self.assertEqual(data[:8], b"EPLK\x01\x02" + struct.pack("<H", 1708))
        length, crc, model, firmware = struct.unpack_from("<IIHH", data, 8)
        self.assertEqual((length, model, firmware), (len(data), 0x0101, 0x0160))
        self.assertEqual(crc, zlib.crc32(data[16:]))
        self.assertEqual(data[20:32], bytes(12))
        self.assertEqual(lookfile.unpack(data), looks)
        self.assertEqual(lookfile.unpack(lookfile.pack([])), [])

    def test_record_layout(self) -> None:
        record = lookfile.encode_record(colour())
        self.assertEqual(record[:4], b"\x02\x01\0\0")
        self.assertEqual(record[4:20], b"Test".ljust(16, b"\0"))
        self.assertEqual(struct.unpack_from("<H6h6h9h", record, 20)[:2], (300, 1))
        self.assertEqual(record[64:161], colour().chroma)
        self.assertEqual(record[164:678], lookfile.encode_curve(CURVE))
        self.assertEqual(record[161:164] + record[1706:], bytes(5))
        kept = colour(natural_regions=True)
        with_table = lookfile.encode_record(kept)
        self.assertEqual(with_table, record[:161] + b"\x01" + record[162:])
        self.assertEqual(lookfile.decode_record(with_table), kept)
        record = lookfile.encode_record(mono())
        self.assertEqual(record[:2], b"\x04\x02")
        self.assertEqual(record[20:46] + record[64:164] + record[1188:], bytes(646))
        self.assertEqual(struct.unpack_from("<256H", record, 676)[1], 4)

    def test_damaged_or_foreign_files_are_refused(self) -> None:
        good = lookfile.pack([colour()])

        def changed(at: int, new: bytes, fix_crc: bool = True) -> bytes:
            """Return the good file with bytes replaced, its CRC made right."""
            data = bytearray(good)
            data[at : at + len(new)] = new
            if fix_crc:
                struct.pack_into("<I", data, 12, zlib.crc32(bytes(data[16:])))
            return bytes(data)

        for bad in (
            good[:31],
            changed(0, b"EPLX"),
            changed(4, b"\x02"),
            changed(5, b"\x02"),
            changed(6, struct.pack("<H", 1700)),
            changed(8, struct.pack("<I", 1000)),
            good + b"\0",
            changed(100, b"\x55", fix_crc=False),
            changed(16, struct.pack("<H", 0x0143)),
            changed(18, struct.pack("<H", 0x0150)),
            changed(32, b"\x0c"),
            changed(33, b"\x03"),
            changed(32 + 164, b"\xff\x03"),
            changed(32 + 46, struct.pack("<h", 300)),
        ):
            with self.assertRaises(LookFileError):
                lookfile.unpack(bad)
        twice = lookfile.pack([colour(), colour(3)])
        record_3 = twice[32 + 1708 :]
        data = bytearray(twice[: 32 + 1708] + b"\x02" + record_3[1:])
        struct.pack_into("<I", data, 12, zlib.crc32(bytes(data[16:])))
        with self.assertRaises(LookFileError):
            lookfile.unpack(bytes(data))

    def test_looks_that_do_not_fit_are_refused(self) -> None:
        for changes in (
            {"slot": 12},
            {"name": "x" * 17},
            {"name": "Tri-Xé"},
            {"gain": -1},
            {"saturation": (1, 2, 3)},
            {"matrix": (300, 0, 0, 0, 256, 0, 0, 0, 256)},
            {"chroma": bytes(96)},
            {"chroma": bytes([5, 4]) + bytes(95)},
            {"curves": (CURVE, CURVE)},
        ):
            with self.assertRaises(LookFileError, msg=str(changes)):
                colour(**changes)
        with self.assertRaises(LookFileError):
            MonoLook(4, "Mono", GREY, tuple(range(255, -1, -1)), tuple(range(256)))
        with self.assertRaises(LookFileError):
            lookfile.pack([colour(), colour()])
        with self.assertRaises(LookFileError):
            lookfile.pack([colour(slot) for slot in range(12)] + [mono(4)])


@support.needs(HAVE_NUMPY, "needs numpy (uv sync)")
class PackTests(unittest.TestCase):
    def test_the_look_list_of_the_pinned_build(self) -> None:
        looks = lookpack.load_list(PATHS, PATHS.card_looks)
        self.assertEqual([look.slot for look in looks], list(range(12)))
        self.assertTrue(all(isinstance(look, ColourLook) for look in looks))
        double_x = looks[11]
        assert isinstance(double_x, ColourLook)
        self.assertEqual(double_x.gain, 0)  # black and white
        self.assertEqual(double_x.curves[0], double_x.curves[2])
        data = lookfile.pack(looks)
        self.assertEqual(len(data), lookfile.MAX_FILE_BYTES)
        self.assertEqual(sha256_bytes(data), CARD_LOOKS_SHA256)
        self.assertEqual(lookfile.unpack(data), looks)

    def test_films_pack_writes_a_look_list_of_fit_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder, redirect_stderr(io.StringIO()):
            out = Path(folder) / lookfile.CARD_NAME
            argv = ["look", "pack", str(PATHS.card_looks), "-o", str(out)]
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main([*argv, "--dry-run"]), 0)
                self.assertFalse(out.exists())
                self.assertEqual(cli.main(argv), 0)
            self.assertEqual(sha256_bytes(out.read_bytes()), CARD_LOOKS_SHA256)

    def test_the_film_records_are_current(self) -> None:
        data = json.loads(PATHS.film_records.read_text())
        self.assertEqual(
            data,
            lookpack.web_data(PATHS),
            "run: uv run python web/scripts/export_films.py",
        )

    def test_the_released_firmware_comes_from_the_tags(self) -> None:
        """In a checkout: the first three releases have look level 1. Without tags, the message says what to run."""
        first = [Firmware(label, 1) for label in ("2026.11.30", "2026.12.11", "2026.12.29")]
        self.assertEqual(list(records.released(PATHS)[:3]), first)
        with (
            mock.patch.object(testplan, "released_builds", lambda _: []),
            self.assertRaisesRegex(BuildError, "git fetch --tags"),
        ):
            records.released(PATHS)

    def test_a_fit_with_a_matrix_and_two_tables_gives_a_black_and_white_look(
        self,
    ) -> None:
        fit = lookpack.load_fit(PATHS.resolve("data/films/fits/doublex2.npz"))
        look = lookpack.look_of_fit(fit, "Grainy Film", "Double-X", "doublex2")
        self.assertIsInstance(look, MonoLook)
        assert isinstance(look, MonoLook)
        self.assertEqual(list(look.grain), fit["T"].tolist())

    def test_a_list_with_a_bad_entry_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "list.json"
            for raw in (
                [],
                {"looks": [{"entry": "Pop Art", "name": "x"}]},
                {
                    "looks": [
                        {
                            "entry": "Art Bracket",
                            "name": "x",
                            "fit": "data/films/fits/portra.npz",
                        }
                    ]
                },
                {"looks": [{"entry": "Pop Art", "name": "x", "fit": "/etc/passwd"}]},
            ):
                path.write_text(json.dumps(raw))
                with self.assertRaises((LookFileError, BuildError)):
                    lookpack.load_list(PATHS, path)

    def test_the_commands(self) -> None:
        with tempfile.TemporaryDirectory() as folder, redirect_stderr(io.StringIO()):
            out = io.StringIO()
            path = Path(folder) / lookfile.CARD_NAME
            with redirect_stdout(out):
                argv = ["look", "pack", str(PATHS.card_looks), "-o", str(path)]
                self.assertEqual(cli.main(argv), 0)
                self.assertEqual(sha256_bytes(path.read_bytes()), CARD_LOOKS_SHA256)
                self.assertEqual(cli.main(["inspect", str(path)]), 0)
            self.assertIn("Double-X", out.getvalue())
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(["inspect", "--json", str(path)]), 0)
            films = json.loads(out.getvalue())["files"][0]["films"]
            self.assertEqual(films[0]["name"], "Portra 400")
            self.assertIsNone(films[0]["revision"])  # a look list is not the catalogue
            path.write_bytes(path.read_bytes()[:-1])
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["inspect", str(path)]), 1)


class ChoiceTests(unittest.TestCase):
    """Look files from the film records: no numpy."""

    def test_every_film_of_the_records_makes_a_look(self) -> None:
        films = records.load(PATHS)
        self.assertEqual(len(films.films), 48)
        choices = [f"ART{n % 12 + 1}={film}" for n, film in enumerate(films.films)]
        for start in (0, 12):
            looks = records.looks_of_choices(films, choices[start : start + 12], NEWEST)
            self.assertTrue(all(isinstance(look, ColourLook) for look in looks))
            lookfile.unpack(lookfile.pack(looks))

    def test_a_choice_names_an_art_number_and_a_film(self) -> None:
        films = records.load(PATHS)
        looks = records.looks_of_choices(films, ["ART2=velvia", "art12=vision3-500t"], NEWEST)
        self.assertEqual(
            [(look.slot, look.name) for look in looks],
            [(1, "Velvia"), (11, "Vis 500T")],
        )
        self.assertEqual(films.slots[6].entry, "Diorama")
        same = records.looks_of_choices(films, ["ART7=velvia"], NEWEST)[0]
        self.assertEqual(dataclasses.replace(looks[0], slot=6), same)
        for bad in (
            ["ART0=velvia"],
            ["ART13=velvia"],
            ["ART2=velvia", "ART2=c200"],
            ["ART2=nofilm"],
            ["ART2=velvia:My Velvia"],
            ["Velvia"],
        ):
            with self.assertRaises(UsageError, msg=str(bad)):
                records.looks_of_choices(films, bad, NEWEST)

    def test_a_firmware_gets_the_newest_revision_it_reads(self) -> None:
        old = records.load(PATHS)
        first = old.films["velvia"].looks[0]
        second = dataclasses.replace(first, natural_regions=True, revision=2)
        only_new = dataclasses.replace(first, natural_regions=True)
        films = {
            **old.films,
            "velvia": dataclasses.replace(old.films["velvia"], looks=(first, second)),
            "c200": dataclasses.replace(old.films["c200"], looks=(only_new,)),
        }
        both = dataclasses.replace(old, films=films)
        for level, revision in ((1, 1), (2, 2), (3, 2)):
            look = records.looks_of_choices(both, ["ART2=velvia"], Firmware("2027.01.01", level))[0]
            assert isinstance(look, ColourLook)
            self.assertEqual((look.revision, look.level), (revision, revision))
            self.assertEqual(lookfile.encode_record(look)[162], revision)
        with self.assertRaisesRegex(RefusedError, "Update EPM2Mod on the camera to use Fujifilm C200"):
            records.looks_of_choices(both, ["ART2=c200"], Firmware("2026.12.29", 1))
        with self.assertRaisesRegex(RefusedError, "too old"):
            records.looks_of_choices(both, ["ART2=olympus"], Firmware("2026.11.18", 0))

    def test_the_level_of_a_label(self) -> None:
        known = records.released(PATHS)
        own = Firmware("2027.02.01", 2)
        for label, level in (
            ("2026.11.29", 0),  # older than every final release
            ("2026.11.30", 1),
            ("2026.12.05", 1),  # a test build between two releases
            ("2027.02.01", 2),  # the build of this tool
            ("2027.05.01", 2),  # newer than this tool
        ):
            with self.subTest(label):
                found = records.firmware_of_label(known, label, own)
                self.assertEqual(found, Firmware(label, level))
        self.assertEqual(records.newest_firmware(known, own), own)
        older = Firmware("2026.11.18", 1)
        self.assertEqual(records.newest_firmware(known, older), known[-1])
        self.assertEqual(records.level_of_specs(["data/specs/natural-regions.json"]), 2)
        self.assertEqual(records.level_of_specs(["data/specs/card-looks-11.json"]), 1)

    def test_films_set_finds_the_firmware(self) -> None:
        """The option, else the camera (the oldest version if it gives none), else the card's update file, else the newest version."""
        newest = records.newest_firmware(
            records.released(PATHS), records.firmware_of_build(PATHS.pinned_build())
        ).label
        rows = (
            (["--firmware", "2026.11.30"], "2026.12.29", True, 0, "2026.11.30", "option"),
            ([], "2026.12.29", True, 0, "2026.12.29", "camera"),
            ([], "", True, 0, "2026.11.30", "oldest"),
            ([], None, True, 0, "2026.12.11", "card"),
            ([], None, False, 0, newest, "newest"),
            ([], "2026.11.18", True, 4, None, None),  # too old: nothing is written
            (["--firmware", "yesterday"], None, True, 2, None, None),
        )
        for option, camera, update_file, status, label, source in rows:
            with self.subTest(option=option, camera=camera), tempfile.TemporaryDirectory() as folder:
                card = Path(folder)
                (card / "DCIM").mkdir()
                if update_file:
                    (card / "DCOLYMP").mkdir()
                    (card / "DCOLYMP" / "E1019999.BIN").write_bytes(update_with("2026.12.11"))
                out = io.StringIO()
                argv = ["films", "set", "--card", folder, "--film", "ART2=velvia", "--json", *option]
                with (
                    redirect_stdout(out),
                    redirect_stderr(io.StringIO()),
                    mock.patch.dict(os.environ, {cards.TEST_CARDS_ENV: folder}),
                    mock.patch.object(camconnect, "camera_label", lambda _: camera),
                ):
                    self.assertEqual(cli.main(argv), status)
                document = json.loads(out.getvalue())
                self.assertEqual((card / lookfile.CARD_NAME).is_file(), status == 0)
                self.assertEqual(document.get("firmware"), label)
                self.assertEqual(document.get("firmware_from"), source)

    def test_a_camera_that_cannot_be_read_gives_no_label(self) -> None:
        self.assertIsNone(camera_label_with(lambda: "storage"))
        self.assertIsNone(camera_label_with(lambda: "mtp"))  # its link is busy

    def test_a_firmware_file_without_a_label_gives_none(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "E1019999.BIN"
            self.assertIsNone(label_of_file(path))
            for data in (b"", b"OE", bytes(200), update_with("1.6 plain ")):
                path.write_bytes(data)
                self.assertIsNone(label_of_file(path))

    def test_pack_and_list_work_without_numpy(self) -> None:
        program = (
            "import sys; sys.modules['numpy'] = None\n"
            "from epm2mod import cli\n"
            "assert cli.main(['films']) == 0\n"
            "assert cli.main(['films', 'set', '--film', 'ART2=velvia', '--firmware', '2026.12.29', '-o', sys.argv[1]]) == 0\n"
            "assert 'numpy' not in [name for name in sys.modules if sys.modules[name]]\n"
        )
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run(
                [sys.executable, "-c", program, str(Path(folder) / lookfile.CARD_NAME)],
                env={**os.environ, "PYTHONPATH": str(ROOT / "cli" / "src")},
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            data = (Path(folder) / lookfile.CARD_NAME).read_bytes()
            self.assertEqual([look.slot for look in lookfile.unpack(data)], [1])

    def test_a_bad_records_file_is_refused(self) -> None:
        raw = json.loads(PATHS.film_records.read_text())
        broken_record = json.loads(json.dumps(raw))
        broken_record["films"][0]["records"] = ["AAAA"]
        wrong_revision = json.loads(json.dumps(raw))
        wrong_revision["films"][0]["records"] *= 2
        wrong_name = json.loads(json.dumps(raw))
        wrong_name["films"][0]["name"] = "Other"
        wrong_entry = json.loads(json.dumps(raw))
        wrong_entry["slots"][0]["entry"] = "Soft Focus"
        a_preset = json.loads(json.dumps(raw))
        a_preset["slots"][0]["builtIn"] = "portra-400"
        eleven = json.loads(json.dumps(raw))
        del eleven["slots"][11]
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "data" / "films").mkdir(parents=True)
            paths = RepoPaths(write_manifest(Path(folder)))
            for bad in (broken_record, wrong_name, wrong_revision, wrong_entry, a_preset, eleven, []):
                paths.film_records.write_text(json.dumps(bad))
                with self.assertRaises(BuildError, msg=str(bad)[:60]):
                    records.load(paths)

    def test_set_on_a_card_and_list(self) -> None:
        with tempfile.TemporaryDirectory() as folder, redirect_stderr(io.StringIO()):
            (Path(folder) / "DCIM").mkdir()
            out = io.StringIO()
            env = {cards.TEST_CARDS_ENV: folder}
            with redirect_stdout(out), mock.patch.dict(os.environ, env):
                argv = [
                    "films",
                    "set",
                    "--film",
                    "ART2=velvia",
                    "--film",
                    "ART6=double-x",
                ]
                self.assertEqual(cli.main([*argv, "--card", folder]), 0)
                self.assertEqual(cli.main(["films"]), 0)
                missing = str(Path(folder) / "missing")
                self.assertEqual(cli.main([*argv, "--card", missing]), 6)
            looks = lookfile.unpack((Path(folder) / lookfile.CARD_NAME).read_bytes())
            self.assertEqual([look.slot for look in looks], [1, 5])
            self.assertIn("vision3-500t", out.getvalue())
            self.assertIn("ART12     Watercolor", out.getvalue())


@support.needs(HAVE_NUMPY, "needs numpy (uv sync)")
@support.needs(HAVE_STOCK, support.STOCK_NEEDED)
class RealFirmwareLookTests(unittest.TestCase):
    def test_the_camera_makes_the_tables_of_the_built_in_looks(self) -> None:
        payload = parse(stock.read_stock(PATHS, stock.EPM2_V16)).blocks[0].payload

        def read(address: int, size: int) -> bytes:
            return payload[address - slots.BLOCK0_BASE :][:size]

        defaults = [
            read(table, slots.TABLE_BYTES)
            for table in struct.unpack(
                f"<{slots.RECORD_TABLES}I",
                read(slots.DEFAULT_RECORD, 4 * slots.RECORD_TABLES),
            )
        ]
        grid = np.arange(slots.CURVE_POINTS, dtype=np.float64)
        items = json.loads(PATHS.card_looks.read_text())["looks"]
        for item, look in zip(items, lookpack.load_list(PATHS, PATHS.card_looks)):
            fit = lookpack.load_fit(PATHS.resolve(item["fit"]))
            assert isinstance(look, ColourLook)
            for channel, curve in enumerate(look.curves):
                for default in defaults:
                    values = np.frombuffer(default, "<u2").astype(np.float64)
                    # the float table: the fit's curve at the default table, rounded, kept rising, 10 bits
                    table = np.interp(values, grid, fit["G"][channel])
                    built = np.clip(
                        np.round(np.maximum.accumulate(table)),
                        0,
                        slots.CURVE_POINTS - 1,
                    ).astype("<u2")
                    self.assertEqual(
                        lookpack.camera_table(curve, default), built.tobytes()
                    )

if __name__ == "__main__":
    unittest.main()
