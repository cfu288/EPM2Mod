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

## 3. Acceptance criteria (set before the run)

From how the shipped films were accepted (`docs/dev/film-emulation.md` §2 to §4):

1. Every run gives four JPEGs (Natural, then ART 3, 4, 5), and each film JPEG's ImageDescription is its name.
2. Camera against model, natural colours, mean ≤ 0.7 (the model's accuracy on films it was not fitted to).
3. Camera against target, within the range of the 31 shipped colour films: natural colours ≤ 1.36, ColorChecker × 5
   ≤ 2.53, skin ≤ 1.78, grays ≤ 0.92.
4. The Debug Log shows the Load and no fault other than the stock DMA records of every start.
5. All nine site RAWs developed, so `web/scripts/film_photos.py` publishes the three in every scene.

Predicted: criterion 3 fails for Nostalgic Neg. (natural 1.37, skin 2.09) and Classic Neg. (skin 2.22) even if the
camera matches the model. A failed criterion 2 or 3 blocks marking the film tested; the next step is a fit corrected from
this reading, as 24 of the shipped films had.

## 4. Camera sheet

No flash: the pinned build `snap-focus` has Load Looks (Custom Menu J), the Debug Log row (Custom Menu J) and RAW Data
Edit → ART BKT (`data/builds/snap-focus.json`, `docs/guide/film-looks.md`, `docs/guide/art-bkt.md`).

The look pack: `uv run epm2mod films set -o build/fuji-films/card/EPM2LOOK.BIN --film ART1=portra-400 --film
ART2=gold-200 --film ART3=nostalgic-neg --film ART4=classic-neg --film ART5=bleach-bypass --film ART6=kodachrome
--film ART7=ektachrome --film ART8=velvia-50 --film ART9=vision3-500t --film ART10=fp-100c --film ART11=tri-x
--film ART12=double-x`, sha256 `a0cf684dcd7416ce78f1731c69c7153c43e378113b586549a9633660b8010399`. The new films take
ART 3 to 5, which hold the default pack's three Fuji colour negatives (Superia 400, Superia Reala, Natura 1600): the menu
keeps Portra, Gold, the slides, cinema, instant and both black-and-white films. `build/fuji-films/card/` also holds
`DCIM/100OLYMP/` with `PB130001.ORF` (`../2026-11-09-film-portra/testraw/`) and the nine site RAWs of
`.local/raws/site/` (all but PA280249, which is not on the site), named in upper case.

The owner's sheet (with this computer's name, so `build/fuji-films/OWNER-SHEET.md` outside git) is this one, with
`USER@HOST:/path/to/epm2-tools` for the checkout:

**On the Mac, card mounted at /Volumes/Untitled.** This deletes the card's photos, its log and its look pack.

1. `rm -rf /Volumes/Untitled/DCIM/100OLYMP /Volumes/Untitled/EPM2LOG.BIN /Volumes/Untitled/EPM2LOOK.BIN`
2. `scp -r 'USER@HOST:/path/to/epm2-tools/build/fuji-films/card/*' /Volumes/Untitled/`
   The card now holds EPM2LOOK.BIN and DCIM/100OLYMP with ten .ORF files.
3. `diskutil eject /Volumes/Untitled`, card in the camera, camera on.

**On the camera.**

4. MENU → SETUP → Custom Menu → J → **Debug Log** → **On** → OK.
5. MENU → SETUP → Setup Menu → **Firmware**: it reads **EPM2Mod 2026.12.08**. Press MENU to leave.
6. MENU → SETUP → Custom Menu → J → **Load Looks** → **Load** → OK. The row reads **Loaded**.
7. Mode dial to **P**. Press OK, select **Picture Mode**, choose **Natural**; select **WB**, choose **AUTO**; press OK.
8. MENU → SETUP → Shooting Menu 2 → **Bracketing** → **ART BKT**, press RIGHT, highlight **On** without pressing OK,
   press RIGHT again. Set **Nostalgic Neg.**, **Classic Neg.** and **Bleach Bypass** to **On** (each: RIGHT, On, OK),
   and every other row to **Off**, down to the last row. Press MENU until the menu closes.
9. Press ▶ and show the first picture, the colour patches (PB130001). Press OK → **RAW Data Edit** → OK → **ART BKT**
   → OK → **Yes** → OK. Wait until the camera asks **Reset** or **No**, choose **No** → OK.
10. Do step 9 on each of the other nine RAW pictures, in this order: P3250060, P3290068, P3260074, P5290098,
    P3260115, P3260131, PA300151, P3260168, PA280187 (INFO in playback shows the file name). If OK shows JPEG Edit
    instead of RAW Data Edit, the picture is a JPEG: move to the next one.
11. Camera off, card in the Mac.

Expected: 40 new JPEGs, four per RAW (Natural, Nostalgic Neg., Classic Neg., Bleach Bypass). The ART 3 photo of
PB130001 shows "Nostalgic Neg." in playback.

- Load Looks does not read Loaded: stop, and copy the log (step 12).
- The camera freezes in step 9 or 10: take the battery out, switch on, and go on from the RAW it froze on.
- Fewer JPEGs: copy them anyway.

**Back on the Mac (last).**

12. `scp /Volumes/Untitled/DCIM/100OLYMP/*.JPG /Volumes/Untitled/EPM2LOG.BIN USER@HOST:/path/to/epm2-tools/build/fw-test/fuji-films/`

## 5. Analysis

`scripts/analyse.py --checkout /path/to/epm2-tools --luts "/path/to/FujifilmCameraProfiles/provia conversion luts"
/path/to/epm2-tools/build/fw-test/fuji-films` (copied from `../2026-12-01-lut-camera-test/scripts/analyse.py`) checks
criterion 1, scores PB130001's frames with `read_mock.py` (camera against model, against the LUT applied to this run's
Natural frame, and model against target, per kind and per colour group) and prints PASS or FAIL for criteria 2 and 3.
For the site scenes it prints each film frame against the LUT applied to the same run's Natural frame (400 px), and the
Natural frame against the earlier batches'. `uv run epm2mod log build/fw-test/fuji-films/EPM2LOG.BIN` for criterion 4.

Dry run (V) with copies of a Natural development as every frame: names checked; model against target equals §2 to the
second decimal (the LUT reading of `fit_look.py` matches the site's); the camera-against-target numbers are those of
Natural (3.5 to 6.5 on natural colours) and every criterion fails, as it must. On a site scene, Natural against each
LUT gives 3.2 (Nostalgic Neg.), 5.3 (Classic Neg.) and 5.8 (Bleach Bypass): the film frames must come out well below.

`web/scripts/film_photos.py` takes batch 4 (four frames per run) and has `--dry-run` and `--shots`; a dry run on a copy
of `.local/site-photos/` with a fake `batch-4/` gave all nine scenes with 36 looks (V). Batch 4 is in
`.local/site-photos/batches.json`. Until the photos exist, the carousel shows only the films that have photos.

## 6. After the run (not done yet)

1. `mkdir -p .local/site-photos/batch-4 && cp build/fw-test/fuji-films/*.JPG .local/site-photos/batch-4/`
2. `uv run python web/scripts/film_photos.py` (writes `web/apps/site/public/films/` and `filmPhotos.json`).
3. If criteria 2 and 3 pass: the three notes say "camera-corrected" only after a corrected fit; otherwise add the
   result here and correct the fits from the reading first.
4. Per AGENTS.md rule 15: README feature list line, the guide entry, `docs/dev/film-emulation.md` §4 rows, camera log.
5. Playwright check of the built site (carousel with the three films and their credit), then a PR to main.

## 7. Site and installer (before the run)

`results/`: the site's look pack editor (`site-library-*`), its footer credit (`site-credit-*`), the carousel without
the three films (`site-carousel-*`: no photos yet, no broken image) and the installer's Customize step
(`installer-library-*`, `installer-credit-*`) at 1280 and 390 px, from the built site (`vite preview`) and
`uv run epm2mod serve` (V, Playwright, no page error).
