# Camera run for a better camera model

The run develops synthetic RAWs in the camera with 300 settings, to see whether the camera model that `lut convert` uses can be more accurate. The shipping limits below were written on 2026-12-30, before any picture of this run existed.

## What is developed

ART BKT develops one RAW with 12 settings and Natural, so a batch gives 13 JPEGs. A look pack carries the settings: no flash is needed.

| RAW | Batches | Role |
|---|---|---|
| Coverage, `cover-00` to `cover-23` | 24 | Fit the model. Each RAW has about 1,680 other colors and the same 300 anchor colors. |
| Coverage, `cover-24` | 1 | Score only. No fit uses its colors or its settings. |
| Normal, three RAWs | 10 | Score only, with 60 of the held-out settings, each on two of the RAWs. The colors come from photos and published reflectances. |
| `PB130001.ORF` | 2 | Link to the past scores, and a check for drift. The file is unchanged. The first pilot has a third batch. |

The main run has 37 batches. At 197 s per batch, this takes 2.0 hours. The numbers in the table are for 80 px patches, which the second pilot must confirm first. The number of batches is the same for every patch size.

Half of the coverage patches spread evenly over the sensor range in steps of equal visible size. The others lie near clipping, the sign change after the color matrix, the chroma limit, the borders of the six-axis sectors, and in dark saturated colors. `cover.py` writes the RAWs.

`settings.py` writes the settings: 108 change one stage, 48 change two stages, 104 change all stages from mild to extreme, 36 lie near existing fits, one is neutral, and three repeat. It holds out 61 of them, about 20 % of each type.

The 12-region stage stays out: a look pack has no field for its table, so a test needs its own firmware build.

## What is known before the run

- The camera repeats itself exactly. Natural of `PB130001.ORF` has the same image data, byte for byte, in four earlier runs. Equal colors at different places of one picture also read the same (669 pairs, mean difference 0.000).

## The normal RAW

`normal.py` chose the colors. They were frozen on 2026-12-30, before any camera result: `normal.ORF` has sha256 `394603c5f2bfabfa4f0f06657441dafd7ea3eb8c108856cce8700969d560338f`.

`spread.py` lays the same 6,032 colors out in larger patches, with the same share of each group in every RAW. It checks that each frozen color is there once. For 80 px patches:

- `normal-0.ORF`: sha256 `35e06a928ae2e6d62da81d470d34f5ec6d78c1965b832e52c8523bcabdc34bf2`
- `normal-1.ORF`: sha256 `cc0041455aa4463a6b9d09daca38c75f21cdc8f87019f8b429b8d01b3c89170d`
- `normal-2.ORF`: sha256 `96725dc0bbc3e289287d14b3e3437f46b2743f2f2355070f84fee836822885ba`

| Group | Colors | From photos | From reflectances | Median L* | Median chroma |
|---|---|---|---|---|---|
| Skin | 1,206 | 0 | 1,206 | 52 | 21 |
| Foliage | 905 | 452 from 6 scenes | 453 | 29 | 21 |
| Sky and water | 905 | 905 from 6 scenes | 0 | 57 | 12 |
| Neutrals | 905 | 452 from 7 scenes | 453 | 60 | 3 |
| Warm indoor light | 603 | 301 from 1 scene | 302 | 43 | 17 |
| Night | 603 | 301 from 1 scene | 302 | 22 | 10 |
| Other | 905 | 452 from 7 scenes | 453 | 43 | 17 |

The local photos show only nine distinct scenes. All other local RAWs, about 770, come from tests and are left out. Within a group, each scene gives the same number of colors, evenly by lightness. A photo color is the mean of a uniform 16 x 16 px block of linear sensor data, without clipped or noisy blocks.

Skin tones from CIE L* 26 to 74 have equal weight. The exposure of 70 % of the skin colors is within one stop of correct for that tone, 25 % is one to two stops off, and 5 % is two to two and a half stops off. The foliage in the local photos has a median L* of 28 with equal weight per scene, so the foliage group is not darker than real photos.

Scores use the seven groups. The hue names on the contact sheet are only a description.

Sources of the reflectances:

- Skin: [Reference Data Set of Human Skin Reflectance](https://doi.org/10.18434/M38597), NIST, a US government work. It has 100 subjects, with few dark tones. `normal.py` adds darker skin by an absorption that follows the median a* and b* of the [International Skin Spectra Archive](https://doi.org/10.6084/m9.figshare.28228571). No spectrum of that archive is used, because its page names no license.
- Leaves and materials: [USGS Spectral Library Version 7](https://doi.org/10.5066/F7RR1WDJ), public domain.

Limits:

- The camera's spectral response is not measured. The reflectances are converted with the CIE observer and the camera's color matrix.
- The darker skin tones are modeled, not measured.
- Warm indoor light and night each rest on one photo.

## First pilot: 32 px patches do not hold

`PB130001.ORF` with 48 px patches and a coverage RAW with 32 px patches were developed with the same 12 settings on 2026-12-30. The limits asked for the same color in both sizes, and next to similar and different neighbors. 23 limits were missed.

| Comparison, over the 13 pictures | Mean ΔE2000 |
|---|---|
| 32 px against 48 px, next to similar colors | 0.004 to 0.076 |
| 32 px next to different colors against next to similar colors | 0.43 to 0.70 |

The difference has two causes:

- **Blending.** The color of a neighbor reaches the center of a 32 px patch. With the reading window placed correctly, equal colors next to different neighbors still differ by 0.29 to 0.45 on average.
- **Placement.** The reader found the patches by matching brightness patterns. In a coverage RAW, neighbors look alike, so the match was up to 10 px off in the corners. The lens correction is the same in every picture, so one map now places all patches. It is 0.2 px off on average in `PB130001.ORF`, and at most 0.6 px in the coverage RAW (`geometry.py`).

The place in the frame is not a cause: 779 pairs of equal colors in `PB130001.ORF`, spread over the frame, read exactly the same in all 13 pictures.

Next to a contrast of 100 codes or more, this share of places in the 48 px patches differs from the center (`bleed.py`):

| Distance from the edge | Differs at all | Differs by more than 1 code |
|---|---|---|
| 8 px | 55 % | 33 % |
| 12 px | 30 % | 15 % |
| 16 px | 5.9 % | 4.3 % |
| 20 px | 0.4 % | 0.3 % |
| 23 px | 1.1 % | 0.5 % |

The difference does not end before the center of a 48 px patch, so these pictures cannot show how far a neighbor reaches.

Two more results of this pilot:

- The camera used the settings of the look pack. In `PB130001.ORF`, all 12 pictures are nearer to the prediction for their own setting than to any other (`check_pack.py`). Between the two RAWs, the shared colors differ by at most 0.074 for the same setting, and by at least 0.52 for any other.
- Playback does not list a file that was written over USB until the camera restarts. RAW Data Edit therefore developed another photo at the first try. The runner now restarts the camera after it writes the RAW, and stops when a JPEG does not carry the time of the RAW.

## Second pilot: which patch size has no blending

`pilot2.py` writes two RAWs, so the pilot has two batches. They have 20 colors in patches of 32, 48, 64, 80, 96 and 128 px. In each third of the frame, each color stands in each size next to a similar color, a very different saturated color, and black or white. `judge_pilot.py` prints the verdict. The limits were written before the run. The camera repeats itself exactly, so the same color must read the same:

1. **Place in the frame:** in the 128 px patches next to similar colors, at least 99 % of the comparisons between the three thirds are identical, and none differs by more than one code.
2. **Reading:** in all 13 pictures, at least 99 % of the patches of a size read the same as the 128 px patches next to similar colors, and none differs by more than one code.
3. **Distance:** the reading window starts at least 4 px beyond the reach of a neighbor. The reach is measured in the 128 px patches. It ends where at most 0.1 % of the places differ from the center.
4. **Control:** the 32 px patches must miss limit 2. If they do not, the pilot cannot see blending and proves nothing.

The run uses the smallest size that holds together with all larger sizes. If no size holds, a larger patch is not the cure.

### Result, 2026-12-30: 64 px holds, and the main run uses 80 px

A neighbor reaches 19 px into a patch (V). The place in the frame changes nothing (V).

| Patch | Window starts at | Next to a saturated color | Next to black or white | Verdict |
|---|---|---|---|---|
| 32 px | 10 px | 50.0 % identical, up to 4 codes off | 44.9 % identical, up to 3 codes off | fails, as the control must |
| 48 px | 18 px | identical | identical | fails limit 3: the window starts inside the reach |
| 64, 80, 96 and 128 px | 26, 34, 42 and 58 px | identical | identical | holds |

The rule gives 64 px. The main run uses 80 px instead, decided after the result: the owner asked for no risk of blending, 80 px leaves 15 px between the reach and the window, and the number of batches is the same.

The main kit has 80 px patches, where the window starts 34 px from the edge. For another size N:

```
python cover.py KIT DONOR 0 24 N
python spread.py KIT NORMAL_NPZ DONOR N
python plan.py KIT
```

## When a new model ships

All of these must hold. A model form is chosen without looking at them.

1. On the held-out settings, the mean over all coverage colors falls by at least 0.06 ΔE2000, a tenth of the present error, and the 95th percentile does not rise. On `cover-24` the mean also falls.
2. On the normal RAW, no group is worse by more than 0.02: skin, foliage, sky and water, neutrals, warm indoor light, night, and other. The camera's repeatability is zero, so 0.02 allows only for the rounding of the reading.
3. On the 12 test LUTs and the earlier film simulation readings, the mean is not worse by more than 0.02.

The error is compared with the floor that rounding to 8 bits causes, which the model with rounded luma, Cb, Cr and RGB gives.

## Comparison run: the fits of both models in the camera

The final score showed how well each model predicts the camera. It did not show which model gives the better LUT fit, because no fit of the new model has been in the camera. This run measures the fits of both models for 24 LUTs. It has 12 batches, which take about 27 minutes at 130 s per batch.

### What is developed

- **LUTs 1 to 12** are the project's 12 test LUTs. The shipped fits of these LUTs are the ones that the project keeps in `data/films/lut-check`.
- **LUTs 13 to 24** are new to both models and to the tuning of the fitter. They come from the RawTherapee Film Simulation Collection, version 2015-09-20, by Pat David, Pavlov Dmitry and Michael Ezra (CC BY-SA 4.0). The files and the fits made from them stay out of the repository.
- **Fits:** each LUT is fitted with the shipped model and with the new model. The fitter, its settings, its start and the RAW that it fits on are the same.
- **Look packs:** four packs of six LUTs. Both fits of a LUT are in the same pack, and the first place alternates between the models.
- **RAWs:** `normal-0`, `normal-1` and `cover-24`, all with 80 px patches. No fit of the new model used their colors.
- **Target:** the LUT applied to the color of Natural in the same batch, as in `docs/dev/lut-fitter.md`.

`compare.py choose` picked LUTs 13 to 24 by properties of the LUT alone, before any fit of this run. The 12 LUTs of the catalog, black and white LUTs, and LUTs that turn black lighter than white are left out. That last condition was added after the first pick contained `ColorNegative`, which no camera setting can imitate. From the other 210 LUTs, the rule takes the highest two of each property, one for each film, and four at random with a fixed seed. An earlier study had fitted this collection with the shipped model. The rule does not use its scores.

| LUT | File | Chosen as | Mean chroma | Mean L* | L* range, 5 % to 95 % | L* of black | sha256 |
|---|---|---|---|---|---|---|---|
| 13 | `Polaroid/Polaroid Time Zero (Expired) Cold 4.png` | saturated | 35.0 | 62.4 | 40.1 | 44.0 | `1ea8595d9ed1` |
| 14 | `CreativePack-1/BleachBypass1.png` | bright | 8.5 | 69.5 | 87.9 | 1.4 | `88292621d456` |
| 15 | `CreativePack-1/CrispWarm.png` | high contrast | 22.5 | 50.8 | 98.9 | 0.0 | `dd32e802747c` |
| 16 | `Polaroid/Polaroid PX-100UV+ Warm 5 ++.png` | lifted black | 3.4 | 61.0 | 38.3 | 42.5 | `a5bb47e3a594` |
| 17 | `Fuji/Fuji Superia 200 XPRO.png` | saturated | 33.3 | 53.3 | 77.4 | 0.0 | `f1d7a2a0fd16` |
| 18 | `Polaroid/Polaroid 690 Warm 5 ++.png` | bright | 19.0 | 62.1 | 61.7 | 33.2 | `ae7e3ffca5b1` |
| 19 | `Kodak/Kodak Elite 100 XPRO.png` | high contrast | 23.0 | 51.4 | 92.9 | 0.0 | `34b832630c03` |
| 20 | `Polaroid/Polaroid PX-70 Cold 5 ++.png` | lifted black | 27.8 | 61.8 | 51.3 | 37.4 | `4a0a7a98c1d4` |
| 21 | `CreativePack-1/TensionGreen4.png` | random | 9.0 | 47.5 | 90.6 | 4.7 | `f367f859ca4c` |
| 22 | `CreativePack-1/NightFromDay.png` | random | 19.5 | 21.9 | 43.3 | 0.0 | `98a0f43c7054` |
| 23 | `Fuji/Fuji FP-100c Negative 2 -.png` | random | 14.1 | 55.8 | 83.9 | 7.6 | `83de1238bef9` |
| 24 | `Polaroid/Polaroid PX-680 Warm 3.png` | random | 23.1 | 57.4 | 63.6 | 22.7 | `53c3b35b4c82` |

### How much chance moves a fit

Each fit was repeated for three copies of the LUT, with every value moved by up to a quarter of an 8-bit code. For most LUTs, the error of the fit moves by about 0.03. Two LUTs are different, because the search of the fitter stops at another solution for each copy:

| LUT | Error of the four fits, shipped model | Error of the four fits, new model |
|---|---|---|
| 17, Superia 200 XPRO | 1.65 to 3.39 | 1.63 to 3.86 |
| 20, PX-70 Cold 5 | 0.88 to 1.78 | 0.86 to 0.89 |

Both numbers are predictions on the normal RAWs. Chance on one such LUT can move the mean of 24 LUTs by more than the limit below.

### The limits, written before the run

They were set on 2026-12-30. No picture of these fits existed. The forecast below did exist.

A LUT does not count when its four fits differ by more than 0.30 with either model. That leaves out LUTs 17 and 20. They are measured and reported. All other numbers are means over the remaining 22 LUTs, and each LUT has the same weight. The error of a LUT is the mean ΔE2000 over all colors of the three RAWs.

1. **Better:** the mean error falls by at least 0.05, and the 95 % range of the change is below 0. The range comes from drawing the LUTs again.
2. **Largest loss:** no LUT gets worse by more than 0.10. This is three times what chance moves a usual fit.
3. **Worst colors:** the mean of the 95th percentiles does not rise by more than 0.05.
4. **Photos:** the mean error on the two normal RAWs does not rise by more than 0.02.
5. **Groups:** none of skin, foliage, sky and water, neutrals, warm indoor light, night, and other gets worse by more than 0.05.

| Verdict | When |
|---|---|
| Ship | All five hold |
| About the same | 2 to 5 hold, but not 1, and the mean error does not rise by more than 0.02 |
| Do not ship | Anything else |

"About the same" uses 0.02 because rounding to 8 bits is the only noise of the camera, and the mean over thousands of colors hides changes below that. In this case the measurement gives no reason for or against the new model.

### The forecast

`test_compare.py` also scores a made-up camera that is exactly the new model. This is the best case for the new fits. Even then, the verdict is "do not ship":

| Limit | Forecast | |
|---|---|---|
| 1. Mean error falls by 0.05 or more | 0.039 | missed |
| 2. Largest loss of one LUT, at most 0.10 | 0.178, teal orange | missed |
| 3. 95th percentile | -0.17 | passed |
| 4. Normal RAWs | +0.001 | passed |
| 5. Foliage, at most 0.05 | +0.062 | missed |
| 5. The other six groups | -0.041 to +0.011 | passed |

The gain is in the coverage RAW, -0.12. On the normal RAWs there is none. Teal orange loses only on the coverage RAW, on colors that no setting reaches. The limits were not changed to fit this forecast. The real camera differs from both models, so only the run can decide.

### How to run it

Copy `run_camera.py`, `reader.py`, `lens_map.py` and the kit to the computer that drives the camera. Then run this in `cli/` of the checkout there, with `PYTHONPATH` set to that checkout's `src` and the folder of the scripts. Use a new folder for RUN:

```
python run_camera.py KIT RUN .. --plan compare --check
python run_camera.py KIT RUN .. --plan compare
```

Afterwards, in `camera-run/`, with the kit that also has `fits.pkl`:

```
python read_run.py KIT RUN 8
python compare.py score KIT RUN
```

The score stops when a picture does not show the fit that the look pack holds for it. `test_compare.py` checks the verdicts on made-up cameras.

### Result, 2026-12-30: do not ship the new model

All 12 batches ran (156 JPEGs). The numbers are mean ΔE2000 between the camera's picture of a fit and the LUT applied to Natural, over the 22 LUTs that count (V).

| Limit | Shipped | New | Change | Result |
|---|---|---|---|---|
| Mean falls by 0.05 or more, with its 95 % range below 0 | 2.669 | 2.641 | -0.028 (-0.057 to +0.004) | missed |
| No LUT worse by more than 0.10 | | | teal-orange +0.179 | missed |
| 95th percentile rises by at most 0.05 | 10.16 | 10.03 | -0.13 | passed |
| Normal RAWs not worse by more than 0.02 | 1.456 | 1.474 | +0.019 | passed |
| No color group worse by more than 0.05 | foliage 2.284 | 2.359 | +0.076 | missed |

- The gain is in the coverage RAW: 5.138 falls to 5.014. On the photo-like colors, the new fits are better for only 4 of the 22 LUTs.
- The LUTs that no model or fitter had used give the same picture as the 12 test LUTs: -0.032 and -0.024.
- Of the two LUTs left out beforehand because chance moves their fit, Superia 200 XPRO got worse by 1.89 and PX-70 Cold 5 by 0.03. Counting them would not change the verdict.
- The first 12 LUTs were scored once before the run ended, because the owner asked. The limits did not change.
- The runner reported one new file on the card. It was the empty movie of an earlier webcam test, which the card's list showed only after a restart.
