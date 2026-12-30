# Camera scripts

A camera script is a text file (`.src`) with steps to press keys, change settings, take photos, and check results. `epm2mod` compiles the script to the SD card, and EPM2Mod runs it on the camera without a USB cable. Use a script when the cable gets in the way, such as for playback, or to repeat steps hands-free. After the run, `epm2mod script read` reads the camera log and prints PASS, FAIL, or NO RECORD for each check.

This page walks you through a first script, then lists every step you can write. If the cable can stay in, use a [camera command](commands-camera.md) or [Python](camera-automation.md#use-python). To test a feature for a release, start with [the test suite](testing.md#the-test-suite).

## How scripts work

Camera scripts follow three design rules:

- **The camera only plays steps.** A script has no branches or variables on the camera. Your computer judges each `expect` line afterward from the log. A bracketed label such as `[SET]` names the criterion that the line proves.
- **The emulator plays the script first.** The emulator (`om-emu`) runs the real firmware on your computer without a lens, sensor picture, or USB. Because a script presses real keys, a wrong path could format the card. `epm2mod script check` plays each script in the emulator and refuses any script that reaches a dangerous screen.
- **A script belongs to one build.** The compiled file carries a checksum. The camera runs the file only on the build you compiled it for.

## Getting started

This tutorial walks you through building a test image, writing a five-step script, checking it in the emulator, staging it to an SD card, running it on the camera, and reading the log. The script reads ISO, sets ISO 200, reads it back, takes one photo, and restores ISO Auto.

You need an initialized clone (`uv run epm2mod repo init`), and to run on hardware you need an E-PM2 with an SD card and lens. The card runner, the part of EPM2Mod that plays scripts, is built into the pinned release build and builds from `myset-panel-6` onward (`"developer_tool": true` in the build description), where its menu row is **Run Custom Script** in Custom Menu J. This tutorial uses the older `runner-2` build, whose menu row is **Run EPM2CMD.BIN** and which signals the end of a run with three autofocus half-presses instead of opening the Firmware screen.

The command outputs below come from running on 2026-12-08, with research notes in [experiments/2026-12-08-runner-2/NOTES.md](../../experiments/2026-12-08-runner-2/NOTES.md). Step 6 shows reader output on the emulator log because the camera run of this tutorial script was not done.

### 1. Build the firmware

This step is optional because the script commands build the firmware image automatically. Run `build make` only when you want to see the image's sha256 or need the file to flash onto the camera:

```sh
uv run epm2mod build make runner-2
```

```text
wrote /path/to/epm2-tools/build/runner-2.BIN (firmware, sha256 57248eeb205963b02e3fa92908f09ac9c01ce7ec266697816ccae748bc3917cc)
```

If you installed the firmware with `--disable-ibis` (the Disable IBIS variant, made for cameras with a broken image stabilizer), add `--disable-ibis` to every `epm2mod script` command below.

### 2. Write the script

Save this file as `/path/to/hello.src`:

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

A build is one firmware image, described by a file in `data/builds/`. For your own scripts, write the name of the build on your camera in the `build` line. This tutorial uses `runner-2` only because its recorded output comes from that build. `pace` sets the wait after each key press in seconds. Setting `6` is ISO (`1536` is ISO 200 and `0` is Auto). `criteria` declares the test IDs, and each `expect` ends with the IDs it verifies. Because the emulator cannot take photos, only the camera run can prove the `iso_frame` expectation, so that line carries `camera` and `script check` skips it.

### 3. Check in the emulator with script check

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

`lab run`, `history run`, and `mode M run` are the three rehearsals in the emulator, each from a different start state. The first check for an image creates three emulator states under `build/emu/state/`. Repeated checks read cached results from `build/emu/check-cache/`. Each run folder holds `shots/op-NNN-OFFSET.png` (the screen before each operation) and `transcript.txt`.

`script check` rejects any unvalidated setting value before starting the emulator, such as `set 6 1500`:

```text
REFUSED:
  line 12 'set 6 1500' ('app Set_CameraInfo 6 1500'): value 1500 for info 6 was neither seen in the lab nor read from this camera
  line 12 'set 6 1500' ('app Set_CameraUserInfo 6 1500'): value 1500 for info 6 was neither seen in the lab nor read from this camera
```

### 4. Stage with script stage and inspect with script show

```sh
uv run epm2mod script stage /path/to/hello.src /path/to/card
```

`script stage` re-runs the check and writes the checksummed binary:

```text
PASS
staged /path/to/card/EPM2CMD.BIN 115 B sha256 f2c9aaefa8705c42f9bc1e8c246bc995cbb714bb2c6470cc343d3a4f47289049
```

Copy `EPM2CMD.BIN` to the root of your SD card and delete any old `EPM2LOG.BIN`. To inspect a compiled script, run:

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

The left column shows each operation's byte offset in `EPM2CMD.BIN`. Debug Log records reference operations by this offset.

### 5. Run on the camera

Flash `runner-2` ([install.md](../user/install.md)) and aim the camera at a lit subject about 1 m away:

1. Go to **MENU → SETUP → Custom Menu → J. Utility → Run EPM2CMD.BIN** (or **Run Custom Script** on newer builds).
2. Select **On** and press **OK**.
3. Press **MENU** until live view opens and set the camera down. Do not press buttons during the run because the camera injects manual presses into the sequence.
4. Wait for the end signal: three autofocus half-presses in a row on `runner-2`, or the Firmware screen on `runner-end` and later builds. The camera flushes every log record before the end signal.
5. Turn the camera off and insert the SD card into your computer.

If the Custom Menu tab is hidden, enable it in **MENU → SETUP → Setup Menu (wrench tab) → Menu Display**. The card runner turns **Debug Log** on automatically and resets its own row back to **Off** as soon as you set the row to **On**.

### 6. Read results with script read

```sh
uv run epm2mod script read /path/to/EPM2LOG.BIN /path/to/hello.src
```

Example output on the emulator log from step 3:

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

`SHOT` fails on the emulator log because the emulator takes no photos, so `script read` exits with status 1. On a real camera, a recorded `iso_frame` event passes `SHOT` and exits with status 0.

## Advanced recipes

Once you know the basic workflow, use these patterns for menu navigation, destructive screens, Myset tests, USB-scheduled runs, and screen captures.

### Find a menu route

Write the route as `key` lines and run `epm2mod script check`. Open `shots/op-NNN-OFFSET.png` in the run folder to see the screen before each operation:

- From live view, **MENU** opens the top menu, and **RIGHT** then **OK** enters Shooting Menu 1.
- Always start menu routes from live view because `script check` verifies menu-history independence across two starting states.
- Use `set` before opening Off/On pickers when the setting is validated because pickers open on their current value.

For full emulator menu crawls, see [emulator/boot/README.md](../../emulator/boot/README.md).

### Allow a destructive screen

To allow a test to reach a screen in `data/cam/script-screens.json`, list its exact name in `changes`:

```text
changes  Reset/Myset, Myset1 (Set, Reset); Myset banks; settings
```

The check walks to each screen in the emulator once per firmware image and keeps the frame hashes in `build/emu/state`. It refuses a walk that ends on its start screen or on another walk's screen. When menus change, inspect the PNG at each walk's end.

### Test Mysets and pictures

See [myset40.src](../../gen/card-runner/tests/myset40.src) for a full example that saves and loads all four Mysets and runs an ART BKT shot. Put a look pack (`EPM2LOOK.BIN`) on the card when testing **Load Looks** and mark photo-dependent expectations with `camera`. Always add a `wait` after shutter presses so camera writes complete before any `get` or `set`, because the card runner does not wait for the shot. The cable runner also waits after each shutter release until the shot is recorded, for at most 150 s.

### Read and compare values after the run

The camera has no branches and no variables. `get ID as NAME` records a value that `epm2mod script read` compares after the run so you avoid manual preconditions:

```text
  get 43 as START
  ...
  expect get 43 == START [C8]
  expect value M1 != START [C4]
```

`set` accepts numeric constants only, not saved names.

### Start a run with no key

You can start one run over USB without pressing a menu key. Builds from `myset-panel-6` onward support this feature. For the steps, see the [`run_script`](recipes.md#run_script) recipe.

Before you send [data/cam/script-arm.txt](../../data/cam/script-arm.txt), connect the camera in USB mode Storage with the card's disk ejected. The file checks the build label (the firmware date on the camera's Firmware screen) and verifies that `EPM2CMD.BIN` is on the card. It sets the USB mode to Storage and writes `2` to setting 448. At the next start, the run begins about 3 seconds after live view opens. Before the first step, the camera sets setting 448 back to `1` and saves the settings, so the following start is normal. After the run, [data/cam/script-after.txt](../../data/cam/script-after.txt) puts the USB mode back, prints setting 448 and sets it to `1`, and checks that `EPM2LOG.BIN` exists. A unit test fails if the build label in `script-arm.txt` differs from the pinned build's label.

### Copy the screen to the card

Version 4 scripts can dump display memory to up to eight card files (`EPM2S<n><part>.BIN`, `n = 1..9`) using `shell file memdump`, verified on camera on 2026-12-09 on [myset-panel-4.src](../../gen/card-runner/tests/myset-panel-4.src). Send `shell file cd /` first. `epm2mod camera` refuses these commands in USB mode Storage because the screen is blank there.

| Part | Command | Contents |
|---|---|---|
| A | `shell file memdump EPM2S1A.BIN be1f4200 2150400` | Three display planes (2 pages each: menus/icons, shade, AF frames) |
| B | `shell file memdump EPM2S1B.BIN 605afaf4 1184` | Palettes for the first two planes |
| D | `shell file memdump EPM2S1D.BIN be016000 883200` | The last still picture behind a menu, and its source 720 × 480 JPEG |
| E | `shell file memdump EPM2S1E.BIN bd73e000 3145728` | Two pages of the video plane, one of which the screen shows |
| F | `shell file memdump EPM2S1F.BIN 60505f40 512` | Display driver state |
| C, G, H | See `file memdump` in the [camera shell reference](../reference/camera-shell.md#file) | Diagnostic tables not needed for screenshots |

Convert parts A and B to menu PNGs:

```sh
uv run python tools/grab2png.py /path/to/EPM2S1A.BIN /path/to/EPM2S1B.BIN /path/to/out
```

Convert parts A, B, and D (plus E and F if present) to full composited PNGs:

```sh
uv run python tools/shot2png.py /path/to/folder 1 /path/to/shot-1.png
```

**Keep dumped files and resulting PNGs out of git** (save them in git-ignored `build/`) because they contain Olympus background images. Each dump filename can be written only once per run.

## Reference

This section documents the source syntax, binary format, limits, exit statuses, safety filters, and Debug Log events used by camera scripts. For setting IDs, see the [settings table](../reference/camera-shell.md#settings).

### Source statements

`#` starts a comment except inside `shell` or `expect answer` lines. Numbers are decimal or `0x` hexadecimal.

| Line | Meaning |
|---|---|
| `test NAME` | Test name printed by every command |
| `build NAME` | Target build name (must match the pinned build or `--build NAME`) |
| `criteria ID ...` | Acceptance criteria (compile fails if any ID has no `expect` or an `expect` names an undeclared ID) |
| `changes NAME; NAME` | Allowed side effects: named screen from `data/cam/script-screens.json`, `Myset banks`, `settings` |
| `pace SECONDS` | Delay after each `key` press (default 0.3 s; menu routes usually use 0.6 s) |
| `require ID == VALUE [IDS]` | Precondition `get` and `expect` before the first step |
| `step "TITLE"` | Starts a step (its first operation must leave a log record, not `wait`) |
| `camera-only "REASON"` | Marks the start of camera-only steps skipped by emulator replay (allowed once; required before playback key presses) |
| `walk NAME` | Only for `epm2mod.camrun`, the Python module that plays a script over the cable (no command uses it), and only after `camera-only`: take a menu path. `raw-data-edit` goes from live view by the Playback Menu (Edit, Sel. Image) to RAW Data Edit's list of the card's last picture, because OK in playback opens the USB screen while the cable is in. The card file has no walk, so `script stage` refuses a script with one |
| `key K ...` | Press and release each key (`OK`, `UP`, `DOWN`, `LEFT`, `RIGHT`, `MENU`, `INFO`, `FN`) |
| `down K`, `up K` | Shutter half-press (`HALF`) or full-press (`FULL`) press or release |
| `wait SECONDS` | Wait 0 to 60 s (millisecond resolution) |
| `set ID VALUE` | Write setting to both current and stored banks |
| `set ID VALUE current` | Write setting to current bank only (lost at next mode change) |
| `get ID` | Read current setting value |
| `get ID as NAME` | Read setting and bind to `NAME` for later `expect` comparisons |
| `shell LINE` | Send 1 to 127 printable ASCII characters to U_SHELL |

`U_SHELL` is Olympus's name for the camera's text shell. The lines `test`, `build`, `criteria`, `changes`, `step`, and `camera-only` add no operation to the compiled file.

### Checks

`epm2mod script read` judges these lines and `require` lines from the Debug Log after the run, where `OP` is `==`, `!=`, `>=`, or `<=`. The GUI state is a screen number: `0x5100` is live view, and `0x5701` is a menu or the top menu.

| Check | Arguments | Reads | Passes when |
|---|---|---|---|
| `expect get ID OP VALUE` | Info id, and a number or saved `NAME` | `cmd_val` from its own `get` | The comparison evaluates to true |
| `expect value NAME OP VALUE` | Saved name, and a number or another saved name | The saved values | The comparison evaluates to true |
| `expect state OP VALUE` | GUI state | `at.state` of the next `cmd_op` | The comparison evaluates to true |
| `expect cursor OP VALUE` | `tab * 256 + row` | `at.tab`, `at.row` | The comparison evaluates to true |
| `expect ret OP VALUE` | Decimal | Return code of the last `shell` step | The comparison evaluates to true |
| `expect answer /REGEX/` | Regular expression | First 96 bytes of the last `shell` answer | The text matches |
| `expect event NAME [FIELD OP VALUE ...] [count OP N]` | An event from the Debug Log dictionary and its fields | Events from the step | Enough events match (`count` defaults to at least 1) |

End a check with the criteria it proves in optional brackets, such as `[SET]`. When the emulator cannot meet the check, add `camera` after the brackets so `script check` skips it. A criterion is `FAIL` if any check fails, `NO RECORD` if none fail and one has no record, and `PASS` otherwise.

### Compiled operations

The binary layout is a 12-byte header (`{"EPC", 2, u32 checksum, u16 op_bytes, u16 op_count}`) followed by packed operations:

| First byte | Operands | Source | Camera action | Debug Log records |
|---|---|---|---|---|
| 0x00 to 0x07 | none | `key` OK, UP, DOWN, LEFT, RIGHT, MENU, INFO, FN | Posts key press/release (`0x7E880EFF`) then waits `pace` | `cmd_op` before each key |
| 0x30 | u16 ms | `wait` | Sleeps | None |
| 0x31 | u16 ms | `pace` | Sets post-key delay | None |
| 0x32 | u16 id, u16 value | `set` | Calls `0x7E67F882` and `0x7E67FC78` | `cmd_op` |
| 0x33 | u16 id, u16 value | `set ... current` | Calls `0x7E67F882` only | `cmd_op` |
| 0x34 | u16 id | `get`, `expect get` | Calls `0x7E67F822` | `cmd_op`, then `cmd_val` with the current value |
| 0x80 + n | n chars | `shell`, `down`, `up` | Waits for idle card (up to 30 s), executes shell line, captures answer | `cmd_op`, `cmd_val` (the answer length), then `cmd_data` (the first 96 bytes) |

The build checksum starts at `h = build_seed + byte_at_0x7EC1C7C0` (`0x54` standard, `0x3E` Disable IBIS) and iterates `h = h * 33 + byte` from offset 8 to EOF.

### Limits

| Item | Limit |
|---|---|
| `EPM2CMD.BIN` | 2,048 B maximum |
| Shell line | 127 characters |
| Setting ID and value | 0 to 65,535 (unsigned) |
| Single `wait` | 60 s |
| Logged shell answer | First 96 bytes |
| Wait for live view at start | 120 s |
| `EPM2LOG.BIN` | 4 MiB maximum |
| Buffered records | Flushed to card every 128 records |

### Status numbers

The `cmd_end` record carries the exit status printed by `epm2mod script read`. Zero operations execute unless status is `0`:

| Status | Meaning |
|---|---|
| 0 | Every operation ran |
| 2 | A shell line matched the on-camera denylist |
| 3 | `EPM2CMD.BIN` not found in card root |
| 4 | File exceeds 2,048 B |
| 5 | Live view did not open within 120 s |
| 6 | Console capture busy or out of memory |
| 7 | File unreadable or shorter than header |
| 8 | Invalid format or malformed operation |
| 9 | Build checksum mismatch (re-stage for the installed build and variant) |

### On-camera denylist

The camera rejects any shell line starting with these prefixes with status 2 (see `data/cam/script-deny.json` for reasons):

| Kind | Prefixes |
|---|---|
| Shell line | `flash`, `bas`, `:`, `shell`, `file f`, `file rm`, `file meml`, `prm s`, `prm cl`, `prm e`, `prm f`, `disp tp` |
| After `sdk api ` | `F07`, `F10`, `N10`, `O14`, `G01`, `J05`, `i0`, `l09`, `l1`, `k0`, `q` |

### What script check refuses

`epm2mod script check` exits with status 1 and prints each failure:

| Refusal reason | Allowed by |
|---|---|
| Shell line fails computer validator or matches denylist | Nothing ([adding a command](../reference/camera-shell.md#adding-a-command)) |
| Run ends with non-zero status or emulator faults | Nothing |
| Run reaches a screen in `data/cam/script-screens.json` | Naming that screen in `changes` |
| Card file other than `EPM2LOG.BIN` changes (new `DCIM` photos and `EPM2S[1-9][A-I].BIN` captures allowed) | Nothing |
| Operation writes setting 448 (the runner's own flag) | Nothing |
| Myset bank changes | `changes Myset banks` |
| Stored setting differs at end of run | `changes settings` |
| Camera fails to reboot cleanly with the stored settings | Nothing |
| First two runs produce different screens (menu-history dependence) | Nothing |
| Non-`camera` expectation fails on emulator log | Nothing |

### Debug Log records

Decode logs with `uv run epm2mod log decode /path/to/EPM2LOG.BIN`:

| Event | Fields | When emitted |
|---|---|---|
| `cmd_arm` | `state`, `what` (`1` armed, `2` not armed: already active, `3` not armed: On at initial GUI state, `4` armed via setting 448 in `myset-panel-6` dictionary only) | Runner triggered |
| `cmd_armrun` | `stored` (`1` cleared), `save` (`0` saved) (`myset-panel-6` dictionary only) | Before `cmd_start` of a USB-scheduled run |
| `cmd_start` | `size`, `stamp` (the build checksum) | Valid `EPM2CMD.BIN` loaded and build checksum matched |
| `cmd_op` | `op.offset`, `op.code`, `at.state`, `at.row`, `at.tab` | Before each key, set, get, or shell op (not `wait`) |
| `cmd_val` | `op.offset`, `op.length`, `value` | After `get` or `shell` (missing `cmd_val` means shell line did not return) |
| `cmd_data` | `text0`, `text4` | 8-byte chunks of shell answer after `cmd_val` |
| `cmd_end` | `end.status`, `end.offset`, `state` | Run ended before final flush and end signal. The end of the run |
| `cmd_shown` | `presses`, `state` | After `cmd_end` on `runner-end` and later: the MENU presses back to live view and the GUI state at the end. No walk to the Firmware screen when `presses` is `8` (no live view) or `9`. From `card-runner-end-7`, `9` means that the mode screen did not open or its SETUP was not reached. Before it, `9` means a mode other than P, A, S or M |

## Architecture

Use this reference if you modify the compiler, emulator check, or on-camera runner. The tables below map each component to its source file and show how a script moves from your editor to `epm2mod script read`.

| Part | Location | Role |
|---|---|---|
| Source | your `.src` file | Steps, operations, `expect` lines, and acceptance criterion IDs |
| Compiler | `cli/src/epm2mod/camscript.py` | Parses source text and encodes each operation as 1 to 128 bytes |
| Table file | `data/cam/script.json` | Shared opcodes, key table, magic, and size limit read by both `gen/card-runner/mkspec.py` and the compiler |
| Binary file | `EPM2CMD.BIN` in card root | 12-byte header plus operations (2,048 B maximum) |
| Build checksum | 4 bytes in header | Checksum seeded with a value unique to the build and variant. The camera runs a script only when its checksum matches (`epm2mod script stage` computes it) |
| Computer validator | `data/cam/allow.json`, `NEVER` in `cli/src/epm2mod/camshell.py` | Validates every shell command and setting value before staging |
| On-camera denylist | `data/cam/script-deny.json` compiled into firmware | 23 command prefixes refused by the camera regardless of checksum |
| Emulator check | `epm2mod script check` (`scriptlab.py`, `emulator/script-replay.mjs`) | Replays the compiled binary in the emulator three times and rejects unsafe scripts |
| Destructive-screen list | `data/cam/script-screens.json` (the walks; `epm2mod script check` makes the frame hashes once per firmware image) | Ten screens one **OK** away from formatting, resetting, overwriting a Myset, pixel mapping, or Firmware screen |
| Staging | `epm2mod script stage` | Validates, replays in emulator, and writes checksummed `EPM2CMD.BIN` to a card folder |
| Execution | **Run Custom Script** in Custom Menu J (**Run EPM2CMD.BIN** on `runner-2`) | Runs once per scheduled start when live view opens |
| Log output | `EPM2LOG.BIN` | Records one `cmd_op` before each operation and flushes to the card during the run |
| Reader | `epm2mod script read` | Prints transcript and per-criterion results (exit 0 when all pass) |

Workflow stages:

| Stage | Command or action | Output |
|---|---|---|
| 1. Write | Text editor | `hello.src` |
| 2. Check | `epm2mod script check hello.src` | PASS or REFUSED plus emulator screenshots |
| 3. Stage | `epm2mod script stage hello.src CARDDIR` | Checksummed `CARDDIR/EPM2CMD.BIN` |
| 4. Run | Set **Run Custom Script** to **On** and press **MENU** to live view | `EPM2LOG.BIN` on card; the camera opens the Firmware screen at the end (three half-presses before `runner-end`) |
| 5. Read | `epm2mod script read EPM2LOG.BIN hello.src` | Per-criterion results (exit 0 on full pass) |

## Limits and safety

Review these constraints before you write a script, run it on hardware, or ship a build. They are grouped by when you encounter them.

**Writing and staging a script**

- **On-camera denylist scope.** The camera checks only shell command prefixes. It does not inspect key presses or `set` values, and it does not stop `sdk api` settings resets or Myset writes. Only `epm2mod script check` prevents a script from navigating to Format or Reset and pressing **OK**, so never edit a staged `EPM2CMD.BIN` by hand.
- **Validated setting values.** A wrong stored value stopped start-up in the emulator (ISO BKT = `0`, see `experiments/2026-12-08-runner-2/NOTES.md` §2). Add new values to `data/cam/allow.json` only with emulator evidence.
- **Variant-specific staging.** Standard and Disable IBIS images have different Shooting Menu 2 layouts. Always stage for the exact variant installed on the camera, or status 9 refuses the script.
- **No camera variables.** A script has no branches and no variables on the camera. `get ID as NAME` is evaluated by `epm2mod script read` after the run.
- **Remembered state.** The camera keeps values that a script did not set, such as the RAW Data Edit cursor (`527`) and menu help (`433`). Set each value that a step needs at the start of the script.

**Camera behavior during a run**

- **AF Mode needs a mode change.** A `set` of AF Mode (`291`) takes effect only after the script changes the shooting mode and changes it back. On run 3 of `myset-panel-10`, the writes alone left S-AF on.
- **Autofocus in dim light.** In a dim room, S-AF can refuse the shutter release and the run takes no picture. Write MF and change the mode before each shot.
- **No touch.** A script presses keys only. Test touch by hand after the run ([release test notes](../../experiments/2026-12-09-release-test/NOTES.md), section 7).
- **Myset writes are real.** A script that saves or resets a Myset overwrites the Myset on the camera. Run 1 of the release test leaves four test Mysets saved ([release test notes](../../experiments/2026-12-09-release-test/NOTES.md), section 9).
- **Settings outside the script.** The arm scripts set USB Mode (`82`) to Storage, and the runner sets Debug Log On. Over the cable, put the camera back yourself: take a snapshot with `epm2mod camera snapshot` before the run, and give it to `epm2mod camera restore` after it.
- **End signal.** Before `runner-end`, the runner presses the shutter button halfway three times after every run, including after a refusal, and a script cannot turn this off ([runner-2 notes](../../experiments/2026-12-08-runner-2/NOTES.md), section 3.1). From `runner-end` onward, the run ends on the Firmware screen instead.
- **Interrupted runs.** If the camera stops responding during a run, remove and reinsert the battery and decode `EPM2LOG.BIN` to see the last logged operation.
- **Cases not measured on a camera.** Three cases have not been measured on hardware: a refused script (status 2 to 9), a run cut short, and a start with **Debug Log** **Off**.

**After the run and recovery**

- **Debug Log after USB.** After a USB session, the camera writes no log until you switch it off and on. Switch the camera off and on before a hand test that needs the log, as the taps after the `myset-panel-13` run left no record this way ([record](../release-tests/myset-panel-13.md)).
- **Clean up and recovery.** Delete `EPM2CMD.BIN` from the card when finished. To go back from a runner build, flash `runner-2` or stock firmware ([install.md](../user/install.md)).
- **Release guard.** `epm2mod release check` refuses any build with `"developer_tool": true` unless you pass `--developer-tool`.
- **Open questions from screen dumps.** The cause of `NO_FAT_CHAIN ??` lines before `status = 0x0000` is unknown. The screen shows a video page, not buffer `0xBE016000`, and the frame colors come from the firmware ([camshot.py](../../cli/src/epm2mod/camshot.py)).
