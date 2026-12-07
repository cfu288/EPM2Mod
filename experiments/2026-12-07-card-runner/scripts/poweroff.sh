#!/usr/bin/env bash
# poweroff.sh IMAGE.BIN STATE: (1) a run of a file with `wait 20`, ON/OFF 4 s into it; (2) the next start, menus, power
# off. (3) a start with the row's value On (0) at the first GUI state (poked 15 ms after the reset: the firmware
# restores setting 448 from the store before that, and a 0 saved at power-off came back as 1 in the lab): it must not run. Research code. Result: build/emu/po/card,
# build/emu/stale/card.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
img=$1 st=$2 L=experiments/2026-12-07-card-runner/scripts/lab.sh
D9="DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN"; D6="DOWN DOWN DOWN DOWN DOWN DOWN"
c=build/emu/po/card; rm -rf build/emu/po; mkdir -p $c; printf 'sdk api l01\nwait 20\nsdk api l06\n' > $c/EPM2CMD.TXT
TRACE=${TRACE:-} CARD=$c CARDOUT=$c $L "$img" "$st" po-1 po-1 MENU RIGHT OK DOWN DOWN DOWN RIGHT $D9 RIGHT $D6 DOWN RIGHT DOWN OK \
  MENU MENU MENU MENU=live-view w:4000 shot:in-run key:POWER w:2500 | tail -2
CARD=$c CARDOUT=$c $L "$img" po-1 - po-2 w:3000 shot:next-start MENU=menu MENU MENU MENU=live-view w:12000 MENU MENU w:3000 key:POWER w:2500 | tail -2
c=build/emu/stale/card; rm -rf build/emu/stale; mkdir -p $c; cp build/emu/cards/test1/EPM2CMD.TXT $c/
BOOTMS=15 CARD=$c CARDOUT=$c $L "$img" "$st" - stale setv:448:d7a1:0 tags:d7a1 w:3000 tags:d7a1 MENU MENU MENU MENU w:15000 \
  MENU MENU w:3000 key:POWER w:2500 | grep "tags\|done"
