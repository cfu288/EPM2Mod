# The card-file runner (2026-12-07)

A developer test tool, **not for a release**: it must never go into a release build description, release notes or a
user document. Build `data/builds/card-runner.json` = the pinned build `snap-focus` with one Custom Menu row more and
the runner. Plan: `experiments/2026-12-07-sdk-api/CARD-RUNNER.md`. Labels: **V** verified (firmware bytes, a lab
run named here, a camera run), **I** inferred, **U** unknown. "Lab" is the om-emu boot lab.

## 1. Acceptance criteria (written before the build)

Each criterion is what the owner sees or finds on the card. Section 8 gives the result of each.

| # | Criterion |
|---|---|
| A1 | Custom Menu J has the row **Run EPM2CMD.TXT** right after Debug Log, with Off and On. Choosing On and OK sets it back to Off. Nothing runs while a menu is open. When the monitor next shows live view (within 2 minutes), the camera runs `EPM2CMD.TXT` from the card's root |
| A2 | Nothing runs at a start, whatever the row's stored value, and nothing runs after Setup → Reset |
| A3 | Each step runs in order: `send LINE` or a bare shell line runs through the shell parser with its console text captured; `wait SECONDS` waits (0 to 60 s); `#` lines are copied to the log; empty lines are skipped |
| A4 | `EPM2CMD.LOG` in the card's root is replaced at each run. It holds a header, each line as `> LINE` with its answer below it (the transcript form of `epm2mod cam run`), each refusal as `REFUSED 'LINE': reason`, and a last line `# exit N: ...` with the counts |
| A5 | A line runs only if it matches `data/cam/allow.json` (the table in the firmware is generated from that file) and no never-send rule (`NEVER` of `cli/src/epm2mod/camshell.py`, checked first, plus the runner's own: `lens data`, `file memdump`, `app show modeinfo`). Setting writes take only the values the allow-list names. A refused line is logged with its reason; nothing after it runs |
| A6 | Limits: a line of more than 127 characters or with a character that is not printable ASCII is refused; more than 64 lines: the 65th is refused; a file of more than 4,096 bytes runs nothing; the log keeps at most 20 KiB of text (later lines still run; the log says that it was cut) |
| A7 | No file, an empty file, a file of only comments: nothing runs, the log says why, the camera works on |
| A8 | With Debug Log On, `epm2mod log` shows each run: the row chosen, the start (file size, line count), each line (number, allowed or the refusal reason, the parser's return value, the output bytes), the end (lines run, refused, log bytes, status) and each card error |
| A9 | The runner works the same with Debug Log On and Off (Off: no records, the log file is written) |
| A10 | A second run replaces the log. Choosing the row while a run is going on starts nothing |
| A11 | A power-off during a run: the next start is normal and runs nothing |
| A12 | Shutter: a script with `ui key skey 256 0`, `ui key skey 257 0`, `ui key skey 257 1`, `ui key skey 256 1` takes one picture, and the shutter count (`sdk api l06`, RELEASE) goes up by one. Allowed only if the code or the lab shows it (section 4); the camera run settles it |
| A13 | Everything else is `snap-focus`: the menu crawl differs only in the new row and the Firmware label; no byte between the shutter press and the end of the card write differs |

## 2. Decisions

| Question | Decision | Why (label) |
|---|---|---|
| Base | `data/builds/snap-focus.json` (pinned) with `custom-menu-rows-7` in place of `-6`, then `card-runner`. The branch is `origin/main` fast-forwarded to `exp/sdk-api` | `data/cam/allow.json` and `camshell.py` are on `exp/sdk-api` only; the generator reads them. `exp/sdk-api` is `origin/main` plus 15 commits (V git) |
| Where a run starts | The row only arms. The run starts in task USRTEST_B, which waits until the GUI state is still-shooting live view (0x51xx), at most 120 s; so a run never runs while a menu is open, and key lines act on live view | The menu that started it is not under the runner's keys; the GUI keeps running while the task waits and runs (I: a run inside the GUI's call would block the events its key lines post) |
| Which task | USRTEST_B, the log flush's task: its first instruction jumps to R_TASK, which runs the flush as before when no run is armed, and after the flush runs an armed run | A new task (USRTEST_C) needs its entry word in the kernel's task table to point at segment-2 code: a new early-to-late transfer that `hookcheck.py` refuses. USRTEST_B's word already points at segment 2 (V `hookcheck.py`: 0 new transfers). The flush and the runner exclude each other through the flush's busy byte (PST+0) |
| Stack | The task's 0x800 B, as the flush | Over USB the same lines ran on the camera in PTPCOM, also 0x800 B, under deeper frames (V camera, sdk-api NOTES 7-12; tasks from `build/map/tasks.tsv`) |
| The row | Setting 448 (tier 1 dormant, no stock reference, look-editor `settings.md`), list page 595 (no table names it, `menu_free_lists.py` of spot-af on snap-focus), Off = 1 and On = 0 as Load Looks | The stored value 1 (the firmware default, also after Setup → Reset) is Off, so a reset never arms a run. On at a session's first GUI state (a value left from before) is set back without a run |
| Texts | 1475 and 1477 (helps of E-M5 rows this body lacks), pointed at English texts at each GUI state | The EVF texts 1494-1510 are all in use; the crawl shows no other screen with them (section 6) |
| Replace or append | Replace: `fopen "w"`, the log written once after the run | One run, one file: the owner copies it after each run; the Debug Log keeps the history of all runs |
| Whole sectors | The log is padded with spaces to a multiple of 512 B, ending in a newline | `fileif_fwrite` reads a sector before it changes a part of it, and that read fails past the end of the file (logging reference); the flush writes whole sectors for that reason |
| Refusals | Stop at the first refused line (lines before it have run) | As the plan and the USB tool (which checks a whole script first); a test file can then show a refusal last |
| Settings | Only the values `allow.json` names (ISO 0, 1536 ... 3328; Debug Log 0, 1) | The USB tool also takes a value the camera answered earlier in the run; the runner has no variables, so it cannot set back an unknown value. Stricter, not looser |
| Runner refusals | `lens data` (HANG), `app show modeinfo` (timed out the USB session; the second try needed a power cycle), `file memdump` (a card write; a second card write in one lab boot sometimes failed) | Notes of sdk-api 10.2, 11, 12 |
| Shutter and keys | Allowed: `ui key skey 256/257`, `app evstat` with the shutter words, `app key ...`, and `wait` | Section 4 |
| Limits | 127 characters a line, 64 lines, 4,096 B a file, 20,480 B of log text, `wait` 0-60 s | 127 = the USB line limit (`LINE_MAX`); the rest fit the RAM area; a line cannot be stopped once it runs, so the allow-list is the only guard |

## 3. Space and RAM

### 3.1 Handlers (the strict reference test)

The generator `gen/card-runner/mkspec.py` asserts, for each run below, at each run: every byte offset of the run, in
the four address aliases of `tools/freespace.py`, appears in block 0 of the base image only as each handler's own
word in the `sdk api` table (V); no call of `build/map/calls.tsv` lands inside from outside (V, when the map is
there); the bytes are stock in the base (V). A scan of all 636 handlers with the same test (`scripts/` not kept: the
test is the generator's) gave the runs that pass, longest first: p13-p33 (3,608 B), n13-o03 (3,086 B, with n27),
q04-q13, r05-r15 (2,078 B), ... p02, p04, p12 and p34 fail (a window in another alias). n01-n12 fail too, so the
plan's "p group, 5,380 B" does not pass the strict test as a whole.

| Run | Bytes | Holds | Spec |
|---|---|---|---|
| n13-n26, 0x7E9B9564-0x7E9B9BF4 | 1,680 | the Custom Menu item table, 86 rows (1,378 B) | custom-menu-rows-7 |
| p13-p33, 0x7E9BA8A2-0x7E9BB6BA | 3,608 | the code and the texts (3,498 B) | card-runner |
| r05-r15, 0x7E9BE46D-0x7E9BEC8B | 2,078 | the allow-list table (1,684 B, 65 patterns) | card-runner |
| n28-o03, 0x7E9B9C88-0x7E9BA172 | 1,258 | the never-send prefixes (54 of camshell.NEVER, 3 of the runner), the steps, the refusal reasons (976 B) | card-runner |

n27 (iso-low-4) and M06 (space-proof) are not used. Every handler of a run has its table word pointed at the stock
`clr d0; retf` 0x7E611AE7, as space-proof did for M06 (V camera: M06's area ran code in 12 of 13 starts). The class
of space is camera-proven for one handler; these 69 handlers are not (I). The ledger has them as candidates under
test, with one pointer waiver per table word (`scripts/ledger_rows.py`).

Other bytes: the child list moved to 0x7EBF1FC0 (custom-menu-rows-6's item table was there; segment 2, the `sdk`
name list), the row's list items and value list after it (128 B). Nothing in the kernel range or segment 1.

### 3.2 Hooks

| Site | Was | Now | Load order |
|---|---|---|---|
| 0x7EBF2753, the last instruction of log-menu's T_GUI | `jmp 0x7ECB0EE8` (card-looks' T_GUI) | `jmp R_GUI`, which ends with that jump | segment 2 to segment 2: always safe |
| 0x7EBF2BE4, the log flush's first two instructions (task USRTEST_B's entry) | `movm [d2,d3,a2,a3],(sp); add -64,sp` | `jmp R_TASK` | segment 2 to segment 2; the task is started only by T_GUI and R_GUI (segment 2) |

`emulator/hookcheck.py` finds no new transfer from early-loaded code (section 6).

### 3.3 Events

Ids 3328-3333 (ranges 10, 11 and 12 are taken on other branches), dictionary `data/logdict/events-248b932aa48c8ffd.json`
(snap-focus's events and these), its build id in the flush's block header.

| Event | arg0 | arg1 |
|---|---|---|
| `cmd_arm` | GUI state | 1 armed, 2 not: a run is armed or under way, 3 not: On at a session's first GUI state |
| `cmd_start` | EPM2CMD.TXT's size (0xFFFFFFFF: none) | lines |
| `cmd_line` | line number, verdict (0 runs, 256 wait, else the refusal code) | wait ms |
| `cmd_done` | the parser's return value | output bytes, line number |
| `cmd_end` | lines run, refused, status, card errors | EPM2CMD.LOG bytes written |
| `cmd_card` | value | 1 EPM2CMD.TXT does not open, 2 no capture block, 3 EPM2CMD.LOG does not open, 4 a sector not written, 5 card busy 30 s |

A line that never returns shows as a `cmd_line` without its `cmd_done`. With Debug Log On the flush cannot run while
the runner holds the task, so a run's records reach the card at the next menu after the run, or at the next start
(the ring is kept in RAM, `recovered`).

### 3.4 RAM

The log text (20 KiB) at 0x7E4CA000-0x7E4CF000, in the gap after the kernel range; the file, the two line buffers and
64 B of state at 0x7E4F6800-0x7E4F7A40, after the film blocks and before the log's rings. A scan of every word of the
base image whose low 29 bits point into the gap 0x7E4C9800-0x7E4D0000 (150 hits, nearly all code bytes) found one
user: stock-films' MATPTR, 0x7E4C9FC0-0x7E4C9FD0 (`gen/stock-films/structure.py`); the first build put the log text
over it, the build here starts after it (V). The armed, running and last-state bytes are PST+84..87, which no spec on
any local branch names (V, a search of `PST+`), cleared at every start by T_BOOT. The console capture is a 16 KiB
block of the stock pool (0x7E507325), as ADJ takes it, freed at the run's end.

## 4. The shutter: allowed, by the code

| Step | Evidence | Label |
|---|---|---|
| `ui key skey 257 0` (handler 0x7E50AD9C) calls 0x7E509D8F(key, level): it finds the key's group in UI_IN's tables, copies the group's last sample, sets or clears the key's bit, and passes the sample to 0x7E50AA27, UI_IN's routine for a group sample | disassembly here | V code |
| A hand press reaches UI_IN as a sample of its group too, and UI_IN posts the key event from the change; the lab watched the posted words 0x02000100 / 0x02000101 arrive at the app's event entry 0x7E880F0C as for a hand press | sdk-api NOTES 8.2 a | V lab |
| The app's handler compares exactly these four words (0x7E67D6B4) | sdk-api NOTES 8.2 a | V code |
| No code reads the shutter's GIO pins 0x72 / 0x74 directly: of the 28 calls of the GIO read 0x7E46144E, none passes 114 or 116; the pins are read only through UI_IN's tables | `build/map/calls.tsv`, the instruction before each call | V static |
| So the take path sees for a posted press what it sees for a hand press: the same events and the same UI_IN state | the rows above | I, strong |
| That a picture is taken | the lab has no capture path | U: the camera run |

Decision: the shutter lines stay allowed (they are in `allow.json`), and the camera sheet takes one picture with the
shutter count before and after. A half press runs AF: with Release Priority S Off (the default) a picture comes only
when AF finds focus, so the sheet aims at a lit, detailed object and the script reads `sdk api M09 1` (isFocus) after
the half press.

## 9. Camera test sheet

Build `card-runner-no-stabilizer`, sha256 `c1431b6293b36f3c9cfee57b089a304620d92a23468930b99e142b4faa1d98a3`. A card,
a lens, a lit object with detail (a book spine, a plant) about 1 m away, the camera resting on a table aimed at it.
About five minutes. Nothing to read or write down: EPM2CMD.LOG and the Debug Log hold every value. Keys: ▲ ▼ ◀ ▶ are
the arrow pad, OK its center button. Menu paths are from the lab on this image.

Card in the computer (the first line puts the test file on the card and removes the old logs):

```sh
scp USER@HOST:/path/to/epm2-tools/build/fw-test/card-runner/EPM2CMD.TXT /Volumes/Untitled/ && rm -f /Volumes/Untitled/EPM2CMD.LOG /Volumes/Untitled/EPM2LOG.BIN
epm2flash card-runner-no-stabilizer c1431b6293b36f3c9cfee57b089a304620d92a23468930b99e142b4faa1d98a3
```

**If the camera hangs** (the card lamp stays on for more than 30 seconds, or ON/OFF does nothing): take the battery
out and put it back, copy the card (step 6), then flash the pinned build:
`epm2flash snap-focus-no-stabilizer 8815ec188343e6f8de99e13e2fc810b22c8890eb755d4e7db4389763e9b820c6`. Stop there.

| # | Do | Expected | Another result means |
|---|---|---|---|
| 1 | **MENU**, ▶, **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Debug Log**, ▶, ▼ to **On**, **OK**. **MENU** until live view. **MENU**, ▶, **OK**, ▼ to the wrench tab (**Setup Menu**), ▶, ▼ to **Firmware**, **OK** | Debug Log shows **On**. Firmware reads **Body : 1.6  EPM2Mod 2026.12.22**. **MENU** until live view | Another date: the flash did not take. Stop |
| 2 | **MENU**, ▲ or ▼ until the text reads **Sets the Aperture and Shutter Speed Automatically**, **OK** | Live view shows **P** | |
| 3 | **MENU**, ▶, **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Run EPM2CMD.TXT** (the row after Debug Log), ▶, ▼ to **On**, **OK** | The row reads **Off** again | It stays On: the row does not work. Go on to step 6 |
| 4 | **MENU** until live view. Leave the camera on the table and wait 30 seconds | Within about 15 seconds the camera focuses, takes one picture (the shutter sound, the picture shows) and returns to live view; the card lamp goes off | No picture: a shutter press from the runner takes no picture; the log says why. Go on. A hang: the text above the table |
| 5 | **MENU** (a menu shows), **MENU** until live view | Each press changes the screen | |
| 6 | **ON/OFF**. Card into the computer, then the two lines below | | No EPM2CMD.LOG on the card: the run did not end (or did not start); the Debug Log says where it stopped |

```sh
scp /Volumes/Untitled/EPM2CMD.LOG /Volumes/Untitled/EPM2LOG.BIN /Volumes/Untitled/DCIM/100OLYMP/* USER@HOST:/path/to/epm2-tools/build/fw-test/card-runner/
diskutil eject /Volumes/Untitled
```

Go back: `epm2flash snap-focus-no-stabilizer 8815ec188343e6f8de99e13e2fc810b22c8890eb755d4e7db4389763e9b820c6`.

### 9.1 Reading the run

```sh
uv run python experiments/2026-12-07-card-runner/scripts/read_run.py build/fw-test/card-runner --test1
```

It compares EPM2CMD.LOG with what EPM2CMD.TXT asks (the steps, the refused line and its reason, the exit line), prints
the shutter count before and after, the ISO reads and the focus after the half press, lists the Debug Log's `cmd_*`
records and checks `cmd_end` against the exit line. VERDICT "the run is as EPM2CMD.TXT asks" and exit 0 when all
passed. The file also has the photo of step 4 when the shutter press worked.

| Result | Meaning |
|---|---|
| Shutter count +1, a new photo | A posted half and full press take a picture: the shutter lines are proven (A12) |
| Shutter count +0, `isFocus 0` | AF found no focus, and Release Priority S Off held the shutter: run again on a closer, lit object |
| Shutter count +0, `isFocus 1` | The posted full press reaches the GUI but takes no picture: the shutter stays a hand step; the key route needs a reading of the take path |
| ISO 1536 after the set, then the first value again | Settings are set and set back from a card file |
| ISO read before is not 0 | The camera was not at ISO Auto: the run left the current value at Auto (the stored value is untouched and comes back at the next mode change, I) |
| `REFUSED 'lens data lens 255': refused on the camera ...` and nothing after it | The camera's allow-list refuses as the lab did |
| `cmd_line` without its `cmd_done` | That line did not return: the hang's cause |

## 5. Lab results (V emulator, the standard image unless named)

Scripts: `scripts/run.sh` (a start, the row set to On, MENU to live view, 12 s), `scripts/logon.sh` (Debug Log On in a
saved state), `scripts/poweroff.sh`, `scripts/checklab.sh` (CHECK against the model), `scripts/read_run.py` (the
reader of a run). Each card's EPM2CMD.LOG and the reader's output are in `results/NAME-EPM2CMD.LOG` and
`results/NAME-reader.txt`. The lab has no capture path: a shutter press there takes no picture.

| Run | EPM2CMD.TXT | Result |
|---|---|---|
| CHECK against the model | 574 lines: every allow line with valid and invalid fills, every never-send prefix, steps, limits | the firmware's verdict, the shell line and the wait equal the model's on all 574 (`results/check-lab.tsv`). The model passes the unit test against `camshell.Guard` (it runs a subset; it runs all that the USB tool runs but its own three refusals) |
| test1, Debug Log On | the camera test file (section 9), 758 B | 22 lines run, `lens data lens 255` refused as "refused on the camera", `sdk api l07` after it not run, exit 2; ISO read 0, 1536 after the set, 0 after the set back; `ui key skey` answered `event = 00000100 / 00000101, state = 0 / 1`; the waits as asked (cmd_line times); `cmd_arm` at 0x5701 (a menu), `cmd_start` 1.8 s later at live view, `cmd_end` run 22 refused 1 status 2 bytes 4,608 = the file. Shutter count 0 before and after (the lab) |
| logoff | test1, Debug Log Off | the same EPM2CMD.LOG; no EPM2LOG.BIN on the card |
| mix | reads, `send ...`, a wait, `sdk api F07` | 3 run, `REFUSED 'sdk api F07': on the never-send list`, the line after it not run |
| long | a 135-character line second | the first runs, the long one is refused ("longer than 127 characters", the first 127 characters shown) |
| many | 300 lines | 64 run, the 65th refused ("more than 64 lines") |
| toobig | 4,800 B | "has more than 4096 bytes: nothing runs", exit 4 |
| empty, comments | 0 B; only comments | exit 0, nothing run; the comments copied |
| none | no file | "is not in the card's root: nothing runs", exit 3, `cmd_card` what 1 |
| full | three `app tool getmodeinfo`, one more line | 4 run, "# the log is cut: it keeps 20480 bytes", EPM2CMD.LOG 20,480 B |
| twice | mix, the row chosen again after the first run | two arm/start/end triples; EPM2CMD.LOG replaced (512 B, the second run's) |
| busy | `wait 60` in the file; the row chosen again 40 s into the run (in a menu) | `cmd_arm` what 2 (not armed), the row set back to Off, one run only: `cmd_end` 60 s after its start |
| power off during a run | `wait 20`; ON/OFF 4 s into the run (trace: line 1 ran, CHECK of the wait) | no EPM2CMD.LOG; the next start runs nothing (no `cmd_*` record in session 2). The lab keeps no RAM across starts, so the recovered records of the camera's ring are not shown |
| stale On | the row's value 0 (On) poked 15 ms after the reset, before the first GUI state | `cmd_arm` state 0x1001 what 3, the row set back to Off, no run. A 0 poked earlier, or saved at power-off, came back as 1 before the first GUI state (the firmware restores setting 448 from its store: I) |

Screens of this image (`results/menu-path.png`, `results/menu-run.png`): Custom Menu J page 2 holds Debug Log and
**Run EPM2CMD.TXT**, Off; the picker shows Off and On; after OK the row reads Off; four presses of MENU from the J page
reach live view; after the run live view is as before.

## 6. Checks (2026-12-07, `scripts/checks.sh`, `results/checks.txt`)

| Check | Standard | Disable IBIS |
|---|---|---|
| `uv run epm2mod make card-runner` (`--disable-ibis`) | 0 | 0 |
| `tools/freespace.py check --build data/builds/card-runner.json` (`--no-stabilizer`) | 0 | 0 |
| `emulator/hookcheck.py` (the description; the specs with the `no_stabilizer` specs): 62 transfers, 0 new | 0 | 0 |
| `emulator/boot-test` (the variant's file with the declared lines) | 0 | 0 |
| `emulator/update-path-test` | 0 | 0 |
| `uv run python -m unittest discover -s cli/tests` (383 tests, 5 new) | 0 | |
| `uv run epm2mod generate --check` | 0 | |
| `gen/run.sh --check` (now with `gen/card-runner/`) | 0 | |
| Menu crawl `p-nocard-full`, snap-focus against this build (`crawlcmp.py`, one more row) | 0: 3,225 screens each; outside the Custom Menu's rows 820 equal, 0 differ; in the rows 3 screens differ, all J page 2: Debug Log and its picker now with the row Run EPM2CMD.TXT under it, and the new row with its picker (`results/crawl-differ.png`, `results/crawl-report.txt`). The crawl does not open the Firmware screen: `results/firmware-label.png` shows EPM2Mod 2026.12.22 (the lab shows Body : 0.0) | not run |

## 7. Byte difference against snap-focus

`scripts/bindiff.py build/snap-focus.BIN build/card-runner.BIN` (`results/bindiff-standard.txt`; the Disable IBIS pair
gives the same ranges, `results/bindiff-no-stabilizer.txt`). 9,343 bytes of block 0 differ; blocks 1 to 3 are equal.

| Ranges | Bytes | What | Runs when |
|---|---|---|---|
| 0x7E9B9564-0x7E9B9AC6 (n13-n26) | 1,378 | the Custom Menu item table, 86 rows | the Custom Menu |
| 0x7E9BA8A3-0x7E9BB64C (p13-p33) | 3,497 | R_GUI, R_TASK, the runner, CHECK, MATCH, the texts | R_GUI: each GUI state; the rest: a run |
| 0x7E9BE46D-0x7E9BEB01 (r05-r15), 0x7E9B9C88-0x7E9BA058 (n28-o03) | 1,684, 976 | the allow table; the never-send prefixes and the reasons | a run |
| 0x7EBF1FC0-0x7EBF2512 | 1,362 | the child list (87 entries), the row's items and value list, the rest back to stock bytes (custom-menu-rows-6's table was there) | the Custom Menu |
| 0x7EE3CBF4-0x7EE3CEA4 | 688 | custom-menu-rows-6's child list, back to stock bytes (nothing points there now) | never |
| 56 table words 0x7EBF985C-0x7EBF9E6B | 3 each | the handlers' words in the `sdk api` table -> 0x7E611AE7 | `sdk api` over a serial cable or USB |
| 0x7EDE9AE6-0x7EDEA3F8 (19 places), 0x7EFFA820-0x7EFFA9B3 (11), 0x7E8EE862 | 1-3 each | the row constants, the item-table address loads, the page records' child list, rows in group J | the Custom Menu |
| 0x7F00BFFC, 0x7F00C008, 0x7F014F60 | 3, 4, 4 | list 595's descriptor (setting 448, 2 items) and its value-list word | the row's picker |
| 0x7EBF2754 | 4 | the jump at the end of log-menu's T_GUI -> R_GUI | each GUI state |
| 0x7EBF2BE4 | 5 | the flush's first instruction -> `jmp R_TASK` | each start of task USRTEST_B (a flush or a run) |
| 0x7EBF2D0A-0x7EBF2D17 | 13 | the build id in the flush's block header | a flush |
| 0x7EBB301A | 3 | the label 2026.12.08 -> 2026.12.22 | the Firmware screen |

**Between the shutter press and the end of the card write:** no changed byte is in a capture task (exposure, still
recording, the image stages, the file write of a photo). One changed path runs then: the GUI state hook chain
(log-menu's T_GUI, then R_GUI, then card-looks' T_GUI) runs in CA_MAIN at the GUI state 0x5101 (shutter pressed) and
back to 0x5100, as it does at every GUI state. Without a run R_GUI does a store, a text-pointer compare, one
`prm_get` of setting 448 and two byte reads (about 40 instructions), and returns to card-looks' T_GUI. So the claim
"no byte between the shutter press and the end of the card write differs" does not hold literally: R_GUI's bytes run
at the press, in the GUI task, as the log's T_GUI already does (camera-tested). During a run, the runner itself runs
in USRTEST_B while the camera takes the picture it asked for.

## 8. The criteria, and known defects and doubts

| # | Result |
|---|---|
| A1 | V lab: the row is the last of J, Off / On; after OK it reads Off; `cmd_arm` comes in the menu (0x5701), `cmd_start` only when live view shows |
| A2 | V lab: no run in any start of any session; On at the first GUI state is set back with `cmd_arm` what 3. After Setup → Reset the value is 1, Off (I: the reset writes the default 1, settings.md) |
| A3, A4, A6, A7 | V lab, section 5 |
| A5 | V: the unit test (model against `camshell.Guard`) and the lab (firmware against the model, 574 lines) |
| A8, A9 | V lab: the events of every run decode with `epm2mod log`; Debug Log Off writes the same EPM2CMD.LOG and no records |
| A10, A11 | V lab, section 5 (the ring's records across a power-off: camera only) |
| A12 | U: the camera run (section 4 has the code reading) |
| A13 | Crawl: section 6. Bytes: section 7, with the exception stated there |

Known defects and doubts:

1. **A capture, Rec View and the photo's card write are run by no tool.** The shutter lines are allowed on a code
   reading (section 4), not a test.
2. R_GUI runs at every GUI state, also at the shutter press (section 7): about 40 instructions and a `prm_get` per
   state change, in CA_MAIN.
3. The 69 handlers' bytes have never held code or data on a camera; M06 of the same table has (space-proof).
4. While a run holds task USRTEST_B, the Debug Log is not flushed (also not at power-off); the run's records reach the
   card at the next menu or start. A power-off during a run loses EPM2CMD.LOG.
5. A line that does not return cannot be stopped: battery out. Only the allow-list guards against it; the lab ran every
   allowed form but not on a shooting camera.
6. Key lines act on whatever screen is open: a run started from live view can open menus with `app key m`; the runner
   does not wait for the GUI between lines (use `wait`).
7. Settings: only the values `allow.json` names; the test sets ISO back to Auto (0), which is the original only if the
   camera was at Auto (camera-1 read 0 in P). The stored value is not touched.
8. `freespace.py` calls the handler bytes data, not code (as for space-proof and iso-low-4): it does not see an entry
   through a changed jump target or a task's first instruction.
9. The log is padded with spaces to a whole sector; readers strip trailing white space.
10. 20 KiB of log text: a run with two or more `app tool getmodeinfo` is cut (the lines still run).
11. The lab keeps no RAM across starts, so the "recovered" records after a power-off during a run are not shown.
12. Setting 448 restored to 1 in the lab before the first GUI state when it was poked to 0 earlier or saved as 0 at
    power-off (U why); the guard of A2 was shown with a poke after that point.
13. The commit hooks print style warnings for comments of the scripts.

## 10. Review fixes, rebase and rebuild (2026-12-07, label 2026.12.24)

An independent firmware review of the runner found the faults below. Each was reproduced first (the old image,
`build/emu/old/`, or the old code), then fixed and shown fixed. Labels as in section 1. The new build is
`card-runner`, Firmware label **2026.12.24** (2026.12.23 is myset-issue40's; every build description on every local
branch was searched). The branch is rebased onto `exp/sdk-api` 50b7f8f (after its second, third and fourth review rounds); no
conflicts.

### 10.1 The fixes

| # | Fault (how it was reproduced) | Fix | Shown fixed |
|---|---|---|---|
| 1 | A refused line stopped the run after the lines before it had run: `ui key skey 256 0` / `wiat 1` / `ui key skey 256 1` ran line 1, refused line 2 and left the half press held (V lab, old image) | Two passes: CHECK over every line first (CHECK changes nothing); one refused line runs nothing; then the run from line 1. The log line is now `REFUSED line N 'LINE': reason`, and `cmd_line` carries the line number | V lab `refpress`: `REFUSED line 2 'wiat 1': not in the allow-list`, exit 2, ran 0; `cmd_line` line 2 verdict 2, no `cmd_done` |
| 2 | `cmd_card` decoded as (value, what), while CARDERR writes what in arg0: `results/none-reader.txt` shows `"value": 1, "what": 0` for "EPM2CMD.TXT does not open" (V) | The dictionary's order is (what, value); a unit test decodes a record as CARDERR writes it. **The reading of section 5's `none` row ("cmd_card what 1") was right in meaning, but the decoded record said what 0 value 1** | V lab `none`: `{"what": 1, "value": "0x00000000"}`; `test_cmd_card` |
| 3 | Shell lines ran while the camera could still write a picture (CARDWAIT ran only before the file read and the log write; I) | CARDWAIT before each shell line: one `isMediaWriting()` call when the card is idle. A 30 s timeout is logged as `cmd_card` what 5 with the line number, and the line then runs | V lab `picfile` (trace): CARDWAIT and one `isMediaWriting()` before each of the 8 shell lines; `cardbusy` (isMediaWriting forced to 1): `cmd_card` 5 value 1 at 89.3 s, the line ran, `cmd_card` 5 value 0 at 119.6 s, no EPM2CMD.LOG (`results/r2-cardbusy-log.txt`). The lab has no capture path: that a capture now ends before the next line is U (camera) |
| 4 | A NUL byte ended the file and the run passed: a 46-byte file with a NUL in line 2 ran 2 lines, exit 0 (V lab, old image) | The count loop goes to SIZE bytes; a NUL becomes a 1 and its line is refused with code 5, a comment line too | V lab `nul`: `REFUSED line 2 ...: not printable ASCII`, ran 0; `nulcomment`: line 1 refused |
| 5 | `strict()` skipped the call check without `build/map/calls.tsv`, and checked only calls | It reads `build/map/linear.txt` (the map of `epm2mod init`), fails when it is missing, and checks every direct call, jump and branch (641,441) for a target in the run from outside | V: no map: the assertion with `tools/fwmap.py build`; a planted `jmp` into p13-p33 is caught; 0 real ones |
| 6 | `expand()` read `^a|^b` as the prefix `a|^b` and `^a^b` as `a^b` (V, old allow.py) | Both raise | `test_top_level_bar_and_later_caret` |
| 7 | `gen/run.sh --check` compared only `data/specs/` | It also fails on a changed or new `data/logdict/events-*.json` or `data/builds/card-runner.json` | `gen/run.sh --check` 0 |
| 8 | Section 3.1 and defect 3 say 69 handlers | **56 handlers** (the 56 table words of section 7). The ledger rows (`tools/space-ledger/candidates.tsv`) now say that the handlers held the runner's code and tables on the camera on 2026-12-07 (one run) | |
| 9 | `read_run.py`: `not cut and A != ran or B != refused` | `counts_differ()`, parenthesised | `test_counts_not_compared_in_a_cut_log` |
| 10 | A cut log and an fread error were in no event; the error (−1) was reported as "more than 4096 bytes" | `cmd_end`'s second argument is `log` {bytes, cut}; a negative fread result is `cmd_card` what 6 and exit 7 "EPM2CMD.TXT does not read" | V lab `full`: `cut 1`, 20,480 B; `readerr` (fread forced to −1): `cmd_card` 6, exit 7 |

**Flush between lines: not done.** The flush clears the task's busy byte (PST+0) when it returns, so between that
store and the runner's own, log-menu's T_GUI could start task USRTEST_B again while the run holds it (what
`OlyTaSt` does with a running task is U). Each flush is also a card write between key lines, which could meet the
camera's own picture write. It is not needed for room: a ring holds 512 records, and a run writes at most
2 + 2 × 64 + 1 = 131, so a run of 64 lines and its arm fit with 381 records for other events. The run's records
reach the card at the next menu or start, as before (the ring RAM is kept across a power-off: feasibility).

### 10.2 The rebase: the camera accepts the host's lines

`exp/sdk-api` changed the guard four times during this round. The runner now accepts the same line set as a new
`camshell.Guard` (`test_camera_and_usb_accept_the_same_lines` compares the two sets over allow.py's corpus, with right
and wrong fills, `sdk api` queries with and without their lab arguments, and every number 0-1035 as an info id):

- `sdk_query_args`: every query alone, then per argument (`1`, `0`, `2`, `1 1`) the queries that ran with it;
  `sdk api M09 1` and `sdk api A06 1 1` run, `sdk api M09 2`, `sdk api B02 10` and `sdk api M17 3` are refused.
- `<info>` (736 listed ids in 0-1034): a token (8) checked against a 130-byte bitmap (INFOMAP), no leading zero.
- `<num>` (3505 or 0x0db1) and `<sector>` (0-7) are word lists; the hex token (NUM) is no longer compiled.
- Setting values with a leading zero are refused (as no pattern), as the host's `(?:0|[1-9]\d{0,4})`.
- Playback and magnify (`app key q` and `zu`, `ui key skey 135` and `10` with 0 or 1, `app evstat` 2000087,
  2010087, 200000a, 201000a) are on the host's never-send list (a rule ending in `\Z`, which `expand()` reads as a
  prefix), so the camera refuses them as never-send (V lab `playzoom`: `REFUSED line 2 'app key q': on the never-send
  list`). The runner's own magnify-after-playback check of the second round was taken out again. `file cd` takes only
  `/` now (the `<dir>` placeholder is gone).
- The runner's own refusals are now only `file memdump`, which never-send already refuses (the NEVER rule's
  negative look-ahead is dropped by `expand()`), so code 9 is unused. `lens data lens 255` and `app show modeinfo`
  are refused by the allow-list (code 2); `lens data lens` without a value runs, as over USB.
- Stricter than the host, by design: no setting value read earlier in the run, no `file memdump`.

### 10.3 Space

| Run | Used | Left |
|---|---|---|
| p13-p33 (code, texts, character sets, INFOMAP) | 3,554 B of 3,608 | 54 B |
| r05-r15 (the allow table, 1,832 B, 68 patterns, and three texts) | 1,994 B of 2,078 | 84 B |
| n28-o03 (64 never-send prefixes, reasons, texts) | 1,201 B of 1,258 | 57 B |

The same 56 handlers, the same hooks and RAM (state 32 B of its 64 B). Events 3328-3333, dictionary
`data/logdict/events-c705631b8406bc10.json`.

### 10.4 Lab and checks (V emulator; `scripts/round2.sh`, `results/r2-*`)

| Card | Result |
|---|---|
| test2 (the camera file of 10.5), Debug Log On; and Off (`test2+logoff`) | 22 lines run, exit 0; ISO 0, 1536, 0; the steps equal what the file asks; Off: the same log, no EPM2LOG.BIN. The shutter count stays 0 (no capture in the lab) |
| mixok; mixok run twice | 4 run; twice: two arm, start and end triples, the log replaced |
| mix (`sdk api F07` at line 6), long (line 2), many (300 lines) | nothing runs: `REFUSED line 6 ... never-send`, `line 2 ... longer than 127`, `line 65 ... more than 64 lines` |
| toobig, none, empty, comments | exit 4, 3 (`cmd_card` what 1), 0, 0 |
| full | 4 run, the log cut at 20,480 B, `cmd_end` cut 1 |
| refpress, nul, nulcomment, picfile, playzoom (`app key q`, `wait 1`, `app key zu`), cardbusy, readerr | 10.1 and 10.2 |
| busy (`wait 60`, the row chosen again during the run) | `cmd_arm` what 2, one run, `cmd_end` 60 s after the wait began |
| power off during a run; stale On at a start | no EPM2CMD.LOG, no `cmd_*` in the next session; `cmd_arm` state 0x1001 what 3, no run |
| CHECK against the model (`checklab.sh`, now with `OM_EMU_MODEL=E101`, which lab.sh always set) | 3,716 lines, 0 differ (`results/r2-check-lab.tsv`) |

`scripts/checks.sh` (`results/r2-checks.txt`), both variants: make 0, freespace PASS, hookcheck 62 transfers, 0 new,
boot-test PASS, update-path-test PASS; unit tests OK; `epm2mod generate --check` 0; `gen/run.sh --check` 0. Menu crawl
`p-nocard-full` against snap-focus (`results/r2-crawl-report.txt`): 3,225 screens each, outside the Custom Menu's
rows 820 equal and 0 differ, in the rows only J page 2 differs (the new row and its picker), as in section 6.

### 10.5 Camera test sheet (card-runner 2026.12.24)

Build `card-runner-no-stabilizer`, sha256 `b424d8dfd82083bf8351b4c81da6caabee13429373dcb915548b8576b8b9bed1`
(standard: `611b47335b0b26b988f91ad3feffc89c72f09754a77b33185f25f52fa1de16e9`). The steps are section 9's. The test
file has section 9's reads, ISO set and the shutter lines, without the refused lines at its end (a refused line now
runs nothing). The runner has no `save` step, so the file cannot put back an unknown ISO: ISO ends at Auto (0).
A card, a lens, a lit object with detail (a book spine, a plant) about 1 m away, the camera resting on a table aimed
at it. About five minutes. Keys: ▲ ▼ ◀ ▶ are the arrow pad, OK its center button.

Card in the computer (the first line puts the test file on the card and removes the old logs and photos):

```sh
scp USER@HOST:/path/to/epm2-tools/build/fw-test/card-runner-2/EPM2CMD.TXT /Volumes/Untitled/ && rm -f /Volumes/Untitled/EPM2CMD.LOG /Volumes/Untitled/EPM2LOG.BIN /Volumes/Untitled/DCIM/100OLYMP/*
epm2flash card-runner-no-stabilizer b424d8dfd82083bf8351b4c81da6caabee13429373dcb915548b8576b8b9bed1
```

**If the camera hangs** (the card lamp stays on for more than 30 seconds, or ON/OFF does nothing): take the battery
out and put it back, copy the card (step 6), then flash the pinned build:
`epm2flash snap-focus-no-stabilizer 8815ec188343e6f8de99e13e2fc810b22c8890eb755d4e7db4389763e9b820c6`. Stop there.

| # | Do | Expected | Another result means |
|---|---|---|---|
| 1 | **MENU**, ▶, **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Debug Log**, ▶, ▼ to **On**, **OK**. **MENU** until live view. **MENU**, ▶, **OK**, ▼ to the wrench tab (**Setup Menu**), ▶, ▼ to **Firmware**, **OK** | Debug Log shows **On**. Firmware reads **Body : 1.6  EPM2Mod 2026.12.24**. **MENU** until live view | Another date: the flash did not take. Stop |
| 2 | **MENU**, ▲ or ▼ until the text reads **Sets the Aperture and Shutter Speed Automatically**, **OK** | Live view shows **P** | |
| 3 | **MENU**, ▶, **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Run EPM2CMD.TXT** (the row after Debug Log), ▶, ▼ to **On**, **OK** | The row reads **Off** again | It stays On: the row does not work. Go on to step 6 |
| 4 | **MENU** until live view. Leave the camera on the table and wait 30 seconds | Within about 15 seconds the camera focuses, takes one picture (the shutter sound, the picture shows) and returns to live view; the card lamp goes off | No picture: the log says why. Go on. A hang: the text above the table |
| 5 | **MENU** (a menu shows), **MENU** until live view | Each press changes the screen | |
| 6 | **ON/OFF**. Card into the computer, then the two lines below | | No EPM2CMD.LOG on the card: the run did not end (or did not start); the Debug Log says where it stopped |

```sh
scp /Volumes/Untitled/EPM2CMD.LOG /Volumes/Untitled/EPM2LOG.BIN /Volumes/Untitled/DCIM/100OLYMP/* USER@HOST:/path/to/epm2-tools/build/fw-test/card-runner-2/
diskutil eject /Volumes/Untitled
```

Go back: `epm2flash snap-focus-no-stabilizer 8815ec188343e6f8de99e13e2fc810b22c8890eb755d4e7db4389763e9b820c6`.

Reading: `uv run python experiments/2026-12-07-card-runner/scripts/read_run.py build/fw-test/card-runner-2 --test1`,
as section 9.1 (the rows about the refused line no longer apply). New on the camera: a CARDWAIT before each line (the
`cmd_line` after the shutter lines comes after the photo's card write; a `cmd_card` what 5 means the card stayed busy
30 s), and the photo of step 4.

### 10.6 Known defects and doubts (in addition to section 8)

1. The CARDWAIT before the file read ignores a timeout (as before); only the per-line and the log-write waits log it.
2. CARDWAIT reads `isMediaWriting()`; a capture that has not yet started its card write when the next line runs is
   not waited for (U: the camera run shows the order of the photo's write and the next `cmd_line`).
3. Refusal code 9 is unreachable (10.2); its text is kept. Token kind NUM (3) stays in the matcher's numbering only.
4. The lab's checklab and probe need `OM_EMU_MODEL=E101`; without it the boot faults at 0x7E421020 (lab.sh sets it).

## 11. Second review: keys, card-looks, sheet (2026-12-08, label 2026.12.26)

A second review of c06ee49 found two should-fix faults and five nits. The bytes changed, so the build takes the next
free label, **2026.12.26** (2026.12.25 is artbkt-names', on `fix/artbkt-capture-names`). The base is still
`exp/sdk-api` 50b7f8f (its later commit dfa9b48 changes one comment of camshell.py).

| # | Finding | Fix | Shown |
|---|---|---|---|
| 1 | Key lines could walk a live menu to Format, All Erase, Reset or Pixel Mapping during a run (I: the keys reach the GUI as hand presses, section 4) | `RUNNER_NEVER` (allow.py) now holds every key line but the shutter halves and Fn: `app key o/u/d/l/r/m/i`, `ui key okey`, `ui key skey` 4, 5, 6, 7, 8, 137, 4613 and 4617 (movie: a recording keeps the card busy), and their `app evstat` words. These lines are left out of the camera's table (refusal code 2). Fn stays: `app key zd`, `ui key skey 11`, its words (V lab, sdk-api NOTES: the Fn press reached the app's event entry as a hand press) | `test_camera_accepts_the_usb_lines_minus_runner_never`, `test_only_the_shutter_and_fn_keys`; V lab `navkeys`: `REFUSED line 4 'ui key skey 137 0': not in the allow-list`, ran 0 |
| 2 | The sheet's copy failed in zsh with no photo (an unmatched glob), so the logs stayed on the card; the first `rm` failed the same way | `rm -rf .../DCIM/100OLYMP` and `scp -r .../DCIM ...` (11.2) | |
| 3 | CARDWAIT did not test card-looks' busy byte | CARDWAIT waits while card-looks' FLAGS byte 0 is set (0xBECB0FBC, read from card-looks-9's `_symbols`; mkspec asserts that log-menu's T_GUI reads the same word), then for `isMediaWriting()` | V lab `clbusy`: the byte poked to 1 from the row's OK to 10 s into live view: `cmd_start` at 41.6 s instead of 28.7 s (`results/r2-clbusy-log.txt`) |
| 5 | `cmd_start`'s text said 0xFFFFFFFF means no file, but it is not logged then | The text says when it is not logged (`cmd_card` 1 or 6, status 4) | |
| 6 | `read_run.py` refused every line with a NUL; it did not see a stale log | It models the count loop: the line of the last NUL is refused (code 5, comments too); another NUL line is checked as usual. It fails when the header names another build than `data/builds/card-runner.json` | V lab `nul2` (a NUL in a comment, then in line 3: line 3 refused), `nul3` (NUL in line 1, then in a comment: line 1 refused by CHECK) |
| 7 | The camera-log row says the camera accepts the same lines as `epm2mod cam` | A new dated row says it is stricter | camera log |

**The rule (for `docs/dev/camera-shell.md`'s card-runner paragraph, for the owner of exp/sdk-api to add):** "The card
runner accepts the lines that `epm2mod cam` sends, minus its own refusals: no setting value read earlier in the run
(only the values of `settings`), no `file memdump`, and no key but the shutter halves (`ui key skey 256/257`, both
levels, and their `app evstat` words) and Fn (`app key zd`, `ui key skey 11`, `app evstat 200000b` and `201000b`), so that a run cannot walk a menu to
Format, All Erase, Reset or Pixel Mapping, or start a movie."

### 11.1 Space, lab and checks

| Run | Used | Left |
|---|---|---|
| p13-p33 (code, texts, character sets, INFOMAP) | 3,564 B of 3,608 | 44 B |
| r05-r15 (the allow table, 1,558 B, 60 patterns, and three texts) | 1,720 B of 2,078 | 358 B |
| n28-o03 (64 never-send prefixes, reasons, texts) | 1,201 B of 1,258 | 57 B |

All the cards of 10.4 again (`results/r2-*`, `scripts/round2.sh`), plus `navkeys`, `nul2`, `nul3`, `clbusy`: each as
section 10 and the table above say; `test2` fails only on the shutter count (the lab has no capture). CHECK against
the model: 3,796 lines, 0 differ. `scripts/checks.sh` (`results/r2-checks.txt`), both variants: make 0, freespace PASS,
hookcheck 62 transfers, 0 new, boot-test PASS, update-path-test PASS; unit tests OK; `generate --check` 0;
`gen/run.sh --check` 0. Menu crawl `p-nocard-full` against snap-focus: 820 equal, 0 differ outside the Custom Menu's
rows; only J page 2 differs (`results/r2-crawl-report.txt`).

### 11.2 Camera test sheet (card-runner 2026.12.26)

Build `card-runner-no-stabilizer`, sha256 `65718bac2808f089098d00a7443c425331f989ac453c26ad9aa0f0b5728a1359`
(standard: `f5cc6d5e7ee4d0e909e52609c7adb2959fdcfee2c1b2d94cab16682f694b67b7`). The test file is section 10.5's (reads,
ISO set and back to Auto, the shutter lines). A card, a lens, a lit object with detail (a book spine, a plant) about
1 m away, the camera resting on a table aimed at it. About five minutes. Keys: ▲ ▼ ◀ ▶ are the arrow pad, OK its
center button.

Before the flash: if the camera's ISO is set to **LOW** (the pinned build iso-low-4 has it), set ISO to **Auto**
first. This build is based on snap-focus, which has no LOW; what it does with a stored LOW is unknown.

Card in the computer (the first line puts the test file on the card and removes the old logs and the photo folder):

```sh
scp USER@HOST:/path/to/epm2-tools/build/fw-test/card-runner-3/EPM2CMD.TXT /Volumes/Untitled/ && rm -rf /Volumes/Untitled/EPM2CMD.LOG /Volumes/Untitled/EPM2LOG.BIN /Volumes/Untitled/DCIM/100OLYMP
epm2flash card-runner-no-stabilizer 65718bac2808f089098d00a7443c425331f989ac453c26ad9aa0f0b5728a1359
```

**If the camera hangs** (the card lamp stays on for more than 30 seconds, or ON/OFF does nothing): take the battery
out and put it back, copy the card (step 6), then flash the pinned build:
`epm2flash iso-low-4-no-stabilizer 979437983b7359d4d8c5698c1405f98b4c6b6b7cfa2b851c202cfbacd37feb40`. Stop there.

| # | Do | Expected | Another result means |
|---|---|---|---|
| 1 | **MENU**, ▶, **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Debug Log**, ▶, ▼ to **On**, **OK**. **MENU** until live view. **MENU**, ▶, **OK**, ▼ to the wrench tab (**Setup Menu**), ▶, ▼ to **Firmware**, **OK** | Debug Log shows **On**. Firmware reads **Body : 1.6  EPM2Mod 2026.12.26**. **MENU** until live view | Another date: the flash did not take. Stop |
| 2 | **MENU**, ◀ or ▶ until the text reads **Sets the Aperture and Shutter Speed Automatically**, **OK** | Live view shows **P** | |
| 3 | **MENU**, ▶, **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Run EPM2CMD.TXT** (the row after Debug Log), ▶, ▼ to **On**, **OK** | The row reads **Off** again | It stays On: the row does not work. Go on to step 6 |
| 4 | **MENU** until live view. Leave the camera on the table and wait 30 seconds | Within about 15 seconds the camera focuses, takes one picture (the shutter sound, the picture shows) and returns to live view; the card lamp goes off | No picture: the log says why. Go on. A hang: the text above the table |
| 5 | **MENU** (a menu shows), **MENU** until live view | Each press changes the screen | |
| 6 | **ON/OFF**. Card into the computer, then the two lines below | | No EPM2CMD.LOG on the card: the run did not end (or did not start); the Debug Log says where it stopped |

```sh
scp -r /Volumes/Untitled/DCIM /Volumes/Untitled/EPM2CMD.LOG /Volumes/Untitled/EPM2LOG.BIN USER@HOST:/path/to/epm2-tools/build/fw-test/card-runner-3/
diskutil eject /Volumes/Untitled
```

Go back: `epm2flash iso-low-4-no-stabilizer 979437983b7359d4d8c5698c1405f98b4c6b6b7cfa2b851c202cfbacd37feb40`.

Reading: `uv run python experiments/2026-12-07-card-runner/scripts/read_run.py build/fw-test/card-runner-3 --test1`
(section 9.1; it now also fails on a log of another build). The photo is in `build/fw-test/card-runner-3/DCIM/`.

## 12. Third review (2026-12-08): documents and tests only

No firmware byte changed (2026.12.26 may be on the camera). Section 11.2 now goes back to the pinned build iso-low-4,
asks for ISO Auto before the flash when the camera is at LOW, and gives ◀ ▶ for the mode screen (V lab: from P, ▶
changes the text and ◀ brings back "Sets the Aperture and Shutter Speed Automatically", `build/emu/out/modescreen/`).
The equality test's corpus now has every key of `keys` at both levels, by `ui key skey` and by `app evstat`.
`gen/README.md` names the current dictionary. The superseded row of custom-menu-rows-6 says that -7 is a test-only
variant and -6 stays pinned.

**EPM2CMD.LOG is the authority on how far a run got.** Debug Log records can be lost (snap-focus lost 972 film_stage
events in ART live view), so a `cmd_line` without its `cmd_done` is not by itself proof that the line hung: compare
with EPM2CMD.LOG (a line with its answer there ran).

Open for the next build (which is also to be rebased onto the pinned iso-low-4):

1. RUNNER clears ARMED before it sets RUN: a second arm in that window (R_GUI sees neither set) starts a second run.
   Fix: set RUN first, then clear ARMED.
2. `tools/freespace.py check --build data/builds/snap-focus.json` fails on this branch: card-runner.json's row picker
   (0x7EBF2278-0x7EBF22F8, after the moved child list) lies in custom-menu-rows-6's item table area, and the superseded
   ledger covers -7 but not card-runner.json. Pinned builds need that check to pass before this branch merges
   anywhere.
