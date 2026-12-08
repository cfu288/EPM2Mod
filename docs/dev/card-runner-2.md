# The card runner, version 2: what changed

The card runner is a developer test tool. A Custom Menu J row runs a test script from the SD card on the camera, and
the Debug Log file (EPM2LOG.BIN) is the run's result. Version 2 is the build `runner-2`. The design is in the script
format review (`experiments/2026-12-08-script-format-review/REVIEW.md`); the measurements are in
`experiments/2026-12-08-runner-2/NOTES.md`. This page says what a developer does differently from version 1 (the
build `combined-2`). When `docs/dev/camera-scripts.md` is on the same branch, merge this page into it.

## What changed

| | Version 1 (`combined-2`) | Version 2 (`runner-2`) |
|---|---|---|
| File on the card | `EPM2CMD.TXT`, shell lines as text | `EPM2CMD.BIN`, compiled by `gen/card-runner/script.py stage` |
| Who validates | the camera, with a copy of the allow-list | the computer (`epm2mod cam`'s guard, an emulator run); the camera checks a stamp and a short deny-list |
| A key press | two shell lines and a wait | one byte |
| A setting | two shell lines | `set ID VALUE`, a direct call of the setter |
| Result | `EPM2CMD.LOG` (text) and Debug Log records | Debug Log records only: one per step, flushed to the card during the run |
| Expectations | emulator screen hashes in a side file | `expect` lines in the source, each with the acceptance criteria it proves |
| End of a run | none | the camera half-presses the shutter button three times (autofocus) |
| Debug Log | set to On by hand before the run | the runner sets it to On |

## Write a test

A test is a source file. `gen/card-runner/source.py` gives the full form.

```text
test     smoke
build    runner-2
criteria KEY SET
changes  settings
pace     0.6

step "A key opens the mode screen"
  key MENU
  expect state == 0x5701 [KEY]
  key MENU

step "A set is read back"
  set 111 100
  expect get 111 == 100 [SET]
```

- Give each acceptance criterion an id in the `criteria` line. The compile fails when a criterion has no `expect`.
- An `expect` reads a setting (`get`), the GUI state, a shell line's answer, or Debug Log events of its step.
- When a value depends on the camera's state at the start (the shooting mode), read it with `get ID as NAME` and
  write NAME in place of the number in a later `expect`. A test must not need a hand step before the run.
- When the emulator cannot meet an expectation (a picture), put the word `camera` after its ids.
- A `set` takes only a value that `data/cam/allow.json` lists for that setting. A wrong stored value can stop the
  camera at start-up (NOTES section 2), so add a value there only with its evidence from the emulator.
- Name each destructive screen that the test must reach in the `changes` line (`gen/card-runner/destructive.json`).

## Check, stage, read

```sh
uv run epm2mod make runner-2 --disable-ibis
uv run python gen/card-runner/script.py --disable-ibis check /path/to/test.src --looks /path/to/EPM2LOOK.BIN
uv run python gen/card-runner/script.py --disable-ibis stage /path/to/test.src /path/to/card --looks /path/to/EPM2LOOK.BIN
uv run python gen/card-runner/script.py --disable-ibis read /path/to/EPM2LOG.BIN /path/to/test.src --lab /path/to/lab.json
```

- When the camera has the Disable IBIS variant, give `--disable-ibis` to every command. Shooting Menu 2 has one row
  less on that variant, so a walk through it differs, and the stamp differs with it: the camera runs only a script
  that was checked on its own variant.
- `check` runs the script three times in the emulator (mode P, another menu history, mode M) and judges every
  `expect`. It takes about one minute for a test of
  290 operations. A repeated check of the same image and script reads its result from `build/emu/check-cache/`.
- `stage` is the only command that writes a stamped file. Copy the files of the card folder to the card's root.
- `read` prints the transcript and one verdict per criterion: PASS, FAIL or NO RECORD. When a run was cut short, it
  names the last operation that has a record.

To run the commands on a faster computer, sync the worktree there and run them in the copy
(`EPM2_REMOTE=USER@HOST tools/remote-run.sh COMMAND...`, on the branch `chore/remote-run`).

## Run it on the camera

1. Flash the build. Put `EPM2CMD.BIN` (and `EPM2LOOK.BIN`) in the card's root.
2. **MENU** → Custom Menu → **J. Utility** → **Run EPM2CMD.BIN** (on `armed-2`: **Run Custom Script**) → **On** →
   **OK**, then **MENU** until live view.
3. Put the camera down. The run ends with three half presses of the shutter button.
4. Read `EPM2LOG.BIN` from the card with `script.py read`.

## Start a run with no key (builds `armed-1` and `armed-2`)

`armed-1` is `runner-2` with one more way to start a run, for a test rig that cannot press menu keys. The design and
the lab runs are in `experiments/2026-12-08-armed-start/NOTES.md`. It passed its camera test on 2026-12-08.
`armed-2` is `armed-1` with the row named **Run Custom Script** (its help text names `EPM2CMD.BIN`), and the row shows
**On** while the arm is stored. `armed-2` is not camera-tested. The steps below are for `armed-2`.

1. Flash `armed-2`. Put `EPM2CMD.BIN`, staged with `--build armed-2`, in the card's root. A script staged for
   another build does not run: the stamp holds the build's name and label.
2. Connect the camera in USB mode Storage and run `uv run epm2mod cam run experiments/2026-12-08-armed-start/scripts/arm.txt`.
   It writes the value 2 to setting 448, the stored arm.
3. Pull the cable. The camera switches off. Press **ON/OFF**.
4. The run starts about 3 seconds after live view shows. The camera sets the arm back before the first step, so the
   next start runs nothing.

The Debug Log has `cmd_arm` with what 4 and `cmd_armrun` before the run's `cmd_start`. A script that writes setting
448 does not pass `script.py check`.

## Status numbers

The end record carries a status. `script.py read` prints its text.

| Status | Meaning |
|---|---|
| 0 | every operation ran |
| 2 | a shell line is on the camera's deny-list; nothing ran |
| 3 | no `EPM2CMD.BIN` in the card's root |
| 4 | the file is longer than 2,048 B |
| 5 | live view did not show within 120 s |
| 6 | the console capture is in use or has no memory |
| 7 | the file does not read, or is shorter than its header |
| 8 | not a script of this format, or an operation is malformed |
| 9 | the stamp is not this build's stamp of the file; stage the script again |

## For whoever merges this branch

- A build description that lists a spec named `card-runner...` must carry `"developer_tool": true`
  (`cli/src/epm2mod/builds.py`). A pinned description of `combined-2` under another name needs the key too.
- `data/specs/card-runner.json` and `gen/card-runner/destructive.json` changed meaning: the generator now writes
  `card-runner-2.json`, and `destructive.json` holds the screens of the build named in its `build` key.
- `gen/card-runner/allow.py` is gone. `data/cam/allow.json` is the only allow-list; it gained setting values for the
  Myset test.
- `tools/space-ledger/superseded.tsv` has one new row (card-runner → card-runner-2).
