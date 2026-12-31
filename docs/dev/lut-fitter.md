# How we fit film simulations and LUTs

The camera cannot run a 3D LUT directly. Instead, it processes every photo through a fixed chain of color stages ([colour-pipeline.md](colour-pipeline.md)), so a film simulation is simply a set of numbers for those stages. The LUT fitter on the website searches for the stage numbers that match your LUT as closely as possible. One fit tries thousands of candidate settings. Trying them on the camera is impractical, because developing one batch of 13 JPEGs takes about 34 seconds. Instead, the website uses a mathematical model of the camera's color pipeline, built first from photos of a color chart, then corrected with a synthetic RAW file.

```text
Loop 1: build the model of the camera
  Reference: the camera's JPEG.  Solve for: the constants of the model.

  Synthetic RAW + known stage values ──► Camera ──► JPEG ──┐
                                   └───► Model ──► color ──┴──► Compare ──► Change the model, repeat

Loop 2: fit a LUT or film simulation
  Reference: the target color.  Solve for: the 82 stage values.  The model stays fixed.

  Synthetic RAW + trial stage values ──► Model ──► color ──┐
  LUT ───────────────────────────────────────► target ─────┴──► Compare ──► Change the values, repeat

Loop 3: correct the fit with the camera (optional)
  Reference: the same target color.  Solve for: the same 82 stage values.

  Values from Loop 2 ──► Camera ──► JPEG ──► Compare with target ──► Good enough: stop
                           ▲                          │
                           │                          ▼
                           └── New values ◄── Fit again, corrected with the JPEG
```

Every comparison in this guide is between two RGB colors of the same patch. We convert both to CIELAB and compute the CIEDE2000 color difference (ΔE2000). A value of 1 is about the smallest difference you can see side by side. [Step 6](#6-compare-two-colors) gives the exact calculation.

There are three colors to compare for each patch:

| Color | Where it comes from |
|---|---|
| Target | The LUT, applied to the patch ([step 5](#5-make-a-target-color-for-each-patch)) |
| Model | The camera model, with the fitted stage values ([step 4](#4-model-the-cameras-color-pipeline)) |
| Camera | The JPEG that the camera makes with the same stage values ([step 3](#3-read-the-patches-from-the-jpegs)) |

The guide follows one skin patch, at grid row 25, column 14, through every step. Its numbers come from the `cross-process.cube` fit in the camera check of 2026-12-15.

## Part 1: From the synthetic RAW to the website's fitter

### 1. Build the synthetic RAW

Historically, on 2026-11-09 to 11, we tried fitting Portra 400 from photographs of a physical color chart. The light, the lens, and the white balance introduced color errors as large as the differences we were trying to measure. On 2026-11-12, we replaced the physical chart with a synthetic RAW file (`PB120001.ORF`, redesigned the same day as `PB130001.ORF`) where we choose every pixel value directly in code, eliminating optical and lighting errors completely.

[make_mock2.py](../../experiments/2026-11-09-film-portra/make_mock2.py) generates a 4,640 × 3,472 image. It is divided into a 96 × 72 grid of flat patches, each 48 × 48 pixels. The first patch starts at pixel (16, 8). Of the 6,912 patches, 108 are white markers, one at every 8th row and column. The other 6,804 are the test colors.

#### Choose the colors

We want the fit to be best where photographs have most of their colors, and where the eye notices errors first. So most patches are ordinary, muted colors, and grays and skin tones have their own groups. The strong colors show where the camera reaches its limits.

Each color starts as linear sRGB, where 0.18 is middle gray. "EV" counts stops from the starting brightness, so +1 EV doubles the value.

| Kind | Patches | Colors | Purpose |
|---|---|---|---|
| 5 | 3,535 | Random natural colors, seed 1 | The main group to fit |
| 9 | 1,000 | Random natural colors, seed 2 | Never fitted: tests the fit on new colors |
| 6 | 132 | Gray: 120 levels from −5 to +2.5 EV, and 12 from +2.7 to +3.95 EV | Tone and neutral grays |
| 2 | 512 | Gray: 256 levels of `3790 × (i / 255)²`, twice | Fine steps from black to clipping |
| 3 | 576 | Near-grays: 12 levels from −4 to +2.5 EV, 12 hues, chroma 0.03, 0.06, 0.10, 0.16 | Small color casts |
| 7 | 336 | ColorChecker 24 (after November 2014) at −2, −1, 0, +1, +2 EV, three copies; the third has no +2 EV | Known reference colors |
| 8 | 45 | 5 mixes from the dark to the light ColorChecker skin patch, at 9 exposures from −2 to +2 EV | Skin tones |
| 10 | 300 | Random saturated colors | Limits of the camera's color range |
| 1 | 343 | 7 × 7 × 7 cube of `3790 × (i / 6)²` | Coarse coverage of all colors |
| 4 | 25 | The same gray, `0.18 × 3790` | Evenness across the frame |

Kinds 1, 2, 4, and 10 are set directly as white-balanced sensor values (`u`, defined in the next section), from 0 to 3,790. The random natural colors come from this function, called with `n = 4000, seed = 1` and `n = 3000, seed = 2`:

```python
def natural(n, seed):
    rng = np.random.default_rng(seed)
    base = 0.36 * 2 ** rng.uniform(-3.5, 2.0, n)      # brightness: -2.5 to +3 EV
    rng.uniform(-2, 2, n)                             # unused, but keeps the random sequence the same
    hue = rng.uniform(0, 2 * np.pi, n)                # every hue is equally likely
    chroma = rng.beta(1.2, 3.5, n) * 0.9              # mostly muted, a few strong
    d = np.stack([np.cos(hue), np.cos(hue - 2.094), np.cos(hue + 2.094)], 1)
    return base[:, None] * np.clip(1 + chroma[:, None] * d, 0.02, None)
```

Colors with a channel above `0.18 × 2^2.6` (1.09) are dropped, because they are too close to clipping. That leaves 3,535 of the 4,000. Of the second set, the first 1,000 that remain are used.

The near-grays use the same hue formula: `level × (1 + chroma × d)`.

The saturated colors have one weak channel. Each number is drawn evenly from its range, with seed 20261113:

- 100 greens and cyans: green and blue are each 0.35–1.0 of 3,790. Red is 0–0.3 of the smaller one.
- 200 other colors: the strongest channel is 0.4–1.0 of 3,790. The second is 0.3–1.0 of the strongest, and the third 0–0.15 of it. The strongest and second channels are red and green (70), red and blue (40), blue and red (20), and green and red (70).

The same generator then shuffles the patches over the grid. The color cube and 400 of the kind 9 patches fill the border first, because the lens correction crops part of it.

#### Convert the colors to sensor values

The camera multiplies the sensor values by its white balance, and then by its color matrix. To choose what comes out, do both in reverse:

```python
M5300 = np.array([[418, -140, -22], [-56, 360, -48], [14, -132, 374]]) / 256
WB = np.array([520 / 256, 1.0, 470 / 256])

v = linear_srgb / 0.18 * 264                 # 264: the value that Natural renders as middle gray, code 118
u = np.linalg.inv(M5300) @ v                 # white-balanced sensor values
raw = np.round(np.clip(u, 0, 3790) / WB)     # whole numbers, above the black level
```

The example patch is the dark ColorChecker skin color at +0.5 EV. Its RAW value is `[141, 178, 69]`.

#### Write the RAW file

The script then writes the RAW file in four steps:

1. Write the values into an RG/GB Bayer pattern, the grid of red, green, and blue filters on the sensor.
2. Add the black level of the sensor, 255.
3. Compress the pixels with [orfcodec.py](../../experiments/2026-11-09-film-portra/orfcodec.py).
4. Put the header of a real E-PM2 RAW file in front.

It also saves a layout file with the grid position, RAW value, and group of each patch. A second file, `PB130002.ORF`, is mostly blue. It proved that the film simulations do not depend on what else is in the picture.

```sh
cd experiments/2026-11-09-film-portra
mkdir -p out/mock
export ORF_DONOR=../../emulator/testraw/PB130001.ORF
uv run --no-project --with numpy --with scipy --with numba --with pillow --with colour-science python make_mock2.py
```

Running these commands reproduces [PB130001.ORF](../../emulator/testraw/PB130001.ORF) identically.

### 2. Develop the synthetic RAW in the camera

To observe how the camera transforms known RAW inputs into JPEGs under different stage settings, you develop `PB130001.ORF` inside the camera with fixed, neutral settings so that only the film simulation stages vary.

Load a look pack containing film simulations with known stage values onto the camera ([commands-look.md](commands-look.md)), and copy `PB130001.ORF` to `DCIM/100OLYMP` on the memory card. Set Picture Mode to **Natural**, White Balance to **Auto**, Gradation to **Normal**, Noise Filter to **Off**, Image quality to **LF**, and exposure compensation, Highlight, and Shadow to `0`. Develop the file using **RAW Data Edit → ART BKT** ([guide](../guide/art-bkt.md)), which writes one JPEG in Natural and one JPEG for each active film simulation in about 34 seconds.

In our example run, the camera applied the white-balance gains `[2.03125, 1.0, 1.8359375]`. They turn the RAW value `[141, 178, 69]` of the example patch into `u = [286.4, 178.0, 126.7]`. In the Natural JPEG, this patch came out as RGB `[148.0, 82.0, 56.0]`.

### 3. Read the patches from the JPEGs

You cannot sample fixed pixel coordinates from the camera's JPEGs because the camera crops the sensor frame and corrects lens distortion, shifting patches by up to 87 pixels from their nominal grid positions. You must locate where each patch actually landed before measuring its color.

[testraw.py](../../cli/src/epm2mod/testraw.py) recovers the grid by drawing the brightness predicted by the layout at quarter resolution and matching 7 × 7-patch blocks against the JPEG using normalized cross-correlation (a template-matching score that finds the best sub-pixel alignment). It fits a smooth 5th-degree polynomial to those block shifts, dropping outliers four times.

The color of a patch is the median of its central 20 × 20 JPEG pixels, taken for red, green, and blue separately. The median ignores stray pixels, and the margin keeps out the neighboring patches. A patch that the crop cuts off has no color and is left out.

The output is a table pairing every patch's white-balanced RAW input `u` with its measured JPEG RGB output. For row 25, column 14, `u = [286.4, 178.0, 126.7]` pairs with Natural JPEG `[148.0, 82.0, 56.0]`.

### 4. Model the camera's color pipeline

To test thousands of candidate settings in a fraction of a second, you need a formula that reproduces the camera's color stages in exact order. While the camera's base tone table (`base`), look table (`ident`), and Natural's 12-region table come directly from the Olympus firmware, several scaling and clamping constants are not stored in those tables and must be fitted to real camera measurements.

#### How we built the first model

The model is not a trained black box. It repeats the stages that the camera's own code runs, in the same order. Only a few constants are fitted. We found the stages one at a time, by predicting a JPEG and looking at what the prediction got wrong:

1. **Collect known inputs and outputs.** On 2026-11-09, we took 36 shots of a color chart on a monitor, with the firmware's color tables unchanged. Each shot gave a RAW file (the input) and a JPEG (the output). The shots covered different exposures, picture modes, and contrast settings.
2. **Find the first stages.** The JPEG's EXIF data gives the white balance and the color matrix. After we applied both to the RAW values, all three channels of the 11 Natural shots fell on one tone curve. The remaining error was 1.07 of 255 levels.
3. **Find the tone curves.** Several curve tables in the firmware fitted that curve about equally well. So we traced the code that selects them. It applies one base table, and then a second table (the look table) that depends on the picture mode.
4. **Test the tone model.** We fitted one constant, `K`, on Natural. The model then predicted the grays of Vivid, Portrait, High Key, Low Key, and Contrast ±2 to within 0.5–1.1 levels. Muted was off by 1.6–1.9.
5. **Add saturation.** With one saturation number for each mode, colors in Natural were off by 1.22 ΔE2000 on average.
6. **Add the six-axis stage.** We flashed a test build with large six-axis values and developed the same RAW before and after. The change showed what each value does. It also showed that this stage runs before the tone curves, not after them.
7. **Replace the photos with the synthetic RAW.** It removed the measurement error and covered extreme colors, so smaller mistakes in the model became visible. The three rules after the code in the next section came from it.
8. **Fit the constants again.** We used many film simulations, and tested the result on ones that the fit had not seen.

The first film simulations were fitted with a rough model, so the camera did not match the prediction. Those misses showed which stage was wrong or missing. The [notes](../../experiments/2026-11-09-film-portra/NOTES.md) (sections 10 to 12, 16 to 21, 25, and 45) have every measurement.

#### The model in code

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
if natural_regions:  # Natural's 12-region table, from the firmware
    yl, cb, cr = region_stage(regions, yl, cb - 128, cr - 128) + (0, 128, 128)
r0, g0, b0 = ycc2rgb(yl, cb, cr)
```

Single patches of `PB130001.ORF` showed three behaviors that our first model missed:

- A negative value after the color matrix goes through the tone curves with its sign (`odd`). A value between `-1.25` and `0` counts as `0`: a later check of 576 dark colors showed that the camera's tone curves do not change sign so close to `0`.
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

We fitted the unknown constants—the exposure constant `K`, saturation per gain step (`satPerGain`), `clamp`, and the 12 six-axis direction vectors (`xv`, 36 numbers)—using least squares against measured JPEGs. [calib_model.py](../../experiments/2026-11-09-film-portra/calib_model.py) ran the initial fits, and [calib_off.py](../../experiments/2026-11-20-model-calibration/scripts/calib_off.py) ran the final calibration across 31 film simulations. On film simulations held out from fitting, our model is off by 0.6 ΔE2000 on average, with 95% of patches within 1.3. [export_lut_model.py](../../web/scripts/export_lut_model.py) saves these constants and the measured Natural patches to `data/films/lut-model.json`; the website loads that JSON alongside the three Olympus tables read from your firmware file.

For our example patch `u = [286.4, 178.0, 126.7]`, passing the fitted `cross-process.cube` settings (`gain = 279`, `S = [7, 5, -5, -2, -6, 5]`, `H = [0, 3, -1, -4, 4, -4]`, and matrix × 128 `[204, -64, -12, -28, 180, -24, 8, -64, 184]`) through this model outputs RGB `[158.9, 76.6, 80.3]`.

### 5. Make a target color for each patch

The target is the color that a patch should have in the finished JPEG. No photograph or film scan is involved: we compute every target by looking up the patch in a reference LUT. What goes into the lookup depends on the LUT.

#### Targets for your own LUT

A LUT for finished pictures takes an sRGB picture and returns an sRGB picture. So the input is the patch's color in the Natural JPEG:

```text
target = LUT(Natural JPEG color / 255) × 255
```

To look up a color in a 3D LUT with `n` steps per side ([`apply_cube`](../../cli/src/epm2mod/lutfit.py)):

1. Limit each channel to 0–1. If the file also has a 1D table, apply that first.
2. Scale each channel to a table position: `p = (x − DOMAIN_MIN) / (DOMAIN_MAX − DOMAIN_MIN) × (n − 1)`.
3. Take the 8 table entries around that position. In a `.cube` file, red changes fastest: entry `r + n × (g + n × b)`.
4. Average the 8 entries, weighted by how close each one is (trilinear interpolation).
5. Limit the result to 0–1 and multiply by 255. Do not round it.

For the example patch, `cross-process.cube` turns Natural `[148, 82, 56]` into the target `[159.9, 76.8, 79.9]`. If the LUT expects F-Log2 or F-Log2C footage, the fitter first converts it to a LUT for Natural pictures. The conversion takes Natural's contrast off again, because a log LUT brings its own. Without that step, a gray three stops below middle gray comes out near code 9 in place of 24 with a LUT that has the contrast of film.

The website uses the Natural colors stored in `lut-model.json`. A camera check uses the Natural JPEG from the same run.

#### Targets for the film simulations in the catalog

Most film simulations in the catalog come from a program that simulates film, such as [spektrafilm](https://github.com/andreavolpato/spektrafilm). For Portra 400, it computes the negative and the print on Kodak Portra Endura paper, and saves the result as a 33-step LUT:

```sh
spektrafilm-lut build --film kodak_portra_400 --print kodak_portra_endura --input vlog --output srgb --resolution 33
```

This LUT expects light from the scene, not a finished picture. So the input is the patch's RAW value, and the Natural JPEG is not used:

1. Undo the sensor conversion: `linear_srgb = M5300 @ u / 264 × 0.18`. Set negative values to 0. Middle gray in the scene is then middle gray for the film.
2. Convert linear sRGB to V-Gamut, the color space of V-Log, with this matrix:

   ```text
   [0.58523, 0.32266, 0.09220]
   [0.07853, 0.81966, 0.10178]
   [0.02277, 0.11422, 0.86296]
   ```

3. Apply the V-Log curve to each channel: `5.6 × x + 0.125` below 0.01, otherwise `0.241514 × log10(x + 0.00873) + 0.598206`.
4. Look up the result in the LUT with trilinear interpolation. If the LUT's `bundle.json` gives an input gain, divide the linear values by it in step 1. The output is the sRGB target.

The example patch with the Portra 400 LUT gives:

| Step | Red | Green | Blue |
|---|---|---|---|
| Linear sRGB | 0.245 | 0.112 | 0.074 |
| V-Log | 0.427 | 0.382 | 0.347 |
| Target | 134.2 | 75.5 | 48.8 |

[fit_film2.py](../../experiments/2026-11-09-film-portra/fit_film2.py) uses these targets. The catalog film simulations from Fujifilm Camera Profiles and RawTherapee use the first method, because their LUTs expect a finished picture ([film-emulation.md](film-emulation.md)).

### 6. Compare two colors

The same calculation compares any two of the target, model, and camera colors. Both colors must belong to the same patch. For each of them, `srgb_to_lab` in [lutfit.py](../../cli/src/epm2mod/lutfit.py) does the following:

1. Limit each channel to 0–255 and divide by 255.
2. Undo the sRGB curve: `c / 12.92` up to 0.04045, otherwise `((c + 0.055) / 1.055)^2.4`.
3. Convert to XYZ with the sRGB matrix for D65:

   ```text
   X = 0.4124564 R + 0.3575761 G + 0.1804375 B
   Y = 0.2126729 R + 0.7151522 G + 0.0721750 B
   Z = 0.0193339 R + 0.1191920 G + 0.9503041 B
   ```

4. Divide X by 0.95047 and Z by 1.08883, the D65 white. Then apply `f(t) = ∛t` above 216/24389, otherwise `f(t) = (24389/27 × t + 16) / 116`.
5. Compute `L = 116 f(Y) − 16`, `a = 500 (f(X) − f(Y))`, and `b = 200 (f(Y) − f(Z))`.

Then `de2000` computes the standard CIEDE2000 formula from the two Lab colors, with `kL = kC = kH = 1`. To test your own version, compare Lab `(50, 2.6772, −79.7751)` with `(50, 0, −82.7485)`: the result is 2.0425.

The example patch has these colors:

| Color | RGB | Lab |
|---|---|---|
| Natural | 148.0, 82.0, 56.0 | 42.18, 24.98, 27.12 |
| Target | 159.9, 76.8, 79.9 | 43.24, 34.69, 14.49 |
| Model | 158.9, 76.6, 80.3 | 43.05, 34.49, 14.00 |
| Camera | 161.0, 76.0, 81.0 | 43.27, 35.67, 13.90 |

Each pair answers a different question:

| Pair | Question | Example patch |
|---|---|---|
| Model and target | How close can the fitter get? | 0.33 |
| Camera and model (`camera-model`) | Does the model predict the camera? | 0.56 |
| Camera and target (`camera-LUT`) | How close is the finished JPEG to the LUT? | 0.65 |

To score a whole picture, `score` takes the mean and the 95th percentile of ΔE2000 over the patches of each color group. A group is defined by the target color or the patch kind: for example, skin tones are kind 8, and saturated colors have a target chroma of 30 or more. The score leaves out kinds 1, 4, and 10. It includes the 1,000 kind 9 patches, which the fit never uses.

### 7. Fit a LUT on the website or CLI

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

Both use Levenberg-Marquardt (a standard nonlinear least-squares solver) to bring the model close to the target on all patches at once. Each patch contributes one residual:

```text
residual = sqrt(weight) × ΔE2000(model(u, candidate values), target)
```

The weight of a patch is the share of the pixels of photographs that have its color, counted in 2,415 photographs of COCO val2017. A color that fills much of a photograph counts much, and a color that photographs hardly have counts little. The 1,804 patches with the rarest colors hold 0.5 % of the pixels together, and the fit leaves them out. The remaining 3,619 patches are fitted.

The ΔE2000 of the fit uses `kL = 2.3`, so a lightness error counts less than half as much as the same error in color. This is the value that fits how people judge differences between photographs. The groups that the website and `lut convert` show still use `kL = 1`. [The study of the score](../../experiments/2026-12-30-lut-score/NOTES.md) compares the choices.

The solver minimizes the plain sum of the squares. It also adds small penalties that keep the tone curves smooth, the chroma curve slopes gentle, and the six-axis values modest.

#### Four fits, two more for the grays, one result

The fitter makes four fits of each LUT, and each has a limit of evaluations (`fitNfev` in `data/films/lut-fit-settings.json`):

1. It starts from the grays of the LUT as tone curves, with the saturation of Natural.
2. It goes on from there with Natural's 12-region table on ([12-region stage](colour-pipeline.md#3-the-12-region-stage)).
3. It starts from the grays of the LUT again, with the mean saturation of the LUT.
4. It goes on from there with the table on.

The camera stores the matrix, six-axis values, and chroma curves as integers, so each fit rounds them (`quantise` and `renormalise`). It then runs up to 100 more evaluations on the tone curves and gain alone, to make up for the rounding.

A sum over photographs can hide wrong grays, because light grays fill little of a photograph. So the grays have limits of their own:

- The mean ΔE2000 stays below 1.25, the visible difference. This holds for the dark, the middle, and the light third of the gray ramp, and for the near-gray colors of photographs.
- The near-white grays are at most 2 L* too light or too dark.

The camera's grays miss by more than the model predicts. So the fitter adds a margin to each predicted miss before it compares it with the limit (`GRAY_MARGIN`). The margin is the 95th percentile of camera minus model over 20 fits of 10 LUTs:

| Dark third | Middle third | Light third | Near-grays | Near-white grays |
|---|---|---|---|---|
| 0.47 | 0.33 | 0.50 | 0.37 | 0.15 L* |

When the fit with the lowest sum is over a limit with its margin, the fitter goes on from it with a wall around the grays (`GRAY_WALL`). The wall costs nothing up to 0.9 of a limit, margin included, and rises steeply from there. It makes two runs, the second ten times steeper, because the solver does not converge well when it starts with the steep wall.

Of the fits whose grays pass, the fitter keeps the one with the lowest sum. If none passes, it keeps the one with the smallest miss of the grays. The result says whether the camera keeps the table on. The look pack stores that in one byte ([look file format](../reference/look-file-format.md)).

## Part 2: Closing the loop with the camera

### 1. Check the fitter on the camera

A low difference between the model and the target only means the model agrees with the LUT; you still need to verify that the camera hardware agrees with the model. `lut camera-check` runs one full check over USB ([commands-lut.md](commands-lut.md#lut-camera-check)):

```sh
uv run epm2mod lut camera-check --log LOG
```

It uploads 12 fitted test LUTs to the camera, develops `PB130001.ORF` with ART BKT, reads the 13 resulting JPEGs, and restores your original camera settings and look pack. Before scoring the LUTs, it compares the new Natural JPEG against the Natural patches stored in `lut-model.json`; if the difference exceeds 1.0 ΔE2000, a camera setting is wrong and the command stops.

For each color group, the check reports the mean `camera-model` and `camera-LUT` differences ([step 6](#6-compare-two-colors)). If `camera-model` is high, the model needs correction. If `camera-model` is low but `camera-LUT` is high, either the camera's fixed stages cannot reach the LUT's colors or the fitter's settings need tuning.

In the camera check of 2026-12-15, all 12 test LUTs passed. `camera-model` ranged from 0.56 to 0.75 across all colors. `camera-LUT` was 0.63 for the identity LUT, which changes nothing. It was 2.63 for teal-orange, which asks for more than the camera's stages can do.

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

The model is close to the camera, but not exact. So the first JPEG from the camera misses the target by a little more than the model said. One more fit, corrected with that JPEG, removes most of what the model got wrong. We refined most of the film simulations in the catalog this way.

Call the first stage values A, and the corrected ones B:

1. **Measure A.** Load A onto the camera, develop `PB130001.ORF`, and read the patches.
2. **Compute the correction for each patch.** It is what the model got wrong: `correction = camera(A) − model(A)`.
3. **Fit again, starting from A.** Use the same targets and weights, but add the correction to every prediction: `corrected prediction = model(new values) + correction`. The result is B.
4. **Measure B.** Load B onto the camera, develop the RAW again, and compare the JPEG with the target.
5. **Decide whether to repeat.** Stop when another fit predicts little gain. One round is usually enough.

This works because B is close to A. The model makes nearly the same mistake for both, so the correction measured with A also holds for B.

For the example patch, the numbers are:

| | Red | Green | Blue |
|---|---|---|---|
| Target | 159.9 | 76.8 | 79.9 |
| Model with A | 158.9 | 76.6 | 80.3 |
| Camera with A | 161.0 | 76.0 | 81.0 |
| Correction (camera − model) | +2.1 | −0.6 | +0.7 |
| What the model must give with B (target − correction) | 157.8 | 77.4 | 79.2 |

The last row is arithmetic to show the idea: we did not refit this LUT. A fit also cannot move one patch alone. It looks for the 82 values that bring all corrected patches closest to their targets.

[fit_film2.py](../../experiments/2026-11-09-film-portra/fit_film2.py) does this with `--anchor READING OLD_FIT.npz`. Two details matter if you write your own:

- **Clipped patches get no correction.** If a channel in the JPEG is 2 or lower, or 253 or higher, its true value is unknown. The fit uses the model alone for that patch.
- **The correction is applied before the chroma curves.** They are the last stage, and B has different ones. So undo A's chroma curves on the JPEG color, add the change in the model up to that stage, and then apply B's chroma curves.

This is the correction round for Portra 400 on the camera:

| Portra 400, mean ΔE2000 | Natural colors | Near-grays | Gray ramp |
|---|---|---|---|
| A, measured | 1.47 | 1.56 | 1.32 |
| B, predicted | 1.30 | 1.14 | 0.52 |
| B, measured | 1.31 | 1.10 | 0.77 |

`lut convert` and the website fit once, with the model alone. They do not do this correction.

A correction helps one film simulation. If many of them miss in the same way, the model is wrong, so go back to Loop 1 and fix the model. When `camera-model` exceeds its limit, refit its constants (`K`, `satPerGain`, and `clamp`) from a camera-check JPEG folder:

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
