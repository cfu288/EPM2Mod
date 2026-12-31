# Film simulations from LUTs with one score and Natural's 12-region table (2026-12-30, 31)

Evidence labels: V (verified: computed here, read from camera pictures, or run in the emulator), I (inferred), and U (unknown). The new firmware build has not yet been tested on the camera.

## 1. Test plan

### What a photographer gets

A LUT (lookup table) defines a color grade, and the tool fits a camera film simulation to match it, saving the result into a look pack for the camera's 12 ART entries.

1. When I fit a film simulation to a LUT, my photographs look closer to the LUT than they do with the current tool, and none look worse.
2. When I photograph neutral grays, they show no color cast that is not in the LUT and no colored steps near black.
3. When I photograph trees and grass, their greens match the LUT instead of shifting toward yellow.
4. When I install a film simulation from the new tool on a camera running older firmware, it still works and looks about as good as a current fit.
5. When I load an older look pack (from before this change) onto the new firmware, my pictures look the same as before.
6. When an ART entry is restored to its built-in Olympus filter, the filter looks just as Olympus made it.
7. When I fit a LUT on the website, the process takes no longer than it does today.

### Limits

"Photo score" measures color error: it is the root mean square of CIEDE2000 with kL = 2.3 across the pixels of test photographs ([study](../2026-12-30-lut-score/NOTES.md)), where lower is better. A difference of 1.25 is what half of human observers can see. The fitter trains on the even-numbered photographs of COCO val2017, and validation checks the odd-numbered ones.

| Story | Check | Limit |
|---|---|---|
| 1 | Photo score of each of the 24 LUTs | Not above today's fit |
| 2 | Mean a\*, b\* miss of the near-grays and of the gray ramp, each LUT | At most 0.5 above today's, and below 1.25 |
| 2 | Largest step between two neighbors of the gray ramp above the LUT's own step | At most 2.5, or today's if that is larger |
| 3 | Photo score of foliage | Median below today's |
| 4 | Photo score with the table off | At most 0.25 above today's |
| 5, 6 | Flag and table after each step of `flag_life.py` | As written there |
| 7 | Seconds in the browser, same computer, one fit at a time | Not above today's |

### Where the checks run

| Check | Command |
|---|---|
| Scores of the 24 LUTs, computer | `web_fits.py`, then `judge_new.py` |
| Website and command line give the same fit, computer | `cli/tests/component/test_lut_parity.py` |
| Table chosen for each entry, sRGB and Adobe RGB, emulator | `emulator/filmcheck.py natural-regions-1` |
| Life of the flag, emulator | `flag_life.py natural-regions-1 WORKDIR` |
| ART BKT development and its Debug Log records, emulator | `develop_event.py natural-regions-1 WORKDIR` |
| Start, update path, free space, hooks | `epm2mod build make natural-regions-1`, `tools/freespace.py`, `emulator/hookcheck.py` |
| The camera's own pictures | `camera_check.py` (section 6) |

## 2. How a film simulation keeps the table

In the camera's firmware, a selector assigns each ART filter code a descriptor that specifies whether to use a 12-region color table (such as Natural's). Custom film simulations currently use a descriptor with that table turned off. A look pack alone cannot change this because no value from a look pack record reaches the selector (V, code reading), so a firmware change is required.

- **Look pack.** Byte 161 of a color record was previously reserved and set to 0. Now, setting it to 1 means "keep Natural's table". The look pack format version stays the same.
- **New pack on older firmware.** The older loader copies only 97 bytes and ignores byte 161, so the table remains off. The film simulation still works, just without the improved foliage color.
- **Old pack on new firmware.** Byte 161 is 0 in existing packs, so the table stays off and pictures do not change.

## 3. The firmware change `natural-regions`

This firmware patch is based on `next-release-3` and places no code in segment 1 or in the kernel range.

| Part | Place |
|---|---|
| `HAS_TABLE` and the end of the off case, 58 B | 0x7E9BA2D8, in the bytes of the `sdk api` handler p02 of the PENPAL accessory |
| The case and the art codes, 56 B | 0x7E9BA868, handler p12 |
| Hook | 0x7ECB0B78, the case that all film simulations use |
| Loader | copies 98 bytes in place of 97 (one byte at 0x7EE40BCA) |
| Flag | the byte after the chroma curves in the entry's RAM block: 0x7E4D4091 + 0x3200 × (ART − 1) |
| Debug Log | event `film_regions` (3878): code, natural |

The owner allows using handlers p01 to p34. None of the specs for `next-release-3`, `raw-edit-saturation`, or `raw-edit-colors` modify these bytes (V, comparison of the specs). Only the Debug Log's build id appears in more than one spec, and each generator writes it anew.

The helper `HAS_TABLE` takes an art code in register d0. It returns a non-zero value in d0 when the entry is a film simulation that keeps the table (or 0 otherwise), returns the code in d1, and modifies registers a0 and a1.

**Life of the flag (V, emulator, `flag_life.py`).** When a new look pack omits a record for an entry, that entry reverts to its Olympus filter, but its flag byte in RAM keeps its previous value until the next start. To handle this, `HAS_TABLE` also checks that the entry currently holds a film simulation. Loading a pack with byte 161 = 0 for an entry clears the flag, and after a start the flags match the stored pack. Restoring the camera loads the previous pack through the same path (I, code reading).

**A mistake that the emulator found.** The first version of the hook case called `HAS_TABLE` without saving the register MDR. Because the worker routine returns via MDR, the camera would have hung.

## 4. The fitter

The fitter optimizes camera color settings so that a film simulation matches a target LUT:

- **One score.** Each color patch is weighted by the share of pixels in real photographs that have its color. The previous hand-set weights, robust loss, and Portra starting point are gone.
- **The table where it helps.** For each LUT, the fitter runs once without Natural's table and once with it, then keeps whichever result achieves the better score. There is no option for the user.
- **Gray limit.** Among candidate fits whose mean miss on neutral grays is below 1.25, the lowest photo score wins. If none passes that limit, the smallest gray miss wins. Because overall photo fidelity says nothing about color casts, gray accuracy is enforced as a limit rather than a weight.

### Results

All values come from the camera model, not from camera pictures (V in the model). The photo score uses the odd photographs, which no fit saw. "22 LUTs" leaves out Superia and PX-70, which each have a problem of their own (below).

Which change does what, in a first run with the Python fitter (22 LUTs):

| Fit | Photo score, median | Worst | Foliage, median | Better / worse than today |
|---|---|---|---|---|
| Today | 1.57 | 3.40 | 2.78 | |
| New score only | 1.42 | 2.48 | 2.14 | 21 / 1 |
| Table only | 1.56 | 3.19 | 2.33 | 9 / 13 |
| Both, table always on | 1.41 | 2.66 | 1.68 | 17 / 5 |
| Both, table where it helps | 1.24 | 2.48 | not computed | 22 / 0 |

The table always on makes five LUTs worse because it turns muted greens by up to 18 degrees. A LUT that takes most color out does not want that: Polaroid PX-100UV+ goes from 0.49 to 1.65.

The fitter as it ships (the website's code, 80 evaluations, the model with the jump at −1.25), median / worst of 22 LUTs:

| | Today | New | New pack on older firmware |
|---|---|---|---|
| Photo score | 1.52 / 3.38 | 1.29 / 2.36 | 1.49 / 2.43 |
| Near-grays, a\*b\* | 0.61 / 1.10 | 0.63 / 1.18 | 0.64 / 1.19 |
| Gray ramp, a\*b\* | 0.26 / 1.09 | 0.39 / 1.17 | 0.39 / 1.17 |
| Step of the gray ramp above the LUT's | 1.05 / 2.66 | 1.06 / 1.93 | 1.06 / 1.93 |
| Skin | 1.06 / 2.68 | 1.02 / 2.38 | 0.93 / 2.38 |
| Foliage | 2.78 / 4.47 | 1.65 / 3.45 | 2.64 / 4.13 |
| Sky | 1.28 / 5.63 | 0.92 / 2.81 | 0.97 / 2.79 |
| Largest step between neighbors | 2.49 / 10.97 | 2.35 / 9.18 | 2.35 / 9.18 |
| LUTs better / worse than today | | 22 / 0 | 15 / 7 |

No LUT changes by more than 1.25. Of all photographs and LUTs, 2.7 % get better by more than 1.25 and 0.1 % get worse by more than that. The table is on for 13 of the 22. The largest rise on older firmware is 0.15 (faded-matte). PX-70 goes from 1.55 to 1.12, and Superia from 2.94 to 2.53.

### Superia

For Superia, no fit passes the 1.25 gray limit. This is not because the camera cannot reproduce those grays—a fit to the grays alone reaches 0.99 (`gray_reach.py`, V)—but because grays and other colors compete for the same tone curves. Superia is therefore a stated exception: its overall photo score still improves.

### colour-pop-red

This test LUT, which keeps only red, is not one of the 24. Its photo score improves from 3.34 to 3.00, but its light grays come out 4 L\* darker than in the LUT (V in the model). With today's fit they are right. The camera cannot take the color out of everything but red, and the fit trades the light grays for the other colors. The website shows its note that the highlights are darker than in the LUT. No rule covers the lightness of light grays. `test_lut_corpus.py` has higher limits for this LUT and for the highlights of a few others.

### Colors just below 0

A LUT that lifts black produces tone curves that start far above 0. Because the camera applies these curves using the sign of the input value, a channel below 0 jumps abruptly from bright to dark. Two things follow:

- **PX-70.** The solver has no slope across the jump and can stop on the wrong side. Starting with the LUT's saturation avoids this, improving the score from 1.55 → 1.12.
- **Green stripes near black in PX-680.** Only the software model showed these stripes, not the camera. In the camera's pictures from the comparison run, a channel at −0.07 or −0.15 looks like its neighbors (V). Across 576 dark colors from 18 fits, placing the model's jump at 0 misses the camera output by 14.6 codes, whereas placing it at −1.25 cuts the error to 6.4 codes, the lowest of 11 tested places (V, `below_zero.py jump`). Below −2, the jump is real, occurring in 94 % or more of the colors. Since the predicted stripes were at −0.5, the model now places the jump at −1.25. The camera run includes PX-680 with the gray ramp, because the comparison run did not contain the ramp itself.

Real shadows have noise, which can push single pixels below −1.25. This happens with today's fits as well, and how visible it is remains unknown (U).

### Checks on the firmware (V, emulator)

- `natural-regions-1`: the free-space check, `hookcheck.py`, `filmcheck.py`, `boot-test`, `update-path-test` and `flag_life.py` pass. The Disable IBIS variant passes `epm2mod build check`.
- `develop_event.py`: ART BKT develops 3 JPEGs, and the log has code 79 with natural = 1 and code 75 with natural = 0. The firmware reads the setting Debug Log while a menu opens, so the camera script opens a menu after it writes the setting.
- A trial build of `raw-edit-colors-1` (commit `9a4df170e`) with this spec on top passes the free-space check, `hookcheck.py`, `filmcheck.py` and `boot-test`. That branch does not call `HAS_TABLE` yet, and it was not on `next-release-3` at that commit. The merged release build needs the same checks again.

## 5. Time

Measured in Chromium with the built website on the desktop computer, one fit at a time, two rounds of each version, while other work ran on the computer (V). The seconds are those of the page's worker.

| LUT | Today | New |
|---|---|---|
| velvia-like | 42 | 24 |
| dimmed-white | 49 | 31 |
| teal-orange | 46 | 28 |
| cross-process | 21 | 25 |

The slowest fit is faster. cross-process takes 4 seconds longer, because today's fitter ends early on it.

What is cut to make room for the four fits: the neutral start and the Portra start, 300 evaluations per start down to 80, and the 1,804 patches with the rarest colors. With 160 evaluations the median score is 1.26 in place of 1.29. The one LUT with a clear gain is Elite, 1.64 in place of 2.00, for almost twice the time.

## 6. The camera run

`camera_check.py run` develops `PB130001.ORF` on the camera with two look packs, producing 13 JPEGs per pack unattended. It uses `run_camera.py` from the comparison run, which saves the camera's settings and look pack first and restores them at the end.

| Batch | Entries |
|---|---|
| 1 | A neutral film simulation with the table, the same without it; then today's and the new fit of Elite, PX-70, Superia, the LUT with the most foliage gain (identity) and faded-matte |
| 2 | Positive Film, the neutral one with the table again, then today's and the new fit of PX-680, Polaroid 690, FP-100c, teal-orange and BleachBypass |

The first entry of each batch is Natural. The pass/fail limits are constants in the script, written before any picture existed:

- For each color group, the camera agrees with the model within the limits of `data/films/lut-model-accuracy.json` (which also serves as the check for Positive Film).
- Each picture is nearer to the model for its own table state than to the opposite state.
- The neutral film simulation with the table enabled matches Natural within the model's predicted difference plus 0.5.
- The camera's pictures meet the limits of stories 1 and 2, with Superia's grays shown for inspection only.
- The Debug Log has a `film_regions` record with the right value for each entry.

To verify the test script itself, `camera_check.py self-check` runs the evaluation logic against made-up cameras. A correctly behaving camera passes, while all of the following fail: firmware without the flag, the table always on, today's and new fits swapped, green stripes near black, a cast of 4 codes, and a log without records.
