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

## 9. Addendum, 2026-12-30: the feature on webcam-19 (build myset-cycle-2)

Sections 1 to 8 describe the build `myset-cycle` on myset-panel-14. That build, its card-runner scripts and its lab
script are on the branch `feat/myset-cycle` only. This section describes the build that goes to the camera.

### 9.1 What moved

Each address was compared with the webcam-19 image. All sites hold the same stock or EPM2Mod bytes as before except two:

| Part | Then | Now |
|---|---|---|
| CYC, LOGC, FIXG (202 B), the text table (104 B), the label | 0x7E79978F | 0x7E799888-0x7E7999D4. `usb-tools-12`, `interval-clock` and `usb-onoff` use the old place. 60 B are left before 0x7E799A10 |
| The help text | after the label | 0x7E7D9B7C, after menu list 3, in the pool that starts at 0x7E7D9A0C. 35 B are left before 0x7E7D9C55 |
| The log's build id | in `myset-cycle` | in a spec of its own, `myset-cycle-log`. `myset-cycle` then applies before or after another spec with new events (Mysets by Lens, issue 187) with the same result (V, both orders, 2026-12-30) |
| Debug Log event `myset_cycle` | 2834 | 2838. `myset-reset-basic` took 2834 |

The new code, tables and texts use 882 B, all in segment 1 (332 B and 550 B).

### 9.2 Fn while a movie records

| Moment | What Fn does | Label |
|---|---|---|
| The GUI shows the recording (states 0x5301 to 0x5305) | Nothing. These states send Fn to other dispatchers (0x7ECD7DCD, 0x7ECD7CB9, 0x7ECDDB6C), which do not know code 2255. With the GUI's state set to each of the five, CYC did not run and the mode dial stayed | V, code and emulator |
| Between the press of ◉ and that state, up to half a second (`cli/src/epm2mod/cammovie.py`, run R1d) | The GUI is still in live view, so Fn reaches CYC. None of Myset1's start checks looks at a movie. Without a check here, a Myset would load while the movie starts | V, code |
| The same moment, with the new check | Nothing. CYC refuses while the state of the movie task (0x605B03D0) is 5 or more: 5 starting, 6 recording, 10 and 11 ending. The log says `refused_movie` | V, emulator, with the state set by hand |
| From the press of ◉ until the movie task leaves state 2 | Unknown. Only the camera records a movie | U |

Myset1 to Myset4 have the same half second and no such check. This build does not change them.

### 9.3 Tests

The cases are in `cli/tests/features/test_myset_cycle.py`, and the transitions in
`cli/tests/features/states/myset_cycle.md`. They replace `cycle-lab.sh` and the card-runner scripts of sections 4 and 5.

| Criterion | Case | Where |
|---|---|---|
| A1, A14 | `choose_myset_cycle_for_fn` | Emulator, camera. German and Spanish by screenshot |
| A2 | `choose_myset_cycle_with_a_film_simulation` | Emulator, camera |
| A3, A4, A5 | `fn_goes_through_my_saved_mysets` | Emulator, camera |
| A6 | `a_long_press_is_one_step` | Emulator, camera |
| A7 | `the_cycle_goes_on_after_a_restart` | Emulator |
| A8 | `fn_does_nothing_without_a_saved_myset` | Emulator, camera |
| A9 | `the_mode_screen_leaves_the_cycle` | Emulator, camera |
| A10 | `fn_goes_on_from_the_mode_screen` | Emulator, camera |
| A11 | `the_myset_stays_until_fn_gets_another_function` | Emulator, camera |
| A12 | `fn` of `test_mysets.py` | Emulator, camera |
| A13, and ART, SCN and movie mode | `the_cycle_starts_only_from_my_modes`, `no_cycle_in_movie_mode` | Emulator, camera |
| Movie | `no_cycle_while_a_movie_starts_or_ends`, `fn_does_nothing_while_a_movie_records` | Emulator, camera |
| New since section 2 | `fn_goes_on_from_the_movie_button`, `preset_mf_comes_back_after_the_cycle`, `no_cycle_while_interval_shooting_waits`, `no_cycle_in_the_menu` | Emulator, camera |
| New since section 2 | `reset_basic_in_the_cycle`, `no_cycle_while_the_card_is_in_use` | Emulator |

### 9.4 Emulator results (build myset-cycle-2, label 2027.03.15, 2026-12-30)

| Check | Result |
|---|---|
| Build | Standard `50cc49f01c80cf53b22a1bfe3a69ac07c78e367dd4595e4d8cd51749ccef28bc`, Disable IBIS `1a03a63a09cebc357c05636605a56c98fe37e8c37703a38d27c7ec207b0b00c9` |
| Free space, both variants | PASS |
| `emulator/hookcheck.py` | Exit 0, 0 new transfers. Both new areas are entered only from late code |
| `emulator/boot-test`, `emulator/update-path-test` | PASS, both variants |
| Menu comparison with webcam-19, 3,204 screens | One new screen, the Fn Function picker at Myset Cycle. The picker leads to it by two routes. No other screen differs |
| Myset Cycle cases | 72 of 72 runs on each variant |
| Every emulator case | 772 runs: 745 passed, 9 skipped, 18 failed. The 18 were in the tests: 17 needed the declarations of webcam-19 (`docs/release-tests/myset-cycle-2.json`), and one counted key presses past the new entry. After the correction all three files pass on webcam-19 and on this build |
| One part taken out at a time | Without the ART rule, without FIXG and without the movie check, the case for that part fails. The ART rule was only inferred in section 8 |

The camera cases also ran in the emulator over a stand-in for the cable, except the one that records a movie.

### 9.5 What only the camera can settle

- Fn in the first moments of a real movie, and that the movie is saved whole (`fn_does_nothing_while_a_movie_records`).
- That the two areas of segment 1 hold the new code after a flash. No build has run code or read data there before.
- Off and on in the middle of the cycle, with a real power-off. No case does it, because it needs a hand on the camera.

### 9.6 Draft text for the guide

This text goes into `docs/guide/mysets.md` after the camera test, as a part of Usage after "With the Fn button". The
picture is the Fn Function picker at Myset Cycle.

> ### Step through your Mysets with Fn
>
> To reach all your Mysets with one button, set **Fn** to **Myset Cycle**.
>
> 1. Go to **MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function** and press **RIGHT**. Select
>    **Myset Cycle**, right after **Myset4**, and press **OK**.
> 2. In live view, press **Fn**. The camera switches to your first saved Myset, and live view shows its name, such as
>    **My1**.
> 3. Press **Fn** again for the next saved Myset. Mysets that you never saved are skipped.
> 4. After the last Myset, press **Fn** once more to return to your previous mode and settings.
>
> To leave a Myset without going through the others, press **MENU** and then **OK**.

For Limits:

> - **Fn** set to **Myset Cycle** works only in P, A, S, and M and in a Myset. It does nothing while a movie records.

### 9.7 The help text, 2026-12-30

The help text of A1 now ends with "returns to your earlier mode." It is one letter longer, and 33 B are left before 0x7E7D9C55. No
other byte of the feature changed. The images are new, so the sha256 of 9.4 are those of the text before. The new ones are in
[the camera log](../../docs/camera-log/2026-12-30-myset-cycle-2.md). The checks ran again on myset-20, which has the same code.

### 9.8 Myset1 to Myset4 while a movie starts, 2026-12-30 (build myset-cycle-3)

Fn set to Myset1 to Myset4 lacked the movie check of Myset Cycle. In the emulator, with the movie state 5, 6, 10, or 11 set by hand,
one press loaded the Myset (V). The Fn dispatcher's entries of the four codes now go to GATE, which refuses the press in these
states and else jumps to M_PRESS. The log writes `myset_cycle` with `refused_movie`, and its target names the Myset. GATE is 28 bytes, and
32 bytes of the pool are left. The case is `no_myset_while_a_movie_starts_or_ends`.
