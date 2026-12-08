#!/usr/bin/env bash
# dpof-pair.sh: the print order (DPOF) of one photo, end to end, on iso-low-4 and on combined-1 in the boot lab, and the
# two cards compared. Research code (experiments/2026-12-08-combined-1/NOTES.md). The screenshot after each key keeps
# the lab going: without them the lab stopped advancing at the playback screen in three runs (cause U).
# Playback, MENU, SETUP, OK, the Playback Menu, Print Order, OK (one picture), OK, UP (x1), OK, OK (date No), OK
# (Set), then MENU and ON/OFF.
set -uo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
pinned=$1 new=$2 card=$3 state=$4
K() { echo "key:$1:300 w:900"; }
steps="$(K MENU) $(K RIGHT) $(K OK) shot:01 $(K DOWN) $(K DOWN) shot:02 $(K RIGHT) shot:03 $(K DOWN) shot:04 $(K DOWN) shot:05 $(K DOWN) shot:06 $(K OK) shot:07 $(K OK) shot:08 $(K UP) shot:09 $(K OK) shot:10 $(K OK) shot:11 $(K OK) shot:12 w:3000 shot:13 $(K MENU) shot:14 key:POWER w:3000"
experiments/2026-12-08-combined-1/scripts/dpof.sh "$pinned" dpof-pinned "$card" "$state" $steps &
experiments/2026-12-08-combined-1/scripts/dpof.sh "$new" dpof-new "$card" "$state" $steps &
wait
for f in $(cd build/emu/dpof-pinned/card && ls); do
  if cmp -s "build/emu/dpof-pinned/card/$f" "build/emu/dpof-new/card/$f"; then echo "equal: $f"; else echo "DIFFERS: $f"; fi
done
ls build/emu/dpof-new/card | sed 's/^/new card: /'
for d in pinned new; do n=0; for s in build/emu/dpof-$d/shots/*.png; do n=$((n+1)); done; echo "$d: $n screenshots"; done
for s in $(cd build/emu/dpof-pinned/shots && ls); do cmp -s build/emu/dpof-pinned/shots/$s build/emu/dpof-new/shots/$s || echo "screen differs: $s"; done
cat build/emu/dpof-new/card/MISC_AUTPRINT.MRK 2>/dev/null | head -30
