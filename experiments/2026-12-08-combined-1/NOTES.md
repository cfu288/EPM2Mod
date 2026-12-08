# combined-1: the card runner, the ART BKT name fix and Mysets on the mode screen in one flash (2026-12-08)

A candidate for one camera run, **not for a release** (the card runner is a developer test tool). Build
`data/builds/combined-1.json` = the pinned `iso-low-4` with `custom-menu-rows-7` in place of `-6`, then
`artbkt-names`, `myset-button-2`, `myset-coverage`, `myset-log-2`, `myset-modescreen-2` and `card-runner`. Firmware
label **2026.12.27** (2026.12.26 is card-runner's; no build description on any local branch or worktree uses .27).
Labels: **V** verified (firmware bytes, a lab run named here), **I** inferred, **U** unknown. "Lab" is the om-emu boot
lab.

## 1. Owner decisions recorded here

| Date | Decision |
|---|---|
| 2026-12-08 | Combine three pending changes into one flash: an exception to AGENTS.md rule 8 ("change one thing per flash"), by the owner's decision |
| 2026-12-08 | "We should never remove a feature without an explicit decision. I am currently ok with removing PENPAL debug tooling only, as long as no other features break." |
| 2026-12-08 | The same day: the printing factory commands are released too. Code may go into `sdk api` handlers of the groups p (PENPAL), m (EasyPrint), n (CustomPrint) and T (ReservePrint / DPOF) only, each passing the strict single-reference test; nothing from any other group. n27 (iso-low-4's playback text) stays. Proof asked: the print order (DPOF) menus in playback end to end, and the USB Print screens as far as the lab goes |
| 2026-12-08 | Arm the runner over USB (`app Set_CameraInfo 448 0`), so that the owner's camera steps shrink; a script must not arm the next run itself |

**The rule (for every later build):** new code and tables go only into `sdk api` handlers of the groups p, m, n and
T, each run passing the strict test of `gen/card-runner/mkspec.py` (`strict()`), or into places earlier builds
already used that are not factory commands (segment-3 GUI debug print code, the exp shell help printer, segment 1's
proven free run). No handler of any other group (o, r, q, M, ...).

## 2. What is in the build, and where

| Feature | Specs | Code and data | Hooks |
|---|---|---|---|
| ISO LOW and the rest of iso-low-4 | the 31 specs of iso-low-4 (rows-6 replaced by rows-7) | as pinned; n27 PLAYISO | as pinned |
| ART BKT names (issue #50) | `artbkt-names` (unchanged, from fix/artbkt-capture-names e41b842) | BKNAME 219 B at 0x7E69E299 (segment 1, the exp shell's help printer) | 0x7E710A13 |
| Myset button (myset-button-4) | `myset-button-2`, `myset-coverage` (unchanged), `myset-log-2` | as myset-button-4; H_USER/H_INFO 88 B in segment 1's free run 0x7E69ED32; segment-3 GUI debug print code | Fn dispatcher, mode-change handler, SetUser 0x7E67FC78, Set_CameraInfo 0x7E67F88E, the Myset save and recall |
| Mysets on the mode screen (issue #40) | `myset-modescreen-2` | issue40.s unchanged, 658 B in m01-m08 (0x7E9B845A-0x7E9B87C3, 873 B) | the mode screen's open, arrow and OK, FIXA, ROWS |
| The card runner | `custom-menu-rows-7`, `card-runner` | below | log-menu's T_GUI end (R_GUI), the log flush's first instruction (R_TASK) |

The runner's sections, one per run of handlers (`gen/card-runner/mkspec.py` AREAS; each run strict-tested at every
generation):

| Section | Run | Used | Holds |
|---|---|---|---|
| (rows-7) | n13-n26 | 1,378 of 1,680 | the Custom Menu item table, 86 rows |
| .rp | p13-p33 | 3,585 of 3,608 | R_GUI, R_TASK, RUNNER .. R_FIN, the allow table (1,912 B with the new settings) and three texts |
| .rc | n06-n10 | 985 of 1,131 | CHECK and the matcher |
| .rn | p05-p11 | 815 of 868 | the never-send prefixes, the steps |
| .rw | n28-n34, n23 | 520 of 574 | WRITE, CARDWAIT, CARDERR, PUT*, the info id map, a text |
| .rr | p03 | 412 of 440 | the refusal reasons, the log head, a character set |
| .rt | T11-T15 | 360 of 400 | the row's two texts, a character set, the short texts |
| .rx | n01-n03 | 236 of 392 | the row's picker (items and value list, 4-aligned), two texts |

Handlers that fail the strict test and are not used: p02, p04, p12, p34, n04, n05, n11, n12, n27 (used by iso-low-4
through its own jump), m09, m10, T01, T02, T04-T08, T10. The runner on snap-focus used r05-r15 and o01-o03: no longer.

## 3. Conflicts and how each was resolved

| Conflict | Resolution | Evidence |
|---|---|---|
| myset-issue40's code in n24-n26, which the runner's item table (n13-n26) holds | myset-modescreen-2: the same issue40.s at m01-m08; its generator (`scripts/mkspec_modescreen2.py`, mkspec_issue40.py changed only in base and place) runs the strict test of the runner's generator | V: make; strict test at generation |
| The runner's allow table (r05-r15) and never-send list (n28-o03): groups r and o not allowed | the runner's code split into sections .rp .rc .rw (whole routines; cross-section transfers are calls and jumps the linker resolves) and its tables into the runs above | V: the link; the lab cards (section 5) |
| The flush header's build id, written by iso-low-play, artbkt-names, myset-log, myset-modescreen and card-runner | a chain: each spec expects the id before it and writes the id of a dictionary with every event so far: iso-low-4 3ad11fb9.. -> artbkt-names 74b462f0.. -> myset-log-2 94121f4d.. -> myset-modescreen-2 d20a652c.. -> card-runner 27b06c35f6fd12ae (`data/logdict/events-27b06c35f6fd12ae.json`, every feature's events). Each id op writes only the bytes that change (a byte both ids share is otherwise "kept" and blocks the next spec in `apply_specs`) | V: make; `epm2mod log` decodes cmd_*, bkt_name*, myset_*, iso_*, card_task of one session |
| `tools/freespace.py check` failed for the pinned build on every branch that adds a later log spec (log-menu-3's flush op against the build id two steps on) | `_stacked` follows a chain of in-place edits | V: check PASS for iso-low-4, combined-1 (both variants) |
| card-runner.json's picker in custom-menu-rows-6's item table area (NOTES 12 item 2 of the card runner) | the picker is in .rx (n01-n03) | V: freespace check of iso-low-4 PASS |
| NOTES 12 item 1: RUNNER cleared ARMED before it set RUN | RUN set first, then ARMED cleared (runner.s) | V code; lab `mixok+twice`, the USB arm run (one arm, one run) |
| Event ids | artbkt 1283-1284, Myset 2816-2823 and 2827-2829, iso-low 3072-3077, runner 3328-3333: 78 events, 78 ids in the one dictionary | V: the generators assert unique ids; the dictionary test (section 6) |
| Debug Log state block (PST) | log-menu 0-83 and 88-100, runner 84-87, snap 104-119, Myset 120-121, iso CALCS 122: no overlap | V: the `.equ`s of each source |
| The GUI state hook | one chain, as card-runner had it: the setter -> log-menu's T_GUI -> R_GUI -> card-looks' T_GUI (FILMNAME). No other feature of the build hooks it | V: the USB arm run shows cmd_arm (R_GUI), card_task (card-looks) and myset_screen at GUI states of one session |
| The settings write path | myset-log-2's H_INFO calls Set_CameraInfo's body 0x7E67F899; iso-low-play's ISOSET hooks inside that body (0x7E67F8A7): the two run in turn | I (the bytes); lab: iso_* and myset_* events in one session |
| The flush task | only the runner changes its first instruction; the others change only the header's id | V |
| Menu rows | Custom Menu J: Run EPM2CMD.TXT (rows-7); Custom Menu B, Button Function: Mysets for iAUTO (sub-item records): different tables | V: crawl (section 6) |

## 4. The runner: what is new

- Rebased: base iso-low-4 + EXTRA (artbkt-names and the Myset specs); hs from the stock table (a base may stub words);
  the dictionary is the last spec's plus the runner's events; it writes `data/builds/combined-1.json`.
  `data/builds/card-runner.json` (the snap-focus build) is removed on this branch: its spec changed.
- Allowed writes added on `exp/sdk-api-artbkt` (from exp/sdk-api b8e9c67; commit 05eaad8): Picture Mode 111 (2, 100),
  363 (0, 1), ART BKT 406 (0, 1), the ART BKT entries 414-424 and 469 (0, 1), Load Looks 449 (0, 1), Run EPM2CMD.TXT
  448 (0, 1). Evidence: each value set and read back in both stores in the lab on iso-low-4
  (`experiments/2026-12-07-sdk-api/results/uses/settings-2026-12-08/`), and a GUI diff of the 701 user values:
  Picture Mode ART1 writes 111 100 and 363 1, ART2 111 101 and 363 0; ART BKT On writes 406 1; ART BKT, Pop Art Off
  writes 414 0; LN -> LN+RAW writes 22 1; drive Sequential H writes 549 1, 555 2, 625 1 and Single 0 0 0. Quality and
  drive were not added: the owner's camera holds LN+RAW and Single (snapshot 2026-12-08: 10 = 2, 22 = 1, 555 = 0).
- 448 is for `epm2mod cam` only: `allow.py` leaves it out of the camera's table (RUNNER_SETTINGS); the equality test
  holds, and `test_a_run_cannot_arm_the_next_run` checks both sides.

## 5. Lab results (V emulator, the standard image)

| Run | Result | File |
|---|---|---|
| The runner armed over the lab's shell (`scripts/shellrun.py`, a card with EPM2CMD.TXT and EPM2LOOK.BIN, Debug Log On): `app Set_CameraInfo 448 0` | 448 reads 0 for 3 s of live view with no GUI state; MENU: R_GUI arms (`cmd_arm` 0x5700 what 1), 448 reads 1; no run in the menu; MENU to live view: `cmd_start` at 0x5100, one run of the camera test file, exit 0, 42 lines run, 0 refused; Load Looks by the runner: `card_task` mode load, store_ok 1, 449 back to 1; Picture Mode, ART BKT and its entries set and set back as the file asks; the shutter count 0 before and after (the lab has no capture). One arm, one start, one end | `results/usbarm-shell.txt`, `results/usbarm-EPM2CMD.LOG`, `results/usbarm-read.txt` |
| The same with the stored value too (`Set_CameraUserInfo 448 0`) | the run happens, but R_GUI sets back only the current value: the stored value stays 0. A later mode change would copy it back and arm again (I). So the USB script writes only `Set_CameraInfo 448 0`. Here the arm came at the second live-view start after the boot, while the shell was typing: the arm is taken at the next GUI state, whatever screen it is; the run waits for live view | `results/usbarm2-shell.txt` |
| The runner's lab cards of card-runner NOTES 10-11 (`scripts/round2.sh`) plus `armself` (a script that writes 448: `REFUSED line 2 ... not in the allow-list`, nothing runs) | every card as on card-runner: `test2` fails only on the shutter count (no capture in the lab), `cardbusy` writes no log (as before); `artbkt` (the camera file) needs more than the 12 s of run.sh: it ran in full in the USB arm run above | `results/round2.txt`, `results/r2-*` |
| CHECK against the model (`checklab.sh` of card-runner) | 3,844 lines, 0 differ | `results/check-lab.tsv`, `results/checklab.txt` |
| artbkt-names' function harness (`HARNESS_BUILDS=iso-low-4,combined-1`) | PASS: every frame records FILMNAME's text for its value; the frame's fields as on the pinned build; the records decode with the combined dictionary | `results/artbkt-harness.txt` |
| `emulator/artbkt-test` (RAW Data Edit, ART BKT) | PASS: 3 frames saved, error stop, Picture Mode back, ImageDescription per frame | `results/artbkt-test.txt` |
| myset-issue40's `scen40.sh` A-J | every line equal to myset-issue40's results | `results/myset-scen40.txt` |
| The latch scenarios (`base-scenarios.sh` of myset-coverage) | every line equal to myset-issue40's | `results/myset-latch-scenarios.txt` |
| Print order (DPOF) in playback, end to end, one camera JPEG on the card (`scripts/dpof-pair.sh`, iso-low-4 and combined-1 side by side): Playback Menu, Print Order, one picture, x1, date No, Set, MENU, ON/OFF | both write `MISC/AUTPRINT.MRK`; the two files are byte-equal, and so is every one of the 15 screenshots (Playback Menu, Print Order, the x0/x1 count, the date choice, Set/Cancel, the help text). The lab advanced past the playback screen only with a screenshot after each key (three runs without them stopped there, on iso-low-4 too) | `results/dpof-pair.txt`, `results/dpof-AUTPRINT.MRK`, `results/dpof-new.png` |
| USB Print screens | the lab has no USB connection, so the Print screen of a USB connection cannot be reached; the Setup Menu's USB Mode list is in the menu crawl | section 6 |
| The Firmware screen | Body : 0.0  EPM2Mod 2026.12.27 (the lab shows Body 0.0) | `results/firmware-label.png` |
| The sheet's Myset steps (`scripts/sheet-dry-run.sh`, a card, Debug Log On) | the row Mysets for iAUTO On; Myset1 saved in A, Myset2 in M; the iAUTO place reads Myset1, OK gives My1 above A; MENU, OK leaves to M; ▶ ▶ ▶ ▼ reads Myset2, OK gives Myset2, MENU, OK leaves. read_myset_log.py: criteria 1, 4-8 yes (2 of 2 loads and leaves), 11 the texts Myset1, Myset2. One screenshot after the Myset2 choice shows "Card Error" over the screen: the lab's small card; myset-issue40's own image shows "Card Full" at the same step (`results/i40-card-full-lab.png`), so it is the lab, not this build | `results/sheet-dry-run.png`, `results/sheet-dry-run-timeline.txt` |

## 6. Checks (2026-12-08)

| Check | Standard | Disable IBIS |
|---|---|---|
| `uv run epm2mod make combined-1` (`--disable-ibis`) | 0, sha256 `c72c19f4ef7153e7bd1acb89f2c97273ef3abca25e68d1df57f06ca16e5f3360` | 0, `cc7dfa0bdb983a99e76e581b7d279d3e90b1ed80bcc579d4cbddbca80a4c0276` |
| `tools/freespace.py check --build data/builds/combined-1.json` (`--no-stabilizer`); also for `iso-low-4.json` | PASS; iso-low-4 PASS | PASS |
| `emulator/hookcheck.py`: 62 transfers, 0 new | 0 | 0 |
| `emulator/boot-test`, `emulator/update-path-test` (in make) | PASS, PASS | PASS, PASS |
| `uv run python -m unittest discover -s cli/tests` (438 tests: the equality test, `test_a_run_cannot_arm_the_next_run`, `test_log_reads_every_feature_of_the_combined_build`) | OK | |
| `uv run epm2mod generate --check` | 0 | |
| `gen/run.sh --check` (now checks `data/builds/combined-1.json`) | 0 | |
| `scripts/mkspec_myset_log2.py`, `scripts/mkspec_modescreen2.py` run again | no change | |
| Menu crawl `p-nocard-full`, iso-low-4 against combined-1 (`crawlcmp.py`) | 3,227 and 3,233 screens; outside the Custom Menu's rows 820 equal, 0 differ; in the rows only Custom Menu B, Button Function (the new 7th row Mysets for iAUTO and the screens under it) and J page 2 (the new row Run EPM2CMD.TXT) differ; firmware errors and crawler notes the same on both (`results/crawl-report.txt`, `results/crawl-differ.png`). The crawl does not open the Firmware screen: `results/firmware-label.png`. PENPAL has no menu without the accessory; the Setup Menu (with USB Mode) and the Playback Menu (no card) are among the 820 equal screens; Print Order with a card: section 5 | |

## 7. Byte difference against iso-low-4

`scripts/bindiff.py build/iso-low-4.BIN build/combined-1.BIN data/builds/combined-1.json` (`results/bindiff-standard.txt`;
the Disable IBIS pair gives the same, `results/bindiff-no-stabilizer.txt`): 15,696 bytes differ; every range has a
spec op of the build as its owner, but one:

| Owner | Bytes | What |
|---|---|---|
| card-runner | 7,006 | the runner's seven sections, 50 handler words -> the stub, R_GUI's jump at 0x7EBF2753, R_TASK's at 0x7EBF2BE4, list 595, the build id bytes |
| myset-button-2 | 3,003 | as on myset-button-4 (code in segment 2, the help texts of 34 languages in block 1, the Fn dispatcher, start checks) |
| custom-menu-rows-7 | 2,486 | the item table in n13-n26, the child list at 0x7EBF1FC0, the row constants (in place of rows-6) |
| myset-modescreen-2 | 1,623 | 658 B in m01-m08, 8 handler words, the mode screen's three sites, FIXA, ROWS, the row (sub-item records, list 652, text 1511 in 34 languages) |
| none (rows-6 not applied) | 651 | 0x7EE3CBF4-0x7EE3CEA4: rows-6's child list, back to stock bytes as in card-runner (nothing points there) |
| myset-log-2 | 448 | as myset-log, with its build id bytes |
| myset-coverage | 246 | the Myset lists |
| artbkt-names | 232 | BKNAME, its hook and the shell call |
| build-label | 1 | 2026.12.21 -> 2026.12.27 |

**Between the shutter press and the end of the card write** the changed code that runs is: BKNAME at each bracket
frame (artbkt-names, its purpose), R_GUI at the GUI states of the press (about 40 instructions, as card-runner), and
the runner itself in USRTEST_B while it waits. The Myset code runs at mode changes and Myset events only.

## 8. Known defects and doubts

1. **Not camera-tested together.** Each feature ran on the camera alone except: the runner's code in seven runs of
   the printing groups (p13-p33 held code on the camera on 2026-12-07; n06-n10, p05-p11, n28-n34/n23, p03, T11-T15,
   n01-n03 and m01-m08 never held code or data on a camera; the class has, twice). FIRST CODE in this sense.
2. **The arm over USB** is lab-proven only from a live-view session: what GUI states the camera passes through in
   Storage mode and when the cable is pulled is U. If the arm is taken while the camera still shows the USB screen, the
   run waits at most 120 s for live view, then ends ("live view did not show within 120 s"): the sheet asks to pull the
   cable at once and gives the menu row as the fall-back (step 5).
3. **Load Looks by the runner** while live view runs: lab only (store_ok 1). In the lab no key and no GUI state came
   between the write of 449 and the load; on the camera the load may wait for the next GUI state (the half press of
   the script gives one). The script reads 449 after 10 s; a 0 there means the load had not started.
4. **The shutter:** a posted press takes a picture: U (no capture in the lab); the ART BKT JPEG names: harness only.
5. **363** is written with Picture Mode as the GUI writes it; its meaning is unknown.
6. The test overwrites the owner's Myset1 and Myset2 (steps 9 and 11).
7. Every defect of the base features stands (card-runner NOTES 8, 10.6; artbkt NOTES; myset-issue40 NOTES 8).
8. The PENPAL and printing handlers that now hold code answer `sdk api` with 0; the print features themselves use
   other code (section 6, crawl and DPOF).

## 9. Camera sheet

Build `combined-1`, Disable IBIS variant, sha256 `cc7dfa0bdb983a99e76e581b7d279d3e90b1ed80bcc579d4cbddbca80a4c0276`. The
card holds `DCOLYMP/E1019999.BIN`, `EPM2LOOK.BIN` (ART1 Portra 400, ART2 Velvia, ART4 Gold 200, ART5 Superia 400,
`epm2mod films set`, sha256 `eaa49773...6cea`) and `EPM2CMD.TXT` (sha256 `51fead6f...24fb`). Keys: ▲ ▼ ◀ ▶ are the
arrow pad, OK its center button. Menu paths are from the lab on this image (section 5, `results/sheet-dry-run.png`;
card-runner NOTES 11.2 for the row Run EPM2CMD.TXT). The label check, Debug Log On and the arm are done over USB
(`arm-usb.txt`, between steps 3 and 4); Load Looks is done by the runner (EPM2CMD.TXT line 10).

| # | Do | Expected | Another result means |
|---|---|---|---|
| 1 | Camera off, cable out, the prepared card in. Hold **OK** and **ON/OFF** together; when the orange lamp on the front lights steadily, let go. Wait until it blinks (1 to 1.5 minutes) | The lamp blinks | The camera starts in live view: the update file was not found. Stop |
| 2 | **ON/OFF** (off), **ON/OFF** (on). If **My1** or **My2** shows above the mode letter: **MENU**, **OK** | Live view in **P** | |
| 3 | Connect the camera to the computer with the USB cable; on the camera choose **Storage**, **OK**. Wait until you are told to pull the cable | The camera shows its USB screen | |
| 4 | Pull the cable at once. Rest the camera on a table aimed at a lit object with detail (a book spine, a plant) about 1 m away. Do not touch it. Wait until the card lamp has been off for 10 seconds | Within about 30 seconds the camera focuses and takes one picture (one shutter sound); the card lamp goes off within about 2 minutes | No picture after 60 seconds: step 5. The lamp on for more than 3 minutes or ON/OFF does nothing: battery out and in, then step 14 |
| 5 | Only if step 4 took no picture: **MENU**, ▶, **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Run EPM2CMD.TXT**, ▶, ▼ to **On**, **OK**. **MENU** until live view, then as step 4 | The row reads **Off** again; one picture as in step 4 | Still no picture: go on; the logs say why |
| 6 | **MENU**, ▶, **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **B. Button/Dial**, ▶, ▶ (**Button Function**), ▼ to the last row **Mysets for iAUTO**, ▶, ▼ (**On**), **OK**. **MENU** until live view | The row reads **Mysets for iAUTO On** before you leave | No row Mysets for iAUTO: the wrong firmware. Go to step 14 |
| 7 | **MENU**, ▼ until the text reads **Set the Aperture Manually**, **OK** | Live view in **A** | |
| 8 | **MENU**, ▶, **OK**, ▶, ▼ to **Reset/Myset**, **OK**, ▼ (**Myset1**), ▶ (**Set**), **OK**. **MENU** until live view | The Myset1 row reads **Set** | |
| 9 | **MENU**, ▼ until the text reads **Set the Aperture and Shutter Speed Manually**, **OK** | Live view in **M** | |
| 10 | **MENU**, ▶, **OK**, ▶, ▼ to **Reset/Myset**, **OK**, ▼, ▼ (**Myset2**), ▶ (**Set**), **OK**. **MENU** until live view | The Myset2 row reads **Set** | |
| 11 | **MENU**, ▶, ▶, ▶ (the place of iAUTO). Look at the picture and at the text line for two seconds. **OK** | The text line reads **Myset1**. Live view: **My1** above **A** | The line reads iAUTO's text: the row did not act (step 6). Live view in iAUTO: the choice did not load the Myset. Note the picture either way |
| 12 | **MENU**. Look where the cursor is. **OK** | The cursor is on **M**. Live view: **M**, no My1 | My1 stays: the mode screen does not leave a Myset on the camera |
| 13 | **MENU**, ▶, ▶, ▶, ▼. Look at the text line. **OK**. Then **MENU**, **OK** | The line reads **Myset2**; live view **My2** above **M**; after MENU, OK: **M** without My2 | The line stays Myset1: ▼ does not step on the camera |
| 14 | **ON/OFF**. Connect the camera to the computer; choose **Storage**, **OK** | | |

Go back: `epm2flash iso-low-4-no-stabilizer 979437983b7359d4d8c5698c1405f98b4c6b6b7cfa2b851c202cfbacd37feb40`.

Between steps 3 and 4 (camera in Storage): `sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync epm2mod cam run
experiments/2026-12-08-combined-1/arm-usb.txt` on a checkout of exp/combined-1 (or exp/sdk-api-artbkt, whose
allow-list has 448). Its expects check the label (rows 1 and 2 read "2026.12." and "27") and that 448 reads 1 before the
arm. After step 14: copy the card's `EPM2CMD.LOG`, `EPM2LOG.BIN`, `EPM2CMD.TXT`, `EPM2LOOK.BIN` and `DCIM/` into one
folder and run `experiments/2026-12-08-combined-1/scripts/read_combined.sh FOLDER`: the runner's log against the file
and the shutter count before and after, each JPEG's ImageDescription against its film simulation (Portra 400, Velvia,
OLYMPUS DIGITAL CAMERA, Gold 200, Superia 400; the ORF Portra 400) with the `bkt_name` records, the Myset loads and
leaves, and every feature's events.

## 10. Camera run 1 (2026-12-08) and what the lab and the code say since

The camera's files: `build/fw-test/combined-1/run1/` (not committed). The flash took (label over USB). The arm over USB
was lost: pulling the cable powers the camera off, so the owner armed with the menu row. The runner ran 42 lines, 0
refused, exit 0; Load Looks by 449 worked; Picture Mode 111 = 100 and 363 = 1 worked (PC070019.JPG is named Portra
400); the shutter count went 0x339F -> 0x33A0. **No ART BKT frame:** one ORF and one JPEG, no `bkt_name` record,
although 406 read back 1.

| Question | Finding | Label, file |
|---|---|---|
| Does Set_CameraInfo write what the take setup reads? | Yes. The composer 0x7E5A7591 reads 406 and the entries only by prm_get, and the take setup 0x7E5A634B calls it on every press. A dump of all 4,096 prm tag slots: the menu turning ART BKT On and `app Set_CameraInfo 406 1` change the same byte (tag 0xD191 at 0x6041324B, 0 -> 1) and nothing else; a menu round-trip after the write changes nothing more | V lab (`results/run1/g0,g1,s0,s1.txt`, `G`, `S`) |
| Does the menu write a bracket-type setting the script lacks? | No: the 701 user values differ only in 406 (section 4), and the prm slots only in 0xD191 | V lab |
| Shooting::getCondition (`sdk api M09 1`) | bktNumMax 1 after the menu's ART BKT On as after the script's; every field equal | V lab (`A`, `B`) |
| ISO BKT (216) | **Not the cause, and never write 0:** the camera's 216 = 1 is Off (1 frame). With 216 = 0 the shot count routine 0x7E68B6E0 divides by 613 x 614 x 216 x .. = 0 at 0x7E68B754: the lab stopped with a division fault there after a MENU press (`run2lab`). The menu turning ART BKT On leaves 216 as it is | V lab, V code |
| RAW | the camera held LN+RAW (22 = 1); the only ART BKT capture of this project that worked (stock-films-bkt, 2026-11-18, menu-set) was JPEG only. With RAW the take's record type (take+16384) is 5 (0x7E5A63F7); the buffer sizing 0x7E5B4018 counts the ART frames for type 0 and type 5 alike, so the code read here does not exclude RAW | I: open |
| A GUI apply step outside prm | not found; the lab cannot run a capture, so a state the menu sets outside prm and the user values is not excluded | U |

Not done: a setting write for ISO BKT (a first version on `exp/sdk-api-artbkt` was reset before any push, because of
the division fault). The firmware is unchanged.

**Next run (only a new EPM2CMD.TXT, `EPM2CMD-run2.TXT`, sha256 744f466a...1e5a):** the same test, with reads of RAW
(22), ISO BKT (216), WB BKT (90), FL BKT (140), HDR (476, 477) before the press. To tell the two open causes apart in
one run, set Still Picture to **LN** (JPEG only) by the menu before arming (Shooting Menu 1, the quality row, Still
Picture, LN), and back to LN+RAW after. Frames then: RAW was the cause. No frames: the script's writes miss a state
that only the menu sets.

**An arm that survives the power-off of a cable pull (information only, not built):** today the arm is RAM (PST+84)
plus the current value of 448, both lost at power-off, and R_GUI refuses an On it finds at a session's first GUI
state (criterion A2: nothing runs at a start). To survive, the USB script would write the stored value too
(`Set_CameraUserInfo 448 0`, kept by the power-off save if a cable pull saves at all: U), and R_GUI would need a
distinct stored value (for example 2, "armed over USB") that it accepts once at the first live view of the next
session and clears at once. That changes A2 from "nothing runs at a start" to "nothing runs at a start unless armed
over USB just before", which needs the owner's decision, a new runner build and a lab and camera test of the save at
a cable pull.
