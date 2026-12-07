# Mysets on the mode screen (GitHub issue #40)

Date: 2026-12-07. A candidate, not flashed. Base build: `myset-button-4` (camera-tested 2026-12-07,
`docs/camera-log/2026-12-06-myset-button-4.md`).

## Acceptance criteria

Written before the build and kept unchanged. Criteria 1, 2 and 11 are the owner's refined form of 2026-12-07 (one
row; the Mysets in place of iAUTO; the entry says which Myset it is). "Lab" is the emulator, "camera" the owner's
run of the sheet (section 10).

| # | Criterion | Test that proves it |
|---|---|---|
| 1 | One menu row, Off by default, near the Myset button rows. When On, the mode screen (MENU from live view, or the mode icon) offers the saved Mysets in place of iAUTO; choosing one loads it (mode codes 53–56). A never-saved Myset is never loaded. When Off, the mode screen is stock | Lab: the row's screen and its value after a start with an empty store; with the row On, MENU, the iAUTO position, OK gives dial 53–56 (`tag:9954`); with no Myset saved it gives iAUTO (49). Camera: sheet steps 3–6 |
| 2 | Four Mysets are reachable that way | Lab: four saved Mysets, each chosen from the mode screen, dial 53, 54, 55, 56 |
| 3 | Fewer presses than scrolling the ART entries in the Super Control Panel, and no long hold | Press count from live view, written in section 4 and checked in the sheet |
| 4 | The Myset brings its own shooting mode (P/A/S/M) | Lab: `myset_vals` records of the working settings after the choice equal the Myset's bank; camera: the log of the sheet run, `read_myset_log.py` verdict |
| 5 | The Myset brings its film simulation (Picture Mode, the ART entry, and which film the entry holds) | As 4, values 111 and 262; the film's name from the look pack when the reader gets it |
| 6 | The Myset brings WB, WB shift, exposure compensation and AF target | As 4, values 9, 132/133, 2, 85 |
| 7 | The Myset brings the highlight and shadow tone curve (▲ then INFO) | As 4, values 384 and 385; if stock Mysets do not store them, they are added to the Myset lists |
| 8 | Leaving restores the earlier settings, and the mode screen itself leaves a Myset | Lab: in a Myset, MENU, OK gives the mode and values from before; camera: sheet step 12 |
| 9 | With the row Off and nothing set, every mode, menu and button works as stock | Lab: menu crawl against `myset-button-4` (only the new row and the label differ); the latch scenarios |
| 10 | The tested latch button works as today | Lab: `myset-button-4`'s scenario file on both images gives the same lines |
| 11 | The mode screen makes clear that the entry is a Myset: its text line names the Myset (stock text "Myset1"–"Myset4"); its picture shows the stock My icon if one can be drawn | Lab: `myset_screen` records give the text id and picture id at each open, step and choice; camera: sheet step 4 (look at the entry) |

Labels below: **V** verified (firmware bytes read here, or an emulator run named here), **I** inferred, **U** unknown.
Addresses are stock v1.6, block 0. "Lab" is the boot lab with the built image, no lens, no picture, and the stand-in
for start check 15. The lab draws the mode screen's text line but not its pictures (they come from the 3D library); it runs its code.

## 1. What was built

| Part | What | Size and place |
|---|---|---|
| Row | **Mysets for iAUTO** (setting 442, Off by default) as the 7th row of Custom Menu → B. Button/Dial → Button Function, under L-Fn Function: the Myset button's rows | data only: sub-item records 111–116 (120 B in place), panel 114's child list (moved, 64 B, in the area below), list 652's descriptor (16 B), its value list word (4 B), two value-display records (32 B), text 1511 in the 34 language blobs |
| Mode screen | With the row On and a Myset saved, the iAUTO position is a Myset entry: its text line reads **Myset1**–**Myset4** (stock texts 604–607, every language); ▲/▼ on it step through the saved Mysets (as ▲/▼ step P, A, S, M in their column); OK loads the Myset through the screen's own OK code with the stock mode dial states 53–56. No Myset saved: the entry stays iAUTO. Row Off: stock | OPEN, SETE1, STEP, MSTEP: about 250 B; 3 call sites in segment 3 (7 + 7 + 8 B in place) |
| Staying in a Myset | The check of `myset-button-2` (a Myset that no button holds is left at the return to live view) keeps a Myset while the row is On | FIXE: 25 B; FIXA's `call PREV` (5 B in place) |
| Log | `myset_screen` at each open, step and choice; `myset_vals` and `myset_vals2` after each `myset_rows` record, from the same four stores | SLOG, CHOOSE, CHLOG, VROWS, RB, three lists: about 330 B; ROWS's first instruction (6 B in place) |

Code and data: 659 B in segment 2, in the bytes of the `sdk api` handlers n24 `canDetailSetting`, n25
`trimmingMode` and n26 `getTrimmingInfo` (CustomPrint, a PictBridge print test, on the take-first list of
`exp/sdk-api` NOTES section 5), 0x7E9B98E5–0x7E9B9BF4, 783 B, 124 B left. Their three table words point at the stock
`clr d0; retf` 0x7E611AE7, as `space-proof` (M06, ran code in 12 of 12 starts on the camera) and `iso-low-4` (n27, the
next handler) do. The generator asserts the strict test of `iso-low-4`: every byte offset of the run, in the four
address aliases, over the whole base image, has exactly one window, its own table word (V). The first try, n10–n12,
failed that test (n11 and n12 have stray unaligned hits) and was not used. No code in segment 1 or the kernel range;
every new transfer is from late code to late code (`emulator/hookcheck.py`, section 7).

## 2. How the mode screen works, and what each option costs

Read from the code (V):

| Item | Where |
|---|---|
| Entry table: 9 records of 12 B `{u32 API mode, u16 help text, u16 picture, u8 entry id, u8 flag, u16}`: ART {15, 1331, 347, 2}, iAUTO {2, 1328, 348, 3, flag 1}, SCN {3, 1330, 349, 4}, movie {5, 712, 350, 5}, P–M {9–12, 717–720, 351–354, 6–9}, SETUP {0, 1329, 359, 10} | 0x7F00E0D0 (segment 3, RAM) |
| Arrow table: 9 records `{entry, up, down, left, right, 0}`. The ring ←/→: P/A/S/M, SETUP, ART, iAUTO, SCN, movie. P–M step with ▲/▼ in one column. iAUTO's ▲/▼ point at itself (the key does nothing) | 0x7F00E13C |
| Open 0x7EDFDA2A: GMD2 (myset-button-2) gives the mode, the loop finds its record and puts the cursor there. Update 0x7EDFDB2E: the record under the cursor gives the picture (object +6) and the text line (+4). Arrow 0x7EDFDBD2. OK 0x7EDFDCC4: jump table 0x7F00E224 by entry; iAUTO, P–M and movie take the table path 0x7EDFDD57, which calls setModeDialState with the record's API mode | code |
| Only these four functions read the two tables | every `mov 0x7F00E0D0` / `0x7F00E13C` in the listing |
| setModeDialState(16–19) is the stock Myset mode (dial 53–56): own shooting mode, My1–My4 in live view, kept after power-off | `experiments/2026-12-05-myset-modes/NOTES.md` 3.3, camera since `myset-latch` |

| Option | What it needs | Cost | Chosen |
|---|---|---|---|
| Four tiles like P, A, S, M (the owner's target) | four entry ids 11–14: the entry and arrow tables moved and grown (about 80 B of data), the loop bounds `cmp 9` in open, update, arrow and OK and the OK jump table range changed, and **a place in the 3D scene for each new tile**. The ring's tiles are drawn by the 3D library from the entry id; whether ids 11–14 draw anything, or fault, is U, and the lab cannot draw the screen. A fault there takes away the way to every menu | about 150 B of code and data plus a camera probe of the 3D scene before it can be offered | no: unknown cost, high risk, needs a probe first (section 9) |
| (1) The iAUTO position becomes one Myset entry, ▲/▼ step through the saved ones | E1's fields set at each open (RAM), ▲/▼ on that entry, nothing in OK | about 250 B, data-driven, uses the screen's own OK and drawing | **yes** |
| (2) The E-PL5 binding (Mode Dial Function: Myset n → a position), entry text relabelled | four pickers (lists 652–655, settings 490–493) and a Custom Menu row for panel 651; lists 654 and 655 are now Preset MF's and Light Box's pickers, so two list ids would be needed and no free one was found (every registry id is reachable or ambiguous); the translation at OK (about 60 B) and the relabel | about 200 B plus two list ids that do not exist; gives up a mode per Myset | no |

The picture: the entry keeps iAUTO's picture 348. The ids 355–358 lie between M (354) and SETUP (359) and may be the
E-PL5's or E-M5's Myset tiles (I); nothing on the E-PM2 draws them and the lab cannot show them, so using them is a
camera probe, not part of this build. The text line is the stock "Myset1"–"Myset4" in every language. The help text
appears where the stock help appears for the entry (the screen sets it with a delay, field +20; I).

The row's name: the owner offered "Mysets on Mode Screen" or "Replace iAUTO with Mysets". The text must fit in place
in all 34 language blobs over a text no screen shows; the longest such text that is free has 18 characters in its
shortest language (1511, the E-M5 Multi Function help). **Mysets for iAUTO** (16 characters) fits and says what the
row does; the stock rows are short noun phrases ("Fn Function", "Keep Warm Color").

## 3. What a Myset carries (criteria 4 to 7)

The values were found in the lab by changing each setting on the camera's own screens and comparing the 701 menu
values before and after (V lab). Every one is in the Myset lists A (0x7E84E194) and B (0x7E84E4D2) and in the bank
lists, so a stock Myset stores and loads it (V bytes). Nothing had to be added to the lists; the tone curve is a stock
Myset setting.

| Criterion | Setting | Found by |
|---|---|---|
| 4 shooting mode | 43 (the mode a Myset keeps, 3–6 = P, A, S, M); 24 is the exposure mode in use | `myset-modes` NOTES; the mode controller |
| 5 film simulation | 111 Picture Mode (100 = an ART entry), 623 the ART entry (0 = ART1); 262 the art code in use (not stored: it follows 111 and 623) | live control, Picture Mode → ART1 → ART2 |
| 6 WB, WB shift | 9 (0 Auto, 1 Sunny, …); the shift A is 39 and 91, the shift G 132 and 133: one of each pair is Auto WB's, the other follows the WB in use (I: Sunny set 132 to 0) | live control; Custom Menu G → WB → Auto → shift A +2, G −1 |
| 6 exposure compensation | 2 (1/256 EV: +0.7 = 170) | ▲ ▶ ▶ |
| 6 AF target | 85 (the target's position) | ◀, arrows |
| 7 highlight, shadow | 384, 385 (signed, −7 … +7) | ▲ then INFO |

Which film an ART entry holds is the look pack's, and it is not per Myset: a Myset brings the entry, and the entry
shows the film the card's look pack put there. The log reader names it from the look pack file (`--looks`).

## 4. Presses (criterion 3)

From live view in P, A, S or M, with the row On (V lab, the scenarios of section 6):

| Action | Presses | Long hold |
|---|---|---|
| Load the Myset the entry shows | MENU, ▶ ▶ ▶ (or ◀ ◀ ◀), OK = 5 | none |
| Load another saved Myset | MENU, ▶ ▶ ▶, ▼ (once per Myset), OK = 6 to 8 | none |
| Leave (back to the mode and settings from before) | MENU, OK = 2 (the cursor stands on that mode) | none |
| Today, a film simulation by the Super Control Panel | OK, arrows to Picture Mode, ▶ once per entry to the ART entry, OK: from Natural to ART1 8 presses, 6 on the arrow pad (`myset-modes` UX.md); WB, exposure compensation and AF target are separate | none |
| Today, a Myset by the menu | 10 to 13 presses, and the shooting mode stays (UX.md) | none |

The first load costs 5, three of them on the arrow pad; it brings mode, film simulation, WB, shift, compensation, AF
target and curve at once. The touch screen (tap the mode icon, tap the entry) was not driven in the lab.

## 5. The log

New events, ids 2827–2829, level info, written only with Debug Log On (dictionary
`data/logdict/events-<id>.json`, the id in the spec's `_build_id`):

| Event | `args` | When |
|---|---|---|
| `myset_screen` | `what.kind` (open, step, choice), `what.entry` (the entry under the cursor: 3 = the iAUTO position, 6–9 = P–M), `what.mode` (the entry's mode at open and step; the mode chosen at a choice: 2 iAUTO, 9–12 P–M, 16–19 Myset1–4), `what.row` (442); `shown.text` (1328 iAUTO's, 604–607 Myset1–4), `shown.picture` | each opening of the mode screen, each ▲/▼ on the Myset entry, each OK on P, A, S, M, iAUTO or movie |
| `myset_vals` | a: `mode` (43), `picture` (111), `art_entry` (623), `wb` (9); b: `af_target` (85), `highlight` (384), `shadow` (385), `store` | after each `myset_rows` record, from the same store |
| `myset_vals2` | a: `expcomp` (2, 16 bits), `wb_a1`, `wb_a2` (39, 91: the shift A); b: `wb_g1`, `wb_g2` (132, 133: the shift G), `exp_mode` (24), `store` | after each `myset_vals` |

So every Myset record of `myset-button-4` (press, mode change, recall, save, start, check) is followed by three records
per store (the menu values, the active values, bank 0 and the Myset's bank), and a load by the mode screen is a
`myset_screen` choice followed by `myset_mode`. Records of one load: 1 + 12; with the stock GUI records about 30 per
load or leave. The ring holds 512 per CPU and is written at each menu visit and at power-off, so at most about 15
loads and leaves between two menu visits (I; `myset-button-4` NOTES section 5 gives the method).

```sh
uv run epm2mod log /path/to/EPM2LOG.BIN --json > /path/to/log.json
uv run python experiments/2026-12-07-myset-issue40/scripts/read_myset_log.py /path/to/log.json --looks /path/to/EPM2LOOK.BIN
```

The reader prints each open, step and choice of the mode screen, each Myset load with what the Myset holds and what the
camera works with after it, `LOADED: every value is the Myset's` or the values that differ, each leave with
`LEFT: every value from before the Myset is back` or what differs, and at the end one verdict line per criterion (1,
2, 4–8, 11) in plain words.

## 11. Draft guide (for `docs/guide/` when the camera test passes; not committed there)

> ### Mysets on the mode screen
>
> Keep up to four favorite set-ups, each with its own shooting mode, film simulation, white balance and exposure
> settings, and call one up from the mode screen in five presses, with no menu and no long hold.
>
> **How stock Mysets work.** A Myset is a saved set of camera settings; the camera has four. Save one with MENU →
> Shooting Menu 1 → Reset/Myset → Myset1 → Set. Recall it from the same screen with Myset1 → Yes (the shooting mode
> stays), or hold a button set to Myset1 in Custom Menu B → Button Function. EPM2Mod makes that button switch the
> Myset on with one press and off with the next.
>
> **What this adds.** Custom Menu B → Button Function → **Mysets for iAUTO** → On. The mode screen (MENU from live view,
> or a tap on the mode icon) then shows your saved Mysets where iAUTO was. The line under the entry names it
> (Myset1). ▲ and ▼ on the entry step through the Mysets you have saved; OK loads the one shown, with its own shooting
> mode. To go back, press MENU and OK: the cursor stands on the mode you came from, and its settings come back. A
> Myset that holds no settings is not offered; with none saved the entry stays iAUTO. With the row Off the mode screen
> is as before.
>
> A change you make while a Myset is on lasts until you leave it. To keep it, save the Myset again.
>
> **Settings a Myset holds in EPM2Mod that stock Mysets do not:**
>
> | Menu row | Feature |
> |---|---|
> | Custom Menu A → Peaking | focus peaking color |
> | Custom Menu A → Preset MF distance | Preset MF (snap focus) |
> | Custom Menu E → Lowest S/S Setting | the shutter speed at which ISO Auto starts to rise |
> | Custom Menu E → Spot Metering → Spot, Spot Hilight, Spot Shadow | spot metering at the AF target |
>
> Stock Mysets already hold the shooting mode, Picture Mode and the ART entry, white balance and its shift, exposure
> compensation, the AF target and the highlight and shadow curve (▲ then INFO). The film simulation that an ART entry
> holds is the look pack's: load another look pack and the Myset brings the new film of that entry.
>
> **Limits.** With the row On iAUTO is not on the mode screen. The entry's picture is the iAUTO picture; the line under
> it names the Myset. Leave a Myset before you flash another firmware: a camera that starts in a Myset without this
> build stays in it until Reset → Full.

Screenshots for the guide: the row (`results/row-on.png`) and live view with My1 (from the camera run: the lab does
not draw the mode screen).

## 6. Emulator results on the built image

Every run below and the checks of section 7 are on this build's standard image, sha256 `d83d8cd3…cca6` (the Disable
IBIS image differs only in the stabilizer specs), except the latch scenarios, which ran on the image one step before
(`74e43b21…2c92`); it differs only in the log's setting list L2 (two WB shift ids, read only with Debug Log On, which
those runs had Off) and, after it, the place of the moved Button Function child list (4 B later). The lab's keys: `CUSTOM2` is Fn. Without a card unless said.

| Run | Result | File |
|---|---|---|
| `scripts/scen40.sh` A–J: the row Off after an empty store; row On with nothing saved; four Mysets saved, each chosen (▼ steps), each left by MENU, OK; ▲ from Myset1 to Myset4; Myset1 → Myset2 on the screen, then leave; power off in a Myset; Reset → Basic and Full in a Myset; the row set Off in a Myset; only Myset2 saved; the screen opened in iAUTO with the row On; row Off with four saved | every line as expected (section 6.1) | `results/scenarios.txt` |
| `scripts/proof.sh`: Debug Log On, a card, the row On, Fn = Myset1, Myset1 in A and Myset2 in M saved, both chosen on the screen and left by it, Fn on and off, a menu recall, a power cycle in Myset1 | no gap; the reader: criteria 1, 4–8 and 11 "yes" (5 of 5 loads, 4 of 4 leaves) (2 of 4 Mysets chosen in this session; C of `scen40.sh` chooses all four) | `results/proof-timeline.txt`, `results/proof-EPM2LOG.BIN` |
| The latch scenarios of `myset-button-4` (`../2026-12-06-myset-coverage/scripts/base-scenarios.sh`), the row Off | see section 6.2 | `results/latch-scenarios.txt` |
| Menu crawl `p-nocard-shallow`, `myset-button-4` against this image (`crawldiff.py`) | exit 0: of 357 screens one differs, the Firmware label. The shallow crawl does not open the Button Function page | `results/crawldiff.txt` |
| `shotdiff.sh` `myset-button-4` against this image: B. Button/Dial list, Button Function (top and last row), Dial Function (top and end) | only the two Button Function screens differ: the new 7th row **Mysets for iAUTO Off**; Dial Function, whose five sub-item records moved, is equal | `results/button-function-base-left.png` |
| The row: Off by default; its picker Off / On; On shown in the row | | `results/row-on.png` |

### 6.1 What the scenarios show

- **Criterion 1, 2:** with the row On the iAUTO position loads Myset1–4 (dial 53–56), ▼ and ▲ step through the saved
  ones and wrap; a never-saved Myset is skipped; with none saved the entry is iAUTO and OK gives iAUTO (49). Opened in
  iAUTO with the row On, the cursor stands on the Myset entry and OK loads it (I).
- **Criterion 4, 6:** Myset1 saved in A with +0.7 comes back as A, +0.7 (C2); the log proves the rest (section 6.3).
- **Criterion 8:** MENU, OK leaves: P and 0.0 from before (C2, D, E). From Myset1 to Myset2 and then out gives the
  settings from before both (D): bank 0 is kept from one Myset to another (the open question P5 of `myset-modes`,
  answered in the lab).
- **Power off in a Myset:** the next start is in the Myset; MENU, OK leaves (E).
- **Reset → Basic in a Myset:** the Myset stays on (the row keeps it; `myset-button-2`'s check would have left it), the
  values are reset, and the next start loads the Myset's values again (F1, F1b). **Reset → Full:** iAUTO, the row Off
  (F2).
- **The row set Off in a Myset that no button holds:** left at the return to live view (G).
- **Row Off:** the iAUTO position is iAUTO, ◀ ◀ ◀ reaches P and ◀ movie (J), as stock.

### 6.2 The latch

`base-scenarios.sh` gives the same fifteen lines on this image as `myset-button-4` gave
(`../2026-12-06-myset-button-4/results/base-scenarios.txt`): presses, long press, menus and playback with My1 on, power
cycles, Myset1 → Reset, two buttons, the mode screen with My1 on, Reset → Basic and Full, a changed Fn Function, a Myset
saved before Fn was set, the first candidate's stranded state, the never-saved Myset2 and the dial forced to 54
(`results/latch-scenarios.txt`). The row is Off in these runs, so FIXE takes FIXA's old way (PREV, FIXB).

### 6.3 The log

The proof session's reader output (`results/proof-timeline.txt`) gives at each load the eight values from the active
store and the Myset's bank, "LOADED: every value is the Myset's", and at each leave "LEFT: every value from before
the Myset is back". In that session the two Mysets differ in shooting mode and nothing else; the camera sheet makes
them differ in every value.

## 7. Checks (2026-12-07)

| Check | Exit |
|---|---|
| `uv run epm2mod make myset-issue40 --disable-ibis` | 0 (sha256 `e74627aa3ff04a0b68703a4a87201d9b84e43306cf32ee1ddca55f681f5e6ab0`) |
| `uv run epm2mod make myset-issue40` | 0 (sha256 `d83d8cd3e1976acf7d2df4a0106f55bb1c94584ebf88436950698fbf6d02cca6`) |
| `uv run python tools/freespace.py check --build data/builds/myset-issue40.json` (and `--no-stabilizer`) | 0, 0 |
| `uv run python emulator/hookcheck.py data/builds/myset-issue40.json` | 0 (62 transfers, 0 new) |
| `emulator/boot-test data/builds/myset-issue40.json` | 0 |
| `emulator/update-path-test data/builds/myset-issue40.json` | 0 |
| `uv run python -m unittest discover -s cli/tests` | 0 |
| `uv run epm2mod generate --check` | 0 |
| `gen/run.sh --check` | 0 |
| Menu crawl and shotdiff (section 6) | 0 for the crawl; shotdiff 1 by design (the new row) |

`tools/freespace.py` does not count the handler bytes (no ledger row): as for `space-proof` and `iso-low-4`, they are
entered through changed instructions the tool does not see as entries; the generator's strict test is the check.

## 8. Known defects and doubts

- **Not the owner's target layout.** The Mysets share one entry at the iAUTO position, stepped with ▲/▼; they are not
  four tiles beside P, A, S, M (section 2). On this screen P, A, S and M are one column stepped with ▲/▼, not separate
  ←/→ tiles (V lab), so the chosen form copies how P/A/S/M already work.
- **The picture is iAUTO's.** Only the text line names the Myset. Whether the stock picture shows a name "iAUTO" in
  its art is a camera observation (sheet step 9).
- **When the text line shows** is the screen's own rule: in the lab it shows on the entry after a move (sheet dry run 09a,
  11a) and not at once when the screen opens (10a).
- **iAUTO is not reachable from the mode screen while the row is On** (by design: "in place of iAUTO").
- **Reset → Basic does not leave a Myset while the row is On** (F1). Reset → Full does.
- **The touch screen** (a tap on the mode icon or on the entry) was not driven in the lab; the arrow handler's hook is
  the key path, a tap may take another path to the cursor (U).
- **The WB shift in the log** is two pairs (39/91 A, 132/133 G) whose roles (Auto's, or the WB in use) are inferred;
  shifts of the other WB presets are not logged. The sheet shifts Auto.
- **Ring capacity:** a load or leave now writes about 13 Myset records; about 15 loads and leaves fit between two menu
  visits (I).
- **Three `sdk api` handlers** n24–n26 now return 0 (only a serial cable or a factory tool reaches the shell). Their
  bytes have not held code on a camera (the class has, twice).
- Every defect of the base builds stands (their sections 8 and 9).
- The camera sheet's menu paths were dry-run in the lab with a card (section 10); the mode screen's steps cannot be
  seen there.

## 9. What only the camera can show, and the probe for four tiles

1. The mode screen with the row On: the entry's picture (the lab draws only the text line, which read Myset1 and
   Myset2 there).
2. That OK on the entry loads the Myset on a real body (the screen's code path is stock; the lab runs it).
3. The Myset's values in the picture (film simulation, WB shift, curve).
4. The start and the screen with the code in n24–n26.

Probe for the owner's target (four tiles), not in this build: a build that puts picture id 355 in iAUTO's record
(one byte pair, no code) shows on the camera whether the 3D library has a Myset picture; a second that adds entry id 11
to the arrow table shows whether the scene draws a tenth tile. Each is one look at the mode screen; a fault there is
recovered by a card update.

## 10. Camera test sheet

Build `myset-issue40`, Disable IBIS variant, sha256 `e74627aa3ff04a0b68703a4a87201d9b84e43306cf32ee1ddca55f681f5e6ab0` (standard: `d83d8cd3e1976acf7d2df4a0106f55bb1c94584ebf88436950698fbf6d02cca6`). Firmware screen: **Body :
1.6  EPM2Mod 2026.12.23**. One flash covers every criterion. A card in the camera, any lens, about fifteen minutes.
Keys: ▲ ▼ ◀ ▶ are the arrow pad, OK its center button. "To live view" means: press **MENU** until the monitor shows the
live picture. The mode screen is the screen that **MENU** opens from live view (the shooting modes in a ring; P, A, S
and M share one place, ▲/▼ change between them). The log records every value: there is nothing to write down.

On the Mac, card in: `rm -f /Volumes/Untitled/EPM2LOG.BIN && epm2flash myset-issue40-no-stabilizer e74627aa3ff04a0b68703a4a87201d9b84e43306cf32ee1ddca55f681f5e6ab0`.
Update the firmware as usual. If **My1** or **My2** shows above the mode letter after the update, press **MENU**, then
**OK**.

| # | Do | Expected | Another result means |
|---|---|---|---|
| 1 | **MENU**, ▶ (SETUP), **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Debug Log**, ▶, ▼ (**On**), **OK**. **MENU**, **MENU**. Then **MENU**, ▶, **OK**, ▼ to the wrench tab (**Setup Menu**), ▶, ▼ to **Firmware**, **OK**. To live view | Debug Log reads **On**. Firmware reads **Body : 1.6  EPM2Mod 2026.12.23** | Another date: the flash did not take. Stop |
| 2 | **MENU**, ▶, **OK**, ▼ to the gears tab, ▶, ▼ (**B. Button/Dial**), ▶ (**Button Function**), ▶ (**Fn Function**), ▲ to **Myset1**, **OK**. ▼ to the last row **Mysets for iAUTO** (it reads **Off**), ▶, ▼ (**On**), **OK**. To live view | Fn Function shows **My1**; the last row reads **Mysets for iAUTO  On** | No row **Mysets for iAUTO**: the wrong firmware. Stop |
| 3 | **MENU**, ▼ to **A**, **OK**. **OK** (live control), ▲ or ▼ to the Picture Mode column, ▶ to **ART1**, **OK** | Live view in **A** with the ART1 icon at the right | |
| 4 | ▲, ▶, ▶, **OK** (+0.7). ◀, ▶, ▶, ▲, ▲, **OK** (the AF target moves off the center). ▲, **INFO**, ▶, ▶ (highlight +2), **INFO**, ◀ (shadow −1), **OK** | +0.7 at the bottom; the curve icon at the bottom right | |
| 5 | **MENU**, ▶, **OK**, ▼ to the gears tab, ▶, ▼ to **G. Color/WB**, ▶, ▼ to **WB**, ▶ (**Auto**), ▶, ▲, ▲ (**A** reads **+2**), **OK**. To live view | The WB list shows **Auto  A+2 G±0** before you leave | |
| 6 | **MENU**, ▶, **OK**, ▶, ▼ to **Reset/Myset**, **OK**, ▼ (**Myset1**), ▶ (**Set**), **OK**. To live view | The Myset1 row reads **Set** | |
| 7 | ▲, ◀, ◀, ◀, **OK** (−0.3). ◀, ◀, ◀, ◀, ▼, ▼, **OK** (another AF target). ▲, **INFO**, ◀, ◀ (highlight 0), **INFO**, ▶, ▶ (shadow +1), **OK**. **OK** (the live control opens on Picture Mode), ◀ to **Natural**, **OK**. **OK**, ▼ to the WB column, ▶ (**Sunny**, the sun icon), **OK**. **MENU**, ▲ to **M**, **OK** | Live view in **M**, Natural, the sun icon for WB, the curve icon with +1 | |
| 8 | **MENU**, ▶, **OK**, ▶, ▼ to **Reset/Myset**, **OK**, ▼, ▼ (**Myset2**), ▶ (**Set**), **OK**. To live view | The Myset2 row reads **Set** | |
| 9 | **MENU** (the mode screen). ▶, ▶, ▶ to the place of iAUTO. Look at the picture and at the text line for two seconds. **OK** | The text line reads **Myset1**. Live view: **My1** above **A**, ART1, WB AUTO, +0.7, the curve icon with +2 and −1 | The line reads iAUTO's text: the row did not act (step 2). Live view in iAUTO: the choice did not load the Myset. Note the picture either way |
| 10 | **MENU**. Look where the cursor is. **OK** | The cursor is on **M**. Live view: **M**, no My1, Natural, sun icon | My1 stays: the mode screen does not leave a Myset on the camera |
| 11 | **MENU**, ▶, ▶, ▶, ▼. Look at the text line. **OK**. Then **MENU**, **OK** | The line reads **Myset2**; live view **My2** above **M**, Natural, sun icon; after MENU, OK: **M** without My2 | The line stays Myset1: ▼ does not step on the camera |
| 12 | Press **Fn**. Press **Fn** again | **My1** above **A**, then **M** without My1 | |
| 13 | **MENU**, ▶, **OK**, ▶, ▼ to **Reset/Myset**, **OK**, ▼, ▼ (**Myset2**), **OK**, ▲ (**Yes**), **OK**. To live view | Live view in **M** (a menu recall keeps the mode) | |
| 14 | **ON/OFF**. On the Mac: `scp /Volumes/Untitled/EPM2LOG.BIN USER@HOST:/path/to/epm2-tools/build/fw-test/myset-issue40/` | | No file: Debug Log was not On (step 1) |

Go back: `epm2flash snap-focus-no-stabilizer 8815ec188343e6f8de99e13e2fc810b22c8890eb755d4e7db4389763e9b820c6`.

The log answers criteria 4–8 for each load (steps 9, 11, 12, 13) and leave (10, 11, 12): `read_myset_log.py` prints
the verdicts. Steps 9 and 11 answer criterion 11 (the text line, and the picture). Presses (criterion 3): step 9
loads a Myset in 5 presses, step 10 leaves in 2.

Paths are from the lab run `scripts/sheet-dry-run.sh` on this image with a card (`results/sheet-dry-run-1.png`,
`results/sheet-dry-run-2.png`, one picture per step part). The lab draws the mode screen's text line (step 9:
"Myset1", step 11: "Myset2") but not its pictures. With a card Shooting Menu 1 starts at **Card Setup**, so
**Reset/Myset** is one ▼ down. The live control opens on the item used last (here Picture Mode after step 3); the
sheet sets Natural and Sunny in A before it changes to M. The Firmware screen of the lab shows Body : 0.0.

## 12. The criteria before the camera run

| # | How it is met | Evidence now |
|---|---|---|
| 1 | Row **Mysets for iAUTO** (Off by default) in Button Function; with it On the iAUTO position loads the saved Mysets (states 53–56); none saved: iAUTO; Off: stock | V lab (A, B, C, J; proof); camera: sheet 2, 9 |
| 2 | ▲/▼ on the entry step through all four | V lab (C, C3, H) |
| 3 | 5 presses to load, 2 to leave, no hold; today 8+ for a film simulation alone | V lab (counted, section 4) |
| 4 | the stock Myset mode brings the bank's shooting mode | V lab (C2; log: 5 of 5 loads) |
| 5 | Picture Mode and the ART entry are stock Myset settings; the film is the entry's look-pack film | V lab (log, sheet dry run); the film in the picture: camera |
| 6 | WB, shift, compensation, AF target are stock Myset settings | V lab (log, sheet dry run) |
| 7 | highlight and shadow (384, 385) are stock Myset settings; nothing added | V bytes, V lab (log) |
| 8 | MENU opens with the cursor on the mode from before; OK leaves and the settings from before come back | V lab (C, D, E; log 4 of 4 leaves); camera: sheet 10 |
| 9 | row Off: the mode screen and every menu as `myset-button-4` | V lab (J, crawl, shotdiff: only the new row and the label) |
| 10 | the latch code is unchanged; FIXA's one call now asks the row first | V lab (latch scenarios equal) |
| 11 | the entry's text line reads Myset1–Myset4 (stock texts); the picture stays iAUTO's | V lab (text drawn, log); picture: camera |
