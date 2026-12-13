#!/usr/bin/env bash
# check-scripts.sh: the emulator check of each camera script here (the release scripts and regression-shipped.src) on
# the pinned build (or the build that a script's `build` line names), with the Disable IBIS variant and the release look pack (the films of
# release-test NOTES section 1, made by epm2mod films set), from the three starts that `epm2mod script check` runs.
# Exit status 0 when every script passes.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
out=$(mktemp -d); trap 'rm -rf "${out:?}"' EXIT
uv run epm2mod films set -o "$out/EPM2LOOK.BIN" --film ART1=portra-400 --film ART2=velvia --film ART4=gold-200 \
  --film ART5=superia-400 --film ART6=nostalgic-neg --film ART7=classic-neg --film ART8=bleach-bypass \
  > "$out/films.log" 2>&1 || { cat "$out/films.log"; exit 1; }
status=0
for src in tools/release-test/*.src; do
  build=$(awk '$1 == "build" {print $2; exit}' "$src")
  build=${build:-$(uv run epm2mod build list --json | jq -r .pinned)}
  if uv run epm2mod script check "$src" --build "$build" --disable-ibis --looks "$out/EPM2LOOK.BIN" > "$out/log" 2>&1; then
    echo "PASS $src on $build"
  else
    status=1; echo "FAIL $src on $build"; cat "$out/log"
  fi
done
exit $status
