"""Exit with 0 when USB Mode is MTP. With any other mode, a camera that restarts can stop at a menu that only a key on it leaves.

``--set`` writes MTP and saves it. ``epm2mod camera usb-mode mtp`` does not save, so a restart brings the old mode back.
Run it on the computer that the camera is plugged into.
"""

import sys
from pathlib import Path

from epm2mod import camrestore
from epm2mod.camera import Camera
from epm2mod.paths import RepoPaths

with Camera.connect(RepoPaths(Path(__file__).resolve().parents[2]), wait=30) as camera:
    if sys.argv[1:] == ["--set"]:
        camera.usb_mode("mtp")
        camrestore.save(camera.link)
    name, value = camera.usb_mode()
    print(f"USB Mode {name} ({value})")
    sys.exit(name != "mtp")
