"""Tests of gen/stock-films/structure.py: the white-balance pairs that a film in an ART entry must neutralize.

The whole generator runs in gen/run.sh --check, which needs the MN103 binutils and
Olympus's firmware; these tests need neither.
"""

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]


def load() -> ModuleType:
    """Import the generator from its file (gen/ is not a package). It looks for the binutils at import only."""
    folder = tempfile.mkdtemp()
    Path(folder, "mn10300-elf-objdump").touch()
    old = os.environ.get("EPM2_BINUTILS")
    os.environ["EPM2_BINUTILS"] = old or folder
    path = ROOT / "gen" / "stock-films" / "structure.py"
    spec = importlib.util.spec_from_file_location("stock_films_structure", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    finally:
        if old is None:
            del os.environ["EPM2_BINUTILS"]
    return module


MK = load()


def firmware_pair(code: int, mode: int, kind: int) -> int | None:
    """The pair the white-balance shift 0x7E57A028 picks (art code, picture mode, type byte), read from its code."""
    if code in (71, 80) or mode == 102:
        return 2 if kind == 2 else 0
    if code in (73, 82) or mode == 105:
        return {2: 3, 3: 4}.get(kind, 1)
    if code in (145, 146) or mode == 110:
        return 2
    return None


class WhiteBalanceTests(unittest.TestCase):
    def test_every_pair_a_film_entry_picks_goes_to_one(self) -> None:
        for name, _, value, code, _ in MK.ENTRIES:
            for kind in (1, 2, 3):
                pair = firmware_pair(code, value, kind)
                if pair is not None:
                    with self.subTest(entry=name, kind=kind):
                        self.assertIn(pair, MK.WB_MODE_PAIRS.get(value, ()))

    def test_pin_hole_with_a_film_has_its_three_pairs(self) -> None:
        self.assertEqual(MK.WB_MODE_PAIRS[105], (1, 3, 4))


if __name__ == "__main__":
    unittest.main()
