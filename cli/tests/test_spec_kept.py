"""epm2mod.spec._check_kept_bytes: a later spec may not change a stock byte that an earlier spec covers."""

import unittest

from epm2mod.errors import SpecError
from epm2mod.spec import BytesOp, _check_kept_bytes

STOCK = [bytes([1, 2, 3, 4])]


class KeptBytesTest(unittest.TestCase):
    def test_a_covered_stock_byte_is_kept(self) -> None:
        kept: dict[tuple[int, int], str] = {}
        # spec a covers bytes 0-1 and changes byte 1 only: byte 0 is stock and kept
        _check_kept_bytes(kept, "a", 0, BytesOp(0, 0, bytes([1, 2]), bytes([1, 9])), STOCK)
        with self.assertRaisesRegex(SpecError, "a byte that a covers and keeps"):
            _check_kept_bytes(kept, "b", 0, BytesOp(0, 0, bytes([1]), bytes([7])), STOCK)

    def test_a_covered_byte_that_a_spec_changed_is_not_kept(self) -> None:
        kept: dict[tuple[int, int], str] = {}
        # spec a writes byte 2; spec b covers it unchanged; spec c may change it back (its expect protects it)
        _check_kept_bytes(kept, "a", 0, BytesOp(0, 2, bytes([3]), bytes([8])), STOCK)
        _check_kept_bytes(kept, "b", 0, BytesOp(0, 1, bytes([2, 8]), bytes([5, 8])), STOCK)
        _check_kept_bytes(kept, "c", 0, BytesOp(0, 2, bytes([8]), bytes([3])), STOCK)


if __name__ == "__main__":
    unittest.main()
