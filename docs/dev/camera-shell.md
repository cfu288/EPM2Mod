# The camera shell

The E-PM2's firmware has a command shell for its makers. A computer can run its commands over the USB cable, and
`epm2mod camera` does that from a guarded list. This page explains the shell and the tool. It also says when to use
each command and what each one prints. The research behind it is in
[experiments/2026-12-07-sdk-api/NOTES.md](../../experiments/2026-12-07-sdk-api/NOTES.md). The command-line
details are in [cli.md](../reference/cli.md#epm2mod-cam).

Evidence labels follow the project's rule. **Camera** means seen on the owner's E-PM2. **Lab** means seen in the
emulator's boot lab (stock firmware 1.6 in P mode with a test card and no lens). **Code** means read in the firmware's
bytes. **Inferred** and **unknown** say what is not yet shown.

## The big picture

The shell is U_SHELL, the firmware's user shell. It reads one line of text, finds the command family by its first
word and runs it. It prints its answer as console text. `help` lists its 54 families (camera). Each family has
sub-commands. For example `app` reads and sets the application's settings and posts key events. `prm` reads the
parameter store. `file` works on the card. `sdk` holds the SDK test commands.

The family `sdk` has the sub-command `api`. Its 636 commands are thin test wrappers over the camera's API
objects. A wrapper parses decimal arguments and gets an API object. It makes one call and prints the result by name.
Five wrappers were read in the code, and the rest are inferred to be alike. The GUI calls the same objects. So `sdk api l06` shows the counters through the
same function the camera uses. The commands come in 45 groups, one per API class. A group is named by a letter and a
number (`A21`, `l06`).

Why the shell is in the firmware is inferred. Its commands drive the shutter and the sensor. They also drive the lens and the
factory adjustment steps. The USB side is the factory PTP responder ADJ. So the makers used it for factory tests
and adjustment. No setting or password guards it (code).

A line reaches U_SHELL in one of four ways.

```text
 computer: epm2mod camera ─┐
                        │ USB, camera in USB mode Storage
                        │ PTP inside Olympus SCSI commands 0xC0-0xC4
                        ▼
                 ADJ (factory PTP responder)
                 op 0x902B sub-op 15: run a line ──┐
                 op 0x902A sub-op 47: read text ◄┐ │
                                                 │ ▼
 emulator: sdkrun.mjs ──── serial console ───► U_SHELL parser (0x7E503CB7)
 planned: EPM2CMD.TXT ─── card runner ──────►   │ app  prm  file  lens  pwr  sdk api ...
                                                 │
                                   16 KiB capture of the console text
```

1. Over **USB** (camera), the camera must be in USB mode Storage. The computer sends PTP operations wrapped in the
   Olympus SCSI vendor commands 0xC0 to 0xC4, as libgphoto2's Olympus wrapper does. OpenSession comes first. Op
   0x902B with parameters 15 and 1 runs one line of up to 127 characters and captures its console text. Op 0x902A
   with parameter 47 sends the text back, at most 16,383 bytes. CloseSession ends the session.
2. In the **emulator** (lab), `experiments/2026-12-07-sdk-api/scripts/sdkrun.mjs` types lines into the boot lab's
   serial console.
3. Through the **serial console** (code), the firmware reads a console port. Which pads carry it is unknown.
4. From a **card file** (planned), a Custom Menu row would run the lines of `EPM2CMD.TXT`
   ([CARD-RUNNER.md](../../experiments/2026-12-07-sdk-api/CARD-RUNNER.md)).

This project uses the shell for four jobs. It reads runtime state that once needed a RAM search. It takes a
snapshot of the settings and counters before and after a flash. It copies a memory range to the card and reads it
back. It runs the parts of a lab test that need no hands.

## What works over USB

| Over USB Storage | Result | Evidence |
|---|---|---|
| Run a shell line and read its answer | Yes | Camera |
| Read and set a setting by info id | Yes. ISO was set to 200 and back | Camera (camera-1) |
| Read state: counters, versions, battery, task states, the settings table | Yes | Camera (camera-2) |
| Read memory | Yes, through `file memdump` to a card file and `file rawread` back | Camera (camera-2) |
| Read the lens identity | Yes: id, serial number, lens firmware | Camera (camera-3) |
| List the card's files | Yes, through `file ls -l` | Camera |
| Press keys | No. `app key m` changed nothing on the monitor | Camera (camera-1) |
| Shoot | No. The application has no card and no PTP capture operation exists | Camera for the card state, code for the operations |
| Read a lens data block | No. `lens data lens 255` timed out the USB session | Camera (camera-3) |
| Print more than the capture | No. `app show modeinfo` (about 36 KB) timed out the USB session | Camera (camera-2, first try) |
| Copy a file | No PTP file read on this route. The card's disk can mount again after the session | Code; the mount is inferred |

In USB mode Storage the computer owns the card. So the application reads the card as unmounted
(`MOUNT_STATE_UNMOUNTED`) and has 0 shots left (camera). The monitor shows no live view. The shell still reads and
writes the card through its own file system (camera). Shots and key presses need the camera off the cable. The
card runner is the planned route for them.

## Safety

`epm2mod camera` checks every line of a script before it opens the USB session. A refused line stops the run before
anything is sent. A line with a `{NAME}` value is checked against the never-send list at once, and in full when the
value is filled in. When that later check refuses it, the run stops there. The lines before it were sent. Three
guards apply, in this order.

1. **The never-send list** in `cli/src/epm2mod/camshell.py` (`NEVER`). It wins over the allow-list.
2. **The allow-list** in [data/cam/allow.json](../../data/cam/allow.json). A line must match one of its patterns.
   The rule depends on the line's class, which the reference's Class column shows.
   - **READ and SHELL** lines only read. As a read-only exception they may take any argument their pattern
     accepts, and a sample of the arguments ran in the lab. For example, `app Get_CameraInfo` takes the 736 ids
     of `info_ids`. `file rawread` takes any sector or cluster: past the card's end the lab answered a status
     code and wrote nothing. `file cd` takes only `/`, because memdump writes into the shell's folder.
   - **SETTING, KEY and CARD** lines write or press. They take only values that ran in the lab, and each line's
     evidence names the lab record. A setting may also go back to a value that this camera answered to the Get of
     the same store earlier in the run. `file memdump` has one fixed form with the lengths of `memdump.lengths`. Its
     range lies in the RAM the lab read. A screen grab has eight more forms for the files `EPM2S1A.BIN` to `EPM2S9H.BIN`. Each
     part (A to H) has one address and one length. A file is written once in a run. Only a card runner
     script may write them: `epm2mod camera` refuses them over the USB cable, where the screen is black.
3. **The PTP guard** sends only four operations: OpenSession and CloseSession, op 0x902B with 15 and 1 and op 0x902A
   with 47.
   Every other operation raises an error before a byte goes out.

The guard keeps its state per run: the shell's folder, the memdump and the values read. So two runs in one camera
boot can each write a memdump, which one run refuses. Playback (key 135) and magnify (key 10) are on the
never-send list. After a playback press the lab faulted and answered no further line, and magnify after playback
stopped the lab's shell.

The guard checks each line, not what a sequence of lines does. A script of allowed keys can walk the camera's
menus and change any setting they hold, or make the camera write a card file. Over USB Storage the camera ignored
keys (camera-1), so this matters for the planned card runner.

The card runner accepts the lines that `epm2mod camera` sends, minus its own refusals.

- No setting value read earlier in the run: only the values of `settings`.
- No `file memdump`.
- No key but the shutter halves and Fn.
- No write of its own row Run EPM2CMD.TXT (setting 448).

Over USB `app Set_CameraInfo 448 0` arms one run. The run starts when live view next shows. A script cannot arm the
next run itself.

The never-send list is generated from `NEVER`.

<!-- BEGIN GENERATED: cam-never -->
| Refused lines (regular expression) | Why |
|---|---|
| `^file (memload\|mount\|umount\|format\|rm\|rmdir\|mkdir\|chmod\|perf\|chdev)\b` | memload copies a card file into any RAM address with no check; the others format the card, remove or change files and folders, unmount the card or switch the medium |
| `^file memdump(?! EPM2MEM\.BIN [0-9a-f]{8} \d{1,4}\Z)(?! EPM2S[1-9][A-H]\.BIN [0-9a-f]{8} \d{3,7}\Z)` | memdump writes a card file and replaces a file of the same name; only the forms of the allow-list are sent |
| `^(rec (write\|dump)\|play (yc\|load))\b` | rec writes memory or image data to card files; play decodes or loads a picture into raw memory addresses |
| `^sdk api (F07\|F10\|N10\|O14\|B12\|B13\|B19\|B20\|G01\|J05\|i0[12]\|j01\|k0[12]\|l09\|l1[01]\|A0[12]\|q)` | F07 formats the card, F10, N10 and O14 erase pictures, B12 and B13 reset the settings, B19 and B20 overwrite a Myset, G01 runs pixel mapping, J05 calibrates the level, i01 and i02 run a self adjustment, j01 starts the life test, k01 and k02 store or erase a BASIC script in flash, l09 clears the damage record, l10 and l11 update the firmware, A01 never gives the shell back, A02 powers off, the q group drives tasks, timers and raw memory copies |
| `^prm (setval\|setstr\|set_def\|clear\|psave\|pload\|erase\|fmem)` | writes, clears, erases or reloads the parameter stores; some of them are kept in flash |
| `^flash` | reads and writes the flash memory that holds the firmware and the stored settings |
| `^:` | a bare colon switches the console to the S_SHELL pass-through, outside the guarded shell |
| `^(bas\|shell\|pwr off\|pwr standby)\b` | bas stores BASIC programs in flash; shell enters the memory monitor and does not give the prompt back; pwr off and pwr standby stop the camera |
| `^mcon if (standard_reset\|full_reset\|save_\|clear_)` | resets all settings, or writes or clears a Myset bank |
| `^(app key (zu\|q)\|ui key skey (10\|135) [01]\|app evstat 20[01]00(0a\|87))\Z` | playback (key 135) faulted the lab, so the next line got no prompt; magnify (key 10) after playback stopped the lab's shell |
<!-- END GENERATED: cam-never -->

### Adding a command

1. Run the line in the lab in a fresh boot. Check that the prompt comes back, that no setting changed
   (`app tool getmodeinfo` before and after) and that nothing was written to the card.
2. Give its row in [data/cam/family.tsv](../../data/cam/family.tsv) a class, the evidence and a `tool_line`. Only
   the classes `READ SHELL SETTING KEY` qualify. The one memdump form qualifies too.
3. Add the entry to `lines` in `data/cam/allow.json` with every field (see the next list). Run
   `uv run epm2mod repo generate`.
4. Run it on the camera in a script of its own first. A line that fails only on the camera goes to class HANG in
   `family.tsv` and leaves the allow-list, as `lens data lens <n>` did. Add it to the refused lines of
   `cli/tests/test_camshell.py`.

Each entry of `lines` has these fields. A test checks that every entry has them.

| Field | What it holds |
|---|---|
| `line` | The pattern. Placeholders such as `<info>` are defined in `camshell.placeholders` |
| `class` | READ, SHELL, SETTING, KEY or CARD |
| `what`, `evidence` | The effect and its evidence, as in `family.tsv` |
| `args` | Each argument: `name`, `type` and `range` |
| `why` | What the firmware has the command for, or "unknown" |
| `use` | When to use it in this project, or "unknown" |
| `output` | What it prints |
| `example`, `example_source` | A short answer from a run, and "camera" or "lab" with the date |

`sdk_examples` holds the use and a camera answer of the `sdk api` queries that ran on the camera.

## Set up

These steps ran on the owner's Mac with the camera on 2026-12-07: `camera snapshot` and a four-line `camera run`.

1. Use uv 0.13 or later: the repository pins a Python release that older uv versions cannot install (uv 0.9.7
   failed on the Mac; `uv self update` fixed it).
2. In the checkout's root folder, run `uv sync --extra usb` once as yourself without `sudo`. It installs the
   USB backend (pyusb with a bundled libusb) next to the dev tools.
3. Connect the camera and switch it on. On its USB screen choose **Storage**.
4. Eject the card's disk on the computer (in Finder on a Mac). Otherwise OpenSession answers 0xA000 and the tool
   cannot use the session (camera-3, first try).
5. On macOS run the command as `sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync epm2mod camera ...`. Only root
   may take the mass-storage interface from macOS. `--no-sync` keeps root from changing the environment, and
   `PYTHONDONTWRITEBYTECODE=1` keeps root from writing `__pycache__` folders into it. Without them a later
   `uv sync` fails with Permission denied. When `sudo` cannot find `uv`, write
   `sudo env PYTHONDONTWRITEBYTECODE=1 "$(command -v uv)" run --no-sync ...`. The transcript and the snapshot file
   belong to root. To make them yours, run `sudo chown "$USER" FILE`.
6. If an earlier sudo run already left root's files in the environment, run `sudo chown -R "$USER" .venv` in the
   checkout's root folder.

Linux was not tried with the camera.

## Using `epm2mod camera`

### camera run

To check a script and see what it would send, run it with `--dry-run`. It sends nothing.

```sh
uv run epm2mod camera run /path/to/script.txt --dry-run
```

To run it on the camera, leave out `--dry-run`. The transcript goes to `/path/to/script.log`, or to the file of
`--out FILE`.

```sh
sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync epm2mod camera run /path/to/script.txt
```

### camera snapshot

A snapshot saves the settings and counters. It also saves the battery, lens and adapter values.

```sh
sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync epm2mod camera snapshot /path/to/before.json
```

### camera diff

To compare two snapshots, use `diff`. Each changed value prints on one line, with the setting's name where
`allow.json` has one. The exit status is 1 when they differ. With `--json`, the lines are the list `differences`.

```sh
uv run epm2mod camera diff /path/to/before.json /path/to/after.json
```

A snapshot sends these 7 lines.

```text
pwr vbat
pwr level
pwr tmp
sdk api l06
lens confdata lens
lens confdata adapter
app tool getmodeinfo
```

| Key of its JSON | Holds |
|---|---|
| `settings` | Each info id and its values |
| `counters` | The counters of `l06` |
| `battery`, `lens`, `adapter` | The values of those lines |
| `answers` | The raw text of each line |

When the settings table comes back without its last row `@E`, the snapshot is not written and the exit status is 6.

### The script format

One step per line. Blank lines are skipped. A line that starts with `#` is copied into the transcript.

| Step | What it does |
|---|---|
| `send LINE` | Sends one shell line and prints its answer |
| `expect REGEX` | Stops the run with exit status 1 unless the last answer matches |
| `save NAME REGEX` | Keeps group 1 of the match as `{NAME}`. REGEX must have a group. A later line may use `{NAME}` |
| `recall NAME` | Sets `{NAME}` to the value that a `save` of an earlier run kept. Each `save` also writes its value into a store, `--state` (default `~/.local/state/epm2mod/camera-saved`). The release test's `before-flow.txt` saves the settings this way, and `restore.txt` writes them back |
| `wait SECONDS` | Waits, at most 60 seconds |
| `until SECONDS /REGEX/ LINE` | Sends LINE every half second until its answer matches. It fails after SECONDS |

`send`, `expect` and `until` may use `{NAME}` after a `save` step sets it. A `{NAME}` that no earlier `save` sets
is a bad step. A name starts with a letter, so a quantifier such as `{8}` stays part of the regular expression. A
line with `{NAME}` is checked again after the value is filled in. This is a shortened camera-1.

```text
send sdk api l06
save release0 RELEASE +0x([0-9A-F]+)
send app Get_CameraInfo 6
save iso0 value:(-?\d+)
send app Set_CameraInfo 6 1536
send app Get_CameraInfo 6
expect value:1536\b
send app Set_CameraInfo 6 {iso0}
send sdk api l06
expect RELEASE +0x{release0}\b
```

| Exit status | Means |
|---|---|
| 0 | Every step passed |
| 1 | An `expect`, `save` or `until` step failed. The transcript says which |
| 6 | No USB backend, not root on macOS, no camera in USB mode Storage, a refused command or session, a line the shell answered with an error (its text is in the transcript), or a camera that stopped answering |
| 7 | A bad step or a refused line. Nothing was sent, unless the line held a `{NAME}` value: then it was refused during the run, and the lines before it were sent |

### When a line hangs

A line that does not answer within 5 seconds ends in a USB timeout. The command then stops with exit status 6 and
one line that says what to do. The transcript is written as the run goes, and `> LINE` is written before the line
is sent. So the last `> LINE` in the transcript is the cause. To recover, pull the cable and switch the camera off
and on. Then take the line out of the script, or move it to class HANG as above.

Two other errors mean the computer and the camera are out of step. Both stop with exit status 6.

| Error | What to do |
|---|---|
| OpenSession → 0xA000 | The computer still has the card's disk mounted. Eject it and run again |
| The status block has the tag of another command, or a PTP answer was too short | Pull the cable and switch the camera off and on. If the card's disk is mounted, eject it. Then run again |

### The same script in the emulator

`experiments/2026-12-07-sdk-api/scripts/labreplay.py` runs a script in one fresh lab boot and writes the transcript
the camera would give. It applies the guard of `epm2usb.py`, the experiment's tool that `epm2mod camera` replaced. That
guard is a second copy of the rules that nobody keeps current, so check the script first with
`uv run epm2mod camera run /path/to/script.txt --dry-run`. The replay
needs the emulator (`uv run epm2mod repo init`), a P-mode state from `emulator/mkstate` and a card folder with the test
RAW of `emulator/testraw/`.

```sh
export E101_STATE=/path/to/state-p.json E101_CARD=/path/to/card E101_RTC=2026-12-07T12:00:00
uv run python experiments/2026-12-07-sdk-api/scripts/labreplay.py /path/to/script.txt /path/to/script-lab.txt
```

The lab has no lens, no sensor and no USB. Its battery, temperature and counters are constants. Use it to check a
script's lines and its card writes before a camera run.

## Recipes

These recipes use the cable only. [Developer recipes](recipes.md) adds the tasks that need keys or pictures.

### Snapshot the camera before and after a flash

1. Before the flash, run `sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync epm2mod camera snapshot /path/to/before.json`.
2. Flash the build and start the camera.
3. After the flash, run `sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync epm2mod camera snapshot /path/to/after.json`.
4. Compare them with `uv run epm2mod camera diff /path/to/before.json /path/to/after.json`.

A setting that changed is a setting the flash reset or the build touched. Expect `counters.USF` to go up. It rose
between sessions on the camera (0x704 to 0x705 to 0x707). USF is the dust reduction. It runs at start-up, so a
flash adds at least one (inferred). The battery values change too.

### Check that a flash took

The build label sits in the firmware at 0x7EBB2FEC as UTF-16 text (`%X.%X  EPM2Mod YYYY.MM.DD`, see
`data/specs/build-label.json`). This script reads it back. It ran on the owner's camera on 2026-12-08 and read `EPM2Mod 2026.12.22`.

```text
send file cd /
send file memdump EPM2MEM.BIN 7ebb2ffa 82
expect status = 0x0000
send file ls -l
save cls (\d+) +82 [^\n]*EPM2MEM\.BIN
send file rawread -c {cls} 0
expect 0000 \| 45 00 50 00 4d 00 32 00  4d 00 6f 00 64 00
```

Row 0 reads "EPM2Mod". Row 1 holds the date. `sdk api l05` gives USER 0x1600 for firmware 1.6 in either case.

### Read the shutter count

Send `sdk api l06`. RELEASE is the shutter count in hex (0x339E = 13,214 on the owner's camera). The other
counters are `STROBE CLEANING USF LIVEVIEW LIFE_TEST BLUR`, with USF the dust reduction. Their meaning is inferred
from their names.

### Read a setting by its id

Send `app Get_CameraInfo 6`. It prints `value:0` for ISO Auto. The ids that `allow.json` names are under `settings`.
To find the id of another setting, diff two `app tool getmodeinfo` answers around one menu change in the lab.

### Read the lens identity

Send `lens confdata lens`. It gives the lens id, serial number and firmware. With no lens they are 0 and empty.
`sdk api l05` adds LENS_CPU and LENS_CPU_COMM with a lens. Never send `lens data lens <n>`.

### Read the memory pools

Send `cam mem`. It prints the camera task's small and large pools. Compare it before and after a test.

### Dump a memory range

The camera-2 recipe. The range must lie in block 0's RAM (0x7E421020 to 0x7F1A0FE0). Its length is one that ran
in the lab. That is 16 B, 82 B or 256 B. A multiple of 512 B up to 4096 B also ran. The tool allows one dump per run, in the card's root.

```text
send file cd /
send file memdump EPM2MEM.BIN 7e47b368 256
expect status = 0x0000
send file ls -l
save cls (\d+) +256 [^\n]*EPM2MEM\.BIN
send file rawread -c {cls} 0
```

`file rawread` prints 512 bytes, so a range longer than 512 bytes needs `file rawread -c {cls} 1` up to 7. In the
lab, sectors 0 to 7 of the file's cluster held the 4096 bytes. The file
EPM2MEM.BIN stays on the card. A second card write in one lab boot once failed with status 0x1418 and removed the
file. That is why the tool allows one dump per run.

### Check that the card is not busy

Send `sdk api F20 2`. It prints `OLY_FALSE` when the card is not being written. To wait for it, use
`until 30 /OLY_FALSE/ sdk api F20 2`. `file dbginfo` prints `no job` under `fileclbk` when the file system is idle.

## Command reference

Every line that `epm2mod camera` may send, grouped by family. Generated from `data/cam/allow.json`, with the
power-off column of `data/cam/family.tsv`. A side effect of "RAM only" is gone after a power cycle. In the
evidence column V means verified, I inferred and U unknown. An example comes from a camera transcript when there
is one, else from the lab.

<!-- BEGIN GENERATED: cam-reference -->
### app

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `app evstat <keyword>` | KEY | `keyword` (hex, no 0x): 0x0200xxxx (press) or 0x0201xxxx (release) of a key in `keys` | Posts any event word to the application's event entry; the GUI's key path uses the same entry | Press or release one key by its event word, for keys `app key` has no letter for (the movie key, the shutter halves) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V code; V lab 2026-12-07: the press and release word of every key of `keys` reached 0x7E880F0C and gave the prompt back (results/uses/app_evstat_press_release.json) |
| `app show dbglvl` | READ | none | Shows the application's serial debug level (`app dbglvl` sets it) | Check the debug level before reading a trace | `debuglevel=` and the level in hex | none | V lab |
| `app show exec` | READ | none | Shows the application's function-execution slots and their semaphores | See whether the application is busy with a request after an action | 127 slots (`flag`, `funcno`, `packet_addr`), then the semaphore states | none | V lab |
| `app show imdfunc` | READ | none | unknown | unknown | the last request index, 127 slots (`flag`, `req_qname`, `com`, `packet_addr`), then the semaphore states | none | V lab |
| `app show hist` | READ | none | Shows the application's debug history | unknown | a header line; it was empty on the camera and in the lab | none | V lab |
| `app show evque` | READ | none | Shows the application's event queue: 300 slots and the last event words | See which events the application received last, after a key or a setting change | the queue's addresses, size and count, then each slot's event word (about 5 KiB) | none | V lab; V lab 2026-12-07 s10 (fresh boot): 5,276 B of console text, card writes 0 |
| `app Get_CameraInfo <info>` | READ | `info` (decimal): one of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists | Reads a setting's current value through the getter the GUI uses (0x7E67F822) | Read one setting by its info id before and after an action | `value:` and the value in decimal | none | V lab; V camera 2026-12-07 (camera-1: info 6) |
| `app Get_CameraUserInfo <info>` | READ | `info` (decimal): one of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists | Reads a setting's stored (user) value, the one a mode change brings back | Check that a setting will survive a mode change | `value:` and the value in decimal | none | V lab |
| `app Set_CameraInfo <setting>` | SETTING | `info` (decimal): an id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode); `value` (decimal): a value of `settings` for that id, or one this camera answered to a Get earlier in the run; no leading zeros | Writes a setting's current value through the setter the GUI calls (0x7E67F882) | Set ISO or Debug Log for a test, then set it back. Alone the value is lost at the next mode change | `value:` and the new value | the setting's value; a setting can lead to a card file (lab: Debug Log 1, then MENU, wrote EPM2LOG.BIN); after power-off: no (alone); with Set_CameraUserInfo as a menu change (I) | V lab 2026-12-07: every value of `settings` for 6 and 447, set and read back in both stores (results/uses/app_Set_CameraInfo_all_values.json); V camera 2026-12-07 for Set_CameraInfo 6 1536 (camera-1); V lab 2026-12-08 (iso-low-4, the P state): ids 111 (2, 100), 363, 406, 414-424, 469, 448 and 449 (0, 1), each value set and read back in both stores (experiments/2026-12-07-sdk-api/results/uses/settings-2026-12-08/), and the GUI writing 111 100 and 363 1 (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART BKT On) and 414 0 (ART BKT, Pop Art Off) in a menu diff of the 701 user values (experiments/2026-12-08-combined-1/NOTES.md on exp/combined-1); V lab 2026-12-08 (runner-2, by the card runner's set operation, which calls the same setter): ids 2 (0, 170), 9 (0, 1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1) and 111 (101), each set in both stores and read back, kept by a Myset, and the camera started again with them stored; 2 170, 85 31, 384 2 and 385 1 are values the GUI wrote by keys (experiments/2026-12-08-runner-2/NOTES.md sections 2 and 4); V lab 2026-12-08 (armed-1, Disable IBIS, typed on the lab's console in the PC sub-app after a plug): 448 2 set and read back in both stores, kept by the power-off of a pull, and the camera started again with it stored, started one run at its first live view and read 1 in both stores after it; with 448 = 2 the row shows no value and its picker opens on Off; 82 0 and 82 255 set and read back in both stores, the camera started again with 82 = 0 stored, and a plug then went to Storage with no selection screen (experiments/2026-12-08-armed-start/NOTES.md sections 3 and 5). On a camera: not run |
| `app Set_CameraUserInfo <setting>` | SETTING | `info` (decimal): an id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode); `value` (decimal): a value of `settings` for that id, or one this camera answered to a Get earlier in the run; no leading zeros | Writes a setting's stored (user) value; the GUI writes both values on a change | Together with `app Set_CameraInfo`, to make a change act like a menu change | `value:` and the new value | the setting's value; a setting can lead to a card file (lab: Debug Log 1, then MENU, wrote EPM2LOG.BIN); after power-off: power-off save (I) | V lab 2026-12-07: every value of `settings` for 6 and 447, set and read back (results/uses/app_Set_CameraInfo_all_values.json); V lab 2026-12-08 (iso-low-4, the P state): ids 111 (2, 100), 363, 406, 414-424, 469, 448 and 449 (0, 1), each value set and read back in both stores (experiments/2026-12-07-sdk-api/results/uses/settings-2026-12-08/), and the GUI writing 111 100 and 363 1 (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART BKT On) and 414 0 (ART BKT, Pop Art Off) in a menu diff of the 701 user values (experiments/2026-12-08-combined-1/NOTES.md on exp/combined-1); V lab 2026-12-08 (runner-2, by the card runner's set operation, which calls the same setter): ids 2 (0, 170), 9 (0, 1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1) and 111 (101), each set in both stores and read back, kept by a Myset, and the camera started again with them stored; 2 170, 85 31, 384 2 and 385 1 are values the GUI wrote by keys (experiments/2026-12-08-runner-2/NOTES.md sections 2 and 4); V lab 2026-12-08 (armed-1, Disable IBIS, typed on the lab's console in the PC sub-app after a plug): 448 2 set and read back in both stores, kept by the power-off of a pull, and the camera started again with it stored, started one run at its first live view and read 1 in both stores after it; with 448 = 2 the row shows no value and its picker opens on Off; 82 0 and 82 255 set and read back in both stores, the camera started again with 82 = 0 stored, and a plug then went to Storage with no selection screen (experiments/2026-12-08-armed-start/NOTES.md sections 3 and 5). On a camera: not run |
| `app key o` | KEY | none | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key and the same screen |
| `app key u` | KEY | none | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key |
| `app key d` | KEY | none | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key |
| `app key l` | KEY | none | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key |
| `app key r` | KEY | none | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key |
| `app key m` | KEY | none | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key and the same screen |
| `app key i` | KEY | none | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key and the same screen |
| `app key zd` | KEY | none | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key |
| `app tool getmodeinfo` | READ | none | Dumps every info id as one `@D` row: the id, the current value, the stored value and three more | The settings snapshot: `epm2mod camera snapshot` sends it. A diff of two dumps names the id a menu action changed | `@S`, 736 `@D` rows, `@E` (about 13 KiB) | none | V lab; V lab 2026-12-07 s10 (fresh boot): 13,115 B, 736 ids of console text, card writes 0 |
| `app tool getmodeconf` | READ | none | Prints the mode configuration in the same `@D` form | unknown | `@S`, a few `@D` rows, `@E` | none | V lab |

`app evstat <keyword>`, lab 2026-12-07:

```text
> app evstat 2001205
(an empty answer)
```

`app show dbglvl`, lab 2026-12-07:

```text
> app show dbglvl
debuglevel=00000000
```

`app show exec`, camera 2026-12-07:

```text
> app show exec
[0]flag=0, funcno=25[0x00000071], packet_addr=00000000
[1]flag=0, funcno=35[0x0000009e], packet_addr=00000000
[2]flag=0, funcno=15[0x00000022], packet_addr=00000000
[3]flag=0, funcno=35[0x0000009e], packet_addr=00000000
...
```

`app show imdfunc`, lab 2026-12-07:

```text
> app show imdfunc
imdfunc last point-> 00000011
[0]flag=0, req_qname=0x00000000, com=0, packet_addr=00000000
[1]flag=0, req_qname=0x0000000a, com=3, packet_addr=604629C4
[2]flag=0, req_qname=0x0000009e, com=3, packet_addr=00000000
...
```

`app show hist`, camera 2026-12-07:

```text
> app show hist
-- app debug history --
```

`app show evque`, camera 2026-12-07:

```text
> app show evque
-- api_eventque --
state event list 0x605a01f8
 start: 0x605a0ac0 281
 end  : 0x605a0ac0 281
 data : 0x605a01f8
 max  : 0x0000012c
 count: 0x00000000
   0 0x040d00b6
   1 0x040d00b5
...
```

`app Get_CameraInfo <info>`, camera 2026-12-07:

```text
> app Get_CameraInfo 6
value:0
```

`app Get_CameraUserInfo <info>`, lab 2026-12-07:

```text
> app Get_CameraUserInfo 6
value:0
```

`app Set_CameraInfo <setting>`, camera 2026-12-07:

```text
> app Set_CameraInfo 6 1536
value:1536
```

`app Set_CameraUserInfo <setting>`, lab 2026-12-07:

```text
> app Set_CameraUserInfo 447 1
value:1
```

`app key o`, lab 2026-12-07:

```text
> app key o
(an empty answer)
```

`app key u`, lab 2026-12-07:

```text
> app key u
(an empty answer)
```

`app key d`, lab 2026-12-07:

```text
> app key d
(an empty answer)
```

`app key l`, lab 2026-12-07:

```text
> app key l
(an empty answer)
```

`app key r`, lab 2026-12-07:

```text
> app key r
(an empty answer)
```

`app key m`, camera 2026-12-07:

```text
> app key m
(an empty answer)
```

`app key i`, lab 2026-12-07:

```text
> app key i
(an empty answer)
```

`app key zd`, lab 2026-12-07:

```text
> app key zd
(an empty answer)
```

`app tool getmodeinfo`, camera 2026-12-07:

```text
> app tool getmodeinfo
@S
@D0,0,0,0,0,0
@D1,2,2,2,2,0
@D2,-85,-85,-85,0,0
...
```

`app tool getmodeconf`, camera 2026-12-07:

```text
> app tool getmodeconf
@S
@D40,0,2
@D692,25,4
@E
```

### prm

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `prm getval <num>` | READ | `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab | Reads a prm tag, the firmware's store of parameters | Read a parameter the project knows by tag, for example 0x0db1 (the ship flag) | the tag's count and address, then each element in hex | none | V lab |
| `prm getstr <num>` | READ | `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab | Reads a prm tag as a string | unknown | `str = [` the string `]` | none | V lab |
| `prm getval_def <num>` | READ | `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab | Reads a prm tag's default value | Compare a tag with its default | `DV =` and the default in hex | none | V lab |
| `prm getstr_def <num>` | READ | `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab | Reads a prm tag's default string | unknown | `DS = [` the string `]` | none | V lab |
| `prm getdevice <num>` | READ | `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab | Reads which store holds a prm tag (CSV, CPRAM, BKRAM, FLASH, EEROM, MODE) | Find out whether a tag is kept over power-off before relying on it | `device =` and the store's number | none | V lab |
| `prm chkload` | READ | none | Prints the load state of each prm store | unknown | one short line per store | none | V lab |

`prm getval <num>`, lab 2026-12-07:

```text
> prm getval 0x0db1
Cnt:1(dec), Addr:603B4740(hex)
-- [0] = 00000000(hex)
```

`prm getstr <num>`, lab 2026-12-07:

```text
> prm getstr 3505
str = []
```

`prm getval_def <num>`, lab 2026-12-07:

```text
> prm getval_def 3505
DV = 00000000
```

`prm getstr_def <num>`, lab 2026-12-07:

```text
> prm getstr_def 3505
DS = []
```

`prm getdevice <num>`, lab 2026-12-07:

```text
> prm getdevice 3505
device = 5
```

`prm chkload`, lab 2026-12-07:

```text
> prm chkload
FlD
ElR
BlD
MlR
```

### take

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `take dbginfo` | READ | none | Prints the take (capture) sequence's state for the factory | Read the capture sequence's state and history after an action | blocks `--takeseq--`, `--takerdy--`, `--takepic--`, the record view and live bulb, each a list of hex fields (about 1 KiB) | none | V lab; V lab 2026-12-07 s10 (fresh boot): 1,066 B of console text, card writes 0 |

`take dbginfo`, camera 2026-12-07:

```text
> take dbginfo
--takeseq--
state		 00000000
ev_mask		 00000007
history		<14 >14 <19 >19 <26 >26 <01 [01 ]01 >01 <14 >14 <19 >19 <26 >26
		<01 [01 ]01 >01 <00 >00 [00 ]00
...
```

### cam

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `cam dbginfo` | READ | none | Prints the camera (imaging) module's state: status, power count, still phases, frame sync, events and semaphores | Read the imaging chain's state after an action | one block per source file of the module (`-[cam.c]-`, `-[cam_ev.c]-` ...), about 7 KiB | none | V lab; V lab 2026-12-07 s10 (fresh boot): 7,161 B of console text, card writes 0 |
| `cam mem` | READ | none | Prints the camera task's memory pools | Read memory-pool use before and after a test | the small and the large pool: blocks used, block size, area or bytes used | none | V lab 2026-12-07 s10: 361 B, card writes 0 |

`cam dbginfo`, camera 2026-12-07:

```text
> cam dbginfo
-[cam.c]-------------------
Status [00](IDLE)
CAM Power Count [00]
Packet Count [00]
...
```

`cam mem`, camera 2026-12-07:

```text
> cam mem
 === Small Memory ===
   Used Block          = 136
   Used Block Size     = 128
   Used Block Max Num  = 136
   Used Block Max Size = 128
   Area Size           = 29440
 === Large Memory ===
   Used Block          = 4
   Used Block Size     = 512
   Used Block Max Num  = 4
   Used Block Max Size = 512
   Used Size           = 6144
```

### rec

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `rec dbginfo` | READ | none | Prints the record threads and the record task's sub-states | Read whether a picture is still being recorded | 30 thread rows (id, address, state), then the main, prepro, image, view, ext, file and sound states | none | V lab; V lab 2026-12-07 s10 (fresh boot): 1,937 B of console text, card writes 0 |

`rec dbginfo`, camera 2026-12-07:

```text
> rec dbginfo
TH       id     addr     spf1      cid pv fr   resobj ps
01 00000000 00000000 00000000 00000000  0  0 00000000  0
02 00000000 00000000 00000000 00000000  0  0 00000000  0
...
```

### play

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `play info` | READ | none | Prints the playback frame table | unknown | a header and one row per frame (id, position, flag, picture number, names) | none | V lab |
| `play dbglv` | SHELL | none | Shows the playback debug and dump levels (with arguments it sets them; the tool sends it without) | unknown | `DbgLv:` and `DumpLv:` in hex | RAM only: a shell or debug state | V lab |

`play info`, lab 2026-12-07:

```text
> play info
  id    x    y   rx   ry   px   py  flag picno    pname    oname
0000 0000 0000 0000 0000 0000 0000 60475210 ----     0 -------- --------
0000 0000 0000 0000 0000 0000 0000 60475210 ----     0 -------- --------
...
```

`play dbglv`, lab 2026-12-07:

```text
> play dbglv
DbgLv: 00000000
DumpLv: 00000000
```

### lens

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `lens data lens` | READ | none | Without a value, lists the lens data blocks the driver keeps | Only to see the block list. With a value the line is refused: `lens data lens 255` timed out the USB session with a lens mounted (camera-3, 2026-12-07) | the usage text with the list of block numbers (0 to 33, 255 all) | none | V lab 2026-12-07 s10 (results/reference-lens-lab.txt): without a value it prints the usage text and the block list; card writes 0 |
| `lens confdata lens` | READ | none | Prints the mounted lens's identity from the lens driver | Read which lens is mounted: id, serial number and lens firmware | `LENS_INFO_CONFDATA`, then `id`, `serial_number`, `firm_version`; all 0 and empty with no lens | none | V lab; V lab 2026-12-07 s10 adapter too |
| `lens confdata adapter` | READ | none | Prints the lens adapter's identity | Read whether an adapter is mounted, and which | `ADAP_INFO_CONFDATA`, then `id`, `serial_number`, `firm_version` | none | V lab 2026-12-07 s10 |
| `lens fcslimitsw` | READ | none | Prints the focus limit switch state | unknown | `FOCUS LIMIT SW :` and the state in hex | none | V lab |
| `lens llpsw` | READ | none | Prints the LLPSW state (meaning not known) | unknown | `LLPSW :` and the state in hex | none | V lab |
| `lens pow` | READ | none | Prints the lens power state | Read whether the lens is powered. On the camera it read 0 with a lens and 1 without | `LENS POW :` and the state in hex | none | V lab |
| `lens polling` | READ | none | Prints the lens polling state | Read whether the driver polls the lens. On the camera it read 1 with a lens and 0 without | `LENS POLLING :` and the state in hex | none | V lab |

`lens data lens`, lab 2026-12-07:

```text
> lens data lens
usage:lens data lens [value]
 [value] : 000 : LENS_INFO_STATE
         : 001 : LENS_INFO_CHARACTER
         : 002 : LENS_INFO_CHARACTER_ZM
         : 003 : LENS_INFO_RESERVED
         : 004 : LENS_INFO_MAKERNOTE
...
```

`lens confdata lens`, camera 2026-12-07:

```text
> lens confdata lens
LENS_INFO_CONFDATA
id            = 0 0 14 10 0 0
serial_number = ABJG27304
firm_version  = 1004
```

`lens confdata adapter`, camera 2026-12-07:

```text
> lens confdata adapter
ADAP_INFO_CONFDATA
id            = 0 0 0 0 0 0
serial_number =
firm_version  = 0
```

`lens fcslimitsw`, lab 2026-12-07:

```text
> lens fcslimitsw
FOCUS LIMIT SW : 00000000
```

`lens llpsw`, lab 2026-12-07:

```text
> lens llpsw
LLPSW : 00000000
```

`lens pow`, camera 2026-12-07:

```text
> lens pow
LENS POW : 00000000
```

`lens polling`, camera 2026-12-07:

```text
> lens polling
LENS POLLING : 00000001
```

### exp

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `exp info` | READ | none | Prints the exposure task's state | Read the exposure state after an action | `--take_expose--` and `--g_take_expose--` blocks of hex fields | none | V lab; V lab 2026-12-07 s10 (fresh boot): 359 B of console text, card writes 0 |

`exp info`, camera 2026-12-07:

```text
> exp info
--take_expose--
state         00000000
live_view     00000000
panorama      00000000
timer_flag    00000000
light_condi   00000000
through_state 00000000
...
```

### ui

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `ui key skey <skey> <bit>` | KEY | `skey` (decimal): a key code of `keys` (4 OK ... 137 MENU, 256 shutter half, 257 shutter full); not magnify (10) or playback (135); `bit` (0 or 1): 0 pressed, 1 released | Sets a key's level inside the key task UI_IN, which then posts the event as for a hand press | The most hand-like key route. Send 0 then 1 for a press and release. Over USB Storage keys did not reach the screen (camera-1) | `event =` the key's event word, `state =` the level | what the hand key does: the menus may change settings or write a card file (lab) | V lab 2026-12-07: every key of `keys`, pressed (0) and released (1), reached 0x7E880F0C with its event word and gave the prompt back (results/uses/ui_key_skey_press_release.json) |
| `ui key okey` | READ | none | Prints the key matrix state | Read the raw key and switch levels | the event state of a few switches, then the matrix registers in hex | none | V lab |
| `ui key pwr_fact` | READ | none | Prints why the camera powered on | unknown | `key_poweron_factor =` and the factor in hex | none | V lab |

`ui key skey <skey> <bit>`, lab 2026-12-07:

```text
> ui key skey 4613 0
event = 00001205
state = 00000000
```

`ui key okey`, lab 2026-12-07:

```text
> ui key okey
ui_key LpSw event On
ui_key Powr event On
ui_key MdDi event ???
ui_key MdaC event On
key_matrix_power 00000008
key_matrix_gio   00000003
...
```

`ui key pwr_fact`, lab 2026-12-07:

```text
> ui key pwr_fact
key_poweron_factor = 0000000C
```

### pwr

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `pwr vbat` | READ | none | Prints the battery voltage as raw ADC values | Note the battery before a long test | `vbat16` and `vbat8` in hex (raw ADC, not volts) | none | V lab; V lab 2026-12-07 s10 (fresh boot): 55 B of console text, card writes 0 |
| `pwr vac` | READ | none | Prints the AC (external power) voltage as a raw ADC value | unknown | `vac :` in hex | none | V lab |
| `pwr tmp` | READ | none | Prints the temperature sensor's raw ADC value | Note the temperature during a long test; `sdk api A27` gives the state the firmware derives | `tmp :` in hex | none | V lab; V lab 2026-12-07 s10 (fresh boot): 32 B of console text, card writes 0 |
| `pwr pbhtmp` | READ | none | Prints the battery holder temperature | unknown | `no tmp` on this body | none | V lab |
| `pwr get_src` | READ | none | Prints the power source | unknown | `src :` in hex (0x200 on the camera on battery, 0x100 in the lab) | none | V lab |
| `pwr level` | READ | none | Prints the battery level | Note the battery before a long test | `Level :` in hex (0x64 = 100) | none | V lab; V lab 2026-12-07 s10 (fresh boot): 36 B of console text, card writes 0 |

`pwr vbat`, camera 2026-12-07:

```text
> pwr vbat
vbat16 : 00000334
vbat8  : 000000CD
```

`pwr vac`, camera 2026-12-07:

```text
> pwr vac
vac : 00000334
```

`pwr tmp`, camera 2026-12-07:

```text
> pwr tmp
tmp : 000001E0
```

`pwr pbhtmp`, camera 2026-12-07:

```text
> pwr pbhtmp
no tmp
```

`pwr get_src`, camera 2026-12-07:

```text
> pwr get_src
src : 00000200
```

`pwr level`, camera 2026-12-07:

```text
> pwr level
Level : 00000064
```

### file

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `file pwd` | READ | none | Prints the shell's working folder | Check the folder before `file memdump` | the device and folder, for example `sd:` | none | V lab |
| `file cd /` | SHELL | none | Changes the shell's working folder | Before `file memdump`, which writes into this folder | the new folder | RAM only: a shell or debug state | V lab; V camera 2026-12-07 (camera-2); only `/` ran, and memdump writes into this folder |
| `file ls -l` | READ | none | Lists the shell's folder through the camera's file system | Read the card's files and the newest file name; find EPM2MEM.BIN's cluster after a memdump | one row per entry (attributes, cluster, size, date, name), then `status = 0x0000` | none | V lab |
| `file dbginfo` | READ | none | Prints the file system's queues, memory blocks and the SD controller's registers | Check whether the card is busy (`fileclbk`: `no job`) | blocks `fileclbk`, `filemem_*`, `logsec_sem`, `sdphy` (about 1.7 KiB) | none | V lab; V lab 2026-12-07 s10 (fresh boot): 1,773 B of console text, card writes 0 |
| `file rawread <lba>` | READ | `lba` (decimal): a sector number of the card, up to 10 digits; past the card's end the lab answered a status code and wrote nothing | Prints one 512-byte card sector in hex | Read a card sector without the computer, for example sector 0 | `status =`, then 32 rows of 16 bytes in hex and as characters | none | V lab 2026-12-07 s10: LBA 0 (the MBR) and -c 2 0, -c 3334 0; card writes 0 |
| `file rawread -c <lba> <sector>` | READ | `cluster` (decimal): a cluster number, up to 10 digits (from `file ls -l`); past the card's end the lab answered a status code or read a sector of the file system, and wrote nothing; `sector` (decimal): 0 to 7: the sectors of a 4096-byte memdump in its cluster (lab: 0 to 7 of EPM2MEM.BIN's cluster equal the image) | Prints one sector of a cluster in hex | Read back the file `file memdump` wrote, so the transcript holds the bytes | `LBA:`, `status =`, then 32 rows of 16 bytes | none | V lab 2026-12-07 s10 |
| `file memdump EPM2MEM.BIN <memaddr> <memlen>` | CARD | `file` (fixed): EPM2MEM.BIN, in the card's root after `file cd /`; `address` (hex, 8 lower-case digits, no 0x): the range must lie in block 0's RAM, 0x7E421020 to 0x7F1A0FE0; `length` (decimal): 16, 82, 256, or 512 to 4096 in steps of 512 (`memdump.lengths`, the lengths that ran in the lab) | Writes a range of memory to a card file, for factory debugging | Read memory on the camera: dump, then `file ls -l` and `file rawread -c` to bring the bytes back over USB. Once per run | `status = 0x0000` when the file was written | one card file; after power-off: yes | V code 0x7E5C3415; V lab 2026-12-07 s10: 256 B of 0x7E47B368 equal the image and lab RAM; a failed write (status 0x1418, seen on a second card write in one boot) removed the file of that name |
| `file memdump EPM2S<grab>A.BIN be1f4200 2150400` | CARD | `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | Writes a range of memory to a card file, for factory debugging | A screen grab from a camera script while a menu shows: tools/grab2png.py turns parts A and B into a PNG | `status = 0x0000` when the file was written | one card file | V code 0x7E5C3415 (one write request from the uncached alias, no length limit); V lab 2026-12-08: from a script of runner 2 on armed-2 (Disable IBIS) with the mode screen and two menus showing, 9 dumps in each of 3 runs gave status 0, and the PNG made from parts A and B equals the lab's own screenshot of that moment in every pixel (experiments/2026-12-08-screen-grab/NOTES.md); V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length asked for |
| `file memdump EPM2S<grab>B.BIN 605afaf4 1184` | CARD | `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | Writes a range of memory to a card file, for factory debugging | The colours of a screen grab (part A holds palette indexes) | `status = 0x0000` when the file was written | one card file | V lab 2026-12-08, as part A: the words equal the display controller's palette registers at each grab; V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length asked for |
| `file memdump EPM2S<grab>C.BIN 605d7d48 408` | CARD | `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | Writes a range of memory to a card file, for factory debugging | Find the buffer that holds the mode screen's picture on a camera: the lab does not fill this table | `status = 0x0000` when the file was written | one card file | V lab 2026-12-08: status 0, the table is all zero in the lab (no picture is played there); not run on a camera |
| `file memdump EPM2S<grab>D.BIN be016000 883200` | CARD | `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | Writes a range of memory to a card file, for factory debugging | The picture behind the mode screen, for a screen grab: tools/shot2png.py reads the JPEG from it | `status = 0x0000` when the file was written | one card file | V lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the area's address and size are the memory table's (0x60515000), and the JPEG the lab's picture area held was complete at offset 0xAC840 after the load (experiments/2026-12-08-screen-grab/NOTES.md section 6); V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length asked for |
| `file memdump EPM2S<grab>E.BIN bd73e000 3145728` | CARD | `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | Writes a range of memory to a card file, for factory debugging | The picture behind a menu as the screen shows it, for a screen grab | `status = 0x0000` when the file was written | one card file | V lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the display controller's register +0x3C names one of the two pages while the mode screen shows, and the picture is resized into it (experiments/2026-12-08-screen-grab/NOTES.md section 6); the lab moves no pixel; V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, and the card file has the length asked for |
| `file memdump EPM2S<grab>F.BIN 60505f40 512` | CARD | `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | Writes a range of memory to a card file, for factory debugging | Tells which of the two pages of part E the screen shows | `status = 0x0000` when the file was written | one card file | V lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the word equals the display controller's register +0x3C after each of three picture loads (experiments/2026-12-08-screen-grab/NOTES.md section 6); V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length asked for |
| `file memdump EPM2S<grab>G.BIN 6059a8b0 8192` | CARD | `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | Writes a range of memory to a card file, for factory debugging | The flash address and the length of each ROM picture | `status = 0x0000` when the file was written | one card file | V lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; V code 0x7E674DF5 (the copy from flash 0x41040000) and 0x7E6753CC (the reader); V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, and the card file has the length asked for |
| `file memdump EPM2S<grab>H.BIN 60515000 4096` | CARD | `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | Writes a range of memory to a card file, for factory debugging | The address and size of each memory area on a camera (Video, MENU_BG): tells where parts D and E must read if a camera's addresses differ from the lab's | `status = 0x0000` when the file was written | one card file | V lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at the mode screen, status 0 in each of 3 runs; the table's addresses of the areas Osd8, Osd16 and Osd256 are the display planes' (experiments/2026-12-08-screen-grab/NOTES.md section 6); V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, and the card file has the length asked for |

`file pwd`, lab 2026-12-07:

```text
> file pwd
sd:
```

`file cd /`, camera 2026-12-07:

```text
> file cd /
sd: /
```

`file ls -l`, camera 2026-12-07:

```text
> file ls -l
attr cluster  size     YYYY/MM/DD HH:MM:SS  name
0x10        9   262144 2026/11/12  5:59:48  DCIM/
0x12     2317   262144 2026/ 7/ 7  3:12:24  .SPO/
0x20        6   337920 2026/12/ 7  7:40:46  EPM2LOG.BIN
0x12      161   262144 2026/ 8/30 23:28:50  .TRA/
...
```

`file dbginfo`, camera 2026-12-07:

```text
> file dbginfo
==== fileclbk ====
no job
==== filemem_medium ====
used block: 0
...
```

`file rawread <lba>`, lab 2026-12-07:

```text
> file rawread 0
status = 0x0000
0000 | 00 00 00 00 00 00 00 00  00 00 00 00 00 00 00 00
0010 | 00 00 00 00 00 00 00 00  00 00 00 00 00 00 00 00
...
```

`file rawread -c <lba> <sector>`, camera 2026-12-07:

```text
> file rawread -c 46273 0
LBA: 23821824
status = 0x0000
0000 | 45 2d 50 4d 32 20 20 20  20 20 20 20 20 20 20 20  E-PM2
0010 | b1 5e 06 00 15 15 1e 1e  1e 23 00 00 c1 5e 06 00   ^       #   ^
0020 | 15 15 1e 1e 1e 23 00 00  f2 5f 01 00 f4 01 00 00       #   _
...
```

`file memdump EPM2MEM.BIN <memaddr> <memlen>`, camera 2026-12-07:

```text
> file memdump EPM2MEM.BIN 7e47b368 256
status = 0x0000
```

`file memdump EPM2S<grab>A.BIN be1f4200 2150400`, lab 2026-12-08:

```text
> file memdump EPM2S1A.BIN be1f4200 2150400
status = 0x0000
```

`file memdump EPM2S<grab>B.BIN 605afaf4 1184`, lab 2026-12-08:

```text
> file memdump EPM2S1B.BIN 605afaf4 1184
status = 0x0000
```

`file memdump EPM2S<grab>C.BIN 605d7d48 408`, lab 2026-12-08:

```text
> file memdump EPM2S1C.BIN 605d7d48 408
status = 0x0000
```

`file memdump EPM2S<grab>D.BIN be016000 883200`, lab 2026-12-09:

```text
> file memdump EPM2S1D.BIN be016000 883200
status = 0x0000
```

`file memdump EPM2S<grab>E.BIN bd73e000 3145728`, lab 2026-12-09:

```text
> file memdump EPM2S1E.BIN bd73e000 3145728
status = 0x0000
```

`file memdump EPM2S<grab>F.BIN 60505f40 512`, lab 2026-12-09:

```text
> file memdump EPM2S1F.BIN 60505f40 512
status = 0x0000
```

`file memdump EPM2S<grab>G.BIN 6059a8b0 8192`, lab 2026-12-09:

```text
> file memdump EPM2S1G.BIN 6059a8b0 8192
status = 0x0000
```

`file memdump EPM2S<grab>H.BIN 60515000 4096`, lab 2026-12-09:

```text
> file memdump EPM2S1H.BIN 60515000 4096
status = 0x0000
```

### mec

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `mec info` | READ | none | Prints the shutter mechanism's client, counters and event semaphores | unknown | blocks `--MEC SHUTTER--`, `--MEC PCNT--`, `--MEC SEM--`, `--MEC MONITOR--` (long) | none | V lab |

`mec info`, lab 2026-12-07:

```text
> mec info
--MEC SHUTTER--
Shutter Client [0x00]
--MEC PCNT--
[MEC_PCNT]
...
```

### damage

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `damage get` | READ | none | Prints the number of damage records the firmware keeps | Check whether the camera recorded a fault | `damage num:` in hex | none | V lab |

`damage get`, lab 2026-12-07:

```text
> damage get
damage num: 00000000
```

### res

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `res` | READ | none | Prints the resource modes | unknown | one row per resource mode and its number | none | V lab |

`res`, lab 2026-12-07:

```text
> res
RES_MODE_INT_LANG  00000000
RES_MODE_EXT_LANG  00000001
RES_MODE_SOUND     00000002
...
```

### help

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `help` | READ | none | Lists the 54 command families of the shell | The harmless first line: it proves the USB route works | `Usr commands:` and the family names | none | V camera |

`help`, camera 2026-12-07:

```text
> help
Usr commands:
        shell  echo  help  lens  aud  cam  bas  pwr  bc
        take  stbd  per  res  app  usb  prm  flash  rec  file
...
```

### echo

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `echo <word>` | READ | `word` (text): 1 to 32 letters, digits, `_`, `.` or `-` | Prints its argument | Put a marker into a transcript | the word | none | V lab |

`echo <word>`, lab 2026-12-07:

```text
> echo marker
marker
```

### mcon

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `mcon Get_CameraInfo <info>` | READ | `info` (decimal): one of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists | Reads a setting through the mode controller | The same reading as `app Get_CameraInfo` | `value:` and the value | none | V lab |
| `mcon if camera_get` | READ | none | Prints the mode controller's camera state | unknown | `value:` (0 in P, 1 after a mode change in the lab) | none | V lab |
| `mcon if camera_get2` | READ | none | Prints the shooting mode as the mode controller numbers it | Read the shooting mode (1 P, 2 A, 4 M in the lab); `sdk api A21` reads it in the SDK's numbers | `value:` and the mode | none | V lab |

`mcon Get_CameraInfo <info>`, lab 2026-12-07:

```text
> mcon Get_CameraInfo 6
value:0
```

`mcon if camera_get`, lab 2026-12-07:

```text
> mcon if camera_get
value:0
```

`mcon if camera_get2`, camera 2026-12-07:

```text
> mcon if camera_get2
value:1
```

### sdk

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `sdk api <query>` | READ | `query` (name): one of `sdk_queries` (the table below); `arguments` (decimal, optional): only the arguments that ran in the lab, in `sdk_query_args` (column Sent with of the table below); a query without an entry takes none | The SDK test wrappers: each calls one method of the camera's API objects and prints the result | Read state through the camera's API; see the table of queries | the method's name, its result code, the values it returns | none | V lab (NOTES 2) |

`sdk api <query>`, camera 2026-12-07:

```text
> sdk api A21
CameraCommon::getModeDialState, 9
API_MODE_DIAL_P
```

#### The `sdk api` queries

Method, usage text, lab run and lab answer come from [sdk-api.tsv](../../data/cam/sdk-api.tsv). The lab answer is cut at 160 characters, and ` / ` separates its lines.

| Query | Method | Arguments | Sent with | When to use it | Lab run | Lab answer |
|---|---|---|---|---|---|---|
| `l01` | getApiVersion | none | no argument | The API version: a harmless sign of life | l01 | Maintenance::getApiVersion, 0 / major , 0 / minor , 0 / revision, 0 |
| `l04` | getShippingInfo | none | no argument | Shipping info; MENU_BUTTON is the gate of the hidden debug menu | l04 | Maintenance::getShippingInfo API_SHIPPING_INFO_DEST_AREA 0x00000000 / Maintenance::getShippingInfo API_SHIPPING_INFO_FLAG 0x00000000 / Maintenance::ge… |
| `l05` | getSystemVersion | none | no argument | Versions of the firmware parts: USER 0x1600 is firmware 1.6; LENS_CPU with a lens | l05 | API_SUCCESS / Maintenance::getSystemVersion 0x00000000 API_VERSION_BOOT 0x0000FFFF / API_SUCCESS / Maintenance::getSystemVersion 0x00000000 API_VERSI… |
| `l06` | getMaintenanceData | none | no argument | The maintenance counters: RELEASE is the shutter count | l06 | API_SUCCESS / Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_RELEASE 0x00000000 / API_SUCCESS / Maintenance::getMaintenanceData 0x00000000 API_MA… |
| `l07` | getSerialNumber | none | no argument | unknown | l07 | Maintenance::getSerialNumber API_SERIAL_BODY / 0, 48 / 0, 48 / 0, 48 / 0, 48 / 0, 48 / 0, 48 / 0, 48 / 1, 49 / Maintenance::getSerialNumber API_SERIAL_MC / 0, … |
| `l08` | getDamageInfo | none | no argument | unknown | l08 | Maintenance::getDamageInfo, -268435455 / id, 0 / 0000/00/00 00:00:00 / param, 0 / Maintenance::getDamageInfo, -268435455 / id, 0 / 0000/00/00 00:00:00 / param,… |
| `A06` | getDisplayDeviceState | size aspect size NULL 0 SIZE_INFO 1 aspect NULL 0 ASPECT_INFO 1 | no argument, `1 1` | unknown | A06 1 1 | CameraCommon::getDisplayDeviceState, 0 / API_DISP_OUT_TFT / width = , 720 / height = , 480 / aspect = , 1 |
| `A07` | getWakeUpIssue | none | no argument | unknown | A07 | CameraCommon::getWakeUpIssue, 1 / API_WUI_POWER_BUTTON |
| `A08` | getSleepWakeupIssue | none | no argument | unknown | A08 | CameraCommon::getSleepWakeupIssue / issue, 0 / API_SLP_WUI_UNKNOWN / key , 23 / API_POWER_SLIDE_SW |
| `A12` | getUsbState | none | no argument | The USB state | A12 | CameraCommon::getUsbState, 1 / API_DISCONENCTED |
| `A13` | getCompositeState | none | no argument | unknown | A13 | CameraCommon::getCompositeState, 1 / API_DISCONENCTED |
| `A20` | getKeyState | none | no argument | unknown | A20 | API_POWER_KEY , 0 / API_1ST_RELEASE , 1 / API_2ND_RELEASE , 1 / API_UP_KEY , 1 / API_DOWN_KEY , 1 / API_LEFT_… |
| `A21` | getModeDialState | none | no argument | The shooting mode in the SDK's numbers (P 9, A 10, M 12) | A21 | CameraCommon::getModeDialState, 9 / API_MODE_DIAL_P |
| `A22` | getJogDialState | line line JOG_DIAL_MAIN = 0 JOG_DIAL_SUB = 1 JOG_DIAL_GRIP1_SUB = 2 JOG_DIAL_GRIP2_MAIN = 3 JOG_DIAL_GRIP2_SUB = 4 | no argument, `1` | unknown | A22 1 | CameraCommon::getJogDialState, 0 / API_SUCCESS / JOG_DIAL_SUB: 0 |
| `A27` | getTemperatureState | none | no argument | The temperature state | A27 | CameraCommon::getTemperatureState, 1 / CAMERA_TEMP_SAFE |
| `A29` | getISStatus | none | no argument | unknown | A29 | CameraCommon::getISStatus, 0 / IS_STATUS_IDLE |
| `A34` | getEyeSensorState | none | no argument | unknown | A34 | CameraCommon::getEyeSensorState, 0 / OLY_FALSE |
| `B02` | getSetting | settingID | no argument, `1` | unknown | B02 1 | SettingController::getSetting, 0 / API_SUCCESS / value, 1 |
| `B08` | getSettingCount | settingID | no argument, `1` | unknown | B08 1 | SettingController::getSettingCount, 5 |
| `B22` | getCustomState | cmd bank get bank no (0-) | no argument, `0`, `1` | unknown | B22 1 | SettingController::getCustomState, 0 / OLY_FALSE |
| `B27` | getExposeMode | none | no argument | unknown | B27 | SettingController::getExposeMode, 9 / API_MODE_DIAL_P |
| `E01` | getCurrentDateTime | none | no argument | The camera's clock | E01 | DateCtrl::getCurrentDateTime, 0 / 2026/12/07 12:00:03 / API_SUCCESS |
| `F01` | getExistMedia | none | no argument | Whether a card is in the camera | F01 | MediaCtrl::getExistMedia, 2 / API_MEDIA_SD_CARD |
| `F02` | getCurrentMedia | none | no argument | unknown | F02 | MediaCtrl::getCurrentMedia, 2 / API_MEDIA_SD_CARD |
| `F03` | getMediaStateInfo | none | no argument | unknown | F03 | MediaCtrl::getMediaStateInfo, 0 / isFormat , 0 / isMount , 0 / isProtect , 0 / mediaStatus, 0 / MediaCtrl::getMediaStateInfo, 0 / isFormat , 1 / isMoun… |
| `F06` | isMediaAccess | media API_MEDIA_INTERNAL = 0x01 API_MEDIA_SD_CARD = 0x02 API_MEDIA_EXTERNAL = 0x04 | no argument, `1` | unknown | F06 1 | [HLS]: get UNKNOWN MEDIA ACCESS STATE! / MediaCtrl::isMediaAccess, 0 / OLY_FALSE |
| `F13` | getAvailableShootCount | media resize media API_MEDIA_INTERNAL 1 API_MEDIA_SD_CARD 2 API_MEDIA_EXTERNAL 4 resize API_MEDIA_RESIZE_NONE 0 API_MEDIA_RESIZE_1920_1440 1 | no argument, `1 1` | unknown | F13 1 1 | MediaCtrl::getAvailableShootCount, 0 |
| `F19` | getMountState | target INTERNAL 1 SDCARD 2 PENPAL 4 | no argument, `1`, `2` | Whether the application has the card mounted (argument 2: the SD card) | F19 1 | getMountState result is MOUNT_STATE_UNMOUNTED / MediaCtrl::getMountState, 0 / API_SUCCESS |
| `F20` | isMediaWriting | media API_MEDIA_INTERNAL = 0x01 API_MEDIA_SD_CARD = 0x02 API_MEDIA_EXTERNAL = 0x04 | no argument, `1`, `2` | Whether the card is being written (argument 2: the SD card) | F20 1 | MediaCtrl::isMediaWriting, 0 / OLY_FALSE |
| `M03` | canEndShootingService | none | no argument | unknown | M03 after M01 9 | Shooting::canEndShootingService, 1 / OLY_TRUE |
| `M09` | getCondition | pattern pattern pattern NULL : 0 pattern NORMAL : 1 | no argument, `1` | The exposure and focus the camera chose (argument 1: a normal structure) | M09 1 after M01 9 | Shooting::getCondition, 0 / API_SUCCESS / result , 0 / API_SUCCESS / aeLock , 0 / afLock , 0 / isFocus , 0 / indicator , 0 / INDICATOR_OFF … |
| `M12` | getRecViewInfo | pattern pattern pattern NULL : 0 pattern NORMAL : 1 | no argument | unknown | M12 1 after M01 9 | Shooting::getRecViewInfo, 0 / API_SUCCESS / pictureSize.width , 0 / pictureSize.height , 0 / driveMode , 0 / DRIVE_MODE_INFO_SINGLE / ma… |
| `M16` | getProgress | none | no argument | unknown | M16 after M01 9 | Shooting::getProgress, 0 / API_SUCCESS |
| `M17` | getAvailableShootCount | none | no argument | Shots left and frames waiting to be saved | M17 after M01 9 | Shooting::getAvailableShootCount / available, 13 / waitSave , 0 / cardFull, 0 / cardWarning , 2124024788 |
| `M30` | getDirection | none | no argument | unknown | M30 after M01 9 | Shooting::getDirection, 1 |
| `M35` | getScene | none | no argument | unknown | M35 after M01 9 | Shooting::getScene, 0 / IAUTO_UNKNOWN |
| `M37` | getAflState | none | no argument | unknown | M37 after M01 9 | Shooting::getAflState, 1 |
| `M39` | getAelState | none | no argument | unknown | M39 after M01 9 | Shooting::getAelState, 0 |
| `M57` | getRecViewState | none | no argument | unknown | M57 after M01 9 | Shooting::getRecViewState, 0 / OLY_FALSE / canEnd = OLY_FALSE |
| `M71` | getReleaseSetting | none | no argument | unknown | M71 after M01 9 | Shooting::getReleaseSetting, 0 |
| `M75` | getShootingState | none | no argument | unknown | M75 after M01 9 | Shooting::getShootingState, 0 / API_SUCCESS |
| `M77` | getShootingType | none | no argument | unknown | M77 after M01 9 | Shooting::getShootingType, 0 / result = IOlyApiShooting::SHOOTING_TYPE_NORMAL |

`sdk api l01`, camera 2026-12-07:

```text
> sdk api l01
Maintenance::getApiVersion, 0
major   , 0
minor   , 0
revision, 0
```

`sdk api l04`, camera 2026-12-07:

```text
> sdk api l04
Maintenance::getShippingInfo API_SHIPPING_INFO_DEST_AREA   0x00000002
Maintenance::getShippingInfo API_SHIPPING_INFO_FLAG        0x00000001
Maintenance::getShippingInfo API_SHIPPING_INFO_DPS         0x00000001
Maintenance::getShippingInfo API_SHIPPING_INFO_TIME_ADJUST 0x00000001
Maintenance::getShippingInfo API_SHIPPING_INFO_MENU_BUTTON 0x00000000
```

`sdk api l05`, camera 2026-12-07:

```text
> sdk api l05
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_BOOT           0x00001001
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_USER           0x00001600
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_ROM_NUMBER     0x00000000
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_LENS_DRIVER    0x00001400
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_SUB_CPU1       0x00000000
API_ERROR_FAIL
Maintenance::getSystemVersion 0xF0000001 API_VERSION_EXTRA_LANG     0x00000000
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_LENS_CPU       0x00001004
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_LENS_CPU_COMM  0x0000101A
...
```

`sdk api l06`, camera 2026-12-07:

```text
> sdk api l06
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_RELEASE   0x0000339E
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_STROBE    0x00000221
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_CLEANING  0x00000000
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_USF       0x00000707
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_LIVEVIEW  0x00000000
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_LIFE_TEST 0x00000000
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_BLUR      0x00002EAB
```

`sdk api A12`, camera 2026-12-07:

```text
> sdk api A12
CameraCommon::getUsbState, 0
API_CONNECTED
```

`sdk api A21`, camera 2026-12-07:

```text
> sdk api A21
CameraCommon::getModeDialState, 9
API_MODE_DIAL_P
```

`sdk api A27`, camera 2026-12-07:

```text
> sdk api A27
CameraCommon::getTemperatureState, 1
CAMERA_TEMP_SAFE
```

`sdk api E01`, camera 2026-12-07:

```text
> sdk api E01
DateCtrl::getCurrentDateTime, 0
2026/12/06 22:23:43
API_SUCCESS
```

`sdk api F01`, camera 2026-12-07:

```text
> sdk api F01
MediaCtrl::getExistMedia, 2
API_MEDIA_SD_CARD
```

`sdk api F19`, camera 2026-12-07:

```text
> sdk api F19 2
getMountState result is MOUNT_STATE_UNMOUNTED
MediaCtrl::getMountState, 0
API_SUCCESS
```

`sdk api F20`, camera 2026-12-07:

```text
> sdk api F20 2
MediaCtrl::isMediaWriting, 0
OLY_FALSE
```

`sdk api M17`, camera 2026-12-07:

```text
> sdk api M17
Shooting::getAvailableShootCount
available, 0
waitSave , 0
cardFull, 2126480644
cardWarning , 1615436652
```

`sdk api M09`, camera 2026-12-07:

```text
> sdk api M09 1
Shooting::getCondition, 0
API_SUCCESS
result      , 0
API_SUCCESS
aeLock      , 0
afLock      , 0
isFocus	   , 0
indicator   , 0
INDICATOR_OFF
flashNotice , 0
OLY_FALSE
exposeOver  , 0
OLY_FALSE
meteringOver  , 0
OLY_FALSE
wbMode      , 0
...
```
<!-- END GENERATED: cam-reference -->

## The commands that are not sent

Every other row of `data/cam/family.tsv`, generated. Most were classed from the help text only. The classes mean
the following.

| Class | Means |
|---|---|
| READ | Prints state and changes nothing. Not run in the lab, or its output has no bound (`file cat` prints a whole file) |
| SHELL | Changes a debug level, a trace switch or the shell's folder |
| SETTING | Writes a camera setting |
| KEY | Posts a key or gesture event |
| RAM | Changes other RAM state: services, buffers, debug modes |
| ERRLOG | Prints state and also writes a record into the firmware's error log |
| CARD | Writes the card |
| FLASH | Writes flash or the stored settings |
| HW | Drives hardware: shutter, lens, sensor, IS unit, flash, audio, display, power |
| STOP | Powers off, sleeps or keeps the shell |
| HANG | Hung the USB session on the camera |
| U | Not read |

<!-- BEGIN GENERATED: cam-others -->
271 rows by class: CARD 13, ERRLOG 3, FLASH 12, HANG 5, HW 59, KEY 5, RAM 36, READ 53, SETTING 4, SHELL 30, STOP 11, U 40.

| Family | Sub-command | Arguments | Class | Effect | Evidence |
|---|---|---|---|---|---|
| `app` | dbglvl | &lt;hex&gt; | SHELL | sets the app serial debug level | I help text |
| `app` | evtset | &lt;hex&gt; | RAM | passes an event word to 0x7E67D2C7 (app event set) | V code; lab: no visible effect for 2c/30 |
| `app` | evexec | &lt;hex&gt; | RAM | as evstat with d1=1 (exec event) | V code |
| `app` | show modeinfo |  | HANG | prints every info id: current and bank values (about 37 KiB; USB capture keeps the first 16 KiB) | V lab; V lab 2026-12-07 s10 (fresh boot): 36,518 B, more than the 16 KiB capture: over USB only the first part comes back of console text, card writes 0; V camera 2026-12-07 (camera-2, first try): it timed out the USB session |
| `app` | Get_CameraInfo_Simple | &lt;info&gt; | READ | listed in the help; the parser does not accept it and prints the help | V lab |
| `app` | key q |  | HANG | posts the playback (help: QUICKVIEW) key press and release (key 0x87) through 0x7E880EFF | V lab: same call at 0x7E880F0C as the hand key and the same screen; V lab 2026-12-07 s19: after a playback press (app key q, ui key skey 135 0, app evstat 2000087) the lab faulted and the next line got no prompt (results/uses/playback_*.json) |
| `app` | key zu |  | HANG | posts the magnify (help: ZOOMUP) key press and release (key 0x0A) through 0x7E880EFF | V lab: same call at 0x7E880F0C as the hand key and the same screen; V lab 2026-12-07 s13-14: after playback, magnify did not give the prompt back |
| `app` | key e |  | KEY | posts the erase key (0x84) press and release | V lab: same call as the hand key |
| `app` | key mv |  | KEY | posts key 0x160A, which the SDK key table does not list (another model's movie key); no effect in the lab | V lab |
| `app` | key p |  | STOP | posts 0x01000000 then the power key 0x0C press and release | V code |
| `app` | modedial | &lt;val&gt; | RAM | changes the SDK mode dial variable; lab: A21 then read UNKNOWN | V lab (NOTES 3a) |
| `app` | tap u\|d\|l\|r\|f\|t |  | KEY | posts a tap gesture event (a body with an accelerometer) | I help text |
| `app` | dtap u\|d\|l\|r\|f\|t |  | KEY | posts a dtap gesture event (a body with an accelerometer) | I help text |
| `app` | ttap u\|d\|l\|r\|f\|t |  | KEY | posts a ttap gesture event (a body with an accelerometer) | I help text |
| `app` | iauto | &lt;val&gt; | RAM | sets the scene detected in iAUTO | I help text |
| `prm` | setval / setstr | &lt;(cnt&lt;&lt;16)\|tag&gt; &lt;val&gt; | FLASH | writes any prm tag; a FLASH or BKRAM tag is saved | I help text |
| `prm` | set_def | &lt;tag&gt; | FLASH | resets a tag to its default | I help text |
| `prm` | clear | &lt;1..7&gt; | FLASH | clears a whole store (CSV, CPRAM, BKRAM, FLASH, EEROM, MODE) | I help text |
| `prm` | dump | &lt;0&gt; | READ | prints the FLASH defaults | I help text |
| `prm` | psave | &lt;bits&gt; | FLASH | saves stores to flash now | I help text |
| `prm` | pload | &lt;bits&gt; | RAM | reloads stores from flash (RAM changes lost) | I help text |
| `prm` | erase | &lt;bits&gt; | FLASH | erases stores | I help text |
| `prm` | fmem | ... | FLASH | flash memory debug | I help text |
| `take` | func | ... | U | take_func: no output without arguments; not read | V lab (no output) |
| `take` | exec | &lt;COM hex&gt; | HW | runs a take command (the capture sequence) | I help text |
| `cam` | poweron | ... | HW | powers the imaging chain (ADJ itself sends it over 0x902B) | I help text |
| `cam` | poweroff | ... | HW | powers it off | I help text |
| `cam` | still | ... | HW | a factory still capture | I help text |
| `cam` | movie | ... | HW | a factory movie path | I help text |
| `cam` | exp | ... | HW | exposure set-up | I help text |
| `cam` | area | ... | HW | sensor area | I help text |
| `cam` | tg | ... | HW | timing generator | I help text |
| `cam` | test | ... | HW | sensor test | I help text |
| `cam` | readyon | ... | HW | capture ready | I help text |
| `cam` | dblcap | ... | HW | double capture | I help text |
| `cam` | dramcap | ... | HW | a capture into DRAM | I help text |
| `cam` | awb | ... | HW | white balance measure | I help text |
| `cam` | expcal | ... | HW | exposure calibration | I help text |
| `cam` | dbglog | ... | SHELL | debug logging switch | I help text |
| `cam` | dbgcsv | ... | SHELL | debug logging switch | I help text |
| `cam` | dbgmon | ... | SHELL | debug logging switch | I help text |
| `cam` | time_m | ... | READ | prints memory or timing | I help text |
| `rec` | trace | &lt;mode&gt; &lt;LV&gt; | SHELL | record trace messages on or off | V lab |
| `rec` | write | &lt;addr&gt; &lt;size&gt; | CARD | writes memory to a file | I help text |
| `rec` | dump | &lt;mode&gt; ... | CARD | dumps image data to the card | I help text |
| `play` | yc | &lt;NO&gt; &lt;work&gt; &lt;dst&gt; | RAM | decodes a picture into memory at given addresses | I help: raw addresses |
| `play` | load | &lt;NO&gt; &lt;dst&gt; | RAM | loads a picture into memory at an address | I help: raw address |
| `lens` | data lens &lt;value&gt; | &lt;0-255&gt; | HANG | prints one block of the lens data (255 all) | V lab 2026-12-07 s10: 255 and 0 without a lens: NO CONNECTED DEVICE; V camera 2026-12-07: lens data lens 255 with a lens mounted timed out the USB session |
| `lens` | data adapter &lt;value&gt; | &lt;0-255&gt; | HANG | prints one block of the adapter data (255 all) | V lab 2026-12-07 s10: 255 without an adapter: NO CONNECTED DEVICE; V camera 2026-12-07: lens data lens 255 with a lens mounted timed out the USB session |
| `lens` | mtdet |  | READ | motor detect polling | I help text |
| `lens` | ssc |  | READ | lens command log | I help text |
| `lens` | zoomdrv |  | READ | focal length data | I help text |
| `lens` | ois |  | READ | lens IS data | I help text |
| `lens` | current |  | READ | current consumption | I help text |
| `lens` | logdump |  | READ | debug log | I help text |
| `lens` | aperture | ... | HW | drives the aperture | I help text |
| `lens` | askdata | ... | HW | lens query command | I help text |
| `lens` | ctrl | ... | HW | LD control | I help text |
| `lens` | com | ... | HW | raw lens command | I help text |
| `lens` | focus | ... | HW | drives the focus | I help text |
| `lens` | mfaf | ... | HW | MF/AF mode and direction | I help text |
| `lens` | reset | ... | HW | mount, sleep, pause | I help text |
| `lens` | mec2 | ... | HW | command timing registers | I help text |
| `lens` | timing | ... | HW | LSEXP/LSLDP timing | I help text |
| `lens` | sync | ... | HW | sync parameters | I help text |
| `lens` | fav | ... | HW | favourite lens data | I help text |
| `lens` | firmup |  | READ | prints lens firmware-update data | I help text |
| `lens` | flash | read\|write | FLASH | reads lens flash (write not supported) | I help text |
| `lens` | lensmem | ... | RAM | memory test, root check, process log, display flags | I help text |
| `lens` | rc | ... | RAM | memory test, root check, process log, display flags | I help text |
| `lens` | plog | ... | RAM | memory test, root check, process log, display flags | I help text |
| `lens` | set | ... | RAM | memory test, root check, process log, display flags | I help text |
| `fcs` | info |  | ERRLOG | prints focus state; also writes a record into the firmware error log (lab) | V lab |
| `fcs` | seq set | &lt;opt&gt; &lt;0\|1&gt; | RAM | disables focus sequence functions | I help text |
| `fcs` | seq info | ... | READ | prints focus sequence data | I help text |
| `fcs` | seq hist | ... | READ | prints focus sequence data | I help text |
| `fcs` | seq dbgfunc | ... | READ | prints focus sequence data | I help text |
| `fcs` | mov size | ... | READ | prints focus sequence data | I help text |
| `fcs` | mov plget | ... | READ | prints focus sequence data | I help text |
| `fcs` | seq histc | ... | SHELL | debug flags and logs | I help text |
| `fcs` | seq histr | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov set | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov set2 | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov func | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov logsize | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov logstop | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov logstart | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov cap | &lt;0-5&gt; | RAM | capture mode set | I help text |
| `fcs` | mov exp | &lt;AV&gt; &lt;TV&gt; &lt;SV&gt; | HW | sets a movie exposure value | I help text |
| `exp` | seq set | &lt;opt&gt; &lt;0\|1&gt; | RAM | disables exposure sequence functions (take, release, lv ...) | V lab |
| `exp` | still info\|on\|off\|con |  | SHELL | still exposure info logging | V lab |
| `exp` | log start\|stop |  | SHELL | exposure logging | V lab |
| `exp` | log put |  | CARD | writes the exposure log to a file | V lab |
| `exp` | time enable |  | SHELL | timing log | V lab |
| `exp` | movie | ... | U | not read | I help text |
| `exp` | call | [function] | READ | prints its usage line only: both branches of 0x7E69EEBF end in the usage print 0x7E69EEAF | V code |
| `exp` | 120fps | ... | U | not read | I help text |
| `exp` | zoom | ... | U | not read | I help text |
| `exp` | aperture | ... | U | not read | I help text |
| `ui` | key debug | &lt;0-3&gt; | SHELL | key debug log | V lab |
| `ui` | key pkeyc | ... | READ | key tables | I help text |
| `ui` | key gmat | ... | READ | key tables | I help text |
| `ui` | key gtbl | ... | READ | key tables | I help text |
| `ui` | key gjogtbl | ... | READ | key tables | I help text |
| `ui` | jog start\|stop\|mode\|count\|debug | ... | RAM | control-dial event test | V lab |
| `ui` | led | ... | HW | drives the LED | I help text |
| `ui` | beep | ... | HW | sounds the beeper | I help text |
| `ui` | remo | ... | U | remote control | I help text |
| `pwr` | get_th |  | READ | thresholds (not supported) | V lab |
| `pwr` | set_src | &lt;1 AC\|2 BAT&gt; | HW | sets the power source | I help text |
| `pwr` | inter_start_rec |  | HW | power state step of the camera sequence | I help text |
| `pwr` | rec-seq |  | HW | power state step of the camera sequence | I help text |
| `pwr` | rec-entry |  | HW | power state step of the camera sequence | I help text |
| `pwr` | after-af |  | HW | power state step of the camera sequence | I help text |
| `pwr` | before-rec |  | HW | power state step of the camera sequence | I help text |
| `pwr` | before-edit |  | HW | power state step of the camera sequence | I help text |
| `pwr` | before-fat |  | HW | power state step of the camera sequence | I help text |
| `pwr` | inter_start_play |  | HW | power state step of the camera sequence | I help text |
| `pwr` | inter_start_pc |  | HW | power state step of the camera sequence | I help text |
| `pwr` | inter_start_mov |  | HW | power state step of the camera sequence | I help text |
| `pwr` | inter_end |  | HW | power state step of the camera sequence | I help text |
| `pwr` | src_chk_start |  | HW | power state step of the camera sequence | I help text |
| `pwr` | src_chk_stop |  | HW | power state step of the camera sequence | I help text |
| `pwr` | check tmp/tmpsync |  | HW | power state step of the camera sequence | I help text |
| `pwr` | standby |  | STOP | standby | I help text |
| `pwr` | off |  | STOP | powers off | I help text |
| `dbg` | show |  | ERRLOG | prints the dbg module state; also writes an error record (lab) | V lab |
| `dbg` | start / stop |  | SHELL | starts or stops the stock debug logger | V lab |
| `dbg` | flush |  | RAM | flushes the stock debug logger (DOSMEM_WRITE record; no card write in the lab); not our Debug Log | V lab |
| `file` | cat | &lt;NAME&gt; | READ | prints a file raw (cls, len, the bytes as characters): a NUL ends the captured text, and the print takes as long as the file | V lab 2026-12-07 s10: TEST.TXT 29 B printed; card writes 0. Not in the tool: its output length is the file length |
| `file` | mount | ... | CARD | mounts FAT | I help text |
| `file` | umount | ... | CARD | unmounts (help: power off) | I help text |
| `file` | format | ... | CARD | formats the card | I help text |
| `file` | rm | ... | CARD | removes a file | I help text |
| `file` | rmdir | ... | CARD | removes a folder | I help text |
| `file` | mkdir | ... | CARD | creates a folder | I help text |
| `file` | chmod | ... | CARD | changes attributes | I help text |
| `file` | perf | ... | CARD | performance check (writes) | I help text |
| `file` | chdev | &lt;dev&gt; | RAM | changes the medium | I help text |
| `file` | memload | &lt;NAME&gt; &lt;ADR&gt; [LEN] | RAM | reads NAME (must exist) into memory at (ADR &amp; 0x1FFFFFFF) \| 0xA0000000, LEN bytes (default and cap: the file size) in whole 512-byte sectors; no address check; calls nothing | V code 0x7E5C3701; never sent |
| `art` | frame |  | ERRLOG | prints the art frame revisions; writes error records (lab) | V lab |
| `art` | tsksts / filtlist | &lt;n&gt; | READ | prints art task or filter list | V lab |
| `art` | debug | ... | SHELL | art debug messages | I help text |
| `art` | switch | ... | SHELL | art debug messages | I help text |
| `art` | tout | ... | SHELL | art debug messages | I help text |
| `art` | off | ... | SHELL | art debug messages | I help text |
| `art` | disp | &lt;onoff&gt; &lt;mode&gt; | RAM | art display mode switch | I help text |
| `art` | temp | &lt;flg&gt; | U | not read | I help text |
| `art` | dbgall |  | READ | art debug all | I help text |
| `art` | dump | &lt;mode&gt; | U | dumps debug data | I help text |
| `img` | buff dump\|dumprec\|dumpart\|addr\|addroft\|paddr | ... | READ | prints image buffer state (dump printed nothing in the lab) | V lab |
| `img` | buff alloc\|free\|allocrec\|freerec\|dalloc\|dfree | ... | RAM | allocates or frees image buffers | I help text |
| `mec` | log |  | READ | prints mechanism logs | I help text |
| `mec` | mem |  | READ | prints mechanism logs | I help text |
| `mec` | error |  | READ | prints mechanism logs | I help text |
| `mec` | still | ... | HW | fires the shutter mechanism: mec still [num] [expose_time us] | I help text |
| `mec` | shutter | ... | HW | shutter set / on | I help text |
| `mec` | motor | ... | HW | drives the shutter motor | I help text |
| `mec` | lsnc | ... | HW | not read | I help text |
| `mec` | test | ... | HW | mechanism test | I help text |
| `mec` | init | ... | HW | mechanism init | I help text |
| `mec` | set / dbglog | ... | SHELL | debug flags | I help text |
| `usr` | fast |  | U | starts the USR_FAST step; no output in the lab | V lab |
| `dbgall` |  |  | READ | runs a fixed list: prm getval c082, prm getval c0a2, app show exec | V lab |
| `shell` |  |  | STOP | enters the memory monitor (dump/fill/verify); the U_SHELL prompt did not come back in the lab | V lab |
| `bas` |  | &lt;BASIC line&gt; | FLASH | passes a line to the BASIC interpreter (stores programs; api() calls) | I help text |
| `mcon` | show modeinfo |  | READ | prints mode-controller tables | I help text |
| `mcon` | show enumlist |  | READ | prints mode-controller tables | I help text |
| `mcon` | show enumlist2 |  | READ | prints mode-controller tables | I help text |
| `mcon` | show modeconftbl |  | READ | prints mode-controller tables | I help text |
| `mcon` | modedump |  | READ | prints mode-controller tables | I help text |
| `mcon` | tool getmodeinfo |  | READ | prints mode-controller tables | I help text |
| `mcon` | tool getmodeconf |  | READ | prints mode-controller tables | I help text |
| `mcon` | Set_CameraInfo / Set_CameraUserInfo / *_Simple | &lt;info&gt; &lt;val&gt; | SETTING | writes a setting | I help text |
| `mcon` | if camera_set | &lt;mode&gt; | SETTING | sets the shooting mode (lab: 4 showed M, 2 showed A in live view) but sdk api A21 kept P | V lab |
| `mcon` | if camera_start / camera_end | &lt;mode&gt; | RAM | starts or ends the camera mode | I help text |
| `mcon` | if load_mymode / load_custom | &lt;mode&gt; | SETTING | applies a shortcut Myset / custom reset | I help text |
| `mcon` | if save_mymode / clear_mymode / save_custom / clear_custom | &lt;mode&gt; | FLASH | writes or clears a Myset bank | I help text |
| `mcon` | if standard_reset / full_reset |  | FLASH | resets all settings | I help text |
| `sdk` | dbglvl | [N] | SHELL | SDK trace level | V lab |
| `sdk` | 1 | ... | U | not read | I help text |
| `sdk` | 2 | ... | U | not read | I help text |
| `sdk` | help | ... | U | not read | I help text |
| `sdk` | debug | ... | U | not read | I help text |
| `sdk` | dump | ... | U | not read | I help text |
| `sdk` | dbgall | ... | U | not read | I help text |
| `sdk` | dbgstate | ... | U | not read | I help text |
| `sdk` | dbgfw | ... | U | not read | I help text |
| `sdk` | power_info | ... | U | not read | I help text |
| `sdk` | canexec | ... | U | not read | I help text |
| `sdk` | mediastatus | ... | U | not read | I help text |
| `sdk` | showtimer | ... | U | not read | I help text |
| `sdk` | ca | ... | U | not read | I help text |
| `sdk` | dbgseq | ... | U | not read | I help text |
| `sdk` | dbgfunc | [&lt;id&gt; &lt;0\|1&gt;] | RAM | no arguments: prints the function list; with 2: sets a function-enable flag (0x7E987D3C) | V code 0x7E99ABD6 |
| `sdk` | dbgeyefi | ... | U | not read | I help text |
| `sdk` | dbgbm | ... | U | not read | I help text |
| `sdk` | dbgosd | ... | U | not read | I help text |
| `sdk` | dbgsys | ... | U | not read | I help text |
| `sdk` | olyapi_get | ... | U | not read | I help text |
| `sdk` | dbggrid | ... | U | not read | I help text |
| `sdk` | starttimer | ... | U | not read | I help text |
| `sdk` | stoptimer | ... | U | not read | I help text |
| `sdk` | shutdown | ... | STOP | power off or sleep | I help text |
| `sdk` | shutdown_api | ... | STOP | power off or sleep | I help text |
| `sdk` | sleep | ... | STOP | power off or sleep | I help text |
| `sdk` | sleep_api | ... | STOP | power off or sleep | I help text |
| `sdk` | sleep_off | ... | STOP | power off or sleep | I help text |
| `sdk` | charge_sleep | ... | STOP | power off or sleep | I help text |
| `aud` | read_reg / status / log / get_mem / print / get_vol / get_dev |  | READ | from the help text | V lab (help) |
| `aud` | write_reg / reset / poweron / poweroff / video_on / video_off / video_on_wd / sin / play / sound / set_dev / wd |  | HW | from the help text | V lab (help) |
| `aud` | rec / ld_clear / ld_bgm / repeat / set_vol / debug |  | RAM | from the help text | V lab (help) |
| `aud` | cmdtest / test |  | U | from the help text | V lab (help) |
| `bc` | version / getprm / dbginfo |  | READ | from the help text | V lab (help) |
| `bc` | rst / trg / rq / com / exec / aexec / bps / test / setprm |  | HW | from the help text | V lab (help) |
| `bc` | debug_mode / log / mask |  | SHELL | from the help text | V lab (help) |
| `stbd` | state / qlog / size / fls_inf / adget |  | READ | from the help text | V lab (help) |
| `stbd` | con / coff / cpau / cres / cmn / cml / cset / manual / full / redeye / ext / expose / ill / emg / popup / adwait / rc_com |  | HW | from the help text | V lab (help) |
| `stbd` | init / set / prm / prm_h |  | RAM | from the help text | V lab (help) |
| `per` | adc / backup / ccdtemp / rtc gettime |  | READ | from the help text | V lab (help) |
| `per` | gio / pwm / clk / pcnt / adconv / timer / usf / rotate / hproc / ioe / ioec / acc / acc_adj / water / dbgport / sio / cpudma |  | HW | from the help text | V lab (help) |
| `per` | rtc settime |  | SETTING | from the help text | V lab (help) |
| `per` | dbgsup |  | RAM | from the help text | V lab (help) |
| `per` | slp / wdt |  | STOP | from the help text | V lab (help) |
| `usb` | dma / core / pipe0-6 / fifo0-6 / info |  | U | prints USB controller registers; reading a FIFO during a USB session may take data from it | V lab (help) |
| `flash` | addr / dump / log / partinfo / tnan ifread / ndread / stlread |  | READ | from the help text | V lab (help) |
| `flash` | running / speed / oly fmem / tnan ifwrite / iferase / ndwrite / nderase / stlwrite / stlformat |  | FLASH | from the help text | V lab (help) |
| `flash` | trace |  | SHELL | from the help text | V lab (help) |
| `sc` | heapshow / heaplist / timing show |  | READ | from the help text | V lab (help) |
| `sc` | timing start / stop / clear |  | SHELL | from the help text | V lab (help) |
| `cp` | (no help text) |  | U | from the help text | V lab |
| `sdet` | dbginfo |  | READ | from the help text | V lab (help) |
| `sdet` | exec / dbgscnmode / dbgscn / dbggyakkou / dbgaozora / dbghighsat / dbgnear / dbgupport |  | RAM | from the help text | V lab (help) |
| `mov` | get / os / dbginfo / img / gdisp / face / through / print |  | READ | from the help text | V lab (help) |
| `mov` | set / ansh / sdisp |  | RAM | from the help text | V lab (help) |
| `mov` | exec |  | HW | from the help text | V lab (help) |
| `mov` | w / dump / kdg |  | CARD | from the help text | V lab (help) |
| `movp` | info / history / meminfo / debugp |  | READ | from the help text | V lab (help) |
| `movp` | geti / thum / thums / prim / one1 / abort / resume / step / load / clear / area / video / aspect / ap / ab / asf / asb / astp / asbt / asc / ae |  | RAM | from the help text | V lab (help) |
| `movp` | dump |  | U | from the help text | V lab (help) |
| `osd` | dump / watch |  | READ | from the help text | V lab (help) |
| `osd` | exec / set |  | RAM | from the help text | V lab (help) |
| `mdet` | debug / reg / view_st / view_cor |  | READ | from the help text | V lab (help) |
| `mdet` | unit_init / unit_end / unit_status / ems / test |  | RAM | from the help text | V lab (help) |
| `face` | get / get_eye / dump / get_pos / prog |  | READ | from the help text | V lab (help) |
| `face` | start / stop / keep / reset / abort / setting / log / pt / load / set_pos / set_info / mdm / reg / tune_l / tune_g |  | RAM | from the help text | V lab (help) |
| `movc` | timer / exec |  | RAM | from the help text | V lab (help) |
| `bt` | (no output; PENPAL radio) |  | HW | from the help text | V lab |
| `obex` | (no output; PENPAL) |  | HW | from the help text | V lab |
| `acp` | (no output; PENPAL) |  | HW | from the help text | V lab |
| `md3d_dmp` | (prints its name only) |  | U | from the help text | V lab |
| `md3d_hi` | (prints its name only) |  | U | from the help text | V lab |
| `disp` | info / get / histogram |  | READ | from the help text | V lab (help) |
| `disp` | duty / gamma / lpf / bg / layer / crot / hd / buffer / alc / open / close / ContEvf / nora / swivel / sio / i2c |  | HW | from the help text | V lab (help) |
| `disp` | tp (boot_on writes the touch-panel firmware) |  | FLASH | from the help text | V lab (help) |
| `tpc` | (no output; the PTP core: info / ctrl / util) |  | U | from the help text | V lab |
| `efct` | (no output) |  | U | from the help text | V lab |
| `c3d` | (no output) |  | U | from the help text | V lab |
| `buff` | print / bprint / iprint / dump / addr |  | READ | from the help text | V lab (help) |
| `buff` | alloc / free / dalloc / dfree / stlmem |  | RAM | from the help text | V lab (help) |
| `buff` | trace / btrace / itrace |  | SHELL | from the help text | V lab (help) |
| `api` | show dbglvl |  | READ | from the help text | V lab (help) |
| `api` | dbglvl func\|prm\|all |  | SHELL | from the help text | V lab (help) |
| `api` | layer on\|off / dispif |  | RAM | from the help text | V lab (help) |
| `sync` | show upd / show lc |  | READ | from the help text | V lab (help) |
| `sync` | osd off / upd ... / lc ... |  | RAM | from the help text | V lab (help) |
| `spc` | cat / print_prm / read_config / chk_* |  | READ | from the help text | V lab (help) |
| `spc` | dbg / dbg_lv |  | SHELL | from the help text | V lab (help) |
| `spc` | init / set_state / set_connected |  | RAM | from the help text | V lab (help) |
| `spc` | connect / disconnect / isdio ... |  | HW | from the help text | V lab (help) |
| `spc` | write_mode / write_lock / write_ssid / write_key / write_config / remount / protect |  | CARD | from the help text | V lab (help) |
<!-- END GENERATED: cam-others -->

### The 636 `sdk api` commands

Every command is in [data/cam/sdk-api.tsv](../../data/cam/sdk-api.tsv) with its method and handler. A row also holds the
usage text, the lab answer and the class. The class of most rows comes from the method's name. Read a row before you rely on it. This
table counts them by group (generated). The API class is the name that the group's answers print.

<!-- BEGIN GENERATED: cam-sdk-groups -->
| Group | API class | Commands | QUERY | ACTION-SAFE | ACTION-DESTRUCTIVE | NEEDS-HARDWARE | DEAD | Allowed |
|---|---|---|---|---|---|---|---|---|
| `A` | CameraCommon | 40 | 17 | 12 | 3 | 8 | 0 | 11 |
| `B` | SettingController | 28 | 12 | 10 | 6 | 0 | 0 | 4 |
| `C` | BackGroundCtrl | 5 | 1 | 4 | 0 | 0 | 0 | 0 |
| `D` | SoundCtrl | 11 | 3 | 3 | 5 | 0 | 0 | 0 |
| `E` | DateCtrl | 7 | 6 | 1 | 0 | 0 | 0 | 1 |
| `F` | MediaCtrl | 20 | 13 | 3 | 4 | 0 | 0 | 7 |
| `G` | PixelMapping | 2 | 1 | 0 | 1 | 0 | 0 | 0 |
| `H` | ModeCheck | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| `I` | PowerSupplyControl | 2 | 1 | 1 | 0 | 0 | 0 | 0 |
| `J` | LevelCtrl | 5 | 0 | 0 | 2 | 3 | 0 | 0 |
| `K` | KeyCtrl | 9 | 1 | 7 | 1 | 0 | 0 | 0 |
| `L` | TouchPanel | 5 | 0 | 0 | 0 | 5 | 0 | 0 |
| `M` | Shooting | 94 | 32 | 38 | 4 | 20 | 0 | 13 |
| `N` | PlayCommon | 18 | 11 | 3 | 4 | 0 | 0 | 0 |
| `O` | PlaySingleFrame | 28 | 7 | 17 | 3 | 1 | 0 | 0 |
| `P` | PlayIndex | 14 | 6 | 7 | 1 | 0 | 0 | 0 |
| `Q` | PlaySelect | 9 | 4 | 5 | 0 | 0 | 0 | 0 |
| `R` | PlayMovie | 10 | 0 | 10 | 0 | 0 | 0 | 0 |
| `S` | PlayRecord | 5 | 1 | 3 | 1 | 0 | 0 | 0 |
| `T` | ReservePrint | 15 | 4 | 9 | 2 | 0 | 0 | 0 |
| `U` | PlaySlideShow | 8 | 1 | 7 | 0 | 0 | 0 | 0 |
| `V` | PlaySound | 4 | 0 | 4 | 0 | 0 | 0 | 0 |
| `W` | PlayCalendar | 8 | 4 | 4 | 0 | 0 | 0 | 0 |
| `X` | PlayLightBox | 15 | 4 | 7 | 4 | 0 | 0 | 0 |
| `Y` | EditResize | 4 | 1 | 2 | 1 | 0 | 0 | 0 |
| `Z` | EditTrimming | 8 | 2 | 5 | 1 | 0 | 0 | 0 |
| `a` | EditAspect | 7 | 2 | 4 | 1 | 0 | 0 | 0 |
| `b` | EditColor | 5 | 1 | 3 | 1 | 0 | 0 | 0 |
| `c` | EditRedEyeAdjust | 4 | 1 | 2 | 1 | 0 | 0 | 0 |
| `d` | EditShadowAdjust | 4 | 1 | 2 | 1 | 0 | 0 | 0 |
| `e` | EditBeautyAdjust | 6 | 1 | 3 | 2 | 0 | 0 | 0 |
| `f` | EditRaw | 10 | 1 | 6 | 3 | 0 | 0 | 0 |
| `g` | EditImageOverlay | 14 | 5 | 8 | 1 | 0 | 0 | 0 |
| `h` | SelectOverlay | 8 | 4 | 4 | 0 | 0 | 0 | 0 |
| `i` | SelfAdjust | 14 | 10 | 2 | 2 | 0 | 0 | 0 |
| `j` | LifeTest | 4 | 2 | 1 | 1 | 0 | 0 | 0 |
| `k` | not printed | 2 | 0 | 0 | 2 | 0 | 0 | 0 |
| `l` | Maintenance | 12 | 9 | 0 | 3 | 0 | 0 | 6 |
| `m` | EasyPrint | 10 | 0 | 0 | 0 | 10 | 0 | 0 |
| `n` | CustomPrint | 34 | 0 | 0 | 0 | 34 | 0 | 0 |
| `o` | DeviceLink | 4 | 2 | 2 | 0 | 0 | 0 | 0 |
| `p` | Bluetooth | 34 | 0 | 0 | 0 | 34 | 0 | 0 |
| `q` | SystemCommon | 55 | 0 | 30 | 18 | 0 | 7 | 0 |
| `r` | OSDControl | 21 | 1 | 15 | 5 | 0 | 0 | 0 |
| `s` | OSDEffect | 3 | 0 | 3 | 0 | 0 | 0 | 0 |
| `t` | FlashAir | 10 | 0 | 0 | 0 | 10 | 0 | 0 |
<!-- END GENERATED: cam-sdk-groups -->

## Open questions and limits

- Shots and key presses need the camera off the cable. The card runner is the plan
  ([CARD-RUNNER.md](../../experiments/2026-12-07-sdk-api/CARD-RUNNER.md)). Whether a posted full press takes a
  picture is unknown.
- Why `lens data lens <n>` hangs is unknown. It may be a long print or a call to the lens.
- `file ls -l` has no bound on its output. At about 56 bytes per row, a folder of about 290 or more entries
  exceeds the 16 KiB capture (inferred). Whether that cuts the answer or times out the session is unknown. A 36 KB print
  timed out the session.
- `app show modeinfo` prints about 36 KB, more than the 16 KiB capture. It timed out the USB session. It is
  refused (class HANG).
- In the lab a playback press faulted the emulator. Magnify after playback stopped the shell. Whether the
  camera does the same is unknown. The tool sends neither key.
- A setting set with `app Set_CameraInfo` alone is lost at the next mode change (lab). Whether a value set with
  both Set commands survives power-off is inferred.
- The asynchronous SDK calls answer API_ERROR_UNRESPONSIVE in the lab. They are the Myset load, the mode change and
  one shot. They
  were not tried on the camera.
- The setting ids that the SDK uses (`sdk api B02`) do not map to the info ids. The map is unknown.
- The other USB modes were not tried. ADJ answers only in connection types 0, 5 and 6 (code).
