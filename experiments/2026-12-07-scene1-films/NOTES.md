# Scene 1 in the three Fujifilm film simulations (2026-12-07)

Labels: [C] camera, [I] inferred, V verified here (computation, reading or emulator).

The site's film carousel opens on scene 1 (P3290068). Batch 4 left scene 1 out, so Nostalgic Neg., Classic Neg. and
Bleach Bypass have no photo there ([fuji-films NOTES.md](../2026-12-07-fuji-films/NOTES.md) §9). This is one RAW
Data Edit → ART BKT run of P3290068 with the settings of batches 1 to 3, and the steps that put it on the site.

## 1. The settings of the earlier batches

All Olympus maker-note and EXIF tags of the scene-1 Natural frame, batch 1 against batch 4 (`exiftool -a -G1 -n`,
file names, sizes and thumbnails left out). Batches 1, 2 and 3 are identical. Batch 4 differs in two settings (V):

| Tag | Batches 1–3 | Batch 4 | Setting |
|---|---|---|---|
| WhiteBalance2 | 1, "Auto (Keep Warm Color Off)" | 0, "Auto" | Custom Menu G, Keep Warm Color |
| CompressionFactor | 4 | 8 | image quality LF (Fine) against LN (Normal) |

WB_RBLevels (386 840 against 416 696) follows from the first. Equal in both: Picture Mode Natural with saturation,
contrast and sharpness 0, Gradation Normal, sRGB, 4608×3456, Noise Filter Standard, Noise Reduction Auto, Shading
Comp. Off, no art filter. Over all files: 403 JPEGs of batches 1, 1b, 2, 3 and trix-n3 have Keep Warm Color Off and
factor 4; all 130 of batch 4 have Auto and factor 8 (V).

The developed JPEG takes the camera's current white balance and image quality, not the RAW's: batch 4 differs from
batch 1 in both, from the same RAW (V for WB, I for quality: 8 is the emulator state's default LN). Compression does
not change colours, but it is matched so that the new frame differs from batches 1–3 only by JPEG noise.

Natural frame against batch 1 (mean ΔE2000, 400 px, `scripts/publish.py`'s measure): batch 4 gives 0.16, 0.22, 0.23,
0.26, 0.29, 0.36, 0.47 on the other scenes and 6.01 on scene 1; the same against batches 2 and 3 (V).

## 2. Card and look pack

- `build/scene1-films/card/EPM2LOOK.BIN`, sha256 `3297f01d86266121aae2a597dae1852712b648a6874c32660eab8954dc41b8e2`:
  `uv run epm2mod films set -o build/scene1-films/card/EPM2LOOK.BIN --film ART1=nostalgic-neg --film ART2=classic-neg
  --film ART3=bleach-bypass --film ART4=superia-reala --film ART5=natura-1600 --film ART6=kodachrome --film
  ART7=ektachrome --film ART8=velvia-50 --film ART9=vision3-500t --film ART10=fp-100c --film ART11=tri-x --film
  ART12=double-x` (the catalogue's fits of main d63c6a9; ART 4 to 12 as the default pack). ART 1 to 3 keep the three
  away from ART 6, whose frames get another white balance (fuji-films §9).
- `build/scene1-films/card/DCIM/100OLYMP/P3290068.ORF` (`.local/raws/site/P3290068.orf`), sha256 `03fbec32…c518`.
- `build/scene1-films/EPM2LOOK-default.BIN`: the 12 defaults (`web/packages/ui/src/lib/preset.ts`), sha256
  `d566f667f563bf7f5f201f9603d50b7f3536d0886482b2561b311955c0e82598`, the same as fuji-films' (V).

## 3. Camera sheet

Every menu step ran in the emulator on `snap-focus` with this card: `scripts/emu_sheet.sh CARD OUT`, screens in
`results/emu-*.png` (V). The emulator draws Keep Warm Color as row F of G. ◐/Color/WB, default On, with the texts "Keep
warm lighting colors at auto white balance mode." (On) and "Normal auto white balance." (Off); image quality is the
fourth item of the live control (bottom line 4608x3456; RAW, LF, LN, MN, SN, LF+RAW, …). The mode screen that MENU opens
first is not drawn; that wording is from fuji-films §5. The emulator's Firmware screen reads "Body : 0.0", the camera
1.6. Time: 2.5 s per JPEG (fuji-films §5), so about 10 s for the run.

The owner's copy is `build/scene1-films/OWNER-SHEET.md` (outside git, with the real host).

**On the Mac, card in, mounted at /Volumes/Untitled.**

1. `rm -rf /Volumes/Untitled/DCIM/100OLYMP /Volumes/Untitled/EPM2LOG.BIN /Volumes/Untitled/EPM2LOOK.BIN && scp -r 'USER@HOST:/path/to/epm2-tools/build/scene1-films/card/*' /Volumes/Untitled/ && diskutil eject /Volumes/Untitled`
   The card holds EPM2LOOK.BIN and DCIM/100OLYMP/P3290068.ORF. An error: run it again.

**On the camera.**

2. Card in, camera on. MENU, RIGHT to **SETUP**, OK; UP or DOWN to the tab **Setup Menu**, RIGHT, DOWN to **Firmware**, RIGHT.
   Screen **Firmware**: Body reads **1.6  EPM2Mod 2026.12.08** or **1.6  EPM2Mod 2026.12.24**. Then OK, and MENU until the live view shows.
   Another label: the build has no ART BKT for RAW Data Edit. Camera off; on the Mac `epm2flash snap-focus-no-stabilizer 8815ec188343e6f8de99e13e2fc810b22c8890eb755d4e7db4389763e9b820c6`, flash it, start again at step 2.
3. MENU, RIGHT to **SETUP**, OK; UP or DOWN to the tab **Custom Menu**, RIGHT, DOWN to **J. Utility**, RIGHT, DOWN to **Load Looks**, RIGHT, UP or DOWN to **Load**, OK.
   The row reads **Loaded**. Then MENU until the live view shows. Off: the card has no EPM2LOOK.BIN; do step 1 again.
4. MENU, RIGHT to **SETUP**, OK; tab **Custom Menu**, RIGHT, DOWN to **G. ◐/Color/WB**, RIGHT, DOWN to **Keep Warm Color**, RIGHT, UP or DOWN to **Off** ("Normal auto white balance."), OK.
   The row reads **Keep Warm Color Off**. Then MENU until the live view shows.
5. MENU, LEFT or RIGHT to **P** (the text reads "Sets the Aperture and Shutter Speed Automatically"), OK. The live view shows **P** at the bottom left.
6. OK (live control). LEFT or RIGHT until the bottom line reads **WB Auto**; UP, LEFT or RIGHT until it reads **Natural**; DOWN four times (bottom line 4608x3456), LEFT or RIGHT until **LF** is highlighted; OK.
   The live view shows **LF** on the right.
7. MENU, RIGHT to **SETUP**, OK; tab **Shooting Menu 2**, RIGHT, DOWN to **Bracketing**, RIGHT, DOWN to **ART BKT**, RIGHT, DOWN to **On** (do not press OK), RIGHT.
   Screen **ART BKT**: 19 rows, Nostalgic Neg., Classic Neg., Bleach Bypass, Superia Reala … Double-X, then i-Enhance … Custom. Other names in rows 1 to 3: Load Looks did not load; do step 3 again.
8. Set rows 1 to 3 to **On** and rows 4 to 19 to **Off** (per row: RIGHT, UP to Off or DOWN to On, OK). Then MENU, MENU (ART BKT reads `--`), and MENU until the live view shows.
9. ▶, then LEFT or RIGHT until the bottom right reads **RAW 100-0068** (2026.03.29 14:45); OK, **RAW Data Edit** highlighted, OK; DOWN to **ART BKT**, OK; **Yes**, OK.
   Busy for about 10 s; press nothing. When **Reset** / **No** shows: **No**, OK. Playback shows four new pictures after 100-0068. JPEG Edit in place of RAW Data Edit: the picture is a JPEG; go to 100-0068. A freeze: battery out, camera on, do step 9 again.
10. Camera off, card out. On the Mac: `scp /Volumes/Untitled/DCIM/100OLYMP/*.JPG USER@HOST:/path/to/epm2-tools/build/fw-test/scene1-films/`
    Four files copied. Another number: copy them anyway and say how many.
11. On the Mac: `scp USER@HOST:/path/to/epm2-tools/build/scene1-films/EPM2LOOK-default.BIN /Volumes/Untitled/EPM2LOOK.BIN && diskutil eject /Volumes/Untitled`
12. Card in, camera on. Do step 3 again: the row reads **Loaded**, and the default film simulations (Portra 400 in ART 1) are back.
    Keep Warm Color Off and LF stay set; set them back with steps 4 and 6 if you want.

## 4. After the run

```sh
uv run --group research python experiments/2026-12-07-scene1-films/scripts/publish.py \
    --shots /path/to/epm2-tools/.local/site-photos /path/to/epm2-tools/build/fw-test/scene1-films
```

`scripts/publish.py` checks the four JPEGs (scene 1's capture time, Keep Warm Color Off, factor 4, Natural, the three
film names in ImageDescription), scores the Natural frame against the scene-1 Natural of batches 1, 2 and 3 (each at
most 0.47, the largest of the other scenes, §1) and stops on a failure before it changes anything. Then it copies the
frames to `.local/site-photos/batch-5/`, writes batch 5 into `batches.json`, runs `web/scripts/film_photos.py`
(batch 5: 4 frames), checks that scene 1 has the three films, runs `tools/ci.sh web` and commits the photos.
`--no-commit` stops before the site check.

Dry run (V), on copies of `.local/site-photos/` with fake runs made from batch 4's scene-1 frames (ART 3, 5 and 10,
renamed, ImageDescription, WhiteBalance2 and CompressionFactor rewritten with exiftool):
- Natural frame from batch 4: 6.01 against each batch, FAIL, nothing written.
- Natural frame from batch 1: 0.00, PASS; batch 5 written; film_photos.py gave scene 1 the three films.

## 5. All site photos from one session (not planned)

What one camera session that develops every site RAW in every film simulation with the settings of §1 would take:

- 35 films in the catalogue, 9 scenes. ART BKT takes up to 12 entries per run, so 3 look packs (12, 12, 11) and 27
  runs: 27 Natural frames and 315 film frames, 342 JPEGs. With ART 6 left out until its white balance shift is
  explained (fuji-films §9, probe there): 11 per pack, 4 packs (11, 11, 11, 2), 36 runs, 351 JPEGs.
- Camera time [I]: developing 342 × 2.5 s ≈ 15 min; per run about 30 s of keys (fuji-films' run: 10 RAWs), ≈ 15 min;
  per pack one card trip, Load Looks and the ART BKT rows, about 5 min. About 45 min with 3 packs, 55 min with 4.
- The card holds the 9 site RAWs (about 130 MB) for all packs; only EPM2LOOK.BIN changes between packs.
- `film_photos.py` then reads one folder per pack with every scene, `batches.json` one entry per pack, and drops the
  old batches, batch-1b, trix-n3 and LEFT_OUT. Its 13-frame check becomes 1 + the pack's entries.
