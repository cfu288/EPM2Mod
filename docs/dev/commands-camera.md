# Camera commands

The `uv run epm2mod camera` commands control your camera from a terminal over a USB cable. Use them to save and restore settings, read the log, copy photos as you shoot, and update the firmware. Each section covers one command with an example.

Before the first use, connect the camera as [Set up](camera-automation.md#set-up) shows. To use the library from your own code, see [Use Python](camera-automation.md#use-python). To run steps with the cable out, use [camera scripts](camera-scripts.md). Every option is in the [command-line reference](../reference/cli.md#epm2mod-camera).

## camera run

A file for `camera run` is a list of shell commands that your computer sends over USB. It differs from a [camera script](camera-scripts.md), which the camera plays from its SD card with the cable unplugged.

Use `camera run` when you want to execute a script of shell commands on the camera. Validate a script and preview what it sends without opening USB:

```sh
uv run epm2mod camera run /path/to/script.txt --dry-run
```

Run it on the camera, which writes a transcript to `/path/to/script.log` or `--out FILE`:

```sh
uv run epm2mod camera run /path/to/script.txt
```

`camera run` accepts key commands, but it does not open live view, so use it for settings and memory. For keys and photos, use [Python](camera-automation.md#use-python) or a [camera script](camera-scripts.md). For ready-made lines, see [Developer recipes](recipes.md). For every shell command, see the [camera shell reference](../reference/camera-shell.md#commands).

### Script format

`camera run` reads one step per line, ignores blank lines, and copies `#` lines into the transcript. Only `send` and `until` lines reach the camera; before sending, `camera run` checks each line against the list of allowed commands and refuses any other.

| Step | Arguments | Transcript | Passes when | Fails with |
|---|---|---|---|---|
| `send LINE` | `LINE`: a [shell command](../reference/camera-shell.md#commands), with `{NAME}` placeholders filled in | `> LINE`, followed by the answer | Always | Exit 7 if the guard refuses the line (`REFUSED`); exit 6 if the camera does not answer |
| `expect REGEX` | Python regular expression; `{NAME}` placeholders are filled in and escaped | `  expect /REGEX/: ok` | The last answer matches | `FAILED`, exit 1 |
| `save NAME REGEX` | `NAME`: a letter or `_` followed by word characters; `REGEX` with one capture group | `  save NAME = VALUE` | The last answer matches; capture group 1 becomes `{NAME}` and is saved to the state store along with the line it came from | `FAILED`, exit 1 |
| `recall NAME` | A name saved by an earlier run | `  recall NAME = VALUE` | The state store holds `NAME`. A value read by `Get_CameraInfo` can then be written back | `FAILED`, exit 1 |
| `wait SECONDS` | Decimal, at most 60 | Nothing | Always | Exit 7 if over 60 |
| `until SECONDS /REGEX/ LINE` | Whole seconds, a regular expression, and a shell line | `> LINE`, the last answer, `  until /REGEX/: ok` | An answer matches; the line is sent every 0.5 s | `FAILED after N s`, exit 1 |
| `# TEXT` | Any text | `TEXT` | Always | Never |

`save` and `recall` use the file `~/.local/state/epm2mod/camera-saved`. To choose another file, pass `--state FILE`. When a run changes a held value, the command keeps the prior file beside it with `.prev` in its name (`camera-saved.prev`). You can still get the first values after a second run.

An unset `{NAME}` is a bad step (exit 7). Names start with a letter so regex quantifiers like `{8}` remain part of the pattern.

Example:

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

When the camera does not answer a line, `epm2mod camera` stops with exit status 6. It waits 15 seconds on macOS in USB mode MTP, and 5 seconds for each USB read otherwise. The transcript gets `> LINE` before `epm2mod camera` sends the line, so the last `> LINE` shows which line caused it. To recover, unplug the USB cable, and switch the camera off and on. Then remove the line, or give it the class `HANG` in [data/cam/family.tsv](../../data/cam/family.tsv).

| USB error | Recovery |
|---|---|
| `OpenSession → 0xA000` | Eject the SD card volume on your computer and retry |
| Mismatched status tag or short PTP answer | Unplug USB, power-cycle the camera, eject the card if mounted, and retry |

## camera get

Use `camera get` to read one setting by its id. Connect in USB mode MTP and run `uv run epm2mod camera get 6`, which prints `ISO (setting 6): 1536`. The [settings table](../reference/camera-shell.md#settings) lists the ids. When the stored value (the one a mode change brings back) differs, the line shows it too.

## camera set

Use `camera set` to change settings by id. Connect in USB mode MTP and preview the change with `--dry-run`:

```sh
uv run epm2mod camera set 6 0 --dry-run
uv run epm2mod camera set 6 0
```

The command checks every id and value against the allowlist before it writes. It then reads each value back and prints the old one: `ISO (setting 6): 0, was 1536`. To put the old value back, run `uv run epm2mod camera set 6 1536`. The camera saves the change when it switches off or restarts.

The allowlist in [data/cam/allow.json](../../data/cam/allow.json) lists the tested settings and values that are safe to send. `camera set` rejects any other value and prints the values that the setting accepts. If you need a setting that is not on the list, change it in the camera's menu, or see [Adding a command](../reference/camera-shell.md#adding-a-command).

## camera restart

Use `camera restart` to restart the camera with the cable left in. Set USB Mode to MTP first with `uv run epm2mod camera usb-mode mtp`, so the camera comes back without asking. The command waits until the camera finishes writing to the card and saves the settings. It returns when the camera is back.

## camera snapshot

Use `camera snapshot` to record the camera's settings, counters, battery, lens, and adapter state to JSON before or after a change:

```sh
uv run epm2mod camera snapshot /path/to/before.json
```

A snapshot runs nine commands: `pwr vbat`, `pwr level`, `pwr tmp`, `sdk api l06`, `lens confdata lens`, `lens confdata adapter`, `app tool getmodeinfo`, `prm getval 9954` (the shooting mode the camera starts in), and `sdk api E01` (the clock). It also holds the camera's serial number. In USB mode MTP it holds the build label, the settings inside the Mysets, and the lenses linked to them too. If `getmodeinfo` is truncated (missing `@E`), no file is written and the exit status is 6.

The snapshot is a JSON file with these keys.

| Key | Type | Content |
|---|---|---|
| `settings` | object: info id (string) → list of 5 decimals | Rows from `app tool getmodeinfo`, [columns 1 to 5](../reference/camera-shell.md#columns-of-the-settings-table) |
| `counters` | object: name → decimal | Counters from `sdk api l06`, converted from hex. `RELEASE` is the shutter count. `STROBE`, `CLEANING`, `USF`, `LIVEVIEW`, `LIFE_TEST`, and `BLUR` are named by the firmware; their meanings are inferred from the names |
| `battery` | object: name → hex word (string) | `vbat16`, `vbat8` (raw ADC, not volts), `Level` (percent in hex, `00000064` = 100), and `tmp` (raw ADC) |
| `lens`, `adapter` | object: name → string | `id` (6 decimals), `serial_number`, and `firm_version`. All are zero or empty when no lens or adapter is attached |
| `serial`, `label` | string or null | The camera body's serial number, and the build label (null in USB mode Storage) |
| `dial` | decimal or null | The shooting mode the camera starts in: 1 P, 2 A, 3 S, 4 M, 10 movie, 42 SCN, 49 iAUTO, 51 ART, 53 to 56 Myset1 to Myset4 |
| `clock` | string or null | The camera's date and time, null when the clock is not set |
| `mysets` | string or null | The settings inside the Mysets: 12,618 32-bit values, compressed (null in USB mode Storage) |
| `links` | string or null | The memory of **Mysets by Lens**, 44 bytes in hex: which lens model is linked to which Myset (null in USB mode Storage) |
| `answers` | object: line → text | Each raw answer as printed by the camera |

A snapshot from USB mode Storage doesn't hold which lens is linked to which Myset, and `camera restore` then leaves those links as they are on the camera. When **Mysets by Lens** is **On** in such a snapshot, both commands print a line that says so.

## camera diff

Use `camera diff` to compare two snapshots and see every changed value with its setting name. It exits 1 when differences exist, and `--json` gives machine-readable output:

```sh
uv run epm2mod camera diff /path/to/before.json /path/to/after.json
```

The output has one line for each value that changed:

```text
setting 43 (Shooting mode (...)): 3,3,3,3,0 -> 5,5,3,3,0
counters.RELEASE: 13214 -> 13216
```

Each setting line shows the id and columns 1 to 5 before and after. The label in parentheses is the `name` from `settings` in `allow.json`, if the id has one, and `-` stands for a missing value.

## camera restore

Use `camera restore` to put a camera back to one of its snapshots, for example after a test run. Look at the changes first, then run it:

```sh
uv run epm2mod camera restore /path/to/before.json --dry-run
uv run epm2mod camera restore /path/to/before.json
```

The command does these steps:

1. It reads the camera and refuses a snapshot of another camera (the serial number), or one with other setting ids. Then it writes nothing.
2. It writes each value that differs: the current value, the stored value, the copies for the other shooting modes, the saved Mysets with their settings, the lenses linked to them, and the mode dial.
3. When the shooting mode changes, it restarts the camera once with the cable in, because the camera reads the mode dial only when it starts.
4. It saves the settings with `prm psave 8`, and changed links with `prm psave 4`. Then it reads everything again, and prints a line per setting.

It exits 1 when something is not back, and the line that starts with `NOT back` says why. When the cable comes out halfway, run it again.

A restore sends lines that every other command is refused: any setting id, `mcon Set_CameraBankInfo`, `prm setval` for the tags 9954, 85d4 and e014, and `prm psave 4`. The guard takes them as whole lines (`Guard.granted`), made from the snapshot of this camera, and only while the restore writes. [data/cam/restore.tsv](../../data/cam/restore.tsv) says for each of the 736 ids whether a restore puts it back or the camera sets it by itself. The evidence is in the [notes](../../experiments/2026-12-25-camera-restore/NOTES.md).

A camera task's script calls `camera snapshot` before its first step and `camera restore` after its last.

## camera tether

Use `camera tether` to copy each photo onto your Mac as you shoot while connected in USB mode MTP:

```bash
uv run epm2mod camera tether ~/tether
```

Each photo you take with the camera's shutter button is written into `~/tether` under its camera file name, in both JPEG and ORF. `--shoot N` takes N photos from the Mac instead, `--only jpeg` or `--only raw` keeps one file type, and `--count N` stops after N photos.

If the cable comes out, the command waits for the camera and reconnects when you plug it back in. A photo taken while the cable was out lands after the reconnect. This reconnect is tested on the camera. `--report FILE` writes what the run did, with a PASS or FAIL line for each check. The design and its test plans are in [experiments/2026-12-13-tether-rebuild/DESIGN.md](../../experiments/2026-12-13-tether-rebuild/DESIGN.md).

## camera take-off

Run `uv run epm2mod camera take-off PC300012.JPG PC300012.ORF -o /path/to/photos` to move files from the card to a folder. Without `-o`, it uses the current folder. It prints the path of each copy.

For each file, the command copies it, reads the copy back and compares it, and only then deletes the file from the card. Deleting cannot be undone. If a copy is not whole, or if the folder already has a file of that name, the command stops with exit status 4; that file and the ones after it stay on the card. It never replaces a file in the folder.

To copy photos as you shoot and keep them on the card, use [camera tether](#camera-tether).

## camera focus

Run `uv run epm2mod camera focus` to press the shutter button halfway, wait up to 4 seconds for focus, and release the button without taking a photo. Close the menu or playback first, or the command exits with status 6.

It prints the focus result and exposure settings, for example:

```text
focus     locked
ISO       800
aperture  f/2.8
shutter   0.015625 s
```

It prints `not locked` when autofocus finds nothing. In manual focus, it is always `not locked`.

## camera screenshot

Run `uv run epm2mod camera screenshot /path/to/screen.png` to save what the camera's screen shows as a 720 x 480 pixel PNG. It works in live view, with a menu open, and on a photo in playback, showing icons and menus as the screen has them. It needs numpy and Pillow, which `uv sync` installs.

It takes about a second, reads memory only, and writes nothing to the card. It exits with status 6 while a movie records or a webcam session runs.

Keep the file out of git, because the picture can show your room and Olympus's images. With the cable out, a camera script can copy the screen to the card; see [Copy the screen to the card](camera-scripts.md#copy-the-screen-to-the-card).

## camera record

Run `uv run epm2mod camera record /path/to/screen.mp4` to record a video of what the camera's screen shows: live view with its icons and focus peaking, and menus. Install PyAV once with `uv sync --extra webcam`. The command opens live view and starts recording. Press Ctrl-C to stop, or pass `--seconds 20`.

The video is silent and has the 16:9 shape of the camera's screen. It plays at true speed, with fewer frames a second than the screen. A slow computer gives fewer frames: a Raspberry Pi Zero gave 4.5 a second. When the camera changes to another screen, one frame can still show the old icons over the new picture. When your computer is slower than the camera, the command keeps encoding after you stop.

It exits with status 6 while a movie records or a webcam session runs. If the cable comes out, the command also exits with status 6, and the file keeps what came before. Keep the file out of git, because the video can show your room and Olympus's images.

To repeat a tutorial exactly, record it from a Python script that presses the keys:

```python
camera.live_view()
with camera.record(Path("menu.mp4")) as video:
    camera.press("MENU DOWN DOWN")
    video.wait(2)
```

![A recording of the mode screen while a script presses the down arrow twice](../images/ui/camera-record.gif)

## camera looks

Run `uv run epm2mod camera looks` to print the 12 entries of the camera's ART menu, one per line, such as `ART1    Portra 400`: a film simulation or Olympus's own filter.

Use it to see which look pack the camera has loaded. It reads memory only. To load a look pack from Python, use `load_looks`; see [Use Python](camera-automation.md#use-python).

## camera agent

Use `camera agent` on macOS when you need to reach the camera in USB mode MTP over ssh or from another program. Install the per-user agent once from a Terminal of the Mac's login session:

```bash
uv run epm2mod camera agent install
```

It puts the camera helper in `~/Library/Application Support/EPM2Mod/` and loads it as a launch agent of your login session, with no admin rights. `uv run epm2mod camera agent status` reports whether it answers, and `uv run epm2mod camera agent uninstall` removes it. Without the agent, a command run from a login-session Terminal starts the helper itself.

When the Mac app is installed, a checkout uses the app's signed helper and never writes over it. Without the app, a checkout builds its own helper, `ptp_helper-unsigned`. macOS ties the Removable Volumes permission to the helper's code, so swapping the helper file loses the camera.

The Mac app owns the agent while it runs. When it starts, the app stops any server or helper left running and loads the agent with its own helper. When the app quits, it unloads the agent. While the agent runs, no command starts a second helper, and an unresponsive socket restarts the agent.

## camera battery

Use `camera battery` to check the charge before a long run. Connect the camera in USB mode MTP and run `uv run epm2mod camera battery`. It prints the level in percent and the raw voltage readings `vbat16` and `vbat8`. Because the percentage stays at 100 for most of a charge, the raw readings show discharge first.

## camera lens

Run `uv run epm2mod camera lens` to print the lens's maker, name, focal length, and model code:

```text
maker  Olympus
name   OLYMPUS M.17mm F1.8
focal  17 mm
model  00 01 22 00
```

It prints `no lens` when no lens is attached or when the lens has no electronic contacts. The model code is the same for all copies of a lens, and the command never reads the lens's serial number. It reads memory only.

## camera clock

Run `uv run epm2mod camera clock` to print the camera's date and time, or `not set`.

Pass `--set` to write the computer's date and time to the camera first. Set the clock when the battery was out for a long time: without a date, **Time Lapse Settings** is gray in the menu.

## camera state

Use `camera state` before a task to verify which firmware build the camera is running. Run `uv run epm2mod camera state --expect-build NAME`, which exits 1 on a mismatch so a task stops before running on the wrong build. Without that option, it prints the camera's state and changes nothing:

```text
usb: mtp
label: 2027.02.15
builds: webcam-7-pin-hole-wb
gui: 0x5100
battery: 100 %, power source 0x200
```

The USB mode comes from the bus. In USB mode MTP, the command also reads the firmware's build label from memory, matching build names, the GUI state (a number for the screen the camera shows), and the battery. In USB mode Storage, it opens nothing, so the label is not read.

## camera log

Use `camera log` to check what the firmware logged during a task by reading the Debug Log's RAM rings (the newest log records, still in the camera's memory) over USB mode MTP. Take a cursor before the step, then check the step from that cursor:

```text
uv run epm2mod camera log                     # ends with a cursor line, like: cursor: 17270:4100
uv run epm2mod camera log --since 17270:4100 --expect usb_screen:1
```

`--expect EVENT:ACTION` exits 0 if the records since the cursor include that event with that `action` field and no error record, printing `CHECK PASS` or `CHECK FAIL`. Reading saves nothing, so each check from the same cursor gives the same result. Each ring holds 512 records, and the summary line counts any records lost after the cursor. The command reads memory only. If another client's session holds the camera agent (such as a webcam stream), it exits 6 and leaves that session untouched. Without `--build`, it decodes records using the dictionary for the build matching the camera's label.

## camera wait

Use `camera wait` to pause a script until the camera finishes restarting or replugging. Run `uv run epm2mod camera wait usb --mode mtp` (or `storage`, `any`, or `none` for "has left USB"). It polls the bus twice a second, opens nothing, and prints the mode it saw. It exits 6 after `--timeout` seconds (default 120) with the current mode.

## camera usb-mode

Use `camera usb-mode` to inspect or change the camera's USB Mode setting for future connections. Connect in USB mode MTP and run `uv run epm2mod camera usb-mode storage` (or `mtp`, or `auto`). The camera reads the value back, and the new mode takes effect at the next plug-in. With `mtp` or `storage`, the camera shows no selection screen. To switch immediately without replugging, use `camera usb-switch`. Run `uv run epm2mod camera usb-mode` with no mode to read the current setting.

## camera usb-switch

Use `camera usb-switch` to move the camera between USB mode Storage and MTP with the cable left in. Run `uv run epm2mod camera usb-switch mtp` (or `storage`), which performs four steps:

1. It writes USB Mode and saves it with `prm psave 8`.
2. It restarts the camera with `file reboot`.
3. It waits up to 20 seconds for the camera to come back in the new mode.
4. It reads USB Mode back on the new connection.

Each step prints a `usb-switch:` line on stderr. On macOS without root, a switch to Storage is confirmed by the USB product ID alone, because the Storage shell needs root there. Switching back from Storage to MTP on macOS requires a manual replug: `usb-switch mtp` prints instructions, waits for MTP, and reads USB Mode back. Storage to MTP took 6 seconds on `webcam-5` (`experiments/2026-12-14-usb-reboot/results/camera-run-2.md`), and MTP to Storage took 2.2 to 2.3 seconds ([camera log](../camera-log/2026-12-14-usb-switch.md)).

## camera flash

Use `camera flash` to write a firmware build into the camera over the USB cable. Make the image and run `uv run epm2mod camera flash NAME --disable-ibis`, or run `uv run epm2mod camera flash --olympus-firmware` to restore Olympus's firmware. Start with the camera in USB mode MTP.

When the camera is connected to another computer, run the command where you built the image and pass `--mac USER@HOST:/path/to/epm2-tools`. Startup checks run locally, and only the image is sent over SSH to the camera's host.

Before opening the camera, the command runs start-up checks on the exact image: hookcheck, boot-test with the build's declared differences, update-path-test, and the menu comparison for builds that change menus. A pass is cached by the image's sha256 so the same image is not checked twice. Olympus's firmware and camera-tested builds skip these checks.

The command sends nothing and refuses in three cases:

- A start-up check fails.
- The camera runs an unknown build, or a build without the USB operations.
- The battery is under 80 percent.

Next, it adds a "before" row to the camera log and takes one of two routes, neither of which needs admin rights:

- **MTP.** If the running build supports MTP update operations, the command uploads the image using Olympus's update operations. Before uploading, it takes the screen lock (`flashlock`, the `flash.lock` file in the menu bar app's folder) so other programs cannot turn off the backlight, then turns the backlight on and keeps it on. It writes only when the camera reads its backlight as on. The camera verifies the uploaded image before writing once, and builds from `webcam-10` onward also turn on the backlight right before the update starts (`usb_fw_screen` in the Debug Log). When the screen shows the update has ended, press **ON/OFF** to turn the camera off, then press **ON/OFF** again; the command then restores the Backlit LCD setting.
- **Card.** Otherwise, the command switches the camera to USB mode Storage, copies the update file to the card like `epm2mod install`, and prints your manual steps: unplug the cable, start the card update on the camera, and plug the cable back in under MTP.

The command waits up to a day for the camera in MTP, checks the label, exits 0 only if it matches the build, and logs the result.

## camera webcam

On macOS, you can use `camera webcam` to stream live video from the camera over USB. Your camera needs a build with `usb-tools-9` or later, such as the pinned build. First, install the [agent](#camera-agent), and run `uv sync --extra webcam` once to install PyAV. Next, switch the camera off, plug the cable in, and switch it on. If the camera asks, choose MTP. To start streaming, run:

```bash
uv run epm2mod camera webcam
```

In OBS, add a Media Source with `http://127.0.0.1:8484/stream.mjpg` or a Browser source with `http://127.0.0.1:8484/`. `--width 1280` or `640` serves smaller frames, and `--report FILE` writes session measurements. Ctrl-C ends the session, stops recording, and lets the camera write movies to the card again.

## camera commands

Use `camera commands` to look up a shell command before asking whether the camera supports something. The inventory [data/cam/shell-commands.tsv](../../data/cam/shell-commands.tsv) lists every word the stock firmware's shell accepts, whether help-listed or not, along with its handler, help line, subcommand parsing, and bare-command emulator output. Search it with one or more case-insensitive words (a row must match all of them):

```sh
uv run epm2mod camera commands --search rtc
```

Each command has a status in [data/cam/shell-status.tsv](../../data/cam/shell-status.tsv): `allowed`, `never-send` (with a reason), or `not-yet-tested` (refused by the guard, with code or emulator notes). The guard still sends only lines in `allow.json`. `cli/tests/integration/test_shell_inventory.py` fails if a firmware command is missing from the inventory or lacks a status. To rebuild the inventory after a firmware or probe change, run `uv run python gen/shell-inventory/inventory.py /path/to/workdir`, which takes about 40 minutes in the emulator.
