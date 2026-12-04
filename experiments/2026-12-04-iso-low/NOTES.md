# ISO LOW (ISO 100) on the E-PM2: the E-PL6 difference, the candidate `iso-low`, and its open defect

Date: 2026-12-04. Body: E-PM2 1.6. Donor: E-PL6 1.4, read in a scratch folder only. Controls: E-PL5 1.6 (no LOW)
and E-M5 2.3 (LOW since firmware 2.0). **Candidate, not flashed.** The menu defect of 5.1 is fixed: the current state is section 8.

Labels: **V** read in the bytes or seen in the emulator in this work, **I** inferred, **U** unknown.
Sv is the firmware's ISO value, 256 × log2(ISO / 3.125): ISO 200 = 0x0600, ISO 100 = 0x0500.
The research before this work is `RESEARCH.md` in this folder.

## 1. Method, and how complete the difference is

1. An offset map between the two block-0 images: 16-byte windows of the E-PM2 found once in the E-PL6
   (657,068 anchors, 1,446 runs). Scripts were scratch code; the method is all there is to them.
2. Every function of every code segment compared with its partner, operand addresses mapped first:

   | Range | Equal | Differ | No partner |
   |---|---|---|---|
   | Segment 1 code 0x7E4FE000–0x7E731584 | 15,781 | 233 | 98 |
   | Segment 2 code | 34,392 | 1,046 | 190 |
   | Segment 3 code (GUI) | 16,842 | 995 | 356 |
   | of these, the exposure module 0x7E68F000–0x7E6AA000 | 1,133 | 6 | 2 |

   In the exposure module the six are 0x7E68F004 (an init block the E-PL6 dropped, settings tag 0x9954) and
   the five functions of section 2. Everything else there is the same code (**V**).
3. Every instruction in both images with the immediate 1536, 1535, 1280, 1279 or their negatives, paired through
   the map: 694 pairs equal; the rest are the rows of section 2 and three that are not ISO (section 2.3) (**V**).
4. Every table in both images with the patterns of ISO values (Sv and numbers, 16 and 32 bit) paired the same way.
5. Each changed byte was looked up in the two controls: the E-PL5 has the E-PM2's form at every site; the E-M5 2.3
   has the E-PL6's form at every site whose surrounding code it shares (**V**, table in section 2).

What this does **not** cover (**U**): differences inside the 51 segment-1 and 97 GUI functions that changed shape too
much to pair line by line, unless they use one of the constants above. Section 5.1 is one that was missed this way.

## 2. The difference

### 2.1 Data

| What | E-PM2 1.6 | E-PL6 1.4 | In `iso-low` |
|---|---|---|---|
| ISO list, 1/3 EV (u16 Sv) | 0x7E849412: `0000 0600 0655 …` 23 values | 0x7E84A26E: `0000 0500 0600 0655 …` 24 | yes |
| ISO list, 1 EV | 0x7E849440: `0000 0600 0700 …` 9 | 0x7E84A29E: `0000 0500 0600 …` 10 | yes, moved |
| Numbers for the 1/3 EV list (u32) | 0x7E83FB68: `0, 200, 250 …` | 0x7E8409BC: `0, 2, 200, 250 …` | yes |
| Numbers for the 1 EV list | 0x7E83FBC4: `0, 200, 400 …` | 0x7E840A1C: `0, 2, 200, 400 …` | yes, moved |
| List records | 0x7E84A710 size 0x2E; 0x7E84A724 size 0x12 | 0x7E84B56C size 0x30; 0x7E84B580 size 0x14 | yes |
| The same number lists again in segment 3 | 0x7F00F9FC (9 words), 0x7F00FA20 (23) | 0x7F01112C (10), 0x7F011154 (24) | not copied: the picker points to the segment-1 lists, which are equal |
| Exposure program records, third ISO corner (word 12) | 0x7E7DB508: 0x0600 in 44 of 45 records | 0x7E7DC0FC: 0x0500 in the same 44 | **no** (2.4) |
| Label table "0 → Auto, 2 → LOW (text 1955), 200 → number" | 0x7F012C68 | 0x7F0143A0, equal | already there |

Every reference to the four lists is one of the two records or the picker (searched at every byte offset, **V**).

### 2.2 Code

| E-PM2 site | Stock | E-PL6 site | E-PL6 | E-PL5 / E-M5 2.3 | What it does | In `iso-low` |
|---|---|---|---|---|---|---|
| 0x7EE004B7 | `mov 9,d2` | 0x7EE0137D | `mov 10,d2` | – | ISO picker of the live control 0x7EE00464, ISO Step 1 EV: item count | yes |
| 0x7EE004C1 | `mov 23,d2` | 0x7EE01387 | `mov 24,d2` | – | the same, 1/3 EV | yes |
| 0x7E69449E | `mov 1536,d2` | 0x7E694C8D | 1280 | PM2 form / PL6 form | ISO corner resolver 0x7E694474: Default when the setting is 0 | **no** (2.4) |
| 0x7E6944C1 | `mov 1536,d1` | 0x7E694CB0 | 1280 | same | resolver: clamp of the ISO to 0x0600…0x0D00 | yes |
| 0x7E695492, 0x7E695498 | `cmp 1536`, `mov 1536` | 0x7E695C81, 0x7E695C87 | 1280 | same | ISO bracketing range 0x7E695483: floor of the low frame | yes |
| 0x7E69552C, 0x7E695532 | `cmp 1536`, `mov 1536` | removed (84 → 75 instructions) | – | PM2 form / removed | the same function: a second floor at the end | set to 1280, which never fires |
| 0x7E6972D0, 0x7E6972E6, 0x7E6972EC | `cmp`, `cmp`, `mov 1536` | 0x7E697AAB, 0x7E697AC1, 0x7E697AC7 | 1280 | PM2 form / PL6 form where shared | exposure helper 0x7E697278: Sv floor | yes |
| 0x7E6A3033 | `mov -1536,d0` | 0x7E6A380C | −1792 | PM2 form / PL6 form | Spot Hilight target 0x7E6A302D (metering mode 4 in 0x7E6A2F90) | yes |
| 0x7E6A30E3 | `mov 1536,d2` | 0x7E6A38BC | 1280 | same | Spot Shadow target 0x7E6A30CA (mode 5): the lowest ISO in a shutter term clamped to 256…3072 | yes |
| 0x7E7106DC, 0x7E7106E2 | `cmp`, `mov 1536` | 0x7E710F94, 0x7E710F9A | 1280 | PM2 form / not shared | still recording 0x7E7106B9: floor of the low bracketing frame | yes |
| 0x7E710828 | `mov 1536,d0` | 0x7E7110E0 | 1280 | same | still recording 0x7E7107C9: the base ISO for the class at +2436 (0 = base, 1 = up to double, 2 = more) | yes |
| 0x7E5D198B | `mov 1536,d1` | 0x7E5D1F09 | `mov 1280,a2` | PM2 form / not shared | flash exposure 0x7E5D18FD: ISO floor, three uses | yes |
| 0x7ED9DF71 | state 2 for any number | 0x7ED9E58C | `cmp 200` → state 3 | – | `Rec_View_Viewer::Iso()`: ISODisplay state 0 Auto, 2 number, 3 below 200 | **no**: new code |
| 0x7ED0C58C… | the same | 0x7ED0CA51 | `cmp 200` → state 3 | – | a second viewer with the same three states | **no**: new code |
| 0x7E71053B | – | 0x7E710D93 (127 → 158 instructions) | extra gain factor | not found in either | still recording, the branch for record types 4099 and 4111 (RAW Data Edit, **I**) | **no**: **U** whether it belongs to LOW |

### 2.3 Looked at and not LOW

- 0x7F0D2474 and 0x7F0D249B: `mov 1536` → `mov 1792` in the E-PL6, in a table of defaults (string "Shutter"). The
  value rises; the E-M5 2.3 has no such code. Left alone.
- 0x7E5CF2DE and 0x7E5CFCF1 (flash): both bodies already test `cmp 1280`. The E-PL6's versions differ by a 4-byte
  shift of a structure and register choice.
- 146 E-PM2 functions use 1536 or 1535 and are equal in the E-PL6, among them 0x7E69555A (section 3), 0x7E694780,
  0x7E69614C, 0x7E6A4DA1 and the GUI tests 0x7ECED4BE (Sv 0x0600…0x06FF) and 0x7ECED4FC (Sv 0x0590…0x05FF).
  The E-PL6 runs LOW with them unchanged.

### 2.4 Left out on purpose

- **The 44 program records and the fallback Default.** The auto path 0x7E6947C1 gives the result Sv = corner +20 in
  its brightest stage, and corner +20 is record word 12 (0x7E6941C1–0x7E6941D4) (**V**). So with 0x0500 there, ISO Auto
  falls from Default towards LOW when the scene is brighter than the fastest shutter allows (**I**; the stage
  function 0x7E694A24 was not read). The brief says ISO Auto must not pick LOW. One more spec of 44 two-byte edits
  gives the E-PL6's behaviour if the owner wants it.
- **How the E-PL6 refuses LOW in movies** was not found. The movie exposure code was not compared by name.

## 3. What LOW does to the picture, as far as the code shows

| Point | Code | With Sv 0x0500 | Label |
|---|---|---|---|
| "ISO 200 or more" | 0x7E69555A: 1 if Sv ≥ 0x0600 and settings tag 0xC222 ≠ 2 | 0 | **V** |
| Headroom offset f | 0x7E69553A, 0x7E6952D2: Sv − f for ISO 200 and up; f = 256 × log2 of two calibration values, at most 512 (0x7E550D48) | no offset | **V** code; f on a camera **U** |
| Sensor gain | 0x7E695262: clamp to 0x0500…0x0D00, table tag 0x193A from (Sv − 0x0500) | the lowest row | **V** |
| Digital gain and tone flag | 0x7E7106B9: gain 256 × 2^(d/256); flag +4484 = 1 only for Sv ≥ 0x05FF, and then f is added to a level at +5730 | flag 0, no lift | **V** code, meaning **I** |
| Exposure | emulator: live view shows 1/8 s at LOW and 1/15 s at ISO 200 on the same stand-in scene (`results/lc-iso-low.png`, `lc-iso-200.png`) | one stop more | **V** emulator |

So LOW is the lowest sensor gain, which ISO 200 also uses or nearly uses, with one stop more light and without the
tone lift that ISO 200 gets (**I**). Third-party measurements on other bodies agree (`RESEARCH.md` 3.1).
What the ORF records at LOW on this body: **U**. E-M10 III and IV files record ISO 100 (`RESEARCH.md` 3.2).
What the JPEG engine does with highlights: the flag above is all that was read: **U**.

## 4. The candidate

`data/builds/iso-low.json` = `data/builds/snap-focus.json` + `data/specs/iso-low.json`, Firmware label
**2026.12.12**. Generator: `scripts/mkspec_iso_low.py` (asserts every stock byte it replaces).
22 edits, 279 bytes, no new code:

- 4 list edits, 2 record edits, 2 picker edits (count and list address each), 14 immediates (2.2).
- The 1/3 EV lists grow in place over the first entry of the 1 EV lists. The 1 EV Sv list (20 bytes) goes into the
  old 1 EV numbers at 0x7E83FBC8. The 1 EV numbers (40 bytes) are the only new bytes: **0x7E7DF7EC–0x7E7DF814**,
  in segment 1's data.
- That place is new in `tools/space-ledger/candidates.tsv` (a shared file): 0x7E7DF7EA–0x7E7DFD18, 1,326 bytes, the
  75 format strings of the exp debug printers. Their only readers are the printers 0x7E69E9EA–0x7E69EEAF
  (`build/map/strrefs.tsv`), which `lss-core` overwrites. `tools/freespace.py area 0x7E7DF7EC`: every check passes,
  verdict USABLE-DATA. 1,286 bytes of it stay free. The area 0x7E69E92A was not usable (the tool counts the stock
  call at 0x7E69E858), and 0x7E69ED32–0x7E69ED6A is taken by `af-probe` on other branches.
- No site is shared with the pinned build's specs (checked against all 551 block-0 edits). `lss-core` calls
  0x7E6952D2 and acts only with ISO Auto; `spot-core-2` hooks 0x7E690920. The two Spot Hilight / Spot Shadow
  immediates change those two metering modes at every ISO, as on the E-PL6 and E-M5 2.x (**I**).

## 5. Emulator results

State: `emulator/mkstate data/builds/iso-low.json STATE.json p`. Screenshots in `results/`.

| Check | Result |
|---|---|
| Live control, ISO: OK, DOWN nine times from WB | `lc-iso-auto.png`: AUTO, LOW, 200, 250 … ; help text "Recommend" |
| RIGHT once | `lc-iso-low.png`: LOW selected, help text "Extension", live view item "ISO LOW", shutter 8 |
| RIGHT again | `lc-iso-200.png`: 200, "Recommend", shutter 15 |
| LEFT from AUTO | `lc-iso-25600.png`: wraps to 25600 |
| OK on LOW | `lv-iso-low.png`: live view shows ISO LOW |
| Second start with the saved state | `lv-after-power-cycle.png`: ISO LOW kept |
| MENU, RIGHT, OK, DOWN ×3, RIGHT, DOWN ×4, RIGHT | `menu-e-rows.png`: Custom Menu E, row ISO shows LOW |
| ISO Step → 1EV | `menu-e-iso-step-1ev.png`: set |
| ISO-Auto Set | `menu-iso-auto-set.png`: High Limit 1600, Default 200; DOWN on Default at 200 wraps to 25600 (`menu-iso-auto-default-wrap.png`) |
| Boot, update path, load order, free space | all pass, also with `--disable-ibis` |

### 5.1 Defect: the ISO list of Custom Menu E

Custom Menu E → ISO → RIGHT (`menu-iso-list-defect-open.png`, `-blank-row.png`, `-after-ok.png`):

- the list has a row between Auto and 200 with **no text**;
- with the value LOW the cursor opens on Auto;
- OK on the empty row leaves the row ISO at **Auto**.

The menu page has its own way from value to row and label, which this work did not find. The second viewer of 2.2
(0x7ED0C58C, states 0, 2, 3) is the first place to look (**I**). Until this is fixed the build has a list entry that
one screen mishandles, so it is not ready for the camera.

### 5.2 Not done

The live control with ISO Step 1 EV (the key script went to the wrong item); Myset save and load; Reset; movie mode;
the exposure function harness; the menu crawl against the pinned build.

## 6. What only the camera can show

1. A mode, tripod, same scene, RAW + JPEG, ISO 200 then LOW: the shutter time doubles; EXIF ISO reads 100 or what;
   `SensorCalibration` and `BlackLevel2` of both ORF files; the raw mean of LOW is about twice that of ISO 200.
2. M mode, same shutter and aperture, ISO 200 and LOW, evenly lit wall: equal raw means prove the same gain.
3. A scene with a lamp or a window, ISO 200 and LOW, RAW + JPEG: where the JPEG clips and where the RAW clips.
4. Spot Hilight and Spot Shadow at ISO 200 against the pinned build: same exposure or not.
5. ISO bracketing 3 frames at ISO 200: the low frame's ISO.
6. Flash at LOW; movie mode with LOW set before; a LOW ORF developed with RAW Data Edit against the camera's JPEG.
7. Playback information of a LOW photo: "LOW", "100" or blank.

## 7. Second pass, 2026-12-04: decisions, and the state of the menu defect

**This pass is not finished.** Done: the two decisions below, a rebuild, and all the checks again. Not done: the fix
of 5.1, the other ISO screens, the proofs of 5.2, the RAW Data Edit branch.

### 7.1 Decisions

- **Spot Hilight and Spot Shadow stay stock** (0x7E6A3033 and 0x7E6A30E3 are no longer in the spec; 20 edits,
  273 bytes). The E-PL6 moves one term of each target by one stop (−0x0600 → −0x0700 and 0x0600 → 0x0500, in
  256 per EV). The Spot Shadow term is "the lowest ISO" in a shutter value; why the Spot Hilight term moves the
  other way is **U**. Nothing read shows that manual LOW needs either, and spot metering at the AF target is
  camera-tested on the stock values. Cost: at LOW these two metering modes may differ from the E-PL6 (**U**).
- **ISO bracketing matches the E-PL6**: the floor of the low frame is ISO 100 (0x7E695492, 0x7E695498), so a
  bracket around ISO 200 can hold a frame below 200, as on the E-PL6 (**V** bytes, **I** behaviour).

### 7.2 The ISO list of Custom Menu E: what was found

- The pointer table of value-to-text lists is equal in both bodies: E-PM2 0x7F014848, E-PL6 0x7F015F80.
- The ISO list in it is 25 records of 24 bytes {value, type, argument} at 0x7F012C64 (E-PL6 0x7F01439C), equal in
  both: 0 → text 71 "Auto", 2 → text 1955 "LOW", 200 → number … (**V**). No pinned spec reuses text 1955.
- So the data for LOW is there, and the page still shows no text, opens on Auto and stores Auto. The page code
  must turn the stored Sv into the number it looks up, and back (**I**). A function that gives 100 for Sv 0x0500
  (as 0x7E6A8F41 does) finds no record. The E-PL6's page code for this was not located. Candidates: the second
  viewer of 2.2 (0x7ED0C58C against E-PL6 0x7ED0CA51, states 0, 2, 3), and the GUI functions of segment 3 that
  differ between the bodies (995 of them; the list was not narrowed).
- The live control does not use this path: it reads the number lists directly and works.

### 7.3 The ledger row 0x7E7DF7EA–0x7E7DFD18

Evidence that it is dead in the pinned build: `build/map/strrefs.tsv` lists 75 strings in the range, and every
function that loads one starts in 0x7E69E9EA–0x7E69EEAF, which `data/specs/lss-core.json` overwrites with its own
code (641 bytes) and which `peaking-mf-2`, `stock-films-structure-4`, `snap-focus` and `spot-core-2` fill further.
`tools/freespace.py area 0x7E7DF7EC`: pointers PASS (72 windows in block 0 hold an address of the range, all of them
in that listed area), operands PASS, written PASS. Limit: a pointer computed at run time is invisible to the tool.
The row was not checked against blocks 1 to 3 by hand; the tool's pointer scan covers block 0.

## 8. Third pass, 2026-12-04: the menu defect fixed, the other screens, the state proofs

Firmware label of the build from here on: **2026.12.13**. Screenshots of this pass: `results/final/`.

### 8.1 The ISO list of Custom Menu E: cause and fix

**Cause (V).** The page of list 6 (ISO) does not use the value-to-text list of 7.2. It takes each row from a list of
28-byte picker items {kind, text or number, …, value}, one item per number of the setting's number list, and finds
the item by its value. The list descriptor is at 0x7F00BF4C: {u16 list 6, u16 23 items, 0, 1, address 0x7F006B9C}.
The 23 stock items are Auto (text 71, value 0), 200 … 25600; no item has the value 2, so the row of LOW had no
text, no cursor position and no value to store. The E-PL6's descriptor 0x7F00D67C has 24 items at 0x7F0082B0, with
{kind 2, text 1955, value 2} after Auto; that is why every table behind it lies 28 bytes further in the E-PL6. Found
by searching both images for the word 1955: the E-PL6 has one more than the E-PM2. The descriptors of the 44 lists
before and the 136 after this one are equal in both bodies (id, count and item address by the same offset).

**Fix (data, as the E-PL6).** The stock list has other lists directly before and after it, so the 24 items
(672 bytes) are a new copy at **0x7E7DF814–0x7E7DFAB4**, directly after the 1 EV numbers of section 4, in the same
dead debug strings (ledger row 0x7E7DF7EA–0x7E7DFD18; 612 bytes of it stay free). The descriptor gets 24 and the new
address. The spec is now 22 edits, 961 bytes, 712 of them new, no code.

**Emulator (V), `results/final/menu-e-iso-list.png`** (nine screens, left to right, top to bottom): the list opens
on Auto with the rows Auto, LOW, 200 …; DOWN: cursor on LOW; OK: the row ISO shows LOW; RIGHT: opens on LOW; DOWN:
200; OK: the row shows 200; RIGHT: opens on 200; UP, UP: Auto; OK: the row shows Auto.

### 8.2 Every screen that shows or sets ISO (emulator, **V** unless marked)

States: `emulator/mkstate`, mode P, then LOW set with the live control. Each file is a sheet of the screens in the
order of the keys.

| Screen | Keys | File in `results/final/` | Verdict |
|---|---|---|---|
| Live control, ISO Step 1/3EV | OK, DOWN ×9 (from WB), RIGHT, RIGHT, LEFT, OK | `live-control-and-info.png` (screens 3 to 6) | good: AUTO, LOW, 200, 250 …; LOW "Extension", 200 "Recommend"; shutter 8 at LOW, 15 at 200 |
| Live view information | INFO ×3 after that | the same file, screens 6 to 9 | good: "ISO LOW" on each display that shows ISO |
| Custom Menu E → ISO, 1/3EV | section 8.1 | `menu-e-iso-list.png` | good |
| ISO Step 1EV: menu list and live control | Custom Menu E, DOWN ×4, RIGHT, DOWN, OK; UP, RIGHT; MENU ×5, OK, LEFT, RIGHT ×2 | `iso-step-1ev.png` | good: Auto, LOW, 200, 400 … in both |
| Super Control Panel | Custom Menu D → Control Settings → P/A/S/M → Live SCP → On; in live view OK, INFO, OK, RIGHT, LEFT ×2 | `super-control-panel.png` | good: cell "ISO LOW", title "ISO Extension", its strip as the live control's |
| ISO-Auto Set | Custom Menu E, DOWN ×6, RIGHT; DOWN to the lowest value and once more, for both fields | `iso-auto-set.png` | good: High Limit and Default end at 200 and wrap to 25600; no LOW (intended: ISO Auto does not use it) |
| ▶ Function = ISO (arrow pad) | Custom Menu B → Button Function → ▶ Function → DOWN ×2 (ISO), OK; in live view RIGHT | `arrow-pad-iso.png` | good: the same strip, LOW selectable |
| Bracketing → ISO BKT | Shooting Menu 2 → Bracketing → DOWN ×3, RIGHT, DOWN, OK with LOW selected | `iso-bkt.png` | good: Off, 3f 0.3EV, 0.7EV, 1.0EV, sets; the frames themselves: **U** (camera) |
| Playback information | the test RAW with its EXIF ISO set to 100 (scratch copy, exiftool), PLAY, INFO | `playback-info-iso-100.png` | **defect, needs code**: shows "ISO 100". The E-PL6's viewers give a third display state for a number below 200 (0x7ED9E58C, 0x7ED0CA51; what it draws: **I** "LOW"); the E-PM2's 0x7ED9DF71 and 0x7ED0C58C have no such test. Also **U**: the ISO number this body writes into a LOW photo |
| Touch control | – | – | not tested: the emulator has no touch panel |

### 8.3 State proofs (emulator, **V**)

| Proof | Result | File |
|---|---|---|
| Myset | LOW saved in Myset1 (Reset/Myset → Myset1 → Set); ISO changed to 200; Myset1 → OK → Yes; after a restart live view shows ISO LOW | `myset-save-load.png`, `myset-after-load.png` |
| Reset, Basic | from LOW: Reset → OK → Yes; after a restart P shows ISO-A (Auto) | `reset-basic-full.png` (screens 1 to 3) |
| Reset, Full | the same with Full: mode iAUTO, ISO Auto | the same file (screens 4 to 7) |
| Power cycle | every restart above starts from the saved state: LOW is kept | `power-cycle.png` |
| Movie mode, P | with LOW selected for stills: live view shows ISO AUTO | `movie-p.png` |
| Movie mode, M | the ISO strip shows AUTO and LOW grey, the cursor is on 200, LEFT from 200 wraps to 3200; live view shows ISO 200. Back in P the still ISO is LOW again | `movie-m-iso.png`, `p-after-movie.png` |
| ISO Auto, very bright scene | the still exposure routine in the function harness, `experiments/2026-11-17-auto-iso-min-shutter/scripts/expcal.py --patch data/specs/lss-core.json data/specs/iso-low.json --row mode=3 focal=34 bv=N sv_set=0`: Sv 0x0600 (ISO 200) at BV 5, 10, 12, 14, 16 and 20; at BV 16 and 20 the shutter and aperture are at their ends and the routine reports over-exposure, the ISO stays 200 | – |
| Manual LOW in the same harness | `sv_set=0x500`: Sv 0x0500 and one stop more exposure (BV 5: 1/101 f/3.2 against 1/143 f/3.8); without `iso-low.json` the same input gives Sv 0x0600 | – |

**Movies: how the E-PL6 refuses LOW.** It needs no edit of its own. The movie M range of ISO 200 to 3200 is stock code
in both bodies: the strip greys what is outside it (emulator, above), and the exposure module clamps to
0x0600…0x0A00 in 0x7E694780 (second value) and 0x7E69614C; both functions are byte-equal in the E-PL6 (0x7E694F6F,
0x7E69692E) (**V** bytes; that these two are the movie path: **I**). What a movie recorded in M after LOW looks like:
**U** (camera, one clip).

### 8.4 RAW Data Edit

The function is 0x7E71053B (E-PL6 0x7E710D93). With the byte at context +16496 = 1 and record type 4099 or 4111 it
takes everything from fields of the RAW being developed (**V** code; that this is RAW Data Edit: **I**):

- frame ISO (record +122) = context +16560; digital gain (record +120) = 256 × 2^(v/256), v = context +16458;
- none of the ISO 200 floors is on this branch: 0x7E7106DC and 0x7E7106E2 are in 0x7E7106B9, which only the capture
  branch calls. So nothing here turns a LOW RAW into ISO 200.
- The E-PL6 adds one term: gain = 256 × 2^(v/256) + (w − 256), w = context +4358 (0x7E5010EA is add, 0x7E5010DE
  subtract). w is the capture's digital gain, written at 0x7E710774 as 256 × 2^(d/256) with d = frame Sv − sensor
  Sv (− f when d ≥ f − 1). For a LOW frame d = 0, so w = 256 and the term is zero. So for a LOW ORF the E-PM2's
  branch gives the E-PL6's gain (**I**: who fills +4358 during RAW Data Edit, 0x7E7091BE or 0x7E717D7F, was not
  read). The term is not about LOW: it is non-zero whenever w ≠ 256. Not ported.
- Both branches end in 0x7E7107C9, which holds the one `iso-low` edit on this path, 0x7E710828: the ISO class at
  context +2436 is 0 when the frame's ISO number equals the base, 1 up to twice the base, 2 above. The base was 200
  and is now 100, as in the E-PL6. So LOW gets class 0, **ISO 200 gets 1 (stock 0) and ISO 250 to 400 get 2
  (stock 1)**, in capture and in RAW Data Edit (**V** code). What reads the class: not found (no code operand
  names +2436 besides two writers): **U**. This is the edit to watch in the camera test at ISO 200 to 400.
- In-camera brightness of a developed LOW ORF: right as far as the code shows (**I**); **U** until the camera test.

Sites compared with the project's hooks on this path: `raw-edit-art-bkt-3` (code 0x7EBB2AC4 +596, data 0x7F00D564
+8, hooks 0x7EDF7DF3, 0x7EDF812C, 0x7E9411AD) and `raw-edit-film-name` (code 0x7EBB2F00 +69, hook 0x7E9420CD)
against all 22 `iso-low` edits (on this path 0x7E7106DC, 0x7E7106E2, 0x7E710828): no byte in common (**V**).

### 8.5 Menu crawl against the pinned build

`emulator/boot/crawl-all.sh p-nocard-full data/builds/snap-focus.json data/builds/iso-low.json`, then
`crawldiff.py`: 3,225 screens of the pinned build; 3,179 equal; 46 differ; 2 only in `iso-low`. (The units `acc` and
`setup` were run a second time for both images, 91 screens, all equal: in the first run a rebuild had removed the
image under them.) All 48 are one list, which the crawl reaches twice because the Custom Menu's rows wrap:

- `custrows05.02` and `custrows15.06`, Custom Menu E → ISO: 23 cursor positions each with LOW in the list, and one
  more position each. Intended.

The crawl never presses OK and does not open the live control or the Firmware screen. Firmware screen by hand:
"EPM2Mod 2026.12.13" (`results/final/firmware-label.png`).

### 8.6 The final build and its checks

`data/builds/iso-low.json`, label **2026.12.13**, sha256
`7b410def550a7d5d6204d99d62160b28a7b25933d438102c50261b48af08f2a6`; with `--disable-ibis`
`86ba9a8a2b919879bf059b862af5e70a548e62eb5d976161eb27f7d6126606c5`. Every screenshot of `results/final/` is of this
image. Exit status 0 for each: `uv run epm2mod make iso-low`, the same with `--disable-ibis`,
`tools/freespace.py check --build` (and with `--no-stabilizer`), `emulator/hookcheck.py` (62 transfers, none new),
`emulator/boot-test`, `emulator/update-path-test` (both also on the no-stabilizer image),
`uv run python -m unittest discover -s cli/tests`, `uv run epm2mod generate --check`, `gen/run.sh --check` (on the
committed tree: "every generated spec is as committed").

### 8.7 Defects and doubts that remain

1. Playback information shows "ISO 100" for a file whose EXIF ISO is 100, where the E-PL6 has an own state
   (needs code in two viewers; not done).
2. The ISO class of 0x7E710828 moves for ISO 200 to 400 (8.4), as in the E-PL6; its reader is **U**.
3. Spot Hilight and Spot Shadow keep the stock terms (7.1); their exposure at LOW is **U**.
4. The E-PL6's extra gain term in RAW Data Edit is not ported (8.4): zero for LOW by the code read (**I**).
5. The ISO number in the EXIF of a LOW photo, and the picture itself: **U** (the emulator takes no picture).
6. Touch control of the ISO: not testable in the emulator.
7. The emulator's Firmware screen reads "Body : 0.0" before the label; the version number comes from a stand-in.

### 8.8 The camera test

Paths to LOW, each run in the emulator on this image:

- Live control: mode P → OK → UP or DOWN until ISO is selected (DOWN ×9 from WB) → RIGHT from AUTO to LOW → OK.
  Live view then shows "ISO LOW".
- Menu: MENU → DOWN ×3 to the Custom Menu tab → RIGHT → DOWN ×4 to E → RIGHT → DOWN ×3 to ISO → RIGHT → DOWN to LOW
  → OK. The row ISO then shows LOW. (The emulator's P state first shows the mode screen: RIGHT, OK.)

What the test must produce (tripod, one scene, RAW + JPEG unless said):

1. A mode, ISO 200 then LOW: the shutter time doubles. From the files: EXIF ISO of the LOW frame; the raw mean of the
   LOW ORF is about twice that of ISO 200; `exiftool -a -G1 -s` of both ORF files, compared.
2. M mode, the same shutter and aperture, ISO 200 and LOW, an evenly lit wall: equal raw means show the same gain.
3. A scene with a lamp or a window at ISO 200 and LOW: where the JPEG and the ORF clip.
4. ISO 200, 250 and 400 on this build and on the pinned build, the same exposure: the maker notes compared, and the
   JPEGs side by side (doubt 2).
5. ISO BKT 3f 1.0EV with ISO 200: the EXIF ISO of the three frames (the low frame can be below 200).
6. One flash photo at LOW. One movie in movie mode M after LOW was set in P: the screen shows ISO 200.
7. RAW Data Edit of the LOW ORF: its JPEG against the camera's JPEG of the same shot.
8. Playback, INFO, of the LOW photo: what stands at ISO. Custom Menu E → ISO and the touch control: LOW shown and set.
9. Spot Hilight and Spot Shadow at LOW and at ISO 200: the exposure against the pinned build at ISO 200.
