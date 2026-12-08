#!/bin/sh
# The sheet's camera steps in the emulator on snap-focus with the staged card; one PNG per checked screen.
#   experiments/2026-12-07-scene1-films/scripts/emu_sheet.sh CARD OUTDIR   (from the checkout; OM_EMU_DIR if no submodule)
# One emulator run per menu visit, each from the live view.
# The emulator sometimes takes one DOWN twice, so the row moves are checked on the screenshots, not counted.
# The menu opens on the tab it was left on, so each menu visit first goes UP to the top tab (the column stops there).
set -eu
CARD=$1 OUT=$2
mkdir -p "$OUT"
emulator/mkstate data/builds/snap-focus.json "$OUT/p.json" p >/dev/null
export E101_STATE="$OUT/p.json" E101_CARD="$CARD" E101_RTC=2026-12-07T12:00:00   # start each run from the last one's settings
d() { n=$1 k=$2; while [ "$n" -gt 0 ]; do printf 'key:%s w:400 ' "$k"; n=$((n-1)); done; }
menu() { printf 'key:MENU w:600 key:RIGHT w:600 key:OK w:800 %s' "$(d 6 UP)"; d "$1" DOWN; }   # tab N, 0 = Shooting Menu 1
run() { emulator/emu-run data/builds/snap-focus.json play.mjs "$OUT" w:500 "$@" | tail -1; }
run $(menu 5) shot:01-setup-tab key:RIGHT w:600 $(d 5 DOWN) key:RIGHT w:800 shot:02-firmware
run $(menu 3) shot:03-custom-tab key:RIGHT w:600 $(d 9 DOWN) shot:04-j-row key:RIGHT w:600 $(d 6 DOWN) key:UP w:400 shot:05-load-looks \
  key:RIGHT w:600 key:DOWN w:400 shot:06-load key:OK w:3000 shot:07-loaded
run $(menu 3) key:RIGHT w:600 $(d 6 DOWN) shot:08-g-row key:RIGHT w:600 $(d 5 DOWN) shot:09-kwc-row key:RIGHT w:600 \
  key:UP w:400 shot:10-kwc-off key:OK w:600 shot:11-kwc-set
run key:OK w:800 shot:12-lc-wb key:UP w:500 shot:13-lc-picture-mode key:DOWN w:500 $(d 3 DOWN) shot:14-lc-quality \
  key:LEFT w:500 shot:15-lc-lf key:OK w:800 shot:16-live
run $(menu 1) shot:17-shooting-2 key:RIGHT w:600 key:DOWN w:400 key:DOWN w:400 shot:18-bracketing-row key:RIGHT w:600 shot:19-bracketing \
  $(d 4 DOWN) shot:20-art-bkt-row key:RIGHT w:600 key:DOWN w:400 shot:21-art-bkt-on key:RIGHT w:800 \
  shot:22-art-bkt-list
# When playback opens an ORF, the emulator faults at 0x7E557770 (an image-engine write): use the raw-edit tool's PLAIN.
SHOTS="$OUT" PLAIN=99400000,99500000,9a000000 emulator/emu-run data/builds/snap-focus.json \
  "$PWD/experiments/2026-11-20-raw-edit-art-bkt/scripts/rawedit.mjs" w:500 key:PLAY w:1500 shot:23-playback key:OK w:800 \
  shot:24-raw-menu key:OK w:800 shot:25-raw-data-edit $(d 3 DOWN) shot:26-art-bkt-row | tail -1
