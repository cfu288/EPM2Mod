# Film simulations from LUTs with one score and Natural's 12-region table (2026-12-30, 31)

Evidence labels: V (verified: computed here, read from camera pictures, or run in the emulator), I (inferred), and U (unknown). The new firmware build has not yet been tested on the camera.

## 1. Test plan

### What a photographer gets

A LUT (lookup table) defines a color grade, and the tool fits a camera film simulation to match it, saving the result into a look pack for the camera's 12 ART entries.

1. When I fit a film simulation to a LUT, my photographs look closer to the LUT than they do with the current tool, and none look worse.
2. When I photograph neutral grays, they show no color cast that is not in the LUT and no colored steps near black, and light grays are as light as the LUT makes them.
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
| 2 | Mean difference (as in the photo score, lightness included) of the dark, middle, and light third of the gray ramp, and of the near-grays, each LUT | Below 1.25 |
| 2 | Mean lightness miss of the near-white grays (L\* above 85 in the LUT), each LUT | Below 2 L\*, from where the website says that highlights differ |
| 2 | Largest step between two neighbors of the gray ramp above the LUT's own step | At most 2.5, or today's if that is larger |
| 3 | Photo score of foliage | Median below today's |
| 4 | Photo score with the table off | At most 0.25 above today's |
| 5, 6 | Flag and table after each step of `flag_life.py` | As written there |
| 7 | Seconds in the browser, same computer, one fit at a time | Not above today's |

### Where the checks run

| Check | Command |
|---|---|
| Scores of the 24 LUTs, computer | `gray_rule.py fit`, then `gray_rule.py show` and `judge_new.py` |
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
- **Gray limits.** The mean difference of each third of the gray ramp and of the near-grays of photographs stays below 1.25, and the near-white grays stay within 2 L\*. The photo score cannot guard this, because light grays fill little of a photograph. At first, the fitter accepted 0.9 of each limit. Since the camera run it adds a measured margin (section 6).
- **A wall for the solver.** When the best fit misses a gray limit, the solver goes on from it with a cost that is exactly 0 up to 0.9 of each limit (margin included) and steep from there. It makes two runs, with a steepness of 300 and then 3,000. No other LUT is affected.

### Why the first gray rule was not enough

The first version of the fitter looked only at the a\*, b\* cast of the grays and chose among four fits. The light grays came out 4 L\* too dark for colour-pop-red and 8 L\* too dark for bright-desaturating. The mean difference over the ramp does not show this well: CIEDE2000 counts lightness less near white, so 4 L\* is about 1.2. The limit in L\* does.

Choosing among the four fits cannot repair it either (V, `gray_rule.py show … every`):

| Fit | colour-pop-red: score | Light third | Near-white L\* | bright-desaturating: score | Light third | Near-white L\* |
|---|---|---|---|---|---|---|
| Today | 3.34 | 0.25 | −0.1 | 1.78 | 0.13 | −0.4 |
| From the LUT | 3.01 | 0.89 | +3.2 | 1.43 | 1.97 | −8.5 |
| From the LUT, table | 3.00 | 0.90 | +3.3 | 1.32 | 2.04 | −8.7 |
| LUT's saturation | 3.09 | 0.88 | −2.3 | 1.45 | 1.92 | −8.3 |
| LUT's saturation, table | 3.00 | 1.01 | −4.0 | 1.31 | 1.90 | −8.1 |
| **With the wall** | **2.86** | **0.56** | **−1.6** | **1.42** | **0.47** | **−1.6** |

Five of the 27 LUTs need the wall: these two, teal-orange, Elite, and Polaroid Time Zero. Except for Elite, their light grays are still further from the LUT than today's fits, but no longer visibly so.

**The steepness hardly matters.** The light third and the photo score when the last run has a tenth, once, and ten times the steepness (V, the fitter with other values of `GRAY_WALL.steep`, each run going on from the one before):

| LUT | Light third, 300 / 3,000 / 30,000 | Near-white L\* | Photo score |
|---|---|---|---|
| bright-desaturating | 0.50 / 0.47 / 0.48 | −1.7 / −1.6 / −1.6 | 1.42 / 1.42 / 1.42 |
| colour-pop-red | 0.55 / 0.56 / 0.58 | −1.7 / −1.6 / −1.6 | 2.94 / 2.87 / 2.86 |
| Time Zero | 0.59 / 0.59 / 0.59 | −1.6 / −1.6 / −1.6 | 0.91 / 0.91 / 0.91 |
| teal-orange | 1.01 / 0.84 / 0.83 | 0.0 / 0.0 / 0.0 | 2.31 / 2.39 / 2.40 |
| Elite | 1.21 / 1.09 / 1.08 | 0.0 / −0.4 / −0.2 | 1.73 / 1.80 / 1.94 |

The path does matter. A single run that starts at 3,000 or more often stops before it converges: bright-desaturating then ends at 1.67. At 300 alone, the near-grays of teal-orange stay at 1.28, over the limit. That is why there are two runs.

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

The fitter as it ships (the website's code, 80 evaluations per run, the model with the jump at −1.25), median / worst of 22 LUTs:

| | Today | New | New pack on older firmware |
|---|---|---|---|
| Photo score | 1.52 / 3.38 | 1.35 / 2.39 | 1.50 / 2.45 |
| **Light third of the gray ramp** | 0.24 / 1.26 | 0.49 / 1.09 | 0.49 / 1.09 |
| **Lightness of the near-white grays, L\*** | 0.21 / 1.09 | 0.51 / 1.64 | 0.51 / 1.68 |
| Middle third | 0.25 / 0.95 | 0.50 / 1.01 | 0.50 / 1.01 |
| Dark third | 0.41 / 1.01 | 0.58 / 1.01 | 0.57 / 1.01 |
| Near-grays of photographs | 0.66 / 1.23 | 0.72 / 1.19 | 0.74 / 1.21 |
| Near-grays, a\*b\* | 0.61 / 1.10 | 0.63 / 1.16 | 0.64 / 1.16 |
| Gray ramp, a\*b\* | 0.26 / 1.09 | 0.39 / 1.06 | 0.39 / 1.06 |
| Step of the gray ramp above the LUT's | 1.05 / 2.66 | 1.06 / 1.93 | 1.06 / 1.93 |
| Skin | 1.06 / 2.68 | 1.02 / 2.03 | 0.93 / 2.03 |
| Foliage | 2.78 / 4.47 | 1.65 / 3.64 | 2.82 / 4.23 |
| Sky | 1.28 / 5.63 | 0.91 / 2.81 | 1.00 / 2.79 |
| Largest step between neighbors | 2.49 / 10.97 | 2.43 / 9.18 | 2.45 / 9.18 |
| LUTs better / worse than today | | 22 / 0 | 15 / 7 |

No LUT changes by more than 1.25. Of all photographs and LUTs, 2.7 % get better by more than 1.25 and 0.1 % get worse by more than that. The table is on for 13 of the 22. The largest rise on older firmware is 0.15 (faded-matte). PX-70 goes from 1.55 to 1.12, and Superia from 2.94 to 2.38.

### Superia

Superia meets the new gray limits, which today's fit does not (dark third 1.25 → 1.06, light third 0.81 → 1.02). Its a\*, b\* cast alone grows from 1.13 to 1.54 on the ramp, over story 2's limit. A fit to the grays alone reaches 0.99 (`gray_reach.py`, V), but grays and other colors compete for the same tone curves. Superia stays a stated exception.

### The old limits of `test_lut_corpus.py`

This test fits the 15 test LUTs on made-up tone tables. Its limits are the values of the fitter of 2026-12-13 plus a small margin, so today's fitter passes all of them. They count each patch the same, while the new score counts the colors of photographs. The new fitter is over 25 of the 120 limits, on 9 LUTs:

| LUT | Over its limit: new value (limit) |
|---|---|
| bleach-bypass | highlights 0.33 (0.15), neutrals 0.23 (0.18), saturated 1.78 (0.74), gray L\* 0.52 (0.31), red clip 2.68 % (1.00) |
| bright-desaturating | highlights 0.66 (0.16), neutrals 0.50 (0.20), saturated 1.24 (0.91), gray L\* 1.05 (0.35) |
| colour-pop-red | natural 2.52 (1.13), skin 2.42 (1.06), highlights 1.85 (0.37), neutrals 2.15 (0.73), saturated 8.45 (4.37), gray L\* 1.66 (0.34) |
| split-tone | highlights 0.21 (0.14), gray L\* 0.34 (0.30), bright warm 1.27 (0.64) |
| hue-rotate-20 | neutrals 0.23 (0.19), saturated 1.91 (1.25) |
| teal-orange | highlights 0.90 (0.80), saturated 5.04 (4.33) |
| dimmed-white F-Log2C | bright warm 1.23 (0.89) |
| velvia-like | saturated 0.66 (0.43) |
| vivid | bright warm 3.87 (3.49) |

With the first gray rule, colour-pop-red had highlights 2.96 and gray L\* 4.60. The old limits stand in the test again, and `OVER` lists these 25 values one by one. The test does not accept a raised limit of 2 L\* or more for light grays.

### The strong colors behind two of the raised limits

`strong_colors.py` names the colors of the "saturated" values above (V in the model). A strong color has a chroma of 30 or more in the LUT's result.

- **colour-pop-red, 8.45.** The test has one such color, a light pink-red: Natural 231, 95, 112; LUT 199, 117, 123; new fit 195, 143, 140. In photographs, red is closer to the LUT than with today's fit.
- **bleach-bypass, 1.78.** The test has five patches (four different colors), all pink to purple-red. In photographs the strong colors together are as close as before. Pinks and cyan to blue are further away, but each fills 0.19 % of the pixels.

| Photographs that no fit saw | Share of the pixels | Error, today → new | Chroma: LUT, today, new |
|---|---|---|---|
| colour-pop-red, all strong colors | 1.30 % | 17.09 → 10.88 | 48, 11, 22 |
| colour-pop-red, red | 1.20 % | 17.40 → 11.09 | 49, 11, 22 |
| colour-pop-red, pink to red | 0.02 % | 14.04 → 7.87 | 38, 12, 26 |
| bleach-bypass, all strong colors | 6.85 % | 1.28 → 1.26 | 40, 40, 40 |
| bleach-bypass, red | 0.96 % | 1.45 → 1.53 | 44, 43, 46 |
| bleach-bypass, pink to red | 0.19 % | 1.77 → 2.51 | 41, 41, 43 |
| bleach-bypass, cyan to blue | 0.19 % | 1.89 → 2.83 | 35, 34, 35 |

Per photograph, the strong colors of colour-pop-red get closer in all 743 of the 2,500 photographs that have them. The new fit keeps about twice the red of today's fit, but still less than half of the LUT's. The camera cannot take the color out of everything but red.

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
| velvia-like | 40 | 26 |
| dimmed-white | 45 | 32 |
| teal-orange (wall) | 41 | 45 |
| cross-process | 19 | 25 |
| bright-desaturating (wall) | 78 | 43 |
| colour-pop-red (wall) | 60 | 51 |

The slowest fit is faster. cross-process takes 6 seconds longer, because today's fitter ends early on it. teal-orange takes 4 seconds longer, because the two runs with the wall add to its four fits.

What is cut to make room for the four fits: the neutral start and the Portra start, 300 evaluations per start down to 80, and the 1,804 patches with the rarest colors. Before the gray limits, with 160 evaluations the median score was 1.26 in place of 1.29. The one LUT with a clear gain was Elite, 1.64 in place of 2.00, for almost twice the time.

## 6. The camera run

`camera_check.py run` develops `PB130001.ORF` on the camera with two look packs, producing 13 JPEGs per pack unattended. It uses `run_camera.py` from the comparison run, which saves the camera's settings and look pack first and restores them at the end.

| Batch | Entries |
|---|---|
| 1 | A neutral film simulation with the table, the same without it; then today's and the new fit of Elite, PX-70, Superia, the LUT with the most foliage gain (identity) and colour-pop-red |
| 2 | Positive Film, the neutral one with the table again, then today's and the new fit of PX-680, bright-desaturating, Polaroid 690, FP-100c and teal-orange |

The first picture of each batch is Natural. `PB130001.ORF` contains the gray ramp, so each entry shows its light grays. The pass/fail limits are constants in the script, written before any picture existed:

- For each color group, the camera agrees with the model within the limits of `data/films/lut-model-accuracy.json` (which also serves as the check for Positive Film).
- Each picture is nearer to the model for its own table state than to the opposite state.
- The neutral film simulation with the table enabled matches Natural within the model's predicted difference plus 0.5.
- The camera's pictures meet the limits of stories 1 and 2, with Superia's grays shown for inspection only.
- The Debug Log has a `film_regions` record with the right value for each entry.

To verify the test script itself, `camera_check.py self-check` runs the evaluation logic against made-up cameras. A correctly behaving camera passes, while all of the following fail: firmware without the flag, the table always on, today's and new fits swapped, green stripes near black, a cast of 4 codes, light grays 4 L\* too dark, and a log without records.

Before the run, on 2026-12-31, three faults were found and fixed. No picture existed, and no limit changed.

- The look packs of the first kit had the table off in every entry, because `lutcheck.pack` left out `natural_regions`. `epm2mod lut camera-check` had the same fault. The script now compares each pack with its list of names (V).
- `run_camera.py` stopped when the card had a `LUTC9999.ORF` from another run. It now removes that file. It opens live view before it deletes, and it puts the settings and the look pack back also when another step fails (V, on a made-up camera).
- Through an 8-bit JPEG, the model's own pictures of Elite miss two gray limits: the gray ramp reads 1.27 (limit 1.25), and the light grays read 1.34 (limit 1.28). The exact values are 1.06 and 1.09. A miss of this size on the camera is rounding.

### Results of the first camera run, 2026-12-31

The run used the build raw-edit-colors-4 (Disable IBIS) and the 10 LUTs of the table, plus Positive Film and the neutral film simulations. All values below are from the camera's pictures (V, camera). The photo score is lower with the new fit for all 10 LUTs.

| LUT | Photo score, today → new | Near-grays, a\*b\* | Gray ramp, a\*b\* | Light third | Near-white L\* |
|---|---|---|---|---|---|
| Elite | 2.00 → 1.78 | 0.92 → **1.30** | 1.08 → **1.41** | 1.40 → **1.57** | 0.07 → 0.46 |
| PX-70 | 1.15 → 1.00 | 0.69 → 0.57 | 1.02 → 0.75 | 0.56 → 0.42 | 0.37 → 0.32 |
| Superia | 2.37 → 1.75 | 2.07 → 2.16 | 1.76 → 1.68 | 1.30 → 1.09 | 0.77 → 0.35 |
| identity | 1.11 → 0.75 | 0.25 → 0.31 | 0.04 → 0.10 | 0.04 → 0.14 | 0.08 → 0.55 |
| colour-pop-red | 3.30 → 2.78 | 0.49 → 0.54 | 0.44 → 0.42 | 0.52 → 0.60 | 0.15 → 1.62 |
| PX-680 | 2.02 → 1.52 | 0.87 → 0.90 | 0.83 → 0.91 | 0.78 → 0.93 | 0.38 → 0.10 |
| bright-desaturating | 1.73 → 1.26 | 0.68 → 0.68 | 0.16 → 0.26 | 0.17 → 0.49 | 0.40 → 1.62 |
| Polaroid 690 | 1.62 → 1.28 | 0.75 → 0.78 | 0.72 → 0.76 | 0.82 → 0.88 | 0.44 → 0.35 |
| FP-100c | 3.26 → 2.27 | 1.14 → 0.88 | 1.41 → 0.96 | 1.59 → 1.11 | 1.11 → 1.55 |
| teal-orange | 2.65 → 2.48 | 1.08 → 1.13 | 0.76 → 0.92 | 0.88 → 1.18 | 0.03 → 0.02 |

Four limits failed. Three are the values of Elite in bold (limits 1.25, 1.25 and 1.40). Rounding explains only part of them. The fourth is today's fit of FP-100c: its distance to the model with the table off is 0.77 of that with the table on (limit 0.75). All other limits held, including those of Positive Film, the neutral film simulations and the `film_regions` records.

### A margin for the camera's grays

The fitter reads grays from the model, and the camera's grays are further from the LUT. Camera minus model, over today's and the new fits of the 10 LUTs (n = 20, V, camera):

| | Dark third | Middle third | Light third | Near-grays | Near-white L\* |
|---|---|---|---|---|---|
| Mean | 0.17 | 0.17 | 0.26 | 0.15 | 0.05 |
| 95th percentile | 0.47 | 0.33 | 0.50 | 0.37 | 0.15 |
| Largest | 0.62 | 0.53 | 0.54 | 0.40 | 0.16 |

The fitter now adds the 95th percentile to each predicted miss, and the sum must stay below the limit. This replaces the factor of 0.9. The rule was chosen before any new score, and it is the same for every LUT. It changes 8 of the 27 fits (V in the model, photographs that no fit saw):

| LUT | Photo score: today, before the margin, with it | Light third, before → with it | Largest gray value with the margin (limit 1) |
|---|---|---|---|
| Elite | 2.02, 1.79, 1.80 | 1.09 → 1.06 | 1.25 |
| Superia | 2.94, 2.38, 2.34 | 1.02 → 0.83 | 1.13 |
| teal-orange | 2.57, 2.39, 2.46 | 0.84 → 0.81 | 1.19 |
| colour-pop-red | 3.34, 2.86, 2.88 | 0.56 → 0.60 | 0.90 |
| bright-desaturating | 1.78, 1.42, 1.41 | 0.47 → 0.52 | 1.00 |
| velvia-like | 1.76, 1.51, 1.49 | 0.29 → 0.26 | 0.99 |
| Time Zero | 1.00, 0.91, 0.88 | 0.59 → 0.58 | 0.91 |
| TensionGreen4 | 1.83, 1.55, 1.52 | 0.84 → 0.65 | 0.92 |

Over the 22 LUTs of section 4, the photo score is 1.35 / 2.46 (median / worst) with the margin, and 1.35 / 2.39 before it. None of the 8 is worse than today's fit. mono-red-filter is (0.42 → 0.44), but the margin does not change it.

**Three LUTs cannot reach the margin.** A fit to the grays alone, with no other color counted, still has these values (V in the model): Elite 1.08 in the light third, teal-orange 0.93 in the dark and 0.95 in the middle third and 0.94 in the near-grays. Superia only just reaches the limit there. The camera's color stages set this floor, not the solver. Elite is therefore expected to miss its light grays again (I).

The margin costs strong colors in two LUTs of `test_lut_corpus.py`. Four values in `OVER` went up: colour-pop-red skin 2.42 → 2.73 and saturated 8.45 → 10.20, teal-orange skin 0.64 → 0.98 and saturated 5.04 → 5.49.

The second kit (`camera_check.py kit … 2`) has three batches: the 8 changed LUTs, the LUTs of `OVER` that no run had, and four more to fill the last look pack. Through an 8-bit JPEG, the pictures of the model itself miss one of its limits: the light third of Elite, 1.32 (limit 1.28).

## 7. For later

`epm2mod lut tune` still ranks settings by the older group scores (mean ΔE2000 with kL = 1 on all patches), not by the photo score and the gray limits that the fitter uses.
