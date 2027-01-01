# A known target for Mist: photos through real filters

Date: 2026-12-31. Labels: V = verified, I = inferred, U = unknown.

## Question

Mist in raw-edit-colors-8 has steps 0 to 7 with a strength chosen by eye. The owner asked for a known filter as the target, with the steps
Low and High, and noted that the strength of a filter depends on the focal length.

## Answer

- The target for High is a Black Pro-Mist 1/4, measured on a pair of night photos of one scene, with and without the filter.
- No pair for 1/8 was found. Low is half of High (I: the number of the filter halves).
- The real filter adds a strong glow beside the light and a weak haze far from it. The second fit of Mist gets both: the mean error is
  1.8 of 255, against 5.1 for the first fit.

## Measurement

Median change of R, G and B (0 to 255) where the photo without a filter is dark, by distance from the nearest light. The distance is a
share of the picture width. Run `scripts/measure.py`, then `scripts/fit_photo.py`, in a folder with the photos.

| Distance | 0.4 % | 0.7 % | 1.1 % | 1.7 % | 2.7 % | 4.2 % | 6.2 % | 10 % |
|---|---|---|---|---|---|---|---|---|
| Black Pro-Mist 1/4 | 47 20 14 | 43 14 8 | 35 10 4 | 26 7 2 | 17 4 1 | 11 2 1 | 8 1 0 | 4 0 0 |
| Mist, first fit | 40 26 23 | 36 22 19 | 26 15 13 | 15 9 7 | 7 4 3 | 4 2 2 | 2 1 1 | 1 1 1 |
| Mist, second fit | 45 18 14 | 41 15 12 | 32 11 9 | 24 8 6 | 15 5 4 | 10 3 2 | 6 2 1 | 3 1 1 |

In the same scene, brightness at 0.4 % and at 2.7 %: Black Pro-Mist 1/4 +27 and +8, CineBloom 10 % +18 and +10, Glimmerglass 1/4 +7 and +1.

Limits: the photos are stills from video, 1200 px wide, with a tone curve that is not known. The photo with the filter is darker in the
middle tones (-20), so the glow is measured too weak if anything. One scene, one lens (50 mm on full frame, 25 mm on this camera).

Second fit (`scripts/fit_haze.py`): a glow with one smoothing pass of 1/2 and a haze with two passes of 0.12, each with its own strength. The
color comes mostly from the colored pixels of a light and is raised to the power 4. The values come from this one scene.

### Daylight

The second fit on two daylight pairs from the same review (a yard and a bright sky). The brightness Y at the darkest 1 % and at the middle:

| Scene | No filter | Black Pro-Mist | Mist High |
|---|---|---|---|
| Yard | 30, 120 | 60, 119 | 39, 129 |
| Sky | 38, 105 | 77, 113 | 41, 115 |

Mist shows no colored edges and no strong glow at white walls. The real filter lifts the blacks of the whole picture much more. Mist adds light only around
bright areas, so its blacks stay deeper.

## Sources

The photos belong to their authors. They were used to measure and are not in this repository.

- Lanterns, Nikon Z8, 50 mm: https://alikgriffin.com/black-pro-mist-vs-glimmerglass-vs-cinebloom/
- Glimmerglass 1 and K&F Black Diffusion 1/2, Sony A7 III: https://phillipreeve.net/blog/diffusion-filters-are-they-useful/
- Laboratory measurement of Pro-Mist Black 1/4, 1/2, 1 and 2: Van der Mooren and others, IOVS 55 (13), 2014. Only the abstract was read. It
  gives ranges for all four filters together, not a value for each.

An earlier version of this note used the filter model of spektrafilm (GPL-3.0). Its author asks that work inspired by its methods keep its license.
The owner chose to respect that: the model, its numbers and all values tuned to it are removed.

## Lessons

- Compare color and shape, not only brightness. The owner saw a star shape and gray edges that a brightness fit did not show.
- Check daylight too. In a JPEG a white wall is as bright as a lamp, so large bright areas need a limit.

## Open

- A second night scene with the same filter; focal lengths other than 25 mm (I: the glow grows with the focal length).
- raw-edit-colors-9 has these values. Its error against the filter table is 2.19 of 255 (emulator). No photo from a camera has been checked yet.
