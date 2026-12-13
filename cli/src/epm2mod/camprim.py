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

from .camlink import DELETE_OBJECT, PEEK_MAX, WRITES_OFF_WORD, Transport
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
    """Register the decorated function as the sender for the allow-list entries ``lines``.

    Internal to this module: every shell primitive uses this decorator, and the tests verify that each allow-list
    line has exactly one function. Do not call it from feature code.

    Args:
        lines: The allow-list lines (including their ``<placeholders>``) sent by the decorated function.

    Returns:
        The decorator, which registers the function in ``COMMANDS`` and returns it unchanged.

    Raises:
        ValueError: An allow-list line already has a registered function.

    Example:
        >>> @command("pwr level")
        ... def level(link): ...

    Camera:
        None: a Python registry; sends nothing.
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
    """Post an event word to the application (0x0200xxxx to press or 0x0201xxxx to release a key in ``Key``).

    Press or release a single key by its event word when `app key` has no letter for it (the movie key, the shutter
    halves). Prefer ``camrecipes.press_keys`` for keys, and never post the ON/OFF words (use
    ``camrecipes.power_off`` instead).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        word: 0x0200xxxx (press) or 0x0201xxxx (release) for a key in `keys`.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> app_evstat(link, 0x2001205)

    Camera:
        ``app evstat <keyword>``: Posts any event word through 0x7E880EFF(d1=0) to the app event entry 0x7E880F0C,
        just as `app key` does; key words use 0x0200xxxx for press and 0x0201xxxx for release. Evidence: verified in
        the firmware code; verified in the emulator lab on 2026-12-07, where the press and release words for every
        key in `keys` reached 0x7E880F0C and returned the prompt.
    """
    link.shell(f"app evstat {word:x}")


@command("app show dbglvl")
def app_show_dbglvl(link: Transport) -> int:
    """Return the application's serial debug level.

    Check the debug level before reading a trace.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``debuglevel=``: The application's serial debug level (0 on the camera and in the lab).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The reply could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the application's execution slots, immediate requests, debug history, or event queue.

    Use this to check whether the application is busy with a request after an action.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        what: Which command to send: 'exec' sends ``app show exec`` (prints app state); 'imdfunc' sends ``app show
            imdfunc`` (prints app state); 'hist' sends ``app show hist`` (prints app state); 'evque' sends ``app
            show evque`` (prints app state).

    Returns:
        For 'exec': ``[n]``: the slot number. ``flag``: 1 while the slot is running a request (inferred).
        ``funcno``: the function number of the slot's last request (meaning of each number unknown).
        ``packet_addr``: RAM address of the request's packet, or 00000000 when none. ``semaphore lines``: the state
        of each semaphore (meaning unknown). For 'imdfunc': ``imdfunc last point->``: index of the last request
        (inferred). ``[n]``: the slot number. ``flag``: 1 while the slot is busy (inferred). ``req_qname``: the
        request queue's name (meaning unknown). ``com``: command code (meaning unknown). ``packet_addr``: RAM
        address of the request's packet. For 'hist': ``-- app debug history --``: header; no entries were seen on
        the camera or in the lab. For 'evque': ``state event list``: address of the queue. ``start, end``: the read
        and write positions. ``data``: the slot array. ``max``: slot count (0x12c = 300). ``count``: number of
        waiting events. ``n 0x...``: one entry per slot, showing an event word received by the application
        (0x0200xxxx for key press, 0x0201xxxx for key release).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> app_show(link, 'exec')
        Dump(lines=('[0]flag=0, funcno=25[0x00000071], packet_addr=00000000', '[1]flag=0, funcno=35[0x00 ...

    Camera:
        ``app show exec``: Prints app state. Evidence: verified in the emulator lab. ``app show imdfunc``: Prints
        app state. Evidence: verified in the emulator lab. ``app show hist``: Prints app state. Evidence: verified
        in the emulator lab. ``app show evque``: Prints app state. Evidence: verified in the emulator lab; verified
        in the emulator lab on 2026-12-07 s10 (fresh boot): 5,276 B of console text, 0 card writes.
    """
    return _dump(link.shell(f"app show {what}"))


@command("app Get_CameraInfo <info>")
def get_camera_info(link: Transport, info: InfoId) -> int:
    """Return a setting's current value (column 1 of the settings table).

    Read a single setting by its info id before and after an action. Prefer ``camrecipes.read_setting``.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        info: One of `info_ids`: the 736 ids from 0 to 1034 listed by `app tool getmodeinfo`.

    Returns:
        ``value:``: The setting's value; see the Settings table in the camera API reference for its meaning.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The reply could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> get_camera_info(link, 6)
        0

    Camera:
        ``app Get_CameraInfo <info>``: Reads a setting by its project info id (0x7E67F822). Evidence: verified in
        the emulator lab; verified on the camera on 2026-12-07 (camera-1: info 6).
    """
    return _value(f"app Get_CameraInfo {info}", link)


@command("app Get_CameraUserInfo <info>")
def get_camera_user_info(link: Transport, info: InfoId) -> int:
    """Return a setting's stored value (column 2), which is restored after a mode change.

    Use this to check that a setting will survive a mode change. Prefer ``camrecipes.read_setting`` with
    ``stored=True``.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        info: One of `info_ids`: the 736 ids from 0 to 1034 listed by `app tool getmodeinfo`.

    Returns:
        ``value:``: The stored value (column 2 of `app tool getmodeinfo`).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The reply could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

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
    """Write a setting's current value and return the value the camera replied with.

    Use this to set ISO or Debug Log for a test and then restore it. Used alone, the value is lost on the next mode
    change. Prefer ``camrecipes.set_setting``, which writes both values and verifies them.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        info: An id from `settings` that defines `values` (ISO, exposure compensation, WB, AF target, Picture Mode,
            highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load
            Looks, USB Mode).
        value: A value from `settings` for that id, or a value this camera returned from a Get earlier in the run
            (signed: the camera returned -85 for setting 2), with no leading zeros.

    Returns:
        ``value:``: The written value, read back from the current value.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The reply could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> set_camera_info(link, 6, 1536)
        1536

    Camera:
        ``app Set_CameraInfo <setting>``: Writes a setting's current value by info id through 0x7E67F882 with no
        range check (verified in the firmware code). In the lab, 6 (ISO) and 447 (Debug Log) read back immediately;
        the GUI shows the value the next time it draws the item; 447=1 followed by MENU wrote EPM2LOG.BIN on
        iso-low-3. Used alone, the value is lost on the next mode change (in the lab, P→A→P restored the old ISO).
        Evidence: verified in the emulator lab on 2026-12-07 (every value in `settings` for 6 and 447 was set and
        read back in both stores); verified on the camera on 2026-12-07 for Set_CameraInfo 6 1536 (camera-1);
        verified in the emulator lab on 2026-12-08 (iso-low-4, in the P state): ids 111 (2, 100), 363, 406, 414-424,
        469, 448, and 449 (0, 1) were each set and read back in both stores, and a menu diff of the 701 user values
        showed the GUI writing 111 100 and 363 1 (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART BKT On),
        and 414 0 (ART BKT, Pop Art Off); verified in the emulator lab on 2026-12-08 (runner-2, via the card
        runner's set operation, which calls the same setter): ids 2 (0, 170), 9 (0, 1), 85 (17, 31), 384 (0, 2), 385
        (0, 1), 442 (0, 1), and 111 (101) were each set in both stores and read back, kept by a Myset, and still
        stored after a restart, with 2 170, 85 31, 384 2, and 385 1 being values the GUI wrote via keys; verified in
        the emulator lab on 2026-12-08 (armed-1, Disable IBIS, typed on the lab console in the PC sub-app after
        plugging in): 448 2 was set and read back in both stores, survived the power-off from unplugging, remained
        stored on restart, ran once on the first live view, and read back as 1 in both stores afterward; with 448 =
        2, the row shows no value and its picker opens on Off; 82 0 and 82 255 were set and read back in both
        stores, the camera restarted with 82 = 0 stored, and plugging in then went straight to Storage with no
        selection screen. On a camera: not run.
    """
    return _value(f"app Set_CameraInfo {info} {value}", link)


@command("app Set_CameraUserInfo <setting>")
def set_camera_user_info(link: Transport, info: InfoId, value: int) -> int:
    """Write a setting's stored value and return the value the camera replied with.

    Use together with `app Set_CameraInfo` to make a change behave like a menu change. Prefer
    ``camrecipes.set_setting``, which writes both values and verifies them.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        info: An id from `settings` that defines `values` (ISO, exposure compensation, WB, AF target, Picture Mode,
            highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load
            Looks, USB Mode).
        value: A value from `settings` for that id, or a value this camera returned from a Get earlier in the run
            (signed: the camera returned -85 for setting 2), with no leading zeros.

    Returns:
        ``value:``: The written value, read back from the stored value.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The reply could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> set_camera_user_info(link, 447, 1)
        1

    Camera:
        ``app Set_CameraUserInfo <setting>``: Writes the stored (user) value of the setting; the GUI writes both
        values (observed in a lab diff of a live control ISO change), and with both set, the ISO survived a mode
        change. Evidence: verified in the emulator lab on 2026-12-07 (every value in `settings` for 6 and 447 was
        set and read back); verified in the emulator lab on 2026-12-08 (iso-low-4, in the P state): ids 111 (2,
        100), 363, 406, 414-424, 469, 448, and 449 (0, 1) were each set and read back in both stores, and a menu
        diff of the 701 user values showed the GUI writing 111 100 and 363 1 (Picture Mode ART1), 111 101 and 363 0
        (ART2), 406 1 (ART BKT On), and 414 0 (ART BKT, Pop Art Off); verified in the emulator lab on 2026-12-08
        (runner-2, via the card runner's set operation, which calls the same setter): ids 2 (0, 170), 9 (0, 1), 85
        (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1), and 111 (101) were each set in both stores and read back, kept
        by a Myset, and still stored after a restart, with 2 170, 85 31, 384 2, and 385 1 being values the GUI wrote
        via keys; verified in the emulator lab on 2026-12-08 (armed-1, Disable IBIS, typed on the lab console in the
        PC sub-app after plugging in): 448 2 was set and read back in both stores, survived the power-off from
        unplugging, remained stored on restart, ran once on the first live view, and read back as 1 in both stores
        afterward; with 448 = 2, the row shows no value and its picker opens on Off; 82 0 and 82 255 were set and
        read back in both stores, the camera restarted with 82 = 0 stored, and plugging in then went straight to
        Storage with no selection screen. On a camera: not run.
    """
    return _value(f"app Set_CameraUserInfo {info} {value}", link)


AppKey = Literal["o", "u", "d", "l", "r", "m", "i", "zd"]


@command(*(f"app key {k}" for k in ("o", "u", "d", "l", "r", "m", "i", "zd")))
def app_key(link: Transport, letter: AppKey) -> None:
    """Send one of the application's factory key letters.

    Use this in a lab script to navigate a menu path. Over USB Storage, the camera ignored the command (camera-1,
    2026-12-07: sent MENU twice with no change on the monitor).

    Args:
        link: An open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        letter: The key letter to send: 'o' sends ``app key o`` (posts an OK key press and release, key 0x04,
            through 0x7E880EFF); 'u' sends ``app key u`` (posts an up key press and release, key 0x05, through
            0x7E880EFF); 'd' sends ``app key d`` (posts a down key press and release, key 0x06, through 0x7E880EFF);
            'l' sends ``app key l`` (posts a left key press and release, key 0x07, through 0x7E880EFF); 'r' sends
            ``app key r`` (posts a right key press and release, key 0x08, through 0x7E880EFF); 'm' sends ``app key
            m`` (posts a MENU key press and release, key 0x89, through 0x7E880EFF); 'i' sends ``app key i`` (posts
            an INFO key press and release, key 0x1205, through 0x7E880EFF); 'zd' sends ``app key zd`` (posts an Fn
            key press and release, key 0x0B, through 0x7E880EFF; help lists ZOOMDOWN, and the SDK table names key
            0x0B CUSTOM_KEY).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> app_key(link, 'o')

    Camera:
        ``app key o``: Posts an OK key press and release (key 0x04) through 0x7E880EFF. Evidence: verified in the
        emulator lab; makes the same call at 0x7E880F0C as the physical key and produces the same screen. ``app key
        u``: Posts an up key press and release (key 0x05) through 0x7E880EFF. Evidence: verified in the emulator
        lab; makes the same call at 0x7E880F0C as the physical key. ``app key d``: Posts a down key press and
        release (key 0x06) through 0x7E880EFF. Evidence: verified in the emulator lab; makes the same call at
        0x7E880F0C as the physical key. ``app key l``: Posts a left key press and release (key 0x07) through
        0x7E880EFF. Evidence: verified in the emulator lab; makes the same call at 0x7E880F0C as the physical key.
        ``app key r``: Posts a right key press and release (key 0x08) through 0x7E880EFF. Evidence: verified in the
        emulator lab; makes the same call at 0x7E880F0C as the physical key. ``app key m``: Posts a MENU key press
        and release (key 0x89) through 0x7E880EFF. Evidence: verified in the emulator lab; makes the same call at
        0x7E880F0C as the physical key and produces the same screen. ``app key i``: Posts an INFO key press and
        release (key 0x1205) through 0x7E880EFF. Evidence: verified in the emulator lab; makes the same call at
        0x7E880F0C as the physical key and produces the same screen. ``app key zd``: Posts an Fn key press and
        release (key 0x0B; help lists ZOOMDOWN, and the SDK table names key 0x0B CUSTOM_KEY) through 0x7E880EFF.
        Evidence: verified in the emulator lab; makes the same call at 0x7E880F0C as the physical key.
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
    """Return the settings table mapping each info id to (current, stored, bank 0, bank 1, unknown).

    This captures a settings snapshot and is the command sent by `epm2mod camera snapshot`. Diffing two dumps
    identifies which id a menu action changed. Prefer ``camrecipes.snapshot_settings``.

    Args:
        link: An open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``@S``: Start of the table. ``@D<id>``: Info id, from 0 to 1034 (736 rows). ``column 1``: Current value
        currently in use by the camera; written by `app Set_CameraInfo` and the menus. ``column 2``: Stored value
        restored on a mode change; written by `app Set_CameraUserInfo` and the menus. ``column 3``: Bank 0 copy in
        flash; a bank save (mode change, power-off, or Myset save) copies the stored value here for ids that the
        current mode's bank list assigns to bank 0. ``column 4``: Bank 1 copy in flash; works the same way for ids
        in bank 1 (scene, ART, and some P/A/S/M groups). ``column 5``: Always 0 so far; meaning unknown. ``@E``: End
        of the table; a snapshot missing this marker is truncated.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> getmodeinfo(link)

    Camera:
        ``app tool getmodeinfo``: Prints @D<id>,<cur>,... for all 736 info ids (about 12 KiB) as a settings
        snapshot. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot):
        13,115 B, 736 ids of console text, 0 card writes.
    """
    line = "app tool getmodeinfo"
    return _table(link.shell(line), line)


@command("app tool getmodeconf")
def getmodeconf(link: Transport) -> dict[InfoId, tuple[int, ...]]:
    """Return the mode configuration mapping each info id to two numbers of unknown meaning.

    Args:
        link: An open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``@S, @E``: Start and end markers. ``@D<id>,<a>,<b>``: An info id and two numbers of unknown meaning
        (camera: 40,0,2 and 692,25,4).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the load code for each prm store (meaning unknown).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``one line per store``: One code per store (FlD, ElR, BlD, MlR on the camera); the meanings are unknown.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return a factory debug dump of a task's state (``take dbginfo``, ``cam mem`` ...).

    Use this to inspect the capture sequence's state and history after an action.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        what: Which command to send: 'take dbginfo' sends ``take dbginfo`` (prints the take sequence state: state,
            history, takerdy, takepic, recview, and live bulb); 'cam dbginfo' sends ``cam dbginfo`` (prints the cam
            module state: status, power count, still phases, and frame sync); 'cam mem' sends ``cam mem`` (prints
            the camera task memory pools for small and large block use); 'rec dbginfo' sends ``rec dbginfo`` (prints
            the record threads with id, address, and state, along with the main, prepro, image, view, ext, file, and
            sound states); 'play info' sends ``play info`` (prints the play frame table: id, picture number, and
            names); 'lens data lens' sends ``lens data lens`` (with no value, prints the list of values; a value of
            0-255 prints that block of lens or adapter data from the driver's RAM copy, with 255 printing all
            blocks); 'exp info' sends ``exp info`` (prints the take_expose state: state, live view, mode, clip, and
            multi); 'ui key okey' sends ``ui key okey`` (prints the key matrix state); 'file dbginfo' sends ``file
            dbginfo`` (prints the file system queues, including fileclbk jobs showing whether card writes are busy,
            memory blocks, and the SD controller); 'mec info' sends ``mec info`` (prints the shutter client,
            counters, and event semaphores).

    Returns:
        For 'take dbginfo': ``--takeseq--, --takerdy--, --takepic--, record view, live bulb``: The capture
        sequence's internal state; most field meanings are unknown. For 'cam dbginfo': ``-[file.c]- blocks``: The
        camera module's internal state per source file, such as `Status [00](IDLE)`; most field meanings are
        unknown. For 'cam mem': ``Used Block, Used Block Max Num``: Current and peak blocks in use per pool (Small,
        Large). ``Used Block Size, Used Block Max Size``: Current and peak block size in use. ``Area Size / Used
        Size``: Pool size (Small) or bytes in use (Large). For 'rec dbginfo': ``TH rows``: The record module's 30
        threads; field meanings are unknown. ``state blocks``: Main, prepro, image, view, ext, file, and sound
        states; meanings are unknown. For 'play info': ``id, x, y, rx, ry, px, py``: A playback frame's id and
        positions. ``flag``: Frame flags (meaning unknown). ``picno``: Picture number. ``pname, oname``: Names
        (meaning unknown). For 'lens data lens': ``usage text``: Block numbers 0 to 33 and their names
        (LENS_INFO_STATE ...); the command is never sent with a block number. For 'exp info': ``--take_expose--,
        --g_take_expose--``: Capture exposure state (state, live_view, timer_flag ...); most field meanings are
        unknown. For 'ui key okey': ``ui_key NAME event``: The state of a switch (LpSw, Powr, MdDi, MdaC ...).
        ``key_matrix_*``: Raw key matrix registers. For 'file dbginfo': ``==== name ==== blocks``: The file system's
        callback job, memory pools, sector semaphore, and SD interface state; most field meanings are unknown. For
        'mec info': ``--MEC SHUTTER--, --MEC PCNT--, --MEC SEM--, --MEC MONITOR--``: The mechanical shutter driver's
        state; most field meanings are unknown.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> debug_dump(link, 'take dbginfo')
        Dump(lines=('--takeseq--', 'state\\t\\t 00000000', 'ev_mask\\t\\t 00000007', 'history\\t\\t<14 >14 <19 ...

    Camera:
        ``take dbginfo``: Prints the take sequence state: state, history, takerdy, takepic, recview, and live bulb.
        Evidence: verified in the emulator lab, including 2026-12-07 s10 (fresh boot): 1,066 B of console text, 0
        card writes. ``cam dbginfo``: Prints the cam module state: status, power count, still phases, and frame
        sync. Evidence: verified in the emulator lab, including 2026-12-07 s10 (fresh boot): 7,161 B of console
        text, 0 card writes. ``cam mem``: Prints the camera task memory pools (small and large block use). Evidence:
        verified in the emulator lab 2026-12-07 s10: 361 B, 0 card writes. ``rec dbginfo``: Prints the record
        threads (id, address, state) and the main, prepro, image, view, ext, file, and sound states. Evidence:
        verified in the emulator lab, including 2026-12-07 s10 (fresh boot): 1,937 B of console text, 0 card writes.
        ``play info``: Prints the play frame table (id, picture number, names). Evidence: verified in the emulator
        lab. ``lens data lens``: With no value, prints the list of values; a value of 0-255 prints that block of
        lens or adapter data from the driver's RAM copy (255 prints all blocks). Evidence: verified in the emulator
        lab 2026-12-07 s10: with no value it prints the usage text and the block list, 0 card writes. ``exp info``:
        Prints the take_expose state (state, live view, mode, clip, multi). Evidence: verified in the emulator lab,
        including 2026-12-07 s10 (fresh boot): 359 B of console text, 0 card writes. ``ui key okey``: Prints the key
        matrix state. Evidence: verified in the emulator lab. ``file dbginfo``: Prints the file system queues
        (fileclbk jobs: card write busy), memory blocks, and the SD controller. Evidence: verified in the emulator
        lab, including 2026-12-07 s10 (fresh boot): 1,773 B of console text, 0 card writes. ``mec info``: Prints the
        shutter client, counters, and event semaphores. Evidence: verified in the emulator lab.
    """
    return _dump(link.shell(what))


class DebugLevels(NamedTuple):
    """The playback debug levels of ``play dbglv``."""

    debug: int
    dump: int


@command("play dbglv")
def play_dbglv(link: Transport) -> DebugLevels:
    """Return the playback debug level and dump level.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``DbgLv:``: Playback debug level. ``DumpLv:``: Playback dump level.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> play_dbglv(link)
        DebugLevels(debug=0, dump=0)

    Camera:
        ``play dbglv``: Prints the levels when called without arguments; sets them when arguments are given.
        Evidence: verified in the emulator lab.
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
    """Run ``link.shell(line)`` in a thread, waiting at most ``timeout`` s.

    Use this for commands that can hang the camera's USB handler, such as ``mov exec``: the call returns or raises
    after ``timeout`` s instead of blocking forever. For any other command, call its primitive directly.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        line: A single allow-listed line, sent as is.
        timeout: Maximum time to wait for a response, in seconds.

    Returns:
        The camera's response text.

    Raises:
        UnavailableError: No response arrived in time (the camera will stop responding to all USB operations until
            it is powered off), or the link raised an error.
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.

    Example:
        >>> timed_shell(link, "mov exec 1", LINE_WAIT)
        'mov_dbg_exec \\n 00000001\\n...'

    Camera:
        ADJ op 0x902B sub-op 15 (the shell line), run from a helper thread. Example of a line that never responded:
        camera 2026-12-12, movx2 (``mov exec 1`` sent 0.3 s after an end).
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

    This function does not check the movie task's state: a command sent in a state that does not accept it never
    responds. Use ``camrecipes.start_recording`` and ``camrecipes.stop_recording`` instead.

    This invokes the movie task's own start and end below the GUI. Use the recipes: sending a start outside state 2,
    or an end outside state 6 or 10, never responds, and the camera will then stop responding to all other USB
    operations.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        n: 1 sends ``mov exec 1`` (MOV_CMD_RECORD_START); 2 sends ``mov exec 2`` (MOV_CMD_RECORD_END).
        timeout: Maximum time to wait for a response, in seconds; None uses ``LINE_WAIT`` (15 s).

    Returns:
        ``MovReply``: The command the movie task accepted (MOV_CMD_RECORD_START or MOV_CMD_RECORD_END, or None if
        the response names neither) and the raw response text.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> mov_exec(link, 1).command
        'MOV_CMD_RECORD_START'

    Camera:
        ``mov exec`` at 0x7E6D1A9B posts the command to MOV_TASK (0x7E6DDA43 at 0x7E6D1B2E) and waits indefinitely
        for its reply (0x7E506A9A). Verified on the camera 2026-12-12: movx1 (start), movx3 (the two ends), and
        movx2 (a start sent 0.3 s after an end never responded).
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
    """Return the movie live view's start flag and running flag.

    Read these before and during a recording to see which movie task state a recording requires.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``ucStateThroughStart``: The movie live-view start flag; 0 in the lab (no live view).
        ``ucStateThroughNormal``: The movie live-view running flag; 0 in the lab.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> mov_through(link)
        ThroughFlags(start=0, running=0)

    Camera:
        ``mov through``: Prints MOV_TASK's movie live-view flags ucStateThroughStart and ucStateThroughNormal (`mov`
        table 0x7E732784, handler 0x7E6CA89B). Evidence: verified in the emulator lab 2026-12-12 on usb-tools-5:
        responded twice, `app show hist` responded afterward, 0 card writes.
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
    """Return the identity of the mounted lens or adapter.

    Read which lens is mounted: its id, serial number, and firmware version. Prefer ``camrecipes.read_lens`` when
    reading the lens.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        part: Which command to send: 'lens' sends ``lens confdata lens`` (prints lens configuration data); 'adapter'
            sends ``lens confdata adapter`` (prints adapter configuration data).

    Returns:
        For 'lens': ``id``: The lens identity; all 0 if no lens is mounted. ``serial_number``: The lens serial
        number; empty if no lens is mounted. ``firm_version``: The lens firmware version, where 1004 = 1.004
        (inferred). For 'adapter': ``id``: The adapter identity; all 0 if no adapter is mounted. ``serial_number``:
        Empty if no adapter is mounted. ``firm_version``: 0 if no adapter is mounted.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> lens_confdata(link, 'lens')
        LensInfo(id=(0, 0, 14, 10, 0, 0), serial='ABJG27304', firmware=1004)

    Camera:
        ``lens confdata lens``: Prints configuration data. Evidence: verified in the emulator lab, including
        2026-12-07 s10 (adapter tested too). ``lens confdata adapter``: Prints the adapter configuration data.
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
    """Return a lens driver status word: focus limit switch, LLPSW, lens power, or polling (1 while polling).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        name: Which command to send: 'fcslimitsw' sends ``lens fcslimitsw`` (focus limit switch); 'llpsw' sends
            ``lens llpsw`` (LLPSW state); 'pow' sends ``lens pow`` (lens power state); 'polling' sends ``lens
            polling`` (polling state).

    Returns:
        For 'fcslimitsw': ``FOCUS LIMIT SW :``: The lens focus limit switch state; value meanings are unknown. For
        'llpsw': ``LLPSW :``: A lens switch state; meaning is unknown. For 'pow': ``LENS POW :``: Lens power state;
        0 was seen with power on (value meanings are unknown). For 'polling': ``LENS POLLING :``: 1 while the camera
        is polling the lens (inferred).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the factor that powered the camera on (0x0C seen over USB; meaning of the values is unknown).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``key_poweron_factor =``: the factor that powered the camera on; value meanings are unknown (0x0C seen over
        USB).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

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
    """Read the battery voltage as raw 16-bit and 8-bit ADC values (not in volts).

    Record the battery level before a long test. Prefer ``camrecipes.read_battery``.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``vbat16``: raw 16-bit ADC reading of the battery voltage (not in volts). ``vbat8``: the same reading as an
        8-bit value.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> pwr_vbat(link)
        BatteryAdc(adc16=820, adc8=205)

    Camera:
        ``pwr vbat``: Battery voltage (ADC). Evidence: verified in the emulator lab; verified in the emulator lab
        2026-12-07 s10 (fresh boot): 55 B of console text, 0 card writes.
    """
    line = "pwr vbat"
    text = link.shell(line)
    return BatteryAdc(_hex("vbat16", text, line), _hex("vbat8", text, line))


PwrWord = Literal["vac", "tmp", "get_src", "level"]
_PWR_NAMES = {"vac": "vac", "tmp": "tmp", "get_src": "src", "level": "Level"}


@command("pwr vac", "pwr tmp", "pwr get_src", "pwr level")
def pwr(link: Transport, name: PwrWord) -> int:
    """Read a power value: raw ADC for ``vac`` and ``tmp``, power source for ``get_src`` (0x200 for battery), or
    percentage for ``level``.

    Prefer ``camrecipes.read_battery``.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        name: Command to send: 'vac' sends ``pwr vac`` (AC voltage); 'tmp' sends ``pwr tmp`` (temperature ADC);
            'get_src' sends ``pwr get_src`` (power source); 'level' sends ``pwr level`` (battery level).

    Returns:
        For 'vac': ``vac :``: raw ADC reading of the supply (not in volts). For 'tmp': ``tmp :``: raw temperature
        ADC reading (unit unknown). For 'get_src': ``src :``: the power source (0x200 for battery on the camera,
        0x100 in the lab). For 'level': ``Level :``: battery level as a percentage (0x64 = 100).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> pwr(link, 'vac')
        820

    Camera:
        ``pwr vac``: AC voltage. Evidence: verified in the emulator lab. ``pwr tmp``: Temperature ADC. Evidence:
        verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 32 B of console
        text, 0 card writes. ``pwr get_src``: Power source. Evidence: verified in the emulator lab. ``pwr level``:
        Battery level. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh
        boot): 36 B of console text, 0 card writes.
    """
    line = f"pwr {name}"
    return _hex(_PWR_NAMES[name], link.shell(line), line)


@command("pwr pbhtmp")
def pwr_pbhtmp(link: Transport) -> int | None:
    """Read the battery holder temperature; returns None on this camera body because it has no such sensor.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``no tmp``: this camera body has no grip temperature sensor.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the shell's current working folder, such as ``sd:``.

    Check the current folder before running `file memdump`.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``device and folder``: for example, `sd:`.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> file_pwd(link)
        'sd:'

    Camera:
        ``file pwd``: Prints the shell's working folder. Evidence: verified in the emulator lab.
    """
    return link.shell("file pwd").strip()


@command("file cd /")
def file_cd_root(link: Transport) -> str:
    """Change the shell's working folder to the card's root and return the new folder (``sd: /``).

    Run this before `file memdump`, which writes into the current folder.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``device and folder``: the new folder, `sd: /`.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> file_cd_root(link)
        'sd: /'

    Camera:
        ``file cd /``: Changes the shell's working folder to the card's root. Evidence: verified in the emulator
        lab; verified on the camera 2026-12-07 (camera-2); only `/` was tested, and memdump writes into this folder.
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
    """List the entries in the shell's current folder.

    Use this to inspect the card's files, find the newest file name, or locate EPM2MEM.BIN's cluster after a
    memdump.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``attr``: FAT attributes (0x10 for folder, 0x20 for file, 0x02 for hidden). ``cluster``: first cluster (for
        `file rawread -c`). ``size``: file size (folders report the cluster size). ``YYYY/MM/DD HH:MM:SS``:
        modification time. ``name``: entry name, with a trailing `/` for folders. ``status =``: 0x0000 when the
        listing succeeded.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> file_ls(link)
        (FileEntry(attr=16, cluster=9, size=262144, time='2026/11/12  5:59:48', name='DCIM/'), FileEntry ...

    Camera:
        ``file ls -l``: Lists the folder contents (name, cluster, size, date), giving the card file count and the
        last file name. Evidence: verified in the emulator lab.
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
    """Read one 512-byte card sector.

    Use this to read a card sector without a computer, such as sector 0.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        lba: A card sector number of up to 10 digits. Past the end of the card, the lab returned a status code and
            wrote nothing.

    Returns:
        ``status =``: 0x0000 when the sector was read. ``32 rows``: The first 512 bytes of the sector.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> file_rawread(link, 0)
        Sector(status=0, lba=None, data=b'\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x ...

    Camera:
        ``file rawread <lba>``: Prints one 512-byte sector in hex, either by LBA or by cluster and sector (also
        printing the LBA). Evidence: verified in the emulator lab 2026-12-07 s10: LBA 0 (the MBR) and -c 2 0, -c
        3334 0; card writes 0.
    """
    line = f"file rawread {lba}"
    return _sector(link.shell(line), line)


@command("file rawread -c <lba> <sector>")
def file_rawread_cluster(link: Transport, cluster: int, sector: int) -> Sector:
    """Read sector ``sector`` (0 to 7) of cluster ``cluster``.

    Use this to read back the file written by `file memdump` so the transcript contains the bytes. Prefer
    ``camrecipes.dump_memory``.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        cluster: A cluster number of up to 10 digits (from `file ls -l`). Past the end of the card, the lab returned
            a status code or read a file-system sector, and wrote nothing.
        sector: Sector 0 to 7 of a 4096-byte memdump within its cluster (lab: sectors 0 to 7 of EPM2MEM.BIN's
            cluster match the image).

    Returns:
        ``LBA:``: The sector number of that cluster sector. ``status =``: 0x0000 when read. ``32 rows``: The 512
        bytes of the sector.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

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
    """Write ``length`` bytes of block 0 RAM starting at ``address`` to EPM2MEM.BIN in the shell's folder, and return
    the status.

    Use this to read memory on the camera: dump it first, then run `file ls -l` and `file rawread -c` to bring the
    bytes back over USB. Use once per run. Prefer ``camrecipes.dump_memory``, which also reads the file back.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        address: The range must stay within block 0 RAM, 0x7E421020 to 0x7F1A0FE0.
        length: 16, 82, 256, or 512 to 4096 in steps of 512 (`memdump.lengths`, the lengths that ran in the lab).

    Returns:
        ``status =``: 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may appear first (meaning unknown).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> file_memdump(link, 0x7e47b368, 256)

    Camera:
        ``file memdump EPM2MEM.BIN <memaddr> <memlen>``: Writes LEN bytes of memory from (ADR & 0x1FFFFFFF) |
        0xA0000000 (the uncached alias) to NAME (8.3) in the shell's folder. Whole sectors are written, the file
        size is LEN, and any existing NAME is replaced. Evidence: verified in the firmware code at 0x7E5C3415;
        verified in the emulator lab 2026-12-07 s10: 256 B at 0x7E47B368 matched the image and lab RAM; a failed
        write (status 0x1418, seen on a second card write in one boot) removed the file of that name.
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
    """Write part ``part`` of screen grab ``grab`` (1 to 9) to the card, and return the status. Card scripts only: the
    guard rejects this command over the USB cable.

    Use this to capture a screen grab from a camera script while a menu is shown; the project's grab-to-PNG tool
    combines parts A and B into a PNG.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        grab: 1 to 9, used as the screen grab number in the file name; the address and length are fixed.
        part: Which command to send: 'A' sends ``file memdump EPM2S<grab>A.BIN be1f4200 2150400`` (writes the
            display planes to EPM2S<grab>A.BIN in the card's root: two pages each of the 8-bit menu and icon plane
            (896 x 600 bytes per page) and of the two 4-bit planes (448 x 600 bytes per page), 0xBE1F4200 to
            0xBE4011FF); 'B' sends ``file memdump EPM2S<grab>B.BIN 605afaf4 1184`` (writes the RAM copies of the
            8-bit plane's palette (128 words) and the shade plane's palette (16 words), each twice, to
            EPM2S<grab>B.BIN); 'C' sends ``file memdump EPM2S<grab>C.BIN 605d7d48 408`` (writes the play buffer
            table (17 records of 24 bytes: size words and the address of each YC buffer) to EPM2S<grab>C.BIN); 'D'
            sends ``file memdump EPM2S<grab>D.BIN be016000 883200`` (writes the MENU_BG memory area to
            EPM2S<grab>D.BIN: the buffer where a menu's background picture is decoded (0xBE016000) and, starting at
            offset 0xAC840, the buffer where the picture's JPEG file was read); 'E' sends ``file memdump
            EPM2S<grab>E.BIN bd73e000 3145728`` (writes the two pages of the display's video plane (memory area
            Video, 1024 x 768 pixels of 2 bytes per page) to EPM2S<grab>E.BIN); 'F' sends ``file memdump
            EPM2S<grab>F.BIN 60505f40 512`` (writes 512 bytes of the display driver's state to EPM2S<grab>F.BIN: the
            word at offset 0 is the address of the video page currently shown on screen); 'G' sends ``file memdump
            EPM2S<grab>G.BIN 6059a8b0 8192`` (writes the RAM copy of the picture area's directory to
            EPM2S<grab>G.BIN: a 32-byte header followed by one 16-byte record per ROM picture containing its flash
            address and length); 'H' sends ``file memdump EPM2S<grab>H.BIN 60515000 4096`` (writes the memory
            manager's table of areas to EPM2S<grab>H.BIN: 52-byte records, each holding an area's name, the address
            of its first buffer, buffer size, buffer count, and area id); 'I' sends ``file memdump EPM2S<grab>I.BIN
            b7636200 1048576`` (writes 1 MiB from the first buffer of the HIGH_ISO memory area (0xB7636200, buffers
            of 0x43C80 bytes) to EPM2S<grab>I.BIN: on the camera, playback's histogram display showed 0xB7636240, a
            640 x 480 picture).

    Returns:
        ``status =``: 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may appear first (meaning unknown).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> file_memdump_grab(link, 1, 'A')

    Camera:
        ``file memdump EPM2S<grab>A.BIN be1f4200 2150400``: Writes the display planes to EPM2S<grab>A.BIN in the
        card's root: two pages each of the 8-bit menu and icon plane (896 x 600 bytes per page) and of the two 4-bit
        planes (448 x 600 bytes per page), 0xBE1F4200 to 0xBE4011FF. Evidence: verified in the firmware code at
        0x7E5C3415 (one write request from the uncached alias, with no length limit); verified in the emulator lab
        2026-12-08: from a runner 2 script on armed-2 (Disable IBIS) with the mode screen and two menus showing, 9
        dumps in each of 3 runs returned status 0, and the PNG built from parts A and B matched the lab's own
        screenshot of that moment pixel for pixel; verified on the camera 2026-12-09 (script myset-panel-4 on build
        myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, with the card file at the requested
        length. ``file memdump EPM2S<grab>B.BIN 605afaf4 1184``: Writes the RAM copies of the 8-bit plane's palette
        (128 words) and the shade plane's palette (16 words), each twice, to EPM2S<grab>B.BIN. Evidence: verified in
        the emulator lab 2026-12-08, as with part A: the words matched the display controller's palette registers at
        each grab; verified on the camera 2026-12-09 (script myset-panel-4 on build myset-panel-4, Disable IBIS):
        status 0 at five stops of the mode screen, with the card file at the requested length. ``file memdump
        EPM2S<grab>C.BIN 605d7d48 408``: Writes the play buffer table (17 records of 24 bytes: size words and the
        address of each YC buffer) to EPM2S<grab>C.BIN. Evidence: verified in the emulator lab 2026-12-08: status 0,
        with the table all zero in the lab (no picture is played there); not run on a camera. ``file memdump
        EPM2S<grab>D.BIN be016000 883200``: Writes the MENU_BG memory area to EPM2S<grab>D.BIN: the buffer where a
        menu's background picture is decoded (0xBE016000) and, starting at offset 0xAC840, the buffer where the
        picture's JPEG file was read. Evidence: verified in the emulator lab 2026-12-09: from the script
        modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in
        each of 3 runs; the area's address and size match the memory table (0x60515000), and the JPEG held in the
        lab's picture area was complete at offset 0xAC840 after the load; verified on the camera 2026-12-09 (script
        myset-panel-4 on build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, with the
        card file at the requested length. ``file memdump EPM2S<grab>E.BIN bd73e000 3145728``: Writes the two pages
        of the display's video plane (memory area Video, 1024 x 768 pixels of 2 bytes per page) to EPM2S<grab>E.BIN.
        Evidence: verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on
        myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the display
        controller's register +0x3C names one of the two pages while the mode screen is shown, and the picture is
        resized into it; the lab moves no pixels; verified on the camera 2026-12-09 (script myset-panel-4 on build
        myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, with the card file at the requested
        length. ``file memdump EPM2S<grab>F.BIN 60505f40 512``: Writes 512 bytes of the display driver's state to
        EPM2S<grab>F.BIN: the word at offset 0 is the address of the video page currently shown on screen. Evidence:
        verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3
        (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the word matched the display
        controller's register +0x3C after each of three picture loads; verified on the camera 2026-12-09 (script
        myset-panel-4 on build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, with the
        card file at the requested length. ``file memdump EPM2S<grab>G.BIN 6059a8b0 8192``: Writes the RAM copy of
        the picture area's directory to EPM2S<grab>G.BIN: a 32-byte header followed by one 16-byte record per ROM
        picture (flash address, length). Evidence: verified in the emulator lab 2026-12-09: from the script
        modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in
        each of 3 runs; verified in the firmware code at 0x7E674DF5 (the copy from flash 0x41040000) and 0x7E6753CC
        (the reader); verified on the camera 2026-12-09 (script myset-panel-4 on build myset-panel-4, Disable IBIS):
        status 0 at one stop of the mode screen, with the card file at the requested length. ``file memdump
        EPM2S<grab>H.BIN 60515000 4096``: Writes the memory manager's table of areas to EPM2S<grab>H.BIN: 52-byte
        records, each holding an area's name, the address of its first buffer, buffer size, buffer count, and area
        id. Evidence: verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on
        myset-panel-3 (Disable IBIS) at the mode screen, status 0 in each of 3 runs; the table's addresses for Osd8,
        Osd16, and Osd256 match the display planes; verified on the camera 2026-12-09 (script myset-panel-4 on build
        myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, with the card file at the requested
        length. ``file memdump EPM2S<grab>I.BIN b7636200 1048576``: Writes 1 MiB from the first buffer of the
        HIGH_ISO memory area (0xB7636200, buffers of 0x43C80 bytes) to EPM2S<grab>I.BIN: on the camera, playback's
        histogram display showed 0xB7636240, a 640 x 480 picture. Evidence: verified on the camera 2026-12-11: part
        F of guide-shots run 1, stop 8, and run 2, stop 3 (playback's histogram display) names 0xB7636240; run 2's
        part I contained the picture there, and the memory table (part H, release14 run 1) lists HIGH_ISO's first
        buffer at 0xB7636200, size 0x43C80, 71 buffers; verified in the emulator lab 2026-12-11: status 0 in a
        one-line probe script at live view across 3 runs, and the camera started up again normally.
    """
    line = f"file memdump EPM2S{grab}{part}.BIN {GRAB_PARTS[part]}"
    return _status(link.shell(line), line)


# --- the others


@command("damage get")
def damage_get(link: Transport) -> int:
    """Return the number of damage records kept by the firmware.

    Use this to check whether the camera has recorded a fault.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``damage num:``: The count of recorded damage events (inferred from the name).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return each resource mode and its number.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``RES_MODE_* rows``: Each resource mode and its number.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the shell's command families.

    This is a harmless first command to verify that the USB connection works.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        ``Usr commands:``: The 54 command family names.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Print ``word`` (1 to 32 letters, digits, ``_``, ``.``, or ``-``) and return the response.

    Use this to insert a marker into a transcript.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        word: 1 to 32 letters, digits, `_`, `.`, or `-`.

    Returns:
        ``the word``: The argument, unchanged.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> echo(link, 'marker')
        'marker'

    Camera:
        ``echo <word>``: Prints its arguments (useful as a marker in a transcript). Evidence: verified in the
        emulator lab.
    """
    return link.shell(f"echo {word}").strip()


@command("mcon Get_CameraInfo <info>")
def mcon_get_camera_info(link: Transport, info: InfoId) -> int:
    """Read a setting's value through the mode controller.

    Returns the same value as `app Get_CameraInfo`.

    Args:
        link: An open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        info: One of `info_ids`: the 736 IDs from 0 to 1034 listed by `app tool getmodeinfo`.

    Returns:
        ``value:``: The setting's value. See the Settings table in the camera API reference for its meaning.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's reply could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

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
    """Read the mode controller's camera state (``camera_get``) or shooting mode number (``camera_get2``).

    Args:
        link: An open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        which: Which command to send: 'camera_get' sends ``mcon if camera_get``, which prints the mcon camera state
            (0 for P, 1 after a mode change in the lab); 'camera_get2' sends ``mcon if camera_get2``, which prints
            the shooting mode (1 for P, 2 for A, 4 for M in the lab).

    Returns:
        For 'camera_get': ``value:`` is 0 in P at startup and 1 after a mode change in the lab; its meaning is
        unknown. For 'camera_get2': ``value:`` is a mode number; the meaning of each number is unknown.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's reply could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> mcon_camera_get(link, 'camera_get')
        0

    Camera:
        ``mcon if camera_get``: Prints the mcon camera state (0 for P, 1 after a mode change in the lab). Evidence:
        verified in the emulator lab. ``mcon if camera_get2``: Prints the shooting mode (1 for P, 2 for A, 4 for M
        in the lab). Evidence: verified in the emulator lab.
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
    """Call an SDK test wrapper (``query`` from ``sdk_queries``, ``arguments`` from ``sdk_query_args``).

    Reads state through the camera's API; see the table of queries. Prefer ``camrecipes.read_shutter_count`` for
    l06.

    Args:
        link: An open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        query: One of 'l01', 'l04', 'l05', 'l06', 'l07', 'l08', 'A06', 'A07', 'A08', 'A12', 'A13', 'A20', 'A21',
            'A22', 'A27', 'A29', 'A34', 'B02', 'B08', 'B22', 'B27', 'E01', 'F01', 'F02', 'F03', 'F06', 'F13', 'F19',
            'F20', 'M03', 'M09', 'M12', 'M16', 'M17', 'M30', 'M35', 'M37', 'M39', 'M57', 'M71', 'M75', 'M77'—one of
            `sdk_queries` in the table below.
        arguments: Only the arguments tested in the lab, listed in `sdk_query_args` (the Sent with column of the
            table below); a query without an entry takes no arguments.

    Returns:
        ``Class::method``: The API method called by the query, for example `Maintenance::getApiVersion`. ``result``:
        The method's result code. ``NAME value lines``: The values returned by the method; `sdk api l06` returns
        API_MAINTENANCE_* counters in hex (RELEASE is the shutter count).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's reply could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> sdk_api(link, 'A21')
        SdkReply(method='CameraCommon::getModeDialState', values={}, words=('API_MODE_DIAL_P',))

    Camera:
        ``sdk api <query>``: The 636 SDK API wrappers; classes are listed in the SDK API table of the camera shell
        guide. Evidence: verified in the emulator lab (NOTES 2).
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
    """Return the maintenance counters from ``sdk api l06`` by name (RELEASE is the shutter count).

    Pass the reply from ``sdk_api(link, "l06")``. ``camrecipes.read_shutter_count`` handles both steps.

    Args:
        reply: An ``sdk api`` reply (``SdkReply``), typically from query l06.

    Returns:
        A mapping from counter name (without the API_MAINTENANCE_ prefix) to count. RELEASE is the number of
        pictures taken.

    Raises:
        None.

    Example:
        >>> counters(sdk_api(link, "l06"))["RELEASE"]
        13214

    Camera:
        Maintenance counters from ``sdk api l06`` (API_MAINTENANCE_*); camera 2026-12-07 and every release run.
    """
    head = "API_MAINTENANCE_"
    return {
        k[len(head) :]: int(v, 16)
        for k, v in reply.values.items()
        if k.startswith(head)
    }


# --- firmware operations and memory words


def peek(link: Transport, address: Address, length: int) -> bytes:
    """Read ``length`` bytes of camera RAM starting at ``address`` (uncached view, even address, at most 2 MiB).

    This is the raw read behind every memory-word function below. Use a named word function when one exists; use
    peek for stream and page data. The link validates the range before sending.

    Args:
        link: An open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        address: Starting address in the uncached view (0xA0000000 and up); must be even.
        length: Number of bytes to read, from 2 to ``camlink.PEEK_MAX``.

    Returns:
        The ``length`` bytes read.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> peek(link, MOV_STATE, 4)
        b'\\x02\\x00\\x00\\x00'

    Camera:
        The project's peek PTP operation (``camlink.PEEK``) in the usb-tools builds; camera 2026-12-11 (the live
        view stream) and 2026-12-12.
    """
    return link.peek(address, length)


#: A PTP object handle, as GetObjectHandles lists it (one file or folder on the card).
ObjectHandle = NewType("ObjectHandle", int)


def delete_object(link: Transport, handle: ObjectHandle) -> int:
    """Delete one object from the card using PTP DeleteObject and return the camera's response code.

    This removes the file immediately without any checks; use ``camrecipes.delete_empty_movies``, which deletes only
    the empty movie files (.MOV of 0 bytes), once the card is idle.

    Args:
        link: An open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        handle: The object's handle (``ObjectHandle``) from GetObjectHandles.

    Returns:
        The PTP response code: 0x2001 if deleted; any other code (for example, 0x2009 for no such object or 0x200F
        for write-protected) leaves the card unchanged.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> delete_object(link, ObjectHandle(0x101))
        8193

    Camera:
        PTP operation 0x100B DeleteObject, the only operation in ``camlink.WRITE_OPS``. Not yet run on the camera.
    """
    return link.write(DELETE_OBJECT, [handle])


def live(link: Transport, mode: LiveMode) -> int:
    """Send the 0x9487 live command with ``mode`` and return the camera's response code.

    Starts or ends the camera's PC shooting session. ``camlive.start_session`` sends the appropriate mode; call this
    directly only to open or close a session manually.

    Args:
        link: An open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        mode: The session mode (``LiveMode``): SHOOT, the WRITES_OFF variants, OPEN_ONLY, or END_SESSION.

    Returns:
        The camera's PTP response code (0x2001 means OK).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> live(link, LiveMode.SHOOT_WRITES_OFF)
        8193

    Camera:
        PTP operation 0x9487 live (``camlink.LIVE_PARAMETERS``); camera 2026-12-11 and 2026-12-12 (MTP runs).
    """
    return link.live(int(mode))


def word(link: Transport, address: Address) -> int:
    """Read the 32-bit word at ``address``.

    Reads a single little-endian 32-bit word using one peek. The state-word functions below build on it.

    Args:
        link: An open camera link (``camlink.open_shell`` or ``camlink.open_link``).
        address: Address of the word in the uncached view; must be a multiple of 2.

    Returns:
        The word's value.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> word(link, MOV_STATE)
        2

    Camera:
        A single 4-byte ``peek``; camera 2026-12-12.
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
    """Read MOV_TASK's state number.

    States: 2 is ready (movie live view), 5 is starting, 6 is recording, 10 is ending, and 11 is returning to ready.
    Recording can only start in state 2 and first end in state 6; ``camrecipes.movie_ready`` and ``stop_recording``
    check this for you.

    Args:
        link: An open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The state number.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> mov_task_state(link)
        2

    Camera:
        Word (4) of MOV_TASK's context, ``MOV_STATE`` 0xA05B03D0 (dispatcher 0x7E6C3FD8); camera 2026-12-12, movx2.
    """
    return word(link, MOV_STATE)


def mov_task_function(link: Transport) -> int:
    """Return MOV_TASK's current state function.

    This is the function MOV_TASK runs in its current state. Read it together with the state number: a command is
    sent only when both agree (``MOV_FN_READY`` with 2, ``MOV_FN_RECORDING`` with 6, ``MOV_ENDED`` with 10).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The address of the state function, for example 0x7E6C48D0 (ready).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the words of ``STOP_WORDS``, keyed by name.

    Read this when a recording stops on its own to tell apart an error, a buffer overflow, and the time limit.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        A mapping of name to word for each entry in ``STOP_WORDS``: MOVREC's function and state, its stop cause (3
        for error, 4 for buffer overflow, 5 for time limit), and the AVSCA stop word (1 after an error, overflow, or
        stop).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> movrec_stop_words(link)["MOVREC stop cause (byte 0)"]  # 5: the time limit

    Camera:
        0x605B1F48/4C, 0x602ADFF4 (set at 0x7E6EED69, 0x7E6EED7D, 0x7E6EE006), and 0x60730810 (0x7E6D8900); read and
        reported on the camera 2026-12-12.
    """
    return {
        name: struct.unpack("<I", link.peek(a, n))[0]
        for name, (a, n) in STOP_WORDS.items()
    }


#: The card runner's copy of the GUI state (u16; log-menu's state block 0xBE4FD040 + 86, set at each change of state;
#: the card runner is in every usb-tools build). Still-shooting live view is 0x51xx.
GUI_STATE = Address(0xBE4FD096)


def gui_state(link: Transport) -> int:
    """Return the camera's current GUI state.

    Indicates which screen the camera is showing: 0x5000 for live view at start-up, 0x5100 for still live view,
    0x5101 for focusing, 0x5300 for live view while shooting for the PC, 0x5302 for saving a photo taken during a
    recording, and 0x6003 for the USB screen. Use ``camrecipes.return_to_live_view`` to return to live view.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The 16-bit GUI state value.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return True while the camera is writing a photo to the card (``MEDIA_WRITING``).

    Send only peeks while this is True: a card scan or a movie line while saving a photo froze the camera. Use
    ``camrecipes.wait_card_idle`` to wait until it finishes.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        True while the camera is writing a photo to the card.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the media state read by the movie start check: the override if set, otherwise the card's state (0xF000
    when ready).

    A movie starts only when the state is 0xF000 (card ready). ``camh264`` reads this before starting to report a
    missing or full card.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The media state: 0xF000 for ready; 0x1001 for no card.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the recorder's frame limit (in frames; 47850 on the camera, 2026-12-11).

    This is the number of frames after which the recorder stops on its own; ``camh264`` restarts before reaching it.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The frame limit (47850 on the camera).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> recorder_limit(link)
        47850

    Camera:
        Field (40) of the recorder's context, ``LIMIT`` 0xA05B1D44; camera 2026-12-11.
    """
    return word(link, LIMIT)


def card_write_switch(link: Transport) -> int:
    """Return the card-write switch word: 0 when off, otherwise 1 + the number of movie writes skipped.

    Indicates whether the usb-tools build skips writing the movie to the card (live 0x101 and 0x102 turn it on).

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        0 when the movie is written to the card; otherwise 1 + the number of movie writes skipped.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the pool table word holding the H.264 stream's start address (0 until a recording creates it).

    This is where ``camh264`` finds the H.264 stream. It stays 0 until the first recording of the session starts.

    Args:
        link: The open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The stream's start address, or 0.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> stream_address(link)  # 0 before the first recording of the session

    Camera:
        Pool table entry 89 "AV middle Work", ``RING_ENTRY`` 0xA05B25A4; camera 2026-12-11.
    """
    return word(link, RING_ENTRY)


#: The word that holds the address of the shown video page (uncached view of 0x60505F40).
SHOWN = Address(0xA0505F40)


def shown_page(link: Transport) -> int:
    """Return the address of the video page currently shown on the display.

    ``camlive`` reads the page at this address to display live view without recording.

    Args:
        link: An open camera link (``camlink.open_shell`` or ``camlink.open_link``).

    Returns:
        The address of the currently displayed video page.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the address of the video encoder's first sample object in the framework heap.

    Locates where the encoder stores its 60 video samples so ``video_samples`` can read the frame positions in a
    single peek. Call this after a recording has started.

    Args:
        peek: A camera RAM reader, either ``link.peek`` or a test fake: (address, length) -> bytes.

    Returns:
        The address of the first video sample object.

    Raises:
        UnavailableError: The heap contains no row of 60 video samples (the camera is not recording).
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.

    Example:
        >>> first = find_samples(link.peek)  # after a recording started

    Camera:
        Framework heap ``HEAP`` 0xA02C02A0 (FUN_7eec5f4a) and sample class 0x7F02FDA8; camera 2026-12-11 (87 samples
        on the heap while recording).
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
    """Return True if ``first`` still points to the start of ``VIDEO_SAMPLES`` video sample objects (checked via their
    class words in a single peek).

    Verifies that a previously found address still holds the samples before ``video_samples`` relies on it.

    Args:
        peek: A camera RAM reader, either ``link.peek`` or a test fake: (address, length) -> bytes.
        first: The address returned by ``find_samples``.

    Returns:
        True if ``VIDEO_SAMPLES`` sample objects still start at that address.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> sample_row(link.peek, first)
        True

    Camera:
        Sample class word 0x7F02FDA8 of each object, read in one peek; camera 2026-12-11.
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
    """Return a mapping from frame number to sample, read in one ``peek`` (``link.peek``) of the 60 samples starting at
    ``first``.

    Provides each frame's position in the stream so ``camh264`` can split the stream into individual frames.

    Args:
        peek: A camera RAM reader, either ``link.peek`` or a test fake: (address, length) -> bytes.
        first: The address returned by ``find_samples``.

    Returns:
        A mapping of frame number to ``VideoSample`` (start address, byte count + 1 while in flight, in-flight
        flag).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> for frame, sample in video_samples(link.peek, first).items(): ...

    Camera:
        Fields +0x50, +0x58, +0x64, and +0x68 of each sample object; camera 2026-12-11.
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
