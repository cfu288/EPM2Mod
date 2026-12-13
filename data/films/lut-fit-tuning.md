# LUT fitter settings: the evidence

`epm2mod lut tune` writes this file. Run the command again in place of editing it.

The corpus is the 15 test LUTs of web/packages/ui/src/test/luts and 3 more. A configuration passes the rule when two things hold:

- No LUT's natural or skin score (mean ΔE2000) is worse than the base configuration's by more than that LUT's noise band. The noise band is the change after moving every LUT value by up to a quarter of an 8-bit code, and at least 0.02.
- Its slowest fit of velvia-like.cube, dimmed-white.cube and teal-orange.cube in the website's code path takes 60 s or less on the tuning computer.

Of the configurations that pass, the lowest sum of natural, skin, highlights and gray tint over all LUTs wins. The configurations are timed in the order of their sums until one is fast enough.

The winner is **base**.

| Configuration | Passes | Sum | Seconds per fit | First failure |
|---|---|---|---|---|
| base | yes | 62.56 | 47.6 |  |
| neutral 5 | no | 61.64 |  | colour-pop-red.cube skin 5.74 to 6.05 |
| neutral 10 | no | 61.73 |  | colour-pop-red.cube skin 5.74 to 5.83 |
| neutral 20 | no | 61.88 |  | bleach-bypass.cube skin 0.65 to 0.75 |
| plain gray highlights | no | 62.97 |  | colour-pop-red.cube skin 5.74 to 5.89 |
| hard 1 | no | 63.03 |  | colour-pop-red.cube skin 5.74 to 6.03 |
| hard 2 | no | 64.05 |  | bleach-bypass.cube natural 0.73 to 0.75 |
| multi-start | no | 62.12 |  | split-tone.cube skin 0.58 to 0.64 |
| neutral 20, multi-start | no | 61.82 |  | colour-pop-red.cube skin 5.74 to 5.83 |
| neutral 20, plain gray highlights | no | 64.21 |  | colour-pop-red.cube skin 5.74 to 5.83 |

The table gives each LUT's scores as base → winner, and the noise band of its natural and skin scores.

| LUT | Natural | Skin | Highlights | Gray tint | Noise (natural, skin) |
|---|---|---|---|---|---|
| bleach-bypass.cube | 0.73 → 0.73 | 0.65 → 0.65 | 0.72 → 0.72 | 0.10 → 0.10 | 0.02, 0.09 |
| bleach_bypass.cube | 0.88 → 0.88 | 1.66 → 1.66 | 0.77 → 0.77 | 0.12 → 0.12 | 0.02, 0.02 |
| bright-desaturating.cube | 1.57 → 1.57 | 2.15 → 2.15 | 1.47 → 1.47 | 0.17 → 0.17 | 0.04, 0.06 |
| classic_neg.cube | 1.16 → 1.16 | 2.18 → 2.18 | 0.91 → 0.91 | 0.16 → 0.16 | 0.02, 0.05 |
| colour-pop-red.cube | 1.28 → 1.28 | 5.74 → 5.74 | 0.54 → 0.54 | 0.20 → 0.20 | 0.02, 0.08 |
| cross-process.cube | 0.68 → 0.68 | 0.59 → 0.59 | 0.59 → 0.59 | 0.60 → 0.60 | 0.02, 0.02 |
| dimmed-white.cube | 0.82 → 0.82 | 0.71 → 0.71 | 0.41 → 0.41 | 0.15 → 0.15 | 0.02, 0.02 |
| dimmed-white_F-Log2C.cube | 0.96 → 0.96 | 0.80 → 0.80 | 0.68 → 0.68 | 0.34 → 0.34 | 0.02, 0.04 |
| faded-matte.cube | 0.65 → 0.65 | 0.68 → 0.68 | 0.41 → 0.41 | 0.16 → 0.16 | 0.02, 0.05 |
| hue-rotate-20.cube | 1.26 → 1.26 | 1.53 → 1.53 | 0.99 → 0.99 | 0.16 → 0.16 | 0.02, 0.02 |
| identity.cube | 0.78 → 0.78 | 0.52 → 0.52 | 0.52 → 0.52 | 0.14 → 0.14 | 0.02, 0.02 |
| mono-red-filter.cube | 0.38 → 0.38 | 0.32 → 0.32 | 0.30 → 0.30 | 0.00 → 0.00 | 0.02, 0.02 |
| nostalgic_neg.cube | 1.34 → 1.34 | 1.94 → 1.94 | 0.94 → 0.94 | 0.21 → 0.21 | 0.02, 0.09 |
| pink-highlights.cube | 0.80 → 0.80 | 0.57 → 0.57 | 0.67 → 0.67 | 0.29 → 0.29 | 0.02, 0.02 |
| split-tone.cube | 0.77 → 0.77 | 0.58 → 0.58 | 0.70 → 0.70 | 0.43 → 0.43 | 0.02, 0.04 |
| teal-orange.cube | 2.84 → 2.84 | 1.76 → 1.76 | 1.61 → 1.61 | 0.67 → 0.67 | 0.06, 0.23 |
| velvia-like.cube | 1.35 → 1.35 | 0.82 → 0.82 | 1.31 → 1.31 | 0.28 → 0.28 | 0.02, 0.02 |
| vivid.cube | 1.19 → 1.19 | 1.03 → 1.03 | 0.91 → 0.91 | 0.22 → 0.22 | 0.02, 0.04 |
