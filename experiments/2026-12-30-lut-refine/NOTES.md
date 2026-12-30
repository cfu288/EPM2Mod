# LUT refine: is a further refit of the camera model worth shipping? (2026-12-30)

`epm2mod lut refine` develops a fitted LUT on the camera, corrects the fit from the reading, and repeats. The command is on the branch `lut-refine` and not in the tool. [PLAN.md](PLAN.md) has its criteria. These notes record what a better camera model could add. Numbers are mean ΔE2000 between the model and earlier camera readings, unless stated.

**Result: do not ship the new model yet.** The camera run found what the model lacks: the camera takes chroma away in bright colors. A model with this step describes the camera three times better on the settings and colors that no fit used: 0.95 falls to 0.31. But it misses one of the 13 frozen limits, because foliage gets worse by 0.026 where 0.02 is allowed. And the 12 test LUTs, fitted again, hardly change: the median error goes from 0.97 to 0.96. See [The camera run](#the-camera-run). The error of the new fits is only predicted so far. A [comparison run](camera-run/RUN.md#comparison-run-the-fits-of-both-models-in-the-camera) with 12 batches is prepared to measure it.

The camera then developed 24 LUTs fitted with each model. The new fits are 0.028 better on average and 0.019 worse on photo-like colors, so the shipped model stays. See [the comparison run](camera-run/RUN.md#result-2026-12-30-do-not-ship-the-new-model).

The sections before that one use only the readings from before the run.

## Error of the shipped model

| Readings | Filters | All | Skin | Neutrals | Reds | Greens | Blues | Saturated | Highlights |
|---|---|---|---|---|---|---|---|---|---|
| Film simulations | 28 | 0.616 | .50 | .69 | .54 | .51 | .51 | .39 | .50 |
| Test LUTs | 12 | 0.640 | .62 | .75 | .63 | .55 | .58 | .53 | .54 |

Neutrals are worst. The 12 RawTherapee filters average 0.595. Three film readings are left out (superia-reala, portra-800, vision3-250d). They are 3.3 to 3.6 off, and none of 143 fit files explains them.

The error rises with the saturation gain (r = +0.52) and falls with the steepness of the tone curve (r = -0.52). The hue and saturation settings, the curve spread and the matrix show no relation.

## Rounding is most of the error

A JPEG holds whole numbers for luma, Cb, Cr and RGB. This rounding alone moves the model by 0.42. A model that rounds the same way is closer to the camera: films 0.616 to 0.528, the other two families 0.617 to 0.573. This is a limit of the reading. It does not make a fitted LUT better.

## Refit, scored on the family left out

The refit changes K, the saturation factor and the 36 six-axis numbers.

| Family left out | Shipped | Refit | Better for |
|---|---|---|---|
| Test LUTs | 0.640 | 0.630 | 12 of 12 |
| RawTherapee | 0.595 | 0.593 | 8 of 12 |
| Film simulations | 0.616 | 0.629 | 3 of 28 |

The shipped model was fitted on the film simulations, so its score there is not held out.

## A fault in the model at raw value 0

At a raw value of exactly 0, `lutfit.odd()` returns 0. The camera returns the first entry of the tone curve. In the 30 filters with lifted black, the first entry matches the camera within about 1 to 3 codes. For Time Zero the model gives 0,0,0, the first entry gives 206,134,65, and the camera gives 207,133,62.

Only 6 of the test patches have a raw value of 0,0,0. A correction changes `lutfit.py` and the fitter on the website, so it is not made here.

## What `lut refine` gains in simulation

12 LUTs, three rounds at most, made-up camera:

| Made-up camera | Median error before | After |
|---|---|---|
| The model plus the misses that the real camera showed | 0.94 | 0.93 |
| Saturation 8 % and exposure 4 % higher than the model | 1.51 | 0.93 |

In the first case, 4 LUTs improved, 2 had a worse round that the command rejected, and 6 stopped after one development. The present camera is close to the model, so the command mostly confirms the first fit. It helps when a camera differs from the model.

The first correction computed from the real readings of 24 LUTs predicts a median error of 0.86 instead of 0.94. It predicts a gain of 0.05 or more for 10 of the 24.

## The 12-region table

A look pack record has no field for this table, so testing it needs a firmware build. Earlier fits with the table differ from fits without it by -0.04 to 0.14. This is a separate experiment.

## The camera run

[RUN.md](camera-run/RUN.md) has the design, the two pilots, and the shipping limits, which were written before any picture. The main run developed 37 batches on 2026-12-30.

### The data

- All 481 JPEGs are there, and each has the sha256 of the run's log.
- 292 anchor colors read exactly the same in Natural of all 25 coverage RAWs.
- `PB130001.ORF` with the same look pack reads exactly the same in the pilot and at the end of the main run, in all 13 pictures.

### What the model lacks

When the brightest channel after the tone curve is above about 208, the camera multiplies Cb and Cr by a factor. It falls in a straight line from 1 at 208 to 0.906 at 256. The factor comes after the limit of Cb and Cr, and before the stored chroma curves. The brightest channel after the tone curve explains it better than the brightest channel before it, or luma. The limit itself is 128, not 124. The earlier impression that the camera stops at 243 was this factor on the limit.

The form was chosen with 228 training settings and the colors of 24 RAWs. In each of four rounds, six RAWs and their settings were left out:

| Form | Mean | 95 % |
|---|---|---|
| Shipped model | 1.020 | 2.87 |
| Constants refitted | 0.789 | 1.97 |
| Refitted, with the factor for bright colors | 0.321 | 0.81 |
| The same, with a luma offset of -0.47 | **0.311** | **0.79** |
| The factor as a free table of nine values | 0.310 | 0.79 |
| The factor after the chroma curves | 0.393 | 1.05 |

The form in bold was fitted to all training data (`camera-run/new_model.py`). It gives the first entry of the tone curve at a raw value of 0, as the camera does. Rounding to 8 bits alone is about 0.21, so little is left to find.

### The final score

The parts that no fit had used were scored once with this model:

| Limit | Shipped | New | |
|---|---|---|---|
| 1. Held-out settings, mean falls by 0.06 or more | 0.953 | 0.305 | passed |
| 1. Held-out settings, 95th percentile does not rise | 2.73 | 0.78 | passed |
| 1. `cover-24`, mean falls | 0.817 | 0.306 | passed |
| 2. Normal, skin | 0.615 | 0.537 | passed |
| 2. Normal, foliage | 0.579 | 0.605 | **missed** |
| 2. Normal, sky and water | 0.484 | 0.479 | passed |
| 2. Normal, neutrals | 0.655 | 0.659 | passed |
| 2. Normal, warm indoor light | 0.609 | 0.587 | passed |
| 2. Normal, night | 0.742 | 0.754 | passed |
| 2. Normal, other | 0.591 | 0.566 | passed |
| 3. Earlier readings, film simulations | 0.616 | 0.629 | passed |
| 3. Earlier readings, test LUTs | 0.640 | 0.590 | passed |
| 3. Earlier readings, RawTherapee | 0.595 | 0.513 | passed |

The new model is worse on foliage, night, neutrals, and the film simulations. The shipped model was fitted on the film simulations. The miss on foliage is not chance: 45 of the 60 settings are worse, by at most 0.13, and the 95 % range of the change is +0.015 to +0.037. On skin, 46 of 60 are better, by up to 1.03.

The held-out parts were read a second time to compute this range. No second model was scored on them. Before the form was chosen, the shipped model had been compared with the pilot's `cover-00` for one look pack. That pack includes some held-out settings, and this comparison gave the first hint of the limit at 243.

After this score, seven additions were tried on the training data for muted and dark colors: offsets before the tone tables, and a mix of Cb and Cr. The best one lowers the error of dark muted colors from 0.671 to 0.661. This does not explain foliage, so none was kept.

### What a user would see

The 12 test LUTs were fitted again with the new model (`scripts/new_model_luts.py`). The error of the present fits is measured on the camera. The error of the new fits is predicted: the new model, plus what it misses on the present fit.

| Median of the 12 LUTs | Present fits | New fits |
|---|---|---|
| Mean error | 0.97 | 0.96 |
| 95th percentile | 2.10 | 2.10 |
| Saturated colors | 1.03 | 0.94 |
| Largest error | 5.7 | 6.1 |

The mean gets better for 6 of the 12 LUTs. The largest change is cross process, from 0.86 to 0.77 in the mean, but the model predicts 14.8 for its worst color, where the present fit has 6.4. That color is the near-black fault below, which the shipped model has too, so 14.8 is not a real loss. A fit takes as long as before: 62 s and 63 s in the CLI.

The likely reasons for the small gain are not measured: the test RAW holds few bright saturated colors, and the camera's settings may limit these fits more than the model does.

### A fault that is left

Both models are wrong on near-black colors when a tone curve starts high. The color with raw values 0, 1, 0 in faded matte is 17, 17, 17 on the camera and 0, 17, 0 in both models. The matrix makes its red and blue slightly negative, and the models mirror the start of the tone curve to a large negative value. For clearly negative channels this is right: the new model's mean error there is 0.25, also with raised curves. The camera probably rounds a channel just below 0 to 0.

Real LUTs hit this fault. The camera readings of cross process, split tone, faded matte, and most of the catalog film simulations with a raised curve show it. When a channel just below 0 counts as 0, their mean error on the 16 darkest patches falls, for example from 2.23 to 0.40 for faded matte. In photos it is rare: only colors with raw values of about 0 to 3 are affected. For 225 LUTs of the RawTherapee collection, that is about 0.3 % of the colors in the normal RAWs or less.

The exact limit is unknown. The dark patches need about 2 units at the input of the tone curve, but the coverage RAWs fit best with 0.5. The new model does not correct the fault, because it was found after the final score. Both models have it, so it does not favor either in a comparison.

### If it ships

- **CLI:** `lutfit.py` (`render_pre`, `odd`, `load_model`), and `REFIT_KEYS` in `lutcheck.py`, so that `lut refit-model` knows the new constants.
- **Website:** `renderPre`, `odd`, `ModelData` and `makeModel` in `web/packages/ui/src/lib/lut/model.ts`. The CLI and the website must change together, because a test compares them.
- **Data:** `data/films/lut-model.json`, and `web/scripts/export_lut_model.py`, which writes it.
- **After that:** fit the test LUTs again, update the reference results of the tests and the published accuracy, and measure the new fits on the camera.

### Run it again

KIT is the main kit, RUN has the pictures, and READINGS comes from `scripts/readings.py`. `forms.py` and `fit_model.py` need PyTorch.

```
python read_run.py KIT RUN 8
python forms.py KIT RUN
python forms.py KIT RUN "refit + fade + dy" MODEL
python fit_model.py judge KIT RUN MODEL READINGS
```

The time for all training data, 42 constants, in the same precision (float64):

| | One step: prediction and Jacobian | Whole refit |
|---|---|---|
| RTX 3090 | 0.36 s | 5.1 s |
| Ryzen 9 9900X, 24 threads | 1.21 s | 15.4 s |

In float32 the 3090 takes 0.35 s and 3.8 s, and the constants agree within 0.06 %.
