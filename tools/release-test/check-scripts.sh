#!/usr/bin/env bash
# check-scripts.sh: the emulator check of each camera script here (the release scripts and regression-shipped.src) on
# the build that its `build` line names, with the Disable IBIS variant and the release look pack (the films of
# release-test NOTES section 1, made by epm2mod films set), from the three starts that `epm2mod script check` runs.
# With I/N (CI: one job for each part), only every Nth script from the Ith, in file name order.
# Exit status 0 when every script passes, 2 on wrong arguments.
set -uo pipefail
case ${1:-} in
  "") part=1 parts=1 ;;
  [1-9]*/[1-9]*) part=${1%/*} parts=${1#*/}; [ "$part" -le "$parts" ] || { echo "check-scripts.sh: no part $1" >&2; exit 2; } ;;
  *) echo "usage: tools/release-test/check-scripts.sh [I/N]" >&2; exit 2 ;;
esac
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
out=$(mktemp -d); trap 'rm -rf "${out:?}"' EXIT
uv run epm2mod films set -o "$out/EPM2LOOK.BIN" --film ART1=portra-400 --film ART2=velvia --film ART4=gold-200 \
  --film ART5=superia-400 --film ART6=nostalgic-neg --film ART7=classic-neg --film ART8=bleach-bypass \
  > "$out/films.log" 2>&1 || { cat "$out/films.log"; exit 1; }
status=0 i=0
for src in tools/release-test/*.src; do
  i=$((i + 1))
  [ $(((i - 1) % parts + 1)) = "$part" ] || continue
  build=$(awk '$1 == "build" {print $2; exit}' "$src")
  if uv run epm2mod script check "$src" --build "$build" --disable-ibis --looks "$out/EPM2LOOK.BIN" > "$out/log" 2>&1; then
    echo "PASS $src on $build"
  else
    status=1; echo "FAIL $src on $build"; cat "$out/log"
  fi
done
exit $status
