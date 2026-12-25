# How the stock firmware and the flash procedure were verified

Every EPM2Mod build starts from Olympus's stock firmware file, and the project's first copy of that file came from a third-party repository. This page records how the project checked that the file is genuine, that unpacking and repacking it loses nothing, and that its flash procedure is the one others used.

To download and verify the stock firmware file today, see [commands-repo.md](commands-repo.md#repo-fetch-stock). When you flash a camera, follow [flashing.md](../user/flashing.md) and run `epm2mod camera snapshot` before and after to check what changed. For the file's layout, see [firmware-format.md](../reference/firmware-format.md).

## Stock firmware and tool verification

These checks were recorded on 2026-11-08 when the project started to confirm that the stock files and packing tool are trustworthy.

- **Origin of stock firmware files.** `ep5-fw-reverse` (a third-party firmware repository) states that its E-PM2 v1.1–v1.6 files came from a `pre_fix/` folder on `xdel.ru`, a third-party site that hosts old Olympus firmware. Because that folder is no longer listed and Wayback, the Internet Archive's Wayback Machine, has no E-PM2 BIN, we verified them indirectly:
  - The repository's E-PL5 v1.6 file is byte-identical to `xdel.ru`'s live `original/penepl5/` copy (sha256 `1355c2b8…0c01`).
  - E-PM2 v1.6 blocks 1–3 are byte-identical to that independent E-PL5 file.
  - The OM tail (the last part of the file) differs from the E-PL5 tail only in model ID and checksum.
  - Block 0 has no independent online copy, but the camera ran it on 2026-11-08 with normal stock behavior.
- **Container tool.** Unpacking and packing with `oetool`, the firmware container tool, reproduces all six stock files byte for byte.
- **Camera verification.** The E-PM2 accepts modified firmware. See the [camera log](../camera-log/README.md) for flash records.

## Camera state around a flash

You can capture the camera's settings before and after flashing to see what changed. Run `epm2mod camera snapshot` before and after flashing, then compare both snapshots with `epm2mod camera diff` ([camera-shell.md](camera-shell.md#snapshot-the-camera-before-and-after-a-flash)). Any changed setting was reset by the flash or modified by the build.

## Flash procedure sources (checked 2026-11-08)

These sources document how to trigger a firmware flash from the memory card. They agree on the method, but they disagree on what the blinking red LED means. For the E-PM2, a blinking red light means the update is finished (sources A and B). Source D, which reads blinking as still writing, is wrong for the E-PM2.

| # | Source | Camera | What it says |
|---|---|---|---|
| A | lightsnowdev, "New Olympus OM-D and PEN Firmware Leaks!" (12 Nov 2014, Wayback) | **E-PM2**, E-P5, E-M5, others | "If you have an E-PM2 rename it to `E1011300.BIN` … folder called `DCOLYMP` … start the camera while pushing the OK button. The red LED will go on for about 1 minute. If it's flashing on/off … the process is finished." |
| B | lightsnowdev, Firmware Control page (2014, Wayback) | Includes the E-PM2 | Same method. "Wait until the red LED is blinking on/off. This means the process is finished." |
| C | xdel.ru `install-fw.txt` | E-M5 III | "orange front LED will turn on. DO NOT TURN THE CAMERA OFF WHILE THE LED IS ON. Wait until it blinks rapidly. This means the process is finished." |
| D | ep5-fw-reverse `HARDWARE_RUNBOOK.md` (2026-10-24) | E-P5 | `DCOLYMP\E1089999.BIN`, hold OK. Reads blinking as still writing, which **is wrong for the E-PM2**. |
| E | E-PM2 v1.6 block 0 (local) | E-PM2 | Contains `DCOLYMP`, the pattern table `E101????BIN … E100????BIN`, and `[firmup]` strings. |

The full procedure is in [flashing.md](../user/flashing.md). The `9999` suffix makes the updater treat the file as newer than any installed version (PhotoDmiK: "9999 in name of BIN file fools updater to think its newer 9.999 version").
