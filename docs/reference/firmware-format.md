# E-PM2 firmware format

Each E-PM2 firmware file is named `OLY_E_101_<ver>_0000_0000.BIN` and is 43,319,360 bytes long. It contains four `OE` blocks followed by an opaque `OM` tail, where `OE` and `OM` are two-letter marks at the start of each part (what the letters stand for is not known).

The camera only accepts a file whose layout and checksum are right. Because the file is scrambled without a cryptographic signature, modified firmware is possible: if you unscramble a block, change bytes, and fix the checksum, the camera accepts the file.

You do not need this layout to build EPM2Mod, because `epm2mod build make` handles packing in [commands-build.md](../dev/commands-build.md). Use this reference when you want to open, change, or repack an E-PM2 firmware file yourself, or understand what `oetool` and `epm2mod build make` rely on.

For what is inside block 0, see [firmware-map.md](firmware-map.md). For how the firmware is loaded into memory and where the original file came from, see [load-order.md](../dev/load-order.md) and [verification.md](../dev/verification.md).

## OE block

Each `OE` block wraps one firmware section in a 32-byte header, a scrambled payload, and a 32-byte trailer. In the table below, `LE` means little-endian.

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | `OE` |
| 2 | 2 | Model ID: `10 10` (E-PL5 uses `10 00`) |
| 8 | 4 LE | Container load address |
| 12 | 4 LE | Payload length (multiple of 16) |
| 16 | 2 LE | Internal build |
| 20 | 2 LE | Block kind |
| 32 | len | Scrambled payload |
| 32+len | 32 | Trailer: `header[0:28]` + checksum word |

To read or modify a block, unscramble the payload, make your changes, and recompute the checksum:

- **Scrambling.** Each 16-byte payload group is permuted using `LANES = (1,3,0,2,6,4,7,5,11,10,9,8,13,14,12,15)` (decoded byte `o` comes from encoded byte `LANES[o]`) and XORed with `0xFF`.
- **Checksum.** The 32-bit little-endian word sum of `header + decoded payload + trailer` equals `0 mod 2^32`. There is **no cryptographic signature**.

## E-PM2 v1.6 blocks

A firmware file splits into four `OE` blocks and one `OM` tail. Block 0 holds the main program and is the one that EPM2Mod changes, while blocks 1 to 3 hold texts, fonts, and pictures.

| # | Kind | Address | Length | Contents | Same across v1.1–v1.6 | Same as E-PL5 v1.6 |
|---|---|---|---|---|---|---|
| 0 | 0x100 | 0x402C0000 | 14,155,712 | Main code (MN103, uITRON); runtime base `0x7E421020` (verified in `experiments/2026-11-08-disassembly`) | no | no |
| 1 | 0x101 | 0x43C40000 | 22,937,536 | Languages and fonts (UTF-16LE string tables per language) | yes | **yes** |
| 2 | 0x106 | 0x45220000 | 2,490,304 | `ARTFIL`: 6-bit noise texture for Grainy Film art filter | yes | yes |
| 3 | 0x104 | 0x45480000 | 3,669,952 | `FRAME`: 8 JPEG frame overlays per aspect and size | yes | yes |
| tail | `OM` | — | 65,600 | Renesas H8 firmware for the image-stabilizer controller (`BC`) | yes | model ID + checksum differ |

## Useful locations in v1.6

These offsets in the v1.6 blocks mark key strings, tables, and routines used when inspecting or patching the firmware.

- **Block 0 (`0x3250xx`).** `[firmup]` updater strings and `DCOLYMP`. At `0x324d88`, the filename pattern table (`S101????BIN … E101????BIN … E100????BIN …`).
- **Block 0 (`0x2CCEC0` and `0x2CCF00`).** `mov 7200,a3` and `mov 1740,a3` in the movie recording-limit routine (`0x2CCDE8–0x2CCF7C`, verified in code).
- **Block 1 (near `0x379000`).** English menu string table (for example `"Pixel Mapping"` at `0x37928a`).

## Provenance

Use these links to trace where the original firmware files came from and how their contents are documented.

- Download sources and verification: [firmware/README.md](../../firmware/README.md) and [verification.md](../dev/verification.md).
- Block contents and updater checks: [firmware-map.md](firmware-map.md).
- Memory load order: [load-order.md](../dev/load-order.md).
- Building EPM2Mod images: [commands-build.md](../dev/commands-build.md).
