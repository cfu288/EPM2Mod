"""The one way a command opens the camera: the allow-list of a data root, a link, and a close that always runs.

Every camera command and tool opens the camera here, so none of them loads the allow-list or closes the link by hand.
The caller names the data root (a ``catalogue.Locator``): a checkout, the app's copy, or the root-owned install,
which never looks in the current folder. ``mode`` is ``mtp``, ``storage`` or ``auto`` (the mode the camera is in).
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator

from . import camlink, camshell
from .camlink import PtpTransport
from .errors import UnavailableError
from .catalogue import Locator
from .fileio import read_json


def allow_list(data: Locator) -> camshell.AllowList:
    """Return the shell allow-list of the data root ``data``."""
    return camshell.AllowList.load(read_json(data.cam_allow))


def open_link(data: Locator, mode: str = "mtp") -> tuple[str, PtpTransport]:
    """Open the camera in USB mode ``mode`` with the allow-list of ``data``; return the mode and the link.

    The caller closes the link; ``connected`` does that for it.

    Raises:
        UnavailableError: no camera in that mode, or (macOS, Storage, no root) no shell there.
    """
    allow = allow_list(data)
    if mode == "auto":
        return camlink.connect_any(allow)
    link = camlink.connect(allow, mode)
    if link is None:
        raise UnavailableError(f"the camera is in USB mode Storage: {camshell.SETUP}")
    return mode, link


@contextlib.contextmanager
def connected(data: Locator, mode: str = "mtp") -> Iterator[PtpTransport]:
    """Open the camera (``open_link``) for a ``with`` block and close the link when the block ends, on an error too.

    Example:
        >>> with connected(ctx.checkout()) as link:
        ...     label = cammovie.firmware_label(link.peek)
    """
    _, link = open_link(data, mode)
    try:
        yield link
    finally:
        # a link that is already gone (a restart, a pulled cable) raises on close: the camera ended the session
        with contextlib.suppress(UnavailableError, OSError):
            link.close()
