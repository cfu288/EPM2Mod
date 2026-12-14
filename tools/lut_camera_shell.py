"""The USB mode Storage steps of `epm2mod lut camera-check` on macOS, run as root by the owner's cable helper (serve.sh).

On macOS the camera's shell in USB mode Storage needs root, so the command asks the helper to run this program of the
checkout:

    uv run python tools/lut_camera_shell.py to-mtp
    uv run python tools/lut_camera_shell.py finish [--reload] STORED:CURRENT

to-mtp prints USB Mode as it was ("usb STORED:CURRENT"), then switches the camera to MTP with the cable left in.
finish writes USB Mode back and, with --reload, has the camera load the card's look pack at its next screen.
Exit status 0: done.
"""

import argparse
import json
import sys

from epm2mod import camlink, camrecipes, camshell, lutcheck, macptp
from epm2mod.errors import UnavailableError
from epm2mod.paths import repo_paths


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=("to-mtp", "finish"))
    ap.add_argument("--reload", action="store_true")
    ap.add_argument("usb", nargs="?")
    a = ap.parse_args()
    allow = camshell.AllowList.load(json.loads(repo_paths().cam_allow.read_text()))

    def connect(mode):
        if mode == "storage":
            return camlink.connect(allow, mode)
        # root takes no MTP link here: the main process opens it; the product id confirms the class
        if macptp.camera_on_usb(camshell.MTP_PID):
            return None
        raise UnavailableError("no camera in USB mode MTP yet")

    link = connect("storage")
    cam = camrecipes.Cam(link, say=lambda text: print(text, flush=True))
    try:
        if a.step == "to-mtp":
            saved = lutcheck.storage_to_mtp(cam, connect)
            print("usb " + lutcheck.usb_word(saved), flush=True)
        else:
            lutcheck.storage_finish(cam, lutcheck.usb_of(a.usb), a.reload)
            link.close()
    except (lutcheck.CheckError, UnavailableError, PermissionError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
