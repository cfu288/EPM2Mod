# On the Pi: install a build without anybody at the camera: flash.sh BUILD LABEL SHA256 IMAGE TOOLS. Log: ~/sharp/flash-BUILD.log, last line ALL-END
BUILD=$1; LABEL=$2; SHA=$3; IMAGE=$4; TOOLS=$5; N=$BUILD; : "${5:?BUILD LABEL SHA256 IMAGE TOOLS}"
R=$TOOLS; cd $R/cli; export PYTHONPATH=$PWD/src; P=~/epm2-venv/bin/python; L=~/sharp/flash-$N.log; B=~/sharp/before-$N.json
echo "$SHA  $IMAGE" | sha256sum -c > $L 2>&1 || { echo NOT-WRITTEN wrong image >> $L; echo ALL-END >> $L; exit 1; }
[ -e $B ] || $P - >> $L 2>&1 <<Q || { echo NOT-WRITTEN no backup >> $L; echo ALL-END >> $L; exit 1; }
import json
from pathlib import Path
from epm2mod.camera import Camera
from epm2mod.paths import RepoPaths
with Camera.connect(RepoPaths(Path("$R")), wait=60) as c:
    print(c.firmware(), c.health()); saved = json.dumps(c.snapshot())
Path("$B").write_text(saved)
Q
$P ~/sharp/packs.py stored ~/sharp/packs-$N.json >> $L 2>&1
$P -u -c "import sys; from epm2mod.cli import main; sys.exit(main([\"--project\",\"..\",\"camera\",\"flash\",\"$BUILD\",\"--image-on-stdin\",\"$LABEL\"]))" < $IMAGE >> $L 2>&1 &
F=$!
until grep -q "written; the camera left USB" $L; do kill -0 $F 2>/dev/null || { wait $F; echo "NOT-WRITTEN $?" >> $L; echo ALL-END >> $L; exit 1; }; sleep 2; done
echo "WRITTEN $(date +%T)" >> $L
mkdir -p ~/sharp/$N-screen; rm -f ~/sharp/ok-seen; T0=$(date +%s); OK=0; I=0
# press when three photos in a row show OK, or when someone who sees it makes ok-seen; without either, after 10 minutes
while [ $(( $(date +%s) - T0 )) -lt 600 ] && [ $OK -lt 3 ] && [ ! -e ~/sharp/ok-seen ]; do
  PHOTO=~/sharp/$N-screen/$I.jpg; I=$((I + 1)); rm -f $PHOTO
  if sh ~/rig/screen.sh $PHOTO >/dev/null 2>&1 && $P ~/rig/ok_screen.py $PHOTO >/dev/null 2>&1; then OK=$((OK + 1)); else OK=0; fi; sleep 3
done; echo "OK-SEEN $OK photos after $(( $(date +%s) - T0 )) s" >> $L
rig press >> $L 2>&1; sleep 12; rig press >> $L 2>&1; echo "PRESSED $(date +%T)" >> $L
wait $F; X=$?; echo "EXIT $X $(date +%T)" >> $L
[ $X = 0 ] && $P - >> $L 2>&1 <<Q
import json
from pathlib import Path
from epm2mod.camera import Camera
from epm2mod.paths import RepoPaths
with Camera.connect(RepoPaths(Path("$R")), wait=60) as c:
    print(c.firmware(), c.health())
    r = c.restore(json.loads(Path("$B").read_text()), c.states); print("settings not back:", list(r.left))
Q
$P ~/sharp/packs.py stored ~/sharp/packs-$N.json >> $L 2>&1
echo ALL-END >> $L
