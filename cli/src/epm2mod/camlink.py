"""The camera link of USB live view: the five things ``epm2mod camera live`` asks of a camera, and one way to do them.

``Transport`` is what the stream, the readers, the recorder and the page use: ``peek`` (camera RAM), ``live`` (the
operation that starts shooting with the cable in), ``has_op`` (whether the firmware registered an operation),
``shell`` (one allow-listed shell line) and ``close``. ``StorageTransport`` does them over USB mode Storage through
the Olympus SCSI wrapper (``camshell``); another link (PTP over MTP, WebUSB) only needs these five.

``LiveSession`` sends only OpenSession, CloseSession, peek (an even address in the uncached view
0x80000000-0xBFFFFFFF, 1 byte to 2 MiB, as the camera's own check) and live (``LIVE_PARAMETERS``). The shell's
``Session`` does not allow peek or live, so ``camera run`` scripts and card scripts cannot send them. Every shell
line passes ``camshell.Guard`` first: nothing outside the allow-list is sent.

The ideas of a memory-read operation and of the status-50 start come from Mark One by Charlie Gleason (MIT,
https://github.com/superhighfives/mark-one); no Mark One code is copied here.
"""

from __future__ import annotations

import os
import struct
import sys
import threading
from collections.abc import Sequence
from typing import Any, Protocol

from . import camshell
from .camshell import CLOSE, OPEN, RESET, Session
from .errors import UnavailableError

#: The PTP operations of the usb-tools specs.
PEEK, LIVE, GATHER = 0x9484, 0x9487, 0x9488
#: live's parameters: 1 or 2 (the PC link callback's parameter), plus ``WRITES_OFF`` (usb-tools-3) to keep the movie
#: that a session records off the card until CloseSession.
WRITES_OFF = 0x100
LIVE_PARAMETERS = (1, 2, 1 | WRITES_OFF, 2 | WRITES_OFF)
#: The card-write switch of usb-tools-3 (uncached view of 0x7F0EB7FC, in overlay B's tail): 0 off; n >= 1 on, with
#: n - 1 movie writes skipped (the address the usb-tools generator places it at).
WRITES_OFF_WORD = 0xBF0EB7FC
#: The word that holds the address of the op list's root node (``LIST_ROOT`` + 12: the first node).
LIST_ROOT = 0xA06DFC74
#: The largest peek the camera answers, and the uncached view it reads from.
PEEK_MAX, LOW, HIGH = 0x200000, 0x80000000, 0xC0000000
#: The camera's answers.
OK, NOT_SUPPORTED, BUSY, BAD_PARAMETER = 0x2001, 0x2005, 0x2019, 0x201D
#: The firmware build that has every operation ``camera live`` uses.
BUILD = "usb-tools-3"


class StartError(UnavailableError):
    """A session that cannot start: one sentence that names the cause and the fix (exit status 6)."""


class Transport(Protocol):
    """What ``camera live`` asks of a camera link. Each call is one whole exchange; calls may come from threads."""

    def peek(self, address: int, length: int) -> bytes:
        """Return ``length`` bytes of camera RAM from ``address`` (uncached view, as ``peek_allowed``)."""

    def live(self, parameter: int) -> int:
        """Send 0x9487 live with ``parameter`` (one of ``LIVE_PARAMETERS``); return the camera's answer code."""

    def has_op(self, code: int) -> bool:
        """Return True if the camera registered the PTP operation ``code``."""

    def shell(self, line: str) -> str:
        """Run one allow-listed shell line; return its console text."""

    def close(self) -> None:
        """Close the session and give the camera back."""


def peek_allowed(address: int, length: int) -> bool:
    """Return True for an even address in the uncached view and 1 byte to ``PEEK_MAX`` that end by ``HIGH``."""
    return (
        address % 2 == 0
        and LOW <= address < HIGH
        and 0 < length <= PEEK_MAX
        and address + length <= HIGH
    )


class LiveSession(Session):
    """An ADJ session that sends only OpenSession, CloseSession, peek and live, each with checked parameters."""

    OPS: dict[int, tuple[int, ...] | None] = {OPEN: None, CLOSE: None}

    def request(
        self,
        code: int,
        params: Sequence[int],
        send: bytes | None = None,
        receive: bool = False,
    ) -> tuple[int, list[int], bytes]:
        """Send one operation after checking it; peek may receive up to ``PEEK_MAX`` bytes.

        Raises:
            PermissionError: for any other operation or parameters (a bug: nothing is sent).
        """
        if code == PEEK:
            if len(params) != 2 or not peek_allowed(params[0], params[1]):
                raise PermissionError(f"peek {[hex(p) for p in params]} is not allowed")
            return self.wrap.request(code, params, receive=True, limit=PEEK_MAX)
        if code == LIVE:
            if len(params) != 1 or params[0] not in LIVE_PARAMETERS:
                raise PermissionError(f"live {list(params)} is not allowed")
            return self.wrap.request(code, params)
        return super().request(code, params, send=send, receive=receive)


def list_has_op(peek: Any, code: int) -> bool:
    """Return True if the op list that ``peek(address, length)`` reads holds ``code`` (nothing unknown is sent)."""

    def word(address: int) -> int:
        """One word, read through the uncached view."""
        if 0x40000000 <= address < LOW:
            address += 0x40000000
        if not peek_allowed(address, 4):
            return 0  # not a node: the end of the list
        value: int = struct.unpack("<I", peek(address, 4))[0]
        return value

    root = word(LIST_ROOT)
    node = word(root + 12) if root else 0
    for _ in range(200):  # the op pool has 200 slots
        if not node:
            return False
        if word(node) & 0xFFFF == code:
            return True
        node = word(node + 12)
    return False


class StorageTransport:
    """The link over USB mode Storage: a ``LiveSession`` for peek and live, the shell's ``Session`` for shell lines.

    One lock makes each call one whole exchange, so the page's controls and the stream may call from threads.
    """

    def __init__(
        self,
        live_session: LiveSession,
        shell_session: Session,
        guard: camshell.Guard,
        closer: Any,
    ) -> None:
        """Use the two sessions (on one wrap), ``guard`` for shell lines and ``closer`` to end."""
        self.live_session, self.shell_session = live_session, shell_session
        self.guard, self.closer = guard, closer
        self.lock = threading.Lock()

    def peek(self, address: int, length: int) -> bytes:
        """Return camera RAM.

        Raises:
            StartError: when the camera has no peek operation.
            UnavailableError: when the camera does not answer 0x2001 with all the bytes.
        """
        with self.lock:
            code, _, data = self.live_session.request(PEEK, [address, length])
        if code == NOT_SUPPORTED:
            raise StartError(
                f"this camera's firmware has no USB live view: flash the build {BUILD}"
            )
        if code != OK or len(data) != length:
            raise UnavailableError(
                f"peek 0x{address:08X} {length}: response 0x{code:04X}, {len(data)} bytes: {RESET}"
            )
        return data

    def live(self, parameter: int) -> int:
        """Send live; return the answer code."""
        with self.lock:
            code, _, _ = self.live_session.request(LIVE, [parameter])
        return code

    def has_op(self, code: int) -> bool:
        """Read the op list with peek."""
        return list_has_op(self.peek, code)

    def shell(self, line: str) -> str:
        """Run one line after the guard passed it.

        Raises:
            PermissionError: when the guard refuses the line (nothing is sent).
        """
        why = self.guard.check(line)
        if why:
            raise PermissionError(f"{line!r} is refused: {why}")
        with self.lock:
            answer = self.shell_session.run(line)
        self.guard.learn(line, answer)
        return answer

    def close(self) -> None:
        """Close the session."""
        with self.lock:
            self.closer()


def open_storage(allow: camshell.AllowList) -> StorageTransport:
    """Open the camera over USB mode Storage.

    Raises:
        StartError: with the cause and the fix, when no camera answers in Storage mode.
    """
    if sys.platform == "darwin" and os.geteuid() != 0:
        raise StartError(
            "on macOS the camera's Storage mode needs root, which makes this a developer-only path: run "
            "'sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync epm2mod camera live' from a checkout"
        )
    other = other_usb_mode()
    if other is not None:
        raise StartError(
            f"the camera is connected in another USB mode (product id 0x{other:04x}): unplug it, plug it in again "
            "and choose Storage on the camera's USB screen"
        )
    try:
        shell, closer = camshell.open_camera()
    except UnavailableError as error:
        raise StartError(str(error)) from None
    return StorageTransport(
        LiveSession(shell.wrap), shell, camshell.Guard(allow), closer
    )


def other_usb_mode() -> int | None:
    """Return the product id of an Olympus camera on USB that is not in Storage mode, or None."""
    try:
        import libusb_package
        import usb.core
    except ImportError:
        return None
    try:
        backend = libusb_package.get_libusb1_backend()
        found = usb.core.find(find_all=True, idVendor=camshell.VID, backend=backend)
        products = [int(dev.idProduct) for dev in found or ()]
    except OSError:
        return None
    if not products or camshell.PID in products:
        return None
    return products[0]


class Slot:
    """A ``Transport`` that passes each call to the link in ``link``, or refuses while no camera is connected: the
    page's controls hold one slot while the command reconnects after a pulled cable."""

    def __init__(self) -> None:
        """Start with no link."""
        self.link: Transport | None = None

    def _now(self) -> Transport:
        """The link.

        Raises:
            UnavailableError: when no camera is connected.
        """
        if self.link is None:
            raise UnavailableError("the camera is not connected: plug it in")
        return self.link

    def peek(self, address: int, length: int) -> bytes:
        """As the link's."""
        return self._now().peek(address, length)

    def live(self, parameter: int) -> int:
        """As the link's."""
        return self._now().live(parameter)

    def has_op(self, code: int) -> bool:
        """As the link's."""
        return self._now().has_op(code)

    def shell(self, line: str) -> str:
        """As the link's."""
        return self._now().shell(line)

    def close(self) -> None:
        """Close the link, if any."""
        if self.link is not None:
            self.link.close()
            self.link = None
