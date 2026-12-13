# LUT fit: reported problems, the fix, and a camera run to check it (2026-12-12)

Labels: V (verified here by code or a run), I (inferred), U (unknown), [C] (camera).

## 1. Why

Photographers on a community Discord used the site's "Create a film simulation from a LUT" tool to fit Fujifilm GFX 55 LUTs (created for F-Log2C and first converted to sRGB). They reported a harsh highlight roll-off (which they fixed by hand-editing the .cube), faintly pink highlights with Classic Chrome, red that clips easily along with saturated red, orange, and yellow that look neon, and Velvia coming out worst among ten LUTs (with Eterna and Eterna Bleach Bypass performing best).

## 2. Causes

The fitter (`web/packages/ui/src/lib/lut/fit.ts`, and its twin `web/scripts/fit_lut_lm.py`) fits the colour stages to the result of applying the LUT to stock Natural's JPEG of each test patch. The runs below use `fit_lut` on the real model data with the firmware's tone tables (V), and on the mock camera in `fit.test.ts` (V).

| Symptom | Cause | Fixable in the fit |
|---|---|---|
| Harsh roll-off | V: Starting from neutral tone curves (and the Portra starting point), the fit fails to reach a LUT whose white point is below 255. A LUT with white at 229/255 ended with near-white grays 2.6 L* too light (real tables, all patches) and 1.1 L* too light (mock camera, test subset). | Yes: §3 |
| Pink highlights | V: A LUT that tints its highlights pink (Δa* +3 at white) is fitted with that same tint (highlight ΔE 0.8, real tables). I: Classic Chrome's own highlights turn pink after the F-Log2C to sRGB conversion; U: the user's file. | No change needed |
| Neon red, orange, yellow | V: The camera's saturation controls (gain, six-axis, chroma curves) apply uniformly across all lightness levels. A LUT that reduces saturation in bright colours ends up with bright warm colours +5 C* too saturated and dark ones −3.7. | No: pipeline limit |
| Velvia worst | V: A Velvia-like LUT (×1.6 saturation, contrast) drives the gain to its upper limit (393 = 1.5) on the real tables. | Partly: §3 helps on the mock camera, not on the real tables; the page now says so (§3) |

The test RAW already covers these cases (V, `data/films/lut-model.json`, using targets from Natural's JPEG): 170 bright saturated warm patches (L* > 65, C* ≥ 50; 116 with a channel at 250 or more), 70 tinted near-whites (L* > 90), and 115 dark saturated patches (L* < 35, C* ≥ 30; 29 of them warm). Most of the bright warm patches are gamut-edge patches (kind 10, fit weight 0.25, excluded from the score), leaving only 28 scored. No new synthetic RAW is needed for the fit, though a scored group for them would be.

## 3. The fix

- **A third starting point from the LUT's own grays** (in both fitters, keeping parity: `cli/tests/test_lut_parity.py` passes). The tone curves are initialized by applying the LUT to grays, and the fit keeps whichever starting point achieves the lowest cost. A fit now makes at most 1,000 evaluations instead of 700.
- **Highlights in the score**: adds the "Highlights" group (target L* above 85).
- **Two notes on the result**: shows "Highlights come out lighter (darker) than in your LUT" when near-white grays miss by 2 L* or more, and "The camera cannot change colors as strongly as your LUT does" when the gain or a six-axis value reaches the end of its range.

Raising the robust loss's `f_scale` (to 10 or 30) or excluding the gray ramp from the robust loss also fixed the roll-off, but made other LUTs worse (Classic Neg. near-white grays went from 0.46 → 1.28 ΔE and skin from 2.22 → 2.60; cross-process skin went from 0.90 → 1.60), so both were dropped (V, from the same runs as below).

Before and after on the real tables across all patches, comparing the two-start site fit against the three-start fit (`fit_lut_lm.fit_lut`, fast off), measured as mean ΔE2000 against the LUT target (V):

| LUT | Natural colours | Skin | Near-white gray L* shift |
|---|---|---|---|
| Nostalgic Neg. (Fujifilm Camera Profiles) | 1.37 → 1.34 | 2.09 → 1.94 | −0.3 → −0.2 |
| Classic Neg. | 1.15 → 1.16 | 2.22 → 2.18 | +0.2 → 0.0 |
| Bleach Bypass | 0.92 → 0.88 | 1.71 → 1.66 | +0.4 → 0.0 |
| dimmed white (exp) | 0.85 → 0.81 | 1.12 → 0.71 | +2.6 → −0.2 |
| chrome-like (×0.7 sat) | 0.82 → 0.72 | 0.76 → 0.64 | +1.0 → −0.3 |
| cross-process | 0.69 → 0.69 | 0.90 → 0.62 | −0.5 → −0.6 |
| Velvia-like | 1.63 → 1.63 | 0.76 → 0.76 | 0.0 → 0.0 |
| 11 others (identity, vivid, teal-orange, split-tone, faded-matte, …) | within ±0.05 | within ±0.06 | within ±0.1 |

The catalogue's three Fujifilm fits are camera-checked variants (`../2026-12-07-fuji-films/NOTES.md` §9) and are not refitted. The other 32 film simulations come from `fit_film2.py`, which this change does not touch, so the previews and the default look pack do not change.

Tests (failing before the fix, passing after; run on the mock camera using every gray-ramp patch and every 64th other patch):

| Test | Before | After |
|---|---|---|
| `fit.test.ts` dimmed white: near-white L* shift < 0.5 | 1.1 (fails) | 0.0 |
| `fit.test.ts` Velvia-like: natural and skin < 0.8 | 1.44 / 1.36 (fails) | 0.51 / 0.19 |
| `fit.test.ts` pink highlights, bright-desaturating: highlights < 0.5 | pass | pass |
| `fit.test.ts` more saturation than the camera gives: note | no such note | pass |
| `test_lut_symptoms.py` (Python twin) dimmed white | 1.1 (fails) | 0.0 |

## 4. Open

- U: How the fix looks on the camera. The run in §5 will settle this.
- I: Fujifilm's local tone mapping (gradation) has no corresponding global stage on the E-PM2.

## 5. Camera run (designed, not run)

The camera develops PB130001 with 12 fits through RAW Data Edit → ART BKT, started with no keys over the cable, and returns the JPEGs over the cable for the same analysis as `../2026-12-01-lut-camera-test`.

| Step | How | Hands |
|---|---|---|
| Fit and pack | `scripts/make_pack.py`: fits the five test LUTs and the three Fujifilm LUTs with the fixed fitter; fits dimmed white, Velvia-like, and Classic Neg. with the pre-fix fitter; plus a LUT at the top of the gain | no |
| Stage | `epm2mod script stage scripts/lut-camera.src`: sets Natural, turns the 12 ART BKT rows On, runs Load Looks, ▶, RAW Data Edit → ART BKT, Yes, No (the LOOK and ABK steps of `tools/release-test/regression-shipped.src`) | no |
| Copy | In USB Mode Storage, mounts the card's disk with `udisksctl` and copies EPM2LOOK.BIN, EPM2CMD.BIN, and PB130001.ORF alone in DCIM/100OLYMP | no |
| Arm | `epm2mod camera run data/cam/script-arm.txt` (setting 448 = 2) | no |
| Start | Unplug the cable and press ON/OFF; the run starts at live view | **yes** (the rig's servo could press it) |
| Collect | Runs `script-after.txt`, `camera snapshot`, and `diff`; copies the 13 JPEGs and EPM2LOG.BIN; runs `epm2mod script read` | no |
| Score | `scripts/analyse.py`: compares the camera output against the model and against the LUT per colour group | no |

`scripts/camera-run.sh prepare | arm | collect | analyse` runs these steps. CHECKOUT must be a checkout with what git
does not keep (`build/blocks/`, `experiments/2026-11-09-film-portra/out/` and `calib/`).

Dry run of the steps that need no camera (V, 2026-12-12): `make_pack.py` wrote the pack
(`build/EPM2LOOK-lut-fit.BIN`, 20,528 bytes, sha256 `dff0c0801c82eb944c0a1a2cf56cdcf3cbde528826812974ed280307d4ae24a3`).
On the firmware's tables ART 5 and 6 (Velvia-like after and before) are the same fit, so the pair also shows how well
the camera repeats a development. ART 8 ends at the gain's top and at four six-axis limits. `epm2mod script check
lut-camera.src --build myset-panel-14 --disable-ibis` passed (three emulator runs up to the playback step; the
playback part is left to the camera). Over MTP, the camera reads files but does not write them (`camtether.py` sends read operations only), so the card is written as a disk.

Acceptance criteria: camera against model on natural colours ≤ 0.7 for every slot (matching the model's accuracy on looks it was not fitted to); near-white gray L* shift within ±1 for "T dimmed white" where "T dimmed before" is +1 or more; and the Fujifilm slots no worse than their before values in §3 by more than 0.2.

## 6. Bright warm colours and red clipping (2026-12-13)

The Discord report was about reds: red clips easily, and bright red, orange and yellow look neon, worst with Velvia.
The tune rule did not score those colours. The score's groups count only the test kinds, which hold 28 of the 170
patches with L* over 65, chroma 50 or more and a red to yellow hue (most are gamut-edge patches, weight 0.25). `lut
tune` now also scores "bright warm" (mean ΔE2000 of those patches, all kinds) and "red clip" (the percentage of
patches whose predicted red reaches 255 where the LUT's does not).

Can the stages follow them? `scripts/redprobe.py` fitted the saturated LUTs with the bright warm patches weighted
more (`hardWeight`) and with the gamut-edge patches at full weight (V, this host, the real model and tables):

| LUT | Configuration | Natural | Skin | Bright warm | Red clip % |
|---|---|---|---|---|---|
| velvia-like.cube | base | 1.35 | 0.82 | 5.31 | 2.6 |
| velvia-like.cube | hard 2 | 1.36 | 0.78 | 4.99 | 0.7 |
| velvia-like.cube | hard 5 | 1.45 | 0.87 | 4.78 | 0.7 |
| velvia-like.cube | hard 20 | 1.58 | 0.99 | 4.86 | 0.4 |
| velvia-like.cube | edge 1, hard 5 | 1.45 | 0.88 | 5.11 | 2.5 |
| vivid.cube | base | 1.19 | 1.03 | 4.73 | 1.1 |
| vivid.cube | hard 5 | 1.30 | 1.07 | 4.00 | 1.0 |
| classic_neg.cube | base | 1.16 | 2.18 | 3.72 | 0.0 |
| classic_neg.cube | hard 5 | 1.16 | 2.46 | 2.67 | 2.9 |

colour-pop-red.cube has no patch in the group: its target keeps few bright warm colours.

- The stages can lower red clipping: on velvia-like.cube from 2.6 % to 0.7 % at hard 2, with no cost on natural or
  skin (V). The earlier "pipeline limit" holds for bright warm ΔE only: even at weight 20 it stays at about 4 to 5 (V).
  The six-axis saturation per hue and the chroma curves are in every fit; the weight shows what they can reach (I:
  saturation that falls with lightness is not a camera stage, so bright reds cannot be held back alone).
- `lut tune` with the new objective (desktop, 198 fits): hard 2 has the lowest sum (110.90 against base 114.13) but
  fails the rule: bleach-bypass.cube natural 0.73 to 0.75, over its noise band of 0.02. Base stays the winner (V).
- The page already says so when it applies: "The camera cannot change colors as strongly as your LUT does."
- The owner's decision: a natural or skin score may get worse by up to 0.10 ΔE2000 (or its noise band, if larger).
  The rerun (desktop, 198 fits) picks multi-start (sum 114.05, base 114.13; 41.7 s per fit). velvia-like.cube red clip
  2.60 % to 0.99 %, bright warm 5.31 to 5.32. Red clip grows on bleach-bypass.cube (0.68 % to 2.58 %),
  nostalgic_neg.cube (0 % to 1.55 %) and vivid.cube (1.07 % to 1.34 %). hard 2 now fails on bright-desaturating.cube
  skin 2.15 to 2.30 (V).
- The owner's next decision: no LUT's red clip may rise by more than 0.25 percentage points, nor its bright warm
  score by more than 0.10. The rerun keeps base: every other configuration moves red clipping or bright warm to
  another LUT. hard 2 raises bleach-bypass.cube red clip from 0.68 % to 1.24 %, and multi-start to 2.58 % (V). The
  next route for reds is the camera: camera-check and refit-model show whether the model mispredicts them.
