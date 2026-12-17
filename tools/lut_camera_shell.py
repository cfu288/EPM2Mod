"""The USB mode Storage steps of `epm2mod lut camera-check` on macOS, run as root by the owner's cable helper (serve.sh).

On macOS the camera's shell in USB mode Storage needs root, so the command asks the helper to run this program of the
checkout:

    uv run python tools/lut_camera_shell.py to-mtp
    uv run python tools/lut_camera_shell.py finish [--reload] STORED:CURRENT

to-mtp prints USB Mode as it was ("usb STORED:CURRENT"), then switches the camera to MTP with the cable left in.
finish writes USB Mode back and, with --reload, has the camera load the card's look pack at its next screen.
Exit status 0: done, 1: a step failed (the reason on stderr).
"""

import argparse
import json
import sys
from pathlib import Path

from epm2mod import camlink, camrecipes, camshell, lutcheck
from epm2mod.errors import UnavailableError
from epm2mod.paths import RepoPaths


def mac_connect(allow):
    """Return the opener of the root program: Storage through pyusb; MTP only confirmed by its USB product id, since
    the main process (not root) opens the MTP link."""
    from epm2mod import macptp

    def connect(mode):
        if mode == "storage":
            return camlink.connect(allow, mode)
        if macptp.camera_on_usb(camshell.MTP_PID):
            return None
        raise UnavailableError("no camera in USB mode MTP yet")

    return connect


def main(argv=None, connect=None, cam_of=None):
    """Run one step; ``connect`` and ``cam_of`` replace the Mac's opener and the recipe context (tests)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=("to-mtp", "finish"))
    ap.add_argument("--reload", action="store_true")
    ap.add_argument("usb", nargs="?")
    a = ap.parse_args(argv)
    if connect is None:
        root = Path(__file__).resolve().parents[1]
        allow = camshell.AllowList.load(json.loads(RepoPaths(root).cam_allow.read_text()))
        connect = mac_connect(allow)
    cam_of = cam_of or (lambda link: camrecipes.Cam(link, say=lambda text: print(text, flush=True)))
    try:
        link = connect("storage")
        if link is None:
            raise lutcheck.CheckError("no shell in USB mode Storage: run this program as root")
        cam = cam_of(link)
        if a.step == "to-mtp":
            saved = lutcheck.storage_to_mtp(cam, connect)
            print("usb " + lutcheck.usb_word(saved), flush=True)
        else:
            try:
                lutcheck.storage_finish(cam, lutcheck.usb_of(a.usb), a.reload)
            finally:
                link.close()
    except (lutcheck.CheckError, UnavailableError, PermissionError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
