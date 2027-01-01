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
| A3 | A development uses the color table that the Python encoder makes from the slot's values | emulator: 3,028 bytes equal, sha256 `4d7005cb4784f202ade26e9fd11df34066273661ed6202be90d790278a53265c` for the test's values |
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
| A16 | With Yellow Saturation at -7, a step of Orange Saturation from 0 to +1 changes the colors between the two by 6 codes or less (model: 3, before 20) | camera |

## 4. Test plan

**Integration, emulator** (`cli/tests/features/test_raw_colors.py`): at least one case for each of A1 to A10 and A14, and the table of A16. Expected tables come from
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
| `test_one_step_of_a_neighbor` | Natural: 0, Yellow Saturation -7, the same with Orange Saturation +1 | A16 |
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
  in segment 1 or the kernel. Fixed tables stand in eight unused holes and in p01. 23 B of code space
  (18, 3 and 2 in three places) are left.
- RAM: 7,152 B from 0x7E4F7410, nothing is left. Below it stands the frame list, which ends at 0x7E4F7408 and has a fixed size. Above it, at
  0x7E4F9000, stands the ring of the Debug Log, also of a fixed size. Olympus's image has only 0xFF there, and no stack (V code). A later
  feature needs another place. No spec of this build names 0x7E4CA000 to 0x7E4CFFFF (24 KB). If that cannot be used, the feature
  has to share the picture lists of the rows (1,988 B), or Grain, Halation and the colors lose rows.
- Saturation and the color edits use the same call at 0x7E948EE8. One routine there does both.

## 6. Results in the emulator (build raw-edit-colors-2, 2026-12-31)

`raw-edit-colors-3` differs from it in the 16 picture numbers of the Color row, the build name and the label.

`raw-edit-colors-4` has the rule of section 8 for two neighbors with opposite signs. On it all of this ran again: 1,178 runs from all starts, the
console, `devcheck.py` (99 comparisons), 420 random edits and 22 of 22 rehearsal runs of the eleven camera cases. All pass.

Results of build 2:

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
  it needs two more lists: 128 B of RAM and about 60 B of code (I). No RAM and 23 B of code space are free.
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
need eight arcs, so they take it. The steps between neighbors in a gradient stay within 5.5 codes of the unedited picture in every way.

How often random edits take way 4 (model, values up to 7): never for one color, about 3 % for two, 6 % for three, 15 % for four and 61 % for eight.
With values up to 3 it is 1 % or less for up to four colors and 27 % for eight.

**Two neighbors with opposite signs.** The sign has to change at a point that is 0. Up to build 3 that was always the point halfway between the two
colors. Orange Saturation from 0 to +1 next to Yellow Saturation -7 then took away half of what Yellow does between the two, and one photo moved by
7.6. Now the smaller one of the two points at the change becomes 0. The steps in a gradient are the same with both rules, 5.5 codes at most over
the unedited picture (same random edits).

**One step of one value** (model, 1.25 is just visible; build 4, values up to 7, Natural in sRGB; 25,200 random pairs of neighboring settings, and
7,200 others for the photo with the largest change):

| The step | Share of steps | All photo colors: middle, largest | Leaves: middle, largest | Photo with the largest change: middle, largest |
|---|---|---|---|---|
| stays in its way | 97 % | 0.12, 1.88 | 0.00, 3.80 | 0.7, 7.1 |
| goes from way 1 to 2, or back | 1.1 % | 0.26, 0.70 | 0.63, 1.84 | 1.7, 3.2 |
| goes to or from way 4 | 0.9 % with 2 or 3 changed colors, 1.7 % with 4, 2.9 % with 5 to 8 | 1.03, 2.10 | 2.99, 4.20 | 3.5, 7.7 |

A step that also changes a sign between two neighbors, and stays in its way, moved one photo by up to 5.3 with 2 or 3 changed colors and by up to 8.0
with 4 to 8. Now it is 2.6 and 5.8.

**Known limit: a step to or from way 4 is visible** in a photo with leaves, also in colors that the step does not name. What it would take (not built):

- With up to four changed colors the reason was always a border (reason 2) in 1,200 random edits, never too many arcs. So fewer arcs do not help
  there. A smaller hue shift at that border could, or a test of what the border does in a photo in place of the fixed limit of 800.
- With eight colors 101 of 183 replaced edits had too many arcs. Merging neighbors with equal signs brings nothing, because an arc already ends only
  where a sign changes or after 12 points. An arc with one small value could go to 0, but dropping whole colors was worse (below).
- Way 4 with the leaves' part of Natural's regions in the edit's two regions would make the change itself smaller (I): the edit then starts from
  Natural's effect in place of 0.

**Tried and left out** (model, average and leaves):

- The edit added to the curves of Natural's own regions: 0.95 and 2.75.
- Region 9 fitted into the others: 0.30 and 0.87, against 0.18 and 0.63 for region 9 first.
- Dropping the smallest colors until the arcs fit: 1.26, with 1.44 in skin.

**Not checked:** the model with Vivid, Muted, Portrait and Adobe RGB. Their tables are built by the same rule, and the bytes are checked.

## 9. Results on the camera (build raw-edit-colors-4, 2026-12-31)

The JPEGs of `test_edits` in the film simulation of ART 6, all V camera. A code is one step of 0 to 255.

| What | Measured | Limit |
|---|---|---|
| Blue Luminance -7, dark blue (Y 71 without the edit) | -25.6 | -30 to -10 |
| Blue Luminance -7, sky | -11.7 | -15 to -5 |
| Blue Luminance -7: skin, leaves, grays | 0.0 | 1.5 at most |
| Grain 5: noise in a flat gray, and its brightness | 6.6 and 0.0 | 5 to 10, and 1.5 at most |
| Halation 7: red beside the bright square, and its middle | +18.1 and 0.0 | 8 or more, and 1 at most |

**The first blue sample was in the wrong place.** It was a pale blue at the edge between Blue and Purple, which this film simulation turns to violet.
The camera made it 5.5 codes darker, and the model says 4.6 there. A11 asks for a saturated blue, so the case now measures the dark blue at the left
end of the sunset. There the model says 26.4 and the camera did 25.6.

**Known limit: Grain makes pure white slightly gray.** At Grain 5 white goes from 254 to 248.6, and black from 0 to 2.8. Areas from 10 to 241 keep their
brightness within 0.3. The first noise pass adds noise with a mean of 6.4 and stops at 255, so white does not get brighter. The second
pass then takes 6.4 off. A calculation with the measured noise gives 248.6 for white and 2.6 for black. What could change it (not built):

- The passes in the other order: white 251.9, but black 6.4 (calculated). Black would then turn gray, which shows more.
- Grain that fades out in white needs a weight that follows the brightness. The pass has one weight for the whole picture (V code), and no
  way to do this is known. Its cost is U, and only 23 B of code space are free.

**The log failed in the first run of all seven cases, by a fault of the test.** The firmware logs every development: in the emulator, the three
developments of `test_the_ways_in_natural` write six `raw_edit_start` records, a preview and a JPEG each, and none is lost. The test merged equal
records in a row, and color edits all have the weights 0 and 0. It also compared the field `raw`, which the decoder adds. The rehearsal
did not judge the log, because the emulator develops only with Debug Log Off at the start. Now the rehearsal switches it On after the
start, and the case judges the records of each development by itself. `test_the_ways_in_natural` also measured the pale blue; it now measures the dark blue.

## Every edit at its lowest and highest value (2027-01-01)

The camera developed one synthetic chart 65 times with next-release-4: each edit at its lowest and highest value, Grain 1 and 4, Mist Low, and the
wide crops with the date. `scripts/before_after.py` judges the JPEGs. Its limits were committed (5cd27aa25, d348450a9) before the pictures were
opened. Yellow Saturation -7 and Blue Luminance -7 had been seen in earlier pictures.

**162 of 165 checks passed.** The other three say that gray squares stay within 1.5 levels:

| Edit | Limit | Measured |
|---|---|---|
| Blue Saturation -7 | 1.5 | 4.0 |
| Blue Saturation +7 | 1.5 | 2.0 |
| Saturation of all colors | 1.5 | 2.0 |

The gray squares of the chart are not neutral. Without an edit the middle one is 168, 169, 173 (V), a pale blue. Blue Saturation -7 makes it
169, 169, 169 and +7 makes it 166, 169, 174 (V). So the edit does what its name says, and the check was wrong to expect a neutral square. The
limits are unchanged. That a neutral square stays as it is follows from this, and is not measured (I).
