#!/usr/bin/env bash
# round2.sh IMAGE.BIN CARDS WORKDIR: experiments/2026-12-07-card-runner/scripts/round2.sh with its results in this
# experiment (results/r2-*): the runner's lab cards on the combined image. Research code.
# CARDS holds one folder per card (EPM2CMD.TXT); WORKDIR holds runner.elf of gen/card-runner/mkspec.py for the image.
# Result: results/r2-NAME-EPM2CMD.LOG and results/r2-NAME-reader.txt per card.
set -uo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
img=$1 cards=$2 work=$3 H=experiments/2026-12-07-card-runner
R=$H/scripts/run.sh RES=experiments/2026-12-08-combined-1/results; mkdir -p $RES
D9="DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN"; D6="DOWN DOWN DOWN DOWN DOWN DOWN"
NAV="MENU RIGHT OK DOWN DOWN DOWN RIGHT $D9 RIGHT $D6 DOWN RIGHT DOWN OK MENU MENU MENU MENU"
BIN=$(dirname "$(find build/toolchain/ -name mn10300-elf-objdump | head -1)")
dis=$("$BIN/mn10300-elf-objdump" -d "$work/runner.elf")
sym() { "$BIN/mn10300-elf-nm" "$work/runner.elf" | awk -v n="$1" '$3==n{print $1}'; }
# the instruction after isMediaWriting's call in CARDWAIT, and after fread's call in RUNNER (each call is 7 bytes)
after() { printf '%x' $((0x$(echo "$dis" | grep -E "^ *[0-9a-f]+:.*call.*$1" | sed -n "${2}p" | awk -F: '{print $1}' | tr -d ' ') + 7)); }
cw=$(after 7ecd360a 1) rd=$(after 7e5c536f 1)
echo "CARDWAIT after isMediaWriting: $cw; after fread: $rd"
one() {  # NAME STATE [ENV=VALUE...] -- [TOKENS...]
  local n=$1 st=$2; shift 2; local env=()
  while [ $# -gt 0 ] && [ "$1" != -- ]; do env+=("$1"); shift; done; shift
  local c=$cards/${n%%+*}
  env "${env[@]}" COLS=100000 timeout 1800 $R "$img" "$st" "r2-$n" "$c" "$@" > "build/emu/r2-$n.out" 2>&1
  local d=build/emu/r2-$n/card; cp "$c/EPM2CMD.TXT" "$d/" 2>/dev/null
  cp "$d/EPM2CMD.LOG" "$RES/r2-$n-EPM2CMD.LOG" 2>/dev/null
  uv run python $H/scripts/read_run.py "$d" $([ "${n%%+*}" = test2 ] && echo --test1) > "$RES/r2-$n-reader.txt" 2>&1
  echo "$n: $(tail -1 "$RES/r2-$n-reader.txt")"
}
jobs4() { while [ "$(jobs -r | wc -l)" -ge 4 ]; do sleep 5; done; }
for n in test2 mixok long many toobig empty comments none full refpress nul nulcomment nul2 nul3 playzoom picfile mix navkeys armself artbkt; do
  jobs4; one $n cr-p-log -- & done
jobs4; one test2+logoff cr-p -- &
jobs4; one mixok+twice cr-p-log -- w:2000 $NAV w:12000 &
jobs4; one cardbusy cr-p-log "SETD0=$cw:1" -- w:150000 &
jobs4; one readerr cr-p-log "SETD0=$rd:4294967295" -- &
jobs4; one picfile+trace cr-p-log "TRACE=$(sym CARDWAIT):CARDWAIT,$(sym R_RUN):R_RUN,$cw:isMediaWriting" -- &
wait
grep -oE "(CARDWAIT|R_RUN|isMediaWriting)\(d0 0x[0-9a-f]+" build/emu/r2-picfile+trace.out | sed 's/(d0/ d0/' > $RES/r2-picfile-trace.txt
