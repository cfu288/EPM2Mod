"""Which firmware images may be written to the camera over USB, and how an image reaches the root entry.

An image may be written when its sha256 is Olympus's firmware, a camera-tested build of the data root (a build
description's ``sha256``, or its no-stabilizer variant's), or signed by CI after the start-up checks passed on it
(hookcheck, boot-test and update-path-test). CI signs the sha256 as text with ``ssh-keygen -Y sign`` in a GitHub
environment that the owner approves; ``SIGNERS`` holds its public key in the root-owned install.

The root entry (``rootentry``) takes the image on stdin, framed by ``frame``: no path names a file that a user could
change between the check and the write.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from .builds import all_descriptions
from .errors import CheckError
from .hashing import sha256_bytes
from .paths import RepoPaths
from .stock import STOCK_FIRMWARE

#: The root-owned install: the code and data the root entry runs (``src``), its Python, the entry and the signers.
ROOT_INSTALL = Path("/opt/epm2mod")
#: The program that the two sudoers lines name.
ENTRY = ROOT_INSTALL / "bin" / "epm2mod-root"
#: The public key of CI's signing key, as an ssh allowed-signers line.
SIGNERS = ROOT_INSTALL / "allowed_signers"
#: The signer's name in ``SIGNERS`` and the namespace of the signatures.
IDENTITY, NAMESPACE = "epm2mod-ci", "epm2mod-flash"
#: ssh-keygen from the system, never from PATH.
SSH_KEYGEN = Path("/usr/bin/ssh-keygen")
#: The largest image the root entry reads (Olympus's image is 43 MB).
IMAGE_MAX = 64 << 20


def known(data: RepoPaths) -> dict[str, str]:
    """Return the sha256 values that need no signature: Olympus's firmware and the camera-tested builds of ``data``,
    each with what it is."""
    found = {stock.sha256: stock.file_name for stock in STOCK_FIRMWARE.values()}
    for description in all_descriptions(data):
        if description.sha256:
            found[description.sha256] = f"{description.name} (camera-tested)"
        variant = description.no_stabilizer
        if variant is not None and variant.sha256:
            found[variant.sha256] = f"{description.name}-no-stabilizer (camera-tested)"
    return found


def signed(sha: str, signature: bytes, signers: Path | None = None) -> bool:
    """Return whether ``signature`` is CI's signature of the text ``sha`` (``ssh-keygen -Y verify``) by the key in
    ``signers`` (default ``SIGNERS``)."""
    signers = signers or SIGNERS
    if not signature or not signers.is_file():
        return False
    with tempfile.NamedTemporaryFile(suffix=".sig") as sig:
        sig.write(signature)
        sig.flush()
        done = subprocess.run(
            [
                str(SSH_KEYGEN),
                "-Y",
                "verify",
                "-f",
                str(signers),
                "-I",
                IDENTITY,
                "-n",
                NAMESPACE,
                "-s",
                sig.name,
            ],
            input=sha.encode(),
            capture_output=True,
        )
    return done.returncode == 0


def allowed(
    data: RepoPaths, image: bytes, signature: bytes, signers: Path | None = None
) -> str:
    """Return why ``image`` may be written: what its sha256 is, or ``signed by CI``.

    Raises:
        CheckError: the image is none of these (exit status 5); nothing is sent.
    """
    sha = sha256_bytes(image)
    what = known(data).get(sha)
    if what is not None:
        return what
    if signed(sha, signature, signers):
        return "signed by CI"
    raise CheckError(
        f"the image {sha} is not Olympus's firmware, not a camera-tested build and has no valid CI signature: "
        f"run the firmware signing workflow on it and put its signature beside the image"
    )


def frame(image: bytes, signature: bytes) -> bytes:
    """Return what the root entry reads on stdin: the signature's length as a decimal line, the signature, the image."""
    return b"%d\n" % len(signature) + signature + image


def unframe(raw: bytes) -> tuple[bytes, bytes]:
    """Return the image and the signature of ``frame``'s bytes.

    Raises:
        CheckError: not framed, or an image over ``IMAGE_MAX`` bytes.
    """
    head, _, rest = raw.partition(b"\n")
    if not head.isdigit() or int(head) > len(rest):
        raise CheckError(
            "stdin is not a framed image: a length line, the signature, the image"
        )
    signature, image = rest[: int(head)], rest[int(head) :]
    if not image or len(image) > IMAGE_MAX:
        raise CheckError(f"the image has {len(image)} bytes: not a camera firmware")
    return image, signature
