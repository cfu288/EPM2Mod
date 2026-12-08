# Feasibility: a Myset on a mode-screen entry (issue #40)

Date: 2026-12-03. Read-only research. Nothing in the repository was changed.
Labels: **V** verified now (firmware bytes, emulator run or manual page), **I** inferred, **U** unknown.
`SCRATCH` is this session's scratch folder. `REPO` is the repository. All firmware addresses are stock v1.6, block 0.

## 1. Summary

**Verdict: feasible, but it needs named probes.** The E-PM2 firmware holds the E-P5's whole "Myset as a mode"
machinery. In the emulator, one changed byte made the iAUTO entry load Myset1: the live view showed the firmware's own
"My1" badge, the Myset's shooting mode and settings, and it came back after power-off. Missing are the lookup that
binds an entry to a Myset, and a guard: an entry bound to a never-saved Myset faulted at every start in the emulator.
Recommended: one row "iAUTO → Off / Myset1–4" and about 70 B of code in two hooks of segment 3. Use: 5 presses.
Code space is the tight resource.

## 2. The manuals

Both PDFs came from the maker's server (`download.omsystem.com/pages/inst/MODEL/manual_MODEL_ENU.pdf`), not a mirror.
Text: `uv run --with pypdf --with cryptography python SCRATCH/issue40/scripts/pdf2txt.py`. The Myset column of the
menu directory is a tick symbol that the text loses, so those pages were rendered and read as pictures.

| File | sha256 | Pages |
|---|---|---|
| `manual_epm2_ENU.pdf` | `9b5f1f8dcdee4afe0ff096850b512118d93d9a1e5db115790ff07becfd8b1963` | 133 |
| `manual_ep5_ENU.pdf` | `58986011ef54e919ee064d534930ff126de968d4c0a4932d3b6af4f3c6447987` | 149 |

Page numbers are the printed ones (they equal the PDF page numbers in both files).

| Question | E-PM2 | E-P5 |
|---|---|---|
| How many | p. 59: "Up to four sets of preselected settings can be stored." | p. 63: the list Myset1 to Myset4 |
| What it is | p. 59: "Restore preselected settings for P, A, S, or M mode. The shooting mode does not change." | p. 63: "You can save the current camera settings for modes other than shooting mode. Saved settings can be called up in P, A, S, and M modes." |
| What is stored | p. 111–114, column "*1: Can be added to [Myset]." Ticked (read from the page pictures of p. 111–112): Picture Mode, image quality, Image Aspect, Digital Tele-converter, drive, Image Stabilizer, Bracketing, RC Mode, Rec View, AF Mode, Full-time AF, AEL/AFL, Focus Ring, MF Assist, AF Illuminat., Face Priority, Button Function, Dial Function, Dial Direction, Lock | p. 126–130, same column. Mode Dial Function itself is not ticked (p. 128: default "Off", restored by a Full reset only) |
| What is not stored | Not ticked on p. 111–112: Card Setup, Multiple Exposure, the Playback Menu, date, language, monitor brightness, Menu Display, Reset Lens, BULB/TIME Focusing, Set Home. Pages 113–114 were read as text only | Not read row by row |
| Recall, way 1 | p. 59, "Using Myset": "1 Select [Reset/Myset] in Shooting Menu 1. 2 Select the desired settings ([Myset1]–[Myset4]) and press OK. 3 Select [Set] and press OK." | p. 63: the same three steps |
| Recall, way 2 | p. 79, Button Function: "Myset1 – Myset4 The settings switch to the registered Mysets while the button is pressed." | p. 85: the same sentence |
| Recall, way 3 | None in the manual | p. 77: "Mode Dial Function: Customize the shooting mode set by the mode dial. You can apply saved Myset settings." |
| The mode screen | p. 17: "1 Press the MENU button to display the top menu. 2 Use ◀▶ to select a shooting mode. In the P/A/S/M column, use ▲▼ to highlight P, A, S, or M. 3 Press OK. In SCN and ART modes, a menu will be displayed." Touch: p. 44, "Tap the shooting mode icon to display the top menu. Tap the desired shooting mode." Help text on that screen: p. 73, "Mode Guide: Choose [Off] to not display help when choosing a shooting mode." | p. 15: "Use the mode dial to select the shooting mode." |
| Settings outside P, A, S, M | p. 99: "In modes other than P, A, S, and M, default settings are restored when another shooting mode is selected or the camera is turned off." | p. 107: the same rule for the dial |

**The E-P5 manual says no more about Mode Dial Function than the one sentence on p. 77 and the default on p. 128.** It
does not say which dial positions can take a Myset, what happens to the position's own mode, or whether changes made
in the position are kept. The answers below come from the E-PM2 firmware and the emulator, not from the E-P5.

## 3. What the project already knew

- `TODO.md` (origin/main), "Myset": check whether four added rows are saved in a Myset. It is about Myset content, not
  about recall.
- `experiments/2026-11-19-light-box/NOTES.md`, `gen/light-box/mkspec.py`, `gen/snap-focus/mkspec.py`: panel 651
  "Mode Dial Function" exists and no menu reaches it. Those builds reuse parts of it. Re-checked in section 4.6.
- `experiments/2026-11-08-feature-map/sections/16d-…tsv` rows 0x7E700E89 and 0x7E700F12 ("probably: mymode store /
  clear") and `06-app-components.md` (`API_MODE_DIAL_MY_SET1..4`, "a superset across models", inferred). Both re-read
  here; the "superset" guess is wrong: the path works.
- `experiments/2026-11-19-modern-features/NOTES.md` line 73: "Mysets as on-screen modes C1 to C4 … Own", labelled
  inferred. It is firmware-supported, not our own to write.
- `experiments/2026-12-02-pict-dump/NOTES.md` (branch `exp/pict-dump`): the GUI pictures are a separate flash area
  (0x41040000), written by a `T101` update file; that write is untested and needs the owner's agreement.
- No branch or worktree has a Myset or mode-screen experiment. `git grep -il myset BRANCH` on the 22 local branches,
  origin/main and origin/exp/snap-focus-probe-2 gives 5, 8 or 10 files per branch; the 10 of origin/main were read and
  are the ones above or pass mentions. The untracked folders `2026-11-22-lut-import` and `2026-12-01-ghidra` have no
  hit; `2026-11-22-pana-ring-survey` has one pass mention.

## 4. Firmware findings

Tools: `tools/fwmap.py fn ADDR --dis`, `tools/disasm.py`, `gen/lss-menu/blob.py` (menu texts), the function database
`build/map/`, and `SCRATCH/issue40/scripts/` (`rd.py`, `items.py`, `find490.py`, `txt.py`, `pinned_diff.py`).

### 4.1 Storage (V)

| Thing | Where | Evidence |
|---|---|---|
| Myset banks | prm tag 0x85D4: 12,618 u32 = 9 banks × 1,402 values (2 planes × setting ids 0–700), class MODE | loops to 1402 in 0x7E67FB54 and 0x7E67FB90; `07-settings.tsv` row 0x85d4 |
| Working set | prm tag 0x8B64: 1,402 u32 | same two functions |
| Bank → working set | 0x7E67FB54(bank) | disassembly; emulator trace |
| Working set → bank | 0x7E67FB90(bank) | disassembly; emulator trace |
| Bank numbers | 0 = the settings outside a Myset mode. 1–4 = Myset1–4 as Reset/Myset applies them ("custom"). 5–8 = Myset1–4 as a mode or a held button applies them ("mymode") | 0x7E6FCCC8 maps 1–4 to 5–8 unless the caller's kind is 1; 0x7E6FFF86 |
| "Set" flags | settings 1000–1007 (tag 0x8981, 8 bytes): 1000–1003 for banks 1–4, 1004–1007 for banks 5–8 | 0x7E700E89; emulator: after a save of Myset1 the bytes are `01 00 00 00 01 00 00 00` |
| Mode dial state | prm tag 0x9954 (u32, class MODE), read by 0x7E68EB00 | disassembly; emulator: 1 = P, 2 = A, 3 = S, 49 = iAUTO, 53 = Myset1 |
| Dial-state table | RAM 0x602AE194 (image 0x7E8DE654), 6-byte records {code, bank, mode, sub}: codes **53, 54, 55, 56 → bank 1–4 with mode 1** ("take the mode from the bank") | dumped from emulator RAM; decoder 0x7E6FCCF3 |

### 4.2 Save and apply routines (V: disassembly and emulator trace)

| Routine | Address | Arguments | What it does |
|---|---|---|---|
| mcon_if_save_custom | 0x7E6FCF0C | d0 = code 53–56 | 0x7E700E3A: setting 43 := setting 24 (the shooting mode), then 0x7E700E89 stores bank 1–4 |
| mcon_if_save_mymode | 0x7E6FCE2E | d0 = code 53–56 | the same for bank 5–8 |
| mcon_if_load_custom | 0x7E6FCE7C | d0 = code 53–56 | 0x7E700DAE(bank, **current** setting 26, current 109): the shooting mode stays; then setting 660 := 1–4 |
| mcon_if_load_mymode | 0x7E6FCDE8 | d0 = code 53–56, or 0 to restore | if a code and setting 41 = 0: stores the current settings in bank 0 first. Then 0x7E700DAE with the table's mode 1: **the mode comes from the bank's setting 43** |
| mcon_if_camera_set | 0x7E6FCDB7 | d0 = dial code | a mode change; with 53–56 it saves bank 0 and loads bank 5–8 |
| mcon_if_camera_start | 0x7E6FCD6E | d0 = dial code | the same at start-up |
| mcon_if_clear_custom / clear_mymode | 0x7E6FCF32 / 0x7E6FCE55 | d0 = code | 0x7E700F12: flag := 0, bank := ROM defaults (0x7E706D9D); for banks 5–8 also setting 490–493 := 0 |
| loadCustomSetting | 0x7E9E77E6 | a0 = object, d0 = bank, d1 = 0 Myset / 1 held button / 2 restore | refuses while a picture is taken; queues the load; 0x7EA4221A picks load_custom, load_mymode(code) or load_mymode(0) |
| changeMode | 0x7E9E728B | d0 = API mode | converts to a dial code and queues mcon_if_camera_set |

All of these are in segment 1 (mode controller, 0x7E6FCA60–0x7E70787F) or segment 2 (0x7E9E…). They use the camera-info
lock (0x7E680266) and run from the GUI's command queue. A hook should change the argument of an existing call, not call
them from a new context.

Emulator, stock image (`SCRATCH/issue40/emu/e4`, `e5`, contact sheets `sheet.png`):

- Reset/Myset → Myset1 → ▶ → [Set] → OK saves. Trace: `save_custom(53)` → store bank 1, then `save_mymode(53)` → store
  bank 5. **One save writes both banks.** The screen's own help text: "Set current shooting mode and settings."
- Reset/Myset → Myset1 → OK → [Yes] → OK applies. Trace: `loadCustomSetting(0, 0)` → `load_custom(53)` →
  `0x7E700DAE(1, 4, 0)`. Saved in P with Picture Mode Natural, applied in A with Muted: the result was A with Natural.
  **Apply from the menu does not change the shooting mode** (as the manual says).

### 4.3 The held button (V static, not shown in the emulator)

Fn Function codes 2263–2266 → 0x7ECD9145 → loadCustomSetting(n, 1) → `mcon_if_load_mymode(code)`: bank 0 := current
settings, then bank 5–8 is loaded with the Myset's own shooting mode. Release → 0x7ECD924A → loadCustomSetting(n, 2) →
`mcon_if_load_mymode(0)` → bank 0 comes back. The flag 0x602B303C marks "held". In the emulator Fn was set to Myset1
(`e11/sheet.png`: "Shooting with My1 while pushing Fn button"), but holding the key did not reach 0x7ECD9145
(`e12`). Why is unknown; the verdict does not depend on it.

### 4.4 The mode screen (V)

| Part | Address | Content |
|---|---|---|
| Open | 0x7EDFDA2A `userMenuTopMenu::initTopMenu` | reads the dial state through getModeDialState (API 0x7E99D540 → 0x7E68EB00) and puts the cursor on the record with that API mode |
| Entry table | 0x7F00E0D0, 9 records of 12 B {u32 API mode, u16 help text, u16 picture, u8 entry id} | ART 15 / 1331 / 347 / 2; iAUTO 2 / 1328 / 348 / 3; SCN 3 / 1330 / 349 / 4; movie 5 / 712 / 350 / 5; P 9 / 717 / 351 / 6; A 10 / 718 / 352 / 7; S 11 / 719 / 353 / 8; M 12 / 720 / 354 / 9; SETUP 0 / 1329 / 359 / 10 |
| OK handler | 0x7EDFDCC4, jump table 0x7F00E224 by entry id | iAUTO, movie, P, A, S, M: 0x7EDFDD57 looks the record up and at **0x7EDFDD67** (`mov (a0),d2`, then `call 0x7E99D2DD`) passes its API mode to setModeDialState (API 0x7E99DEBA → 0x7E9E88E2 → tag 0x9954). ART (0x7EDFDD21, `mov 15,d0`) and SCN (0x7EDFDD2C, `mov 3,d0`) have the mode as a constant and then open their list |
| Mode change | 0x7ECD5270 → 0x7ECD365F (reads the dial state; its jump table 0x7EED2464 covers states 2–19) → 0x7ECD4C76 → changeMode | call chain captured in the emulator (`STACK=7e9e728b`) |

The emulator draws this screen without its pictures: only the MENU badge and the help text (`e1/02-top.png`,
`e12/sheet.png`). Keys and OK work on it.

### 4.5 Traces of the E-P5's Mode Dial Function (V)

| Trace | Where |
|---|---|
| Menu panel 651, title text 1353 "Mode Dial Function", help 1354 "Set registered Mysets to the mode dial." | sub-item records 116–119 at 0x7EFEFE0C: {651, 1353, setting 490–493, …, text 604–607 "Myset1"–"Myset4"} |
| Its four pickers | lists 652–655, descriptors 0x7F00C75C, 9 items each: P 1, A 2, S 3, M 4, movie 8, SCN 7, ART 6, iAUTO 5, Off 0 |
| Settings 490–493 (tag 0xDEA1, 4 bytes) | mode-controller record 0x7E84C78C; after-write routines 0x7E704663… and 0x7E7067F1…: a value given to one Myset is cleared from the other three |
| API modes 16–19 `API_MODE_DIAL_MY_SET1..4` | strings 0x7EBFCF57…; changeMode turns 16 into dial code 53 (emulator) |
| Live-view badge "My1" | emulator screenshots `e6`, `p1` |
| No stock row opens the panel | text id 1353 occurs in the menu tables only in the four records; Custom Menu B shows Button Function, Dial Function, Dial Direction and Lock (`e11/sheet.png`) |
| **Missing: the lookup** | With setting 490 = 2 (A) written into the working set, choosing A gave plain A (`e10`): the mode screen does not read 490–493. The four other code sites with these numbers are the clear routine and the after-write routines. A u32 list 490–493 at 0x7EC1BF0C has no reader that the function database finds (U) |

### 4.6 The path works when the mode screen asks for it (V, emulator)

Scripts: `SCRATCH/issue40/scripts/probe.sh IMAGE STATE OUTDIR STEP…` (runs `mysetprobe.mjs`: keys, screenshots,
traces, `REMAP`, `poke8`). States come from `emulator/mkstate`.

| Run | Image | What was done | Result |
|---|---|---|---|
| `e6` | stock | changeMode's argument changed from 10 (A) to 16 | `camera_set(53)`: bank 0 := current, bank 5 loaded. Badge My1, mode P and Picture Mode Natural from the Myset. A change made there (Vivid) was gone after S was chosen, and the settings from before the Myset (Muted) were back. Choosing the entry again gave Natural again |
| `p1` | `build/snap-focus.BIN` (sha256 `0a4ba875…`, the pinned build) | one byte in RAM: 0x7F00E0DC 02 → 16, the iAUTO record's API mode. Myset1 saved in A with Muted; then P with Natural; MENU ◀◀◀ OK | `setModeDialState(16)` → `changeMode(16)` → `camera_set(53)`. Badge My1, **mode A, Muted**. MENU again: the cursor is on the iAUTO entry |
| `p2` | pinned | boot from the state `p1` left (table not changed) | `camera_start(53)`: **My1, A, Muted at power-on**, stock code only. With no matching record the mode screen's cursor is on SETUP |
| `p6`, `p7` | pinned | in My1: Reset/Myset → Myset1 → [Reset]; then a boot | both flags and setting 490 := 0, dial state stays 53; the boot gives My1 with default settings, no fault |
| `p8`, `p9` | pinned | the entry bound to Myset2, which was never saved | **fault at 0x7E68B944** (`divu d2,d0` in `api_rec_Calculate_MediaRemain_Ext`: a divisor made of settings is 0, the bank is all zeros). The dial state 54 was already stored: **the next boot faults at the same place** |

`pinned_diff.py`: the pinned build leaves every routine and table of sections 4.1–4.5 as stock, except sub-item record
119 (Myset4's row, now Light Box) and the descriptors of lists 654 and 655 (now Preset MF distance and Light Box). It
also writes its own texts into ids 1353 and 1354 at run time (`gen/snap-focus/mkspec.py`, `T_INF`, `T_PMF`). Records
116–118 and lists 652 and 653 are unchanged.

## 5. Free space now

Command (in a copy of origin/main, so the repository's files were not written):
`uv run python tools/freespace.py map`, then the free runs of each USABLE row of `docs/reference/code-space-map.tsv`.
The committed map is older than the pinned build; these are the regenerated numbers.

| Region | Free, usable as code | Free, data only | Runs of 12 B or more |
|---|---|---|---|
| segment 2 | 443 B | 0 | 40 (0x7EBF25D8), 25 (0x7EBF3B94), 24 (0x7EBB2EE8), 20, 19, 19, 17, 16, 16, 14, 14, 12 |
| segment 3 | 0 | 111 B | 24 (0x7EE40838), 24 (0x7EE46D70), 22 (0x7EE53D54), 12 |
| segment 1 | 107 B | 0 | 89 (0x7E69ED32) |
| kernel range | 22 B | 0 | 14 |

`uv run python tools/freespace.py check --build data/builds/snap-focus.json` prints PASS for every op of the build's
specs; its last step (`check_sram_callers`) needs `EPM2_BINUTILS` set in a copy and was not rerun.

## 6. Design options

Press counts are from the emulator's key paths, from live view in P, with no card. With a card the Reset/Myset path
has one more ▼ (I: Card Setup is grey without a card). Byte counts for new code are estimates from instruction sizes;
nothing was assembled.

| | (a) Guide only | (b0) Fixed byte | (b1) Row "iAUTO" | (b2) Mode Dial Function as on the E-P5 | (c) Own entries on the mode screen |
|---|---|---|---|---|---|
| User story | "I hold Fn and shoot with my preset", or "I apply a Myset in the menu" | "iAUTO is always Myset1" | "I choose which Myset the iAUTO entry loads, or Off" | "I give Myset1 and Myset2 each an entry: iAUTO, movie, P, A, S or M" | "The mode screen has My1–My4 beside the modes" |
| Presses to use | Fn: 1, held. Menu: 10 (MENU ▶ OK ▶ OK ▼ OK ▲ OK MENU) | 5 (MENU ◀◀◀ OK); back to P: 5 | 5; back: 5 | 3 on the movie entry (MENU ◀ OK), 5 on iAUTO | about 3–5 |
| Presses to set up | Fn: about 20, once | none | about 12, once (Custom Menu B → row → value → OK) | about 14 per Myset, once | none |
| Menu items added | 0 | 0 | 1 row, 5 values | 1 row, 2 sub-rows, 7 values each | 4 entries with pictures |
| New bytes | 0 | 1 (0x7F00E0DC) | about 50 B code at the OK handler (lookup and guard) + about 20 B so the cursor opens on the entry + one Custom Menu row. Value texts are stock (Off 1371, Myset1–4 604–607), label stock (iAUTO 1674) | about 100 B + 40 B code, the parent row, edits in place of records 116–118 and lists 652–653, one or two new texts | pictures in the pict area, and changes in three functions that are written for 9 records |
| Against free space | fits | fits | fits only split over two segment-2 runs (40 + 25) or in segment 1's 89 B run | does not fit the free runs: needs a new code area first | not measured |
| Reuses (camera-tested) | stock | stock path of section 4.6 | Custom Menu row and picker re-keying (`custom-menu-rows-6`, `snap-menu`, camera log 2026-12-02); a dormant setting as a row (`log-menu`) | the same | none |
| New | a guide page | no guard | two hooks in segment 3 (0x7EDFDD67, 0x7EDFDA5F) | two hooks, a generic lookup | pict write path (untested) |
| Lost | Fn's other function | iAUTO and its Live Guide, for every user | iAUTO while a Myset is assigned | the chosen entries' own modes | nothing |
| Power-off/on | menu apply is kept; Fn ends on release | My1 again, reloaded from the bank (V emulator) | the same | the same | the same |
| A mistake costs | nothing | **a start-up fault that a reflash does not clear** if the Myset was never saved (section 4.6, `p9`): the state is in the settings, and stock handles it the same way | a freeze on OK at the mode screen if the hook is wrong (segment 3, runs only on that key: a card update recovers). The guard keeps the never-saved state out | the same | wrong GUI pictures until the area is rewritten |

In every (b) option the Myset brings its own shooting mode: the entry shows P, A, S or M with the My1 badge, not iAUTO.
Changes made in the Myset mode are dropped on leaving it and at power-on; the settings from before come back
(V emulator). ART and SCN entries are left out: their handlers hold the mode as a constant and then open the filter or
scene list.

## 7. Recommendation and first step

**Option (b1).** It is the request's own example ("press MENU once and select iAuto"), it adds one menu item, and
its code is the only variant that fits the measured free runs. Option (b2) is the E-P5's design and the firmware's own
panel, but it needs a new code area, two new texts and a rebuilt panel (Myset4's row and two of its four pickers are
in use by Light Box and Preset MF distance). Option (b0) must not be flashed: it has no guard.

First step, emulator only, no flash:

1. Write the forward hook with the guard (translate only when setting 1004 + n − 1 is 1) and the cursor hook; make a
   test build; run `emulator/hookcheck.py`, `emulator/boot-test`, `emulator/update-path-test`.
2. Repeat runs `p1`, `p2`, `p6`–`p9` on it with `probe.sh`. Pass: a never-saved Myset gives plain iAUTO and the dial
   state stays 49.

## 8. Unknowns and their probes

| Unknown | Probe |
|---|---|
| Does the camera fault as the emulator does on a never-saved Myset? (The emulator's settings start empty; a camera's banks may hold defaults. What the CPU does on a divide by zero is not known here.) | Do not test on the camera. The guard removes the case; emulator step 2 proves the guard |
| Reset → Full or Basic while in a Myset mode: is the dial state reset (`api_user_Reset_ModeDialState` 0x7E68F004 exists)? | Emulator: in My1 run Reset → Full → Yes, read tag 0x9954, boot again |
| Is the row's setting, and are settings 490–493, part of the Myset bank lists (415 and 428 ids at 0x7E84…)? A Myset load must not change the assignment | Emulator: assign, save a Myset, change, load, read the setting |
| Picture, capture, movie button, sleep and playback in a Myset mode | One camera run on the guarded build: save Myset1 in A with a film simulation; choose iAUTO; note the badge, the mode letter and the Picture Mode icon; take a photo and read Picture Mode in its EXIF; record a movie; power off and on; choose P; Debug Log on for the whole run |
| Mode chosen by touch (manual p. 44): same handler? | In the same camera run: tap the mode icon, tap iAUTO |
| The mode screen's pictures and cursor on the real screen | The same run; the emulator cannot show them |
| Where 70 B of code go | `tools/freespace.py check` on the spec; a split over 0x7EBF25D8 (40 B) and 0x7EBF3B94 (25 B) or the segment-1 run |

## 9. Not checked

- The E-P5's firmware: how its own lookup reads settings 490–493. Its code may be shorter to copy than to write.
- Why the held Fn key did not load the Myset in the emulator.
- The reader of the list at 0x7EC1BF0C, and the four other places that hold the number 651.
- The Myset column of the E-PM2 manual p. 113–114 and of the E-P5 p. 126–130 row by row.
- Whether Mysets can go on the ◉, ▶ and ▼ button functions (the manual says the options differ per button).
- Movie mode, ART BKT, RAW Data Edit, interval shooting and the project's own rows inside a Myset mode.
- The bytes of the new code: estimates only.
- `freespace.py check`'s last step on the pinned build.
