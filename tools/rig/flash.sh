#!/bin/sh
# Install a build with nobody at the camera: flash.sh NAME LABEL SHA256 IMAGE RUN. job.py starts it on the Raspberry Pi.
# RUN is the run file without its ending: the backup, the photos and the log go beside it. Exit status 0 = installed and proven, 3 = nothing was written.
#
# ON/OFF is pressed only when three photos in a row show OK, when a person who sees it makes ~/runs/ok-seen, or 10 minutes after the
# write. An interrupted write can leave a camera that does not start, so never shorten this.
set -u
NAME=$1 LABEL=$2 SHA=$3 IMAGE=$4 RUN=$5
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$HERE/../.." && pwd); cd "$ROOT" || exit 1
P=$HOME/epm2-venv/bin/python; L=$RUN.flash; BEFORE=$RUN.before.json; SEEN=$HOME/runs/ok-seen
step() { printf '{"t": %s, "e": "step", "name": "%s"}\n' "$(date +%s)" "$1" >> "$RUN.jsonl"; }
refuse() { echo "NOT WRITTEN: $1"; exit 3; }

echo "$SHA  $IMAGE" | sha256sum -c || refuse "another image"
step "Saving the camera's settings"
"$P" "$HERE/quiet.py" || refuse "the camera does not show its USB screen"
"$P" - "$ROOT" "$BEFORE" <<'Q' || refuse "no backup of the settings"
import json, sys
from pathlib import Path
from epm2mod.camera import Camera
from epm2mod.paths import RepoPaths
with Camera.connect(RepoPaths(Path(sys.argv[1])), wait=60) as c:
    print(c.firmware(), c.health()); saved = json.dumps(c.snapshot())
Path(sys.argv[2]).write_text(saved)
Q
"$P" "$HERE/packs.py" stored "$RUN.packs.json" || refuse "the film simulations cannot be read"

step "Writing the firmware. Do not touch the camera"
: > "$L"
"$P" -u -m epm2mod --project "$ROOT" camera flash "$NAME" --image-on-stdin "$LABEL" < "$IMAGE" >> "$L" 2>&1 &
F=$!
until grep -q "written; the camera left USB" "$L"; do
  kill -0 $F 2>/dev/null || { wait $F; cat "$L"; refuse "see the lines above"; }
  sleep 2
done
echo "WRITTEN $(date)"
step "Waiting for OK on the camera's screen"
mkdir -p "$RUN.photos"; rm -f "$SEEN"; T0=$(date +%s); OK=0; I=0
while [ $(($(date +%s) - T0)) -lt 600 ] && [ $OK -lt 3 ] && [ ! -e "$SEEN" ]; do
  PHOTO=$RUN.photos/$I.jpg; I=$((I + 1))
  if sh "$HERE/screen.sh" "$PHOTO" >/dev/null 2>&1 && "$P" "$HERE/ok_screen.py" "$PHOTO"; then OK=$((OK + 1)); else OK=0; fi
  sleep 3
done
echo "OK in $OK photos in a row, $(($(date +%s) - T0)) s after the write"
step "Pressing ON/OFF twice, and waiting for the camera"
rig press; sleep 12; rig press
wait $F; X=$?
cat "$L"
[ $X = 0 ] || { echo "INSTALLED, NOT PROVEN: epm2mod ended with exit status $X"; exit 1; }

step "Putting the settings back"
"$P" - "$ROOT" "$BEFORE" <<'Q' || { echo "the settings are not all back: $BEFORE has them"; X=1; }
import json, sys
from pathlib import Path
from epm2mod.camera import Camera
from epm2mod.paths import RepoPaths
with Camera.connect(RepoPaths(Path(sys.argv[1])), wait=60) as c:
    print(c.firmware(), c.health())
    r = c.restore(json.loads(Path(sys.argv[2]).read_text()), c.states); print("settings not back:", list(r.left))
sys.exit(bool(r.left))
Q
"$P" "$HERE/packs.py" stored "$RUN.packs.json" || { echo "the film simulations changed"; X=1; }
exit $X
