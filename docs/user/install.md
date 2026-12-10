# Install

<!-- BEGIN GENERATED: pinned-build -->
`install` on the command line writes the firmware **`myset-panel-13`**, with every feature in the [feature list](../../README.md#added-features). The [camera log](../camera-log/) records its camera test of 2026-12-10. The installer writes the build of its release, and the first part of the feature list names the features of the latest release.

| | sha256 |
|---|---|
| Stock firmware, `OLY_E_101_1600_0000_0000.BIN` | `34d339ac3986ba8c10f494dbe2e4ae8f143ebf5bbfaa356e3ff9b7f40fc3e300` |
| Pinned build, `myset-panel-13` | `c29bdf70407efd1c2137c6a45041da7e37218e3fcc9b35f59474e33fc14b55a1` |

A release holds this build with the day of the release on the Firmware screen. Its sha256 is then another one: the release notes give both.
<!-- END GENERATED: pinned-build -->

The camera test of `myset-panel-6` flashed the file that `install --disable-ibis` writes (sha256 `c544b5915c1073d89f1345effe8c6ea785c22bd3031b80469596f1a6d771ba98`). The file in the table is the one that `install` writes without that option. It was checked in the emulator only.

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
