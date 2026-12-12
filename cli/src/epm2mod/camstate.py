"""The camera's state preconditions: what must hold, read by peek just before a line or operation is sent.

``camshell.Guard`` decides from the line alone (syntax, the allow-list, values). Every freeze of 2026-12-12 passed it:
a line that is safe in one state hangs the camera in another (a movie start outside MOV_TASK's state 2, a second end
too early, a command while a photo was being saved). ``Preconditions.check`` reads the state the line needs and
refuses with the condition that failed and what was read. ``camlink.PtpTransport`` calls it for every shell line
(``shell``, and its shell session's ``run``, which `camera run` scripts use), every ``live`` and every PTP read, so no
caller can skip it.

The rules (camera 2026-12-12; ``camprim`` documents the states):

- Nothing but peeks while the media-writing flag (``camprim.MEDIA_WRITING``, MediaCtrl::isMediaWriting) reads 1, or
  within ``QUIET`` s of the last time it read 1.
- `mov exec 1` (start) only in MOV_TASK state 2 with the ready function, and not within ``PHOTO_WAIT`` s of a photo's
  full press unless the flag was seen to go to 1 and clear since (a start during a photo's save hung the camera).
- `mov exec 2` only in state 6 with the recording function (first end) or state 10 with ``MOV_ENDED`` (second end).
- No photo (the shutter's full press, or the SDK's release ``sdk api M06`` and ``M87``) while a recording that this
  link started with `mov exec 1` runs (MOV_TASK state 6 or 10): every photo taken into such a recording hung the
  camera (2026-12-12), while photos into button-started recordings worked. End it first
  (``camh264.Recorder.photo``).

The line `sdk api A02` (power off) is on the guard's never-send list. A link without peek (stock firmware) cannot read
the state: the movie lines are then refused, and other lines are not checked.
"""

from __future__ import annotations

import re
import struct
import time
from collections.abc import Callable

from .camprim import (
    MEDIA_WRITING,
    MOV_CONTEXT,
    MOV_ENDED,
    MOV_FN_READY,
    MOV_FN_RECORDING,
    MOV_STATE,
)
from .errors import UnavailableError

#: How long after the media-writing flag last read 1 only peeks are sent (s).
QUIET = 2.0
#: How long after a photo's full press a movie start waits for the save to be seen (s); a save took 1.25 s
#: (camera mflag1, 2026-12-12).
PHOTO_WAIT = 5.0
#: The movie task's lines, and the photo's full press (``camrecipes.PHOTO``: the shutter button's second stage).
START, END, FULL_PRESS = "mov exec 1", "mov exec 2", "ui key skey 257 0"
#: The lines that take a photo.
PHOTO = re.compile(r"ui key skey 257 0|sdk api M(06|87)\b.*")


class Preconditions:
    """The state a line needs, read through ``peek(address, length)`` just before it is sent."""

    def __init__(
        self,
        peek: Callable[[int, int], bytes],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Use ``peek`` and ``clock``; nothing is read yet."""
        self.peek, self.clock = peek, clock
        #: When the media-writing flag last read 1, and when the last photo's full press was sent.
        self.writing_at: float | None = None
        self.photo_at: float | None = None
        #: True from a `mov exec 1` this link sent until MOV_TASK is seen outside states 6 and 10.
        self.direct = False

    def observe(self, address: int, data: bytes) -> None:
        """Note a peek that someone else made: a read of the media-writing flag counts as one of ours."""
        if address == MEDIA_WRITING and len(data) == 4 and struct.unpack("<I", data)[0]:
            self.writing_at = self.clock()

    def _word(self, address: int) -> int:
        """One word."""
        value: int = struct.unpack("<I", self.peek(address, 4))[0]
        return value

    def check(self, line: str | None) -> str | None:
        """None when ``line`` (None: a PTP operation that is not a peek) may be sent now, else why not."""
        photo = line is not None and PHOTO.fullmatch(line) is not None
        movie = line in (START, END) or (photo and self.direct)
        try:
            writing = self._word(MEDIA_WRITING)
        except UnavailableError as error:
            return f"the camera's state cannot be read ({error})" if movie else None
        now = self.clock()
        if writing:
            self.writing_at = now
            return "the camera writes to the card: the media-writing flag 0xA02B0D08 reads 1"
        if self.writing_at is not None and now - self.writing_at < QUIET:
            return f"the media-writing flag cleared {now - self.writing_at:.2f} s ago, under {QUIET:.0f} s"
        if not movie:
            return None
        state, function = self._word(MOV_STATE), self._word(MOV_CONTEXT)
        read = f"MOV_TASK state {state}, function 0x{function:08X}"
        if state not in (6, 10):
            self.direct = False
        if photo:
            if self.direct:
                return (
                    f"a recording started with `mov exec 1` is running ({read}): end it before a photo, a photo "
                    "into it hangs the camera"
                )
            return None
        if line == START:
            if (
                self.photo_at is not None
                and now - self.photo_at < PHOTO_WAIT
                and (self.writing_at is None or self.writing_at < self.photo_at)
            ):
                return (
                    f"a photo is pending: its full press was {now - self.photo_at:.2f} s ago and its save has not "
                    f"been seen ({read})"
                )
            if (state, function) != (2, MOV_FN_READY):
                return f"a movie start needs MOV_TASK state 2 with function 0x{MOV_FN_READY:08X}; read {read}"
        elif (state, function) not in ((6, MOV_FN_RECORDING), (10, MOV_ENDED)):
            return (
                f"a movie end needs MOV_TASK state 6 with function 0x{MOV_FN_RECORDING:08X} or state 10 with "
                f"0x{MOV_ENDED:08X}; read {read}"
            )
        return None

    def sent(self, line: str) -> None:
        """Note a line that was sent: a photo starts its pending time, a `mov exec 1` marks a direct recording."""
        if PHOTO.fullmatch(line):
            self.photo_at = self.clock()
        elif line == START:
            self.direct = True
