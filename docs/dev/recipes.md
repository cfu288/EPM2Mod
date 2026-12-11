# Developer recipes

Each recipe does one task on the camera with today's tools. Its name is the name of the function that will wrap it
later. A recipe starts with its goal and the lines to run. A table under them gives what success looks like and the
limits. Its proof names a camera run where the recipe worked.

Two routes reach the camera.

- **Cable:** `epm2mod camera run` sends shell lines over USB ([camera-shell.md](camera-shell.md)). It reads and writes
  settings and reads memory. Over USB the camera takes no keys and takes no pictures.
- **Script:** a camera script runs from the card with no hands on the camera ([camera-scripts.md](camera-scripts.md)).
  It presses keys and writes settings. It takes pictures too. The build on the camera must hold the card runner, as
  `myset-panel-14` does.

| Recipe | Route | Proof |
|---|---|---|
| [`read_shutter_count`](#read_shutter_count) | cable | camera |
| [`read_setting`](#read_setting) | cable, script | camera |
| [`set_setting`](#set_setting) | cable, script | camera |
| [`set_shutter_speed`](#set_shutter_speed) | script | camera |
| [`save_settings`](#save_settings) | cable | camera |
| [`restore_settings`](#restore_settings) | cable | camera |
| [`enable_debug_log`](#enable_debug_log) | cable | camera |
| [`read_debug_log`](#read_debug_log) | computer | camera |
| [`press_key`](#press_key) | script | camera |
| [`move_cursor`](#move_cursor) | script | camera, except LEFT: not run |
| [`open_menu`](#open_menu) | script | camera |
| [`take_picture`](#take_picture) | script | camera |
| [`dump_screen`](#dump_screen) | script | camera |
| [`save_myset`](#save_myset) | script | camera |
| [`reset_myset`](#reset_myset) | script | emulator |
| [`toggle_myset_button`](#toggle_myset_button) | script | camera |
| [`load_looks`](#load_looks) | script | camera |
| [`run_script`](#run_script) | cable and script | camera |

The release test of `myset-panel-14` ([record](../release-tests/myset-panel-14.md)) ran most of them. These cable
recipes are in [camera-shell.md](camera-shell.md#recipes) and are not repeated here.

| Recipe | Section |
|---|---|
| `read_build_label` | [Check that a flash took](camera-shell.md#check-that-a-flash-took) |
| `read_lens` | [Read the lens identity](camera-shell.md#read-the-lens-identity) |
| `dump_memory` | [Dump a memory range](camera-shell.md#dump-a-memory-range) |
| `wait_card_idle` | [Check that the card is not busy](camera-shell.md#check-that-the-card-is-not-busy) |

## Before a cable recipe

1. Run `uv sync --extra usb` once in the checkout.
2. Connect the camera and choose **Storage** on its USB screen.
3. Eject the card's disk on the computer. Otherwise OpenSession answers 0xA000 and the run stops.
4. Write the lines into a file and run `uv run epm2mod camera run /path/to/script.txt`. The transcript goes to
   `/path/to/script.log`. To see the lines without sending them, add `--dry-run`.

On macOS the command needs root, as [Set up](camera-shell.md#set-up) shows. Exit status 0 means every step passed. The
other exit statuses are in [The script format](camera-shell.md#the-script-format).

## Cable recipes

### read_shutter_count

Read the number of pictures the camera has taken.

```text
send sdk api l06
save shots RELEASE +0x([0-9A-F]+)
```

| | |
|---|---|
| Success | The transcript has `save shots = 000034B1`. The count is in hex: 0x34B1 is 13,489 |
| Limits | Read it before and after a test. In the release tests it rose by one for each picture (SHUT) |
| Proof | Camera: every release run since `myset-panel-6`. The arm and after scripts read it |

### read_setting

Read one setting by its id.

Over the cable:

```text
send app Get_CameraInfo 6
expect value:0\b
```

In a script:

```text
  get 6 as START
  expect get 6 == 0 [C1]
```

| | |
|---|---|
| Success | The cable answer is `value:0`, which is ISO Auto. `epm2mod script read` prints the value of each `get` |
| Limits | Any of the 736 ids answers. Only the ids under `settings` in [data/cam/allow.json](../../data/cam/allow.json) have a name. `Get_CameraInfo` reads the current value and `Get_CameraUserInfo` the stored value. To find the id of another setting, compare two `app tool getmodeinfo` answers around one menu change in the emulator |
| Proof | Camera: camera-1 on 2026-12-07, and every release run |

### set_setting

Write one setting as a menu change does.

Over the cable the script writes both values and reads back the stored value:

```text
send app Set_CameraUserInfo 447 1
send app Set_CameraInfo 447 1
send app Get_CameraUserInfo 447
expect value:1\b
```

In a script:

```text
  set 447 1
  expect get 447 == 1 [C1]
```

| | |
|---|---|
| Success | Each line answers `value:1` and the run ends with exit status 0 |
| Limits | Only a value that `allow.json` lists for that id is sent. Over the cable a value read earlier from this camera is sent too. Any other value is refused before anything is sent (exit status 7). `Set_CameraInfo` alone is lost at the next mode change. A script cannot write a value it read, because `set` takes numbers only |
| Proof | Camera. The arm scripts write USB Mode (82) and the stored arm (448) this way in every release run. The release scripts write 34 settings with `set` |

To give the camera its USB menu back after a test run (the screen stays black on USB plug while USB Mode is Storage), set USB Mode to Auto:

```text
send app Set_CameraUserInfo 82 255
send app Set_CameraInfo 82 255
send app Get_CameraUserInfo 82
expect value:255\b
```

Proof: camera, 2026-12-11. The arm script for a test run sets 82 to 0 (Storage) so the run starts without pressing anything on the camera.

Before running a session of several cable tests, set USB Mode to Storage so the camera connects as a disk each time it is plugged in, without showing its USB menu. Set it back to Auto when the session ends.

```text
send app Set_CameraUserInfo 82 0
send app Set_CameraInfo 82 0
send app Get_CameraUserInfo 82
expect value:0\b
```

Proof: camera, 2026-12-11.

### set_shutter_speed

Set the shutter speed in mode M. This is a script step.

```text
  key MENU
  wait 2
  key DOWN DOWN OK
  wait 2
  expect get 43 == 6 [PRE]
  set 4 2048
  expect get 4 == 2048 [SPEED]
```

Setting 43 is the shooting mode and 6 is M. Setting 4 counts 256 per stop.

| Setting 4 | 512 | 768 | 1024 | 1280 | 1536 | 1792 | 2048 | 2304 | 2560 | 2816 | 3072 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Shutter speed | 1/4 s | 1/8 s | 1/15 s | 1/30 s | 1/60 s | 1/125 s | 1/250 s | 1/500 s | 1/1000 s | 1/2000 s | 1/4000 s |

| | |
|---|---|
| Success | `expect get 4` passes and the next picture is taken at that speed |
| Limits | Only whole stops from 1/4 s to 1/4000 s are allowed. The keys above reach M from A only, so start the run in A. The `expect` on setting 43 stops a wrong start. Over the cable `Set_CameraInfo 4` is allowed but never ran on a camera. Take the next picture with a half press before the full press. A full press alone took its frame at the speed set before |
| Proof | Camera: the M series of `iso-low-5a` on 2026-12-09 ([camera log](../camera-log/2026-12-09-iso-low-5a.md)) |

### save_settings

Keep the camera's settings before a test. Compare them later or write them back.

To compare, take a snapshot of all 736 ids before and after the test:

```sh
uv run epm2mod camera snapshot /path/to/before.json
uv run epm2mod camera snapshot /path/to/after.json
uv run epm2mod camera diff /path/to/before.json /path/to/after.json
```

To write them back later, save each value with a name:

```text
send app Get_CameraUserInfo 6
save u6 value:(-?\d+)
send app Get_CameraInfo 6
save c6 value:(-?\d+)
```

Run `uv run python tools/release-test/mkflow.py` for the settings that a release test changes. It writes the save
script `tools/release-test/host/before-flow.txt` and the restore script `host/restore.txt`.

| | |
|---|---|
| Success | The snapshot is written with exit status 0. `camera diff` prints one line per changed value and exits with 1 when the snapshots differ. Each `save` prints a line such as `save u6 = 0` |
| Limits | A snapshot whose table comes back without its last row `@E` is not written (exit status 6). Run it again. `save` keeps its values in `~/.local/state/epm2mod/camera-saved`, and a later save of the same name replaces them. To keep two sets apart, give each run `--state FILE` |
| Proof | Camera. The snapshot ran on 2026-12-07. `before-flow.txt` ran before the release flows of `myset-panel-13` and `myset-panel-14` |

### restore_settings

Write back the settings that `save_settings` kept. This is also the way to reset the camera after a test: the tools never send Olympus's settings reset.

`recall NAME` reads the value that a `save` of an earlier run kept. `{NAME}` puts it into a line
([The script format](camera-shell.md#the-script-format)).

```text
recall u6
recall c6
send app Set_CameraUserInfo 6 {u6}
send app Set_CameraInfo 6 {c6}
send app Get_CameraUserInfo 6
expect value:{u6}\b
```

After a release flow, run `tools/release-test/host/restore.txt`. Then
`uv run --with pillow --with numpy python tools/release-test/release_check.py --flow FOLDER --run 1` compares the
settings tables of the two transcripts in FOLDER (FLOW).

| | |
|---|---|
| Success | Every `expect` passes and the exit status is 0 |
| Limits | Only the ids under `settings` in `allow.json` can be written. Run the restore in a connection of its own, not in the one that ran `save_settings`. On 2026-12-11 a restore sent straight after the save's reads in the same connection stopped with exit status 6: the SCSI status of command 0xC0 carried a stale tag. Then pull the cable, switch the camera off and on and run the restore again |
| Proof | Camera: FLOW passed after `restore.txt` on `myset-panel-13` and `myset-panel-14` |

### enable_debug_log

Switch the Debug Log On without the menu.

```sh
uv run epm2mod camera run tools/release-test/host/debug-log-on.txt
```

The file writes setting 447 to 1 as `set_setting` does. Then pull the cable and switch the camera off and on.

| | |
|---|---|
| Success | The transcript ends with `expect /value:1\b/: ok` and `exit 0`. After the next start the camera writes `EPM2LOG.BIN` to the card |
| Limits | Once the camera has been in USB mode, the log stays off the card until the camera is switched off and on. The taps after the `myset-panel-13` run were lost this way. The card runner switches the Debug Log On by itself. The menu path is in [Debug Log](../user/debug-log.md) |
| Proof | Camera: the USB probe of `myset-panel-11` ([record](../release-tests/myset-panel-11.md), criterion USB) |

## Computer recipes

### read_debug_log

Decode the Debug Log that the camera wrote. Copy `EPM2LOG.BIN` from the card's root and run:

```sh
uv run epm2mod log decode /path/to/EPM2LOG.BIN
uv run epm2mod log decode /path/to/EPM2LOG.BIN --json > /path/to/log.json
```

| | |
|---|---|
| Success | The first line counts the records and sessions, as in `2978 records, 2 sessions, build id ...`. The last line counts each event |
| Limits | `gaps` counts lost records. A half press writes no `iso_exposure` record: the log writes one only after a start, a picture or an ISO change. Read the exposure of a picture from its `iso_frame` record. The fields are in [logging.md](../reference/logging.md) |
| Proof | Camera: every release run ([commands-log.md](commands-log.md)) |

## Script recipes

A script recipe is a step in a `.src` file. [run_script](#run_script) puts the file on the camera. The terms come from
[Source statements](camera-scripts.md#source-statements).

- `[C1]` at the end of an `expect` names the criterion it proves. The `criteria` line at the top lists them.
- `camera` after it marks an expectation that the emulator check cannot meet.
- `pace SECONDS` at the top sets the wait after each `key`.
- `get ID as NAME` keeps the value under NAME for a later `expect`.

### press_key

Press a button.

```text
  key OK
  key MENU
  key INFO
  shell ui key skey 11 0
  shell ui key skey 11 1
```

`key` presses and releases each key it names. Then it waits the `pace` time. The names are
`OK UP DOWN LEFT RIGHT MENU INFO FN`.
The two `shell` lines press and release **Fn**. The shutter button is in [take_picture](#take_picture).

The emulator stops at the playback button. So a step that presses it starts with `camera-only`:

```text
step "Playback"
  camera-only "playback: the playback key faults the emulator"
  shell ui key skey 135 0
  wait 0.3
  shell ui key skey 135 1
  wait 3
```

| | |
|---|---|
| Success | `script read` prints the GUI state at each operation. Live view is `expect state == 0x5100` |
| Limits | Use `pace 0.6` for menu walks. A key pressed by hand during a run goes into the run too |
| Proof | Camera: MENU, OK, UP, DOWN, RIGHT and INFO in the release scripts. **Fn** in `release-2` and playback in `release-3` |

### move_cursor

Move the menu cursor.

```text
  key DOWN DOWN RIGHT
  expect cursor == 0x0309 [C1]
```

The cursor value is the tab × 256 + the row.

| | |
|---|---|
| Success | The `expect cursor` line passes. The emulator check shows the screen after each key in `shots/op-NNN-OFFSET.png` |
| Limits | The value holds the tab and the row of the tab's page only. A row inside a deeper page is not in it. A menu page can open on the row where an earlier walk left it, so start each walk from live view |
| Proof | Camera: UP, DOWN and RIGHT in the release scripts. LEFT never ran in a camera script |

### open_menu

Open a menu page from live view.

```text
  key MENU OK
  wait 1.5
  expect state == 0x5100 [PRE]
  key MENU
  wait 3
  expect state == 0x5701 [C1]
  key RIGHT OK
```

The first two keys leave a Myset if one is on and come back to live view. Then **MENU** opens the mode screen. ▶ and
**OK** open Shooting Menu 1. From there ▼ moves to the next tab and ▶ enters it.

| | |
|---|---|
| Success | `expect state == 0x5701` passes on the mode screen. A menu page has the same state |
| Limits | Custom Menu shows only when **Menu Display** in the Setup Menu has it On. To find a route, look at its screens in the emulator check ([Find a route through the menus](camera-scripts.md#find-a-route-through-the-menus)) |
| Proof | Camera: `release-1` to `release-3` on `myset-panel-14` and `myset-panel-10` |

### take_picture

Take one picture.

```text
  set 10 1
  down HALF
  wait 1
  down FULL
  wait 1
  up FULL
  up HALF
  wait 4
  expect event iso_frame count >= 1 [SHOT] camera
```

Setting 10 is Image quality. 1 is LN and 4 is RAW.

| | |
|---|---|
| Success | `script read` prints PASS for SHOT, and the card has one new picture |
| Limits | A run starts from whatever the camera holds. So set Image quality and every other setting the picture needs in the script. A `get` or `set` does not wait for the card. So the `wait` after the press must cover the camera's work: 4 s or more for a JPEG, 8 s for a RAW and 30 s for five ART BKT frames. The emulator takes no picture, so mark each expectation on the picture `camera` |
| Proof | Camera: the pictures of SHUT in every release run |

### dump_screen

Copy the screen to the card and make a PNG of it.

```text
  shell file cd /
  expect ret == 0
  shell file memdump EPM2S1A.BIN be1f4200 2150400
  expect ret == 0 [GRB]
  shell file memdump EPM2S1B.BIN 605afaf4 1184
  expect ret == 0 [GRB]
```

Then run this on the computer:

```sh
uv run python tools/grab2png.py /path/to/EPM2S1A.BIN /path/to/EPM2S1B.BIN /path/to/out
```

Part A holds the menu planes and part B their palettes. See [Copy the screen to the card](camera-scripts.md#copy-the-screen-to-the-card) for the
picture behind a menu.

| | |
|---|---|
| Success | Both `expect ret` lines pass. The files have 2,150,400 B and 1,184 B |
| Limits | A script writes each file once per run. The digit in the name numbers the copy (a stop), from 1 to 9. `epm2mod camera` refuses these lines over the cable. Live view was never copied on a camera. The files hold Olympus's pictures: keep them in `build/` and out of git |
| Proof | Camera: criteria GRB, HLP and STK of the `myset-panel-14` release test |

### save_myset

Save the current camera settings into Myset1 through Myset4.

```text
  key MENU RIGHT OK RIGHT DOWN OK DOWN RIGHT OK MENU MENU
  expect event myset_save saved.myset == 53 [C2]
```

Add one `DOWN` before the second `RIGHT` for each next Myset (1 `DOWN` for Myset1 through 4 for Myset4). Expected `saved.myset` values are `53` to `56` for Myset1 to Myset4.

| | |
|---|---|
| Success | `myset_save` records `53` (Myset1) through `56` (Myset4) |
| Limits | Requires `changes Reset/Myset, MysetN (Set, Reset); Myset banks` in the script header. Start from live view with **Mysets for iAUTO** Off if you also switch shooting modes through the top menu |
| Proof | Camera: criteria C2 and ROWS of the `myset-panel-14` release test |

### reset_myset

Clear a saved Myset bank back to unsaved.

```text
  key MENU RIGHT OK RIGHT DOWN OK DOWN RIGHT DOWN OK MENU MENU
```

Add one `DOWN` before the second `RIGHT` for each next Myset (1 `DOWN` for Myset1 through 4 for Myset4). The final `DOWN OK` selects **Reset** instead of **Set**.

| | |
|---|---|
| Success | The Myset bank clears and no longer appears in **Mysets for iAUTO** |
| Limits | Requires `changes Reset/Myset, MysetN (Set, Reset); Myset banks` in the script header. Start from live view |
| Proof | Emulator: `experiments/2026-12-11-release-stress-test/stress-1.src` (not yet camera-tested) |

### toggle_myset_button

Press **Fn** (`11`) or **◉ Rec** (`4617`) in a script to enter or exit a Myset.

```text
  shell ui key skey 11 0
  wait 0.3
  shell ui key skey 11 1
  wait 1.5
  expect event myset_press press.myset == 1 press.outcome == on [FN]
```

Use `4617` instead of `11` for the **◉ Rec** button. Bind the button first through **Custom Menu → B. Button/Dial → Button Function**.

| | |
|---|---|
| Success | `myset_press` records `outcome == on` on entry and `outcome == off` on exit |
| Limits | Does nothing if the assigned Myset is unsaved, in movie mode, or while another Myset is active |
| Proof | Camera: criteria FN, REC, BTN and MOV of the `myset-panel-14` release test |

### load_looks

Trigger **Load Looks** in a camera script to load `EPM2LOOK.BIN` from the card root.

```text
  set 449 0 current
  key MENU MENU
  wait 8
  expect get 449 == 1 [LOOK]
```

| | |
|---|---|
| Success | Setting `449` returns to `1` (`Loaded`) after `EPM2LOOK.BIN` loads |
| Limits | Missing or invalid `EPM2LOOK.BIN` error paths have not been camera-tested yet (unmeasured on camera). Stage with `--looks FILE` to test loading a look pack in the emulator |
| Proof | Camera: criteria B50 and LOOK of the `myset-panel-14` release test |

## Cable and script

### run_script

Run a camera script on the camera with no hands on its keys. Then read its verdicts.

1. Check it in the emulator. Give the build on the camera. Leave out `--disable-ibis` for the standard image.

   ```sh
   uv run epm2mod script check /path/to/test.src --build myset-panel-14 --disable-ibis
   ```

2. Stage it. The command prints the size and the sha256 of `EPM2CMD.BIN`.

   ```sh
   uv run epm2mod script stage /path/to/test.src /path/to/stage --build myset-panel-14 --disable-ibis
   ```

3. Copy `EPM2CMD.BIN` to the card's root and delete an old `EPM2LOG.BIN` there. Eject the card's disk.
4. Copy [tools/release-test/host/arm-1.txt](../../tools/release-test/host/arm-1.txt) to `/path/to/arm.txt`. In the
   line `expect  2047 ...`, put the staged size. Change the lines `expect 0010` and `expect 0020` for another build.
   They hold the date of the build's label as hex bytes. Each byte is followed by `00`.
5. Arm the run with `uv run epm2mod camera run /path/to/arm.txt`. The script also checks the shooting mode. Setting 43
   must read 3 to 6 (P to M).
6. Pull the cable. The camera switches off. Press **ON/OFF**. The run starts about 3 s after live view shows.
7. Wait until the camera focuses three times in a row. That is the end of the run.
8. Connect the camera in **Storage** and run `uv run epm2mod camera run tools/release-test/host/after.txt`. Then copy
   `EPM2LOG.BIN` from the card.
9. Read the verdicts.

   ```sh
   uv run epm2mod script read /path/to/EPM2LOG.BIN /path/to/test.src --build myset-panel-14 --disable-ibis
   ```

| | |
|---|---|
| Success | `script check` and `script stage` print PASS. The arm script ends with `exit 0`. `script read` prints `the run ended with status 0` and PASS for each criterion, and exits with 0 |
| Limits | The stored arm needs `myset-panel-6` or a later build. On an older build, arm with the menu row ([Run it on the camera](camera-scripts.md#5-run-it-on-the-camera)). A script is staged for one build and one variant: the other variant's camera ends the run with status 9. A script sets its own start: Image quality, menu help, drive and every other setting its steps need. The emulator check leaves the expectations marked `camera` to the camera. `EPM2CMD.BIN` holds at most 2,048 B |
| Proof | Camera: run 1 of the `myset-panel-14` release test ([record](../release-tests/myset-panel-14.md)) |
