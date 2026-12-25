# Full boot of the E-PM2 firmware

Our `om-emu` fork (`emulator/om-emu`, branch `e101` at [github.com/cfu288/om-emu](https://github.com/cfu288/om-emu)) boots full E-PM2 v1.6 firmware (stock or patched) from reset on both cores. The real kernel and tasks and GUI and menu code execute. For internals and stand-in evidence, see [emulator/om-emu/docs/e101-boot-spec.md](../om-emu/docs/e101-boot-spec.md).

This folder holds repository-specific checks and wrapper scripts.

## Setup

```sh
uv run epm2mod repo init
```

Node must match `.nvmrc` (override with `OM_EMU_NODE`). `IMAGE` accepts `stock` or `data/builds/NAME.json` or a `.BIN` path.

## Start-up checks

```sh
emulator/boot-test data/builds/NAME.json
emulator/update-path-test data/builds/NAME.json
```

Exit statuses for both checks:

- `0`: Pass
- `1`: Fail (prints reason and differing lines)
- `2`: Invalid arguments
- `3`: Missing emulator setup or firmware image

Use `--out DIR` to save raw reports and `--ref IMAGE` to change the baseline (default `stock`).

**`boot-test`** boots the image and stock for 2,000 ms of simulated time and compares reports line by line (`boot-test --rule`, implemented in `emulator/bootcheck.py`). Never widen the rule when a patch changes start-up intentionally (inspect diffs manually or declare `boot_differs`).

| Result | Meaning | Exit status |
|---|---|---|
| `PASS` | Every line matches under the rule | 0 |
| `FAIL` | Boot did not finish or lines differ or fault occurred | 1 |
| `TIMES MOVED` | Same lines and order but at least one timestamp shifted by > 0.2 ms (a long delay can also change a hit count and cause `FAIL`) | 1 |

**`update-path-test`** boots with **OK** held and `DCOLYMP/E1019999.BIN` on the card. It passes when the image locates the update file like stock without loading segment 2.

## Tools

Run any tool with `emulator/emu-run IMAGE TOOL ARGS...`:

| Tool | Purpose |
|---|---|
| `stage2-boot.mjs [LABMS]` | Boot report (`boot.mjs report`); exit 0 when both kernels and Usr0–Usr4 finish with no fault |
| `update-boot.mjs [LABMS]` | Boot with **OK** held (`boot.mjs update`); `WATCH=hex:name,...` adds PC watches |
| `play.mjs OUTDIR STEP...` | Drive keys and capture PNG screenshots (`boot.mjs play`) |
| `shot.mjs LABMS OUT.png` | Capture one screenshot after `LABMS` |
| `crawl.mjs OUTDIR NAME STEP...` | Menu crawler (`boot.mjs crawl`): one PNG per cursor position without pressing **OK** |
| `../mkstate IMAGE OUT.json [MODE]` | Build a saved settings state (English, Custom Menu and Accessory Port Menu enabled, mode `iauto`/`p`/`art`/`scn`/`movie`) |
| `shotdiff.sh A B OUTDIR STEP...` | Run identical steps on two images and list differing PNGs (exit 0 if identical) |
| `crawl-all.sh CONFIG IMAGE...` | Run all crawl units for `CONFIG` (cached; set `NO_CACHE=1` to force, `SHARD=i/n` to shard) |
| `crawldiff.py`, `crawlcmp.py` | Compare two crawls by filename (`crawldiff.py`) or pixel content (`crawlcmp.py`) |
| `../menucheck.py`, `../../tools/menu-check.sh` | CI menu comparison against base build using `menu_differs` (`menucheck.py --rule`) |
| `lang-all.sh`, `sheets.py`, `sheet.py` | Render Picture Mode and ART lists across all 34 languages |
| `logplay.mjs OUTDIR STEP...` | `play.mjs` variant reporting Debug Log ring headers and card files |
| `lab-serve.mjs` | The lab as a server for a program that picks its next key from what the camera shows (`cli/tests/featurelab.py` drives it) |
| `touch-probe.mjs` | A start with a touch on the mode screen (`cli/tests/integration/test_myset_lab.py`) |
| `console_run.mjs`, `console-lines.txt` | Types the 1,546 console commands of the firmware (`cli/tests/integration/test_console.py`) |
| `canexec.mjs` | Inspect why a menu row is grayed out |

Step syntax (the first step runs after 1,500 ms, `BOOTMS`):
- `w:MS` / `key:NAME[:MS]` / `shot:NAME` / `pin:HEX:LEVEL` / `adc:CH:VALUE` / `port:HEX` / `tilt:X:Y:Z` / `tilt:off`

Keys:
- `MENU` / `INFO` / `OK` / `PLAY` / `ERASE` / `MAGNIFY` / `UP` / `DOWN` / `LEFT` / `RIGHT` / `CUSTOM1` / `CUSTOM2` / `POWER` / `S1` / `S2`

| Variable | Meaning |
|---|---|
| `E101_STATE=file` | Settings state file loaded at start and saved at end of `play.mjs` |
| `E101_CARD=folder` | Host folder mounted as a 64 MiB FAT16 SD card (8.3 names) |
| `E101_RTC=2026-11-14T12:00:00` | Sets camera clock (without it, clock is unset and Time Lapse Settings is grayed out) |
| `E101_FAST=1`, `E101_TAKEFAKE`, `E101_APIFAKE`, `E101_CAM`, `E101_IMG`, `E101_TILT` | Toggle individual hardware stand-ins (spec section 5) |
| `GUILOG=1\|2`, `FLASHLOG`, `CARDLOG=N` | Extra diagnostic logging in `play.mjs` |
| `EMU_OUT`, `EMU_STATE` | Output and state directories for shell wrappers (default `build/emu/out`, `build/emu/state`) |

Example capturing the Peaking menu screenshot:

```sh
emulator/mkstate data/builds/peaking-colours.json build/emu/state/peaking-colours-p.json p
cp build/emu/state/peaking-colours-p.json /tmp/scratch/s.json
E101_STATE=/tmp/scratch/s.json emulator/emu-run data/builds/peaking-colours.json play.mjs /tmp/scratch/shots \
  w:500 key:MENU key:RIGHT key:OK key:DOWN key:DOWN key:DOWN key:RIGHT key:RIGHT \
  key:DOWN key:DOWN key:DOWN key:DOWN key:DOWN key:DOWN key:DOWN key:RIGHT shot:peaking-list
```

Commit emulator screenshots only under `docs/images/ui/` when shown in a guide. New scripts should import `emulator/om-emu/emu/src/boot/` directly (`../e101/` keeps legacy exports for experiment scripts).

## What to trust

Trust full-boot emulation for start-up and the update path (up to body-controller handoff) and INFO screens and menus and settings and FAT card operations. Do not trust it for live view or image quality or exposure or AF or capture or movies or mechanical timing. A pass is evidence rather than proof (open gaps in spec section 8).
