"""The picture on the camera's screen, from the parts of its memory that hold it.

The screen shows a video page (live view, a photo, or the picture behind a menu) and over it three drawn planes: frames,
shade, and menus with icons. ``read`` reads them over USB by peek, and nothing goes to the card. A camera script copies
the same memory to the card instead, for another program to read.

``compose`` needs numpy and ``image`` needs Pillow. Both are imported there, because the installer runs without them.
"""

from __future__ import annotations

import struct
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from .errors import UnavailableError

if TYPE_CHECKING:
    from PIL.Image import Image

#: The size of the screen in pixels, and the lines of each plane in memory.
W, H, ROWS = 720, 480, 600
#: A page of the menu plane (8 bits a pixel, 896 a line) and of the two others (4 bits a pixel).
P8, P4 = 896 * ROWS, 448 * ROWS
#: The planes: two pages of menus, of shade, and of frames. Both pages held the same in 219 of 221 dumps, and the other
#: two were made while a screen changed, so the first one is taken.
PLANES, PLANES_SIZE = 0xBE1F4200, 2 * P8 + 4 * P4
#: The parts of ``PLANES`` that show: the visible lines of the first page of each, as (offset, size).
VISIBLE = ((0, 896 * H), (2 * P8, 448 * H), (2 * P8 + 2 * P4, 448 * H))
#: The palettes: 128 words for the menu plane, and at 512 16 words for the shade.
PALETTES, PALETTES_SIZE = 0xA05AFAF4, 1184
#: The palette of the frames, which is in no memory that peek reads: the words that the firmware writes to the display
#: (emulator, webcam-19). 7 is clear.
FRAMES = (
    *(0x008080FF, 0x0F808000, 0x0F8080FE, 0x0FD33289),
    *(0x0F152B95, 0x0F6BFF1D, 0x09808000, 0x00808000),
    *(0,) * 8,
)
#: The two video pages, 1024 x 768 pixels of 2 bytes, and the bytes of the lines that show.
PAGES, PAGE_SIZE, PAGE_VISIBLE = (0xBD73E000, 0xBD8BE000), 0x180000, 2048 * H
#: The part of each video page that ``has_picture`` reads: its middle. Live view draws the two pages in turn.
MIDDLE = (0x78000, 0x10000)
#: The page that the picture resizer drew last, which is the one that shows. In 9 of 9 dumps with a menu's own picture to
#: compare it with, this was the right page. The word at 0xA0505F40 names the last still picture, also in live view.
SHOWN = 0xA05060A4
#: The back when there is no picture, as in the emulator: the gray of its own screenshots.
GRAY = (176, 176, 176)


def newest_page(peek: Callable[[int, int], bytes]) -> Callable[[int], int]:
    """Return a ``live`` for ``read``, for a program that reads the screen again and again.

    Live view draws the two pages in turn, and no known word names the last one (camera 2026-12-31). So ``live`` compares
    a strip of both with its last call and takes the page that changed. The camera draws the other one next. Until a
    page changes, it keeps the page that ``SHOWN`` named last: a menu that closes still shows.
    """
    strips: list[bytes] = []
    newest = PAGES[0]

    def live(shown: int) -> int:
        """Return the page that was drawn last."""
        nonlocal strips, newest
        if shown in PAGES:
            strips, newest = [], shown
            return shown
        now = [peek(page + MIDDLE[0], 2048) for page in PAGES]
        for page, old, new in zip(PAGES, strips, now):
            if old != new:
                newest = page
        strips = now
        return newest

    return live


def read(
    peek: Callable[[int, int], bytes],
    live: Callable[[int], int] = lambda shown: shown if shown in PAGES else PAGES[0],
) -> tuple[bytes, bytes, bytes]:
    """Read what ``compose`` needs with ``peek(address, size)``: the planes, the palettes and the video page.

    1.8 MB in six reads. In live view and in playback the resizer can name a buffer of its own, and then both pages hold
    the picture. ``live`` gets the word at ``SHOWN`` and returns the page to read.
    """
    planes = b"".join(peek(PLANES + at, size) for at, size in VISIBLE)
    palettes = peek(PALETTES, PALETTES_SIZE)
    page = live(int.from_bytes(peek(SHOWN, 4), "little"))
    return planes, palettes, peek(page, PAGE_VISIBLE)


def has_picture(peek: Callable[[int, int], bytes]) -> bool:
    """Return whether live view has a picture: False when a video page holds one value (camera 2026-12-28)."""
    start, size = MIDDLE
    # every other byte is brightness; the noise of the sensor gives a dark room more than 3 values
    return min(len(set(peek(page + start, size)[::2])) for page in PAGES) > 3


def compose(planes: bytes, palettes: bytes, video: Any) -> Any:
    """Return the screen as an array of 480 x 720 x 3 bytes.

    ``planes`` holds the three parts of ``VISIBLE`` in a row. ``video`` is the video page, a picture as such an array, or
    one color.

    Raises:
        UnavailableError: numpy is missing.
    """
    try:
        import numpy as np
    except ModuleNotFoundError as error:
        raise _missing(error) from None

    def rgb(y: Any, cb: Any, cr: Any) -> Any:
        """BT.601, full range."""
        cb, cr = cb - 128.0, cr - 128.0
        parts = (y + 1.402 * cr, y - 0.344 * cb - 0.714 * cr, y + 1.772 * cb)
        return np.clip(np.stack(parts, axis=-1), 0, 255).astype(np.uint8)

    if isinstance(video, bytes) and any(video):
        # packed YUYV: each two pixels share one Cb and one Cr
        lines = np.frombuffer(video, np.uint8, PAGE_VISIBLE).reshape(H, 1024, 2)[:, :W]
        cb, cr = (np.repeat(lines[:, n::2, 1], 2, axis=1) for n in (0, 1))
        screen = rgb(lines[:, :, 0].astype(float), cb, cr)
    else:
        screen = np.empty((H, W, 3), np.uint8)
        screen[:] = GRAY if isinstance(video, bytes) else video

    data: Any = np.frombuffer(planes, np.uint8)
    menus = data[: 896 * H].reshape(H, 896)[:, :W] & 127
    shade, frames = (
        # the low half of a byte is its left pixel
        np.stack((half & 15, half >> 4), axis=-1).reshape(H, 896)[:, :W]
        for half in data[896 * H :].reshape(2, H, 448)
    )
    words: Any = np.array(struct.unpack_from("<144I", palettes))
    for plane, palette in (
        (frames, FRAMES),
        (shade, words[128:]),
        (menus, words[:128]),
    ):
        # a palette word: opacity 0 to 15, Cr, Cb, Y
        color: Any = np.array(palette)
        a, cr, cb, y = (color >> shift & 255 for shift in (24, 16, 8, 0))
        opacity = (a & 15) / 15
        drawn = opacity[plane] > 0  # most of a plane is clear
        used = plane[drawn]
        over = opacity[used][:, None]
        screen[drawn] = screen[drawn] * (1 - over) + rgb(y, cb, cr)[used] * over
    return screen


def image(screen: Any) -> Image:
    """Return ``compose``'s array as a Pillow image.

    Raises:
        UnavailableError: Pillow is missing.
    """
    try:
        from PIL import Image
    except ModuleNotFoundError as error:
        raise _missing(error) from None
    return Image.fromarray(screen)


def _missing(error: ModuleNotFoundError) -> UnavailableError:
    """The error to report when a package is not installed."""
    return UnavailableError(
        f"{error.name} is needed for a screenshot. In a checkout, 'uv run' installs it."
    )
