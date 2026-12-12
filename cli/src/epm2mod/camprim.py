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

    Raises:
        ValueError: an allow-list line that already has a function.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    link.shell(f"app evstat {word:x}")


@command("app show dbglvl")
def app_show_dbglvl(link: Transport) -> int:
    """The application's serial debug level.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    line = "app show dbglvl"
    return int(_find(r"debuglevel=([0-9A-Fa-f]+)", link.shell(line), line)[1], 16)


@command("app show exec", "app show imdfunc", "app show hist", "app show evque")
def app_show(
    link: Transport, what: Literal["exec", "imdfunc", "hist", "evque"]
) -> Dump:
    """The application's execution slots, immediate requests, debug history or event queue.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    return _dump(link.shell(f"app show {what}"))


@command("app Get_CameraInfo <info>")
def get_camera_info(link: Transport, info: InfoId) -> int:
    """A setting's current value (column 1 of the settings table).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    return _value(f"app Get_CameraInfo {info}", link)


@command("app Get_CameraUserInfo <info>")
def get_camera_user_info(link: Transport, info: InfoId) -> int:
    """A setting's stored value (column 2), the one a mode change brings back.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    return _value(f"app Get_CameraUserInfo {info}", link)


@command("app Set_CameraInfo <setting>")
def set_camera_info(link: Transport, info: InfoId, value: int) -> int:
    """Write a setting's current value; return the value the camera answered.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    return _value(f"app Set_CameraInfo {info} {value}", link)


@command("app Set_CameraUserInfo <setting>")
def set_camera_user_info(link: Transport, info: InfoId, value: int) -> int:
    """Write a setting's stored value; return the value the camera answered.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    return _value(f"app Set_CameraUserInfo {info} {value}", link)


AppKey = Literal["o", "u", "d", "l", "r", "m", "i", "zd"]


@command(*(f"app key {k}" for k in ("o", "u", "d", "l", "r", "m", "i", "zd")))
def app_key(link: Transport, letter: AppKey) -> None:
    """Post one of the application's factory key letters.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    line = "app tool getmodeinfo"
    return _table(link.shell(line), line)


@command("app tool getmodeconf")
def getmodeconf(link: Transport) -> dict[InfoId, tuple[int, ...]]:
    """The mode configuration: info id -> two numbers of unknown meaning.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    line = f"prm getstr {tag}"
    return _find(r"str = \[(.*)\]", link.shell(line), line)[1]


@command("prm getval_def <num>")
def prm_getval_def(link: Transport, tag: PrmTag) -> int:
    """A prm tag's default value.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    line = f"prm getval_def {tag}"
    return _hex("DV", link.shell(line), line)


@command("prm getstr_def <num>")
def prm_getstr_def(link: Transport, tag: PrmTag) -> str:
    """A prm tag's default string.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    line = f"prm getstr_def {tag}"
    return _find(r"DS = \[(.*)\]", link.shell(line), line)[1]


@command("prm getdevice <num>")
def prm_getdevice(link: Transport, tag: PrmTag) -> int:
    """The number of the store that holds a prm tag.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    line = f"prm getdevice {tag}"
    return int(_find(r"device = (\d+)", link.shell(line), line)[1])


@command("prm chkload")
def prm_chkload(link: Transport) -> tuple[str, ...]:
    """The load code of each prm store (meaning unknown).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    return _dump(link.shell(what))


class DebugLevels(NamedTuple):
    """The playback debug levels of ``play dbglv``."""

    debug: int
    dump: int


@command("play dbglv")
def play_dbglv(link: Transport) -> DebugLevels:
    """The playback debug level and dump level.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        UnavailableError: no answer in time (the camera answers no USB operation until it is switched off), or
            as the link.
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    line = "pwr vbat"
    text = link.shell(line)
    return BatteryAdc(_hex("vbat16", text, line), _hex("vbat8", text, line))


PwrWord = Literal["vac", "tmp", "get_src", "level"]
_PWR_NAMES = {"vac": "vac", "tmp": "tmp", "get_src": "src", "level": "Level"}


@command("pwr vac", "pwr tmp", "pwr get_src", "pwr level")
def pwr(link: Transport, name: PwrWord) -> int:
    """A power word: ``vac`` and ``tmp`` raw ADC, ``get_src`` the source (0x200 battery), ``level`` percent.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    line = f"pwr {name}"
    return _hex(_PWR_NAMES[name], link.shell(line), line)


@command("pwr pbhtmp")
def pwr_pbhtmp(link: Transport) -> int | None:
    """The battery holder temperature; None on this body, which has no such sensor.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    line = "pwr pbhtmp"
    text = link.shell(line)
    return None if "no tmp" in text else _hex("tmp", text, line)


# --- file


@command("file pwd")
def file_pwd(link: Transport) -> str:
    """The shell's working folder, for example ``sd:``.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    return link.shell("file pwd").strip()


@command("file cd /")
def file_cd_root(link: Transport) -> str:
    """Change the shell's folder to the card's root; return the new folder (``sd: /``).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    line = f"file rawread {lba}"
    return _sector(link.shell(line), line)


@command("file rawread -c <lba> <sector>")
def file_rawread_cluster(link: Transport, cluster: int, sector: int) -> Sector:
    """Sector ``sector`` (0 to 7) of cluster ``cluster``.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    line = f"file rawread -c {cluster} {sector}"
    return _sector(link.shell(line), line)


@command("file memdump EPM2MEM.BIN <memaddr> <memlen>")
def file_memdump(link: Transport, address: Address, length: int) -> int:
    """Write ``length`` bytes of block 0's RAM from ``address`` to EPM2MEM.BIN in the shell's folder; the status.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    line = f"file memdump EPM2S{grab}{part}.BIN {GRAB_PARTS[part]}"
    return _status(link.shell(line), line)


# --- the others


@command("damage get")
def damage_get(link: Transport) -> int:
    """The count of damage records the firmware keeps.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    line = "damage get"
    return _hex("damage num", link.shell(line), line)


@command("res")
def res(link: Transport) -> dict[str, int]:
    """Each resource mode and its number.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    text = link.shell("help")
    return tuple(word for line in text.splitlines()[1:] for word in line.split())


@command("echo <word>")
def echo(link: Transport, word: str) -> str:
    """Print ``word`` (1 to 32 letters, digits, ``_``, ``.`` or ``-``); return the answer.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    return link.shell(f"echo {word}").strip()


@command("mcon Get_CameraInfo <info>")
def mcon_get_camera_info(link: Transport, info: InfoId) -> int:
    """A setting's value read through the mode controller.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
    """
    return _value(f"mcon Get_CameraInfo {info}", link)


@command("mcon if camera_get", "mcon if camera_get2")
def mcon_camera_get(
    link: Transport, which: Literal["camera_get", "camera_get2"]
) -> int:
    """The mode controller's camera state (``camera_get``) or its number of the shooting mode (``camera_get2``).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.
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
    """The maintenance counters of ``sdk api l06`` by name (RELEASE is the shutter count)."""
    head = "API_MAINTENANCE_"
    return {
        k[len(head) :]: int(v, 16)
        for k, v in reply.values.items()
        if k.startswith(head)
    }


# --- firmware operations and memory words


def peek(link: Transport, address: Address, length: int) -> bytes:
    """``length`` bytes of camera RAM from ``address`` (uncached view, even address, at most 2 MiB).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    return link.peek(address, length)


def live(link: Transport, mode: LiveMode) -> int:
    """Send 0x9487 live with ``mode``; return the camera's answer code.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    return link.live(int(mode))


def word(link: Transport, address: Address) -> int:
    """The 32-bit word at ``address``.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    return word(link, MOV_STATE)


def mov_task_function(link: Transport) -> int:
    """MOV_TASK's state function.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    return word(link, MEDIA_WRITING) != 0


#: The media state words of the movie start check (``isTakeEnable`` 0x7EA928E6 reads them through 0x7E974B15): the
#: override (0xFFFF: none), then the card's state. A movie starts only at 0xF000; 0x1001 is no card (boot lab).
MEDIA_OVERRIDE, MEDIA_STATE = Address(0xA02B1FA4), Address(0xA02B1FA0)


def media_state(link: Transport) -> int:
    """The media state the movie start check reads: the override when it is set, else the card's (0xF000 ready).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    override = word(link, MEDIA_OVERRIDE) & 0xFFFF
    if override != 0xFFFF:
        return override
    return word(link, MEDIA_STATE) & 0xFFFF


#: The recorder's frame limit, field (40) of its context.
LIMIT = Address(0xA05B1D44)


def recorder_limit(link: Transport) -> int:
    """The recorder's frame limit (frames; 47850 on the camera, 2026-12-11).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    return word(link, LIMIT)


def card_write_switch(link: Transport) -> int:
    """The card-write switch word: 0 off, else 1 + the movie writes skipped.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    return word(link, Address(WRITES_OFF_WORD))


#: The pool table's entry of id 89, "AV middle Work": its address (the H.264 stream's start).
RING_ENTRY = Address(0xA05B25A4)


def stream_address(link: Transport) -> int:
    """The pool table's word that holds the H.264 stream's start (0 until a recording made it).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    return word(link, RING_ENTRY)


#: The word that holds the address of the shown video page (uncached view of 0x60505F40).
SHOWN = Address(0xA0505F40)


def shown_page(link: Transport) -> int:
    """The address of the video page the display shows.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        UnavailableError: when the heap holds no row of 60 video samples (the camera does not record).
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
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
