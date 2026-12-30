# Refine a LUT fit on the camera: plan (2026-12-30)

Command: `epm2mod lut refine LUT [LUT ...] -o DIR`. Without a camera, `lut convert` stays as it is.

## User stories

1. I have a LUT and my camera on the cable. I run one command and get a film simulation that is as close to my LUT as the camera itself can show, not only as the computer predicts.
2. I give up to 12 LUTs at once, and the camera develops them together.
3. I never get a film simulation that measured worse on my camera than the first one.
4. For each LUT I see how far the camera was from it before and after, for all colors, skin tones and grays.
5. When the run fails or I press Ctrl-C, my look pack and my settings are back, and I keep the film simulations measured until then.

## How it works

1. Fit each LUT with the camera model (`lutfit.fit_lut`, as `lut convert`).
2. Build a look pack of the LUTs that are not finished, each in the same ART entry in every round. Copy it and `PB130001.ORF` to the card, set the fixed settings of `lutcheck.DEVELOP`, develop with ART BKT, read the JPEGs, and put the card and the settings back (`lutcheck.run`, as `lut camera-check`). The card's look pack is copied to this computer before anything is written.
3. Read every patch (`testraw.read`). The target of a patch is the LUT applied to the Natural JPEG of the first development. It stays the same in every round.
4. The error of a fit is the mean of three group means in ΔE2000: all colors, skin tones, neutrals and grays. One number decides, so a gain in many natural colors cannot hide a loss in skin or grays.
5. Keep the measured fit with the lowest error, and write its fit file after every round. A round that measures worse is dropped, and that LUT is finished.
6. Fit again from the best measured fit. The prediction of a patch is the measured color, plus the model with the new values, minus the model with the old values. All three are colors before the chroma curves: the chroma curves of the old fit are undone on the measured color first (`fit_film2.py --anchor`). A patch with a channel at 2 or below or at 253 or above uses the model alone.
7. Develop again when the new fit predicts at least 0.05 less error. Stop after `--rounds` developments (default 3).

## Tests on the computer (deterministic, no camera)

| Test | Passes when |
|---|---|
| A made-up camera is the model with a fixed color bias | the measured error after the run is below half of the first error above the floor of a camera with no bias |
| A round measures worse | the result is the earlier fit, and that LUT is not developed again |
| A refit predicts too little gain | one development, no second round |
| The second development fails | the first fit files are written, the error reaches the user, and the card and the settings are as before (made-up camera of `test_lutcheck.py`) |
| `fit_lut` without an anchor | same numbers as before (`test_lut_parity.py`) |
| Every patch of a LUT clips | the refit is the fit of the model alone, with no error |
| Two LUTs, each with its own bias | each fit is corrected by the JPEG of its own ART entry |
| 13 LUTs, two LUTs of one name, a refused LUT | refused before the camera is touched |

The emulator does not run the image processor's color stages, so it cannot measure a color. The menu path that the emulator covers is that of `lut camera-check`, unchanged.

## Test on the camera

Build: any with ART BKT and Load Looks. The 12 test LUTs of `lut camera-check`, `--rounds 3`.

| Criterion | Passes when |
|---|---|
| A | the command ends with status 0 and writes 12 fit files |
| B | for each LUT the last measured error is at most the first |
| C | the median error over the 12 LUTs is lower after than before |
| D | in the second development, the measured error is within 0.10 of the predicted error for at least 10 of 12 LUTs |
| E | a settings backup before and after is the same, and `EPM2LOOK.BIN` has the same sha256 |
| F | no new picture is left on the card |

## Second opinion (agy, which saw only the goal and this plan)

Taken: the fit files are written after every round, the stop threshold is 0.05 in place of 0.02, status 1 does not pass criterion A, and the tests cover clipped patches and the JPEG of each ART entry. Already so, and stated more clearly above: the fixed settings, the copy of the test RAW, the look pack backup, and undoing the chroma curves. Not taken: a soft weight near clipping, because the rule of `fit_film2.py` converged on the camera for 31 film simulations.
