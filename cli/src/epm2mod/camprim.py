"""Layer 1 of the camera API: one typed function per camera command, firmware operation and memory word.

Each shell function sends one line through ``link.shell``, which the transport's ``camshell.Guard`` checks against
the allow-list (the manifest's ``cam_allow``), and returns the answer parsed. ``@command`` names the allow-list
entries a function sends, and the tests check that each entry has exactly one function. A function that covers
several entries takes the word that differs as a ``Literal``.

The firmware operations are ``peek`` and ``live``. The memory words are the state words that the movie recorder and
the live view read, each with its address. Layer 2 (``camrecipes``) builds proven sequences from these functions.
"""

from __future__ import annotations

import re
import struct
import threading
from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum
from typing import Any, Literal, NamedTuple, NewType, TypeVar, get_args

from .camlink import PEEK_MAX, WRITES_OFF_WORD, Transport
from .camshell import parse_settings
from .errors import UnavailableError

F = TypeVar("F", bound=Callable[..., Any])

#: A setting's id: an info id of ``app Get_CameraInfo`` (column 1 of the settings table), one of ``info_ids`` in
#: the allow-list. The guard checks the id; the type keeps it apart from the value written to it.
InfoId = NewType("InfoId", int)
#: A camera address: RAM in the uncached view (0xA0000000 and up) for ``peek``, or a firmware address (0x7E...) for
#: ``file_memdump``. The link and the guard check which ranges may be read.
Address = NewType("Address", int)

#: allow-list line -> the function that sends it.
COMMANDS: dict[str, Callable[..., Any]] = {}


def command(*lines: str) -> Callable[[F], F]:
    """Register the decorated function as the one that sends the allow-list entries ``lines``.

    Used only inside this module: each shell primitive carries it, and the tests check that every allow-list line
    has exactly one function. You do not call it from feature code.

    Args:
        lines: The allow-list lines (with their ``<placeholders>``) that the decorated function sends.

    Returns:
        The decorator, which returns the function unchanged after it is put in ``COMMANDS``.

    Raises:
        ValueError: an allow-list line that already has a function.

    Example:
        >>> @command("pwr level")
        ... def level(link): ...

    Camera:
        None: a registry in Python; it sends nothing.
    """

    def register(function: F) -> F:
        """Put ``function`` in ``COMMANDS`` under each line."""
        for line in lines:
            if line in COMMANDS:
                raise ValueError(f"{line!r} has two functions")
            COMMANDS[line] = function
        return function

    return register


class ReplyError(UnavailableError):
    """An answer that does not parse, or a read-back that differs from the value written (exit status 6)."""


class Key(IntEnum):
    """The key codes of ``ui key skey`` (``keys`` in the allow-list)."""

    OK = 4
    UP = 5
    DOWN = 6
    LEFT = 7
    RIGHT = 8
    FN = 11
    MENU = 137
    INFO = 4613
    MOVIE = 4617
    SHUTTER_HALF = 256
    SHUTTER_FULL = 257
    #: ON/OFF: its event words go through ``app_evstat`` (``camrecipes.power_off``); ``ui key skey 12`` does
    #: nothing (boot lab 2026-12-12).
    POWER = 12


class LiveMode(IntEnum):
    """The parameters of the live operation 0x9487 (``camlink.LIVE_PARAMETERS``)."""

    SHOOT = 1
    SHOOT_2 = 2
    OPEN_ONLY = 3
    SHOOT_WRITES_OFF = 0x101
    SHOOT_2_WRITES_OFF = 0x102
    END_SESSION = 0x200


@dataclass(frozen=True)
class Dump:
    """A diagnostic answer whose fields are mostly unknown: its lines, as the camera printed them."""

    lines: tuple[str, ...]


def _dump(text: str) -> Dump:
    """The non-empty lines of ``text``."""
    return Dump(tuple(line for line in text.splitlines() if line.strip()))


def _find(pattern: str, text: str, line: str) -> re.Match[str]:
    """The first match of ``pattern`` in the answer ``text`` to ``line``.

    Raises:
        ReplyError: when it does not match.
    """
    match = re.search(pattern, text, re.M)
    if match is None:
        raise ReplyError(
            f"{line!r}: the answer {text.strip()[:200]!r} has no /{pattern}/"
        )
    return match


def _hex(name: str, text: str, line: str) -> int:
    """The hex word after ``name :``, ``name =`` or ``name`` in the answer."""
    return int(
        _find(rf"{re.escape(name)}\s*[:=]?\s*(?:0x)?([0-9A-Fa-f]+)\b", text, line)[1],
        16,
    )


def _value(line: str, link: Transport) -> int:
    """Send ``line`` and return the ``value:`` of its answer."""
    text = link.shell(line)
    return int(_find(r"value:(-?\d+)", text, line)[1])


def _status(text: str, line: str) -> int:
    """The ``status = 0x....`` of a file answer."""
    return int(_find(r"status = 0x([0-9A-Fa-f]{4})", text, line)[1], 16)


# --- app


@command("app evstat <keyword>")
def app_evstat(link: Transport, word: int) -> None:
    """Post an event word to the application (0x0200xxxx press, 0x0201xxxx release of a key in ``Key``).

    Press or release one key by its event word, for keys `app key` has no letter for (the movie key, the shutter
    halves). Prefer ``camrecipes.press_keys`` for keys; never post the ON/OFF words (``camrecipes.power_off``).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        word: 0x0200xxxx (press) or 0x0201xxxx (release) of a key in `keys`.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> app_evstat(link, 0x2001205)

    Camera:
        ``app evstat <keyword>``: Posts any event word through 0x7E880EFF(d1=0) to the app event entry 0x7E880F0C,
        as `app key` does; key words are 0x0200xxxx press, 0x0201xxxx release. Evidence: verified in the firmware
        code; verified in the emulator lab 2026-12-07: the press and release word of every key of `keys` reached
        0x7E880F0C and gave the prompt back.
    """
    link.shell(f"app evstat {word:x}")


@command("app show dbglvl")
def app_show_dbglvl(link: Transport) -> int:
    """The application's serial debug level.

    Check the debug level before reading a trace.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``debuglevel=``: the application's serial debug level; 0 on the camera and in the lab.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> app_show_dbglvl(link)
        0

    Camera:
        ``app show dbglvl``: Prints app state. Evidence: verified in the emulator lab.
    """
    line = "app show dbglvl"
    return int(_find(r"debuglevel=([0-9A-Fa-f]+)", link.shell(line), line)[1], 16)


@command("app show exec", "app show imdfunc", "app show hist", "app show evque")
def app_show(
    link: Transport, what: Literal["exec", "imdfunc", "hist", "evque"]
) -> Dump:
    """The application's execution slots, immediate requests, debug history or event queue.

    See whether the application is busy with a request after an action.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        what: Which line to send: 'exec' sends ``app show exec`` (prints app state); 'imdfunc' sends ``app show
            imdfunc`` (prints app state); 'hist' sends ``app show hist`` (prints app state); 'evque' sends ``app
            show evque`` (prints app state).

    Returns:
        For 'exec': ``[n]``: the slot number. ``flag``: 1 while the slot runs a request (inferred). ``funcno``: the
        function number of the slot's last request; meaning of each number unknown. ``packet_addr``: RAM address of
        the request's packet, 00000000 when none. ``semaphore lines``: the state of each semaphore; meaning unknown.
        For 'imdfunc': ``imdfunc last point->``: index of the last request (inferred). ``[n]``: the slot number.
        ``flag``: 1 while the slot is busy (inferred). ``req_qname``: the request queue's name; meaning unknown.
        ``com``: command code; meaning unknown. ``packet_addr``: RAM address of the request's packet. For 'hist':
        ``-- app debug history --``: header; no entries were seen on the camera or in the lab. For 'evque': ``state
        event list``: address of the queue. ``start, end``: the read and write positions. ``data``: the slot array.
        ``max``: slot count, 0x12c = 300. ``count``: events waiting. ``n 0x...``: one slot each: an event word the
        application received (0x0200xxxx key press, 0x0201xxxx key release).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> app_show(link, 'exec')
        Dump(lines=('[0]flag=0, funcno=25[0x00000071], packet_addr=00000000', '[1]flag=0, funcno=35[0x00 ...

    Camera:
        ``app show exec``: Prints app state. Evidence: verified in the emulator lab. ``app show imdfunc``: Prints
        app state. Evidence: verified in the emulator lab. ``app show hist``: Prints app state. Evidence: verified
        in the emulator lab. ``app show evque``: Prints app state. Evidence: verified in the emulator lab; verified
        in the emulator lab 2026-12-07 s10 (fresh boot): 5,276 B of console text, card writes 0.
    """
    return _dump(link.shell(f"app show {what}"))


@command("app Get_CameraInfo <info>")
def get_camera_info(link: Transport, info: InfoId) -> int:
    """A setting's current value (column 1 of the settings table).

    Read one setting by its info id before and after an action. Prefer ``camrecipes.read_setting``.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        info: One of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists.

    Returns:
        ``value:``: the setting's value; its meaning is in the Settings table of the camera API reference.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> get_camera_info(link, 6)
        0

    Camera:
        ``app Get_CameraInfo <info>``: Reads a setting by the project info id (0x7E67F822). Evidence: verified in
        the emulator lab; verified on the camera 2026-12-07 (camera-1: info 6).
    """
    return _value(f"app Get_CameraInfo {info}", link)


@command("app Get_CameraUserInfo <info>")
def get_camera_user_info(link: Transport, info: InfoId) -> int:
    """A setting's stored value (column 2), the one a mode change brings back.

    Check that a setting will survive a mode change. Prefer ``camrecipes.read_setting`` with ``stored=True``.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        info: One of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists.

    Returns:
        ``value:``: the stored value (column 2 of `app tool getmodeinfo`).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> get_camera_user_info(link, 6)
        0

    Camera:
        ``app Get_CameraUserInfo <info>``: Reads the user-bank value of an info id. Evidence: verified in the
        emulator lab.
    """
    return _value(f"app Get_CameraUserInfo {info}", link)


@command("app Set_CameraInfo <setting>")
def set_camera_info(link: Transport, info: InfoId, value: int) -> int:
    """Write a setting's current value; return the value the camera answered.

    Set ISO or Debug Log for a test, then set it back. Alone the value is lost at the next mode change. Prefer
    ``camrecipes.set_setting``, which writes both values and checks them.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        info: An id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode,
            highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load
            Looks, USB Mode).
        value: A value of `settings` for that id, or one this camera answered to a Get earlier in the run (signed:
            the camera answered -85 for setting 2); no leading zeros.

    Returns:
        ``value:``: the value written, read back from the current value.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> set_camera_info(link, 6, 1536)
        1536

    Camera:
        ``app Set_CameraInfo <setting>``: Writes the current value of a setting by info id through 0x7E67F882; no
        range check (verified in the firmware code). Lab: 6 (ISO) and 447 (Debug Log) read back at once; the GUI
        shows the value when it next draws the item; 447=1 then MENU wrote EPM2LOG.BIN on iso-low-3. Alone it is
        lost at the next mode change (lab: P→A→P gave the old ISO back). Evidence: verified in the emulator lab
        2026-12-07: every value of `settings` for 6 and 447, set and read back in both stores; verified on the
        camera 2026-12-07 for Set_CameraInfo 6 1536 (camera-1); verified in the emulator lab 2026-12-08 (iso-low-4,
        the P state): ids 111 (2, 100), 363, 406, 414-424, 469, 448 and 449 (0, 1), each value set and read back in
        both stores, and the GUI writing 111 100 and 363 1 (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART
        BKT On) and 414 0 (ART BKT, Pop Art Off) in a menu diff of the 701 user values; verified in the emulator lab
        2026-12-08 (runner-2, by the card runner's set operation, which calls the same setter): ids 2 (0, 170), 9
        (0, 1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1) and 111 (101), each set in both stores and read
        back, kept by a Myset, and the camera started again with them stored; 2 170, 85 31, 384 2 and 385 1 are
        values the GUI wrote by keys; verified in the emulator lab 2026-12-08 (armed-1, Disable IBIS, typed on the
        lab's console in the PC sub-app after a plug): 448 2 set and read back in both stores, kept by the power-off
        of a pull, and the camera started again with it stored, started one run at its first live view and read 1 in
        both stores after it; with 448 = 2 the row shows no value and its picker opens on Off; 82 0 and 82 255 set
        and read back in both stores, the camera started again with 82 = 0 stored, and a plug then went to Storage
        with no selection screen. On a camera: not run.
    """
    return _value(f"app Set_CameraInfo {info} {value}", link)


@command("app Set_CameraUserInfo <setting>")
def set_camera_user_info(link: Transport, info: InfoId, value: int) -> int:
    """Write a setting's stored value; return the value the camera answered.

    Together with `app Set_CameraInfo`, to make a change act like a menu change. Prefer ``camrecipes.set_setting``,
    which writes both values and checks them.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        info: An id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode,
            highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load
            Looks, USB Mode).
        value: A value of `settings` for that id, or one this camera answered to a Get earlier in the run (signed:
            the camera answered -85 for setting 2); no leading zeros.

    Returns:
        ``value:``: the value written, read back from the stored value.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> set_camera_user_info(link, 447, 1)
        1

    Camera:
        ``app Set_CameraUserInfo <setting>``: Writes the stored (user) value of the setting; the GUI writes both
        values (lab diff of a live control ISO change), and with both set the ISO survived a mode change. Evidence:
        verified in the emulator lab 2026-12-07: every value of `settings` for 6 and 447, set and read back;
        verified in the emulator lab 2026-12-08 (iso-low-4, the P state): ids 111 (2, 100), 363, 406, 414-424, 469,
        448 and 449 (0, 1), each value set and read back in both stores, and the GUI writing 111 100 and 363 1
        (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART BKT On) and 414 0 (ART BKT, Pop Art Off) in a menu
        diff of the 701 user values; verified in the emulator lab 2026-12-08 (runner-2, by the card runner's set
        operation, which calls the same setter): ids 2 (0, 170), 9 (0, 1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442
        (0, 1) and 111 (101), each set in both stores and read back, kept by a Myset, and the camera started again
        with them stored; 2 170, 85 31, 384 2 and 385 1 are values the GUI wrote by keys; verified in the emulator
        lab 2026-12-08 (armed-1, Disable IBIS, typed on the lab's console in the PC sub-app after a plug): 448 2 set
        and read back in both stores, kept by the power-off of a pull, and the camera started again with it stored,
        started one run at its first live view and read 1 in both stores after it; with 448 = 2 the row shows no
        value and its picker opens on Off; 82 0 and 82 255 set and read back in both stores, the camera started
        again with 82 = 0 stored, and a plug then went to Storage with no selection screen. On a camera: not run.
    """
    return _value(f"app Set_CameraUserInfo {info} {value}", link)


AppKey = Literal["o", "u", "d", "l", "r", "m", "i", "zd"]


@command(*(f"app key {k}" for k in ("o", "u", "d", "l", "r", "m", "i", "zd")))
def app_key(link: Transport, letter: AppKey) -> None:
    """Post one of the application's factory key letters.

    Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no
    change on the monitor).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        letter: Which line to send: 'o' sends ``app key o`` (posts the OK key press and release (key 0x04) through
            0x7E880EFF); 'u' sends ``app key u`` (posts the up key press and release (key 0x05) through 0x7E880EFF);
            'd' sends ``app key d`` (posts the down key press and release (key 0x06) through 0x7E880EFF); 'l' sends
            ``app key l`` (posts the left key press and release (key 0x07) through 0x7E880EFF); 'r' sends ``app key
            r`` (posts the right key press and release (key 0x08) through 0x7E880EFF); 'm' sends ``app key m``
            (posts the MENU key press and release (key 0x89) through 0x7E880EFF); 'i' sends ``app key i`` (posts the
            INFO key press and release (key 0x1205) through 0x7E880EFF); 'zd' sends ``app key zd`` (posts the Fn
            (help: ZOOMDOWN; the SDK table names key 0x0B CUSTOM_KEY) key press and release (key 0x0B) through
            0x7E880EFF).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> app_key(link, 'o')

    Camera:
        ``app key o``: Posts the OK key press and release (key 0x04) through 0x7E880EFF. Evidence: verified in the
        emulator lab: same call at 0x7E880F0C as the hand key and the same screen. ``app key u``: Posts the up key
        press and release (key 0x05) through 0x7E880EFF. Evidence: verified in the emulator lab: same call at
        0x7E880F0C as the hand key. ``app key d``: Posts the down key press and release (key 0x06) through
        0x7E880EFF. Evidence: verified in the emulator lab: same call at 0x7E880F0C as the hand key. ``app key l``:
        Posts the left key press and release (key 0x07) through 0x7E880EFF. Evidence: verified in the emulator lab:
        same call at 0x7E880F0C as the hand key. ``app key r``: Posts the right key press and release (key 0x08)
        through 0x7E880EFF. Evidence: verified in the emulator lab: same call at 0x7E880F0C as the hand key. ``app
        key m``: Posts the MENU key press and release (key 0x89) through 0x7E880EFF. Evidence: verified in the
        emulator lab: same call at 0x7E880F0C as the hand key and the same screen. ``app key i``: Posts the INFO key
        press and release (key 0x1205) through 0x7E880EFF. Evidence: verified in the emulator lab: same call at
        0x7E880F0C as the hand key and the same screen. ``app key zd``: Posts the Fn (help: ZOOMDOWN; the SDK table
        names key 0x0B CUSTOM_KEY) key press and release (key 0x0B) through 0x7E880EFF. Evidence: verified in the
        emulator lab: same call at 0x7E880F0C as the hand key.
    """
    link.shell(f"app key {letter}")


def _table(text: str, line: str) -> dict[InfoId, tuple[int, ...]]:
    """The ``@D<id>,<values>`` rows of a table answer.

    Raises:
        ReplyError: when the answer has no ``@E`` (it was cut).
    """
    if not re.search(r"^@E\s*$", text, re.M):
        raise ReplyError(f"{line!r}: the answer ends before @E (cut or incomplete)")
    return {InfoId(int(k)): tuple(v) for k, v in parse_settings(text).items()}


@command("app tool getmodeinfo")
def getmodeinfo(link: Transport) -> dict[InfoId, tuple[int, ...]]:
    """The settings table: info id -> (current, stored, bank 0, bank 1, unknown).

    The settings snapshot: `epm2mod camera snapshot` sends it. A diff of two dumps names the id a menu action
    changed. Prefer ``camrecipes.snapshot_settings``.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``@S``: start of the table. ``@D<id>``: the info id, 0 to 1034 (736 rows). ``column 1``: current value: what
        the camera uses now; `app Set_CameraInfo` and the menus write it. ``column 2``: stored value: what a mode
        change brings back; `app Set_CameraUserInfo` and the menus write it. ``column 3``: bank 0 copy in flash: a
        bank save (mode change, power-off, Myset save) copies the stored value here for ids that the current mode's
        bank list puts in bank 0. ``column 4``: bank 1 copy in flash: the same for ids in bank 1 (scene, ART and
        some P/A/S/M groups). ``column 5``: always 0 so far; meaning unknown. ``@E``: end of the table; a snapshot
        without it is cut.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> getmodeinfo(link)

    Camera:
        ``app tool getmodeinfo``: Prints @D<id>,<cur>,... for all 736 info ids (about 12 KiB): a settings snapshot.
        Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 13,115 B,
        736 ids of console text, card writes 0.
    """
    line = "app tool getmodeinfo"
    return _table(link.shell(line), line)


@command("app tool getmodeconf")
def getmodeconf(link: Transport) -> dict[InfoId, tuple[int, ...]]:
    """The mode configuration: info id -> two numbers of unknown meaning.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``@S, @E``: start and end. ``@D<id>,<a>,<b>``: an info id and two numbers; meaning unknown (camera: 40,0,2
        and 692,25,4).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> getmodeconf(link)
        {40: (0, 2), 692: (25, 4)}

    Camera:
        ``app tool getmodeconf``: Prints the mode configuration. Evidence: verified in the emulator lab.
    """
    line = "app tool getmodeconf"
    return _table(link.shell(line), line)


# --- prm

PrmTag = Literal["3505", "0x0db1"]


@dataclass(frozen=True)
class PrmValue:
    """A prm tag's value: its element count, its RAM address and its elements."""

    count: int
    address: int
    elements: tuple[int, ...]


@command("prm getval <num>")
def prm_getval(link: Transport, tag: PrmTag) -> PrmValue:
    """Read a prm tag (the firmware's store of parameters).

    Read a parameter the project knows by tag, for example 0x0db1 (the ship flag).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        tag: One of '3505', '0x0db1': 3505 or 0x0db1, the two tags that ran in the lab.

    Returns:
        ``Cnt:``: number of elements of the tag. ``Addr:``: RAM address of the tag's value. ``-- [n] =``: element n
        of the value.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> prm_getval(link, '0x0db1')
        PrmValue(count=1, address=1614497600, elements=(0,))

    Camera:
        ``prm getval <num>``: Reads a prm tag value. Evidence: verified in the emulator lab.
    """
    line = f"prm getval {tag}"
    text = link.shell(line)
    head = _find(r"Cnt:(\d+)\(dec\), Addr:([0-9A-Fa-f]+)", text, line)
    elements = tuple(
        int(m[1], 16) for m in re.finditer(r"-- \[\d+\] = ([0-9A-Fa-f]+)", text)
    )
    return PrmValue(int(head[1]), int(head[2], 16), elements)


@command("prm getstr <num>")
def prm_getstr(link: Transport, tag: PrmTag) -> str:
    """Read a prm tag as a string.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        tag: One of '3505', '0x0db1': 3505 or 0x0db1, the two tags that ran in the lab.

    Returns:
        ``str = [...]``: the tag read as a string; empty for the tags that ran.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> prm_getstr(link, '3505')
        ''

    Camera:
        ``prm getstr <num>``: Reads a prm string. Evidence: verified in the emulator lab.
    """
    line = f"prm getstr {tag}"
    return _find(r"str = \[(.*)\]", link.shell(line), line)[1]


@command("prm getval_def <num>")
def prm_getval_def(link: Transport, tag: PrmTag) -> int:
    """A prm tag's default value.

    Compare a tag with its default.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        tag: One of '3505', '0x0db1': 3505 or 0x0db1, the two tags that ran in the lab.

    Returns:
        ``DV =``: the tag's default value.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> prm_getval_def(link, '3505')
        0

    Camera:
        ``prm getval_def <num>``: Reads a tag default. Evidence: verified in the emulator lab.
    """
    line = f"prm getval_def {tag}"
    return _hex("DV", link.shell(line), line)


@command("prm getstr_def <num>")
def prm_getstr_def(link: Transport, tag: PrmTag) -> str:
    """A prm tag's default string.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        tag: One of '3505', '0x0db1': 3505 or 0x0db1, the two tags that ran in the lab.

    Returns:
        ``DS = [...]``: the tag's default as a string.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> prm_getstr_def(link, '3505')
        ''

    Camera:
        ``prm getstr_def <num>``: Reads a string default. Evidence: verified in the emulator lab.
    """
    line = f"prm getstr_def {tag}"
    return _find(r"DS = \[(.*)\]", link.shell(line), line)[1]


@command("prm getdevice <num>")
def prm_getdevice(link: Transport, tag: PrmTag) -> int:
    """The number of the store that holds a prm tag.

    Find out whether a tag is kept over power-off before relying on it.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        tag: One of '3505', '0x0db1': 3505 or 0x0db1, the two tags that ran in the lab.

    Returns:
        ``device =``: the store that holds the tag (ROM, CPRAM, BKRAM, FLASH, EEROM, MODE; which number is which is
        unknown).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> prm_getdevice(link, '3505')
        5

    Camera:
        ``prm getdevice <num>``: Reads the storage class of a tag. Evidence: verified in the emulator lab.
    """
    line = f"prm getdevice {tag}"
    return int(_find(r"device = (\d+)", link.shell(line), line)[1])


@command("prm chkload")
def prm_chkload(link: Transport) -> tuple[str, ...]:
    """The load code of each prm store (meaning unknown).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``one line per store``: a code per store (FlD, ElR, BlD, MlR on the camera); meaning unknown.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> prm_chkload(link)
        ('FlD', 'ElR', 'BlD', 'MlR')

    Camera:
        ``prm chkload``: Prints the load state of each store. Evidence: verified in the emulator lab.
    """
    return tuple(
        line.strip() for line in link.shell("prm chkload").splitlines() if line.strip()
    )


# --- dumps of the factory debug commands

DumpCommand = Literal[
    "take dbginfo",
    "cam dbginfo",
    "cam mem",
    "rec dbginfo",
    "play info",
    "lens data lens",
    "exp info",
    "ui key okey",
    "file dbginfo",
    "mec info",
]


@command(*get_args(DumpCommand))
def debug_dump(link: Transport, what: DumpCommand) -> Dump:
    """A factory debug dump of a task's state (``take dbginfo``, ``cam mem`` ...).

    Read the capture sequence's state and history after an action.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        what: Which line to send: 'take dbginfo' sends ``take dbginfo`` (prints the take sequence state: state,
            history, takerdy, takepic, recview, live bulb); 'cam dbginfo' sends ``cam dbginfo`` (prints cam module
            state: status, power count, still phases, frame sync); 'cam mem' sends ``cam mem`` (prints the camera
            task memory pools (small and large block use)); 'rec dbginfo' sends ``rec dbginfo`` (prints the record
            threads (id, address, state) and the main, prepro, image, view, ext, file, sound states); 'play info'
            sends ``play info`` (prints the play frame table (id, picture number, names)); 'lens data lens' sends
            ``lens data lens`` (no value: prints the list of values; value 0-255 prints that block of the lens or
            adapter data from the driver's RAM copy (255 all)); 'exp info' sends ``exp info`` (prints take_expose
            state (state, live view, mode, clip, multi)); 'ui key okey' sends ``ui key okey`` (prints key matrix
            state); 'file dbginfo' sends ``file dbginfo`` (prints file system queues (fileclbk jobs: card write
            busy), memory blocks, the SD controller); 'mec info' sends ``mec info`` (prints shutter client,
            counters, event semaphores).

    Returns:
        For 'take dbginfo': ``--takeseq--, --takerdy--, --takepic--, record view, live bulb``: the capture
        sequence's internal state; the meaning of most fields is unknown. For 'cam dbginfo': ``-[file.c]- blocks``:
        the camera module's internal state per source file, for example `Status [00](IDLE)`; most fields unknown.
        For 'cam mem': ``Used Block, Used Block Max Num``: blocks in use now and at most, per pool (Small, Large).
        ``Used Block Size, Used Block Max Size``: block size in use now and at most. ``Area Size / Used Size``: pool
        size (Small) or bytes in use (Large). For 'rec dbginfo': ``TH rows``: the record module's 30 threads; field
        meanings unknown. ``state blocks``: main, prepro, image, view, ext, file and sound states; unknown. For
        'play info': ``id, x, y, rx, ry, px, py``: a playback frame's id and positions. ``flag``: frame flags
        (unknown). ``picno``: picture number. ``pname, oname``: names (unknown). For 'lens data lens': ``usage
        text``: the block numbers 0 to 33 and their names (LENS_INFO_STATE ...); the line with a number is not sent.
        For 'exp info': ``--take_expose--, --g_take_expose--``: exposure state of the capture (state, live_view,
        timer_flag ...); most fields unknown. For 'ui key okey': ``ui_key NAME event``: the state of a switch (LpSw,
        Powr, MdDi, MdaC ...). ``key_matrix_*``: raw key matrix registers. For 'file dbginfo': ``==== name ====
        blocks``: the file system's callback job, memory pools, sector semaphore and SD interface state; field
        meanings mostly unknown. For 'mec info': ``--MEC SHUTTER--, --MEC PCNT--, --MEC SEM--, --MEC MONITOR--``:
        the mechanical shutter driver's state; most fields unknown.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> debug_dump(link, 'take dbginfo')
        Dump(lines=('--takeseq--', 'state\\t\\t 00000000', 'ev_mask\\t\\t 00000007', 'history\\t\\t<14 >14 <19 ...

    Camera:
        ``take dbginfo``: Prints the take sequence state: state, history, takerdy, takepic, recview, live bulb.
        Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 1,066 B of
        console text, card writes 0. ``cam dbginfo``: Prints cam module state: status, power count, still phases,
        frame sync. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh
        boot): 7,161 B of console text, card writes 0. ``cam mem``: Prints the camera task memory pools (small and
        large block use). Evidence: verified in the emulator lab 2026-12-07 s10: 361 B, card writes 0. ``rec
        dbginfo``: Prints the record threads (id, address, state) and the main, prepro, image, view, ext, file,
        sound states. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh
        boot): 1,937 B of console text, card writes 0. ``play info``: Prints the play frame table (id, picture
        number, names). Evidence: verified in the emulator lab. ``lens data lens``: No value: prints the list of
        values; value 0-255 prints that block of the lens or adapter data from the driver's RAM copy (255 all).
        Evidence: verified in the emulator lab 2026-12-07 s10: without a value it prints the usage text and the
        block list; card writes 0. ``exp info``: Prints take_expose state (state, live view, mode, clip, multi).
        Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 359 B of
        console text, card writes 0. ``ui key okey``: Prints key matrix state. Evidence: verified in the emulator
        lab. ``file dbginfo``: Prints file system queues (fileclbk jobs: card write busy), memory blocks, the SD
        controller. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh
        boot): 1,773 B of console text, card writes 0. ``mec info``: Prints shutter client, counters, event
        semaphores. Evidence: verified in the emulator lab.
    """
    return _dump(link.shell(what))


class DebugLevels(NamedTuple):
    """The playback debug levels of ``play dbglv``."""

    debug: int
    dump: int


@command("play dbglv")
def play_dbglv(link: Transport) -> DebugLevels:
    """The playback debug level and dump level.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``DbgLv:``: playback debug level. ``DumpLv:``: playback dump level.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> play_dbglv(link)
        DebugLevels(debug=0, dump=0)

    Camera:
        ``play dbglv``: Without arguments prints the levels; with them sets them. Evidence: verified in the emulator
        lab.
    """
    line = "play dbglv"
    text = link.shell(line)
    return DebugLevels(_hex("DbgLv", text, line), _hex("DumpLv", text, line))


# --- mov

#: The longest a ``mov exec`` line may take: the camera drops a movie command it does not take, and the line then
#: never answers (it answered within 0.6 s on the camera).
LINE_WAIT = 15.0


@dataclass(frozen=True)
class MovReply:
    """The answer to ``mov exec``: the command the movie task took (MOV_CMD_RECORD_START or _END, None when none)
    and the answer's text."""

    command: str | None
    text: str


def timed_shell(link: Transport, line: str, timeout: float) -> str:
    """``link.shell(line)`` from a thread, at most ``timeout`` s.

    Use it for a line that can hang the camera's USB handler, such as ``mov exec``: the call returns or raises after
    ``timeout`` s instead of blocking for ever. For any other line call the primitive.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        line: One allow-list line, sent as is.
        timeout: The longest wait for the answer, in seconds.

    Returns:
        The camera's answer text.

    Raises:
        UnavailableError: no answer in time (the camera answers no USB operation until it is switched off), or as
            the link.
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.

    Example:
        >>> timed_shell(link, "mov exec 1", LINE_WAIT)
        'mov_dbg_exec \\n 00000001\\n...'

    Camera:
        ADJ op 0x902B sub-op 15 (the shell line), from a helper thread. A line that never answered: camera
        2026-12-12, movx2 (``mov exec 1`` 0.3 s after an end).
    """
    result: dict[str, Any] = {}

    def send() -> None:
        """Send the line; keep its answer or its error."""
        try:
            result["answer"] = link.shell(line)
        except BaseException as error:  # handed to this thread
            result["error"] = error

    worker = threading.Thread(target=send, daemon=True)
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        raise UnavailableError(
            f"the camera did not answer {line!r} in {timeout:.0f} s: its shell is blocked; switch the camera "
            "off (pull the battery if it does not switch off), then run again"
        )
    if "error" in result:
        raise result["error"]
    answer: str = result["answer"]
    return answer


@command("mov exec 1", "mov exec 2")
def mov_exec(
    link: Transport, n: Literal[1, 2], timeout: float | None = None
) -> MovReply:
    """Post MOV_CMD_RECORD_START (1) or MOV_CMD_RECORD_END (2) to the movie task, waiting at most ``timeout`` s
    (default ``LINE_WAIT``).

    It does not check the movie task's state: a command sent in a state that does not take it never answers. Use
    ``camrecipes.start_recording`` and ``camrecipes.stop_recording``.

    The movie task's own start and end, below the GUI. Use the recipes: a start sent outside state 2, or an end
    outside state 6 or 10, never answers, and the camera then answers no other USB operation.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        n: 1 sends ``mov exec 1`` (MOV_CMD_RECORD_START); 2 sends ``mov exec 2`` (MOV_CMD_RECORD_END).
        timeout: The longest wait for the answer, in seconds; None for ``LINE_WAIT`` (15 s).

    Returns:
        ``MovReply``: the command the movie task took (MOV_CMD_RECORD_START or MOV_CMD_RECORD_END, None when the
        answer names none) and the answer's text.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> mov_exec(link, 1).command
        'MOV_CMD_RECORD_START'

    Camera:
        ``mov exec`` 0x7E6D1A9B posts the command to MOV_TASK (0x7E6DDA43 at 0x7E6D1B2E) and waits for its answer
        with no time limit (0x7E506A9A). Verified on the camera 2026-12-12: movx1 (start), movx3 (the two ends),
        movx2 (a start 0.3 s after an end never answered).
    """
    text = timed_shell(link, f"mov exec {n}", LINE_WAIT if timeout is None else timeout)
    found = re.search(r"MOV_CMD_RECORD_(?:START|END)", text)
    return MovReply(found[0] if found else None, text)


class ThroughFlags(NamedTuple):
    """The movie live view's flags of ``mov through``."""

    start: int
    running: int


@command("mov through")
def mov_through(link: Transport) -> ThroughFlags:
    """The movie live view's start flag and running flag.

    Read before and during a recording to see which movie task state a recording needs.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``ucStateThroughStart``: the movie live-view start flag; 0 in the lab (no live view).
        ``ucStateThroughNormal``: the movie live-view running flag; 0 in the lab.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> mov_through(link)
        ThroughFlags(start=0, running=0)

    Camera:
        ``mov through``: Prints MOV_TASK's movie live-view flags ucStateThroughStart and ucStateThroughNormal (`mov`
        table 0x7E732784, handler 0x7E6CA89B). Evidence: verified in the emulator lab 2026-12-12 on usb-tools-5:
        answered twice, `app show hist` answered after it, card writes 0.
    """
    line = "mov through"
    text = link.shell(line)
    return ThroughFlags(
        _hex("ucStateThroughStart", text, line),
        _hex("ucStateThroughNormal", text, line),
    )


# --- lens


@dataclass(frozen=True)
class LensInfo:
    """A lens or adapter identity: 6 id numbers (all 0 when none), serial number, firmware (1004 = 1.004)."""

    id: tuple[int, ...]
    serial: str
    firmware: int


@command("lens confdata lens", "lens confdata adapter")
def lens_confdata(link: Transport, part: Literal["lens", "adapter"]) -> LensInfo:
    """The mounted lens's or adapter's identity.

    Read which lens is mounted: id, serial number and lens firmware. Prefer ``camrecipes.read_lens`` for the lens.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        part: Which line to send: 'lens' sends ``lens confdata lens`` (prints configuration data); 'adapter' sends
            ``lens confdata adapter`` (prints the adapter configuration data).

    Returns:
        For 'lens': ``id``: the lens identity; all 0 with no lens. ``serial_number``: the lens serial number; empty
        with no lens. ``firm_version``: the lens firmware, 1004 = 1.004 (inferred). For 'adapter': ``id``: the
        adapter identity; all 0 with none. ``serial_number``: empty with none. ``firm_version``: 0 with none.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> lens_confdata(link, 'lens')
        LensInfo(id=(0, 0, 14, 10, 0, 0), serial='ABJG27304', firmware=1004)

    Camera:
        ``lens confdata lens``: Prints configuration data. Evidence: verified in the emulator lab; verified in the
        emulator lab 2026-12-07 s10 adapter too. ``lens confdata adapter``: Prints the adapter configuration data.
        Evidence: verified in the emulator lab 2026-12-07 s10.
    """
    line = f"lens confdata {part}"
    text = link.shell(line)
    ids = _find(r"^id\s*=\s*([\d ]+)$", text, line)[1].split()
    serial = _find(r"^serial_number\s*=[ \t]*(.*)$", text, line)[1].strip()
    firmware = int(_find(r"^firm_version\s*=\s*(\d+)", text, line)[1])
    return LensInfo(tuple(int(i) for i in ids), serial, firmware)


LensSwitch = Literal["fcslimitsw", "llpsw", "pow", "polling"]
_SWITCH_NAMES = {
    "fcslimitsw": "FOCUS LIMIT SW",
    "llpsw": "LLPSW",
    "pow": "LENS POW",
    "polling": "LENS POLLING",
}


@command("lens fcslimitsw", "lens llpsw", "lens pow", "lens polling")
def lens_switch(link: Transport, name: LensSwitch) -> int:
    """A lens driver word: focus limit switch, LLPSW, lens power or polling (1 while polling).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        name: Which line to send: 'fcslimitsw' sends ``lens fcslimitsw`` (focus limit switch); 'llpsw' sends ``lens
            llpsw`` (LLPSW state); 'pow' sends ``lens pow`` (lens power state); 'polling' sends ``lens polling``
            (polling state).

    Returns:
        For 'fcslimitsw': ``FOCUS LIMIT SW :``: the lens focus limit switch state; values unknown. For 'llpsw':
        ``LLPSW :``: a lens switch state; meaning unknown. For 'pow': ``LENS POW :``: lens power state; 0 seen with
        power on (meaning of values unknown). For 'polling': ``LENS POLLING :``: 1 while the camera polls the lens
        (inferred).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> lens_switch(link, 'fcslimitsw')
        0

    Camera:
        ``lens fcslimitsw``: Focus limit switch. Evidence: verified in the emulator lab. ``lens llpsw``: LLPSW
        state. Evidence: verified in the emulator lab. ``lens pow``: Lens power state. Evidence: verified in the
        emulator lab. ``lens polling``: Polling state. Evidence: verified in the emulator lab.
    """
    line = f"lens {name}"
    return _hex(_SWITCH_NAMES[name], link.shell(line), line)


# --- ui


@dataclass(frozen=True)
class KeyEvent:
    """The answer to ``ui key skey``: the key code posted, the level written (0 pressed, 1 released) and the text."""

    event: int
    state: int
    text: str


@command("ui key skey <skey> <bit>")
def ui_key(link: Transport, key: Key, bit: Literal[0, 1]) -> KeyEvent:
    """Set a key's level in the key task, which posts the event as for a hand press (0 pressed, 1 released).

    The camera's answer to a shutter key is empty; its event and state are then 0.

    The most hand-like key route. Send 0 then 1 for a press and release. Over USB Storage keys did not reach the
    screen (camera-1). Prefer ``camrecipes.press_keys``, ``focus``, ``take_photo`` or ``press_movie_button``.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        key: A key code of `keys` (4 OK ... 137 MENU, 256 shutter half, 257 shutter full); not magnify (10) or
            playback (135).
        bit: One of 0, 1: 0 pressed, 1 released.

    Returns:
        ``event =``: the key code posted (for example 00001205 INFO). ``state =``: the level written: 0 pressed, 1
        released.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> ui_key(link, Key.INFO, 0)
        KeyEvent(event=4613, state=0, text='event = 00001205\\nstate = 00000000')

    Camera:
        ``ui key skey <skey> <bit>``: Sets a key level in UI_IN (0 = pressed): UI_IN then posts the key event
        through its own emitter 0x7E50A7AC, as for a hand press (256 = shutter half, 257 = full, 11 = Fn, 137 =
        MENU, 12 = power). Evidence: verified in the emulator lab 2026-12-07: every key of `keys`, pressed (0) and
        released (1), reached 0x7E880F0C with its event word and gave the prompt back.
    """
    line = f"ui key skey {int(key)} {bit}"
    text = link.shell(line)
    event = re.search(r"event = ([0-9A-Fa-f]+)", text)
    state = re.search(r"state = ([0-9A-Fa-f]+)", text)
    return KeyEvent(
        int(event[1], 16) if event else 0, int(state[1], 16) if state else 0, text
    )


@command("ui key pwr_fact")
def ui_power_factor(link: Transport) -> int:
    """What switched the camera on (0x0C seen over USB; meaning of the values unknown).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``key_poweron_factor =``: what switched the camera on; values unknown (0x0C seen over USB).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> ui_power_factor(link)
        12

    Camera:
        ``ui key pwr_fact``: Prints the power-on factor. Evidence: verified in the emulator lab.
    """
    line = "ui key pwr_fact"
    return _hex("key_poweron_factor", link.shell(line), line)


# --- pwr


class BatteryAdc(NamedTuple):
    """The battery voltage as raw ADC readings (not volts)."""

    adc16: int
    adc8: int


@command("pwr vbat")
def pwr_vbat(link: Transport) -> BatteryAdc:
    """The battery voltage as raw 16-bit and 8-bit ADC readings (not volts).

    Note the battery before a long test. Prefer ``camrecipes.read_battery``.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``vbat16``: battery voltage, raw 16-bit ADC reading, not volts. ``vbat8``: the same as an 8-bit reading.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> pwr_vbat(link)
        BatteryAdc(adc16=820, adc8=205)

    Camera:
        ``pwr vbat``: Battery voltage (ADC). Evidence: verified in the emulator lab; verified in the emulator lab
        2026-12-07 s10 (fresh boot): 55 B of console text, card writes 0.
    """
    line = "pwr vbat"
    text = link.shell(line)
    return BatteryAdc(_hex("vbat16", text, line), _hex("vbat8", text, line))


PwrWord = Literal["vac", "tmp", "get_src", "level"]
_PWR_NAMES = {"vac": "vac", "tmp": "tmp", "get_src": "src", "level": "Level"}


@command("pwr vac", "pwr tmp", "pwr get_src", "pwr level")
def pwr(link: Transport, name: PwrWord) -> int:
    """A power word: ``vac`` and ``tmp`` raw ADC, ``get_src`` the source (0x200 battery), ``level`` percent.

    Prefer ``camrecipes.read_battery``.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        name: Which line to send: 'vac' sends ``pwr vac`` (AC voltage); 'tmp' sends ``pwr tmp`` (temperature ADC);
            'get_src' sends ``pwr get_src`` (power source); 'level' sends ``pwr level`` (battery level).

    Returns:
        For 'vac': ``vac :``: raw ADC reading of the supply; not volts. For 'tmp': ``tmp :``: raw temperature ADC
        reading; unit unknown. For 'get_src': ``src :``: the power source: 0x200 battery (camera), 0x100 in the lab.
        For 'level': ``Level :``: battery level in percent, 0x64 = 100.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> pwr(link, 'vac')
        820

    Camera:
        ``pwr vac``: AC voltage. Evidence: verified in the emulator lab. ``pwr tmp``: Temperature ADC. Evidence:
        verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 32 B of console
        text, card writes 0. ``pwr get_src``: Power source. Evidence: verified in the emulator lab. ``pwr level``:
        Battery level. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh
        boot): 36 B of console text, card writes 0.
    """
    line = f"pwr {name}"
    return _hex(_PWR_NAMES[name], link.shell(line), line)


@command("pwr pbhtmp")
def pwr_pbhtmp(link: Transport) -> int | None:
    """The battery holder temperature; None on this body, which has no such sensor.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``no tmp``: this body has no grip temperature sensor.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> pwr_pbhtmp(link)
        None

    Camera:
        ``pwr pbhtmp``: Battery holder temperature. Evidence: verified in the emulator lab.
    """
    line = "pwr pbhtmp"
    text = link.shell(line)
    return None if "no tmp" in text else _hex("tmp", text, line)


# --- file


@command("file pwd")
def file_pwd(link: Transport) -> str:
    """The shell's working folder, for example ``sd:``.

    Check the folder before `file memdump`.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``device and folder``: for example `sd:`.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> file_pwd(link)
        'sd:'

    Camera:
        ``file pwd``: Prints the shell working folder. Evidence: verified in the emulator lab.
    """
    return link.shell("file pwd").strip()


@command("file cd /")
def file_cd_root(link: Transport) -> str:
    """Change the shell's folder to the card's root; return the new folder (``sd: /``).

    Before `file memdump`, which writes into this folder.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``device and folder``: the new folder, `sd: /`.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> file_cd_root(link)
        'sd: /'

    Camera:
        ``file cd /``: Changes the shell working folder to the card's root. Evidence: verified in the emulator lab;
        verified on the camera 2026-12-07 (camera-2); only `/` ran, and memdump writes into this folder.
    """
    return link.shell("file cd /").strip()


@dataclass(frozen=True)
class FileEntry:
    """A ``file ls -l`` row: FAT attributes, first cluster, size, time and name (``/`` after a folder)."""

    attr: int
    cluster: int
    size: int
    time: str
    name: str


@command("file ls -l")
def file_ls(link: Transport) -> tuple[FileEntry, ...]:
    """The entries of the shell's folder.

    Read the card's files and the newest file name; find EPM2MEM.BIN's cluster after a memdump.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``attr``: FAT attributes: 0x10 folder, 0x20 file, 0x02 hidden. ``cluster``: first cluster (for `file rawread
        -c`). ``size``: file size (folders show the cluster size). ``YYYY/MM/DD HH:MM:SS``: the modification time.
        ``name``: the entry name, `/` after a folder. ``status =``: 0x0000 when the listing worked.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> file_ls(link)
        (FileEntry(attr=16, cluster=9, size=262144, time='2026/11/12  5:59:48', name='DCIM/'), FileEntry ...

    Camera:
        ``file ls -l``: Lists the folder (name, cluster, size, date): the card file count and the last file name.
        Evidence: verified in the emulator lab.
    """
    rows = re.finditer(
        r"^0x([0-9A-Fa-f]{2})\s+(\d+)\s+(\d+)\s+(\d{4}/[ \d]\d/[ \d]\d\s+[ \d]\d:\d\d:\d\d)\s+(\S.*?)\s*$",
        link.shell("file ls -l"),
        re.M,
    )
    return tuple(
        FileEntry(int(m[1], 16), int(m[2]), int(m[3]), m[4], m[5]) for m in rows
    )


@dataclass(frozen=True)
class Sector:
    """A card sector as ``file rawread`` printed it: the status, the sector number (cluster reads) and its bytes."""

    status: int
    lba: int | None
    data: bytes


def _sector(text: str, line: str) -> Sector:
    """Parse a ``file rawread`` answer."""
    lba = re.search(r"LBA: (\d+)", text)
    data = b"".join(
        bytes.fromhex(m[1])
        for m in re.finditer(
            r"^[0-9a-f]{4} \| ((?:[0-9a-f]{2} {1,2}){15}[0-9a-f]{2})", text, re.M
        )
    )
    return Sector(_status(text, line), int(lba[1]) if lba else None, data)


@command("file rawread <lba>")
def file_rawread(link: Transport, lba: int) -> Sector:
    """One 512-byte card sector.

    Read a card sector without the computer, for example sector 0.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        lba: A sector number of the card, up to 10 digits; past the card's end the lab answered a status code and
            wrote nothing.

    Returns:
        ``status =``: 0x0000 when the sector was read. ``32 rows``: the first 512 bytes of the sector.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> file_rawread(link, 0)
        Sector(status=0, lba=None, data=b'\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x ...

    Camera:
        ``file rawread <lba>``: Prints one 512-byte sector in hex, by LBA or by cluster and sector (prints the LBA).
        Evidence: verified in the emulator lab 2026-12-07 s10: LBA 0 (the MBR) and -c 2 0, -c 3334 0; card writes 0.
    """
    line = f"file rawread {lba}"
    return _sector(link.shell(line), line)


@command("file rawread -c <lba> <sector>")
def file_rawread_cluster(link: Transport, cluster: int, sector: int) -> Sector:
    """Sector ``sector`` (0 to 7) of cluster ``cluster``.

    Read back the file `file memdump` wrote, so the transcript holds the bytes. Prefer ``camrecipes.dump_memory``.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        cluster: A cluster number, up to 10 digits (from `file ls -l`); past the card's end the lab answered a
            status code or read a sector of the file system, and wrote nothing.
        sector: 0 to 7: the sectors of a 4096-byte memdump in its cluster (lab: 0 to 7 of EPM2MEM.BIN's cluster
            equal the image).

    Returns:
        ``LBA:``: the sector number of the cluster's sector. ``status =``: 0x0000 when read. ``32 rows``: the 512
        bytes of the sector.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> file_rawread_cluster(link, 0xb4c1, 0)
        Sector(status=0, lba=23821824, data=b'E-PM2           \\xb1^\\x06\\x00\\x15\\x15\\x1e\\x1e\\x1e#\\x00\\x00 ...

    Camera:
        ``file rawread -c <lba> <sector>``: Prints sector SCT of cluster CLS in hex. Evidence: verified in the
        emulator lab 2026-12-07 s10.
    """
    line = f"file rawread -c {cluster} {sector}"
    return _sector(link.shell(line), line)


@command("file memdump EPM2MEM.BIN <memaddr> <memlen>")
def file_memdump(link: Transport, address: Address, length: int) -> int:
    """Write ``length`` bytes of block 0's RAM from ``address`` to EPM2MEM.BIN in the shell's folder; the status.

    Read memory on the camera: dump, then `file ls -l` and `file rawread -c` to bring the bytes back over USB. Once
    per run. Prefer ``camrecipes.dump_memory``, which also reads the file back.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        address: The range must lie in block 0's RAM, 0x7E421020 to 0x7F1A0FE0.
        length: 16, 82, 256, or 512 to 4096 in steps of 512 (`memdump.lengths`, the lengths that ran in the lab).

    Returns:
        ``status =``: 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> file_memdump(link, 0x7e47b368, 256)

    Camera:
        ``file memdump EPM2MEM.BIN <memaddr> <memlen>``: Writes LEN bytes of memory from (ADR & 0x1FFFFFFF) |
        0xA0000000 (the uncached alias) to NAME (8.3) in the shell's folder; whole sectors are written, the file
        size is LEN; an existing NAME is replaced. Evidence: verified in the firmware code 0x7E5C3415; verified in
        the emulator lab 2026-12-07 s10: 256 B of 0x7E47B368 equal the image and lab RAM; a failed write (status
        0x1418, seen on a second card write in one boot) removed the file of that name.
    """
    line = f"file memdump EPM2MEM.BIN {address:08x} {length}"
    return _status(link.shell(line), line)


#: The screen grab parts: the address and the length the allow-list fixes for each.
GRAB_PARTS = {
    "A": "be1f4200 2150400",
    "B": "605afaf4 1184",
    "C": "605d7d48 408",
    "D": "be016000 883200",
    "E": "bd73e000 3145728",
    "F": "60505f40 512",
    "G": "6059a8b0 8192",
    "H": "60515000 4096",
    "I": "b7636200 1048576",
}
GrabPart = Literal["A", "B", "C", "D", "E", "F", "G", "H", "I"]


@command(*(f"file memdump EPM2S<grab>{p}.BIN {r}" for p, r in GRAB_PARTS.items()))
def file_memdump_grab(link: Transport, grab: int, part: GrabPart) -> int:
    """Write part ``part`` of screen grab ``grab`` (1 to 9) to the card; the status. Card scripts only: over the USB
    cable the guard refuses it.

    A screen grab from a camera script while a menu shows: the project's grab-to-PNG tool turns parts A and B into a
    PNG.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        grab: 1 to 9: the number of the screen grab in the file name; the address and the length are fixed.
        part: Which line to send: 'A' sends ``file memdump EPM2S<grab>A.BIN be1f4200 2150400`` (writes the display
            planes to EPM2S<grab>A.BIN in the card's root: two pages each of the 8-bit menu and icon plane (896 x
            600 bytes a page) and of the two 4-bit planes (448 x 600 bytes a page), 0xBE1F4200 to 0xBE4011FF); 'B'
            sends ``file memdump EPM2S<grab>B.BIN 605afaf4 1184`` (writes the RAM copies of the 8-bit plane's
            palette (128 words) and of the shade plane's palette (16 words), each twice, to EPM2S<grab>B.BIN); 'C'
            sends ``file memdump EPM2S<grab>C.BIN 605d7d48 408`` (writes the play buffer table (17 records of 24
            bytes: size words and the address of each YC buffer) to EPM2S<grab>C.BIN); 'D' sends ``file memdump
            EPM2S<grab>D.BIN be016000 883200`` (writes the memory area MENU_BG to EPM2S<grab>D.BIN: the buffer a
            menu's background picture is decoded to (0xBE016000) and, from offset 0xAC840, the buffer the picture's
            JPEG file was read to); 'E' sends ``file memdump EPM2S<grab>E.BIN bd73e000 3145728`` (writes the two
            pages of the display's video plane (memory area Video, 1024 x 768 pixels of 2 bytes a page) to
            EPM2S<grab>E.BIN); 'F' sends ``file memdump EPM2S<grab>F.BIN 60505f40 512`` (writes 512 bytes of the
            display driver's state to EPM2S<grab>F.BIN: the word at offset 0 is the address of the video page the
            screen shows); 'G' sends ``file memdump EPM2S<grab>G.BIN 6059a8b0 8192`` (writes the RAM copy of the
            picture area's directory to EPM2S<grab>G.BIN: a 32-byte head, then one record of 16 bytes per ROM
            picture (flash address, length)); 'H' sends ``file memdump EPM2S<grab>H.BIN 60515000 4096`` (writes the
            memory manager's table of areas to EPM2S<grab>H.BIN: records of 52 bytes, each with an area's name, the
            address of its first buffer, a buffer's size, the number of buffers and the area's id); 'I' sends ``file
            memdump EPM2S<grab>I.BIN b7636200 1048576`` (writes 1 MiB from the first buffer of the memory area
            HIGH_ISO (0xB7636200, buffers of 0x43C80 bytes) to EPM2S<grab>I.BIN: on the camera playback's histogram
            display showed 0xB7636240, a 640 x 480 picture).

    Returns:
        ``status =``: 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> file_memdump_grab(link, 1, 'A')

    Camera:
        ``file memdump EPM2S<grab>A.BIN be1f4200 2150400``: Writes the display planes to EPM2S<grab>A.BIN in the
        card's root: two pages each of the 8-bit menu and icon plane (896 x 600 bytes a page) and of the two 4-bit
        planes (448 x 600 bytes a page), 0xBE1F4200 to 0xBE4011FF. Evidence: verified in the firmware code
        0x7E5C3415 (one write request from the uncached alias, no length limit); verified in the emulator lab
        2026-12-08: from a script of runner 2 on armed-2 (Disable IBIS) with the mode screen and two menus showing,
        9 dumps in each of 3 runs gave status 0, and the PNG made from parts A and B equals the lab's own screenshot
        of that moment in every pixel; verified on the camera 2026-12-09 (the script myset-panel-4 on the build
        myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length
        asked for. ``file memdump EPM2S<grab>B.BIN 605afaf4 1184``: Writes the RAM copies of the 8-bit plane's
        palette (128 words) and of the shade plane's palette (16 words), each twice, to EPM2S<grab>B.BIN. Evidence:
        verified in the emulator lab 2026-12-08, as part A: the words equal the display controller's palette
        registers at each grab; verified on the camera 2026-12-09 (the script myset-panel-4 on the build
        myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length
        asked for. ``file memdump EPM2S<grab>C.BIN 605d7d48 408``: Writes the play buffer table (17 records of 24
        bytes: size words and the address of each YC buffer) to EPM2S<grab>C.BIN. Evidence: verified in the emulator
        lab 2026-12-08: status 0, the table is all zero in the lab (no picture is played there); not run on a
        camera. ``file memdump EPM2S<grab>D.BIN be016000 883200``: Writes the memory area MENU_BG to
        EPM2S<grab>D.BIN: the buffer a menu's background picture is decoded to (0xBE016000) and, from offset
        0xAC840, the buffer the picture's JPEG file was read to. Evidence: verified in the emulator lab 2026-12-09:
        from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode
        screen, status 0 in each of 3 runs; the area's address and size are the memory table's (0x60515000), and the
        JPEG the lab's picture area held was complete at offset 0xAC840 after the load; verified on the camera
        2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of
        the mode screen, and the card file has the length asked for. ``file memdump EPM2S<grab>E.BIN bd73e000
        3145728``: Writes the two pages of the display's video plane (memory area Video, 1024 x 768 pixels of 2
        bytes a page) to EPM2S<grab>E.BIN. Evidence: verified in the emulator lab 2026-12-09: from the script
        modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in
        each of 3 runs; the display controller's register +0x3C names one of the two pages while the mode screen
        shows, and the picture is resized into it; the lab moves no pixel; verified on the camera 2026-12-09 (the
        script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, and
        the card file has the length asked for. ``file memdump EPM2S<grab>F.BIN 60505f40 512``: Writes 512 bytes of
        the display driver's state to EPM2S<grab>F.BIN: the word at offset 0 is the address of the video page the
        screen shows. Evidence: verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner
        2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the word
        equals the display controller's register +0x3C after each of three picture loads; verified on the camera
        2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of
        the mode screen, and the card file has the length asked for. ``file memdump EPM2S<grab>G.BIN 6059a8b0
        8192``: Writes the RAM copy of the picture area's directory to EPM2S<grab>G.BIN: a 32-byte head, then one
        record of 16 bytes per ROM picture (flash address, length). Evidence: verified in the emulator lab
        2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of
        the mode screen, status 0 in each of 3 runs; verified in the firmware code 0x7E674DF5 (the copy from flash
        0x41040000) and 0x7E6753CC (the reader); verified on the camera 2026-12-09 (the script myset-panel-4 on the
        build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, and the card file has the
        length asked for. ``file memdump EPM2S<grab>H.BIN 60515000 4096``: Writes the memory manager's table of
        areas to EPM2S<grab>H.BIN: records of 52 bytes, each with an area's name, the address of its first buffer, a
        buffer's size, the number of buffers and the area's id. Evidence: verified in the emulator lab 2026-12-09:
        from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at the mode screen, status 0
        in each of 3 runs; the table's addresses of the areas Osd8, Osd16 and Osd256 are the display planes';
        verified on the camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS):
        status 0 at one stop of the mode screen, and the card file has the length asked for. ``file memdump
        EPM2S<grab>I.BIN b7636200 1048576``: Writes 1 MiB from the first buffer of the memory area HIGH_ISO
        (0xB7636200, buffers of 0x43C80 bytes) to EPM2S<grab>I.BIN: on the camera playback's histogram display
        showed 0xB7636240, a 640 x 480 picture. Evidence: verified on the camera 2026-12-11: part F of guide-shots
        run 1, stop 8, and run 2, stop 3 (playback's histogram display) names 0xB7636240; run 2's part I held the
        picture there, and the memory table (part H, release14 run 1) lists HIGH_ISO's first buffer at 0xB7636200,
        size 0x43C80, 71 buffers; verified in the emulator lab 2026-12-11: status 0 in a one-line probe script at
        live view, 3 runs, and the camera started again.
    """
    line = f"file memdump EPM2S{grab}{part}.BIN {GRAB_PARTS[part]}"
    return _status(link.shell(line), line)


# --- the others


@command("damage get")
def damage_get(link: Transport) -> int:
    """The count of damage records the firmware keeps.

    Check whether the camera recorded a fault.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``damage num:``: the count of recorded damage events (inferred from the name).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> damage_get(link)
        0

    Camera:
        ``damage get``: Prints the number of damage records. Evidence: verified in the emulator lab.
    """
    line = "damage get"
    return _hex("damage num", link.shell(line), line)


@command("res")
def res(link: Transport) -> dict[str, int]:
    """Each resource mode and its number.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``RES_MODE_* rows``: each resource mode and its number.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> res(link)
        {'RES_MODE_INT_LANG': 0, 'RES_MODE_EXT_LANG': 1, 'RES_MODE_SOUND': 2}

    Camera:
        ``res``: Prints the resource mode list. Evidence: verified in the emulator lab.
    """
    return {
        m[1]: int(m[2], 16)
        for m in re.finditer(
            r"^(RES_MODE_\w+)\s+([0-9A-Fa-f]+)", link.shell("res"), re.M
        )
    }


@command("help")
def shell_help(link: Transport) -> tuple[str, ...]:
    """The command families of the shell.

    The harmless first line: it proves the USB route works.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``Usr commands:``: the 54 command family names.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> shell_help(link)
        ('shell', 'echo', 'help', 'lens', 'aud', 'cam', 'bas', 'pwr', 'bc', 'take', 'stbd', 'per', 'res' ...

    Camera:
        ``help``: Prints the 54 family names. Evidence: verified on the camera.
    """
    text = link.shell("help")
    return tuple(word for line in text.splitlines()[1:] for word in line.split())


@command("echo <word>")
def echo(link: Transport, word: str) -> str:
    """Print ``word`` (1 to 32 letters, digits, ``_``, ``.`` or ``-``); return the answer.

    Put a marker into a transcript.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        word: 1 to 32 letters, digits, `_`, `.` or `-`.

    Returns:
        ``the word``: the argument, unchanged.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> echo(link, 'marker')
        'marker'

    Camera:
        ``echo <word>``: Prints its arguments (a marker in a transcript). Evidence: verified in the emulator lab.
    """
    return link.shell(f"echo {word}").strip()


@command("mcon Get_CameraInfo <info>")
def mcon_get_camera_info(link: Transport, info: InfoId) -> int:
    """A setting's value read through the mode controller.

    The same reading as `app Get_CameraInfo`.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        info: One of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists.

    Returns:
        ``value:``: the setting's value; its meaning is in the Settings table of the camera API reference.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> mcon_get_camera_info(link, 6)
        0

    Camera:
        ``mcon Get_CameraInfo <info>``: Reads a setting. Evidence: verified in the emulator lab.
    """
    return _value(f"mcon Get_CameraInfo {info}", link)


@command("mcon if camera_get", "mcon if camera_get2")
def mcon_camera_get(
    link: Transport, which: Literal["camera_get", "camera_get2"]
) -> int:
    """The mode controller's camera state (``camera_get``) or its number of the shooting mode (``camera_get2``).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        which: Which line to send: 'camera_get' sends ``mcon if camera_get`` (prints the mcon camera state (0 P, 1
            after a mode change in the lab)); 'camera_get2' sends ``mcon if camera_get2`` (prints the shooting mode:
            1 P, 2 A, 4 M (lab)).

    Returns:
        For 'camera_get': ``value:``: 0 in P at start, 1 after a mode change in the lab; meaning unknown. For
        'camera_get2': ``value:``: a mode number; meaning of each number unknown.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> mcon_camera_get(link, 'camera_get')
        0

    Camera:
        ``mcon if camera_get``: Prints the mcon camera state (0 P, 1 after a mode change in the lab). Evidence:
        verified in the emulator lab. ``mcon if camera_get2``: Prints the shooting mode: 1 P, 2 A, 4 M (lab).
        Evidence: verified in the emulator lab.
    """
    return _value(f"mcon if {which}", link)


#: The ``sdk api`` queries that may be sent (``sdk_queries`` in the allow-list; a test compares them).
SdkQuery = Literal[
    "l01",
    "l04",
    "l05",
    "l06",
    "l07",
    "l08",
    "A06",
    "A07",
    "A08",
    "A12",
    "A13",
    "A20",
    "A21",
    "A22",
    "A27",
    "A29",
    "A34",
    "B02",
    "B08",
    "B22",
    "B27",
    "E01",
    "F01",
    "F02",
    "F03",
    "F06",
    "F13",
    "F19",
    "F20",
    "M03",
    "M09",
    "M12",
    "M16",
    "M17",
    "M30",
    "M35",
    "M37",
    "M39",
    "M57",
    "M71",
    "M75",
    "M77",
]


@dataclass(frozen=True)
class SdkReply:
    """An ``sdk api`` answer: the API method, its ``name , value`` and ``NAME 0x...`` values, and its bare words
    (API_SUCCESS, OLY_FALSE ...)."""

    method: str
    values: dict[str, str]
    words: tuple[str, ...]


@command("sdk api <query>")
def sdk_api(link: Transport, query: SdkQuery, arguments: str = "") -> SdkReply:
    """Call one SDK test wrapper (``query`` from ``sdk_queries``, ``arguments`` from ``sdk_query_args``).

    Read state through the camera's API; see the table of queries. Prefer ``camrecipes.read_shutter_count`` for l06.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        query: One of 'l01', 'l04', 'l05', 'l06', 'l07', 'l08', 'A06', 'A07', 'A08', 'A12', 'A13', 'A20', 'A21',
            'A22', 'A27', 'A29', 'A34', 'B02', 'B08', 'B22', 'B27', 'E01', 'F01', 'F02', 'F03', 'F06', 'F13', 'F19',
            'F20', 'M03', 'M09', 'M12', 'M16', 'M17', 'M30', 'M35', 'M37', 'M39', 'M57', 'M71', 'M75', 'M77': one of
            `sdk_queries` (the table below).
        arguments: Only the arguments that ran in the lab, in `sdk_query_args` (column Sent with of the table
            below); a query without an entry takes none.

    Returns:
        ``Class::method``: the API method the query called, for example `Maintenance::getApiVersion`. ``result``:
        the method's result code. ``NAME value lines``: the values the method returns; `sdk api l06` gives
        API_MAINTENANCE_* counters in hex (RELEASE is the shutter count).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> sdk_api(link, 'A21')
        SdkReply(method='CameraCommon::getModeDialState', values={}, words=('API_MODE_DIAL_P',))

    Camera:
        ``sdk api <query>``: The 636 SDK API wrappers; classes in the SDK API table of the camera shell guide.
        Evidence: verified in the emulator lab (NOTES 2).
    """
    line = f"sdk api {query} {arguments}".rstrip()
    text = link.shell(line)
    method = _find(r"(\w+::\w+)", text, line)[1]
    values = {m[1]: m[2] for m in re.finditer(r"^(\w+)\s*,\s*(-?\w+)\s*$", text, re.M)}
    values.update(
        {m[1]: m[2] for m in re.finditer(r"(API_\w+)\s+(0x[0-9A-Fa-f]+)", text)}
    )
    words = tuple(m[1] for m in re.finditer(r"^\s*([A-Z][A-Z0-9_]+)\s*$", text, re.M))
    return SdkReply(method, values, words)


def counters(reply: SdkReply) -> dict[str, int]:
    """The maintenance counters of ``sdk api l06`` by name (RELEASE is the shutter count).

    Pass the reply of ``sdk_api(link, "l06")``. ``camrecipes.read_shutter_count`` does both steps.

    Args:
        reply: An ``sdk api`` reply (``SdkReply``), normally of query l06.

    Returns:
        Counter name (without API_MAINTENANCE_) -> count. RELEASE is the number of pictures taken.

    Raises:
        None.

    Example:
        >>> counters(sdk_api(link, "l06"))["RELEASE"]
        13214

    Camera:
        Maintenance counters of ``sdk api l06`` (API_MAINTENANCE_*); camera 2026-12-07 and every release run.
    """
    head = "API_MAINTENANCE_"
    return {
        k[len(head) :]: int(v, 16)
        for k, v in reply.values.items()
        if k.startswith(head)
    }


# --- firmware operations and memory words


def peek(link: Transport, address: Address, length: int) -> bytes:
    """``length`` bytes of camera RAM from ``address`` (uncached view, even address, at most 2 MiB).

    The raw read under every memory word below. Use a named word function when one exists; use peek for stream and
    page data. The link checks the range before it sends.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        address: Where to start, in the uncached view (0xA0000000 and up); even.
        length: How many bytes, 2 to ``camlink.PEEK_MAX``.

    Returns:
        The bytes read, ``length`` of them.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> peek(link, MOV_STATE, 4)
        b'\\x02\\x00\\x00\\x00'

    Camera:
        The project's PTP operation peek (``camlink.PEEK``) in the usb-tools builds; camera 2026-12-11 (the live
        view stream) and 2026-12-12.
    """
    return link.peek(address, length)


def live(link: Transport, mode: LiveMode) -> int:
    """Send 0x9487 live with ``mode``; return the camera's answer code.

    Starts or ends the camera's PC shooting session. ``camlive.start_session`` sends the right mode; call it
    yourself only to open or close a session by hand.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        mode: The session mode (``LiveMode``): SHOOT, the WRITES_OFF variants, OPEN_ONLY or END_SESSION.

    Returns:
        The camera's PTP answer code; 0x2001 is OK.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> live(link, LiveMode.SHOOT_WRITES_OFF)
        8193

    Camera:
        PTP operation 0x9487 live (``camlink.LIVE_PARAMETERS``); camera 2026-12-11 and 2026-12-12 (MTP runs).
    """
    return link.live(int(mode))


def word(link: Transport, address: Address) -> int:
    """The 32-bit word at ``address``.

    Reads one little-endian 32-bit word with one peek. The state words below use it.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        address: The word's address, in the uncached view, a multiple of 2.

    Returns:
        The word's value.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> word(link, MOV_STATE)
        2

    Camera:
        One ``peek`` of 4 bytes; camera 2026-12-12.
    """
    value: int = struct.unpack("<I", link.peek(address, 4))[0]
    return value


#: MOV_TASK's state number (word (4) of its context 0x605B03CC; uncached view). Its command dispatcher 0x7E6C3FD8 hands
#: a pending RECORD_START to 0x7E6C590D, which starts a recording only in state 2 (movie live view) and otherwise
#: drops the command without an answer, so the shell line that sent it waits for ever (camera 2026-12-12, movx2:
#: `mov exec 1` 0.3 s after an end hung the camera's USB). RECORD_END (0x7E6C58D4) acts in 6 (recording) and 10
#: (ending), is held in 5 (starting) and is dropped in every other state; a stop is sent only in 6. 2 -> 5 (0x7E6C590D) -> 6 (0x7E6C5050) -> 10 ->
#: 11 -> 2 (0x7E6C57C7).
MOV_STATE, MOV_READY, MOV_STARTING, MOV_RECORDING = Address(0xA05B03D0), 2, 5, 6
#: MOV_TASK's state function (word (0) of its context; uncached view). The stock stop (TAKE 0x7E597A19) sends
#: RECORD_END twice: the first ends the recording (0x7E6C52CB forwards it to MOVREC, 0x7E6C5542 waits for MOVREC and
#: answers), after which MOV_TASK waits in ``MOV_ENDED`` (state 10) for the second, which 0x7E6C576B forwards again
#: and 0x7E6C5797 answers before state 2. A second end sent while the function is still 0x7E6C5542 (also state 10)
#: takes the first one's place, and the first line never answers (camera 2026-12-12, movx3: one end left it in 10).
MOV_CONTEXT, MOV_ENDED, MOV_ENDING = Address(0xA05B03CC), 0x7E6C5758, 0x7E6C5542
#: MOV_TASK's state functions that go with state 2 (ready: 0x7E6C57C7, 0x7E6C5890) and 6 (recording: 0x7E6C5050).
#: The acceptors read only the state number, which the command loop also sets by itself (THROUGH_START writes 1 at
#: once), so a command is sent only when both words agree (camera movx5: function 0x7E6C506C with state 1 after a
#: recording stopped by itself).
MOV_FN_READY, MOV_FN_RECORDING = 0x7E6C48D0, 0x7E6C506C


def mov_task_state(link: Transport) -> int:
    """MOV_TASK's state number.

    2 ready (movie live view), 5 starting, 6 recording, 10 ending, 11 back to ready. A movie start goes only in 2
    and a first end only in 6; ``camrecipes.movie_ready`` and ``stop_recording`` check it for you.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The state number.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> mov_task_state(link)
        2

    Camera:
        Word (4) of MOV_TASK's context, ``MOV_STATE`` 0xA05B03D0 (dispatcher 0x7E6C3FD8); camera 2026-12-12, movx2.
    """
    return word(link, MOV_STATE)


def mov_task_function(link: Transport) -> int:
    """MOV_TASK's state function.

    The function MOV_TASK runs in its state. Read it with the state number: a command is sent only when both agree
    (``MOV_FN_READY`` with 2, ``MOV_FN_RECORDING`` with 6, ``MOV_ENDED`` with 10).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The function's address, for example 0x7E6C48D0 (ready).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> hex(mov_task_function(link))
        '0x7e6c48d0'

    Camera:
        Word (0) of MOV_TASK's context, ``MOV_CONTEXT`` 0xA05B03CC; camera 2026-12-12, movx3 and movx5.
    """
    return word(link, MOV_CONTEXT)


#: Read and said whenever a recording stops by itself: MOVREC's state function and number (0x605B1F48/4C), its stop
#: cause byte 0x602ADFF4 (3 error, 4 buffer overflow, 5 time limit: 0x7E6EED69, 0x7E6EED7D, 0x7E6EE006), and the
#: QT callback's stop word 0x60730810 (1 after an AVSCA error, overflow or stop result, 0x7E6D8900).
STOP_WORDS = {
    "MOVREC function": (0xA05B1F48, 4),
    "MOVREC state": (0xA05B1F4C, 4),
    "MOVREC stop cause (byte 0)": (0xA02ADFF4, 4),
    "AVSCA stop word": (0xA0730810, 4),
}


def movrec_stop_words(link: Transport) -> dict[str, int]:
    """The words of ``STOP_WORDS``, by name.

    Read when a recording stopped by itself, to tell an error, a buffer overflow and the time limit apart.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        Name -> word for each of ``STOP_WORDS``: MOVREC's function and state, its stop cause (3 error, 4 buffer
        overflow, 5 time limit) and the AVSCA stop word (1 after an error, overflow or stop).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> movrec_stop_words(link)["MOVREC stop cause (byte 0)"]  # 5: the time limit

    Camera:
        0x605B1F48/4C, 0x602ADFF4 (set at 0x7E6EED69, 0x7E6EED7D, 0x7E6EE006) and 0x60730810 (0x7E6D8900); read and
        said on the camera 2026-12-12.
    """
    return {
        name: struct.unpack("<I", link.peek(a, n))[0]
        for name, (a, n) in STOP_WORDS.items()
    }


#: The card runner's copy of the GUI state (u16; log-menu's state block 0xBE4FD040 + 86, set at each change of state;
#: the card runner is in every usb-tools build). Still-shooting live view is 0x51xx.
GUI_STATE = Address(0xBE4FD096)


def gui_state(link: Transport) -> int:
    """The camera's GUI state.

    Tells which screen the camera shows: 0x5000 live view at start-up, 0x5100 still live view, 0x5101 focusing,
    0x5300 live view while it shoots for the PC, 0x5302 saving a photo taken during a recording, 0x6003 the USB
    screen. ``camrecipes.return_to_live_view`` brings it back to live view.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The 16-bit GUI state.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> hex(gui_state(link))
        '0x5100'

    Camera:
        The card runner's copy at ``GUI_STATE`` 0xBE4FD096 (log-menu state block 0xBE4FD040 + 86); camera MTP runs
        2026-12-12.
    """
    state: int = struct.unpack("<H", link.peek(GUI_STATE, 2))[0]
    return state


#: The GUI state while the camera saves a photo it took during a recording (camera, MTP runs 2026-12-12).
SAVING_PHOTO = 0x5302
#: The word that MediaCtrl::isMediaWriting (``sdk api F20 2``, 0x7E99F083 -> 0x7E9798BB -> 0x7E969A6A) reads: 1
#: from RecordController's send_MEDIA_ACCESS_STARTED (0x7EA78D8F) to its FINISHED (0x7EA78D22, 0x7EA792A7), while
#: it writes a photo (uncached view of 0x602B0D08). Read with peek, so nothing is sent to the shell while it is 1.
MEDIA_WRITING = Address(0xA02B0D08)


def media_writing(link: Transport) -> bool:
    """True while the camera writes a photo to the card (``MEDIA_WRITING``).

    Send nothing but peeks while it is True: a card scan or a movie line during a photo's save froze the camera.
    ``camrecipes.wait_card_idle`` waits it out for you.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        True while the camera writes a photo to the card.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> media_writing(link)
        False

    Camera:
        MediaCtrl::isMediaWriting's word ``MEDIA_WRITING`` 0xA02B0D08 (set by RecordController 0x7EA78D8F, cleared
        by 0x7EA78D22); camera mflag1 2026-12-12: 1 from +0.014 s to +1.255 s after a photo.
    """
    return word(link, MEDIA_WRITING) != 0


#: The media state words of the movie start check (``isTakeEnable`` 0x7EA928E6 reads them through 0x7E974B15): the
#: override (0xFFFF: none), then the card's state. A movie starts only at 0xF000; 0x1001 is no card (boot lab).
MEDIA_OVERRIDE, MEDIA_STATE = Address(0xA02B1FA4), Address(0xA02B1FA0)


def media_state(link: Transport) -> int:
    """The media state the movie start check reads: the override when it is set, else the card's (0xF000 ready).

    A movie starts only at 0xF000 (card ready). ``camh264`` reads it before a start to report a missing or full
    card.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The media state: 0xF000 ready; 0x1001 no card.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> hex(media_state(link))
        '0xf000'

    Camera:
        ``MEDIA_OVERRIDE`` 0xA02B1FA4 and ``MEDIA_STATE`` 0xA02B1FA0, read by isTakeEnable 0x7EA928E6; 0x1001 seen
        in the boot lab, 0xF000 on the camera 2026-12-11.
    """
    override = word(link, MEDIA_OVERRIDE) & 0xFFFF
    if override != 0xFFFF:
        return override
    return word(link, MEDIA_STATE) & 0xFFFF


#: The recorder's frame limit, field (40) of its context.
LIMIT = Address(0xA05B1D44)


def recorder_limit(link: Transport) -> int:
    """The recorder's frame limit (frames; 47850 on the camera, 2026-12-11).

    The number of frames after which the recorder stops by itself; ``camh264`` restarts before it.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The frame limit (47850 on the camera).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> recorder_limit(link)
        47850

    Camera:
        Field (40) of the recorder's context, ``LIMIT`` 0xA05B1D44; camera 2026-12-11.
    """
    return word(link, LIMIT)


def card_write_switch(link: Transport) -> int:
    """The card-write switch word: 0 off, else 1 + the movie writes skipped.

    Shows whether the usb-tools build skips the movie's card writes (live 0x101 and 0x102 switch it on).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        0 when the movie is written to the card, else 1 + the number of movie writes skipped.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> card_write_switch(link)
        41

    Camera:
        ``camlink.WRITES_OFF_WORD`` of the usb-tools builds; camera 2026-12-11.
    """
    return word(link, Address(WRITES_OFF_WORD))


#: The pool table's entry of id 89, "AV middle Work": its address (the H.264 stream's start).
RING_ENTRY = Address(0xA05B25A4)


def stream_address(link: Transport) -> int:
    """The pool table's word that holds the H.264 stream's start (0 until a recording made it).

    Where ``camh264`` finds the H.264 stream. It is 0 until the first recording of the session starts.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The stream's start address, or 0.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> stream_address(link)  # 0 before the first recording of the session

    Camera:
        Pool table entry 89 "AV middle Work", ``RING_ENTRY`` 0xA05B25A4; camera 2026-12-11.
    """
    return word(link, RING_ENTRY)


#: The word that holds the address of the shown video page (uncached view of 0x60505F40).
SHOWN = Address(0xA0505F40)


def shown_page(link: Transport) -> int:
    """The address of the video page the display shows.

    ``camlive`` reads the page at this address to show the live view without a recording.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The address of the video page shown.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> shown_page(link) in camlive.PAGES  # False with the LCD off

    Camera:
        ``SHOWN`` 0xA0505F40 (uncached 0x60505F40); camera 2026-12-11.
    """
    return word(link, SHOWN)


#: The media sample class of the AV framework (its first word) and its second interface (word +0x70); one sample is
#: 0xF4 bytes (FUN_7ee9ee69, FUN_7ee9efa3; camera, 2026-12-11: 87 on the heap while recording).
SAMPLE_CLASS, SAMPLE_SECOND, SAMPLE_SIZE = 0x7F02FDA8, 0x7F02FD84, 0xF4
#: The video encoder's samples: 60 in a row, each with this placeholder capacity at +0x5C (camera, 2026-12-11; the
#: audio samples have 0x1E00). +0x50: the frame number; +0x58: where the frame starts (uncached view); while the
#: frame is in flight +0x64 holds its byte count plus 1 and +0x68 is 1.
VIDEO_SAMPLES, VIDEO_CAPACITY = 60, 0xBF440
#: The framework heap (FUN_7eec5f4a, FUN_7eec6065): a word at HEAP, then 7-word entries {largest request, blocks,
#: smallest, largest, pool, first byte, last byte} until a 0 word.
HEAP = Address(0xA02C02A0)


def find_samples(peek: Callable[[int, int], bytes]) -> int:
    """Return the address of the video encoder's first sample object, found in the framework heap.

    Finds where the encoder keeps its 60 video samples, so that ``video_samples`` can read the frames' places in one
    peek. Call it after a recording started.

    Args:
        peek: A reader of camera RAM, ``link.peek`` or a test fake: (address, length) -> bytes.

    Returns:
        The address of the first video sample object.

    Raises:
        UnavailableError: when the heap holds no row of 60 video samples (the camera does not record).
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.

    Example:
        >>> first = find_samples(link.peek)  # after a recording started

    Camera:
        The framework heap ``HEAP`` 0xA02C02A0 (FUN_7eec5f4a) and the sample class 0x7F02FDA8; camera 2026-12-11 (87
        samples on the heap while recording).
    """
    words = struct.unpack(
        "<449I", peek(HEAP, 4 * 449)
    )  # the set-up word and up to 64 entries
    ends = [
        (words[1 + 7 * k + 5], words[1 + 7 * k + 6])
        for k in range(64)
        if words[1 + 7 * k] and 0x60000000 <= words[1 + 7 * k + 5] < 0x68000000
    ]
    if not ends:
        raise UnavailableError(
            "the framework heap is not set up: the movie recording did not start"
        )
    lo, hi = min(a for a, _ in ends) + 0x40000000, max(b for _, b in ends) + 0x40000001
    lo, hi = lo & ~3, (hi + 3) & ~3
    video = []
    for at in range(lo, hi, PEEK_MAX):
        data = peek(at, min(PEEK_MAX, hi - at))
        i = data.find(struct.pack("<I", SAMPLE_CLASS))
        while 0 <= i <= len(data) - SAMPLE_SIZE:
            if (
                i % 4 == 0
                and struct.unpack_from("<I", data, i + 0x70)[0] == SAMPLE_SECOND
                and struct.unpack_from("<I", data, i + 0x5C)[0] == VIDEO_CAPACITY
            ):
                video.append(at + i)
            i = data.find(struct.pack("<I", SAMPLE_CLASS), i + 4)
    for first in video:
        if all(first + k * SAMPLE_SIZE in video for k in range(VIDEO_SAMPLES)):
            return first
    raise UnavailableError(
        f"no row of {VIDEO_SAMPLES} video samples in the framework heap ({len(video)} found): the movie "
        "recording did not start"
    )


def sample_row(peek: Callable[[int, int], bytes], first: int) -> bool:
    """True when ``first`` still starts ``VIDEO_SAMPLES`` video sample objects (their class words), in one peek.

    Checks that an address found earlier still holds the samples, before ``video_samples`` trusts it.

    Args:
        peek: A reader of camera RAM, ``link.peek`` or a test fake: (address, length) -> bytes.
        first: The address from ``find_samples``.

    Returns:
        True when ``VIDEO_SAMPLES`` sample objects still start there.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> sample_row(link.peek, first)
        True

    Camera:
        The sample class word 0x7F02FDA8 of each object, one peek; camera 2026-12-11.
    """
    raw = peek(first, VIDEO_SAMPLES * SAMPLE_SIZE)
    return all(
        struct.unpack_from("<I", raw, k * SAMPLE_SIZE)[0] == SAMPLE_CLASS
        and struct.unpack_from("<I", raw, k * SAMPLE_SIZE + 0x70)[0] == SAMPLE_SECOND
        for k in range(VIDEO_SAMPLES)
    )


@dataclass(frozen=True)
class VideoSample:
    """One video sample of the encoder: where its frame starts (uncached view), its byte count + 1 while the frame
    is in flight (else 0) and the in-flight flag."""

    start: int
    count: int
    final: int


def video_samples(
    peek: Callable[[int, int], bytes], first: int
) -> dict[int, VideoSample]:
    """Frame number -> its sample, from one ``peek`` (``link.peek``) of the 60 samples from ``first``.

    Gives each frame's place in the stream, so that ``camh264`` can cut the stream into frames.

    Args:
        peek: A reader of camera RAM, ``link.peek`` or a test fake: (address, length) -> bytes.
        first: The address from ``find_samples``.

    Returns:
        Frame number -> ``VideoSample`` (start address, byte count + 1 while in flight, in-flight flag).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> for frame, sample in video_samples(link.peek, first).items(): ...

    Camera:
        Fields +0x50, +0x58, +0x64 and +0x68 of each sample object; camera 2026-12-11.
    """
    raw = peek(first, VIDEO_SAMPLES * SAMPLE_SIZE)
    table = {}
    for k in range(VIDEO_SAMPLES):
        at = k * SAMPLE_SIZE
        number, start = (
            struct.unpack_from("<I", raw, at + 0x50)[0],
            struct.unpack_from("<I", raw, at + 0x58)[0],
        )
        count, final = struct.unpack_from("<II", raw, at + 0x64)
        if number and 0x40000000 <= start < 0x80000000:
            start += 0x40000000
        if number and 0xA0000000 <= start < 0xC0000000:
            table[number] = VideoSample(start, count if final == 1 else 0, final)
    return table
