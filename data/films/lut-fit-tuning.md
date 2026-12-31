# LUT fitter settings: the evidence

`epm2mod lut tune` writes this file. Run the command again in place of editing it.

The corpus is the 15 test LUTs of web/packages/ui/src/test/luts. A configuration passes the rule when two things hold:

- No LUT's natural or skin score (mean ΔE2000) is worse than the base configuration's by more than that LUT's noise band or 0.10, whichever is larger. The noise band is the change after moving every LUT value by up to a quarter of an 8-bit code, and at least 0.02.
- No LUT's red clip rises by more than 0.25 percentage points, and no LUT's bright warm score by more than 0.10.
- Its slowest fit of velvia-like.cube, dimmed-white.cube and teal-orange.cube in the website's code path takes 60 s or less on the tuning computer.

Of the configurations that pass, the lowest sum over all LUTs wins. The sum adds these scores:

- natural, skin and highlights: mean ΔE2000;
- gray tint: the mean a*, b* distance of the gray ramp;
- bright warm: mean ΔE2000 of the colors with L* over 65, chroma 50 or more and a red to yellow hue;
- a tenth of red clip: the percentage of colors whose red reaches 255 where the LUT's does not.

The configurations are timed in the order of their sums until one is fast enough.

The winner is **base**.

| Configuration | Passes | Sum | Seconds per fit | First failure |
|---|---|---|---|---|
| base | yes | 100.73 | 47.9 |  |
| 40 evaluations | no | 102.57 |  | colour-pop-red.cube skin 3.82 to 4.63 |
| 20 evaluations | no | 115.00 |  | bleach-bypass.cube skin 0.56 to 0.74 |

The table gives each LUT's scores as base → winner, and the noise band of its natural and skin scores.

| LUT | Natural | Skin | Highlights | Gray tint | Bright warm | Red clip % | Noise (natural, skin) |
|---|---|---|---|---|---|---|---|
| bleach-bypass.cube | 0.77 → 0.77 | 0.56 → 0.56 | 0.78 → 0.78 | 0.24 → 0.24 | 3.39 → 3.39 | 1.35 → 1.35 | 0.02, 0.03 |
| bright-desaturating.cube | 1.48 → 1.48 | 1.87 → 1.87 | 1.43 → 1.43 | 0.30 → 0.30 | 3.97 → 3.97 | 2.63 → 2.63 | 0.07, 0.02 |
| colour-pop-red.cube | 2.56 → 2.56 | 3.82 → 3.82 | 1.56 → 1.56 | 0.29 → 0.29 | 0.00 → 0.00 | 0.00 → 0.00 | 0.15, 0.02 |
| cross-process.cube | 0.71 → 0.71 | 0.59 → 0.59 | 0.60 → 0.60 | 0.48 → 0.48 | 1.86 → 1.86 | 0.10 → 0.10 | 0.02, 0.02 |
| dimmed-white.cube | 0.69 → 0.69 | 0.67 → 0.67 | 0.90 → 0.90 | 0.29 → 0.29 | 5.39 → 5.39 | 0.08 → 0.08 | 0.07, 0.08 |
| dimmed-white_F-Log2C.cube | 0.86 → 0.86 | 0.79 → 0.79 | 0.99 → 0.99 | 0.46 → 0.46 | 4.43 → 4.43 | 0.14 → 0.14 | 0.02, 0.04 |
| faded-matte.cube | 0.59 → 0.59 | 0.53 → 0.53 | 0.66 → 0.66 | 0.20 → 0.20 | 2.21 → 2.21 | 0.11 → 0.11 | 0.02, 0.09 |
| hue-rotate-20.cube | 1.40 → 1.40 | 1.61 → 1.61 | 1.55 → 1.55 | 0.46 → 0.46 | 8.52 → 8.52 | 0.39 → 0.39 | 0.02, 0.02 |
| identity.cube | 0.59 → 0.59 | 0.51 → 0.51 | 0.49 → 0.49 | 0.18 → 0.18 | 0.76 → 0.76 | 0.50 → 0.50 | 0.02, 0.02 |
| mono-red-filter.cube | 0.37 → 0.37 | 0.49 → 0.49 | 0.35 → 0.35 | 0.00 → 0.00 | 0.00 → 0.00 | 0.64 → 0.64 | 0.03, 0.04 |
| pink-highlights.cube | 0.61 → 0.61 | 0.53 → 0.53 | 0.61 → 0.61 | 0.35 → 0.35 | 1.01 → 1.01 | 0.61 → 0.61 | 0.04, 0.05 |
| split-tone.cube | 0.83 → 0.83 | 0.58 → 0.58 | 1.11 → 1.11 | 0.41 → 0.41 | 2.17 → 2.17 | 1.13 → 1.13 | 0.02, 0.02 |
| teal-orange.cube | 3.08 → 3.08 | 1.64 → 1.64 | 1.69 → 1.69 | 0.71 → 0.71 | 3.09 → 3.09 | 0.21 → 0.21 | 0.02, 0.17 |
| velvia-like.cube | 1.20 → 1.20 | 0.94 → 0.94 | 1.18 → 1.18 | 0.31 → 0.31 | 5.38 → 5.38 | 0.89 → 0.89 | 0.02, 0.09 |
| vivid.cube | 1.01 → 1.01 | 1.08 → 1.08 | 0.81 → 0.81 | 0.30 → 0.30 | 4.84 → 4.84 | 1.45 → 1.45 | 0.02, 0.02 |
