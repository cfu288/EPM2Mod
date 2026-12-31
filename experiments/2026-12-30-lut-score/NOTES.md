# LUT score: which color errors people see, and one score that follows from it (2026-12-30)

The LUT fitter used weights set by hand, and its results were judged with another measure. These notes collect what is published about visible color errors in photographs, derive one score from it, and test the score on the readings of the [comparison run](../2026-12-30-lut-refine/camera-run/RUN.md). No camera was used.

Labels: V (verified: computed here or read from the camera's pictures), I (inferred), U (unknown).

## Result

1. **The shipped weights do not match the evidence (V).** Near-grays get 77 % of the total weight. They are 31 % of the pixels in photos. In two sets of human ratings, extra weight on near-grays predicts people worse.
2. **The proposed score is one number.** It is the root mean square of CIEDE2000 with kL = 2.3 over the pixels of photographs. The same number fits and judges.
3. **Fits by this score are a little better, but almost nobody could see it (V, in the model).** Over 22 LUTs the score falls from 1.66 to 1.50. Half of the observers see a change of a whole picture at about 1.25.
4. **The largest limit is not the score or the camera model (I).** Natural uses a table that shifts yellow and green (the 12-region table), and the film simulations switch it off. A LUT that changes nothing therefore turns yellow-greens 4° toward yellow (V, in the camera). With the table, the estimated median score falls from 1.48 to 1.08, and the foliage error from 2.06 to 0.69.

## What the evidence says

**Fidelity** means that the picture differs from the intended one. **Preference** means that the picture is liked. A LUT is the photographer's intent, so only fidelity evidence sets the score.

| Question | Finding | Source | Strength |
|---|---|---|---|
| What is visible in a photo? | On average 2.2 CIELAB units, with large differences between nine pictures | [Aldaba et al. 2006](https://www.cambridge.org/core/journals/visual-neuroscience/article/visual-sensitivity-to-color-errors-in-images-of-natural-scenes/D5109E53ECB9C49C90C45B7C5CD92513) (abstract) | Fidelity, medium |
| | 50 % of observers see L* × 0.93, C* × 0.92, or a hue turn of about 5° of the whole picture | [Stokes, Fairchild and Berns 1992](https://printing.org/publication/t920757) (abstract); [thesis](https://repository.rit.edu/theses/4554): 32 observers, 6 scenes | Fidelity, good, but old and on a CRT |
| | 1 to 3 units for lightness, chroma and hue | [Gibson 2001](https://repository.rit.edu/theses/2850) (abstract); range from a search excerpt of the [2000 paper](https://library.imaging.org/cic/articles/8/1/art00053) | Fidelity, 3 pictures |
| Does lightness weigh as much as color? | No. CIEDE2000 with lightness divided by 2.3 fits pictures on a display best; 2.8 for prints | [Liu et al. 2013](https://library.imaging.org/jist/articles/57/5/art00002) (search excerpt of the abstract; the page refused access) | Fidelity, one group; confirmed below |
| | Against it: archives need exact lightness, above all in dark colors | [Berns](https://rit.edu/science/sites/rit.edu.science/files/2019-03/ModificationImageArchives.pdf) (full text) | An argument from patch data |
| Mean or worst color? | The 90th percentile was steadier than the mean | Gibson 2001 | Fidelity, 3 pictures |
| | The plain mean of CIEDE2000 agrees with people about as well as the spatial formulas do. LPIPS, SSIM and DISTS are worse | [Wang et al. 2023](https://arxiv.org/pdf/2205.13489) (full text): 30,000 pairs of phone photos, 20 observers | Fidelity, strong, and closest to our kind of error |
| Do small details matter? | Not for a change of the whole picture: S-CIELAB gave no gain | Gibson 2001; Wang et al. 2023 | Fidelity, good |
| Are skin, leaves and sky judged more strictly? | No conclusive effect of memory colors on what is seen | [Farnand 1995](https://repository.rit.edu/theses/2854) (abstract) | Fidelity, one study |
| | For liked skin, hue is stricter than chroma, and people like more chroma than real skin has | [Zeng 2011](https://etheses.whiterose.ac.uk/2090/1/PreferredSkinColour_HuanzhaoZeng.pdf) (parts of the thesis) | Preference |
| | For familiar objects, observers differ by 1.3 to 1.4 CIEDE2000 from their mean, groups of observers by about 3 | [Cao, Luo et al.](https://eprints.whiterose.ac.uk/195219/3/Summer-memory%20colour-1102-Luo%20Luo%5B85%5D.pdf) (parts of the text) | Preference |
| Hue or chroma? | Hue changes lower quality at once. Slightly more chroma is liked | [Fedorovskaya, de Ridder and Blommaert](https://research.tue.nl/en/publications/naturalness-and-image-quality-chroma-and-hue-variation-in-color-i/) (search excerpt) | Preference, about 10 observers |
| Are color casts special? | A change of the light on a real scene is seen at 10.7 units toward green, 17.9 red, 18.0 yellow, 25.7 blue (CIELUV) | [Pearce et al. 2014](https://pmc.ncbi.nlm.nih.gov/articles/PMC3929610/) | 8 observers, real scenes and not pictures |
| Where do people look? | 10 % of the fixations are on faces and 11 % on text | [Judd et al. 2009](https://people.csail.mit.edu/tjudd/WherePeopleLook/Docs/wherepeoplelook.pdf) (full text): 1,003 photos, 15 viewers | Good, but it measures gaze, not visible error |
| | Faces get 16.6 times the gaze of similar areas | [Cerf et al. 2009](https://authors.library.caltech.edu/40670) (abstract) | Good |
| When do gradients band? | Red-green steps show first, then light-dark, then yellow-violet | [Kim et al. 2020](https://www.cl.cam.ac.uk/~rkm38/pdfs/kim2020_banding_hdr.pdf) (parts of the text) | 4 observers |
| What do others minimize? | Trained on the colors of photos, a LUT approximation has half the error on photos (1.92 to 0.96) and more on rare colors (1.65 to 6.04) | [Zehtab et al. 2024](https://arxiv.org/html/2412.15438v1) (full text) | A direct precedent, no observers |

[CIE 199:2011](https://cie.co.at/publications/methods-evaluating-colour-differences-images) recommends CIELAB or CIEDE2000 for two similar images (abstract).

Weak or missing (U): no study here measures how a cast that is tied to certain colors is seen, how many clipped highlights people accept, or tolerances for each skin tone in photos. Thresholds of facial skin come from work on prostheses.

## Test on human ratings

`scripts/ratings.py` compares ways to compute one number. It uses the ratings of [KADID-10k](https://database.mmsp-kn.de/kadid-10k-database.html) (crowd) and [TID2013](https://ponomarenko.info/tid2013.htm) (laboratory), and only the changes that treat every pixel alike: brightness, contrast, saturation. It also applies the eight changes of Stokes et al. to 60 photos: a good score gives all eight about the same value.

| One number for a picture | KADID-10k, 81 pictures | TID2013, 25 pictures | Stokes, unevenness |
|---|---|---|---|
| CIEDE2000, mean | 0.883 | 0.607 | 0.38 |
| CIEDE2000, soft-L1 as in the shipped fitter | 0.884 | 0.611 | 0.35 |
| CIEDE2000, mean, near-grays × 20 | 0.803 | 0.458 | 0.55 |
| CIEDE2000, mean, near-grays × 150 | 0.726 | 0.313 | 0.64 |
| kL = 2.3, mean | 0.944 | 0.763 | 0.32 |
| **kL = 2.3, root mean square** | **0.946** | **0.760** | **0.29** |
| kL = 2.3, 90th percentile | 0.946 | 0.786 | 0.25 |
| kL = 3, root mean square | 0.949 | 0.773 | 0.36 |

The first two columns are the rank correlation among the changed copies of the same picture (V). Two cautions:

- Both sets rate quality, so liking plays a part: some people prefer more contrast.
- None of the changes tints the grays. So the test shows that extra gray weight is wrong for tone and saturation. For casts it shows nothing.

The scale for "visible" is the mean of the score over the eight changes: 1.25, with a range of 0.71 to 1.87. The abstract does not say how the powers are scaled. We apply them to L*/100 and C*/100 (I).

## The score

```text
score = sqrt( sum over patches of  share × ΔE² )
ΔE    = CIEDE2000 with kL = 2.3, kC = kH = 1
share = the part of the pixels in photographs whose color is nearest to this patch
```

| Part | Where it comes from | Effect of another choice on the gain of 0.159 |
|---|---|---|
| kL = 2.3 | Liu et al. 2013, confirmed on three data sets | kL 1: 0.124. kL 3.5: 0.152 |
| Root mean square | Our choice between two that agree equally well with people. It is what a least-squares solver minimizes | Mean, by soft-L1 with scale 1: 0.025, and one LUT gets worse by 0.54 |
| Share | 2,400 photos of [COCO](https://cocodataset.org) val2017, each counted the same | Where people looked in MIT1003: 0.148 |
| Smoothness terms, bounds, starts | Unchanged. The shares are scaled to the old total weight | Not tested |

All these alternatives are judged by the proposed score. Fit and judge use different photos and different patches: half of the photos give the fit weights, and the other half judge.

| Share of the weight | Shipped | Photos | Photos, by gaze |
|---|---|---|---|
| Near-gray (C* below 5) | 0.77 | 0.31 | 0.27 |
| Colors like skin | 0.04 | 0.14 | 0.18 |
| Colors like foliage | 0.04 | 0.14 | 0.10 |
| Colors like sky | 0.02 | 0.10 | 0.09 |
| C* of 30 or more | 0.11 | 0.16 | 0.15 |

Our errors depend on the color and not on the place, so patches weighted by photos give the same mean square as whole photos (V, by construction, up to the distance to the nearest patch: median 2.2 CIELAB units). Whole photos are not needed in the solver. Banding is not in the score. The smoothness terms still guard against it.

In the solver, the weights become the shares, `de2000` gets kL, and the loss scale becomes infinite, which is plain least squares. The number of patches with weight is 4,239 of 5,423. The solver and the steps stay the same, so a fit costs about as much per step. The time in a browser is not measured (U).

## Check on the LUTs of the comparison run

**In the camera (V).** The photo score and the mean CIEDE2000 with the same shares agree for 17 of 22 LUTs on which of the two camera models gives the better fit. By both, the fits of the new model are not better: +0.017 (95 % range -0.013 to +0.043) by the photo score. So the decision not to ship that model stands. The new model predicts the photo score of the shipped fits well: mean 1.66 against 1.71 measured, rank correlation 0.99.

**New fits, judged by the new model.** Nothing was tuned on the 12 unseen LUTs. As in RUN.md, the two LUTs that chance moves are left out.

| Candidate | Change of the score, 22 LUTs | 10 unseen LUTs |
|---|---|---|
| **Root mean square** | -0.159 (-0.255 to -0.083), better for 21 | -0.258, better for 9 |
| Mean | -0.025 (-0.096 to +0.055), better for 15 | -0.045, better for 8 |
| Root mean square, fitted with the new camera model | -0.192 (-0.280 to -0.119), better for 22 | -0.299, better for 10 |

By color group, mean of the usual CIEDE2000 on the normal RAWs:

| Group | Shipped | New score | |
|---|---|---|---|
| Foliage | 2.33 | 1.91 | better for 20 of 22 |
| Sky and water | 1.46 | 1.20 | better for 16 |
| Skin | 1.12 | 1.02 | better for 13 |
| Night | 1.17 | 1.15 | better for 10 |
| Warm indoor light | 1.37 | 1.40 | better for 9 |
| Neutrals | 0.79 | 0.97 | worse for 20 |
| Colors of the coverage RAW, rare in photos | 5.11 | 5.93 | worse for 19 |

- **Averages:** the plain mean over photo colors does not change (1.24 and 1.25). The gain is in the worst photos: the score that 95 % of the photos stay below falls from 2.78 to 2.41.
- **Safety limits:** neutrals get worse by 0.18, and by 0.95 in bright-desaturating. This misses the 0.05 limit for a group that RUN.md set for a new camera model.
- **Could a person see it?** Hardly. The mean gain is an eighth of a visible change. In 14 % of the photos the new picture differs visibly from the shipped one. FP-100c Negative gains most (0.92).
- **The two unstable LUTs** got worse: Superia 200 XPRO from 2.96 to 3.61 and PX-70 Cold 5 from 1.96 to 3.65. The shipped fits have a lower score, so the search stopped early. A fourth start, which the fitter already has as a setting, brings PX-70 to 1.16 but leaves Superia at 3.61. It was tried after these results were seen, and it adds up to 300 evaluations.

## What the limit is made of

- **Hue:** of the squared error of the new fits, 62 % is hue, 27 % chroma and 5 % lightness (medians).
- **Camera model and 8-bit rounding:** 0.70 and 0.27 by the same score. They add as squares, and the score in the camera is only 0.05 above the prediction.
- **Natural's 12-region table:** with the LUT that changes nothing, the camera still scores 1.13. Its error is largest at Natural's hues 90° to 120°, where the hue is off by -4.2° (V). A model of Natural without the table differs from Natural mostly there: hues 75° to 225° hold 35 % of the pixels and 78 % of the squared difference (V). Records 0, 8 and 9 of [the table](../../docs/dev/colour-pipeline.md) act on yellow to yellow-green, so the table is the likely cause (I).

`fits.py table` estimates the gain: it takes the table out of Natural before it applies the LUT, and fits again.

| Median of 24 LUTs | Now | Without the need for the table |
|---|---|---|
| Score | 1.48 | 1.08 |
| Foliage, root mean square | 2.06 | 0.69 |
| The LUT that changes nothing, score | 1.08 | 0.26 |

This is an estimate (I). In the camera the table would act after the tone curves of the film simulation, so a strong LUT would gain less.

The table was switched off on 2026-11-20 because it cost the film simulations 0.07 to 0.10 ([notes](../2026-11-20-model-calibration/NOTES.md), section 6). Their targets come from film data and not from Natural's picture. A converted LUT is applied to Natural's picture, so for it the table belongs to the target.

## Recommendation

1. Use the photo score as the one number to judge LUT fits, with the color groups as limits.
2. Do not ship new fits for the score alone. The gain is too small to see, and neutrals get worse.
3. Test Natural's table with converted LUTs first. The smallest probe is one test build that keeps the table for one ART entry, with the stock stage values in that entry. One batch then answers it: the picture must equal Natural's. If it does, fit with the table and score both changes together.

**Human check.** A comparison of old and new weights cannot change the decision, so none is made. For the table, a check of 10 minutes could: 16 photos with leaves or grass, and 4 without as a control. The page shows the LUT applied to Natural in the middle, and the results with and without the table on the left and right, in random order and without names. The question is "Which side is closer to the middle?", with "no difference" as an answer. Each photo appears once. If the version with the table wins 12 or more of the 16, the firmware work is worth it. By guessing, that happens in 4 % of the cases.

## Run it again

Set `EPM2_STOCK` to the folder with the stock firmware. LUTS, RUN and the output files stay out of the repository, and so do the photos. RUN needs the output of `read_run.py` of the comparison run.

```
uv run --with pyarrow python scripts/ratings.py KADID_ZIP TID_FOLDER COCO_ZIP
uv run --with scipy python scripts/photos.py COCO_ZIP STIMULI_ZIP GAZE_ZIP KIT NATURAL_JSON PHOTOS.npz
uv run python scripts/fits.py split FITS.pkl LUTS
uv run python scripts/fits.py fit LUTS PHOTOS.npz OUT.pkl JOBS rms,mean,rms-new-model,rms-kl1,rms-kl3.5,rms-gaze,rms-no-table,rms-4-starts
uv run python scripts/fits.py judge LUTS PHOTOS.npz RUN OUT.pkl
uv run python scripts/fits.py limit LUTS PHOTOS.npz RUN OUT.pkl
uv run python scripts/fits.py table LUTS PHOTOS.npz OUT.pkl
uv run python scripts/summary.py OUT.judged.pkl
```

The data sets were used here to compute numbers only. Their licenses were not checked for shipping the shares with the website (U). COCO's photos have the Flickr licenses of their owners.
