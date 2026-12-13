"""Layer 2 of the camera API: the rules of when a primitive may be sent, each with its camera record.

A recipe takes a ``Cam``. It reads the state it needs through layer 1 (``camprim``), then acts, or raises a
``CameraStateError`` subclass that holds the words read and what to do; nothing is sent then. Every wait is bounded
and uses ``Cam.wait`` and ``Cam.clock``, so a test runs it without real time.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from . import camprim
from .camlink import StartError, Transport
from .camprim import Key
from .camshell import deferred_signals


@dataclass
class Cam:
    """What a recipe uses: the link, where it says what it did, how it waits and its clock."""

    link: Transport
    say: Callable[[str], None] = print
    wait: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic


class CameraStateError(StartError):
    """A recipe refused to send: the camera's state, read by peek, does not allow the command now. Nothing was sent.

    ``read`` holds the words read (name and value), ``todo`` what to do.
    """

    def __init__(self, what: str, read: Mapping[str, int], todo: str) -> None:
        """One message: what failed, the words read, what to do."""
        words = ", ".join(f"{name} 0x{value:X}" for name, value in read.items())
        super().__init__(f"{what} ({words}): {todo}")
        self.read, self.todo = dict(read), todo


class CardBusy(CameraStateError):
    """The camera still writes to the card (the media-writing flag read 1): only peeks may go now."""


class NotInLiveView(CameraStateError):
    """The GUI state is not a shooting screen (``LIVE_VIEW_STATES``): no photo."""


#: The shooting screens' GUI states: 0x5000 at start-up, 0x51xx still live view, 0x5300 live view while shooting for
#: the computer, 0x5302 after a shot (camera MTP runs 2026-12-12).
LIVE_VIEW_STATES = range(0x5000, 0x6000)
#: How often a wait reads the camera (s).
POLL = 0.05
#: How many reads of 0 in a row, ``POLL`` s apart, mean the card is idle. A photo's flag read 1 from +0.014 s to
#: +1.255 s after its full press (camera mflag1, 2026-12-12); the length of the debounce is inferred.
CLEAR_READS = 2
#: The longest wait for an idle card (s): a photo's save took 4 to 8 s (GUI state 0x5302, camera MTP runs
#: 2026-12-12).
CARD_WAIT = 15.0
#: The time between the key levels of a photo (s), as in the photos during ``camera live`` (camera 2026-12-12).
KEY_GAP = 0.25
#: A photo: half press, full press, full release, half release.
PHOTO: tuple[tuple[Key, int], ...] = (
    (Key.SHUTTER_HALF, 0),
    (Key.SHUTTER_FULL, 0),
    (Key.SHUTTER_FULL, 1),
    (Key.SHUTTER_HALF, 1),
)


def wait_card_idle(cam: Cam, timeout: float = CARD_WAIT) -> bool:
    """Wait until the camera is not writing to the card: ``CLEAR_READS`` reads of 0 in a row.

    Only peeks are sent while it waits. Call it before anything that reads the card or runs a long command on the
    camera after a photo.

    Args:
        cam: The recipe context.
        timeout: The longest wait, in seconds.

    Returns:
        True when the card is idle; False after ``timeout`` (then the caller sends nothing).

    Raises:
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> wait_card_idle(cam)
        True

    Camera:
        ``camprim.MEDIA_WRITING``; camera mflag1 2026-12-12. objsync sent while the flag was 1 froze the camera
        (camera log 2026-12-12-usb-tools-6 on feat/usb-live-view).
    """
    start, clear = cam.clock(), 0
    while True:
        clear = 0 if camprim.media_writing(cam.link) else clear + 1
        if clear >= CLEAR_READS:
            return True
        if cam.clock() - start >= timeout:
            return False
        cam.wait(POLL)


def take_photo(cam: Cam) -> None:
    """Take a photo as the shutter button does; the camera saves it to the card as usual.

    Args:
        cam: The recipe context; over MTP, live must hold our session and the camera shoot (live 1).

    Raises:
        NotInLiveView: the camera does not show a shooting screen; no key was sent.
        PermissionError: the allow-list refused a line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> take_photo(cam)

    Camera:
        ``ui key skey`` 256 and 257, 0.25 s apart: photos during ``camera live`` (camera 2026-12-12; POC tether runs
        2 and 3, 2026-12-13).
    """
    state = camprim.gui_state(cam.link)
    if state not in LIVE_VIEW_STATES:
        raise NotInLiveView(
            "photo: not taken, the camera does not show live view",
            {"GUI state": state},
            "close the menu or the playback screen on the camera, then try again",
        )
    with deferred_signals():  # a half-sent photo leaves the shutter held
        for i, (key, level) in enumerate(PHOTO):
            if i:
                cam.wait(KEY_GAP)
            camprim.ui_key(cam.link, key, 0 if level == 0 else 1)
