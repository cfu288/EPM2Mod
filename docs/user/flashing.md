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
4. With the camera off and the card inserted, hold **OK** and **ON/OFF** together. When the orange front lamp (the AF illuminator) lights steadily, release both buttons.
5. Watch the lamp to track progress:
   - **Solid orange for 1 to 2 minutes.** The camera is writing firmware. **Do not touch the camera.**
   - **Blinking orange.** The update is finished. The lamp keeps blinking until you turn the camera off.
6. Turn the camera off and back on normally. Go to **MENU → SETUP → Setup Menu (wrench tab) → Firmware** and check the version. An EPM2Mod build reads `Body : 1.6  EPM2Mod YYYY.MM.DD`.
7. To recover from a bad flash, flash the stock BIN file the same way.

If the camera boots straight to live view at step 4, it did not recognize the file and wrote nothing. You can try the fallback name `E1011600.BIN`. However, the camera may ignore it as an equal version.

**Never** put an E-PL5 file (`E100…`) on the card. The E-PM2 updater searches for `E100????BIN` and accepts the E-PL5 model ID `0x1000` for main packages (verified in code, see [firmware-map.md](../reference/firmware-map.md)). Check that header bytes 2 and 3 read `10 10` before every flash.

For the sources of this procedure, see the [verification notes](../dev/verification.md#flash-procedure-sources-checked-2026-11-08).
