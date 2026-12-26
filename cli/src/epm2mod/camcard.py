"""Write a file to the camera's card over the USB cable in MTP mode (usb-card-write, webcam-9 and later).

The camera writes the file itself, through its own file system, with the vendor operation 0x948B cardwrite: mode 1
opens a path, mode 2 sends the next bytes, mode 3 closes the file, mode 4 removes a file. The camera takes only
the paths of its allow-list (``PATHS``), so the card never needs USB mode Storage and the computer never writes the
card's file system.
"""

from __future__ import annotations

import contextlib
import re
from collections.abc import Callable

from . import camshell
from .errors import UnavailableError

#: The operation and its modes.
CARD_WRITE, OPEN, DATA, CLOSE, REMOVE = 0x948B, 1, 2, 3, 4
#: The answers.
OK, GENERAL_ERROR, BAD_PARAMETER = 0x2001, 0x2002, 0x201D
#: The card paths the camera's allow-list takes, relative to the card's top folder: the update file, the look pack, a
#: card runner script and the LUT check's test RAW in a picture folder.
PATHS = re.compile(
    r"DCOLYMP/E1019999\.BIN|EPM2LOOK\.BIN|EPM2CMD\.BIN|DCIM/\d{3}[^/\\]{5}/LUTC9999\.ORF"
)
#: The close's data: one byte, which the camera reads and drops. 0x948B always has a data phase, and the Mac helper
#: sends none for empty data, so the camera waited about 60 s for it before it closed (camera 2026-12-23, task 061).
CLOSE_DATA = b"\0"
#: The bytes sent per operation: the piece size the stock update upload uses (0x9119).
PIECE = 0xF800
#: Where a build with card writes registers 0x948B: the first instruction of the stock MTP operation table's builder
#: that ``gen/usb-card-write`` replaces with a call of its own code, and that code's first instruction, `mov 0x948B,d0`.
#: A test checks both against every build description.
HOOK, CALL, REGISTERS = 0x7F089987, 0xDD, bytes.fromhex("fccc8b940000")
#: From an address of the firmware's code to its uncached view, which peek reads.
UNCACHED = 0x40000000


class CardWriteError(UnavailableError):
    """The camera did not write the file: the message names the cause and what to do."""


def camera_path(name: str) -> str:
    """Return the camera's path of the card file ``name`` (``DCOLYMP/E1019999.BIN`` -> ``C:\\DCOLYMP\\E1019999.BIN``).

    Raises:
        CardWriteError: the camera does not take that path.
    """
    if not PATHS.fullmatch(name):
        raise CardWriteError(
            f"the camera does not write {name} over USB (it writes {PATHS.pattern})"
        )
    return "C:\\" + name.replace("/", "\\")


def can_write(peek: Callable[[int, int], bytes]) -> bool:
    """Return True when the camera's firmware registers 0x948B.

    The check reads the firmware's code. The label does not say it: a release carries its own date. Sending 0x948B to
    find out may stall the link of a build without it, because the operation has a data phase.

    Raises:
        StartError: the firmware has no peek operation.
        UnavailableError: the link failed.
    """

    def code(address: int, length: int) -> bytes:
        """Read code at any address: peek takes only even ones."""
        odd = address & 1
        return peek(address - odd + UNCACHED, length + odd)[odd:]

    call = code(HOOK, 5)
    if call[0] != CALL:
        return False
    target = HOOK + int.from_bytes(call[1:], "little", signed=True)
    return code(target, len(REGISTERS)) == REGISTERS


def write_file(
    link: camshell.PtpLink, name: str, data: bytes, piece: int = PIECE
) -> None:
    """Write ``data`` as the card file ``name`` (a path of ``PATHS``): open, the data in pieces, close.

    The caller checks ``can_write`` first. An open replaces a file of that name. Ctrl-C and SIGTERM wait until the file is
    closed.

    Raises:
        CardWriteError: the path is not one the camera takes, or the camera answered an error (no card, a locked or
            full card): nothing of the old file is left then.
        UnavailableError: the link failed.
    """
    path = camera_path(name)

    def send(mode: int, payload: bytes, what: str) -> list[int]:
        """Send one mode with its data; return the answer's parameters, or raise ``CardWriteError``."""
        code, params, _ = link.request(CARD_WRITE, [mode], send=payload)
        if code == OK:
            return params
        cause = {
            BAD_PARAMETER: "the camera refused it",
            GENERAL_ERROR: "the card is missing, locked or full",
        }.get(code, f"answer 0x{code:04X}")
        raise CardWriteError(f"{name}: {what}: {cause}")

    # a signal waits until the file is closed: between two operations it would leave the file open on the camera
    with camshell.deferred_signals():
        opened = False
        try:
            send(OPEN, path.encode("ascii"), "open")
            opened = True
            for start in range(0, len(data), piece):
                written = send(DATA, data[start : start + piece], "write")
                if written and written[0] != min(start + piece, len(data)):
                    raise CardWriteError(
                        f"{name}: the camera wrote {written[0]} bytes, not {start + piece}"
                    )
        except BaseException as error:  # the camera would keep the file open
            if opened or not isinstance(
                error, CardWriteError
            ):  # a refused open opened nothing
                with contextlib.suppress(UnavailableError):
                    send(CLOSE, CLOSE_DATA, "close")
            raise
        done = send(CLOSE, CLOSE_DATA, "close")
    if done and done[0] != len(data):
        raise CardWriteError(f"{name}: the camera wrote {done[0]} of {len(data)} bytes")


def remove(link: camshell.PtpLink, name: str) -> bool:
    """Remove the card file ``name`` (a path of ``PATHS``) through the camera.

    The caller checks ``can_write`` first.

    Returns:
        True when the card has no such file now (removed, or there was none), False when the camera's file system
        refused (a locked card).

    Raises:
        CardWriteError: the path is not one the camera takes.
        UnavailableError: the link failed.
    """
    code, _, _ = link.request(
        CARD_WRITE, [REMOVE], send=camera_path(name).encode("ascii")
    )
    if code == BAD_PARAMETER:
        raise CardWriteError(f"{name}: remove: the camera refused it")
    return code == OK
