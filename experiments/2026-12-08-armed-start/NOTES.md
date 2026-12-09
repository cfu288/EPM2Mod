# A run that starts by itself after an arm over the cable (2026-12-08)

A developer test tool, **not for a release**. Build `data/builds/armed-1.json`, label **2027.01.02**: `runner-2` with
`card-runner-3` in place of `card-runner-2`. Base: `exp/runner-2` at ef5ea69. Labels: **V** verified (code read here,
a lab run named here), **I** inferred, **U** unknown. "Lab" is the om-emu boot lab. The **stored arm** is the value 2
of the runner row's setting 448.

## 1. Why

A test rig has fingers for ON/OFF and OK only. Until now a run started when the row Run EPM2CMD.BIN was set to On,
about ten presses of MENU, the arrows and OK. With the stored arm the computer writes one value over the cable in USB
mode Storage, and the run starts at the next still-shooting live view with no key. The row still starts a run.

## 2. The design

| Choice | Why |
|---|---|
| The arm is the value 2 of setting 448, the row's own setting (prm tag 0xD7A1, u8) | R_GUI already reads 448 with `prm_get` at every GUI state, so the arm costs no new read. The menu writes only 0 (On) and 1 (Off); runner-2 treats every value but 0 as Off. The mode controller stores any u8 without a check against the list (R, `experiments/2026-11-18-look-editor/settings.md`: tier 1, no stock reader, only the full reset list names it). 451, the other candidate of that list, is snap-focus's |
| R_GUI takes the arm only at a still-shooting live view state (0x51xx), and only when no run is armed or under way | The computer writes it in the PC sub-app (states 0x6xxx), where nothing must start. Any other state leaves the 2 alone |
| R_GUI sets the row back to 1 with the GUI's `setSetting` (which writes the current and the stored value, V lab), then the task writes the stored value to 1 again (0x7E67FC78), saves the settings bank (0x7E680272, as card-looks does from its task) and writes the record `cmd_armrun`, before it waits for live view and before it looks at the card | The clear is in flash before the first step. A run that hangs and a battery pull cannot start it again (section 3, `pull`) |
| The task waits 3 s after the clear | The arm is seen 0.3 s after the start (lab). The row's run always began from a settled live view |
| A card script may not write 448 (`script.py` refuses it) | A script that arms the next run would start a run at every start |

Not built: a read of the stored value by itself. A first version called the stock getter 0x7E67FC52 from R_GUI at the
first live view state. `boot-test` failed with it: the call sent a command to the file task (`cmd 0x00010001
0x000000d1`) and 14 more application events inside the start-up window (V lab). So R_GUI reads only the current
value, as runner-2 does. A stored 2 with a current 1 does not arm (`useronly`); it would arm after a mode change
copies it to the current value (I).

Code: 2,086 B (runner-2: 1,962 B) in the `sdk api` handlers p13 to p28 (2,228 B, 142 B left; runner-2 used p13 to
p26). p27 and p28 passed the strict reference test of `mkspec.py`. R_GUI grew by 50 B, RUNNER by 70 B, one byte of
RAM more (PST+101). No new hook, nothing in the kernel range. Events: `cmd_arm` what 4 (armed by the stored arm) and
the new `cmd_armrun` (stored value read back, the bank save's result).

With the arm not set, the path differs from runner-2 by two instructions in R_GUI (`cmp 2,d0`, `bne`) at each GUI
state whose value is not 0, and nothing else.

## 3. Lab runs (`scripts/armed.sh`, results in `results/`)

Image `armed-1-no-stabilizer.BIN` (sha256 `469c668d…`), lab state English, P, Debug Log On, the staged card. In each
run with an arm the lab plugs the cable (`ui key skey 1024 0`: GUI states 0x0002, 0x6000, 0x6003, the USB link's
connect stubbed), types the two set lines on the console, reads both values back (2 and 2), and pulls the cable
(`ui key skey 1024 1`: 0x0002, 0x2000, 0x2001, the settings go to flash). The next session starts from that flash
state with no key.

| Case | Result (V lab) |
|---|---|
| `arm` | 290 ms after the start, at state 0x5100: `cmd_arm` what 4; 299 ms: `cmd_armrun` stored 1, save 0; 3,301 ms: `cmd_start`; 270 step records; `cmd_end` status 0 after 148 s. Both values read 1. The start after it: no runner record, both values 1 |
| `unset` | a start with the arm not set: no runner record. The 35 Debug Log records of 20 s equal runner-2's in id, both arguments and time. `prm_get` of the row's tag is called only from R_GUI (23 times) |
| `nofile` | `cmd_arm` 4, `cmd_armrun`, `cmd_end` status 3 (no EPM2CMD.BIN), no operation; both values 1; nothing at the next start |
| `badstamp` | one byte of the file changed: the same with status 9 |
| `menu` (no live view) | the arm written while a menu shows, 125 s in the menu: no record, both values still 2. The row shows no value and its picker opens on Off (`menu-row.png`, `menu-picker.png` of the run). At the next live view: `cmd_arm` 4 and a whole run, status 0 |
| `pull` | the flash as it is 500 ms after `cmd_armrun`, with no power-off save (a battery pull during the run): the next start runs nothing, both values 1. The bank save wrote flash 293 to 300 ms after the start |
| `reset` | the arm written, then Reset, Full, Yes: both values 1 (and Debug Log Off) |
| `currentonly`, `useronly` | only `app Set_CameraInfo 448 2`: it arms. Only `app Set_CameraUserInfo 448 2`: the next start reads current 1, stored 2 and does not arm |
| `row` | a run started by the row and the run started by the arm: 270 step records each, the same operations and GUI states; the menu cursor bytes differ at the first 16 records (tab 3, row 9 after the row's walk; 0x00FF after a start). The row-started run equals runner-2's in every step record |
| `arm`, read by `script.py read` | every criterion PASS but B50, whose four `bkt_name` expectations need a picture (`results/arm-read.txt`), as on runner-2 |
| `old0` (on runner-2) | the arm of 2026-12-08, `app Set_CameraInfo 448 0` in Storage: R_GUI took it 1.2 s later at state 0x6003 (`cmd_arm` what 1), and the pull ended the session. So that arm was not lost by the power-off: the runner took it in Storage (V lab, I for the camera) |

"No live view" has no refusal record of its own in this design: the arm waits. The existing status 5 (no live view
within 120 s) still ends a run whose live view goes away between the arm and the task's first look.

A Myset recall is not a lab case: no bank list names 448 (R, `settings.md`), and a recall ends in live view, where
the arm is taken.

## 4. Checks (2026-12-08, the faster computer)

| Check | Exit | Wall time |
|---|---|---|
| `gen/card-runner/mkspec.py` (the spec, the strict reference test of p13 to p28) | 0 | 24 s |
| `epm2mod make armed-1`, and `--disable-ibis` (free space, load order, boot-test with the declared differences) | 0, 0 | 12 s, 23 s |
| `tools/freespace.py check --build data/builds/armed-1.json`, and `--no-stabilizer` | 0, 0 | 7 s, 7 s |
| `emulator/hookcheck.py`, the build and the Disable IBIS spec list: 62 transfers, 0 new | 0, 0 | 4 s, 4 s |
| `emulator/boot-test --ref build/runner-2.BIN build/armed-1.BIN`, and the Disable IBIS pair | 0, 0 | 1 s, 1 s |
| `emulator/update-path-test`, Disable IBIS image and standard image | 0, 0 | 13 s, 3 s |
| `script.py --build armed-1 --disable-ibis stage myset40.src` (three emulator runs: P, another menu history, M) | 0 | 50 s |
| `scripts/armed.sh` (the cases of section 3) | 0 | 71 s |
| Unit tests `test_gen_card_runner`, `test_card_runner_source`, `test_package`, `test_camshell` (193) | 0 | 23 s |
| `epm2mod cam run scripts/arm.txt --dry-run`, `after.txt` | 0, 0 | under 1 s |

`boot-test` against runner-2, the raw reports of 44 lines: line 1 (instruction counts: CPU0 11 fewer; Disable IBIS
CPU0 61 fewer, CPU1 1,859 more), line 40 (the count of the second `idle` stand-in: 9,098 against 9,099; Disable IBIS
9,098 against 9,103) and line 44 (the image's name). Every other line is equal: the console, the tasks, the events,
the API calls, the file task's commands, the error log.

Not run: the full unit tests, `gen/run.sh --check`, `tools/ci.sh`, a menu crawl or screenshot comparison (the menu
data is runner-2's but the label), `scripts/faults.py` of runner-2 on this build.

## 5. USB Mode and the selection screen

| Finding | Label |
|---|---|
| USB Mode is setting 82. 0x7ECE098E reads it: 255 gives the PC state 0 (ask), which becomes 1 when info 4018 reads 0; 4 and 5 give 2 (MTP); 3 gives 3; 2 gives 4 (Print); every other value, 0 included, gives 1 (Storage) | V code (`build/map/linear.txt`) |
| The owner's camera read 82 = 255 on 2026-12-07, so a start from the cable showed the selection | V camera (the snapshot named in `build/hands-free/PLAN.md`, not read again here) |
| Lab, a plug in live view with info 4018 forced to 1: 82 = 255 goes to state 0x6002 (the selection, PC state 0); 82 = 0 goes to 0x6003 (PC state 1) with no selection. With the lab's own info 4018 (0) both go to 0x6003 | V lab (`results/usb.json`) |
| 82 = 0 and 255 set and read back in both stores; the camera starts again with 82 = 0 stored | V lab |
| A start from the cable with 82 = 0 goes straight to Storage | U: only the camera shows it. `arm.txt` sets it, and the run's last step is a start from the cable |

No firmware change. `data/cam/allow.json` has 82 with the values 0 and 255, and 448 with the value 2.

## 6. Known defects and unknowns

1. With the arm stored, the row shows no value text (cosmetic; the picker opens on Off).
2. U (camera): whether a value written over the cable in Storage survives the power-off of a pull. `arm.txt` writes
   the stored and the current value. The log answers it: `cmd_arm` what 4 means the current value survived. No
   `cmd_arm` means it did not; `after.txt` then reads both values and names the one that is not 1.
3. U (camera): the bank save from the runner's task 0.3 s after a start. card-looks calls it from its own task at a
   Load (camera-tested), not this early.
4. U (camera): the three end half presses, the picture and the look load when the run starts 3 s after a start.
5. `gen/card-runner/destructive.json` holds the screens of the build named in it, now armed-1: a check of a script
   for runner-2 on this branch asks for `script.py --build runner-2 blocklist` first.
6. The camera's deny-list does not refuse a write of 448; the computer's check does.

## 7. The camera run (2026-12-08)

armed-1 (Disable IBIS, `469c668d…`) ran on the owner's camera with the sheet of `build/armed-1/SHEET.md`; the owner
pressed no menu key. Evidence: `build/fw-test/armed-1/` (not in the repository), the reader's output in
`results/camera-armed-1-read.txt`.

| Question | Result (V camera) |
|---|---|
| Does a value written over the cable in Storage survive the power-off of a pull? | Yes. The session after the pull has `cmd_arm` what 4 at 1.7 s: the current value was 2 |
| Does the run start by itself, once? | Yes. `cmd_armrun` stored 1, save 0 at 2.0 s (the bank save took about 0.3 s), `cmd_start` at 5.1 s, `cmd_end` status 0 at 156.7 s. After the run 448 read 1 in both values. A second start without an arm was not part of the run |
| The test | 113 expectations PASS, 0 FAIL, all 12 criteria, B50 too: five JPEGs of the bracket with the right film names |
| Does a start from the cable go straight to Storage with USB Mode 0? | Yes. 82 read 0 after the run, and the next start from the cable gave the disk with no selection screen |

Section 6's unknowns 2, 3 and 4 are answered by this run. The lab saw the arm 0.29 s after the start; the camera 1.7 s.

## 8. armed-2: the row named Run Custom Script (2026-12-08)

The owner's decision after the camera run: the row stays in the menu, with a name that says what it does and a help
text that names the file. Build `data/builds/armed-2.json`, label **2027.01.03**: armed-1 with `card-runner-4` in
place of `card-runner-3`. Not camera-tested.

| Change | How | Evidence (V lab, `results-armed-2/`, Disable IBIS image `4e92d599…`) |
|---|---|---|
| Label **Run Custom Script** (was Run EPM2CMD.BIN) | the text the row's string id 1475 points at | the J list, the row and its picker in English, Deutsch, Russian and Japanese (`texts:0`, `7`, `28`, `33`): the label fits, nothing is cut off |
| Help "On, then live view: runs / the script EPM2CMD.BIN / from the card. Test tool." (three lines) | string id 1477 | the help box shows all three lines inside its frame, in English and Russian |
| Other languages | R_GUI writes the two pointers into the table of whichever of the camera's 34 menu languages is loaded | the label and the help are the same English text in every language, as Debug Log's label is; Off and On are the language's own |
| The row shows **On** while the stored arm is set (armed-1 showed no value) | a third entry, 2 -> text 198 (On), in the row's value -> text list. The picker's items stay Off and On, so the menu cannot write 2 | the row reads On with 448 = 2; the picker opens on Off; OK there writes 1 to both values, which removes the arm, and no run starts |

"Armed" as its own text was not built: it needs a third free string id and a third pointer write in R_GUI. On needs
24 bytes of data and no code.

**The byte difference to armed-1** (both variants alike): 189 bytes of 43,319,360 differ, in 17 runs.

| Address | Bytes that differ | What |
|---|---|---|
| 0x7E9BA95E | 1 | R_GUI: the low byte of the pointer to the help text, which starts 4 B later (the label is two characters longer) |
| 0x7E9BAB84 | 4 | the stamp's start value (it comes from the build's name and label) |
| 0x7E9BB006-0x7E9BB118 | 177 | the two texts and, after them, the new value -> text list (96 B) |
| 0x7EBB301D | 1 | the label, 2027.01.02 -> 2027.01.03 |
| 0x7F014F61 | 2 | the pointer of value -> text list 595 |
| 0x7F1A0FFC | 4 | the block's last word (its check word, I) |

The code from PICK to the end of the tables is at armed-1's addresses: the new list is after the texts, and PICK
keeps its own 72-byte list, now unused. 2,166 B of 2,228 (p13 to p28), 62 B left. The log dictionary and its build id
are armed-1's (`65f5764e…`). `boot-test --ref armed-1` passes with only line 1 (instruction counts) different.

**The stamp:** a script staged for armed-1 does not fit armed-2: the start values differ (the stamps of the same script are 0x52785DC3 and 0x33F2277C), so the camera ends with status 9 (I: this pair was not run). `EPM2CMD.BIN` was staged again:
`e889ffcb…`.

| Check | Exit | Wall time |
|---|---|---|
| `gen/card-runner/mkspec.py` | 0 | 24 s |
| `epm2mod make armed-2`, and `--disable-ibis` | 0, 0 | 12 s, 23 s |
| `emulator/hookcheck.py data/builds/armed-2.json`: 62 transfers, 0 new | 0 | 4 s |
| `emulator/update-path-test`, Disable IBIS and standard image | 0, 0 | 14 s, 3 s |
| `emulator/boot-test --ref build/armed-1-no-stabilizer.BIN build/armed-2-no-stabilizer.BIN` | 0 | 1 s |
| `script.py --build armed-2 blocklist`, then `--disable-ibis stage myset40.src` (three runs) | 0, 0 | 34 s, 81 s |
| `B=armed-2 scripts/armed.sh`: every case of section 3 with the same results, and the four `texts` cases | 0 | 73 s |
| Menu crawl, Custom Menu units only (`CRAWL_UNITS="cust custrows[0-9]*"`, `p-nocard-full`), armed-2 against armed-1, Disable IBIS images, `crawldiff.py` | 0 | 183 s |
| Unit tests `test_gen_card_runner`, `test_card_runner_source`, `test_package`, `test_camshell` | 0 | 23 s |

The crawl: 2,424 screens on each image, 2,418 equal. The 6 that differ are the J list and the two pickers of Debug
Log and of the row (`custrows10.03`, `custrows10.04`), and they differ only in the row's label (looked at).

Not run: the full unit tests, `gen/run.sh --check`, the other crawl units, a crawl in another language.

The old name stays where a document describes runner-2 or armed-1, whose row is named Run EPM2CMD.BIN.
