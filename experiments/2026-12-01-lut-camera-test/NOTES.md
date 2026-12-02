# LUT fits on the camera (2026-12-01)

Labels: [C] camera, [I] inferred, V verified here (computation).

## 1. Why

The "Bring Your Own LUT" page (PR #36) fits a .cube LUT with the camera model and grades the fit from the model's
prediction alone. This test develops the test RAW with such fits on the camera, to measure how far the camera is
from the model for LUT fits, and to probe the model where it is least tested.

## 2. The pack

`scripts/make_pack.py` fits the LUTs with `web/scripts/fit_lut_lm.py` (the browser's fitter, byte-identical to it,
V) and writes `build/EPM2LOOK-lut-test.BIN` (sha256 `6326ac2a8cffc179fe5c721de91b821f000402c0732a6279df09f8fd07212302`),
the fits and `build/lut-test/lut-test.json`: each slot's values and the model's predicted Lab per patch of PB130001
(layout mock2a), with the LUT's target Lab for the LUT slots. That file is model output made with the firmware's
tables, so it stays out of git.

| ART | Name | Source | Why |
|---|---|---|---|
| 1-6 | LUT identity, GR warm, GR cool, Chrome, Neg, teal-orange | the LUTs of `../2026-11-22-lut-import` and two GR demo LUTs | the page's own use: close, approximate and poor fits |
| 7 | X cross-process | cross-process.cube | strongly split channel curves |
| 8 | X split-tone | split-tone.cube | opposite tints in shadows and highlights |
| 9 | X six-axis max | the identity fit, S ±40 and H ±20 | every six-axis value at the fitter's bounds |
| 10 | X shadow lift | the identity fit, curves 96 + x · 927/1023 | lifted blacks |
| 11 | X shadow crush | the identity fit, curves (x − 120) · 1023/903, clipped | crushed shadows |
| 12 | X max gain | the identity fit, gain 393 (1.5 / sat_per_gain) | saturation gain at the fitter's bound |

The LUT slots' values equal those of `experiments/2026-12-01-lut-camera-test/scripts/compare_lut_fit.py` for the same LUTs (V).

## 3. Camera sheet

Pinned build `light-box-dial` (no flash). Card: PB130001.ORF in DCIM/100OLYMP and the pack as EPM2LOOK.BIN. Load
Looks; P mode, Natural, WB Sunny; ART BKT with the 12 ART rows On; RAW Data Edit → ART BKT on PB130001; 13 JPEGs
(Natural, then ART 1-12) into `build/fw-test/lut-test/`. The owner's step-by-step sheet with the copy commands is
`build/lut-test/OWNER-SHEET.md` (it names this computer, so it is not in git). Afterwards the default pack goes back.

## 4. Analysis

`scripts/analyse.py --checkout /path/to/epm2-tools /path/to/epm2-tools/build/fw-test/lut-test` reads the 13 JPEGs with
`read_mock.py` and prints, per slot and per colour group of `groups.ts`: camera vs model (the model renders each
reading's own raw values), camera vs LUT target, and model vs target (what the page shows). Its first line compares
this Natural development with the reading the fits were made on. A dry run with 13 copies of the earlier Natural
development gave the expected numbers (identity: camera vs target 0.00, model vs target the page's 0.80) (V).

## 5. Results

Not run yet.
