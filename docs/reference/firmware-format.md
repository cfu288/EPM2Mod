# E-PM2 firmware format

Each E-PM2 firmware file is named `OLY_E_101_<ver>_0000_0000.BIN` (43,319,360 bytes). It contains four `OE` blocks followed by an opaque `OM` tail.

## OE block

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

- **Scrambling.** Each 16-byte payload group is permuted using `LANES = (1,3,0,2,6,4,7,5,11,10,9,8,13,14,12,15)` (decoded byte `o` comes from encoded byte `LANES[o]`) and XORed with `0xFF`.
- **Checksum.** The 32-bit little-endian word sum of `header + decoded payload + trailer` equals `0 mod 2^32`. There is **no cryptographic signature**.

## E-PM2 v1.6 blocks

| # | Kind | Address | Length | Contents | Same across v1.1–v1.6 | Same as E-PL5 v1.6 |
|---|---|---|---|---|---|---|
| 0 | 0x100 | 0x402C0000 | 14,155,712 | Main code (MN103, uITRON); runtime base `0x7E421020` (verified in `experiments/2026-11-08-disassembly`) | no | no |
| 1 | 0x101 | 0x43C40000 | 22,937,536 | Languages and fonts (UTF-16LE string tables per language) | yes | **yes** |
| 2 | 0x106 | 0x45220000 | 2,490,304 | `ARTFIL`: 6-bit noise texture for Grainy Film art filter | yes | yes |
| 3 | 0x104 | 0x45480000 | 3,669,952 | `FRAME`: 8 JPEG frame overlays per aspect and size | yes | yes |
| tail | `OM` | — | 65,600 | Renesas H8 firmware for the image-stabilizer controller (`BC`) | yes | model ID + checksum differ |

## Useful locations in v1.6

- **Block 0 (`0x3250xx`).** `[firmup]` updater strings and `DCOLYMP`. At `0x324d88`, the filename pattern table (`S101????BIN … E101????BIN … E100????BIN …`).
- **Block 0 (`0x2CCEC0` and `0x2CCF00`).** `mov 7200,a3` and `mov 1740,a3` in the movie recording-limit routine (`0x2CCDE8–0x2CCF7C`, verified in code).
- **Block 1 (near `0x379000`).** English menu string table (for example `"Pixel Mapping"` at `0x37928a`).

## Provenance

For download sources and verification, see [firmware/README.md](../../firmware/README.md) and [verification.md](../dev/verification.md). For block contents and updater checks, see [firmware-map.md](firmware-map.md).
