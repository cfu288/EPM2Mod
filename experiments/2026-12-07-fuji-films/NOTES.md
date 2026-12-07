# Fujifilm Camera Profiles as film simulations (2026-12-07)

Labels: [C] camera, [I] inferred, V verified here (computation or reading).

## 1. Source and license

[Fujifilm Camera Profiles](https://github.com/abpy/FujifilmCameraProfiles) by abpy (GitHub profile name "Aaron"), commit
`b5a1f16abfb2759b337c83d69d9dc49470e7e518` (the latest on 2026-12-07) (V).

- License: **CC BY-NC-SA 4.0**, stated in the README's section "Licensing" with a link to
  https://creativecommons.org/licenses/by-nc-sa/4.0/. The repository has no LICENSE file, and GitHub detects no
  license (V).
- Conditions the README sets: attribute this source, share adaptations under the same license, do not sell them. "All
  Photographs produced with these profiles are entirely your own work, and not derivatives. The licence applies only to
  the profiles." The trademarks ("Fujifilm", "Provia", "Velvia", "Astia", "Adobe") are "used for identification purposes
  only" (V).
- The README asks for no particular credit line; it names no author other than the GitHub account abpy (V). We credit
  "Fujifilm Camera Profiles by abpy".
- Used: the three files of `provia conversion luts/` made for finished sRGB pictures ("These luts will convert images
  processed with Provia ... They can also be applied directly to camera jpegs"): "Provia to Nostalgic Neg sRGB.cube",
  "Provia to Classic Neg sRGB.cube", "Provia to Bleach Bypass sRGB.cube". The files of `cube lut/` expect linear input
  and are not used (the site's LUT tool refuses them).
- Consequences [I], not legal advice: the three fits are adaptations, so they are CC BY-NC-SA 4.0, not MIT
  (`NOTICE.md`, `data/films/README.md`). Anyone who redistributes them (the site, a release zip, a look pack) may not do
  so for commercial purposes. A look pack that holds them with other film simulations is a collection (CC 4.0,
  Section 1): each part keeps its own license.

## 2. Fits

`web/scripts/fit_lut_lm.py` (the Python twin of the site's fitter) on each LUT, written as `data/films/fits/<id>.npz`
with the source in the `lut` field. The site's fitter (`web/scripts/lut_fit.mjs`, bundled) gave byte-identical look
records for all three (V). The target is the LUT applied to the test patches as stock Natural develops them (the site
tool's target), so the LUT works on Olympus Natural in place of Fujifilm Provia [I: the closest finished picture we have].

Model prediction against the target, ΔE2000 mean per group of the test RAW (first fits, no camera reading yet):

| Film simulation | Natural colours | Hold-out | ColorChecker × 5 | Skin | Grays | Site tool: all colours mean / p95, grade |
|---|---|---|---|---|---|---|
| Nostalgic Neg. | 1.37 | 1.37 | 2.07 | 2.09 | 0.43 | 1.29 / 3.11, approximate |
| Classic Neg. | 1.15 | 1.18 | 1.90 | 2.22 | 0.44 | 1.09 / 2.65, close |
| Bleach Bypass | 0.92 | 0.93 | 1.89 | 1.71 | 0.41 | 0.89 / 2.22, close |

The site tool's earlier run on the same files (2026-12-07, before this branch): 1.3 / 3.1, 1.1 / 2.7, 0.9 / 2.2 (V: the same).
Fit time 98 to 205 s each.

Catalogue: ids `nostalgic-neg`, `classic-neg`, `bleach-bypass`, after the 32 films, so the default look pack (the first
12) is unchanged. The project has no visible "not camera-tested" mark: a film without a camera reading has no
"camera-corrected" in its note, as the Spectral Film LUT films had when they were added (`../2026-11-19-film-sources/NOTES.md` §7).
Each entry has `"license": "CC BY-NC-SA 4.0"`; the site and the installer show "From Fujifilm Camera Profiles by abpy ·
CC BY-NC-SA 4.0" under the film, the CLI's `epm2mod films` adds the license to the type.

## 3. Variants for one camera run

A camera run settles everything at once, so the test pack holds four fits of each film in the 12 ART entries, and ART
BKT develops all 12 from every RAW. Each variant is `web/scripts/fit_lut_lm.py`'s `fit_lut`, unchanged, with other
patch weights (`scripts/fit_variant.py`; the site tool's weights are skin 20, near-neutrals 4, ColorChecker ×1,
natural ×1, f_scale 3). `scripts/predict.py` gives the model's numbers below (V; for the three site fits they equal §2).

| ART | Name on the camera | Weights (skin, natural ×) | Natural | ColorChecker × 5 | Skin | Grays | Predicted |
|---|---|---|---|---|---|---|---|
| 1 | Nostalgic Neg. 1 | site tool (20, 1) | 1.37 | 2.07 | 2.09 | 0.43 | fails natural, skin |
| 2 | Nostalgic Neg. 2 | 20, 3 | **1.33** | 2.10 | 2.07 | 0.44 | fails skin |
| 3 | Nostalgic Neg. 3 | 1000, 1 | 1.40 | 2.11 | **1.77** | 0.44 | fails natural by 0.04 |
| 4 | Nostalgic Neg. 4 | 2000, 0.2 | 1.50 | 2.14 | **1.61** | 0.48 | fails natural |
| 5 | Classic Neg. 1 | site tool | 1.15 | 1.90 | 2.22 | 0.44 | fails skin |
| 6 | Classic Neg. 2 | 20, 3 | **1.09** | 2.04 | 2.38 | 0.49 | fails skin |
| 7 | Classic Neg. 3 | 80, 1 | 1.15 | 1.94 | 2.18 | 0.60 | fails skin |
| 8 | Classic Neg. 4 | 600, 0.6 | 1.33 | 2.05 | **1.93** | 0.42 | fails skin |
| 9 | Bleach Bypass 1 | site tool | **0.92** | 1.89 | 1.71 | **0.41** | passes |
| 10 | Bleach Bypass 2 | 2000, 0.2 | 1.02 | 2.00 | **1.57** | 0.47 | passes |
| 11 | Bleach Bypass 3 | 1000, 1 | 0.95 | 1.87 | 1.59 | 0.81 | passes |
| 12 | Bleach Bypass 4 | 600, 0.6 | 1.02 | 1.96 | 1.74 | 0.86 | passes |

Every fit tried, natural / skin (the other weights as the site tool's): A skin 80; B skin 200, near-neutrals 16;
C f_scale 1.5, natural ×2; D skin 2000, natural ×0.2; E natural ×3; F skin 600, natural ×0.6; G skin 1000.

| Film | site | A | B | C | D | E | F | G |
|---|---|---|---|---|---|---|---|---|
| Nostalgic Neg. | 1.37 / 2.09 | 1.36 / 2.01 | 1.36 / 1.95 | 1.34 / 2.02 | 1.50 / 1.61 | 1.33 / 2.07 | 1.43 / 1.82 | 1.40 / 1.77 |
| Classic Neg. | 1.15 / 2.22 | 1.15 / 2.18 | 1.20 / 2.22 | 1.18 / 2.23 | 2.02 / 1.97 | 1.09 / 2.38 | 1.33 / 1.93 | 1.33 / 2.20 |
| Bleach Bypass | 0.92 / 1.71 | 1.29 / 2.27 | 1.30 / 1.96 | 1.05 / 1.89 | 1.02 / 1.57 | 0.97 / 1.73 | 1.02 / 1.74 | 0.95 / 1.59 |

Grays fail (over 0.92) for Bleach Bypass A, B, C, E and Classic Neg. B, D, G. The fitter is local: a heavier weight
can end in a worse minimum (Bleach Bypass A). The 12 fits of the pack are in `build/fuji-films/fits/` (not in git; field
`weights`); `scripts/fit_variant.py` makes any of them again.

- **Bleach Bypass**: every criterion is predicted to pass with ART 9 (the site fit) and with ART 10 to 12.
- **Nostalgic Neg.**: no fit passes both natural ≤ 1.36 and skin ≤ 1.78. The fits lie on one trade-off: natural 1.33 with
  skin 2.07, natural 1.40 with skin 1.77, natural 1.50 with skin 1.61. ART 3 is the closest (0.04 over on natural).
- **Classic Neg.**: skin cannot reach 1.78: 1.93 at best, and 1.97 when natural colours are given up (natural 2.02). [I]
  The skin series runs from dark to bright, and the LUT moves its colour differently at each lightness (Classic Neg.: mean
  skin offset ΔL 0.16, ΔC −0.42, so the 2.2 is spread, not a bias). The six-axis stage changes a hue the same way at every
  lightness, and the tone curves act on all hues; the 12-region stage, which could, has no table we can predict.
- A correction cannot be predicted before a reading: the camera's departure from the model on looks it was not fitted
  to has no offset to remove (`data/films/lut-model-accuracy.json`: ΔL* −0.18 below L* 30, 0.0 above, mean ΔE 0.6
  spread over all colours). The shipped films' corrections came from camera readings (`docs/dev/film-emulation.md` §3).
- [I] The camera adds about 0.6 ΔE of scatter per patch to the model; group means move less. A variant predicted within
  0.05 of a limit can land either side of it.

## 4. Acceptance criteria (set before the run)

The limits of the shipped films (`docs/dev/film-emulation.md` §2 to §4), per variant:

1. Every run gives 13 JPEGs (Natural, then ART 1 to 12), and each variant's ImageDescription is its name.
2. Camera against model, natural colours, mean ≤ 0.7 (the model's accuracy on looks it was not fitted to).
3. Camera against target, the worst of the 31 shipped colour films: natural colours ≤ 1.36, ColorChecker × 5 ≤ 2.53,
   skin ≤ 1.78, grays ≤ 0.92.
4. The Debug Log shows the Load and no fault other than the stock DMA records of every start.
5. All nine site RAWs developed, so `web/scripts/film_photos.py` publishes the picked variants in every scene.

Per film the analysis picks the variant that passes every criterion with the lowest camera-against-target natural
colours, else the one with the fewest failures. A film with no passing variant is not marked tested; its best variant
and numbers go here, and the owner decides.

## 5. Camera sheet

No flash. The pinned build `snap-focus` (owner's camera: the Disable IBIS variant, the same menus) has Load Looks and
the Debug Log row in Custom Menu J and RAW Data Edit → ART BKT (`data/builds/snap-focus.json`,
`docs/guide/film-looks.md`, `docs/guide/art-bkt.md`).

- Test pack: `uv run epm2mod films pack experiments/2026-12-07-fuji-films/test-pack.json -o build/fuji-films/card/EPM2LOOK.BIN`,
  sha256 `e153d7adde6c069dbbd2a9b59d9841d5aa27dc558cf462e9f39ecb1b81dead6e` (fits in `build/fuji-films/fits/`, not in git).
- `build/fuji-films/card/DCIM/100OLYMP/`: `PB130001.ORF` (`../2026-11-09-film-portra/testraw/`) and the nine site RAWs
  of `.local/raws/site/` (all but PA280249), in upper case.
- The default look pack for the end: `build/fuji-films/EPM2LOOK-default.BIN`, made with `uv run epm2mod films set` and
  the installer's 12 defaults, sha256 `d566f667f563bf7f5f201f9603d50b7f3536d0886482b2561b311955c0e82598`.

Every menu step was run in the emulator on `snap-focus` with this card (screens in `results/emu-*.png`). The emulator
does not draw the mode screen that MENU opens first; that step's wording is from the camera-run sheet of
`../2026-11-24-artbkt-production/test-sheet.md`, and the emulator's own key path for P is the same (`emulator/mkstate`).
Picture Mode matters: the first JPEG of each run is developed in the current Picture Mode, and the analysis uses it as
the Natural reference. White balance does not change the scores (the target is made from the same run's Natural
JPEG), but the site's other photos were developed with WB Auto, so the sheet sets it. Time: about 2.5 s per JPEG on the
camera (V: the `artbkt` camera run, Debug Log `film_matrix` records 2.5 s apart), so about 35 s per RAW, 6 minutes in all.

The owner's copy (`build/fuji-films/OWNER-SHEET.md`, outside git) has the real host in place of
`USER@HOST:/path/to/epm2-tools`.

**On the Mac, card in, mounted at /Volumes/Untitled.**

1. Delete the card's photos, log and look pack: `rm -rf /Volumes/Untitled/DCIM/100OLYMP /Volumes/Untitled/EPM2LOG.BIN /Volumes/Untitled/EPM2LOOK.BIN`
2. Copy the test pack and the ten RAWs: `scp -r 'USER@HOST:/path/to/epm2-tools/build/fuji-films/card/*' /Volumes/Untitled/`
   The card now holds EPM2LOOK.BIN and, in DCIM/100OLYMP, ten .ORF files.
3. `diskutil eject /Volumes/Untitled`

**On the camera.**

4. Card in, camera on. The live view shows.
5. MENU, RIGHT to **SETUP**, OK. The menu with the tab column on the left shows.
6. DOWN to the tab titled **Setup Menu**, RIGHT, DOWN to **Firmware**, RIGHT. Screen **Firmware**: Body reads **1.6  EPM2Mod 2026.12.08**.
7. OK, then MENU until the live view shows.
8. MENU, RIGHT to **SETUP**, OK. DOWN to the tab titled **Custom Menu**, RIGHT. The list A to J shows.
9. DOWN to **J. Utility**, RIGHT. Screen **J. Utility**, first row Pixel Mapping.
10. DOWN to **Debug Log** (the row after Load Looks), RIGHT, DOWN to **On**, OK. The row reads **Debug Log On**.
11. UP to **Load Looks**, RIGHT, DOWN to **Load**, OK. The row reads **Loaded**.
12. MENU, MENU. The live view shows.
13. MENU, LEFT or RIGHT to **P** (the text reads "Sets the Aperture and Shutter Speed Automatically"), OK. The live view shows **P** at the bottom left.
14. OK. The bottom line names the white balance; LEFT or RIGHT until it reads **WB Auto**.
15. UP. The bottom line names the Picture Mode; LEFT or RIGHT until it reads **Natural**. OK.
16. MENU, RIGHT to **SETUP**, OK. DOWN to the tab titled **Shooting Menu 2**, RIGHT, DOWN to **Bracketing**, RIGHT. Screen **Bracketing**.
17. DOWN to **ART BKT**, RIGHT, DOWN to **On** (do not press OK), RIGHT. Screen **ART BKT**: 19 rows, Nostalgic Neg. 1 to Bleach Bypass 4, then i-Enhance, Vivid, Natural, Muted, Portrait, Monotone, Custom.
18. Set rows 1 to 12 (Nostalgic Neg. 1 to Bleach Bypass 4) to **On** and rows 13 to 19 (i-Enhance to Custom) to **Off**. To change a row: RIGHT, UP to Off or DOWN to On, OK.
19. MENU (Bracketing shows, its Off / On panel open), MENU (ART BKT reads `--`), MENU until the live view shows.
20. ▶. LEFT or RIGHT until the bottom right reads **100-0001** and RAW (the colour patches).
21. OK, **RAW Data Edit** highlighted, OK. Screen **RAW Data Edit**: Current, Custom1, Custom2, ART BKT, No.
22. DOWN to **ART BKT**, OK. **Yes** / **No** shows; **Yes**, OK. Busy for about 35 s; press nothing.
23. When **Reset** / **No** shows: **No**, OK. Playback shows.
24. Do steps 20 to 23 for each of these, in this order: **100-0060**, **100-0068**, **100-0074**, **100-0098**, **100-0115**, **100-0131**, **100-0151**, **100-0168**, **100-0187** (each reads RAW).
25. Camera off, card out.

Expected: 130 new JPEGs, 13 per RAW. If OK in step 21 shows JPEG Edit instead of RAW Data Edit, the picture is a JPEG:
go to the RAW with that number. If the camera freezes, take the battery out, switch on, and go on from that RAW. If
Load Looks does not read Loaded, stop and do step 26.

**On the Mac (copy, then put the default film simulations back).**

26. `scp /Volumes/Untitled/DCIM/100OLYMP/*.JPG /Volumes/Untitled/EPM2LOG.BIN USER@HOST:/path/to/epm2-tools/build/fw-test/fuji-films/`
27. `scp USER@HOST:/path/to/epm2-tools/build/fuji-films/EPM2LOOK-default.BIN /Volumes/Untitled/EPM2LOOK.BIN && diskutil eject /Volumes/Untitled`

**On the camera (last).**

28. Card in, camera on. MENU, RIGHT to **SETUP**, OK. DOWN to the tab titled **Custom Menu**, RIGHT, DOWN to **J. Utility**, RIGHT. Screen **J. Utility**.
29. DOWN to **Load Looks**, RIGHT, DOWN to **Load**, OK. The row reads **Loaded**: the default film simulations (Portra 400 in ART 1) are back.

## 6. Analysis

`scripts/analyse.py --checkout /path/to/epm2-tools --luts "/path/to/FujifilmCameraProfiles/provia conversion luts"
/path/to/epm2-tools/build/fw-test/fuji-films` (copied from `../2026-12-01-lut-camera-test/scripts/analyse.py`) checks
criterion 1, scores PB130001's 12 variant frames with `read_mock.py` (camera against model, against the LUT applied to
this run's Natural frame, and model against target, per kind and per colour group), prints PASS or FAIL for criteria 2
and 3, picks a variant per film, and writes batch 4 into `.local/site-photos/batches.json` (the picked variant's ART
position holds the film id, the others "skip: NAME"). For the site scenes it prints each frame against the LUT applied
to the same run's Natural frame (400 px), and the Natural frame against the earlier batches'.
`uv run epm2mod log build/fw-test/fuji-films/EPM2LOG.BIN` for criterion 4.

Dry run (V) with copies of a Natural development as all 13 frames of PB130001 and of one scene: names checked; model
against target equals §3 for all 12 variants; every criterion fails, as it must for Natural; picks and batch 4 written
(then removed again). On a site scene Natural against each LUT gives 3.2 (Nostalgic Neg.), 5.3 (Classic Neg.) and 5.8
(Bleach Bypass): the film frames must come out well below. `web/scripts/film_photos.py --dry-run` on a copy of
`.local/site-photos/` with a fake 13-frame `batch-4/` took ART 3, 5 and 9 as picked: all nine scenes with 36 looks (V).
Until the photos exist, the carousel shows only the films that have photos.

## 7. After the run (done 2026-12-08, §9; publishing is the merge)

1. `mkdir -p .local/site-photos/batch-4 && cp build/fw-test/fuji-films/*.JPG .local/site-photos/batch-4/`, then the
   analysis (§6).
2. For each film whose picked variant passes: copy its fit to `data/films/fits/<id>-c1.npz`, point the catalogue at it,
   note "camera-checked", `uv run python web/scripts/export_films.py`. A film that fails stays as it is; report it.
3. `uv run python web/scripts/film_photos.py` (writes `web/apps/site/public/films/` and `filmPhotos.json`).
4. Per AGENTS.md rule 15: README feature list line, the guide entry, `docs/dev/film-emulation.md` §4 rows, camera log.
5. Playwright check of the built site (carousel with the three films and their credit), then a PR to main.

## 8. Site and installer (before the run)

`results/`: the site's look pack editor (`site-library-*`), its footer credit (`site-credit-*`), the carousel with each
of the three on scene 3 and its credit (`site-carousel-*`, after §9) and the installer's Customize step
(`installer-library-*`, `installer-credit-*`) at 1280 and 390 px, from the built site (`vite preview`) and
`uv run epm2mod serve` (V, Playwright, no page error).

## 9. Camera run (2026-12-08)

The owner ran §5 on the camera (no flash, `snap-focus`): 130 JPEGs, 13 per RAW, each variant with its name in
ImageDescription; files in `build/fw-test/fuji-films/` and `.local/site-photos/batch-4/` (local only). [C]

Camera against model, natural colours: 0.60 to 0.65 for all 12 variants (criterion 2 passes). Camera against target,
natural / ColorChecker × 5 / skin / grays (limits 1.36 / 2.53 / 1.78 / 0.92):

| ART | Variant | Camera vs target | Fails |
|---|---|---|---|
| 1 | Nostalgic Neg. 1 | 1.48 / 2.11 / 2.03 / 0.86 | natural, skin |
| 2 | Nostalgic Neg. 2 | 1.44 / 2.15 / 2.02 / 0.86 | natural, skin |
| 3 | **Nostalgic Neg. 3** | 1.49 / 2.15 / 1.74 / 0.87 | natural (0.13 over) |
| 4 | Nostalgic Neg. 4 | 1.59 / 2.13 / 1.57 / 0.82 | natural |
| 5 | **Classic Neg. 1** | 1.28 / 2.07 / 2.27 / 0.79 | skin (0.49 over) |
| 6 | Classic Neg. 2 | another white balance: not scored | |
| 7 | Classic Neg. 3 | 1.29 / 2.09 / 2.18 / 0.88 | skin |
| 8 | Classic Neg. 4 | 1.44 / 2.18 / 2.10 / 0.79 | natural, skin |
| 9 | Bleach Bypass 1 | 1.14 / 1.99 / 1.89 / 0.60 | skin |
| 10 | **Bleach Bypass 2** | 1.22 / 2.09 / 1.72 / 0.60 | none |
| 11 | Bleach Bypass 3 | 1.14 / 1.99 / 1.74 / 1.00 | grays |
| 12 | Bleach Bypass 4 | 1.22 / 2.05 / 1.82 / 0.95 | skin, grays |

Picked (bold): the catalogue's
fits are now those (`data/films/fits/nostalgic-neg.npz` = ART 3, `classic-neg.npz` = ART 5, the site fit,
`bleach-bypass.npz` = ART 10). The camera added 0.1 to 0.2 to the model's natural colours and moved grays from 0.4 to
0.6–0.9, as for the shipped films before correction. Owner's decision: publish all three; Nostalgic Neg. and Classic
Neg. carry kind "approximate colors" and note "less accurate than the others", as Portra 800 +1 and +2 do; Bleach Bypass
"camera-checked".

**ART 6 has another white balance (V).** In all ten runs the ART 6 frame was developed with WB gains R 0.97 ×, B 0.90 ×
those of the other 12 frames (EXIF WB_RBLevels, for example 506 424 against 520 470), whatever its fit. The earlier site
batches show the same in their ART 6 frame (564 358 against 578 398 in batches 1, 2 and 3). So it belongs to the ART 6
entry (Olympus's Pin Hole), not to the fit: the model, given that frame's own white balance, matches the camera (0.63),
and the target, made from the Natural frame, does not apply. `scripts/analyse.py` now marks such a frame and never picks
it. Open [I]: whether a photo taken in ART 6 (not only ART BKT) gets the same shift, and the films shown on the site from
ART 6 (batches 1 to 3: the films at position 6 of `batches.json`); probe: one photo of a gray card in Natural and in
ART 6 with the same WB preset.

**Scene 1 (P3290068) Natural differs by 6.0 from the earlier batches (V).** This run had WB Auto with Keep Warm Color On
(EXIF WhiteBalance2 "Auto", gains 416 696), the earlier batches Off ("Auto (Keep Warm Color Off)", 386 840). Under the
warm light of that scene the setting changes the picture; in the other eight scenes both give the same gains (0.16 to
0.47 is JPEG noise). Batch 4's photos of scene 1 cannot stand beside the other films there, so `film_photos.py` leaves
that run out and scene 1 has no Nostalgic Neg., Classic Neg. or Bleach Bypass. To add them: develop P3290068 again with
Keep Warm Color Off (a setting of WB Auto; menu path to be taken from the emulator) and the three picked fits in ART BKT.
Future sheets set Keep Warm Color Off.

Site photos: `uv run python web/scripts/film_photos.py --shots /path/to/.local/site-photos` wrote scenes 2 to 9 with
the three films (V).
