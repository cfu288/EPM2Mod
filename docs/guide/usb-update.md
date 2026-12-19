# Firmware update over USB

Update the camera's firmware over its USB cable from the command line, in the same USB mode the webcam uses (MTP). You do not switch the camera to Storage, and on a Mac you do not need administrator rights. The camera checks the file before it writes it, as it does for an update from the card. This feature is not yet tested on the camera.

## Update

The camera must already run EPM2Mod firmware with this feature (Firmware screen 2027.02.25 or later). The first install goes through the card, as described in the [README](../../README.md#install).

1. Turn the camera off, connect its USB cable to the computer, and turn the camera on. On the camera's USB screen, select **MTP** and press **OK**.
2. Run `uv run epm2mod camera flash BUILD`, with `--disable-ibis` for a camera whose image stabilizer is broken.
3. When the camera shows the update's result screen, press **ON/OFF**. The command then reads the camera's firmware version and checks it.
4. To see the version on the camera, go to **MENU → SETUP → Setup Menu (wrench tab) → Firmware**.

<img src="../images/ui/firmware-label.png" width="320" alt="The Firmware screen: Body EPM2Mod 2027.02.25">

## Limits

- Charge the battery fully first. The camera does not charge over USB.
- Do not unplug the cable or turn off the camera while it writes.
