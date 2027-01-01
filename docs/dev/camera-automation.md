# Camera automation overview

From your computer, you can read and change settings, press keys, take photos, and update the firmware. You can use a terminal command, Python code, or a script that the camera plays from its SD card. This page helps you choose an approach, connect your camera, read a setting, and find the page for each task.

To follow this page, you need a clone of the repository and an E-PM2 camera running EPM2Mod. If you only want to back up your settings, see [Save and restore your camera settings](../guide/save-settings.md).

## Choose a tool

Use this table to pick the tool for your task.

| Task | Tool |
|---|---|
| Back up, compare, or restore settings | [`epm2mod camera snapshot`](commands-camera.md#camera-snapshot), [`diff`](commands-camera.md#camera-diff), [`restore`](commands-camera.md#camera-restore) |
| Copy photos to your Mac as you shoot | [`epm2mod camera tether`](commands-camera.md#camera-tether) |
| Use the camera as a webcam on your Mac | [`epm2mod camera webcam`](commands-camera.md#camera-webcam) |
| Update the firmware | [`epm2mod camera flash`](commands-camera.md#camera-flash) |
| Check which build the camera runs, and its battery | [`epm2mod camera state`](commands-camera.md#camera-state) |
| Read the Debug Log | [`epm2mod camera log`](commands-camera.md#camera-log) |
| Read or change a setting | [`epm2mod camera get`](commands-camera.md#camera-get), [`set`](commands-camera.md#camera-set) |
| Move photos from the card to your computer | [`epm2mod camera take-off`](commands-camera.md#camera-take-off) |
| Save a picture of the camera's screen | [`epm2mod camera screenshot`](commands-camera.md#camera-screenshot) |
| Record a video of the camera's screen | [`epm2mod camera record`](commands-camera.md#camera-record) |
| Check the focus and exposure without taking a photo | [`epm2mod camera focus`](commands-camera.md#camera-focus) |
| Identify the attached lens | [`epm2mod camera lens`](commands-camera.md#camera-lens) |
| List the film simulations in the ART menu | [`epm2mod camera looks`](commands-camera.md#camera-looks) |
| Read or set the camera's date and time | [`epm2mod camera clock`](commands-camera.md#camera-clock) |
| Restart the camera without touching it | [`epm2mod camera restart`](commands-camera.md#camera-restart) |
| Automate several steps from a computer | [Python library](#use-python) |
| Test playback, or anything else that the USB cable gets in the way of | [Camera script](camera-scripts.md) |
| Test a feature for a release | [pytest](testing.md#the-test-suite) |
| Look up a setting's number or what a shell command prints | [Camera shell reference](../reference/camera-shell.md) |

## How the tools fit together

This diagram shows how the computer tools and SD card scripts reach the camera.

```text
epm2mod camera ─┐
your Python ────┼─► library ─USB─► camera
camera tests ───┘

epm2mod script ───► SD card ─────► camera
```

The commands, your Python code, and the camera tests share one Python library (`cli/src/epm2mod`) that talks to the camera over USB. Part of what the library sends goes to the camera shell, a text command line in the firmware. Because some shell commands can format the card or erase the firmware, the library blocks commands that are not on a tested list. A camera script runs without a USB cable because EPM2Mod plays it inside the camera.

## Set up

Complete these steps once before you run any camera commands.

1. Install `uv` 0.13 or later. To update an older version, run `uv self update`.
2. From the repository root, run `uv sync --extra usb`. This command installs `pyusb` with bundled `libusb`.
3. On macOS, run `uv run epm2mod camera agent install`. This command installs a helper that reaches the camera ([camera agent](commands-camera.md#camera-agent)).
4. On Linux, only root can open the camera's USB device without a udev rule. To give your user access in the USB modes Storage (`012e`) and MTP (`012f`), save these lines as `/etc/udev/rules.d/70-epm2mod-camera.rules`:

   ```text
   SUBSYSTEM=="usb", ATTR{idVendor}=="07b4", ATTR{idProduct}=="012e", GROUP="plugdev", MODE="0660"
   SUBSYSTEM=="usb", ATTR{idVendor}=="07b4", ATTR{idProduct}=="012f", GROUP="plugdev", MODE="0660"
   ```

   To load the new rule, run `sudo udevadm control --reload-rules`. Your user must be in the group `plugdev`.
5. Switch the camera off, plug in the USB cable, and switch the camera on. If the camera shows its USB screen, select **MTP** and press **OK**.

MTP is the USB mode for transferring pictures. In MTP mode, the commands do not need admin rights.

## Read your first setting

Every camera setting has a number. Setting 6 is ISO.

Run this command from the repository root:

```sh
uv run epm2mod camera get 6
```

The command prints `ISO (setting 6): 0` for ISO Auto. For a fixed ISO, it prints another number, such as `1536` for ISO 200.

Reading a setting changes nothing on the camera. To change a setting, use [`camera set`](commands-camera.md#camera-set). You can find all setting numbers in the [settings table](../reference/camera-shell.md#settings).

## Use Python

The `Camera` class in [cli/src/epm2mod/camera.py](../../cli/src/epm2mod/camera.py) is the Python API. Each method docstring states what the method waits for, what it returns, and which errors it raises. Read the docstrings in that file or run `uv run python -m pydoc epm2mod.camera.Camera`.

The following sample reads ISO, presses INFO, takes a photo, and copies the photo to the current folder. The photo also stays on the card. The `with` block closes the connection when the block ends, even if an error occurs.

Replace `/path/to/epm2-tools` with the path to your clone, save the file as `/path/to/photo.py`, and run `uv run python /path/to/photo.py` from the repository root:

```python
from pathlib import Path

from epm2mod.camera import Camera
from epm2mod.paths import RepoPaths

with Camera.connect(RepoPaths(Path("/path/to/epm2-tools"))) as camera:
    print(camera.get(6).current)  # 6 is ISO; 0 means Auto
    camera.press("INFO")
    for file in camera.photo():
        print(file.name, file.size)
        Path(file.name).write_bytes(camera.read_file(file))
```

`Camera` provides methods with the same names as these `epm2mod camera` commands: `battery`, `clock`, `flash`, `focus`, `get`, `lens`, `log`, `looks`, `record`, `restart`, `restore`, `screenshot`, `set`, `snapshot`, `state`, `take_off`, and `webcam`.

Use these additional methods on `Camera`:

| To do this | Call |
| --- | --- |
| Press keys (`camprim.Key` names) | `press("MENU RIGHT OK")` |
| Open live view | `live_view()` |
| Choose a shooting mode | `mode("A")` |
| Change a menu row by its English text (`@A01E@` is the Fn icon) | `menu("Custom Menu", "Button/Dial", "Button Function", "@A01E@Function", choose="Myset1")` |
| Save a Myset with current settings (for example, exposure compensation setting `2` at `170`) | `save_myset(1, {2: 170})` |
| Load a Myset | `myset(1)` |
| Take a photo and return the new files | `photo()` |
| Record a 10-second movie and return the new files | `movie(10)` |
| List files on the card | `files()` |
| Copy a file from the card | `read_file(file)` |
| Delete a file on the card (no undo) | `remove_file(file)` |
| Wait for a condition (returns `False` after 8 seconds) | `until(lambda: camera.get(6).current == 0)` |
| Give the camera to another program temporarily | `with camera.released():` |
| Wait up to 60 seconds until the camera is plugged in, then open it | `with Camera.connect(paths, wait=60) as camera:` |
| Restore settings, Mysets, and shooting mode when the block ends, even after an error | `with camera.restored() as left:` |
| Set shutter time (s), ISO, and exposure compensation (EV) | `expose(shutter=1/250, iso=800, bias=0.7)` |
| Half-press the shutter button to get focus lock, ISO, aperture, and shutter time | `focus()` |
| Read the exposure, film simulation, and lens name of a photo on the card | `photo_info(file)` |
| Move files from the card to a folder after comparing the copies | `take_off(files, Path("photos"))` |
| Read free space on the card in bytes | `free_bytes()` |
| Read a Myset's contents without loading it | `read_myset(1)` |
| List the 12 names in the ART menu | `looks()` |
| Select a film simulation or filter by name | `film("Portra 400")` |
| Load a look pack and get the previous one back as bytes | `old = load_looks(Path("EPM2LOOK.BIN").read_bytes())` |
| Develop a RAW file in the camera with RAW Data Edit | `develop(raw, {}, "ART BKT")` |
| Capture the screen as a Pillow image | `screenshot()` |
| Record the screen into an MP4 file while a `with` block runs | `with camera.record(Path("menu.mp4")) as video:` |
| Identify the lens | `lens()` |
| Read backlight, live view, battery, free memory, and temperature | `health()` |
| Read or set the camera's date and time | `clock()`, `clock(set=datetime.now())` |
| Collect Debug Log records during a block | `with camera.logging(paths) as records:` |
| Update the firmware | `Camera.flash(...)` |

Keep these details in mind when you write Python code:

- The first key press, photo, or movie opens live view for this computer. You do not need to call `live_view()` first.
- `press` waits until the camera handles each key, so you do not need `time.sleep` between keys.
- `load_looks` replaces the film simulations in the camera. Save the returned bytes so you can restore the previous film simulations with `load_looks(old)`.
- `develop` works only on the last picture on the card.
- Inside `with camera.logging(paths)`, wait with `camera.until` instead of `time.sleep`. The log is read during these waits, and the camera keeps only its last 512 records per processor.
- `movie` presses the movie button, so its function must be REC (setting `48` at `44`).
- `menu`, `mode`, and `myset` look up rows by ID, so they work with any camera menu language. Use the English row names in your code. `TEXT_IDS` in [cli/src/epm2mod/cammenu.py](../../cli/src/epm2mod/cammenu.py) lists the known rows; add any missing row there.

When `Camera` cannot do what you need yet, use the lower-level modules and pass them `camera.cam` or `camera.link`:

- `camrecipes` provides functions that check the camera's state before they act.
- `camprim` provides one function for each single camera operation.

If a second place needs the same operation, add a method to `Camera`.

## USB modes

The camera has two USB modes that these tools use, and most tasks need MTP.

| | MTP | Storage |
|---|---|---|
| The camera appears as | A camera for transferring pictures | A disk with the SD card's files |
| Firmware it needs for the shell | EPM2Mod with the project's USB operations, such as the pinned build | Any, also Olympus's own |
| Admin rights on macOS | None | Root, for the shell |
| Read and change settings | Yes | Yes |
| Press keys and take photos | Yes, while live view is open | No |
| `camera log`, `tether`, `webcam` | Yes | No |

To change the mode without unplugging the cable, use [`camera usb-switch`](commands-camera.md#camera-usb-switch).
