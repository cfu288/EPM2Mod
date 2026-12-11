# Install

<!-- BEGIN GENERATED: pinned-build -->
`install` on the command line writes the firmware **`myset-panel-14`**, with every feature in the [feature list](../../README.md#added-features). It passed its camera test on 2026-12-11 ([camera log](../camera-log/)). The installer writes the firmware of its release. The [latest release table](../../README.md#in-the-latest-release) in the README lists the features of that firmware.

| | sha256 |
|---|---|
| Stock firmware, `OLY_E_101_1600_0000_0000.BIN` | `34d339ac3986ba8c10f494dbe2e4ae8f143ebf5bbfaa356e3ff9b7f40fc3e300` |
| Firmware that `install` writes, `myset-panel-14` | `1ea258a6775d1ded2930be0fdb7a136b1e000e5ad27c8f617d8a912a78c48873` |

A release holds this firmware with the day of the release on the Firmware screen. Its sha256 is then another one: the release notes give both.
<!-- END GENERATED: pinned-build -->

The camera test flashed the file that `install --disable-ibis` writes (sha256 `ee02e44f04effa4b0d2a8d86e04f5ca87881cf9988a960ecc92be02d8a66d28e`). The file in the table is the one `install` writes without that option. It was checked in the emulator only.

The install steps are in the [README](../../README.md#install).

## Checksums

`install` verifies the checksum itself and stops if it does not match. It also reads each file back from the SD card and compares the checksum. To see what is on the card, run `uv run epm2mod inspect --card /path/to/card`. All commands and options are in the [command-line reference](../reference/cli.md).

## Restore Original Firmware

1. Put Olympus's original firmware on the card (it is downloaded from OM Digital Solutions and checked):

   ```sh
   uv run epm2mod restore --card /path/to/card
   ```

   Without a card: `uv run epm2mod restore -o FILE`, then copy the file to the card as `DCOLYMP/E1019999.BIN`.
2. Do the steps that `restore` prints. One step resets the camera's settings, because the settings that EPM2Mod added stay in the camera after the original firmware is installed.

The installer does the same: choose **Olympus original** at the Firmware step.

## Notes

- Your camera settings are kept when you flash.
- You can leave the firmware file on the card. The camera only reads it when you hold **OK** while switching on.
- Only use firmware built for the E-PM2.

For how the update process works, see [flashing](flashing.md).
