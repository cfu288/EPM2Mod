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
| A7 | [Current], ART BKT, live view and a new photo do not use the value, also after a development with it | emulator: the gains, no `raw_sat_use` event |
| A8 | A changed value makes a new preview. An unchanged one does not, and no pair of Sharpness and Saturation changes looks unchanged | emulator |
| A9 | The value stays after power-off. Reset Full sets 0 | emulator |
| A10 | The log shows the row, each stored value and each value in use | emulator: the decoded log |
| A11 | Sharpness works as in raw-edit-sharpness-1 | its own test cases |

## 3. The value

The camera multiplies the two color channels Cb and Cr by a pair of gains. The saturation stage 0x7E56DC71 chooses the pair
(V code). For a normal Picture Mode it takes the pair from a table of 11 steps, by the saturation in the parameter block. For
an ART entry, which is a film simulation or a filter of Olympus, it takes a fixed pair and ignores the saturation.

GAIN (0x7E799888) now multiplies that pair by (10 + Saturation) / 10. That is the size of Olympus's own steps:

| Gain at | -2 | -1 | 0 | +1 | +2 |
|---|---|---|---|---|---|
| Natural (Olympus's table) | 226 | 253 | 282 | 310 | 338 |
| Kodachrome | 226 | 254 | 283 | 311 | 339 |
| Kodachrome, of the value at 0 | 0.80 | 0.90 | 1 | 1.10 | 1.20 |

At +2, Vivid goes from 310 to 366, Tri-X from 157 to 188, Edgy Ember from 314 to 377, Pin Hole from 282 to 338, Watercolor
from 281 to 337, and Double-X stays 0 (V emulator, `raw-edit-saturation-1`).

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

## 4. No leak

- No table changes. GAIN reads the pair and changes two registers of the processor (V code).
- Table memory 0x60480000 to 0x60520000, Kodachrome at 0 against +2: only the two gains differ (0x60504454, and its copy), and
  the value itself (V emulator).
- At 0, this build against raw-edit-sharpness-1: only a counter (0x604DE9D8) and a byte that a call left on a task's stack
  (0x6048555D) differ, for Kodachrome and for Natural (V emulator). No number of an image stage differs.
- **A leak was found and closed.** ART BKT of RAW Data Edit, and ART BKT while shooting, change the Picture Mode of each frame
  but not the saturation. An ART entry got the saturation of the Picture Mode in use. The stage ignored it before. With GAIN
  alone, Tri-X had 188 instead of 157 when Natural was at +2. CURRENT and BRACKET now give an ART entry 0. RAW Data Edit is
  verified in the emulator, and ART BKT while shooting only by reading the code (I).
- In live view and photos, Olympus sets the saturation to 0 for each ART entry (V emulator).
- Monotone has no saturation in Olympus's menus. USE leaves it as it is: the numbers at +2 are those at 0 (V emulator).

## 5. The settings, the row and the code

- Setting 37 (tag 0x8461) is Custom1 and setting 583 (tag 0x8A51) is Custom2. Nothing on the camera uses them (V code). Both are
  0 by default. They are unsigned bytes, so -2 reads 254 and -1 reads 255. The row's tables hold these numbers, and the screen
  shows "-2" and "-1".
- 37 is in Reset Full's list already. 583 takes the place of 293 there, a setting that nothing uses.
- Rejected settings: 293 (default 60), 446 (default 1), 660 (a Myset writes it).
- The row stands after Sharpness and before Noise Filter. Its text is Olympus's "Saturation", in each menu language. Its pictures
  are those of Live Guide's Change Color Saturation. The selected one is larger and in full color, but not green as in the other
  rows: the firmware has no green one.
- The change check of the preview compares one number. CHECK adds Sharpness and 5 times Saturation to it, so each pair has its
  own number.
- Each setting needs a record of the values that it can take, and the table has no free one. VALUES gives 37 and 583 the record of
  632. It is on the path of settings without a record only. On the path of every lookup it changed the timing of the start, and
  boot-test failed.
- The spec `raw-edit-saturation` takes the place of `raw-edit-sharpness`. It has the code of Sharpness, byte for byte, at the
  same address. The tables and the code of the strip are in place of the PENPAL developer commands p03, p05 to p11, p32 and p33
  (segment 2). p13 to p31 stay as they are: `console-restore` gave them back.
- GAIN, BRACKET and VALUES are 100 bytes at 0x7E799888 (segment 1). They cannot be in segment 2: live view runs the saturation
  stage, and code of segment 1 may not jump to code that is loaded later. The bytes are a string pool that nothing reads. Six
  specs of webcam-19 have code there already.

Debug Log: `raw_sat_row` (the strip opened), `raw_sat_set` (a key set the value) and `raw_sat_use` (a development read it), each
with the setting and the value. There is no refusal: each value of the record is allowed.

## 6. Test plan

Emulator, `cli/tests/features/test_raw_saturation.py`: the keys and their limits, a film simulation, 0, the color gains at each
step, [Current], ART BKT with Natural at +2, a new preview with the log, and a restart.

Camera, no person, in the same file:

1. `test_film_simulation`: one RAW, Custom1 with a film simulation at -2, 0 and +2. Pass: the log and the maker note (tag 0x0503)
   have each value, and the mean distance of Cb and Cr from gray rises each time.
2. `test_custom2`: Custom1 has +2 and Custom2 has -1. Pass: the log and the JPEG of Custom2 have -1.

Only the camera can show how strong a step looks, and whether strong colors clip at +2.

## 7. Results, emulator (build raw-edit-saturation-1, label 2027.03.22)

sha256: `060e0432492abd61eeaa959e699fb6885228e7c9a2ed1789cc9bbd24f043c3e2`, with Disable IBIS
`f641ea7ff7aec3726e016975e0f3e7764a08abf9be38748515fae7ecd32f8b9c`. No camera has run this build.

| Check | Result |
|---|---|
| hookcheck | pass for both images: 114 early-to-late transfers, 0 new |
| boot-test, update-path-test, free space | pass for both images. The free-space check notes that the code area is new |
| Menu comparison with webcam-19 | standard image 3,202 screens, Disable IBIS image 2,933: no screen differs. It does not open RAW Data Edit |
| `emulator/artbkt-test` | pass |
| `test_raw_saturation.py`, all start settings | 253 runs pass |
| The two camera cases, rehearsed in the emulator with all start settings | 58 runs pass |
| All release cases of every feature | Disable IBIS image: 2,298 pass. Standard image: 2,294 pass, and 4 skip because they need Disable IBIS |
| Strip screenshots | the row shows "Saturation -2" to "Saturation +2", its picture and a bar with five steps. The other rows are as before |
| Console comparison | the lines of p32 and p33 differ, as declared, and those of Sharpness. The other 32 are the ones that webcam-19 changes too, so `test_console_as_stock` fails on this build as it does on webcam-19 |
| Reset and Mysets | Reset Basic and a Myset leave both values, Reset Full sets both to 0 |

Limits of the lab: it has no image hardware, so it shows the gains and not a picture. After two developments of one RAW, a third
one renders nothing there (`experiments/2026-12-30-raw-edit-sharpness/NOTES.md`, section 10), so the rehearsal does not prove
that the third development of the camera case works.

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

**Mechanism to build.** Copy the entry's block to a second block, mix it there with Natural's numbers, and point this one
development at the copy. The shared block does not change, so live view and the next photo keep the full film simulation. Open:
0x3200 bytes of free RAM, the pointers of the tone tables and the 12-region table for one development, and the filters of
Olympus, whose effects have no such numbers. The row should work for film simulations only.

GAIN multiplies the pair that it finds, so Saturation works on the mixed gain without a change.

## 9. Noise Filter: it works already

RAW Data Edit has the row Noise Filter (Off, Low, Standard, High) for each slot, settings 517 and 518, and [Current] uses the
camera's setting 143. Both write one value in the take context, +0x4052, which goes to +0x51 of the parameter block, as sharpness
does (V code).

The probe developed one RAW with Custom1 at each of the four values, for Kodachrome and for Natural. The value -2, -1, 0 or 1
arrives in the parameter block, and the same numbers of the image stages change for both, by the same amounts (V emulator).
0x60504BFA is 11284, 8734, 6184 and 5419. So Noise Filter works with a film simulation, and nothing has to be built. The strength
in a picture is not measured (U). The probe used one ISO.
