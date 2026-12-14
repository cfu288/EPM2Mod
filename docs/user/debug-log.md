# Debug Log

Debug Log records camera events to a file on your SD card.

## Setup

1. Go to **MENU → SETUP → Custom Menu → J. Utility**.
2. Press **DOWN** past **Load Looks** to **Debug Log**.
3. Select **On** and press **OK**.

<img src="../images/ui/debug-log-list.png" width="320" alt="Debug Log with Off and On">
<img src="../images/ui/debug-log-on.png" width="320" alt="Debug Log reads On">

If the menu has no Custom Menu tab (gears icon), enable it in **MENU → SETUP → Setup Menu (wrench tab) → Menu Display**.

## Usage

When **Debug Log** is **On**, the camera writes events to `EPM2LOG.BIN` in the top folder of the SD card. It flushes the log when you open a menu or playback and when you turn the camera off.

To decode the file from a checkout, run `uv run epm2mod log decode EPM2LOG.BIN`. For the file structure, see [the log format](../reference/logging.md).

## Limits

- **Off** is the default. When set to **Off**, the camera writes no file and keeps no record after start-up.
- The log file stops growing at 4 MiB. Delete `EPM2LOG.BIN` to record new events.
- The menu row text stays in English in every menu language.
