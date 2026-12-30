# Hue, saturation and luminance per color in RAW Data Edit (2026-12-30)

Question: can Custom1 and Custom2 each hold a hue, a saturation and a luminance value for each color, as in a photo editor?
The edit must work on top of the film simulation or Picture Mode of the slot.

**Answer: yes, as far as the emulator and earlier camera JPEGs can show.** A prototype gives one development its own color
table in RAM, and the next development gets Olympus's again. No camera has run it. The picture itself is computed with a
model that is fitted to camera JPEGs, because the emulator does not run the image hardware.

**Sections 3, 8, 10, and risk 3 of section 12 are out of date.** The edit needs no code in segment 1, and its space is found. See
[PROBE.md](PROBE.md) for the new design, the probe build, and the camera run.

Labels: **V** verified, **I** inferred, **U** unknown. "V code" is read in the stock v1.6 bytes. "V emulator" is seen in a run
of webcam-19 with the prototype. "V camera data" is computed from JPEGs that the camera made in November.

## 1. User stories

1. I develop a RAW and the sky is too pale. I open Custom1, choose Blue, lower Luminance, and get a JPEG with a deeper sky.
   The skin and the grass stay as they were.
2. I find the skin too red. I choose Orange and move Hue a little towards yellow.
3. I keep one edit in Custom1 and another in Custom2, and develop the same RAW both ways.
4. My edit works on top of the film simulation or Picture Mode that the slot has.
5. A sky or a cheek that fades from one color to the next still fades. I see no border.
6. Grays stay gray.
7. When all values are 0, my JPEG is the one that I got before.
8. When I come back tomorrow, my values are still there. I can set them all back to 0 in one step.
9. My live view, my new photos and [Current] do not change.

## 2. Acceptance criteria

| ID | Criterion | Judged by |
|---|---|---|
| A1 | The strips of Custom1 and Custom2 have the rows Color, Hue, Saturation and Luminance. The last three show the values of the chosen color | emulator screenshots |
| A2 | Each slot keeps 8 colors x 3 values, -5 to +5, and they are there after power-off | emulator |
| A3 | A development with the slot gets Olympus's table plus the two records of the edit, for the preview and for the JPEG, with a film simulation and with a normal Picture Mode | emulator: table memory equals the Python encoder's |
| A4 | At 0 the stage block, the table, the curves and the number of builds equal those of the build without the patch, and the JPEG is equal byte for byte | emulator for the numbers, camera for the JPEG |
| A5 | [Current], the other slot, ART BKT and a new photo after an edited development have Olympus's table | emulator; camera for the photo and live view |
| A6 | On the camera a gray patch moves by at most 1 code in Cb and Cr at any edit | camera |
| A7 | On the camera, a step between neighbors in the sky and skin gradients is at most 3 codes with one color at +5 or -5 | camera |
| A8 | On the camera, each color patch is within 2 codes of the model, and one step of a value changes the patches of its color by at least 2 codes | camera |
| A9 | A changed value makes a new preview, an unchanged one does not | emulator |
| A10 | The log shows each stored value, and for each development the slot and whether an edit was used or refused | emulator |

## 3. Can one development have its own table?

Yes (V emulator, `scripts/labcheck.py`, all checks pass). The code is `scripts/hsl.s`.

| Step | Fact | Label |
|---|---|---|
| Which development is it? | The parameter block of a job starts with the address of its take (0x7E715D32), and each take gets a new serial number (take+0x4208, counter 0x602AF338). The loader of the slot's values (called at 0x7E941E72) runs only for RAW Data Edit's slots. It notes both numbers. A job with the same two numbers is this development | V code, V emulator |
| Which table would it use? | The selector 0x7E56E661 runs first and unchanged, and leaves the table's address in the stage block (+884). So every film simulation, Picture Mode and art filter keeps its own base | V emulator |
| The edit | The code copies the 3,028-byte table to RAM, writes two records whose mask bits are 0, and calls Olympus's builder 0x7E56E186 again with the copy | V emulator |
| The next job | The selector skips the build when the last job had the same settings, and would keep the edit. The code forces a build for the edited development, and once more for the first job after it (the stage block still names the copy) | V emulator for [Current] after an edit |
| How long must the copy live? | Until 0x7E5501AF has copied the ten curve arrays into the hardware's memory (0x9C006400). The processor copies them there, the image hardware does not read the table. The record words are in the stage block | V code, V emulator |

**Room in the table.** The table has 12 records, and a mask bit switches each on. The edit needs two (section 4).

| Base | Records in use | Free |
|---|---|---|
| Film simulation | 0 | 12 |
| Olympus's table A: Natural, and nine of the twelve art filter entries | 7 (0 to 3 and 7 to 9) | 5 |
| Gentle Sepia; Watercolor | 2; 6 | 10; 6 |
| Dramatic Tone (ART 10) | the stage is off | no edit in this design |

V emulator, in RAW Data Edit with each of the 12 ART entries. So nothing of Olympus's is merged or dropped.

**RAM.** The prototype uses 3,112 bytes from 0x7E4F6800, between the film simulations and the Debug Log. A pattern over the
10,240 bytes there stays through a development, live view, a half press, the menu and playback (V emulator). That nothing
writes there on the camera, for example during a movie, is I.

**Not seen.** Live view and a real photo do not reach the stage in the emulator. They pass through the same call with another
take (I). The stub that all jobs run must be in segment 1, because live view starts before segment 2 is loaded. It calls late
code only for an edited development. `hookcheck` will report that call, and it needs a review. I.

## 4. The model of the stage, and the smooth layout

The rules below are fitted to the camera's JPEGs of 2026-11-20 (V camera data). `scripts/camerafit.py` prints this table
from the calibration round, change and rest in 8-bit codes (rms, patches under luma 205):

| Table | Change that the table makes | What the model misses, film file 1 | film files 2 to 4 |
|---|---|---|---|
| Natural (table A) | 2.5 to 2.6 | 0.51 | 1.04 to 1.15 |
| Portra 400, 12 overlapping regions | 1.3 to 1.6 | 0.61 | 0.62 to 0.68 |
| Velvia, 12 overlapping regions | 1.6 to 1.8 | 0.58 | 0.57 to 0.64 |
| Ektachrome, 12 overlapping regions | 1.7 to 1.9 | 0.66 | 0.65 to 0.73 |

The rounding of two JPEGs explains about 0.4 to 0.5 of the rest (I).

- Hue is the angle of (Cb, Cr), 32,768 for a full circle. The chroma window has 4 units and the luma window 4 units for one
  8-bit code. The older notes had 6 units for chroma.
- A curve's level is its weight times 64. The three weights (hue, chroma, luma) multiply. Records add up.
- c0 and c3 are the saturation over hue and over chroma, c1 and c4 the hue shift, c6 and c2 the lightness, c5 luma for all.
- Hue shift: value x 360 / 32,768 degrees. Saturation: value / 4 codes added to the chroma, not a factor. Lightness: value / 4
  codes added to Y.
- The lightness of a record reads the hue that the same record has shifted. The rest reads the input color.
- The colors are those of the finished JPEG, so "blue" means blue in the picture with the film simulation (I, from the fit).

The old statements "the hue shift is not understood" and "the curves test fails" come from ART 6 in the probe: Pin Hole
develops with another white balance, 514/414 and not 528/460 in the EXIF block.

**The layout: two records for the whole panel.** One record holds all plus values and one all minus values. The hue window of
each is the full circle. Its 16 curve points are 22.5 degrees apart, and between two points the hardware goes in a straight
line. H, S and L each have their own hue curve. A color has full weight at its point (yellow and blue at two), and two
neighbors share the points between them.

| Color | red | orange | yellow | green | aqua | blue | purple | magenta |
|---|---|---|---|---|---|---|---|---|
| Points, degrees in (Cb, Cr) | 112.5 | 135 | 157.5, 180 | 225 | 292.5 | 337.5, 360 | 22.5 | 45 |

**Largest step between neighbors** (`scripts/hsl.py`), in codes, one color at +5 or -5, the worst of H, S and L. The input
gradients have steps of 1.0 (wheel), 0.6 (sky), 1.0 (sunset) and 0.7 (skin). A window position may be a whole number from 0
to 255 in the hardware (U: the calibration patches fit equally both ways). The first number is that bad case, the number in
brackets is without the rounding.

| Layout | Records | Hue wheel, chroma 100 | Sky | Sunset | Skin |
|---|---|---|---|---|---|
| 8 regions with hard edges | 8 | 96.9 (96.9) | 44.7 (44.9) | 43.8 (44.3) | 1.3 (0.8) |
| 8 regions with the edges of Olympus's tables | 8 | 36.3 (31.6) | 3.7 (2.0) | 14.7 (14.6) | 1.8 (1.2) |
| 8 overlapping regions | 8 | 3.7 (2.7) | 1.0 (0.7) | 2.1 (1.7) | 1.3 (0.8) |
| **8 colors in 2 records** | **2** | **6.8 (2.7)** | **2.3 (0.7)** | **4.7 (1.7)** | **2.7 (0.8)** |
| 6 overlapping regions | 6 | 2.6 (1.6) | 1.0 (0.7) | 1.8 (1.4) | 1.2 (0.8) |
| 6 colors in 2 records | 2 | 3.9 (1.6) | 1.6 (0.7) | 1.9 (1.4) | 1.5 (0.8) |

With opposite neighbors (+5, -5, +5 ...) the sky step of the recommended layout is 3.7 (0.8). Over 300 random edits of all 24
values it is 1.6 (0.7) in the middle and 3.7 (0.8) at most.

**Eight colors.** Six are smoother by a third, but have no orange, and skin is orange. Overlapping regions with one record for
each color are smoother in the bad case, but do not fit in Natural's five free records. They stay the fallback for film
simulations. If the camera shows the bad case in Natural, four records of half a circle halve the step (I).

## 5. Ranges and steps (model, I)

| Value | At 5 | One step | Why not more |
|---|---|---|---|
| Hue | 20 degrees | 4 degrees | Red and orange are 22.5 degrees apart. Above 22 degrees two hues change places when one color is edited |
| Saturation + | chroma x 1.5 | 10 % | More pushes strong colors out of the range of the JPEG |
| Saturation - | gray | 20 % | -5 leaves 4 of 100 codes |
| Luminance | 30 codes of 255 | 6 codes | With more, noise in pale colors shows as brightness noise |

The weight goes up from 0 at gray: to full at chroma 32 for hue, 48 for luminance and 128 for saturation. This has three
effects. Gray stays gray. The added saturation acts as a factor. A pale color gets less luminance change than a strong one.
On the camera, tables with such a rise left gray patches (chroma under
2.5) where they were: the median change is 0.0 codes. Tables with a flat chroma curve moved them (V camera data). A black and white film simulation has chroma 0 in this stage, so an edit does nothing there (I).

One step moves a color of chroma 40 by 2.7 codes (hue), 4 to 8 (saturation) and 4.9 (luminance). So -5 to +5 has no step that
does nothing.

## 6. Storage

**Tags 0x5F01 and 0x5F11: two arrays of 63 bytes in the settings store** (bank MODE, the store of 632 and 633). Custom1 uses 24
bytes of the first, Custom2 24 of the second.

- Both are 0 on a camera with empty settings. The 48 values are there after off and on (V emulator).
- One place reads them: 0x7E70A47B copies them into the take, only when setting 0x5EF1 is not 0. It is 0, and nothing else
  names it (V code, a scan for constants). What Olympus used them for is U.
- Reset Full has no entry for them (`experiments/2026-11-18-look-editor/out/scan.tsv`), so the feature needs its own reset. Mysets
  do not hold them (I).

The unused end of the EEROM bank also has room, but each save there writes 64 KiB. It is not needed.

## 7. The screen

**Four more rows on the strip of the slot**, after Sharpness and Saturation:

| Row | Values |
|---|---|
| Color | Red, Orange, Yellow, Green, Aqua, Blue, Purple, Magenta. LEFT and RIGHT go around |
| Hue, Saturation, Luminance | -5 to +5 of the chosen color. They change when Color changes |

A darker sky from a closed strip whose cursor is on Color at Red: LEFT three times (Blue), DOWN three times, LEFT twice, OK. That
is nine presses. The strip remembers its row. Touch works as on the other rows (I).

| Editor | How | What this design takes from it |
|---|---|---|
| Lightroom mobile | Color, then three sliders, eight colors, live | the same eight colors and the same order: color first, then three sliders |
| Olympus PEN-F | 12 colors on a wheel, saturation only, dials, live | -5 to +5 |
| The E-M10 mod | wheel, keys to choose color and axis, -7 to +7 | one axis at a time; hold OK to reset |

A wheel needs a new screen. The E-PM2 has one dial, and the strip exists, so a wheel is not the simplest interface.

**Preview.** RAW Data Edit shows the picture after OK. MENU goes back to the strip with the values kept, so a correction is MENU,
the change, and OK. To see one step is hard this way. The guide should say: start with 2 or 3 steps. A live preview on the strip is
out of scope.

**Reset.** A ninth value of Color, "All 0", with OK. U: whether OK on that row can be caught without a new screen.

What is needed for the rows:

- Each row needs a setting for the value on the screen and a record in the table of allowed values (0x7E84A0B8). Both slots can
  share the four settings, because only one strip is open. The table has no free record. Of the dormant settings only 442 and 451
  still have one that no other feature uses. So two are missing, or the look-up needs a hook. **This is the open question of the
  screen (U).**
- Olympus has the texts Saturation, Red, Yellow and Blue. It has Green, Orange and Purple only as "G:Green" and so on. Hue,
  Luminance, Color, Aqua and Magenta are new.
- When Color changes, three rows must be drawn again. Whether the strip draws all rows after a key is U.

**Shared with the Saturation row** (branch raw-edit-saturation): the copies of the strip's five tables and the row counts, the hook
around the loader (0x7E941E72), the hook on a changed value (0x7EDF5A40) and the change check. Build on that branch, and extend its
hooks. The change check compares 16 bytes, so this feature adds a 16-bit sum of its 24 values to the last field. Two different
edits can then look the same in 1 of 65,536 cases. The row must be named so that it differs from the slot's Saturation.

## 8. Code size

| Part | Bytes | Label |
|---|---|---|
| Segment 1, the stub on every job | 137 of the 138 free at the end of segment 1 | V, assembled |
| Late code and constants of the prototype | 652 | V, assembled |
| Change of one 12-byte place in 0x7E56B92A and of the loader's call | in place | V |
| Rows, text, log, reset, change check | about 1,000 | I |

The PENPAL handlers p03 and p05 to p11 have 98 bytes left after Sharpness. So a place of about 1.7 KB in segment 2 must be found
first (U; p13 to p33 pass the reference test, but the build tool refuses them now).

## 9. What each emulator result proves

| Result | Proves | Does not prove |
|---|---|---|
| Table memory equals the Python encoder's, for Custom1 and Custom2 | the firmware code builds the table that the model uses | that the hardware does what the model says |
| The curves are in the hardware's memory | Olympus's code takes the copy in RAM | the time of the copy on the camera with both processors at work |
| All 0: equal stage block, table, curves, builds | the stage gets the same numbers | the same JPEG file (camera) |
| [Current] after an edit has Olympus's table | the forced build works between developments | live view and a new photo |
| The pattern in RAM stays | none of the emulated steps uses the area | the camera in movie mode, with a lens and with real capture |
| Values after off and on | the settings store keeps the arrays | battery pull on the camera |

## 10. The camera probe

One flash and one RAW settle the rest. The build is the prototype without the rows: ten value lists are built in, and dormant
setting 442 chooses the list (it goes over USB, no key press). The card has one new synthetic RAW: hue wheels at chroma 20, 40 and
100, a gray ramp, the sky, sunset, skin and leaf gradients of `hsl.py`, and the color patches of the chart PB200001.ORF. The slot
uses Natural, then a film simulation. Do not use Pin Hole, because its white balance differs.

| Development | Answers |
|---|---|
| 1. List 0 (all 0) | equal to webcam-19's JPEG byte for byte, but for the time in the EXIF block |
| 2 to 4. Hue, saturation, luminance +5 in all colors | the full circle works and closes: one change all around |
| 5 to 7. The same three with +5, -5, +5 ... | the points between the colors, and whole or exact window positions |
| 8. Blue: luminance -5 | the sky, as the photographer sees it |
| 9. Random values, Natural | two records next to Olympus's seven |
| 10. The same values, film simulation | records on an empty table |
| 11. [Current] before and after an edit, and a photo of one still scene before and after an edit | the edit does not reach the next job, live view or a new photo |

Pass: A4 to A8 of section 2. If 5 to 7 show steps of the bad case, take the fallback of section 4. If 11 fails, the forced
build misses a path. If 1 fails, the stub is wrong and the feature stops.

## 11. Log events

`raw_hsl_set` (slot, color and axis, value), `raw_hsl_use` (slot, mask of the finished table) and `raw_hsl_off` (slot, reason: all 0,
the stage is off, no free records).

## 12. Risks

1. The space for about 1.7 KB of code and tables is not found yet.
2. The two missing value records.
3. The stub runs on every job, live view too. A fault there stops the camera at start-up. It is short and branches out after
   two comparisons, and `boot-test` covers the start.
4. The steps in the bad case of section 4.
5. A strong edit of a color changes noise in pale areas of that color. Only a real photo shows this.
