#!/usr/bin/env bash
# run.sh NAME: the release test's checks in the emulator for the build NAME's Disable IBIS image. Each check runs only
# when the build has its spec: touch.sh with myset-touch (a touch on the Myset rows of the mode screen), label.sh with
# myset-label (the label over iAUTO after each way in and out of a Myset, and the Myset banks after a load and leave),
# list.sh in its place with myset-list (the list for every cursor place, the mark of the Myset that is on, a touch with
# the cursor elsewhere, the banks).
# Exit status 0 when every check that runs passes.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
name=${1:?usage: tools/release-test/lab/run.sh NAME}
has() { jq -e --arg s "data/specs/$1.json" '.specs | index($s)' "data/builds/$name.json" > /dev/null; }
has myset-touch || { echo "run.sh: $name has no myset-touch: nothing to check"; exit 0; }
img=build/$name-no-stabilizer.BIN
uv run epm2mod build make "$name" --disable-ibis > /dev/null || exit 1
out=$(mktemp -d); trap 'rm -rf "${out:?}"' EXIT
emulator/mkstate "$img" "$out/p.json" p > /dev/null || { echo "run.sh: no settings state for $img"; exit 1; }
status=0
tools/release-test/lab/touch.sh "$img" "$out/p.json" "$out/touch" || status=1
if has myset-list; then tools/release-test/lab/list.sh "$img" "$out/touch" "$out/list" || status=1
elif has myset-label; then tools/release-test/lab/label.sh "$img" "$out/touch" "$out/label" || status=1; fi
exit $status
