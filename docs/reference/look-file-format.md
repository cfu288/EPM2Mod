# Look pack format EPM2LOOK.BIN version 1

A **look pack** (`EPM2LOOK.BIN`) is a binary file on the SD card root that holds up to 12 film simulations, one for each entry in the camera's ART menu. When you run **Load Looks**, the firmware reads the file, validates it, and copies it into persistent settings memory. The loaded simulations stay across restarts without the card until you load another file.

Film simulations travel on the card rather than in the firmware, so you can change them without flashing the camera. Because the camera has little room for them and no 3D lookup table (LUT), each record packs the values of the camera's own color controls (matrix, saturation, hue, and curves) instead of a LUT. The camera checks the file before it stores anything, and rejects the whole file if a check fails.

To create a look pack without writing code, use the website, follow [the film-looks guide](../guide/film-looks.md), or run `uv run epm2mod films set -o EPM2LOOK.BIN --film ARTn=FILM`. To inspect an existing file, run `uv run epm2mod inspect FILE`. See [cli.md](cli.md) for all flags, [colour-pipeline.md](../dev/colour-pipeline.md) for what each value does to a picture, and [film-emulation.md](../dev/film-emulation.md) for how the values are found.

The Python implementation lives in `cli/src/epm2mod/looks/` (`lookfile.py`, `records.py`, and `lookpack.py`). Design notes are in `experiments/2026-11-17-card-looks/design.md` §5.

## Binary layout

Use this layout to read or write `EPM2LOOK.BIN` in your own program. Every integer is little-endian (least-significant byte first), every offset is in bytes, and reserved bytes must be `0`.

The 32-byte header identifies the file, declares the record count and size, and stores a CRC-32 checksum (a 32-bit error-detecting code) over the payload:

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | Magic `EPLK` |
| 4 | 1 | Format version (`1`) |
| 5 | 1 | Number of records (`0` to `12`) |
| 6 | 2 | Record size (`1708`) |
| 8 | 4 | File length (`32 + count * 1708`) |
| 12 | 4 | CRC-32 of bytes 16 to EOF (`zlib.crc32`) |
| 16 | 2 | Camera model (`0x0101` for E-PM2) |
| 18 | 2 | Firmware version (`0x0160` for v1.6) |
| 20 | 12 | Reserved |

Each record is 1,708 bytes and holds one film simulation in one slot. Records can appear in any order, and each starts with these common fields:

| Offset | Size | Field |
|---|---|---|
| 0 | 1 | Slot index (`0` to `11`) |
| 1 | 1 | Kind (`1` color, `2` legacy black-and-white) |
| 2 | 2 | Reserved |
| 4 | 16 | Menu name (ASCII, null-padded) |
| 46 | 18 | Art matrix (`9 × s16`, row-major; each row sums to `256`) |

Kind 1 is the color record format used for all current color and black-and-white film simulations:

| Offset | Size | Field |
|---|---|---|
| 20 | 2 | Saturation gain (`u16`) |
| 22 | 12 | Six-axis saturation (`6 × s16`) |
| 34 | 12 | Six-axis hue (`6 × s16`) |
| 64 | 97 | Chroma curves (`u8`: Cb `x[16]`, `y[16]`, `slope[17]`, then Cr `x[16]`, `y[16]`, `slope[16]`) |
| 161 | 1 | Natural's color table: `1` keeps the 12-region color table of Natural on in photos, `0` turns it off. Firmware without `natural-regions` ignores this byte: off |
| 162 | 1 | Revision of the film simulation: `1` to `255`, or `0` for none. The camera ignores this byte |
| 163 | 1 | Reserved |
| 164 | 3 × 514 | Red, green, and blue tone curves |
| 1706 | 2 | Reserved |

Each tone curve encodes 1,024 non-decreasing points in `0..1023` as an initial `u16` followed by 1,023 4-bit deltas (`0..15`, low nibble first with final nibble `0`). The camera derives each slot's tone tables by sampling the curve at the stock default table entries.

Kind 2 is the legacy black-and-white format, used only on build `card-looks` slot 4:

| Offset | Size | Field |
|---|---|---|
| 20 | 144 | Reserved |
| 164 | 512 | Still grain table (`256 × u16`, `0..1023`, non-decreasing) |
| 676 | 512 | Live-view and movie table (`256 × u16`, `0..1023`, non-decreasing) |
| 1188 | 520 | Reserved |

## Revisions and firmware versions

A film simulation can get a better fit after its first release. The revision number says which fit a record holds. `epm2mod inspect` prints it, and the website and the installer do not show it. A film simulation from your own LUT has revision `0`, and so does every record of a tool that is older than this field.

A **look level** says which bytes of a record a firmware uses. A record needs level 2 when byte 161 is `1`, and level 1 otherwise. The tools take the final releases from their Git tags, and the level of each one from the specs of its pinned build:

| Look level | What the firmware uses | Firmware |
|---|---|---|
| 1 | Everything except byte 161 | 2026.11.30, 2026.12.11, and 2026.12.29 |
| 2 | Byte 161 too | Builds with `natural-regions` |

For each film simulation, the tools write the newest revision whose level the camera's firmware has. If there is none, they do not offer the film simulation for that firmware.

When you add a field to the format, decide whether the format version must go up:

- **Keep format version 1** if older firmware can ignore the field and the only effect is slightly different colors. Use a reserved byte, let `0` mean the old behavior, and add a look level.
- **Raise the format version** if older firmware would do anything else with the file. Older firmware then rejects the file, shows **Bad file**, and keeps the film simulations that it has.

## Slots

Slots `0` to `11` map to the 12 entries of the camera's ART menu (ART 1 to ART 12). In all current builds, every slot accepts a kind-1 record, and black-and-white film simulations use saturation gain `0`. Any slot omitted from the file reverts to its stock Olympus art filter.

| Slot | Menu entry | Default in `data/films/card-looks.json` |
|---|---|---|
| 0 | Pop Art | Portra 400 |
| 1 | Soft Focus | Gold 200 |
| 2 | Pale&Light Color | Superia 400 |
| 3 | Light Tone | Superia Reala |
| 4 | Grainy Film | Natura 1600 |
| 5 | Pin Hole | Kodachrome |
| 6 | Diorama | Ektachrome |
| 7 | Cross Process | Velvia 50 |
| 8 | Gentle Sepia | Vis 500T |
| 9 | Dramatic Tone | FP-100C |
| 10 | Key Line | Tri-X |
| 11 | Watercolor | Double-X (`data/films/fits/doublex3.npz`) |

## Validation

Both the camera firmware and the `epm2mod` tool validate look packs before using them. If any camera check fails, the camera rejects the entire file and changes nothing.

Camera checks verify the file structure and integrity:

- Magic `EPLK` and format version `1`
- Record size `1708` and count `0..12`
- Exact file length
- CRC-32 checksum
- Model and firmware IDs
- Unique slots `0..11` and slot kind

The camera does not reject curve values above `1023`. It clamps them to `1023`.

Tool checks catch invalid parameters before you copy the file to a card:

- Printable ASCII name
- In-range gain and six-axis values
- Matrix row sums within `256 ± 8`
- Non-decreasing chroma `x` values
- Curve deltas in `0..15`

## JavaScript CRC-32 reference

Use this reference function to compute the header checksum and check your own writer in JavaScript or a web tool. It matches `zlib.crc32` over bytes 16 to EOF:

```js
function crc32(bytes) {
  let crc = ~0;
  for (const b of bytes) {
    crc ^= b;
    for (let k = 0; k < 8; k++) crc = (crc >>> 1) ^ (0xEDB88320 & -(crc & 1));
  }
  return ~crc >>> 0;
}
```

## Test vector

Use this test vector to check that your writer produces the exact header bytes and checksum expected by the camera. Running `uv run epm2mod look pack data/films/card-looks.json -o FILE` writes 20,528 bytes with sha256 `d566f667f563bf7f5f201f9603d50b7f3536d0886482b2561b311955c0e82598`.

First 32 bytes:

```text
00000000: 45 50 4c 4b 01 0c ac 06 30 50 00 00 a5 e2 95 74
00000010: 01 01 60 01 00 00 00 00 00 00 00 00 00 00 00 00
```

`cli/tests/component/test_lookfile.py` verifies this vector and all validation rules.
