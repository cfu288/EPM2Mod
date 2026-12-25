# Color pipeline of a still picture

The E-PM2 image processor (TruePic VI) has no 3D lookup table (LUT), so a film simulation cannot be a single LUT file. Instead, the camera runs raw sensor data through a fixed chain of eight stages: white balance, color matrix, six-axis hue and saturation, tone curves, look curve, saturation, 12-region adjustment, and JPEG encoding. To fit a new film simulation, debug a color shift, or build a color feature, you need to know what each stage can change, in what order they run, and where their tables live in firmware.

When you load a film simulation from a look pack (`EPM2LOOK.BIN`, the file that carries them), it takes the place of one of Olympus's 12 art filters. The camera's menu entry maps to an art code, a single byte that each stage uses to pick its table. Your film simulation writes values into stages 2 through 6 and disables stage 7. Those values are the art matrix (a second 3×3 color matrix for the chosen art filter), six-axis values, three tone curves, identity look curve, saturation gain, and chroma curves. Because Olympus did not publish this pipeline, the project worked it out by reading firmware and changing one stage at a time on the camera.

For how film simulations are fitted and how close they get, see [film-emulation.md](film-emulation.md). For the binary file that carries the values, see [look-file-format.md](../reference/look-file-format.md). See [film-looks.md](../guide/film-looks.md) for using them on the camera, and [feasibility.md](feasibility.md) for color features on other cameras.

Because these findings come from both live camera tests and reverse engineering, each claim carries an evidence label:

- **[C]** confirmed on the camera.
- **[R]** read from firmware code or tables (not exercised on the camera).
- **[I]** inferred.

Verify any claim without **[C]** before basing a design on it, because earlier experiment notes can be wrong.

## 1. Stages

This section lists the eight stages in processing order, the data each stage reads, and what a film simulation writes into it. The stage order is **[C]** for stages 1 through 6, verified by modifying each stage individually and measuring the resulting JPEGs (`../../experiments/2026-11-09-film-portra/NOTES.md` §27–30 and `../../experiments/2026-11-20-film-camera-round/NOTES.md`).

| # | Stage | Data it uses | What it does to a pixel | What a film simulation writes there |
|---|---|---|---|---|
| 1 | White balance | 3 gains | multiplies raw R, G, B | nothing (the camera's WB setting) |
| 2 | Color matrix × art matrix (0x7E56C603) | 3 × 3 matrix, s16, rows sum to 256 | mixes R, G, and B for an overall color shift and saturation | the film simulation's art matrix (the EXIF ColorMatrix is the product) |
| 3 | Six-axis (0x7E56D1C3) | 6 saturation + 6 hue values (s16) | adjusts saturation and hue per hue direction (red, yellow, green, cyan, blue, and magenta, 60° apart), blending between axes | the film simulation's 12 values |
| 4 | Tone curves (0x7E56B790) | per channel a table of 256 × u16 (8 tables per record) | brightness and contrast per channel, color casts that depend on brightness | the film simulation's three curves |
| 5 | Look curve on luma (brightness, Y) (0x7E56E837) | 256 × u16 | one more brightness curve on luma | the identity table 0x7E75B8F0 |
| 6 | Saturation gain (0x7E56DC71), chroma curves (0x7E5662D9) | a gain pair, plus two curves of points and slopes on Cb and Cr (the blue-difference and red-difference chroma channels) | how strongly color shows, as a function of its strength | the film simulation's gain and two curves (where the chroma curves sit among stages 5 and 6 is [I]) |
| 7 | 12-region hue, saturation and lightness (builder 0x7E56E186) | a table of 3028 bytes (§3) | selective changes to colors that fall in up to 12 regions | **no table**: every film code gets a table with every record off (`stock-films-structure-4`), Olympus filters keep theirs **[C]** |
| 8 | JPEG | camera settings | sharpening, noise reduction, 8-bit Y/Cb/Cr | nothing |

The firmware has two processing chains: pipe A for stills and RAW Data Edit (the camera's own raw developer) **[I]**, and pipe B for live view and standard movie, which skips stage 7 **[R]** (`../../experiments/2026-11-11-caduceus-review/05-imaging-pipeline-and-limits.md` §2 L3). There is no 3D lookup table anywhere in the color uploads **[R]** (L1).

## 2. From a menu entry to the stages

When you pick an ART filter in the camera menu, the firmware translates your choice into an art code and routes each stage to the right tables. This section traces that dispatch path and shows how a film simulation replaces a stock filter.

**Art code [R].** A menu entry maps to a stored Picture Mode value (100 to 120). `art_GetFilterType` (`0x7E71BD94`, jump table `0x7E854A24`) converts that value and its type (I, II, or III) into a single byte, the art code. It stores that byte at `+79` in job parameters, the block of values the firmware hands to every stage for one picture. Each stage dispatches on that byte:

| Stage | Dispatch [R] |
|---|---|
| 2, art matrix | four compares in code (0x7E56C6A5): codes 70, 79 → 0x7E768F46; 102, 103 → 0x7E768F58; otherwise none |
| 3, six-axis | jump table 0x7E78C254, index code − 9 |
| 4, tone curves | hash 0x7E78C154 (32 entries, key = code − 70; key 0 means empty, so code 70 cannot have an entry; codes 71–170 only) → a handler that loads a record of 8 tables per channel. Only two stock handlers give R, G and B different tables (0x7E56B7F8, 0x7E56B82A) |
| 5, look curve | jump table 0x7E78C8E4, index code − 8 |
| 6, saturation; chroma curves | jump tables 0x7E78C514 and 0x7E78AEA4, index code − 69 |
| 7, 12-region | hash 0x7E78C6E4 (key code − 8), else a default by picture mode |

Other routines also switch on the art code:

- Effect filter pixel programs after development (ART task `0x7E729E25`)
- Cross Process scene-adaptive hue routine (`0x7E5460F0`)
- Pale&Light Color white-balance shift

**How a film simulation runs today [R, camera-tested as a whole 2026-11-18, 2026-11-20, 2026-11-21].** `stock-films-structure-4` (`gen/stock-films/structure.py`) assigns each ART entry a dedicated film code. When a look pack lists an entry, the loader switches its routing words and writes its tables into a RAM block at `0x7E4D1000 + 0x3200 × entry`. That RAM block holds tone tables for stills and live view, plus saturation, six-axis, chroma, and matrix data. Any entry left out of the look pack restores its stock routing words.

| Entry | Stored value | Film code | Kind |
|---|---|---|---|
| Pop Art | 100 | 79 | in place (the stock code's words are switched) |
| Soft Focus | 101 | 75 | routed (the value's routing words point at a film code) |
| Pale&Light Color | 102 | 71 | in place |
| Light Tone | 103 | 72 | in place |
| Grainy Film | 104 → 111 | 94 | hidden value |
| Pin Hole | 105 | 92 | routed |
| Diorama | 106 | 125 | routed |
| Cross Process | 107 | 85 | in place |
| Gentle Sepia | 108 → 112 | 98 | hidden value |
| Dramatic Tone | 109 → 114 | 144 | hidden value |
| Key Line | 119 → 115 | 156 | hidden value |
| Watercolor | 120 → 118 | 159 | hidden value |

Each film code has dedicated stubs:

- A tone stub with three separate channel records for R, G, and B.
- Saturation, six-axis, and chroma stubs pointing to the RAM block.
- A matrix chain and the identity look curve through stub `LKID` (before `films-look-exif` on 2026-11-20, film simulations inherited the Cross Process I S-curve).
- A 12-region table with every record disabled (before `films-twelve-off` on 2026-11-21, they inherited Natural's table A).

For design details, see `../../experiments/2026-11-18-stock-filters/design.md`. The generator uses `0x7E4D1000` with `0x3200` per entry, superseding the older `0x7E4D8000` / `0x2000` address in the design note.

**Facts a fit relies on [C].**

- The camera rounds the product of its color matrix and art matrix deterministically and writes it to the JPEG EXIF `ColorMatrix`. The fitter predicts this value exactly to verify each build.
- The base tone table compresses highlights and is not neutral, so each film simulation's curves compensate for it.
- The 5300 K preset and Auto WB share the same color matrix, and only the WB gains differ (read from EXIF on 2026-11-20).

## 3. The 12-region stage

Stage 7 is a hardware 12-region hue, saturation, and lightness (HSL) stage that only runs on still pictures. This section covers how the firmware picks its tables, how the 3,028-byte table is laid out, and why film simulations currently turn it off.

**What it does.** For pixels whose color falls inside one of up to 12 regions, the processor shifts hue and changes saturation and lightness. The CPU only uploads the table **[R]**.

**Table selection [R].** Table A is at `0x7E76C3C8` (sRGB) and Table B is at `0x7E76CF9C` (Adobe RGB). Selector `0x7E56E661` looks up the art code (`job+79`) in hash table `0x7E78C6E4` (64 slots with linear probing and `key = art code − 8`). If no entry matches, it falls back to a Picture Mode default (`0x7E56A8B7`).

- Natural, i-Enhance, Custom, Monotone, Vivid, and Portrait use Table A.
- Gentle Sepia, Key Line, Cross Process II, and Watercolor have their own tables.
- Dramatic Tone uses a separate path.
- Since `films-twelve-off`, every film code uses `OFFDESC` (enable mask `0`) so no region acts, while stock art filters keep their original tables.
- Table B serves Adobe RGB, so film simulations never use it because ART mode locks color space to sRGB (manual p. 66).
- A second builder (`0x7E55E2CE`) prebuilds a fixed list of tables at start-up, and its consumers are not traced.

**Binary layout [R].** A descriptor holds `{table, 12 ISO-weight pointers}` (52 bytes), where each ISO weight (a factor per ISO step) is flat `256` so record values pass unchanged. The table is 3,028 bytes:

1. Twelve records of 28 bytes each.
2. Seven 16-point curves per record (`point = level << 8 | signed slope`) stored as two groups of five arrays (records 0–5 and 6–11).
3. A 12-bit enable mask at offset `+3024`.

Builder `0x7E56E186` writes six words per record to the engine and passes ten curve pointers:

| Bytes | Field | Meaning |
|---|---|---|
| 0–1, 2–3 | hue start, hue width | an arc of the color wheel: hue = atan2(Cr, Cb), 32768 = 360° [C] |
| 4–5, 6–7 | chroma start, width | how saturated a pixel must be: about 6 units per 8-bit Cb/Cr radius [C, one hue off] |
| 8–9, 10–11 | luma start, width | how bright a pixel must be: 4.05 × 8-bit Y [C] |
| 12–13 | hue shift | 32768 = 360° within about 3° up to ±30° [C]; larger shifts fall short |
| 14–15 | saturation change | added to the chroma radius, about 0.24 codes per unit on the probe's tables [C] |
| 16–17 | lightness change | added to Y, about 0.24 codes per unit (L / 4) on the probe's tables [C] |
| 18–19, 26–27 | none | never read by the builder [R] |
| 20–25 | multiplier and shift of the hue, chroma and luma windows | width × multiplier >> shift = 256 in every stock record [R] |

Curve roles **[I]** from stock tables: `c5` is luma, `c0` and `c3` weight saturation along hue and chroma, `c2` weights lightness along chroma, and `c4` weights hue shift along chroma. `c1` and `c6` weight lightness and hue shift along hue (which is which is unknown).

**Per-pixel behavior** (camera probe, `../../experiments/2026-11-20-twelve-region/NOTES.md` §8). The stage runs in Y/Cb/Cr after the tone curves and before the look curve **[C]** (order relative to saturation gain is unresolved). Hue is the angle of `(Cb, Cr)`, chroma is its radius, and luma is `Y` **[C]**. Window edges are hard **[C]** and curves weight the effect inside each window **[I]**. Overlapping records add **[C]** and records disabled in the mask have no effect **[C]**. Saturation adds to chroma radius and lightness adds to `Y` **[C]** (real tables fit smaller constants, which remains open).

**Natural's Table A [R]** (mask `0x38F`, records 0–3 and 7–9 enabled). Color names assume `hue = atan2(Cr, Cb)` (record 2 centers on 289.5°, pure cyan is 288.7°) **[I]**:

| Record | Hue arc | Color | Chroma | Luma | Hue | Sat | Light |
|---|---|---|---|---|---|---|---|
| 0 | 133–193° | yellow, orange | 5–629 | 67–643 | +15° | +140 | +32 |
| 1 | 340–44° | blue-violet | 5–741 | all | +5° | −16 | 0 |
| 2 | 270–310° | cyan | 5–417 | 4–768 | −5° | +72 | −64 |
| 3 | 77–117° | red, darker | 5–693 | 4–456 | −5° | 0 | −10 |
| 7 | 281–307° | strong cyan, bright (sky) | 181–949 | 512–1024 | +9° | −128 | 0 |
| 8 | 151–195° | yellow, bright | 102–646 | 744–1020 | −8° | +80 | +64 |
| 9 | 147–216° | pale yellow-green | 5–101 | 83–1106 | +18° | −8 | 0 |

Before `films-twelve-off`, every film simulation inherited these shifts: warmer yellows, darker cyans, and paler bright skies. On the camera, Table A cost 0.07–0.10 ΔE on natural colors (`../../experiments/2026-11-20-model-calibration/NOTES.md` §6), where ΔE is a measured color difference and about 1 is the smallest difference visible side by side.

**Six-axis and 12-region compared**

| | Six-axis (stage 3) | 12-region (stage 7) |
|---|---|---|
| Space | before the tone curves | Y/Cb/Cr after them [I] |
| Regions | 6 fixed axes, 60° apart | 12, each with its own arc |
| Selects by | hue | hue, chroma and luma |
| Changes | hue, saturation | hue, saturation, lightness |
| Live view, movie | yes | no (pipe B) [R] |

A film's signature often requires selective shifts that six fixed axes cannot express, such as Velvia darkening blue skies or Kodachrome darkening reds. Most of the remaining ColorChecker error (1.3–2.5 ΔE) sits in these colors. Three fitted per-film tables tested on the camera improved ColorChecker scores by only about 0.1 ΔE. Because current rules explain only part of a real table (1.8 of a 2.7-code change left over on Natural), per-film 12-region tables wait for a better model (`../../experiments/2026-11-20-model-calibration/NOTES.md` §6).

## 4. Limits that no table changes

Even with full control of the pipeline tables, hardware quantization and gamut clipping bound how closely a JPEG can match a target look. Keep these limits in mind before trying to tune away remaining error:

- Natural colors have a floor of about 0.8 ΔE caused by 8-bit JPEG quantization and camera rounding **[C]**.
- Out-of-gamut colors (where a channel goes negative after the color matrix) are darkened by the tone curves and clipped in chroma, leaving 11–17 ΔE error for every film simulation and 14–22 ΔE for stock Natural **[C]**.
- Live view and movies run stages 1 through 6 only.
