#!/usr/bin/env bash
# playproof.sh IMAGE.BIN NAME CARD STATE: playback of the photos of the folder CARD (DCIM/100OLYMP/...) in the boot
# lab: every information layout of the last photo and of the one before it, then twenty pages back and forward in
# the overall layout, and the decoded log. Research code (run with bash). STATE is a name in build/emu/state/ with
# every row of Custom Menu D, ▶/Info Settings, ▶ Info set to On and Debug Log On.
# Result: build/emu/NAME/shots/*.png, build/emu/NAME/card/EPM2LOG.BIN, log.json, run.txt (the counts and the end).
# COUNT values: site = the viewer's ISO state choice 0x7ED0C5A4 runs; low = PLAYISO writes a record.
# overall_iso = GCPnl_Play_Overall::UpdateISOMode 0x7ED5EC16 runs; recview_iso = Rec_View_Viewer::Iso 0x7ED9DF71 runs.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
img=$1 name=$2 card=$3 state=$4
out=$ROOT/build/emu/$name; rm -rf "${out:?}"; mkdir -p "$out/card"
I="key:INFO:300 w:3000"; steps=(w:500 key:PLAY w:3000)
for p in a b; do                                    # a: the last photo; b: the one before it
  steps+=(shot:${p}0-simplified)
  for l in 1-overall 2-histogram 3-highlight-shadow 4-light-box 5-image-only; do steps+=($I shot:$p$l); done
  steps+=($I key:LEFT:300 w:5000)
done
steps+=($I counts)                                  # the overall layout; then 20 x (forward, back)
for i in $(seq 20); do steps+=(key:RIGHT:300 w:4000 key:LEFT:300 w:4000); done
steps+=(counts shot:c-after-paging key:RIGHT:300 w:4000 shot:d-forward key:MENU:300 w:2000 key:MENU:300 w:1500 key:POWER w:2500)
E101_STATE=$ROOT/build/emu/state/$state.json E101_CARD=$card E101_RTC=2026-12-07T12:00:00 STANDIN=1 HIST=1 \
  SHOTS=$out/shots CARDOUT=$out/card COUNT=7ed0c5a4:site,7e9b9c12:low,7ed5ec16:overall_iso,7ed9df71:recview_iso emulator/emu-run "$img" \
  "$ROOT/experiments/2026-12-04-iso-low/scripts/rawedit.mjs" "${steps[@]}" | grep -E '^counts|"end"' | cut -c1-400 | tee "$out/run.txt"
uv run epm2mod log "$out/card/EPM2LOG.BIN" --json > "$out/log.json"
uv run epm2mod log "$out/card/EPM2LOG.BIN" | grep -c . | sed 's/^/log lines: /'
