"""Leave the camera on its USB screen: in live view it keeps focusing. Run it on the computer that the camera is plugged into."""

from pathlib import Path

from epm2mod.camera import Camera
from epm2mod.paths import RepoPaths

with Camera.connect(RepoPaths(Path(__file__).resolve().parents[2]), wait=30) as camera:
    # the GUI states of the USB screens
    if not 0x6004 <= camera.gui() < 0x6100:
        camera.restart()
    print("gui", hex(camera.gui()))
