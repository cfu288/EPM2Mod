"""Make the card image for lab.mjs: a FAT16 image from mkfs.fat with C:\\DCIM\\100OLYMP and a photo in it.

    uv run python gen/usb-card-write/mkcard.py CARD.img

The folders are written here, on the computer: in the boot lab the camera's own mkdir of a second folder fails
(0xE00), the boot lab's card defect of TODO.md. Needs mkfs.fat. The photo P1010001.JPG holds 3,000 random bytes.
"""

import os
import struct
import subprocess
import sys


def main(out: str) -> None:
    """Write the image ``out``."""
    with open(out, "wb") as fh:
        fh.truncate(64 << 20)
    subprocess.run(["mkfs.fat", "-F", "16", "-s", "4", out], check=True, stdout=subprocess.DEVNULL)
    img = bytearray(open(out, "rb").read())
    bps, spc = struct.unpack_from("<H", img, 11)[0], img[13]
    rsv, nfat, roots, fatsz = struct.unpack_from("<H", img, 14)[0], img[16], struct.unpack_from("<H", img, 17)[0], struct.unpack_from("<H", img, 22)[0]
    fat, root = rsv * bps, (rsv + nfat * fatsz) * bps
    data, csz = root + roots * 32, spc * bps
    used = [2]

    def alloc(n: int) -> int:
        """Chain n free clusters in every FAT; return the first."""
        first = used[0]
        for k in range(n):
            c = used[0] + k
            for f in range(nfat):
                struct.pack_into("<H", img, fat + f * fatsz * bps + 2 * c, 0xFFFF if k == n - 1 else c + 1)
        used[0] += n
        return first

    def entry(at: int, name: bytes, attr: int, cluster: int, size: int) -> None:
        """Write a directory entry of 32 B at ``at``."""
        img[at:at + 32] = name.ljust(11) + bytes([attr]) + bytes(14) + struct.pack("<HI", cluster, size)

    def at(c: int) -> int:
        return data + (c - 2) * csz

    dcim, olymp = alloc(1), alloc(1)
    photo = os.urandom(3000)
    pc = alloc(-(-len(photo) // csz))
    entry(root, b"DCIM", 0x10, dcim, 0)
    entry(at(dcim), b".", 0x10, dcim, 0)
    entry(at(dcim) + 32, b"..", 0x10, 0, 0)
    entry(at(dcim) + 64, b"100OLYMP", 0x10, olymp, 0)
    entry(at(olymp), b".", 0x10, olymp, 0)
    entry(at(olymp) + 32, b"..", 0x10, dcim, 0)
    entry(at(olymp) + 64, b"P1010001JPG", 0x20, pc, len(photo))
    img[at(pc):at(pc) + len(photo)] = photo
    open(out, "wb").write(img)


if __name__ == "__main__":
    main(sys.argv[1])
