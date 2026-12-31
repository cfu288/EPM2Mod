"""The one way a command opens the camera: the allow-list of a data root, a link, and a close that always runs.

Every camera command and tool opens the camera here, so none of them loads the allow-list or closes the link by hand.
The caller names the data root (a ``catalogue.Locator``): a checkout, the app's copy, or the root-owned install,
which never looks in the current folder. ``mode`` is ``mtp``, ``storage`` or ``auto`` (the mode the camera is in).
"""

from __future__ import annotations

import contextlib
import sys
import time
from collections.abc import Callable, Iterator

from . import camlink, camshell
from .camlink import PtpTransport
from .catalogue import Locator
from .errors import Epm2ModError, UnavailableError
from .fileio import read_json


def allow_list(data: Locator) -> camshell.AllowList:
    """Return the shell allow-list of the data root ``data``."""
    return camshell.AllowList.load(read_json(data.cam_allow))


def open_link(
    data: Locator, mode: str = "mtp", restart: bool = True
) -> tuple[str, PtpTransport]:
    """Open the camera in USB mode ``mode`` with the allow-list of ``data``; return the mode and the link.

    The caller closes the link; ``connected`` does that for it. A read-only caller gives ``restart`` False, so it
    never restarts the agent that another client's session holds (``macptp.open_mtp``).

    Raises:
        UnavailableError: no camera in that mode, or (macOS, Storage, no root) no shell there.
    """
    allow = allow_list(data)
    if mode == "auto":
        return camlink.connect_any(allow)
    link = camlink.connect(allow, mode, restart)
    if link is None:
        raise UnavailableError(f"the camera is in USB mode Storage: {camshell.SETUP}")
    return mode, link


@contextlib.contextmanager
def connected(
    data: Locator, mode: str = "mtp", restart: bool = True
) -> Iterator[PtpTransport]:
    """Open the camera (``open_link``) for a ``with`` block and close the link when the block ends, on an error too.

    Example:
        >>> with connected(ctx.checkout()) as link:
        ...     label = cammovie.firmware_label(link.peek)
    """
    _, link = open_link(data, mode, restart)
    try:
        yield link
    finally:
        # a link that is already gone (a restart, a pulled cable) raises on close: the camera ended the session
        with contextlib.suppress(UnavailableError, OSError):
            link.close()


def camera_label(data: Locator) -> str | None:
    """Return the firmware label of the camera that is connected in USB mode MTP. Empty: its firmware does not
    give one (Olympus's, or a release before 2026.12.29). None: no such camera, or its link is busy or fails.
    """
    from .camera import Camera
    from .camrecipes import Cam

    try:
        if usb_mode() != "mtp":
            return None
        with connected(data, restart=False) as link:
            return Camera(Cam(link)).firmware()[0]
    except (Epm2ModError, OSError, PermissionError):
        return None


#: The camera's USB modes by product id.
MODES = {camshell.MTP_PID: "mtp", camshell.PID: "storage"}
#: How often ``wait_usb`` looks at the bus (s), as ``camrecipes`` waits for a restart.
USB_POLL = 0.5


def usb_products() -> list[int]:
    """Return the USB product id of each Olympus device (vendor 0x07B4) on the bus. Opens nothing.

    Raises:
        UnavailableError: Linux without the ``usb`` dependency group.
    """
    if sys.platform == "darwin":
        from . import macptp

        return macptp.usb_products()
    try:
        import libusb_package
        import usb.core
    except ImportError as error:
        raise UnavailableError(
            f"the USB backend is not installed ({error.name}): {camshell.SETUP}"
        ) from None
    found = usb.core.find(
        find_all=True,
        idVendor=camshell.VID,
        backend=libusb_package.get_libusb1_backend(),
    )
    return [int(device.idProduct) for device in found]


def usb_mode(products: Callable[[], list[int]] | None = None) -> str:
    """Return the camera's USB mode from the bus: ``mtp``, ``storage``, ``none``, or ``07b4:XXXX`` for another product
    id (one device; with more, the first)."""
    found = (products or usb_products)()
    if not found:
        return "none"
    return MODES.get(found[0], f"07b4:{found[0]:04x}")


def wait_usb(
    want: str,
    timeout: float,
    products: Callable[[], list[int]] | None = None,
    wait: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> str:
    """Wait until the bus shows the camera in USB mode ``want`` (``mtp``, ``storage``, ``any`` or ``none``: gone).

    Returns:
        The mode seen.

    Raises:
        UnavailableError: not seen within ``timeout`` s; the message names the last mode seen.
    """
    start = clock()
    while True:
        now = usb_mode(products)
        if now == want or (want == "any" and now != "none"):
            return now
        if clock() - start >= timeout:
            raise UnavailableError(
                f"the camera was not on USB as {want} within {timeout:.0f} s: it is {now}"
            )
        wait(USB_POLL)


def open_when_ready(
    opener: Callable[[str], PtpTransport | None],
    mode: str,
    timeout: float,
    wait: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> PtpTransport:
    """Open the camera in ``mode`` with ``opener``, again every ``USB_POLL`` s for ``timeout`` s: after a restart the
    camera shows on the bus before it opens a session.

    Raises:
        UnavailableError: it did not open in time (the last reason), or ``opener`` has no shell in that mode.
    """
    start = clock()
    while True:
        try:
            link = opener(mode)
        except UnavailableError:
            if clock() - start >= timeout:
                raise
            wait(USB_POLL)
            continue
        if link is None:
            raise UnavailableError(f"no shell in USB mode {mode} on this computer")
        return link
