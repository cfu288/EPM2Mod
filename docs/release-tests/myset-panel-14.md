# Release test plan for myset-panel-14

Build: `myset-panel-14` (myset-panel-8 with ISO LOW taken out by `iso-low-off`, the Debug Log kept off the card after a USB session by `log-pc-off`, its flush fixed for a damaged ring count by `log-flush-clamp`, a touch on the Myset rows of the mode screen by `myset-touch`, the label over iAUTO only while a Myset is on by `myset-label`, and the Myset list on the mode screen wherever the cursor is, with the Myset that is on marked, by `myset-list`).
Since: `v2026.11.30`.

This plan is written before the camera run. The run is one or two camera scripts on the release candidate firmware
(the Disable IBIS variant), in `tools/release-test/` (three scripts, stamped for myset-panel-14). A program decides
every criterion: `epm2mod script read` for the log and the settings, and a host check for the pictures and the screen
dumps, which prints its result in the same form (`PASS ID` or `FAIL ID`). `epm2mod release record` writes both into
the section Result.

Screen dumps are compared with a reference that the emulator makes by replaying the same script to the same stop,
with the same settings. Only the menu and information planes are compared (parts A and B of the screen grab: what
Olympus's menus and our code draw), and no pixel may differ. The video plane (live view, playback, the mode screen's
picture) is never compared. The panel-6 run showed why: its Button Function dump differed from a lab picture made with
other settings in 777 pixels, and its B list dump differed in 59,761 pixels because the help box had not opened yet.

A step waits for a GUI state or a log event, with a time limit, where the runner can see one. Where it cannot, the row
says so and the step waits long.

| Spec | For the photographer | Criterion | Success | Deterministic | Other evidence |
|---|---|---|---|---|---|
| `card-runner-10` | Run Custom Script (Custom Menu J, Off by default) runs a checked script from the card | PRE | The run ends with status 0, and the first `expect state == 0x5100` passes | yes | |
| `custom-menu-rows-9` | The row Mysets for iAUTO is the fifth row of Custom Menu B, with its help sentence | C1, HLP | C1: after the row's keys, `get 442 == 1`. HLP: with the cursor on the row, the menu planes equal the emulator replay of the same stop, which shows the help box "Show saved Mysets on the mode screen in place of iAUTO." | no (the runner sees no state or event when the help box opens, so the step waits 10 s: the box was open after 3 s in the emulator and not yet after 3.5 s on the camera; the comparison itself is exact) | The other seven rows: the menu comparison in CI (`tools/menu-check.sh`) |
| `card-looks-10` | Load Looks puts the film simulations of the look pack in the ART menu, and the added rows have their help texts | LOOK | After Load Looks with the release look pack and one picture per new film simulation, each JPEG's EXIF ImageDescription is exactly `Nostalgic Neg.`, `Classic Neg.` or `Bleach Bypass`, for the ART entry the script chose | yes | |
| `log-menu-4` | The Debug Log no longer fills with the same entry while the peaking lines show | LINES, GATE | LINES: `get 291 == 1`, `get 25 == 1`, `get 458 == 2`, and 10 or more `pk_stats` events in 30 s. GATE: 120 or fewer `film_stage` events in the same 30 s (myset-panel-4 had 0, log-menu-3 about 365) | no (the number of `pk_stats` events depends on the scene, so the bound is wide; the rig's LED panel with a test chart at a fixed distance makes it a fixed target) | |
| `raw-edit-film-name` | A JPEG that RAW Data Edit develops with Custom1 records the film simulation's name | RAW | With Custom1 set to ART6 (`set 509 105`): an `iso_frame_tone` event with `flags.from_raw == 1`, and the one JPEG of the third script has the EXIF ImageDescription exactly `Nostalgic Neg.` | yes | If the script cannot reach RAW Data Edit: the camera test of 2026-12-02 ([camera log](../camera-log/2026-12-02-raw-edit-film-name-2.md)), and RAW stays a FAIL |
| `snap-menu` | Custom Menu A has the row Preset MF distance | PMF | After the row's keys, `get 451` equals the value of 2m | yes | |
| `snap-focus` | Fn set to Preset MF switches to MF at the preset distance, and the next press goes back | PMF | After one press of Fn, the focus mode in use reads MF (`get 25 == 1`); after the second press it reads its value from before. The distance text is not compared: the emulator has no lens, so its replay shows "PreMF: no lens" | yes | |
| `iso-low` | ISO LOW is in the code, but the release build does not offer it (`iso-low-off`) | — | — | yes | The menu comparison against myset-panel-8 shows only the ISO picker of Custom Menu E, now without LOW; run 2 shoots at ISO 200 |
| `iso-low-play` | The Debug Log records each still exposure and ISO change; playback shows ISO LOW only for a LOW photo, which this build cannot take | LOG | The run's log decodes with its `iso_exposure` and `iso_set` records and no firmware error | yes | ISO LOW in playback passed on the camera on iso-low-5 (release run 3, 2026-12-09) |
| `artbkt-names` | With ART BKT while shooting, each JPEG records its film simulation's name | B50 | Four `bkt_name` events, one per bracket entry, each with `frame.named == 1` and the expected name's first word | yes | |
| `myset-button-2` | Fn set to a Myset switches to it with one press and back with the next; the record button too | FN, REC, MOV, FNF | FN: two presses give `myset_press` with `press.outcome` `on` then `off`, and the settings from before are back. REC: the same with ◉ Function set to Myset1 (`press.key == 0x22`). MOV: a press of Fn in movie mode leaves no `myset_press` event and the mode does not change. In the emulator this press first stopped the GUI, on stock firmware too: the lab did not answer the camera task's command 0x2A. The lab answers it now (`experiments/2026-12-09-myset-movie/NOTES.md`), and MOV is in the second script. FNF: with Myset1 on, setting Fn Function to Live Guide gives a `myset_check` event and the mode from before | yes | The Myset stays on after a restart: the camera test of 2026-12-07 ([camera log](../camera-log/2026-12-06-myset-button-4.md)); the runner cannot switch the camera off |
| `myset-coverage` | A Myset also holds Peaking, Preset MF distance, Lowest S/S Setting and the three Spot Metering rows; a change made in a Myset is dropped | ROWS, DROP | ROWS: with the Myset on, the six rows read the values saved in it; after leaving, the values from before. DROP: a row changed while the Myset is on reads its saved value the next time the Myset is on | yes | |
| `myset-log-2` | The Debug Log records each Myset press, save, recall and mode change | FN | The events of FN are in the log with their `myset_rows` records | yes | |
| `myset-modescreen-3` | Mysets on the top menu: the place of iAUTO offers the saved Mysets, and OK loads one with its shooting mode | C2, C3, C4, C5, C6, C7, C8, C11, BTN, STK | As the myset-panel-6 run: four saves, each Myset loaded and left with its values, and BTN: a Myset entered on the top menu is left by one press of Fn. STK: the Button Function dump, with Fn Function at Myset1, equals the emulator replay of the same stop | yes | |
| `lv-closeup-texts` | The row LV Close Up Mode of Custom Menu D reads its own name and help again; since the pre-release v2026.12.02-rc.1 it read Hyperfocal | — | — | yes | The menu comparison against the build of v2026.11.30 (`tools/menu-check.sh release iso-low-5`, which `release check` requires) passes with no Custom Menu D screen declared: every screen of that menu equals the last release's, in every language the crawl shows |
| `myset-panel-4` | The top menu shows the saved Mysets on the strip of iAUTO; since `myset-list` it shows them at every cursor place | PNL, GRB | PNL: each `myset_panel` event has the place the step expects (`list` at every stop since `myset-list`). GRB: every screen dump file has its full size, and the menu planes of the five mode screen stops equal the emulator replay of the same stops | yes | |
| `console-restore` | Every console and `sdk api` command answers as on the stock camera; the code it moved keeps working | PRE, C1-C11, PNL, GRB, BTN, STK, B50, PMF, FN, ROWS, LINES, LOOK; CON | The criteria of the moved code pass at its new places: the card runner (PRE), the mode screen (C1-C11, PNL, BTN, STK), the item table (C1, HLP), the ISO LOW log (ISO, ISOP), BKNAME (B50), Preset MF's texts (PMF), the Myset log (FN, ROWS), peaking's T_MF (LINES) and the loader's data (LOOK). Lowest S/S Setting and spot metering run at every exposure calculation of live view, so every step of the run executes them. CON: in the emulator, each of the 1,546 inventory lines and the sequence `exp still on`, a shot, `exp still info` answer as on stock, apart from the IBIS state of the Disable IBIS variant and 12 lines that myset-panel-7 changes the same way (event order, timing, the flash exposure bias) | yes | `experiments/2026-12-09-exp-restore/NOTES.md`; the console cannot be read on the camera until the cable tool's allow list has the `exp` lines (after the release) |
| `iso-low-off` | The ISO lists, pickers and floors are Olympus's again, so ISO LOW is neither offered nor reached by bracketing | — | — | yes | The menu comparison against myset-panel-8: only the ISO picker of Custom Menu E differs, without LOW |
| `log-pc-off` | With Debug Log On, the camera writes nothing to the card after a USB session, so a card the computer changed over USB is not damaged at the cable pull | USB | USB: with Debug Log On, a USB Storage session in which the computer deletes EPM2LOG.BIN and copies a 43 MB file, then a cable pull with no camera command; in the computer's card reader `diskutil verifyVolume` exits 0, the copied file's sha256 is unchanged and no EPM2LOG.BIN exists (`experiments/2026-12-10-card-corruption/PROBE.md`). In the emulator, `emulator/scenarios/scen_log_pc.py myset-panel-9 myset-panel-10` passes: no flush after a 0x6xxx state, the usual flushes otherwise | yes | |
| `log-flush-clamp` | With Debug Log On, the log keeps every record after a power cycle, even when a count of its ring changed in RAM while the camera was off | LOG | Each run's decoded log holds records of both processors, with no firmware error and no gap marker | yes | Emulator: `scen_log_clamp.py` passes on myset-panel-11 and fails on myset-panel-10 |
| `myset-touch` | A touch on a Myset row of the mode screen loads that Myset, as OK does | TCH | TCH: after run 1, the taps of `experiments/2026-12-09-release-test/NOTES.md` section 9. In the Debug Log each `picked` `myset_touch` has mode 16 + its row and is followed by the mode screen's choice of that mode. Each `other_place` or `elsewhere` record changes no mode itself. Picks of two or more rows, and one tap on P, A, S or M that ends in the stock choice of that mode (`release_check.py --tch EPM2LOG.BIN`) | yes | Lab: the touch test of `experiments/2026-12-10-myset-touch/NOTES.md` |
| `myset-label` | The mode screen marked the Myset that is on with a label over iAUTO; `myset-list` replaces the label with a mark in the list, so the label code no longer runs | LIST | LIST (row `myset-list`) | yes | LBL passed on myset-panel-13 (`docs/release-tests/myset-panel-13.md`) |
| `myset-list` | The mode screen shows the saved Mysets in the place of iAUTO as soon as it opens, wherever the cursor is, marks the Myset that is on, and a touch on a row loads that Myset in one tap from any cursor place | LIST, PNL, TCH | LIST: in the Debug Log of run 1 and the taps, each `myset_list` record marks the mode that the `myset_mode` and mode screen choice records before it set (list.mode 16-19 while Myset1-4 is on, else the mode of P, A, S or M). Lists drawn with the cursor on another place while a Myset is on, after a Myset was left and with none on; one `picked` `myset_touch` while the cursor was on another place, followed by the mode screen's choice of that Myset (`release_check.py --list EPM2LOG.BIN`). Run 1 also expects `myset_list` with four rows at stop 1, the mark of Myset1 when the screen opens with Myset1 on, and the list at stop 3 (SCN) | yes | Lab: `tools/release-test/lab/list.sh` (36 cases), in `tools/ci.sh` through `lab/run.sh` |

## Invariance

What must not change in the run. The arm script reads the "before" values over USB, and the after script reads the
"after" values, so the run needs no extra step. Between releases, the menu comparison (`tools/menu-check.sh release
myset-panel-14`) fails on any screen that `myset-panel-14.json` does not declare.

| Criterion | What must not change | Success | Deterministic |
|---|---|---|---|
| SHUT | The shutter count | `sdk api l06` RELEASE after the run equals RELEASE before the arm plus the number of pictures that the script header states | yes |
| SETS | Every setting the script does not write | `camera diff` of the snapshots before the arm and after the run lists no setting id outside the script's list of writes; a listed id may keep its value, because writing the value it holds is not a change | yes |
| CARD | The files on the card | After the run the card holds the files from before, plus EPM2LOG.BIN, the listed screen dumps and the pictures the script takes, by name and count; nothing else is written and nothing is deleted | yes |
| LOG | The run's Debug Log | The decoded log has no firmware error event, one start for the run, and no gap marker | yes |
| FLOW | The camera after the whole flow | `host/before-flow.txt` is the first cable step, `host/restore.txt` the last: it writes back every setting the flow may change. From one to the other the shutter count rises by the runs' shots, and no setting differs unless `expected.json` "flow" declares it (`release_check.py --flow FOLDER --run 1`) | yes |

## Not firmware

| Part | Check | Success | Deterministic |
|---|---|---|---|
| Installer | The owner installs the release candidate once with the installer from the release page, with the release look pack | After the install, the arm and after scripts read over USB the Firmware label of the release candidate and the sha256 of EPM2LOOK.BIN on the card, and both equal the release's | yes |
| Website and installer page | The web tests in CI | The CI run of the release commit passes | yes |

## Carry-over

myset-panel-14 only adds `myset-list` to myset-panel-13. Run 1 runs again on myset-panel-14 and gives every invariance
criterion and LIST's script lines. The taps of TCH and LIST follow it (section 9 of the release test notes), with the
camera switched off and on first, and their reads (`host/after-taps.txt`) let SETS check the run and the taps apart.
TCH runs again because `myset-list` changes the touch path. These carry over (`epm2mod release record --carried`):
runs 2 and 3 from myset-panel-10 and the USB probe and the console check of myset-panel-11 (run 4 below).

| Run | From build | Criteria |
|---|---|---|
| 2 | myset-panel-10 | PRE ROWS FN DROP REC FNF PMF MOV LOOK GRB |
| 3 | myset-panel-10 | PRE RAW GRB |
| 4 | myset-panel-11 | USB CON |

## Result

Firmware sha256: `ee02e44f04effa4b0d2a8d86e04f5ca87881cf9988a960ecc92be02d8a66d28e`
Carried over from myset-panel-10, firmware sha256: `28f27f8a8aff06c4af552a155aee918939dace78157f79bc2da5a28618c0e242`
Carried over from myset-panel-11, firmware sha256: `10e613bcb0a1eb7e0751b97385fe0f6481e811153619aadc11a79d94e10c2104`

```text
the run ended with status 0
PASS      PRE
PASS      C1
PASS      C2
PASS      C3
PASS      C4
PASS      C5
PASS      C6
PASS      C7
PASS      C8
PASS      C11
PASS      PNL
PASS      GRB
PASS      BTN
PASS      LINES
PASS      GATE
PASS      B50
PASS      LIST
PASS      HLP
PASS      STK
PASS      SHUT
PASS      SETS
PASS      CARD
PASS      LOG
PASS      TCH
PASS      LIST
PASS      FLOW
# run 2, carried over from myset-panel-10
the run ended with status 0
PASS      PRE
PASS      ROWS
PASS      FN
PASS      DROP
PASS      REC
PASS      FNF
PASS      PMF
PASS      MOV
PASS      LOOK
PASS      GRB
# run 2, carried over from myset-panel-10
PASS      LOOK
# run 3, carried over from myset-panel-10
the run ended with status 0
PASS      PRE
PASS      RAW
PASS      GRB
# run 3, carried over from myset-panel-10
PASS      RAW
# run 4, carried over from myset-panel-11
PASS      USB
PASS      CON
```
