# Positive Film, from measurements of a Ricoh GR III (2026-12-30)

Labels: **V** verified, **I** inferred, **U** unknown. Nothing here was developed on the camera.

## Source

ThomasHMD (Thomas Hammoudi) measured 40 pairs of RAW and JPEG from a Ricoh GR III and published a model of its Positive Film:
a matrix from XYZ to the camera's linear RGB, and one tone curve of 4,096 points. The model misses the GR III's own JPEGs by
0.97 ΔE2000 in the median and 2.2 at the 90th percentile (V, stated in the file). The author's README puts the measurements,
tables and curves under CC BY-NC-SA 4.0 (V). The owner agreed to that license on 2026-12-30.

No Ricoh firmware or software was used. The LUTs that are sold as "Positive Film" were not used either.

## Fit

`web/scripts/fit_positive_film.py` repeats it from the pinned commit. The target of each patch is computed from the patch's
raw values, because Natural already has Olympus's contrast in it. Middle gray comes out at 118 of 255, as in Natural, so a
photo keeps its exposure.

Predicted difference from the target, ΔE2000, mean / worst 5 % (I, from the camera model):

| Colors | Difference |
|---|---|
| All | 0.42 / 1.12 |
| Skin tones | 0.63 / 2.56 |
| Neutrals and grays | 0.25 / 0.84 |
| Cyans and blues | 0.87 / 1.61 |

No stage is at its limit. Skin tones have the largest worst case.

## Checks still to do

- Develop the synthetic RAW with it on the camera and compare with the target.
- Compare with a second source. bastibe's 24 chart patches of a GR III differ from the model by 3.83 on average and 6.07 at
  most, but the light of that photo is unknown, so this says little (V, U).
- Render the preview of the menu name with `web/scripts/render_previews.py`. Until then the test "the preview pictures cover
  every catalogue film" in `web/packages/ui/src/lib/previews.test.ts` fails (V), so this branch cannot go to main.
