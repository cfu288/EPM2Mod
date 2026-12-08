#!/usr/bin/env bash
# B=BUILD armed.sh [CASE...]: run armed.mjs on build/BUILD-no-stabilizer.BIN (default armed-1) with its lab state and
# the staged card build/BUILD/card, write results/CASE.json (results-BUILD/ for another build), then compare. Research code (NOTES.md of this folder). `unset` and `row`
# also run on build/runner-2-no-stabilizer.BIN (its lab state and card: build/runner-2/card, staged for runner-2).
set -uo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
here=experiments/2026-12-08-armed-start
export OM_EMU_DIR=${OM_EMU_DIR:-$ROOT/emulator/om-emu} OM_EMU_MODEL=E101
B=${B:-armed-1}; res=$here/results; [ $B = armed-1 ] || res=$here/results-$B
work=build/emu/out/$B; mkdir -p $work $res
one() { tools/node.sh node $here/scripts/armed.mjs "build/$1-no-stabilizer.BIN" "build/emu/state/$1-no-stabilizer-log.json" "build/$1/card" "$2" "$work/$1-${2/:/-}" > "$3" 2> "$work/$1-${2/:/-}.err" || echo "$1 $2 failed: $(tail -3 "$work/$1-$2.err")"; }
for c in "${@:-arm unset nofile badstamp menu reset pull useronly currentonly row usb old0 texts:0 texts:7 texts:28 texts:33}"; do
  for c1 in $c; do
    case $c1 in old0) one runner-2 "$c1" "$res/$c1-runner-2.json" & continue ;; esac
    one $B "$c1" "$res/${c1/:/-}.json" &
    case $c1 in unset|row) one runner-2 "$c1" "$res/$c1-runner-2.json" & ;; esac
  done
done
wait
# the reader's verdicts on the Debug Log of the run that the arm started
[ -f $work/$B-arm/EPM2LOG.BIN ] && { uv run python gen/card-runner/script.py --build $B --disable-ibis read $work/$B-arm/EPM2LOG.BIN experiments/2026-12-08-runner-2/scripts/myset40.src > $res/arm-read.txt; echo "read: exit $?" >> $res/arm-read.txt; }
uv run python $here/scripts/compare.py $res | tee $res/compare.txt
