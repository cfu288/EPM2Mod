"""Layer 0 of the camera API: the PTP link to the camera, for every feature that drives it over USB.

``Transport`` is what layer 1 (``camprim``) uses: ``peek`` (camera RAM), ``live`` (the usb-tools operation that opens
our session and starts shooting with the cable in), ``shell`` (one shell line), ``read`` (one PTP operation with a
data phase from the camera), ``events`` (the PTP events the camera sent) and ``close``. ``PtpTransport`` does them
over any wrap with ``camshell.PtpLink``'s ``request``: today the macOS MTP helper (``macptp.open_mtp``, no root).

The link sends what it is given. The allow-list and the never-send list are checked in layer 1, before anything
reaches the link; this module only holds the facts they use (``peek_allowed``, ``LIVE_PARAMETERS``, ``READ_OPS``)
and the link's ``guard``, the per-connection state of the shell's allow-list.

The ideas of a memory-read operation and of the status-50 start come from Mark One by Charlie Gleason (MIT,
https://github.com/superhighfives/mark-one); no Mark One code is copied here.
"""

from __future__ import annotations

import contextlib
import os
import struct
import sys
import threading
from collections.abc import Callable, Iterator, Sequence
from typing import Protocol

from . import camshell
from .camshell import RESET, Session
from .errors import UnavailableError

#: The PTP operations of the usb-tools builds: peek (usb-tools-1), live (usb-tools-2), objsync (usb-tools-6).
PEEK, LIVE, OBJSYNC = camshell.PEEK, 0x9487, 0x9489
#: live's parameters (firmware ``usb_live_start``, usb-tools-6): 1 or 2 start shooting with the cable in (status 50
#: with that parameter); with ``WRITES_OFF`` the movie a session records stays off the card until CloseSession;
#: ``OPEN_ONLY`` opens our session without shooting; ``END_SESSION`` ends our session (ImageCaptureCore keeps the
#: camera's PTP session open after our client leaves, so CloseSession does not come).
WRITES_OFF, OPEN_ONLY, END_SESSION = 0x100, 3, 0x200
LIVE_PARAMETERS = (1, 2, OPEN_ONLY, 1 | WRITES_OFF, 2 | WRITES_OFF, END_SESSION)
#: The card runner's copy of the GUI state (u16; the log-menu state block 0xBE4FD040 + 86, set at each change of
#: state; in every usb-tools build). V camera, MTP runs 2026-12-12.
GUI_STATE = 0xBE4FD096
#: The states of the camera's USB screen.
PC_SCREENS = range(0x6003, 0x6006)
#: The largest peek the camera answers, and the uncached view it reads from.
PEEK_MAX, LOW, HIGH = 0x200000, 0x80000000, 0xC0000000
#: The camera's answers.
OK, NOT_SUPPORTED, BUSY = 0x2001, 0x2005, 0x2019
#: The PTP operations ``read`` sends, and their parameter counts: GetDeviceInfo, GetStorageIDs, GetStorageInfo (storage),
#: GetObjectHandles (storage, format, folder), GetObjectInfo (handle), GetPartialObject (handle, offset, most bytes)
#: and objsync. None writes the card; objsync reads it and changes only the camera's object list (V lab, the
#: usb-tools-6 objsync lab runs).
READ_OPS = {
    0x1001: 0,
    0x1004: 0,
    0x1005: 1,
    0x1007: 3,
    0x1008: 1,
    0x101B: 3,
    OBJSYNC: 0,
}
#: The largest answer ``read`` takes: a card with tens of thousands of objects, or one piece of a file.
READ_MAX = 0x100000
#: The PTP object format of a folder (Association).
FOLDER = 0x3001
#: The firmware the operations need.
BUILD = "usb-tools-6"
#: Olympus's firmware update operations, which ``camrecipes.flash`` sends in its order: GetFirmwareUpdateMode,
#: SendFirmDataInfo, SendObjectSplit (data out), FirmwareCheck, CheckStatus and the write, UpdateInitiate.
#: Stock firmware has them only in USB mode Storage (experiments/2026-11-08-feature-map, section 08).
FIRMUP_MODE, FIRMUP_INFO, FIRMUP_SPLIT, FIRMUP_CHECK, FIRMUP_STATUS, FIRMUP_WRITE = (
    0x911C,
    0x9125,
    0x9119,
    0x9121,
    0x9122,
    0x9123,
)
FIRMUP_OPS = (
    FIRMUP_MODE,
    FIRMUP_INFO,
    FIRMUP_SPLIT,
    FIRMUP_CHECK,
    FIRMUP_STATUS,
    FIRMUP_WRITE,
)


class ScreenLit:
    """The proof that the camera's screen is lit, which the write ``FIRMUP_WRITE`` needs.

    Only ``camflash.screen_lit`` makes one: it holds the screen lock, switched the backlight on and read that it
    is on. A unit test fails when other code makes one or sends the write without it.
    """


class StartError(UnavailableError):
    """A link or a feature that cannot start: one sentence that names the cause and the fix (exit status 6)."""


#: The camera's plug-in, in its order (E-PM2 manual p. 97; the USB screen comes only when the cable goes in while the
#: camera is off, owner 2026-12-12): every sentence that asks for a new connection ends with it.
REPLUG = (
    "unplug the cable, switch the camera off, plug the cable back in, switch "
    "the camera on, and on its USB screen press up or down to MTP, then press OK"
)


class Transport(Protocol):
    """What the camera layers ask of a link. Each call is one whole exchange; calls may come from threads."""

    #: The shell allow-list's state for this connection (values the camera answered), which layer 1 checks.
    guard: camshell.Guard

    def peek(self, address: int, length: int) -> bytes:
        """Return ``length`` bytes of camera RAM from ``address`` (uncached view, as ``peek_allowed``)."""

    def live(self, parameter: int) -> int:
        """Send 0x9487 live with ``parameter`` (one of ``LIVE_PARAMETERS``); return the camera's answer code."""

    def shell(self, line: str) -> str:
        """Run one allow-listed shell line; return its console text."""

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        """Send one PTP operation with no data out (``camprim.allowed_op`` decides which: the reads of ``READ_OPS``
        and DeleteObject, which removes a file from the card); return the answer code and any data in.
        """

    def events(self) -> bytes:
        """Return the PTP event containers the camera sent since the last call, one after another (empty for a link
        that hears none)."""

    def new_session(self) -> None:
        """Close the USB session and open it again on the same link: the camera then reports a new connection."""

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


class PtpTransport:
    """A PTP link: the wrap for peek, live and reads, the shell's ``Session`` for shell lines.

    One lock makes each call one whole exchange, so a stream and a watcher may call from threads.
    """

    def __init__(
        self,
        wrap: camshell.PtpLink,
        guard: camshell.Guard,
        closer: Callable[[], None],
        events: Callable[[], bytes] = lambda: b"",
    ) -> None:
        """Use ``wrap``, ``guard`` (checked by layer 1), ``closer`` to end and ``events`` to hear."""
        self.wrap, self.shell_session = wrap, Session(wrap)
        self.guard, self.closer, self._events = guard, closer, events
        self.lock = threading.Lock()
        self.closed = False
        #: True while live holds our session: ``close`` then ends it on the camera too (``END_SESSION``).
        self.lived = False
        #: True when live ever answered OK on this link, also after ``END_SESSION``.
        self.opened = False
        #: The camera's USB product id, when the link knows it (0x012F: MTP); 0 when not known.
        self.product = 0

    @contextlib.contextmanager
    def _exchange(self) -> Iterator[None]:
        """Hold the lock for one exchange. On Linux, a call on a closed link would claim the camera's USB interface again, and
        the next link would find it busy (camera task 104).

        Raises:
            UnavailableError: the link is closed.
        """
        with self.lock:
            if self.closed:
                raise UnavailableError("this link to the camera is closed")
            yield

    def peek(self, address: int, length: int) -> bytes:
        """Return camera RAM.

        Raises:
            StartError: when the camera has no peek operation.
            UnavailableError: when the camera does not answer 0x2001 with all the bytes.
        """
        with self._exchange():
            code, _, data = self.wrap.request(
                PEEK, [address, length], receive=True, limit=length
            )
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
        with self._exchange():
            code, _, _ = self.wrap.request(LIVE, [parameter])
        if code == OK:
            self.lived, self.opened = parameter != END_SESSION, True
        return code

    def shell(self, line: str) -> str:
        """Run one line; return its console text (``camprim.shell`` checks it first).

        Over MTP the camera answers a shell line only while live holds our session: without it the line stalls both
        bulk endpoints, and every later request fails with a pipe error until a USB port reset (e2e run 2: after
        004 part 2 and after the Myset restore, a first shell line on a new link). So the first line of an MTP link
        that live has not opened sends live ``OPEN_ONLY`` first, which leaves the camera's screen as it is.
        """
        with self._exchange():
            if self.product == camshell.MTP_PID and not self.lived:
                code, _, _ = self.wrap.request(LIVE, [OPEN_ONLY])
                self.lived = self.opened = code == OK
            return self.shell_session.run(line)

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        """Send one operation and receive any data it answers with; ``camprim.allowed_op`` decides which may go
        (the reads and DeleteObject, so it can change the card)."""
        with self._exchange():
            answer, _, data = self.wrap.request(
                code, params, receive=True, limit=READ_MAX
            )
        return answer, data

    def events(self) -> bytes:
        """The events the wrap heard (the macOS helper and the Linux MTP link hear them; the Storage link none)."""
        with self._exchange():
            return self._events()

    def new_session(self) -> None:
        """Send CloseSession and OpenSession, so the camera sends itself the connected event again.

        Raises:
            UnavailableError: the link failed, or the camera did not open the session.

        Camera:
            2027-01-01 (next-release-4, macOS): both answered 0x2001 on the USB screen 0x6005, and live 1 after them
            gave live view.
        """
        with self._exchange():
            self.wrap.request(camshell.CLOSE, [])
            self.lived = self.opened = False
            code, _, _ = self.wrap.request(camshell.OPEN, [1])
        if code != OK:
            raise UnavailableError(f"OpenSession answered 0x{code:04X}: {RESET}")

    def firmup(
        self,
        code: int,
        params: Sequence[int],
        send: bytes | None = None,
        lit: ScreenLit | None = None,
    ) -> tuple[int, list[int]]:
        """Send one firmware update operation; return the answer code and its parameters. The write
        ``FIRMUP_WRITE`` needs ``lit``.

        Raises:
            PermissionError: ``code`` is not one of ``FIRMUP_OPS``, or it is the write without ``lit``; nothing is
                sent.
            UnavailableError: the link failed (after the write the camera leaves USB).
        """
        if code not in FIRMUP_OPS:
            raise PermissionError(f"0x{code:04X} is not a firmware update operation")
        if code == FIRMUP_WRITE and not isinstance(lit, ScreenLit):
            raise PermissionError(
                "the firmware write needs the lit screen (camflash.screen_lit)"
            )
        with self._exchange():
            answer, rparams, _ = self.wrap.request(code, params, send=send, limit=64)
        return answer, rparams

    def close(self) -> None:
        """End our session on the camera (live ``END_SESSION``, when live ran), then close the link.

        Live view goes black when our session ends, with the icons still on, and no key brings it back (camera
        2026-12-28). ``OPEN_ONLY`` does. The USB screen has no picture to lose, so nothing is sent there.
        """
        with self.lock:
            if self.closed:
                return
            self.closed = True
            try:
                # a link that is gone raises: the camera ends the session when the cable comes out
                with contextlib.suppress(UnavailableError, OSError):
                    if self.lived:
                        self.wrap.request(LIVE, [END_SESSION])
                    if self.opened and self.product == camshell.MTP_PID:
                        _, _, gui = self.wrap.request(
                            PEEK, [GUI_STATE, 2], receive=True, limit=2
                        )
                        if int.from_bytes(gui, "little") not in PC_SCREENS:
                            self.wrap.request(LIVE, [OPEN_ONLY])
            finally:
                self.closer()


#: The USB classes a link opens in, and the camera's USB product id in each.
CLASSES = {"storage": camshell.PID, "mtp": camshell.MTP_PID}


def storage_shell() -> bool:
    """Return whether this computer can open a shell in USB mode Storage: macOS needs root (pyusb), others not."""
    return sys.platform != "darwin" or os.geteuid() == 0


def connect(
    allow: camshell.AllowList, mode: str, restart: bool = True
) -> PtpTransport | None:
    """Open the camera in USB mode ``mode`` (``storage`` or ``mtp``) on this computer.

    MTP on macOS goes through the ImageCaptureCore helper (``macptp.open_mtp``, no root); every other link takes the
    USB interface with pyusb (Storage on macOS needs root). ``restart`` False: a busy agent is not restarted
    (``macptp.open_mtp``).

    Returns:
        The link; or None on macOS without root when the camera is on USB as Storage: there it has no shell.

    Raises:
        UnavailableError: no camera in that mode, or the link did not open (its message says what to do).
    """
    if sys.platform == "darwin":
        from . import macptp

        if mode == "mtp":
            return macptp.open_mtp(allow, restart=restart)
        if not storage_shell():
            if macptp.camera_on_usb(camshell.PID):
                return None
            raise UnavailableError("no camera 07b4:012e on USB")
    session, close = camshell.open_camera(mtp=mode == "mtp")
    wrap = session.wrap
    hear = wrap.events if isinstance(wrap, camshell.BulkWrap) else (lambda: b"")
    link = PtpTransport(
        wrap, camshell.Guard(allow, may_grab=mode == "mtp"), close, hear
    )
    link.product = CLASSES[mode]
    return link


def connect_any(allow: camshell.AllowList) -> tuple[str, PtpTransport]:
    """Open the camera in whichever USB mode it is in; return the mode and the link.

    Raises:
        UnavailableError: no camera in either mode; the message holds each mode's reason.
    """
    reasons = []
    for mode in CLASSES:
        try:
            link = connect(allow, mode)
        except UnavailableError as error:
            reasons.append(f"{mode}: {error}")
            continue
        if link is not None:
            return mode, link
        reasons.append(f"{mode}: {camshell.SETUP}")
    raise UnavailableError("no camera link opened. " + " | ".join(reasons))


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
