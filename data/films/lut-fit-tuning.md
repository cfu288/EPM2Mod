# LUT fitter settings: the evidence

`epm2mod lut tune` writes this file. Run the command again in place of editing it.

The corpus is the 15 test LUTs of web/packages/ui/src/test/luts and 3 more. A configuration passes the rule when two things hold:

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
| base | yes | 114.13 | 47.6 |  |
| neutral 5 | no | 113.38 |  | bleach-bypass.cube bright warm 3.68 to 3.93 |
| neutral 10 | no | 114.23 |  | bleach-bypass.cube bright warm 3.68 to 3.86 |
| neutral 20 | no | 113.74 |  | bleach-bypass.cube bright warm 3.68 to 3.96 |
| plain gray highlights | no | 114.08 |  | bleach-bypass.cube red clip 0.68 to 1.97 |
| hard 1 | no | 111.94 |  | bleach-bypass.cube red clip 0.68 to 2.63 |
| hard 2 | no | 110.90 |  | bleach-bypass.cube red clip 0.68 to 1.24 |
| multi-start | no | 114.05 |  | bleach-bypass.cube red clip 0.68 to 2.58 |
| neutral 20, multi-start | no | 113.63 |  | bleach-bypass.cube bright warm 3.68 to 3.86 |
| neutral 20, plain gray highlights | no | 117.06 |  | cross-process.cube skin 0.59 to 0.70 |

The table gives each LUT's scores as base → winner, and the noise band of its natural and skin scores.

| LUT | Natural | Skin | Highlights | Gray tint | Bright warm | Red clip % | Noise (natural, skin) |
|---|---|---|---|---|---|---|---|
| bleach-bypass.cube | 0.73 → 0.73 | 0.65 → 0.65 | 0.72 → 0.72 | 0.10 → 0.10 | 3.68 → 3.68 | 0.68 → 0.68 | 0.02, 0.09 |
| bleach_bypass.cube | 0.88 → 0.88 | 1.66 → 1.66 | 0.77 → 0.77 | 0.12 → 0.12 | 0.00 → 0.00 | 0.00 → 0.00 | 0.02, 0.02 |
| bright-desaturating.cube | 1.57 → 1.57 | 2.15 → 2.15 | 1.47 → 1.47 | 0.17 → 0.17 | 2.97 → 2.97 | 1.02 → 1.02 | 0.04, 0.06 |
| classic_neg.cube | 1.16 → 1.16 | 2.18 → 2.18 | 0.91 → 0.91 | 0.16 → 0.16 | 3.72 → 3.72 | 0.00 → 0.00 | 0.02, 0.05 |
| colour-pop-red.cube | 1.28 → 1.28 | 5.74 → 5.74 | 0.54 → 0.54 | 0.20 → 0.20 | 0.00 → 0.00 | 0.03 → 0.03 | 0.02, 0.08 |
| cross-process.cube | 0.68 → 0.68 | 0.59 → 0.59 | 0.59 → 0.59 | 0.60 → 0.60 | 1.39 → 1.39 | 0.39 → 0.39 | 0.02, 0.02 |
| dimmed-white.cube | 0.82 → 0.82 | 0.71 → 0.71 | 0.41 → 0.41 | 0.15 → 0.15 | 4.11 → 4.11 | 0.00 → 0.00 | 0.02, 0.02 |
| dimmed-white_F-Log2C.cube | 0.96 → 0.96 | 0.80 → 0.80 | 0.68 → 0.68 | 0.34 → 0.34 | 4.04 → 4.04 | 0.00 → 0.00 | 0.02, 0.04 |
| faded-matte.cube | 0.65 → 0.65 | 0.68 → 0.68 | 0.41 → 0.41 | 0.16 → 0.16 | 1.44 → 1.44 | 0.00 → 0.00 | 0.02, 0.05 |
| hue-rotate-20.cube | 1.26 → 1.26 | 1.53 → 1.53 | 0.99 → 0.99 | 0.16 → 0.16 | 8.76 → 8.76 | 0.87 → 0.87 | 0.02, 0.02 |
| identity.cube | 0.78 → 0.78 | 0.52 → 0.52 | 0.52 → 0.52 | 0.14 → 0.14 | 1.09 → 1.09 | 0.27 → 0.27 | 0.02, 0.02 |
| mono-red-filter.cube | 0.38 → 0.38 | 0.32 → 0.32 | 0.30 → 0.30 | 0.00 → 0.00 | 0.00 → 0.00 | 0.26 → 0.26 | 0.02, 0.02 |
| nostalgic_neg.cube | 1.34 → 1.34 | 1.94 → 1.94 | 0.94 → 0.94 | 0.21 → 0.21 | 3.53 → 3.53 | 0.00 → 0.00 | 0.02, 0.09 |
| pink-highlights.cube | 0.80 → 0.80 | 0.57 → 0.57 | 0.67 → 0.67 | 0.29 → 0.29 | 0.99 → 0.99 | 0.24 → 0.24 | 0.02, 0.02 |
| split-tone.cube | 0.77 → 0.77 | 0.58 → 0.58 | 0.70 → 0.70 | 0.43 → 0.43 | 1.23 → 1.23 | 0.46 → 0.46 | 0.02, 0.04 |
| teal-orange.cube | 2.84 → 2.84 | 1.76 → 1.76 | 1.61 → 1.61 | 0.67 → 0.67 | 3.80 → 3.80 | 0.05 → 0.05 | 0.06, 0.23 |
| velvia-like.cube | 1.35 → 1.35 | 0.82 → 0.82 | 1.31 → 1.31 | 0.28 → 0.28 | 5.31 → 5.31 | 2.60 → 2.60 | 0.02, 0.02 |
| vivid.cube | 1.19 → 1.19 | 1.03 → 1.03 | 0.91 → 0.91 | 0.22 → 0.22 | 4.73 → 4.73 | 1.07 → 1.07 | 0.02, 0.04 |
