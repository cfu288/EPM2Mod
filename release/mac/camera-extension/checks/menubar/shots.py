"""Capture the menu bar app's menu and its small window in each state (Apple's Python 3.9, standard library only).

    python3 shots.py "/path/to/EPM2Mod Webcam.app/Contents/MacOS/EPM2Mod Webcam" DIR

Each state is what the server would answer (``--menu-shot`` in menubar/main.swift), so the words come from the app. A
live state needs fake-stream.py on port 8484 for its picture.
"""

import json
import os
import subprocess
import sys

LEFT = "P1010235.JPG and any later photos were not copied. They are still on the camera's card"


def run(status, **fields):
    """A state with a tethering run."""
    return {"server": {"status": "idle", "tether": {"status": status, **fields}}}


def webcam(status, **fields):
    """A state of the webcam."""
    return {"server": {"status": status, "user": "webcam" if status == "streaming" else "", **fields}}


STATES = {
    "idle-no-camera": {"usb": False},
    "idle": {},
    "idle-no-folder": {"folder": "", "folderThere": False},
    "tether-starting": run("starting"),
    "tether-waiting": {**run("waiting"), "usb": False},
    "tether-connected": run("connected"),
    "tether-photos": run("connected", photos=12),
    "tether-copying": run("connected", photos=12, copying="P1010234.ORF"),
    "tether-menu-open": run("connected", photos=12, menu_open=True),
    "tether-warm": run("connected", photos=12, warning=True),
    "tether-nothing-kept": run("connected", only="raw", camera_saves="jpeg"),
    "tether-video-app": {
        "server": {**run("connected", photos=12)["server"], "status": "error", "problem": "busy"}
    },
    "tether-reconnecting": {**run("reconnecting", photos=12, wait_left=252), "usb": False},
    "tether-stopping": run("connected", photos=12, stopping=True),
    "tether-folder-gone": {**run("failed", error='the folder "Shoot 12" is gone: ' + LEFT), "folderThere": False},
    "tether-disk-full": run("failed", error='the disk with the folder "Shoot 12" is full: ' + LEFT),
    "tether-never-back": {
        **run(
            "failed",
            error="the camera did not come back within 5 minutes: any photos you took after the disconnect are on the "
            "camera's card",
        ),
        "usb": False,
    },
    "tether-lost-in-shot": {
        **run(
            "failed",
            error="the camera was disconnected while taking a photo: check the card before you take it again (error)",
        ),
        "usb": False,
    },
    "tether-too-hot": run(
        "failed", error="the camera is too hot: let it cool for 30 minutes out of the sun, then start again"
    ),
    "tether-firmware": run("failed", error="this camera's firmware has no tethering: install the EPM2Mod firmware"),
    "tether-server-gone": run(
        "failed",
        error="EPM2Mod stopped unexpectedly: any photos you took since then are on the camera's card",
    ),
    "webcam-live": webcam("streaming", celsius=31),
    "webcam-warm": webcam("streaming", celsius=43, warning=True),
    "webcam-connecting": webcam("starting"),
    "webcam-firmware": webcam("error", problem="firmware", error="this camera runs other firmware"),
    "webcam-battery": webcam("error", error="battery low (3): charge it"),
}


def main():
    """Capture each state into DIR/NAME.png."""
    app, folder = sys.argv[1:]
    os.makedirs(folder, exist_ok=True)
    for name, state in STATES.items():
        state = {"folder": "Shoot 12", **state}
        process = subprocess.Popen([app, "--menu-shot", os.path.join(folder, name + ".png"), json.dumps(state)])
        try:
            process.wait(15)
        except subprocess.TimeoutExpired:
            process.kill()
            print(name + ": no capture in 15 s")


if __name__ == "__main__":
    main()
