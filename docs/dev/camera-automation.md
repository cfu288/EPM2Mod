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

The `Camera` class in [cli/src/epm2mod/camera.py](../../cli/src/epm2mod/camera.py) is the Python API. Start with `Camera`. Its methods have the same names as these `epm2mod camera` commands: `get`, `set`, `restart`, `state`, `battery`, `log`, `snapshot`, and `restore`.

The following sample reads ISO, opens live view, presses INFO, and takes a photo. The `with` block closes the connection when the block ends, even if an error occurs.

Replace `/path/to/epm2-tools` with the path to your clone, save the file as `/path/to/photo.py`, and run `uv run python /path/to/photo.py` from the repository root:

```python
from pathlib import Path

from epm2mod import camprim, camrecipes
from epm2mod.camera import Camera
from epm2mod.paths import RepoPaths

with Camera.connect(RepoPaths(Path("/path/to/epm2-tools"))) as camera:
    print(camera.get(6).current)  # 6 is ISO; 0 means Auto
    camrecipes.start_shooting(camera.cam)  # live view opens, so keys and photos work
    camprim.ui_key(camera.link, camprim.Key.INFO, 0)  # press INFO
    camprim.ui_key(camera.link, camprim.Key.INFO, 1)  # release it
    camrecipes.take_photo(camera.cam)
    camrecipes.wait_card_idle(camera.cam)
```

`Camera` has no methods for keys or photos yet, so the sample calls two lower-level modules:

- Use `camrecipes` when `Camera` does not do what you need. Its functions check the camera's state before they act.
- Use `camprim` for a single camera operation.

Keys and photos require live view, which `start_shooting` opens. The camera treats a key as held until you release it, so call `ui_key` with `0` to press a key and `1` to release it.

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
