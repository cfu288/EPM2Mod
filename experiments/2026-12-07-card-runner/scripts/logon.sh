#!/usr/bin/env bash
# logon.sh IMAGE.BIN STATE_IN STATE_OUT: Custom Menu J, Debug Log -> On, power off, the state saved. Research code.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
D9="DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN"; D6="DOWN DOWN DOWN DOWN DOWN DOWN"
experiments/2026-12-07-card-runner/scripts/lab.sh "$1" "$2" "$3" logon MENU RIGHT OK DOWN DOWN DOWN RIGHT $D9 RIGHT $D6 \
  RIGHT DOWN OK=debug-log-on MENU MENU MENU w:500 key:POWER w:2500
