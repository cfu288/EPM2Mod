"""The camera's settings read as blocks of memory (``SettingsReader``). The shell command that lists them takes 2.5 s, and the
camera cases read them two or three times each.

The list (``app tool getmodeinfo``) prints values of the settings store. The firmware finds a setting by a table in its code
(``IDS``: info id -> tag and index), and the tag's values by a table in memory (``camrestore.TAGS``). Nearly all tags that
``camrestore.read`` needs are in one block of 64 KiB, so a few reads hold them all (V code, firmware 1.6: 0x7E67F971,
0x7E45726D, 0x7E457DE0).
"""

from __future__ import annotations

import base64
import struct
import zlib
from collections.abc import Collection, Mapping
from typing import Any

from epm2mod import camprim, camrestore, camshell
from epm2mod.cammovie import firmware_label
from epm2mod.camlink import Transport
from epm2mod.camrestore import LAST_STORED, LINKS_AT, LINKS_SIZE, LINKS_TAG, MYSETS, TAGS

#: From an address of the store to the uncached view, which peek reads.
UNCACHED = 0x40000000
#: The firmware's tables of ``{u16 tag, u16 index}``: the first info id of each, its address and how many.
IDS = ((0, 0x7E7C95B4, LAST_STORED + 1), (1000, 0x7E7CA0A8, 35))
#: The tags of the stored values, of the two copies for other shooting modes, and of the mode dial's state.
STORED, BANKS, DIAL = 0x8B54, 0x8B64, 0x9954
TAG_COUNT = 4096
#: Two addresses that are farther apart than this are in two reads.
GAP = 4096


class BadRead(Exception):
    """A read came back short, or a table is not as this firmware has it. The camera's list is used in its place."""


class StaleRead(Exception):
    """The blocks hold an older value than the camera has."""


def value(raw: bytes, tag: int, index: int) -> int:
    """The element ``index`` of a tag's bytes, as the shell prints it: 4, 2 or 1 bytes by the tag's low bits, with a sign
    when its bit 3 is set. The shell prints 4 bytes with a sign always."""
    size = 4 if tag & 7 == 4 else 2 if tag & 7 == 2 else 1
    piece = raw[size * index : size * (index + 1)]
    if len(piece) != size:
        raise BadRead(f"tag {tag:04X} has no value {index}")
    return int.from_bytes(piece, "little", signed=size == 4 or bool(tag & 8))


def size_of(tag: int, count: int) -> int:
    """The bytes of a tag's values."""
    return count * (4 if tag & 7 == 4 else 2 if tag & 7 == 2 else 1)


def peek(link: Transport, address: int, length: int) -> bytes:
    """Memory of the store or of the firmware's code; never a part of what was asked for."""
    raw = camprim.peek(link, address + UNCACHED, length)
    if len(raw) != length:
        raise BadRead(f"{len(raw)} of {length} bytes at 0x{address:08X}")
    return raw


def read_blocks(link: Transport) -> dict[str, Any]:
    """What ``camrestore.read`` returns, without the clock, from memory. It reads the tables too, so a restart or another
    firmware between two readings needs no care.

    Raises:
        BadRead: a read came back short, or a table is not as this firmware has it.
        UnavailableError: the link failed.
    """
    ids: dict[int, tuple[int, int]] = {}
    for first, address, count in IDS:
        raw = peek(link, address, 4 * count)
        for n, (tag, index) in enumerate(struct.iter_unpack("<HH", raw)):
            if tag:
                ids[first + n] = (tag, index)
    table = peek(link, TAGS - UNCACHED, 8 * TAG_COUNT)
    where: dict[int, tuple[int, int]] = {}  #: tag -> address, bytes
    for tag in {STORED, BANKS, DIAL, MYSETS, *(tag for tag, _ in ids.values())}:
        found, count, address = struct.unpack_from("<HHI", table, 8 * (tag >> 4))
        if found != tag:
            raise BadRead(f"the settings store has no tag {tag:04X}")
        where[tag] = (address, size_of(tag, count))
    linked = struct.unpack_from("<HHI", table, 8 * (LINKS_TAG[0] >> 4)) == LINKS_TAG
    if linked:
        where[0] = (LINKS_AT, LINKS_SIZE)  # no tag covers them

    spans: list[list[int]] = []
    for address, size in sorted(where.values()):
        if spans and address - spans[-1][1] <= GAP:
            spans[-1][1] = max(spans[-1][1], address + size)
        else:
            spans.append([address, address + size])
    blocks = [(start, peek(link, start, end - start)) for start, end in spans]
    held: dict[int, bytes] = {}
    for tag, (address, size) in where.items():
        start, raw = next(b for b in blocks if b[0] <= address < b[0] + len(b[1]))
        held[tag] = raw[address - start : address - start + size]

    settings = {}
    for info, (tag, index) in ids.items():
        row = [value(held[tag], tag, index), 0, 0, 0, 0]
        if info <= LAST_STORED:
            row[1] = value(held[STORED], STORED, info)
            row[2:4] = [
                value(held[BANKS], BANKS, bank * (LAST_STORED + 1) + info)
                for bank in (0, 1)
            ]
        settings[str(info)] = row
    return {
        "settings": settings,
        "counters": {},
        "battery": {},
        "lens": {},
        "adapter": {},
        "dial": value(held[DIAL], DIAL, 0),
        "clock": None,
        "serial": camprim.camera_serial(link),
        "label": firmware_label(link.peek),
        "mysets": base64.b64encode(zlib.compress(held[MYSETS])).decode(),
        "links": held[0].hex() if linked else None,
    }


def differ(
    listed: Mapping[str, Any], found: Mapping[str, Any], own: Collection[int] = ()
) -> list[str]:
    """What the blocks have otherwise than the shell's list, without the settings ``own``."""
    if only := listed["settings"].keys() ^ found["settings"].keys():
        return [f"setting {i} is in one of them" for i in sorted(only, key=int)]
    return [
        f"{c.what}{c.where}: {c.now}, and the list has {c.want}"
        for c in camrestore.changes(listed, found, {})
        if c.info not in own
    ]


class SettingsReader:
    """Reads the settings for a test session: as blocks, once they held the same as the shell's list. When the blocks are ever
    found wrong, all later readings use the list."""

    def __init__(self, own: Collection[int]) -> None:
        """``own``: the settings that the camera changes by itself, which can differ between two readings."""
        self.own = own
        #: None until the first reading compared the two
        self.trusted: bool | None = None
        #: why the blocks are not used, for the session's report
        self.why = ""
        #: an earlier reading of the session may have missed a change, so its passes prove nothing
        self.doubt = False

    def read(self, link: Transport) -> dict[str, Any]:
        """The settings, the Mysets and the shooting mode now (``camrestore.read``)."""
        if self.trusted is None:
            return self.compare(link)
        if self.trusted:
            try:
                found = read_blocks(link)
                self._fresh(link, found)
                return found
            except BadRead as error:
                self.trusted, self.why = False, str(error)
            except StaleRead as error:
                self.trusted, self.why, self.doubt = False, str(error), True
        return camrestore.read(link, "mtp")

    def compare(self, link: Transport) -> dict[str, Any]:
        """Read both; the shell's list. The blocks count when they hold the same. At a session's start that lets the other
        readings use them, and at its end it says whether they were right (``doubt``)."""
        listed = camrestore.read(link, "mtp")
        if self.trusted is False:
            return listed
        used = self.trusted
        try:
            found = read_blocks(link)
            if wrong := differ(listed, found, self.own):
                # the camera may have changed a value after the list: an old block differs from a second list too
                again = differ(camrestore.read(link, "mtp"), found, self.own)
                wrong = [x for x in wrong if x in again]
            self.trusted, self.why = not wrong, "; ".join(wrong[:5])
            self.doubt = bool(wrong and used)
        except BadRead as error:
            self.trusted, self.why = False, str(error)
        return listed

    def _fresh(self, link: Transport, found: Mapping[str, Any]) -> None:
        """Ask the camera for the mode dial's state and for the setting that was written last over this link. Memory that the
        processor has not written back yet would hold an older value.

        Raises:
            StaleRead: the blocks hold another one.
        """
        dial = camshell.parse_dial(camprim.prm_getval_dial(link))
        if dial != found["dial"]:
            raise StaleRead(f"the mode dial is {dial}, and the block has {found['dial']}")
        info = getattr(link, "wrote", None)
        if info is None or info in self.own:
            return
        now = camprim.get_setting(link, info, stored=False)
        if now != found["settings"][str(info)][0]:
            raise StaleRead(f"setting {info} is {now}, and the block has {found['settings'][str(info)][0]}")

