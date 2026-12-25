"""The firmware update over USB in MTP (epm2mod camera flash). It runs when a new build is installed, and never only for a
test, because the write needs a person who sees that the screen is lit. It is no regression case.

    EPM2_E2E_IMAGE=FILE EPM2_E2E_SHA256=HEX uv run pytest tests/on_request/test_install_update.py -m e2e --install \\
        --build NAME --sha256 HEX
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import webcamlab as web
from envs import ROOT, tell
from featurecases import CameraCase, camera
from featurelab import event_words

from epm2mod import camflash, cammovie, camprim, camrun, camscreen, hashing


@camera(
    "USB update",
    seconds=90,
    uses=("screen over USB",),
    mac=True,
)
def test_install(c: CameraCase) -> None:
    """I update the camera over USB with its screen lit, and then it runs the new version."""
    build, image = c.env.env.installs, Path(os.environ["EPM2_E2E_IMAGE"])
    c.notes["from"] = c.env.env.build
    c.measure(
        "the image's sha256",
        hashing.sha256_bytes(image.read_bytes()),
        os.environ["EPM2_E2E_SHA256"],
    )
    flash = ["uv", "run", "epm2mod", "camera", "flash", "--disable-ibis", build.name]
    flash += ["--image-on-stdin", build.label]
    with c.released():
        web.to_usb_screen(c.env.env, tell)
        with image.open("rb") as stdin:
            done = subprocess.run(
                flash, cwd=ROOT, stdin=stdin, timeout=2 * camflash.BACK_WAIT
            )
        link = c.env.env.opener("mtp")
        label = cammovie.firmware_label(lambda at, n: camprim.peek(link, at, n))
        records, _, _ = camrun.read_log(link, event_words(build.name))
        link.close()
    c.measure("the command's exit status", done.returncode, 0)
    c.measure("the version after the update", label, build.label)
    seen = {r["event"] for r in records if str(r["event"]).startswith("usb_fw")}
    c.measure(
        "operations of the update in the Debug Log",
        {"usb_fw_reg", "usb_fw_op"} <= seen,
        True,
    )
    c.measure("refused operations", "usb_fw_refused" in seen, False)
    c.check("the screen", camscreen.update_checks(records))
