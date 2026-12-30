# How we fit film simulations and LUTs

The camera cannot run a 3D LUT directly. Instead, it processes every photo through a fixed chain of color stages ([colour-pipeline.md](colour-pipeline.md)), so a film simulation is simply a set of numbers for those stages. The LUT fitter on the website searches for the stage numbers that match your LUT as closely as possible. One fit tries thousands of candidate settings. Trying them on the camera is impractical, because developing one batch of 13 JPEGs takes about 34 seconds. Instead, the website uses a mathematical model of the camera's color pipeline, built once from a synthetic RAW file and verified against real camera JPEGs.

```text
Loop 1 (build the model once)
  Synthetic RAW ──► Camera (ART BKT) ──► Read patches ──► Fit model constants
        ▲                                                        │
        └────────── Check with camera-check & refit-model ───────┘

Loop 2 (fit each LUT many times)
  Model + LUT ──► Search 82 stage values ──► Website / CLI fit
                                                  │
                  (Optional) Camera check ◄───────┘
                          │
                          └──► Anchor next fit or tune fitter settings
```

Throughout this walkthrough, we measure color differences in ΔE2000, a perceptual distance metric where 1.0 is roughly the smallest difference a human eye can spot side by side. To keep every stage concrete, we will follow one skin-tone patch at grid row 25, column 14 through the entire pipeline using real numbers from the `cross-process.cube` fit in the camera check of 2026-12-15.

## Part 1: From the synthetic RAW to the website's fitter

### 1. Build the synthetic RAW

Historically, on 2026-11-09 to 11, we tried fitting Portra 400 from photographs of a physical color chart. The light, the lens, and the white balance introduced color errors as large as the differences we were trying to measure. On 2026-11-12, we replaced the physical chart with a synthetic RAW file (`PB120001.ORF`, redesigned the same day as `PB130001.ORF`) where we choose every pixel value directly in code, eliminating optical and lighting errors completely.

To build `PB130001.ORF`, [make_mock2.py](../../experiments/2026-11-09-film-portra/make_mock2.py) generates a 4,640 × 3,472 image divided into a 96 × 72 grid of 48 × 48-pixel flat patches. Of the 6,912 patches, 108 are white markers placed every 8 rows and columns to help locate the grid later. The remaining patches hold 3,535 natural colors, 1,000 held-out natural colors that the fitter never sees, gray ramps, near-grays, skin tones, a ColorChecker chart at five exposures, and saturated colors near the edge of what the camera can display.

The script then writes the RAW file in four steps:

1. Convert each patch from linear sRGB to sensor values, with the inverse of the camera's 5300 K color matrix (`M5300`) and white-balance multipliers (`[520/256, 1.0, 470/256]`).
2. Write those values into an RG/GB Bayer pattern, the grid of red, green, and blue filters on the sensor. Add the black level of the sensor, 255.
3. Compress the pixels with [orfcodec.py](../../experiments/2026-11-09-film-portra/orfcodec.py).
4. Put the header of a real E-PM2 RAW file in front.

It also saves a layout file with the grid position, RAW value, and group of each patch. A second file, `PB130002.ORF`, is mostly blue. It proved that the film simulations do not depend on what else is in the picture.

```sh
cd experiments/2026-11-09-film-portra
mkdir -p out/mock
export ORF_DONOR=../../emulator/testraw/PB130001.ORF
uv run --no-project --with numpy --with scipy --with numba --with pillow --with colour-science python make_mock2.py
```

Running these commands reproduces [PB130001.ORF](../../emulator/testraw/PB130001.ORF) identically. In this file, our example skin patch at row 25, column 14 starts with a RAW RGB value of `[141.0, 178.0, 69.0]` above the 255 black level.

### 2. Develop the synthetic RAW in the camera

To observe how the camera transforms known RAW inputs into JPEGs under different stage settings, you develop `PB130001.ORF` inside the camera with fixed, neutral settings so that only the film simulation stages vary.

Load a look pack containing film simulations with known stage values onto the camera ([commands-look.md](commands-look.md)), and copy `PB130001.ORF` to `DCIM/100OLYMP` on the memory card. Set Picture Mode to **Natural**, White Balance to **Auto**, Gradation to **Normal**, Noise Filter to **Off**, Image quality to **LF**, and exposure compensation, Highlight, and Shadow to `0`. Develop the file using **RAW Data Edit → ART BKT** ([guide](../guide/art-bkt.md)), which writes one JPEG in Natural and one JPEG for each active film simulation in about 34 seconds.

In our example run, the camera applied white-balance gains of `[2.03125, 1.0, 1.8359375]` to the sensor data, turning row 25, column 14 from `[141.0, 178.0, 69.0]` into the white-balanced input `u = [286.0, 178.0, 127.0]`. In the Natural JPEG, this patch came out as RGB `[148.0, 82.0, 56.0]`.

### 3. Read the patches from the JPEGs

You cannot sample fixed pixel coordinates from the camera's JPEGs because the camera crops the sensor frame and corrects lens distortion, shifting patches by up to 87 pixels from their nominal grid positions. You must locate where each patch actually landed before measuring its color.

[testraw.py](../../cli/src/epm2mod/testraw.py) recovers the grid by drawing the brightness predicted by the layout at quarter resolution and matching 7 × 7-patch blocks against the JPEG using normalized cross-correlation (a template-matching score that finds the best sub-pixel alignment). It fits a smooth 5th-degree polynomial to those block shifts, dropping outliers four times, and then reads the median of the central 20 × 20 JPEG pixels inside each patch.

The output is a table pairing every patch's white-balanced RAW input `u` with its measured JPEG RGB output. For row 25, column 14, `u = [286.0, 178.0, 127.0]` pairs with Natural JPEG `[148.0, 82.0, 56.0]`.

### 4. Model the camera's color pipeline

To test thousands of candidate settings in a fraction of a second, you need a formula that reproduces the camera's color stages in exact order. While the camera's base tone table (`base`) and look table (`ident`) come directly from the Olympus firmware, several scaling and clamping constants are not stored in those tables and must be fitted to real camera measurements.

The model runs in two functions in [lutfit.py](../../cli/src/epm2mod/lutfit.py). First, `render_pre` applies the color matrix, six-axis hue and saturation, tone curves, and saturation gain:

```python
# 1. Multiply white-balanced RAW u by the 3x3 color matrix P
v = P @ u

# 2. Sort channels of v (o0 >= o1 >= o2) to find primary hue sector o0 and secondary sector k2
w1 = v[o0] - v[o1]
w2 = v[o1] - v[o2]
for k, w in ((o0, w1), (k2, w2)):
    if w != 0:
        v += w * (S[k] * xv[k, :3] + H[k] * xv[k, 3:])

# 3. Scale by K, pass through firmware base table and the three tone curves G (preserving sign)
b = odd(G, odd(base, K * v)) / 4.0

# 4. Split into luma (y) and chroma (cb, cr), apply firmware look table to max(y, 0), clamp cb/cr
y = 0.299 * b[0] + 0.587 * b[1] + 0.114 * b[2]
yl = tab(ident, max(y, 0.0)) / 4.0
cb = clip(0.564 * sat * (b[2] - y), -clamp, clamp) + 128.0
cr = clip(0.713 * sat * (b[0] - y), -clamp, clamp) + 128.0
r0, g0, b0 = ycc2rgb(yl, cb, cr)
```

Single patches of `PB130001.ORF` showed three behaviors that our first model missed:

- A negative value after the color matrix goes through the tone curves with its sign (`odd`).
- Luma below `0` is held at `0` before the look table.
- `cb` and `cr` are limited to about `±124` codes.

Accounting for those three details cut the model's error on saturated edge colors from 9.2 to 0.9 ΔE2000.

Second, `chroma_float` (during continuous optimization) or `chroma_stored` (when evaluating quantized camera curves) applies the two piecewise-linear chroma curves to `cb` and `cr` and converts back to RGB:

```python
y = 0.299 * r0 + 0.587 * g0 + 0.114 * b0
cb_out = ev_bytes(128.0 + (b0 - y) * 0.564, cb_curve)
cr_out = ev_bytes(128.0 + (r0 - y) * 0.713, cr_curve)
rgb_out = ycc2rgb(y, cb_out, cr_out)
```

We fitted the unknown constants—the exposure constant `K`, saturation per gain step (`satPerGain`), `clamp`, and the 12 six-axis direction vectors (`xv`)—using least squares against measured JPEGs. [calib_model.py](../../experiments/2026-11-09-film-portra/calib_model.py) ran the initial fits, and [calib_off.py](../../experiments/2026-11-20-model-calibration/scripts/calib_off.py) ran the final calibration across 31 film simulations. On film simulations held out from fitting, our model is off by 0.6 ΔE2000 on average, with 95% of patches within 1.3. [export_lut_model.py](../../web/scripts/export_lut_model.py) saves these constants and the measured Natural patches to `data/films/lut-model.json`; the website loads that JSON alongside the two Olympus tables read from the user's own firmware file.

For our example patch `u = [286.0, 178.0, 127.0]`, passing the fitted `cross-process.cube` settings (`gain = 279`, `S = [7, 5, -5, -2, -6, 5]`, `H = [0, 3, -1, -4, 4, -4]`, and matrix × 128 `[204, -64, -12, -28, 180, -24, 8, -64, 184]`) through this model outputs RGB `[158.9, 76.6, 80.3]`.

### 5. Fit a LUT on the website or CLI

You expect a LUT to change your photo the way it changes any picture. So the fitter defines the target color of every patch by applying the LUT to that patch's color in the Natural JPEG (`LUT(Natural)`). If the LUT expects F-Log2 or F-Log2C footage, the fitter converts it to sRGB input first. For our example patch, applying `cross-process.cube` to Natural `[148.0, 82.0, 56.0]` gives a target RGB of `[159.9, 76.8, 79.9]`.

The fitter searches over 82 numbers representing the camera's five adjustable stages:

| Stage | Numbers fitted |
|---|---|
| Three tone curves, 16 knots each (stored as square roots of increments) | 48 |
| Saturation gain | 1 |
| Six-axis saturation and hue (red hue fixed at 0) | 11 |
| Color matrix off-diagonals (rows sum to 1) | 6 |
| Two chroma curves, 8 segment heights each (stored as square roots) | 16 |

The website runs [fit.ts](../../web/packages/ui/src/lib/lut/fit.ts), and the CLI runs the identical algorithm in [lutfit.py](../../cli/src/epm2mod/lutfit.py):

```sh
uv run epm2mod lut convert Look.cube -o look.npz
```

Both use Levenberg-Marquardt (a standard nonlinear least-squares solver) to minimize the weighted ΔE2000 between the model's prediction and the LUT target. Each patch contributes one residual:

```text
residual = sqrt(weight) × ΔE2000(model(u, candidate values), LUT(Natural))
```

Patch weights prioritize visible neutral and skin accuracy: 150 for main grays, 60 for ColorChecker skin patches, 20 for other ColorChecker patches, the skin series, and the dense gray ramp, 4 for near-grays, 1 for natural colors, and 0.25 for gamut-edge colors. The camera cannot reach a few of the colors. To keep them from distorting the rest, the solver uses a soft-L1 loss with scale `3.0`, which counts large errors less than plain squares do. It also adds small penalties that keep the tone curves smooth, the chroma curve slopes gentle, and the six-axis values modest.

To avoid local minima, the solver runs up to 300 evaluations from each of three starting points—neutral values, the grays of the LUT as tone curves, and the Portra 400 simulation—and keeps the best result. The camera stores the matrix, six-axis values, and chroma curves as integers, so the fitter rounds them (`quantise` and `renormalise`). It then runs up to 100 more evaluations on the tone curves and gain alone, to make up for the rounding.

At the end of this fit for `cross-process.cube`, the model predicts `[158.9, 76.6, 80.3]` for row 25, column 14, which is 0.33 ΔE2000 from the LUT target `[159.9, 76.8, 79.9]`.

## Part 2: Closing the loop with the camera

### 1. Check the fitter on the camera

A low difference between the model and the target only means the model agrees with the LUT; you still need to verify that the camera hardware agrees with the model. `lut camera-check` runs one full check over USB ([commands-lut.md](commands-lut.md#lut-camera-check)):

```sh
uv run epm2mod lut camera-check --log LOG
```

It uploads 12 fitted test LUTs to the camera, develops `PB130001.ORF` with ART BKT, reads the 13 resulting JPEGs, and restores your original camera settings and look pack. Before scoring the LUTs, it compares the new Natural JPEG against the Natural patches stored in `lut-model.json`; if the difference exceeds 1.0 ΔE2000, a camera setting is wrong and the command stops.

For each color group, the check reports two numbers: `camera-model`, which compares the camera's JPEG to the model's prediction, and `camera-LUT`, which compares the camera's JPEG to the LUT target. If `camera-model` is high, the model needs correction. If `camera-model` is low but `camera-LUT` is high, either the camera's fixed stages cannot reach the LUT's colors or the fitter's settings need tuning.

In the camera check of 2026-12-15, all 12 test LUTs passed. `camera-model` ranged from 0.56 to 0.75 across all colors. `camera-LUT` was 0.63 for the identity LUT, which changes nothing. It was 2.63 for teal-orange, which asks for more than the camera's stages can do. For our example patch in `cross-process.cube`, the camera JPEG measured `[161.0, 76.0, 81.0]`, giving a `camera-model` error of 0.56 ΔE2000 against `[158.9, 76.6, 80.3]` and a `camera-LUT` error of 0.65 ΔE2000 against `[159.9, 76.8, 79.9]`.

### 2. Check your own LUT on the camera

`lut camera-check` always tests its built-in suite of 12 LUTs. To measure your own LUT on the camera, fit it with `lut convert`, copy `data/films/card-looks.json`, point one ART slot to your `look.npz`, and build a look pack with `look pack`. Load the pack onto the camera, develop `PB130001.ORF` with ART BKT using the settings from Part 1, step 2 (with all 12 film simulations turned On), and copy the 13 JPEGs into an empty folder.

Save the following script as `score_lut.py` in the repository root:

```python
"""Score one LUT on the camera: score_lut.py JPEG_FOLDER ART LUT.cube FIT.npz"""
import json, sys
from pathlib import Path
import numpy as np
from epm2mod import container, lutcheck, lutcmd, lutfit, testraw

folder, art, lut, fit = Path(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
stock = Path("firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN").read_bytes()
tables = lutfit.firmware_tables(container.parse(stock).blocks[0].payload)
model = json.loads(Path("data/films/lut-model.json").read_text())
accuracy = json.loads(Path("data/films/lut-model-accuracy.json").read_text())
layout = testraw.load_layout(Path("data/films/pb130001-layout.json"))
cube, _ = lutcmd.read(lut.name, lut.read_text())
slot = lutcheck.Slot(art, lut.stem, dict(np.load(fit)), cube)
result = lutcheck.score(lutcheck.load_jpegs(folder), [slot], layout, model, tables, accuracy)
print(f"Natural against the model's reading: {result.natural:.2f}")
for r in result.slots[0].regions:
    print(f"{r.label:22s} camera-model {r.camera_model:.2f} (limit {r.limit:.2f})  camera-LUT {r.camera_lut:.2f}")
```

Run it with the ART slot number you assigned:

```sh
uv run python score_lut.py JPEG_FOLDER 1 Look.cube look.npz
```

### 3. Correct and repeat

When the camera's JPEG reveals a gap, you can use those measurements in two ways.

To refine a single film simulation—the method we used to build most of the catalog's V-Log film simulations—you anchor the next fit to the camera's actual JPEG instead of relying on the model alone. In [fit_film2.py](../../experiments/2026-11-09-film-portra/fit_film2.py) (`--anchor READING OLD_FIT.npz`), the fitter inverts the previous chroma curves on unclipped pixels (`Jpre`) and predicts each candidate's output as:

```text
prediction = measured JPEG color + (model with the new values − model with the old values)
```

Because the model's bias appears in both model terms, it cancels out, leaving only the small step between the old and new settings dependent on the model. You develop the new fit, measure again, and stop when the camera matches the prediction and the next fit predicts no useful gain. One round is usually enough; gray ramps stop improving first because the camera quantizes output to 8 bits.

| Portra 400, mean ΔE2000 | Natural colors | Near-grays | Gray ramp |
|---|---|---|---|
| Measured | 1.47 | 1.56 | 1.32 |
| Next fit, predicted | 1.30 | 1.14 | 0.52 |
| Next fit, measured | 1.31 | 1.10 | 0.77 |

`lut convert` and the website do not use anchored refits; they fit once against the model.

To improve every LUT at once when `camera-model` exceeds its limit, refit the shared model constants (`K`, `satPerGain`, and `clamp`) from a camera-check JPEG folder:

```sh
uv run epm2mod lut refit-model JPEG_FOLDER -o model.json
```

This takes about 20 minutes. On the camera check of 2026-12-15, refitting changed `camera-model` for all colors from 0.640 to 0.641, confirming the model was already as accurate as the camera's 8-bit rounding allows.

### 4. Tune the fitter's settings

Even with an accurate model, the patch weights and starting points affect how the 82 parameters trade off gray neutrality, highlight roll-off, and saturated colors. To test new fitter settings across a suite of LUTs, run:

```sh
uv run epm2mod lut tune --model model.json --luts /path/to/more-luts --jobs 24
```

The tuner keeps a candidate setting only if no LUT gets clearly worse, then writes the winning configuration to `data/films/lut-fit-settings.json`, which both the website and `lut convert` load ([lut-fit-tuning.md](../../data/films/lut-fit-tuning.md)). After updating those settings, run `lut camera-check` again to confirm the improvement on the camera.

## Where the originals and notes live

You can extract the first synthetic RAW (`PB120001.ORF`) and the blue control frame (`PB130002.ORF`) from git history:

```sh
git show b6fb9b3a5:experiments/2026-11-09-film-portra/testraw/PB120001.ORF > PB120001.ORF
git show b6fb9b3a5:experiments/2026-11-09-film-portra/testraw/PB130002.ORF > PB130002.ORF
```

Detailed measurements and logs from each phase are recorded in [the first synthetic RAW and correction rounds](../../experiments/2026-11-09-film-portra/NOTES.md) (sections 24 to 28, 45, and 46), [the 31-simulation model calibration](../../experiments/2026-11-20-model-calibration/NOTES.md) (sections 10 and 11), [the LUT camera checks](../../experiments/2026-12-01-lut-camera-test/results/README.md), and [the fitter tuning notes](../../experiments/2026-12-12-lut-fit/NOTES.md).
