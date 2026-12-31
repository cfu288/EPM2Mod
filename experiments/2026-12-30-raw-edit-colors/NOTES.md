# Color, grain and halation edits in RAW Data Edit (2026-12-30)

The two probes of `experiments/2026-12-30-raw-edit-hsl` showed that the camera can do these edits. This is the feature with its menu
rows. It stands on `natural-regions-1` (`next-release-3`, and film simulations that can keep the color regions of Natural) with the Sharpness and Saturation rows of the branch `raw-edit-saturation`.

Labels: **V** verified, **I** inferred, **U** unknown. "V code" is read in the v1.6 bytes, "V emulator" is seen in a run.

## 1. User stories

1. The sky in my JPEG is too light. In Custom1 I choose Blue, set Luminance to -4, look at the preview and save the JPEG.
2. The skin is too red. I choose Orange and move its Hue a little towards yellow.
3. I add grain to a clean photo, from faint to strong, and the photo does not get brighter or paler.
4. I add halation: a red glow around the lamps and the bright windows, while the lamps themselves stay white.
5. I do this on top of the film simulation or Picture Mode that the slot has.
6. I step through the eight colors and see at once which ones I changed.
7. I put all edits of a slot back at once, compare, and get them back with one more key press.
8. Custom1 and Custom2 have their own edits, and both are there tomorrow.
9. When I change nothing, my JPEG is the one that I got before.
10. My live view, my new photos and [Current] do not change.
11. When my Picture Mode cannot take the color edits, the camera tells me on that row.

## 2. The rows

After the aspect ratio and before Noise Filter:

| Row | Values | The line above the bar |
|---|---|---|
| Sharpness | -2 to +2 | Sharpness +1 |
| Saturation (of the whole picture) | -2 to +2 | Saturation +1 |
| Color | Red, Orange, Yellow, Green, Aqua, Blue, Purple, Magenta | Blue: H+3 S0 L-4 |
| Hue | -7 to +7 | Blue Hue +3 |
| Saturation of that color | -7 to +7 | Blue Saturation 0 |
| Luminance | -7 to +7 | Blue Luminance -4 |
| Grain | 0 to 7 | Grain +2 |
| Halation | 0 to 7 | Halation +3 |
| All Edits | On, Off | All Edits On |

- Sharpness and the overall Saturation come first because they act on the whole picture. Color stands directly above the three rows that it chooses for.
- The three rows name the color, so the two Saturation rows cannot be confused.
- **All Edits Off** sets all of these rows to 0 for this slot, Sharpness and Saturation too. **On** brings the values back. A new value while it is Off starts from 0 and switches it On.
- The Color row reads "No effect in this mode" when the slot has Dramatic Tone or i-Enhance.

## 3. Acceptance criteria

| ID | Criterion | Judged by |
|---|---|---|
| A1 | Both strips have the rows of section 2 in that order. Olympus's rows keep their order and values | emulator: screenshots, settings |
| A2 | Each slot keeps its own 26 values, and they stay after power-off | emulator |
| A3 | A development uses the color table that the Python encoder makes from the slot's values | emulator: 3,028 bytes equal, sha256 `3fa9256b1b4f8e2ccfd4f9e90c29ae63c9586d38139bea30b530bee9a0b51884` for the test's values |
| A4 | The table is used in each Picture Mode, film simulation and Olympus filter except Dramatic Tone and i-Enhance, in sRGB and Adobe RGB | emulator |
| A5 | With all rows at 0 the camera's numbers for the image hardware and the JPEG are those of the build without the feature | emulator: memory equal; camera: every pixel equal |
| A6 | After a development every changed word is Olympus's again, also after an error, a key press or power-off. [Current], the other slot and ART BKT have no edit | emulator |
| A7 | A changed value gives a new preview, an unchanged one does not | emulator |
| A8 | All Edits Off gives the JPEG of all rows at 0, and On brings the values back | emulator |
| A9 | Reset Full sets every row to 0. Reset Basic and a Myset leave them | emulator |
| A10 | The log has each stored value, the edits of each development and each refusal | emulator: decoded log |
| A11 | Blue Luminance -7 makes a saturated blue area 10 to 30 codes darker and a sky 5 to 15. Orange skin, green leaves and grays move by 1.5 codes or less | camera |
| A12 | Grain 5: noise of 5 to 10 codes in a flat gray, brightness within 1.5 codes, chroma 0.93 to 1.03 | camera |
| A13 | Halation 7: beside the bright square 8 codes or more of red. The middle of the square moves by 1 code or less, and so do dark areas far from it | camera |
| A14 | An edit of one color leaves Natural's own color regions on. The log says which of the four ways of section 8 was used, and why | emulator: table bytes, decoded log |
| A15 | In each of the ways, colors that the edit does not name move by 1.5 codes or less, or by 4 when the edit replaces Natural's regions | camera |

## 4. Test plan

**Integration, emulator** (`cli/tests/features/test_raw_colors.py`): at least one case for each of A1 to A10 and A14. Expected tables come from
`arcs.py`, the halation picture from a Python copy of the step, the rest from fixed numbers.

**End to end, camera** (same file). Each case puts the synthetic RAW of `make_raw.py` on the card, develops it with Custom1 and
all rows at 0, then with the edit, and compares the two JPEGs. No shutter press and no person.

| Case | Developments | Pass |
|---|---|---|
| `test_edits` | film simulation: 0, Blue Luminance -7, Grain 5, Halation 7 | A11, A12, A13 |
| `test_neutral_and_off` | Natural: 0, three edits, the same edits with All Edits Off | the pixels at 0 and with Off have the sha256 of the two probe runs |
| `test_the_ways_in_natural` | Natural: 0, Blue Luminance -7 (regions kept), Yellow and Green Saturation +5 (region 9 first), Blue Luminance -7 with Aqua Hue -7 and Luminance +5 (replaced) | A15 and the ways in the log |
| `test_the_ways_in_a_film_simulation` | film simulation: the same | A15 and the ways in the log |
| `test_the_ways_with_regions` | A film simulation that keeps the regions of Natural: 0, and the first two of these edits. The case loads its own look pack and puts yours back | A15 and the ways in the log |
| `test_the_next_photo` | a photo, a development with Saturation +2 and all eight colors at Saturation +7, a photo | the means of the two photos differ by 3 codes or less (two shutter presses) |

The camera cases of Sharpness (`test_raw_sharpness.py`) and Saturation (`test_raw_saturation.py`) run on the same build.

## 5. How it works

- `EDITED` asks Olympus's selector 0x7E56E495 for the table of the slot's Picture Mode and color space, and builds a table from it in RAM
  at 0xBE4F7410 (3,028 B), as section 8 says. During the development 33 words point to it: 32 at 0x7E78B884, 52 bytes apart (each
  Picture Mode in sRGB and Adobe RGB), and 0x7EE40728 (film simulations). The old words are kept in RAM and go back after the
  development (V emulator).
- Most film simulations have every region off, so there the edit stands alone. For one that keeps the regions of Natural (byte 161 of its
  record, `gen/natural-regions/`), the selector returns the table of Natural, and the edit goes on top of it. The code needs no call of
  `HAS_TABLE` for this (V emulator).
- Filters and film simulations take the table for sRGB in Adobe RGB too, as without the edits (V emulator).
- Grain runs the noise pass of the Grainy Film filter twice, with the weights +12 and -12 for each step, in the place of the Star
  Light effect. Halation adds a red blur of the bright areas, with the weight 36 for each step, in the place of Soft Focus. The
  bright area is taken out of the layer after the blur.
- The values are 63 bytes for each slot, in the settings 15003 to 15065 and 15066 to 15128: 26 values, the state of All Edits, and a
  copy of the values for All Edits On. Setting 293 is 60 after Reset Full. The next use of a slot then clears both.
- The code is in the place of the developer commands p01, p03, p05 to p11 and p13 to p33 of the PENPAL accessory, in segment 2. Nothing is
  in segment 1 or the kernel. Fixed tables stand in eight unused holes and in p01. 37 B of code space
  (27, 8 and 2 in three places) are left.
- RAM: 7,151 B from 0x7E4F7410, 1 B is left. Below it stands the frame list, which ends at 0x7E4F7408 and has a fixed size. Above it, at
  0x7E4F9000, stands the ring of the Debug Log, also of a fixed size. Olympus's image has only 0xFF there, and no stack (V code). A later
  feature needs another place. No spec of this build names 0x7E4CA000 to 0x7E4CFFFF (24 KB). If that cannot be used, the feature
  has to share the picture lists of the rows (1,988 B), or Grain, Halation and the colors lose rows.
- Saturation and the color edits use the same call at 0x7E948EE8. One routine there does both.

## 6. Results in the emulator (build raw-edit-colors-2, 2026-12-31)

`raw-edit-colors-3` differs from it in the 16 picture numbers of the Color row, the build name and the label. On build 3 `test_raw_colors.py` (84
runs), the rehearsal of the ten camera cases, the start-up check and the update-path check pass.

- `test_raw_colors.py`, `test_raw_saturation.py`, `test_raw_sharpness.py` and `test_raw_art_bkt.py` pass from all starts: 1,151 runs.
- 60 random edits in each of seven kinds of picture (Natural in sRGB and Adobe RGB, Vivid, Muted, Portrait in Adobe RGB, Soft Focus, a
  film simulation): the firmware's table equals that of `scripts/arcs.py` in all 420.
- `scripts/devcheck.py` compares the numbers for the image hardware with `arcs.py` and with the build without the feature: the Picture
  Modes 1 to 5 and 7, a film simulation, and Olympus's filters 101, 105, 109, 111 and 120, four of them in Adobe RGB too. Each has
  no edit, all colors, blue alone, grain, halation and all three. A film simulation that keeps the regions of Natural passes too. All pass. The halation picture equals its Python copy on three pictures (0 pixels
  differ).
- The rehearsal of the ten camera cases passes, 20 of 20 runs. The camera's time in it is 51 to 136 s for each case.
- The emulator develops no picture, so A11 to A13 and A15 are U until the camera run.

## 7. Limits

- Dramatic Tone and i-Enhance take no color edit: the first switches the color regions off, the second makes its table later, in RAM.
  Grain and Halation work in both (V emulator).
- Edits of many colors at once can need more regions than there are. The edit then replaces Natural's own regions, as in the probe, and
  the other colors move by 1.0 on average and 3.4 in leaves (model). Section 8 says how often.
- A pale sky changes little: 0 to 4 codes at the largest value of the probe (V camera).
- A small lamp gets a weak glow (I).
- While Grain or Halation is on, a RAW with the Star Light or Soft Focus effect gets the edit in the place of that effect (V emulator
  for the passes, U for the look).
- The row texts are in English in every menu language.
- The Grain and Halation bars also draw the unused half below 0. LEFT at 0 changes nothing (V emulator). Each scale of this screen has its 0 in the
  middle. A row of the numbers 0 to 7 is possible with Olympus's pictures 0x68 and 0x7F, but the row's own picture comes from the same list, so
  it needs two more lists: 128 B of RAM and about 60 B of code (I). 1 B and 37 B are free.
- What the overall Saturation does in Grainy Film, Diorama, Dramatic Tone and Key Line is U.

## 8. Why Natural's own color regions stay on

Olympus's table for Natural has seven regions that shape its colors. The first version of this feature switched them off under an edit. In
the model of the probe, checked against the probe's JPEGs, that alone moves all colors by 1.03 codes on average and leaves by 3.21.

**The rule of the hardware** (I, from the probes): regions 0 to 5 and 6 to 11 are two groups. In each group a color takes the first region that
it is in, and the two results add. Natural uses 0 to 3 in the first group and 7, 8, 9 in the second.

**What the table does now:** Natural's regions move into the first group. The edit goes into the second. One region has one sign for each of
hue, saturation and luminance, so the edit is cut into arcs of the hue circle in which no sign changes.

| Way in the log | When | Colors that the edit does not name, one step on one color (model: average, leaves) |
|---|---|---|
| 1, Natural's regions stay | up to 5 arcs, and the edit does not reach the hues of region 9 (yellow to green) | 0.02, 0.00 at most |
| 2, region 9 goes first | up to 6 arcs that reach them. Region 7 is dropped, and region 9 stands before 0 to 3 | 0.24, 0.76 at most |
| 3, no regions | a film simulation that has none, or a filter with other regions than Natural | 0 |
| 4, replaced | too many arcs (reason 1), a hard border (2), or no arc can be first (3) | 1.04, 3.35 |

Way 4 is the probe's: region 0 has the pluses, region 6 the minuses, and Natural's regions are off. All eight colors with alternating signs
need eight arcs, so they take it. The steps between neighbors in a gradient stay within 5.3 codes of the unedited picture in every way.

How often random edits take way 4 (model): with values up to 7, never for one color, 1 to 2 % for two, 7 to 9 % for three, 15 to 17 % for four
and 53 to 64 % for eight. With values up to 3, never for two and about 22 % for eight.

**One step of one value** (model, 1.25 is just visible; 57,600 random pairs of neighboring settings for the shares, the average and the leaves,
11,200 for the photos):

| The step | Share of steps | All photo colors: middle, largest | Leaves: middle, largest | Photo with the largest change: middle, largest |
|---|---|---|---|---|
| stays in its way | 96 to 97 % | 0.13, 1.96 | 0.00, 3.96 | 0.7, 8.0 |
| goes from way 1 to 2, or back | 0.3 to 2.3 % | 0.26, 0.93 | 0.63, 1.84 | 1.7, 3.2 |
| goes to or from way 4 | 0.9 % with 2 or 3 changed colors, 1.8 % with 4, 3.3 % with 5 to 8 | 1.02, 2.13 | 2.99, 4.77 | 3.5, 7.7 |

So a step to or from way 4 is visible in a photo with leaves, also in colors that the step does not name. The numbers are for Natural in sRGB
and values up to 7.

**The largest cause is not way 4.** Between two colors with opposite signs the edit is 0 halfway, whatever their size. Orange Saturation from 0 to
+1 next to Yellow Saturation -7 takes away half of what Yellow does between the two: one photo moves by 7.6. If instead the smaller of the two
points at the change of sign became 0, the largest change of a photo with 2 or 3 changed colors falls from 6.0 to 2.6, and with 4 to 8 colors
from 8.0 to 5.8. This is not built: 2 B are free in that place, and it needs about 30 (I). The steps in a gradient are not checked for it.

**Tried and left out** (model, average and leaves):

- The edit added to the curves of Natural's own regions: 0.95 and 2.75.
- Region 9 fitted into the others: 0.30 and 0.87, against 0.18 and 0.63 for region 9 first.
- Dropping the smallest colors until the arcs fit: 1.26, with 1.44 in skin.

**Not checked:** the model with Vivid, Muted, Portrait and Adobe RGB. Their tables are built by the same rule, and the bytes are checked.
