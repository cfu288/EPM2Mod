"""Write data/specs/iso-low.json and data/specs/iso-low-play.json: ISO LOW for stills.

    uv run python gen/iso-low/mkspec_iso_low.py [WORKDIR]

iso-low.json is data: the ISO lists of both ISO Step settings get LOW (Sv 0x0500, about
ISO 100) between Auto and 200, as the E-PL6 1.4 has it, and the floor of ISO 200
becomes ISO 100. Sv is the firmware's ISO value, 256 * log2(ISO / 3.125). Each op
replaces stock bytes. experiments/2026-12-04-iso-low/NOTES.md sections 1 to 8.

iso-low-play.json is the last spec of data/builds/iso-low-4.json; the specs before it
are its base. It holds:
  1. isolog.s: the Debug Log's ISO events, in the bytes of the exposure module's debug
     capture (segment 1), and two call sites (NOTES.md section 9). The first candidate
     that had them was data/specs/iso-low-log.json, which the notes of these ops name;
  2. isoplay.s: PLAYISO in the bytes of the `sdk api` handler n27 (segment 2), that
     handler's table word pointed at a stock `clr d0` / `retf`, and the jump to
     PLAYISO in the playback viewer (segment 3) (NOTES.md section 12);
  3. the build id of the build's event list, data/logdict/events-BUILD_ID.json, in the
     log's block header.

Needs the MN103 binutils (uv run epm2mod repo init) and Olympus's firmware
(uv run epm2mod repo fetch-stock).
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "cli" / "src"))
sys.path.insert(0, str(ROOT / "tools"))
import toolchain  # noqa: E402
from epm2mod import container  # noqa: E402
from epm2mod.eventlog import build_id  # noqa: E402
from epm2mod.spec import apply_specs, load_spec  # noqa: E402

BASE = 0x7E421020
STOCK = "firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN"
BUILD = "data/builds/iso-low-4.json"
LISTS, PLAY = "data/specs/iso-low.json", "data/specs/iso-low-play.json"
NOTES = "experiments/2026-12-04-iso-low/NOTES.md"
#: The event list of the build, and the id that the block header has in the base.
BUILD_ID, OLD_ID = "3ad11fb97713be8b", "b51eb85720bb3c66"
#: The two number styles of the specs' offset and _addr keys.
UPPER, LOWER = ("%#X", "%#X"), ("0x%X", "0x%08X")

# --- iso-low.json: the ISO lists of the settings table (segment 1 data) -------------
# Sv values, then the numbers the screens show (0 = Auto, 2 = the text LOW).
SV_THIRD = [0, 0x500] + [
    0x600 + 256 * (i // 3) + (0, 0x55, 0xAA)[i % 3] for i in range(22)
]
SV_FULL = [0, 0x500] + [0x600 + 256 * i for i in range(8)]
NUM_THIRD = [0, 2, 200, 250, 320, 400, 500, 640, 800, 1000, 1250, 1600, 2000, 2500]
NUM_THIRD += [3200, 4000, 5000, 6400, 8000, 10000, 12800, 16000, 20000, 25600]
NUM_FULL = [0, 2, 200, 400, 800, 1600, 3200, 6400, 12800, 25600]

SV_THIRD_AT = 0x7E849412  # the stock 1/3 EV list (23 values)
SV_FULL_OLD = 0x7E849440  # the stock 1 EV list (9 values): no longer referenced
NUM_THIRD_AT = 0x7E83FB68  # the stock 1/3 EV numbers (23 words)
NUM_FULL_OLD = 0x7E83FBC4  # the stock 1 EV numbers (9 words)
SV_FULL_AT = 0x7E83FBC8  # new 1 EV Sv list, 20 bytes, inside the old 1 EV numbers
NUM_FULL_AT = 0x7E7DF7EC  # new 1 EV numbers, 40 bytes, in dead strings (segment 1)
MENU_ITEMS_OLD = 0x7F006B9C  # the stock picker items of Custom Menu E's ISO list
MENU_ITEMS_AT = 0x7E7DF814  # the new 24 items, 672 bytes, in the same dead strings
MENU_DESC = 0x7F00BF4C  # list 6: {u16 6, u16 items, u32 0, u32 1, items address}
REC_THIRD, REC_FULL = 0x7E84A710, 0x7E84A724  # {values, numbers, u16 bytes, ...}

#: The immediates where the floor of ISO 200 becomes ISO 100: address, stock, new, note.
FLOORS = [
    (
        0x7E6944C1,
        "2d0006",
        "2d0005",
        "ISO corner resolver 0x7E694474 of the exposure program: the clamp of the ISO to "
        "0x0600...0x0D00 starts at 0x0500 (E-PL6 0x7E694CB0). The fallback Default at 0x7E69449E stays ISO 200",
    ),
    (
        0x7E695492,
        "fac80006",
        "fac80005",
        "ISO bracketing range 0x7E695483: the low frame's floor, cmp (E-PL6 0x7E695C81)",
    ),
    (0x7E695498, "2f0006", "2f0005", "the same floor, mov (E-PL6 0x7E695C87)"),
    (
        0x7E69552C,
        "fac90006",
        "fac90005",
        "ISO bracketing range, the second floor at the end, cmp: the E-PL6 has "
        "removed this test; with 0x0500 it never fires, because the first floor is 0x0500",
    ),
    (0x7E695532, "2d0006", "2d0005", "the same second floor, mov"),
    (
        0x7E6972D0,
        "faca0006",
        "faca0005",
        "exposure helper 0x7E697278: Sv floor, cmp (E-PL6 0x7E697AAB)",
    ),
    (
        0x7E6972E6,
        "fac90006",
        "fac90005",
        "the same helper, second cmp (E-PL6 0x7E697AC1)",
    ),
    (0x7E6972EC, "2c0006", "2c0005", "the same helper, mov (E-PL6 0x7E697AC7)"),
    # Spot Hilight 0x7E6A3033 and Spot Shadow 0x7E6A30E3 stay stock: spot metering at
    # the AF target (data/specs/spot-core-2.json) is camera-tested on the stock values.
    (
        0x7E7106DC,
        "fac80006",
        "fac80005",
        "still recording 0x7E7106B9: the floor of the low ISO-bracketing frame, cmp "
        "(E-PL6 0x7E710F94)",
    ),
    (0x7E7106E2, "2c0006", "2c0005", "the same floor, mov (E-PL6 0x7E710F9A)"),
    (
        0x7E710828,
        "2c0006",
        "2c0005",
        "still recording 0x7E7107C9: the base ISO that the frame's ISO is compared "
        "with (E-PL6 0x7E7110E0)",
    ),
    (
        0x7E5D198B,
        "2d0006",
        "2d0005",
        "flash exposure 0x7E5D18FD: the ISO floor in d1 (the E-PL6 keeps 0x0500 in a2 "
        "for the same three uses, 0x7E5D1F09)",
    ),
]

# --- iso-low-play.json ---------------------------------------------------------------
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)  # log-menu's flush task: the build id is in its code
LOG_PUT = 0x7E4C9514  # log-menu's log_put: its third entry is the one the code calls
#: isolog.s: section -> (first address, end, what was there, what goes there).
AREAS = {
    ".w": (
        0x7E69E86F,
        0x7E69E92A,
        "the exposure module's debug capture 0x7E69E86F",
        "ISOEXP and EXPREC (iso_exposure, iso_exposure_gain; the entry is the address that exp_cal_still "
        "0x7E693D00 calls at 0x7E693E2E), ISOSET (iso_set)",
    ),
    ".x": (
        0x7E69E96F,
        0x7E69E9EA,
        "the debug capture's still printer 0x7E69E96F",
        "ISOFRM (iso_frame, iso_frame_tone)",
    ),
}
CRUMB = (0x7E69ED17, 0x7E69ED1C)  # 5 free bytes of the reclaimed exp debug printers
RAM = 0xBE4FD040 + 122  # PST+122 of the log's state block: isolog.s's count
#: isolog.s: section -> (address, the bytes it replaces, note).
SITES = {
    ".sfrm": (
        0x7E71084C,
        "fa72840924c440f178",
        "still recording 0x7E7107C9, where it stores the frame's ISO class: "
        "`movhu d0,(2436,a2); mov 16580,a0; add a2,a0` -> `call ISOFRM; nop; nop` (the same three "
        "instructions, and iso_frame, iso_frame_tone)",
    ),
    ".sset": (
        0x7E67F8A7,
        "ddb29a02000000",
        "the body of Set_CameraInfo 0x7E67F899, the branch of setting 6 (ISO): "
        "`call 0x7E6A9359` (which is `exth d0`; the body has its own `exth d0` next) -> `call ISOSET` (iso_set "
        "when the value changes)",
    ),
}
#: The assembler name of each event's id in isolog.s and isoplay.s.
EVENT_NAMES = {
    "iso_exposure": "EV_EXP",
    "iso_exposure_gain": "EV_EXPG",
    "iso_frame": "EV_FRM",
    "iso_frame_tone": "EV_FRMT",
    "iso_set": "EV_SET",
    "iso_playback": "EV_PLAY",
}
LOG_SYMBOLS = ("ISOEXP", "EXPREC", "ISOFRM", "ISOSET", "LP")
TABLE, ENTRY = 0x7EBF8180, 501  # the `sdk api` table (636 x 12 B) and n27's entry
HANDLER = (0x7E9B9BF4, 0x7E9B9C88)  # n27 changeSize: one function
STUB = 0x7E611AE7  # stock `clr d0; retf` (segment 1)
VIEWER = (0x7ED0C5A4, "fabc0801a000c90500ca048002")  # the playback viewer's site
#: What a memory address can be stored as (tools/freespace.py's four aliases).
ALIASES = (
    0,
    0x40000000,
    (0x402C0020 - BASE) & 0xFFFFFFFF,
    (0x402C0020 - BASE + 0x40000000) & 0xFFFFFFFF,
)


def u16(values: list[int]) -> bytes:
    """Return the values as little-endian 16-bit words."""
    return struct.pack(f"<{len(values)}H", *values)


def u32(values: list[int]) -> bytes:
    """Return the values as little-endian 32-bit words."""
    return struct.pack(f"<{len(values)}I", *values)


def block0(raw: bytes) -> bytes:
    """Return block 0's payload of a firmware file."""
    return container.parse(raw).blocks[0].payload


def bytes_op(
    block: bytes,
    addr: int,
    new: bytes,
    note: str,
    expect: bytes | None = None,
    style: tuple[str, str] = LOWER,
) -> dict[str, Any]:
    """Return a spec's bytes op that writes ``new`` at an address of ``block``.

    Args:
        block: block 0 as it is before the op.
        addr: the address of the first byte.
        new: the new bytes.
        note: the op's note.
        expect: the bytes that must be there now, when the caller knows them.
        style: the formats of the op's offset and address, UPPER or LOWER.

    Raises:
        ValueError: if the block does not hold ``expect``, or already holds ``new``.
    """
    old = block[addr - BASE : addr - BASE + len(new)]
    if expect is not None and old != expect:
        raise ValueError(f"{addr:#x} has {old.hex()}, not {expect.hex()}")
    if old == new:
        raise ValueError(f"{addr:#x} already has the new bytes")
    return {
        "type": "bytes",
        "block": 0,
        "offset": style[0] % (addr - BASE),
        "expect": old.hex(),
        "new": new.hex(),
        "_addr": style[1] % addr,
        "_note": note,
    }


def words_into(
    block: bytes, ranges: list[tuple[int, int]], aliases: tuple[int, ...] = (0,)
) -> list[tuple[int, int]]:
    """Return (place, address) for each 4-byte word of the block that holds an address
    in a range [lo, hi), as it is or with an alias added."""
    hits = []
    for lo, hi in ranges:
        for addr in range(lo, hi):
            for alias in aliases:
                word = u32([(addr + alias) & 0xFFFFFFFF])
                at = block.find(word)
                while at >= 0:
                    hits.append((BASE + at, addr))
                    at = block.find(word, at + 1)
    return hits


def event_ids(events: list[dict[str, Any]]) -> dict[str, int]:
    """Return the id of each event that the code logs, by its assembler name.

    Raises:
        ValueError: if the list's build id is not BUILD_ID.
    """
    if build_id(events).hex() != BUILD_ID:
        raise ValueError(f"the event list does not have the build id {BUILD_ID}")
    by_name = {str(e["name"]): int(e["id"]) for e in events}
    return {asm: by_name[name] for name, asm in EVENT_NAMES.items()}


def lists_spec(raw: bytes) -> dict[str, Any]:
    """Return the spec iso-low.json for Olympus's firmware file.

    Raises:
        ValueError: if a byte that the spec replaces is not the stock byte it expects.
    """
    stock = block0(raw)
    ops = []

    def at(addr: int, n: int) -> bytes:
        return stock[addr - BASE : addr - BASE + n]

    def op(addr: int, old: bytes, new: bytes, note: str) -> None:
        if len(new) != len(old):
            raise ValueError(f"{addr:#x}: {len(new)} bytes for {len(old)}")
        ops.append(bytes_op(stock, addr, new, note, old, UPPER))

    op(
        SV_THIRD_AT,
        u16(SV_THIRD[:1] + SV_THIRD[2:]) + u16([0]),
        u16(SV_THIRD),
        "ISO list, 1/3 EV steps: Auto, LOW (Sv 0x0500), 200 ... 25600 (24 values; E-PL6 1.4 0x7E84A26E). It grows by "
        "one value over the first word of the stock 1 EV list, which moves",
    )
    op(
        NUM_THIRD_AT,
        u32(NUM_THIRD[:1] + NUM_THIRD[2:]) + u32([0]),
        u32(NUM_THIRD),
        "the numbers shown for that list: 0 (Auto), 2 (the text LOW), 200 ... 25600 (E-PL6 0x7E8409BC). It grows by one "
        "word over the first word of the stock 1 EV numbers, which move",
    )
    op(
        SV_FULL_AT,
        u32(NUM_FULL[2:])[:20],
        u16(SV_FULL),
        "ISO list, 1 EV steps: Auto, LOW, 200 ... 25600 (10 values; E-PL6 0x7E84A29E), in the bytes of the stock 1 EV "
        "numbers 200 ... 3200, which no record points to any more",
    )
    op(
        NUM_FULL_AT,
        at(NUM_FULL_AT, 40),
        u32(NUM_FULL),
        "the numbers shown for the 1 EV list: 0, 2, 200 ... 25600 (E-PL6 0x7E840A1C). 40 bytes over the first format "
        "strings of the exp debug printers (segment 1 data 0x7E7DF7EA-0x7E7DFD18), whose only readers "
        "data/specs/lss-core.json overwrites",
    )
    op(
        REC_THIRD + 8,
        bytes.fromhex("2e00"),
        u16([2 * len(SV_THIRD)]),
        "list record of the 1/3 EV list: 46 -> 48 bytes of values",
    )
    op(
        REC_FULL,
        u32([SV_FULL_OLD, NUM_FULL_OLD]) + bytes.fromhex("1200"),
        u32([SV_FULL_AT, NUM_FULL_AT]) + u16([2 * len(SV_FULL)]),
        "list record of the 1 EV list: the new places of its values and numbers, 18 -> 20 bytes of values",
    )
    # the ISO picker of the live control (segment 3 code): its counts and number lists
    op(
        0x7EE004B7,
        bytes.fromhex("8a09fcdefcf9007f"),
        bytes.fromhex("8a0afcde") + u32([NUM_FULL_AT]),
        "ISO picker 0x7EE00464, ISO Step 1 EV: `mov 9,d2` -> 10 items, and its number list -> the list above (the "
        "E-PL6 has an equal copy in segment 3, 0x7F01112C)",
    )
    op(
        0x7EE004C1,
        bytes.fromhex("8a17fcde20fa007f"),
        bytes.fromhex("8a18fcde") + u32([NUM_THIRD_AT]),
        "ISO picker, ISO Step 1/3 EV: `mov 23,d2` -> 24 items, and its number list -> the list above (E-PL6 0x7F011154)",
    )
    # The ISO list of Custom Menu E (list 6) takes each row's text from the 28-byte item
    # whose value is the row's number. Stock has 23 items; the E-PL6 has LOW after Auto.
    old_items = at(MENU_ITEMS_OLD, 23 * 28)
    auto = old_items[:28]
    if struct.unpack("<BBHHHIIiII", auto) != (0, 2, 71, 0, 0, 0, 2000, 0, 0xC0, 0xC5):
        raise ValueError("the first picker item of the ISO list is not the stock Auto")
    low = auto[:2] + u16([1955]) + auto[4:16] + struct.pack("<i", 2) + auto[20:]
    op(
        MENU_ITEMS_AT,
        at(MENU_ITEMS_AT, 24 * 28),
        auto + low + old_items[28:],
        "picker items of the ISO list of Custom Menu E: Auto, LOW (text 1955, value 2), 200 ... 25600: the 23 stock "
        "items of 0x7F006B9C with the E-PL6's LOW item after Auto (E-PL6 0x7F0082B0). 672 bytes over dead format "
        "strings of the exp debug printers, after the 1 EV numbers",
    )
    op(
        MENU_DESC,
        u16([6, 23]) + u32([0, 1, MENU_ITEMS_OLD]),
        u16([6, 24]) + u32([0, 1, MENU_ITEMS_AT]),
        "list descriptor of list 6 (ISO): 23 -> 24 items, at the new place (E-PL6 0x7F00D67C)",
    )
    for addr, old_hex, new_hex, note in FLOORS:
        op(addr, bytes.fromhex(old_hex), bytes.fromhex(new_hex), note)
    return {
        "name": "iso-low",
        "description": "ISO LOW (about ISO 100) for stills, as the E-PL6 1.4 has it: the ISO lists of both ISO Step "
        "settings get the value Sv 0x0500 between Auto and 200, shown as LOW (text 1955, which the stock "
        "label table already maps from the number 2); the live control's ISO picker gets the longer "
        "lists; and the floor of ISO 200 becomes ISO 100 in the exposure program's ISO clamp, ISO "
        "bracketing, flash exposure and the still pipeline's ISO terms, "
        "at the 12 immediates where the E-PL6 differs from the E-PM2. Not taken from the E-PL6: the Spot Hilight and Spot Shadow "
        "immediates (0x7E6A3033, 0x7E6A30E3); the "
        "third ISO corner of 44 exposure program records (0x0600 -> 0x0500), with which ISO Auto falls "
        "to LOW in very bright light; the fallback Default at 0x7E69449E; the LOW state of two "
        "information displays (0x7ED9DF71, 0x7ED0C58C), so they show 100. The ISO list of Custom Menu E gets "
        "the E-PL6's LOW item. 712 new bytes in segment 1's data "
        "(0x7E7DF7EC-0x7E7DFAB4, dead debug strings); the rest edits existing bytes. Needs data/specs/lss-core.json, "
        "which removes the only readers of those strings. See experiments/2026-12-04-iso-low/NOTES.md.",
        "base": STOCK,
        "base_sha256": hashlib.sha256(raw).hexdigest(),
        "ops": ops,
    }


def run(*args: str) -> str:
    """Run a program and return what it prints."""
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def link(
    work: Path, name: str, source: str, ld_args: list[str]
) -> tuple[dict[str, bytes], dict[str, int]]:
    """Assemble and link MN103 source.

    Args:
        work: a folder for the intermediate files.
        name: the base name of those files.
        source: the assembler source.
        ld_args: the linker's options: the outside symbols and each section's address.

    Returns:
        The bytes of each section, and the address of each symbol.
    """
    s, o, elf, out = (work / f"{name}{x}" for x in (".s", ".o", ".elf", ".bin"))
    s.write_text(source, encoding="utf-8")
    run(toolchain.binutils("as"), "-o", str(o), str(s))
    run(toolchain.binutils("ld"), *ld_args, "-o", str(elf), str(o))
    symbols = {}
    for line in run(toolchain.binutils("nm"), str(elf)).splitlines():
        value, _, label = line.split()
        symbols[label] = int(value, 16)
    sections = {}
    for section in re.findall(r"^\.section (\.\w+)", source, re.M):
        objcopy = toolchain.binutils("objcopy")
        run(objcopy, "-O", "binary", "-j", section, str(elf), str(out))
        sections[section] = out.read_bytes()
    return sections, symbols


def play_spec(
    raw: bytes, base: bytes, events: list[dict[str, Any]], work: Path
) -> dict[str, Any]:
    """Return the spec iso-low-play.json for a base.

    Args:
        raw: Olympus's firmware file.
        base: block 0 with the base specs applied.
        events: the event list of the build.
        work: a folder for the assembler's files.

    Raises:
        ValueError: if the event list is not the build's, code does not fit, a site is
            not the code this spec hooks, a base spec uses bytes that this spec
            replaces, or a word of the base points into them.
    """
    stock = block0(raw)
    ids = event_ids(events)
    ops: list[dict[str, Any]] = []
    taken: set[int] = set()

    def at(addr: int, n: int) -> bytes:
        return base[addr - BASE : addr - BASE + n]

    def op(addr: int, new: bytes, note: str, expect: bytes | None = None) -> None:
        if taken & set(range(addr, addr + len(new))):
            raise ValueError(f"{addr:#x}: two ops change the same byte")
        taken.update(range(addr, addr + len(new)))
        ops.append(bytes_op(base, addr, new, note, expect))

    def unused(lo: int, hi: int) -> None:
        if at(lo, hi - lo) != stock[lo - BASE : hi - BASE]:
            raise ValueError(f"a base spec changes bytes in {lo:#x}-{hi:#x}")

    entries = [
        LOG_PUT + i
        for i in range(0x40)
        if at(LOG_PUT + i, 4) == bytes.fromhex("cff0f2e6")
    ]
    if len(entries) != 3 or entries[0] != LOG_PUT:
        raise ValueError("log_put is not where log-menu-3 puts it")
    if at(0x7E693E2E, 7) != bytes.fromhex("dd41aa00002008"):
        raise ValueError("exp_cal_still does not call the debug capture")
    if stock[0x7E69E922 - BASE :][:5] != bytes.fromhex("cd4d000004"):
        raise ValueError("the debug capture does not call its still printer")
    lo, hi = HANDLER
    word = TABLE + 12 * ENTRY + 8
    if at(word, 4) != u32([lo]) or at(STUB, 3) != bytes.fromhex("00de00"):
        raise ValueError("the `sdk api` table's entry or the stub is not stock")
    # The first byte of a replaced function or site may be named; no byte after it.
    inner = [(a + 1, b) for a, b, _, _ in AREAS.values()]
    inner += [(a + 1, a + len(old) // 2) for a, old, _ in SITES.values()]
    inner += [(VIEWER[0] + 1, VIEWER[0] + len(VIEWER[1]) // 2)]
    inner += [(RAM, RAM + 1), (RAM - 0x40000000, RAM - 0x40000000 + 1)]
    hits = words_into(base, inner) + words_into(base, [HANDLER], ALIASES)
    if hits != [(word, lo)]:
        raise ValueError(f"words of the base point into the replaced bytes: {hits}")

    # --- isolog.s: the Debug Log's ISO events ------------------------------------
    source = (HERE / "isolog.s").read_text(encoding="utf-8")
    targets = sorted(
        set(re.findall(r"(?:call|jmp|C16)\s+(?:0x|s_)([0-9a-f]{8})", source))
    )
    source = re.sub(r"(call\s+)0x([0-9a-f]{8})", r"\1s_\2", source)
    equs = "".join(f".equ {k}, {v}\n" for k, v in ids.items() if k != "EV_PLAY")
    ld = [f"--defsym=s_{t}=0x{t}" for t in targets]
    ld += [f"--defsym=log_put={entries[2]:#x}"]
    ld += [f"--section-start={k}={v[0]:#x}" for k, v in AREAS.items()]
    ld += [f"--section-start=.lp={CRUMB[0]:#x}"]
    ld += [f"--section-start={k}={v[0]:#x}" for k, v in SITES.items()]
    ld += ["-e", f"{AREAS['.w'][0]:#x}"]
    code, symbols = link(work, "isolog", equs + source, ld)
    as_log = "as data/specs/iso-low-log.json: "
    for name, (first, end, where, what) in AREAS.items():
        size, room = len(code[name]), end - first
        if size > room:
            raise ValueError(f"{name}: {size} bytes do not fit in {room}")
        unused(first, end)
        op(
            first,
            code[name],
            as_log
            + "code: %s, in segment 1 in place of %s (%d B at 0x%08X, %d B left)"
            % (what, where, size, first, room - size),
        )
    if symbols["ISOEXP"] != AREAS[".w"][0] or len(code[".lp"]) != CRUMB[1] - CRUMB[0]:
        raise ValueError("ISOEXP is not the capture's entry, or LP is not 5 bytes")
    unused(*CRUMB)
    op(
        CRUMB[0],
        code[".lp"],
        as_log
        + "code: LP, `jmp log_put` (kernel range), which the routines call with a 5-byte call; in the 5 "
        "free bytes 0x7E69ED17-0x7E69ED1B of the reclaimed exp debug printers, between two pieces of snap-focus",
    )
    for name, (addr, was, what) in SITES.items():
        size = len(code[name])
        if size != len(was) // 2:
            raise ValueError(f"{name}: {size} bytes for {len(was) // 2}")
        op(
            addr,
            code[name],
            as_log + "%s (%d B in place)" % (what, size),
            bytes.fromhex(was),
        )

    # --- isoplay.s: playback information ------------------------------------------
    source = (HERE / "isoplay.s").read_text(encoding="utf-8")
    ld = [f"--defsym=log_put={entries[2]:#x}", "--defsym=s_7ed0c5b1=0x7ed0c5b1"]
    ld += [f"--section-start=.pb={lo:#x}", f"--section-start=.site={VIEWER[0]:#x}"]
    ld += ["-e", f"{lo:#x}"]
    equ = f".equ EV_PLAY, {ids['EV_PLAY']}\n"
    code, _ = link(work, "isoplay", equ + source, ld)
    size, room = len(code[".pb"]), hi - lo
    if size > room or len(code[".site"]) != len(VIEWER[1]) // 2:
        raise ValueError(f"PLAYISO: {size} bytes for {room}, or its jump has moved")
    unused(lo, hi)
    op(
        lo,
        code[".pb"],
        "code: PLAYISO, the ISO display state of playback information (0 Auto, 2 a number, 3 LOW for a "
        "photo with the camera's own details and the ISO number 100; the E-PL6 1.4 at 0x7ED0CA38 takes every number under 200) "
        "and the event iso_playback; in segment 2 in the bytes of the `sdk api` handler n27 changeSize "
        "(0x%08X-0x%08X, %d B, %d B left)" % (lo, hi, room, room - size),
    )
    op(
        word,
        u32([STUB]),
        "`sdk api` table 0x7EBF8180, entry %d (n27 changeSize), handler word: "
        "0x%08X -> 0x%08X, a stock `clr d0` / `retf`: the shell command cannot enter the bytes above"
        % (ENTRY, lo, STUB),
        u32([lo]),
    )
    op(
        VIEWER[0],
        code[".site"],
        "CPlaySingleFrame::showDispDetail_Entry 0x7ED0C0FD (segment 3): `movhu (264,sp),d0; cmp 0,d0; "
        "bne +5; clr d0; bra +4; mov 2,d0` -> `jmp PLAYISO` and 8 nop; PLAYISO returns to 0x7ED0C5B1 (13 B in place)",
        bytes.fromhex(VIEWER[1]),
    )

    # --- the build id in the log's block header -----------------------------------
    old_id, new_id = bytes.fromhex(OLD_ID), bytes.fromhex(BUILD_ID)
    for half in (0, 4):
        load = b"\xfc\xcc" + old_id[half : half + 4]
        i = base.find(load)
        if i < 0 or base.find(load, i + 1) >= 0 or not FLUSH[0] <= BASE + i < FLUSH[1]:
            raise ValueError("the flush task does not load the old build id once")
        op(
            BASE + i + 2,
            new_id[half : half + 4],
            "flush task, block header: build id bytes %d-%d %s -> %s "
            "(data/logdict/events-%s.json)"
            % (
                half,
                half + 3,
                old_id[half : half + 4].hex(),
                new_id[half : half + 4].hex(),
                BUILD_ID,
            ),
        )
    names = {k: "0x%08X" % v for k, v in sorted(symbols.items()) if k in LOG_SYMBOLS}
    return {
        "name": Path(PLAY).stem,
        "description": "ISO LOW, fourth candidate (%s section 12). The Debug Log's ISO events of data/specs/"
        "iso-low-log.json, its five code and site ops byte for byte (section 9), and playback: playback information shows ISO LOW for a photo "
        "taken at LOW, where it showed ISO 100. The viewer CPlaySingleFrame::showDispDetail_Entry 0x7ED0C0FD "
        "(segment 3) gives the display state 3, which the overall panel already draws as ISO LOW, for a photo with "
        "the camera's own details and the ISO number 100 (the E-PL6 1.4 takes every number under 200); %d B of code in segment 2 in "
        "the bytes of the `sdk api` handler n27 (0x%08X), whose table word points at a stock stub. Event "
        "iso_playback; the build id %s of data/logdict/events-%s.json in the log's block header. The Rec View "
        "viewer 0x7ED9DF71 is not changed. Needs the specs of data/builds/%s.json before it."
        % (NOTES, size, lo, BUILD_ID, BUILD_ID, "iso-low"),
        "base": STOCK,
        "base_sha256": hashlib.sha256(raw).hexdigest(),
        "_build_id": BUILD_ID,
        "_symbols": dict(names, PLAYISO="0x%08X" % lo),
        "ops": ops,
    }


def main(argv: list[str]) -> int:
    """Write both specs; argv[0] is an optional work folder. Return the exit status."""
    work = Path(argv[0]) if argv else ROOT / "build" / "iso-low"
    work.mkdir(parents=True, exist_ok=True)
    specs = [str(s) for s in json.loads((ROOT / BUILD).read_text())["specs"]]
    if specs[-2:] != [LISTS, PLAY]:
        print(f"{BUILD}: its last specs must be {LISTS}, {PLAY}", file=sys.stderr)
        return 1
    raw = (ROOT / STOCK).read_bytes()
    lists = lists_spec(raw)
    (ROOT / LISTS).write_text(json.dumps(lists, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {LISTS}: {len(lists['ops'])} ops")
    base_specs = [load_spec(ROOT / s) for s in specs[:-1]]
    dictionary = ROOT / "data" / "logdict" / f"events-{BUILD_ID}.json"
    events = json.loads(dictionary.read_text(encoding="utf-8"))["events"]
    play = play_spec(raw, block0(apply_specs(raw, base_specs).image), events, work)
    (ROOT / PLAY).write_text(json.dumps(play, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {PLAY}: {len(play['ops'])} ops; {play['_symbols']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
