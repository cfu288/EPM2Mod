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

## 9. Second candidate `iso-low-2`, 2026-12-07: the Debug Log records what the ISO setting does

**Candidate, not flashed.** Build `data/builds/iso-low-2.json` = `data/builds/iso-low.json` +
`data/specs/iso-low-log.json`, log dictionary `data/logdict/events-b4fbb8bacc5e9fcb.json`, Firmware label
**2026.12.18**. sha256 `66cbd82a2c6bf9e6402cae7898f340f7d07912a3f0c679cf4a7a0a0bad66aad8`; with `--disable-ibis`
(the variant for the owner's bodies) `2ff97f0b0369a0f82ddb3dfae6639018d6cea809e853d22d75d0792a29dcd88e`.
The 22 edits of `iso-low` are unchanged. "Emulator" is the boot lab with the built image (no lens, no sensor, no
picture); "harness" is the function harness, which runs one firmware function with stand-ins. Nothing here was run
on a camera.

The camera run of 2026-12-05 (`docs/camera-log/2026-12-04-iso-low.md`) left the gain question open: nobody had read
the headroom offset f, the sensor gain or the digital gain from a running camera, and the two frames were handheld
under LED light. The owner's rule since 2026-12-06: a feature is handed over with its Debug Log events, and a test
does not depend on notes. This candidate adds the events and one camera sheet whose answers are in the log.

### 9.1 What the owner's files say (2026-12-07, read-only, exiftool 12 and the emulator)

Files: every `.ORF` under the main checkout's `build/fw-test/`: 312 files, 137 different frames by serial number
and time (the folders hold copies), two bodies (serial BG55…, 173 files; BGC5…, 138 files).

| Finding | Evidence | Label |
|---|---|---|
| The maker note `SensorCalibration` is two numbers. The second is 256 in all 309 files at ISO 200 to 3200 (ISO 200: 145 files, 320: 4, 400: 31, 500: 9, 640: 6, 800: 18, 1000: 2, 1250: 3, 1600: 76, 2000: 5, 2500: 4, 3200: 6) and 646 in the 3 files at ISO 100. The first is 3992 to 4094 (8 values) | `exiftool -j -n -a -G1` of all files, grouped by `ExifIFD:ISO` | V |
| The 3 ISO 100 files are one frame: `PC040449.ORF` of the 2026-12-05 run, with the same sha256 in the folders `iso-low`, `myset-button` and `myset-button-3`. So LOW has one camera frame so far | `sha256sum` | V |
| 646 / 256 = 2.52 = 1.34 stop | log2 | V |
| **The "ISO class" of 8.4 is the photo's EXIF `GainControl`** (0 None, 1 Low gain up, 2 High gain up). In the 308 files of the other builds: ISO 200 → 0 (130 files), ISO 250 to 400 → 1 (35), above → 2 (123), with no exception. In the two frames of `iso-low`: LOW → 0, ISO 200 → 1 | the same dump, `ExifIFD:GainControl` against the ISO | V |
| So the edit at 0x7E710828 changes this tag: ISO 200 now records "Low gain up" (stock: None) and ISO 250 to 400 "High gain up" (stock: Low gain up), as the E-PL6 must do. The reader is the EXIF writer: context +2436 lies in a run of 16-bit fields (+2378 to +2438) that segment 1 only writes, among them the ones `rec_art_set_exif_data` 0x7E70DC24 writes; no instruction reads one of them by its offset, so the block goes out through a table (I). No other reader was found in segment 1 (every operand 2300 to 2440 looked at); segments 2 and 3 were not searched | `build/map/functions.txt` | V files; I reader |
| The RAW carries the values of its capture, and RAW Data Edit loads them: the owner's ISO 200 frame `PC040450.ORF` gives sensor gain value 0x04AB, offset 341, tone flag 1; the LOW frame `PC040449.ORF` gives 0x0500, offset 0, tone flag 0; both digital gain 256 | RAW Data Edit of each file in the emulator on this build, events `iso_frame` and `iso_frame_tone` (9.6) | V emulator, from camera files |
| **f = 341 / 256 = 1.33 stop on body BGC5…**: 0x0600 − 0x04AB = 341, and 256 × log2(646 / 256) = 342. The test RAW `emulator/testraw/PB130001.ORF` (ISO 200) gives the same 341 | the row above | V for the files; that 0x7E550957 gives 341 on the camera: I (the log's `record.headroom` says) |

What follows for LOW (I, the camera sheet settles it): ISO 200 asks the sensor for the gain of "ISO value" 0x04AB,
which is below the first row of the gain table (0x0500), and 0x7E695262 clamps to that row. LOW asks for 0x0500, the
same row. ISO 250 asks for 0x0655 − 341 = 0x0500, again the same row. The digital gain is 1.0 for all three. If that
is what the camera does, a LOW RAW differs from an ISO 200 RAW by the exposure alone (one stop in A, nothing in M at
the same shutter speed and aperture), and the 1.42 stop of 2026-12-05 was one stop plus the flicker of the lamps at
1/100 s. The M pairs of the sheet answer this at 1/4 s.

### 9.2 The events

Ids 3072 to 3076, level info, written only with Debug Log On. The field names are the keys of `args` in
`uv run epm2mod log FILE --json`. ISO values are the firmware's, in 1/256 EV: 0 = Auto, 0x0500 = LOW,
0x0600 = 200, 0x0700 = 400. Tv and Av are in 1/256 EV (tv 0x0600 = 1/64 s, av 0x0400 = f/4).

| Event | `args` | When |
|---|---|---|
| `iso_exposure` | `exposure.tv`, `exposure.av`; `iso.used` (the ISO the program gives), `iso.setting` (0 = Auto: then ISO Auto chose `used`) | The still exposure routine `exp_cal_still` 0x7E693D00 is done (its last call, 0x7E693E2E). At most three are logged after a start, a frame or an ISO change |
| `iso_exposure_gain` | `gain.sensor_iso` (the ISO after the headroom offset: `used` − f for ISO 200 and up), `gain.value` (the sensor gain value 0x7E695262 gives for it); `state.program` (3 P, 4 A, 5 S, 6 M, 76 movie P), `state.offset_applied`, `state.over_exp` (2 = the light is over the range of shutter speed and aperture), `state.bv` | Directly after `iso_exposure` |
| `iso_frame` | `iso.frame` (the frame's ISO), `iso.sensor` (the sensor gain as an ISO value); `gain.digital` (256 = 1.0), `gain.offset` (the offset taken off before the digital gain) | Still recording 0x7E7107C9 stores the frame's ISO class (0x7E71084C): a captured frame, or a RAW that RAW Data Edit develops |
| `iso_frame_tone` | `record.type` (4099 = RAW Data Edit preview, 4111 = its saved JPEG), `record.headroom` (f of this body now, from 0x7E550957); `flags.gain_control` (the class), `flags.tone` (the tone flag of 0x7E7106B9), `flags.from_raw` | Directly after `iso_frame` |
| `iso_set` | `change.old`, `change.new`; `caller` | The active ISO setting gets another value (the body of Set_CameraInfo 0x7E67F899, the branch of setting 6) |

What was asked, and where it is:

| Asked | Where | Label |
|---|---|---|
| At each still exposure: the stored ISO setting and whether ISO Auto chose it | `iso_exposure`: `iso.setting`, `iso.used` | V emulator, harness |
| The Sv the program used; f applied or not | `iso.used`; `gain.sensor_iso`, `state.offset_applied`; at the frame `gain.offset` and `record.headroom` | V emulator, harness |
| The sensor gain code or row (0x7E695262: verified, table tag 0x193A, row (3 × (ISO value − 0x0500)) / 256, plus tag 0x1A4A) | `gain.value`; the row follows from `gain.sensor_iso`. At the frame `iso.sensor` is context +16556, which 0x7E7106B9 subtracts from the frame's ISO | V code; the lab's table is all zero, so `gain.value` is 0 there |
| The digital gain and the tone flag (0x7E7106B9: verified; the gain is 256 × 2^(d/256) with d = frame ISO − sensor value − f, the flag is 1 from ISO 0x05FF up) | `gain.digital` (frame record +120), `flags.tone` (context +4484), `gain.offset` (context +4486 = frame ISO − sensor value − d) | V harness |
| Tv, Av, the shooting mode | `exposure.tv`, `exposure.av`, `state.program` | V emulator, harness |
| The ISO class, and one value that depends on it | `flags.gain_control`; the value is the photo's EXIF GainControl (9.1), which `scripts/analyse_iso_frames.py` prints beside it | V |
| An ISO change: old, new, which screen | `iso_set`. The caller does not name the screen: the live control, the Super Control Panel and the menu list all write through the mode controller (caller 0x7E6FEA4B); a Myset recall, Reset and a change to or from movie mode load a set of settings (caller 0x7E68010D). The screen is the `gui_state` record before it: `ShootingMenu: live control (OK)` (the live control and the Super Control Panel have this one state) or `ShootingMenu: menu`. `scripts/read_iso_log.py` prints both | V emulator |
| ISO Auto held at 200 | No clamp runs: the program records end at 200 (2.4). The record shows it: `iso.setting` 0, `iso.used` 0x0600 and `state.over_exp` 2 | V harness |
| Movie mode with LOW selected | Movie mode has its own ISO setting: at the change `iso_set` LOW → Auto (a set of settings loaded), then `iso_exposure` with `state.program` 76 and `iso.setting` 0. Not logged: the exposure of the live view picture and of the movie frames, 0x7E69614C with its clamp to ISO 200–3200 (9.7) | V emulator; the frames: U |
| RAW Data Edit of a LOW file | `iso_frame` and `iso_frame_tone` with `flags.from_raw` 1: the frame ISO, the sensor value, the digital gain, the offset, the tone flag and the class the development works with | V emulator with the owner's LOW frame |

Limits. The three calculations logged after a frame are the next three, not the ones of the next photo, when the
camera recalculates while the light changes (how often it does: U; the lab runs the routine five times at a start
and once per changed setting). `iso_set` does not see a write of the menu value alone (SetUser), and a write of the
same value leaves no record. With Debug Log Off nothing is written; the routine of `iso_set` still reads the
setting once per ISO write.

### 9.3 Reading a log, and the frames

```sh
uv run epm2mod log /path/to/EPM2LOG.BIN --json > /path/to/log.json
uv run python experiments/2026-12-04-iso-low/scripts/read_iso_log.py /path/to/log.json
uv run --group research python experiments/2026-12-04-iso-low/scripts/analyse_iso_frames.py /path/to/photos /path/to/log.json
```

`read_iso_log.py` prints one line per start, ISO change, exposure calculation and frame: the ISO as the camera
shows it (AUTO, LOW, 200 …), the shutter speed and the aperture as 1/3 EV names, the offset in stops, the row of
the gain table, the class. `--session N` takes one session; `--selftest` checks the conversions.

`analyse_iso_frames.py` needs exiftool and rawpy. For each ORF of the folder it prints the EXIF ISO, shutter speed,
aperture, GainControl, SensorCalibration, the mean of the green RAW values above black and the clipped fraction,
and under it the log's frame. It matches files and log frames by order (files by EXIF time; the shift with the most
equal ISO values) and says how many agree. For each two photos in a row with different ISO it prints the RAW ratio
in stops, the exposure difference, and the rest, beside the log's offset and gain row. It was run on the two frames
of 2026-12-05 with a log made in the harness (9.6); the first real log comes from the sheet.

### 9.4 Where the code went, and what it replaced

Segment 1's proven free space is 95 B here (`tools/freespace.py area 0x7E69E9EA`: 0x7E69ED17–1B, 0x7E69ED32–8A,
0x7E69EEAE), and the 89 B run is the one `exp/myset-button-4` fills with `set_write`. The hooks are in segment 1,
so their code must be in segment 1 or the kernel range (`docs/dev/load-order.md`). The code went where the Myset
notes put theirs: into stock debug code that a camera does not run.

| Bytes | Was | Why it is dead | Now |
|---|---|---|---|
| 0x7E69E86F–0x7E69E929 (187 B) | The exposure module's debug capture: `exp_cal_still` calls it at 0x7E693E2E after every calculation; it tests RAM byte 0x605A7374 and returns | The byte is set only by the debug shell's `exp still on` (0x7E69E772). On a camera the function's first three instructions run at every calculation, so the address is loaded and runs code (V: `lss-core`'s notes, section 2; that the shell is never used on a camera: I) | ISOEXP, EXPREC, ISOSET, 186 B. The entry keeps its address and its frame (`ret [a2],8`) |
| 0x7E69E96F–0x7E69E9E9 (123 B) | The capture's still printer | Its one caller is 0x7E69E922, inside the capture (V: both listings of `build/map/` searched for a branch, call or word into the two ranges; the one other hit is the dispatcher call below) | ISOFRM, 113 B |
| 0x7E69ED17–0x7E69ED1B (5 B) | Free bytes of the reclaimed printers, between two pieces of `snap-focus` | ledger row 0x7E69E9EA, verdict USABLE-CODE | LP: `jmp log_put`, so that each record costs a 5-byte call |

Not used: the 69 B of the printers' dispatcher 0x7E69E92A–0x7E69E96E between the two. It is a ledger row with the
verdict NEEDS-DECISION (the tool counts the stock call at 0x7E69E858, which `lss-core` replaces with nops), and
`freespace.py check` refuses new bytes there. It stays stock. 1 B and 10 B are left in the two functions.

Call sites, in place:

| Site | Was | Now |
|---|---|---|
| 0x7E693E2E, `exp_cal_still` | `call 0x7E69E86F,[a2],8` | unchanged: the target is ISOEXP |
| 0x7E71084C, still recording 0x7E7107C9 (9 B) | `movhu d0,(2436,a2); mov 16580,a0; add a2,a0` | `call ISOFRM; nop; nop`: the same three instructions around two records |
| 0x7E67F8A7, the body of Set_CameraInfo (7 B) | `call 0x7E6A9359`, which is `exth d0; retf` | `call ISOSET`. Only setting 6 reaches this branch, so no other setting pays for it |
| 0x7EBF2D0A and 0x7EBF2D13 (4 B each) | the build id of the pinned dictionary in the flush task | the build id b4fbb8bacc5e9fcb |

RAM: one byte, PST+122 of the log's state block (0x7E4FD0BA, cleared at every start): the count of calculations
logged. No instruction of the base build names it (the generator checks both aliases).

**Clear of `exp/myset-button-4`.** Every block-0 edit of that branch's specs that this branch does not have
(`myset-button-2`, `myset-coverage`, `myset-log`: 211 edits) was compared with the 7 edits of `iso-low-log`. The
only bytes in common are the 8 bytes of the build id, which a joint build writes once, with a joint dictionary.
Its segment-1 bytes are 0x7E69ED32–0x7E69ED89 and the hooks 0x7E67FC78 (6 B) and 0x7E67F88E (8 B); mine are in the
table above. Its RAM is PST+120 and +121. Both hook the settings setters: its hook 0x7E67F88E jumps to its own copy
of `call 0x7E67F899`, and mine is inside 0x7E67F899, so the two work together (I: not built together).

### 9.5 Capacity

- One ring of 512 records per CPU. It goes to the card when the GUI enters the menu, the live control or the Super
  Control Panel, playback, or power off (emulator: `flush` records started by `ShootingMenu: MENU opens`,
  `ShootingMenu: live control (OK)`, `Play` and `Misc: power off starts`). A photo does not write it: in the
  owner's log `build/fw-test/snap-focus/EPM2LOG.BIN` 12 of 47 captures have a flush within 6 s, each from a key.
- The same log has a median of 17 records between two captures of a session (`shoot_cbs`, `gui_state`,
  `film_stage`).
- New records: 2 per frame that still recording handles (4 per photo if it handles the RAW and the JPEG of one
  photo separately: U), at most 6 for the three calculations after it, and 1 + at most 6 per ISO change.
- **Limit: 12 photos between two flushes**, each with an ISO change before it (512 / (17 + 4 + 6 + 7) = 15). An ISO
  change through the live control, the Super Control Panel or the menu is itself a flush, so the sheet never has
  more than four photos between two flushes.
- The exposure routine cannot flood the ring: three calculations are logged, then none until the next frame or ISO
  change.
- The file stops at 4 MiB. The sheet's first card trip deletes the old file; one run of the sheet adds about
  20 KiB (I).

### 9.6 Emulator and harness results on the built image

All on sha256 `66cbd82a…`. Files are in `results/log/`.

| Run | Result | File |
|---|---|---|
| `scripts/isoharness.py OUT.BIN --base` (harness): `exp_cal_still` and still recording 0x7E71053B on block 0 of this build and of `iso-low`, 19 cases, with f = 341 as a stand-in and the gain table 0 | Every result of the 19 cases is the same on both builds (shutter speed, aperture, ISO, the ISO after the offset, the frame's ISO, digital gain, class, tone flag, level). 38 records, decoded below | `harness-timeline.txt`, `harness-EPM2LOG.BIN` |
| A, the same light (BV 3), ISO 200 against LOW | 1/125 s against 1/60 s at f/2: one stop more exposure. ISO 200: offset 1.33 stop taken off, sensor value 0x04AB. LOW: no offset, 0x0500. Both row 0 | the same |
| M, 1/8 s f/2, ISO 200 against LOW | the same shutter speed and aperture; ISO 200 has `over_exp` 0 and the routine's `over` 1 (not logged), LOW neither | the same |
| P, ISO 250 and 400 | sensor values 0x0500 (row 0) and 0x05AB (row 2 + 1/256) | the same |
| P, ISO Auto, BV 3, 5, 10, 14, 16, 20 | ISO 200 in every case; at BV 16 and 20 the routine is at 1/4000 s f/22 with `over_exp` 2, and the reader prints "ISO Auto is at its lowest, 200" | the same |
| Frames: ISO 200, LOW, 250, 400, 800 captured; LOW and 200 from a RAW | class 1, 0, 2, 2, 2; tone flag 1, 0, 1, 1, 1; digital gain 1.00; offset 1.33 stop for ISO 200 and up, 0 for LOW. For the two RAW cases the harness's context is empty apart from the ISO, so tone and offset read 0 | the same |
| `scripts/proof.sh` (emulator, Debug Log On, a card): the session below | The decoded log tells the session without a note: 3 sessions, no gap | `proof-timeline.txt`, `proof-EPM2LOG.BIN`, `proof-screens-1.png`, `proof-screens-2.png` |
| Session 1, live control: Auto → LOW → 200 | `iso_set` AUTO → LOW and LOW → 200, each "one setting written", screen `ShootingMenu: live control (OK)`; after each, one calculation: LOW 1/8 s, no offset; 200 1/15 s, offset 0.66 stop (the lab's f is 170) | the same |
| Custom Menu E → ISO → LOW | `iso_set` 200 → LOW, screen `ShootingMenu: menu` | the same |
| Super Control Panel: LOW → 200 → 250 | two `iso_set` (each step of the strip writes), screen `ShootingMenu: live control (OK)` | the same |
| Reset/Myset → Myset1 → Set (ISO 250); Custom Menu E → Auto; Myset1 → Yes | `iso_set` 250 → AUTO (one setting written), then AUTO → 250 "a set of settings loaded" | the same |
| Reset/Myset → Reset → Yes | `iso_set` 250 → AUTO, a set of settings loaded | the same |
| Session 2 (a power cycle): Custom Menu E → LOW; top menu → movie; back to P | `iso_set` AUTO → LOW; at the change to movie LOW → AUTO (a set loaded) and calculations with program 76 "movie P", setting AUTO; back in P AUTO → LOW (a set loaded) | the same |
| Session 3: RAW Data Edit of `emulator/testraw/PB130001.ORF` (ISO 200), Current, Yes (`scripts/rawedit.mjs`, the stand-ins of `emulator/artbkt-test`) | still recording runs twice; two frames "RAW Data Edit, preview" and "saved JPEG": ISO 200, sensor value 0x04AB, offset 1.33 stop, digital gain 1.00, tone flag 1, class 1; the lab's headroom 0.66 stop; a JPEG is on the card | the same |
| RAW Data Edit of the owner's two frames of 2026-12-05 (local files, not in the repository) | LOW frame: ISO LOW, sensor value 0x0500, offset 0, digital gain 1.00, tone flag 0, class 0. ISO 200 frame: 0x04AB, offset 1.33 stop, tone flag 1, class 1 | 9.1 |
| Every screenshot of sessions 1 and 2 against the same keys on `build/iso-low.BIN` | 35 screens of the four runs of `proof.sh` on each build: every one is equal byte for byte (the Firmware screen is not among them) | none kept |
| `scripts/analyse_iso_frames.py` on the two frames of 2026-12-05 with the harness log | Green mean above black 566.7 (LOW) and 211.1 (ISO 200), the camera log's numbers; no clipped value; from the LOW frame to the ISO 200 frame: RAW −1.42 stop, exposure −1.00 stop, rest −0.42 stop. The harness log is not of these photos, and the script says so: the ISO agrees for 1 of the 2 files | none kept |
| The sheet's paths: top menu to A and M, the live control's items, RAW Data Edit's screens | as the sheet says. The lab has no lens: the aperture shows `-.-`, and the shutter speed in M did not move with the arrow pad | `sheet-dry-run.png`, `sheet-raw-data-edit.png` |
| Menu crawl `p-nocard-full`, `iso-low` against this build (`crawldiff.py`) | exit 0: 3,227 screens of each build, none differs. The crawl does not open the Firmware screen, the one screen that differs (`firmware-label.png`: EPM2Mod 2026.12.18) | none kept |

What the lab cannot run: a capture (no sensor: `still recording` runs only for RAW Data Edit there, and in the
harness with a made-up context), a movie recording, the live view exposure, a lens, the real gain table and f.

### 9.7 Left out, and what each needs

- **The live view and movie exposure's ISO** (0x7E69614C, where the clamp to ISO 200–3200 is). A routine for it was
  written (64 B, one record when the setting or the ISO used for it changes) and taken out: with the dispatcher's
  69 B refused (9.4) the two dead functions hold 310 B and the four other routines need 299. It needs 64 B more of
  segment-1 space: a decision on the ledger row 0x7E69E92A, or the 89 B run if `set_write` of the Myset branch moves.
  The function does not run in the lab (0 calls in P and in movie mode), so a hook there would go to the camera
  without an emulator run; only the harness could check it.
- **Playback information "LOW"** (L2). Not done: the camera still shows "ISO 100" for a LOW photo (emulator, with
  the owner's LOW frame, as in `results/final/playback-info-iso-100.png`). It needs new code in the two viewers
  0x7ED9DF71 and 0x7ED0C58C (the E-PL6's test `cmp 200` and a third state), which means code space in segment 2 or
  3 that `exp/myset-button-4` does not use (its notes: 184 B of the proven area left, longest run 10 B), and a look at
  what the E-PM2's screen data draw for state 3 (U: the E-PL6's item was not compared).
- **`iso_frame`'s shutter speed and aperture.** A third record read RAM 0x60515DB0, which section 2 of the Lowest
  S/S notes calls the copy of the result. It is not: in the lab it holds other values (0x00ED, 0x0109 …) than the
  routine's result. The record was removed. The EXIF of each photo has the two values, and
  `analyse_iso_frames.py` puts them beside the log's frame.

### 9.8 Checks (2026-12-07)

| Check | Exit |
|---|---|
| `uv run epm2mod make iso-low-2` | 0 |
| `uv run epm2mod make iso-low-2 --disable-ibis` | 0 |
| `uv run python tools/freespace.py check --build data/builds/iso-low-2.json` (and `--no-stabilizer`) | 0, 0 |
| `uv run python emulator/hookcheck.py data/builds/iso-low-2.json` | 0 (62 transfers, none new) |
| `emulator/boot-test data/builds/iso-low-2.json` | 0 |
| `emulator/boot-test build/iso-low-2-no-stabilizer.BIN --declared FILE` (FILE = the build description's `boot_differs`) | 0 (4 declared lines) |
| `emulator/update-path-test` on both images | 0, 0 |
| `uv run python -m unittest discover -s cli/tests` (354 tests, with `test_log_reads_the_records_of_the_iso_log`) | 0 |
| `uv run epm2mod generate --check` | 0 |
| `gen/run.sh --check` | 0 |
| `scripts/read_iso_log.py --selftest`, `scripts/analyse_iso_frames.py --selftest` | 0, 0 |
| Menu crawl `p-nocard-full`, `iso-low` against this build (`crawldiff.py`) | 0: 3,227 screens, none differs |
| `scripts/isoharness.py OUT.BIN --base` | 0: 19 cases, none differs |

The first build of this pass failed `hookcheck.py`: a call written with an `.equ` address was assembled as a call
to 0xFCAF65ED. The check found it before any run. Calls to firmware addresses are written as numbers now, which the
generator turns into linker symbols.

### 9.9 Known defects and doubts

1. Playback information shows "ISO 100" for a LOW photo (9.7). Not fixed.
2. The exposure of the live view picture and of movie frames is not logged (9.7).
3. `iso_frame` has never run for a capture: the lab takes no picture. It ran for RAW Data Edit in the lab and for
   made-up captures in the harness. If still recording does not pass 0x7E71084C at a capture on the camera, the log
   has `iso_exposure` and `iso_set` only, and the gain question stays with the RAW files.
4. Whether still recording handles one photo once or once per file (RAW and JPEG) is U; the reader of the frames
   counts two equal frames within 1.5 s as one photo.
5. How often the camera runs `exp_cal_still` in live view is U. If it runs with every change of the light, the
   three logged calculations are not the photo's; the photo's shutter speed and aperture then come from its EXIF.
6. `gain.value` is 0 in every lab and harness record: the lab's gain table is empty. Its camera values are U.
7. `record.headroom` is 170 in the lab (its stand-in calibration) and 341 in the owner's RAW files.
8. The debug capture is gone: `exp still on` in the debug shell would now do nothing, and `exp still info` would
   print through code that is no longer there (the dispatcher still calls the printers' area, as since `lss-core`).
   Whether anything on a camera can reach that shell: U.
9. ISOSET reads two words of the caller's stack frames ((32,sp) and (44,sp)) to find the caller. The frames are
   the ones of Set_CameraInfo and its body in this build; the lab's callers fit (0x7E6FEA4B, 0x7E68010D).
10. The routines add about 40 B of stack in the exposure task and the recording task, and ISOFRM calls the
    float routine behind 0x7E550957 one level deeper than stock does for a RAW Data Edit frame. No fault in the
    lab; the tasks' stack room was not measured.
11. With Debug Log Off the three hooks still run a few instructions each, and ISOSET one settings read per ISO
    write. An empty settings store (first start) was not tested with the log on.
12. The emulator showed a "Card Error" screen twice in earlier runs of the proof session, at a return to live view.
    The final run shows it once, after the return from movie mode to P (`proof-screens-2.png`, the last screen), and
    `build/iso-low.BIN` shows the same screen at the same step: it is not this build's. On a camera: U.
13. The build description has `first_code`: the bytes of the debug capture have not held the mod's code on a
    camera before. The 5 bytes at 0x7E69ED17 are in the area where `lss-core` runs.
14. The sheet does not say how to set the aperture and the shutter speed: the lab has no lens, and the manual PDF
    (`.local/references/manual_epm2_ENU.pdf` in the main checkout) could not be read on this host (no PDF tool).
15. EXIF GainControl is "Low gain up" at ISO 200 and "High gain up" at ISO 250 to 400 on this build, as on
    `iso-low` (9.1). A raw converter that reads the tag: U.
16. Every defect and doubt of 8.7 stands, except number 2, whose reader is found (9.1).
17. The commit hooks print style warnings for the comments of the scripts.

### 9.10 Camera test sheet

Build `iso-low-2`, the Disable IBIS variant `build/iso-low-2-no-stabilizer.BIN`, sha256
`2ff97f0b0369a0f82ddb3dfae6639018d6cea809e853d22d75d0792a29dcd88e` (standard build: `66cbd82a…aad8`). A card, a
lens whose aperture the camera sets, a table, a room lit by LED lamps, about 20 minutes.

The lamps flicker. A photo at 1/10 s or slower holds many flicker cycles, so its brightness can be compared; a
faster one cannot. **Steps 2, 3 and 4 are taken with the camera resting on the table** (it stands or lies there and
is not held; press the shutter button gently), and their shutter speed number is 10 or lower. Sharpness does not
matter anywhere. Nothing is written down: the log and the files hold every value.

Keys: ▲ ▼ ◀ ▶ are the arrow pad, OK its center button. "To live view": press **MENU** until the monitor shows the
live picture. "**Set ISO to X**": **OK**, ▲ or ▼ until the ISO item is selected (its strip reads AUTO LOW 200 250 …),
◀ or ▶ to X, **OK**. If the Super Control Panel opens instead: arrows to the ISO cell, **OK**, then the same strip.

Before the flash, card in the computer (the first line empties the photo folder and removes the old log):

```sh
rm -f /Volumes/Untitled/DCIM/100OLYMP/* /Volumes/Untitled/EPM2LOG.BIN
epm2flash iso-low-2-no-stabilizer 2ff97f0b0369a0f82ddb3dfae6639018d6cea809e853d22d75d0792a29dcd88e
```

| # | Do | Expected | Another result means |
|---|---|---|---|
| 1 | **MENU**, ▶ (SETUP), **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Debug Log**, ▶, ▲ or ▼ to **On**, **OK**. To live view. Then **MENU**, ▶, **OK**, ▼ to the wrench tab (**Setup Menu**), ▶, ▼ to **Firmware**, **OK**. To live view. Then **OK**, ▲ or ▼ to the image quality item (its strip reads RAW LF LN …), ◀ or ▶ to an entry with **+RAW**, **OK** | Debug Log shows **On**. Firmware reads **Body : 1.6  EPM2Mod 2026.12.18** | Another date: the flash did not take. Stop |
| 2 | **Resting**, aimed at a wall or floor with no lamp and no window in the picture. **MENU**, ▲ or ▼ until the text reads **Set the Aperture Manually** (mode A), **OK**. Set the aperture to **F8**. Set ISO to **200**: photo. Set ISO to **LOW**: photo | In the strip **LOW** stands between AUTO and 200, and its text reads **Extension**. Live view shows **ISO LOW**. The shutter speed number is 10 or lower with 200, and about half of that with LOW | No LOW: stop. A number above 10 with ISO 200: too bright for the comparison. Raise the F number or aim at a darker place, and take both photos again |
| 3 | **Resting**, the same picture. **MENU**, ▼ until the text reads **Set the Aperture and Shutter Speed Manually** (mode M), **OK**. Set the shutter speed to **4** (1/4 s) and the aperture to **F8**, and leave them. Set ISO to **LOW**: photo. **200**: photo. **250**: photo. **400**: photo | Four photos. On the monitor the one at LOW is the darkest and the one at 400 the brightest | The photo at 400 is white all over: set the shutter speed to **8** and take the four again |
| 4 | **Resting**. **MENU**, ▲ until the text reads **Set the Aperture Manually**, **OK**. Turn the camera so that a lamp that is on fills about a quarter of the picture. Set the highest F number (F22). Set ISO to **200**: photo. Set ISO to **LOW**: photo | The shutter speed number is 10 or lower for both | Above 10: move back so that the lamp is smaller, and take both again |
| 5 | Press the playback button: the LOW photo of step 4 shows. **OK**, ▲ or ▼ to **RAW Data Edit**, **OK**, **Current**, **OK**, **Yes**, **OK**. Wait for the question **Reset / No**, ▼ to **No**, **OK**. Press **INFO** until the photo's data show. Then press the shutter button halfway | The camera works for some seconds and then asks Reset / No. The data read **ISO 100** (the known defect: the E-PL6 shows LOW here) | An error message in place of the question: the development failed. Go on: the log has what it took from the RAW |
| 6 | **MENU**, ▶ (SETUP), **OK**, ▼ to the gears tab, ▶, ▼ to **E. Exp/ISO**, ▶, ▼ to **ISO**, ▶. Look at the list. ▲ or ▼ to **Auto**, **OK**. To live view | The list reads Auto, LOW, 200, 250 … and opens with **LOW** selected. After OK the row ISO shows **Auto** | A row without text, or the list opens on Auto: the menu defect of section 5.1 is back |
| 7 | In the hand. Set the lowest F number. Hold the camera a hand's width from the lamp so that the lamp fills the picture. Photo | Live view shows **ISO-A** with **200** under it | A number below 200, or LOW: ISO Auto uses LOW, which this build must not do |
| 8 | Set ISO to **LOW**. **MENU**, ◀ until the text reads **Start Movie Rec** (movie mode), **OK**. Press the red record button, count to five, press it again. **MENU**, ▶ until the text reads **Set the Aperture Manually**, **OK** | In movie mode live view shows **ISO AUTO**. Back in A it shows **ISO LOW** | ISO LOW in movie mode: note that it was so; the movie file and the log show what it used |
| 9 | **ON/OFF**, wait five seconds, **ON/OFF**. Photo, in the hand. Then **MENU**, and to live view | After the start live view shows **ISO LOW** | Another ISO: the setting was not kept |
| 10 | **ON/OFF**. Card into the computer, then the two lines below | | |

```sh
scp /Volumes/Untitled/EPM2LOG.BIN /Volumes/Untitled/DCIM/100OLYMP/* USER@HOST:/path/to/epm2-tools/build/fw-test/iso-low-2/
diskutil eject /Volumes/Untitled
```

Go back: `epm2flash snap-focus-no-stabilizer 8815ec188343e6f8de99e13e2fc810b22c8890eb755d4e7db4389763e9b820c6` (the
pinned build), or the first candidate: `epm2flash iso-low-no-stabilizer
86ba9a8a2b919879bf059b862af5e70a548e62eb5d976161eb27f7d6126606c5`.

What the run gives: 10 RAW files with their JPEGs (2 in A, 4 in M, 2 with the lamp, 1 with ISO Auto, 1 after the
start), one developed JPEG, one movie, and the log. Then, on the host:

```sh
uv run epm2mod log build/fw-test/iso-low-2/EPM2LOG.BIN --json > build/fw-test/iso-low-2/log.json
uv run python experiments/2026-12-04-iso-low/scripts/read_iso_log.py build/fw-test/iso-low-2/log.json
uv run --group research python experiments/2026-12-04-iso-low/scripts/analyse_iso_frames.py build/fw-test/iso-low-2 build/fw-test/iso-low-2/log.json
```

| Question | Answered by |
|---|---|
| Is LOW the same sensor gain as ISO 200, with one stop more exposure? | Step 3: the RAW of LOW against 200 at the same shutter speed and aperture ("rest"), and the log's `iso.sensor`, `gain.value`, `gain.digital` of the two frames. Step 2: the same with the camera's own exposure |
| What is f on this body? | `record.headroom` and `gain.offset` of any frame at ISO 200 or more (the RAW files say 341) |
| What do ISO 250 and 400 do (the class change)? | Step 3: their frames' class, tone flag and gain; the files' GainControl |
| Where do the highlights clip at LOW? | Step 4: the clipped fraction of the two RAW files and their JPEGs |
| Does Custom Menu E's list work on the camera? | Step 6: the screen, and `iso_set` LOW → AUTO with the screen `ShootingMenu: menu` |
| Does ISO Auto stay at 200? | Step 7: `iso_exposure` with setting AUTO, and the frame's ISO |
| What does RAW Data Edit take from a LOW RAW? | Step 5: the two frames "RAW Data Edit" in the log; the developed JPEG against the camera's JPEG of the same photo |
| What does movie mode do with LOW selected? | Step 8: `iso_set` at the two mode changes, `iso_exposure` with program "movie P"; the movie file |
| Is LOW kept over a power cycle? | Step 9: the screen, the start's `iso_exposure` records, the frame |

Paths are from emulator runs on this image: the Debug Log and Firmware rows, the top menu's texts for A, M and movie
mode, the ISO strip, Custom Menu E's list, RAW Data Edit's screens and the question after it
(`results/log/sheet-dry-run.png`, `sheet-raw-data-edit.png`, `proof-screens-1.png`, `proof-screens-2.png`; the
Firmware screen is `results/log/firmware-label.png`, where the lab shows Body : 0.0). The lab's top menu draws
only the text of the selected mode, not its icons. Not from the emulator: setting the aperture and the shutter speed
(defect 14), the record button, the playback button, and what the photos look like. The RAW Data Edit menu is named
by its row because a photo with a JPEG has more rows than the lab's RAW.

## 10. Third candidate `iso-low-3`, 2026-12-07: LOW with ISO 200's sensor gain

**Candidate, not flashed.** The camera run of `iso-low-2` (`docs/camera-log/2026-12-04-iso-low.md`, last row) showed
that LOW is one stop more light and 0.33 stop more sensor gain than ISO 200. The owner's decision: keep the E-PL6's
design and adapt it. This section says where the 0.33 stop comes from, what the build changes, and how it was
checked. Labels as before: **V**, **I**, **U**.

### 10.1 Why LOW had more sensor gain than ISO 200 (T1)

**The headroom offset f is a constant of the firmware, 341, and not a value of one body.**

| Finding | Evidence | Label |
|---|---|---|
| f = 256 × log2(p0 / p1), at most 512. p0 and p1 are where two tone curves reach the value 472 | 0x7E550D48 (float log, × 256/ln 2 = the constant 0x43B8AA3B, limit 512); p = 0x7E576180 → 0x7E5760BC, a cache at RAM 0xA0750740 that 0x7E576079 fills with 0x7E575F92: the first index, in 1/16 steps and interpolated, where a 256-entry curve reaches 472 | V code |
| The curves are firmware data. The pointer table is RAM 0x602AC300 in the `.data` image (flash 0x7E8DC7C0), and nothing in the listing writes it. Set 0: 0x7E74E7BC, 0x7E7577BC, 0x7E7547BC, 0x7E7517BC; set 1: each + 0x200. f uses the first of each set | stock block 0 | V bytes; that nothing changes the table at run time: I |
| p0 = 646 and p1 = 256 (my copy of 0x7E575F92 on the flash curves), so f = 256 × log2(646 / 256) = 341.9, cut to 341 | computed; the camera log's `record.headroom` 341 | V |
| **SensorCalibration's second number is p of the frame's curve set**: 0x7E562715 writes context +4490 = p1 when bit 1 of its stage flags is set, else p0 (0x7E562772–0x7E562783). The files: 646 at LOW, 256 at every other ISO | code; 9.1 | V |
| Both of the owner's bodies have f = 341. The maker note `Olympus_FocusInfo_0x0201` is three numbers: the sensor ISO value, that value plus the body's gain correction, and the second plus the offset. ISO 200: `1195 1180 1521` on BG55… and `1195 1197 1538` on BGC5… (1521 − 1180 = 1538 − 1197 = 341). LOW: `1280 1265 1265` and `1280 1282 1282`. ISO 250: `1280 1265 1606`. `Olympus_ImageProcessing_0x1004` is 1280 in most files and not the sensor value | `exiftool -n -U` of the ORF files of `build/fw-test/iso-low` and `iso-low-2` (main checkout) | V |
| The per-body value is the gain correction, not f: −15 on BG55… and +2 on BGC5… at the lowest row. It is what 0x7E695262 returns (settings tags 0x193A per 1/3 stop row and 0x1A4A), and the log's `gain.value` (−15, −15, −16, −18 for the sensor values 0x04AB, 0x0500, 0x0555, 0x08AB) | files and `build/fw-test/iso-low-2/EPM2LOG.BIN` | V |
| The files of the run of 2026-12-07 carry the serial BG55…, not BGC5… as the camera log's row says. The pair of 2026-12-05 is from BGC5…. So LOW was measured on both bodies | `exiftool -SerialNumber` | V |
| **The E-PL6 1.4 has the same f.** Its four curve pairs give 646 and 256 too (0x7E74F1B0 …), as do the E-PL5 1.6 and the E-P5 1.8; its curve search (0x7E57654C), the end of its f function (0x7E551358), its offset function (0x7E695D1E) and its test "ISO 200 or more" with `cmp 1536` (0x7E695D35) are the E-PM2's bytes | byte search in block 0 of each | V bytes |

So the working assumption "the E-PL6 expects f to be about one stop" is **wrong**. On the E-PL6 LOW asks for the
sensor value 0x0500 and ISO 200 for 0x04AB, as here: its LOW also has 0.33 stop more sensor gain than its ISO 200
(I: the same code and data; its sensor driver was not read). `iso-low` and `iso-low-2` were a true copy. The rule of
10.2 is a change of the E-PL6's design, made because the owner wants LOW's RAW to have ISO 200's gain.

**The path from the ISO to the picture** (stock code; addresses of the E-PM2):

| Step | ISO 200 (Sv 0x0600) | LOW (Sv 0x0500), `iso-low-2` | Code | Label |
|---|---|---|---|---|
| (e) Metering | the program works with Sv 0x0600 | with 0x0500: one stop more light | `exp_cal_still` 0x7E693D00; result +6 = the ISO | V harness, camera |
| (a) Sensor ISO value | 0x0600 − f = 0x04AB | 0x0500, nothing taken off | 0x7E69553A, called once (0x7E693E99): takes f off result +4 when 0x7E69555A says "Sv ≥ 0x0600 and settings tag 0xC222 ≠ 2". With ISO BKT on, 0x7E695483 does it | V code, camera log |
| Sensor gain | 0x04AB − 15 = 1180 | 0x0500 − 15 = 1265: 85 units = 0.33 stop more | the value goes to the frame context +16556 (0x7E59FEDC) and to the sensor with the correction of 0x7E695262. That function limits only the **row of the correction table** to 0x0500…0x0D00; the gain itself goes below 0x0500 | V files (0x0201), RAW means (+0.33 stop) |
| ISO 250 | 0x0655 − 341 = 0x0500 by arithmetic, no limit: LOW's value | | the same | V log, RAW means |
| (b) Digital gain | d = frame ISO − sensor value = 341; d ≥ f − 1, so d − f = 0: gain 1.0 | d = 0: gain 1.0 | 0x7E7106B9: 256 × 2^(d/256) → context +4358 and frame record +120 | V code, log |
| (c) Tone flag, level | flag 1; level +5730 = level +5728 + d + f | flag 0; level + d | 0x7E7106B9 (flag for frame ISO ≥ 0x05FF). The flag selects the curve set (readers 0x7E70AD6F and others) | V code; what the level does: U |
| (d) Tags | SensorCalibration N 256; GainControl by 0x7E7107C9 | N 646 | above | V |

Why the JPEGs matched and the RAWs did not: at LOW the sensor gets one stop more light (metering) and 0.33 stop
more gain, so the RAW is 1.33 stop higher. The JPEG of ISO 200 is made with curve set 1, which lifts by f = 1.33
stop against set 0 (646 against 256); LOW uses set 0. 1.33 stop more in the RAW and 1.33 stop less lift give the
same JPEG. A lower sensor gain than ISO 200's is not used by any ISO (0x04AB is the lowest value the program makes).

### 10.2 The rule (T2)

Build `data/builds/iso-low-3.json` = the specs of `data/builds/iso-low.json` + `data/specs/iso-low-gain.json`
(generator `scripts/mkspec_iso_low3.py`, source `scripts/isolow3.s`; it takes the place of `iso-low-log`), log
dictionary `data/logdict/events-5e18ed247995c45e.json`, Firmware label **2026.12.19**.

**Sensor value.** off = f − max(0, 0x0600 − Sv), and 0 when that is negative; sensor ISO value = Sv − off.

| Sv | f = 341 (the firmware's) | any f of one stop or more | f under one stop |
|---|---|---|---|
| 0x0600 and above | Sv − f, as stock | as stock | as stock |
| 0x0500, LOW | 0x04AB, ISO 200's value | 0x0600 − f, ISO 200's value | 0x0500, nothing taken off: LOW then has less gain than ISO 200 by itself. The log shows it (the reader prints LIMIT) |
| settings tag 0xC222 = 2 | nothing taken off at any ISO, as stock | | |

Everything after that is stock code, which already handles a sensor value under the frame's ISO (ISO BKT uses it):

- 0x7E7106B9 gives LOW the digital gain 2^((f − 256)/256) = 322/256 = 1.26, tone flag 0, offset 0, and the level
  +5730 = level +5728 + 85.
- The JPEG: 0.33 stop less sensor gain and 0.33 stop more digital gain, with the same curve set as before. So the
  JPEG is as bright as on `iso-low-2` (I: the digital gain is applied to the JPEG as it is for an ISO BKT frame; the
  camera sheet measures it).
- The RAW: at one exposure it is ISO 200's RAW (I: the RAW is stored before the digital gain. Support: RAW Data
  Edit takes its digital gain from a field of the RAW, 8.4. The camera sheet measures it). At the camera's own
  exposure it is one stop over ISO 200's, where it was 1.33.
- Metering is unchanged: one stop more light than ISO 200.

**SensorCalibration.** For a frame without the tone flag the second number is p0 × 256 / digital gain (SCAL):
646 × 256 / 322 = 513 at LOW, one stop over ISO 200's 256, and 646 as stock whenever the digital gain is 1.0 (so
with f under one stop). With the tone flag it is 256, stock code. No constant of this body is in the code: f, p0 and
the digital gain are read.

**GainControl.** The base ISO of the class is 200 again (the stock bytes at 0x7E710828), and the test after it is
`bhi` in place of `bne` (0x7E71083D, 1 byte): a frame at or below ISO 200 is None, up to 400 Low gain up, above
High gain up. ISO 200 and above are as stock. LOW is **None**: it has the base sensor gain, and None is what the
E-PL6 writes for LOW. With the stock test alone LOW would be Low gain up, which is false.

**Not changed:** the 22 edits of `iso-low` except 0x7E710828 (lists, menu page, ISO Auto never below 200, movie M,
Spot Hilight and Spot Shadow, ISO bracketing as on the E-PL6). With ISO BKT on, the sensor value comes from
0x7E695483, which this build does not touch: LOW with ISO BKT is as on `iso-low-2` (U on the camera).

### 10.3 Bytes changed against `iso-low-2` (block 0 of the two images compared)

| Bytes | Segment | Was (`iso-low-2`) | Now |
|---|---|---|---|
| 0x7E69553A, 5 B | 1 | the first instructions of the offset function `mov a0,a2; movhu (a2),d0; exth d0; call …` | `jmp ISOOFF`. The function's other 27 B stay and do not run |
| 0x7E562778, 15 B | 1 | `btst 1,d1; bne +8; movhu (0x6050E088),d0; movhu d0,(4490,a3)` in the stage routine 0x7E562715 | `call SCAL; movhu d0,(4490,a3); nop ×4` |
| 0x7E710828, 3 B (1 differs) | 1 | `mov 1280,d0` | `mov 1536,d0`, the stock bytes |
| 0x7E71083D, 1 B | 1 | `bne` | `bhi` |
| 0x7E69E86F–0x7E69E922, 180 B of 187 | 1 | ISOEXP, EXPREC, ISOSET of `iso-low-2` (ran on the camera 2026-12-07) | ISOEXP, EXPREC, ISOSET, SCAL (32 B) |
| 0x7E69E96F–0x7E69E9E6, 120 B of 123 | 1 | ISOFRM of `iso-low-2` (ran on the camera) | ISOFRM, ISOOFF (48 B) |
| 0x7E67F8A8, 1 B | 1 | the displacement of `call ISOSET` | ISOSET's new address |
| 0x7EBF2D0A and 0x7EBF2D13, 4 B each | 2 | build id b4fbb8bacc5e9fcb | build id 5e18ed247995c45e |
| 0x7EBB301C, 1 B | 2 | the label's 8 | 9 |

Unchanged: `jmp log_put` at 0x7E69ED17 and `call ISOFRM` at 0x7E71084C. No other byte of any block differs, so
every screen of `iso-low-2` but the Firmware screen is this build's (V bytes). The dispatcher 0x7E69E92A (69 B) is
still not used, and the bytes of `exp/myset-button-4` (9.4) are not touched: the two new sites 0x7E69553A and
0x7E562778 are not among its edits (its segment-1 bytes are 0x7E69ED32–0x7E69ED89, 0x7E67FC78 and 0x7E67F88E).
10 B are left in the two areas. New code runs at every still exposure calculation (ISOOFF) and for every frame
without the tone flag (SCAL) with Debug Log Off too. `tools/space-ledger/superseded.tsv` (a shared file) has one new
row: `iso-low-log` is superseded by `iso-low-gain`.

### 10.4 The events and the capacity (T3)

The five events of `iso-low-2` with other fields (the reader `scripts/read_iso_log.py` takes both dictionaries):

| Event | `args` | Change |
|---|---|---|
| `iso_exposure` | `exposure.bv`, `exposure.tv`; `iso.sensor` (the sensor ISO value the rule gives), `iso.used` | the sensor value is here now |
| `iso_exposure_gain` | `iso.setting`, `iso.headroom` (f as read); `state.program`, `state.over_exp`, `state.av` | f in place of the gain correction (−15 … −18 on body BG55…, 10.1); `offset_applied` is gone: it is `used` ≥ 0x0600 |
| `iso_frame` | `frame.digital`, `frame.iso`; `sensor.iso`, `sensor.next` (the context's next field, taken along) | f is no longer read per frame |
| `iso_frame_tone` | `tone.flag`, `tone.offset`; `record.gain_control` (the value written for EXIF GainControl), `record.from_raw`, `record.type` | |
| `iso_set` | `change.old`, `change.new`; `caller` (the caller of the body: 0x7E67F896 = one setting written, 0x7E68010D = a set loaded) | one level of caller less |

What the rule needs to be seen, and where: f as read = `iso.headroom`; the amount taken off for LOW = `iso.used` −
`iso.sensor`; the result beside ISO 200's = `iso.sensor` against 0x0600 − `iso.headroom` (the reader prints "ISO
200's value" or "LIMIT"); the limit for f under one stop = `iso.sensor` equal to `iso.used` at LOW; at the frame
`sensor.iso` and `frame.digital` (322 = the 85 units given back). GainControl as written = `record.gain_control`.
**Not logged: the value written for SensorCalibration.** The stage routine that writes it runs after the frame
record (lab, RAW Data Edit: 0x7E71084C first, then 0x7E562715 twice), and a record there could fill the ring if the
routine also runs for other frames (U). `scripts/analyse_iso_frames.py` reads the tag from each file.

Capacity. Between two flushes the ring holds 512 records. In the run of 2026-12-07 the five stretches with a
burst had 326, 410, 539, 795 and 798 records for 14, 15, 13, 15 and 13 frames: 6 per frame were this feature's, and
166 to 593 per stretch were `film_stage` (another feature's), which also come in live view before the burst. Now
one exposure calculation is logged after a frame, not three: 4 records per frame fewer (two per calculation). With
that the first three stretches fit and the last two still do not (735 and 746). **New limit: a burst of 10 frames
that starts right after a flush fits in every stretch seen** (the worst had 61 records per frame, now 57: 570 for
10, of which the part before the burst falls away when the flush is directly before it); a burst after a long time
in live view can still lose records. An ISO change with the live control is a flush, so the sheet changes the ISO
directly before each burst. A flush from the recording task is not
safe: the flush refuses while the card is written, and a burst writes it. A lost record already leaves a count: the
log's block header counts the records lost from the ring, `epm2mod log --json` gives a `gap` marker with `lost`, and
the reader prints `LOST` at that place (2026-12-07: 109 and 287 records). The frame analysis aligns files and log
frames by their ISO order, so a hole does not shift the rest.

Not added (no room: 10 B left in proven segment-1 space): the event for the live view and movie exposure (64 B),
and the playback text "LOW" (code in two viewers of segment 3).

### 10.5 Harness and emulator results (T4)

All on the images of 10.6. Files are in `results/gain/`.

| Run | Result | File |
|---|---|---|
| `scripts/isoharness.py OUT.BIN` (harness): `exp_cal_still`, still recording 0x7E71053B and the stage routine 0x7E562715 on block 0 of this build and of the pinned build `snap-focus`, for f = 341, 256, 300, 400, 512 and 200; ISO LOW, 200, 250, 400, 800, 25600 in A and M, and ISO Auto in P at six brightness values | exit 0, "PASS: every check holds" | `harness-timeline.txt`, `harness-EPM2LOG.BIN` (f = 341) |
| LOW's sensor value against ISO 200's | f 341: 0x04AB both. 256: 0x0500 both. 300: 0x04D4 both. 400: 0x0470 both. 512: 0x0400 both. 200: LOW 0x0500, ISO 200 0x0538 (the limit: nothing taken off) | printed by the harness |
| LOW in A against ISO 200 in A | one stop more exposure for every f (tv 0x0600 against 0x0700) | the same |
| LOW's frame | digital gain 322, 256, 288, 378, 512, 256 for the six f; tone flag 0, offset 0, class 0; level +5730 = f − 256 (0 at the limit); sensor value + digital gain = the frame's ISO | the same |
| SensorCalibration's second number, LOW | 512, 512, 512, 512, 511 and, at the limit, 440 (= p0, as stock). The harness's p0 for f = 341 is 645; the camera's 646 gives 513 | the same |
| ISO 200 and above, and ISO Auto, against the pinned build with the same f | 0 of 21 results differ for each f: shutter speed, aperture, ISO, sensor value, digital gain, tone flag, level, offset, class (0 at 200, 1 at 250 and 400, 2 above), SensorCalibration 256 | the same |
| ISO Auto, P, BV 3 to 20 | ISO 200 in every case | the same |
| `scripts/proof.sh build/iso-low-3.BIN iso3proof` (emulator, Debug Log On, a card): the session of 9.6 | The decoded log, read end to end, tells it without a note: 3 sessions, no lost record. ISO changes from the live control, Custom Menu E, the Super Control Panel, a Myset recall, Reset, movie mode and back; a power cycle keeps LOW; each change is followed by its exposure calculation; RAW Data Edit of the test RAW gives two frames with the RAW's own values (sensor value 0x04AB, offset 1.33 stop, class 0) | `proof-timeline.txt`, `proof-EPM2LOG.BIN` |
| The limit in the booted firmware | The lab's f is 170 (why it is not 341 there: U). ISO 200 gets 0x0556 = 0x0600 − 170, and LOW keeps 0x0500: the reader prints "LIMIT, f is under the distance to ISO 200". LOW 1/8 s against 1/15 s at ISO 200 | `proof-timeline.txt` |
| The rule in the booted firmware with f = 341 (`SETD0=7e55095e:341` makes 0x7E550957 return 341): live control AUTO → LOW → 200 → LOW | LOW: sensor value 0x04AB, "ISO 200's value (0x0600 - f), 85 units (0.33 stop) under the ISO", 1/8 s. ISO 200: 0x04AB, 1/15 s | `lab-f341-timeline.txt` |
| The 35 screens of the four runs of `proof.sh` against the same keys on `build/iso-low-2.BIN` | every one equal byte for byte | none kept |
| Block 0 of `build/iso-low-3.BIN` against `build/iso-low-2.BIN`, and every other block | the bytes of 10.3 and no other. So the proofs of sections 8 and 9 for the lists, the menu page, Myset, Reset, the power cycle and movie M hold for this image | – |
| Menu crawl `p-nocard-full` against `iso-low-2` (`crawldiff.py`) | 3,227 screens of each build, none differs | none kept |
| Firmware screen, the Disable IBIS image: MENU, ▶, OK, ▼ ×5 to the wrench tab, ▶, ▲ to Firmware, OK | "Body : 0.0  EPM2Mod 2026.12.19" (the lab's body version is 0.0) | `firmware-label.png` |
| The top menu's arrows: MENU in P, then ▼, ▼, ▲, ▲, ▲, ▶, ◀, ◀ | ▼ goes P → A → S (→ M), ▲ back and from P to M; ▶ is the full menu, ◀ the movie mode. Texts: "Set the Aperture Manually" (A), "Set the Aperture and Shutter Speed Manually" (M), "Start Movie Rec" | `top-menu-arrows.png` |
| `scripts/read_iso_log.py` on the camera log of 2026-12-07 (the second candidate's dictionary) | 72 frames, two LOST lines (109 and 287 records); LOW frames read "nothing taken off, 0.33 stop OVER ISO 200's value 0x04AB" | `timeline-2026-12-07-log.txt` |
| `scripts/analyse_iso_frames.py` on the 75 ORF files of 2026-12-07 with that log | 9 sets; RAW at equal exposure, LOW over ISO 200: +0.33, +0.34, +0.33 stop, "LOW has a third of a stop MORE sensor gain than ISO 200"; ISO 250 +0.34 and 320 +0.68, "the stock gain step"; JPEG and highlights "NOT MEASURED" (no JPEG, no A pair); tags: LOW SensorCalibration 646, ISO 200 and above "NOT stock" (the GainControl of `iso-low-2`); 72 of 75 files have their log frame and the sensor value of file and log agrees for all 72 | `analyse-2026-12-07-files.txt` |

Not run anywhere: a capture (the lab has no sensor), the stage routine's write of SensorCalibration in the booted
firmware (in the lab's RAW Data Edit the routine runs but does not pass the write: 0x7E562783 was not reached), a
movie recording, a lens.

### 10.6 Checks (2026-12-07)

sha256 `d82cdc4bbe3c545a7903b436d7652eb3c9f2a04eab42713770d211cf873057ed`; with `--disable-ibis` (the variant for the
owner's bodies) `260fdcd0a8abe8800796f68d5a2a929ceebf2ab3a23169d8dbe30a06b2b0b87e`.

| Check | Exit |
|---|---|
| `uv run epm2mod make iso-low-3` | 0 |
| `uv run epm2mod make iso-low-3 --disable-ibis` | 0 |
| `uv run python tools/freespace.py check --build data/builds/iso-low-3.json` (and `--no-stabilizer`) | 0, 0 |
| `uv run python emulator/hookcheck.py data/builds/iso-low-3.json` | 0 (62 transfers, none new) |
| `emulator/boot-test data/builds/iso-low-3.json` | 0 |
| `emulator/boot-test build/iso-low-3-no-stabilizer.BIN --declared FILE` (FILE = the build description's `boot_differs`) | 0 (4 declared lines) |
| `emulator/update-path-test` on both images | 0, 0 |
| `uv run python -m unittest discover -s cli/tests` (354 tests) | 0 |
| `uv run epm2mod generate --check` | 0 |
| `gen/run.sh --check` | 0 |
| `scripts/isoharness.py OUT.BIN` | 0: six values of f, every check holds |
| `scripts/read_iso_log.py --selftest`, `scripts/analyse_iso_frames.py --selftest` | 0, 0 |
| Menu crawl `p-nocard-full` of this build against the kept crawl of `iso-low-2` (`crawldiff.py`) | 0: 3,227 screens of each, none differs. The crawl does not open the Firmware screen |

The first free-space check failed: the new spec uses the bytes of `iso-low-log`, which it replaces. The row in
`tools/space-ledger/superseded.tsv` (10.3) says so, as for the earlier replaced specs.

### 10.7 Camera test sheet

Build `iso-low-3`, the Disable IBIS variant `build/iso-low-3-no-stabilizer.BIN`, sha256
`260fdcd0a8abe8800796f68d5a2a929ceebf2ab3a23169d8dbe30a06b2b0b87e` (standard build:
`d82cdc4bbe3c545a7903b436d7652eb3c9f2a04eab42713770d211cf873057ed`). A card, a lens whose aperture the camera sets,
LED light, about 15 minutes. Nothing is read or written down: the files and the log hold every value.

Each step names what must be on the card after it. Change the scene, the aperture or the number of frames as you
like, with three rules, because the lamps flicker and the log holds about 10 frames per burst:

- every photo at **1/60 s or slower** (shutter speed number 60 or lower);
- every photo in a **burst of 5 to 10** on one scene, the camera resting or held still;
- **set the ISO directly before each burst**, also when it is already right (it saves the log).

Keys: ▲ ▼ ◀ ▶ are the arrow pad, OK its center button. "To live view": press **MENU** until the monitor shows the
live picture. "**Set ISO to X**": **OK**, ▲ or ▼ until the ISO item is selected (its strip reads AUTO LOW 200 250 …),
◀ or ▶ to X, **OK**. If the Super Control Panel opens instead: arrows to the ISO cell, **OK**, then the same strip.

Before the flash, card in the computer (the first line empties the photo folder and removes the old log):

```sh
rm -f /Volumes/Untitled/DCIM/100OLYMP/* /Volumes/Untitled/EPM2LOG.BIN
epm2flash iso-low-3-no-stabilizer 260fdcd0a8abe8800796f68d5a2a929ceebf2ab3a23169d8dbe30a06b2b0b87e
```

| # | On the card after the step | Shortest way | Expected | Another result means |
|---|---|---|---|---|
| 1 | Nothing yet: RAW+JPEG, bursts and the log are switched on | **Image quality first: the JPEG check needs JPEGs.** **OK**, ▲ or ▼ to the image quality item (its strip reads RAW LF LN MN SN …), ▶ to **LF+RAW**, **OK**. Then **OK**, ▲ or ▼ to the drive item (its text reads Single), ▶ to **Sequential H**, **OK**. Then **MENU**, ▶ (SETUP), **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Debug Log**, ▶, ▲ or ▼ to **On**, **OK**; to live view. Then **MENU**, ▶, **OK**, ▼ to the wrench tab (**Setup Menu**), ▶, ▲ to **Firmware**, **OK**; to live view | Debug Log shows **On**. Firmware reads **Body : 1.6  EPM2Mod 2026.12.19** | Another date: the flash did not take. Stop |
| 2 | Four bursts in M at one shutter speed and aperture, on one scene with no lamp in it: at **LOW**, **200**, **250** and **400** | **MENU**, ▲ or ▼ until the text reads **Set the Aperture and Shutter Speed Manually**, **OK**. Shutter speed **60** and an aperture at which the picture at ISO 200 is neither black nor white (1/60 s F5 was right in the last run). Set ISO to **LOW**: burst. Set ISO to **200**: burst. **250**: burst. **400**: burst. Leave the shutter speed and the aperture alone between them | In the strip **LOW** stands between AUTO and 200, and live view shows **ISO LOW**. On the monitor the LOW pictures are the darkest and the 400 ones the brightest | No LOW in the strip: stop. The 400 pictures are white all over: a higher F number, and the four bursts again |
| 3 | Two bursts in A at one aperture on that scene: at **200** and at **LOW** | **MENU**, ▲ or ▼ until the text reads **Set the Aperture Manually**, **OK**. An aperture at which the shutter speed number at ISO 200 is 60 or lower. Set ISO to **200**: burst. Set ISO to **LOW**: burst | The shutter speed number at LOW is about half of the one at 200 (60 and 30). The LOW and the 200 pictures look equally bright | A number above 60 at ISO 200: a higher F number or a darker place, and both bursts again. LOW looks darker or brighter than 200: go on, the files say by how much |
| 4 | Two bursts in A with a lamp that is on in about a quarter of the picture: at **200** and at **LOW** | Stay in A. Aim at the lamp. Set ISO to **200**: burst. Set ISO to **LOW**: burst | The shutter speed number is 60 or lower in both | Above 60: a higher F number or a step back, and both again |
| 5 (may be skipped) | One JPEG that the camera develops from a LOW photo | Press the playback button: the last LOW photo shows. **OK**, ▲ or ▼ to **RAW Data Edit**, **OK**, **Current**, **OK**, **Yes**, **OK**. Wait for the question **Reset / No**, ▼ to **No**, **OK**. Press the shutter button halfway | The camera works for some seconds and then asks Reset / No | An error message in place of the question: the development failed. Go on |
| 6 (may be skipped) | Nothing: the menu list is seen, and the ISO is Auto | **MENU**, ▶ (SETUP), **OK**, ▼ to the gears tab, ▶, ▼ to **E. Exp/ISO**, ▶, ▼ to **ISO**, ▶. Look at the list. ▲ or ▼ to **Auto**, **OK**. To live view | The list reads Auto, LOW, 200, 250 … and opens with **LOW** selected. After OK the row ISO shows **Auto** | A row without text, or the list opens on Auto: the menu defect of section 5.1 is back |
| 7 (may be skipped) | One photo with ISO Auto, the lamp filling the picture | The ISO is Auto from step 6 (else set ISO to **AUTO**). The lowest F number, a hand's width from the lamp. One photo | Live view shows **ISO-A** with **200** under it | A number below 200, or LOW: ISO Auto uses LOW, which this build must not do |
| 8 (may be skipped) | A movie of five seconds, and one photo after a restart, both with LOW set | Set ISO to **LOW**. **MENU**, ◀ until the text reads **Start Movie Rec**, **OK**. Press the red record button, count to five, press it again. **MENU**, ▶ until the text reads **Set the Aperture Manually**, **OK**. **ON/OFF**, wait five seconds, **ON/OFF**. One photo. Then **MENU**, and to live view | In movie mode live view shows **ISO AUTO**. After the restart it shows **ISO LOW** | ISO LOW in movie mode: go on, the log and the movie show what it used. Another ISO after the restart: the setting was not kept |
| 9 | The files on the host | **ON/OFF**. Card into the computer, then the two lines below | | |

```sh
scp /Volumes/Untitled/EPM2LOG.BIN /Volumes/Untitled/DCIM/100OLYMP/* USER@HOST:/path/to/epm2-tools/build/fw-test/iso-low-3/
diskutil eject /Volumes/Untitled
```

Go back: `epm2flash snap-focus-no-stabilizer 8815ec188343e6f8de99e13e2fc810b22c8890eb755d4e7db4389763e9b820c6` (the
pinned build), or the second candidate: `epm2flash iso-low-2-no-stabilizer
2ff97f0b0369a0f82ddb3dfae6639018d6cea809e853d22d75d0792a29dcd88e`.

Then, on the host:

```sh
uv run epm2mod log build/fw-test/iso-low-3/EPM2LOG.BIN --json > build/fw-test/iso-low-3/log.json
uv run python experiments/2026-12-04-iso-low/scripts/read_iso_log.py build/fw-test/iso-low-3/log.json
uv run --group research python experiments/2026-12-04-iso-low/scripts/analyse_iso_frames.py build/fw-test/iso-low-3 build/fw-test/iso-low-3/log.json
```

| Question | Step | The analysis prints |
|---|---|---|
| Does LOW's RAW equal ISO 200's at one exposure? (aim: 0.00 ± 0.03 stop) | 2 | "RAW, LOW over ISO 200 at equal exposure: … LOW has ISO 200's sensor gain" |
| Are ISO 250 and 400 the stock gain steps? | 2 | section 1: "the stock gain step" for each (+0.32 and +1.00 stop) |
| Does LOW meter one stop more, and is its JPEG as bright as ISO 200's? | 3 | "Exposure, LOW against ISO 200 in A: +1.00 stop", "JPEG, LOW against ISO 200 in A: … as bright as ISO 200's" |
| How much highlight room does LOW give up? | 4 | "Highlights with a lamp in A": the clipped fraction of the RAW at LOW and at ISO 200 |
| Are the tags right? | all | "Tags at LOW": SensorCalibration 513, GainControl 0, the sensor value of LOW equal to ISO 200's; "Tags at ISO 200 and above: as on the stock firmware" |
| What did the camera compute? | all | the log reader: for each LOW calculation and frame "ISO 200's value (0x0600 - f), 85 units (0.33 stop) under the ISO", digital gain 1.26 |
| Does RAW Data Edit develop a LOW RAW as the camera did? | 5 | "RAW Data Edit of …: its JPEG is … against the camera's own" |
| Menu list, ISO Auto, movie, restart | 6 to 8 | the reader's lines `ISO setting … (screen: ShootingMenu: menu)`, the calculation with "ISO Auto is at its lowest, 200", "program movie P", and the first calculations of the last start with ISO LOW |

Paths are from emulator runs: the image quality and drive items and the ISO strip (`results/log/sheet-dry-run.png`,
on `iso-low-2`, whose screens are this build's, 10.3), the top menu's texts and arrows and the Firmware row
(`results/gain/top-menu-arrows.png`, `firmware-label.png`, on this image), the Debug Log row, Custom Menu E's list and
RAW Data Edit's screens (9.10). Not from the emulator: how the shutter speed and the aperture are set (the lab has no
lens; the owner set both in the last run), the record button, the playback button, holding the shutter button for a
burst, and what the photos look like.

### 10.8 Known defects and doubts

1. **The rule is not the E-PL6's.** The E-PL6's code and curves give its LOW the same 0.33 stop more gain (10.1). This
   build leaves the sister cameras' design at that one point, on the owner's wish for a RAW with ISO 200's gain.
2. Whether the RAW is stored before the digital gain is I, not V. If it is stored after it, LOW's RAW stays 0.33
   stop over ISO 200's and clips 0.33 stop earlier than now. Step 2 of the sheet settles it.
3. Whether the JPEG gets the digital gain 1.26 as an ISO BKT frame does is I. If not, LOW's JPEG is 0.33 stop
   darker than ISO 200's. Step 3 settles it.
4. SensorCalibration: the stage routine must run after still recording has made the digital gain (seen for RAW
   Data Edit in the lab; for a capture I). If it runs before, the first LOW frame after another ISO keeps 646. The
   write itself has not run in the lab. The analysis prints the tag of every file.
5. RAW Data Edit of a LOW RAW of this build: its digital gain comes from a field of the RAW (8.4), and the E-PL6's
   extra term for the capture's digital gain is not ported. If the field does not carry the 85 units, the developed
   JPEG is 0.33 stop darker than the camera's own (U). Step 5 measures it.
6. A RAW converter may use the sensor value or SensorCalibration, or neither (U). LOW's file now says: EXIF ISO 100,
   SensorCalibration 513, GainControl None, sensor value 0x04AB.
7. LOW with ISO BKT on is as on `iso-low-2`: the bracketing routine 0x7E695483 sets the sensor value (U on the camera).
8. What the level at context +5730 does is U; LOW's is 85 higher than on `iso-low-2`, by stock code.
9. ISOOFF and SCAL run with Debug Log Off too: at every still exposure calculation and for every frame without the
   tone flag. ISOOFF runs at every start in a still mode: in the lab the first calculation is 0.2 s after the start, and
   the boot-test and every lab session above ran it there. The update path does not run it (`update-path-test`).
10. SCAL divides by the frame's digital gain; a gain of 0 is skipped. The MDR register is changed there; the stock
    routine has no instruction that reads it between the call and its return, nor has the one function it calls there,
    0x7E562830 (V listing).
11. The records load two 16-bit fields with one 32-bit load at offsets that are a multiple of 4 from their block. If
    a block does not start on a multiple of 4, the load is unaligned; stock code has such loads (249 found), and the
    lab runs them.
12. The lab's f is 170, not 341 (U why: the harness cannot run the float code of 0x7E550D48). The camera's is 341
    (log of 2026-12-07, both bodies' files).
13. Log capacity: a burst of more than about 10 frames, or a burst after a long time in live view, can lose records
    (10.4). The loss is counted and printed.
14. Not in the build: playback information still shows "ISO 100" for a LOW photo; the live view and movie exposure
    is not logged; SensorCalibration's value is not logged (10.4).
15. The camera log's row of 2026-12-07 names the body BGC5…; the files' serial is BG55… (10.1). The row is a dated
    record and is not changed.
16. The build description has `first_code` (as `iso-low-2`), although the two code areas ran `iso-low-2`'s code on
    the camera; the sites 0x7E69553A and 0x7E562778 are new.
17. Defects 3 to 12 of 9.9 that are about the events' routines stand (stack room, ISOSET's frame offsets, the debug
    shell); 9.9's number 15 (GainControl) is fixed here, and its number 7 is answered in 10.1.
18. The commit hooks print style warnings for the comments of the scripts.

## 11. `iso-low-3` hung the camera, 2026-12-07: diagnosis

**The cause is not found.** This section says what the files show, what each changed byte does at a capture, the
two most likely causes, and the camera steps that separate them. No build was made.

### 11.1 What happened, and what the six files say

The owner flashed the Disable IBIS image (`260fdcd0…`), did the sheet's set-up, and shot the first burst: M, 1/60 s
f/2.8, ISO LOW. The card-write sign blinked for more than a minute, ON/OFF did nothing, and he took the battery out.
No `EPM2LOG.BIN` is on the card, so no flush completed in that session. Six ORF files of two seconds are complete
(`build/fw-test/iso-low-3/PC070001`–`006`, main checkout). No JPG file. Whether LF+RAW was set is not known, and no
tag of the ORF says it.

| Finding | Evidence | Label |
|---|---|---|
| The rule ran: the sensor ISO value is ISO 200's | `Olympus_FocusInfo_0x0201` = `1195 1180 1180` in all six (1195 = 0x04AB; `iso-low-2`'s LOW files have `1280 1265 1265`) | V |
| GainControl is None | EXIF, all six. This is also the field's value before still recording writes it, so it does not prove that still recording passed 0x7E71084C | V; I |
| SensorCalibration is `3992 646`, not 513 | SCAL gives 646 when the digital gain it reads (context +4358) is 0 or 256. So either the stage routine runs before 0x7E7106B9 makes the gain, or the gain was 256. Doubt 4 of 10.8 was right to doubt. SCAL did not write a wrong number | V files; I which |
| **The embedded preview was developed without the 1.26 digital gain** | preview's linear green mean ÷ RAW green mean: 0.2766 in these files (RAW 606) against 0.2708 to 0.2725 in three LOW files of `iso-low-2` at the same RAW level (596 to 603), +1.6 %. The tone curve's slope there is about 1.57, so a gain of 1.26 would give about +44 % | I (two scenes; one RAW level) |
| So with this rule the JPEG would be about 0.33 stop darker than ISO 200's (doubt 3 of 10.8), also without the hang | the row above, if the JPEG is developed as the preview is | I |
| Whether the RAW is stored before the digital gain | **not answered**: there is no ISO 200 frame of this scene, and the scene is not the one of 2026-12-07 (RAW 606 at f/2.8 here, 1744 there) | U |
| Each ORF has a valid preview (570 KB) | so a development ran to its end for each of the six frames | V |

### 11.2 Every changed byte that runs between the shutter press and the end of the card write

| Bytes (10.3) | Runs in | Calls, loops, waits | Verdict |
|---|---|---|---|
| ISOOFF (0x7E69553A → 48 B) | the exposure task, in `exp_cal_still`, where stock runs the offset function | 0x7E69555A (one settings read) and 0x7E550957, both as stock calls them here for ISO 200 and above; no loop. It ran: the files have 0x04AB | not the hang by itself; **its result is new data for stock code** (below) |
| The stock code after it, with data it never has outside ISO BKT: a frame whose sensor value is 85 under its ISO | still recording 0x7E7106B9 (digital gain 322, level +85) and whatever reads frame record +120 and context +4358, which go on through block copies and were not followed | **not read to the end** | **first suspect** |
| SCAL (0x7E562778 → 32 B) | the stage routine 0x7E562715, a handler of the stage table 0x7E789604 (image task) | no call, no loop; one `div`, skipped for 0; changes d0, d1 (restored) and MDR. It returned 646 for these files, the path without the division or with gain 256 | second suspect only because it is new code in a new task |
| ISOFRM (same site as `iso-low-2`, new body) | still recording 0x7E7107C9 | two `log_put`; three 32-bit loads in place of 16-bit ones; uses a1, which the stock code after the site does not read (V listing); no call of 0x7E550957 any more | third suspect |
| ISOEXP, EXPREC | the exposure task after each calculation | as `iso-low-2`, and now one call of 0x7E550957 (float code) about 40 B deeper on the stack than stock's own call | ran at every start before the burst |
| GainControl (0x7E710828, 0x7E71083D) | still recording | one immediate and one branch condition | no |
| ISOSET, build id, label | not at a capture | | no |

Nothing in the changed bytes writes the card, waits, takes a lock or flushes the ring. The flush runs only from the
GUI's menu, playback and power-off states, as before. The lost-record count is the log's own, unchanged since
`log-menu`. No counter of this build can overflow after N frames: the one counter is set to 2 per frame.

A hang with the write sign on and no restart is a task that waits, not a fault with a restart. The six files were
written; what did not end is something after them: a seventh frame, the JPEGs if LF+RAW was on, or the return to live view.

### 11.3 What the lab can run

- A capture and a burst: nothing. The lab has no sensor; still recording runs there only for RAW Data Edit, and the
  stage routine runs but does not reach the SensorCalibration write (0 calls of SCAL in every run).
- RAW Data Edit of `PC070001.ORF` of this run against a LOW file of `iso-low-2`, on `build/iso-low-3.BIN`
  (`scripts/rawedit.mjs`): the same events at the same times, a JPEG saved in both. The hang is **not reproduced**.
- `scripts/isoharness.py --burst` (new): 24 frames in a row, LOW and ISO 200 in turn, Debug Log On with its state
  kept, each with the exposure routine, still recording and the stage routine on block 0 of `iso-low-3`: every
  frame gives the results of the first, 4 records per frame, exit 0. So the new code does not drift or loop by
  itself. It cannot show a wait: `log_put`, the card, the flush and the other tasks are stand-ins or absent.

### 11.4 The two most likely causes

1. **The gain rule's data (first).** For: it is the only change that gives the capture pipeline values that stock
   code has only in ISO BKT; the preview shows that the pipeline did not apply the gain, so it treats such a frame
   differently from what 10.2 assumed; the hang is a wait after frames were saved, which fits a development or a
   bookkeeping step that never ends. Against: no code that waits on the gain was found; six files and their previews
   are complete.
2. **SCAL in the stage routine (second).** For: new code in the image task, at a site the lab never ran; if LF+RAW
   was on, the JPEG development is where this routine works, and `iso-low-2` never made a JPEG in a burst. Against:
   11 instructions without loop or call; the files show it returned the stock number.

Third, the changed log routines (32-bit loads, deeper stack): they ran at the start and nothing failed before the burst.

`iso-low-2` has neither the rule nor SCAL. It has the same latent fault only if the cause is the logging with a
JPEG in a burst, which that build never did on the camera (its 75 frames were RAW only): U.

### 11.5 Camera steps that separate them, least risk first

1. No new build: `iso-low-2` again (`2ff97f0b…`, it ran 75 frames), Debug Log On, **LF+RAW**, one burst of 6 at LOW.
   A hang: the fault is older than `iso-low-3` (logging with JPEG in a burst). No hang: go on.
2. A build of `iso-low-3` with the five bytes at 0x7E69553A stock (the rule off; SCAL, the events and GainControl
   as they are): one single LOW photo, then a burst of 6, RAW only and then LF+RAW. No hang: the cause is the rule's
   data. A hang: SCAL or the log routines, and the next build has the SCAL site stock.

Each step needs the owner's word on the image quality and on single frame or burst, since the log may again be missing.

**If the rule is the cause, it is not worth repairing:** the preview says that LOW's JPEG would be a third of a stop
dark with it. The way back is the E-PL6's LOW as in `iso-low-2`, with this build's GainControl edit (2 sites, 4
bytes) and no SCAL: LOW's RAW keeps 0.33 stop more gain than ISO 200's. A LOW with ISO 200's gain needs the place
where the JPEG's gain is applied, which is not known.

### 11.6 Why no check caught it, and the check that is now required

No check runs a capture. The boot-test, the update-path-test and the crawl do not take a picture; the harness ran
each routine once per case with stand-ins; the lab's one path through still recording is RAW Data Edit. The log's
burst capacity of 10.4 was computed from the camera log of `iso-low-2`; **no burst was run with the log On, in any
tool**. 10.5 said "not run anywhere: a capture", and the build went out with two inferences about the capture path
(doubts 2 and 3 of 10.8) and new code at a site that had never run (doubt 4). That was too much unproven at once
for one flash.

Required from now on for a build that changes code or data on the capture path (exposure result, still recording,
a stage routine, a hook at one of them):

1. `scripts/isoharness.py --burst` or its like for the feature: at least 20 frames in a row with the Debug Log On,
   two ISO values, state kept between frames; exit 0.
2. A statement, per changed site, of the task it runs in and of every register and field the stock code reads after
   it, from the listing.
3. The first camera step is **one single frame**, then playback of it, before any burst; and the first flash of
   such a build changes one thing on the capture path, not three (rule 8).
4. What the tools cannot run (a capture, a burst, a card write) is named as untested on the hand-over's first line.

The harness check would not have caught this hang. Points 3 and 4 would have limited it to one cause.

## 12. Fourth candidate `iso-low-4`, 2026-12-07: `iso-low-2` with "ISO LOW" in playback

**Candidate, not flashed.** Build `data/builds/iso-low-4.json` = `data/builds/iso-low.json` +
`data/specs/iso-low-play.json`, log dictionary `data/logdict/events-3ad11fb97713be8b.json`, Firmware label
**2026.12.21** (no build description on a local branch had it). sha256 `9f77312a9591208d6dbd4ceb29348f9990afc92c5c842100bc35cbfd98d09a2b`; with `--disable-ibis` (the variant for
the owner's bodies) `979437983b7359d4d8c5698c1405f98b4c6b6b7cfa2b851c202cfbacd37feb40`. Generator: `scripts/mkspec_iso_play.py` (source `scripts/isoplay.s`).

What only the camera can run, and so is **not tested** by anything below: a capture, a burst, the card write after
it, Rec View, a movie. This build changes none of the bytes those run (12.6); it changes playback.

The design is `iso-low-2`'s (section 9, camera log of 2026-12-07): LOW is one stop more exposure and 0.33 stop more
sensor gain than ISO 200, as on the E-P5 and E-PL6 (BODIES.md). `iso-low-3`'s gain rule, SCAL, its GainControl edit and
its log routines are not in this build. EXIF GainControl stays as `iso-low-2` writes it (LOW None, ISO 200 Low gain
up, 250 to 400 High gain up), which is what the E-P5 writes and differs from the stock E-PM2 (200 None, 250 to 400
Low gain up).

### 12.1 The space: `sdk api` handler n27

| Point | Evidence | Label |
|---|---|---|
| Group `n` (CustomPrint, a PictBridge print test) is on the sdk-api study's take-first list, not on its keep-list | `exp/sdk-api`: `experiments/2026-12-07-sdk-api/NOTES.md` section 5; `sdk-api.tsv` row n27: 148 B, `sole_ref` yes, class NEEDS-HARDWARE (printer) | V |
| n27 `changeSize` is one function, 0x7E9B9BF4–0x7E9B9C88 (148 B): it starts after the `ret` of n26 at 0x7E9B9BF1, ends with `ret [d2,a2],8` at 0x7E9B9C85, and n28 starts at 0x7E9B9C88 | `build/map/functions.txt` | V |
| Its only reference in block 0 is its own word in the `sdk api` table, 0x7EBF9904 (entry 501): the strict test of the 2026-12-03 free-area notes (section 3): every byte offset of the area, in all four address aliases, over the whole base image, and no call or branch into it from outside | asserted by `mkspec_iso_play.py` at each run (the window list is exactly `[0x7EBF9904]`; `branch_targets_inside` finds nothing) | V |
| Not read as data: an instruction that reads the area would carry its address in its bytes, which the window scan would find; no switch-table word (0x7EC0CC7C–0x7EC0E8C8) points into it | the same scan | V (a run-time computed address: I, as for M06) |
| The class of space runs code on this body: M06 of the same table, re-pointed in the same way, ran code in 12 of 12 starts with the bytes as flashed | `exp/space-proof`, `docs/camera-log/2026-12-07-space-proof.md`, last row | V for M06; n27 itself: not camera-tested |
| The table word is pointed at the stock `clr d0` / `retf` 0x7E611AE7, as M06's was; `sdk api n27` now returns 0 and does nothing (only a serial cable or a factory USB tool reaches the shell) | spec op 6 | V |

Ledger (shared files, changed here): `tools/space-ledger/candidates.tsv` row 0x7E9B9BF4–0x7E9B9C88 (code, checked);
`pointer-waivers.tsv` the table word 0x7EBF9904; `superseded.tsv` `iso-low-gain` → `iso-low-play`.
`tools/freespace.py check` passes the 64 B "as data" (verdict USABLE-DATA): like `space-proof`'s, the area is
entered through a changed instruction in segment 3 that the tool does not count as an entry. The bytes are code.

**Load order.** The area is in segment 2 and the only jump into it is in segment 3 (0x7ED0C5A4). Usr1 copies segment
2 about 0.3 s after power-on and segment 3 after it; the update path copies neither (`docs/dev/load-order.md`). A
segment-3 site that jumps into segment 2 is in the class "always safe": late code runs only after its own copy, and
segment 2 is copied first. The site runs only in the playback state handlers (12.2), long after both copies.
`emulator/hookcheck.py`: 62 transfers from early-loaded to late-loaded code, none new, so no early code reaches
the area. PLAYISO's one call goes to `log_put` 0x7E4C9531 in the kernel range, which is loaded before both.

### 12.2 The playback text

**Where an ISO text appears in playback (V emulator on this image, the owner's LOW and ISO 200 photos, every row of
Custom Menu D → ▶/Info Settings → ▶ Info On):** only in the overall layout (the two columns of shooting data). The
simplified layout, the histogram, highlight & shadow, Light Box and the image-only screens show none
(`results/play/layouts-iso-low-4.png`). The firmware formats the ISO display state in three places only, each named by
its debug string: `CPlaySingleFrame::showDispDetail_Entry` 0x7ED0C0FD (playback, writes the state),
`GCPnl_Play_Overall::UpdateISOMode` 0x7ED5EC16 (the overall panel, reads it) and `Rec_View_Viewer::Iso` 0x7ED9DF71
(V `build/map/strrefs.tsv`). RAW Data Edit's screens (the RAW/JPEG menu, Current/Custom1/Custom2/ART BKT/No, Yes/No,
Reset/No) and JPEG Edit's (its list, Shadow Adj's preview and Yes/No) show no ISO and are equal on both builds
(`results/play/edit-screens.png`). The index and calendar views: not opened in the lab (the lab has no control
dial); they draw thumbnails and none of the three routines above (I).

**The change.** The viewer 0x7ED0C0FD chooses the display state at 0x7ED0C5A4: 0 for ISO number 0 (Auto), else 2 (a
number). The E-PL6 1.4 (0x7ED0CA38, read in the scratch copy) adds: if the file has the camera's own details
((292,sp) ≠ 0) and its ISO number is under 200, state 3. State 3 is drawn by the stock overall panel of the E-PM2 as
"ISO LOW" (V emulator). PLAYISO does the same, with one narrowing: it tests the number **100** (what LOW writes), not
"under 200", so that every other number keeps its text, also ISO 64, 80, 125 or 160 of other cameras' files, which
the E-PL6 would show as LOW. The 13 site bytes become `jmp PLAYISO` and 8 `nop`; PLAYISO returns to 0x7ED0C5B1.

| Photo | Overall layout on `iso-low-2` | On `iso-low-4` |
|---|---|---|
| LOW (EXIF ISO 100, this camera) | ISO 100 | **ISO LOW** |
| ISO 200 to 25600, this camera | ISO n | ISO n (unchanged) |
| ISO Auto in the file's ISO field 0 | as stock | unchanged |
| Another camera's photo at ISO 100 with Olympus details | ISO 100 | ISO LOW (as the E-PL6) |
| Any other number, any camera; a movie (this body records 200 to 3200 or Auto) | ISO n | unchanged |

**Not changed: Rec View.** `Rec_View_Viewer::Iso` 0x7ED9DF71 has the E-PL6's test too (0x7ED9E58C) and was left
stock. It runs while a photo is shown after the shutter press, which is the capture path this build must not touch
(12.6). If Rec View shows the ISO for a LOW photo, it shows "ISO 100" there (U whether this body's Rec View shows the
ISO at all). It did not run in any lab session (count 0 in playback, RAW Data Edit and JPEG Edit).

**The site, per section 11.6 point 2.** 0x7ED0C5A4, segment 3, in `CPlaySingleFrame::showDispDetail_Entry`, called
from the playback state handler 0x7EDB8ACC on CPU 0 (`WHO` in the lab; the GUI's state handlers run in the GUI task:
I). PLAYISO reads (264,sp) and (292,sp), and the byte LOGON (PST+2). It leaves d0 = the state (0, 2 or 3), which the
stock code stores at (483,sp) and passes to the overall panel; d1 and the flags are dead at 0x7ED0C5B1 (the stock
code loads d1 at 0x7ED0C5B9 before it reads it); a0 is saved and restored around `log_put`; sp is restored; a1, d2,
d3, a2, a3 are not touched. The stack below sp grows by 8 B plus `log_put`'s 16 B while it logs.

### 12.3 The event

`iso_playback`, id 3077, level info, written only with Debug Log On: `args` `iso` (the ISO number read, 100) and
`viewer` (1 = playback information). One record each time the viewer reads a LOW photo's data for the overall layout:
when the overall layout is entered for the photo or the photo is paged to in it; not per redraw of the panel. A
viewed LOW photo makes **1 record**, a viewed ISO 200 photo none. Paging through 40 photos in the overall layout
writes at most 40 records of 512; the ring is flushed when playback is entered and at every menu. `read_iso_log.py`
prints it as "playback information shows LOW for a photo with the ISO number 100".

### 12.4 Proofs in the lab (V emulator, unless marked)

All on the two images above. Files in `results/play/`. The card holds the owner's LOW photo `PC040449` (EXIF ISO
100) and ISO 200 photo `PC040450` of 2026-12-05, RAW+JPEG each (copies; the originals are not in the repository).
`scripts/playproof.sh`: Debug Log On, every ▶ Info layout On.

| Run | Result | File |
|---|---|---|
| Every playback layout of the ISO 200 photo and of the LOW photo, `iso-low-4` against `iso-low-2` (12 screens each) | 11 screens equal; the LOW photo's overall layout differs in 676 pixels, all in x 497–553, y 263–282: "ISO 100" → "ISO LOW". The ISO 200 photo's overall layout is equal ("ISO 200") | `layouts-iso-low-2.png`, `layouts-iso-low-4.png` (top row ISO 200, bottom row LOW), `layouts-compare.txt`, `overall-low-photo.png` |
| The same on the two Disable IBIS images | the same result, the same two screens differ in the same box | none kept |
| Twenty times ▶ then ◀ in the overall layout, then ▶ once more | no fault (the lab's two boot-time `0x2a001001` records only, as on `iso-low-2`); the viewer ran 44 times, PLAYISO wrote 22 records: one per view of the LOW photo, none for the ISO 200 photo; the overall panel's own ISO routine ran 47 times (it redraws), `Rec_View_Viewer::Iso` 0 times; the last screens equal `iso-low-2`'s but the ISO text | `paging-run.txt`, `paging-EPM2LOG.BIN`, `paging-timeline.txt` |
| The decoded log of that run | 22 lines "playback information shows LOW for a photo with the ISO number 100"; VERDICTS "Playback text: the viewer showed LOW 22 times (ISO number 100)", "Log: no record lost" | `paging-timeline.txt` |
| RAW Data Edit of the LOW ORF (RAW+JPEG: ▶, ◀, OK, RAW Data Edit, Current, Yes) on both builds | the same screens on both; a JPEG `PB140451.JPG` is saved; still recording ran twice; the log has the frames "RAW Data Edit, preview" and "saved JPEG": ISO LOW, sensor value 0x0500, digital gain 1.00, tone flag 0, class 0, as section 9.6; the viewer did not run. The lab shows "Picture Error" for the saved JPEG on both builds (its JPEG is a stand-in) | `edit-screens.png` (first row), `rawedit-EPM2LOG.BIN`, `rawedit-timeline.txt` |
| JPEG Edit of the LOW photo (OK, ▼, JPEG Edit, Shadow Adj, ▶, MENU) on both builds | the same 8 screens; no ISO on any; the viewer did not run | `edit-screens.png` (second row) |
| `scripts/proof.sh` (the session of section 9.6: the ISO from every screen, Myset, Reset, movie mode, a restart, RAW Data Edit of the test RAW) on both builds | the 35 screens equal byte for byte; the decoded timelines equal line for line (56 lines); exit 0 both | none kept |
| The live control's items from WB down, the top menu | the strips as on `iso-low-2`; ISO strip AUTO LOW 200 250 …, image quality RAW LF LN MN SN LF+RAW | `live-control.png` |
| Firmware screen | "EPM2Mod 2026.12.21" (the lab shows Body : 0.0) | `firmware-label.png` |
| `scripts/isoharness.py --burst iso-low-4` (section 11.6 point 1): 24 frames, LOW and ISO 200 in turn, Debug Log On, state kept | PASS, 8 records per frame, 192 records; the same on `iso-low-2` (`--burst iso-low-2`, PASS, 192) | none kept |

### 12.5 Checks (2026-12-07)

| Check | Exit |
|---|---|
| `uv run epm2mod make iso-low-4`, the same with `--disable-ibis` | 0, 0 |
| `uv run python tools/freespace.py check --build data/builds/iso-low-4.json` (and `--no-stabilizer`) | 0, 0 |
| `uv run python emulator/hookcheck.py data/builds/iso-low-4.json` | 0 (62 transfers, none new) |
| `emulator/boot-test data/builds/iso-low-4.json` | 0 |
| `emulator/boot-test build/iso-low-4-no-stabilizer.BIN --declared FILE` (the build description's `boot_differs`) | 0 |
| `emulator/update-path-test` on both images | 0, 0 (segment 2 not loaded) |
| `uv run python -m unittest discover -s cli/tests` (355 tests, with `test_log_reads_the_playback_record_of_iso_low_4`) | 0 |
| `uv run epm2mod generate --check` | 0 |
| `gen/run.sh --check` | 0 |
| `scripts/read_iso_log.py --selftest`, `scripts/analyse_iso_frames.py --selftest` | 0, 0 |
| `scripts/isoharness.py --burst iso-low-4` | 0 |
| `scripts/playproof.sh` on the four images, `scripts/proof.sh` on both builds | 0 each |
| Menu crawl `p-nocard-full`, `iso-low-2` against this build (`crawldiff.py`) | 0: 3,227 screens of each, none differs (the crawl does not open the Firmware screen) |

### 12.6 Byte difference against `iso-low-2`

`scripts/bindiff.py build/iso-low-2.BIN build/iso-low-4.BIN` (the same for the two Disable IBIS images; blocks 1 to 3
are equal):

| Block 0 range | Bytes | What | Runs |
|---|---|---|---|
| 0x7E9B9BF4–0x7E9B9C34 | 64 | PLAYISO, in n27's bytes | from the playback viewer only |
| 0x7EBB301A–0x7EBB301D | 3 | the label 2026.12.18 → 2026.12.21 | the Firmware screen |
| 0x7EBF2D0A–0x7EBF2D0E, 0x7EBF2D13–0x7EBF2D17 | 4 + 4 | the dictionary's build id in the flush task's block header | at a flush: the menu, the live control, playback, power off |
| 0x7EBF9904–0x7EBF9907 | 3 | n27's table word → 0x7E611AE7 | `sdk api n27` only |
| 0x7ED0C5A4–0x7ED0C5B1 | 13 | the jump to PLAYISO | the playback viewer only |

**No byte that runs between the shutter press and the end of the card write differs from `iso-low-2`.** The
exposure routine, still recording, the stage routines, the Debug Log's ISO events (ISOEXP, EXPREC, ISOFRM, ISOSET
and their sites) and GainControl are `iso-low-2`'s bytes at `iso-low-2`'s addresses. The flush, whose header holds
the build id, does not run at a capture (9.5; a flush comes from a key). The playback viewer runs in the playback
state handlers, not in Rec View (12.2).

### 12.7 Known defects and doubts

1. **Capture, burst, card write, Rec View and movie are not tested by any tool** (11.6 point 4). This build has
   `iso-low-2`'s bytes on that path (12.6), and `iso-low-2` has never taken a JPEG in a burst on the camera: its 75
   frames of 2026-12-07 were RAW only, and `iso-low-3` hung at its first LOW burst (cause not found, 11.4). The sheet
   takes one LOW photo with RAW+JPEG first and looks at it before any burst.
2. Rec View is stock: if it shows the ISO, a LOW photo reads "ISO 100" there (12.2). Changing it would put a byte on
   the capture path.
3. n27's bytes have not held code on a camera. M06 of the same table has (12.1).
4. A photo of another camera at ISO 100 with Olympus details also reads LOW, as on the E-PL6. ISO 64, 80, 125 and 160
   keep their numbers, where the E-PL6 would show LOW (12.2).
5. `iso_playback` names one viewer (1). The record comes each time the photo is entered in the overall layout; a
   photo watched for a long time without paging writes nothing more (V lab: 1 per view).
6. The index and calendar views were not opened in the lab (I: no ISO there).
7. `tools/freespace.py` reports the 64 B as data, not code (12.1); `first_code` stays set in the build description.
8. EXIF GainControl is `iso-low-2`'s: ISO 200 "Low gain up", 250 to 400 "High gain up", LOW "None", as the E-P5
   writes; the stock E-PM2 writes None at 200 and Low gain up at 250 to 400. A raw converter that reads the tag: U.
9. Defects 2 to 14 and 17 of section 9.9 about the event routines (stack room, ISOSET's frame offsets, the debug
   shell, the log capacity of a long burst) stand unchanged.
10. The analysis matches files and log frames by order; with RAW+JPEG a frame may be logged once or twice per photo
    (9.9 number 4), which the reader counts as one photo within 1.5 s.
11. The commit hooks print style warnings for the comments of the scripts.

### 12.8 Camera test sheet

Build `iso-low-4`, the Disable IBIS variant `build/iso-low-4-no-stabilizer.BIN`, sha256
`979437983b7359d4d8c5698c1405f98b4c6b6b7cfa2b851c202cfbacd37feb40` (standard build: `9f77312a9591208d6dbd4ceb29348f9990afc92c5c842100bc35cbfd98d09a2b`). A card, a lens whose aperture the camera sets, LED light, a lamp you can aim at,
about 20 minutes. Nothing is read or written down: the files and the log hold every value.

Rules for every photo, because the lamps flicker: the shutter speed number is **60 or lower** (1/60 s or slower); the
camera rests on a table or is held still. **Set the ISO directly before each burst**, also when it is already right
(it saves the log). A burst is **5 frames**: hold the shutter button down for five shutter sounds.

Keys: ▲ ▼ ◀ ▶ are the arrow pad, OK its center button. "To live view": press **MENU** until the monitor shows the
live picture. "**Set ISO to X**": **OK**, ▲ or ▼ until the ISO item is selected (its strip reads AUTO LOW 200 250 …),
◀ or ▶ to X, **OK**. If the Super Control Panel opens instead: arrows to the ISO cell, **OK**, then the same strip.

**If the camera hangs** (the card lamp stays on for more than 30 seconds, or ON/OFF does nothing): take the battery
out and put it back, copy the card (step 11), and flash the pinned build (the line "Go back" below). Stop there.

Before the flash, card in the computer (the first line empties the photo folder and removes the old log):

```sh
rm -f /Volumes/Untitled/DCIM/100OLYMP/* /Volumes/Untitled/EPM2LOG.BIN
epm2flash iso-low-4-no-stabilizer 979437983b7359d4d8c5698c1405f98b4c6b6b7cfa2b851c202cfbacd37feb40
```

| # | On the card after the step | Do | Expected | Another result means |
|---|---|---|---|---|
| 1 | Nothing yet: the log is On, RAW+JPEG and single frames are set | **MENU**, ▶ (SETUP), **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Debug Log**, ▶, ▲ or ▼ to **On**, **OK**; to live view. **MENU**, ▶, **OK**, ▼ to the wrench tab (**Setup Menu**), ▶, ▲ to **Firmware**, **OK**; to live view. **OK**, ▼ to the image quality item (its strip reads RAW LF LN MN SN …), ▶ to **LF+RAW**, **OK**. **OK**, ▲ or ▼ to the drive item (its text reads Single), ◀ or ▶ to **Single**, **OK** | Debug Log shows **On**. Firmware reads **Body : 1.6  EPM2Mod 2026.12.21** | Another date: the flash did not take. Stop |
| 2 | One LOW photo, its ORF and its JPEG | **MENU**, ▲ or ▼ until the text reads **Set the Aperture and Shutter Speed Manually** (mode M), **OK**. Shutter speed **60**, aperture **F5**, on a scene with no lamp in it. Set ISO to **LOW**: **one photo**. Wait until the card lamp is off | Live view shows **ISO LOW**. The card lamp goes off within a few seconds and live view comes back | The card lamp stays on: a hang, see above |
| 3 | Nothing new: the photo of step 2 is seen | Press the playback button. Press **INFO** again and again until the first screen comes back, looking at each. Press the playback button again | One screen shows the photo's data in two columns; its ISO reads **ISO LOW** | It reads ISO 100: the playback text does not work. Go on |
| 4 | A burst at **LOW** and a burst at **200**, both in M at 1/60 s F5, on the scene of step 2 | **OK**, ▲ or ▼ to the drive item, ▶ to **Sequential H** (the second icon), **OK**. Set ISO to **LOW**: burst. Wait until the card lamp is off. Set ISO to **200**: burst. Wait | The card lamp goes off and live view comes back after each burst | The card lamp stays on: a hang, see above. The pictures are white or black: another F number, and both bursts again |
| 5 | A burst at **200** and a burst at **LOW** in A, one scene, one aperture | **MENU**, ▲ or ▼ until the text reads **Set the Aperture Manually** (mode A), **OK**. An aperture at which the shutter speed number at ISO 200 is 60 or lower. Set ISO to **200**: burst. Wait. Set ISO to **LOW**: burst. Wait | The shutter speed number at LOW is about half of the one at 200 (60 and 30). Both look equally bright | A number above 60 at ISO 200: a higher F number or a darker place, and both bursts again |
| 6 | A burst at **200** and a burst at **LOW** in A with a lamp that is on in about a quarter of the picture | Stay in A. Aim so that the lamp fills about a quarter of the picture. Set ISO to **200**: burst. Wait. Set ISO to **LOW**: burst. Wait | The shutter speed number is 60 or lower in both | Above 60: a higher F number or a step back, and both again |
| 7 | Nothing new: a LOW and a 200 photo are seen in every display | Press the playback button: the last photo (LOW) shows. Press **INFO** again and again until the first screen comes back. Press ◀ five times: a 200 photo. **INFO** through every screen again | The two-column screen reads **ISO LOW** for the LOW photo and **ISO 200** for the 200 photo. The other screens show no ISO | ISO 100 for the LOW photo: the playback text does not work. Go on |
| 8 | One JPEG more, developed from the LOW photo | Press ▶ five times: the LOW photo again. **OK**, **RAW Data Edit** (first row), **OK**, **Current**, **OK**, **Yes**, **OK**. Wait for the question **Reset / No**, ▼ to **No**, **OK**. Press the shutter button halfway | The camera works for some seconds and then asks Reset / No | An error message in place of the question: the development failed. Go on |
| 9 | One photo with ISO Auto, the lamp filling the picture | **MENU**, ▶ (SETUP), **OK**, ▼ to the gears tab, ▶, ▼ to **E. Exp/ISO**, ▶, ▼ to **ISO**, ▶. Look at the list. ▲ to **Auto**, **OK**. To live view. The lowest F number, a hand's width from the lamp: **one photo** (a short press) | The list reads Auto, LOW, 200, 250 … and opens with **LOW** selected. Live view shows **ISO-A** with **200** under it | A row without text, or the list opens on Auto: the menu defect of section 5.1 is back. A number below 200, or LOW: ISO Auto uses LOW, which it must not |
| 10 | A movie of five seconds, and one photo after a restart, both with LOW set | Set ISO to **LOW**. **MENU**, ◀ until the text reads **Start Movie Rec**, **OK**. Press the red record button, count to five, press it again. Wait for the card lamp. **MENU**, ▶ until the text reads **Set the Aperture Manually**, **OK**. **ON/OFF**, wait five seconds, **ON/OFF**. **One photo** (a short press). Wait. **MENU**, and to live view | In movie mode live view shows **ISO AUTO**. After the restart it shows **ISO LOW** | ISO LOW in movie mode: go on, the log and the movie show what it used. Another ISO after the restart: the setting was not kept |
| 11 | The files on the host | **ON/OFF**. Card into the computer, then the two lines below | | |

```sh
scp /Volumes/Untitled/EPM2LOG.BIN /Volumes/Untitled/DCIM/100OLYMP/* USER@HOST:/path/to/epm2-tools/build/fw-test/iso-low-4/
diskutil eject /Volumes/Untitled
```

Go back: `epm2flash snap-focus-no-stabilizer 8815ec188343e6f8de99e13e2fc810b22c8890eb755d4e7db4389763e9b820c6` (the
pinned build).

### 12.9 Reading the run

```sh
uv run epm2mod log build/fw-test/iso-low-4/EPM2LOG.BIN --json > build/fw-test/iso-low-4/log.json
uv run python experiments/2026-12-04-iso-low/scripts/read_iso_log.py build/fw-test/iso-low-4/log.json
uv run --group research python experiments/2026-12-04-iso-low/scripts/analyse_iso_frames.py build/fw-test/iso-low-4 build/fw-test/iso-low-4/log.json
```

The last lines of each, VERDICTS, are what the pin needs, one line each:

| Pin question | Step | Verdict line |
|---|---|---|
| No hang | all | analysis: "Files: no hang seen: each of the N photos has its ORF and its JPEG. Sets: …" (the sizes of the bursts) |
| Exposure, LOW against 200 in A: +1 stop | 5 | analysis: "Exposure, LOW against ISO 200 in A: +1.00 stop" |
| JPEG brightness, LOW against 200 in A: equal | 5 | analysis: "JPEG, LOW against ISO 200 in A: … as bright" |
| RAW gain, LOW against 200 in M: +0.33 stop | 4 | analysis: "RAW, LOW over ISO 200 at equal exposure: … as expected: … a third of a stop MORE" |
| Clipped fraction with the lamp | 6 | analysis: "Highlights with a lamp in A" |
| Tags | all | analysis: "Tags at LOW" (646, GainControl 0, 0x0500), "Tags at ISO 200 and above" |
| ISO Auto never under 200 | 9 | log: "ISO Auto: never under 200" |
| Movie | 10 | analysis: "Movie file"; log: "Movie mode: LOW is not used" |
| Power cycle | 10 | log: "Power cycle: LOW is kept" |
| Playback event | 3, 7 | log: "Playback text: the viewer showed LOW N times" |
| RAW Data Edit | 8 | analysis: the developed JPEG against the camera's; log: "RAW Data Edit of a LOW RAW" |

Paths are from emulator runs on this image: the live control's items from WB down (drive, aspect, image quality with
RAW LF LN MN SN LF+RAW, movie quality, flash, …, ISO with AUTO LOW 200 …) (`results/play/live-control.png`); the
RAW/JPEG menu with RAW Data Edit first and JPEG Edit second; RAW Data Edit's screens; INFO in playback; every menu
screen equals `iso-low-2`'s (crawl, 12.5), so the Debug Log row, the Firmware row, Custom Menu E's list and the top
menu's texts are those of the runs of 9.10 and 10.7. Not from the emulator: setting the shutter speed and the
aperture (no lens in the lab), the record button, the playback button, a burst, and what the photos look like.

## 13. A LOW with ISO 200's sensor gain, without the hang: deep dive, 2026-12-09

Research only. No build was made, and nothing was flashed. The shipped LOW (`iso-low`, `iso-low-play`, the 2013
design of the E-P5 and E-PL6) stays pinned. The goal is a LOW that costs one stop of highlight room, not 1.33.
Labels as before: **V**, **I**, **U**.

### 13.1 What the stock still recording does with the tone flag

`0x7E7106B9` makes the frame ISO, the digital gain and the tone flag (V listing, read again today):

| Branch | Frame ISO | Effect |
|---|---|---|
| Mode 1 (ISO BKT down) | context +16560 − +16498, then raised to 1536 if lower (`cmp 1536; bge`) | never under ISO 200 |
| Mode 2 (ISO BKT up) | +16560 + +16498, at most 3328 | above ISO 200 |
| Else | +16560 | the ISO setting |

- d = frame ISO − sensor value. When d ≥ f − 1, d becomes d − f. The digital gain is 256 × 2^(d/256), written to
  context +4358 and record +120 (V).
- The tone flag (+4484) is 1 when the frame ISO is 1535 or more, else 0. Only flag 1 adds f to the level at +5730 (V).

So on the stock firmware a capture never has tone flag 0. The ISO lists start at 200, ISO Auto stays at 200 or
more, and ISO BKT never goes below 200. Curve set 0 and the flag-0 path of the development only run for LOW (I: the
three branches are V; that no other caller sets +16560 under 0x0600 is not read).

On the 2013 LOW the flag-0 frame has d = 0, so the gain is exactly 256. **`iso-low-3` gave the pipeline a
combination it never gets on any E-PM2 path:** tone flag 0 with gain 322 (1.26) and the level raised by 85 (V by the
formula, with sensor value 0x04AB and frame ISO 0x0500).

### 13.2 The preview finding, read again

Section 11.1 found that the six previews of `iso-low-3` were developed without the 1.26 gain. With 13.1 this is a
fact about the flag-0 path. It looks like it never applies a capture gain, since the stock firmware never needs one
there (I). Two consequences follow:

- Any design that keeps the 646 curves for LOW and counts on the digital gain makes a JPEG 0.33 stop too dark. That
  is true even without the hang.
- The digital gain is the wrong tool for this. Olympus did not use it either.

### 13.3 How Olympus made the 2014 LOW

From `BODIES.md` 3.2: the E-M10 and E-PL7 carry a curve that reaches 472 at **512**, and no 646 curve. The
SensorCalibration of their LOW files is 512 (V files and bytes). On the E-PM2, SensorCalibration's second number
is p of the frame's curve set. The stage routine `0x7E562715` reads it through `0x7E576180`, the same curve search
that f uses (V callers). So **a flag-0 curve set with p = 512 gives the right picture and the right
SensorCalibration (512, Olympus's own number) by stock code.** No SCAL is needed, and no digital gain.

### 13.4 The E-PM2's curves

Every 256-entry curve in block 0 from 0 to 1023 was scanned, and its p was taken where it reaches 472 (V script,
the image of the pinned lineage):

- 153 curves. **None has p = 512.** The nearest are 496 to 550 (0x7E7541BC, 0x7E7553BC and others). Their shapes
  differ, and they belong to other pairs.
- Set 0 against set 1, the four pairs the development uses: 646/256 = 1.34 stop (the curve f is made from), 646/322
  = 1.00, 645/358 = 0.85, 646/322 = 1.00. So only the first pair is 1.33 stop apart. The other three are about one
  stop apart already (V numbers; what each curve does: U).

### 13.5 f is computed at every call

`0x7E550957` (10 callers, among them the offset function, ISO BKT, still recording and the stage routine) calls
`0x7E550D48`. That function searches the first curve of each set every time (V). Replacing set 0's first curve
changes f, and with it the sensor value of **every** ISO (sensor value = Sv − f). A new set 0 needs f held at 341.
That is the firmware's constant on both of the owner's bodies and on the E-PL5, E-PL6 and E-P5 (V, 10.1).

### 13.6 Why `iso-low-3` hung: the causes, ranked

1. **The new pipeline data of 13.1 (most likely).** Tone flag 0 with gain 1.26 and level +85 is data that no E-PM2
   capture ever had. The preview shows that the flag-0 path treats it differently from the flag-1 path. A step that
   uses the gain or the level to size or check an image-engine job can wait for ever on a job that never completes.
   The card-write sign stayed on with no restart, which fits a wait (I). The reader of the gain was not found:
   +4358 is only written by name, and is read as part of the block at +4352 (V: no direct load of +4358 in the
   listing).
2. **SCAL** (11.4), new code in the image task. It is short, has no loop and returned the stock number. Second.
3. **The changed log routines.** They ran at every start before the burst. Third.

A design that gives the pipeline only stock-shaped data removes cause 1 and needs no SCAL. That is 13.7.

### 13.7 The design: `iso-low-5`

| Piece | What | Why |
|---|---|---|
| Sensor value | ISO 200's (0x04AB) at LOW: `iso-low-3`'s ISOOFF rule | one stop more light on ISO 200's gain |
| Frame ISO for the gain | equal to the sensor value at LOW, so d = 0, gain 256, tone flag 0, level + 0 | the pipeline sees what the 2013 LOW gives it |
| Set 0 curves | at the start, the four set-0 pointers of the curve table (RAM 0x602AC300) point at RAM copies of the set-1 curves stretched one stop: c(i) = set1(i / 2), the odd entries interpolated | flag-0 frames are developed one stop under ISO 200, as the E-M10's 512 curve does |
| f | `0x7E550957` returns 341 | keeps every other ISO's sensor value |
| SensorCalibration | stock code, which then gives 512 | no SCAL |
| GainControl | `iso-low-3`'s two sites (4 B) | None at LOW, as on the E-M10 III |

Size: about 80 B of code for the copy at the start and 6 B for f. The copies need **2 KiB of free RAM**, four
curves of 0x200 B. No free RAM area of that size is recorded in this project yet (U). That is the first thing to
find, and the blocker for building it today.

Not in the design: an Olympus curve copied from another body. The copies are made at run time from the user's own
firmware, so nothing derived from Olympus data goes into the repository.

Open points before a build:

1. Whether the frame ISO 0x04AB at LOW changes EXIF ISO or a noise-reduction table index. Today LOW's EXIF ISO
   reads 100 from the setting. The correction-row lookup clamps at 0x0500 (V, 10.1). Read before building.
2. Whether anything but the development reads set 0, such as live view, movie or ART (U). In live view a LOW frame is
   not a still, so its brightness is not affected by the still curves (I).
3. Free RAM for the copies, or another way to get four curves one stop up. One candidate is a shift by the image
   engine's input gain. Whether a gain under 1.0 works is U.

### 13.8 Why no build is made today

Rule 11.6 asks a capture-path build to change one thing per flash. It also asks for a burst run in a harness with
the log On, and the task and readers of every changed site. 13.7 changes four sites, and two of its inputs are U:
the free RAM, and the readers of the frame ISO. A build now would repeat the error of `iso-low-3`, too much unproven
at once.

The order that keeps each flash to one cause:

| Step | Build | One question | What separates it |
|---|---|---|---|
| A | none: `iso-low-2` (`2ff97f0b…`), LF+RAW, one single LOW frame and then a burst of 6, Debug Log On | Does the 2013 LOW hang with JPEGs in a burst? (11.5 step 1) | a hang: the fault is older than `iso-low-3` |
| B | `iso-low-5a` = the pinned build + the ISOOFF rule + frame ISO = sensor value at LOW (two sites, no SCAL, no new curve) | Was cause 1 the hang? | no hang, RAW one stop over ISO 200's at the camera's exposure, JPEG 0.33 stop dark (expected, 13.2): cause 1 confirmed and avoided |
| C | `iso-low-5` = B + the stretched set-0 curves + f held at 341 | Is LOW's JPEG as bright as ISO 200's, with 1.0 stop less highlight room? | the measurements below |

How C proves the highlight gain, with no lamp needed:

- An evenly lit wall in M. LOW and ISO 200 at the same aperture, LOW one stop slower. Then a series that brightens
  the wall by 1/3 stop per frame up to clipping, at both settings.
- In the RAW (green plane above black), the frame where LOW first clips must be 1.0 stop (±0.1) before ISO 200's.
  `iso-low-2` gives 1.33.
- LOW's RAW must equal ISO 200's RAW when both get the same exposure (±0.05 stop). `iso-low-2` gives +0.34.
- LOW's JPEG mean must equal ISO 200's at each pair's own metered exposure (±0.1 stop).
- SensorCalibration must read 512, and the maker note 0x0201 must start with 1195 at LOW.

The camera sheets of B and C are written when each build exists. The way back is the pinned build.

### 13.9 What remains unknown

- The reader of the digital gain in the development (the block at +4352), and whether a flag-0 frame with
  gain ≠ 256 waits (13.6, cause 1).
- Free RAM for four curves (13.7).
- What curves 2 to 4 of each set do, and whether stretching all four is right. The E-M10's other curves were not
  read.
- Every other reader of the frame ISO at +16560.

### 13.10 Second pass, 2026-12-09: the space, the readers, and step A

**Space.** The gap 0x7E4C9800–0x7E4FE000 between the kernel and segment 1 is RAM that no boot copy loads, no clear
loop writes and no stack uses (`experiments/2026-11-15-log/NOTES.md`, "Which RAM": V static and V emulator). Three
parts of it run on the camera:

- the film blocks 0x7E4D1000–0x7E4F6800;
- the card runner 0x7E4F6800–0x7E4F7198;
- the log 0x7E4F9000–0x7E4FD2C0.

**0x7E4F7198–0x7E4F9000 (7,784 B) is unused,** and so is 0x7E4C9800–0x7E4D1000 (30 KiB). Four curves need 2 KiB, so
the curves fit at 0x7E4F7200 through the uncached alias 0xBE4F7200. Whether the image engine reads the cached or the
uncached alias is U; the curve table today holds flash addresses.

A smaller scheme may do. Only pair 1 is 1.33 stop apart (13.4). On the camera the 2013 LOW JPEG matched ISO 200's
within 0.03 stop with all four set-0 curves in use (camera log 2026-12-05), so curves 2 to 4 do not set the JPEG's
brightness (I). Then one shifted curve of 512 B is enough. That is to be confirmed by the reader of the table, which
was not traced.

**Readers of the frame ISO (+16560), the sensor value (+16556) and the gain (record +120).** These are the direct
loads in the listing (V):

| Site | Function | What it does with the value |
|---|---|---|
| 0x7E7106CF, 0x7E7106E9, 0x7E710701 | still recording 0x7E7106B9 | d, digital gain, tone flag (13.1) |
| 0x7E710693 | the same caller | the frame ISO is also written to +5730, the level |
| 0x7E71A9F8 | **REC VIEW pre** 0x7E71A9A5 | its own gain: d = frame ISO − sensor value; when d ≥ 255, d − 256; gain 2^(d/256) into record +120. Stock ISO 200: d = 341 gives 85, so a gain of 1.26. 2013 LOW: 0, so 1.0. `iso-low-3` LOW: 85, so 1.26, the same as stock ISO 200's |
| 0x7E7190C1 | REC PRECON art 0x7E7190AE | frame ISO into record +122, gain 256 |
| 0x7E71750F, 0x7E71760B, 0x7E71703A (and the write at 0x7E717056) | REC MULTIEXP | multiple exposure: frame ISO and sensor value into its own block |
| 0x7E5A5D53 | 0x7E5A5D16 | frame ISO into a record at +62 (reader U) |
| 0x7E689444 | the api range | frame ISO returned to a caller (U) |
| 0x7E71ACA6 | REC VIEW | frame ISO into its parameters |
| 0x7E70AD1D, 0x7E711FC3, 0x7E7160B2, 0x7E716F06, 0x7E718CF5, 0x7E55FF80 | development set-up, REC EXT, MULTIEXP and others | the sensor value |

- The capture's writer of +16560 is not a direct store: only multiple exposure (0x7E717056) and a segment-2 loader
  (0x7E941FB8, RAW Data Edit by its neighbours) store it by name. The capture fills it through a block copy (U).
- Rec View treats `iso-low-3`'s LOW like stock ISO 200, so Rec View is not the new data shape of cause 1.
- The reader of the digital gain in the development (the block at +4352) is still not found.

**Is `iso-low-5a` safe? Not settled, so it is not built.** Its plan was "frame ISO = sensor value at LOW", which
needs the capture's writer of +16560. That writer is a block copy whose source was not found, and the frame ISO has
at least six other readers (the table above). Changing it would change data for all of them. The other way to get d
= 0 is a byte change inside 0x7E7106B9's branch, and no 2-byte form of it was found that only clears d. It needs a
jump to new code, so a third site. Either way, 5a would not be the one-change flash that 11.6 asks for until the
block copy is found.

**Step A is covered by the release test.** Run 2 of the release test shoots ISO LOW in RAW+JPEG with a burst on
myset-panel-7, which has `iso-low` and `iso-low-play` (the 2013 LOW). Its result answers 11.5 step 1: does the 2013
LOW hang with JPEGs in a burst? No separate `iso-low-2` flash is needed. Read that run's log and files when they
exist.

**Next desk steps, in order:**

1. Find the block copy that fills +16550…+16562 for a capture (from 0x7E59FED0 backwards: its source is the
   exposure result, so the frame ISO comes from there or from the ISO setting).
2. Find the reader of the curve pointer table at RAM 0x602AC300 (set selection by the tone flag) and whether it
   reads all four curves for a still JPEG.
3. Then choose: shift one curve (512 B) or four (2 KiB) at 0x7E4F7200, with f held at 341.

### 13.11 Third pass, 2026-12-09: the candidates, and what blocks them

**The frame ISO and the curve table (V listing).**

- A capture's frame ISO (+16560) is copied by 0x7E5A6DBA from the capture control block (+744 +146). The sensor value
  (+16556) comes from the exposure result.
- So making "frame ISO = sensor value" would change data for the six readers of 13.10. That plan is dropped. GTAIL
  (below) makes the frame's digital gain 256 instead, at the end of 0x7E7106B9.
- 0x7E7106B9 runs only for captures; RAW Data Edit takes the other branch (0x7E71055F). Only LOW gives tone flag 0
  there (13.1). So GTAIL changes nothing on a 2013 LOW frame and nothing at ISO 200 and above.
- The class routine 0x7E7107C9 (and ISOFRM's log record) runs only when context +4658 is 0 (0x7E71066C). Some
  captures skip ISOFRM, which explains doubt 3 of 10.8.
- The development's curve pointers are in a segment-1 table at 0x7E78B39C (set 0 curve 1, then set 1 curve 1, …;
  read through 0x7E56B732). The p cache (0xA0750740, 12 B per curve, filled once from the .data copy at RAM
  0x602AC300) is separate. The cache is refilled when the entry looked up is 0 (0x7E5760BC).
- Cached or uncached alias: the stock pointers are 0x7E… addresses of RAM-loaded segment 1, so the engine takes
  that form. MKC writes through the uncached alias 0xBE4F7200 and the tables point at 0x7E4F7200 (I).

**Curve: one, not four.** Only pair 1 is 1.33 stop apart (13.4), and the 2013 LOW JPEG matched ISO 200's with all
four set-0 curves. So only set 0's first curve is replaced (512 B).

**What was written.** `gen/iso-low-5/isolow5.s` and `gen/iso-low-5/mkspec.py`, for two specs on myset-panel-7:

| Spec | Pieces | Size |
|---|---|---|
| `iso-low-5a` | ISOOFF (iso-low-3's sensor rule, camera-run), GTAIL (gain 256, +4486 0, +5730 = +5728 for tone flag 0) | 80 B |
| `iso-low-5` | the same, plus MKC (builds the curve once, at the first exposure calculation; clears the cache entry), f held at 341 in place at 0x7E550957, two table words to 0x7E4F7200 | 197 B |

Both assemble, disassemble as written, and fit the `sdk api` handler p33 (350 B).

**Both fail the load-order check, so neither was built.** `epm2mod build make` refuses them (V):

- 0x7E69553A (segment 1) jumps into segment 2. exp_cal_still runs in live view, so this is the **unsafe** row of
  `docs/dev/load-order.md` §2.
- 0x7E7107C1 (segment 1) jumps into segment 2, on a capture path. Safe by inference, but the hard check fails it.
- 0x7E78B39C and 0x7E8DC7C0 (`iso-low-5` only) point at RAM that no load fills. MKC fills it at run time, before the
  first LOW still (I).

The code has to be in early-loaded space. What is left there (V, `tools/freespace.py area`):

| Place | Free |
|---|---|
| 0x7E880FDC–0x7E881000 | 36 B |
| 0x7E880FAE | 2 B |
| the ISO log area | 10 B |
| the offset function's own body: its first 5 B become the jump, the rest is dead | 27 B |
| 0x7E69E92A (the debug dispatcher) | 69 B, NEEDS-DECISION: its one caller is the debug shell command at 0x7E69E772 ("already on/off/info") |

ISOOFF fits in place in the offset function (29 B, with its tail of 25 B elsewhere). With GTAIL (35 B) that is 89 B,
more than the 36 + 2 + 10 B that are free.

**Ways forward. Each needs a decision, not the camera:**

1. Reclaim the 69 B of the debug dispatcher 0x7E69E92A, whose only caller is a debug shell command. Then iso-low-5a
   fits in early space: ISOOFF in place, its tail and GTAIL in 0x7E69E92A and 0x7E880FDC.
2. For iso-low-5, put MKC in segment 2 and call it from an entry of segment 3's constructor table (the load-order
   doc's way for start code). Accept, as a named case, the two segment-1 data pointers into RAM that MKC fills before
   any LOW still. The hard check fails them, and the doc says such a case goes to the owner.
3. Or shrink the ISO log routines of `iso-low-play` (300 B in segment 1) to make room. That changes a released
   feature's records.

**Diagnostic build `iso-low-5d` (built, all checks pass).** It is `iso-low-3` with the offset function left stock:
the hung build minus the never-seen gain data (cause 1 of 13.6), on `iso-low-3`'s old base.

- Generator: `scripts/mkspec_iso_low5d.py`. Spec `data/specs/iso-low-gain-d.json`.
- Disable IBIS sha256 `d14be6d2b6b1fcf7028868ff898da23611df47eefa7519b0ab777e6a5eabac05`; standard
  `f0c3b2f2646b80a114cd7884ab5224972f25eccf985d1b9fe379f59350f271b8`.
- Checks: boot-test PASS, update-path-test PASS, hookcheck exit 0 (no new transfer).
- One flash answers cause 1. With LF+RAW, one LOW frame and then a burst of 6:
  - no hang means cause 1 was the hang;
  - a hang means SCAL or the log routines.
- It is only worth a flash if option 1 or 2 is taken. Otherwise the new design does not depend on its answer.

`tools/freespace.py` changed: two specs that both expect non-stock bytes at a place are in-place edits of other
specs' output, and do not collide. Before the change the build ids made every older ISO LOW build fail to build;
`iso-low-3` builds again with it. The selftest passes. A ledger row lists `iso-low-gain-d`.

**Release plan.** Not changed. The plan follows the release build, and no ISO LOW candidate on the release lineage
exists yet. When one is built, `release plan` regenerates the plan for it, with the ISO rows of the coordinator's
list (13.8's criteria and the stepped wall series).

### 13.12 Fourth pass, 2026-12-09: iso-low-5a and iso-low-5 built, all code in segment 1

The owner's rules for this pass: all code in segment 1, no exception to the load-order check, no removal of factory
commands. The Olympus exposure debug code and its strings (0x7E69E299 to 0x7E69EEAF, 0x7E7DF7EA to 0x7E7DFD18) are to
be given back, so nothing new goes there.

**Free segment-1 space on the release build** (`tools/freespace.py area`, myset-panel-7 specs):

| Area | Free | Verdict |
|---|---|---|
| 0x7E880F5C–0x7E881000, the 0xFF tail | 36 B at 0x7E880FDC, 2 B at 0x7E880FAE | USABLE-CODE; too small |
| 0x7E7DF7EA–0x7E7DFD18 | 612 B | not used: the owner reverses its reuse |
| 0x7E69E9EA–0x7E69EEAF | 2 B | full |
| 0x7E50C46E–0x7E50C517 | 169 B | rejected: called at 0x7E50A323, in the sleep routine that the SRAM code calls (V operand scan) |
| 0x7E7D6717–0x7E7D71FD | 2,790 B | **used**, see below |

**The chosen area: 0x7E7D6717–0x7E7D71FD.** It holds parameter strings of the api_tft_* functions (Set_Color_OSD,
Get_Area_OSD, Paste_Area_OSD, Clear_Area_OSD and more) whose print code is not in the firmware. It was checked by hand
(V):

- no code operand in the range (every 10-digit immediate of `build/map/linear.txt`);
- no word holding an address of the range in any of the four aliases;
- outside every known write range;
- the strings just before and after it (0x7E7D66FB, 0x7E7D71FD) are loaded by their own addresses (0x7E68CFBA to
  0x7E68CFFA).

The ledger row in `tools/space-ledger/candidates.tsv` is now "checked". The builds carry `first_code`, so the flash is
the area's first code test.

**The design as built** (`gen/iso-low-5/isolow5.s`, `gen/iso-low-5/mkspec.py`):

- **ISOOFF:** the sensor rule of iso-low-3, which ran on the camera. Reached by a jump at 0x7E69553A, segment 1 to
  segment 1.
- **GTAIL:** at the end of 0x7E7106B9 (jump at 0x7E7107C1). For tone flag 0 it sets the digital gain to 256, +4486 to
  0 and +5730 to +5728, which are the 2013 LOW frame's values. For tone flag 1 nothing changes.
- **MKC (iso-low-5 only):** it runs from ISOOFF, so in segment 1, before any still.
  - It builds ISO 200's first curve one stop up in RAM at 0x7E4F7200, with a ramp to 1023 from entry 128.
  - It keeps a copy that is already there.
  - At run time it points the development's table word 0x7E78B39C at the copy, and fills the stage routine's own p
    values: 0x6050E088 = 512, 0x6050E08A = 256, 0x6050E084 = 1. Only that routine reads them (V listing), and it
    gives SensorCalibration from them.
- **No static pointer into RAM, f unchanged.** The p cache and f keep the stock curves, so f stays 341 and the
  start-up is unchanged.
- **An earlier variant held f at 341 in place.** Its start-up ran fewer soft-float calls (S-ROLC 122 → 8), so the
  boot-test failed: a standard build may not declare start-up differences. That variant was dropped.

**Results** (V):

| Check | iso-low-5a | iso-low-5 |
|---|---|---|
| Code | 80 B | 228 B |
| free-space check | PASS | PASS |
| boot-test, both variants | PASS | PASS |
| update-path-test, both variants | PASS | PASS |
| hookcheck | exit 0, 62 transfers, 0 new | exit 0, 62 transfers, 0 new |
| sha256, standard | `ca683b4f4725e38a20590a8fb931f71941d11db01bb7c77556238b388fa2a070` | `044f7331d096e08db12a120a6ae834990c123fb490b57b2b2fb0283a0ac99ffa` |
| sha256, Disable IBIS | `5f12aade001321681058794ef9ec6e0bb0cdefe5d07970d7ee2666097b6632c4` | `7f4012f781b8050258b87cdffb7f73e6b701978a9b6af16a4b67cbe9ef7fc83f` |

**Lab proof of MKC** (`scripts/mkcproof.mjs`, iso-low-5 Disable IBIS, 3 s of lab time):

- ISOOFF and MKC ran 19 times each. The copy was built once and found again after that.
- The table word reads 0x7E4F7200, and p0 512, p1 256 with the flag 1.
- The copy at entries 0, 16, 32, 64, 128, 255 reads 0, 276, 472, 690, 893, 1023. ISO 200's curve at 0, 8, 16, 32, 64
  reads 0, 276, 472, 690, 893. So c(2i) = ISO 200's c(i): p 512, and the ramp ends at 1023.
- GTAIL ran 0 times: the lab takes no capture.

**Not run:**

- The menu crawl. No spec touches a menu byte, and the Firmware label is the one expected difference.
- A capture of any kind, so GTAIL and the development's reading of 0x7E78B39C (I) are proven only by the camera.

The camera sheet is `build/iso-low-5/SHEET.md` in the main checkout: 5a first, 5 only if 5a passes, with the
criteria written before the run.

### 13.13 Rebased onto myset-panel-8, 2026-12-09

myset-panel-8 (branch `feat/exp-restore`, commit ce94a4b1) gives the console and sdk api commands back and moves
iso-low-play's log code to 0x7E799A27 and further. The ISO LOW specs touch none of its areas:

- the api_tft strings at 0x7E7D6717;
- the offset function at 0x7E69553A;
- the end of 0x7E7106B9 at 0x7E7107C1.

The merge needed no change but the base and the labels: iso-low-5a is 2027.01.12 and iso-low-5 is 2027.01.13, after
panel-8's 2027.01.11.

| Check | iso-low-5a | iso-low-5 |
|---|---|---|
| free-space check | PASS | PASS |
| boot-test, both variants | PASS | PASS |
| update-path-test, both variants | PASS | PASS |
| hookcheck | exit 0, 93 transfers, 0 new | exit 0, 93 transfers, 0 new |
| sha256, standard | `3a1bc1448101d0b7636a242a3c42688f6bff8eb4d0dcb8eb24c657075b149ce3` | `ab475f7de2a56fba2ac965bb7b135f0b09051689e067763dc0735138942befff` |
| sha256, Disable IBIS | `f803af98309ab9a55c88413e203359fee8f8764ee1f800780506720506403d96` | `fe2bea5e257fb8d628e9961a34d701dfb3be425c6f658d54fc98c73754cf85a3` |

The emulator proof (`scripts/mkcproof.mjs`) gives the same result as 13.12: the copy was built, the table word reads
0x7E4F7200, and p0 is 512 and p1 256.

### 13.14 Rebuilt on the newer myset-panel-8, 2026-12-09

The exp-restore work changed panel-8 after ce94a4b1. It is now `feat/exp-restore` commit ea3062b8: Disable IBIS
`2aa7a0016bc3c07aa6076df4a2b16d3eceb39f547c57c96f53599a1b48ce225c`. Merged with no conflict. The ISO LOW specs come out
byte for byte as before; they touch neither the new pool 0x7E7D8BED–0x7E7D8E54 nor the GUI print routines that went
back to stock.

| Check | iso-low-5a | iso-low-5 |
|---|---|---|
| free-space check | PASS | PASS |
| boot-test, both variants | PASS | PASS |
| update-path-test, both variants | PASS | PASS |
| hookcheck | exit 0 | exit 0 |
| sha256, standard | `0b2f54beb2e347e90db346439d632d48b201ab7106e62a2a520c35731d6fe250` | `b2eddd266ccf839bed1937660571aa9acacc28f2474ef550b55f737f3df58168` |
| sha256, Disable IBIS | `e07d560b46238825d5dbf96f54aca7b7fc706098db8e85e01303a2151d2c19e4` | `8410146ec78e957e3fcfeefd0b2154c7ff32ec4aae03e362db35a2f04ac00449` |

The emulator proof gives the same result as 13.12.

### 13.16 Release run 4b: the LOW JPEG is dark, and why; `iso-low-6`, 2026-12-10

Section 13.15 is on branch `test/iso-low-5a`; this section follows it.

**What the camera showed (V, release run 4b, `iso-low-5`, files local in `build/fw-test/release-test/run4b/`).**
The RAW is right: LOW gets one stop more light on ISO 200's sensor value, SensorCalibration reads 512. But at metered
exposure the LN JPEG at LOW is 0.67 stop darker than at ISO 200 (centre green, sRGB decoded; PC090055 against
PC090056).

**Cause (V by the camera data, V by the listing).** The JPEG never went through MKC's copy.

- The development picks its curve through 0x7E56B790 and 0x7E56B732. The curve table at 0x7E78B39C is a run of
  groups of 32 B. Each group holds four gradation slots, each slot two words: the flag-0 curve (only LOW stills have
  tone flag 0, 13.1) and the flag-1 curve. 0x7E56B790 takes group 0x7E78B39C or 0x7E78B3BC for the standard
  Picture Modes (which one depends on an argument of its caller), and the groups 0x7E78B3DC-0x7E78B4DC, one per
  colour channel, for the ART codes 71-170. 0x7E56B732 takes the slot by the gradation byte and the word by the
  tone flag.
- `iso-low-5`'s MKC changed one word, slot 0 of group 0x7E78B39C. Every slot of every group holds a stock flag-0
  curve about 1.33 stop under its flag-1 partner (p at 472: 646/256, 645/256, 725/288, 498/198 ... 987/393).
- The camera's LOW previews follow the stock flag-0 curve, not the copy. With the mapping curve output -> preview
  learned from each run's own ISO 200 frames, the stock curve 0x7E74EBBC predicts the 5a LOW frames within 0.05
  stop at mid-tones (raw 361, 415, 738), and the 4b frames within 0.25 stop (fewer ISO 200 points there). The copy
  would have given the 4b LOW frame at raw 424 a preview of 139.5; the camera gave 112, as the stock curve does.
  So the frame took another slot or group than the one MKC changed (which one is U: the stock flag-0 curves of the
  other slots have the same shape).
- 5a's -0.18 and 4b's -0.67 are the same fault (RAW +1.02 stop, curve -1.33 stop); the size in the decoded JPEG
  depends on where on the curve the scene sits.

**Fix: `iso-low-6`** (`gen/iso-low-5/isolow5.s` with CURVE6, `gen/iso-low-5/mkspec.py`):

- MKC builds, for all 44 slots of the 11 groups (0x7E78B39C-0x7E78B4FB), the slot's own flag-1 curve one stop up
  (c(i) = s(i / 2), odd entries the mean, the ramp to 1023 from entry 128, as `iso-low-5`), and points the slot's
  flag-0 word at it. LOW frames in every Picture Mode, gradation and ART code are then developed as ISO 200's.
- The 44 copies, 22.5 KiB, go in the RAM gap 0x7E4C9800-0x7E4CF000 (no load, clear or stack, 13.10). No spec uses
  that gap (checked against every spec of this branch, `usb-live-4` and `exp-restore`).
- MKC runs only when the frame's Sv is under ISO 200's (LOW), so a camera at any other ISO never runs it. The last
  slot's word, written last, marks the copies as done; they are built once per start, at the first LOW exposure
  calculation (about 11,000 loop passes, once).
- Everything else as `iso-low-5`: ISOOFF, GTAIL, the p values 512/256 for SensorCalibration, f held by the stock
  curves. 274 B of code in the dead api_tft strings.

**Checks.** Both variants: free-space PASS, boot-test PASS, update-path-test PASS; hookcheck exit 0. Emulator proof
`scripts/mkcproof6.mjs` (Sv forced to LOW at each ISOOFF entry, 3 s of lab time): MKC ran 19 times, all 44 flag-0
words point at their copies, all 44 copies equal their slot's flag-1 curve one stop up in all 256 entries, p0 512,
p1 256.

| | standard | Disable IBIS |
|---|---|---|
| `iso-low-6`, label 2027.01.14 | `6bf548d9f2ab670b171ae1506a80c16186f9da2b4a4c931e6312047b961a3cb7` | `e7993794789461dbbfea77f237044041b7d8c4a7ef8fcc0f2edd5265e2f41be4` |

**Prediction for the camera** (from each run's own ISO 200 frames, I): the metered LN pair at LOW against ISO 200
comes out +0.01 stop (5a's pair: 123.5 against 123; 4b's: 139.5 against 139), so B1 (within 0.1 stop) passes. The
RAW, the highlight cost and SensorCalibration stay as on `iso-low-5`.

**Not checked:** which slot the camera picks (U, and not needed: all are changed); live view and movies at LOW
(not stills, so not flag 0, I); the ART codes at LOW on the camera.

### 13.17 Release run 4c: iso-low-6's LOW JPEG still dark; the cached table write; `iso-low-7`, 2026-12-10

**Run 4c (V, `iso-low-6`, files local in `build/fw-test/release-test/run4c/`).** No freeze. The RAW is as designed
(+0.98 and +1.03 stop at metered exposure, SensorCalibration 512, tone 0, gain 256). The metered LN pair PC090118
(ISO 200, 1/10 s) and PC090119 (LOW, 1/5 s) is -0.31 stop in the JPEG. 13.16 predicted +0.01.

**Correction to 13.16.** The JPEG is not a fixed function of the raw value across frames. Run 4c's ISO 200 frames
give 146 at raw 227 in the metered pair, but 136 at raw 268 in the series. So the cross-frame curve fits of 13.16
were weak evidence. Here each pair is fitted within itself instead: 96 x 72 cells of raw green against JPEG green,
the ISO 200 frame's own transfer H, and the k that best gives H(raw / 2^k) for the LOW frame.

| Pair | build | k fitted (stops) | local k across raw levels | JPEG, centre | predicted with the stock flag-0 curve (k 1.31) | with the copy (k 1.00) |
|---|---|---|---|---|---|---|
| 5a PC090003/04 | no curve change | 1.25 | 1.09-1.29 | -0.19 | -0.23 | +0.03 |
| 4b PC090055/56 | iso-low-5 | 1.39 | 1.21-1.45 | -0.66 | -0.54 | +0.02 |
| 4c PC090118/19 | iso-low-6 | 1.15 | 1.04-1.22 | -0.27 | -0.45 | +0.07 |

The stock flag-0 curve (k 1.31 to 1.33 at every level) reproduces all three within about 0.15 stop. The copy
(k 1.00) reproduces none. So **all three builds developed LOW through the stock flag-0 curve** (V by the fit; the
scatter of about 0.15 stop between scenes is the camera's own frame-to-frame processing, I).

**Why the copy was not used (I, with V parts).**

- The table words the camera could read instead: 0x7E8DC7C0's RAM copy at 0x602AC300 feeds only the p cache
  (0x7E576079 -> 0x7E575F92, V). The film loader's data (card-looks-10, 0x7EE40BDC-0x7EE40CE4) names the group-0
  flag-0 curves 12 times (V); what it does with them at a load is U.
- The CPUs (V, run 4c's log): iso_exposure, where ISOOFF and MKC run, is on CPU 0 only. film_stage, a stage of the
  development, is on CPU 0 (172 records) and CPU 1 (140 records).
- MKC writes the curves through the uncached alias (0xBE4C9800), but the 44 table words through the cached alias
  0x7E78B39C, as `iso-low-5` wrote its one word. A store in CPU 0's write-back data cache does not reach RAM until
  the line is evicted, so a reader on CPU 1 (or the image engine) keeps reading the stock word (I). The emulator has
  no caches, so 13.16's proof could not see this.

**Fix: `iso-low-7`** = `iso-low-6` with the guard read and the 44 table writes through the uncached alias
0xBE78B39C (`.ifdef UNC` in `gen/iso-low-5/isolow5.s`; same size, 274 B, same addresses).

| | standard | Disable IBIS |
|---|---|---|
| `iso-low-7`, label 2027.01.15 | `49c48ea1efb074ad07dee920095d36ca45258698e1f0f4207b160e4652c037b1` | `714c2e66a809bbf36a07f6351f055163d6800a0ea14b2718d437030eab7f2802` |

Checks: both variants free-space, boot-test and update-path-test PASS; hookcheck exit 0; `mkcproof6.mjs` exit 0
(all 44 words and copies right, p 512/256; the emulator maps both aliases to one RAM, so it shows the code, not the
cache).

**Prediction (I).** If the cache is the cause, the LOW JPEG takes the copy: k 1.00 in the in-pair fit, and the
metered LN pair about 0 stop, within the 0.15 stop scene scatter seen above (the B1 limit of 0.1 stop is tighter
than that scatter; compare k from the in-pair fit, not only the centre median). If k stays near 1.3, the cause is
not the cache: next suspects are the film loader's use of the group-0 flag-0 curves at a load, a reader on CPU 1
that still holds the old line in its own cache, and a development path that never reads 0x7E78B39C.

### 13.18 Release run 4 of `iso-low-7`: still dark; MATPTR overwritten; `iso-low-8` and the diagnostic `iso-low-8d`, 2026-12-10

**Run 4 (release-4c on `iso-low-7`, files `build/fw-test/release7/run4/`, local only), V.** Metered LN pair
PC090180 (ISO 200) / PC090181 (LOW), Natural, Gradation Normal: in-pair k 1.22, centre difference −0.41 stop
(stock-curve prediction −0.47, copy +0.07). RAW at equal speed 0 to −0.04 stop; SensorCalibration 512 on LOW, 256 on
ISO 200; shutter count +63 for 63 ORFs; no `@D` difference. The uncached table write did not change the JPEG: the
cache hypothesis of 13.17 is not supported. All four builds (5a, 5, 6, 7) develop the LOW JPEG through the stock
flag-0 curve (k 1.25, 1.39, 1.15, 1.22).

**MATPTR overwritten by `iso-low-6` and `-7` (V, emulator).** stock-films-structure keeps one u32 matrix pointer per
in-place ART code at 0x7E4C9FC0 (`gen/stock-films/structure.py`, MATPTR, read uncached). MKC's slot-3 copy covers
0x7E4C9E00-0x7E4CA000, so after the first LOW calculation the four words hold curve values (`mkcproof6.mjs` on
`iso-low-7`: 0x03E103E1, 0x03E303E3, ...). Effect: the in-place ART codes 79, 71, 72 and 85 read a wrong matrix pointer
after a LOW calculation (I: not seen on the camera; the release runs use Natural). It does not touch Natural's
development. **`iso-low-8`** = `iso-low-7` with the copies at 0x7E4CA000-0x7E4CF800 (still under the film loader's
0x7E4D0000): same code, same size (274 B); `mkcproof6.mjs` exit 0 with MATPTR 0 (stock) after MKC.

**The film loader's 12 references (V, `gen/stock-films/loader.s`).** The words 0x7EE40BDC-0x7EE40CE4 are the
`default` field of the loader's tone operations. A_TONE reads the stock curve at that address as a list of indices and
writes entry k of the film's table into the film block (0x7E4D1000 + 0x3200 i, both aliases). It reads the curve,
never writes the curve table 0x7E78B39C or a stock curve, and runs at a load of a look pack, not at a capture. It
cannot change a Natural frame, so `iso-low-8d` has no record there.

**`iso-low-8d`** (DEBUG, not for release) = `iso-low-8` with Debug Log records (dictionary
`data/logdict/events-739e263bb337e3ae.json`, events 3600-3608) at the three callers of the curve pickers, each hooked on
the 5 bytes after its call (all in segment 1's dead api_tft strings with the rest, 551 B; no early path, load-order
check 0 new transfers). A record is written by log_put before the caller goes on; each record carries its CPU.

| Event | Where | Values |
|---|---|---|
| curve_pick_a, _a2, _a3 | after 0x7E56AF49 `call 0x7E56B790` | the 3 returned pointers; the object's word +20 (mask 1 = tone flag d1, mask 0x800 = the picker's (24,sp): group 0x7E78B4FC); the picker's 4 stack bytes (ART code among them) and the group selector byte +87 |
| curve_pick_b, _b2, _b3 | after 0x7E570306 `call 0x7E56B790` | the 3 pointers; caller bytes 88-90 (ART code, group selector, (24,sp)); byte 92 (tone flag); the 2 other stack bytes |
| curve_pick_c | after 0x7E56A364 `call 0x7E56B886` | the pointer (group 0x7E78B39C, slot 0, by flag); the object's word +20 |
| mkc_table0, mkc_table4 | MKC, after the 44 copies | slot 0's and slot 4's table word, cached alias and uncached alias |

Emulator (V): `mkcproof6.mjs` with LOGPUT gives mkc_table0 0x7E4CA000 / 0x7E4CA000 and mkc_table4 0x7E4CA800 /
0x7E4CA800, once. In `artbkt-test` (RAW Data Edit of an ISO 200 test RAW; PASS) caller A runs twice per developed
frame: Natural p0 = p1 = p2 = 0x7E74E9BC (flag-1 curve), flags 1, ART byte 3; Portra 400 (ART byte 0x4B) and Velvia
(0x4F) the film block's tables (0x7E4D1200, 0x7E4D2200, 0x7E4D3200 and 0x7E4D4400 ...); group selector 0 each time. Callers B and C do not run in the emulator's development, so their records
are first seen on the camera (their reads: caller stack slots and, for C, `(20,a3)`, the object the caller read just
before; registers and the replaced instructions are kept).

| | standard | Disable IBIS |
|---|---|---|
| `iso-low-8`, label 2027.01.16 | `f7c42c2ae52866c4cc3ad657bbb242647d5d5b8c265728bab1d46dbfbc0a5973` | `13327ea685b5fd066f4d4d1fb7e761917838ccbcad548662a5d048a6e136bfc7` |
| `iso-low-8d`, label 2027.01.17 | `94905b3b1eb3acc5fbf79393382edbe55015fae3d7568c01944e810a9c0ccb68` | `48c6b72b2d45a1e92363333aba5ba19c458e6700696e81b63bd5b82f87536c81` |

Checks: both builds, both variants: free-space, boot-test and update-path-test PASS; hookcheck exit 0 (load-order: 0
new transfers); `mkcproof6.mjs` exit 0; `artbkt-test` on `iso-low-8d` PASS.

**The run:** `gen/card-runner/tests/iso-low-8d.src`, release-4c's start, AF Mode MF and metered LN pair
(ORF + JPEG each, as in run 4), then its end. Read the log with `epm2mod log`; the frames are matched by time to the
iso_frame records.

**What each outcome means** (for the LOW frame of the pair; the ISO 200 frame is the control and should show tone
flag 1 and 0x7E74E9BC-type flag-1 curves):

| Observation | Conclusion | Next fix |
|---|---|---|
| mkc_table0 cached ≠ uncached | the table write does not reach RAM as seen by both aliases | write both aliases and flush the line (cache routine of the firmware) |
| A/B/C records for the LOW frame return 0x7E4CA000 + 512 k (the copy), and the JPEG is still dark (k ≈ 1.3) | the picked curve is not what darkens LOW; flag 0 changes another stage too | find what else the tone flag selects; or keep tone flag 1 for LOW in GTAIL instead of replacing curves |
| records return the stock flag-0 curve, timestamps before the mkc record | MKC runs too late for the first LOW frame | build the copies at start, not at the first LOW calculation |
| records return the stock flag-0 curve, after mkc, mask 0x800 set or (24,sp) ≠ 0 | the frame uses group 0x7E78B4FC, which MKC does not patch | patch the 0x7E78B4FC group's flag-0 words too |
| records return a stock curve from another group (ART code 71-170 or selector byte ≠ 0) | Natural on this camera is routed to a group outside slots 0-43 | patch that group |
| copy on CPU 0's records, stock on CPU 1's | CPU 1 reads the table through a stale line of its own cache | invalidate CPU 1's line, or hook the picker to return the copy for flag 0 at LOW |
| tone flag 1 for the LOW frame | the LOW still is developed with the flag-1 curve: the curve table is not the cause | look at the stage that applies p (context +4490) and the digital gain |
| no curve_pick record for either frame of the pair | the camera's still development does not use these callers (the emulator saw A only in RAW Data Edit) | find the capture path's curve read (start from 0x7E56B732's other callers and the image engine's table loads) |
