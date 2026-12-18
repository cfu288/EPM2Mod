"""The firmware images that need no start-up checks before a USB write, and where the root entry is installed.

Olympus's firmware and the camera-tested builds of a data root (a build description's ``sha256``, or its no-stabilizer
variant's) are known: they ran on the camera. Every other image passes the start-up checks first
(``camflash.startup_checks``). The root entry writes known images only, and takes the image on stdin, so no path names
a file that a user could change between the check and the write.
"""

from __future__ import annotations

from pathlib import Path

from .builds import all_descriptions
from .errors import CheckError
from .hashing import sha256_bytes
from .paths import RepoPaths
from .stock import STOCK_FIRMWARE

#: The root-owned install: the code and data the root entry runs (``src``), its Python and the entry.
ROOT_INSTALL = Path("/opt/epm2mod")
#: The program that the two sudoers lines name.
ENTRY = ROOT_INSTALL / "bin" / "epm2mod-root"
#: The largest image the root entry reads (Olympus's image is 43 MB).
IMAGE_MAX = 64 << 20


def known(data: RepoPaths) -> dict[str, str]:
    """Return the sha256 values of Olympus's firmware and of the camera-tested builds of ``data``, each with what it
    is."""
    found = {stock.sha256: stock.file_name for stock in STOCK_FIRMWARE.values()}
    for description in all_descriptions(data):
        if description.sha256:
            found[description.sha256] = f"{description.name} (camera-tested)"
        variant = description.no_stabilizer
        if variant is not None and variant.sha256:
            found[variant.sha256] = f"{description.name}-no-stabilizer (camera-tested)"
    return found


def allowed(data: RepoPaths, image: bytes) -> str:
    """Return what ``image`` is when it is known (``known``).

    Raises:
        CheckError: the image is not Olympus's firmware or a camera-tested build of ``data`` (exit status 5).
    """
    sha = sha256_bytes(image)
    what = known(data).get(sha)
    if what is None:
        raise CheckError(
            f"the image {sha} is not Olympus's firmware or a camera-tested build: the root entry writes only those"
        )
    return what


def read_image(raw: bytes) -> bytes:
    """Return the image the root entry read on stdin.

    Raises:
        CheckError: empty, or over ``IMAGE_MAX`` bytes.
    """
    if not raw or len(raw) > IMAGE_MAX:
        raise CheckError(f"stdin holds {len(raw)} bytes: not a camera firmware")
    return raw
