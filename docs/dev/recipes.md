# Developer recipes

Each recipe does one task on the camera, such as reading the shutter count, changing a setting, opening a menu, or taking a photo. Use this page when you know the task and need the exact lines to copy. Each recipe explains how to verify it worked, its limits, and where it was tested.

Most recipes start with the shortest route: a method of the [`Camera` class](camera-automation.md#use-python) in Python, or an [`epm2mod camera` command](commands-camera.md). Shell lines and script steps follow for when you need them. Shell lines run from your computer with [`epm2mod camera run`](commands-camera.md#camera-run). Script steps go in a [camera script](camera-scripts.md), which runs with the cable out. To choose between them, see the [Camera automation overview](camera-automation.md#choose-a-tool).

## Recipe index

In the Route column, `Python` is a `Camera` method, `command` is an `epm2mod camera` command, `cable` is shell lines for `camera run`, and `script` is steps of a camera script. `computer` needs no camera. The Proof column says where the shell lines or script steps worked. It covers a `Python` method or a `command` only where the recipe names it in its Proof row.

| Recipe | Route | Proof |
|---|---|---|
| [`read_shutter_count`](#read_shutter_count) | Python, cable | camera |
| [`read_setting`](#read_setting) | Python, command, cable, script | camera |
| [`set_setting`](#set_setting) | Python, command, cable, script | camera |
| [`set_shutter_speed`](#set_shutter_speed) | Python, script | camera |
| [`save_settings`](#save_settings) | Python, command, cable | camera |
| [`restore_settings`](#restore_settings) | Python, command, cable | camera |
| [`enable_debug_log`](#enable_debug_log) | Python, command, cable | camera |
| [`read_build_label`](#read_build_label) | Python, command, cable | camera |
| [`read_lens`](#read_lens) | Python, command, cable | camera |
| [`read_memory_pools`](#read_memory_pools) | Python, cable | emulator |
| [`dump_memory`](#dump_memory) | Python, cable | camera |
| [`wait_card_idle`](#wait_card_idle) | Python, cable | camera |
| [`read_debug_log`](#read_debug_log) | Python, command, computer | camera |
| [`press_key`](#press_key) | Python, script | camera |
| [`move_cursor`](#move_cursor) | Python, script | camera |
| [`open_menu`](#open_menu) | Python, script | camera |
| [`take_picture`](#take_picture) | Python, script | camera |
| [`dump_screen`](#dump_screen) | Python, command, script | camera |
| [`run_script`](#run_script) | cable and script | camera |

Most of these recipes ran during the release test of `myset-panel-14` ([record](../release-tests/myset-panel-14.md)).

## Before a cable recipe

Follow these steps to prepare the camera and run any cable recipe over USB.

1. Set up the cable once, as [Set up](camera-automation.md#set-up) shows.
2. Connect the camera in USB mode MTP.
3. For shell lines, write the lines into a file and run `uv run epm2mod camera run /path/to/script.txt`. The transcript goes to `/path/to/script.log`. Add `--dry-run` to preview the lines without sending them.

Exit status 0 means every step passed. Other exit statuses are listed in [Script format](commands-camera.md#script-format).

The Python lines on this page go inside this block, where `camera` is the open camera and `paths` is your clone:

```python
from pathlib import Path

from epm2mod.camera import Camera
from epm2mod.paths import RepoPaths

paths = RepoPaths(Path("/path/to/epm2-tools"))
with Camera.connect(paths) as camera:
    print(camera.get(6).current)
```

Save the file and run it with `uv run python /path/to/recipe.py` from the repository root.

## Cable recipes

These recipes run from your computer over a USB cable. Use them to inspect camera state, toggle settings, or back up and restore values. `camera run` sends only the commands and setting values listed in `allow.json` (`data/cam/allow.json`).

### read_shutter_count

Use this recipe to read the total number of pictures the camera has taken.

In Python, `shutter_count()` returns the number:

```python
print(camera.shutter_count())
```

With `camera run`, which also shows the other counters:

```text
send sdk api l06
save shots RELEASE +0x([0-9A-F]+)
```

| | |
|---|---|
| Success | The transcript has `save shots = 000034B1`. The count is in hex: 0x34B1 is 13,489 |
| Limits | Read it before and after a test. In the release tests it rose by one for each picture (SHUT). The other counters are `STROBE`, `CLEANING`, `USF`, `LIVEVIEW`, `LIFE_TEST`, and `BLUR` (meanings inferred) |
| Proof | Camera: every release run since `myset-panel-6` |

### read_setting

Use this recipe to read one setting by its info id.

From the command line:

```sh
uv run epm2mod camera get 6
```

In Python, `get` returns the setting with its `name`, its `current` value, and its `stored` value, the one that a mode change brings back:

```python
iso = camera.get(6)
print(iso.name, iso.current, iso.stored)
```

With `camera run`:

```text
send app Get_CameraInfo 6
expect value:0\b
```

In a script, where `[C1]` is the name of the check so the result can be reported as PASS or FAIL:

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

Use this recipe to write one setting the same way a menu change does.

From the command line, `camera set` writes the setting, reads it back, and prints the old value. Add `--dry-run` to preview the change:

```sh
uv run epm2mod camera set 447 1
```

In Python, `set` takes one or more settings and returns each one before and after the change:

```python
for before, after in camera.set({447: 1}):
    print(before.name, before.current, after.current)
```

With `camera run`, the lines write both the stored and current values and then read back the stored value:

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
| Proof | Camera. The arm script writes USB Mode (82) and the stored arm (448) this way. The scripts of the `myset-panel-14` release test wrote 34 settings with `set` |

To give the camera its USB menu back after a test run, set USB Mode to Auto. While USB Mode is set to Storage, the screen stays black when you plug in the USB cable.

With the camera in USB mode MTP, run `uv run epm2mod camera usb-mode auto`, or call `camera.usb_mode("auto")` in Python. With the camera in USB mode Storage, use `camera run`:

```text
send app Set_CameraUserInfo 82 255
send app Set_CameraInfo 82 255
send app Get_CameraUserInfo 82
expect value:255\b
```

Proof: camera, 2026-12-11. The arm script for a test run sets 82 to 0 (Storage) so the run starts without pressing anything on the camera.

Before running a session of several cable tests, set USB Mode to Storage so the camera connects as a disk each time you plug it in without showing its USB menu. Set it back to Auto when the session ends.

With the camera in USB mode MTP, run `uv run epm2mod camera usb-mode storage`, or call `camera.usb_mode("storage")` in Python. With `camera run`:

```text
send app Set_CameraUserInfo 82 0
send app Set_CameraInfo 82 0
send app Get_CameraUserInfo 82
expect value:0\b
```

Proof: camera, 2026-12-11.

### set_shutter_speed

Use this recipe to set a specific shutter speed in manual mode M.

In Python, `expose` takes the shutter time in seconds and raises an error for a time that it cannot set:

```python
camera.mode("M")
camera.expose(shutter=1 / 250)
```

In a script:

```text
  key MENU
  wait 2
  key DOWN DOWN OK
  wait 2
  expect get 43 == 6 [PRE]
  set 4 2048
  expect get 4 == 2048 [SPEED]
```

Setting 43 is the shooting mode, where 6 stands for M. Setting 4 counts 256 per stop.

| Setting 4 | 512 | 768 | 1024 | 1280 | 1536 | 1792 | 2048 | 2304 | 2560 | 2816 | 3072 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Shutter speed | 1/4 s | 1/8 s | 1/15 s | 1/30 s | 1/60 s | 1/125 s | 1/250 s | 1/500 s | 1/1000 s | 1/2000 s | 1/4000 s |

| | |
|---|---|
| Success | `expect get 4` passes and the next picture is taken at that speed |
| Limits | Only whole stops from 1/4 s to 1/4000 s are allowed. The script's keys reach M from A only, so start the run in A. The `expect` on setting 43 stops a wrong start. Over the cable `Set_CameraInfo 4` is allowed but never ran on a camera. Take the next picture with a half press before the full press. A full press alone took its frame at the speed set before |
| Proof | Camera: the M series of `iso-low-5a` on 2026-12-09 ([camera log](../camera-log/2026-12-09-iso-low-5a.md)) |

### save_settings

Use this recipe to save the camera's settings before a test so you can compare them later or write them back.

To compare changes, take a snapshot of all 736 ids before and after the test or the firmware update:

```sh
uv run epm2mod camera snapshot /path/to/before.json
uv run epm2mod camera snapshot /path/to/after.json
uv run epm2mod camera diff /path/to/before.json /path/to/after.json
```

[`restore_settings`](#restore_settings) writes a snapshot back. In Python, `camera.snapshot()` returns the same data as a dictionary.

To keep only a few values with `camera run`, save each one with a name:

```text
send app Get_CameraUserInfo 6
save u6 value:(-?\d+)
send app Get_CameraInfo 6
save c6 value:(-?\d+)
```

The camera cases save the camera's whole state before they change a setting and put it back afterward (`CameraCase` in `cli/tests/featurecases.py`).

| | |
|---|---|
| Success | The snapshot is written with exit status 0. `camera diff` prints one line per changed value and exits with 1 when the snapshots differ. Each `save` prints a line such as `save u6 = 0`. Between two camera starts, expect `counters.USF` (dust reduction, inferred) and the battery readings to change. |
| Limits | A snapshot whose table comes back without its last row `@E` is not written (exit status 6). Run it again. `save` keeps its values in `~/.local/state/epm2mod/camera-saved`, and a later save of the same name replaces them. To keep two sets apart, give each run `--state FILE` |
| Proof | Camera. The snapshot ran on 2026-12-07. The save ran before the release flows of `myset-panel-13` and `myset-panel-14` |

### restore_settings

Use this recipe to write back the settings that [`save_settings`](#save_settings) kept. This is also how you reset the camera after a test, because the tools never send Olympus's settings reset.

From the command line, preview the changes and then restore the whole snapshot:

```sh
uv run epm2mod camera restore /path/to/before.json --dry-run
uv run epm2mod camera restore /path/to/before.json
```

In Python, `restored()` puts the settings, the Mysets, and the shooting mode back when the block ends, also after an error:

```python
with camera.restored() as left:
    camera.set({6: 1536})
print(left)  # what did not go back, and each new or missing file on the card
```

With `camera run`, write back the values that you saved by name. `recall NAME` reads the value that an earlier `save` stored, and `{NAME}` substitutes it into a line ([Script format](commands-camera.md#script-format)).

```text
recall u6
recall c6
send app Set_CameraUserInfo 6 {u6}
send app Set_CameraInfo 6 {c6}
send app Get_CameraUserInfo 6
expect value:{u6}\b
```

After a camera case runs over the cable, it compares the settings table from before the run with the one after it (`CameraCase.finish` in `cli/tests/featurecases.py`).

| | |
|---|---|
| Success | `camera restore` exits with status 0. With `camera run`, every `expect` passes and the exit status is 0 |
| Limits | With `camera run`, only ids under `settings` in `allow.json` can be written. Run these lines in their own connection, not in the connection that saved the values. On 2026-12-11, a restore sent straight after the save's reads in the same connection stopped with exit status 6 because the SCSI status of command 0xC0 carried a stale tag. If that happens, pull the cable, switch the camera off and on, and run the restore again |
| Proof | Camera: FLOW passed after the restore on `myset-panel-13` and `myset-panel-14` |

### enable_debug_log

Use this recipe to turn on the Debug Log without navigating the camera menu.

With the camera in USB mode MTP, run `uv run epm2mod camera set 447 1`, or call `camera.set({447: 1})` in Python.

With `camera run`, save these lines as `/path/to/debug-log-on.txt` and run `uv run epm2mod camera run /path/to/debug-log-on.txt`:

```text
send app Set_CameraUserInfo 447 1
send app Set_CameraInfo 447 1
send app Get_CameraUserInfo 447
expect value:1\b
```

Afterward, pull the cable and switch the camera off and on.

| | |
|---|---|
| Success | With `camera run`, the transcript ends with `expect /value:1\b/: ok` and `exit 0`. After the next start the camera writes `EPM2LOG.BIN` to the card |
| Limits | Once the camera has been in USB mode, the log stays off the card until the camera is switched off and on. The taps after the `myset-panel-13` run were lost this way. The card runner switches the Debug Log On by itself. The menu path is in [Debug Log](../user/debug-log.md) |
| Proof | Camera: the USB probe of `myset-panel-11` ([record](../release-tests/myset-panel-11.md), criterion USB) |

### read_build_label

Use this recipe to check that the camera runs the firmware you flashed.

In USB mode MTP, `camera state` prints the label. With `--expect-build`, it exits with status 1 when the camera runs another build:

```sh
uv run epm2mod camera state --expect-build next-release-4
```

In Python, `firmware()` returns the label and whether the firmware supports tethering:

```python
label, can_tether = camera.firmware()
```

In USB mode Storage, read the label from memory with `camera run`. It sits at `0x7EBB2FEC` as UTF-16LE (`data/specs/build-label.json`), and its version text starts at `0x7EBB2FFA`:

```text
send file cd /
send file memdump EPM2MEM.BIN 7ebb2ffa 82
expect status = 0x0000
send file ls -l
save cls (\d+) +82 [^\n]*EPM2MEM\.BIN
send file rawread -c {cls} 0
expect 0000 \| 45 00 50 00 4d 00 32 00  4d 00 6f 00 64 00
```

### read_lens

Use this recipe to identify the attached lens.

From the command line, print the maker, name, focal length, and model code. The command never reads the serial number:

```sh
uv run epm2mod camera lens
```

In Python, `lens()` returns the same data, or `None` when no lens is attached:

```python
lens = camera.lens()
if lens:
    print(lens.maker, lens.name, lens.focal)
```

With `camera run`, send `lens confdata lens` to read the lens ID, serial number, and firmware version. Never send `lens data lens <n>`.

### read_memory_pools

Use this recipe to see how much memory the camera has left.

In Python, `health().memory` holds the counts of the system memory pools. Compare them before and after a task to find a leak:

```python
print(camera.health().memory)
```

To see the small and large pools of the shooting task, which `health()` does not read, send `cam mem` with `camera run`.

### dump_memory

Use this recipe to read a range of the camera's memory.

In Python, `peek` returns up to 2 MiB from an address and writes no file to the card. It needs USB mode MTP:

```python
data = camera.peek(0x7E47B368, 256)
```

With `camera run`, the camera writes the range to a file on the SD card. Dump up to 4,096 bytes from block 0 (`0x7E421020` to `0x7F1A0FE0`) using a validated length (`16`, `82`, `256`, or `512` to `4096` in 512-byte steps):

```text
send file cd /
send file memdump EPM2MEM.BIN 7e47b368 256
expect status = 0x0000
send file ls -l
save cls (\d+) +256 [^\n]*EPM2MEM\.BIN
send file rawread -c {cls} 0
```

`file rawread` prints 512 bytes per sector (use sector offsets `0` through `7` for 4,096 bytes). Only one dump is allowed per run because a second card write in one emulator boot failed with status `0x1418`.

### wait_card_idle

Use this recipe to wait until the camera finishes writing to the SD card.

In Python, `card_free()` returns when the last photo is saved and no computer uses the card. It raises `CardBusy` after 30 seconds:

```python
camera.card_free()
```

With `camera run`, send `sdk api F20 2` (returns `OLY_FALSE` when idle) or wait with `until 30 /OLY_FALSE/ sdk api F20 2`. `file dbginfo` prints `no job` under `fileclbk` when idle.

## Computer recipes

These recipes process the camera's data on your computer.

### read_debug_log

Use this recipe to decode the Debug Log that the camera wrote.

With the camera in USB mode MTP, read the records that are still in its memory:

```sh
uv run epm2mod camera log
```

In Python, `logging` collects the records that the camera writes during a block. Turn on the Debug Log first ([`enable_debug_log`](#enable_debug_log)). Wait with `until` in the block, because the log is read during its waits:

```python
with camera.logging(paths) as records:
    camera.photo()
    camera.until(lambda: any(r["event"] == "iso_frame" for r in records))
print(len(records), records.lost)
```

To decode the whole log file, copy `EPM2LOG.BIN` from the card's root and run:

```sh
uv run epm2mod log decode /path/to/EPM2LOG.BIN
uv run epm2mod log decode /path/to/EPM2LOG.BIN --json > /path/to/log.json
```

| | |
|---|---|
| Success | The first line of `log decode` counts the records and sessions, as in `2978 records, 2 sessions, build id ...`. The last line counts each event |
| Limits | `gaps` counts lost records. A half press writes no `iso_exposure` record: the log writes one only after a start, a picture or an ISO change. Read the exposure of a picture from its `iso_frame` record. The fields are in [logging.md](../reference/logging.md) |
| Proof | Camera: every release run ([commands-log.md](commands-log.md)) |

## Script recipes

The script steps of these recipes go in a `.src` camera script, which you deploy to the camera with [run_script](#run_script). With the cable in, use the Python lines. The terms below come from [Source statements](camera-scripts.md#source-statements):

- `[C1]` at the end of an `expect` names the criterion it proves, matching the `criteria` line at the top.
- `camera` after an expectation marks a check that the emulator cannot satisfy on its own.
- `pace SECONDS` at the top sets the wait time after each `key`.
- `get ID as NAME` stores a setting value under `NAME` for a later `expect`.

### press_key

Use this recipe to press and release buttons on the camera.

In Python, `press` waits until the camera has handled each key. The first call opens live view:

```python
camera.press("OK MENU INFO")
```

In a script:

```text
  key OK
  key MENU
  key INFO
  shell ui key skey 11 0
  shell ui key skey 11 1
```

`key` presses and releases each named key, then waits for the `pace` duration. Valid key names are `OK`, `UP`, `DOWN`, `LEFT`, `RIGHT`, `MENU`, `INFO`, and `FN`. The two `shell` lines press and release **Fn**. See [take_picture](#take_picture) for the shutter button.

Because the emulator faults on the playback button, start any step that presses it with `camera-only`:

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
| Proof | Camera: the scripts of the `myset-panel-14` release test pressed MENU, OK, UP, DOWN, RIGHT and INFO, **Fn** in `release-2`, and playback in `release-3` |

### move_cursor

Use this recipe to move the menu cursor to a specific tab and row.

In Python, open a tab and select a row by their English texts. `TEXT_IDS` in [cli/src/epm2mod/cammenu.py](../../cli/src/epm2mod/cammenu.py) lists the known texts:

```python
camera.open_menu("Custom Menu")
camera.select("Button/Dial")
```

In a script:

```text
  key DOWN DOWN RIGHT
  expect cursor == 0x0309 [C1]
```

The cursor value equals `tab × 256 + row`.

| | |
|---|---|
| Success | The `expect cursor` line passes. The emulator check shows the screen after each key in `shots/op-NNN-OFFSET.png` |
| Limits | The value holds the tab and the row of the tab's page only. A row inside a deeper page is not in it. A menu page can open on the row where an earlier walk left it, so start each walk from live view |
| Proof | Camera: UP, DOWN and RIGHT in the scripts of the `myset-panel-14` release test. LEFT in [card_example.src](../../cli/tests/component/card_example.src) on `webcam-18` |

### open_menu

Use this recipe to navigate from live view to a menu page.

In Python, `open_menu` goes to live view first and then to the tab:

```python
camera.open_menu("Shooting Menu 1")
```

In a script:

```text
  key MENU OK
  wait 1.5
  expect state == 0x5100 [PRE]
  key MENU
  wait 3
  expect state == 0x5701 [C1]
  key RIGHT OK
```

The first two keys exit a Myset if one is active and return to live view, the camera's shooting screen. Then **MENU** opens the mode screen, ▶ and **OK** open Shooting Menu 1, ▼ moves to the next tab, and ▶ enters it.

| | |
|---|---|
| Success | `expect state == 0x5701` passes on the mode screen. A menu page has the same state |
| Limits | Custom Menu shows only when **Menu Display** in the Setup Menu has it On. To find a route, look at its screens in the emulator check ([Find a menu route](camera-scripts.md#find-a-menu-route)) |
| Proof | Camera: `release-1` to `release-3`, the scripts of the release tests of `myset-panel-14` and `myset-panel-10` |

### take_picture

Use this recipe to set image quality and trigger the shutter for one picture.

In Python, `photo` waits until the files are on the card and returns them. The list is empty when autofocus found nothing to focus on:

```python
camera.set({10: 1})
for file in camera.photo():
    print(file.name, file.size)
```

In a script:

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

Setting 10 controls Image quality, where 1 is LN and 4 is RAW.

| | |
|---|---|
| Success | `script read` prints PASS for SHOT, and the card has one new picture |
| Limits | A run starts from whatever the camera holds. So set Image quality and every other setting the picture needs in the script. A `get` or `set` does not wait for the card. So the `wait` after the press must cover the camera's work: 4 s or more for a JPEG, 8 s for a RAW and 30 s for five ART BKT frames. The emulator takes no picture, so mark each expectation on the picture `camera` |
| Proof | Camera: the pictures of the `myset-panel-14` release test (criterion SHUT) |

### dump_screen

Use this recipe to save what the camera's screen shows as a PNG.

With the camera in USB mode MTP, run this from the command line. It writes nothing to the card:

```sh
uv run epm2mod camera screenshot /path/to/screen.png
```

In Python, `screenshot` returns a Pillow image:

```python
camera.screenshot().save("/path/to/screen.png")
```

With the cable out, copy the menu screen to the SD card in a script:

```text
  shell file cd /
  expect ret == 0
  shell file memdump EPM2S1A.BIN be1f4200 2150400
  expect ret == 0 [GRB]
  shell file memdump EPM2S1B.BIN 605afaf4 1184
  expect ret == 0 [GRB]
```

Then run this on your computer:

```sh
uv run python tools/grab2png.py /path/to/EPM2S1A.BIN /path/to/EPM2S1B.BIN /path/to/out
```

Part A holds the menu planes and part B holds their palettes. See [Copy the screen to the card](camera-scripts.md#copy-the-screen-to-the-card) for capturing the picture behind a menu.

| | |
|---|---|
| Success | In a script, both `expect ret` lines pass. The files have 2,150,400 B and 1,184 B |
| Limits | A script writes each file once per run. The digit in the name numbers the copy (a stop), from 1 to 9. `camera run` refuses these lines, so use `camera screenshot` with the cable in. The files hold Olympus's pictures: keep them in `build/` and out of git |
| Proof | Camera: criteria GRB, HLP and STK of the `myset-panel-14` release test |

## Cable and script

This workflow combines both routes: you check and stage a script on your computer, arm it over USB, let the camera run it from the SD card, and read the results back on your computer.

### run_script

Run a camera script on the camera with no hands on its keys, then read its verdicts.

1. Check the script in the emulator, passing the build installed on the camera. Leave out `--disable-ibis` for the standard image.

   ```sh
   uv run epm2mod script check /path/to/test.src --build next-release-4 --disable-ibis
   ```

2. Stage the script. The command prints the size and the sha256 of `EPM2CMD.BIN`.

   ```sh
   uv run epm2mod script stage /path/to/test.src /path/to/stage --build next-release-4 --disable-ibis
   ```

3. Copy `EPM2CMD.BIN` to the SD card's root and delete any old `EPM2LOG.BIN` there.
4. Copy [data/cam/script-arm.txt](../../data/cam/script-arm.txt) to `/path/to/arm.txt`. For any build other than the pinned build, replace its label rows with the target build's label.
5. Choose P, A, S, or M on the top menu. Then connect the camera in USB mode Storage, eject the card's disk on your computer, and arm the run with `uv run epm2mod camera run /path/to/arm.txt`.
6. Pull the cable so the camera switches off, then press **ON/OFF**. The run starts about 3 s after live view appears.
7. Wait for the run to finish. On `runner-end` and later builds, the camera opens the Firmware screen in P, A, S, or M, and from `card-runner-end-7` in every shooting mode. On earlier builds, it focuses three times in a row. The `cmd_end` record in the log marks the end of the run.
8. Connect the camera. It starts in USB mode Storage, which the arm script set. Run `uv run epm2mod camera run data/cam/script-after.txt`. Then copy `EPM2LOG.BIN` from the card.
9. Read the verdicts.

   ```sh
   uv run epm2mod script read /path/to/EPM2LOG.BIN /path/to/test.src --build next-release-4 --disable-ibis
   ```

| | |
|---|---|
| Success | `script check` and `script stage` print PASS. The arm script ends with `exit 0`. `script read` prints `the run ended with status 0` and PASS for each criterion, and exits with 0 |
| Limits | The stored arm needs `myset-panel-6` or a later build. On an older build, arm with the menu row ([Run on the camera](camera-scripts.md#5-run-on-the-camera)). A script is staged for one build and one variant: the other variant's camera ends the run with status 9. A script sets its own start: Image quality, menu help, drive and every other setting its steps need. The emulator check leaves the expectations marked `camera` to the camera. `EPM2CMD.BIN` holds at most 2,048 B |
| Proof | Camera: run 1 of the `myset-panel-14` release test ([record](../release-tests/myset-panel-14.md)) |
