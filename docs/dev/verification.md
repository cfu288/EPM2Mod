# Verification notes (2026-11-08)

- **Where the stock file comes from:** ep5-fw-reverse says it took the E-PM2 v1.1–v1.6 files from an xdel.ru `pre_fix/` folder. That folder is not in xdel.ru's current listing, and Wayback has no E-PM2 BIN, so there is no direct independent copy. Indirect checks:
  - The repo's E-PL5 v1.6 is byte-identical to xdel.ru's live `original/penepl5/` copy (sha256 `1355c2b8…0c01`).
  - E-PM2 v1.6 blocks 1–3 are byte-identical to that independent E-PL5 file.
  - The OM tail differs from the E-PL5's only in the model ID and checksum.
  - Block 0 has no independent reference. The camera ran it (2026-11-08) and stock behaviour looked normal.
- **Tool:** `oetool` unpack→pack reproduces all six stock files exactly.
- **Camera:** see the [camera log](../camera-log/README.md). Modified firmware is accepted.
- **Camera state around a flash:** take `epm2mod camera snapshot` before and after the flash. Then compare the two with `epm2mod camera diff` ([camera-shell.md](camera-shell.md#snapshot-the-camera-before-and-after-a-flash)). A setting that changed is one the flash reset or the build touched.

## Flash procedure sources (checked 2026-11-08)

| # | Source | Camera | What it says |
|---|---|---|---|
| A | lightsnowdev, "New Olympus OM-D and PEN Firmware Leaks!" (12 Nov 2014, Wayback) | **E-PM2**, E-P5, E-M5, others | "If you have an E-PM2 rename it to `E1011300.BIN` … folder called `DCOLYMP` … start the camera while pushing the OK button. The red LED will go on for about 1 minute. If it's flashing on/off … the process is finished." |
| B | lightsnowdev, Firmware Control page (2014, Wayback) | Includes the E-PM2 | Same method. "Wait until the red LED is blinking on/off. This means the process is finished." |
| C | xdel.ru `install-fw.txt` | E-M5 III | "orange front LED will turn on. DO NOT TURN THE CAMERA OFF WHILE THE LED IS ON. Wait until it blinks rapidly. This means the process is finished." |
| D | ep5-fw-reverse `HARDWARE_RUNBOOK.md` (2026-10-24) | E-P5 | `DCOLYMP\E1089999.BIN`, hold OK. Reads blinking as still writing, which **is wrong for the E-PM2**. |
| E | E-PM2 v1.6 block 0 (local) | E-PM2 | Contains `DCOLYMP`, the pattern table `E101????BIN … E100????BIN`, and `[firmup]` strings. |

The procedure is in [flashing.md](../user/flashing.md). The `9999` suffix makes the camera treat the file as newer than anything installed (PhotoDmiK: "9999 in name of BIN file fools updater to think its newer 9.999 version").
