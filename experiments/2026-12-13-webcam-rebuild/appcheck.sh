#!/bin/sh
# Camera run A1: the webcam from the shipped Mac app (the disk image CI makes), with no hands.
#   appcheck.sh DMG [SECONDS]
# Before: the camera has a webcam build, is plugged in (camera off, cable in, camera on) in USB mode MTP.
# It starts the app from the disk image as EPM2Mod.app does (launch.sh, serve on port 8899), starts the webcam through
# the app's own API, reads the OBS stream for SECONDS (default 60), closes the app as Close the installer does, and
# checks the app's log: the camera's settings restored and the session ended. One PASS or FAIL line per check; exit 0
# when all pass. Research code.
set -u
DMG=$1
RUN=${2:-60}
PORT=8899
MNT=$(mktemp -d)
LOG="$HOME/Library/Application Support/EPM2Mod/start.log"
hdiutil attach -nobrowse -readonly -mountpoint "$MNT" "$DMG" >/dev/null || { echo "FAIL mount: $DMG"; exit 1; }
trap 'hdiutil detach "$MNT" >/dev/null 2>&1' EXIT
FAILED=0
check() { if [ "$2" = 0 ]; then echo "PASS $1"; else echo "FAIL $1"; FAILED=1; fi; }

rm -f "$LOG"
"$MNT/EPM2Mod.app/Contents/Resources/launch.sh" serve --no-browser --port "$PORT" &
APP=$!
TOKEN=
for _ in $(seq 300); do
  TOKEN=$(sed -n 's/^EPM2Mod is open in your browser: .*#token=//p' "$LOG" 2>/dev/null | tail -n 1)
  [ -n "$TOKEN" ] && break
  sleep 1
done
[ -n "$TOKEN" ]; check "the app started (A1.1)" $?
api() { curl -s -H "X-EPM2-Token: $TOKEN" -H 'Content-Type: application/json' "$@"; }
state() { api "http://127.0.0.1:$PORT/api/webcam" | sed -n 's/.*"status": *"\([a-z]*\)".*/\1/p'; }

api -X POST -d '{"action": "start", "width": 1280}' "http://127.0.0.1:$PORT/api/webcam" >/dev/null
STATUS=
for _ in $(seq 180); do  # the first start also downloads PyAV
  STATUS=$(state)
  [ "$STATUS" = streaming ] || [ "$STATUS" = error ] && break
  sleep 1
done
SEEN=$(api "http://127.0.0.1:$PORT/api/webcam")
[ "$STATUS" = streaming ]; check "the webcam streams (A1.2): $SEEN" $?

PARTS=$(curl -s --max-time "$RUN" "http://127.0.0.1:8484/stream.mjpg" | grep -ac 'Content-Type: image/jpeg')
[ "${PARTS:-0}" -ge $((RUN * 25)) ]; check "OBS's address served $PARTS pictures in $RUN s, at least 25 a second (A1.3)" $?

api -X POST "http://127.0.0.1:$PORT/api/quit" >/dev/null
for _ in $(seq 60); do kill -0 "$APP" 2>/dev/null || break; sleep 1; done
! kill -0 "$APP" 2>/dev/null; check "the app closed (A1.4)" $?
for line in "Rec View written back" "brightness back" "Debug Log written back" "session ended"; do
  grep -q "webcam: .*$line" "$LOG"; check "the log says: $line (A1.5)" $?
done
grep 'webcam: ' "$LOG" | grep -E 'mode |Rec View|brightness|Debug Log|session' | tail -n 12
exit $FAILED
