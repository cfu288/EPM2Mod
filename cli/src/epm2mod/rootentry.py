"""The root entry: the two camera steps that need root on macOS, run from the root-owned install.

    sudo -n /opt/epm2mod/bin/epm2mod-root usb-switch mtp     # USB mode Storage to MTP
    sudo -n /opt/epm2mod/bin/epm2mod-root flash < IMAGE      # write a known image in USB mode Storage

macOS gives the camera's mass-storage interface only to root, so these two steps run here. The owner installs this
code where only root can write (the root entry guide of the developer documents), and two sudoers lines allow exactly these two command lines.
The rules, each tested in the root entry's component test:

- The data (allow-list, build descriptions) comes from the install (``DATA``), never from the current folder or an
  argument.
- The install's files are owned by root and writable by no one else (``check_install``).
- ``flash`` takes the image on stdin and writes only Olympus's firmware or a camera-tested build of ``DATA``
  (``flashgate.allowed``), for the E-PM2 (``cardio.check_model``).
- The bus holds exactly one Olympus device, in USB mode Storage, before anything is opened.
- The write goes only after the camera's check of the upload passed (``camrecipes.flash``).
"""

from __future__ import annotations

import contextlib
import os
import stat
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from . import camconnect, camlink, camprim, camrecipes, camshell, flashgate
from .camlink import PtpTransport
from .cardio import check_model
from .errors import CheckError, Epm2ModError, UnavailableError
from .paths import RepoPaths

#: The install's checkout: the data and the code of the entry.
DATA = flashgate.ROOT_INSTALL / "src"
#: The longest wait for the camera to open after it shows on the bus (s).
OPEN_WAIT = 20.0
USAGE = "usage: epm2mod-root usb-switch mtp | epm2mod-root flash < IMAGE"


@dataclass
class Bus:
    """What the entry uses outside its data; tests replace each part."""

    products: Callable[[], list[int]] = camconnect.usb_products
    #: Opens a Storage link with an allow-list.
    storage: Callable[[camshell.AllowList], PtpTransport | None] = field(
        default=lambda allow: camlink.connect(allow, "storage")
    )
    say: Callable[[str], None] = lambda text: print(text, file=sys.stderr, flush=True)
    wait: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic


def check_install(roots: Sequence[Path], owner: int = 0, above: bool = True) -> None:
    """Refuse to run when a file or folder under ``roots`` (and, with ``above``, a folder above one) is not owned by
    ``owner`` (root) or is writable by its group or by others: then someone other than root could change what root
    runs.

    Raises:
        CheckError: the first such path.
    """
    for root in roots:
        # the folders above a root too: whoever can write one of them can put another folder in its place
        paths = list(root.parents) if above else []
        for top, folders, files in os.walk(root):
            paths += [Path(top)] + [Path(top) / name for name in folders + files]
        for path in paths:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode):
                continue
            if info.st_uid != owner or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
                raise CheckError(
                    f"{path} is not owned by root or is writable by others: reinstall as the root entry guide of the developer documents says"
                )


def single_camera(bus: Bus, mode: str) -> bool:
    """Return whether the bus holds exactly one Olympus device and it is the camera in ``mode``; False when it is the
    camera in the other mode.

    Raises:
        CheckError: no Olympus device, more than one, or one in no USB mode of the camera.
    """
    found = bus.products()
    if len(found) != 1:
        raise CheckError(
            f"the bus holds {len(found)} Olympus devices: connect only the camera"
        )
    seen = camconnect.MODES.get(found[0])
    if seen is None:
        raise CheckError(
            f"the Olympus device 07b4:{found[0]:04x} is not the camera in a USB mode"
        )
    return seen == mode


def open_storage(data: RepoPaths, bus: Bus) -> PtpTransport:
    """Open the camera in USB mode Storage with the allow-list of ``data``."""
    allow = camconnect.allow_list(data)
    return camconnect.open_when_ready(
        lambda mode: bus.storage(allow), "storage", OPEN_WAIT, bus.wait, bus.clock
    )


def usb_switch_mtp(data: RepoPaths, bus: Bus) -> None:
    """Switch the camera from USB mode Storage to MTP; the class is confirmed by the product id (root opens no MTP
    link: the user's command reads USB Mode back).

    First it prints USB Mode as it was, stored and current (``USB Mode was S C``) on stdout, so a caller can write it
    back over MTP later (``lutcheck.RootStorage``).
    """
    if not single_camera(bus, "storage"):
        bus.say("usb-switch: already mtp")
        return
    link = open_storage(data, bus)
    cam = camrecipes.Cam(link, bus.say, bus.wait, bus.clock)
    was = [
        camprim.get_setting(link, camrecipes.USB_MODE, stored)
        for stored in (True, False)
    ]
    print(f"USB Mode was {was[0]} {was[1]}", flush=True)

    def mtp(mode: str) -> None:
        """The camera back in MTP, seen on the bus; until then not there."""
        if camconnect.usb_mode(bus.products) != mode:
            raise UnavailableError(f"the camera is not on USB as {mode} yet")

    camrecipes.usb_switch(cam, "storage", "mtp", mtp)


def flash(data: RepoPaths, raw: bytes, bus: Bus) -> None:
    """Write the image ``raw`` in USB mode Storage after the gates; the camera then leaves USB to write.

    Raises:
        CheckError: the image may not be written, or the bus does not hold the camera alone in Storage.
        CheckError: the battery is too low (from the same rule as ``camflash``).
        camrecipes.FlashFailed: the camera refused a step or its check; nothing was written.
    """
    image = flashgate.read_image(raw)
    why = flashgate.allowed(data, image)
    check_model(image)
    bus.say(f"flash: image accepted ({why})")
    if not single_camera(bus, "storage"):
        raise CheckError(
            "the camera is in USB mode MTP, not Storage: nothing was written"
        )
    link = open_storage(data, bus)
    try:
        cam = camrecipes.Cam(link, bus.say, bus.wait, bus.clock)
        power = camrecipes.read_power(cam)
        if power.source == 0x200 and power.level < 80:
            raise CheckError(
                f"the battery is at {power.level} %: a write needs 80 % or mains power"
            )
        camrecipes.flash(cam, link, image)
    finally:
        with contextlib.suppress(UnavailableError, OSError):
            link.close()


def main(
    argv: Sequence[str] | None = None,
    stdin: Callable[[], bytes] | None = None,
    bus: Bus | None = None,
) -> int:
    """Run one of the two command lines; return the exit status (2 for any other command line)."""
    args = list(sys.argv[1:] if argv is None else argv)
    bus = bus or Bus()
    try:
        check_install([flashgate.ROOT_INSTALL, Path(sys.base_prefix)])
        data = RepoPaths(DATA)
        if args == ["usb-switch", "mtp"]:
            usb_switch_mtp(data, bus)
        elif args == ["flash"]:
            flash(data, (stdin or sys.stdin.buffer.read)(), bus)
        else:
            print(USAGE, file=sys.stderr)
            return 2
    except Epm2ModError as error:
        print(f"epm2mod-root: {error}", file=sys.stderr)
        return error.exit_status
    return 0
