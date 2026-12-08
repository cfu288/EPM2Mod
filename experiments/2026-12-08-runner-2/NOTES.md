# Runner 2: the card runner after the script format review (2026-12-08)

A developer test tool, **not for a release**. The specification is the review
`experiments/2026-12-08-script-format-review/REVIEW.md` (on the review's branch). The base is `exp/combined-2` at
commit 50ed9bb. Labels: **V** verified (code or files read here, a lab run named here), **I** inferred, **U** unknown.
"Lab" is the om-emu boot lab.

## 1. Step 1: expectations and a verdict per criterion (computer only)

| Change | Where |
|---|---|
| A source form with steps, `expect` lines and criterion ids. The compile fails when a criterion has no `expect` | `gen/card-runner/source.py`, tests in `cli/tests/test_card_runner_source.py` |
| `script.py read LOG SOURCE`: a transcript and one verdict per criterion (PASS, FAIL, NO RECORD) from a Debug Log | `gen/card-runner/script.py` |
| `script.py --build NAME` in place of the constant build name; the event ids come from the build's dictionary | `gen/card-runner/script.py` |
| Two more destructive screens: Pixel Mapping's Start and the Firmware screen | `gen/card-runner/destructive.json` |

**The proof on today's camera log (V).** `scripts/myset40-combined-2.src` is the Myset script that ran on combined-2,
in the source form. `script.py text` gives the lines of `EPM2CMD-myset40.TXT` without its comments. The reader's
output for `build/fw-test/combined-2/run1b/EPM2LOG.BIN` is `results/step1-read-run1b.txt`:

| Criterion | Verdict | Why |
|---|---|---|
| C1 a Myset loads from the place of iAUTO | NO RECORD | the save of Myset1 is not in the log: the ring wrapped before a flush (no record before operation 40) |
| C2 a second Myset is reachable | PASS | `myset_save` 54, `myset_screen` step to 605, `myset_mode` dial 54 |
| C4 the Myset's shooting mode | PASS | `myset_vals` of the active store after each load |
| C5 Picture Mode | NO RECORD | the events pass, but the answer of `app Get_CameraInfo 111` is only in EPM2CMD.LOG |
| C8 leaving restores | NO RECORD | as C5 |
| C11 the entry's text | PASS | `myset_screen` texts 604 and 605 |
| B50 ART BKT names | PASS | 3 of 11 `bkt_name` records are named |

The log has no `cmd_end`: the run's last records were not flushed. The test never set WB, exposure compensation, AF
target or the tone curve, so it could not prove criteria 6 and 7 whatever it logged. Both faults are the review's F1
and F3.

**The blocklist (V lab).** `script.py blocklist` on combined-2 gave the six earlier hashes again and the two new
ones; both screenshots were looked at (Pixel Mapping with its Start button; the Firmware screen with the label).

| Screen | Keys from live view | Hash |
|---|---|---|
| Pixel Mapping, Start | MENU ▶ OK ▼▼▼ ▶ ▼×9 ▶ ▶ | `1095f84e04510a82` |
| Firmware | MENU ▶ OK ▼×5 ▶ ▼×5 ▶ | `efd489c78890fa30` |

**The review against the code.** The review says that the `cmd_start` and `cmd_end` texts of
`data/logdict/events-bb1ec768f6f087d4.json` still name 4,096 B and 64 lines. At 50ed9bb they name 8,192 B and 250
lines (V), so nothing was changed there. `script.py`'s text about Pixel Mapping and Firmware is now true.

## 2. Step 2: the emulator probes of the review's unknowns

All on `build/combined-2.BIN` (the text runner of 50ed9bb) with the lab state English, P, Debug Log On.
`scripts/probes.sh` runs `scripts/probes.mjs`; the results are `results/probe-*.json`.

| Unknown | Result | Label, evidence |
|---|---|---|
| The direct calls | `app Set_CameraInfo I V` calls 0x7E67F882(d0 = I, d1 = V), `app Set_CameraUserInfo` 0x7E67FC78(I, V), `app Get_CameraInfo` 0x7E67F822(I), `app Get_CameraUserInfo` 0x7E67FC52(I), `app evstat W` 0x7E880EFF(d0 = W, d1 = 0), which reaches the app event entry 0x7E880F0C. Stock callers give the frames: `call 0x7e67f882,[d2,d3],12`, `call 0x7e67fc78,[],4`, `call 0x7e67f822,[],4`, `call 0x7e880eff,[d2],8` | V lab (`probe-direct.json`), V code (`build/map/linear.txt`) |
| The shutter halves | Not probed as a direct call: `ui key skey` sets a key level in UI_IN, which is another path than the event post, and the lab has no capture. Runner 2 keeps `ui key skey` as a shell line for them, the route that took pictures on the camera on 2026-12-08 | I |
| A flush inside a run, the race | While the run held task USRTEST_B, the busy byte was cleared and a menu opened: log-menu's T_GUI called OlyTaSt(0x91), which returned 0. The run went on and ended once. The start was queued: R_TASK was entered once more when the task ended, found nothing armed and ran one flush. So a start in the gap after a flush inside a run costs one more flush after the run and nothing else. The flush inside a run itself is shown by runner 2 (section 3) | V lab (`probe-olytast.json`: OlyTaSt at 39,233 ms with RUN = 1, R_TASK entries at 4,012, 33,268 and 55,391 ms, one `cmd_end`) |
| A bad stored value at start-up | **It breaks the start.** ISO BKT (216) = 0 written to both stores: the lab faulted at 0x7E68B944 at once, and after power off and on the start faulted at 0x7E68B754 (the division of combined-1 NOTES section 10) 234 ms after the start, before live view. A crash at start-up has no known way back, so the set operation stays held to values the computer has validated: a value of `data/cam/allow.json`, written by the GUI in the lab or set and read back there, and each test's values go through a power cycle in the check (section 3) | V lab (`probe-badvalue.json`). Whether a real camera recovers by a firmware update is U and must not be probed |
| A RAM word for the menu page and row | The byte at 0x602BE48C is the menu's tab (0 Shooting Menu 1, 1 Shooting Menu 2, 3 Custom Menu) and the byte at 0x602BE490 the row in the tab's page (in the Custom Menu: the group). Both keep their value after the menu closes. A row inside a deeper page is not in these bytes (U: not found) | V lab (`probe-ramword.json`, key `mem`) |
| Do the menus reach the API methods? | Yes, all four. Reset, Yes calls SettingController::resetSetting 0x7E9CA886 (from 0x7EE015A5); Myset1, Set, Yes calls saveCustom 0x7E9CA8FE; Card Setup, Format, Yes calls MediaCtrl::formatMedia 0x7E99EBE4 with media 2 and the card's files are gone; Pixel Mapping, Start calls PixelMapping::execute 0x7E9C531A. A test of the runner's RUN byte at these entries would stop keys and lines alike. It needs four new hooks, so it is not in runner 2 | V lab (`probe-api.json`) |
| The cap of EPM2LOG.BIN | 4 MiB: the flush reads the file's size first and ends with result 3 (`file_full`) when it is 0x400000 or more | V code (`gen/log-menu/mkspec_log.py`, `FCAP` and `cmp FCAP,d0` in FLUSH) |

Values the GUI itself writes, for the Myset test (V lab, the user values after the keys): exposure compensation
▲ ▶ ▶ gives 2 = 170 (+0.7); the AF target ◀ ◀ ▲ OK gives 85 = 31 (17 before); ▲ INFO ▶ ▶ gives 384 = 2 (highlight
+2); ▲ INFO INFO ▶ gives 385 = 1 (shadow +1). A negative curve value is a 32-bit two's complement number, which the
set operation's 16-bit value cannot write: the tests use positive ones.

`scripts/myset40-combined-2.src` and `results/step1-read-run1b.txt` belong to the reader of commit 0883440 (the text
runner's records). The reader of section 3 reads runner 2's records only.

## 3. Step 3: runner 2

Build `data/builds/runner-2.json`, label **2026.12.30**: the base of combined-2 (iso-low-4 with artbkt-names and the
Myset specs) with `card-runner-2` in place of `card-runner`. A developer test build (`"developer_tool": true`).

### 3.1 What the camera does (V lab unless marked)

| Part | How it is built | Evidence |
|---|---|---|
| The file | `C:\EPM2CMD.BIN`, at most 2,048 B: a 12-byte header (magic `EPC` 2, stamp, bytes and number of operations), then the operations. A key is 1 byte, a wait or get 3, a set 5, a shell line 1 + its characters | `cli/tests/test_gen_card_runner.py` `test_bytes`; `script.py show` |
| The stamp | h = the build's start value + the byte at 0x7EC1C7C0, then h = h × 33 + byte over the file from offset 8. The start value is the first 4 bytes of SHA-256 over the build's name, label and event list (`mkspec.py` `stamp_seed`). The byte at 0x7EC1C7C0 is 0x54 in the build and 0x3E in its Disable IBIS variant, whose Shooting Menu 2 has one row less: a script checked on one variant does not run on the other | `results/faults.txt`: one changed byte, another build's stamp and the other variant's stamp each end with status 9 and no operation |
| The deny-list | 12 line prefixes and, after `sdk api `, 11 more (`gen/card-runner/deny.json`), checked for every shell line before the first operation runs | `faults.txt`: a stamped file with `sdk api F07 2` ends with status 2, no operation, the card's files kept; unit test `test_guard_refuses_every_deny_entry` |
| Keys | press and release word through the event post 0x7E880EFF, then the pace wait | the eight blocklist walks of section 1 give the same screen hashes as the text runner's `app evstat` lines gave on combined-2, but the Firmware screen, whose label differs; the walks to Myset3 and Myset4 are new |
| Set and get | 0x7E67F882 and 0x7E67FC78 (both stores), 0x7E67F822 | `scripts/smoke.src`: a set is read back by the get and by `app Get_CameraInfo` and `app Get_CameraUserInfo` |
| Shell line | the parser 0x7E503CB7 with the console capture, as before; the first 96 bytes of the answer go into records | `smoke.src`: `answer 'value:100'` |
| The shutter halves | shell lines `ui key skey 256` and `257`, compiled from `down HALF` and so on: the route that took pictures on the camera on 2026-12-08 | I for the camera; the lab has no capture |
| Records | `cmd_op` before each key, set, get and shell line (the offset in the file, the GUI state, the menu cursor bytes), `cmd_val` after a get or a shell line, `cmd_data` for an answer, `cmd_start`, `cmd_end` (status, last offset, GUI state). A wait has no record | the lab run of `myset40.src`: 270 `cmd_op`, 73 `cmd_val`, 20 `cmd_data` in 867 records, EPM2LOG.BIN 17,408 B |
| Debug Log | the runner sets the row to On (setting 447 and log-menu's switch byte) before it reads the file, and leaves it On | the lab state has it On already: I for a camera that has it Off |
| Flush during the run | before an operation's record, when a ring holds 128 records that are not in the file (128, not the review's 256: a cut-short run then loses fewer records, and the ring is further from a wrap) | 8 `flush` records inside the lab run; `faults.txt` `cut`: the lab stopped 60 s into the run after 145 operations, and the card's file had 94 of them |
| A cut-short run | the reader prints `the run has no end record: it was cut short after operation 98 (key OK)` and gives each criterion the verdict its records allow | `results/cut-transcript-myset40.txt` |
| No text log | EPM2CMD.LOG, its 20 KiB of RAM and its formatting code are gone. Refusals and the status are numbers; `script.py` has the texts | |
| End signal | after the last flush: three half presses, each `ui key skey 256 0`, 1 s, `ui key skey 256 1`, 1 s. It runs after a refusal too | the RUN byte clears after it in every lab run; the sound is U (camera) |
| The row | kept, with both texts. They now read **Run EPM2CMD.BIN** and "On, then live view: runs EPM2CMD.BIN from the card, logs to EPM2LOG.BIN. Test tool.", because the old texts named files that this build does not use | screenshot of the J page in the blocklist walks |

### 3.2 Bytes, measured from the assembled code (`results/sizes.json`)

| Part | Today (50ed9bb; the review's split of the spec's 7,038 B) | Runner 2 |
|---|---|---|
| The row: R_GUI, the picker, the two texts | 515 | 541 (R_GUI and picker 337, texts 204) |
| Task entry | 60 | 63 |
| Wait for live view, Debug Log On, read the file | 370 | 198 |
| Operation decode, both passes, capture block | 280 | 177 |
| Key, wait, pace, key table | 180 | 114 |
| Set and get | 0 | 72 |
| Shell line, capture, answer records | 200 | 143 |
| Step and start records, flush during the run | 160 | 139 |
| End of run with the end signal | 125 | 128 |
| RD16, VALREC, SETLINE | 0 | 73 |
| Card wait | 60 | 42 |
| Guard code | 1,168 | 112 (stamp 53, deny compare 59) |
| Guard tables | 2,944 | 126 |
| Text log | 325 | 0 |
| Sentences, refusal texts, small strings | 686 | 34 |
| **Total** | **7,038** | **1,962** |

The guard is 238 B (budget about 300). The runner is 1,962 B (budget about 3,000; the review estimated 1,740).

| Approved handler space | Today | Runner 2 |
|---|---|---|
| Taken by the runner's code and tables | 7,413 B in 7 runs (p13-p33, n06-n10, p05-p11, n28-n23, p03, T11-T15, n01-n03) | 1,985 B in one run, p13-p26 (23 B of it free) |
| Back to stock, free for other work | | 5,428 B: p27-p33 1,623, n06-n10 1,131, p05-p11 868, n28-n23 574, p03 440, T11-T15 400, n01-n03 392 |
| RAM | 20 KiB log text, 8 KiB script, 0.3 KiB buffers | 2,049 B script, 128 B line, 24 B state |

The handlers that are free again hold their stock bytes and their table words: the factory commands work again.

### 3.3 The computer side

`gen/card-runner/source.py` (the source form, expectations, verdicts) and `gen/card-runner/script.py` (compile, check,
stage, read, show, blocklist); `docs/dev/card-runner-2.md` is the guide. `gen/card-runner/allow.py`, the compiled
allow table, its model and the expectation files of screen hashes are gone: `data/cam/allow.json` with
`camshell.Guard` is the one allow-list.

The check found one fault of the old method (V lab): **the Disable IBIS variant's Shooting Menu 2 has no Image
Stabilizer row to stop on, so ▼ ▼ from the top reaches Multiple Exposure, not Bracketing.** A script checked on the
standard image walked to another row on the image the owner flashes. `script.py --disable-ibis` now checks on the
variant's image, and the stamp differs between the variants.

## 4. The Myset test (`scripts/myset40.src`)

For the Disable IBIS variant. 288 operations in 20 steps, 252 source lines, **746 B** compiled (the text form of the
smaller test of 2026-12-08 was 4,905 B and 250 lines). Lab run: 148 s from the first operation to the end record,
status 0, every criterion PASS (`results/lab-transcript-myset40.txt`), the same screens from both menu histories, and
the camera starts again afterwards with the stored values. On the camera add the picture (about 15 s) and the end
signal (6 s): about 3 minutes.

| Myset | Mode | Picture Mode | WB | Exposure comp. | AF target | Highlight | Shadow |
|---|---|---|---|---|---|---|---|
| 1 | A | ART1 | Sunny | +0.7 | 31 | +2 | +1 |
| 2 | M | Natural | Auto | 0 | 17 | 0 | 0 |
| 3 | S | ART2 | Sunny | 0 | 31 | 0 | +1 |
| 4 | P | Natural | Auto | +0.7 | 17 | +2 | 0 |

| Criterion (issue 40 NOTES) | What the run proves on the camera |
|---|---|
| PRE | the run began in mode P in live view |
| C1 the row, a load from the place of iAUTO | the row's walk sets 442 from 0 to 1; MENU ▶ ▶ ▶ OK gives `myset_screen` choice and `myset_mode` dial 53 |
| C2 four Mysets | four `myset_save` records (53 to 56) and a load of each (dial 53, 54, 55, 56) |
| C3 presses | each load is the 5 or 6 key operations written in the source, with no hold |
| C4 shooting mode | get 43 after each load: 4, 6, 5, 3 |
| C5 film simulation | get 111 after each load: 100, 2, 101, 2 |
| C6 WB, exposure compensation, AF target | get 9, 2, 85 after each load. **WB shift is not set or read** (no validated value for 39, 91, 132, 133) |
| C7 highlight and shadow | get 384, 385 after each load |
| C8 leaving restores | after MENU, OK: `myset_mode` with the Myset as `last`, mode P, and all seven values back at the defaults |
| C11 the entry's text | `myset_screen` texts 604 to 607 at the four choices |
| B50 ART BKT names | Load Looks ends (449 back to 1), the ART BKT row's walk sets 406 to 1, and the shot's `bkt_name` records name ART2 (`Velv`), ART4 (`Gold`) and ART5 (`Supe`), at least 4 frames. Camera only: the lab takes no picture |
| CUR (a probe) | the cursor bytes read tab 1, row 2 on Bracketing and after the menu closed, and 0x00FF when the menu opens again. Another value on the camera means its menu remembers what the emulator's does not |

Not proven by this run: criterion 1's "a never-saved Myset is never loaded" and "Off is stock" (lab only, all four
banks are saved here), criteria 9 and 10 (lab), the picture of the entry (11, second half).

The test ends in mode P with the default values, Picture Mode Natural, ART BKT Off and its entries ART1, ART2, ART4,
ART5 On, Mysets for iAUTO On, Debug Log On, and all four Mysets overwritten.

## 5. Checks of the candidate (2026-12-08, the faster computer, 24 cores)

| Check | Exit | Wall time |
|---|---|---|
| `gen/card-runner/mkspec.py` (the spec, the strict reference test of p13-p26) | 0 | 23 s |
| `tools/freespace.py check --build data/builds/runner-2.json` (with the load-order check), and `--no-stabilizer` | 0, 0 | 6 s, 7 s |
| `epm2mod make runner-2`, and `--disable-ibis` (each with boot-test and update-path-test inside) | 0, 0 | 13 s, 22 s |
| `emulator/hookcheck.py`, both spec lists: 62 transfers, 0 new | 0, 0 | 5 s, 4 s |
| `emulator/boot-test`, Disable IBIS image | 0 | 1 s |
| `emulator/update-path-test`, Disable IBIS image | 0 | 14 s |
| `script.py check smoke.src` (standard image) | 0 | 13 s |
| `script.py --disable-ibis check myset40.src` (two emulator runs, first time with the lab states) | 0 | 74 s (about 50 s with the states made, 0 s from the cache) |
| `scripts/faults.py myset40.src --disable-ibis` (six cases) | 0 | 28 s |
| Unit tests of the touched modules (`test_gen_card_runner`, `test_card_runner_source`, `test_package`: 135) | 0 | 23 s |

Not run (the owner's rule for this work): the full unit tests, `epm2mod generate --check` (`epm2mod generate` was
run and changed `docs/dev/camera-shell.md`), `gen/run.sh --check`, the standard image's boot-test outside `make`, a
menu crawl. The menu data is combined-2's but the row's two texts.

| File | sha256 |
|---|---|
| `runner-2-no-stabilizer.BIN` (Disable IBIS) | `c0e7c154ec0fab2b8e77bbfb433837621fa8873ad38ef7105184b1a989993df0` |
| `runner-2.BIN` | `57248eeb205963b02e3fa92908f09ac9c01ce7ec266697816ccae748bc3917cc` |
| `EPM2CMD.BIN` (myset40, staged for the Disable IBIS variant) | `bc70427aeafb2ba41b0581209179699f9323d6d6662b695142af30ba67bc324d` |
| `EPM2LOOK.BIN` (the look pack of the combined-2 run) | `eaa497735117e12797b603c4b4883ec924d834c3effa7690cc3736ad12716cea` |

## 6. Known defects, doubts and what was not built

1. **The screenshot probe is not in the run.** `file memdump` passes the computer's guard only for 4,096 B inside
   block 0's RAM, once per run; the 8-bit screen plane is 430,080 B at an address read from the display controller.
   The review allows the probe only inside the allow-list, so it needs a lab proof of a larger dump first.
2. **WB shift** is not in the Myset test (section 4).
3. The end signal and the flush inside a run are lab-proven only. The flush inside the run is called from RUNNER: the
   stack is 32 B deeper there than the text runner's deepest camera-tested path (I, from the frame sizes).
4. A bad stored setting value stops the start in the lab (section 2). The set operation writes any 16-bit value the
   file holds; only the stamp and the computer's value lists stand between a script and such a value.
5. The deny-list is the review's list. It does not hold the settings reset and Myset writes (`sdk api B12` and so on):
   23 B are left in the run.
6. The camera's guard does not stop keys. The four API methods behind Format, Reset, a Myset save and Pixel Mapping
   are known (section 2); a test of the RUN byte there needs four new hooks and was not built.
7. `smoke.src` was checked on the standard image only.
8. Routes from the menu crawl (`goto`), the USB back end and value slots on the camera are the review's steps 5 to 7
   and are not part of this work.
9. The text runner's lab cards (`round2.sh`) and its reader `read_run.py` do not fit runner 2 and were not ported.

## 7. Camera sheet (runner-2, Disable IBIS variant)

The camera needs a card, a lens, and a lit object with detail about 1 m in front of it. About five minutes. The run
overwrites Myset1 to Myset4.

Card in the computer (the coordinator runs this block). The first line puts the script and the look pack on the card and removes the old logs and
photos; the second flashes.

```sh
scp USER@HOST:/path/to/epm2-tools/build/runner-2/card/EPM2CMD.BIN USER@HOST:/path/to/epm2-tools/build/runner-2/card/EPM2LOOK.BIN /Volumes/Untitled/ && rm -f /Volumes/Untitled/EPM2CMD.TXT /Volumes/Untitled/EPM2CMD.LOG /Volumes/Untitled/EPM2LOG.BIN /Volumes/Untitled/DCIM/100OLYMP/*
epm2flash runner-2-no-stabilizer c0e7c154ec0fab2b8e77bbfb433837621fa8873ad38ef7105184b1a989993df0
```

**If the camera hangs** (ON/OFF does nothing): take the battery out and put it back, copy the card (step 3), then go
back: `epm2flash combined-2-no-stabilizer 19c13960e9f71471b3b5eb1ac1a9035b91792123219898ad0e23d46cb7527f06`.

| # | Do |
|---|---|
| 1 | Switch on, in any of the modes P, A, S, M. **MENU**, ▶, **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Run EPM2CMD.BIN**, the last row of J. Utility, ▶, ▼ to **On**, **OK**. Then **MENU** until live view |
| 2 | Put the camera down, aimed at the object. Do not touch it. It works through the menus, takes one bracket of pictures after about 2.5 minutes, and then focuses three times in a row: that is the end |
| 3 | **ON/OFF**. Card into the computer, then the line below |

```sh
scp /Volumes/Untitled/EPM2LOG.BIN /Volumes/Untitled/DCIM/100OLYMP/* USER@HOST:/path/to/epm2-tools/build/fw-test/runner-2/ && diskutil eject /Volumes/Untitled
```

No three focus runs within five minutes: do step 3 all the same. The log says how far the run came.

Reading:

```sh
uv run python gen/card-runner/script.py --disable-ibis read /path/to/EPM2LOG.BIN experiments/2026-12-08-runner-2/scripts/myset40.src --lab /path/to/build/runner-2/lab.json
```

Go back: `epm2flash combined-2-no-stabilizer 19c13960e9f71471b3b5eb1ac1a9035b91792123219898ad0e23d46cb7527f06`.

## 8. Two additions asked after the hand-over, neither built (2026-12-08)

**A start from any of P, A, S, M without a hand step: not found.** The staged test still needs mode P at its start
(sheet step 1). What the lab showed on the Disable IBIS image, from a second lab state in mode M (V lab):

| Tried | Result |
|---|---|
| ▲ and ▼ in the P, A, S, M column of the mode screen | the column wraps (P ▲ ▲ ▲ gives A; five ▼ from A give S): no number of presses ends at one entry from every start |
| Leave the column and come back: Mysets for iAUTO Off, MENU ▶ ▶ ▶ OK (iAUTO), MENU ▶ ▶ ▶ OK | the column comes back on the mode from before (M stays M) |
| `set 43 3`, then MENU, OK | setting 43 reads 3, but the mode in use (setting 24) stays M: the mode screen does not take its cursor from 43 |

Ways open: (1) expectations that are relative to the mode read at the start (the reader keeps the first `get 43`
and each later mode is so many steps after it); the Myset values were validated only with the modes of section 4, so
the test needs a lab run per start mode. (2) A write of the mode in use (setting 24, or the mode controller's
setModeDialState): no value of it has lab evidence, and a wrong stored value can stop the start (section 2).

**The `film_stage` gate (the firmware review of 2026-12-08, finding 4): confirmed in the code, not changed.** One
gate `G_STAGE` (PST+48, `gen/log-menu/mkspec_log.py` line 41) serves both CPUs, and `log_chg` logs when the value
differs from the gate's last one, so two CPUs with two art codes log at every call (V code; the review's counts were
not measured again). The fix is small in bytes (the gate's address chosen by the CPU number in `T_STAGE`, about 10 B)
but it is not a change this build can take within the fast checks:

- `T_STAGE` is in section `.kp`, in the kernel range (0x7E4C9630-0x7E4C9800), and runs on every live-view frame of
  the colour pipeline. The routines after it move when it grows.
- It is `log-menu-3`'s code, which the pinned build and every build since hold: the fix is a new version of that spec
  and of each build list that names it, not an edit in the runner's spec.
- The lab has no image pipeline (the checks run with `img: false`), so neither the record rate after the fix nor the
  changed per-frame path can be shown there. Only a camera run shows both.
- A hook from the site (segment 1) to new code in the handlers (segment 2) would be a new transfer from early-loaded
  to late-loaded code, which the load-order check refuses.

What it needs: `log-menu-4` with one gate per CPU for `T_STAGE` (and for `T_ART`, `T_MATRIX`, `T_CURVE`, which share
the design), boot-test and update-path-test, and one camera run with peaking and a film simulation that counts
`film_stage` per minute before and after. Runner 2's flush during the run keeps a test's records whatever the rate:
the lab run and the cut run of section 3 lose none to a wrap.

## 9. The camera run in usb-live-2, and mode expectations relative to the run (2026-12-08)

Runner 2 ran on the camera inside the build usb-live-2 with the staged `EPM2CMD.BIN` (`bc70427a...`): status 0, 270
`cmd_op`, 10 flushes during the run, the end record, four `myset_save`, four `bkt_name` (V camera,
`build/fw-test/usb-live-2/`). The reader of section 3 gave 17 FAIL, all `expect get 43 == N`: the camera began in
mode M, not P.

The source now reads the modes from the run (computer only; the compiled bytes are the same, sha256 unchanged):
`get 43 as START` at the start, `get 43 as M4` and so on after each save, a load must give its Myset's saved mode
(C4), a leave must give `START` (C8), and five `expect value` lines say that the four saved modes are the start mode
and three others. `source.py` has `get ID as NAME`, a NAME in place of a number, and `expect value`. The mode P
precondition and the sheet's hand step are gone; section 8's first half is answered this way.

| | Result |
|---|---|
| Today's camera log read again (`results/camera-usb-live-2-read.txt`) | every criterion PASS (PRE, C1 to C8, C11, B50, CUR), exit 0; start mode M, Myset4 M, Myset1 P, Myset3 A, Myset2 S |
| Emulator check, Disable IBIS image | PASS from three starts: mode P, mode P with another menu history, mode M (`check` now makes the third run) |
| Camera against emulator | the GUI state differs only at the shutter operations (0x5101 while the camera focuses). After the menu closed the camera's cursor bytes read 0x0001 where the emulator's read 0x0309 at the same operations: the camera's menu memory is not the emulator's there (CUR's own expectations passed) |
