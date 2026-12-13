"""Layer 0 of the camera API: one checked PTP link to the camera, for every feature that drives it over USB.

``Transport`` is what the layers above use: ``peek`` (camera RAM), ``live`` (the usb-tools operation that opens our
session and starts shooting with the cable in), ``shell`` (one allow-listed shell line), ``read`` (a read-only PTP
operation), ``events`` (the PTP events the camera sent) and ``close``. ``PtpTransport`` does them over any wrap with
``camshell.PtpLink``'s ``request``: today the macOS MTP helper (``macptp.open_mtp``, no root).

``LiveSession`` is the op check: it sends only OpenSession, CloseSession, peek (an even address in the uncached view
0x80000000-0xBFFFFFFF, 1 byte to 2 MiB, as the camera's own check), live (``LIVE_PARAMETERS``) and the operations of
``READ_OPS``, with their parameter counts. Every shell line passes ``camshell.Guard`` first. Nothing else is sent.

The ideas of a memory-read operation and of the status-50 start come from Mark One by Charlie Gleason (MIT,
https://github.com/superhighfives/mark-one); no Mark One code is copied here.
"""

from __future__ import annotations

import contextlib
import struct
import threading
from collections.abc import Callable, Sequence
from typing import Protocol

from . import camshell
from .camshell import CLOSE, OPEN, RESET, Session
from .errors import UnavailableError

#: The PTP operations of the usb-tools builds: peek (usb-tools-1), live (usb-tools-2), objsync (usb-tools-6).
PEEK, LIVE, OBJSYNC = 0x9484, 0x9487, 0x9489
#: live's parameters (firmware ``usb_live_start``, usb-tools-6): 1 or 2 start shooting with the cable in (status 50
#: with that parameter); with ``WRITES_OFF`` the movie a session records stays off the card until CloseSession;
#: ``OPEN_ONLY`` opens our session without shooting; ``END_SESSION`` ends our session (ImageCaptureCore keeps the
#: camera's PTP session open after our client leaves, so CloseSession does not come).
WRITES_OFF, OPEN_ONLY, END_SESSION = 0x100, 3, 0x200
LIVE_PARAMETERS = (1, 2, OPEN_ONLY, 1 | WRITES_OFF, 2 | WRITES_OFF, END_SESSION)
#: The largest peek the camera answers, and the uncached view it reads from.
PEEK_MAX, LOW, HIGH = 0x200000, 0x80000000, 0xC0000000
#: The camera's answers.
OK, NOT_SUPPORTED, BUSY = 0x2001, 0x2005, 0x2019
#: The PTP operations ``read`` sends, and their parameter counts: GetStorageIDs, GetStorageInfo (storage),
#: GetObjectHandles (storage, format, folder), GetObjectInfo (handle), GetPartialObject (handle, offset, most bytes)
#: and objsync. None writes the card; objsync reads it and changes only the camera's object list (V lab, the
#: usb-tools-6 objsync lab runs).
READ_OPS = {0x1004: 0, 0x1005: 1, 0x1007: 3, 0x1008: 1, 0x101B: 3, OBJSYNC: 0}
#: The largest answer ``read`` takes: a card with tens of thousands of objects, or one piece of a file.
READ_MAX = 0x100000
#: The PTP object format of a folder (Association).
FOLDER = 0x3001
#: The firmware the operations need.
BUILD = "usb-tools-6"


class StartError(UnavailableError):
    """A link or a feature that cannot start: one sentence that names the cause and the fix (exit status 6)."""


class Transport(Protocol):
    """What the camera layers ask of a link. Each call is one whole exchange; calls may come from threads."""

    def peek(self, address: int, length: int) -> bytes:
        """Return ``length`` bytes of camera RAM from ``address`` (uncached view, as ``peek_allowed``)."""

    def live(self, parameter: int) -> int:
        """Send 0x9487 live with ``parameter`` (one of ``LIVE_PARAMETERS``); return the camera's answer code."""

    def shell(self, line: str) -> str:
        """Run one allow-listed shell line; return its console text."""

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        """Send one operation of ``READ_OPS``; return the answer code and the data."""

    def events(self) -> bytes:
        """Return the PTP event containers the camera sent since the last call, one after another (empty for a link
        that hears none)."""

    def close(self) -> None:
        """End our session and give the camera back."""


def peek_allowed(address: int, length: int) -> bool:
    """Return True for an even address in the uncached view and 1 byte to ``PEEK_MAX`` that end by ``HIGH``."""
    return (
        address % 2 == 0
        and LOW <= address < HIGH
        and 0 < length <= PEEK_MAX
        and address + length <= HIGH
    )


class LiveSession(Session):
    """An ADJ session that sends only OpenSession, CloseSession, peek, live and ``READ_OPS``, each checked."""

    OPS: dict[int, tuple[int, ...] | None] = {OPEN: None, CLOSE: None}

    def request(
        self,
        code: int,
        params: Sequence[int],
        send: bytes | None = None,
        receive: bool = False,
    ) -> tuple[int, list[int], bytes]:
        """Send one operation after checking it.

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
            return self.wrap.request(code, params, receive=True, limit=READ_MAX)
        return super().request(code, params, send=send, receive=receive)


class PtpTransport:
    """A PTP link: a ``LiveSession`` for peek, live and reads, the shell's ``Session`` for shell lines.

    One lock makes each call one whole exchange, so a stream and a watcher may call from threads.
    """

    def __init__(
        self,
        wrap: camshell.PtpLink,
        guard: camshell.Guard,
        closer: Callable[[], None],
        events: Callable[[], bytes] = lambda: b"",
    ) -> None:
        """Use ``wrap`` for both sessions, ``guard`` for shell lines, ``closer`` to end and ``events`` to hear."""
        self.live_session, self.shell_session = LiveSession(wrap), Session(wrap)
        self.guard, self.closer, self._events = guard, closer, events
        self.lock = threading.Lock()
        #: True while live holds our session: ``close`` then ends it on the camera too (``END_SESSION``).
        self.lived = False
        #: The camera's USB product id, when the link knows it (0x012F: MTP); 0 when not known.
        self.product = 0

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
                f"this camera's firmware has no USB operations: flash the build {BUILD}"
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
        if code == OK:
            self.lived = parameter != END_SESSION
        return code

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

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        """Send one read-only operation (``READ_OPS``)."""
        with self.lock:
            answer, _, data = self.live_session.request(code, params)
        return answer, data

    def events(self) -> bytes:
        """The events the wrap heard (the macOS helper hears them; another wrap none)."""
        with self.lock:
            return self._events()

    def close(self) -> None:
        """End our session on the camera (live ``END_SESSION``, when live ran), then close the link."""
        with self.lock:
            try:
                if self.lived:
                    # a link that is gone raises: the camera ends the session when the cable comes out
                    with contextlib.suppress(UnavailableError, OSError):
                        self.live_session.request(LIVE, [END_SESSION])
            finally:
                self.closer()


def parse_events(raw: bytes) -> list[tuple[int, list[int]]]:
    """Return the code and parameters of each PTP event container in ``raw`` (containers one after another)."""
    out, at = [], 0
    while at + 12 <= len(raw):
        length, _, code = struct.unpack_from("<IHH", raw, at)
        if length < 12 or at + length > len(raw):
            break
        count = (length - 12) // 4
        out.append((code, list(struct.unpack_from(f"<{count}I", raw, at + 12))))
        at += length
    return out
