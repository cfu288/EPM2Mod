# Camera shell

The E-PM2 firmware contains an internal text command line that Olympus left in for factory testing (inferred). It has no password. You send it one line and get an answer back. `epm2mod camera`, a part of the project's command-line tool, sends shell lines over the USB cable and enforces a tested allowlist so dangerous commands like formatting the card or erasing flash are refused.

The camera has no public programming interface and shows little about itself on its screen. This shell can print the shutter count, the lens's identity, the battery's raw readings, all 736 settings, and even memory. The project uses it to check that a firmware update took, see what an update changed, find out what an unknown setting does, and test builds without a person reading screens. The same USB connection also carries the webcam, tethering, and firmware updates over the cable.

The camera has two useful USB modes:

- **Storage.** The camera acts as a disk, and the shell is reached through Olympus's vendor commands, which works on Olympus's own firmware too. Because the computer owns the card, the camera ignores keys and cannot take pictures. On macOS, the Storage shell needs root.
- **MTP.** In Picture Transfer mode, the shell answers only on EPM2Mod (the project's custom firmware) builds with the project's USB operations (`usb-tools-5` and later, including the pinned build). MTP needs no admin rights, which is why the setup guide uses it, and keys and pictures work while a session holds live view.

After you follow [Set up](#set-up), you can save every setting, the shutter count, and the battery and lens state to a file with `uv run epm2mod camera snapshot /path/to/before.json`. To read the shutter count alone, put `send sdk api l06` in a text file and run `uv run epm2mod camera run /path/to/script.txt`. `RELEASE` in the answer is the shutter count in hexadecimal.

## Related pages

Use these pages when you need details outside the shell and `epm2mod camera`:

- [camera-api.md](../reference/camera-api.md): command arguments, answers, and setting IDs in compact form.
- [camera-scripts.md](camera-scripts.md): camera scripts (`.src`) for pressing keys and taking pictures, and the two ways to play them.
- [recipes.md](recipes.md): ready-made developer tasks.
- [cli.md](../reference/cli.md#epm2mod-camera): CLI flags for `epm2mod camera`.
- [testing.md](testing.md): how camera tests fit in a release.

## Set up

Follow these steps once to prepare your computer and connect the camera in USB mode MTP:

1. Install `uv` 0.13 or later (`uv self update` if older).
2. From the repository root, run `uv sync --extra usb` to install `pyusb` with bundled `libusb`.
3. On macOS, install the agent once with `uv run epm2mod camera agent install`.
4. Connect the camera in USB mode MTP: switch it off, plug the cable in, switch it on and choose MTP if it asks. On the camera's USB screen, select **MTP** and press **OK**.

The camera commands need no admin rights in USB mode MTP. On macOS, the shell in USB mode Storage needs root, so the commands work in MTP there.

To check the connection, put `send help` in a text file and run `uv run epm2mod camera run /path/to/script.txt`. It prints the names of the 54 command families and changes nothing.

## Using `epm2mod camera`

The `epm2mod camera` subcommands let you run scripts, inspect camera state, stream photos, and flash firmware over USB.

When Python code needs a camera link, open it with `camconnect.connected`. It loads the allowlist from the data root you pass and closes the link when the block ends, even after an error:

```python
from pathlib import Path

from epm2mod import camconnect, cammovie
from epm2mod.paths import RepoPaths

with camconnect.connected(RepoPaths(Path("/path/to/epm2-tools"))) as link:
    print(cammovie.firmware_label(link.peek))
```

### camera run

Use `camera run` when you want to execute a script of shell commands on the camera. Validate a script and preview what it sends without opening USB:

```sh
uv run epm2mod camera run /path/to/script.txt --dry-run
```

Run it on the camera, which writes a transcript to `/path/to/script.log` or `--out FILE`:

```sh
uv run epm2mod camera run /path/to/script.txt
```

### camera snapshot

Use `camera snapshot` to record the camera's settings, counters, battery, lens, and adapter state to JSON before or after a change:

```sh
uv run epm2mod camera snapshot /path/to/before.json
```

A snapshot runs nine commands: `pwr vbat`, `pwr level`, `pwr tmp`, `sdk api l06`, `lens confdata lens`, `lens confdata adapter`, `app tool getmodeinfo`, `prm getval 9954` (the shooting mode the camera starts in), and `sdk api E01` (the clock). It also holds the camera's serial number. In USB mode MTP it holds the build label and the settings inside the Mysets too. If `getmodeinfo` is truncated (missing `@E`), no file is written and the exit status is 6.

### camera diff

Use `camera diff` to compare two snapshots and see every changed value with its setting name. It exits 1 when differences exist, and `--json` gives machine-readable output:

```sh
uv run epm2mod camera diff /path/to/before.json /path/to/after.json
```

### camera restore

Use `camera restore` to put a camera back to one of its snapshots, for example after a test run. Look at the changes first, then run it:

```sh
uv run epm2mod camera restore /path/to/before.json --dry-run
uv run epm2mod camera restore /path/to/before.json
```

The command does these steps:

1. It reads the camera and refuses a snapshot of another camera (the serial number), or one with other setting ids. Then it writes nothing.
2. It writes each value that differs: the current value, the stored value, the copies for the other shooting modes, the saved Mysets with their settings, and the mode dial.
3. When the shooting mode changes, it restarts the camera once with the cable in, because the camera reads the mode dial only when it starts.
4. It saves the settings with `prm psave 8`, reads everything again, and prints a line per setting.

It exits 1 when something is not back, and the line that starts with `NOT back` says why. When the cable comes out halfway, run it again.

A restore sends lines that every other command is refused: any setting id, `mcon Set_CameraBankInfo`, and `prm setval` for the tags 9954 and 85d4. The guard takes them as whole lines (`Guard.granted`), made from the snapshot of this camera, and only while the restore writes. [data/cam/restore.tsv](../../data/cam/restore.tsv) says for each of the 736 ids whether a restore puts it back or the camera sets it by itself. The evidence is in the [notes](../../experiments/2026-12-25-camera-restore/NOTES.md).

The camera test suite uses the same functions (`epm2mod.camrestore`): it saves the camera's state in a `camera-state-*.json` file in `build/test-reports/camera/` when it starts, and puts it back after each case and at the end. When a session was killed, that file is still there, and the next session on that camera does not start while a setting differs from it. Give the file to `camera restore`. Two environment variables change what the suite sends:

- `EPM2_RESTORE=all`: put everything back as `camera restore` does. Without it the suite writes only with `app Set_CameraInfo` and `app Set_CameraUserInfo`, and chooses the shooting mode with keys, because the other lines have not run on a camera yet. Every value in use goes back. A line that starts with `held, would send` names a copy for another shooting mode, or a value inside a Myset, that needs one of the other lines.
- `EPM2_GRABS=ram`: read the screen copies from the camera's memory only. Without it each copy also writes a file in the card's root, which the computer cannot delete.

A camera task's script calls `camera snapshot` before its first step and `camera restore` after its last.

### camera tether

Use `camera tether` to copy each photo onto your Mac as you shoot while connected in USB mode MTP:

```bash
uv run epm2mod camera tether ~/tether
```

Each photo you take with the camera's shutter button is written into `~/tether` under its camera file name, in both JPEG and ORF. `--shoot N` takes N photos from the Mac instead, `--only jpeg` or `--only raw` keeps one file type, and `--count N` stops after N photos.

If the cable comes out, the command waits for the camera and reconnects when you plug it back in. A photo taken while the cable was out lands after the reconnect. This reconnect behavior is tested with a made-up camera only, not yet on hardware. `--report FILE` writes what the run did, with a PASS or FAIL line for each check. The design and its test plans are in [experiments/2026-12-13-tether-rebuild/DESIGN.md](../../experiments/2026-12-13-tether-rebuild/DESIGN.md).

### camera agent

Use `camera agent` on macOS when you need to reach the camera in USB mode MTP over ssh or from another program. Install the per-user agent once from a Terminal of the Mac's login session:

```bash
uv run epm2mod camera agent install
```

It puts the camera helper in `~/Library/Application Support/EPM2Mod/` and loads it as a launch agent of your login session, with no admin rights. `uv run epm2mod camera agent status` reports whether it answers, and `uv run epm2mod camera agent uninstall` removes it. Without the agent, a command run from a login-session Terminal starts the helper itself.

When the Mac app is installed, a checkout uses the app's signed helper and never writes over it. Without the app, a checkout builds its own helper, `ptp_helper-unsigned`. macOS ties the Removable Volumes permission to the helper's code, so swapping the helper file loses the camera.

The Mac app owns the agent while it runs. When it starts, the app stops any server or helper left running and loads the agent with its own helper. When the app quits, it unloads the agent. While the agent runs, no command starts a second helper, and an unresponsive socket restarts the agent.

### camera battery

Use `camera battery` to check the charge before a long run. Connect the camera in USB mode MTP and run `uv run epm2mod camera battery`. It prints the level in percent and the raw voltage readings `vbat16` and `vbat8`. Because the percentage stays at 100 for most of a charge, the raw readings show discharge first.

### camera state

Use `camera state` before a task to verify which firmware build the camera is running. Run `uv run epm2mod camera state --expect-build NAME`, which exits 1 on a mismatch so a task stops before running on the wrong build. Without that option, it prints the camera's state and changes nothing:

```text
usb: mtp
label: 2027.02.15
builds: webcam-7-pin-hole-wb
gui: 0x5100
battery: 100 %, power source 0x200
```

The USB mode comes from the bus. In USB mode MTP, the command also reads the firmware's build label from memory, matching build names, the GUI state (a number for the screen the camera shows), and the battery. In USB mode Storage, it opens nothing, so the label is not read.

### camera log

Use `camera log` to check what the firmware logged during a task by reading the Debug Log's RAM rings (the newest log records, still in the camera's memory) over USB mode MTP. Take a cursor before the step, then check the step from that cursor:

```text
uv run epm2mod camera log                     # ends with a cursor line, like: cursor: 17270:4100
uv run epm2mod camera log --since 17270:4100 --expect usb_screen:1
```

`--expect EVENT:ACTION` exits 0 if the records since the cursor include that event with that `action` field and no error record, printing `CHECK PASS` or `CHECK FAIL`. Reading saves nothing, so each check from the same cursor gives the same result. Each ring holds 512 records, and the summary line counts any records lost after the cursor. The command reads memory only. If another client's session holds the camera agent (such as a webcam stream), it exits 6 and leaves that session untouched. Without `--build`, it decodes records using the dictionary for the build matching the camera's label.

### camera wait

Use `camera wait` to pause a script until the camera finishes restarting or replugging. Run `uv run epm2mod camera wait usb --mode mtp` (or `storage`, `any`, or `none` for "has left USB"). It polls the bus twice a second, opens nothing, and prints the mode it saw. It exits 6 after `--timeout` seconds (default 120) with the current mode.

### camera usb-mode

Use `camera usb-mode` to inspect or change the camera's USB Mode setting for future connections. Connect in USB mode MTP and run `uv run epm2mod camera usb-mode storage` (or `mtp`, or `auto`). The camera reads the value back, and the new mode takes effect at the next plug-in. With `mtp` or `storage`, the camera shows no selection screen. To switch immediately without replugging, use `camera usb-switch`. Run `uv run epm2mod camera usb-mode` with no mode to read the current setting.

### camera usb-switch

Use `camera usb-switch` to move the camera between USB mode Storage and MTP with the cable left in. Run `uv run epm2mod camera usb-switch mtp` (or `storage`), which performs four steps:

1. It writes USB Mode and saves it with `prm psave 8`.
2. It restarts the camera with `file reboot`.
3. It waits up to 20 seconds for the camera to come back in the new mode.
4. It reads USB Mode back on the new connection.

Each step prints a `usb-switch:` line on stderr. On macOS without root, a switch to Storage is confirmed by the USB product ID alone, because the Storage shell needs root there. Switching back from Storage to MTP on macOS requires a manual replug: `usb-switch mtp` prints instructions, waits for MTP, and reads USB Mode back. Storage to MTP took 6 seconds on `webcam-5` (`experiments/2026-12-14-usb-reboot/results/camera-run-2.md`), while MTP to Storage has not run on a camera yet.

### camera flash

Use `camera flash` to write a firmware build into the camera over the USB cable. Make the image and run `uv run epm2mod camera flash NAME --disable-ibis`, or run `uv run epm2mod camera flash --olympus-firmware` to restore Olympus's firmware. Start with the camera in USB mode MTP.

When the camera is on another computer, run the command where you made the image and add `--mac USER@HOST:/path/to/epm2-tools`. Start-up checks run on your computer, and only the image goes over ssh to the camera's computer. The command runs ssh with `-t`, so the confirmation prompt appears on your terminal. Type `y` only after the question appears. An agent running this command must use a pseudo-terminal and type `y` into it, because input typed early does not count.

Before opening the camera, the command runs start-up checks on the exact image: hookcheck, boot-test with the build's declared differences, update-path-test, and the menu comparison for builds that change menus. A pass is cached by the image's sha256 so the same image is not checked twice. Olympus's firmware and camera-tested builds skip these checks.

The command sends nothing and refuses in three cases:

- A start-up check fails.
- The camera runs an unknown build, or a build without the USB operations.
- The battery is under 80 percent.

Next, it adds a "before" row to the camera log and takes one of two routes, neither of which needs admin rights:

- **MTP.** If the running build has MTP update operations, the command uploads the image with Olympus's update operations. Before uploading, it takes the screen lock (`flashlock`, the `flash.lock` file in the menu bar app's folder) so `camprim.backlight` does not turn the backlight off. It sends `sdk api A11 1` and asks in the terminal whether you see the camera's screen lit. It writes nothing unless it has the lock, the `API_SUCCESS` answer, and your `y`. The camera verifies the uploaded image before writing once. Builds from `webcam-10` onward also turn the backlight on right before the update starts (`usb_fw_screen` in the Debug Log). When the screen shows the update has ended, press ON/OFF to switch off, then ON/OFF again.
- **Card.** Otherwise, the command switches the camera to USB mode Storage, copies the update file to the card like `epm2mod install`, and prints your manual steps: unplug the cable, start the card update on the camera, and plug the cable back in under MTP.

The command waits up to 30 minutes for the camera in MTP, checks the label, exits 0 only if it matches the build, and logs the result.

### camera webcam

Use `camera webcam` to stream live video from the camera over USB. Flash the developer build `usb-tools-6`, install the agent (`camera agent`), and run `uv sync --extra webcam` once for PyAV. Switch the camera off, plug the cable in, switch it on, choose MTP if it asks, and run:

```bash
uv run epm2mod camera webcam
```

In OBS, add a Media Source with `http://127.0.0.1:8484/stream.mjpg` or a Browser source with `http://127.0.0.1:8484/`. `--width 1280` or `640` serves smaller frames, and `--report FILE` writes session measurements. Ctrl-C ends the session, stops recording, and lets the camera write movies to the card again. This command has not run on a camera yet, and its test plan is in `experiments/2026-12-13-webcam-rebuild/DESIGN.md`, section 5.

### camera commands

Use `camera commands` to look up a shell command before asking whether the camera supports something. The inventory [data/cam/shell-commands.tsv](../../data/cam/shell-commands.tsv) lists every word the stock firmware's shell accepts, whether help-listed or not, along with its handler, help line, subcommand parsing, and bare-command emulator output. Search it with one or more case-insensitive words (a row must match all of them):

```sh
uv run epm2mod camera commands --search rtc
```

Each command has a status in [data/cam/shell-status.tsv](../../data/cam/shell-status.tsv): `allowed`, `never-send` (with a reason), or `not-yet-tested` (refused by the guard, with code or emulator notes). The guard still sends only lines in `allow.json`. `cli/tests/integration/test_shell_inventory.py` fails if a firmware command is missing from the inventory or lacks a status. To rebuild the inventory after a firmware or probe change, run `uv run python gen/shell-inventory/inventory.py /path/to/workdir`, which takes about 40 minutes in the emulator.

### Script format

Scripts for `camera run` use one step per line. Blank lines are ignored, and lines starting with `#` are copied into the transcript:

| Step | Action |
|---|---|
| `send LINE` | Send one shell line and print its answer |
| `expect REGEX` | Exit 1 unless the last answer matches |
| `save NAME REGEX` | Store capture group 1 as `{NAME}` for later steps (`REGEX` must have a capture group) |
| `recall NAME` | Load `{NAME}` from the state store (`--state`, default `~/.local/state/epm2mod/camera-saved`). When a run changes a value the store holds, the store from before the run is kept alongside it with `.prev` inserted before its suffix (`camera-saved.prev` for the default), so a rerun cannot lose the values saved first |
| `wait SECONDS` | Pause up to 60 seconds |
| `until SECONDS /REGEX/ LINE` | Poll `LINE` every 0.5 s until it matches or times out |

An unset `{NAME}` is a bad step (exit 7). Names start with a letter so regex quantifiers like `{8}` remain part of the pattern.

Example (shortened `camera-1` test):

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

Exit statuses:

| Exit status | Meaning |
|---|---|
| 0 | Every step passed |
| 1 | An `expect`, `save`, or `until` step failed |
| 6 | No camera in USB mode MTP (or Storage), no agent on macOS, shell error, or timeout |
| 7 | Invalid step syntax or refused command |

### When a line stops responding

If a command does not respond within 5 seconds, `epm2mod camera` times out with exit status 6. Because `> LINE` is flushed to the transcript before sending, the last `> LINE` identifies the cause. Unplug the USB cable, power-cycle the camera, and then remove the line or mark it `HANG` in `family.tsv`.

| USB error | Recovery |
|---|---|
| `OpenSession → 0xA000` | Eject the SD card volume on your computer and retry |
| Mismatched status tag or short PTP answer | Unplug USB, power-cycle the camera, eject the card if mounted, and retry |

### Replay a script in the emulator

Use `labreplay.py` to preview a USB script in the emulator before running it on hardware. Check it first with `uv run epm2mod camera run /path/to/script.txt --dry-run`. The replay needs the emulator (`uv run epm2mod repo init`), a P-mode state from `emulator/mkstate`, and a card folder with the test RAW from `emulator/testraw/`:

```sh
export E101_STATE=/path/to/state-p.json E101_CARD=/path/to/card E101_RTC=2026-12-07T12:00:00
uv run python experiments/2026-12-07-sdk-api/scripts/labreplay.py /path/to/script.txt /path/to/script-lab.txt
```

The emulator has no lens, sensor, or USB, so battery and counters return constants.

## Recipes

These recipes use the USB cable only. [Developer recipes](recipes.md) covers tasks that need keys or pictures.

### Snapshot the camera before and after a flash

1. Before flashing, run `uv run epm2mod camera snapshot /path/to/before.json`.
2. Flash the build and boot the camera.
3. After flashing, run `uv run epm2mod camera snapshot /path/to/after.json`.
4. Compare both snapshots with `uv run epm2mod camera diff /path/to/before.json /path/to/after.json`.

Expect `counters.USF` (dust reduction, inferred) and battery readings to change across restarts.

### Check that a flash took

The build label sits at `0x7EBB2FEC` as UTF-16LE (`data/specs/build-label.json`). In USB mode MTP, `epm2mod camera state` prints it. In USB mode Storage, dump and inspect it:

```text
send file cd /
send file memdump EPM2MEM.BIN 7ebb2ffa 82
expect status = 0x0000
send file ls -l
save cls (\d+) +82 [^\n]*EPM2MEM\.BIN
send file rawread -c {cls} 0
expect 0000 \| 45 00 50 00 4d 00 32 00  4d 00 6f 00 64 00
```

### Read the shutter count

Send `sdk api l06`. `RELEASE` is the shutter count in hex. Other counters are `STROBE`, `CLEANING`, `USF`, `LIVEVIEW`, `LIFE_TEST`, and `BLUR` (meanings inferred).

### Read a setting by ID

Send `app Get_CameraInfo 6` (`value:0` is ISO Auto). Named IDs live under `settings` in `allow.json`. To discover an unknown ID, diff two `app tool getmodeinfo` outputs across one menu change in the emulator.

### Read the lens identity

Send `lens confdata lens` to read the lens ID, serial number, and firmware version. Never send `lens data lens <n>`.

### Read memory pools

Send `cam mem` to print small and large camera-task memory pools.

### Dump a memory range

Dump up to 4,096 bytes from block 0 (`0x7E421020` to `0x7F1A0FE0`) using a validated length (`16`, `82`, `256`, or `512` to `4096` in 512-byte steps):

```text
send file cd /
send file memdump EPM2MEM.BIN 7e47b368 256
expect status = 0x0000
send file ls -l
save cls (\d+) +256 [^\n]*EPM2MEM\.BIN
send file rawread -c {cls} 0
```

`file rawread` prints 512 bytes per sector (use sector offsets `0` through `7` for 4,096 bytes). Only one dump is allowed per run because a second card write in one emulator boot failed with status `0x1418`.

### Check that the card is idle

Send `sdk api F20 2` (returns `OLY_FALSE` when idle) or wait with `until 30 /OLY_FALSE/ sdk api F20 2`. `file dbginfo` prints `no job` under `fileclbk` when idle.

## Evidence labels

Olympus published no documentation of the shell, so some behaviors below were observed on hardware while others come from the emulator or firmware bytes. The tables and notes use these labels to mark how each fact was checked:

- **Camera.** Observed on a real E-PM2.
- **Emulator.** Observed in `om-emu` (stock firmware 1.6 in P mode with a test card and no lens).
- **Code.** Read from firmware bytes.
- **Inferred** and **unknown.** Not yet directly verified.

The generated tables further down shorten these labels: `V` means verified, `I` means inferred, `U` means unknown, and `lab` means the emulator.

## What works over USB

This table summarizes what succeeds and what fails when the camera is connected in USB mode Storage:

| Over USB Storage | Result | Evidence |
|---|---|---|
| Run a shell line and read its answer | Yes | Camera |
| Read and set a setting by info ID | Yes (ISO set to 200 and back) | Camera (camera-1) |
| Read counters, versions, battery, tasks, settings table | Yes | Camera (camera-2) |
| Read memory (`file memdump` + `file rawread`) | Yes | Camera (camera-2) |
| Read lens identity (ID, serial, firmware) | Yes | Camera (camera-3) |
| List card files (`file ls -l`) | Yes | Camera |
| Press keys | No (`app key m` had no effect) | Camera (camera-1) |
| Take photos | No (card unmounted and no PTP capture op) | Camera and code |
| Read lens data block (`lens data lens 255`) | No (USB timeout) | Camera (camera-3) |
| Print more than 16 KiB (`app show modeinfo`) | No (USB timeout) | Camera (camera-2) |
| Copy a file | No (no PTP file read on this route; card disk can mount again after the session) | Code; mount inferred |

In USB Storage mode, the host computer owns the card so the camera application sees `MOUNT_STATE_UNMOUNTED` and 0 shots left (camera). The shell can still access the card through its own filesystem layer.

In USB mode MTP, keys and pictures work while a session holds live view. `epm2mod camera tether` and the release test suite open one, and `epm2mod camera run` does not. So use `camera run` for settings and memory, and a [camera script](camera-scripts.md) for your own sequence of keys and pictures. The card runner, the part of EPM2Mod inside the camera, plays that script from the SD card with the cable unplugged.

## Safety

`epm2mod camera` validates every line before opening a USB session, and if a line is refused, nothing is sent. Before a run, any `{NAME}` that a `recall` step reads from the state store is filled in and checked in full. Any `{NAME}` that a `save` step sets during the run is checked against the denylist and must match the allowlist for some allowed value. Each line is checked in full again after substitution, and if that check fails, the run stops at that line (earlier lines were already sent).

`allow.json` is the allowlist, and `family.tsv` is the list of every shell sub-command with its class. Three guards apply in order:

1. **Computer denylist** (`NEVER` in `cli/src/epm2mod/camshell.py`). Always overrides the allowlist.
2. **Allowlist** ([data/cam/allow.json](../../data/cam/allow.json)). Every line must match a pattern whose rules depend on its class:
   - **READ and SHELL** lines are read-only and accept any argument matching their pattern (`app Get_CameraInfo` accepts 736 `info_ids`, and `file cd` accepts only `/`).
   - **SETTING, KEY, and CARD** lines modify state and accept only emulator-validated values or values read back from the same camera earlier in the run. `file memdump` allows only fixed lengths inside validated RAM ranges. Screen capture dumps (`EPM2S1A.BIN` to `EPM2S9H.BIN`) are allowed in card scripts and over MTP, and refused in USB mode Storage ([camera-scripts.md](camera-scripts.md#copy-the-screen-to-the-card)).
3. **PTP guard.** Allows only `OpenSession`, `CloseSession`, op `0x902B` (`15`, `1`), and op `0x902A` (`47`).

Guard state resets per run so a second run in the same session can write a second memory dump. Magnify (`key 10`), and playback through `app key q` or `app evstat`, are on the denylist because they stopped the emulator shell. The playback key's own lines, `ui key skey 135 0` and `ui key skey 135 1`, are allowed.

The guard also refuses `ui key skey 1024 1`. Key code 1024 is the level of the USB cable. When this line was sent in playback with the cable in, the camera dropped off USB, and it stays off until a person unplugs the cable and plugs it in again (camera, webcam-17, 2026-12-26). The emulator doesn't show this.

The guard checks single lines rather than sequences, so a sequence of allowed keys can still walk camera menus and change any setting or write a card file. The card runner adds its own refusals on top of `epm2mod camera`. It refuses values read earlier in the run (allowing only values in `settings`), refuses `file memdump` (except screen captures), refuses keys other than shutter halves and Fn, and writes to its own flag.

The computer denylist is generated from `NEVER` (a "Myset" is one of four saved sets of settings):

<!-- BEGIN GENERATED: cam-never -->
| Refused lines (regular expression) | Why |
|---|---|
| `^file (memload\|mount\|umount\|format\|rm\|rmdir\|mkdir\|chmod\|perf\|chdev)\b` | memload copies a card file into any RAM address with no check; the others format the card, remove or change files and folders, unmount the card or switch the medium |
| `^file memdump(?! EPM2MEM\.BIN [0-9a-f]{8} \d{1,4}\Z)(?! EPM2S[1-9][A-I]\.BIN [0-9a-f]{8} \d{3,7}\Z)` | memdump writes a card file and replaces a file of the same name; only the forms of the allow-list are sent |
| `^(rec (write\|dump)\|play (yc\|load))\b` | rec writes memory or image data to card files; play decodes or loads a picture into raw memory addresses |
| `^sdk api (F07\|F10\|N10\|O14\|B12\|B13\|B19\|B20\|G01\|J05\|i0[12]\|j01\|k0[12]\|l09\|l1[01]\|A0[12]\|q)` | F07 formats the card, F10, N10 and O14 erase pictures, B12 and B13 reset the settings, B19 and B20 overwrite a Myset, G01 runs pixel mapping, J05 calibrates the level, i01 and i02 run a self adjustment, j01 starts the life test, k01 and k02 store or erase a BASIC script in flash, l09 clears the damage record, l10 and l11 update the firmware, A01 never gives the shell back, A02 powers off, the q group drives tasks, timers and raw memory copies |
| `^prm (setval\|setstr\|set_def\|clear\|psave(?! 8\Z)\|pload\|erase\|fmem)` | writes, clears, erases or reloads the parameter stores; some of them are kept in flash (only `prm psave 8`, the power-off save of the MODE bank, is allowed) |
| `^flash` | reads and writes the flash memory that holds the firmware and the stored settings |
| `^:` | a bare colon switches the console to the S_SHELL pass-through, outside the guarded shell |
| `^(bas\|shell\|pwr off\|pwr standby)\b` | bas stores BASIC programs in flash; shell enters the memory monitor and does not give the prompt back; pwr off and pwr standby stop the camera |
| `^mcon if (standard_reset\|full_reset\|save_\|clear_)` | resets all settings, or writes or clears a Myset bank |
| `^(app key (zu\|q)\|ui key skey 10 [01]\|app evstat 20[01]00(0a\|87))\Z` | playback through app key q or evstat faulted the lab, so the next line got no prompt; magnify (key 10) after playback stopped the lab's shell (the playback key's own two lines, ui key skey 135 0 and 1, are an allow-list entry with their camera record) |
<!-- END GENERATED: cam-never -->

### Adding a command

Follow these steps to test a new command in the emulator and add it to the allowlist:

1. Find the command in `epm2mod camera commands --search WORD`. Run it in a fresh emulator boot, and verify the prompt returns, `app tool getmodeinfo` is unchanged, and nothing was written to the card.
2. Add its class, evidence, and `tool_line` in [data/cam/family.tsv](../../data/cam/family.tsv). Only `READ`, `SHELL`, `SETTING`, and `KEY` rows qualify (plus the allowed `memdump` forms).
3. Add an entry to `lines` in `data/cam/allow.json` with all required fields below, set the command's status in `data/cam/shell-status.tsv` to `allowed`, and run `uv run epm2mod repo generate`.
4. Test it on the camera in a single-line script first. If it stops responding on hardware, mark it class `HANG` in `family.tsv`, remove it from `allow.json`, and add it to the refused tests in `cli/tests/component/test_camshell.py`.

Required fields for each entry in `allow.json`:

| Field | Contents |
|---|---|
| `line` | Pattern with placeholders from `camshell.placeholders` (such as `<info>`) |
| `class` | `READ`, `SHELL`, `SETTING`, `KEY`, or `CARD` |
| `what`, `evidence` | Effect and evidence matching `family.tsv` |
| `args` | List of `name`, `type`, and `range` |
| `why` | What the firmware uses the command for, or `"unknown"` |
| `use` | When to use it in this project, or `"unknown"` |
| `output` | What it prints |
| `example`, `example_source` | Short sample output and `"camera"` or `"lab"` with date |

## Architecture

This section explains how the shell works underneath for developers who change `epm2mod camera`.

The shell is `U_SHELL`, Olympus's name for its internal command interpreter. It reads one line of text and dispatches on the first word across 54 command families (listed by `help` on camera). Each family contains sub-commands such as `app` (application settings and key events), `prm` (parameter store), `file` (SD card I/O), and `sdk` (SDK wrappers).

`sdk api` exposes 636 thin wrappers across 45 API groups (`A21`, `l06`). Each wrapper parses decimal arguments, calls one API object method, and prints the result. Because the GUI calls the same objects, `sdk api l06` reads counters through the camera's own code (verified for five wrappers, inferred for the rest).

The USB interface is the factory PTP (the Picture Transfer Protocol, which cameras use over USB) responder `ADJ`, which has no password or setting gate (code). A command reaches `U_SHELL` through five paths. The drawing shows the ones that Olympus's firmware and the card runner use:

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
 card runner: EPM2CMD.BIN ─ card script ─────►   │ app  prm  file  lens  pwr  sdk api ...
                                                 │
                                   16 KiB capture of the console text
```

1. **USB Storage mode (camera).** The computer wraps PTP operations inside Olympus SCSI vendor commands `0xC0` to `0xC4`. `OpenSession` opens the session. Op `0x902B` (parameters `15` and `1`) runs one line up to 127 characters and captures output. Op `0x902A` (parameter `47`) reads up to 16,383 bytes back. `CloseSession` ends the session.
2. **Emulator.** `experiments/2026-12-07-sdk-api/scripts/sdkrun.mjs` sends lines to the emulator serial console.
3. **Serial UART (code).** The firmware reads a hardware console port (board pads unknown).
4. **USB mode MTP (camera).** EPM2Mod builds with the USB operations (`usb-tools-5` and later) answer ops `0x902B` and `0x902A` on the camera's still-image interface, with no SCSI wrapper.
5. **Card runner (camera).** Custom Menu J → **Run Custom Script** executes compiled scripts from `EPM2CMD.BIN` ([camera-scripts.md](camera-scripts.md)).

For background research, see [experiments/2026-12-07-sdk-api/NOTES.md](../../experiments/2026-12-07-sdk-api/NOTES.md).

## Command reference

This reference is generated from `data/cam/allow.json` and `data/cam/family.tsv`. Side effects marked "RAM only" clear when you turn the camera off. In the Evidence column, `V` means verified, `I` means inferred, and `U` means unknown.

<!-- BEGIN GENERATED: cam-reference -->
### app

Controls the camera application, the part the user sees: read and write settings by info id, press menu keys, or inspect the key and event queue. Most scripts use these commands.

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
| `app Set_CameraInfo <setting>` | SETTING | `info` (decimal): an id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode); `value` (decimal): a value of `settings` for that id, or one this camera answered to a Get earlier in the run (signed: the camera answered -85 for setting 2); no leading zeros | Writes a setting's current value through the setter the GUI calls (0x7E67F882) | Set ISO or Debug Log for a test, then set it back. Alone the value is lost at the next mode change | `value:` and the new value | the setting's value; a setting can lead to a card file (lab: Debug Log 1, then MENU, wrote EPM2LOG.BIN); after power-off: no (alone); with Set_CameraUserInfo as a menu change (I) | V lab 2026-12-07: every value of `settings` for 6 and 447, set and read back in both stores (results/uses/app_Set_CameraInfo_all_values.json); V camera 2026-12-07 for Set_CameraInfo 6 1536 (camera-1); V lab 2026-12-08 (iso-low-4, the P state): ids 111 (2, 100), 363, 406, 414-424, 469, 448 and 449 (0, 1), each value set and read back in both stores (experiments/2026-12-07-sdk-api/results/uses/settings-2026-12-08/), and the GUI writing 111 100 and 363 1 (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART BKT On) and 414 0 (ART BKT, Pop Art Off) in a menu diff of the 701 user values (experiments/2026-12-08-combined-1/NOTES.md on exp/combined-1); V lab 2026-12-08 (runner-2, by the card runner's set operation, which calls the same setter): ids 2 (0, 170), 9 (0, 1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1) and 111 (101), each set in both stores and read back, kept by a Myset, and the camera started again with them stored; 2 170, 85 31, 384 2 and 385 1 are values the GUI wrote by keys (experiments/2026-12-08-runner-2/NOTES.md sections 2 and 4); V lab 2026-12-08 (armed-1, Disable IBIS, typed on the lab's console in the PC sub-app after a plug): 448 2 set and read back in both stores, kept by the power-off of a pull, and the camera started again with it stored, started one run at its first live view and read 1 in both stores after it; with 448 = 2 the row shows no value and its picker opens on Off; 82 0 and 82 255 set and read back in both stores, the camera started again with 82 = 0 stored, and a plug then went to Storage with no selection screen (experiments/2026-12-08-armed-start/NOTES.md sections 3 and 5). On a camera: not run |
| `app Set_CameraUserInfo <setting>` | SETTING | `info` (decimal): an id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode); `value` (decimal): a value of `settings` for that id, or one this camera answered to a Get earlier in the run (signed: the camera answered -85 for setting 2); no leading zeros | Writes a setting's stored (user) value; the GUI writes both values on a change | Together with `app Set_CameraInfo`, to make a change act like a menu change | `value:` and the new value | the setting's value; a setting can lead to a card file (lab: Debug Log 1, then MENU, wrote EPM2LOG.BIN); after power-off: power-off save (I) | V lab 2026-12-07: every value of `settings` for 6 and 447, set and read back (results/uses/app_Set_CameraInfo_all_values.json); V lab 2026-12-08 (iso-low-4, the P state): ids 111 (2, 100), 363, 406, 414-424, 469, 448 and 449 (0, 1), each value set and read back in both stores (experiments/2026-12-07-sdk-api/results/uses/settings-2026-12-08/), and the GUI writing 111 100 and 363 1 (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART BKT On) and 414 0 (ART BKT, Pop Art Off) in a menu diff of the 701 user values (experiments/2026-12-08-combined-1/NOTES.md on exp/combined-1); V lab 2026-12-08 (runner-2, by the card runner's set operation, which calls the same setter): ids 2 (0, 170), 9 (0, 1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1) and 111 (101), each set in both stores and read back, kept by a Myset, and the camera started again with them stored; 2 170, 85 31, 384 2 and 385 1 are values the GUI wrote by keys (experiments/2026-12-08-runner-2/NOTES.md sections 2 and 4); V lab 2026-12-08 (armed-1, Disable IBIS, typed on the lab's console in the PC sub-app after a plug): 448 2 set and read back in both stores, kept by the power-off of a pull, and the camera started again with it stored, started one run at its first live view and read 1 in both stores after it; with 448 = 2 the row shows no value and its picker opens on Off; 82 0 and 82 255 set and read back in both stores, the camera started again with 82 = 0 stored, and a plug then went to Storage with no selection screen (experiments/2026-12-08-armed-start/NOTES.md sections 3 and 5). On a camera: not run |
| `app key o` | KEY | none | Presses and releases the OK key, to test the menus without hands | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key and the same screen |
| `app key u` | KEY | none | Presses and releases the up key, to test the menus without hands | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key |
| `app key d` | KEY | none | Presses and releases the down key, to test the menus without hands | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key |
| `app key l` | KEY | none | Presses and releases the left key, to test the menus without hands | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key |
| `app key r` | KEY | none | Presses and releases the right key, to test the menus without hands | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key |
| `app key m` | KEY | none | Presses and releases the MENU key, to test the menus without hands | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key and the same screen |
| `app key i` | KEY | none | Presses and releases the INFO key, to test the menus without hands | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key and the same screen |
| `app key zd` | KEY | none | Presses and releases the Fn key, to test the menus without hands | Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor) | nothing (an empty answer) | what the hand key does: the menus may change settings or write a card file (lab) | V lab: same call at 0x7E880F0C as the hand key |
| `app tool getmodeinfo` | READ | none | Dumps every info id as one `@D` row: the id, then five values. 1: the current value (Set_CameraInfo writes it). 2: the stored value (Set_CameraUserInfo). 3 and 4: the copies in flash of the two banks, one column per id's bank: a mode change, power-off and a Myset save copy the stored value there (code: 0x7E706B75), and over the cable only `epm2mod camera restore` writes them. 5: always 0 so far | The settings snapshot: `epm2mod camera snapshot` sends it. A diff of two dumps names the id a menu action changed | `@S`, 736 `@D` rows, `@E` (about 13 KiB) | none | V lab; V lab 2026-12-07 s10 (fresh boot): 13,115 B, 736 ids of console text, card writes 0; bank copies: lab 2026-12-11: 22 went 1,1,0 to 1,1,1 at power-off; a change from P to A wrote 22's stored value into its column 3, and a change from S to P wrote 5, the mode left, into 43's column 3; a Myset save moved 22, 109 and 280 in column 3 and 46, 69, 80, 111 and 318 in column 4; camera: guide-shots run 2 left 22 and 43's column 3 changed after a restore |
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

Reads the parameter store, where the firmware keeps every stored setting and factory value under a hexadecimal tag. Use it for values without an info id or to check defaults.

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `prm getval <num>` | READ | `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab | Reads a prm tag, the firmware's store of parameters | Read a parameter the project knows by tag, for example 0x0db1 (the ship flag) | the tag's count and address, then each element in hex | none | V lab |
| `prm getval 9954` | READ | none | Reads the shooting mode the camera starts in | The settings snapshot: a restore needs it beside the settings table | the tag's count and address, then its one element in hex | none | V lab 2026-12-25 (webcam-17 Disable IBIS): 3 in S, as `mcon if camera_get2`; the tag is in the MODE store (`prm getdevice 9954` 7) |
| `prm getstr <num>` | READ | `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab | Reads a prm tag as a string | unknown | `str = [` the string `]` | none | V lab |
| `prm getval_def <num>` | READ | `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab | Reads a prm tag's default value | Compare a tag with its default | `DV =` and the default in hex | none | V lab |
| `prm getstr_def <num>` | READ | `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab | Reads a prm tag's default string | unknown | `DS = [` the string `]` | none | V lab |
| `prm getdevice <num>` | READ | `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab | Reads which store holds a prm tag (CSV, CPRAM, BKRAM, FLASH, EEROM, MODE) | Find out whether a tag is kept over power-off before relying on it | `device =` and the store's number | none | V lab |
| `prm chkload` | READ | none | Prints the load state of each prm store | unknown | one short line per store | none | V lab |
| `prm psave 8` | FLASH | none | Keeps a setting written over the cable through a restart that skips the power-off save (`file reboot`) | Developer only: before `file reboot` in experiments/2026-12-14-usb-reboot/reboot.cam | `[prm]: status=0000` | the settings bank in flash, as the power-off save writes it | V lab 2026-12-14 (webcam-5 Disable IBIS, experiments/2026-12-14-usb-reboot/savelab.mjs): after 82 = 4 in both stores, a second boot from flash alone (no power-off save) read 255 without it and 4 with it; it answered `[prm]: status=0000` and wrote 0x400C0000 n=0x10000; V camera 2026-12-14: the usb-reboot probe runs and the usb-switch 10-of-10 test (experiments/2026-12-14-usb-reboot/results/camera-run-2.md and camera-run-3.md, on feat/usb-switch and exp/usb-reboot-probe) |

`prm getval <num>`, lab 2026-12-07:

```text
> prm getval 0x0db1
Cnt:1(dec), Addr:603B4740(hex)
-- [0] = 00000000(hex)
```

`prm getval 9954`, lab 2026-12-25:

```text
> prm getval 9954
Cnt:1(dec), Addr:604131B0(hex)
-- [0] = 00000003(hex)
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

`prm psave 8`, lab 2026-12-14:

```text
> prm psave 8
MS. [prm]: status=0000
```

### take

Reports the state of the picture-taking sequence. Use it to find out where a shot stopped.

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

Inspects the camera module's state and memory pools. Use it to check that the module is idle and how much memory remains.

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

Shows the threads that record pictures and movies, so you can see whether a recording is still running.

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

Shows playback's table of pictures and its debug level.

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

Queries the attached lens and adapter for their identity, serial number, firmware version, focus limit switch, and power.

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
serial_number = ABCD12345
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

Shows the state of the exposure control, covering live view, mode, and multi-exposure.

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

Presses the buttons themselves at the lowest level, as a finger does, including the shutter button halfway and fully.

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `ui key skey <skey> <bit>` | KEY | `skey` (decimal): a key code of `keys` (4 OK ... 137 MENU, 256 shutter half, 257 shutter full); not magnify (10) or playback (135); `bit` (0 or 1): 0 pressed, 1 released | Sets a key's level inside the key task UI_IN, which then posts the event as for a hand press | The most hand-like key route. Send 0 then 1 for a press and release. Over USB Storage keys did not reach the screen (camera-1) | `event =` the key's event word, `state =` the level | what the hand key does: the menus may change settings or write a card file (lab) | V lab 2026-12-07: every key of `keys`, pressed (0) and released (1), reached 0x7E880F0C with its event word and gave the prompt back (results/uses/ui_key_skey_press_release.json) |
| `ui key skey 135 <bit>` | KEY | `bit` (0 or 1): 0 pressed, 1 released | Opens playback, the way to RAW Data Edit, for the over-the-cable LUT check | Send 0 then 1. With the cable in, the camera's print screen covers playback, and INFO does nothing there (camera, webcam-17, 2026-12-26). Not in the emulator: playback faults its shell | `event =` the key's event word, `state =` the level | what the hand key does: the menus may change settings or write a card file (lab) | V camera 2026-12-10: the card runner sent ui key skey 135 0 and 1 and the camera opened playback and developed the RAW with RAW Data Edit (the release test script regression-shipped, step ABK, run 3); V camera 2026-12-13: the same lines in the lut-check card script developed the test RAW. The deny-list entry it was in rests on a lab-only fault: playback faulted the emulator's shell (docs/dev/camera-shell.md). V camera 2026-12-14 over the cable, in the cable-in shooting session: it opened playback, GUI 0x3000 (lut camera-check run 2, experiments/2026-12-01-lut-camera-test/results/README.md). GUI state 0x3000 on every playback screen: V lab (webcam-5, emulator/boot/artbkt.mjs with GUI=1, 2026-12-14) |
| `ui key skey 256 <bit>` | KEY | `bit` (0 or 1): 0 pressed, 1 released | Leaves playback for live view, the way the camera's manual does it, in the over-the-cable LUT check | Send 0 then 1. It does nothing on the print screen that covers playback with the cable in (camera, webcam-17, 2026-12-26): send live 1 there | nothing (an empty answer, as for the other shutter key lines) | what the hand key does: the menus may change settings or write a card file (lab) | V camera 2026-12-14 over the cable: lut camera-check sent ui key skey 256 0 and 1 in playback and the camera went back to live view, GUI 0x5100 (lut camera-check run 3 at c2d430a4, experiments/2026-12-01-lut-camera-test/results/README.md). The line also passes as ui key skey &lt;skey&gt; &lt;bit&gt; |
| `ui key okey` | READ | none | Prints the key matrix state | Read the raw key and switch levels | the event state of a few switches, then the matrix registers in hex | none | V lab |
| `ui key pwr_fact` | READ | none | Prints why the camera powered on | unknown | `key_poweron_factor =` and the factor in hex | none | V lab |

`ui key skey <skey> <bit>`, lab 2026-12-07:

```text
> ui key skey 4613 0
event = 00001205
state = 00000000
```

`ui key skey 135 <bit>`, camera 2026-12-10:

```text
> ui key skey 135 0
```

`ui key skey 256 <bit>`, camera 2026-12-14:

```text
> ui key skey 256 0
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

Reads the battery and power supply: raw voltage and temperature readings, level, and power source.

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

### per

Reads the image sensor's temperature and the limits at which the camera warns or stops. Useful during long live view runs.

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `per ccdtemp get-prm` | READ | none | Prints the image-sensor temperature state, its last raw reading and this body's three thresholds | Read once before a long live-view test: the raw value at which the camera warns and shuts down | `state`, `temp`, `th lock`, `th warn`, `th attn1` in hex | none | V lab 2026-12-12 (fresh boot): prompt back, app tool getmodeinfo unchanged (experiments/2026-12-12-camera-temperature/NOTES.md); camera: not yet read |
| `per ccdtemp all-st` | READ | none | Prints the image-sensor temperature state machine: level, last raw reading, flags and events | Sample the sensor temperature during a long live-view test | `state`, `temp`, `exec_flag`, `now_event`, `prev_event`, `return` in hex | none | V lab 2026-12-12 (fresh boot): prompt back, app tool getmodeinfo unchanged (experiments/2026-12-12-camera-temperature/NOTES.md); camera: not yet read |

`per ccdtemp get-prm`, lab 2026-12-12:

```text
> per ccdtemp get-prm
state   : 00000000
temp    : 00000200
th lock : 000000B0
th warn : 000000C5
th attn1: 000000DE
```

`per ccdtemp all-st`, lab 2026-12-12:

```text
> per ccdtemp all-st
state     : 00000000
temp      : 00000200
exec_flag : 00000000
now_event : 00000001
prev_event: 00000000
return    : 00000000
```

### sc

Shows the system heap's allocation bitmaps, which tell you what memory is in use.

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `sc heapshow` | READ | none | Prints the heap's three allocation bitmaps (small, middle and large blocks) | Sample the heap during a long session: the count of set bits in each bitmap, and the longest run of clear bits | `small_bm[NN]`, `large_bm[NN]` and `middle_bm[NN]` rows of four 32-bit words in hex | none | V lab 2026-12-14 on stock 1.6 and webcam-5 (Disable IBIS), in the boot lab after a fresh boot: prompt back in 60 ms, 1,830 B of console text; RAM 0xA0000000-0xA7FFFFFF differs from an idle control only where a read line such as pwr level changes it and in the shell task's stack 0xA047500C-0xA0475188; the flash state and the GUI state are unchanged (experiments/2026-12-13-webcam-rebuild/lab/dbglab.mjs). Of the debug monitor's lines, cam dbgmon sw 1 changed 4,701 RAM words and cam dbgmon off a state word (0xA054C900 from 0x10000 to 0), so they are not allowed; cam dbgmon print printed only its header; camera: not yet read |

`sc heapshow`, lab 2026-12-14:

```text
> sc heapshow
small_bm[00]  : 0xffffffc6 0xffffffff 0xffffffff 0xffffffff
large_bm[00]  : 0x2205360f 0x00000085
middle_bm[00] : 0xe7e1fffd 0xf823e11e 0xffffffff 0xffffffff
```

### file

Works with the SD card and memory: list files, read raw sectors, write a memory range to a card file, or restart the camera. Commands that delete or format are never sent.

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `file pwd` | READ | none | Prints the shell's working folder | Check the folder before `file memdump` | the device and folder, for example `sd:` | none | V lab |
| `file cd /` | SHELL | none | Changes the shell's working folder | Before `file memdump`, which writes into this folder | the new folder | RAM only: a shell or debug state | V lab; V camera 2026-12-07 (camera-2); only `/` ran, and memdump writes into this folder |
| `file reboot` | POWER | none | Restarts the camera with the cable in: it starts again in the USB Mode that setting 82 holds, a class change with no replug | Developer only: the probe experiments/2026-12-14-usb-reboot/reboot.cam, with the card idle and no recording | `reboot ... `, then no prompt: the camera leaves USB | restarts the camera; settings changed since the last save may be lost | V code, V lab 2026-12-08 (stock: reached 0x7E5C206E and wdt_set_time(1), no prompt; the lab has no watchdog) (build/hands-free/PLAN.md section A); V camera 2026-12-14: the usb-reboot probe runs and the usb-switch 10-of-10 test: the camera restarted with the cable in and came back in the USB Mode saved (experiments/2026-12-14-usb-reboot/results/camera-run-2.md and camera-run-3.md, on feat/usb-switch and exp/usb-reboot-probe) |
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
| `file memdump EPM2S<grab>I.BIN b7636200 1048576` | CARD | `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | Writes a range of memory to a card file, for factory debugging | The picture that playback shows from the area HIGH_ISO, for a screen grab of it (tools/shot2png.py) | `status = 0x0000` when the file was written | one card file | V camera 2026-12-11: part F of guide-shots run 1, stop 8, and run 2, stop 3 (playback's histogram display) names 0xB7636240; run 2's part I held the picture there, and the memory table (part H, release14 run 1) lists HIGH_ISO's first buffer at 0xB7636200, size 0x43C80, 71 buffers; V lab 2026-12-11: status 0 in a one-line probe script at live view, 3 runs, and the camera started again |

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

`file reboot`, lab 2026-12-08:

```text
> file reboot
reboot ... (the camera leaves USB)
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

`file memdump EPM2S<grab>I.BIN b7636200 1048576`, lab 2026-12-11:

```text
> file memdump EPM2S8I.BIN b7636200 1048576
status = 0x0000
```

### mec

Shows the shutter mechanism's state and counters.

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

Prints the number of damage records the camera keeps.

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `damage get` | READ | none | Prints the number of damage records the firmware keeps | Check whether the camera recorded a fault | `damage num:` in hex | none | V lab |

`damage get`, lab 2026-12-07:

```text
> damage get
damage num: 00000000
```

### res

Lists the resource modes.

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

Prints the names of the 54 command families. It is a harmless way to check that the shell answers.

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

Prints its arguments back. Use it to mark a place in a transcript.

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `echo <word>` | READ | `word` (text): 1 to 32 letters, digits, `_`, `.` or `-` | Prints its argument | Put a marker into a transcript | the word | none | V lab |

`echo <word>`, lab 2026-12-07:

```text
> echo marker
marker
```

### mcon

Asks the mode controller, which owns the shooting mode, for settings and for the mode as it numbers them.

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

Holds 636 test commands that Olympus wrote. Each calls one function of the camera's software and prints the result, such as the shutter count (`l06`), the firmware versions (`l05`), or whether the card is busy (`F20`). Only the listed queries and two backlight calls are sent.

| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |
|---|---|---|---|---|---|---|---|
| `sdk api A09 8` | SETTING | none | The stock SDK call that starts the Backlit LCD timer; the camera does not start it while it is connected over USB | Probe the Backlit LCD timer in a USB state: read setting 161 first and write the read value back after the probe, because the call writes 8 into it | the method's name and its result code | the setting's value; a setting can lead to a card file (lab: Debug Log 1, then MENU, wrote EPM2LOG.BIN) | V lab 2026-12-18: in the PC sub-app (GUI 0x6003, PC state 2) `sdk api A09 8` answered CameraCommon::startSaveLcd, 0 / API_SUCCESS and gave the prompt back on webcam-7-pin-hole-wb (Disable IBIS); the level read 1 after 8.0 s, UP and OK each set it to 0 and it read 1 again 8.0 s later (experiments/2026-12-18-usb-backlight/NOTES.md section 4, results/pc-a09.json); whether level 1 is a dim or a dark screen is unknown until a camera run |
| `sdk api A11 <bit>` | SETTING | `bit` (0 or 1): 0 backlight off, 1 backlight on | The stock SDK switch for the monitor's backlight; the camera keeps the backlight on for a whole USB session | Switch the backlight off at the start of an unattended USB session to save battery, and back on (1) at its end | the method's name and its result code | the setting's value; a setting can lead to a card file (lab: Debug Log 1, then MENU, wrote EPM2LOG.BIN) | V lab 2026-12-13: `sdk api A11 0` and `A11 1`, twice each, answered CameraCommon::ctrlLcdBacklight, 0 / API_SUCCESS and gave the prompt back on webcam-2 (Disable IBIS); the lab has no backlight, so that the light goes off is unknown until a camera run (experiments/2026-12-11-usb-live-view/BACKLIGHT.md) |
| `sdk api <query>` | READ | `query` (name): one of `sdk_queries` (the table below); `arguments` (decimal, optional): only the arguments that ran in the lab, in `sdk_query_args` (column Sent with of the table below); a query without an entry takes none | The SDK test wrappers: each calls one method of the camera's API objects and prints the result | Read state through the camera's API; see the table of queries | the method's name, its result code, the values it returns | none | V lab (NOTES 2) |

`sdk api A09 8`, lab 2026-12-18:

```text
> sdk api A09 8
CameraCommon::startSaveLcd, 0
API_SUCCESS
```

`sdk api A11 <bit>`, lab 2026-12-13:

```text
> sdk api A11 0
CameraCommon::ctrlLcdBacklight, 0
API_SUCCESS
```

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

This list exists so that nobody has to work out again what a refused command does. It includes every other row of `data/cam/family.tsv`, most of them classed from the help text only. The classes mean the following:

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
| `mcon` | if camera_set | &lt;mode&gt; | SETTING | sets the shooting mode of the mode controller (1 P, 2 A, 3 S, 4 M): setting 43 and the settings that follow it (16, 24, 26, 108) and `mcon if camera_get2`, but not the mode dial state (prm tag 0x9954) that the start-up rebuilds the mode from: lab 2026-12-11 (myset-panel-14, a card script and a restart): 3 gave 43 = 5, and after the restart 43 = 3 again, dial 1; sdk api A21 kept P | V lab |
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

Every command is in [data/cam/sdk-api.tsv](../../data/cam/sdk-api.tsv) with its method, handler, usage text, emulator answer, and class. Most classes come from the method name, so read each row before relying on it. This generated table counts commands by group and API class.

<!-- BEGIN GENERATED: cam-sdk-groups -->
| Group | API class | Commands | QUERY | ACTION-SAFE | ACTION-DESTRUCTIVE | NEEDS-HARDWARE | DEAD | Allowed |
|---|---|---|---|---|---|---|---|---|
| `A` | CameraCommon | 40 | 17 | 11 | 4 | 8 | 0 | 11 |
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

These known gaps and hardware limits apply to the shell and `epm2mod camera`:

- Why `lens data lens <n>` stops responding is unknown.
- `file ls -l` has no output cap. At about 56 bytes per entry, a folder with 290 or more files exceeds the 16 KiB capture (inferred). Whether it truncates or times out is unknown.
- `app show modeinfo` prints about 36 KB and times out over USB (class `HANG`).
- Settings written with `app Set_CameraInfo` alone reset on the next mode change (emulator). Whether writing both Set commands persists across power-off is inferred.
- Asynchronous SDK calls return `API_ERROR_UNRESPONSIVE` in the emulator and are untested on hardware.
- SDK setting IDs (`sdk api B02`) do not map directly to `info_ids` (an `info_id` is a setting's number, and the mapping is unknown).
- In Olympus's firmware, `ADJ` answers only in connection types 0, 5, and 6 (code). MTP is type 4, so the shell needs an EPM2Mod build there.
