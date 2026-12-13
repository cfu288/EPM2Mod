#!/usr/bin/env bash
# tools/release-test/check-run.sh NAME CAMERA OUT RUN: every check of one release test run, right after its files are
# copied. Research code.
#
#   NAME    the build the run ran on (its Disable IBIS variant)
#   CAMERA  the folder of the copied runs: run1/ to run3/, regression/, lss/, shots/ (README.md)
#   OUT     the folder that stage.py wrote: the scripts for NAME (src/) and the emulator's replays (lab/)
#   RUN     1, 2 or 3 (release-N.src), regression (regression-shipped.src), lss (regression-lss.src) or shots
#           (guide-shots.src)
#
# It reads the run's log against its script (`epm2mod script read`), then runs the host checks of that run
# (release_check.py). Run it before the next run is armed: a fault then costs one run, not all of them.
# Exit status: 0 every criterion passed, 1 one failed or did not read, 2 wrong arguments.
set -uo pipefail
usage() { sed -n '2,13p' "$0" >&2; exit 2; }
[ $# = 4 ] || usage
name=$1 camera=$(realpath "$2") out=$(realpath "$3") run=$4
lab=$out/lab
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
case $run in
  [1-3]) src=release-$run; folder=run$run; checks=("$camera" "$lab" --run "$run") ;;
  regression) src=regression-shipped; folder=regression; checks=(--regression "$camera/regression" "$lab/regression") ;;
  lss) src=regression-lss; folder=lss; checks=(--lss "$camera/lss") ;;
  shots) src=guide-shots; folder=shots; checks=(--shots "$camera/shots") ;;
  *) usage ;;
esac
cd "$here/../.." || exit 1
failed=0
echo "== script read, $folder"
uv run epm2mod script read "$camera/$folder/EPM2LOG.BIN" "$out/src/$src.src" --build "$name" --disable-ibis || failed=1
echo "== host checks, $folder"
uv run --with pillow --with numpy --with rawpy python "$here/release_check.py" "${checks[@]}" || failed=1
[ $failed = 0 ] && echo "check-run.sh: $folder passed every check" || echo "check-run.sh: $folder FAILED a check"
exit $failed
