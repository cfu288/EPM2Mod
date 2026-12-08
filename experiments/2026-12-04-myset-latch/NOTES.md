# Myset latch: a Myset on a button, on with one press, off with the next

Date: 2026-12-04. A candidate, not flashed. Build `data/builds/myset-latch.json`, spec `data/specs/myset-latch.json`.
Background and the mode-screen design this replaces: [FEASIBILITY.md](FEASIBILITY.md) (GitHub issue #40).
Labels: **V** verified (firmware bytes or an emulator run named here), **I** inferred, **U** unknown.
Addresses are stock v1.6, block 0. "Mode dial state" is the firmware's saved value for the shooting mode
(prm tag 0x9954): the E-PM2 has no dial and sets it from the MENU screen.

## 1. Why the held button did nothing in the emulator

Two causes, both V.

| Cause | Evidence |
|---|---|
| The first runs pressed the wrong key. The lab's `CUSTOM1` is the ◉ (record) button, `CUSTOM2` is Fn | With Fn Function = Myset1, `CUSTOM1` reached the Fn dispatcher 0x7ECD7A61 with code 44 (REC), `CUSTOM2` with code 2263 (Myset1) |
| With the right key, start check 15 refuses. The dispatcher first runs the function's start checks (0x7ECD167F → 0x7ECD1886; lists per code at 0x7EED0EE4). Check 15 (0x7ECD1D82, the GUI's log name `KEY_LLPSW_JUDGE`) wants `getKeyState(18)` not 0. The lab returns 0 | GUI log in the run: `KEY_LLPSW_JUDGE_NG : 0`. With d0 forced to 1 at 0x7ECD1D9F the stock function works: `results/stock-hold-with-stand-in.png` |

What switch key 18 is: U. On the camera the check passes in normal use (I: the manual documents the function).
Every emulator run below uses that stand-in (`SETD0=7ecd1d9f:1`). Check 15 is in the lists of 2263–2266 and of eleven
other functions, so it is not special to Myset.

The stock path, read and traced (V):

1. Key down → dispatcher 0x7ECD7A61(code) → table 0x7EED5254 → stub 0x7ECD7AFC → if the key is still down
   (0x7ECD30E9) → `startMyset` 0x7ECD9145: `getCustomState(n)` must be 1 (the stock guard for "No Data"), then
   loadCustomSetting(n, 1) → `mcon_if_load_mymode`: bank 0 := current settings, bank 5–8 loaded. It marks the function
   active for the key (0x7ECD7EEC).
2. Key up → release dispatcher 0x7ECD7BF0 finds the active function (0x7ECD7F36) → `endMyset` 0x7ECD924A →
   loadCustomSetting(n, 2) → bank 0 loaded again; the mark is cleared (0x7ECD7F10).
3. While the key is down MENU is ignored, and PLAY ends the Myset at once ("Forced endMyset" 0x7ECD937F):
   `results/stock-menu-and-play-while-held.png`.

The held state is RAM only (flag 0x602B303C, the active mark, 0x605EFE3C). It is not the state the firmware keeps at
power-off. The state it keeps is the mode dial state: 53–56 there means "Myset1–4 is the mode" (FEASIBILITY.md
section 4.6: badge, power-on, mode change all handled by stock code).

## 2. Which buttons offer Myset

Three button-function lists hold the codes 2263–2266 (V, 16-byte records {help, 513, label, 0, 0, icon, code, 0}):
Fn Function (records at 0x7F0053FC), ◉ Function (0x7F00559C stock, 0x7F0055AC in the pinned build) and L-Fn Function
(0x7F0057DC). The ▶ and ▼ lists do not. All three go through the same dispatcher, so one change covers them. The L-Fn
button (on some lenses) cannot be pressed in the lab: I.

## 3. The design

**The four entries change from "while held" to a latch. No menu item and no entry is added. The hold behaviour is
removed.** A separate set of latching entries would need four records per list in three lists, a moved list, new
codes in the mode controller's list and rules, and texts (what `snap-menu` did for one entry): there is no room for it.

A press does what turning the E-P5's mode dial to a Myset position does:

| Press when | Action |
|---|---|
| the mode dial state is P, A, S or M, and the Myset holds settings (setting 1004–1007 = 1) | `setModeDialState(16 + n)`, the GUI's flag "mode dial changed" (0x7ECD363D), then the firmware's own handler for a mode dial change in the shooting state (0x7ECD364D → 0x7ECD5270 → changeMode). Stock code stores bank 0 and loads the Myset |
| the mode dial state is this Myset | the same with the shooting mode from before. The mode controller keeps it as setting 43 of bank 0 when a Myset loads (read with 0x7E67FBCC; 3–6 = P, A, S, M) |
| anything else (iAUTO, ART, SCN, movie, another Myset latched, "No Data") | nothing |

Why not the stock held state without the release (loadCustomSetting(n, 1) and (n, 2) on alternate presses): that
state blocks MENU, PLAY ends it, and the start-up code does not know it. The mode dial state has none of these
problems, and its behaviour was already traced.

Three things the press path needed, each found in the emulator before it could reach a camera:

- The stock start check 12 (`MODE_MY_MODE_JUDGE` 0x7ECD1BE9) refuses a Myset function while the mode dial state is a
  Myset, so the second press would never arrive. Only the four Myset lists use it. Its byte in each list now repeats
  check 11, which the list has already.
- After the mode change the GUI looks at the keys again and runs the dispatcher again while the key is still down
  (three runs per press in the first build). LATCH now marks the function active as the stock function does and
  returns at once while the mark is set. The firmware's release handling clears the mark; its `endMyset` then asks
  for a restore, which does nothing because the held flag is not set (no bank traffic in the trace:
  `results/key-down-menu-release.png`).
- A first build made with the linker's `--relax` turned every `call` into `calls` (no register save) and faulted at
  the first press in the emulator. The jumps between the runs are now written by hand (macro `J16`).

### The guard

LATCH enters a Myset only when its "Set" flag is 1 (setting 1004 + n − 1, the flag of the bank it loads). The flag is
set only by a save, which fills the bank; Reset of a Myset fills the bank with defaults; Reset → Full sets the mode
dial state to iAUTO. So the state "mode dial = Myset with an all-zero bank" (the fault that repeats at every start,
FEASIBILITY.md runs `p8`, `p9`) has no key path in this build that I found. Section 5 shows each case.

### The spec

| Part | Bytes | Where |
|---|---|---|
| Code, 9 pieces joined by 3-byte jumps | 157 | segment 2, free runs of the area 0x7EBF1090–0x7EBF3BAD: 0x7EBF25D8 (29), 0x7EBF3B94 (24), 0x7EBF2FED (18), 0x7EBF2F2C (16), 0x7EBF29EF (17), 0x7EBF2954 (10), 0x7EBF3B00 (16), 0x7EBF2F12 (14), 0x7EBF10EC (13) |
| Dispatcher table 0x7EED5254: the four Myset codes → LATCH | 16 | segment 3, in place |
| Start-check lists: check 12 → 11 | 4 | segment 3, in place |
| Help text id of the 12 list records → 604–607 | 24 | segment 3, in place |

No hook in segment 1 or the kernel range. LATCH runs only on a function-key press in the shooting state.
After this spec the longest free code runs of segment 2 are 24 B (0x7EBB2EE8) and 19 B (0x7ECB0FED); in this area
14 B (0x7EBF34F2).

Help text: the stock texts say "Shooting with My1 while pushing Fn button" (ids 1104, 1105, 1113, 1114 for Fn;
511–514 for ◉; 1437–1440 for L-Fn; one text per button and Myset). A new text needs a free run for the string and a
writer for every language, and there is no run long enough. The records now point at the stock texts 604–607
("Myset1" … "Myset4"), so the help shows the entry's name and says nothing false. Ids 357–360 hold the same words,
but `snap-menu` keeps the high byte of two ◉ help words and a later spec may not change a kept byte.

## 4. Behaviour, case by case

| Case | What happens | Label |
|---|---|---|
| Press in P | badge My1, the Myset's shooting mode and settings | V `results/press-press-press-menu-playback.png` |
| Press again | the settings and mode from before; from A it goes back to A | V same; `results/from-a-and-back.png` |
| Long press (2.5 s) | one change | V `results/power-cycle-latched-and-long-press.png` |
| MENU while latched | works. The mode screen has no entry for a Myset: OK without moving opens SETUP, or selects the entry used last, which leaves the Myset. Its pictures are not drawn in the lab | V (keys), U (the screen) |
| Setup menu, playback, and back | still latched | V first sheet |
| Power-off and on while latched | starts latched (stock `camera_start(53)`); a press then goes back to the mode and settings from before | V `results/power-cycle-latched-and-long-press.png` |
| Power-off and on while not latched | starts as before | V `results/power-on-unlatched.png` |
| Mode chosen on the MENU screen while latched | the Myset ends, the settings from before come back (stock) | V FEASIBILITY.md runs `e6`, `e8`; one run that chose movie, on an earlier build of this spec |
| Reset/Myset → Myset n → Yes while latched | the Myset's settings are applied by the menu path and it stays latched. The Button Function saved in that Myset comes back with it (stock): if the Myset was saved before the button was set, the button loses its Myset function and the way out is the MENU screen | V one run (Fn went back to Live Guide) |
| Reset/Myset → Myset n → Reset while latched | stays latched with the settings in force; a press goes back; the next press does nothing (No Data); power-on is normal | V `results/reset-myset1-while-latched.png` |
| Reset → Full while latched | all Mysets cleared, mode iAUTO | V `results/full-reset-while-latched.png` |
| A second button with another Myset while one is latched | nothing. Whether stock keeps bank 0 on a direct change from one Myset to another is U, so it is not allowed | I (code: only from P, A, S, M) |
| iAUTO, ART, SCN | nothing | I (code) |
| Movie mode | the dispatcher is not reached (no LATCH call) | V one run, on an earlier build of this spec |
| Movie recording | ◉ set to a Myset no longer records, as with any other function on ◉ (stock). Recording in a latched Myset: U | I, U |
| Playback | the function keys' shooting functions do not run there | I |
| Fn = Preset MF with the Myset on ◉ | both work, latched or not ("PreMF: no lens" in the lab) | V `results/rec-button-with-preset-mf-on-fn.png` |
| Changes made while latched | dropped when the Myset ends and at power-on, as on the mode-screen path | V FEASIBILITY.md run `e6` |

## 5. The guard in the emulator

Run on the final build (sha256 `bf33d85e…`), Fn = Myset2, which was never saved (`results/guard-empty-myset2.png`,
`results/guard-after-power-cycle.png`):

1. Press: LATCH reads setting 1005 and returns. No `setModeDialState`, tag 0x9954 stays 1 (P).
2. Press again: the same.
3. Power cycle from the state saved after that: `camera_start(1)`, P. A press: the same.

## 6. Checks on the build (2026-12-04)

| Check | Exit |
|---|---|
| `uv run epm2mod make myset-latch` (free space, load order, boot checks) | 0 |
| `uv run epm2mod make myset-latch --disable-ibis` | 0 |
| `uv run python tools/freespace.py check --build data/builds/myset-latch.json` (and `--no-stabilizer`) | 0, 0 |
| `uv run python emulator/hookcheck.py data/builds/myset-latch.json` | 0 (0 new transfers) |
| `emulator/boot-test data/builds/myset-latch.json` | 0 |
| `emulator/update-path-test data/builds/myset-latch.json` | 0 |
| `uv run python -m unittest discover -s cli/tests` | 0 (353 tests) |
| `uv run epm2mod generate --check` | 0 |
| `gen/run.sh --check` | 0 |
| Menu crawl `p-nocard-shallow`, pinned against candidate (`crawldiff.py`) | 0: 357 screens, none differs |
| `emulator/boot/shotdiff.sh` through the Fn and ◉ pickers, 17 screens | 1: the 8 Myset entries differ (the help text), as meant: `results/picker-fn-myset1-pinned.png`, `results/picker-fn-myset1-candidate.png` |

## 7. Known defects and doubts

- The help of the twelve entries is only the entry's name.
- The Firmware screen shows the pinned build's label 2026.12.08.
- After a press the lab's live view shows fewer icons until the next screen change. It does the same after a stock
  held Myset is released and after a press that a start check refuses. On the camera: U.
- On the MENU screen the cursor does not show a latched Myset (see the table).
- The spec takes nine of the twelve free runs of 12 B or more that segment 2 had.
- The lab stands in for start check 15, has no lens, no picture and no card in these runs.

## 8. What only the camera can show

Save Myset1 in A with a film simulation as Picture Mode, after the button is set. Then note:

1. Fn in P: the badge, the mode letter, the Picture Mode icon; does the live view show the film simulation?
2. A photo: Picture Mode in its EXIF.
3. Fn again: mode and settings from before. Are all icons back?
4. Latched: MENU (what the mode screen shows), a menu visit, playback, sleep and wake, power-off and on.
5. A quick tap and a long press: one change each?
6. A button set to a Myset with "No Data": nothing happens; power-off and on is normal.
7. Movie: the record button in a latched Myset.
8. With Debug Log On for the whole run: `EPM2LOG.BIN`.

## 9. Method

- `scripts/mkspec_latch.py WORKDIR` writes the spec and the build description from `scripts/latch.s`.
- `scripts/latchprobe.mjs IMAGE.BIN STATE OUTDIR STEP…` is the boot lab's play with traces (`TRACE`), the GUI's own
  log names (`GUILOG`), the stand-in (`SETD0`) and held keys (`down:`, `up:`). Run it with `OM_EMU_DIR`,
  `OM_EMU_MODEL=E101` and the Node of `.nvmrc`. States come from `emulator/mkstate`.

Menu paths as the emulator showed them (no card):

- Save a Myset: MENU, ▶ (SETUP), OK, ▶ (Reset/Myset is selected), OK, ▼ (Myset1), ▶ ([Set]), OK.
- Fn = Myset1: MENU, ▶, OK, ▼, ▼, ▼ (Custom Menu), ▶, ▼ (B. Button/Dial), ▶ (Button Function), ▶ (Fn Function), ▶
  (the list, at Live Guide), ▲ seven times (Myset1), OK, MENU, MENU, MENU.
- ◉ = Myset1: as above to Fn Function, then ▼ (◉ Function), ▶ (the list, at REC), ▼ eight times (Myset1), OK.
