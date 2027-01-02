# Color pipeline of a still picture

When you take a photo with the Olympus PEN E-PM2, the camera turns the raw sensor data into a JPEG in eight steps. This page calls them stages: white balance, color matrix, six-axis hue and saturation, tone curves, look curve, saturation, 12-region adjustment, and JPEG encoding. A film simulation is a set of numbers for some of these stages.

A photo editor can apply a whole look with one 3D lookup table (LUT), a table that gives an output color for each input color. The camera's firmware never sends one to its image processor, TruePic VI, so a film simulation cannot be a single LUT file. This page is for people who fit a new film simulation, debug a color shift, or build a color feature. It says what each stage can change, in what order the stages run, and where their tables are in the firmware.

EPM2Mod, an unofficial firmware for this camera, loads film simulations from the memory card. The file that carries them is called a look pack (`EPM2LOOK.BIN`). Each film simulation takes the place of one of Olympus's 12 art filters in the camera's menu. It sets stages 2 through 6 and turns off stage 7. It contains:

- **Art matrix**: a second 3 × 3 color matrix, which the camera combines with its own.
- **Six-axis values**: hue and saturation changes for six color directions.
- **Three tone curves**: brightness and contrast, separately for red, green, and blue.
- **Saturation gain and chroma curves**: how colorful the picture is.

For the look curve in stage 5, every film simulation uses the firmware's identity table, which leaves brightness almost unchanged.

Olympus did not publish this pipeline. The project worked it out by reading the firmware and by changing one stage at a time on the camera. Unless the text says otherwise, a fact on this page was read from the firmware's code and tables, or from the code of EPM2Mod. Two kinds of facts are marked:

- **Confirmed on the camera**: a photo from the camera shows it.
- **Inferred**: a conclusion that no firmware code and no photo proves. Check it before you base a design on it.

Related pages:

- [film-looks.md](../guide/film-looks.md): use film simulations on the camera.
- [film-emulation.md](film-emulation.md): how film simulations are fitted and how close they get.
- [look-file-format.md](../reference/look-file-format.md): the binary file that carries the values.
- [feasibility.md](feasibility.md): color features on other cameras.

## 1. Stages

The camera first corrects the raw colors for the light (stage 1). It then mixes red, green, and blue, and adjusts six color directions (stages 2 and 3). Tone curves set brightness and contrast (stage 4). Stage 7 can then change only selected colors, such as a bright blue sky. The camera handles brightness and color separately: one more curve for brightness (stage 5), and the saturation controls for color (stage 6). Stage 8 writes the JPEG.

<img src="../images/pipeline-order.png" width="440" alt="The stages from the raw sensor data to the JPEG. Stage 1, white balance, corrects for the light. Stage 2, the color matrix and art matrix, mixes red, green, and blue. Stage 3, six-axis, adjusts six color directions. Stage 4, the tone curves, sets brightness and contrast. Stage 7, 12-region, changes selected colors only. Then stage 5, the look curve, adjusts brightness, side by side with stage 6, saturation, which sets color strength. That stage 7 comes before stage 6 is assumed. Stage 8 sharpens, reduces noise, and saves the JPEG. A film simulation supplies the values of stages 2 to 6 and switches off stage 7. Camera settings apply to stages 1 and 8.">

| Stage | What it does to the photo | Does a film simulation change it? |
|---|---|---|
| 1. White balance | Multiplies raw red (R), green (G), and blue (B), each by its own number | No. The camera's white balance setting applies. |
| 2. Color matrix × art matrix | Mixes R, G, and B for an overall color shift and saturation | Yes. It sets the art matrix. |
| 3. Six-axis | Adjusts saturation and hue in six color directions (red, yellow, green, cyan, blue, and magenta, 60° apart), and blends between them | Yes. It sets 12 values: 6 for saturation and 6 for hue. |
| 4. Tone curves | Sets brightness and contrast for each channel. Different curves for R, G, and B give a color cast that depends on brightness. | Yes. It sets three curves. |
| 5. Look curve | Applies one more curve to luma (Y), the brightness of a pixel | Yes. It selects the identity table, which leaves luma almost unchanged. |
| 6. Saturation gain and chroma curves | Sets how colorful the picture is. The gain multiplies all colors by the same amount. The curves can treat pale and strong colors differently. | Yes. It sets the gain and two curves. |
| 7. 12-region hue, saturation, and lightness | Changes only the colors that fall in up to 12 regions ([section 3](#3-the-12-region-stage)) | It turns the stage off. With `natural-regions`, a film simulation can keep Natural's table instead. Olympus's art filters keep theirs. |
| 8. JPEG | Applies sharpening and noise reduction, and saves 8-bit Y/Cb/Cr | No. The camera's settings apply. |

Cb and Cr are the two color channels (chroma): the blue difference and the red difference. Together with Y, they describe a color as brightness plus color.

**The numbers are names, not the exact order.** Stages 1 through 6 run in the order of their numbers. Stage 7 runs after the tone curves and before the look curve (confirmed on the camera). Whether it runs before or after the saturation gain is unresolved. Both can be true, because stages 5 and 6 work side by side in our [camera model](lut-fitter.md#4-model-the-cameras-color-pipeline): stage 5 changes only Y, and stage 6 changes only Cb and Cr.

### Firmware details and evidence

The order of stages 1 through 6 is confirmed on the camera: a model that runs them in this order predicts the ordinary colors of its JPEGs to 0.7–1.05 ΔE ([film-portra notes](../../experiments/2026-11-09-film-portra/NOTES.md), section 45.1). ΔE is a measured color difference, and about 1 is the smallest difference visible side by side. For the position of stage 7, see [section 3](#3-the-12-region-stage). Where sharpening and noise reduction run within stage 8 is unknown: no note measures it.

Each address in the second column is the firmware function that selects or builds the stage's data. In the data types, `s16` is a signed 16-bit integer and `u16` is an unsigned 16-bit integer.

| # | Function | Data the stage uses | What a film simulation writes |
|---|---|---|---|
| 1 | | 3 gains (multipliers), one per channel | nothing |
| 2 | 0x7E56C603 | 3 × 3 matrix, `s16`, rows sum to 256 (256 stands for 1.0) | the art matrix. The `ColorMatrix` in the JPEG's EXIF data is the product of the camera's matrix and the art matrix. |
| 3 | 0x7E56D1C3 | 6 saturation and 6 hue values, `s16` | the 12 values |
| 4 | 0x7E56B790 | per channel, a table of 256 × `u16` (8 tables per record) | the three curves |
| 5 | 0x7E56E837 | 256 × `u16` | the address of the identity table, 0x7E75B8F0 |
| 6 | 0x7E56DC71 (gain), 0x7E5662D9 (chroma curves) | a pair of gains, one for Cb and one for Cr, and two curves of points and slopes, one for Cb and one for Cr | the gain and the two curves |
| 7 | 0x7E56E186 (builder) | a table of 3,028 bytes ([section 3](#3-the-12-region-stage)) | a table with every record off (`stock-films-structure-4`), confirmed on the camera |
| 8 | | camera settings | nothing |

- **Stage 4, 8 tables per record.** A record is the list of tables for one channel: 4 variants, with 2 tables each. A mode byte selects the variant, and a flag selects the table. What the four variants are for is not traced. A film simulation has one curve per channel, and the loader writes it in all 8 places ([film-portra notes](../../experiments/2026-11-09-film-portra/NOTES.md), sections 14.1 and 16.4; [structure.py](../../gen/stock-films/structure.py)).
- **Stage 5, identity table.** The table is not an exact identity. Above luma 208 of 255, it darkens highlights a little, by at most 28 steps on the table's scale of 1,023 ([film-portra notes](../../experiments/2026-11-09-film-portra/NOTES.md), section 25.3).
- **Stage 6, chroma curves.** A curve gives a new Cb or Cr value for each old one. Points say where a segment starts, and slopes say how steep it is. Where the chroma curves sit among stages 5 and 6 is inferred.
- **Stage 7, `stock-films-structure-4`.** This is the name of the firmware patch that gives the art filters room for film simulations. [Section 2](#2-from-a-menu-entry-to-the-stages) describes it.

The firmware has two processing chains, called pipes. Pipe A makes stills and runs RAW Data Edit, which develops raw files in the camera. Pipe B makes live view and standard movies, and skips stage 7. The firmware never sends a 3D lookup table to the image processor with its color tables. Both facts are limits L3 and L1 in the [review of the imaging pipeline](../../experiments/2026-11-11-caduceus-review/05-imaging-pipeline-and-limits.md#2-real-limits), section 2.

## 2. From a menu entry to the stages

When you choose an ART filter in the menu, the camera turns your choice into a single byte, the art code. Each stage looks up the art code to find its own table. A film simulation uses this path: the menu entry leads to one art code, its film code, and the tables for that code belong to the film simulation.

This happens when the camera loads the look pack. For each menu entry in the look pack, the loader (the part of EPM2Mod that reads the look pack) does two things:

1. It writes the film simulation's tables to the camera's memory (RAM).
2. It switches the entry's routing words. These are the numbers in the lookup tables of the firmware that lead from the menu entry to its stage tables.

An entry that the look pack leaves out gets its stock routing words back, so it is Olympus's filter again.

The camera saves a number for each entry, the stored value. The entries need three kinds of switch:

- **In place**, for filters that change only color: the entry keeps its stored value and has a stock art code as its film code. The loader switches the words of that code.
- **Routed**, for three filters that add an effect: the entry keeps its stored value. The loader points the value's routing words at a film code.
- **Hidden value**, for filters whose stored value the firmware itself tests: the camera stores another number for the entry, one that no stock menu entry uses. The arrow in the table shows the change. The menu entry stays in its place.

| Entry | Stored value | Film code | Kind |
|---|---|---|---|
| Pop Art | 100 | 79 | in place |
| Soft Focus | 101 | 75 | routed |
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

### Facts a fit relies on

These facts are confirmed on the camera:

- The camera rounds the product of its color matrix and the art matrix the same way every time, and writes it to the JPEG EXIF `ColorMatrix`. The [fitter](lut-fitter.md), the program that finds a film simulation's numbers, predicts this value exactly, which verifies each build.
- The base tone table, the stage 4 table that Natural uses, compresses highlights and is not neutral. A film simulation's tables are its curves applied to this base table, so the curves compensate for it.
- The color matrix depends on the white balance, not on the picture mode or the art filter. For our synthetic test RAW, the 5300 K preset and Auto WB gave the same matrix, and only the gains differed (EXIF, 2026-11-20). Under lamp light, Auto WB gave another matrix ([film-portra notes](../../experiments/2026-11-09-film-portra/NOTES.md), sections 10.2 and 17.1).

### How the firmware finds each table

**Art code.** The camera stores an ART menu entry as a Picture Mode value from 100 to 120. The function `art_GetFilterType` (0x7E71BD94, jump table 0x7E854A24) turns that value and the filter type (I, II, or III, from the camera's Filter Type setting) into the art code. The firmware keeps the art code at byte 79 of the job parameters, the block of values that it hands to every stage for one picture. The notes write this position as `job+79`.

| Stage | How it finds its table from the art code |
|---|---|
| 2, art matrix | Four comparisons in code (0x7E56C6A5). Codes 70 and 79 use the matrix at 0x7E768F46, and codes 102 and 103 use the one at 0x7E768F58. Other codes have no art matrix, so the camera's own matrix applies alone. |
| 3, six-axis | Jump table 0x7E78C254, index code − 9 |
| 4, tone curves | Hash table 0x7E78C154 (32 entries, key = code − 70, codes 71–170 only). Key 0 means empty, so code 70 cannot have an entry. The entry leads to a handler that loads a record of 8 tables per channel. Only two stock handlers give R, G, and B different tables (0x7E56B7F8 and 0x7E56B82A). |
| 5, look curve | Jump table 0x7E78C8E4, index code − 8 |
| 6, saturation gain and chroma curves | Jump tables 0x7E78C514 (gain) and 0x7E78AEA4 (chroma curves), index code − 69 |
| 7, 12-region | Hash table 0x7E78C6E4 (key = code − 8), or a default by picture mode |

Other routines also use the art code:

- The effect filters' pixel programs, which run after development (ART task 0x7E729E25)
- Cross Process's hue routine, which adapts to the scene (0x7E5460F0)
- The white balance shift of Pale&Light Color and Pin Hole

While an entry has a film simulation, the loader switches off the last two.

### What each film code has

The patch `stock-films-structure-4` ([structure.py](../../gen/stock-films/structure.py)) gives each ART entry its own film code. The patch as a whole was tested on the camera on 2026-11-18, 2026-11-20, and 2026-11-21. The film simulation's tables are in a RAM block at `0x7E4D1000 + 0x3200 × entry`: tone tables for stills and live view, plus saturation, six-axis, chroma, and matrix data.

A stub is a short piece of code that hands a stage the address of its table. Each film code has:

- A tone stub with three separate records, for R, G, and B.
- Saturation, six-axis, and chroma stubs that point to the RAM block.
- A matrix chain, the code that selects the art matrix in RAM.
- The stub `LKID`, which selects the identity look curve. Builds before `films-look-exif` (2026-11-20) used the S-curve of Cross Process I instead.
- A 12-region table with every record off. Builds before `films-twelve-off` (2026-11-21) used Natural's table A instead.

For the reasons behind this design, see the [design note](../../experiments/2026-11-18-stock-filters/design.md). The note gives an older RAM address, 0x7E4D8000 with 0x2000 per entry. The generator, `structure.py`, uses 0x7E4D1000 with 0x3200 per entry.

## 3. The 12-region stage

Stage 7 changes some colors and leaves the others alone. For example, it can make a bright blue sky paler without touching a dark blue jacket. It has up to 12 regions. Each region selects pixels by hue, by how colorful they are (chroma), and by brightness (luma). For the pixels inside, it shifts the hue and changes saturation and lightness. The stage runs only on still pictures, in the image processor's hardware.

**Film simulations turn this stage off.** Olympus's firmware has no settings of this stage for the film codes, so they would get those of the Natural picture mode. These change the film simulation's colors: warmer yellows, darker cyans, and paler bright skies. On the camera, they cost 0.07–0.10 ΔE on natural colors ([model calibration](../../experiments/2026-11-20-model-calibration/NOTES.md), section 6).

A film simulation could also have a 12-region table of its own. The look of a film often needs changes that the six fixed axes of stage 3 cannot make, such as Velvia darkening blue skies or Kodachrome darkening reds. Most of the remaining error on the ColorChecker test chart (1.3–2.5 ΔE) is in these colors. But three fitted tables that we tested on the camera improved the ColorChecker by only about 0.1 ΔE. Our formulas for the stage explain only part of a real table. For Natural, they miss 1.8 codes of a 2.7-code change. A code here is one step of an 8-bit value, 0–255. Per-film tables must wait for a better model ([model calibration](../../experiments/2026-11-20-model-calibration/NOTES.md), section 6).

### Six-axis and 12-region compared

| | Six-axis (stage 3) | 12-region (stage 7) |
|---|---|---|
| Space | before the tone curves | Y/Cb/Cr after them |
| Regions | 6 fixed axes, 60° apart | 12, each with its own arc |
| Selects by | hue | hue, chroma, and luma |
| Changes | hue, saturation | hue, saturation, lightness |
| Live view, movie | yes | no (pipe B) |

The color wheels show the difference. Each arc on the right is the hue range of one record in the [example](#example-naturals-table).

<img src="../images/pipeline-wheel.png" width="560" alt="Two color wheels. On the left, stage 3: six fixed directions, marked with dots on the ring, are red, yellow, green, cyan, blue, and magenta. On the right, stage 7: up to 12 ranges, placed anywhere. Seven arcs of different widths show the ranges that Olympus's Natural picture mode uses: three overlap at yellow, two overlap at cyan, one is at red, and one is at blue-violet.">

### Example: Natural's table

Olympus's table for Natural (table A) uses seven of the 12 regions. Each row is one region, called a record:

| Record | Hue arc | Color | Chroma | Luma | Hue | Sat | Light |
|---|---|---|---|---|---|---|---|
| 0 | 133–193° | yellow, orange | 5–629 | 67–643 | +15° | +140 | +32 |
| 1 | 340–44° | blue-violet | 5–741 | all | +5° | −16 | 0 |
| 2 | 270–310° | cyan | 5–417 | 4–768 | −5° | +72 | −64 |
| 3 | 77–117° | red, darker | 5–693 | 4–456 | −5° | 0 | −10 |
| 7 | 281–307° | strong cyan, bright (sky) | 181–949 | 512–1024 | +9° | −128 | 0 |
| 8 | 151–195° | yellow, bright | 102–646 | 744–1020 | −8° | +80 | +64 |
| 9 | 147–216° | pale yellow-green | 5–101 | 83–1106 | +18° | −8 | 0 |

The first five columns say which pixels the record selects, and the last three say what it changes. Hue is the angle on the color wheel, `atan2(Cr, Cb)`. The color names assume this formula: record 2 centers on 289.5°, and pure cyan is 288.7°. The names are inferred. Chroma, luma, saturation, and lightness are in the units of the table, which [Table layout](#table-layout) explains. The enable mask, which says which records are on, is `0x38F`: records 0–3 and 7–9.

### What the camera does with each pixel

A camera probe (a test build with special tables) measured these rules in RAW Data Edit ([12-region notes](../../experiments/2026-11-20-twelve-region/NOTES.md), section 8). They are confirmed on the camera, except where a rule says it is inferred:

- **Position.** The stage runs in Y/Cb/Cr after the tone curves and before the look curve. Its order relative to the saturation gain is unresolved.
- **Selection.** Hue is the angle of (Cb, Cr), chroma is its radius, and luma is Y. The edges of a region are hard: a pixel is inside or outside. Curves weight the effect inside each region (inferred).
- **Change.** Saturation adds to the chroma radius, and lightness adds to Y. Real tables fit smaller constants than the probe's tables, and the reason is open.
- **Several records.** Where records overlap, their changes add. A record that is off in the enable mask has no effect.

### How the firmware selects a table

The CPU only uploads the table; the image processor does the work. Table A is at 0x7E76C3C8 (for sRGB) and table B is at 0x7E76CF9C (for Adobe RGB). The selector 0x7E56E661 looks up the art code (`job+79`) in the hash table 0x7E78C6E4 (64 slots, linear probing, key = art code − 8). If no entry matches, it uses a default by Picture Mode (0x7E56A8B7):

- Natural, i-Enhance, Custom, Monotone, Vivid, and Portrait use table A.
- Gentle Sepia, Key Line, Cross Process II, and Watercolor have their own tables.
- Dramatic Tone uses a separate path.
- Every film code uses `OFFDESC`, a descriptor whose table has the enable mask 0, so no region acts. This has been true since the `films-twelve-off` build. Stock art filters keep their original tables. The spec `natural-regions` chooses table A instead when byte 161 of the film simulation's record is not 0.
- Film simulations never use table B, because ART mode locks the color space to sRGB (manual p. 66).
- A second builder (0x7E55E2CE) prepares a fixed list of tables at startup. What uses them is not traced.

### Table layout

The firmware reaches a table through a descriptor of 52 bytes: `{table, 12 ISO-weight pointers}`. An ISO weight is a factor per ISO step. All of them are 256, so the values in the records pass unchanged. The table has 3,028 bytes:

1. Twelve records of 28 bytes each.
2. Seven curves of 16 points for each record (`point = level << 8 | signed slope`). Two groups of five arrays store them, for records 0–5 and records 6–11. In each group, two arrays hold 32-bit entries and three hold 16-bit entries.
3. The enable mask, 12 bits, at offset +3024.

The builder 0x7E56E186 writes six words per record to the image processor, and passes pointers to the ten curve arrays. The fields of a record are as follows. The units of bytes 0 to 17 were measured on the camera:

| Bytes | Field | Meaning |
|---|---|---|
| 0–1, 2–3 | hue start, hue width | an arc of the color wheel: hue = atan2(Cr, Cb), 32768 = 360° |
| 4–5, 6–7 | chroma start, width | how saturated a pixel must be: about 6 units per 8-bit Cb/Cr radius (the edge measured at hue 158° does not fit) |
| 8–9, 10–11 | luma start, width | how bright a pixel must be: 4.05 × 8-bit Y |
| 12–13 | hue shift | 32768 = 360° within about 3° up to ±30°; larger shifts fall short |
| 14–15 | saturation change | added to the chroma radius, about 0.24 codes per unit on the probe's tables |
| 16–17 | lightness change | added to Y, about 0.24 codes per unit (a quarter of the value L) on the probe's tables |
| 18–19, 26–27 | none | never read by the builder |
| 20–25 | multiplier and shift of the hue, chroma, and luma windows | width × multiplier >> shift = 256 in every stock record |

The notes call the seven curves `c0` to `c6`. The camera probe confirmed the roles of five:

- `c0` and `c3` weight saturation, along hue and along chroma.
- `c2` weights lightness along chroma.
- `c4` weights the hue shift along chroma.
- `c5` weights saturation and lightness along luma.

The other two are open. In stock tables, `c1` and `c6` look like the weights of lightness and the hue shift along hue (inferred). In the probe, `c6` changed lightness along chroma, and `c1` had no visible effect.

## 4. Limits that no table changes

Some differences between a JPEG and a target look remain, no matter what you write in the tables. Know these limits before you try to tune the remaining error away. As in section 3, about 1 ΔE is the smallest difference visible side by side.

- **Ordinary colors: about 0.8 ΔE.** This is the floor for natural colors. It is calculated from the 8-bit JPEG and the scatter measured on the camera.
- **Very strong colors: a large error.** Some colors are out of gamut: they are so strong that a channel goes negative after the color matrix. The tone curves darken them, and the camera limits their chroma. Photos from the camera show an error of 11–17 ΔE for every film simulation and 14–22 ΔE for stock Natural. For example, stock Natural renders one strong magenta as RGB 161, 0, 204. A calculation without these effects gives 255, 0, 253 ([film-portra notes](../../experiments/2026-11-09-film-portra/NOTES.md), section 45.1).
- **Live view and movies: no 12-region stage.** They run stages 1 through 6 only. Film simulations turn stage 7 off, so for them this makes no difference today.
