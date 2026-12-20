#!/bin/sh
# `EPM2Mod menubar off` while the installer page's server runs (fake-launch.sh with no --background, holding port
# 8484): the answer names that server, it gets no quit call, and the command fails because the port is held.
#   off-page.sh EPM2MOD DIR    EPM2MOD: the app's program; DIR: a new folder for the records
set -eu
app=$1 d=$2
mkdir -p "$d"
export EPM2MOD_SUPPORT="$d" EPM2MOD_RECORD="$d"
sh "$(dirname "$0")/fake-launch.sh" &
trap 'pkill -f fake-server.py || true' EXIT
for _ in $(seq 50); do grep -q token= "$d/start.log" 2>/dev/null && break; sleep 0.2; done
grep -qx "stream port: bound" "$d/calls"
if answer=$("$app" menubar off); then
  echo "$answer"
  echo "FAIL: menubar off said done while the page's server held port 8484"
  exit 1
fi
echo "$answer"
echo "$answer" | grep -q "the installer page's server (pid $(cat "$d/server.pid")) still runs"
echo "$answer" | grep -qx "failed: port 8484 is still in use"
if grep -q "POST quit" "$d/calls"; then
  echo "FAIL: menubar off asked the page's server to quit"
  exit 1
fi
echo "pass: menubar off names the installer page's server and does not say done"
