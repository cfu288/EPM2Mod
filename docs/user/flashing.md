# Flash the E-PM2 from an SD card

This guide has been tested on an E-PM2 running both stock and modified firmware ([camera log](../camera-log/README.md)).

**Use E-PM2 files only.** Never put an E-PL5 firmware file (`E100…`) on the SD card. The E-PM2 will not reject it ([firmware-map.md](../reference/firmware-map.md)).

## Prepare the SD card

1. Fully charge the camera's battery. Use an SD card that was already used in the camera.
2. Copy the firmware file onto the SD card using one of these two methods:
   - **With the command-line tool:** Run `uv run epm2mod install --card DIR --build NAME`, replacing `DIR` with the SD card's top-level folder. This copies the file and verifies the copy.
   - **By hand:** Create a folder named `DCOLYMP` at the top level of the SD card, copy the BIN file into it, and rename the file to `E1019999.BIN`. Make sure it is the only file in `DCOLYMP`.
3. Eject the SD card from your computer.

## Flash

<!-- BEGIN flash-steps: made from web/packages/ui/src/lib/flashSteps.ts by npm run flash-docs -->
| Step | |
|---|---|
| 1. Open the cover on the bottom of the camera, insert a charged battery and the SD card, and close the cover. | <img src="../images/flashing/01-card.svg" width="320" alt="The battery and card cover on the bottom of the camera."> |
| 2. If the screen is on, press ON/OFF to turn the camera off. | <img src="../images/flashing/02-off.svg" width="320" alt="ON/OFF on the top of the camera is pressed."> |
| 3. Press and hold OK (the center of the arrow pad). While holding OK, press and hold ON/OFF too. Keep holding both until the orange light on the front stays lit, then let go of both. | <img src="../images/flashing/03-hold.svg" width="320" alt="OK is held, then ON/OFF too, the lamp on the front lights, and both are let go."> |
| 4. Wait 1 to 2 minutes until the light blinks. Do not touch or turn off the camera while the light is lit. | <img src="../images/flashing/04-wait.svg" width="320" alt="The lamp on the front stays lit while the camera writes the update."> |
| 5. When the light blinks, the update is complete. Press ON/OFF to turn the camera off, then press it again to turn it back on. Continue below the steps. | <img src="../images/flashing/05-done.svg" width="320" alt="The lamp on the front blinks and ON/OFF is pressed twice."> |

Camera drawings: Olympus PEN E-PM2 instruction manual, pages 8 and 9.
<!-- END flash-steps -->

## Check the firmware version

Find the MENU button at the lower left of the arrow pad. Go to **MENU → SETUP → wrench tab → Firmware** and check the version. An EPM2Mod build reads `Body : 1.6  EPM2Mod YYYY.MM.DD`.

If the camera turns on normally at step 3 of Flash, it did not see the update and nothing was changed. Turn the camera off. Check that `DCOLYMP/E1019999.BIN` is the only file in `DCOLYMP`, and that you are holding OK before you press ON/OFF. If it still turns on normally, rename the file to `E1011600.BIN`. The camera may skip that name because it already has version 1.6.

## Recovery

To go back to the stock firmware or recover from a bad flash, repeat these steps using the stock BIN file.

## For developers

- The stock firmware is at `firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN`.
- To build modified firmware, run `uv run epm2mod build make NAME` (see the [README](../../README.md) and [conventions](../dev/conventions.md#making-firmware)). That writes `build/NAME.BIN` and copies it to `build/DCOLYMP/E1019999.BIN`. To write an extra copy, add `-o FILE`.
- Add `--allow-untested` to `install` for a build that is not camera-tested yet. All flags are in the [command-line reference](../reference/cli.md).
- After copying by hand, compare the sha256 checksum on the card against the build output.
- The E-PM2 updater searches for `E100????BIN` and accepts the E-PL5 model ID `0x1000` for main packages (verified in code; see [firmware-map.md](../reference/firmware-map.md)). Check that header bytes 2 and 3 read `10 10` before every flash.

For the sources of this procedure, see the [verification notes](../dev/verification.md#flash-procedure-sources-checked-2026-11-08).
