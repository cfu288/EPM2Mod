"""epm2mod.spec._check_kept_bytes: a later spec may not change a stock byte that an earlier spec covers."""

import struct
import unittest

from epm2mod.container import Block, Container, serialize
from epm2mod.errors import SpecError
from epm2mod.hashing import sha256_bytes
from epm2mod.spec import BytesOp, PatchSpec, _check_kept_bytes, apply_specs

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

    def test_a_range_given_back_to_stock_is_free(self) -> None:
        kept: dict[tuple[int, int], str] = {}
        # spec a changes byte 1 of 0-1; spec b puts both back to stock; spec c may use byte 0, which a and b left alone
        _check_kept_bytes(kept, "a", 0, BytesOp(0, 0, bytes([1, 2]), bytes([1, 9])), STOCK)
        _check_kept_bytes(kept, "b", 0, BytesOp(0, 0, bytes([1, 9]), bytes([1, 2])), STOCK)
        _check_kept_bytes(kept, "c", 0, BytesOp(0, 0, bytes([1]), bytes([7])), STOCK)

    def test_an_op_outside_the_firmware_is_a_spec_error(self) -> None:
        payload = bytes(range(32))
        header = bytearray(32)
        header[0:2] = b"OE"
        struct.pack_into("<I", header, 12, len(payload))
        block = Block(0, bytes(header), bytes(header[:28]) + bytes(4), payload, False)
        image = serialize(Container((block,), b""))
        for op in (BytesOp(0, 31, bytes([31, 0]), bytes([31, 0])), BytesOp(3, 0, b"\0", b"\0")):
            spec = PatchSpec("a", "", "", sha256_bytes(image), (op,))
            with self.subTest(op=op), self.assertRaisesRegex(SpecError, "a op 0: "):
                apply_specs(image, [spec])


if __name__ == "__main__":
    unittest.main()
