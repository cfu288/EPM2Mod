#!/bin/sh
# One menu bar app, so one menu bar icon: start EPM2Mod Webcam twice in the same instant, as `EPM2Mod menubar on`
# does (the login item and `open`), and expect exactly one to run 3 s later.
#   one-instance.sh "/path/to/EPM2Mod Webcam.app"   exit 0: one runs; 1: none or two
set -eu
app="${1:?usage: one-instance.sh APP}/Contents/MacOS/EPM2Mod Webcam"
d=$(mktemp -d)
trap 'kill $a $b 2>/dev/null || true; rm -rf "${d:?}"' EXIT
export EPM2MOD_SUPPORT="$d" EPM2MOD_RECORD="$d" EPM2MOD_LAUNCH="$(cd "$(dirname "$0")" && pwd)/fake-launch.sh"
"$app" & a=$!
"$app" & b=$!
sleep 3
n=0
for p in $a $b; do kill -0 "$p" 2>/dev/null && n=$((n + 1)); done
echo "menu bar apps running: $n"
[ "$n" -eq 1 ]
