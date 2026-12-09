"""The lists that decide what a Myset stores, read from block 0 of a firmware file (stock v1.6 addresses).

    uv run python experiments/2026-12-06-myset-coverage/scripts/lists.py [IMAGE.BIN] [ID...]

Research code. List A (menu Mysets, banks 1-4), list B (button, dial and backup: banks 0, 5-8) and the per-mode bank
lists ({id, plane} records, found through the index at INDEX). With ids: where each one is.
"""

import os
import struct
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
from epm2mod.container import parse  # noqa: E402

STOCK = os.path.join(ROOT, "firmware", "stock", "E-PM2", "OLY_E_101_1600_0000_0000.BIN")
BASE = 0x7E421020
LIST_A, LEN_A, LIST_B, LEN_B = 0x7E84E194, 415, 0x7E84E4D2, 428
INDEX = 0x7E83EF4C            # records {u16 key1, u16 key2, u32 list, u16 count, u16}: the per-mode bank lists
IMM_A, IMM_B = 0x7E706D12, 0x7E706D1F   # the lengths as immediates in the list walker


def block0(path=STOCK):
    """Return block 0 of a firmware file."""
    return bytes(parse(open(path, "rb").read()).blocks[0].payload)


class Lists:
    """Lists A and B and the bank lists of one image."""

    def __init__(self, b):
        self.b = b
        self.a = [self.u16(LIST_A + 2 * i) for i in range(LEN_A)]
        self.bl = [self.u16(LIST_B + 2 * i) for i in range(LEN_B)]
        self.bank = {}        # list address -> [(id, plane)]
        self.index = []       # (key1, key2, list address, count)
        at = INDEX
        while True:
            k1, k2, lp, cnt = struct.unpack_from("<HHIH", b, at - BASE)
            if k2 == 2000 or lp == 0:
                break
            self.index.append((k1, k2, lp, cnt))
            self.bank[lp] = [struct.unpack_from("<HH", b, lp - BASE + 4 * e) for e in range(cnt)]
            at += 12

    def u16(self, addr):
        return struct.unpack_from("<H", self.b, addr - BASE)[0]

    def where(self, i):
        """Return the addresses of every list word that holds id `i`: (in A, in B, in the bank lists)."""
        a = [LIST_A + 2 * k for k, v in enumerate(self.a) if v == i]
        bl = [LIST_B + 2 * k for k, v in enumerate(self.bl) if v == i]
        bank = [lp + 4 * k for lp, recs in sorted(self.bank.items()) for k, (v, _) in enumerate(recs) if v == i]
        return a, bl, bank


if __name__ == "__main__":
    args = sys.argv[1:]
    L = Lists(block0(args.pop(0)) if args and args[0].endswith(".BIN") else block0())
    print("A %d ids (%d distinct), B %d (%d distinct), max %d %d" % (len(L.a), len(set(L.a)), len(L.bl), len(set(L.bl)), max(L.a), max(L.bl)))
    print("only in A:", sorted(set(L.a) - set(L.bl)))
    print("only in B:", sorted(set(L.bl) - set(L.a)))
    print("index records %d, distinct bank lists %d, lengths %s, span 0x%X-0x%X" % (
        len(L.index), len(L.bank), sorted(set(len(v) for v in L.bank.values())), min(L.bank), max(lp + 4 * len(v) for lp, v in L.bank.items())))
    allbank = set(i for v in L.bank.values() for i, _ in v)
    print("ids in any bank list %d; in A or B and in no bank list: %s; in a bank list and in neither: %s" % (
        len(allbank), sorted((set(L.a) | set(L.bl)) - allbank), sorted(allbank - set(L.a) - set(L.bl))))
    print("immediates: 0x%X %s, 0x%X %s" % (IMM_A, L.b[IMM_A - BASE - 2:IMM_A - BASE + 6].hex(), IMM_B, L.b[IMM_B - BASE - 2:IMM_B - BASE + 6].hex()))
    for i in map(int, args):
        a, bl, bank = L.where(i)
        planes = sorted(set(p for recs in L.bank.values() for v, p in recs if v == i))
        print("%4d: A %d, B %d, bank lists %d (planes %s)" % (i, len(a), len(bl), len(bank), planes))
