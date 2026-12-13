# Flash the E-PM2 from an SD card

The owner tested this procedure on an E-PM2 with both stock and modified firmware ([camera log](../camera-log/README.md)).

## Steps

1. Charge the battery fully and format a small SD card in the camera.
2. Build or locate the firmware BIN file:
   - Stock firmware is at `firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN`.
   - For modified firmware, run `uv run epm2mod build make NAME` (see the [README](../../README.md) and [conventions](../dev/conventions.md#making-firmware)). That writes `build/NAME.BIN` and copies it to `build/DCOLYMP/E1019999.BIN`.
   - To write directly to an SD card and check the copy, run `uv run epm2mod install --card DIR --build NAME`. Replace `DIR` with the card's top folder. Add `--allow-untested` for a build that is not camera-tested yet.
   - To write an extra copy, add `-o FILE` to `build make`. All flags are in the [command-line reference](../reference/cli.md).
3. Copy the BIN file to the card as **`DCOLYMP/E1019999.BIN`**. Make sure it is the only file in `DCOLYMP`. Compare the sha256 checksum on the card against the build output.

## Flash

<!-- BEGIN flash-steps: made from web/packages/ui/src/lib/flashSteps.ts by npm run flash-docs -->
| Step | |
|---|---|
| 1. Open the cover on the bottom of the camera and put in a charged battery and the SD card. | <img src="../images/flashing/01-card.svg" width="320" alt="The SD card goes into the bottom of the camera."> |
| 2. Make sure the camera is off: if the screen is on, press ON/OFF on the top. | <img src="../images/flashing/02-off.svg" width="320" alt="The ON/OFF button on top of the camera."> |
| 3. Read steps 4 and 5 first. Then, with the camera off, press OK, the center of the arrow pad, and keep holding it. | <img src="../images/flashing/03-hold-ok.svg" width="320" alt="The OK button in the center of the arrow pad is held down."> |
| 4. Keep holding OK, then press and hold ON/OFF as well. Keep both held until the orange lamp on the front stays lit. | <img src="../images/flashing/04-power-on.svg" width="320" alt="OK and ON/OFF are both held down."> |
| 5. When the orange lamp on the front of the camera stays lit, let go of both buttons. | <img src="../images/flashing/05-let-go.svg" width="320" alt="The lamp on the front lights and both buttons are let go."> |
| 6. Do not touch or turn off the camera: the lamp blinks after 1 to 2 minutes. | <img src="../images/flashing/06-wait.svg" width="320" alt="The lamp on the front stays lit while the camera writes the update."> |
| 7. When the lamp blinks, the update is done: press ON/OFF to turn the camera off and on again, then go on below the steps. | <img src="../images/flashing/07-done.svg" width="320" alt="The lamp on the front blinks and ON/OFF is pressed twice."> |
<!-- END flash-steps -->

## Check

1. Go to **MENU → SETUP → Setup Menu (wrench tab) → Firmware** and check the version. An EPM2Mod build reads `Body : 1.6  EPM2Mod YYYY.MM.DD`.
2. To recover from a bad flash, flash the stock BIN file the same way.

If the camera starts normally at step 4 of Flash, it did not recognize the file and wrote nothing. You can try the fallback name `E1011600.BIN`. However, the camera may ignore it as an equal version.

**Never** put an E-PL5 file (`E100…`) on the card. The E-PM2 updater searches for `E100????BIN` and accepts the E-PL5 model ID `0x1000` for main packages (verified in code, see [firmware-map.md](../reference/firmware-map.md)). Check that header bytes 2 and 3 read `10 10` before every flash.

For the sources of this procedure, see the [verification notes](../dev/verification.md#flash-procedure-sources-checked-2026-11-08).
