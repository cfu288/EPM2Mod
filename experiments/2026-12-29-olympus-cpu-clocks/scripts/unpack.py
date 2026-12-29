#!/usr/bin/env python3
"""Check each vendor .BIN against the emulator's digest list and write its main code block, ready to disassemble.

    uv run python -I unpack.py REPO WORK     # reads WORK/firmware/*.BIN, writes WORK/blocks/E101.bin ...

Sections that a body stores as `olycompress` (an LZ4 block) are expanded in place, as the boot loader does.
"""

import hashlib
import pathlib
import re
import struct
import sys

from epm2mod import container


def lz4_block(src: bytes, raw: int) -> bytes:
    out, p = bytearray(), 0
    while p < len(src):
        token = src[p]
        p += 1
        n = token >> 4
        if n == 15:
            while True:
                n += src[p]
                p += 1
                if src[p - 1] != 255:
                    break
        out += src[p : p + n]
        p += n
        if p >= len(src):
            break
        dist = src[p] | src[p + 1] << 8
        p += 2
        n = token & 15
        if n == 15:
            while True:
                n += src[p]
                p += 1
                if src[p - 1] != 255:
                    break
        n += 4
        if not 0 < dist <= len(out) or len(out) + n > raw:
            raise ValueError("damaged LZ4 block")
        for _ in range(n):
            out.append(out[-dist])
    if len(out) != raw:
        raise ValueError(f"LZ4 block gave {len(out)} bytes, header says {raw}")
    return bytes(out)


def main() -> None:
    repo, work = map(pathlib.Path, sys.argv[1:3])
    known = (repo / "emulator/om-emu/BLOBS.sha256").read_text()
    (work / "blocks").mkdir(exist_ok=True)
    for path in sorted((work / "firmware").glob("*.BIN")):
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        assert re.search(rf"{digest}\s+\S*{re.escape(path.name)}", known), f"{path.name}: digest not in BLOBS.sha256"
        rom = bytearray(container.parse(data).blocks[0].payload)
        found = [m.start() for m in re.finditer(b"olycompress", bytes(rom))]
        for at in found:
            packed, raw = struct.unpack_from("<II", rom, at + 16)
            rom[at : at + raw] = lz4_block(bytes(rom[at + 32 : at + 32 + packed]), raw)
        code = "E" + path.name.split("_")[2]
        (work / "blocks" / f"{code}.bin").write_bytes(rom)
        print(code, digest[:12], f"{len(rom):#x}", "expanded", [hex(a) for a in found])


if __name__ == "__main__":
    main()
