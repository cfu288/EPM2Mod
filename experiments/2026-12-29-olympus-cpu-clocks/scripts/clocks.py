#!/usr/bin/env python3
"""Read the clock and core facts of every body from its unpacked main block (unpack.py) and disassembly (disasm.sh).

    uv run python -I clocks.py WORK            one row per body
    uv run python -I clocks.py --epm2 WORK     the E-PM2's PLL solutions and image-clock modes

Columns: cores = other CPUs whose start address is written, plus CPU 0; prescaler = constant that the reset code writes
to timer channel 0; delay = clock 0 in MHz : loop count of the PLL wait, "else" for the last branch; dcache = bytes
that the whole-cache write-back reads; standby = the routine that moves clock 0 to 32 kHz before it stops the PLLs.
"""

import pathlib
import re
import struct
import sys

SELECT = {"old": 0x98800050, "mid": 0x988000AC, "new": 0x98800118}  # clock 0's source: 0 crystal, 1 32 kHz, 2+ PLL
FIRST_PLL = {"old": 0x988000F4, "mid": 0x98800250, "new": 0x98800480}


def address(value):
    return struct.pack("<I", value)


def load(path):
    rows = []
    for line in path.read_text().splitlines():
        cells = line.split("\t")
        if len(cells) >= 3 and cells[2].strip():
            args = cells[3].strip() if len(cells) > 3 else ""
            args = re.sub(r"-\d{6,}", lambda m: str(int(m[0]) & 0xFFFFFFFF), args)
            rows.append((cells[0].strip(": "), f"{cells[2].strip()} {args}".strip()))
    return rows


def prescaler(code):
    for i, (at, text) in enumerate(code):
        if re.search(r",\(0x989000(28|70)\)|,\(0x98900100\)", text):
            value = re.fullmatch(r"mov (\d+),d\d", code[i - 1][1])
            if value:
                return f"{value[1]}@{at}"
    return "not written"


def delay(code):
    """The first compare of clock 0 with a rate that picks a loop count."""
    for i, (at, text) in enumerate(code):
        if re.match(r"cmp (108000000|288000000),d0", text):
            pairs, count = [], None
            for _, t in code[i - 1 : i + 20]:
                if m := re.fullmatch(r"mov (\d{3,5}),[ad]\d", t):
                    count = m[1]
                    if pairs and pairs[-1].endswith(":"):
                        pairs[-1] += count
                if m := re.match(r"cmp (\d+)000000,d0", t):
                    pairs.append(f"{m[1]}:{count}")
                if t.startswith("setlb") or (pairs and t.startswith("cmp 0")):
                    break
            return " ".join(pairs + [f"else:{count}"]) + f"@{at}"
    return "?"


def dcache(code):
    for i, (at, text) in enumerate(code):
        if text == "mov 681574400,a0":  # 0x28a00000, the write-back window of way 0
            for _, t in code[i + 1 : i + 10]:
                if m := re.fullmatch(r"(?:mov|cmp) (\d{3,4}),d\d", t):
                    return f"{int(m[1]) * 4 * 2}@{at}"
    return "?"


def standby(rom, family):
    """mov 1,dN; mov dN,(select) ... first PLL register, within 40 bytes."""
    for m in re.finditer(re.escape(address(SELECT[family])), rom):
        window = rom[m.end() : m.end() + 40]
        if address(FIRST_PLL[family]) in window and re.search(
            rb"[\x80\x85\x8a\x8f]\x01", rom[m.start() - 40 : m.start()]
        ):
            return hex(m.start() - 2)
    return "?"


def table(work):
    for path in sorted((work / "dis").glob("E*.s")):
        body, code = path.stem, load(path)
        rom = (work / "blocks" / f"{body}.bin").read_bytes()
        starts = [at for at, t in code if t in {f"mov {0x98D00140 + i},a1" for i in (0, 4, 8)}]
        family = "new" if body in ("E143", "E146", "E147") else "old" if int(body[1:]) < 125 else "mid"
        print(
            f"{body} cores={len(starts) + 1}@{','.join(starts)} prescaler={prescaler(code)} "
            f"delay={delay(code)} dcache={dcache(code)} standby=offset {standby(rom, family)}"
        )


def pll(reg):
    """PLL output in Hz, as 0x7E46ADC4 and its callers compute it."""
    out = (reg >> 16 & 127) * 10
    out *= 2 if reg >> 8 & 1 else 1
    div = reg >> 12 & 3
    return out // (div if div in (2, 3) else 1) * 2_400_000


def epm2(work):
    rom, base = (work / "blocks/E101.bin").read_bytes(), 0x7E421020
    fits = [
        (n, x2 + 1, d)
        for n in range(128)
        for x2 in (0, 1)
        for d in (0, 2, 3)
        if pll(n << 16 | x2 << 8 | d << 12) == 324_000_000
    ]
    print("PLL 0 settings (N, doubler, divider) that give 324 MHz, so clock 0 = 162 MHz:", fits)
    # 0x7E46B053: mode -> PLL 1 word, divider 0x9880003C, divider 0x98800010 (read from the code at each jump target)
    print("jump table 0x7E4C88D4:", [hex(v) for v in struct.unpack_from("<9I", rom, 0x7E4C88D4 - base)])
    for mode, word, d3c, d10 in (
        (0, 0x480011, 3, 3),
        (1, 0x480011, 3, 1),
        (2, 0x080111, 0, 1),
        (3, 0x080111, 0, 0),
        (4, 0x630011, 3, 1),
        (5, 0x080111, 0, 2),
        (7, 0x340011, 3, 1),
        (8, 0x480011, 3, 7),
    ):
        rate = pll(word) / ((d3c + 1) * 2) / ((d10 + 1) * 2)  # both dividers: (register + 1) * 2
        print(f"mode {mode}: PLL 1 {pll(word) / 1e6:g} MHz, clock 3 = {rate / 1e6:g} MHz")


if __name__ == "__main__":
    assert pll(27 << 16 | 2 << 12) == 324_000_000
    (epm2 if sys.argv[1] == "--epm2" else table)(pathlib.Path(sys.argv[-1]))
