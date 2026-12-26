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
from typing import Any, Literal, TypeVar

from collections.abc import Callable, Sequence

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
from . import flashlock
from .errors import UnavailableError

F = TypeVar("F", bound=Callable[..., Any])
#: The primitive of each allow-list line (``the allow-list`` ``lines``), and arguments that the allow-list
#: accepts for it (the tests send them to a fake link): one function per entry, no entry without one.
LINES: dict[str, tuple[Callable[..., Any], tuple[Any, ...]]] = {}


def primitive_of(entry: str, sample: tuple[Any, ...]) -> Callable[[F], F]:
    """Register the decorated function as the primitive of the allow-list line ``entry``."""

    def register(fn: F) -> F:
        """Keep ``fn`` in ``LINES``."""
        LINES[entry] = (fn, sample)
        return fn

    return register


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

    OK = 4
    UP = 5
    DOWN = 6
    LEFT = 7
    RIGHT = 8
    FN = 11
    MENU = 137
    #: The playback key, its own allow-list entry (not in ``keys``): opens playback on the last picture (GUI 0x3000).
    PLAYBACK = 135
    INFO = 4613
    SHUTTER_HALF = 256
    SHUTTER_FULL = 257
    #: The movie key: a press in GUI state 0x5100 or 0x5300 starts or stops a recording (camera 2026-12-11); a press
    #: on the USB screen froze the camera (camera log 2026-12-11-usb-tools-2 on feat/usb-live-view).
    MOVIE = 4617


#: DeleteObject (stock PTP): removes one file from the card; ``delete_object`` refuses a folder. The only operation that
#: changes the card; layer 2 sends it only for an empty movie file (``camrecipes``), as the POC did on the camera
#: 2026-12-13 (50 deleted).
DELETE_OBJECT = 0x100B
#: usb-tools-9's nolimit, only while the card writes are off and our session is open: mode 0 lifts the recorder's frame
#: limit. Its modes 1 and 2 are never sent (see ``nolimit``).
NOLIMIT = 0x948A
#: usb-screen's wake request (webcam-10): no parameters, no data. The firmware lights the screen and starts the
#: Backlit LCD timer again (gen/usb-screen/scrn.s, W_OP).
SCREEN_WAKE = 0x948C


def allowed_op(code: int, params: Sequence[int]) -> bool:
    """Return True if the USB operation may be sent: peek in its range, live with a known parameter, DeleteObject
    with one handle, a read op with its parameter count. No other operation is ever sent.
    """
    if code == PEEK:
        return len(params) == 2 and peek_allowed(params[0], params[1])
    if code == LIVE:
        return len(params) == 1 and params[0] in LIVE_PARAMETERS
    if code == DELETE_OBJECT:
        return len(params) == 1
    if code == NOLIMIT:
        return list(params) == [0, 0, 0]
    if code == SCREEN_WAKE:
        return not params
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
        parameter: One of ``camlink.LIVE_PARAMETERS``: 1 start shooting, 0x101 the same for a webcam (no movie on the
            card; from webcam-16 only this one keeps the camera's screen off), 3 open the session only, 0x200 end it.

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


@primitive_of("ui key skey <skey> <bit>", (Key.OK, 1))
@primitive_of("ui key skey 135 <bit>", (Key.PLAYBACK, 1))
@primitive_of("ui key skey 256 <bit>", (Key.SHUTTER_HALF, 1))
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


@primitive_of("ui key skey 135 <bit>", (1,))
def ui_key_playback(link: Transport, level: Literal[0, 1]) -> str:
    """Set the playback key's level as a hand press does (0 pressed, 1 released); return the shell's answer.

    Args:
        link: The open camera link; over MTP, live must hold our session.
        level: 0 pressed, 1 released.

    Returns:
        The console text.

    Raises:
        PermissionError: the allow-list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> ui_key_playback(link, 1)
        ''

    Camera:
        The card runner sent these lines and the camera opened playback (regression-shipped.src step ABK, camera
        2026-12-10). Over the cable it opens playback with the camera's print screen over it (webcam-7, webcam-15 and
        webcam-17, screen copies of 2026-12-14 to 2026-12-26), or the USB screen (080 and 081, 2026-12-26).
    """
    return shell(link, f"ui key skey 135 {level}")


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


def camera_serial(link: Transport) -> str:
    """Return the camera body's serial number (GetDeviceInfo), so that what this computer keeps of one camera is
    never used on another.

    Args:
        link: The open camera link.

    Returns:
        The serial, or "" when it is not known: no answer, an error answer, an empty serial or only zeros. A caller
        keeps nothing for such a camera, and a link that failed shows at its next call.

    Example:
        >>> camera_serial(link)
        'ABC123456'

    Camera:
        V code: stock PTP 0x1001 (0x7F0934AB) ends with the string that 0x7F095A5A copies from parameter 253, 5 arrays
        after the fourth field. That it equals the serial of the USB descriptor is inferred.
    """
    try:
        data = _ok(link, 0x1001, [])
    except UnavailableError:
        return ""

    def text(at: int) -> tuple[str, int]:
        """The PTP string at ``at`` (a count of UTF-16 units with the final 0, then the units), and its end."""
        end = at + 1 + 2 * data[at]
        return data[at + 1 : end].decode("utf-16-le", "replace").rstrip("\0"), end

    try:
        at = text(8)[1] + 2  # after the versions, the extension's text and the mode
        for _ in range(5):  # operations, events, properties, capture and image formats
            at += 4 + 2 * int(struct.unpack_from("<I", data, at)[0])
        for _ in range(3):  # manufacturer, model, version
            at = text(at)[1]
        serial = text(at)[0].strip()
    except (IndexError, struct.error):
        return ""
    return serial if serial.strip("0") else ""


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


def screen_wake(link: Transport) -> int:
    """Turn the camera's screen on as a button press does (0x948C, usb-screen); return the camera's answer.

    Args:
        link: The open camera link in USB mode MTP.

    Returns:
        0x2001: the firmware lights the screen at its next tick (500 ms) and starts the Backlit LCD timer again;
        0x2005: a firmware without the operation.

    Raises:
        UnavailableError: the link failed.

    Example:
        >>> hex(screen_wake(link))
        '0x2001'

    Camera:
        webcam-14: from the USB screen the wake lit the screen (camera 056, SCR3). In a session: V lab only
        (gen/usb-screen/lab.mjs).
    """
    return _read(link, SCREEN_WAKE, [])[0]


def nolimit(link: Transport) -> int:
    """Lift a writes-off recording's frame limit (0x948A mode 0, usb-tools-9); return the camera's answer.

    Modes 1 and 2 of the operation (the muxer's sample tables) are not sent: their writes do not last on the camera,
    whose muxer keeps the counts in CPU 1's data cache (camera 2026-12-13, webcam-2).

    Args:
        link: The open camera link; live must hold our session with the card writes off.

    Returns:
        0x2001: the limit is now 7,158,278 frames; 0x2019: nothing stored (card writes on, or no session); 0x2005: a
        firmware without the operation.

    Raises:
        UnavailableError: the link failed.

    Example:
        >>> hex(nolimit(link))
        '0x2001'

    Camera:
        webcam-2, 2026-12-13: answer 0x2001, the frame limit read back 7,158,278.
    """
    return _read(link, NOLIMIT, [0, 0, 0])[0]


def delete_object(link: Transport, handle: int) -> int:
    """Delete one file from the card (DeleteObject); return the camera's answer. A folder is refused.

    Args:
        link: The open camera link.
        handle: The object's handle (``object_handles``).

    Returns:
        The answer: 0x2001 deleted, else the PTP response code (nothing deleted).

    Raises:
        PermissionError: the object is a folder; nothing is deleted. DeleteObject on the new folder 103OLYMP took
            the 130 JPEGs in it off the card (camera run 042, 2026-12-17).
        UnavailableError: the link failed, or GetObjectInfo was not answered 0x2001.

    Example:
        >>> hex(delete_object(link, 0x51))
        '0x2001'

    Camera:
        Stock PTP 0x100B over MTP: the POC deleted 50 empty movie files and kept the 2 real ones (camera
        2026-12-13, card read in Storage mode afterwards).
    """
    if object_info(link, handle).folder:
        raise PermissionError(
            f"object 0x{handle:X} is a folder: a folder is never deleted"
        )
    return _read(link, DELETE_OBJECT, [handle])[0]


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


def _value(text: str) -> int:
    """Return the ``value:`` of a settings answer.

    Raises:
        ReplyError: the answer holds no ``value:``.
    """
    found = re.search(r"value:(-?\d+)", text)
    if found is None:
        raise ReplyError(f"no value in the answer {text.strip()!r}")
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
    return _value(
        (app_get_camerauserinfo if stored else app_get_camerainfo)(link, info)
    )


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
    return _value(
        (app_set_camerauserinfo if stored else app_set_camerainfo)(link, info, value)
    )


# --- one primitive per allow-list line (the allow-list `lines`); `ui key skey` is ``ui_key`` above. The
# screen-grab lines (`file memdump EPM2S<grab>...`) have none: card scripts send them (the cable runner over MTP).


@primitive_of("app evstat <keyword>", (33559045,))
def app_evstat(link: Transport, keyword: int) -> str:
    """Posts any event word to the application's event entry; the GUI's key path uses the same entry (``app evstat
    <keyword>``).

    Use: Press or release one key by its event word, for keys `app key` has no letter for (the movie key, the
    shutter halves)

    Args:
        link: The open camera link; over MTP, live must hold our session.
        keyword: hex, no 0x; 0x0200xxxx (press) or 0x0201xxxx (release) of a key in `keys`.

    Returns:
        The console text: nothing (an empty answer)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app evstat 2001205
        (an empty answer)

    Camera:
        V code; V lab 2026-12-07: the press and release word of every key of `keys` reached 0x7E880F0C and gave the
        prompt back (class KEY; example from lab 2026-12-07).
    """
    return shell(link, f"app evstat {keyword:x}")


@primitive_of("app show dbglvl", ())
def app_show_dbglvl(link: Transport) -> str:
    """Shows the application's serial debug level (`app dbglvl` sets it) (``app show dbglvl``).

    Use: Check the debug level before reading a trace

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `debuglevel=` and the level in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app show dbglvl
        debuglevel=00000000

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, "app show dbglvl")


@primitive_of("app show exec", ())
def app_show_exec(link: Transport) -> str:
    """Shows the application's function-execution slots and their semaphores (``app show exec``).

    Use: See whether the application is busy with a request after an action

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: 127 slots (`flag`, `funcno`, `packet_addr`), then the semaphore states

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app show exec
        [0]flag=0, funcno=25[0x00000071], packet_addr=00000000
        [1]flag=0, funcno=35[0x0000009e], packet_addr=00000000
        [2]flag=0, funcno=15[0x00000022], packet_addr=00000000

    Camera:
        V lab (class READ; example from camera 2026-12-07).
    """
    return shell(link, "app show exec")


@primitive_of("app show imdfunc", ())
def app_show_imdfunc(link: Transport) -> str:
    """unknown (``app show imdfunc``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: the last request index, 127 slots (`flag`, `req_qname`, `com`, `packet_addr`), then the
        semaphore states

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app show imdfunc
        imdfunc last point-> 00000011
        [0]flag=0, req_qname=0x00000000, com=0, packet_addr=00000000
        [1]flag=0, req_qname=0x0000000a, com=3, packet_addr=604629C4

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, "app show imdfunc")


@primitive_of("app show hist", ())
def app_show_hist(link: Transport) -> str:
    """Shows the application's debug history (``app show hist``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: a header line; it was empty on the camera and in the lab

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app show hist
        -- app debug history --

    Camera:
        V lab (class READ; example from camera 2026-12-07).
    """
    return shell(link, "app show hist")


@primitive_of("app show evque", ())
def app_show_evque(link: Transport) -> str:
    """Shows the application's event queue: 300 slots and the last event words (``app show evque``).

    Use: See which events the application received last, after a key or a setting change

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: the queue's addresses, size and count, then each slot's event word (about 5 KiB)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app show evque
        -- api_eventque --
        state event list 0x605a01f8
         start: 0x605a0ac0 281

    Camera:
        V lab; V lab 2026-12-07 s10 (fresh boot): 5,276 B of console text, card writes 0 (class READ; example from
        camera 2026-12-07).
    """
    return shell(link, "app show evque")


@primitive_of("app Get_CameraInfo <info>", (6,))
def app_get_camerainfo(link: Transport, info: int) -> str:
    """Reads a setting's current value through the getter the GUI uses (0x7E67F822) (``app Get_CameraInfo <info>``).

    Use: Read one setting by its info id before and after an action

    Args:
        link: The open camera link; over MTP, live must hold our session.
        info: decimal; one of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists.

    Returns:
        The console text: `value:` and the value in decimal

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app Get_CameraInfo 6
        value:0

    Camera:
        V lab; V camera 2026-12-07 (camera-1: info 6) (class READ; example from camera 2026-12-07).
    """
    return shell(link, f"app Get_CameraInfo {info}")


@primitive_of("app Get_CameraUserInfo <info>", (6,))
def app_get_camerauserinfo(link: Transport, info: int) -> str:
    """Reads a setting's stored (user) value, the one a mode change brings back (``app Get_CameraUserInfo <info>``).

    Use: Check that a setting will survive a mode change

    Args:
        link: The open camera link; over MTP, live must hold our session.
        info: decimal; one of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists.

    Returns:
        The console text: `value:` and the value in decimal

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app Get_CameraUserInfo 6
        value:0

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, f"app Get_CameraUserInfo {info}")


@primitive_of("app Set_CameraInfo <setting>", (447, 0))
def app_set_camerainfo(link: Transport, info: int, value: int) -> str:
    """Writes a setting's current value through the setter the GUI calls (0x7E67F882) (``app Set_CameraInfo
    <setting>``).

    Use: Set ISO or Debug Log for a test, then set it back. Alone the value is lost at the next mode change

    Args:
        link: The open camera link; over MTP, live must hold our session.
        info: decimal; an id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture
            Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card
            runner's row, Load Looks, USB Mode).
        value: decimal; a value of `settings` for that id, or one this camera answered to a Get earlier in the
            run (signed: the camera answered -85 for setting 2); no leading zeros.

    Returns:
        The console text: `value:` and the new value

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app Set_CameraInfo 6 1536
        value:1536

    Camera:
        V lab 2026-12-07: every value of `settings` for 6 and 447, set and read back in both stores; V camera 2026-12-07 for Set_CameraInfo 6 1536
        (camera-1); V lab 2026-12-08 (iso-low-4, the P state): ids 111 (2, 100), 363, 406, 414-424, 469, 448
        and 449 (0, 1), each value set and read back in both stores (experiments/2026-12-07-sdk-
        api/results/uses/settings-2026-12-08/), and the GUI writing 111 100 and 363 1 (Picture Mode ART1),
        111 101 and 363 0 (ART2), 406 1 (ART BKT On) and 414 0 (ART BKT, Pop Art Off) in a menu diff of the
        701 user values; V lab 2026-12-08
        (runner-2, by the card runner's set operation, which calls the same setter): ids 2 (0, 170), 9 (0,
        1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1) and 111 (101), each set in both stores and read
        back, kept by a Myset, and the camera started again with them stored; 2 170, 85 31, 384 2 and 385 1
        are values the GUI wrote by keys; V lab
        2026-12-08 (armed-1, Disable IBIS, typed on the lab's console in the PC sub-app after a plug): 448 2
        set and read back in both stores, kept by the power-off of a pull, and the camera started again with
        it stored, started one run at its first live view and read 1 in both stores after it; with 448 = 2
        the row shows no value and its picker opens on Off; 82 0 and 82 255 set and read back in both
        stores, the camera started again with 82 = 0 stored, and a plug then went to Storage with no
        selection screen. On a camera: not
        run (class SETTING; example from camera 2026-12-07).
    """
    return shell(link, f"app Set_CameraInfo {info} {value}")


@primitive_of("app Set_CameraUserInfo <setting>", (447, 0))
def app_set_camerauserinfo(link: Transport, info: int, value: int) -> str:
    """Writes a setting's stored (user) value; the GUI writes both values on a change (``app Set_CameraUserInfo
    <setting>``).

    Use: Together with `app Set_CameraInfo`, to make a change act like a menu change

    Args:
        link: The open camera link; over MTP, live must hold our session.
        info: decimal; an id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture
            Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card
            runner's row, Load Looks, USB Mode).
        value: decimal; a value of `settings` for that id, or one this camera answered to a Get earlier in the
            run (signed: the camera answered -85 for setting 2); no leading zeros.

    Returns:
        The console text: `value:` and the new value

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app Set_CameraUserInfo 447 1
        value:1

    Camera:
        V lab 2026-12-07: every value of `settings` for 6 and 447, set and read back; V lab 2026-12-08 (iso-low-4, the P state): ids
        111 (2, 100), 363, 406, 414-424, 469, 448 and 449 (0, 1), each value set and read back in both
        stores (experiments/2026-12-07-sdk-api/results/uses/settings-2026-12-08/), and the GUI writing 111
        100 and 363 1 (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART BKT On) and 414 0 (ART BKT,
        Pop Art Off) in a menu diff of the 701 user values; V lab 2026-12-08 (runner-2, by the card runner's set operation, which calls the
        same setter): ids 2 (0, 170), 9 (0, 1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1) and 111
        (101), each set in both stores and read back, kept by a Myset, and the camera started again with
        them stored; 2 170, 85 31, 384 2 and 385 1 are values the GUI wrote by keys; V lab 2026-12-08 (armed-1, Disable
        IBIS, typed on the lab's console in the PC sub-app after a plug): 448 2 set and read back in both
        stores, kept by the power-off of a pull, and the camera started again with it stored, started one
        run at its first live view and read 1 in both stores after it; with 448 = 2 the row shows no value
        and its picker opens on Off; 82 0 and 82 255 set and read back in both stores, the camera started
        again with 82 = 0 stored, and a plug then went to Storage with no selection screen. On a camera: not run (class SETTING;
        example from lab 2026-12-07).
    """
    return shell(link, f"app Set_CameraUserInfo {info} {value}")


@primitive_of("app key o", ())
def app_key_o(link: Transport) -> str:
    """Factory and developer testing of the GUI without hands; the letters are named in the `app` help text (``app key
    o``).

    Use: Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice,
    no change on the monitor)

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: nothing (an empty answer)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app key o
        (an empty answer)

    Camera:
        V lab: same call at 0x7E880F0C as the hand key and the same screen (class KEY; example from lab 2026-12-07).
    """
    return shell(link, "app key o")


@primitive_of("app key u", ())
def app_key_u(link: Transport) -> str:
    """Factory and developer testing of the GUI without hands; the letters are named in the `app` help text (``app key
    u``).

    Use: Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice,
    no change on the monitor)

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: nothing (an empty answer)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app key u
        (an empty answer)

    Camera:
        V lab: same call at 0x7E880F0C as the hand key (class KEY; example from lab 2026-12-07).
    """
    return shell(link, "app key u")


@primitive_of("app key d", ())
def app_key_d(link: Transport) -> str:
    """Factory and developer testing of the GUI without hands; the letters are named in the `app` help text (``app key
    d``).

    Use: Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice,
    no change on the monitor)

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: nothing (an empty answer)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app key d
        (an empty answer)

    Camera:
        V lab: same call at 0x7E880F0C as the hand key (class KEY; example from lab 2026-12-07).
    """
    return shell(link, "app key d")


@primitive_of("app key l", ())
def app_key_l(link: Transport) -> str:
    """Factory and developer testing of the GUI without hands; the letters are named in the `app` help text (``app key
    l``).

    Use: Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice,
    no change on the monitor)

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: nothing (an empty answer)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app key l
        (an empty answer)

    Camera:
        V lab: same call at 0x7E880F0C as the hand key (class KEY; example from lab 2026-12-07).
    """
    return shell(link, "app key l")


@primitive_of("app key r", ())
def app_key_r(link: Transport) -> str:
    """Factory and developer testing of the GUI without hands; the letters are named in the `app` help text (``app key
    r``).

    Use: Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice,
    no change on the monitor)

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: nothing (an empty answer)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app key r
        (an empty answer)

    Camera:
        V lab: same call at 0x7E880F0C as the hand key (class KEY; example from lab 2026-12-07).
    """
    return shell(link, "app key r")


@primitive_of("app key m", ())
def app_key_m(link: Transport) -> str:
    """Factory and developer testing of the GUI without hands; the letters are named in the `app` help text (``app key
    m``).

    Use: Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice,
    no change on the monitor)

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: nothing (an empty answer)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app key m
        (an empty answer)

    Camera:
        V lab: same call at 0x7E880F0C as the hand key and the same screen (class KEY; example from camera
        2026-12-07).
    """
    return shell(link, "app key m")


@primitive_of("app key i", ())
def app_key_i(link: Transport) -> str:
    """Factory and developer testing of the GUI without hands; the letters are named in the `app` help text (``app key
    i``).

    Use: Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice,
    no change on the monitor)

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: nothing (an empty answer)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app key i
        (an empty answer)

    Camera:
        V lab: same call at 0x7E880F0C as the hand key and the same screen (class KEY; example from lab 2026-12-07).
    """
    return shell(link, "app key i")


@primitive_of("app key zd", ())
def app_key_zd(link: Transport) -> str:
    """Factory and developer testing of the GUI without hands; the letters are named in the `app` help text (``app key
    zd``).

    Use: Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice,
    no change on the monitor)

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: nothing (an empty answer)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app key zd
        (an empty answer)

    Camera:
        V lab: same call at 0x7E880F0C as the hand key (class KEY; example from lab 2026-12-07).
    """
    return shell(link, "app key zd")


@primitive_of("app tool getmodeinfo", ())
def app_tool_getmodeinfo(link: Transport) -> str:
    """Dumps every info id as one `@D` row: the id, then five values. 1: the current value (Set_CameraInfo writes it).
    2: the stored value (Set_CameraUserInfo). 3 and 4: the copies in flash of the two banks, one column per id's
    bank: a mode change, power-off and a Myset save copy the stored value there (code: 0x7E706B75), and over the
    cable only `epm2mod camera restore` writes them (lab 2026-12-11: 22 went 1,1,0 to 1,1,1 at power-off; a change from P to A wrote 22's
    stored value into its column 3, and a change from S to P wrote 5, the mode left, into 43's column 3; a Myset
    save moved 22, 109 and 280 in column 3 and 46, 69, 80, 111 and 318 in column 4; camera: guide-shots run 2
    left 22 and 43's column 3 changed after a restore). 5: always 0 so far (``app tool getmodeinfo``).

    Use: The settings snapshot: `epm2mod camera snapshot` sends it. A diff of two dumps names the id a menu action
    changed

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `@S`, 736 `@D` rows, `@E` (about 13 KiB)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app tool getmodeinfo
        @S
        @D0,0,0,0,0,0
        @D1,2,2,2,2,0

    Camera:
        V lab; V lab 2026-12-07 s10 (fresh boot): 13,115 B, 736 ids of console text, card writes 0 (class READ;
        example from camera 2026-12-07).
    """
    return shell(link, "app tool getmodeinfo")


@primitive_of("app tool getmodeconf", ())
def app_tool_getmodeconf(link: Transport) -> str:
    """Prints the mode configuration in the same `@D` form (``app tool getmodeconf``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `@S`, a few `@D` rows, `@E`

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > app tool getmodeconf
        @S
        @D40,0,2
        @D692,25,4

    Camera:
        V lab (class READ; example from camera 2026-12-07).
    """
    return shell(link, "app tool getmodeconf")


@primitive_of("prm getval <num>", ("3505",))
def prm_getval(link: Transport, tag: Literal["3505", "0x0db1"]) -> str:
    """Reads a prm tag, the firmware's store of parameters (``prm getval <num>``).

    Use: Read a parameter the project knows by tag, for example 0x0db1 (the ship flag)

    Args:
        link: The open camera link; over MTP, live must hold our session.
        tag: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval); 3505 or 0x0db1,
            the two tags that ran in the lab.

    Returns:
        The console text: the tag's count and address, then each element in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > prm getval 0x0db1
        Cnt:1(dec), Addr:603B4740(hex)
        -- [0] = 00000000(hex)

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, f"prm getval {tag}")


@primitive_of("prm getval 9954", ())
def prm_getval_dial(link: Transport) -> str:
    """Reads the shooting mode the camera starts in (``prm getval 9954``).

    Use: The settings snapshot: a restore needs it beside the settings table

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: the tag's count and address, then its one element in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > prm getval 9954
        Cnt:1(dec), Addr:604131B0(hex)
        -- [0] = 00000003(hex)

    Camera:
        V lab (class READ; example from lab 2026-12-25).
    """
    return shell(link, "prm getval 9954")


@primitive_of("prm getstr <num>", ("3505",))
def prm_getstr(link: Transport, tag: Literal["3505", "0x0db1"]) -> str:
    """Reads a prm tag as a string (``prm getstr <num>``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.
        tag: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval); 3505 or 0x0db1,
            the two tags that ran in the lab.

    Returns:
        The console text: `str = [` the string `]`

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > prm getstr 3505
        str = []

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, f"prm getstr {tag}")


@primitive_of("prm getval_def <num>", ("3505",))
def prm_getval_def(link: Transport, tag: Literal["3505", "0x0db1"]) -> str:
    """Reads a prm tag's default value (``prm getval_def <num>``).

    Use: Compare a tag with its default

    Args:
        link: The open camera link; over MTP, live must hold our session.
        tag: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval); 3505 or 0x0db1,
            the two tags that ran in the lab.

    Returns:
        The console text: `DV =` and the default in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > prm getval_def 3505
        DV = 00000000

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, f"prm getval_def {tag}")


@primitive_of("prm getstr_def <num>", ("3505",))
def prm_getstr_def(link: Transport, tag: Literal["3505", "0x0db1"]) -> str:
    """Reads a prm tag's default string (``prm getstr_def <num>``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.
        tag: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval); 3505 or 0x0db1,
            the two tags that ran in the lab.

    Returns:
        The console text: `DS = [` the string `]`

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > prm getstr_def 3505
        DS = []

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, f"prm getstr_def {tag}")


@primitive_of("prm getdevice <num>", ("3505",))
def prm_getdevice(link: Transport, tag: Literal["3505", "0x0db1"]) -> str:
    """Reads which store holds a prm tag (CSV, CPRAM, BKRAM, FLASH, EEROM, MODE) (``prm getdevice <num>``).

    Use: Find out whether a tag is kept over power-off before relying on it

    Args:
        link: The open camera link; over MTP, live must hold our session.
        tag: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval); 3505 or 0x0db1,
            the two tags that ran in the lab.

    Returns:
        The console text: `device =` and the store's number

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > prm getdevice 3505
        device = 5

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, f"prm getdevice {tag}")


@primitive_of("prm chkload", ())
def prm_chkload(link: Transport) -> str:
    """Prints the load state of each prm store (``prm chkload``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: one short line per store

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > prm chkload
        FlD
        ElR
        BlD

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, "prm chkload")


@primitive_of("take dbginfo", ())
def take_dbginfo(link: Transport) -> str:
    """Prints the take (capture) sequence's state for the factory (``take dbginfo``).

    Use: Read the capture sequence's state and history after an action

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: blocks `--takeseq--`, `--takerdy--`, `--takepic--`, the record view and live bulb, each a
        list of hex fields (about 1 KiB)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > take dbginfo
        --takeseq--
        state		 00000000
        ev_mask		 00000007

    Camera:
        V lab; V lab 2026-12-07 s10 (fresh boot): 1,066 B of console text, card writes 0 (class READ; example from
        camera 2026-12-07).
    """
    return shell(link, "take dbginfo")


@primitive_of("cam dbginfo", ())
def cam_dbginfo(link: Transport) -> str:
    """Prints the camera (imaging) module's state: status, power count, still phases, frame sync, events and semaphores
    (``cam dbginfo``).

    Use: Read the imaging chain's state after an action

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: one block per source file of the module (`-[cam.c]-`, `-[cam_ev.c]-` ...), about 7 KiB

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > cam dbginfo
        -[cam.c]-------------------
        Status [00](IDLE)
        CAM Power Count [00]

    Camera:
        V lab; V lab 2026-12-07 s10 (fresh boot): 7,161 B of console text, card writes 0 (class READ; example from
        camera 2026-12-07).
    """
    return shell(link, "cam dbginfo")


@primitive_of("cam mem", ())
def cam_mem(link: Transport) -> str:
    """Prints the camera task's memory pools (``cam mem``).

    Use: Read memory-pool use before and after a test

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: the small and the large pool: blocks used, block size, area or bytes used

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > cam mem
         === Small Memory ===
           Used Block          = 136
           Used Block Size     = 128

    Camera:
        V lab 2026-12-07 s10: 361 B, card writes 0 (class READ; example from camera 2026-12-07).
    """
    return shell(link, "cam mem")


@primitive_of("rec dbginfo", ())
def rec_dbginfo(link: Transport) -> str:
    """Prints the record threads and the record task's sub-states (``rec dbginfo``).

    Use: Read whether a picture is still being recorded

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: 30 thread rows (id, address, state), then the main, prepro, image, view, ext, file and
        sound states

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > rec dbginfo
        TH       id     addr     spf1      cid pv fr   resobj ps
        01 00000000 00000000 00000000 00000000  0  0 00000000  0
        02 00000000 00000000 00000000 00000000  0  0 00000000  0

    Camera:
        V lab; V lab 2026-12-07 s10 (fresh boot): 1,937 B of console text, card writes 0 (class READ; example from
        camera 2026-12-07).
    """
    return shell(link, "rec dbginfo")


@primitive_of("play info", ())
def play_info(link: Transport) -> str:
    """Prints the playback frame table (``play info``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: a header and one row per frame (id, position, flag, picture number, names)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > play info
          id    x    y   rx   ry   px   py  flag picno    pname    oname
        0000 0000 0000 0000 0000 0000 0000 60475210 ----     0 -------- --------
        0000 0000 0000 0000 0000 0000 0000 60475210 ----     0 -------- --------

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, "play info")


@primitive_of("play dbglv", ())
def play_dbglv(link: Transport) -> str:
    """Shows the playback debug and dump levels (with arguments it sets them; the tool sends it without) (``play
    dbglv``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `DbgLv:` and `DumpLv:` in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > play dbglv
        DbgLv: 00000000
        DumpLv: 00000000

    Camera:
        V lab (class SHELL; example from lab 2026-12-07).
    """
    return shell(link, "play dbglv")


@primitive_of("lens data lens", ())
def lens_data_lens(link: Transport) -> str:
    """Without a value, lists the lens data blocks the driver keeps (``lens data lens``).

    Use: Only to see the block list. With a value the line is refused: `lens data lens 255` timed out the USB
    session with a lens mounted (camera-3, 2026-12-07)

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: the usage text with the list of block numbers (0 to 33, 255 all)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > lens data lens
        usage:lens data lens [value]
         [value] : 000 : LENS_INFO_STATE
                 : 001 : LENS_INFO_CHARACTER

    Camera:
        V lab 2026-12-07 s10: without a value it prints the usage text and the
        block list; card writes 0 (class READ; example from lab 2026-12-07).
    """
    return shell(link, "lens data lens")


@primitive_of("lens confdata lens", ())
def lens_confdata_lens(link: Transport) -> str:
    """Prints the mounted lens's identity from the lens driver (``lens confdata lens``).

    Use: Read which lens is mounted: id, serial number and lens firmware

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `LENS_INFO_CONFDATA`, then `id`, `serial_number`, `firm_version`; all 0 and empty with no
        lens

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > lens confdata lens
        LENS_INFO_CONFDATA
        id            = 0 0 14 10 0 0
        serial_number = ABCD12345

    Camera:
        V lab; V lab 2026-12-07 s10 adapter too (class READ; example from camera 2026-12-07).
    """
    return shell(link, "lens confdata lens")


@primitive_of("lens confdata adapter", ())
def lens_confdata_adapter(link: Transport) -> str:
    """Prints the lens adapter's identity (``lens confdata adapter``).

    Use: Read whether an adapter is mounted, and which

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `ADAP_INFO_CONFDATA`, then `id`, `serial_number`, `firm_version`

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > lens confdata adapter
        ADAP_INFO_CONFDATA
        id            = 0 0 0 0 0 0
        serial_number =

    Camera:
        V lab 2026-12-07 s10 (class READ; example from camera 2026-12-07).
    """
    return shell(link, "lens confdata adapter")


@primitive_of("lens fcslimitsw", ())
def lens_fcslimitsw(link: Transport) -> str:
    """Prints the focus limit switch state (``lens fcslimitsw``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `FOCUS LIMIT SW :` and the state in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > lens fcslimitsw
        FOCUS LIMIT SW : 00000000

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, "lens fcslimitsw")


@primitive_of("lens llpsw", ())
def lens_llpsw(link: Transport) -> str:
    """Prints the LLPSW state (meaning not known) (``lens llpsw``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `LLPSW :` and the state in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > lens llpsw
        LLPSW : 00000000

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, "lens llpsw")


@primitive_of("lens pow", ())
def lens_pow(link: Transport) -> str:
    """Prints the lens power state (``lens pow``).

    Use: Read whether the lens is powered. On the camera it read 0 with a lens and 1 without

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `LENS POW :` and the state in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > lens pow
        LENS POW : 00000000

    Camera:
        V lab (class READ; example from camera 2026-12-07).
    """
    return shell(link, "lens pow")


@primitive_of("lens polling", ())
def lens_polling(link: Transport) -> str:
    """Prints the lens polling state (``lens polling``).

    Use: Read whether the driver polls the lens. On the camera it read 1 with a lens and 0 without

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `LENS POLLING :` and the state in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > lens polling
        LENS POLLING : 00000001

    Camera:
        V lab (class READ; example from camera 2026-12-07).
    """
    return shell(link, "lens polling")


@primitive_of("exp info", ())
def exp_info(link: Transport) -> str:
    """Prints the exposure task's state (``exp info``).

    Use: Read the exposure state after an action

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `--take_expose--` and `--g_take_expose--` blocks of hex fields

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > exp info
        --take_expose--
        state         00000000
        live_view     00000000

    Camera:
        V lab; V lab 2026-12-07 s10 (fresh boot): 359 B of console text, card writes 0 (class READ; example from
        camera 2026-12-07).
    """
    return shell(link, "exp info")


@primitive_of("ui key okey", ())
def ui_key_okey(link: Transport) -> str:
    """Prints the key matrix state (``ui key okey``).

    Use: Read the raw key and switch levels

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: the event state of a few switches, then the matrix registers in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > ui key okey
        ui_key LpSw event On
        ui_key Powr event On
        ui_key MdDi event ???

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, "ui key okey")


@primitive_of("ui key pwr_fact", ())
def ui_key_pwr_fact(link: Transport) -> str:
    """Prints why the camera powered on (``ui key pwr_fact``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `key_poweron_factor =` and the factor in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > ui key pwr_fact
        key_poweron_factor = 0000000C

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, "ui key pwr_fact")


@primitive_of("pwr vbat", ())
def pwr_vbat(link: Transport) -> str:
    """Prints the battery voltage as raw ADC values (``pwr vbat``).

    Use: Note the battery before a long test

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `vbat16` and `vbat8` in hex (raw ADC, not volts)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > pwr vbat
        vbat16 : 00000334
        vbat8  : 000000CD

    Camera:
        V lab; V lab 2026-12-07 s10 (fresh boot): 55 B of console text, card writes 0 (class READ; example from
        camera 2026-12-07).
    """
    return shell(link, "pwr vbat")


@primitive_of("pwr vac", ())
def pwr_vac(link: Transport) -> str:
    """Prints the AC (external power) voltage as a raw ADC value (``pwr vac``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `vac :` in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > pwr vac
        vac : 00000334

    Camera:
        V lab (class READ; example from camera 2026-12-07).
    """
    return shell(link, "pwr vac")


@primitive_of("pwr tmp", ())
def pwr_tmp(link: Transport) -> str:
    """Prints the temperature sensor's raw ADC value (``pwr tmp``).

    Use: Note the temperature during a long test; `sdk api A27` gives the state the firmware derives

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `tmp :` in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > pwr tmp
        tmp : 000001E0

    Camera:
        V lab; V lab 2026-12-07 s10 (fresh boot): 32 B of console text, card writes 0 (class READ; example from
        camera 2026-12-07).
    """
    return shell(link, "pwr tmp")


@primitive_of("per ccdtemp get-prm", ())
def per_ccdtemp_get_prm(link: Transport) -> str:
    """Prints the image-sensor temperature state, its last raw reading and this body's three thresholds (``per
    ccdtemp get-prm``).

    Use: Read once before a long live-view test: the raw value at which the camera warns and shuts down

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `state`, `temp`, `th lock`, `th warn`, `th attn1` in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > per ccdtemp get-prm
        state   : 00000000
        temp    : 00000200
        th lock : 000000B0
        th warn : 000000C5
        th attn1: 000000DE

    Camera:
        V lab 2026-12-12 (fresh boot): prompt back, app tool getmodeinfo unchanged (class READ; example from lab
        2026-12-12).
    """
    return shell(link, "per ccdtemp get-prm")


@primitive_of("per ccdtemp all-st", ())
def per_ccdtemp_all_st(link: Transport) -> str:
    """Prints the image-sensor temperature state machine: level, last raw reading, flags and events (``per ccdtemp
    all-st``).

    Use: Sample the sensor temperature during a long live-view test

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `state`, `temp`, `exec_flag`, `now_event`, `prev_event`, `return` in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > per ccdtemp all-st
        state     : 00000000
        temp      : 00000200
        exec_flag : 00000000
        now_event : 00000001
        prev_event: 00000000
        return    : 00000000

    Camera:
        V lab 2026-12-12 (fresh boot): prompt back, app tool getmodeinfo unchanged (class READ; example from lab
        2026-12-12).
    """
    return shell(link, "per ccdtemp all-st")


@primitive_of("sc heapshow", ())
def sc_heapshow(link: Transport) -> str:
    """Prints the system heap's three allocation bitmaps: small, middle and large blocks (``sc heapshow``).

    Use: Sample the heap during a long session: the count of set bits in each bitmap, and the longest run of clear bits

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `small_bm[NN]`, `large_bm[NN]` and `middle_bm[NN]` rows of 32-bit words in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > sc heapshow
        small_bm[00]  : 0xffffffc6 0xffffffff 0xffffffff 0xffffffff
        large_bm[00]  : 0x2205360f 0x00000085
        middle_bm[00] : 0xe7e1fffd 0xf823e11e 0xffffffff 0xffffffff

    Camera:
        V lab 2026-12-14 on stock 1.6 and webcam-5: RAM differs from an idle control only as a read line's does and in
        the shell task's stack (class READ; example from lab 2026-12-14).
    """
    return shell(link, "sc heapshow")


@primitive_of("pwr pbhtmp", ())
def pwr_pbhtmp(link: Transport) -> str:
    """Prints the battery holder temperature (``pwr pbhtmp``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `no tmp` on this body

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > pwr pbhtmp
        no tmp

    Camera:
        V lab (class READ; example from camera 2026-12-07).
    """
    return shell(link, "pwr pbhtmp")


@primitive_of("pwr get_src", ())
def pwr_get_src(link: Transport) -> str:
    """Prints the power source (``pwr get_src``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `src :` in hex (0x200 on the camera on battery, 0x100 in the lab)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > pwr get_src
        src : 00000200

    Camera:
        V lab (class READ; example from camera 2026-12-07).
    """
    return shell(link, "pwr get_src")


@primitive_of("pwr level", ())
def pwr_level(link: Transport) -> str:
    """Prints the battery level (``pwr level``).

    Use: Note the battery before a long test

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `Level :` in hex (0x64 = 100)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > pwr level
        Level : 00000064

    Camera:
        V lab; V lab 2026-12-07 s10 (fresh boot): 36 B of console text, card writes 0 (class READ; example from
        camera 2026-12-07).
    """
    return shell(link, "pwr level")


@primitive_of("file pwd", ())
def file_pwd(link: Transport) -> str:
    """Prints the shell's working folder (``file pwd``).

    Use: Check the folder before `file memdump`

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: the device and folder, for example `sd:`

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > file pwd
        sd:

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, "file pwd")


@primitive_of("file cd /", ())
def file_cd(link: Transport) -> str:
    """Changes the shell's working folder (``file cd /``).

    Use: Before `file memdump`, which writes into this folder

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: the new folder

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > file cd /
        sd: /

    Camera:
        V lab; V camera 2026-12-07 (camera-2); only `/` ran, and memdump writes into this folder (class SHELL;
        example from camera 2026-12-07).
    """
    return shell(link, "file cd /")


@primitive_of("prm psave 8", ())
def prm_psave_mode(link: Transport) -> str:
    """Saves the MODE settings bank to flash now, as the power-off save does (``prm psave 8``).

    Use: Developer only: before `file reboot`, so that USB Mode (setting 82) survives the restart

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `[prm]: status=0000` when the bank was saved

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > prm psave 8
        MS. [prm]: status=0000

    Camera:
        V lab 2026-12-14 (82 = 4 kept by a boot from flash alone only with it); V camera 2026-12-14 (usb-switch,
        10 of 10; class FLASH).
    """
    return shell(link, "prm psave 8")


@primitive_of("file reboot", ())
def file_reboot(link: Transport) -> str:
    """Restarts the camera with the cable in, through the firmware's own restart (``file reboot``).

    Use: Developer only: the probe experiments/2026-12-14-usb-reboot/reboot.cam, with the card idle

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text, if the camera answers before it restarts.

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the camera did not answer: expected, it left USB to restart.

    Example:
        > file reboot
        reboot ... (the camera leaves USB)

    Camera:
        V code, V lab 2026-12-08 (stock: 0x7E5C206E, wdt_set_time(1), no prompt); V camera 2026-12-14: the
        camera restarted with the cable in, in the USB Mode saved (usb-switch, 10 of 10; class POWER).
    """
    return shell(link, "file reboot")


@primitive_of("file ls -l", ())
def file_ls_l(link: Transport) -> str:
    """Lists the shell's folder through the camera's file system (``file ls -l``).

    Use: Read the card's files and the newest file name; find EPM2MEM.BIN's cluster after a memdump

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: one row per entry (attributes, cluster, size, date, name), then `status = 0x0000`

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > file ls -l
        attr cluster  size     YYYY/MM/DD HH:MM:SS  name
        0x10        9   262144 2026/11/12  5:59:48  DCIM/
        0x12     2317   262144 2026/ 7/ 7  3:12:24  .SPO/

    Camera:
        V lab (class READ; example from camera 2026-12-07).
    """
    return shell(link, "file ls -l")


@primitive_of("file dbginfo", ())
def file_dbginfo(link: Transport) -> str:
    """Prints the file system's queues, memory blocks and the SD controller's registers (``file dbginfo``).

    Use: Check whether the card is busy (`fileclbk`: `no job`)

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: blocks `fileclbk`, `filemem_*`, `logsec_sem`, `sdphy` (about 1.7 KiB)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > file dbginfo
        ==== fileclbk ====
        no job
        ==== filemem_medium ====

    Camera:
        V lab; V lab 2026-12-07 s10 (fresh boot): 1,773 B of console text, card writes 0 (class READ; example from
        camera 2026-12-07).
    """
    return shell(link, "file dbginfo")


@primitive_of("file rawread <lba>", (0,))
def file_rawread(link: Transport, lba: int) -> str:
    """Prints one 512-byte card sector in hex (``file rawread <lba>``).

    Use: Read a card sector without the computer, for example sector 0

    Args:
        link: The open camera link; over MTP, live must hold our session.
        lba: decimal; a sector number of the card, up to 10 digits; past the card's end the lab answered a
            status code and wrote nothing.

    Returns:
        The console text: `status =`, then 32 rows of 16 bytes in hex and as characters

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > file rawread 0
        status = 0x0000
        0000 | 00 00 00 00 00 00 00 00  00 00 00 00 00 00 00 00
        0010 | 00 00 00 00 00 00 00 00  00 00 00 00 00 00 00 00

    Camera:
        V lab 2026-12-07 s10: LBA 0 (the MBR) and -c 2 0, -c 3334 0; card writes 0 (class READ; example from lab
        2026-12-07).
    """
    return shell(link, f"file rawread {lba}")


@primitive_of("file rawread -c <lba> <sector>", (0, 0))
def file_rawread_c(link: Transport, lba: int, sector: int) -> str:
    """Prints one sector of a cluster in hex (``file rawread -c <lba> <sector>``).

    Use: Read back the file `file memdump` wrote, so the transcript holds the bytes

    Args:
        link: The open camera link; over MTP, live must hold our session.
        lba: decimal; a cluster number, up to 10 digits (from `file ls -l`); past the card's end the lab
            answered a status code or read a sector of the file system, and wrote nothing.
        sector: decimal; 0 to 7: the sectors of a 4096-byte memdump in its cluster (lab: 0 to 7 of EPM2MEM.BIN's
            cluster equal the image).

    Returns:
        The console text: `LBA:`, `status =`, then 32 rows of 16 bytes

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > file rawread -c 46273 0
        LBA: 23821824
        status = 0x0000
        0000 | 45 2d 50 4d 32 20 20 20  20 20 20 20 20 20 20 20  E-PM2

    Camera:
        V lab 2026-12-07 s10 (class READ; example from camera 2026-12-07).
    """
    return shell(link, f"file rawread -c {lba} {sector}")


@primitive_of("file memdump EPM2MEM.BIN <memaddr> <memlen>", (2118258720, 16))
def file_memdump_epm2mem_bin(link: Transport, address: int, length: int) -> str:
    """Writes a range of memory to a card file, for factory debugging (``file memdump EPM2MEM.BIN <memaddr>
    <memlen>``).

    Use: Read memory on the camera: dump, then `file ls -l` and `file rawread -c` to bring the bytes back over USB.
    Once per run

    Args:
        link: The open camera link; over MTP, live must hold our session.
        address: fixed; EPM2MEM.BIN, in the card's root after `file cd /`.
        length: hex, 8 lower-case digits, no 0x; the range must lie in block 0's RAM, 0x7E421020 to 0x7F1A0FE0.

    Returns:
        The console text: `status = 0x0000` when the file was written

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > file memdump EPM2MEM.BIN 7e47b368 256
        status = 0x0000

    Camera:
        V code 0x7E5C3415; V lab 2026-12-07 s10: 256 B of 0x7E47B368 equal the image and lab RAM; a failed write
        (status 0x1418, seen on a second card write in one boot) removed the file of that name (class CARD;
        example from camera 2026-12-07).
    """
    return shell(link, f"file memdump EPM2MEM.BIN {address:08x} {length}")


@primitive_of("mec info", ())
def mec_info(link: Transport) -> str:
    """Prints the shutter mechanism's client, counters and event semaphores (``mec info``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: blocks `--MEC SHUTTER--`, `--MEC PCNT--`, `--MEC SEM--`, `--MEC MONITOR--` (long)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > mec info
        --MEC SHUTTER--
        Shutter Client [0x00]
        --MEC PCNT--

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, "mec info")


@primitive_of("damage get", ())
def damage_get(link: Transport) -> str:
    """Prints the number of damage records the firmware keeps (``damage get``).

    Use: Check whether the camera recorded a fault

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `damage num:` in hex

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > damage get
        damage num: 00000000

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, "damage get")


@primitive_of("res", ())
def res(link: Transport) -> str:
    """Prints the resource modes (``res``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: one row per resource mode and its number

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > res
        RES_MODE_INT_LANG  00000000
        RES_MODE_EXT_LANG  00000001
        RES_MODE_SOUND     00000002

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, "res")


@primitive_of("help", ())
def help(link: Transport) -> str:
    """Lists the 54 command families of the shell (``help``).

    Use: The harmless first line: it proves the USB route works

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `Usr commands:` and the family names

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > help
        Usr commands:
                shell  echo  help  lens  aud  cam  bas  pwr  bc
                take  stbd  per  res  app  usb  prm  flash  rec  file

    Camera:
        V camera (class READ; example from camera 2026-12-07).
    """
    return shell(link, "help")


@primitive_of("echo <word>", ("epm2",))
def echo(link: Transport, word: str) -> str:
    """Prints its argument (``echo <word>``).

    Use: Put a marker into a transcript

    Args:
        link: The open camera link; over MTP, live must hold our session.
        word: text; 1 to 32 letters, digits, `_`, `.` or `-`.

    Returns:
        The console text: the word

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > echo marker
        marker

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, f"echo {word}")


@primitive_of("mcon Get_CameraInfo <info>", (6,))
def mcon_get_camerainfo(link: Transport, info: int) -> str:
    """Reads a setting through the mode controller (``mcon Get_CameraInfo <info>``).

    Use: The same reading as `app Get_CameraInfo`

    Args:
        link: The open camera link; over MTP, live must hold our session.
        info: decimal; one of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists.

    Returns:
        The console text: `value:` and the value

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > mcon Get_CameraInfo 6
        value:0

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, f"mcon Get_CameraInfo {info}")


@primitive_of("mcon if camera_get", ())
def mcon_if_camera_get(link: Transport) -> str:
    """Prints the mode controller's camera state (``mcon if camera_get``).

    Use: unknown

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `value:` (0 in P, 1 after a mode change in the lab)

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > mcon if camera_get
        value:0

    Camera:
        V lab (class READ; example from lab 2026-12-07).
    """
    return shell(link, "mcon if camera_get")


@primitive_of("mcon if camera_get2", ())
def mcon_if_camera_get2(link: Transport) -> str:
    """Prints the shooting mode as the mode controller numbers it (``mcon if camera_get2``).

    Use: Read the shooting mode (1 P, 2 A, 4 M in the lab); `sdk api A21` reads it in the SDK's numbers

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: `value:` and the mode

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > mcon if camera_get2
        value:1

    Camera:
        V lab (class READ; example from camera 2026-12-07).
    """
    return shell(link, "mcon if camera_get2")


@primitive_of("sdk api A11 <bit>", (0,))
def backlight(link: Transport, on: Literal[0, 1]) -> str:
    """Switch the monitor's backlight off or on (``sdk api A11 <bit>``, CameraCommon::ctrlLcdBacklight).

    Use: Switch it off at the start of an unattended USB session to save battery, and on again at its end

    Args:
        link: The open camera link; over MTP, live must hold our session.
        on: 0 off, 1 on.

    Returns:
        The console text: the method's name and its result code

    Raises:
        PermissionError: the allow-list or the never-send list refused the line, or (for 0) a firmware write holds
            the screen lock (``flashlock``); nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > sdk api A11 0
        CameraCommon::ctrlLcdBacklight, 0
        API_SUCCESS

    Camera:
        V lab 2026-12-13 (answers API_SUCCESS; the lab has no backlight). That the light goes off: unknown, camera
        probe in the usb-live-view experiment notes.
    """
    if on:
        return shell(link, "sdk api A11 1")
    with flashlock.free() as free:
        if not free:
            raise PermissionError(
                "a firmware write holds the screen lock: the backlight stays on"
            )
        return shell(link, "sdk api A11 0")


@primitive_of("sdk api A09 8", ())
def start_save_lcd(link: Transport) -> str:
    """Start the Backlit LCD timer for 8 s (``sdk api A09 8``, CameraCommon::startSaveLcd); it writes 8 into setting 161.

    Use: Probe the Backlit LCD timer in a USB state; read setting 161 first and write the read value back after

    Args:
        link: The open camera link; over MTP, live must hold our session.

    Returns:
        The console text: the method's name and its result code

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > sdk api A09 8
        CameraCommon::startSaveLcd, 0
        API_SUCCESS

    Camera:
        V lab 2026-12-18 in the PC sub-app (GUI 0x6003): the save level read 1 after 8.0 s, and a key set it back
        to 0 (the usb-backlight experiment notes). Whether level 1 dims or darkens the screen: unknown until a camera
        run.
    """
    return shell(link, "sdk api A09 8")


@primitive_of("sdk api <query>", ("l01",))
def sdk_api(link: Transport, query: str) -> str:
    """The SDK test wrappers: each calls one method of the camera's API objects and prints the result (``sdk api
    <query>``).

    Use: Read state through the camera's API; see the table of queries

    Args:
        link: The open camera link; over MTP, live must hold our session.
        query: name; one of `sdk_queries` (the table below).

    Returns:
        The console text: the method's name, its result code, the values it returns

    Raises:
        PermissionError: the allow-list or the never-send list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        > sdk api A21
        CameraCommon::getModeDialState, 9
        API_MODE_DIAL_P

    Camera:
        V lab (NOTES 2) (class READ; example from camera 2026-12-07).
    """
    return shell(link, f"sdk api {query}")
