# feat(films): add Nostalgic Neg., Classic Neg. and Bleach Bypass from Fujifilm Camera Profiles

This branch adds three film simulations modelled on Fujifilm's Nostalgic Neg., Classic Neg. and Eterna Bleach Bypass.
They come from the repository Fujifilm Camera Profiles by abpy (commit b5a1f16), whose folder "provia conversion luts"
holds LUTs that turn a finished picture into each look. We fitted those three LUTs to the camera's adjustable stages with
the same fitter as the site's LUT tool, so they work like every other film simulation: in the site's carousel and look
pack editor, in the installer and in `epm2mod films`.

The source is licensed CC BY-NC-SA 4.0, so the three fits keep that license instead of MIT. Each of them carries a
`license` field in the catalogue, and the site and the installer show "From Fujifilm Camera Profiles by abpy · CC
BY-NC-SA 4.0" under the film. The footer credit names the source, says that the three are for non-commercial use only,
and says that they are not made or endorsed by Fujifilm. NOTICE.md and data/films/README.md record the commit, the
license and the change ("fitted to this camera").

Because a camera run costs more than any fit, the test put four fits of each film into the twelve ART entries, and the
owner developed the synthetic test RAW and the nine site RAWs with RAW Data Edit → ART BKT, 130 JPEGs in one run. The
camera matched the model to 0.60–0.65 ΔE on natural colours for all twelve fits. Against the LUT applied to the camera's
own Natural development, Bleach Bypass passes every limit of the shipped films (natural colours 1.22, ColorChecker
2.09, skin 1.72, grays 0.60). Nostalgic Neg. misses the natural-colour limit by 0.13 (1.49 against 1.36), and Classic
Neg. misses the skin limit by 0.49 (2.27 against 1.78); no fit of the camera's stages got Classic Neg.'s skin under the
limit. Both are published with the kind "approximate colors" and the note "less accurate than the others", as Portra
800 +1 and +2 are. The catalogue holds the best fit of each, and the measured numbers are in
docs/dev/film-emulation.md §4 and in experiments/2026-12-07-fuji-films/NOTES.md §9.

Two results looked odd and are explained there. Classic Neg. 2 measured 3.78 instead of the predicted 1.09 because the
camera develops the ART 6 entry with a different white balance (red and blue gains 0.97 and 0.90 times the other
frames'), in this run and in the earlier site batches alike. The fit was not at fault, and the analysis now marks such
a frame and never picks it. Whether ART 6 also shifts the white balance of an ordinary photo is open. The Natural photo
of site scene 1 differed by 6 ΔE from the earlier batches because this run had Keep Warm Color On and the earlier ones
had it Off, which matters only under that scene's warm light. Scene 1 therefore shows the three films only after
P3290068 is developed again with Keep Warm Color Off. The other eight scenes have them.

Merging publishes the three film simulations on the site and in the next release.
