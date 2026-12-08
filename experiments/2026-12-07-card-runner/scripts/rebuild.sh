#!/usr/bin/env bash
# rebuild.sh WORKDIR [--disable-ibis]: regenerate the specs, the ledger rows and make the build. Research code.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
for f in candidates.tsv pointer-waivers.tsv superseded.tsv; do git show origin/main:tools/space-ledger/$f > tools/space-ledger/$f; done
uv run python gen/card-runner/mkspec.py "$1" | grep -v "^wrote"
uv run python experiments/2026-12-07-card-runner/scripts/ledger_rows.py > /dev/null
shift
uv run epm2mod make card-runner "$@" > build/emu/make.out 2>&1 || { grep -v "^PASS" build/emu/make.out | tail -5; exit 1; }
grep "sha256" build/emu/make.out | tail -1
