"""Tests of gen/iso-low/mkspec_iso_low.py: its lists and the checks that keep its specs on their base.

The whole generator runs in gen/run.sh --check, which needs the MN103 binutils and
Olympus's firmware; these tests need neither.
"""

import importlib.util
import unittest
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]


def load() -> ModuleType:
    """Import the generator from its file (gen/ is not a package)."""
    path = ROOT / "gen" / "iso-low" / "mkspec_iso_low.py"
    spec = importlib.util.spec_from_file_location("mkspec_iso_low", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MK = load()
BASE: int = MK.BASE


class ListTests(unittest.TestCase):
    def test_low_is_between_auto_and_200_in_both_lists(self) -> None:
        self.assertEqual(MK.SV_THIRD[:4], [0, 0x500, 0x600, 0x655])
        self.assertEqual(MK.SV_FULL[:3] + MK.SV_FULL[-1:], [0, 0x500, 0x600, 0xD00])
        self.assertEqual((len(MK.SV_THIRD), MK.SV_THIRD[-1]), (24, 0xD00))
        self.assertEqual(len(MK.NUM_THIRD), len(MK.SV_THIRD))
        self.assertEqual(len(MK.NUM_FULL), len(MK.SV_FULL))
        self.assertEqual(MK.NUM_THIRD[2::3], MK.NUM_FULL[2:])

    def test_each_floor_changes_only_the_high_byte_of_iso_200(self) -> None:
        self.assertEqual(len(MK.FLOORS), 12)
        for _, old, new, _ in MK.FLOORS:
            self.assertEqual((old[-4:], new[-4:], old[:-4]), ("0006", "0005", new[:-4]))


class BytesOpTests(unittest.TestCase):
    def test_the_op_expects_the_bytes_of_the_block(self) -> None:
        block = bytes(range(16))
        op = MK.bytes_op(block, BASE + 4, b"\xaa\xbb", "note")
        self.assertEqual((op["offset"], op["_addr"]), ("0x4", f"0x{BASE + 4:08X}"))
        self.assertEqual((op["expect"], op["new"]), ("0405", "aabb"))
        upper = MK.bytes_op(block, BASE + 10, b"\xaa", "note", None, MK.UPPER)
        self.assertEqual((upper["offset"], upper["_addr"]), ("0XA", f"{BASE + 10:#X}"))

    def test_other_bytes_than_expected_or_no_change_is_an_error(self) -> None:
        block = bytes(range(16))
        with self.assertRaises(ValueError):
            MK.bytes_op(block, BASE + 4, b"\xaa\xbb", "note", b"\x04\x06")
        with self.assertRaises(ValueError):
            MK.bytes_op(block, BASE + 4, b"\x04\x05", "note")


class WordsIntoTests(unittest.TestCase):
    def test_a_word_that_holds_an_address_of_a_range_is_found(self) -> None:
        alias = MK.ALIASES[1]
        words = MK.u32([BASE + 0x100, BASE + 0x200, BASE + 0x101 + alias])
        block = bytes(3) + words
        ranges = [(BASE + 0x100, BASE + 0x102)]
        self.assertEqual(MK.words_into(block, ranges), [(BASE + 3, BASE + 0x100)])
        self.assertEqual(
            MK.words_into(block, ranges, MK.ALIASES),
            [(BASE + 3, BASE + 0x100), (BASE + 11, BASE + 0x101)],
        )


class EventIdsTests(unittest.TestCase):
    def test_another_event_list_than_the_builds_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            MK.event_ids([{"id": 1, "name": "iso_set", "level": "info", "args": []}])


if __name__ == "__main__":
    unittest.main()
