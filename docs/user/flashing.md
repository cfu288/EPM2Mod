# Flashing the E-PM2 from an SD card

This procedure is confirmed on the E-PM2 with stock and modified firmware ([camera log](../camera-log/README.md)).

## Steps

1. Charge the battery fully. Use a small card formatted in the camera.
2. Build or choose a BIN:
   - Stock: `firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN`
   - Modified: make it with `uv run epm2mod build make NAME` (see [../README.md](../../README.md) and [conventions.md](../dev/conventions.md), "Making firmware"). The result is `build/<name>.BIN`, and a copy at `build/DCOLYMP/E1019999.BIN`. `uv run epm2mod install --card DIR --build NAME` (add `--allow-untested` for a candidate) makes the same file and puts it at `DIR/DCOLYMP/E1019999.BIN` (`DIR`: the card's top folder), and checks the copy. With `-o FILE`, `make` writes one more copy of the file at `FILE`. The flags are in [cli.md](../reference/cli.md).
3. Copy it to the card as **`DCOLYMP/E1019999.BIN`**. It must be the only file in `DCOLYMP`. Check the sha256 on the card against the build output.
4. With the camera off and the card in, hold **OK** and the **ON/OFF** button together. When the orange lamp on the front (the AF illuminator) lights steadily, let go of both.
5. The lamp shows progress:
   - **Solid orange, 1 to 2 minutes:** writing. **Do not touch the camera.**
   - **Blinking:** finished. It keeps blinking until you power off.
6. Power off, then on normally. Check MENU → SETUP → wrench tab → Firmware: an EPM2Mod build reads `Body : 1.6  EPM2Mod YYYY.MM.DD`.
7. **Recovery:** flash the stock BIN the same way.

If the camera boots straight to live view at step 4, the file wasn't recognized and nothing was written. The fallback name is `E1011600.BIN`, but it may be ignored as an equal version.

**Never** put an E-PL5 file (`E100…`) on the card. The E-PM2 updater searches for `E100????BIN` and accepts the E-PL5 model id 0x1000 for main packages (verified in code, see [firmware-map.md](../reference/firmware-map.md) §2), so it would not reject one. Check that header bytes 2–3 read `10 10` before every flash.

The sources of this procedure are in the [verification notes](../dev/verification.md#flash-procedure-sources-checked-2026-11-08).
