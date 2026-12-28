# More edits in RAW Data Edit: feasibility (2026-12-28)

Labels: **V** verified (firmware code or emulator run, or a camera measurement where it says so), **I** inferred, **U** unknown.
Nothing here was run on a camera. The emulator has no image hardware: it shows which numbers the firmware writes
to the image stages, not how a picture looks. CIC decode and statistics are stand-ins. Firmware: E-PM2 v1.6,
stock image, block 0 at 0x7E421020. Decompiled C: /path/to/ghidra-projects/epm2-v1.6-block0-seeded.c.

## 1. What the camera already offers (emulator screens: b.png, d.png, p.png, ka0.png)
Playback > Edit > RAW Data Edit > Custom1 or Custom2, then RIGHT, opens a strip. OK there renders the preview, then asks Yes / No.
Rows seen (V): quality; Picture Mode (with M, C and the ART entries); white balance; Exposure (- to + slider);
"Brighten Area Adjust" (Hi) and "Shadow Area Adjust" (Sh), sliders with 7 steps each way; aspect; Noise Filter; color space.
Each slot has its own stored values (V, 0x7EACF5D6): exposure 495/496, Hi 497/498, Sh 499/500, WB 501-508 and 524/525,
Picture Mode 509/510, filter/effect 511/512 and 513/514, aspect 515/516, noise filter 517/518, color space 519/520.
Tags 0xDECA-0xDFC2, stored with the settings (device MODE).
Not on the strip: sharpness, contrast, saturation, gradation.
- For Natural, Vivid and the other normal modes the development reads the camera's shared Picture Mode values
  (contrast/sharpness/saturation +-2, gradation), loader 0x7E94216B (V code). They are the same for both slots.
- For Picture Mode values >= 100 (ART entries, so film simulations too) that loader writes 0 for all of them, path 0x7E942723 (V code).

## 2. Data path (V code; order confirmed by the emulator trace p.log)
strip setting -> 0x7E94216B -> take context (+0x403E sharpness, +0x4042 contrast, +0x405C saturation, +0x4044 gradation,
+0x404A exposure, +0x42F2 Hi, +0x42F1 Sh, +0x405F Picture Mode) -> 0x7E715D32 -> parameter block P (+0x4C sharpness,
+0x4D contrast, +0x50 saturation, +0x4F art code) -> stage builders -> image hardware.
Trace with Hi +3 and Sh +2 set by keys: take holds hi 3, sh 2; tone copy 0x7E716C7D, scale 0x7E55808F, spline 0x7E558466 run.

Builders: sharpness 0x7E56F63C/0x7E56F113; look curve 0x7E56EB95/0x7E56E837; Hi/Sh spline 0x7E558466; saturation gain 0x7E56DD9E;
matrix, per-channel curves, six-axis, and the 12-region hue/sat/lightness stage (builder 0x7E56E186, stills and RAW edit only).

## 3. Emulator probe: do the values reach the stages? (poke.sh, cmp.py, dump-*.bin)
A value was written into the take context just before P is built, and table RAM 0x60480000-0x60520000 was compared.

| Poke | Natural | ART 1 (Pop Art, code path of ART entries) |
|---|---|---|
| Sharpness +2 | gain words 6157 -> 8463, 3379 -> 3900 | the same change |
| Sharpness +5 (menu stops at +2) | 6157 -> 12307, 3379 -> 4940 | not run |
| Sharpness -2 | another gain word 37 -> 23 | not run |
| Contrast +2 | other curve pointer | no stage change |
| Saturation +2 | gains 158 -> 190, 200 -> 240 | no stage change |

So (V, emulator) sharpness needs only a value: the stage obeys it for ART entries and beyond the menu range.
Contrast and saturation settings do nothing on an ART entry; Hi/Sh spline does run there (kah3.log).
I: a film simulation loaded into an ART entry acts like the stock ART entry. Not run with a look pack.
Sharpness tables: base index 5 for Natural and unlisted codes, clamped 0..10; 0x7E769A0A = 64,96,128,160,208,256x6;
0x7E769A20 = 64,96,128,160,208,256,304,352,400,448,512, all /256 (V bytes).

## 4. The edits
- **Global contrast:** Hi + and Sh - together is an S-curve, already on the strip, per slot, and it runs on ART entries (V).
  Scale at the end of the range: Hi +-120, Sh +-110 of 1023 (V code). A single "Contrast" row would write both (I).
- **Saturation:** normal modes: take field exists (V). ART entries: scale the entry's own matrix or six-axis table in RAM (I).
- **Per color:** 12-region stage, hue/sat/lightness windows. Camera-measured scale (older notes): sat and lightness about
  0.24 code per unit, hue up to +-30 degrees, with hard window edges. Not fully modeled. Film codes keep the stage off today.
  Six-axis stage: hue and sat only, 60 degrees apart. Camera-tested mechanism (older notes): RAM tables at 0x7E4D1000 + 0x3200*entry,
  refreshed by writing 0 to 0xA07500B4.
- **Fade, split toning, tint:** per-channel curves and matrix in the same tables (I for RAW edit rows; the tables are in use by look packs).
- **Vignette, soft focus:** ART task "Add Effects" (Pin Hole 2, Soft Focus 1). Slots store the effect (511/512). Lists 0x7E849E2B-5A.
  U: whether they work on a film entry.
- **Grain:** only in Grainy Film: ten passes from table 0x7E8586B0, texture build then a blend (0x7E723311,
  weights 0x100/0x100) and a last pass (0x7E7234B5) (V code). Film codes do not enter the ART chain (0x7E71BC93).
  The E-PL1 project EPL1Mod reuses the stock Grainy Film step for color looks by clearing its "mono" option and changing the
  blend weight: https://github.com/Olypolybius/EPL1Mod (dev/tools/grain_color.s, grain_switch.s). Same family of code, so this
  route would use the camera's blend hardware or library, not a new CPU loop. U on the E-PM2: which field is "mono".
- **Halation:** no stock block found. Caduceus-EM10II does it on the CPU: 64x64 glow map, about 56 million instructions
  a photo in its emulator; grain 193 million; its README says camera time is not measured
  (https://github.com/jbierling/Caduceus-EM10II port/docs/look_grain.md).
  E-P7: a hardware route gave no red glow on camera and was replaced (caduceus-ep7 docs/HALATION_RED.md).
  E-PM2 time: U. CPU clock is not proven. Desk estimate only: 1-2.5 s halation, 1.5-4.5 s CPU grain at 16 MP. Watchdog 10 s (older notes).
- **3D LUT:** no hardware block found; do not build.

## 5. UI
Strip screens are 612 (Custom1, 0x264) and 613 (Custom2, 0x265). Value lists: 0x7F0030C0 / 0x7F003108 (6 rows x 12 B) and
0x7F003150 / 0x7F003204 (9 rows x 20 B), read by 0x7EDF6843 and 0x7EDF6A10 (V). Exposure, Hi and Sh are "type 1" rows
(signed slider): setting id, type, table of positions, count (0x7F002AF0, 15 for Hi). A sharpness row can copy the Hi row.
U: where the strip's row order and icons live, and so the size of an added row.
The loops compare setting ids and have a fixed count (6 rows in 0x7EDF6843), so a tenth row needs copied tables and a changed count.
Cost of earlier work: ART BKT row 596 B in segment 2 plus hooks; film name 69 B (V, camera-tested). A row here: 400-900 B (I).
Preview: a full development before Yes / No, not live. `check_execute_edit_raw` compares 16 bytes to decide whether anything
changed, so a new value must also force a new preview (I).
Storage: new per-slot values need free setting ids or the settings tail in EEROM used by look packs (53,680 B, camera-tested by
that feature). U: whether Mysets and Reset touch ids 495-525.

## 6. Space and risk (docs/dev/code-space-map.md section 4)
Free code: segment 2 891 B; segment 1 40 B; kernel 10 B; segment 3 0 B. Free data: segment 2 3,469 B; segment 1 5,798 B; segment 3 248 B.
Loader 0x7E94216B is in segment 2, next to the film-name hook at 0x7E9420CD. The strip code is in segment 3, which has no free code.
The update path does not run these functions, and every bad flash so far was fixed by a normal card update. A boot loop was never tested.

## 7. Files
run.sh (any emulator RAW edit run), poke.sh, p.sh, cmp.py, sheet.py, refs.py, fn.sh, tables.py. Probe hooks:
repo/emulator/boot/reprobe.mjs in the scratch copy `repo/`. Nothing in the project repository was changed.
