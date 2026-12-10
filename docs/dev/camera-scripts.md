# Camera scripts

A **camera script** is a test that the camera runs by itself. You write it as a text file on the computer: press
these keys, set this setting, read that one, take a picture, and what each step must give. The computer compiles it
to `EPM2CMD.BIN`, the camera runs that file from the card, and the Debug Log file `EPM2LOG.BIN` is the result. A
reader on the computer turns the log into one verdict per acceptance criterion: PASS, FAIL or NO RECORD.

Use a script to test a feature on the camera with no hands on it, and to repeat a test exactly. Over USB the camera
takes no keys ([camera-shell.md](camera-shell.md)), so a test with menus or pictures needs a script.

The part in the firmware is the **card runner**. It is a developer tool: the pinned build `myset-panel-6` holds
version 4 of it, the build's description says `"developer_tool": true`, and no user document names it. Version 4
names the row **Run Custom Script**, starts a run with no key ([Start a run with no key](#start-a-run-with-no-key)),
and lets a script copy the screen to the card ([Copy the screen to the card](#copy-the-screen-to-the-card)). It ran on
a camera on 2026-12-09 ([camera log](../camera-log/2026-12-09-myset-panel-6.md)). The worked example below was made
on `runner-2`, the build pinned before, which holds version 2.

Evidence labels: **camera** (the run of 2026-12-08 on an E-PM2, with this runner and the script `myset40.src` inside
the build usb-live-2), **lab** (the emulator), **code**. The measurements are in
[the runner's notes](../../experiments/2026-12-08-runner-2/NOTES.md); the design is in the script format review
(`experiments/2026-12-08-script-format-review/REVIEW.md` on the review's branch).

## How it is structured

| Part | Where | What it does |
|---|---|---|
| Source | your `.src` file | The test: steps, operations, `expect` lines, criterion ids |
| Compiler | `cli/src/epm2mod/camscript.py` | Parses the source and writes each operation as one to 128 bytes |
| Table file | `data/cam/script.json` | The operation codes, the key table, the magic and the size limit. The firmware generator `gen/card-runner/mkspec.py` and the compiler both read it, so the two cannot differ |
| Binary file | `EPM2CMD.BIN` in the card's root | A 12-byte header and the operations, at most 2,048 B |
| Stamp | 4 bytes of the header | A checksum of the file that starts from a value of the build and its variant. The camera runs only a file whose stamp fits. `epm2mod script stage` is the only command that writes a stamped file |
| Computer's guard | `data/cam/allow.json`, `NEVER` in `cli/src/epm2mod/camshell.py` | The shell lines and setting values a script may hold. This is where a script is validated |
| Deny-list on the camera | `data/cam/script-deny.json`, compiled into the firmware | 23 line prefixes the camera refuses whatever the stamp says: a backstop |
| Emulator check | `epm2mod script check` (`cli/src/epm2mod/scriptlab.py`), `emulator/script-replay.mjs` | The Node helper is beside the emulator's other drivers, because the emulator is a Node program; the command writes its configuration and reads its record. Runs the compiled file by the runner itself in the emulator, three times, and refuses it for the reasons under [What the check refuses](#what-the-check-refuses) |
| Destructive-screen list | `data/cam/script-screens.json`, written by `gen/card-runner/screens.py` | Ten screens that are one **OK** away from erasing, resetting, overwriting a Myset, pixel mapping, and the Firmware screen |
| Staging | `epm2mod script stage` | Checks, then writes `EPM2CMD.BIN` to a card folder |
| Run | the row **Run EPM2CMD.BIN** in Custom Menu J (**Run Custom Script** in `myset-panel-6`) | One run per arm, when live view next shows |
| Step records | the Debug Log, `EPM2LOG.BIN` | One `cmd_op` record before each operation, written to the card during the run |
| Reader | `epm2mod script read` | The transcript and the verdict per criterion |

| Stage | Command or action | Gives |
|---|---|---|
| 1. Write | an editor | `hello.src` |
| 2. Check | `epm2mod script check hello.src` | PASS or REFUSED, and the emulator's screens |
| 3. Stage | `epm2mod script stage hello.src CARDDIR` | `CARDDIR/EPM2CMD.BIN` with its stamp |
| 4. Run | the camera: set **Run EPM2CMD.BIN** to **On**, then **MENU** until live view | `EPM2LOG.BIN` on the card; three half presses at the end |
| 5. Read | `epm2mod script read EPM2LOG.BIN hello.src` | one verdict per criterion; exit status 0 when every one passes |

## Getting started

This tutorial writes a five-step script, checks it, stages it, runs it and reads the result. The script reads the ISO
setting, sets ISO 200, reads it back, takes one picture and sets ISO Auto again. You need a checkout with the
emulator and Olympus's firmware (`uv run epm2mod repo init`, `uv run epm2mod repo fetch-stock`). The camera run also needs an
E-PM2 that runs `runner-2`, its card and a lens.

The commands below were run on 2026-12-08 and the outputs are theirs, with folder names shortened. The camera run of
this script was not done: the output of step 6 is the reader's on the emulator's log.

### 1. Make the firmware

The check runs the script on the image the camera runs.

```sh
uv run epm2mod build make runner-2
```

```text
wrote /path/to/epm2-tools/build/runner-2.BIN (firmware, sha256 57248eeb205963b02e3fa92908f09ac9c01ce7ec266697816ccae748bc3917cc)
```

When the camera runs the Disable IBIS variant, add `--disable-ibis` to every `epm2mod script` line below. The
commands make the image themselves; `build make` is here only to show its sha256. The variant's image is
`runner-2-no-stabilizer.BIN`, sha256 `c0e7c154ec0fab2b8e77bbfb433837621fa8873ad38ef7105184b1a989993df0`.

### 2. Write the script

Save this as `/path/to/hello.src`.

```text
# hello: read ISO, set ISO 200, read it back, take one picture, set ISO Auto again
test     hello
build    runner-2
criteria READ SET SHOT
pace     0.6

step "Read the ISO setting"
  get 6 as START
  expect value START >= 0 [READ]

step "Set ISO 200"
  set 6 1536

step "Read it back"
  expect get 6 == 1536 [SET]

step "One shutter press"
  down HALF
  wait 2
  down FULL
  wait 1
  up FULL
  up HALF
  wait 5
  expect event iso_frame count >= 1 [SHOT] camera

step "ISO Auto again"
  set 6 0
  expect get 6 == 0 [SET]
```

Setting 6 is ISO; 1536 is ISO 200 and 0 is Auto. `criteria` names what the test proves, and each `expect` ends with
the ids it proves. The camera focuses during `wait 2`. `iso_frame` is the Debug Log event of a recorded frame. The
emulator takes no picture, so that line carries the word `camera`: the check leaves it out.

### 3. Check it in the emulator with script check

```sh
uv run epm2mod script check /path/to/hello.src
```

```text
hello: 13 operations in 5 steps, 115 B compiled, for build runner-2
lab run: 9 records of operations, end 0, 3 distinct screens, in /path/to/epm2-tools/build/emu/check-cache/205944cb06e0ca9ef1f4b61c
history run: 9 records of operations, end 0, 3 distinct screens, in /path/to/epm2-tools/build/emu/check-cache/30c485fe929f3182f4cedf5c
mode M run: 9 records of operations, end 0, 3 distinct screens, in /path/to/epm2-tools/build/emu/check-cache/336783b4f18cddfb017d3949
left to the camera: event iso_frame count >= 1 [SHOT]
PASS
```

The first check of an image makes three emulator states in `build/emu/state/`; with them it took 66 s on a 24-core
computer. A repeated check of the same image and script reads its result from `build/emu/check-cache/`. Each run's
folder holds `shots/op-NNN-OFFSET.png`, the screen before each operation, and `transcript.txt`.

A value that the guard does not know is refused before any emulator run. With `set 6 1500` in place of
`set 6 1536`:

```text
REFUSED:
  line 12 'set 6 1500' ('app Set_CameraInfo 6 1500'): value 1500 for info 6 was neither seen in the lab nor read from this camera
  line 12 'set 6 1500' ('app Set_CameraUserInfo 6 1500'): value 1500 for info 6 was neither seen in the lab nor read from this camera
```

### 4. Stage it with script stage and list it with script show

```sh
uv run epm2mod script stage /path/to/hello.src /path/to/card
```

`stage` runs the check again, then writes the stamped file:

```text
PASS
staged /path/to/card/EPM2CMD.BIN 115 B sha256 f2c9aaefa8705c42f9bc1e8c246bc995cbb714bb2c6470cc343d3a4f47289049
```

`/path/to/card` is a folder. Copy `EPM2CMD.BIN` to the card's root and delete an old `EPM2LOG.BIN` there. To see what a compiled file holds:

```sh
uv run epm2mod script show /path/to/card/EPM2CMD.BIN
```

```text
  12  pace 0.6
  15  get 6
  18  set 6 1536
  23  get 6
  26  shell ui key skey 256 0
  44  wait 2
  47  shell ui key skey 257 0
  65  wait 1
  68  shell ui key skey 257 1
  86  shell ui key skey 256 1
 104  wait 5
 107  set 6 0
 112  get 6
```

The number is the operation's offset in the file. The records in the log name an operation by this offset.

### 5. Run it on the camera

The camera runs `runner-2` ([install.md](../user/install.md) says how to flash a build). Aim it at a lit object about
1 m away.

1. **MENU**, ▶, **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Run EPM2CMD.BIN**
   (the last row), ▶, ▼ to **On**, **OK**.
2. Press **MENU** until live view shows, then put the camera down. The run starts. A key pressed by hand during the
   run goes into the run too.
3. Wait for the end signal: the camera focuses three times in a row. Every record is on the card before it.
4. Switch the camera off and put the card in the computer.

If the menu has no Custom Menu tab, set it to show in **MENU** → Setup Menu (wrench tab) → **Menu Display**. The
runner sets Debug Log to On by itself and leaves it On. The row is Off again after the arm.

### 6. Read the result with script read

```sh
uv run epm2mod script read /path/to/EPM2LOG.BIN /path/to/hello.src
```

The reader's output on the emulator's log of step 3 (`build/emu/check-cache/2059.../cardout/EPM2LOG.BIN`):

```text
test hello
step "(before the first step)"
  pace 0.6
step "Read the ISO setting"  (0 events)
  get 6                         <state 0x5100 cursor 0x0309 value 0>
    PASS      expect value START >= 0 [READ] (value 0)
step "Set ISO 200"  (1 events)
  set 6 1536                    <state 0x5100 cursor 0x0309>
step "Read it back"  (0 events)
  get 6                         <state 0x5100 cursor 0x0309 value 1536>
    PASS      expect get 6 == 1536 [SET] (value 1536)
step "One shutter press"  (0 events)
  down HALF                     <state 0x5100 cursor 0x0309 ret 0 answer 'event = 00000100\nstate = 00000000'>
  wait 2
  down FULL                     <state 0x5100 cursor 0x0309 ret 0 answer 'event = 00000101\nstate = 00000000'>
  wait 1
  up FULL                       <state 0x5100 cursor 0x0309 ret 0 answer 'event = 00000101\nstate = 00000001'>
  up HALF                       <state 0x5100 cursor 0x0309 ret 0 answer 'event = 00000100\nstate = 00000001'>
  wait 5
    FAIL      expect event iso_frame count >= 1 [SHOT] (0 of 0 iso_frame events fit)
step "ISO Auto again"  (1 events)
  set 6 0                       <state 0x5100 cursor 0x0309>
  get 6                         <state 0x5100 cursor 0x0309 value 0>
    PASS      expect get 6 == 0 [SET] (value 0)

the run ended with status 0
PASS      READ
PASS      SET
FAIL      SHOT
```

SHOT fails here because the emulator takes no picture; the exit status is 1. On a camera the frame's `iso_frame`
record makes it pass, and the exit status is 0 when every criterion passes. In the camera run of `myset40.src` the
GUI state differed from the emulator's at the three operations after the half press (0x5101 while the camera
focuses) and nowhere else.

## Reference

### Source statements

A `#` starts a comment, but not inside a `shell` or `expect answer` line. Numbers are decimal or `0x` hexadecimal.

| Line | Meaning |
|---|---|
| `test NAME` | The test's name, printed by every command |
| `build NAME` | The build the test is for. The commands take the pinned build, or the one `--build NAME` gives, and refuse a source that names another |
| `criteria ID ...` | The acceptance criteria. The compile fails when an id has no `expect`, or an `expect` names an id that is not here |
| `changes NAME; NAME` | What the check lets this script do: a screen of `data/cam/script-screens.json` by its name, `Myset banks`, `settings` |
| `pace SECONDS` | The wait after each key from here on. The default is 0.3; the menu walks of every test so far use 0.6 |
| `require ID == VALUE [IDS]` | A `get` and an `expect` before the first step |
| `step "TITLE"` | Starts a step. Its first operation must be one that leaves a record, not a wait |
| `camera-only "REASON"` | The first line of a step, once in a script. From this step on the script runs on the camera only. The emulator check replays the steps before it. Each expectation after it is a `camera` one. Only after it may a shell line press the playback key, which stops the emulator |
| `key K ...` | Press and release each key, each followed by the pace wait. K is OK, UP, DOWN, LEFT, RIGHT, MENU, INFO or FN |
| `down K`, `up K` | One half of a press of the shutter button. K is HALF or FULL |
| `wait SECONDS` | 0 to 60, to the millisecond |
| `set ID VALUE` | Write a setting in the current and the stored bank, as a menu change does |
| `set ID VALUE current` | Write the current bank only. The value is lost at the next mode change |
| `get ID` | Read a setting's current value |
| `get ID as NAME` | The same; NAME stands for the value this run reads, in a later `expect` |
| `shell LINE` | One line for the camera's shell, 1 to 127 printable ASCII characters |
| `expect get ID OP VALUE [IDS]` | A `get`, and what it must answer. VALUE is a number or a NAME |
| `expect value NAME OP VALUE [IDS]` | The value a named `get` read, against a number or another NAME. No operation |
| `expect state OP VALUE [IDS]` | The GUI state after the operation before this line (0x5100 live view, 0x5701 a menu or the mode screen) |
| `expect cursor OP VALUE [IDS]` | The menu cursor bytes after it: tab × 256 + row |
| `expect ret OP VALUE [IDS]` | The return value of the last shell line |
| `expect answer /REGEX/ [IDS]` | The first 96 bytes of the last shell line's answer |
| `expect event NAME [FIELD OP VALUE ...] [count OP N] [IDS]` | Debug Log events of this step with those fields; at least one without `count`. The field names are those of `uv run epm2mod log decode FILE --json` |

OP is `==`, `!=`, `>=` or `<=`. `[IDS]` is the criteria the line proves, as `[C1 C2]`; it may be left out. The word
`camera` after it marks an expectation that the emulator cannot meet. A criterion fails when one of its expectations
fails, has NO RECORD when one of them has no record and none fails, and passes otherwise.

### Compiled operations

The file is the header `{"EPC" 2, u32 stamp, u16 bytes of operations, u16 number of operations}` and the operations.

| First byte | Operands | Source | The camera |
|---|---|---|---|
| 0x00 to 0x07 | none | `key` OK, UP, DOWN, LEFT, RIGHT, MENU, INFO, FN | posts the key's press and release event (0x7E880EFF), then waits the pace |
| 0x30 | u16 ms | `wait` | waits |
| 0x31 | u16 ms | `pace` | sets the wait after a key |
| 0x32 | u16 id, u16 value | `set` | calls the setters 0x7E67F882 and 0x7E67FC78 |
| 0x33 | u16 id, u16 value | `set ... current` | calls 0x7E67F882 only |
| 0x34 | u16 id | `get`, `expect get` | calls the getter 0x7E67F822 |
| 0x80 + n | n characters | `shell`; `down` and `up` as `ui key skey 256` or `257`, then `0` (press) or `1` (release) | waits until no card write is under way (at most 30 s), then gives the line to the shell parser and captures its answer |

The stamp is h = the build's start value + the byte at 0x7EC1C7C0, then h = h × 33 + byte over the file from
offset 8. That byte is 0x54 in the build and 0x3E in its Disable IBIS variant.

### Limits

| What | Limit |
|---|---|
| `EPM2CMD.BIN` | 2,048 B. The Myset test has 288 operations in 746 B |
| A shell line | 127 characters |
| A setting's id and value | 0 to 65,535. A negative value cannot be written |
| A wait | 60 s |
| An answer in the log | its first 96 bytes |
| The wait for live view at the start | 120 s |
| `EPM2LOG.BIN` | 4 MiB; a full file takes no more records |
| Records not yet on the card | the runner writes the log to the card when 128 records wait |

### Status numbers

The end record carries the status, and `epm2mod script read` prints its text. Nothing ran unless the status is 0.

| Status | Meaning |
|---|---|
| 0 | every operation ran |
| 2 | a shell line is on the camera's deny-list |
| 3 | no `EPM2CMD.BIN` in the card's root |
| 4 | the file is longer than 2,048 B |
| 5 | live view did not show within 120 s |
| 6 | the console capture is in use or has no memory |
| 7 | the file does not read, or is shorter than its header |
| 8 | not a script of this format, or an operation is malformed |
| 9 | the stamp is not this build's stamp of the file: stage the script again for this build and variant |

### The deny-list on the camera

The camera refuses a shell line that starts with one of these, with status 2 (`data/cam/script-deny.json` has the
reason for each).

| Kind | Prefixes |
|---|---|
| Shell line | `flash`, `bas`, `:`, `shell`, `file f`, `file rm`, `file meml`, `prm s`, `prm cl`, `prm e`, `prm f`, `disp tp` |
| After `sdk api ` | `F07`, `F10`, `N10`, `O14`, `G01`, `J05`, `i0`, `l09`, `l1`, `k0`, `q` |

### What the check refuses

`epm2mod script check` exits with status 1 and prints each reason.

| Reason | Let through by |
|---|---|
| An operation's shell line does not pass the computer's guard, or starts with a deny-list prefix | nothing; for a new line or value see [camera-shell.md, Adding a command](camera-shell.md#adding-a-command) |
| A run does not end with status 0, or the emulator stops | nothing |
| A run reaches a screen of the destructive-screen list | that screen's name in `changes` |
| A card file other than `EPM2LOG.BIN` changes or goes (new files under `DCIM` and the screen copies `EPM2S1A.BIN` to `EPM2S9H.BIN` are let through) | nothing |
| An operation writes setting 448, the runner's own row: it would arm another run | nothing |
| A Myset bank changes | `changes Myset banks` |
| A stored setting differs at the end from its value before | `changes settings` |
| The camera does not start again after the run with the values the script stored | nothing |
| The screens of the first two runs differ: the script depends on where the menus were left | nothing |
| An `expect` without `camera` does not pass on the emulator's log | nothing |

### Debug Log records

`uv run epm2mod log decode /path/to/EPM2LOG.BIN` decodes them. The dictionary is `data/logdict/events-7a4402936b3c91f4.json`.

| Event | Fields | When |
|---|---|---|
| `cmd_arm` | `state` (the GUI state), `what` (1 armed, 2 not armed: a run is armed or under way, 3 not armed: On at a session's first GUI state) | The row was set to On |
| `cmd_start` | `size` (bytes), `stamp` | The runner read the file and its stamp fits |
| `cmd_op` | `op.offset`, `op.code` (the first byte; 128 for a shell line), `at.state` (the GUI state before it), `at.row`, `at.tab` (the menu cursor bytes) | Before each key, set, get and shell line. A wait has no record |
| `cmd_val` | `op.offset`, `op.length` (the answer's bytes), `value` (a get's value, or a shell line's return value) | After a get or a shell line. A `cmd_op` of a shell line without its `cmd_val` is a line that did not return |
| `cmd_data` | `text0`, `text4` | Eight bytes of a shell line's answer, in order after its `cmd_val` |
| `cmd_end` | `end.status`, `end.offset` (the last operation looked at), `state` | The run ended. The log's last write and the end signal follow |

The dictionary of `myset-panel-6` is `data/logdict/events-89a8d9a41211de44.json`. Its runner has two more records.

| Event | Fields | When |
|---|---|---|
| `cmd_arm` | `what` 4 | The stored arm was seen at live view |
| `cmd_armrun` | `stored` (the row's stored value read back: 1 when the arm is cleared), `save` (the result of the settings save: 0 saved) | Before the `cmd_start` of a run that the stored arm started |

The state a key produced is `at.state` of the next `cmd_op`. Every other event between two `cmd_op` records belongs
to the step of the first one: that is what `expect event` reads.

## Doing more

### Find a route through the menus

Write the route as `key` lines, check the script and look at the PNGs of the lab run's folder. `op-NNN-OFFSET.png` is
the screen before that operation, so the screen a key made is the next PNG. Three rules held in every walk so far
(lab, and camera for the Myset test):

- From live view, **MENU** opens the mode screen. ▶ and **OK** open the menus at Shooting Menu 1.
- A menu page can open on the row where an earlier walk left it. Start each walk from live view; the check's second
  run starts from another menu history and refuses a script whose screens then differ.
- An Off/On picker opens on its current value. Set the value with `set` first when the guard knows the setting.

The emulator's menu crawl has a picture of every cursor position: [emulator/boot/README.md](../../emulator/boot/README.md).

### Allow a named screen

To let a test reach a screen of `data/cam/script-screens.json`, name it in `changes` exactly as the file does:

```text
changes  Reset/Myset, Myset1 (Set, Reset); Myset banks; settings
```

Every other screen of the list stays refused. The screen hashes are generated: `gen/run.sh` runs `gen/card-runner/screens.py`, which walks to each screen of the
file's `walks` in the emulator. When the menus of a build change, run it and look at the PNG of each walk's end.

### Mysets

[myset40.src](../../gen/card-runner/tests/myset40.src) saves all four Mysets through Reset/Myset.
It then loads each from the mode screen and leaves it, and checks seven settings after each load and each leave. Use
it as the model for a test that saves state on the camera. The script sets every value it needs, and its `changes`
line names the four Myset screens, `Myset banks` and `settings`.

Its last step runs Load Looks and takes one ART BKT shot, so the camera's card needs a look pack beside the script
([film-looks.md](../guide/film-looks.md)). The check runs with no look pack on the emulator's card, and the four
`bkt_name` expectations carry the word `camera`.

### Take pictures and wait

Write a shutter press as in the tutorial: `down HALF`, a wait for the focus, `down FULL`, a wait, `up FULL`,
`up HALF`. Before each later shell line the runner waits until the card writes end. A `get` or a `set` does not
wait, so put a `wait` after the press that covers the camera's work. The ART BKT shot of the Myset test waits 30 s
for five frames. Mark each expectation that needs the picture with `camera`.

### Write expectations with criterion ids

Give each acceptance criterion an id in `criteria` and put the ids on every `expect` that proves it. Prefer a Debug
Log event that the feature writes (`expect event myset_save saved.myset == 53 [C2]`) to a screen: the camera's log
has no picture. A feature without a log event cannot be proven by a script, so add the event to the feature first.

### Use a value read during the run

A test must not need a hand step before the run. When a value depends on how the camera was left, read it and
compare against it:

```text
  get 43 as START
  ...
  expect get 43 == START [C8]
  expect value M1 != START [C4]
```

The Myset test reads the shooting mode this way and passes from any of P, A, S and M (camera: it began in M). A
script cannot write a value it read: `set` takes numbers only.

### Compare with the emulator's run

Read the emulator's log with the same command. It is `cardout/EPM2LOG.BIN` in the run's folder under
`build/emu/check-cache/`, and `transcript.txt` there is the reader's output for it.

### Start a run with no key

This needs a build whose runner has the stored arm: `myset-panel-6`. A value written over the USB cable starts one
run at the next live view, so a test rig needs no hand on the menu keys. Camera: the run of 2026-12-09 started this
way, and so did the run of the test build `armed-1` on 2026-12-08.

1. Flash the build. Put `EPM2CMD.BIN`, staged for that build and its variant, in the card's root.
2. Connect the camera in USB mode Storage, with the card's disk not mounted on the computer, and run:

   ```sh
   uv run epm2mod camera run data/cam/script-arm.txt
   ```

   The script checks the build's label in the camera's memory (EPM2Mod 2027.01.09, the label of
   `myset-panel-6`) and that the card holds `EPM2CMD.BIN`. It sets USB Mode to Storage, so that the next start from
   the cable shows no selection screen. Then it writes the value 2 to setting 448, the stored arm, and reads it back.
   For another build, change the three `expect` lines of the label.
3. Pull the cable. The camera switches off. Press **ON/OFF**.
4. The run starts about 3 seconds after live view shows. The camera sets the arm back to 1 and saves the settings
   before the first step, so the next start runs nothing.
5. After the end signal, connect the camera again and run `uv run epm2mod camera run data/cam/script-after.txt`. It
   prints the arm's two values and USB Mode, writes the arm to 1 in case a value was left, and checks that the card
   lists `EPM2LOG.BIN`.

While the arm is stored, the row reads **On** (lab). A script cannot arm the next run: `epm2mod script check` refuses a
write of setting 448. `epm2mod camera` allows it over the cable only.

### Copy the screen to the card

The camera has no screenshot function. A script can write the display's memory to card files with `file memdump`,
and a converter on the computer makes a PNG of them. Camera: the script
[myset-panel-4.src](../../gen/card-runner/tests/myset-panel-4.src) wrote 23 files at five stops on the mode screen
on 2026-12-09, each with status 0 and the length asked for.

A copy is up to eight files, `EPM2S<n><part>.BIN` in the card's root, with n from 1 to 9 for the stop.
[camera-shell.md](camera-shell.md) lists each line with its one address and length. Send `shell file cd /` first.
A file is written once in a run. Only a script may write them: `epm2mod camera` refuses them over the cable, where the
screen is black.

| Part | Line | Holds |
|---|---|---|
| A | `shell file memdump EPM2S1A.BIN be1f4200 2150400` | The three display planes, two pages each: menus and icons, the shade behind a menu, the AF frames |
| B | `shell file memdump EPM2S1B.BIN 605afaf4 1184` | The palettes of the first two planes |
| D | `shell file memdump EPM2S1D.BIN be016000 883200` | The picture behind the mode screen, and the JPEG file it was decoded from |
| E | `shell file memdump EPM2S1E.BIN bd73e000 3145728` | The two pages of the video plane |
| F | `shell file memdump EPM2S1F.BIN 60505f40 512` | The display driver's state |
| C, G, H | see camera-shell.md | Tables that were dumped to find the picture; a screenshot does not need them |

Parts A and B give a menu as the emulator shows it:

```sh
uv run python tools/grab2png.py /path/to/EPM2S1A.BIN /path/to/EPM2S1B.BIN /path/to/out
```

Parts A, B and D, with E and F when they are there, give the whole screen with the picture behind it:

```sh
uv run python tools/shot2png.py /path/to/folder 1 /path/to/shot-1.png
```

Its first output line says where the picture came from: the video page, or the JPEG file stretched to 720 × 480.

**The dumped files and the PNGs made from them hold Olympus's pictures. Keep them out of the repository**, in
`build/`, which git ignores. Guides use the emulator's screenshots, which have a flat gray in the picture's place.

What the camera run showed, and what it did not:

- The planes and palettes are at the emulator's addresses (camera, also on `myset-panel-1` and `myset-panel-3`,
  whose copies equal the emulator's in every pixel).
- Part D holds a whole JPEG file of 720 × 480 and its decoded picture, 2 bytes a pixel in the order Y, Cb, Y, Cr
  (camera: the decoded picture differs from the JPEG by 0.4 to 0.8 of 255 on average at the five stops).
- Part E was written at one stop. One of its pages held the same picture in the same order (camera, one stop).
- The word at offset 0 of part F was 0xBE016000, the address of part D, at all five stops. Whether the display
  shows that buffer or a video page is not known.
- Nine of the 23 answers had a line `NO_FAT_CHAIN ?? ...` before `status = 0x0000`. Each file was whole. The cause
  is not known.
- The frame plane's colors are not in any dump. The converter draws its pixels magenta and counts them. Live view was
  not copied on a camera.

### Add a setting value or a shell line

A `set` takes only a value that `data/cam/allow.json` lists for that setting. A wrong stored value stopped the
start-up in the emulator (ISO BKT = 0; [notes](../../experiments/2026-12-08-runner-2/NOTES.md), section 2). Add a
value only with its evidence from the emulator: the GUI wrote it there, or it was set, read back and kept through a
restart. [camera-shell.md, Adding a command](camera-shell.md#adding-a-command) has the steps. The list is on the
computer, so a new value needs no new firmware.

## Limits and known gaps

- On `runner-2` a run needs a hand to start it: only the menu row arms a run, once per arm. On `myset-panel-6` a
  value written over the cable arms one run too. A script cannot arm the next run.
- The log holds the GUI state and two cursor bytes (the menu's tab and the row in the tab's page). A row inside a
  deeper page is not in them, so a walk that goes wrong inside a page shows only in what its later `get` and
  `expect event` lines read. The pictures come from the emulator, or from a copy of the screen that the script
  writes at that point.
- The camera's guard is small. The deny-list covers shell lines only. It does not stop keys: a script can walk to
  Format or Reset and press **OK**, and only the emulator check stands in the way. It does not hold the settings
  reset and the Myset writes of `sdk api`, and it does not look at the values of `set`. The camera trusts the stamp,
  and the stamp is a checksum, not a signature.
- A script is checked per firmware variant. The Disable IBIS image has no Image Stabilizer row in Shooting Menu 2, so
  the same keys reach another row there. Check and stage a script for the variant the camera runs: the other
  variant's camera refuses it with status 9.
- The emulator has no picture pipeline and no autofocus. Expectations on a picture are `camera` only, and the
  check cannot show that they pass.
- A script has no branches and no variables on the camera. `get ID as NAME` is the reader's, after the run.
- A cut-short run has no end record. The reader says which operation was the last with a record and gives each
  criterion the verdict its records allow. In the emulator, a run stopped after 145 operations had 94 of them on the
  card.
- Three cases are not measured on a camera: a refusal (status 2 to 9), a cut-short run and a start with Debug Log Off.
- WB shift has no validated value, so the Myset test does not set or read it.

## Safety and the way back

A script can do what a hand can do with the same keys, and it can store setting values. Four things stand between a
script and harm. The computer's guard checks lines and values. The emulator check has the destructive-screen list and
the restart after the run. The stamp ties the file to its check, and the camera's deny-list is the backstop. Do not
edit a staged file by hand.

- A camera that hangs during a run: take the battery out and put it back, then copy `EPM2LOG.BIN` from the card. The
  log says how far the run came.
- Take `EPM2CMD.BIN` off the card when the test is done. Without the file an armed run ends with status 3.
- To go back, flash `runner-2`, the build that was pinned before `myset-panel-6`, or the stock firmware
  ([install.md](../user/install.md)).
- A build with the runner is not for a release. Its description carries `"developer_tool": true`, and a description
  that lists a `card-runner` spec without the key does not load (`cli/src/epm2mod/builds.py`). `epm2mod release check`
  refuses a build that has the key unless `--developer-tool` is given.
