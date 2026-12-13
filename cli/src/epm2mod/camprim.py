"""Layer 1 of the camera API: one typed function per camera operation or memory word, over a ``camlink.Transport``.

A primitive sends one thing and parses its answer. Before it sends, it checks the allow-list and nothing else: a
shell line against ``camshell.Guard`` (the allow-list and the never-send list), a USB operation against
``allowed_op`` (peek's range, live's parameters, the read operations of ``camlink.READ_OPS``). A refusal raises
``PermissionError`` and sends nothing. A primitive never reads the camera's state first and never waits. The rules of when a primitive may be
sent are in layer 2 (``camrecipes``).
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from enum import IntEnum
from typing import Literal

from collections.abc import Sequence

from .camlink import (
    FOLDER,
    LIVE,
    LIVE_PARAMETERS,
    OBJSYNC,
    OK,
    PEEK,
    READ_OPS,
    Transport,
    parse_events,
    peek_allowed,
)
from .errors import UnavailableError

#: The card runner's copy of the GUI state (u16; the log-menu state block 0xBE4FD040 + 86, set at each change of
#: state; in every usb-tools build). V camera, MTP runs 2026-12-12.
GUI_STATE = 0xBE4FD096
#: The word that MediaCtrl::isMediaWriting reads: 1 from RecordController's MEDIA_ACCESS_STARTED (0x7EA78D8F) to
#: its FINISHED (0x7EA78D22), while the camera writes a photo (uncached view of 0x602B0D08). V camera mflag1
#: 2026-12-12: 1 from +0.014 s to +1.255 s after a full press.
MEDIA_WRITING = 0xA02B0D08
#: The PTP event of a new object.
OBJECT_ADDED = 0x4002
#: GetPartialObject's piece: 1 MiB (``camlink.READ_MAX``).
CHUNK = 0x100000


class Key(IntEnum):
    """The key codes of ``ui key skey`` that the camera layers send (``keys`` in the allow-list)."""

    SHUTTER_HALF = 256
    SHUTTER_FULL = 257
    #: The movie key: a press in GUI state 0x5100 or 0x5300 starts or stops a recording (camera 2026-12-11); a press
    #: on the USB screen froze the camera (camera log 2026-12-11-usb-tools-2 on feat/usb-live-view).
    MOVIE = 4617


def allowed_op(code: int, params: Sequence[int]) -> bool:
    """Return True if the USB operation may be sent: peek in its range, live with a known parameter, a read op with
    its parameter count. No other operation is ever sent."""
    if code == PEEK:
        return len(params) == 2 and peek_allowed(params[0], params[1])
    if code == LIVE:
        return len(params) == 1 and params[0] in LIVE_PARAMETERS
    return code in READ_OPS and len(params) == READ_OPS[code]


def _check(code: int, params: Sequence[int]) -> None:
    """Refuse an operation outside ``allowed_op``.

    Raises:
        PermissionError: always for such an operation; nothing is sent.
    """
    if not allowed_op(code, params):
        raise PermissionError(f"0x{code:04X} {[hex(p) for p in params]} is not allowed")


def _read(link: Transport, code: int, params: list[int]) -> tuple[int, bytes]:
    """Send one read op after the check.

    Raises:
        PermissionError: the op is not allowed; nothing was sent.
    """
    _check(code, params)
    return link.read(code, params)


def _ok(link: Transport, code: int, params: list[int]) -> bytes:
    """Send one read op and return its data.

    Raises:
        PermissionError: the op is not allowed; nothing was sent.
        UnavailableError: when the camera does not answer 0x2001.
    """
    answer, data = _read(link, code, params)
    if answer != OK:
        raise UnavailableError(f"0x{code:04X} {params}: response 0x{answer:04X}")
    return data


def _array(data: bytes) -> list[int]:
    """A PTP array of 32-bit words: its count, then the words."""
    count = struct.unpack_from("<I", data)[0]
    return list(struct.unpack_from(f"<{count}I", data, 4))


def peek(link: Transport, address: int, length: int) -> bytes:
    """Return ``length`` bytes of camera RAM from ``address``.

    Args:
        link: The open camera link.
        address: An even address in the uncached view 0x80000000-0xBFFFFFFF.
        length: 1 byte to 2 MiB, ending by 0xC0000000.

    Returns:
        The bytes.

    Raises:
        PermissionError: the range is outside peek's; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> peek(link, 0xA02B0D08, 4)
        b'\\x00\\x00\\x00\\x00'

    Camera:
        0x9484 peek (usb-tools-1 and later), 28.6 MB/s over MTP (camera 2026-12-11).
    """
    _check(PEEK, [address, length])
    return link.peek(address, length)


def shell(link: Transport, line: str) -> str:
    """Run one shell line that the allow-list allows; return its console text.

    Args:
        link: The open camera link; over MTP, live must hold our session.
        line: The line.

    Returns:
        The console text.

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> shell(link, "pwr level")
        'Level : 00000064'

    Camera:
        0x902B sub-op 15 and 0x902A sub-op 47 (camera 2026-12-07); over MTP with usb-tools-5 and later.
    """
    why = link.guard.check(line)
    if why:
        raise PermissionError(f"{line!r} is refused: {why}")
    answer = link.shell(line)
    link.guard.learn(line, answer)
    return answer


def peek_u16(link: Transport, address: int) -> int:
    """Return the 16-bit word of camera RAM at ``address``.

    Args:
        link: The open camera link.
        address: An even address in the uncached view 0x80000000-0xBFFFFFFF.

    Returns:
        The word.

    Raises:
        PermissionError: the address is outside the peek range; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> hex(peek_u16(link, GUI_STATE))
        '0x5300'

    Camera:
        0x9484 peek (usb-tools-1 and later), 28.6 MB/s over MTP (camera 2026-12-11).
    """
    value: int = struct.unpack("<H", peek(link, address, 2))[0]
    return value


def gui_state(link: Transport) -> int:
    """Return the GUI state: which screen the camera shows.

    Args:
        link: The open camera link.

    Returns:
        The 16-bit state: 0x5100 still live view, 0x5101 focusing, 0x5300 live view while shooting for the
        computer, 0x5302 after a shot, 0x6003 the USB screen.

    Raises:
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> hex(gui_state(link))
        '0x5300'

    Camera:
        ``GUI_STATE`` 0xBE4FD096; the values above from the MTP runs of 2026-12-12.
    """
    return peek_u16(link, GUI_STATE)


def media_writing(link: Transport) -> bool:
    """Return True while the camera writes a photo to the card.

    Args:
        link: The open camera link.

    Returns:
        True while MediaCtrl::isMediaWriting's word is not 0.

    Raises:
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> media_writing(link)
        False

    Camera:
        ``MEDIA_WRITING`` 0xA02B0D08; camera mflag1 2026-12-12.
    """
    value: int = struct.unpack("<I", peek(link, MEDIA_WRITING, 4))[0]
    return value != 0


def live(link: Transport, parameter: int) -> int:
    """Send 0x9487 live: open our session, start shooting with the cable in, or end the session.

    Args:
        link: The open camera link.
        parameter: One of ``camlink.LIVE_PARAMETERS``: 1 start shooting, 3 open the session only, 0x200 end it.

    Returns:
        The answer: 0x2001 done, 0x2019 no PC object, 0x201D a parameter the firmware does not know.

    Raises:
        PermissionError: a parameter outside ``camlink.LIVE_PARAMETERS``; nothing was sent.
        UnavailableError: the link failed.

    Example:
        >>> hex(live(link, 1))
        '0x2001'

    Camera:
        usb-tools-5 and later over MTP (camera log 2026-12-12-usb-tools-5 on feat/usb-live-view).
    """
    _check(LIVE, [parameter])
    return link.live(parameter)


def ui_key(link: Transport, key: Key, level: Literal[0, 1]) -> str:
    """Set a key's level as a hand press does (0 pressed, 1 released); return the shell's answer.

    Args:
        link: The open camera link; over MTP, live must hold our session.
        key: The key.
        level: 0 pressed, 1 released.

    Returns:
        The console text (empty for the shutter keys).

    Raises:
        PermissionError: the allow-list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> ui_key(link, Key.SHUTTER_FULL, 0)
        ''

    Camera:
        ``ui key skey 256/257`` (UI_IN emitter 0x7E50A7AC); photos during ``camera live``, camera 2026-12-12.
    """
    return shell(link, f"ui key skey {int(key)} {level}")


def objsync(link: Transport) -> int:
    """Ask the camera to add the card's new files to its MTP object list and send ObjectAdded for each.

    Args:
        link: The open camera link; live must hold our session.

    Returns:
        The answer: 0x2001 done, 0x2019 not now (ask again), 0x2002 the list is too long, 0x2005 a firmware
        without objsync.

    Raises:
        UnavailableError: the link failed.

    Example:
        >>> hex(objsync(link))
        '0x2001'

    Camera:
        0x9489, usb-tools-6: POC tether runs 2 and 3 (2026-12-13). Sent while a photo was saved, it froze the camera
        (camera log 2026-12-12-usb-tools-6): send it only through ``camrecipes.sync_objects``.
    """
    return _read(link, OBJSYNC, [])[0]


def storage_ids(link: Transport) -> list[int]:
    """Return the card's storage ids (GetStorageIDs).

    Args:
        link: The open camera link.

    Returns:
        The ids.

    Raises:
        UnavailableError: the camera did not answer 0x2001.

    Example:
        >>> storage_ids(link)
        [65537]

    Camera:
        Stock PTP 0x1004 over MTP (camera 2026-12-12).
    """
    return _array(_ok(link, 0x1004, []))


def free_bytes(link: Transport) -> int:
    """Return the card's free bytes on every storage (GetStorageInfo).

    Args:
        link: The open camera link.

    Returns:
        The free bytes.

    Raises:
        UnavailableError: the camera did not answer 0x2001.

    Example:
        >>> free_bytes(link)
        1073741824

    Camera:
        Stock PTP 0x1005 over MTP (camera 2026-12-12).
    """
    return sum(
        struct.unpack_from("<Q", _ok(link, 0x1005, [s]), 14)[0]
        for s in storage_ids(link)
    )


def object_handles(link: Transport) -> set[int]:
    """Return every object's handle on every storage (GetObjectHandles, all folders).

    Args:
        link: The open camera link.

    Returns:
        The handles of the camera's object list (over MTP: the files of OpenSession and of each objsync).

    Raises:
        UnavailableError: the camera did not answer 0x2001.

    Example:
        >>> sorted(object_handles(link))
        [1, 2, 3]

    Camera:
        Stock PTP 0x1007 over MTP (camera 2026-12-12).
    """
    return {h for s in storage_ids(link) for h in _array(_ok(link, 0x1007, [s, 0, 0]))}


@dataclass(frozen=True)
class ObjectInfo:
    """One object of the camera's list: its file name, size in bytes, and whether it is a folder."""

    name: str
    size: int
    folder: bool


def object_info(link: Transport, handle: int) -> ObjectInfo:
    """Return an object's name, size and kind (GetObjectInfo).

    Args:
        link: The open camera link.
        handle: The object's handle.

    Returns:
        The ``ObjectInfo``.

    Raises:
        UnavailableError: the camera did not answer 0x2001.

    Example:
        >>> object_info(link, 3)
        ObjectInfo(name='P1010001.JPG', size=5000, folder=False)

    Camera:
        Stock PTP 0x1008 over MTP (camera 2026-12-12).
    """
    data = _ok(link, 0x1008, [handle])
    kind, size = struct.unpack_from("<HxxI", data, 4)
    count = data[52]  # a PTP string: UTF-16 units with the final 0, then the units
    name = data[53 : 53 + 2 * count].decode("utf-16-le").rstrip("\0")
    return ObjectInfo(name, size, kind == FOLDER)


def read_object(link: Transport, handle: int, size: int) -> bytes:
    """Read an object's bytes in pieces of ``CHUNK`` (GetPartialObject); the link is free between pieces.

    Args:
        link: The open camera link.
        handle: The object's handle.
        size: Its size from ``object_info``.

    Returns:
        The bytes; fewer than ``size`` when the camera stopped sending.

    Raises:
        UnavailableError: the camera answered a piece with an error.

    Example:
        >>> len(read_object(link, 3, 5000))
        5000

    Camera:
        Stock PTP 0x101B over MTP; POC tether runs 2 and 3 (2026-12-13).
    """
    out = bytearray()
    while len(out) < size:
        data = _ok(link, 0x101B, [handle, len(out), CHUNK])
        if not data:
            break
        out += data
    return bytes(out)


def added_handles(link: Transport) -> list[int]:
    """Return the handles of the ObjectAdded events the camera sent since the last call.

    Args:
        link: The open camera link.

    Returns:
        The handles, in the order the events came.

    Raises:
        UnavailableError: the link failed.

    Example:
        >>> added_handles(link)
        [5, 6]

    Camera:
        objsync sends ObjectAdded (usb-tools-6, V lab); whether ImageCaptureCore passes them on is unknown.
    """
    return [
        params[0]
        for code, params in parse_events(link.events())
        if code == OBJECT_ADDED and params
    ]


class ReplyError(UnavailableError):
    """An answer that does not parse (exit status 6)."""


def _value(link: Transport, line: str) -> int:
    """Send ``line`` and return the ``value:`` of its answer.

    Raises:
        PermissionError: the allow-list refused the line; nothing was sent.
        ReplyError: the answer holds no ``value:``.
        UnavailableError: the link failed.
    """
    text = shell(link, line)
    found = re.search(r"value:(-?\d+)", text)
    if found is None:
        raise ReplyError(f"{line!r}: no value in the answer {text.strip()!r}")
    return int(found[1])


def get_setting(link: Transport, info: int, stored: bool) -> int:
    """Return a setting's current value, or its stored value (the one a mode change brings back).

    Args:
        link: The open camera link; over MTP, live must hold our session.
        info: The setting's info id (``info_ids`` of the allow-list).
        stored: True for the stored value, False for the current value.

    Returns:
        The value.

    Raises:
        PermissionError: the allow-list refused the line; nothing was sent.
        ReplyError: the answer holds no value.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> get_setting(link, 447, stored=True)
        0

    Camera:
        ``app Get_CameraInfo`` and ``app Get_CameraUserInfo`` (0x7E67F822), camera-1 2026-12-07.
    """
    return _value(link, f"app Get_Camera{'User' if stored else ''}Info {info}")


def set_setting(link: Transport, info: int, value: int, stored: bool) -> int:
    """Write a setting's current value, or its stored value; return the value the camera answered.

    Args:
        link: The open camera link; over MTP, live must hold our session.
        info: The setting's info id (``settings`` of the allow-list).
        value: A value the allow-list lists for it, or one this camera answered earlier on this link.
        stored: True for the stored value, False for the current value.

    Returns:
        The value in the camera's answer.

    Raises:
        PermissionError: the allow-list refused the line or the value; nothing was sent.
        ReplyError: the answer holds no value.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> set_setting(link, 447, 1, stored=True)
        1

    Camera:
        ``app Set_CameraInfo`` and ``app Set_CameraUserInfo`` (0x7E67F882): every value of 6 and 447 in the lab
        (2026-12-07); the release runs' arm scripts on the camera.
    """
    return _value(link, f"app Set_Camera{'User' if stored else ''}Info {info} {value}")
