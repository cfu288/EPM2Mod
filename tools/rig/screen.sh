#!/bin/sh
# Photograph the Olympus screen with the Pi camera: screen.sh OUT.jpg. The picture lies on its side; turn it by 90 degrees clockwise.
# The shutter time is fixed, because automatic exposure burns out white areas in a dark room. Focused by hand 2026-12-31.
# One program at a time can use the Pi camera: wait up to WAIT seconds (default 20) for its lock.
exec flock -w "${WAIT:-20}" "$HOME/pi-camera.lock" timeout 60 rpicam-still -n --immediate --shutter "${SHUTTER:-66666}" --gain 1 \
  --awbgains 1.9,1.2 --roi 0.395,0.14,0.335,0.72 --width 1000 --height 1612 -o "$1"
