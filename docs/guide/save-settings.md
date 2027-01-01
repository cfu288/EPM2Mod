# Save and restore your camera settings

Save all your camera's settings in a file on your computer before a test or a firmware update. If something changes, put every setting back with one command instead of going through the menus.

The file holds your menu settings, the shooting mode, and your saved Mysets.

<img src="../images/ui/myset-saved.png" width="320" alt="The Reset/Myset screen: Myset1 is Set, Myset2 to Myset4 show No Data">

## Setup

1. Set up [the command line](command-line.md) and [the USB connection](../dev/camera-automation.md#set-up).
2. Turn the camera off, connect its USB cable, and turn it on. On the camera's USB screen, select **MTP** and press **OK**.

## Save

Give the file a name that you recognize later:

```sh
uv run epm2mod camera snapshot my-camera.json
```

## Compare

To see what changed since then, save a second file and compare the two:

```sh
uv run epm2mod camera snapshot now.json
uv run epm2mod camera diff my-camera.json now.json
```

## Restore

1. See what the restore would write:

   ```sh
   uv run epm2mod camera restore my-camera.json --dry-run
   ```

2. Put the settings back:

   ```sh
   uv run epm2mod camera restore my-camera.json
   ```

The camera restarts once if the shooting mode changes. Leave the cable connected until the command prints its last line, `N restored, 0 not back`. If a line starts with `NOT back`, it says what to set on the camera. If the cable comes out, connect it and run the command again.

## Limits

- A file works only with the camera that it was saved from.
- To save the settings inside your Mysets, connect in **MTP**. In **Storage**, the file holds only which Mysets you saved.
- Your photos and the camera's date and time are not in the file.
- Restoring settings and the shooting mode is tested on a camera. Restoring the settings inside your Mysets is tested only in the emulator.

For implementation details, see the [restore notes](../../experiments/2026-12-25-camera-restore/NOTES.md).
