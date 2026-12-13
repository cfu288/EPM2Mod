"""The shell steps of `epm2mod lut camera-check` on macOS, run as root by the owner's cable helper (serve.sh).

On macOS the camera's USB mode Storage needs root, so the command asks the helper to run this program of the checkout:

    uv run python tools/lut_camera_shell.py arm
    uv run python tools/lut_camera_shell.py restore [--reload] ID=CURRENT:STORED ...

arm prints the saved settings on one line ("saved 9=0:0 ..."), then sets White Balance Sunny and arms the card
script for the camera's next start. restore writes the saved settings back and, with --reload, asks
the camera to load the card's look pack again. Exit status 0: done.
"""

import argparse
import json
import sys

from epm2mod import camlink, camrecipes, camshell, lutcheck
from epm2mod.paths import repo_paths


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=("arm", "restore"))
    ap.add_argument("--reload", action="store_true")
    ap.add_argument("saved", nargs="*")
    a = ap.parse_args()
    allow = camshell.AllowList.load(json.loads(repo_paths().cam_allow.read_text()))
    link = camlink.open_shell(allow, "storage")
    try:
        cam = camrecipes.Cam(link, say=print)
        if a.step == "arm":
            saved = lutcheck.save_settings(link)
            print("saved " + " ".join(lutcheck.saved_words(saved)), flush=True)
            lutcheck.shell_arm(link, cam, saved)
        else:
            lutcheck.shell_restore(link, cam, lutcheck.saved_of(a.saved), a.reload)
    except lutcheck.CheckError as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        link.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
