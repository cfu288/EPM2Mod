# Myset button, third candidate: the mod's rows travel with a Myset

Date: 2026-12-06. A candidate, not flashed. Build `data/builds/myset-button-3.json`, spec
`data/specs/myset-coverage.json`, sha256 `ea6cbce8f93fb445f6cfda7bcf74d716c6f2d9b1d3320231fd432a11ec2b2560`.
Firmware screen: **Body : 1.6  EPM2Mod 2026.12.15**.

Base build: [../2026-12-05-myset-button-2/NOTES.md](../2026-12-05-myset-button-2/NOTES.md) (`myset-button-2`, sha256
`00844e37…de9b`, not camera-tested). The research this build implements: [RESEARCH.md](RESEARCH.md).

Labels: **V** verified (firmware bytes read here, or an emulator run named here), **I** inferred, **U** unknown.
Addresses are stock v1.6, block 0. "Emulator" is the boot lab with the built image, no lens, no card, no picture, and
the stand-in for start check 15 (`../2026-12-04-myset-latch/NOTES.md` section 1). "dial" is the mode dial state (prm
tag 0x9954: 1–4 = P, A, S, M, 53–56 = Myset1–4). Nothing here was run on a camera.

The owner decided on 2026-12-06 that Peaking, Lowest S/S Setting, the Spot Metering rows and Preset MF distance travel
with a Myset. One build holds all six.

## 1. What was built

Data in place, no code: 162 words of block 0 (246 bytes differ), plus the label.

| # | Requirement | Built | Label |
|---|---|---|---|
| F1 | Spot Hilight leaves setting 660, which the stock menu recall of Myset n sets to n | Spot Hilight is setting 402 (prm tag 0x6281, MODE store, u8, default 0). Six words change: the tag in `spot-core`'s TAGS table and five places of `spot-menu` | V emulator (section 5), V trace (section 3) |
| F2 | "Set" stores each added setting, and every way a Myset is applied restores it; Myset off gives the value from before | The six settings take the place of six member ids in list A, list B and each of the 24 per-mode bank lists: 26 words per setting | V emulator |
| F3 | Nothing else changes | Every other id of every list is at its place with its plane (`scripts/listcmp.py`). Reset → Basic and Full treat the six settings as the base build does. A camera with no Myset saved behaves as the base build | V bytes, V emulator |
| F4 | A Myset saved before this build does not load garbage | It holds the default of each added setting (White, Auto, Off, Off, Off, 2m), and a recall writes these. All are values of the rows' lists, so there is no clamp | V emulator; I for a camera (section 6) |
| F5 | Everything the base build proved still works | The base build's scenarios give the same dial states on both images, and the guard for a never-saved Myset holds | V emulator |

Free space: none is taken. The TAGS word is inside `spot-core-2`'s code in segment 1 (0x7E69EEAA), which runs on the
camera. The other words are stock data of segment 1 (the lists) and data of `spot-menu` in segment 3.

## 2. The rule and the lists, verified

`scripts/lists.py` reads the lists from the firmware file.

| Claim of RESEARCH.md | Result | Label |
|---|---|---|
| List A: 415 ids at 0x7E84E194. List B: 428 ids at 0x7E84E4D2. The lengths are immediates at 0x7E706D12 and 0x7E706D1F | Yes. Both lists hold distinct ids, the largest is 695. The bytes at the two places are `2c 9f 01` and `2c ac 01` (mov 415, mov 428) | V |
| A and B differ in 37 ids | Yes: 12 only in A (47, 48, 49, 54, 55, 56, 342, 343, 427, 428, 557, 629), 25 only in B | V |
| 25 per-mode bank lists of 440 `{id, plane}` at 0x7E834A4C, index at 0x7E83EF4C | **24** lists (0x7E834A4C–0x7E83EF4C, 24 × 1,760 B). The index has 57 records that name them. So a setting costs 26 words, 52 B, not 54 | V |
| No spec of the base build writes the lists | Yes: the generator asserts that stock and the base build give the same lists | V |
| The mod's settings 458, 653, 593, 660, 621, 451 are in no list | Yes, and 402 is in none | V |
| A menu recall of Myset n writes n into setting 660 | Yes. Four `mov 660,d0` at 0x7E6FCEE7, 0x7E6FCEEE, 0x7E6FCEF5, 0x7E6FCEFC before the call of the mode controller's simple set 0x7E6FCC72 (`scripts/immscan.py 660`). On the base image the Spot Hilight row reads On after Reset/Myset → Myset1 → Yes: `results/spot-hilight-base-build.png` | V |
| Lists A and B alone break "Myset off" | Not run again. The build edits all 26 lists and "off" gives the value from before (section 5) | V for the build |
| Member ids that no stock code names: 106, 542, 552, 617, 620, 622, and 88, 168, 571, 640, 641, 648–651 | 640 is loaded as an immediate before settings calls at six places (it is also a common number), so it was not used. For the others see section 3 | V |

How the banks work, seen in the emulator (V): a bank holds a word for every id 0–700, and the words of ids that are
in no list hold the setting's default from the mode controller's table. Bank 1 of the base image has 3 (White) at
458 before and after a "Set" with Peaking at Red.

## 3. The runtime trace

`scripts/trace.sh` on the base image `myset-button-2` (stock code and the mod's), 218 runs. `scripts/probe.mjs` counts
every call of a settings accessor with a watched id, and of the prm getters and setter with a watched tag, by caller.
The accessors are the 19 of `../2026-11-18-look-editor/scripts/trace.mjs` (current, user, bank and working-set get and
set, the mode controller's get, set, its five writers and its simple get and set 0x7E6FCC91 / 0x7E6FCC72, the GUI's
get and set) and prm_get, prm_get2, prm_set. Result table: `results/trace-myset-button-2.tsv` (function, id, caller,
count, runs).

Watched: the six ids that leave the lists (542, 552, 571, 620, 622, 641), three that were not chosen (88, 106, 617),
402, 660, and 583 as the control: 583 is in no table, so a caller that touches it touches every id.

| Covered | Runs |
|---|---|
| A start with an empty settings store, and a start with saved settings | `start-empty-store`, `start` |
| Every shooting mode: A, S, M, movie (and the ◉ button there), SCN, iAUTO, ART, back to P; a half press in four modes, a full press in P, INFO, the live control | `modes` |
| The menus: every row of Shooting Menu 1 and 2, Playback Menu, Accessory Port Menu and Setup Menu (9 rows each) and of the ten Custom Menu groups (16 rows each), each opened one and two levels | 45 `menu-t…`, 160 `menu-c…` |
| Myset: Set of all four, menu recall of all four | `myset-menu` (the write of 660 is seen four times) |
| Myset1 → Reset | `myset-reset` |
| The Myset button on, off, on; the mode screen with the Myset on; power-off with it on | `button` |
| A start with the Myset on, then off | `start-myset-on` |
| Reset → Basic with the Myset on; Reset → Full | `reset-basic`, `reset-full` |
| Playback without a card and with a card that holds no picture; the Playback Menu | `playback-no-card`, `playback` |
| A firmware update start: OK held, the update file on the card, 3 s. The boot task takes the update branch and finds the file | `update-start` |
| Power-off | `power-off` |

Result (V for the hooked functions):

| Ids | Callers | What they are |
|---|---|---|
| 583 (control), and every watched id | 0x7E706918, 0x7E706922, 0x7E70692E (SetInfo, SetUser, SetBank) at the start with an empty store; 0x7E67F86D, 0x7E6803C5, 0x7E67F8F2 (the prm calls inside Get and Set CameraInfo) at mode changes, Myset loads and resets | walkers over every id: the defaults of an empty store, and the copy of each user value to its own tag |
| 402 | the above, and SetBank from 0x7E706AFC in `reset-full` | the full-reset list (402 is in it, as 660) |
| 542, 552, 571, 620, 622, 641 (and 88, 106, 617) | the above, and GetBank / SetUser from 0x7E706B4F / 0x7E706B59 and 0x7E706C7E / 0x7E706C88, GetUser / SetBank from 0x7E706BB1 / 0x7E706BBF and 0x7E706D5B / 0x7E706D69, SetBank from 0x7E706DBE and 0x7E706AFC | the list walkers themselves (0x7E706B75, 0x7E706BDB, 0x7E706CBB and their neighbours: bank lists, lists A and B, the Myset reset) and the reset lists. 552 is not in the standard reset list |
| 660 | the above, the simple set from 0x7E6FCF06 in `myset-menu`, and the GUI's get from 0x7EDE22B5 in the Custom Menu E runs | the stock write this build moves away from; the mod's Spot Hilight row |

No function outside the walkers reads or writes 402 or one of the six ids. No update-start call names a watched id.

Static, for the ids of 256 and more (`scripts/immscan.py`): no `mov id,dN` or `mov tag,dN` before a call of an
accessor for 402 (0x6281), 542, 552, 571, 620, 622, 641 and their tags. The same scan finds the four writes of 660.
The scan of `../2026-11-18-look-editor` did not look at the simple set, which is how it missed 660.

Limits: the trace sees the hooked functions, not a direct read of a tag's RAM. The lab faults at PLAY with a
picture on the card (it has no image processor), so playback of a picture, capture, movie recording, a lens, an
accessory and USB are not in the trace.

## 4. The ids

| Row | Setting (tag) | Takes the place of | That id: tag, type, default, tables |
|---|---|---|---|
| Peaking | 458 (0x8971) | 542 | 0x81F1, u8, 0; bank lists, lists A and B, full and standard reset |
| Lowest S/S Setting | 653 (0x9F11) | 552 | 0x8581, u8, 0; bank lists, lists A and B, full reset |
| Spot | 593 (0x94D1) | 620 | 0x9801, u8, 1; as 542 |
| Spot Hilight | **402 (0x6281)**, was 660 (0x9F91) | 622 | 0x9851, u8, 1; as 542 |
| Spot Shadow | 621 (0x9821) | 571 | 0x88D2, u16, 0; as 542 |
| Preset MF distance | 451 (0xD7D1) | 641 | 0x9DCA, s16, 0; as 542 |

Each of the six ids had plane 0 in every bank list, and the setting that replaces it has plane 0 too. A Myset no
longer stores 542, 552, 571, 620, 622 and 641. They keep their values; the reset lists still write their defaults.

402 is a Tier 1 setting of `../2026-11-18-look-editor/settings.md`: u8, default 0, named by the full reset only, with
no value list in the mode controller, as 660. Why not 660 with stock's write removed: that is a change of segment 1
code, and the move is six data words in the mod's own tables.

Places that change for Spot Hilight: 0x7E69EEAA (TAGS, 0x9F91 → 0x6281), 0x7EFF0414 (the row), 0x7F00BCEC (the list
descriptor of 584), 0x7EFF4B60 and 0x7EFF4B80 (the Off and On value records), 0x7EE3CEF0 (the page's child list).

### For developers: a camera that had Spot Hilight On

The value stays in setting 660, which no row shows any more. After the update the Spot Hilight row reads **Off**
(402's default) and spot metering with Spot Hilight is at the centre, until the row is set On again. Emulator: a
state of the base image with 660 = 1 starts on this image with 402 = 0 (run `o2`). This fact is for these notes
only: by the owner's decision no guide and no user text mentions the move.

## 5. Emulator results on the built image

All on sha256 `ea6cbce8…`. Values A and B were set through the menu rows.

| Row | A (in Myset1) | B (outside) |
|---|---|---|
| Preset MF distance | 3.5m | 5m |
| Peaking | Red | Yellow |
| Lowest S/S Setting | 40 | 20 |
| Spot, Spot Hilight, Spot Shadow | On | Off |

| Run | Result | Screenshot |
|---|---|---|
| Fn Function = Myset1, rows at A, Myset1 → Set, rows at B | the rows read A, then B | `results/rows-a-saved-b-outside.png` |
| (i) Reset/Myset → Myset1 → Yes | all six read A. 660 = 1 and Spot Hilight follows the Myset | `results/menu-recall.png` |
| (ii) Fn (dial 53); Fn (dial 1) | A; B | `results/button-on-off.png` |
| (iii) Fn, power-off; start (dial 53); Fn (dial 1); power-off; start | A at the start; B; B at the next start | `results/power-cycle-on-then-off.png`, `results/start-after-off.png` |
| The defect: Spot Hilight Off, Myset1–4 → Set, then Myset n → Yes for n = 1, 2, 3, 4 and the Spot Metering page each time | Spot Hilight reads Off each time. 660 = 1, 2, 3, 4 and 402 = 0 | `results/spot-hilight-after-recall-myset1-4.png` |
| The same on the base image, Myset1 | Spot Hilight reads On | `results/spot-hilight-base-build.png` |
| Preset MF and the Myset together: Fn Function = Preset MF, ◉ Function = Myset1 (3.5m inside, 5m outside). ◉; Fn; power-off; start; ◉ | dial 53 and 3.5m; Fn shows "PreMF: no lens" with My1 on; the start has My1 and 3.5m; after ◉ dial 1 and 5m | `results/preset-mf-on-fn-myset1-on-rec.png` |
| Fn as the Myset button (the sheet's set-up): 5m in Myset1, 2m outside | Fn: 5m; Fn: 2m; menu recall: 5m | `results/sheet-dry-run.png` |
| No Myset saved: rows at A, P → ART → P → A → movie → P, power cycle | the six values hold in every mode and after the start; the base image gives the same | `results/no-myset-after-start.png` |
| The full-list comparison, `scripts/listcmp.py` base image, this image | A: 415 ids, B: 428 ids, 24 bank lists: 542, 552, 571, 620, 622, 641 left, 402, 451, 458, 593, 621, 653 came; every other id in place, every plane unchanged. Outside the lists 13 bytes differ: the 12 of Spot Hilight and the label | exit 0 |
| The base build's scenarios, `scripts/base-scenarios.sh`, on this image and on the base image | every line as the base build's notes give it, and the two images print the same: press, press, long press; menus and playback with My1 on; power cycles; Myset1 → Reset; two buttons; the mode screen for P, A and movie; Reset → Basic and Full; a changed Fn Function; a Myset saved before Fn was set; the first candidate's stranded state; the never-saved Myset2 and the dial forced to 54 | `results/base-scenarios.txt` |

### Reset

| Run | The six rows | Stock settings of the same kind |
|---|---|---|
| Reset → Basic, rows at A | unchanged (run `r1`, `results/reset-basic.png`); the base image the same | Mixed. The standard reset list (300 ids) holds Metering (1), ISO (6) and AF Mode (25), so Basic resets them. It does not hold the Custom Menu settings Dial Function (70, 72, 74, 76) or the Picture Mode parameters (117–127), which a Myset stores and Basic leaves. The six rows are in the second group, as before this build |
| Reset → Full, rows at A | White, Auto, Off, Off, Off, 2m; iAUTO; the Myset banks hold the defaults (run `r2`); the base image the same | Full resets every setting |
| Reset → Basic with My1 on | the Myset is left at the return to live view and the rows read B, the values from before the Myset (run `r3`) | as the base build does for the stock settings |

## 6. A Myset or a state from before this build (F4)

A bank word of an id that was in no list holds the default, because only a list walk or a bank copy writes the
working set (section 2). So a Myset saved on an earlier build holds, for the six settings: 3 (White), 0 (Auto), 0, 0,
0 (Off) and 0 (2m). Each is a value of the row's list.

| Run (state made on the base image: rows at other values, Myset1 saved, Fn = Myset1) | Result |
|---|---|
| Start on this image | the rows keep their values; Spot Hilight Off (section 4) |
| Reset/Myset → Myset1 → Yes | 2m, White, Auto, Off, Off, Off: `results/old-myset-recalled.png` |
| Fn; Fn | the same defaults with My1 on; the values from before with it off |
| The base image switched off with My1 on, then a start on this image; Fn | My1 with the defaults; **after Fn the rows still read the defaults**: the backup of the settings from before was made by the base build, without the six |

So after the update a Myset from before sets the six rows to their defaults until it is saved again. On a camera
this is I: its banks were filled by the same code at the factory or at the last Reset → Full, but they were not read.

## 7. Behaviour that differs from the base build

- Myset n → Set stores the six rows; a menu recall, the button, and a start with the Myset on apply them; "off"
  gives back the values from before.
- Spot Hilight is not changed by Reset/Myset → Myset n → Yes.
- Spot Hilight starts at Off once (section 4).
- A Myset saved before this build sets the six rows to their defaults when it is applied (section 6).
- Myset n → Reset fills the bank's six words with the defaults, as it does for every stored setting.
- The Firmware label.

## 8. Checks (2026-12-06)

| Check | Exit |
|---|---|
| `uv run epm2mod make myset-button-3` | 0 |
| `uv run epm2mod make myset-button-3 --disable-ibis` | 0 (sha256 `6d36f096…`) |
| `uv run python tools/freespace.py check --build data/builds/myset-button-3.json` (and `--no-stabilizer`) | 0, 0 |
| `uv run python emulator/hookcheck.py data/builds/myset-button-3.json` | 0 (0 new transfers) |
| `emulator/boot-test data/builds/myset-button-3.json` | 0 |
| `emulator/update-path-test data/builds/myset-button-3.json` | 0 |
| `uv run python -m unittest discover -s cli/tests` | 0 (353 tests) |
| `uv run epm2mod generate --check` | 0 |
| `gen/run.sh --check` | 0 |
| Menu crawl `p-nocard-shallow`, base build against this build (`crawldiff.py`) | 0: of 357 screens one differs, the Firmware label (`results/firmware-label-base-left.png`) |

## 9. Known defects and doubts

- A Myset saved before this build sets the six rows to their defaults (section 6). Save each Myset again.
- A camera that is updated while a Myset is on loses the six rows' values from before the Myset: they read the
  defaults after "off". Switch the Myset off before the update.
- Spot Hilight reads Off once after the update (section 4).
- A Myset no longer stores the settings 542, 552, 571, 620, 622, 641. That no code uses them is V for the hooked
  accessors in the lab and for constant ids, and U for a direct read of their RAM and for the paths the lab does not
  run (section 3).
- Reset → Basic leaves the six rows as they are, as before.
- A menu recall keeps the shooting mode and brings back the Button Function of the Myset (stock, list A). The button
  brings the shooting mode and leaves the buttons (list B).
- The values in the proof were set through the rows; runs `n1`–`n3`, `o1`–`o4` and `r1o`, `r2o` wrote the user value and
  the tag directly.
- The lab's live view loses icons after a mode change (base notes).
- Every defect and doubt of the base build stands (its section 6), among them: Reset → Basic with a Myset on does not
  reset the shooting settings, and the help text is English in every language.
- The commit hooks print style warnings for comments of `probe.mjs` and `trace.sh` that came with the copied probe.

## 10. What only the camera can show

1. Everything of the base build's section 7: it has not been on a camera.
2. That a row's value in a Myset acts: peaking lines, the shutter speed floor, the spot window, the lens at the
   Preset MF distance, each with the Myset on and off.
3. A Myset saved before the update: which values its recall gives (section 6).
4. The Spot Hilight row after a menu recall.
5. Playback of pictures, capture and movie recording with this build: the trace could not cover them.

## 11. Camera test sheet

Build `myset-button-3`, sha256 `ea6cbce8f93fb445f6cfda7bcf74d716c6f2d9b1d3320231fd432a11ec2b2560`. It replaces the sheet
of `myset-button-2`. A card in the camera, any lens, about ten minutes. Keys: ▲ ▼ ◀ ▶ are the arrow pad, OK its center
button. "To live view" means: press **MENU** until the monitor shows the live picture. Before the flash: if **My1**
shows above the mode letter, press **Fn** so that it is gone. Steps 9 to 12 may be skipped.

| # | Do | Expected | Another result means |
|---|---|---|---|
| 1 | **MENU**, ▶ (SETUP), **OK**, ▼, ▼, ▼ (Custom Menu), ▶, ▼ to **J. Utility**, ▶, ▼ to **Debug Log**, ▶, ▼ (**On**), **OK**. To live view. Then **MENU**, ▶, **OK**, ▼ to the wrench tab (**Setup Menu**), ▶, ▼ to **Firmware**, **OK**. Read it. To live view | Debug Log shows **On**. Firmware reads **Body : 1.6  EPM2Mod 2026.12.15** | Another date: the flash did not take. Stop |
| 2 | **MENU**, ▶, **OK**, ▼, ▼, ▼, ▶, ▼ (**B. Button/Dial**), ▶ (**Button Function**), ▶ (**Fn Function**), ▶, ▲ or ▼ to **Myset1**. Read the text. **OK**. To live view | "Press to switch to this Myset." / "Press again to return." | "Myset1" alone, or "Shooting with …": the help text did not change. Go on |
| 3 | **MENU**, ▲ or ▼ to **A**, **OK**. Then **MENU**, ▶, **OK**, ▼, ▼, ▼, ▶, ▶ (**A. AF/MF**), ▼ (**Preset MF distance**), ▶, ▼ to **5m**, **OK**. To live view. Then **MENU**, ▶, **OK**, ▶, ▼ until **Reset/Myset** is selected, **OK**, ▼ (**Myset1**), ▶ (**Set**), **OK**. To live view | The Preset MF distance row shows **5m**. The Myset1 row shows **Set** | |
| 4 | **MENU**, ▲ or ▼ to **P**, **OK**. The path of step 3 to **Preset MF distance**, ▶, ▲ to **2m**, **OK**. To live view. Take a photo | P. The row shows **2m** | |
| 5 | Press **Fn**. Take a photo. Note the icons at the left (flash, metering, AF mode) and at the right (white balance, drive, aspect). Then **MENU**, ▶, **OK**, ▼, ▼, ▼, ▶, ▶ and read **Preset MF distance**. To live view | **My1** above **A**, all icons there. The row reads **5m** | Nothing happens at Fn: step 2 or 3 failed. Icons missing: note which. **2m**: the Myset does not bring the row; note it and go on |
| 6 | Press **Fn**. Note the icons. Read **Preset MF distance** as in step 5. To live view | P, no My1, all icons there. The row reads **2m** | My1 stays: note it and go to step 7. **5m**: "off" does not give the row back |
| 7 | Press **Fn** (My1). Press **MENU**. Note what the screen shows and any pause. Press **OK** | The usual mode screen with **P** selected. After OK: live view in P, no My1 | A screen with no modes, or OK opens Shooting Menu 1: the mode screen change does not work on the camera. To live view, then **Fn** |
| 8 | **MENU**, ▶, **OK**, ▼, ▼, ▼, ▶, ▼ to **E. Exp/ISO**, ▶, ▼ to **Spot Metering**, ▶. Read **Spot Hilight**; if it is On, set it Off (▼, ▶, ▲, **OK**). To live view. Then **MENU**, ▶, **OK**, ▶, ▼ until **Reset/Myset** is selected, **OK**, ▼ (**Myset1**), **OK**, ▲ (**Yes**), **OK**. To live view. Read **Spot Hilight** again, and **Preset MF distance** | After Yes the monitor shows Shooting Menu 1. Live view stays in P. Spot Hilight reads **Off**. Preset MF distance reads **5m** | Spot Hilight **On**: the camera still writes the row at a recall, the fix does not work. **2m**: the menu recall does not bring the row |
| 9 | (skip) Press **Fn** (My1). **ON/OFF**, wait five seconds, **ON/OFF**. Then press **Fn** | Starts with My1 and A. After Fn: P, no My1 | Starts in P: the start left the Myset although Fn is set to it. Note it |
| 10 | (skip) Press **Fn** (My1). The path of step 2 to the list, ▼ to **Live Guide**, **OK**. To live view. Press **Fn**, then **MENU** | Live view comes back in P with no My1. Fn opens the Live Guide | My1 still on: the check did not act. Do step 7 (MENU, OK) to leave |
| 11 | (skip) Step 2 again (**Fn Function** → **Myset1**). Press **Fn** (My1). **MENU**, ▶, **OK**, ▶, ▼ until **Reset/Myset** is selected, **OK**, **OK** (**Reset**, with **Basic** in the row), ▲ (**Yes**), **OK**. To live view. Press **Fn**, then **MENU**. Then step 1's path: is Debug Log still **On**? If not, set it On | Live view in P with no My1. Fn opens the Live Guide | My1 still on: press **Fn**; if that does not leave, step 7. Note it |
| 12 | (skip) Step 2 with **Myset2** (its row in Reset/Myset shows **No Data**). Press **Fn**. **ON/OFF** twice | Nothing happens, and a normal start in P | My2 appears, or the start is not normal: stop and note what the monitor shows |
| 13 | **ON/OFF**. Copy `EPM2LOG.BIN` and the photos from the card | | |

Paths are from emulator runs on this image without a card: `results/sheet-dry-run.png` (steps 1 to 8 in order; the lab
shows Body : 0.0), `results/debug-log-path.png`, `results/spot-metering-page.png`, `results/reset-panel.png`. Rows are
named where a card or a lens changes a list: Card Setup above Reset/Myset and Eye-Fi above Debug Log are greyed
without a card, and the cursor skips a greyed row. Steps 9 to 12 are the base build's steps 9, 10, 12 and 13; their
runs are in `scripts/base-scenarios.sh`.

## 12. Method

- `scripts/mkspec_coverage.py` writes the spec and the build description. It asserts the lists of stock and of the
  base build, and that every other id is where it was.
- `scripts/lists.py [IMAGE.BIN] [ID…]`, `scripts/listcmp.py OLD.BIN NEW.BIN`, `scripts/immscan.py VALUE…`.
- `scripts/lab.sh IMAGE.BIN STATE_IN STATE_OUT OUTDIR TOKEN…` runs `scripts/probe.mjs` (the first candidate's probe
  with the settings watch `IDWATCH`, a card, OK held, and the steps `user`, `setv`, `bank`). The variable is not
  named WATCH, because zsh ties that name to an array. In the lab `CUSTOM2` is Fn and `CUSTOM1` is ◉.
- `scripts/trace.sh IMAGE.BIN STATE OUT.tsv`, `scripts/base-scenarios.sh IMAGE.BIN STATE FIRST.BIN`. In the kept table the runs
  `playback` and `update-start` are from a second run of those two, after the script got a card without a picture
  and the saved state for them.
- States come from `emulator/mkstate IMAGE build/emu/state/NAME.json p`. Menu keys: MENU toggles the mode screen in
  live view, so a path must end with the exact number of MENU presses. After Myset n → Yes the monitor shows
  Shooting Menu 1, one MENU from live view.
