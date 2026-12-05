# Myset button, second candidate: a person can always leave a Myset

Date: 2026-12-05. A candidate, not flashed. Build `data/builds/myset-button-2.json`, spec
`data/specs/myset-button-2.json`, sha256 `00844e3761f8ed870b176bb9eee08bbe7b2dd2ea8ed075edf8c885df503cde9b`.
Firmware screen: **Body : 1.6  EPM2Mod 2026.12.14** (pinned build and first candidate: 2026.12.08).

First candidate: [../2026-12-04-myset-latch/NOTES.md](../2026-12-04-myset-latch/NOTES.md) (build `myset-latch`, flashed
on 2026-12-05, works). Requirements R1–R11 and the UX study: branch `exp/myset-modes`,
`experiments/2026-12-05-myset-modes/` (README.md, NOTES.md, UX.md).

Labels: **V** verified (firmware bytes read here, or an emulator run named here), **I** inferred, **U** unknown.
Addresses are stock v1.6, block 0. "Mode dial state" is the firmware's saved value for the shooting mode (prm tag
0x9954: 1–4 = P, A, S, M, 53–56 = Myset1–4; the API gives 9–12 and 16–19). "Emulator" is the boot lab with the built
image, no lens, no card, no picture, and the stand-in for start check 15 (first candidate's notes, section 1).

## 1. What changed from the first candidate, and why

The UX study found that a person can be stranded with a Myset on: the button loses its function (Reset → Basic, a
changed Fn Function, a menu recall of a Myset saved before the button was set), and the screen that MENU opens
cannot change the mode. This build removes both.

| # | Requirement | Built | Label |
|---|---|---|---|
| E1 | The mode screen works with a Myset on and leaves it | Yes. The cursor stands on the shooting mode from before the Myset. OK on any entry gives that mode with the settings from before the Myset | V emulator; the screen's pictures U (the lab does not draw them) |
| E2 | Reset → Basic and Reset → Full leave the Myset | Yes. Full: stock (iAUTO, Mysets cleared). Basic: through E3, because it sets every button back | V emulator |
| E3 | A Myset is never on while no button is set to it | Yes, one check (FIX) in the mode-change handler of the shooting state, which runs at the start, at each return to live view and at a function-key press | V emulator |
| E4 | Help text "Press to switch to this Myset. Press again to return." | Yes, the full text, on Fn, ◉ and L-Fn, in every menu language. It sits in block 1, over the stock help texts it replaces. No code and no block-0 space | V emulator (English, Fn and ◉), V bytes (34 languages) |
| E5 | The first candidate's behaviour, and no change without a Myset on a button | Yes. The first candidate's code and data are in the spec byte for byte | V emulator, menu crawl |
| E6 | A never-saved Myset cannot be loaded | Yes. The new code never sets a Myset state | V emulator |

Nothing was left out.

## 2. Findings in the firmware

| Finding | Evidence | Label |
|---|---|---|
| **Why the mode screen had no entries.** The open routine 0x7EDFDA2A calls getModeDialState and searches the entry table 0x7F00E0D0 (9 records of 12 B: API mode, help id, picture, entry id 2–10) for that mode. Only on a match it writes the cursor (bytes 0 and 16 of the screen's state). No record has 16–19, so the cursor stays 0. The arrow handler 0x7EDFDC27 finds no row for entry 0 in its table 0x7F00E13C and does nothing. The OK handler 0x7EDFDCC4 takes its default branch for an entry outside 2–10 (result codes 3 and 2), which opens the menus | code read; `results/mode-screen-first-candidate-and-this-build.png`, first picture | V |
| OK on an entry 6–9 (P, A, S, M) looks up the record and calls setModeDialState; the other entries have their own branches. At the return to live view startShooting 0x7ECDCB10 compares the mode dial state with the one it kept (0x605EFE54) and sets the flag "mode dial changed" (0x605EFD80, setter 0x7ECD363D) | code read | V |
| The mode-change handler of the shooting state 0x7ECD5270 reads that flag at 0x7ECD533B, and with it set runs the mode change (0x7ECD365F, 0x7ECD4C76). It runs at the start, at each return to live view and at a function-key press. startShooting does not run at the start | trace of 0x7ECD5334, 0x7ECD533B, 0x7ECDCB10 | V |
| The call before the flag read, 0x7ECD5334 `call 0x7ECE631E`, prints the GUI log name "isEndingServiceSubAppMdlEndService == false". 0x7ECE631E tests "log on" (0x7ECE6408) and prints; it returns nothing that is used | code read | V |
| Button settings: the key handler 0x7ECD14F9 maps a key event to a setting id with the table 0x7EED0500 (27 rows, ids 47–56: ten buttons) and reads it with the GUI's getter 0x7ECD3975, which returns the function code (2263 for Fn = Myset1) | code read, table dumped, trace at 0x7ECD1529 | V |
| Which id is which button | not looked up; the check reads all ten | U |
| Leaving a Myset by the mode dial path does not bring back the Button Function of the settings from before: Fn Function changed with My1 on stays changed | `results/fn-function-changed-with-my1-on.png` | V |
| The shooting mode from before a Myset is setting 43 of bank 0 (3–6 = P, A, S, M), read with 0x7E67FBCC | from the first candidate (its LEAVE runs on the camera); the call's arguments were not read again | V camera for the result, I for the arguments |
| The language blobs of block 1 hold their pointer arrays as plain words (run-time addresses from 0xBFF3D000). The pinned build already replaces English texts in these blobs in place (`lss-menu`, `custom-menu-rows-6`) | `gen/lss-menu/blob.py`; bytes | V |

## 3. Design

No hook in segment 1 or the kernel range. All new code is in segment 2, called from two places in segment 3.

**E1, GMD2.** In the open routine the 13 bytes `mov (a0),a1; mov 0x7F00E0D0,a2; mov (68,a1),a1; calls (a1)` become
`mov 0x7F00E0D0,a2; call GMD2`. GMD2 calls getModeDialState. Below 16 it returns the value: the stock screen. For a
Myset it returns PREV, the shooting mode from before (9–12). The screen then opens as it does in that mode, and OK
runs stock code: setModeDialState, and at the return to live view the mode change, which loads the settings from
before the Myset. So MENU, OK does what the button's second press does.

The cursor is on the mode from before and not on the Myset's own mode, because OK without an arrow then returns the
camera exactly to where it was. PREV gives P when bank 0 holds no P, A, S or M (a guard; no key path to that state
is known).

**E3, FIX.** The log call at 0x7ECD5334 becomes `call FIX`. FIX reads the mode dial state. For a Myset it reads the
ten button settings 47–56 and compares each with the Myset's function code (2247 + the state). When none matches it
sets the mode dial state to PREV and the GUI's flag; the stock handler goes on, reads the flag and changes the mode.

Ways the assignment can be lost, all covered by the one check:

| Way | When FIX acts |
|---|---|
| Button Function changed in the menu | at the return to live view |
| Reset/Myset → Myset n → Yes with a Myset whose stored button functions differ | at the return to live view |
| Reset → Basic (sets the buttons back) | at the return to live view |
| Reset → Full | stock already leaves the Myset (iAUTO) |
| A start with settings in that state (a state from the first candidate or the pinned build, or settings changed by another tool) | at the start |

**E4, the help text.** In each of the 34 language blobs the text goes over the first run of adjacent stock help
texts that is long enough (110 B), and the pointers of the twelve help ids (1104, 1105, 1113, 1114; 511–514;
1437–1440) point at it. The list records keep their stock help ids, so the first candidate's twelve record edits
are gone. The generator asserts that no other id reads the changed bytes. One English text for every language, as
the mod's other added texts.

**The first candidate's part** is taken from `data/specs/myset-latch.json` op for op (157 B of code in nine runs, the
four dispatcher words, the four start-check bytes). `latch.s` is unchanged.

### Bytes

| Part | Bytes | Where |
|---|---|---|
| GMD2 and PREV | 35 | segment 2, 0x7EBF1F04 (1 B free after) |
| FIX, entry | 12 | segment 2, 0x7EBF34F2 (2 free) |
| FIXA, the test of the ten settings | 44 | segment 2, 0x7EBF2F3C (4 free) |
| FIXB, FIXC, FIXD | 10, 10, 11 | segment 2, 0x7EBF280A, 0x7EBF28D6, 0x7EBF25F5 |
| Call site of GMD2 | 13 in place | segment 3, 0x7EDFDA52 |
| Call site of FIX | 7 in place | segment 3, 0x7ECD5334 |
| Help text and pointers | 2,792 bytes differ | block 1, in place, 34 language blobs |
| First candidate | 157 + 20 in place | as before |

New code: 122 B in six free runs of the area 0x7EBF1090–0x7EBF3BAD, where code of the pinned build and of the first
candidate runs on the camera (V). The run at 0x7EBF1F04 is where `peaking-direct-3` had its code (it ran there,
[feasibility](../../docs/dev/feasibility.md)); the run at 0x7EBF2F3C held a table of `films12bw-doublex`. No build
after them holds these specs, so the bytes are stock in the pinned build (the generator asserts it). The ledger
counted both as current: `tools/space-ledger/superseded.tsv` has three new rows (these two, and `myset-latch` →
`myset-button-2`). This is a change to a shared file.

Free after this spec (`scripts/freeruns.py data/builds/myset-button-2.json`): in the area 184 B, the longest run
10 B (three of them, and six of 9 B). Elsewhere as before: 24 B at 0x7EBB2EE8 (segment 2, data so far), 22 B and
two of 24 B in segment 3's areas, 89 B in segment 1's area, the kernel range untouched.

## 4. Behaviour that differs from the first candidate

| Case | First candidate | This build | Label |
|---|---|---|---|
| MENU with a Myset on | a screen with no entries; OK opens Shooting Menu 1 | the mode screen with the cursor on the mode from before; OK leaves the Myset | V `results/mode-screen-first-candidate-and-this-build.png` (the entry's help text shows: P, and A after ▼) |
| A mode chosen there | not possible | that mode, the settings from before the Myset, My1 gone; the button switches the Myset on again from P, A, S, M | V `results/mode-screen-each-mode.png` (tags 1, 2, 3, 4, 10, 42, 49, 51) |
| SETUP chosen there | OK alone opened the menus | ▶, OK opens the menus, as without a Myset. The Myset stays on | V |
| Fn Function changed with a Myset on | stranded | the Myset is left at the return to live view; the new function works; P after a power cycle | V `results/fn-function-changed-with-my1-on.png` |
| Reset → Basic with a Myset on | stranded | the Myset is left at the return to live view. **The shooting settings are those from before the Myset, not reset ones** (exposure compensation +0.3 from before came back); the buttons are reset. A second Reset → Basic resets them | V `results/reset-basic-with-my1-on.png`, `results/reset-basic-settings-after.png` |
| Reset/Myset → Myset1 → Yes with a Myset saved before the button was set, Myset on | stranded | the Myset is left at the return to live view; the button has the stored function (Live Guide) | V `results/save-before-assign-recall.png` |
| A start in a stranded state (made on the first candidate's image) | stays stranded | P at the start | V `results/stranded-state-start.png` |
| Help of the entries | "Myset1" | "Press to switch to this Myset." / "Press again to return." | V `results/fn-function-changed-with-my1-on.png`, `results/preset-mf-with-myset-on-rec.png` |
| One GUI log name | printed | not printed (its call is FIX's) | V code |

## 5. Emulator results on the built image

All on sha256 `00844e37…`. "dial" is tag 0x9954 after the step.

| Run | Result | Screenshot |
|---|---|---|
| Press, press, long press (2.5 s), press, press; menus and playback with My1 on; power cycle; press | dial 53, 1, 53, 1, 53; 53 after the menus and playback; starts 53; 1 | `results/first-candidate-scenarios.png` 1–7 |
| Reset/Myset → Myset1 → Reset with My1 on; press; press; power cycle | stays on, flag 0; 1; 1 (No Data); 1 | same, 8–11 |
| From A, two buttons (Fn = Myset1, ◉ = Myset2): Fn, ◉, Fn, ◉, Fn, ◉ | 53, 53 (nothing), 2, 54, 54 (nothing), 2 | `results/two-buttons.png` 1–5 |
| My2 on by ◉: Fn Function → Live Guide; then ◉ Function → REC; power cycle | 54 (◉ still holds it); 2 at the return to live view; 2 | same, 6–9 |
| Preset MF on Fn with Myset1 on ◉ | both work, "PreMF: no lens" | `results/preset-mf-with-myset-on-rec.png` |
| A press in movie mode and in iAUTO | 10 → 10; 49 → 49 | none |
| Power cycle with no Myset on | as before | in the runs above |
| E1: My1 on, MENU, the entry, OK, for P, A, S, M, movie, SCN, iAUTO, ART | dial 1, 2, 3, 4, 10, 42, 49, 51; P shows 0.0, the value from before (the Myset has +0.7) | `results/mode-screen-each-mode.png` |
| E1: then Fn | 53 | none (first run of the session) |
| E2: Reset → Basic with My1 on; power cycle | 1 at the return to live view; 1 | `results/reset-basic-with-my1-on.png` |
| E2: Reset → Full with My1 on; power cycle | 49, flag 0; 49 | `results/reset-full-with-my1-on.png` |
| E3: Fn Function → Live Guide with My1 on; Fn; power cycle | 1; Live Guide opens; 1 | `results/fn-function-changed-with-my1-on.png` |
| E3: Myset1 saved before Fn was set; Fn on, off, on; menu recall; MENU; Fn; power cycle | 53, 1, 53; 53 in the menu; 1 in live view; 1; 1 | `results/save-before-assign-recall.png` |
| E3: the first candidate's image stranded (My1 on, Fn = Live Guide), its state started on this image | 1 at the start | `results/stranded-state-start.png` |
| E6: Fn = Myset2, never saved: press, press, MENU, OK, press; power cycle; press | 1 every time, flag 0 | `results/guard.png` 1–3 |
| E6: dial forced to 54 in RAM (never saved, no button set to it), MENU, MENU; power cycle | 1; 1 | same, 4 |
| The help text and every other text, all 34 language blobs of the image | the twelve ids read the help text; the other 1,958 ids are as in the pinned build; blocks 2 and 3 equal | script in the session, not kept |

### Checks (2026-12-05)

| Check | Exit |
|---|---|
| `uv run epm2mod make myset-button-2` | 0 |
| `uv run epm2mod make myset-button-2 --disable-ibis` | 0 (sha256 `174b0e22…`) |
| `uv run python tools/freespace.py check --build data/builds/myset-button-2.json` (and `--no-stabilizer`) | 0, 0 |
| `uv run python emulator/hookcheck.py data/builds/myset-button-2.json` | 0 (0 new transfers) |
| `emulator/boot-test data/builds/myset-button-2.json` | 0 |
| `emulator/update-path-test data/builds/myset-button-2.json` | 0 |
| `uv run python -m unittest discover -s cli/tests` | 0 (353 tests) |
| `uv run epm2mod generate --check` | 0 |
| `gen/run.sh --check` | 0 |
| Menu crawl `p-nocard-shallow`, pinned against candidate (`crawldiff.py`) | 0: of 357 screens one differs, the Firmware label (`results/firmware-label-pinned-left.png`) |

## 6. Known defects and doubts

- Reset → Basic with a Myset on does not reset the shooting settings (section 4).
- With a Myset on, the mode screen's cursor is on the mode from before, and live view shows the Myset's mode.
- The Myset is left when live view returns, not at the moment the button's function changes in the menu.
- Reset/Myset → Myset n → Yes with no Myset on still changes the button's function without a sign (stock).
- Stock, the pinned build and the first candidate still strand a person when they start with a Myset on and no
  button set to it. This build repairs that state at its first start.
- A press does nothing, with no message, in iAUTO, ART, SCN and movie mode, for "No Data", and while another Myset is
  on (unchanged).
- The help text is English in every menu language. Other languages were checked by bytes, not on a screen.
- The edit of the pointer words in the block-1 blobs is new; the pinned build edits only texts there. I: the run-time
  text writers of the pinned build change the same words in RAM.
- The handler 0x7ECD5270 can return before FIX (its test 0x7ECD5B04, and its "ending service" branch). FIX then runs
  at the handler's next run. I.
- L-Fn cannot be pressed in the lab. The lab's live view loses icons after a mode change (it does so after a stock
  ◉ press too).
- The mode screen opened by a touch on the mode icon was not driven.
- The area's free runs are now 10 B or less.

## 7. What only the camera can show

1. The mode screen with a Myset on: its pictures, where the cursor stands, any pause.
2. Whether live-view icons are missing after a press.
3. The start with FIX in the handler (timing), and the start in a Myset.
4. Reset → Basic and a changed Fn Function with a Myset on.
5. The help text on the picker.
6. Movie recording, sleep, the touch screen, a lens, the picture with a film simulation (as for the first candidate).

## 8. Camera test sheet

Build `myset-button-2`, sha256 `00844e3761f8ed870b176bb9eee08bbe7b2dd2ea8ed075edf8c885df503cde9b`. A card in the
camera, any lens, about ten minutes. Keys: ▲ ▼ ◀ ▶ are the arrow pad, OK its center button. Steps 8, 11 and 13 may be
skipped. Step 12 resets the buttons, so it comes late.

| # | Do | Expected | Another result means |
|---|---|---|---|
| 1 | **MENU**, ▶ (SETUP), **OK**, ▼, ▼, ▼ (Custom Menu), ▶, ▼ to **J. Utility**, ▶, ▼ to **Debug Log**, ▶, ▼ (**On**), **OK**, **MENU**, **MENU**. Then **MENU**, ▶, **OK**, ▼ to the wrench tab (**Setup Menu**), ▶, ▼ to **Firmware** (the last row), **OK**. Read it. **MENU** until live view | Debug Log shows **On**. Firmware reads **Body : 1.6  EPM2Mod 2026.12.14** | Another date: the flash did not take. Stop |
| 2 | **MENU**, ▶, **OK**, ▼, ▼, ▼, ▶, ▼ (**B. Button/Dial**), ▶ (**Button Function**), ▶ (**Fn Function**), ▶, ▲ or ▼ to **Myset1**. Read the text. **OK**, **MENU** until live view | "Press to switch to this Myset." / "Press again to return." | "Myset1" alone, or "Shooting with …": the help text did not change. Go on |
| 3 | **MENU**, ▲ or ▼ to **A**, **OK**. ▲, ▶, ▶, **OK** (exposure compensation +0.7). **MENU**, ▶, **OK**, ▶ (**Reset/Myset**), **OK**, ▼ (**Myset1**), ▶, **Set**, **OK**, **MENU** until live view | The Myset1 row shows **Set** | |
| 4 | **MENU**, ▲ or ▼ to **P**, **OK**. ▲, ◀, ◀, **OK** (0.0). Take a photo | P, 0.0 | |
| 5 | Press **Fn**. Take a photo. Note the icons at the left (flash, metering, AF mode) and at the right (white balance, drive, aspect) | **My1** above **A**, +0.7, all icons there | Nothing happens: step 2 or 3 failed. Icons missing: note which, and whether **OK**, **OK** brings them back |
| 6 | Press **Fn**. Note the icons | P, 0.0, no My1, all icons there | My1 stays: note it and go to step 7 |
| 7 | Press **Fn** (My1). Press **MENU**. Note what the screen shows and any pause. Press **OK** | The usual mode screen with **P** selected. After OK: live view in P, 0.0, no My1 | A screen with no modes, or OK opens Shooting Menu 1: the mode screen change does not work on the camera. **MENU** until live view, then **Fn** |
| 8 | (skip) Press **Fn** (My1). **MENU**, ▼, ▼ (**S**), **OK**. Then **MENU**, ▲, ▲ (**P**), **OK**. Press **Fn**, press **Fn** | S and no My1. Then P. Then My1, then P | My1 after S was chosen: the mode screen does not leave the Myset for other modes |
| 9 | Press **Fn** (My1). **ON/OFF**, wait five seconds, **ON/OFF**. Then press **Fn** | Starts with My1, A, +0.7. After Fn: P, 0.0 | Starts in P: the start left the Myset although Fn is set to it. Note it |
| 10 | Press **Fn** (My1). The path of step 2 to the list, ▼ to **Live Guide**, **OK**, **MENU** until live view. Press **Fn**, then **MENU** | Live view comes back in P, 0.0, with no My1. Fn opens the Live Guide | My1 still on: the check did not act. Do step 7 (MENU, OK) to leave |
| 11 | (skip) **ON/OFF**, wait five seconds, **ON/OFF** | P, no My1 | My1: note it |
| 12 | Step 2 again (**Fn Function** → **Myset1**). Press **Fn** (My1). **MENU**, ▶, **OK**, ▶ (**Reset/Myset**), **OK**, **OK** (**Reset**, Basic), ▲ (**Yes**), **OK**, **MENU**. Press **Fn**, then **MENU** | Live view in P with no My1 and exposure compensation 0.0 (the value from step 4). Fn opens the Live Guide. Then step 1's path: is Debug Log still **On**? If not, set it On | My1 still on: press **Fn**; if that does not leave, step 7. Note it |
| 13 | (skip) Step 2 with **Myset2** (its row in Reset/Myset shows **No Data**). Press **Fn**. **ON/OFF** twice | Nothing happens, and a normal start in P | My2 appears, or the start is not normal: stop and note what the monitor shows |
| 14 | **ON/OFF**. Copy `EPM2LOG.BIN` and the photos from the card | | |

Paths are from emulator runs on this image without a card (`results/debug-log-path.png`,
`results/firmware-path.png`, `results/fn-function-changed-with-my1-on.png`, `results/reset-basic-with-my1-on.png`). Rows are named where a card changes a list.

## 9. Draft guide (version 3 of UX.md, corrected to this build; not in `docs/guide`)

By rule 3 it is a draft until the camera sheet is run. Screenshots to use: the Fn Function picker at Myset1
(`results/fn-function-changed-with-my1-on.png`, first picture) and live view with My1
(`results/first-candidate-scenarios.png`, first picture).

> # Myset button
>
> A Myset is a saved set of camera settings: the shooting mode, the film simulation, white balance and the rest. The
> Myset button switches the whole camera to a Myset with one press of **Fn**, and back with the next press.
>
> ## Setup
>
> If the menu has no Custom Menu tab (gears icon), enable it in **MENU → SETUP → Setup Menu (wrench tab) → Menu
> Display**.
>
> 1. Go to **MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function**, press **RIGHT**, press
>    **UP** seven times to **Myset1**, and press **OK**.
> 2. Set the camera the way you want the Myset: shooting mode (P, A, S or M), film simulation, white balance and
>    anything else.
> 3. Go to **MENU → SETUP → Shooting Menu 1 → Reset/Myset → Myset1**, press **RIGHT**, choose **Set**, and press
>    **OK**. The row now shows **Set**.
> 4. Set the camera back to your usual settings.
>
> ## Usage
>
> 1. Press **Fn**. **My1** appears above the shooting mode letter, and the camera has the Myset's settings. **My1** is
>    the only sign that a Myset is on.
> 2. Press **Fn** again to leave the Myset. The camera goes back to the settings it had before step 1.
>
> You can also leave with **MENU**: choose a shooting mode and press **OK**.
>
> The Myset stays on when you turn the camera off.
>
> To change what the Myset holds, press **Fn**, change the setting, and repeat step 3 of Setup. A change you do not
> save is dropped when you leave the Myset.
>
> ## A second Myset
>
> 1. Press **Fn** if **My1** is on.
> 2. Go to **MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → ◉ Function**, press **RIGHT**, press
>    **DOWN** nine times to **Myset2**, and press **OK**. The **◉** button no longer records movies.
> 3. Set the camera for the second Myset, and save it as **Myset2** (Setup step 3, the **Myset2** row).
> 4. Set the camera back to your usual settings.
>
> Press **◉** for Myset2 (**My2**). With **My1** on, press **Fn** first: only one Myset is on at a time.
>
> ## Remove
>
> Set **Fn Function** back to **Live Guide** (Setup step 1, **DOWN** seven times from **Myset1**). A Myset that is on
> is switched off.
>
> ## Limits
>
> - The button does nothing in iAUTO, ART, SCN, movie mode and playback, and for a Myset that shows **No Data**.
> - Two Mysets have a button, three with a lens that has an **L-Fn** button.
> - A button set to a Myset no longer has its other function (Fn: Live Guide or Preset MF; ◉: movie recording).
> - A Myset is switched off when no button is set to it any more, for example after **Reset**.
> - **Reset** with a Myset on switches the Myset off and leaves your usual settings as they were. Run it again to
>   reset them.
> - **Reset/Myset → Myset1 → Yes** is the camera's own way to load a Myset. It shows no **My1**, keeps the shooting
>   mode, has no way back, and sets the buttons to what they were when the Myset was saved.
> - **Reset → Full** erases every Myset.

## 10. Method

- `scripts/mkspec_button2.py WORKDIR` writes the spec and the build description from `scripts/button2.s`,
  `data/specs/myset-latch.json` and the stock firmware.
- `scripts/lab.sh IMAGE.BIN STATE OUTDIR STEP…` runs the first candidate's `latchprobe.mjs` with the stand-in. States
  come from `emulator/mkstate`. In the lab `CUSTOM2` is Fn and `CUSTOM1` is ◉. Keys were 120 ms with 400 ms after.
- `scripts/freeruns.py BUILD.json [MIN]` lists the bytes that no spec of a build writes in the ledger's areas.
- The base state: Fn Function = Myset1; A with exposure compensation +0.7 saved as Myset1; then P with 0.0.
