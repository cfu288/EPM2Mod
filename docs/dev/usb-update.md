# Firmware update over USB

Update EPM2Mod firmware over the USB cable with `uv run epm2mod camera flash` instead of taking out the SD card, copying a file, putting the card back, and starting the camera with a button held. When you flash test builds often, one command and a few button presses save time. The camera uses MTP, the USB mode for transferring pictures (also used by the webcam), so you do not switch to Storage, where the camera acts as a disk, or need administrator rights on a Mac. The camera checks the file before writing it, just as it does for a card update. It is tested on the camera: see the [camera log](../camera-log/README.md) for each update.

For your first install or the card method, use the [README](../../README.md#install) or [flashing.md](../user/flashing.md). For what the command does step by step, see [camera commands](commands-camera.md#camera-flash).

## Update

Follow these steps to flash a build over USB. Your camera must already run EPM2Mod firmware with this feature: release 2026.12.29 or later, or a development build from `webcam-8` on.

1. Turn the camera off, connect its USB cable to the computer, and turn the camera on. On the camera's USB screen, select **MTP** and press **OK**.
2. Run `uv run epm2mod camera flash BUILD`, where `BUILD` is the name of a build description in `data/builds/`. Add `--disable-ibis` if the camera's image stabilizer is broken.
3. The command turns on the camera backlight, checks that it is on before writing anything, and stops if it is not. Watch the camera screen to monitor the update progress.
4. When the camera displays the update result screen, press **ON/OFF**. The command then reads and checks the camera's firmware version.
5. To check the version on the camera, go to **MENU → SETUP → Setup Menu (wrench tab) → Firmware**.

<img src="../images/ui/firmware-label.png" width="320" alt="The Firmware screen: Body EPM2Mod 2027.02.25">

## Limits

Check these requirements before you start, and keep the connection stable while the camera writes.

- Fully charge the battery first. The camera does not charge over USB.
- Start from the camera's USB screen. The command will not upload while the camera shows another screen, such as live view after a webcam session. End the webcam session to return to the USB screen. If it still shows live view, turn the camera off, unplug the cable and plug it back in, turn the camera on, and select **MTP** on the USB screen.
- Do not unplug the cable or turn off the camera while it writes.
