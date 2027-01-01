# Film simulations: how they are made and measured

The Olympus PEN E-PM2 has no 3D lookup table (LUT), a table that maps input colors to output colors. Instead, EPM2Mod approximates each film simulation by fitting parameters for the camera's built-in color stages so the camera JPEG matches a target software rendering. Across 31 color film simulations measured on the camera, natural colors land at a median ΔE (the size of a color difference, where 1 to 2 is visible only side by side) of 1.04 from their target.

You can use these simulations or build one from a LUT on the website by following the [film simulations guide](../guide/film-looks.md). For details on other parts of the system, see [colour-pipeline.md](colour-pipeline.md) for the hardware stages, [lut-fitter.md](lut-fitter.md) for the fitting process step by step, [commands-lut.md](commands-lut.md) for the LUT fitter command, and [look-file-format.md](../reference/look-file-format.md) for the `EPM2LOOK.BIN` file format.

Building and verifying a simulation follows four steps:

1. Generate or choose a target LUT from another program's film rendering.
2. Run a fitter that searches for stage values whose predicted JPEG is closest to that target.
3. Develop a synthetic RAW file with known color patches on the camera and score the output JPEG in ΔE.
4. Run one camera-anchored correction round to reduce the remaining model error.

The firmware keeps all 12 Olympus art filters. A look pack (`EPM2LOOK.BIN`) on the SD card overwrites only the ART entries it lists.

The catalog (`data/films/catalogue.json`) contains 48 film simulations, all adjusting color and tone without grain or halation, fitted to five other projects that publish film colors:

- 22 fitted to **spektrafilm** (CC BY-SA 4.0).
- 10 fitted to **Spectral Film LUT** (MIT). Because Spectral Film LUT renders the same stocks differently (ΔE 5–9), its catalog entries note "simulated with Spectral Film LUT" (`experiments/2026-11-19-film-sources/NOTES.md`).
- 3 (Nostalgic Neg., Classic Neg., and Bleach Bypass, added 2026-12-07) fitted to **Fujifilm Camera Profiles** by abpy under CC BY-NC-SA 4.0 (no commercial use). Their target is the LUT applied to stock Natural. Each was fitted four ways and developed on the camera on 2026-12-07 (`experiments/2026-12-07-fuji-films/NOTES.md`).
- 12 (added 2026-12-17) fitted with `epm2mod lut convert` to HaldCLUTs of the **RawTherapee Film Simulation Collection** under CC BY-SA 4.0. Their target is the HaldCLUT applied to stock Natural. Their scores are fit scores against the camera model, a program that predicts the JPEG the camera would make from given stage values. All 12 were developed on the camera on 2026-12-17: 11 passed every color region, and Moonlight is slightly off in oranges and yellows ([camera log](../camera-log/2026-12-17-rawtherapee-films-042c.md)).
- 1 (Positive Film, added 2026-12-30) fitted to a measured model of the Ricoh GR III by **ThomasHMD** under CC BY-NC-SA 4.0 (no commercial use). Its target comes from the raw values, not from stock Natural. It is not developed on the camera yet (`experiments/2026-12-30-positive-film/NOTES.md`).

For the full experiment logs and hardware flash history behind these measurements, see `experiments/2026-11-09-film-portra/NOTES.md` (method and model), `experiments/2026-11-20-film-camera-round/NOTES.md` (latest calibration round), and the [camera log](../camera-log/README.md).

## 1. What accurate means

This section defines the target that simulations aim for and the color-difference scale used to score them.

**Target.** Each film simulation uses a 3D LUT mapping V-Log/V-Gamut, the input color format those LUTs expect, to sRGB output colors (a negative printed on paper or print film, or a slide viewed directly). Every measurement below compares the camera output against that software simulation rather than against physical film scans.

**Score.** Color accuracy is measured in **ΔE** (CIEDE2000), a standard perceptual distance between each camera patch and its target patch:

| ΔE | What it looks like |
|---|---|
| below 1 | no visible difference, even side by side |
| 1 to 2 | visible only side by side, if you look for it |
| 2 to 3 | visible at a glance side by side |
| 5 and up | clearly a different color |

A group score (such as "natural colors 1.2") is the mean ΔE across all patches in that group.

## 2. Measure a film simulation with a synthetic test RAW

Photographing physical charts introduces lighting, lens, and white-balance errors as large as the differences being measured. To avoid those errors, you feed the camera a **synthetic RAW** ([emulator/testraw/PB130001.ORF](../../emulator/testraw/PB130001.ORF)) with exact known pixel values. [make_mock2.py](../../experiments/2026-11-09-film-portra/make_mock2.py) and `orfcodec.py` generate it using a real photo header with personal metadata blanked. For patch layouts and camera usage, see [testraw/README.md](../../experiments/2026-11-09-film-portra/testraw/README.md).

1. Write the look pack to the SD card (`epm2mod films set` or `epm2mod look pack`) and copy the test RAW into `DCIM/100OLYMP/`.
2. On the camera, run **Load Looks**. Select each ART entry as **Picture Mode** and develop the RAW with **RAW Data Edit → Current**.
3. Run `read_mock.py` to undo lens distortion correction and read each patch color plus the EXIF white balance and color matrix.
4. Run `check_film.py` to score the JPEG against both the target LUT and the model prediction.

Because the synthetic RAW never changes, builds are directly comparable. Developing the same RAW twice on the same build produces pixel-identical JPEGs (verified 2026-11-20).

Main test image (`PB130001.ORF`):

| Group | Patches | Purpose |
|---|---|---|
| Natural colors | 3,535 | ordinary colors at ordinary brightness; best single summary |
| Hold-out colors | 1,000 | ordinary colors excluded from fitting; honesty check |
| Gray ramps | 644 | neutral tones from black to clipping; tints in shadows and highlights |
| Near-neutrals | 576 | almost-gray colors where small tints show |
| ColorChecker at five exposures | 336 | 24-color chart from two stops under to two stops over |
| Skin series | 45 | skin tones from dark to bright |
| Edge-of-gamut colors | 300 | extreme saturated colors |
| Coarse color cube, markers, repeats | about 480 | coverage, patch location, uniformity |

A second test RAW `PB130002.ORF` fills two thirds of the frame with blue sky and sea and repeats main patches in the remaining third. [make_mock2.py](../../experiments/2026-11-09-film-portra/make_mock2.py) makes it, and the repository does not keep it. A scene-independent film simulation produces identical patch colors in both files.

Synthetic RAW tests do not measure real-world light spectra, scene-dependent sharpening and noise reduction, or live view and movie rendering.

## 3. Fit a film simulation

Fitting searches for the stage parameters (matrix, six-axis, tone curves, saturation, and chroma curves) whose predicted JPEG is closest to the target LUT, then refines them with one camera reading.

1. **Model fit.** Run `fit_film2.py --lut TARGET --name NAME` to optimize stage parameters against the camera model (`model2.py`). The model constants (`calib/model3.npz`) were calibrated on 31 color film simulations developed without the 12-region stage (`experiments/2026-11-20-model-calibration/NOTES.md` §10). On unseen film simulations, it predicts camera output to within 0.6–0.7 ΔE on natural colors.
2. **Camera reading.** Develop `PB130001.ORF` on the camera and read the patches.
3. **Correction.** Refit with `fit_film2.py --name NAME2 --anchor READING FIT.npz`. This predicts each patch as the camera reading plus the modeled delta so only the delta depends on the model. Develop again and score.

One correction round is usually enough. In the 2026-11-21 round, every film simulation landed within 0.02 ΔE of its prediction on natural colors.

## 4. Camera results

This section lists the measured ΔE scores across every tested film simulation and explains where the hardware matches or falls short.

The table reports mean ΔE2000 for camera developments of `PB130001.ORF` on `films-twelve-off` (32 film simulations on 2026-11-21) and `snap-focus` (3 Fujifilm-derived film simulations on 2026-12-07). See `experiments/2026-11-20-model-calibration/NOTES.md` §11. Tri-X (`trix-n3`) was re-measured on 2026-11-22 after correcting its target exposure by two stops (§12).

| Film simulation | Target | Natural colors | ColorChecker × 5 | Skin | Grays |
|---|---|---|---|---|---|
| Portra 400 | spektrafilm | 1.08 | 1.53 | 1.21 | 0.85 |
| Ektachrome | spektrafilm | 1.13 | 1.65 | 1.32 | 0.72 |
| Pro 400H | spektrafilm | 1.00 | 1.39 | 1.02 | 0.64 |
| Kodachrome | spektrafilm | 0.95 | 1.28 | 0.88 | 0.84 |
| Double-X | spektrafilm | — | — | — | — |
| Vis 250D | spektrafilm | 0.97 | 1.53 | 1.15 | 0.71 |
| Velvia | spektrafilm | 1.29 | 1.81 | 1.56 | 0.74 |
| Superia 400 | spektrafilm | 1.21 | 1.95 | 1.56 | 0.75 |
| Provia | spektrafilm | 1.02 | 1.58 | 0.89 | 0.70 |
| Portra 160 | spektrafilm | 1.04 | 1.49 | 1.07 | 0.82 |
| Gold 200 | spektrafilm | 1.07 | 1.53 | 1.24 | 0.71 |
| Vis 500T | spektrafilm | 0.97 | 1.51 | 0.96 | 0.63 |
| Ektar 100 | spektrafilm | 1.05 | 1.76 | 0.99 | 0.79 |
| Portra 800 | spektrafilm | 0.96 | 1.54 | 1.27 | 0.78 |
| Portra 800 +1 | spektrafilm | 1.16 | 2.11 | 1.39 | 0.87 |
| Portra 800 +2 | spektrafilm | 1.36 | 2.53 | 1.78 | 0.92 |
| Tri-X | spektrafilm | 0.98 | 1.89 | 0.56 | 0.32 |
| C200 | spektrafilm | 1.15 | 1.72 | 1.47 | 0.71 |
| UltraMax 400 | spektrafilm | 1.04 | 1.54 | 1.09 | 0.88 |
| Verita 200D | spektrafilm | 0.98 | 1.73 | 1.19 | 0.68 |
| Vis 50D | spektrafilm | 1.03 | 1.60 | 1.08 | 0.64 |
| Vis 200T | spektrafilm | 1.04 | 1.58 | 0.98 | 0.67 |
| Velvia 50 | Spectral Film LUT | 1.05 | 1.79 | 1.02 | 0.60 |
| Natura 1600 | Spectral Film LUT | 1.04 | 2.17 | 1.07 | 0.89 |
| Pro 160S | Spectral Film LUT | 0.99 | 1.78 | 0.92 | 0.89 |
| Superia Reala | Spectral Film LUT | 1.11 | 1.94 | 1.04 | 0.84 |
| Agfa Vista 100 | Spectral Film LUT | 1.09 | 2.04 | 1.33 | 0.88 |
| Vericolor III | Spectral Film LUT | 1.04 | 2.20 | 1.19 | 0.84 |
| Aerocolor IV | Spectral Film LUT | 0.89 | 1.72 | 0.93 | 0.82 |
| Eterna 500 | Spectral Film LUT | 0.92 | 1.52 | 0.80 | 0.63 |
| EXR 200T | Spectral Film LUT | 0.99 | 2.03 | 1.17 | 0.56 |
| FP-100C | Spectral Film LUT | 1.04 | 2.31 | 1.05 | 0.79 |
| Nostalgic Neg. | Fujifilm Camera Profiles | 1.49 | 2.15 | 1.74 | 0.87 |
| Classic Neg. | Fujifilm Camera Profiles | 1.28 | 2.07 | 2.27 | 0.79 |
| Bleach Bypass | Fujifilm Camera Profiles | 1.22 | 2.09 | 1.72 | 0.60 |

The last three rows were measured on 2026-12-07 on `snap-focus` using **RAW Data Edit → ART BKT** without a camera correction round. Their target is each LUT applied to the camera's Natural development of the same RAW.

Medians across the 31 color film simulations (2026-11-21):

- Natural colors: 1.04 (range 0.89–1.36)
- Hold-out colors: 1.06
- ColorChecker: 1.72 (range 1.28–2.53)
- Skin: 1.08
- Grays: 0.75

Before disabling Natural's 12-region table (`films-look-exif`), those medians were 1.19, 1.23, 1.82, 1.14, and 0.84. Stock Natural against the same targets scores 3.9–6.0 on natural colors. Double-X is scored in black and white, where the camera matches the model to 0.11 and the fit is 0.07 L* from target.

How to interpret these scores:

- **Ordinary colors, skin, and grays** are at "visible only side by side" or better for almost every film simulation.
- **Saturated chart colors are the weak spot** (individual patches 3–10 ΔE off, worst when overexposed). The six-axis stage cannot separate neighboring hues or brightness levels, though the 12-region stage could help once its model is accurate enough (`experiments/2026-11-20-model-calibration/NOTES.md` §6).
- **Edge-of-gamut colors stay 11–17 ΔE off** (stock Natural 14–22 ΔE). After the color matrix, negative channels are darkened by tone curves and capped in chroma by the hardware.
- **Measurement floor is about 0.7 ΔE** on natural colors due to 8-bit JPEG quantization and camera rounding.
- **Reference scale.** A 1/10 stop exposure shift moves colors by about 1.2 ΔE, and a 2% auto white balance drift moves them by about 0.7 ΔE.
- **Scene independence.** In the blue-scene test, all 2,194 repeated patches matched the main image (Portra, Ektachrome, and Pro 400H on 2026-11-12).
- **Weakest fits.** Portra 800 +2 (ColorChecker 2.53, skin 1.78) and Portra 800 +1 (2.11) note lower accuracy in the catalog. Among Spectral Film LUT fits, Natura 1600, FP-100C, Vericolor III, and Agfa Vista 100 score 2.0–2.3 on ColorChecker. Nostalgic Neg. (natural 1.49) and Classic Neg. (skin 2.27) fall outside the usual range because of brightness-dependent hue shifts (`experiments/2026-12-07-fuji-films/NOTES.md` §3).

## 5. Limits and open points

This section lists known hardware limits, unmeasured modes, and open camera issues.

- Every fit targets a **software simulation** rather than physical film scans.
- **Nostalgic Neg. and Classic Neg. ship at their hardware-limited best fit.** Their targets shift hue differently in shadows and highlights. Because the six-axis stage shifts a hue identically at every brightness, the fitter trades ordinary colors against skin (`experiments/2026-12-07-fuji-films/NOTES.md` §3 and §9).
- **Fujifilm Camera Profiles targets** apply Provia-to-film LUTs onto Olympus Natural rather than a Fujifilm camera's own Provia rendering.
- Film simulations add no grain or halation.
- Live view and movies display film simulations through stages 1–6 (camera-tested 2026-11-18). Their exact accuracy compared to stills is not measured.
- Shade (7500 K) and Incandescent (3000 K) white-balance presets were measured and hold accuracy (`experiments/2026-11-09-film-portra/NOTES.md` §44).
- RAW Data Edit froze and restarted the camera twice on 2026-11-12. One cause was fixed (`seven-fixes-1`), and the other remains open in the camera log.
- Deep shadows render slightly darker than negative-film targets request (lifted blacks are not fully reproduced).

## 6. Add or change a film simulation

Follow these steps to fit a new target LUT, verify it on the camera, and add it to the catalog.

1. **Generate the target LUT.** For spektrafilm negatives, run `spektrafilm-lut build --film F --print P --input vlog --output srgb --resolution 33` (or `bake_slide.py` for slides). For Spectral Film LUT, use `experiments/2026-11-19-film-sources/scripts/sfl_build.py`.
2. **Fit the model.** Run `fit_film2.py --lut TARGET --name NAME --edge-weight 0.25`.
3. **Test on the camera.** Pack a look file with `uv run epm2mod look pack LIST -o EPM2LOOK.BIN`. Develop `PB130001.ORF` on the camera and score the JPEG.
4. **Correct and re-verify.** Run a camera-anchored correction (§3) and score again.
5. **Commit to the catalog.** Save the `.npz` fit in `data/films/fits/` (use a new filename if an older spec references the previous one) and add an entry to `data/films/catalogue.json`. For a better fit of a film simulation that is in the catalog, add the file at the end of its `fits` list instead, and keep the older ones. The position in the list is the [revision number](../reference/look-file-format.md#revisions-and-firmware-versions). Then run `uv run python web/scripts/export_films.py`, `web/scripts/render_previews.py`, and `uv run epm2mod repo generate`.

To restore stock firmware at any time, flash `firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN`.
