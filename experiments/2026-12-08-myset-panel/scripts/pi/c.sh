#!/usr/bin/env bash
# c.sh: block C of the camera sheet, on the Raspberry Pi, from the staged folder (~/rig/NAME: expect.sizes, after.txt).
# It waits for the camera's disk, copies EPM2LOG.BIN, each dump of expect.sizes ("NAME BYTES" a line) and the pictures
# of DCIM/100OLYMP to out/, and after each pass unmounts, drops the caches, mounts again and compares every copy with
# the card (cmp) and each dump's size with expect.sizes. A file that fails is copied again, up to five passes. Then
# it runs after.txt. Exit status 0: every file is in out/, whole. It never touches the USB hub's power or drivers.
set -u
cd "$(dirname "$0")"
M=/mnt/cam; mkdir -p out
mnt() { mountpoint -q $M || sudo mount -o uid=$(id -u),gid=$(id -g) /dev/sda1 $M; }
umnt() { sync; mountpoint -q $M && sudo umount $M; sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null; }
until lsblk -o VENDOR,MODEL | grep -q OLYMPUS; do sleep 1; done; sleep 2
ok=1
for pass in 1 2 3 4 5; do
  ok=0
  if mnt; then
    ok=1
    [ -f $M/EPM2LOG.BIN ] || { echo "no EPM2LOG.BIN on the card"; ok=0; }
    for f in $M/EPM2LOG.BIN $M/EPM2S??.BIN $M/DCIM/100OLYMP/*; do
      [ -f "$f" ] || continue
      b=out/$(basename "$f")
      cmp -s "$f" "$b" 2>/dev/null || { cp "$f" "$b" 2>/dev/null || { echo "copy failed: $f"; ok=0; }; }
    done
    umnt
    if mnt; then
      for f in $M/EPM2LOG.BIN $M/EPM2S??.BIN $M/DCIM/100OLYMP/*; do
        [ -f "$f" ] || continue
        cmp -s "$f" "out/$(basename "$f")" || { echo "pass $pass: $(basename "$f") differs from the card"; rm -f "out/$(basename "$f")"; ok=0; }
      done
    else ok=0; fi
    while read -r name size; do
      got=$(stat -c %s "out/$name" 2>/dev/null || echo missing)
      [ "$got" = "$size" ] || { echo "pass $pass: $name is $got bytes, expected $size"; ok=0; }
    done < expect.sizes
  fi
  [ $ok = 1 ] && break
  umnt; sleep 3
done
umnt
ls -l out | sed 1d
(cd out && sha256sum EPM2LOG.BIN EPM2S??.BIN > copied.sha256 2>/dev/null)
[ $ok = 1 ] && echo "block C: every file copied and compared" || echo "block C: NOT every file is whole (see the lines above); a missing dump can be a failed write on the camera: the log says"
cd ~/EPM2Mod && .venv-pi/bin/epm2mod cam run "$OLDPWD/after.txt" --out "$OLDPWD/out/after.log"; echo "after.txt exit $?"
[ $ok = 1 ]
