"""The empty movie files that webcam sessions leave on the card, and which of them a session may delete.

A recording with the card writes off still makes its MOV file, with 0 bytes. The camera's MTP list, which DeleteObject
needs, never gets that file while the cable stays in: objsync leaves files of size 0 out (V code, the objsync of usb-tools),
so three sessions of 2026-12-25 said "0 deleted" with their files on the card. The camera makes a whole list only when
a USB connection starts.

objsync's own scan of the card does hold the file, and stays readable in RAM (``scan``). So a session notes its files
there at its end, and the first start after the camera was plugged in again deletes them. A file is known by its name
and its two times on the card. An empty movie that no session noted is never deleted.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

from . import camprim, camrecipes
from .camlink import OK
from .camrecipes import Cam
from .errors import UnavailableError
from .fileio import write_json

#: Where objsync scans the card: its first node, the bytes of a node and the most nodes (SCAN in its source), and the word in
#: the slot after the last one. A node: +20 the size, +24 the 8.3 name without its dot, +36 and +40 two times,
#: +44 bit 16 a folder.
NODES, NODE, MOST, END = 0xBDDD6000 + 10002 * 48, 48, 9999, 0xDEADDEAD
#: The file of the notes, beside the restore file.
NOTES = "empty-movies.json"
#: The most notes kept for a camera: files the owner deleted or formatted away stay noted.
KEPT = 500

#: One empty movie: its name and its two times on the card.
Movie = tuple[str, int, int]


def scan(cam: Cam, timeout: float = camrecipes.CARD_WAIT) -> list[Movie] | None:
    """Return the empty movies on the card as it is now, from the scan that objsync makes; None without a scan (the
    card stayed busy for ``timeout`` s, or objsync did not answer done).

    Raises:
        UnavailableError: the link failed.
    """
    try:
        if camrecipes.sync_objects(cam, timeout) != OK:
            return None
    except camrecipes.CardBusy:
        return None
    raw = camprim.peek(cam.link, NODES, NODE * MOST)
    found: list[Movie] = []
    for at in range(0, len(raw), NODE):
        if struct.unpack_from("<I", raw, at)[0] == END:
            return found
        size, name = struct.unpack_from("<I11s", raw, at + 20)
        first, second, flags = struct.unpack_from("<III", raw, at + 36)
        if size == 0 and name.endswith(b"MOV") and not flags & 0x10000:
            text = name[:8].decode("ascii", "replace").rstrip() + ".MOV"
            found.append((text, first, second))
    return None  # no end marker: not a scan


def noted(journal: Path, serial: str) -> list[Movie]:
    """Return the files of the camera ``serial`` that a later start deletes."""
    return _movies(_read(journal.with_name(NOTES)).get(serial, {}).get("own"))


def _read(path: Path | None) -> dict[str, dict[str, object]]:
    """The notes, by camera serial; none from a missing or broken file."""
    try:
        raw = json.loads(path.read_text()) if path else {}
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if isinstance(v, dict)}


class EmptyMovies:
    """One session's part: ``start`` before its recording, ``recording`` once it runs, ``finish`` after it."""

    def __init__(self, cam: Cam, journal: Path | None, serial: str) -> None:
        """The camera ``serial``; the notes lie beside the restore file ``journal`` (None, or no serial: no notes)."""
        self.cam = cam
        self.path = journal.with_name(NOTES) if journal and serial else None
        self.serial = serial
        #: The empty movies on the card before the session: never the session's.
        self.before: list[Movie] | None = None
        #: The noted files of this camera's sessions that are still on the card.
        self.own: list[Movie] = []

    def start(self) -> str:
        """Delete the noted files that the camera's list has now, and note what was on the card before the session.

        Returns:
            The line for the log.

        Raises:
            UnavailableError: the link failed, or the camera refused a delete.
        """
        self.before = scan(self.cam)
        note = _read(self.path).get(self.serial, {})
        self.own = _movies(note.get("own"))
        if self.before is None:
            self._write()
            return "card: not scanned; empty movie files kept"
        self.own += _killed(note, self.before, self.own)
        deleted = self._delete([m for m in self.own if m in self.before])
        self.own = [m for m in self.own if m not in deleted]
        self.before = [m for m in self.before if m not in deleted]
        self._write()
        names = ", ".join(name for name, _, _ in deleted)
        return (
            f"card: {len(deleted)} empty movie files of earlier sessions deleted"
            + (f" ({names})" if deleted else "")
            + "; every other file kept"
        )

    def recording(self) -> None:
        """Note the session's first file, so that the start after a kill knows the card and when the session began.

        Raises:
            UnavailableError: the link failed.
        """
        if self.path is not None and self.before is not None:
            self._write(first=self._new(timeout=1.0))  # the stream waits for this

    def finish(self) -> str:
        """Note the session's files for the next start; return the line for the log.

        Raises:
            UnavailableError: the link failed.
        """
        new = self._new()
        self.own += new
        self.before = None
        self._write()
        if self.path is None or not new:
            return f"card: {len(new)} empty movie files of this session"
        return (
            f"card: {len(new)} empty movie files of this session ({', '.join(m[0] for m in new)}); the first start "
            "after the camera is plugged in again deletes them"
        )

    def _new(self, timeout: float = camrecipes.CARD_WAIT) -> list[Movie]:
        """The empty movies on the card that were not there before the session."""
        now = scan(self.cam, timeout) if self.before is not None else None
        known = [*(self.before or []), *self.own]
        return [m for m in now or [] if m not in known]

    def _delete(self, movies: list[Movie]) -> list[Movie]:
        """Delete ``movies``, each only when the camera's list has one file of its name and it is empty."""
        if not movies:
            return []
        listed: dict[str, list[int]] = {}
        for handle in camprim.object_handles(self.cam.link):
            info = camprim.object_info(self.cam.link, handle)
            if not info.folder:
                size = [handle, info.size]
                listed[info.name.upper()] = [*listed.get(info.name.upper(), []), *size]
        deleted = []
        for movie in movies:
            match listed.get(movie[0]):
                case [handle, 0]:
                    answer = camprim.delete_object(self.cam.link, handle)
                    if answer != OK:
                        raise UnavailableError(
                            f"card: {movie[0]} not deleted (answer 0x{answer:04X}): delete it on the camera"
                        )
                    deleted.append(movie)
        return deleted

    def _write(self, first: list[Movie] | None = None) -> None:
        """Write this camera's notes: ``own``, and while a session runs what was there ``before`` and its ``first``."""
        if self.path is None:
            return
        doc = {k: v for k, v in _read(self.path).items() if k != self.serial}
        note: dict[str, object] = {"own": self.own[-KEPT:]} if self.own else {}
        if first:
            note |= {"before": self.before, "first": first}
        if note:
            doc[self.serial] = note
        if doc:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            write_json(self.path, doc)
        else:
            self.path.unlink(missing_ok=True)


def _movies(value: object) -> list[Movie]:
    """The movies of a list in the notes; a row of another shape is left out."""
    return [
        (row[0], row[1], row[2])
        for row in (value if isinstance(value, list) else [])
        if isinstance(row, list)
        and len(row) == 3
        and isinstance(row[0], str)
        and isinstance(row[1], int)
        and isinstance(row[2], int)
    ]


def _killed(note: dict[str, object], now: list[Movie], own: list[Movie]) -> list[Movie]:
    """The files of a session that never came to its ``finish``: the empty movies that were not there before it, only
    when its first file is on this card (else another card is in the camera). That file's second time may have changed
    when the camera closed it, so one equal time is enough."""
    begun = any(
        m[0] == f[0] and (m[1] == f[1] or m[2] == f[2])
        for f in _movies(note.get("first"))
        for m in now
    )
    known = [*_movies(note.get("before")), *own]
    return [m for m in now if m not in known] if begun else []
