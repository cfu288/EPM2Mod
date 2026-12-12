"""The camera link of USB live view: what ``epm2mod camera live`` asks of a camera, and the ways to do it.

``Transport`` is what the stream, the readers, the recorder and the page use: ``peek`` (camera RAM), ``live`` (the
operation that starts shooting with the cable in), ``has_op`` (whether the firmware registered an operation),
``shell`` (one allow-listed shell line), ``read`` (a read-only PTP operation: the card's object list) and ``close``.
``PtpTransport`` does them over any PTP link with ``Wrap.request``'s shape: USB mode Storage through the Olympus SCSI
wrapper (``open_storage``, ``camshell.Wrap``; root on macOS, so a developer path there) or USB mode MTP through
ImageCaptureCore on macOS (``macptp.open_mtp``, no root). ``open_link`` picks one by the camera's USB product id.
Another link (Windows Portable Devices, WebUSB) only needs a wrap with ``request``.

``LiveSession`` sends only OpenSession, CloseSession, peek (an even address in the uncached view
0x80000000-0xBFFFFFFF, 1 byte to 2 MiB, as the camera's own check), live (``LIVE_PARAMETERS``) and the read-only
object operations of ``READ_OPS``. The shell's
``Session`` does not allow peek or live, so ``camera run`` scripts and card scripts cannot send them. Every shell
line passes ``camshell.Guard`` first: nothing outside the allow-list is sent.

The ideas of a memory-read operation and of the status-50 start come from Mark One by Charlie Gleason (MIT,
https://github.com/superhighfives/mark-one); no Mark One code is copied here.
"""

from __future__ import annotations

import contextlib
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
#: live's parameter that ends our session (usb-tools-4): over MTP, ImageCaptureCore keeps the camera's PTP session open
#: after our client leaves, so CloseSession, which clears the switches, does not come.
END_SESSION = 0x200
#: live's parameter that opens our session only (usb-tools-6): the shell answers over MTP, and the camera does not
#: switch to shooting.
OPEN_ONLY = 3
LIVE_PARAMETERS = (1, 2, OPEN_ONLY, 1 | WRITES_OFF, 2 | WRITES_OFF, END_SESSION)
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
BUILD = "usb-tools-5"
#: The camera's USB product ids: USB mode Storage (connection types 0 and 5) and MTP.
STORAGE_PRODUCT, MTP_PRODUCT = 0x012E, 0x012F
#: The read-only PTP operations ``read`` sends, and the parameter counts they take: GetStorageIDs, GetStorageInfo,
#: GetObjectHandles (storage, format, folder), GetObjectInfo, GetObject (handle), GetPartialObject (handle,
#: offset, most bytes) and ``OBJSYNC``.
READ_OPS = {0x1004: 0, 0x1005: 1, 0x1007: 3, 0x1008: 1, 0x1009: 1, 0x101B: 3, 0x9489: 0}
#: objsync (usb-tools-6): the camera builds its object list again from the card and sends ObjectAdded for each new
#: object, so a photo taken during the session gets a handle. It reads the card only.
OBJSYNC = 0x9489
#: The largest answer ``read`` takes (a card with tens of thousands of objects; a piece of a photo).
READ_MAX = 0x100000
#: The largest answer of GetObject: a whole photo file (an ORF of the E-PM2 is about 15 MB).
OBJECT_MAX = 0x4000000
#: The PTP object format of a folder (Association).
FOLDER = 0x3001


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

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        """Send one operation of ``READ_OPS``; return the answer code and the data."""

    def events(self) -> tuple[bytes, list[int]]:
        """Return the PTP events the camera sent since the last call (event containers one after another) and the
        PTP handles of the items ImageCaptureCore added to its catalog; a link that hears neither returns both
        empty."""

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
        if code in READ_OPS:
            if len(params) != READ_OPS[code] or send is not None:
                raise PermissionError(f"0x{code:04X} {list(params)} is not allowed")
            limit = OBJECT_MAX if code == 0x1009 else READ_MAX
            return self.wrap.request(code, params, receive=True, limit=limit)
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


class PtpTransport:
    """A PTP link (any wrap): a ``LiveSession`` for peek, live and reads, the shell's ``Session`` for shell lines.

    One lock makes each call one whole exchange, so the page's controls and the stream may call from threads.
    """

    def __init__(
        self,
        live_session: LiveSession,
        shell_session: Session,
        guard: camshell.Guard,
        closer: Any,
    ) -> None:
        """Use the two sessions (on one wrap), ``guard`` for shell lines and ``closer`` to end.

        Every shell line, ``live`` and PTP read first passes ``state`` (``camstate.Preconditions``), read by peek
        just before it is sent; the shell session's own ``run`` (which `camera run` scripts call) is wrapped the
        same way, so no caller can skip it.
        """
        from . import camstate

        self.live_session, self.shell_session = live_session, shell_session
        self.guard, self.closer = guard, closer
        # reentrant: a state check peeks while a shell line holds the lock
        self.lock = threading.RLock()
        #: True once live started shooting: ``close`` then ends the session on the camera too (``END_SESSION``).
        self.lived = False
        self.state = camstate.Preconditions(self.peek)
        run = shell_session.run

        def checked(line: str) -> str:
            """The shell session's ``run``, after the state check.

            Raises:
                PermissionError: when the camera's state does not allow the line (nothing is sent).
            """
            with self.lock:
                why = self.state.check(line)
                if why:
                    raise PermissionError(f"{line!r} is refused now: {why}")
                answer = run(line)
            self.state.sent(line)
            return answer

        setattr(shell_session, "run", checked)

    def _allowed(self, what: str) -> None:
        """Refuse a PTP operation that is not a peek while the camera's state does not allow it.

        Raises:
            PermissionError: with the condition that failed and what was read.
        """
        why = self.state.check(None)
        if why:
            raise PermissionError(f"{what} is refused now: {why}")

    def peek(self, address: int, length: int) -> bytes:
        """Return camera RAM.

        Raises:
            StartError: when the camera has no peek operation.
            UnavailableError: when the camera does not answer 0x2001 with all the bytes.
        """
        with self.lock:
            code, _, data = self.live_session.request(PEEK, [address, length])
        if code == OK and len(data) == length:
            self.state.observe(address, data)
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
        """Send live; return the answer code.

        Raises:
            PermissionError: when the camera's state does not allow it now (nothing is sent).
        """
        with self.lock:
            self._allowed(f"live 0x{parameter:X}")
            code, _, _ = self.live_session.request(LIVE, [parameter])
        if code == OK and parameter != END_SESSION:
            self.lived = True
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
        answer = self.shell_session.run(line)  # with the state check (``__init__``)
        self.guard.learn(line, answer)
        return answer

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        """Send one read-only operation (``READ_OPS``).

        Raises:
            PermissionError: when the camera's state does not allow it now (nothing is sent).
        """
        with self.lock:
            self._allowed(f"0x{code:04X}")
            answer, _, data = self.live_session.request(code, params)
        return answer, data

    def events(self) -> tuple[bytes, list[int]]:
        """Ask the wrap for the events, when it hears them (the macOS helper); else none."""
        ask = getattr(self.live_session.wrap, "events", None)
        if ask is None:
            return b"", []
        with self.lock:
            answer: tuple[bytes, list[int]] = ask()
        return answer

    def close(self) -> None:
        """End our session on the camera (live ``END_SESSION``, when live ran), then close the link's session."""
        with self.lock:
            try:
                if self.lived:
                    # a firmware before usb-tools-4 answers 0x201D; a link that is gone raises; the state may refuse
                    # it (the camera saves a photo): go on in every case, the link's session is closed below
                    with contextlib.suppress(
                        UnavailableError, OSError, PermissionError
                    ):
                        self._allowed("live 0x200 (the end of our session)")
                        self.live_session.request(LIVE, [END_SESSION])
            finally:
                self.closer()


def open_link(allow: camshell.AllowList, transport: str = "auto") -> PtpTransport:
    """Open the camera over ``transport``: "storage", "mtp", or "auto" (MTP when the camera's USB product id is
    ``MTP_PRODUCT``, and on macOS when no USB backend can tell).

    Raises:
        StartError: with the cause and the fix.
    """
    from . import macptp

    if resolve(transport) == "mtp":
        return macptp.open_mtp(allow)
    return open_storage(allow)


def resolve(transport: str) -> str:
    """``transport``, with "auto" made "mtp" or "storage" by the camera's USB product id (``open_link``)."""
    if transport != "auto":
        return transport
    product = usb_product()
    mtp = product == MTP_PRODUCT or (product is None and sys.platform == "darwin")
    return "mtp" if mtp else "storage"


def open_shell(allow: camshell.AllowList, transport: str = "auto") -> PtpTransport:
    """Open the camera for shell lines (``camera run``, ``camera snapshot``).

    Over MTP the firmware passes 0x902B and 0x902A to the shell only while our session holds live (usb-tools-5:
    `live_on`, set by live 1, 2, 0x101 or 0x102), so this sends live 0x101 first: the camera starts shooting with
    the cable in, with the movie card writes off; ``close`` ends it (live 0x200). usb-tools-5 has no live parameter
    that opens the session without shooting.

    Raises:
        StartError: as ``open_link``, or when live does not answer 0x2001.
    """
    transport = resolve(transport)
    link = open_link(allow, transport)
    if transport == "mtp":
        code = link.live(1 | WRITES_OFF)
        if code != OK:
            link.close()
            raise StartError(
                f"live answered 0x{code:04X}, so the camera's shell stays closed over MTP: flash {BUILD} or later"
            )
    return link


def open_storage(allow: camshell.AllowList) -> PtpTransport:
    """Open the camera over USB mode Storage.

    Raises:
        StartError: with the cause and the fix, when no camera answers in Storage mode.
    """
    if sys.platform == "darwin" and os.geteuid() != 0:
        raise StartError(
            "on macOS the camera's Storage mode needs root, which makes it a developer-only path: unplug the "
            "camera, plug it in again and choose MTP on its USB screen"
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
    return PtpTransport(LiveSession(shell.wrap), shell, camshell.Guard(allow), closer)


def usb_product() -> int | None:
    """Return the USB product id of the Olympus camera on USB, or None (none there, or no USB backend)."""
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
    if STORAGE_PRODUCT in products:
        return STORAGE_PRODUCT
    return products[0] if products else None


def other_usb_mode() -> int | None:
    """Return the product id of an Olympus camera on USB that is not in Storage mode, or None."""
    product = usb_product()
    return None if product in (None, STORAGE_PRODUCT) else product


def _ask(link: Transport, code: int, params: Sequence[int]) -> bytes:
    """One read; its data.

    Raises:
        UnavailableError: when the camera does not answer with 0x2001.
    """
    answer, data = link.read(code, params)
    if answer != OK:
        raise UnavailableError(f"0x{code:04X} {list(params)}: response 0x{answer:04X}")
    return data


def _words(data: bytes) -> list[int]:
    """A PTP array of 32-bit words: its count, then the words."""
    return list(struct.unpack_from(f"<{struct.unpack_from('<I', data)[0]}I", data, 4))


def storages(link: Transport) -> list[int]:
    """The card's storage ids (GetStorageIDs)."""
    return _words(_ask(link, 0x1004, []))


def object_handles(link: Transport) -> set[int]:
    """Every object's handle on every storage (GetObjectHandles with folder 0; 0xFFFFFFFF is the root only)."""
    return {h for s in storages(link) for h in _words(_ask(link, 0x1007, [s, 0, 0]))}


def object_info(link: Transport, handle: int) -> tuple[str, int, int]:
    """An object's name, size and format (GetObjectInfo)."""
    name, size, kind, _ = _info(_ask(link, 0x1008, [handle]))
    return name, size, kind


def _info(data: bytes) -> tuple[str, int, int, int]:
    """An ObjectInfo dataset's file name, size, format and parent handle."""
    kind, size = struct.unpack_from("<HxxI", data, 4)
    parent = struct.unpack_from("<I", data, 38)[0]
    n = data[
        52
    ]  # a PTP string: a count of UTF-16 units with the final 0, then the units
    name = data[53 : 53 + 2 * n].decode("utf-16-le").rstrip("\0")
    return name, size, kind, parent


def free_bytes(link: Transport) -> int:
    """The card's free bytes on every storage (GetStorageInfo)."""
    return sum(
        struct.unpack_from("<Q", _ask(link, 0x1005, [s]), 14)[0] for s in storages(link)
    )


def card_files(link: Transport) -> dict[str, Any]:
    """The card through PTP: its free bytes and each object's path and size (GetStorageIDs, GetStorageInfo,
    GetObjectHandles, GetObjectInfo), for a link that cannot mount the card (MTP).

    Raises:
        UnavailableError: when the camera does not answer an operation with 0x2001.
    """
    free = 0
    objects: dict[int, tuple[str, int, int]] = {}  # handle -> (name, size, parent)
    for storage in storages(link):
        free += struct.unpack_from("<Q", _ask(link, 0x1005, [storage]), 14)[0]
        for handle in _words(_ask(link, 0x1007, [storage, 0, 0])):
            name, size, kind, parent = _info(_ask(link, 0x1008, [handle]))
            objects[handle] = (name, -1 if kind == FOLDER else size, parent)

    def path(handle: int) -> str:
        """The object's path from the card's root."""
        parts: list[str] = []
        while handle in objects and len(parts) < 16:
            name, _, handle = objects[handle]
            parts.append(name)
        return "/".join(reversed(parts))

    files = {path(h): size for h, (_, size, _) in objects.items() if size >= 0}
    return {"free": free, "files": dict(sorted(files.items()))}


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

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        """As the link's."""
        return self._now().read(code, params)

    def events(self) -> tuple[bytes, list[int]]:
        """As the link's."""
        return self._now().events()

    def shell(self, line: str) -> str:
        """As the link's."""
        return self._now().shell(line)

    def close(self) -> None:
        """Close the link, if any."""
        if self.link is not None:
            self.link.close()
            self.link = None
