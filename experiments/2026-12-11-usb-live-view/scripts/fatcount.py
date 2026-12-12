"""fatcount.py DEVICE: the clusters each file and folder of a FAT32 card holds, read from the raw partition.

    uv run python experiments/2026-12-11-usb-live-view/scripts/fatcount.py /dev/rdisk6s1   # macOS (root)
    uv run python experiments/2026-12-11-usb-live-view/scripts/fatcount.py --self-test

`usage(read)` walks the directory tree from the root cluster and follows each first cluster through the FAT, so a
0-byte file that still holds clusters, and a folder that grew, are seen. Read the partition with the card unmounted.
Research code for stage1check.py's D1 accounting.
"""

from __future__ import annotations

import json
import struct
import sys
from collections.abc import Callable
from typing import Any

END = 0x0FFFFFF8


def usage(read: Callable[[int, int], bytes]) -> dict[str, Any]:
    """{cluster, free, entries: {path: [size, first cluster, clusters held, is folder]}} of a FAT32 volume."""
    boot = read(0, 512)
    sector, per, reserved, fats = struct.unpack_from("<HBHB", boot, 11)
    fat_sectors, root = struct.unpack_from("<I", boot, 36)[0], struct.unpack_from("<I", boot, 44)[0]
    total = struct.unpack_from("<I", boot, 32)[0] or struct.unpack_from("<H", boot, 19)[0]
    if boot[82:87] != b"FAT32":
        raise ValueError(f"not FAT32: {boot[82:90]!r}")
    cluster = sector * per
    fat_at = reserved * sector
    data_at = fat_at + fats * fat_sectors * sector
    count = (total - (data_at // sector)) // per
    fat = read(fat_at, 4 * (count + 2))
    table = struct.unpack_from(f"<{count + 2}I", fat)

    def chain(first: int) -> list[int]:
        out = []
        c = first
        while 2 <= c < END and len(out) <= count:
            out.append(c)
            c = table[c] & 0x0FFFFFFF
        return out

    def data(clusters: list[int]) -> bytes:
        return b"".join(read(data_at + (c - 2) * cluster, cluster) for c in clusters)

    entries: dict[str, list[Any]] = {}

    def walk(first: int, prefix: str) -> None:
        clusters = chain(first)
        entries[prefix or "/"] = [0, first, len(clusters), True]
        raw = data(clusters)
        for at in range(0, len(raw), 32):
            e = raw[at : at + 32]
            if e[0] == 0:
                break
            if e[0] == 0xE5 or e[11] == 0x0F or e[11] & 0x08:
                continue
            name = e[0:8].decode("latin-1").rstrip()
            ext = e[8:11].decode("latin-1").rstrip()
            if name in (".", ".."):
                continue
            full = f"{prefix}/{name}" + (f".{ext}" if ext else "")
            first_cluster = struct.unpack_from("<H", e, 20)[0] << 16 | struct.unpack_from("<H", e, 26)[0]
            if e[11] & 0x10:
                walk(first_cluster, full)
            else:
                entries[full] = [struct.unpack_from("<I", e, 28)[0], first_cluster, len(chain(first_cluster)), False]

    walk(root, "")
    return {"cluster": cluster, "free": sum(1 for v in table[2:] if v & 0x0FFFFFFF == 0), "entries": entries}


def device_usage(path: str) -> dict[str, Any]:
    """``usage`` of a raw partition (reads in whole 512-byte sectors, as a raw disk needs)."""
    with open(path, "rb", buffering=0) as fh:

        def read(at: int, length: int) -> bytes:
            lo, hi = at - at % 512, -(-(at + length) // 512) * 512
            fh.seek(lo)
            return fh.read(hi - lo)[at - lo : at - lo + length]

        return usage(read)


def self_test() -> None:
    """A made-up 64-cluster volume: a folder, a file of 3 clusters, a 0-byte file that holds one cluster."""
    sector, per, reserved = 512, 1, 32
    count = 64
    fat_sectors = -(-(4 * (count + 2)) // sector)
    boot = bytearray(512)
    struct.pack_into("<HBHB", boot, 11, sector, per, reserved, 1)
    data_sectors = count * per
    struct.pack_into("<I", boot, 32, reserved + fat_sectors + data_sectors)
    struct.pack_into("<I", boot, 36, fat_sectors)
    struct.pack_into("<I", boot, 44, 2)
    boot[82:87] = b"FAT32"
    fat = [0x0FFFFFF8, 0x0FFFFFFF] + [0] * count
    fat[2] = END  # root
    fat[3] = END  # DCIM
    fat[4], fat[5], fat[6] = 5, 6, END  # A.JPG
    fat[7] = END  # Z.MOV, 0 bytes, one cluster

    def entry(name: bytes, attr: int, first: int, size: int) -> bytes:
        e = bytearray(32)
        e[0:11] = name
        e[11] = attr
        struct.pack_into("<H", e, 20, first >> 16)
        struct.pack_into("<H", e, 26, first & 0xFFFF)
        struct.pack_into("<I", e, 28, size)
        return bytes(e)

    clusters = {2: entry(b"DCIM       ", 0x10, 3, 0), 3: entry(b"A       JPG", 0x20, 4, 1300) + entry(b"Z       MOV", 0x20, 7, 0)}
    image = bytearray(boot) + bytearray((reserved - 1) * sector)
    image += struct.pack(f"<{len(fat)}I", *fat).ljust(fat_sectors * sector, b"\0")
    for c in range(2, count + 2):
        image += clusters.get(c, b"").ljust(sector, b"\0")
    u = usage(lambda at, n: bytes(image[at : at + n]))
    assert u["entries"]["/DCIM/A.JPG"] == [1300, 4, 3, False], u
    assert u["entries"]["/DCIM/Z.MOV"] == [0, 7, 1, False], u
    assert u["free"] == count - 6, u["free"]
    print("self-test passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    else:
        print(json.dumps(device_usage(sys.argv[1]), indent=1))
