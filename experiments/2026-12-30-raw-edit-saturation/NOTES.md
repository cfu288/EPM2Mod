# Saturation in RAW Data Edit, for Custom1 and Custom2 (2026-12-30)

This is the second part of issue 186, after Sharpness (`experiments/2026-12-30-raw-edit-sharpness/NOTES.md`): the
photographer sets how strong the colors of a film simulation are, in the camera.

Labels: **V** verified, **I** inferred, **U** unknown. "V code" is read in the stock v1.6 bytes, "V emulator" is seen in a
run. No camera has run this.

## 1. User stories

1. I develop a RAW with a film simulation and find the colors too strong or too pale. I open Custom1, set Saturation, and
   get a JPEG with that color strength.
2. Neutral grays, the brightness and the kinds of color in my picture stay as the film simulation makes them. A tint that the
   film simulation gives to grays gets stronger or paler with the other colors.
3. I keep a strong version in Custom1 and a pale one in Custom2, so that I can develop the same RAW both ways.
4. When I leave Saturation at 0, my JPEG is the one that I got before.
5. When I come back tomorrow, my two values are still there.
6. My live view, my new photos and my other film simulations do not change.
7. A black and white film simulation stays black and white at each value. One with a faint tint, such as Tri-X, keeps a faint
   tint.

## 2. Acceptance criteria

| ID | Criterion | Judged by |
|---|---|---|
| A1 | The Custom1 and Custom2 strips have the row Saturation, with -2 to +2 in steps of 1. The other ten rows keep their order, icon and values | emulator screenshots, settings read back |
| A2 | Each slot keeps its own value | emulator: the two settings |
| A3 | A development with the slot has more color at each higher value, with a film simulation, with an Olympus filter and with a normal Picture Mode | emulator: the two color gains that the image stage gets |
| A4 | Both color gains change by the same factor, and no other number for the image stages changes. So neutral gray, brightness and hue stay | emulator: table memory |
| A5 | At 0 every number for the image stages is the one of raw-edit-sharpness-1 | emulator: table memory and JPEG are equal |
| A6 | Double-X, whose color gains are 0, keeps 0 at each value. Monotone keeps the numbers of 0 at each value | emulator |
| A7 | [Current], ART BKT, live view and a new photo do not use the value, also after a development with it | emulator: the gains. The lab takes no pictures, so for live view and a photo the test runs the stage itself |
| A8 | A changed value makes a new preview. An unchanged one does not, and no pair of Sharpness and Saturation changes looks unchanged | emulator |
| A9 | The value stays after power-off. Reset Full sets 0 | emulator |
| A10 | The log shows the row, each stored value and each value in use | emulator: the decoded log |
| A11 | Sharpness works as in raw-edit-sharpness-1 | its own test cases |

## 3. The value

The camera multiplies the two color channels Cb and Cr by a pair of gains. The saturation stage 0x7E56DC71 chooses the pair
(V code). For a normal Picture Mode it takes the pair from a table of 11 steps, by the saturation in the parameter block. For
an ART entry, which is a film simulation or a filter of Olympus, it takes a fixed pair and ignores the saturation.

RUN multiplies that pair by (10 + Saturation) / 10 before a development, and puts it back after it (section 4). That is the
size of Olympus's own steps:

| Gain at | -2 | -1 | 0 | +1 | +2 |
|---|---|---|---|---|---|
| Natural (Olympus's table) | 226 | 253 | 282 | 310 | 338 |
| Kodachrome | 226 | 254 | 283 | 311 | 339 |
| Kodachrome, of the value at 0 | 0.80 | 0.90 | 1 | 1.10 | 1.20 |

At +2, Tri-X goes from 157 to 188, Edgy Ember from 314 to 377, and Double-X stays 0. A film simulation works in all 12 ART
entries: with Kodachrome in each one, the last stage gets 283 at 0 and 339 at +2 (V emulator, `raw-edit-saturation-2`).

Without a film simulation, 8 of Olympus's 12 filters follow the value in the same way. Grainy Film, Diorama, Dramatic Tone and
Key Line do not: their last stage has a fixed gain of 256, and only an earlier number changes (V emulator). Whether their picture
changes is unknown.

What this does to colors, over the 47 film simulations of the catalogue (I, camera model; median of the film simulations):

| Gain | Chroma, shipped model | Chroma, new model | Change of L* | Change of hue |
|---|---|---|---|---|
| x 0.8 | x 0.801 | x 0.801 | 0.14 | 0.4 deg |
| x 0.9 | x 0.900 | x 0.900 | 0.07 | 0.2 deg |
| x 1.1 | x 1.096 | x 1.096 | 0.07 | 0.2 deg |
| x 1.2 | x 1.192 | x 1.192 | 0.13 | 0.4 deg |

The worst L* change of one film simulation is 0.88. The shipped model is `data/films/lut-model.json`. The new model is that of
the experiment 2026-12-30-lut-refine, which describes unseen settings with a mean error of 0.31 instead of 0.95. The largest
change of a gray patch is about 1.1 dE for x 0.8 and x 1.2 in the median film simulation, because its grays have a tint.

Rejected: scaling the color matrix. The hue error is larger (95th percentile 3.3 to 4.3 deg against 1.8) and the matrix is in a
table that all developments share.

## 4. No code in segment 1, and no leak

The owner ruled out segment 1 and the kernel for the RAW edits, because a mistake there can stop the start. The first build,
raw-edit-saturation-1, had 100 bytes there and was never on a camera. This one has no byte in segment 1 or the kernel that
raw-edit-sharpness-1 does not have (V, the two images compared). Sharpness itself changes 13 bytes there, all data: two records of the
values that a setting can take.

**Two ways without that code** (the saturation stage reads the pair through a pointer in its own code):

| | Scale the pair where it is | Give the development its own copy |
|---|---|---|
| Changed for the time of a development | the pair, 4 bytes | one word of the stage's jump table |
| Also needed | nothing | the copy, a small routine for the stage, and a word for each art code |
| If it stays after a fault | one entry has other colors until the next start | the same, for each entry that uses the art code |

The first has fewer states, so it is the one in the build.

**How it works.** `play_rec_raw_edit` sends each development of [Current], Custom1 and Custom2 with one call, at 0x7E948EE8 (segment 2),
and waits for its end. The experiment 2026-12-30-raw-edit-hsl found it. The call now goes to RUN. For a slot with an ART entry and a Saturation other than
0, RUN finds the pair from the stage's jump table, scales it, sends the development, and puts the pair back. ART BKT, live
view and photos do not pass here.

- There is one way out. SEND waits without a time limit for the answer, and an error is an answer too (V code).
- The stage keeps its result while the entry and the saturation stay the same. [Current] with the same film simulation, and the
  Picture Mode at the same saturation, would have reused the scaled gains: in the emulator the stage did not run again. This is closed. RUN writes
  Olympus's own mark for "never built" (0xFF at 0x60510172) with each change of the pair.
- Stills run on the same processor as RUN, only live view on the other one (V camera, 2026-11-17-card-looks). RUN also writes the pair past the
  cache, as Load Looks does.

What the emulator shows with Kodachrome and Custom1 at +2, each with the development stopped for 4 s in the image stage:

| Case | During it | After it |
|---|---|---|
| The development ends, preview or JPEG | 339 | 283 |
| MENU, PLAY or the shutter button | 339, the camera does nothing until the end | 283 |
| The development answers with an error | 339 | 283 |
| ON/OFF | 339, the camera switches off after the end | 283, before it is off and after the next start |
| [Current] next, same film simulation, same saturation | | 283 |
| ART BKT next, with Natural and Custom1 at +2 | | the entry's own gains |
| The stage as live view and a photo run it | | 283 |

A pulled battery clears the RAM, and the next start loads the film simulations again (I).

**Left out: ART BKT while shooting.** Its frames are photos, not RAW Data Edit, so they never have the Saturation of a slot. The
photographer sees each film simulation with its own colors, as before. A JPEG of ART BKT or of [Current] records the saturation of the Picture Mode in
use in its maker note, although its colors do not have it. Olympus's firmware does the same.

Monotone has no saturation in Olympus's menus. USE leaves it as it is (V emulator).

**The same call for other edits.** Strength can change more numbers of the block in RUN and put them back, and the per-color
table of 2026-12-30-raw-edit-hsl already works this way. If one build has both, one routine must do both changes.

## 5. The settings, the row and the code

- Setting 446 (tag 0xD781) is Custom1 and setting 550 (tag 0x8471) is Custom2. Nothing on the camera uses them (V code, and
  E in 2026-11-18-look-editor). Both are unsigned bytes with the default 1, so they hold the Saturation plus 1: 255, 0, 1, 2, 3.
- Both read 1 in all 34 saved settings of the two cameras (V camera), so both slots start at 0. Both are in Reset Full's list already.
- The first build used 37 and 583. The branch lens-myset-2 uses 37 for Mysets by Lens, and 583 reads 1 on one of the cameras, so
  Custom2 would have started at +1.
- The row stands after Sharpness and before Noise Filter. Its text is Olympus's "Saturation", in each menu language. Its pictures
  are those of Live Guide's Change Color Saturation. The selected one is larger and in full color, but not green as in the other
  rows: the firmware has no green one.
- The change check of the preview compares one number. CHECK adds Sharpness and 5 times Saturation to it, so each pair has its
  own number.
- Each setting needs a record of the values that it can take. The camera keeps the records in lists in RAM. When a strip opens the first
  time after a start, ROW puts two records in front of them, for 446 and 550. They stay until the camera is off. No other setting
  is found in another way.
- The spec `raw-edit-saturation` takes the place of `raw-edit-sharpness`. It has the code of Sharpness, byte for byte, at the
  same address. The tables and the code of the strip are in place of the PENPAL developer commands p01, p03, p05 to p11, p32
  and p33 (segment 2). p13 to p31 stay as they are.
- The first 128 bytes of p32 were free, but the build tool refused them. `spec.py` has the same change for this as raw-edit-hsl.

Debug Log: `raw_sat_row` (the strip opened), `raw_sat_set` (a key set the value) and `raw_sat_use` (a development read it), each
with the setting and the value. `raw_sat_gain` has the first gain during a development and the one that is there after it. There is no refusal: each value of the record is allowed.

## 6. Test plan

Emulator, `cli/tests/features/test_raw_saturation.py`: the keys and their limits, a film simulation, 0, the color gains at each
step, [Current], ART BKT with Natural at +2, a new preview with the log, a restart, the resets and a Myset, and the cases of
section 4.

Camera, no person, in the same file:

1. `test_film_simulation`: one RAW, Custom1 with a film simulation at -2, 0 and +2. Pass: the log and the maker note (tag 0x0503)
   have each value, and the mean distance of Cb and Cr from gray rises each time.
2. `test_custom2`: Custom1 has +2 and Custom2 has -1. Pass: the log and the JPEG of Custom2 have -1.

Only the camera can show how strong a step looks, and whether strong colors clip at +2.

## 7. Results, emulator (build raw-edit-saturation-2, label 2027.03.24)

sha256: `1ef7629b4318d3d7717cebfac8df358c47c0e5260918777622637edae851e392`, with Disable IBIS
`a41189090a3ce130f108520c3a178e07a9b99fe0b389ca4a47dfd74535d4ff85`. No camera has run this build. The results are verified in
the emulator.

| Check | Result |
|---|---|
| Kernel and segment 1 against raw-edit-sharpness-1 | 0 bytes differ. Against webcam-19 segment 1 has 13 changed bytes, all of them Sharpness's value records |
| hookcheck | pass for both images: 114 early-to-late transfers, 0 new |
| boot-test, update-path-test, free space | pass for both images |
| Menu comparison with webcam-19 | standard image 3,202 screens, Disable IBIS image 2,933: no screen differs. It does not open RAW Data Edit |
| `emulator/artbkt-test` | pass |
| Saturation, Sharpness and ART BKT cases, all start settings | 429 runs pass |
| The camera cases, rehearsed in the emulator with all start settings | 96 runs pass |
| All release cases of every feature | standard image: 2,402 pass in one run, and 4 skip because they need Disable IBIS. Disable IBIS image: 2,305 pass in the full run, and the other 101 in a second run of their files (see below) |
| The pair of the film simulation | it has its first value again after the preview, the saved JPEG, MENU, PLAY, the shutter button, a failed development and a power-off |
| Console comparison | the lines of p01 differ, as declared. The other 32 are the ones that webcam-19 changes too, so `test_console_as_stock` fails on this build as it does on webcam-19 |
| Reset and Mysets | Reset Basic and a Myset leave both values, Reset Full sets both to 0 |

The first full run of the release cases failed in 101 runs on each image. All 101 are the case differences that webcam-19 declares too, and
`docs/release-tests/raw-edit-saturation-2.json` did not declare them yet. It does now, and they pass.

On the standard image `color_strength` failed too, with three start settings: the lab stopped at 0x801E. The screen task calls
through an empty entry in a list of screen parts (0x7ECF3F7B). It depends on the moment of the MENU key, to 1 ms. With one
sequence of keys and 37 moments, webcam-19 stopped at three moments, raw-edit-sharpness-1 at three and this build at four (of 36).
So neither Saturation nor Sharpness is the cause. The case now presses MENU 50 ms later. Whether a camera can do this is
unknown.

Limits of the lab: it has no image hardware, so it shows the gains and not a picture. It takes no photo: "live view" and "the next
photo" are the image stage, run directly. It has no data cache either, so only a camera can show that the image stage reads
the scaled pair.

## 8. Strength (opacity of a film simulation): design, not built

The row would go from 0 to 10, with 10 = the full film simulation. It belongs to Custom1 and Custom2, as Saturation does.

**What must move.** A development with Kodachrome and one with Natural differ in the table memory in these numbers only
(V emulator): the matrix, the six-axis values, the two gains, the tone tables, the chroma curves and the 12-region table. The
look curve is the same. The film simulation's own numbers are in one block of 0x3200 bytes for each ART entry.

**Is 0 Natural?** The probe loaded a film simulation with neutral numbers: matrix 1, six-axis 0, gain 282, straight curves
(V emulator).

| Number | Against Natural |
|---|---|
| Matrix, gains, tone table in use | equal |
| Six-axis | two values are 0, Natural has 3 |
| Chroma curves | other bytes. Whether they give the same colors is unknown |
| 12-region table | off, Natural's is on |

So moving only the film simulation's own numbers does not end at Natural. For 0, the development has to take Natural's art code:
then it is a Natural development, and equal by construction (I). For 10, it has to use the block as it is, which is equal by
construction too (I). For 1 to 9, Natural's six-axis values, chroma curves and 12-region table are the other end of the
mix. The 12-region values are amounts, so they can be scaled by (10 - Strength) / 10 (I).

**How far is the middle from a real mix?** The camera model compared the picture with mixed numbers against the mix of the two
pictures, for the 47 film simulations (I). Mean dE2000 of all patches; the model has no 12-region stage at either end.

| Strength | Median film simulation | Its 95th percentile | Worst film simulation, mean |
|---|---|---|---|
| 1 | 0.13 | 0.40 | 0.97 |
| 3 | 0.29 | 0.78 | 2.70 |
| 5 | 0.38 | 1.00 | 3.60 |
| 7 | 0.35 | 0.86 | 3.34 |
| 9 | 0.17 | 0.44 | 1.74 |

These are the numbers of the new model. The shipped model gives 0.14, 0.30, 0.38, 0.35 and 0.17. The step is even: at 5 the
picture is 50 % of the way from Natural in the median film simulation, and 47 to 65 % in all. PX-100 Cold is the worst at 1 to 7
and Double-X at 9. Single colors can be 12 to 37 dE off. Both models are wrong for near-black colors with a raised tone curve,
so the largest values are uncertain.

**Mechanism to build.** RUN (section 4) already stands around the development of a slot. It can save the numbers of the entry's block,
mix them with Natural's, and put them back after it. The block is 0x3200 bytes, so this needs as much free RAM for the copy, or a second block
and pointers to it. Open: that RAM, the 12-region table for one development, and the filters of Olympus, whose effects have no
such numbers. The row should work for film simulations only.

RUN multiplies the pair that it finds, so Saturation works on the mixed gain when Strength changes the block first.

## 9. Noise Filter: it is a value of each slot already

It does not only follow the camera's own menu setting. Each slot has its own row, in Olympus's firmware too. In English:

1. ▶, then a RAW picture on the screen. OK opens the menu "RAW".
2. RAW Data Edit, OK. The list has Current, Custom1, Custom2 and ART BKT.
3. DOWN to Custom1 or Custom2, then RIGHT. The slot's rows open at the right edge, the first one is the picture size.
4. DOWN to the icon "NF". It is the row after Sharpness and Saturation, before the color space. The line above the values reads "Noise Filter".
5. LEFT or RIGHT chooses OFF, LOW, STD or HIGH.
6. OK makes the preview, then Yes saves the JPEG. MENU goes back to the list.

| Checked by key presses (V emulator) | Setting 517 | Setting 518 | Setting 143, the camera's menu |
|---|---|---|---|
| Start | Standard | Standard | Standard |
| Custom1: RIGHT, then LEFT twice | High, then Low | Standard | Standard |
| Custom2: RIGHT, then LEFT twice | Low | High, then Low | Standard |

[Current] uses setting 143. A slot does not (V code).

It works with a film simulation too. The probe developed one RAW with Custom1 at each of the four values, for Kodachrome and for
Natural. The value arrives in the parameter block, and the same numbers of the image stages change for both, by the same amounts
(V emulator): 0x60504BFA is 11284, 8734, 6184 and 5419. Nothing has to be built. The strength in a picture is not measured (U), and
the probe used one ISO.
