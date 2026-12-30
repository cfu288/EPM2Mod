"""What a photo records of its shot: the EXIF fields that ``Camera.photo_info`` returns, from a JPEG or a RAW file."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from .errors import FileError

#: The first bytes of a file, which hold all of these fields: a JPEG's EXIF block is 64 KB at most.
HEAD = 0x10000
#: The tags. The one after the lens's name (0xA435) is its serial number, which nothing here reads.
FILM, SHOT, SECONDS, ISO = 0x010E, 0x8769, 0x829A, 0x8827
TAKEN, BIAS, LENS = 0x9003, 0x9204, 0xA434
#: The size of one value by its TIFF type: byte, text, 16 bits, 32 bits, fraction, any, and the signed ones.
SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}


@dataclass(frozen=True)
class Photo:
    """What a photo records. ``film`` is the film simulation or Olympus's own text, ``seconds`` the shutter time,
    ``bias`` the exposure compensation in EV, ``lens`` the lens's name and ``taken`` the time
    (``2026:12:25 12:00:00``). A field that the file does not have is empty or None.
    """

    film: str
    iso: int | None
    seconds: float | None
    bias: float | None
    lens: str
    taken: str


def read(head: bytes) -> Photo:
    """Return what the photo records, from its first ``HEAD`` bytes or all of them.

    Raises:
        FileError: the bytes are no JPEG or RAW with these fields.
    """
    start = head.find(b"Exif\0\0") + 6 if head[:2] == b"\xff\xd8" else 0
    order = {b"II": "<", b"MM": ">"}.get(head[start : start + 2])
    if order is None:
        raise FileError("no photo of the camera: it has no EXIF data")

    def fields(offset: int) -> dict[int, bytes]:
        """The values that this module reads of one directory, by tag, each as its bytes."""
        at = start + offset
        found = {}
        for n in range(struct.unpack_from(f"{order}H", head, at)[0]):
            entry = at + 2 + 12 * n
            tag, kind, count = struct.unpack_from(f"{order}HHI", head, entry)
            if tag not in (FILM, SHOT, SECONDS, ISO, TAKEN, BIAS, LENS):
                continue
            size, value = SIZES.get(kind, 0) * count, entry + 8
            if size > 4:
                value = start + struct.unpack_from(f"{order}I", head, value)[0]
            found[tag] = head[value : value + size]
        return found

    def text(value: bytes) -> str:
        """A text without its end and its spaces."""
        return value.split(b"\0")[0].decode("ascii", "replace").strip()

    def fraction(value: bytes | None, kind: str) -> float | None:
        """A fraction as a number."""
        if not value:
            return None
        above, below = struct.unpack(f"{order}2{kind}", value)
        return above / below if below else None

    try:
        first = fields(struct.unpack_from(f"{order}I", head, start + 4)[0])
        shot = fields(struct.unpack(f"{order}I", first[SHOT])[0])
        return Photo(
            film=text(first.get(FILM, b"")),
            iso=struct.unpack(f"{order}H", shot[ISO])[0] if ISO in shot else None,
            seconds=fraction(shot.get(SECONDS), "I"),
            bias=fraction(shot.get(BIAS), "i"),
            lens=text(shot.get(LENS, b"")),
            taken=text(shot.get(TAKEN, b"")),
        )
    except (KeyError, struct.error) as error:
        raise FileError(f"the photo's EXIF data cannot be read: {error}") from None
