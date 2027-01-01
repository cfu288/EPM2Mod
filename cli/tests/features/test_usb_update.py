"""The firmware update over USB in MTP (epm2mod camera flash). The computer's side is in tests/component/test_camera_flash.py.

``test_install`` runs when a new build is installed, and never only for a test, because the write needs a person who sees
that the screen is lit:

    EPM2_IMAGE=FILE EPM2_SHA256=HEX uv run pytest --on camera --when person --feature "USB update" \\
        --build NAME --sha256 HEX
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import webcamlab as web
from envs import ROOT, tell
from featurecases import Bench, CameraCase, boot_lab, case
from featurelab import event_words

from epm2mod import camflash, cammovie, camprim, camrun, camscreen, hashing
from epm2mod.paths import RepoPaths
from epm2mod.testcases import CAMERA, EMULATOR, PERSON


def update_lab(bench: Bench) -> list[str]:
    """The first steps of an update over USB in the firmware."""
    return boot_lab(bench, "usb-flash-screen", str(bench.image), blocks=True)


@case(
    "USB update",
    on=EMULATOR,
    not_on_camera="it needs a firmware update",
    tool="usb-flash-screen",
    lines=(
        "the write after a passed check",
        "no backlight-off call on the way",
    ),
    covers=["usb_update/write"],
)
def test_lit_before_the_write(bench: Bench) -> list[str]:
    """The camera lights its screen before it writes the new firmware."""
    return update_lab(bench)


@case(
    "USB update",
    on=EMULATOR,
    not_on_camera="it needs a firmware update",
    tool="usb-flash-screen",
    lines=("the write before a check",),
    covers=["usb_update/write-without-check"],
)
def test_no_write_before_the_check(bench: Bench) -> list[str]:
    """The camera refuses to write a firmware that it did not check."""
    return update_lab(bench)


@case(
    "USB update",
    on=CAMERA,
    when=PERSON,
    seconds=90,
    uses=("screen over USB",),
    mac=True,
    covers=["usb_update/whole-update", "camera_api/flash"],
)
def test_install(c: CameraCase) -> None:
    """I update the camera over USB with its screen lit, and then it runs the new version."""
    build, image = c.env.env.installs, Path(os.environ["EPM2_IMAGE"])
    c.notes["from"] = c.env.env.build
    sha256, data = hashing.sha256_bytes(image.read_bytes()), RepoPaths(ROOT)
    c.require("the image's sha256", sha256 == os.environ["EPM2_SHA256"], sha256)
    # --image-on-stdin below skips the start-up checks
    passed = camflash.known(data).get(sha256) or camflash.checks_passed(data, sha256)
    c.require("start-up checks passed on the image", bool(passed), passed or sha256)
    flash = ["uv", "run", "epm2mod", "camera", "flash", "--disable-ibis", build.name]
    flash += ["--image-on-stdin", build.label]
    with c.released():
        web.to_usb_screen(c.env.env, tell, c)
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
