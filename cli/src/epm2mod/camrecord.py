"""A video of the camera's screen: ``camshot``'s reads in a loop, each one a frame of an MP4 file.

One thread reads over USB and another one draws and encodes, so that the slower of the two does not hold up the other.
Each frame has the time of its read, and the video plays at the true speed at any frame rate.

Needs PyAV (the extra ``webcam``) and numpy, imported in ``recording``, because the installer runs without them.
"""

from __future__ import annotations

import contextlib
import fractions
import os
import queue
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from . import camshot
from .errors import FileError, UnavailableError

#: The bytes that wait for the encoder, at most. Reading then waits, so a slow computer gets fewer frames.
WAITING = 120_000_000
#: The shape of a pixel: the 720 x 480 pixels fill a 16:9 screen (a 4:3 live picture is 540 of them wide and 480 high).
PIXEL = fractions.Fraction(32, 27)
#: The unit of the time stamps: 1 ms.
TICK = fractions.Fraction(1, 1000)

#: What ``camshot.read`` returns.
Parts = tuple[bytes, bytes, bytes]


class _Waiting(queue.Queue[tuple[float, Parts | None, int]]):
    """The frames that wait. Its size is their bytes: the last value of a frame, at least 1."""

    held = 0

    def _put(self, item: tuple[float, Parts | None, int]) -> None:
        """Add a frame."""
        super()._put(item)
        self.held += item[2]

    def _get(self) -> tuple[float, Parts | None, int]:
        """Take the oldest frame."""
        item = super()._get()
        self.held -= item[2]
        return item

    def _qsize(self) -> int:
        """Return the bytes, which ``put`` compares with the limit."""
        return self.held


class Recording:
    """A video while it is recorded.

    Attributes:
        started: the time of the first frame, by ``time.monotonic``.
        frames: the frames that were read.
        seconds: the time from the first frame to the end, 0 while it still records.
    """

    def __init__(self, started: float) -> None:
        """Start with no frame."""
        self.started = started
        self.frames, self.seconds = 0, 0.0
        self._stop, self._ended = threading.Event(), threading.Event()
        self._error: Exception | None = None

    def wait(self, seconds: float | None = None) -> bool:
        """Wait for ``seconds`` (None: with no limit), or until the recording ends by itself, as when the cable comes out.

        Returns:
            True if the recording ended.
        """
        return self._ended.wait(seconds)


@contextlib.contextmanager
def recording(read: Callable[[], Parts], path: Path) -> Iterator[Recording]:
    """Record what ``read`` returns into ``path`` until the ``with`` block ends. The end waits for the last frame's encoding.

    Raises:
        UnavailableError: PyAV or numpy is missing, or a read or the encoder failed. A failure during the block is raised
            at its end, and the file has the frames before it.
        FileError: the file cannot be written.
    """
    try:
        import av
        import numpy  # noqa: F401
    except ModuleNotFoundError as error:
        raise UnavailableError(
            f"{error.name} is needed to record a video. In a checkout, run 'uv sync --extra webcam'."
        ) from None
    start, first = time.monotonic(), read()  # a refusal leaves no file
    try:
        file = av.open(str(path), "w", format="mp4")
        # ultrafast has no B-frames: with them, the file names a wrong length when the time between frames varies
        stream = file.add_stream(
            "libx264", options={"preset": "ultrafast", "crf": "20"}
        )
        codec = stream.codec_context
        codec.width, codec.height, codec.pix_fmt = camshot.W, camshot.H, "yuv420p"
        codec.time_base, codec.sample_aspect_ratio = TICK, PIXEL
        codec.thread_count = 1  # it encodes in our thread, which has a low priority
        file.start_encoding()  # opens the file: an error comes now and not after the recording
    except OSError as error:
        raise FileError(f"{path} cannot be written: {error}") from error
    video = Recording(start)
    waiting = _Waiting(WAITING)

    def reading() -> None:
        """Read frames until the end, then give the time of the end."""
        at, parts, new = start, first, sum(map(len, first))
        try:
            while not video._stop.is_set():
                waiting.put((at, parts, new + 1))
                video.frames += 1
                at, now = time.monotonic(), read()
                # a part that did not change takes no more memory
                new = sum(len(a) for a, b in zip(now, parts) if a != b)
                menus, palettes, page = (b if a == b else a for a, b in zip(now, parts))
                parts = menus, palettes, page
        except Exception as error:
            video._error = error
        end = time.monotonic()
        video.seconds = end - start
        video._ended.set()
        waiting.put((end, None, 1))

    def encoding() -> None:
        """Draw and encode the frames, and close the file. After an error, only empty the queue."""
        if sys.platform == "linux":  # there, a thread has a priority of its own
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 19)
        try:
            with file:
                _encode(av, file, stream, start, iter(waiting.get, None))
        except Exception as error:
            video._error = video._error or error
            video._stop.set()
            while not video._ended.is_set() or not waiting.empty():
                with contextlib.suppress(queue.Empty):
                    waiting.get(timeout=0.1)

    threads = [threading.Thread(target=run, daemon=True) for run in (reading, encoding)]
    for thread in threads:
        thread.start()
    try:
        yield video
    finally:
        video._stop.set()
        for thread in threads:
            thread.join()
    if video._error:
        raise UnavailableError(
            f"the recording stopped after {video.seconds:.0f} s, and {path} has what came before: {video._error}"
        ) from video._error


def _encode(
    av: Any,
    file: Any,
    stream: Any,
    start: float,
    frames: Iterator[tuple[float, Parts | None, int]],
) -> None:
    """Write the frames into ``file`` up to the one without a picture, whose time is the end of the video."""
    import numpy as np

    screen: Any = None
    last: Parts | None = None
    for at, parts, _ in frames:
        if parts is not None and parts != last:
            last = parts
            planes, palettes, video = parts
            back: Any = video
            if any(video):  # libav converts a page 20 times as fast as compose
                page = np.frombuffer(video, np.uint8).reshape(camshot.H, 1024, 2)
                back = (
                    av.VideoFrame.from_ndarray(page[:, : camshot.W].copy(), "yuyv422")
                    .reformat(
                        format="rgb24", src_colorspace="ITU601", src_color_range="JPEG"
                    )
                    .to_ndarray()
                )
            screen = camshot.compose(planes, palettes, back)
        # at the end, the last picture again: it shows until then
        frame = av.VideoFrame.from_ndarray(screen, "rgb24")
        frame.pts, frame.time_base = round((at - start) * 1000), TICK
        file.mux(stream.encode(frame))
        if parts is None:
            break
    file.mux(stream.encode(None))
