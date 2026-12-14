# Myset Cycle: step through saved Mysets with one Fn press (GitHub issue 99)

Date: 2026-12-14. Owner decision from the same day: add a new Fn Function entry called **Myset Cycle**. The existing Myset1 to Myset4 entries (one button per Myset; `docs/guide/mysets.md`) remain unchanged.

Labels: **V** verified (from firmware bytes read here or an emulator run named here), **I** inferred, **U** unknown.
Mode dial state: prm tag 0x9954 (1-4 = P, A, S, M; 53-56 = Myset1-4); the API returns 9-12 and 16-19.

## 1. User stories

1. I assign Fn to Myset Cycle once so that my single button cycles through my saved setups, since the E-PM2 has no mode dial.
2. Each Fn press moves to the next saved Myset, skipping empty Myset slots. Live view displays My1 to My4 just as it does today.
3. After the last saved Myset, the next press restores the mode and settings I was using before the first press.
4. If I turn the camera off while in a Myset, it powers back on in that same Myset, and the next press continues from there.
5. If no Myset is saved, pressing Fn does nothing.
6. The Myset1 to Myset4 entries, the mode screen (where MENU then OK exits a Myset), and the top-menu Mysets continue to work as before.
7. If I reassign Fn to another function while a Myset is active, the camera exits the Myset, just as it does today.

## 2. Acceptance criteria

Each criterion lists an ID, a deterministic check, and where it is verified: **L** in the emulator (boot lab), **C** on the camera (using the card-runner script `scripts/myset-cycle.src` with Debug Log set to On).

| Id | Story | Check | Where |
|---|---|---|---|
| A1 | 1 | The Fn Function picker displays **Myset Cycle** with the help text "Press for the next saved Myset. / After the last one, a press / returns to your mode before."; pressing OK stores setting 47 = 2255; Button Function displays **Myset Cycle** in the Fn Function row | L screenshots; C `get 47 == 2255` after following the menu path, plus a screen dump of the picker |
| A2 | 1 | The entry is available when Picture Mode is set to an ART entry (setting 111 = 100), where a film simulation is stored | L picker path with 111 = 100; C same path with 111 = 100 |
| A3 | 2, 3 | With Myset1, Myset2, and Myset4 saved and Myset3 reset, starting in P with known values: press 1 sets dial 53; press 2 sets 54; press 3 sets 56 (skipping Myset3); press 4 sets 1 (P). Logs one `myset_cycle` record per press with outcomes into, next, next, back | L, C |
| A4 | 2 | After each press, the active values match the Myset's saved values: settings 43, 111, 9, 2, 85, 384, 385 match what was read when the Myset was saved | L, C |
| A5 | 3 | After press 4, settings 43, 111, 9, 2, 85, 384, 385 match the values from before press 1, and the `myset_rows` record for store 1 matches the one from before press 1 | L, C |
| A6 | 2 | Holding the key for 2 s steps only once (one `myset_cycle` record) | L |
| A7 | 4 | Power off in Myset2 and power back on: dial is 54. Next press: 56. Next press: 1, restoring the values from A5 | L; C (second run after arming, which performs a power cycle) |
| A8 | 5 | With no Myset saved, a press logs outcome `refused_none_saved` and leaves the dial unchanged | L |
| A9 | 6 | From a Myset entered via Myset Cycle, pressing MENU then OK returns to the previous mode and values (A5's values) | L, C |
| A10 | 6 | With Mysets for iAUTO set to On and Myset2 selected on the mode screen, pressing Fn advances to Myset4 | L, C |
| A11 | 7 | From a Myset entered via Myset Cycle, changing Fn Function to Myset1 causes `myset_check` to exit the Myset upon returning to live view (dial 1). With Fn Function set back to Myset Cycle and a Myset active, opening menus or playback does not exit the Myset | L, C |
| A12 | 6 | With Fn = Myset1 (existing entry): first press sets dial 53; second press sets dial 1 (`myset_press` on, off) | L, C |
| A13 | 2 | In iAUTO, a press logs outcome `refused_wrong_mode` and the dial remains 49 | L |
| A14 | 1 | The label and help text read the same in another menu language (Deutsch) | L |

## 3. Debug Log events

New: `myset_cycle`, logged once per press that reaches the Myset Cycle handler, before any mode change occurs.
arg0 holds the usual Myset pair (mode.dial, mode.last). arg1 contains three fields: outcome (1 = entering a Myset from P, A, S, or M; 2 = moving to the next saved Myset; 3 = returning to the previous mode; 4 = refused, no saved Myset; 5 = refused, current mode is not P, A, S, M, or a Myset; 6 = refused by Myset1's start checks), target (the API state being set, or 0 when refused), and key (the low byte of the key event). Any skipped Mysets can be inferred from the previous dial value and the target.

Kept from the existing specs: `myset_mode` and its four `myset_rows` records after every mode change (covering the six rows that move with a Myset across the user, active, bank-0, and Myset stores), `myset_check` when the check exits a Myset, `myset_start` at startup, and `myset_press` for Myset1-4.

## 4. Emulator test plan

| # | Check | Pass |
|---|---|---|
| E1 | `uv run epm2mod build make myset-cycle` and `--disable-ibis` | exit 0 |
| E2 | `uv run python tools/freespace.py check --build data/builds/myset-cycle.json` (and `--no-stabilizer`) | exit 0 |
| E3 | `uv run python emulator/hookcheck.py data/builds/myset-cycle.json` | exit 0 |
| E4 | `emulator/boot-test data/builds/myset-cycle.json`, `emulator/update-path-test data/builds/myset-cycle.json` | exit 0 each |
| E5 | `emulator/boot/shotdiff.sh` pinned against this build: Button Function, and the Fn Function picker on Live Guide, Myset4, and Myset Cycle | only screens containing the new entry differ; the picker on Myset Cycle shows the label and help text |
| E6 | `scripts/cycle-lab.sh`: runs A3-A13 in the lab with the Debug Log decoded | every line matches expected output |
| E7 | `uv run epm2mod script check experiments/2026-12-14-myset-cycle/scripts/myset-cycle.src --disable-ibis --build myset-cycle` | PASS |
| E8 | `gen/run.sh --check`, unit tests | exit 0 |

## 5. In-camera test plan

Use the `myset-cycle` build, Disable IBIS variant (matching the owner's body), with a memory card and any lens. The test runs via a card-runner script, requiring no manual button presses other than replugging to arm and toggling ON/OFF.

1. Flash the Disable IBIS image (`epm2flash myset-cycle SHA`). Verify that the firmware screen reads **Body : 1.6  EPM2Mod 2027.02.20**.
2. Run 1 (`scripts/myset-cycle.src`): saves Myset1 (A, +0.7), Myset2 (S), and Myset4 (M), resets Myset3, and starts in P at 0.0; verifies A1, A2, A3, A4, A5, A9, A10, A11, and A12; finishes in Myset2 after two presses.
3. Arm run 2 over USB, unplug to power off in Myset2, and toggle ON/OFF so `scripts/myset-cycle-2.src` verifies A7.
4. Run `epm2mod script read` on each run's log, and `epm2mod log decode` to inspect the `myset_cycle` records.

Pass criteria: every criterion reports PASS in `script read`, with no firmware errors in the log. Not tested on the camera: A6 (hold), A8, A13, and A14 (tested in the lab only, as the code paths are identical).

Cost: two runs, two replugs, zero shutter actuations, and one flash.

## 6. Blind second opinion (haiku, goal and plan only) and what changed

| # | Point | Answer |
|---|---|---|
| 1 | The check that leaves a Myset no button holds could end a cycle Myset | Built for: FIX counts a button set to Myset Cycle as holding every Myset (FIXG). A11 tests both sides |
| 2 | Only a start in P is tested | The camera script starts in any of P, A, S, M and compares with the mode it read (START); A7 covers the return after a power cycle |
| 3 | No criterion reads the My1-My4 badge | Not added: the badge is the stock Myset state (dial 53-56), camera-tested since `myset-latch`; the dial is checked |
| 4 | Reset or save of a Myset while it is on, during a cycle | Not covered here; it is the shipped Myset behaviour (`experiments/2026-12-05-myset-button-2/NOTES.md` section 4) |
| 5 | A button set to Myset2 refuses while a cycle Myset is on | Shipped behaviour of Myset1-4 (guide, Limits); the camera script has no record-button key. Open: a hand check |
| 6, 7 | "Saved" and the reference values | Saved = settings 1004-1007 = 1 (the script reads them); references are the `get ... as` values of the script |
| 8 | Hold timing | The script holds Fn 2 s on the camera (A6) |
| 9, 10 | No feedback for a refused press | As the shipped entries (guide, Limits); the log records the reason |
| 11 | Movie recording, drive modes | Myset1's start checks run first (as a press of Myset1); recording is not tested (U) |
| 12 | Dropped log records | `script read` reports gaps; `count == 1` per press is checked |

## 7. Design (V: bytes read here, emulator runs below)

| Part | Where | What |
|---|---|---|
| CYC, LOGC, FIXG | 187 B, segment 1 string pool after `myset-list` (0x7E79978F) | CYC runs in the Fn dispatcher's frame as LATCH: the active mark, then Myset1's start checks (0x7ECD167F with 2263; the dispatcher has none for a new code), then the scan of settings 1004-1007 from the Myset after the one that is on; a step jumps to LATCH's SET; after the last saved Myset PREV gives the mode from before |
| The code | 2255 | in no stock list, table or code; slot 26 of the Fn dispatcher (0x7EED5254) |
| Fn Function list | 23 records, moved to 0x7E7D9A0C (segment 1 pool) | the record after Myset4 {help 1489, label 1487, code 2255}. In place it would grow into menu list 4, whose stock bytes `snap-menu` keeps (`epm2mod` refuses that) |
| Mode controller | list of setting 47 + 2255 | as `snap-menu` for 621 |
| Rule map of the ART entries | 0x7E81BF54, pair 22 | {2337 -> 2000} -> {2255 -> 2255}; 2337 is in no Fn list and stays hidden there |
| Value record | 0x7EFF05A0 | {47, 241, icon} (unreachable) -> {47, 2255, text 1487} |
| FIX | FIXA's getter call | -> FIXG |
| Texts | the film loader's text table, moved with 13 rows | 1487 "Myset Cycle", 1489 the help (E-M5 battery holder texts, in no E-PM2 row) |
| Log | `myset_cycle` 2834, dictionary `f31e889bee0e65c7` | |

The mode screen's ▼ stepping (MSTEP) was not reused: it wraps around and writes the screen's record; CYC's scan is
14 instructions.

## 8. Emulator results (build myset-cycle)

| Check | Result |
|---|---|
| E1 build, both variants | exit 0; standard `6e5512cac8df46377f7d6969de4a6d16a7c106a4e98a30fbb5136f5c486f0d69`, Disable IBIS `23316b32670dfec06640ed00b879f8cfb1583f2632829953874a46381217d0b3` |
| E2 free space (inside `build make`) | PASS |
| E3 hookcheck | exit 0, 0 new transfers; both new runs "entered only from late code" |
| E4 boot-test, update-path-test | PASS, PASS (both variants) |
| E5 shotdiff against myset-panel-14 | 3 of 10 differ: the Fn picker from the new entry on; Button Function, ◉ and L-Fn pickers equal |
| E6 `scripts/cycle-lab.sh` | every line as expected (`results/cycle-lab.txt`): A1, A3-A13 |
| E7 `script check` of `myset-cycle.src` | PASS in the lab, history and mode M runs; `myset-cycle-2.src` checked for its routes |
| A14 Deutsch | the picker and Button Function read "Myset Cycle" and the English help (lab screenshot, not kept) |

A2 in the lab: with Picture Mode 100 (the script's `set 111 100`, and the working set poked in `lab.sh`) the route
stores 2255. With the poked working set the picker also shows RAW, which the ART rules hide, so that state does not
prove the rules apply: the rule-map edit is V bytes, I behaviour; the camera run checks it.
