"""Tethering: each photo the camera takes lands on this computer (``epm2mod camera tether DIR``).

``Watcher`` finds the photos that reach the card after it started, by three signs, and keeps which one found each
(``Photo.found``) so a camera run shows which of them the camera gives:

- ``event``: a PTP ObjectAdded event (0x4002) with the new object's handle, as the macOS helper hears it;
- ``item``: an item that ImageCaptureCore added to its catalog of the camera (its PTP handle);
- ``list``: a handle that GetObjectHandles lists now and did not list before;
- ``next``: one of the ``NEXT`` handles above the highest seen that GetObjectInfo answers, for a camera that numbers
  its objects in order but lists only those of the connection.

When the card's free space changed since the last poll, ``poll`` first asks for objsync (usb-tools-6,
``camrecipes.sync_objects``, sent only once the camera has saved the photo): the camera builds its object list again and sends ObjectAdded, so the photo shows in the list and in the events. A
firmware without it answers 0x2005, and the other signs stay.

Over USB mode MTP the camera's object list held only the files of the connection (camera 2026-12-12, D1 of the MTP
run), so ``list`` alone may find nothing; whether the camera sends ObjectAdded is not known yet. ``fetch`` reads a
photo with GetPartialObject in pieces of ``CHUNK`` (the link's lock is let go between them, so a stream goes on), or
with one GetObject when the camera has no GetPartialObject. Only read operations are sent (``camlink.READ_OPS``):
nothing on the card changes.

``pull`` is the client: it asks a running ``camera live`` (or ``camera tether``'s own server) for new photos over
HTTP and writes each into a folder with the camera's file name.
"""

from __future__ import annotations

import json
import threading
import struct
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .camlink import (
    BUSY,
    FOLDER,
    OK,
    Transport,
    free_bytes,
    object_handles,
    object_info,
)
from . import camrecipes
from .errors import UnavailableError

#: The PTP operations that read an object, and the event of a new object.
GET_OBJECT, GET_PARTIAL, OBJECT_ADDED = 0x1009, 0x101B, 0x4002
#: The piece GetPartialObject reads: 1 MiB, inside the 2 MiB that peek reads through ImageCaptureCore (camera
#: 2026-12-11).
CHUNK = 0x100000
#: The files of a photo (a movie is not one).
KINDS = (".JPG", ".ORF")
#: How many handles above the highest seen each poll asks GetObjectInfo for (a photo is a JPEG and an ORF).
NEXT = 4


@dataclass(frozen=True)
class Photo:
    """One file of a photo on the card: its number in the session (from 1), handle, name, size, and which sign
    found it (``event``, ``item`` or ``list``)."""

    number: int
    handle: int
    name: str
    size: int
    found: str


#: The longest a photo read waits for the stream to run again after a photo (s); then it reads anyway.
FETCH_WAIT = 20.0


class Watcher:
    """The photos that reach the card after the first ``poll``, through ``link``'s read operations."""

    def __init__(self, link: Transport, say: Callable[[str], None] = print) -> None:
        """Use ``link``; ``say`` gets a line for each PTP event the camera sends."""
        self.link, self.say = link, say
        #: The recipe context of the card's objsync, which waits for the card to be idle.
        self.cam = camrecipes.Cam(link, say)
        #: Set while ``camera live``'s stream runs (``camh264.Recorder.flowing``), clear from a photo's shutter to
        #: the first frame after the restart. While it is clear tether sends nothing: ``poll`` skips and ``fetch``
        #: waits. Its objsync and reads during the restart made the restart 1.3 s and 0.9 s longer (camera tether
        #: run 2026-12-13, ef9e07b2: restarts 2.75 s and 3.71 s, against 1.46 s and 2.79 s without tether).
        self.stream: threading.Event | None = None
        self.photos: list[Photo] = []
        #: The handles seen in this connection; None until the first poll (or after ``rebase``).
        self.seen: set[int] | None = None
        #: The (name, size) of each photo listed, so a reconnect that numbers the objects again adds no copies.
        self.names: set[tuple[str, int]] = set()
        #: The card's free bytes at the last poll: a change asks the camera to build its object list again.
        self.free: int | None = None

    def rebase(self) -> None:
        """Start again from the card as it is: call after the link connected again."""
        self.seen = self.free = None

    def poll(self) -> list[Photo]:
        """Look for new photos; return them (each is also kept in ``photos``).

        Raises:
            UnavailableError: when the camera does not answer.
        """
        if self.stream is not None and not self.stream.is_set():
            return []  # a photo's restart runs: ask again at the next poll
        free = free_bytes(self.link)
        # the first poll too: over MTP the camera's list can be stale at the start, and its old photos would look
        # new after the next objsync (camera tether run on 6d8b75e9: four photos of earlier runs)
        if self.seen is None or (self.free is not None and free != self.free):
            # 0x2019: a scan came back short, so ask again at the next poll; 0x2005: a firmware before usb-tools-6
            try:
                busy = camrecipes.sync_objects(self.cam) == BUSY
            except camrecipes.CardBusy as error:
                self.say(str(error))
                busy = True  # the save is still running: ask again at the next poll
            if busy and self.seen is None:
                return []  # the start's list must be fresh
            if busy and self.free is not None:
                free = self.free
        self.free = free
        raw, items = self.link.events()
        for code, params in events(raw):
            self.say(f"PTP event 0x{code:04X} {[hex(p) for p in params]}")
        signs = {handle: "event" for handle in event_handles(raw)}
        for handle in items:
            signs.setdefault(handle, "item")
        listed = object_handles(self.link)
        if self.seen is None:
            self.seen = listed | set(signs)
            return []
        for handle in sorted(listed - self.seen):
            signs.setdefault(handle, "list")
        top = max(self.seen | listed | set(signs), default=0)
        for handle in range(top + 1, top + 1 + NEXT):
            if self.link.read(0x1008, [handle])[0] == OK:
                signs.setdefault(handle, "next")
        new = []
        for handle, found in sorted(signs.items()):
            if handle in self.seen:
                continue
            self.seen.add(handle)
            name, size, kind = object_info(self.link, handle)
            if kind == FOLDER or not name.upper().endswith(KINDS):
                continue
            if (name, size) in self.names:
                continue
            self.names.add((name, size))
            photo = Photo(len(self.photos) + 1, handle, name, size, found)
            self.photos.append(photo)
            new.append(photo)
        return new

    def listing(self, after: int) -> dict[str, Any]:
        """Poll, then return the photos numbered above ``after``."""
        self.poll()
        return {"photos": [asdict(p) for p in self.photos if p.number > after]}

    def fetch(self, number: int) -> tuple[Photo, bytes]:
        """Read photo ``number`` from the card.

        Raises:
            KeyError: no photo has that number.
            UnavailableError: the camera did not answer, or sent another number of bytes than the photo has.
        """
        photo = next((p for p in self.photos if p.number == number), None)
        if photo is None:
            raise KeyError(f"no photo {number}")
        if self.stream is not None:
            self.stream.wait(FETCH_WAIT)
        # the size now: usb-tools-6's objsync gives the list a file's size again when it grew since it was listed
        size = object_info(self.link, photo.handle)[1]
        data = read_object(self.link, photo.handle, size)
        if len(data) != size:
            raise UnavailableError(
                f"{photo.name}: {len(data)} of {size} bytes came: try again"
            )
        return photo, data


def read_object(link: Transport, handle: int, size: int) -> bytes:
    """Read object ``handle`` (``size`` bytes): GetPartialObject piece by piece, else one GetObject.

    Raises:
        UnavailableError: when the camera answers neither.
    """
    out = bytearray()
    while len(out) < size:
        code, data = link.read(GET_PARTIAL, [handle, len(out), CHUNK])
        if code != OK:
            break
        if not data:
            raise UnavailableError(f"GetPartialObject 0x{handle:X} sent no bytes")
        out += data
    else:
        return bytes(out)
    if out:
        raise UnavailableError(
            f"GetPartialObject 0x{handle:X} stopped at {len(out)} of {size} bytes "
            f"(response 0x{code:04X})"
        )
    code, data = link.read(GET_OBJECT, [handle])
    if code != OK:
        raise UnavailableError(f"GetObject 0x{handle:X}: response 0x{code:04X}")
    return data


def events(raw: bytes) -> list[tuple[int, list[int]]]:
    """The code and parameters of each PTP event container in ``raw`` (containers one after another)."""
    out, at = [], 0
    while at + 12 <= len(raw):
        length, _, code = struct.unpack_from("<IHH", raw, at)
        if length < 12 or at + length > len(raw):
            break
        out.append(
            (code, list(struct.unpack_from(f"<{(length - 12) // 4}I", raw, at + 12)))
        )
        at += length
    return out


def event_handles(raw: bytes) -> list[int]:
    """The handles of the ObjectAdded events in ``raw``."""
    return [
        params[0] for code, params in events(raw) if code == OBJECT_ADDED and params
    ]


def save(folder: Path, name: str, data: bytes) -> Path:
    """Write ``data`` into ``folder`` as ``name``; a file of that name that holds other bytes is kept, and this one
    gets a number (``P1010001-2.JPG``). Return the path."""
    path = folder / name
    n = 1
    while path.exists():
        if path.read_bytes() == data:
            return path
        n += 1
        path = folder / f"{Path(name).stem}-{n}{Path(name).suffix}"
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    part.replace(path)
    return path


def ask(base: str, path: str, timeout: float = 60) -> tuple[bytes, str]:
    """GET ``base + path``; return the body and its X-File-Name.

    Raises:
        UnavailableError: when the server is not there or answers with an error.
    """
    try:
        with urllib.request.urlopen(base + path, timeout=timeout) as answer:
            return answer.read(), answer.headers.get("X-File-Name", "")
    except urllib.error.HTTPError as error:
        text = error.read().decode(errors="replace")
        message = json.loads(text).get("error", text) if text.startswith("{") else text
        raise UnavailableError(message) from None
    except (urllib.error.URLError, OSError) as error:
        raise UnavailableError(f"no answer on {base} ({error})") from None


def pull(
    base: str,
    folder: Path,
    say: Callable[[str], None],
    every: float = 1.0,
    until: Callable[[], bool] = lambda: False,
) -> int:
    """Write each new photo that the server at ``base`` lists into ``folder`` until ``until()`` or Ctrl-C; return
    how many were written. A photo that fails to come is asked for again at the next poll.
    """
    folder.mkdir(parents=True, exist_ok=True)
    after, written = 0, 0
    waiting: dict[int, dict[str, Any]] = {}
    while not until():
        try:
            listing = json.loads(ask(base, f"/api/photos?after={after}")[0])
            for photo in listing["photos"]:
                waiting[photo["number"]] = photo
                after = max(after, photo["number"])
            for number, photo in sorted(waiting.items()):
                started = time.monotonic()
                data, _ = ask(base, f"/api/photos/{number}")
                path = save(folder, photo["name"], data)
                del waiting[number]
                written += 1
                say(
                    f"{path} ({len(data)} bytes, found by {photo['found']}, "
                    f"read in {time.monotonic() - started:.1f} s)"
                )
        except UnavailableError as error:
            say(f"waiting: {error}")
        time.sleep(every)
    return written
