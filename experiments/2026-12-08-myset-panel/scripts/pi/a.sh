#!/usr/bin/env bash
# a.sh: block A of the camera sheet, on the Raspberry Pi the camera is plugged into, from the staged folder
# (~/rig/NAME: card/, card.sha256, allow.json). It writes the card's files, unmounts, drops the caches, mounts again
# and compares what the card gives back with card.sha256; up to five times. Exit status 0: the card holds the files.
# It never touches the USB hub's power or drivers.
set -u
cd "$(dirname "$0")"
M=/mnt/cam
mnt() { mountpoint -q $M || sudo mount -o uid=$(id -u),gid=$(id -g) /dev/sda1 $M; }
umnt() { sync; mountpoint -q $M && sudo umount $M; sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null; }
cp allow.json ~/EPM2Mod/data/cam/allow.json || exit 1
for try in 1 2 3 4 5; do
  echo "write, attempt $try"
  if mnt && mkdir -p $M/DCOLYMP && cp card/DCOLYMP/E1019999.BIN $M/DCOLYMP/E1019999.BIN && cp card/EPM2CMD.BIN card/EPM2LOOK.BIN $M/ \
     && rm -f $M/EPM2LOG.BIN $M/EPM2MEM.BIN $M/EPM2S??.BIN $M/EPM2CMD.TXT $M/EPM2CMD.LOG $M/DCIM/100OLYMP/*; then
    umnt
    if mnt && (cd $M && sha256sum -c "$OLDPWD/card.sha256"); then
      ls $M/EPM2S??.BIN $M/EPM2LOG.BIN 2>/dev/null && { echo "old run files are still on the card"; umnt; continue; }
      umnt; echo "block A: the card holds the three files (read back after a remount)"; exit 0
    fi
  fi
  umnt; sleep 3
done
echo "block A FAILED after five attempts"; exit 1
