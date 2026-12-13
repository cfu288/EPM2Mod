"""Layer 2 of the camera API: proven sequences of ``camprim`` calls, each with bounded waits.

A recipe takes a ``Cam``: the link, ``say`` (one output line), ``wait`` and ``clock``, and ``log``, which gets the
time and the reason of each start, first end and ``press_movie_button`` press. A recipe's "Proof" names the camera run of the
same lines in the same order; these functions themselves have not run on a camera. The movie recipes keep the movie task's rules (camera 2026-12-12, movx1 to movx5):
a start only in state 2 with the ready function, a first end only in state 6 with the recording function, a second
end only in state 10 with ``MOV_ENDED``; in any other state the camera drops the command and the line never answers.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Literal, NoReturn

from . import camprim
from .camlink import StartError, Transport
from .camprim import (
    MOV_ENDED,
    MOV_FN_READY,
    MOV_FN_RECORDING,
    MOV_READY,
    MOV_RECORDING,
    MOV_STARTING,
    Key,
    LensInfo,
    MovReply,
    ReplyError,
)
from .camshell import DUMP_FILE, Guard, deferred_signals
from .errors import UnavailableError


@dataclass
class Cam:
    """What a recipe uses: the link, where it says what it sent, how it waits and its clock."""

    link: Transport
    say: Callable[[str], None] = print
    wait: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    #: (clock time, why) of each start, first end and ``press_movie_button`` press sent.
    log: list[tuple[float, str]] = field(default_factory=list)
    #: True from a `mov exec` start this ``Cam`` sent until MOV_TASK is seen ready again (``take_photo``).
    direct: bool = False
    #: When this ``Cam`` sent a photo's full press, and when the media-writing flag last read 1 (clock times).
    photo_at: float | None = None
    writing_at: float | None = None


class CameraStateError(StartError):
    """A recipe refused to send: the camera's state, read by peek, does not allow the command now. Nothing was sent.

    ``read`` holds the words read (name and value), ``todo`` what to do.
    """

    def __init__(self, what: str, read: Mapping[str, int], todo: str) -> None:
        """One message: what failed, the words read, what to do."""
        words = ", ".join(f"{name} 0x{value:X}" for name, value in read.items())
        super().__init__(f"{what} ({words}): {todo}")
        self.read, self.todo = dict(read), todo


class CardBusy(CameraStateError):
    """The camera writes to the card (the media-writing flag read 1): only peeks may go now."""


class PhotoPending(CameraStateError):
    """A photo's full press was sent and its save has not been seen yet: no movie start."""


class DirectRecordingActive(CameraStateError):
    """A recording started with `mov exec` runs: no photo into it (every one hung the camera, 2026-12-12)."""


class NotInLiveView(CameraStateError):
    """The GUI state is not a shooting screen (``LIVE_VIEW_STATES``): no movie start and no photo."""


class RecordingNotReady(CameraStateError):
    """MOV_TASK is not in the state a movie line needs: a start needs state 2 with ``MOV_FN_READY``, a first end
    state 6 with ``MOV_FN_RECORDING``, a second end state 10 with ``MOV_ENDED``."""


#: The shooting screens' GUI states: live view 0x5000 at start-up, still live view 0x51xx, and 0x5302 while a photo
#: taken during a recording is saved (camera 2026-12-12). A `mov exec` start in 0x5302 worked (movx4).
LIVE_VIEW_STATES = range(0x5000, 0x6000)


def _live_view(cam: Cam, what: str) -> None:
    """Return when the GUI state is a shooting screen.

    Raises:
        NotInLiveView: it is not.
    """
    state = camprim.gui_state(cam.link)
    if state not in LIVE_VIEW_STATES:
        raise NotInLiveView(
            f"{what}: not sent, the camera is not in live view",
            {"GUI state": state},
            "close the menu or the playback screen on the camera, then try again",
        )


def _not_ready(cam: Cam, what: str, needed: str) -> NoReturn:
    """Refuse a movie line that MOV_TASK's state does not allow.

    Raises:
        RecordingNotReady: always, with the state and the function read.
    """
    raise RecordingNotReady(
        f"{what}: not sent, the movie task is not {needed}",
        _words(cam, camprim.MOV_STATE, camprim.MOV_CONTEXT),
        "switch the camera off and on if it stays so, then run again",
    )


def _oneline(text: str) -> str:
    """An answer on one line, or ``(no answer)``."""
    return text.strip().replace("\n", " | ") or "(no answer)"


# --- the movie task

#: The longest wait for MOV_TASK to reach the state a command needs (s); the command is not sent before it.
MOV_READY_WAIT = 10.0
#: How often a wait looks at the camera (s).
POLL = 0.05
#: MOVREC's answer to a start while it still runs a recording: its request check 0x7E6ED2E2 takes only RECORD_END
#: and answers anything else with this (camera 2026-12-12, movx4: `mov exec 1` after a photo; MOV_TASK was in
#: state 2 and went on to 6 with no frames).
STILL_RECORDING = "MOV_RET_UNDEF_COMMAND"
START, END = "MOV_CMD_RECORD_START", "MOV_CMD_RECORD_END"
#: The movie task's start and stop lines, with the name each answer prints.
DIRECT = {"start": ("mov exec 1", START), "stop": ("mov exec 2", END)}


def movie_ready(cam: Cam, wait_for: float = MOV_READY_WAIT) -> bool:
    """True once MOV_TASK is in state 2 with the ready function, looked at every ``POLL`` for ``wait_for``.

    Use it before you send a movie start yourself; ``send_start`` already calls it.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).
        wait_for: The longest wait, in seconds.

    Returns:
        True when MOV_TASK is ready; False after ``wait_for`` (the state and function are said).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> movie_ready(cam)
        True

    Camera:
        ``MOV_STATE`` and ``MOV_CONTEXT``; camera 2026-12-12 (movx1 to movx5).
    """
    link, waited = cam.link, 0.0
    while (state := camprim.mov_task_state(link)) != MOV_READY or (
        camprim.mov_task_function(link)
    ) != MOV_FN_READY:
        if waited >= wait_for:
            cam.say(
                f"the movie task is in state {state}, not 2 (ready), function "
                f"0x{camprim.mov_task_function(link):08X}, after {wait_for:.0f} s"
            )
            return False
        cam.wait(POLL)
        waited += POLL
    if waited:
        cam.say(f"the movie task was ready after {waited:.2f} s")
    return True


def past_start(cam: Cam, wait_for: float = MOV_READY_WAIT) -> int:
    """MOV_TASK's state once it is not 5 (starting), or 5 after ``wait_for``.

    A first end in state 5 is held by MOV_TASK and never answers, so a stop waits for this first.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).
        wait_for: The longest wait, in seconds.

    Returns:
        MOV_TASK's state number once it is not 5, or 5 after the wait.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> past_start(cam)
        6

    Camera:
        ``MOV_STATE``; RECORD_END is held in state 5 (0x7E6C58D4); camera 2026-12-12.
    """
    waited = 0.0
    while (
        state := camprim.mov_task_state(cam.link)
    ) == MOV_STARTING and waited < wait_for:
        cam.wait(POLL)
        waited += POLL
    return state


#: How many reads of 0 in a row, ``POLL`` s apart, end a save that was seen at 1. Camera mflag1 (2026-12-12): a
#: photo's flag read 1 from +0.014 s to +1.255 s after the full press, then 0; every freeze seen had the flag at 1.
CLEAR_READS = 2
#: How long after a photo's full press a movie start waits for its save to be seen (s); a save took 1.25 s (camera
#: mflag1, 2026-12-12).
PHOTO_WAIT = 5.0


def _card_idle(cam: Cam, why: str, n: Literal[1, 2]) -> None:
    """Return once the card is idle (``wait_card_idle``).

    Raises:
        CardBusy: the camera still wrote to the card after ``CARD_WAIT`` s.
    """
    if not wait_card_idle(cam):
        raise CardBusy(
            f"movie task ({why}): mov exec {n} not sent, the camera still writes to the card",
            _words(cam, camprim.MEDIA_WRITING),
            "wait until the camera has saved the photo, then try again",
        )


def _mov_exec(cam: Cam, why: str, n: Literal[1, 2]) -> MovReply | None:
    """Send ``mov exec n`` (Ctrl-C waits for it) and say it; None when the guard refused it.

    Raises:
        UnavailableError: the link failed or the camera did not answer.
    """
    sent = cam.clock()
    with deferred_signals():
        try:
            reply = camprim.mov_exec(cam.link, n)
        except PermissionError as error:
            cam.say(f"movie task ({why}): {error}")
            return None
    cam.say(
        f"movie task ({why}): mov exec {n} -> {_oneline(reply.text)} ({cam.clock() - sent:.2f} s)"
    )
    cam.log.append((cam.clock(), why))
    if n == 1 and START in reply.text:
        cam.direct = True
    return reply


def _words(cam: Cam, *addresses: camprim.Address) -> dict[str, int]:
    """The words at ``addresses`` by name, read by peek (for a refusal's message)."""
    names = {
        camprim.MEDIA_WRITING: "media-writing flag",
        camprim.MOV_STATE: "MOV_TASK state",
        camprim.MOV_CONTEXT: "MOV_TASK function",
    }
    return {names.get(a, f"0x{a:08X}"): camprim.word(cam.link, a) for a in addresses}


def send_start(cam: Cam) -> MovReply | None:
    """Send the movie task's start once it is ready (``movie_ready``); None when the allow-list refused it.

    Use ``start_recording`` unless you need the camera's answer text. It waits for MOV_TASK, for the card and for a
    photo's save, then sends ``mov exec 1``.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        The movie task's answer (``MovReply``), or None when the allow-list refused the line.

    Raises:
        NotInLiveView: the camera is not in live view.
        RecordingNotReady: MOV_TASK was not ready (state 2 with ``MOV_FN_READY``) within ``MOV_READY_WAIT`` s.
        UnavailableError: as the link, or when the line gets no answer in ``camprim.LINE_WAIT`` s.
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        CardBusy: the camera still wrote to the card after ``CARD_WAIT`` s; the movie line was not sent.
        PhotoPending: a movie start within ``PHOTO_WAIT`` s of a photo whose save was not seen; nothing was sent.

    Example:
        >>> send_start(cam).command
        'MOV_CMD_RECORD_START'

    Camera:
        ``mov exec 1`` (MOV_CMD_RECORD_START to MOV_TASK); camera 2026-12-12, movx1.
    """
    if not movie_ready(cam):
        _not_ready(cam, "movie task (start)", "ready (state 2)")
    _card_idle(cam, "start", 1)
    if cam.photo_at is not None:
        since = cam.clock() - cam.photo_at
        if since < PHOTO_WAIT and (
            cam.writing_at is None or cam.writing_at < cam.photo_at
        ):
            raise PhotoPending(
                f"movie task (start): no start {since:.2f} s after a photo whose save was not seen",
                _words(cam, camprim.MEDIA_WRITING, camprim.MOV_STATE),
                f"wait {PHOTO_WAIT:.0f} s after a photo, or until the media-writing flag has gone to 1 and back",
            )
    _live_view(cam, "movie task (start)")
    return _mov_exec(cam, "start", 1)


def start_recording(cam: Cam) -> bool:
    """Start a movie recording with the movie task's own command; True when the movie task took it.

    Proof: camera 2026-12-12 (movx1, c4314440).

    The start for a recording you control from the PC; it is below the GUI, so no menu or movie button state is
    needed. Do not take a photo while it runs: end it first.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        True when the movie task took the start.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
        CardBusy: the camera still wrote to the card after ``CARD_WAIT`` s; the movie line was not sent.
        PhotoPending: a movie start within ``PHOTO_WAIT`` s of a photo whose save was not seen; nothing was sent.
        NotInLiveView: the camera is not in live view; nothing was sent.
        RecordingNotReady: MOV_TASK is not in the state the movie line needs; the line was not sent.

    Example:
        >>> start_recording(cam)
        True

    Camera:
        ``mov exec 1``; camera 2026-12-12 (movx1, c4314440).
    """
    reply = send_start(cam)
    return reply is not None and START in reply.text


def second_end(cam: Cam) -> bool:
    """The stock stop's second end: sent once MOV_TASK waits for it in state 10 with ``MOV_ENDED``; True once
    MOV_TASK is ready again.

    Part of ``stop_recording``; call it alone only when MOV_TASK waits in state 10 after a first end.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        True when the end was taken and MOV_TASK is ready again.

    Raises:
        RecordingNotReady: MOV_TASK did not wait for the second end within ``MOV_READY_WAIT`` s.
        CardBusy: the camera still wrote to the card after ``CARD_WAIT`` s.
        UnavailableError: the link failed or the camera did not answer.
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.

    Example:
        >>> second_end(cam)
        True

    Camera:
        The stock stop's second RECORD_END (0x7E6C576B, 0x7E6C5797); camera 2026-12-12, movx3.
    """
    waited, link = 0.0, cam.link
    while (
        at := camprim.mov_task_function(link)
    ) != MOV_ENDED or camprim.mov_task_state(link) != 10:
        if waited >= MOV_READY_WAIT:
            _not_ready(
                cam,
                f"movie task (second end, after {MOV_READY_WAIT:.0f} s)",
                f"waiting for it (state 10 with 0x{MOV_ENDED:08X})",
            )
        cam.wait(POLL)
        waited += POLL
    if not wait_card_idle(cam):
        raise CardBusy(
            "movie task (second end): not sent, the camera still writes to the card",
            _words(cam, camprim.MEDIA_WRITING),
            "wait until the camera has saved the photo, then end the recording",
        )
    sent = cam.clock()
    with deferred_signals():
        reply = camprim.mov_exec(link, 2)
    cam.say(
        f"movie task (second end, after {waited:.2f} s): mov exec 2 -> {_oneline(reply.text)} "
        f"({cam.clock() - sent:.2f} s)"
    )
    done = END in reply.text and movie_ready(cam)
    if done:
        cam.direct = False
    return done


def stop_recording(cam: Cam) -> bool:
    """End a recording as the stock stop does: the first end in state 6 with the recording function (after waiting
    out state 5), then ``second_end``. True when both ends were taken and MOV_TASK is ready again.

    Proof: camera 2026-12-12 (movx3, 7fcbf8d3).

    The stop for a recording that ``start_recording`` started. It sends both ends that the stock stop sends; one end
    alone leaves MOV_TASK waiting in state 10.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        True when both ends were taken and MOV_TASK is ready again; False when the camera answered an end without
        taking it.

    Raises:
        RecordingNotReady: MOV_TASK is not recording (state 6 with ``MOV_FN_RECORDING``), or it did not wait for the
            second end.
        UnavailableError: the link failed or the camera did not answer.
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        CardBusy: the camera still wrote to the card after ``CARD_WAIT`` s; the movie line was not sent.

    Example:
        >>> stop_recording(cam)
        True

    Camera:
        ``mov exec 2`` twice (TAKE 0x7E597A19 sends RECORD_END twice); camera 2026-12-12 (movx3, 7fcbf8d3).
    """
    if (
        past_start(cam) != MOV_RECORDING
        or camprim.mov_task_function(cam.link) != MOV_FN_RECORDING
    ):
        _not_ready(cam, "movie task (stop)", "recording (state 6)")
    _card_idle(cam, "stop", 2)
    reply = _mov_exec(cam, "stop", 2)
    if reply is None or END not in reply.text:
        return False
    return second_end(cam)


def finish_end(cam: Cam) -> None:
    """Before a start after the encoder stopped by itself: run what is left of the stock end, so that MOV_TASK is in
    state 2.

    Call it before a start when a recording stopped by itself: MOV_TASK may still record or wait for a second end.
    ``start_after_stop`` calls it.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Raises:
        UnavailableError: the link failed or the camera did not answer.
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        CardBusy: the camera still wrote to the card after ``CARD_WAIT`` s; the movie line was not sent.
        RecordingNotReady: MOV_TASK is not in the state the movie line needs; the line was not sent.

    Example:
        >>> finish_end(cam)

    Camera:
        ``MOV_STATE`` and ``MOV_CONTEXT``, then ``mov exec 2`` when needed; camera 2026-12-12, movx4.
    """
    if past_start(cam) == MOV_RECORDING:
        cam.say("the movie task still records: ending it first")
        stop_recording(cam)
    elif camprim.mov_task_function(cam.link) == MOV_ENDED:
        cam.say("the movie task waits for the second end: sending it")
        second_end(cam)


def start_after_stop(cam: Cam) -> bool:
    """Start a recording after one ended (by itself or by a stop): finish its end, start, and when MOVREC still ran
    the old recording (after a photo), end it as the stock stop does and start again. True when started.

    Proof: camera 2026-12-12 (movx4).

    Use it for every start after the first one of a session, including after a photo.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        True when the new recording started.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
        CardBusy: the camera still wrote to the card after ``CARD_WAIT`` s; the movie line was not sent.
        PhotoPending: a movie start within ``PHOTO_WAIT`` s of a photo whose save was not seen; nothing was sent.
        NotInLiveView: the camera is not in live view; nothing was sent.
        RecordingNotReady: MOV_TASK is not in the state the movie line needs; the line was not sent.

    Example:
        >>> start_after_stop(cam)
        True

    Camera:
        ``mov exec`` 2 and 1; MOV_RET_UNDEF_COMMAND from MOVREC 0x7E6ED2E2 after a photo; camera 2026-12-12, movx4.
    """
    finish_end(cam)
    reply = send_start(cam)
    if reply is None or START not in reply.text:
        return False
    if STILL_RECORDING in reply.text:
        cam.say("the recorder still ran the old recording: ending it first")
        return stop_recording(cam) and start_recording(cam)
    return True


def restart_segment(cam: Cam) -> None:
    """End the recording and start a new one (a new movie file): ``stop_recording``, then ``start_after_stop`` at
    once. After both ends MOV_TASK is in state 2 and the encoder has stopped, so there is nothing to wait out. After a
    failed end nothing more is sent.

    Proof: camera 2026-12-12 (run1000: a restart every 600 s; run1100: the start at once after both ends).

    Use it to start a new movie file before the camera's own limit ends the recording.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Raises:
        StartError: the end or the start was not taken.
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
        CardBusy: the camera still wrote to the card after ``CARD_WAIT`` s; the movie line was not sent.
        PhotoPending: a movie start within ``PHOTO_WAIT`` s of a photo whose save was not seen; nothing was sent.
        NotInLiveView: the camera is not in live view; nothing was sent.
        RecordingNotReady: MOV_TASK is not in the state the movie line needs; the line was not sent.

    Example:
        >>> restart_segment(cam)

    Camera:
        ``mov exec`` 2, 2, 1; camera 2026-12-12 (run1000: a restart every 600 s; run1100).
    """
    if not stop_recording(cam):
        # nothing more is sent: a start now could meet a movie task that does not answer it
        raise StartError(
            "the camera did not end the recording cleanly: switch the camera off and on, then run again"
        )
    if not start_after_stop(cam):
        raise StartError(
            "the camera did not take the movie task's start again after its restart: run again"
        )


def stop_words(cam: Cam) -> dict[str, int]:
    """MOVREC's stop words and MOV_TASK's function and state, said in one line (when a recording stopped by itself).

    Call it when a recording stopped by itself; the line it says tells why it stopped.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        Name -> word: the ``camprim.STOP_WORDS`` and MOV_TASK's function and state.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> stop_words(cam)["MOV_TASK state"]
        2

    Camera:
        ``camprim.STOP_WORDS``, ``MOV_CONTEXT`` and ``MOV_STATE``; camera 2026-12-12.
    """
    got = camprim.movrec_stop_words(cam.link)
    got["MOV_TASK function"], got["MOV_TASK state"] = (
        camprim.mov_task_function(cam.link),
        camprim.mov_task_state(cam.link),
    )
    cam.say("stop words: " + ", ".join(f"{k} 0x{v:X}" for k, v in got.items()))
    return got


# --- keys

#: A half press and its release; a photo (as the card runner takes one, 2026-12-07).
KeyPress = tuple[Key, Literal[0, 1]]
#: A press and release of the movie button.
MOVIE_PRESS: tuple[KeyPress, ...] = ((Key.MOVIE, 0), (Key.MOVIE, 1))
HALF: tuple[KeyPress, ...] = ((Key.SHUTTER_HALF, 0), (Key.SHUTTER_HALF, 1))
PHOTO: tuple[KeyPress, ...] = (
    (Key.SHUTTER_HALF, 0),
    (Key.SHUTTER_FULL, 0),
    (Key.SHUTTER_FULL, 1),
    (Key.SHUTTER_HALF, 1),
)


def key_line(press: KeyPress) -> str:
    """The shell line of a key level (``camprim.ui_key``).

    Use it to show or log the line that a key press sends.

    Args:
        press: A key and its level: (``camprim.Key``, 0 pressed or 1 released).

    Returns:
        The shell line, for example ``ui key skey 257 0``.

    Raises:
        None.

    Example:
        >>> key_line((Key.SHUTTER_FULL, 0))
        'ui key skey 257 0'

    Camera:
        None: it builds the text of ``ui key skey``; it sends nothing.
    """
    return f"ui key skey {int(press[0])} {press[1]}"


def press_keys(cam: Cam, presses: Iterable[KeyPress], gap: float = 0.25) -> list[str]:
    """Send key levels ``gap`` s apart, never cut in half by Ctrl-C; return the answers.

    Proof: camera 2026-12-12 (a photo during ``camera live``).

    The base of every key recipe. Use ``focus``, ``take_photo`` or ``press_movie_button`` for those presses; use
    this for other keys (menu navigation).

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).
        presses: The key levels to send in order, each (``camprim.Key``, 0 pressed or 1 released).
        gap: The time between two levels, in seconds.

    Returns:
        The camera's answer to each level.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> press_keys(cam, [(Key.MENU, 0), (Key.MENU, 1)])
        ['event = 00000089\\nstate = 00000000\\n', ...]

    Camera:
        ``ui key skey`` (UI_IN, emitter 0x7E50A7AC); camera 2026-12-12 (a photo during ``camera live``).
    """
    answers = []
    with deferred_signals():
        for i, (key, bit) in enumerate(presses):
            if i:
                cam.wait(gap)
            answers.append(camprim.ui_key(cam.link, key, bit).text.strip())
    return answers


def focus(cam: Cam) -> list[str]:
    """A half press of the shutter button: the camera focuses.

    The camera focuses as for a half press of the shutter button by hand.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        The camera's answer to each of the two levels.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> focus(cam)
        ['', '']

    Camera:
        ``ui key skey 256`` 0 and 1; camera 2026-12-12.
    """
    return press_keys(cam, HALF)


def take_photo(cam: Cam) -> list[str]:
    """A full press of the shutter button: the camera takes a photo, written to the card as usual.

    Takes a photo as the shutter button does. During a recording started with ``start_recording`` it refuses:
    ``camh264.Recorder.photo`` ends that recording, takes the photo and starts it again.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        The camera's answer to each of the four levels (half, full, release full, release half).

    Raises:
        NotInLiveView: the camera is not in live view.
        DirectRecordingActive: a recording that this ``Cam`` started with `mov exec` still runs (MOV_TASK state 6 or
            10): end it first (``camh264.Recorder.photo`` does).
        UnavailableError: the link failed or the camera did not answer.
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.

    Example:
        >>> take_photo(cam)
        ['', '', '', '']

    Camera:
        ``ui key skey`` 256 and 257; camera 2026-12-12 (photos during ``camera live``; the hangs with ``mov exec``
        recordings: teth6, movx6, mflag2).
    """
    if cam.direct:
        state = camprim.mov_task_state(cam.link)
        if state in (MOV_RECORDING, 10):
            raise DirectRecordingActive(
                "no photo: a recording started with `mov exec` is running",
                _words(cam, camprim.MOV_STATE, camprim.MOV_CONTEXT),
                "end the recording first (the two-stage end), then take the photo",
            )
        cam.direct = False
    _live_view(cam, "photo")
    answers = press_keys(cam, PHOTO)
    cam.photo_at = cam.clock()
    return answers


def press_movie_button(cam: Cam, why: str) -> None:
    """Press and release the movie button as a hand does (0.5 s held); say each line and its answer.

    Proof: camera 2026-12-11.

    Starts or stops a recording as the movie button does. ``camh264.Recorder`` uses it by default.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).
        why: A word for the said lines, such as "start" or "stop".

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> press_movie_button(cam, "start")

    Camera:
        ``ui key skey 4617`` 0 and 1; camera 2026-12-11.
    """
    with deferred_signals():
        for level in (0, 1):
            event = camprim.ui_key(cam.link, Key.MOVIE, 0 if level == 0 else 1)
            line = key_line((Key.MOVIE, level))
            cam.say(f"movie button ({why}): {line} -> {_oneline(event.text)}")
            if not level:
                cam.wait(0.5)
    cam.log.append((cam.clock(), why))


#: Still-shooting live view; the state while the camera focuses (half press: its event list has no button events,
#: camera runner-2 run); after a photo taken while recording, which a movie press leaves without recording (MTP run).
LIVE_VIEW, FOCUSING, AFTER_SHOT = 0x5100, 0x5101, 0x5302
#: Live view while the camera shoots for the PC (cable in): after a photo's 0x5302 a movie press leads here, not to
#: 0x5100 (camera MTP run 2026-12-12).
PC_LIVE_VIEW = 0x5300
#: The GUI states in which a movie press starts a recording.
LIVE_VIEWS = (LIVE_VIEW, PC_LIVE_VIEW)


def return_to_live_view(cam: Cam, wait_for: float) -> int:
    """Bring the camera to plain live view (a GUI state of ``LIVE_VIEWS``) within ``wait_for`` s; return the state.

    In ``FOCUSING`` a half press and its release end it; in ``AFTER_SHOT`` one movie press leaves it without
    recording (camera, MTP runs 2026-12-12).

    Call it before a movie button press: a press in another screen does something else.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).
        wait_for: The longest wait, in seconds.

    Returns:
        The GUI state at the end: one of ``LIVE_VIEWS``, or another state after the wait.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> hex(return_to_live_view(cam, 5.0))
        '0x5300'

    Camera:
        ``camprim.GUI_STATE``; 0x5302 -> 0x5300 after a movie press with the cable in (camera MTP run 2026-12-12).
    """
    waited, sent = 0.0, False
    while (
        state := camprim.gui_state(cam.link)
    ) not in LIVE_VIEWS and waited < wait_for:
        if not sent and state in (FOCUSING, AFTER_SHOT):
            if state == FOCUSING:
                presses, why = HALF, "a half press and its release"
            else:
                presses = MOVIE_PRESS
                why = "the movie button, to leave the photo"
            cam.say(f"GUI state 0x{state:04X}: {why}, to return to live view")
            with deferred_signals():
                for key, bit in presses:
                    camprim.ui_key(cam.link, key, bit)
                    cam.wait(0.3)
                    waited += 0.3
            sent = True
            continue
        cam.wait(POLL)
        waited += POLL
    return state


# --- settings


class UsbMode(IntEnum):
    """USB Mode (setting 82): Storage mounts as a disk at once; MTP is the PC link; Auto shows the camera's USB screen."""

    STORAGE = 0
    #: Set and read back on the camera (2026-12-12); that it then connects as MTP without the screen is untested.
    MTP = 4
    AUTO = 255


def read_setting(cam: Cam, info: camprim.InfoId, stored: bool = False) -> int:
    """A setting's current value, or its stored value. Proof: camera-1, 2026-12-07.

    The way to read a setting. The value's meaning is in the settings table of the camera API reference.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).
        info: The setting's info id (``camprim.InfoId``), one of the allow-list's ``info_ids``.
        stored: True for the stored value (the one a mode change brings back), False for the current one.

    Returns:
        The setting's value.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> read_setting(cam, InfoId(6))
        1536

    Camera:
        ``app Get_CameraInfo`` (0x7E67F822) or ``app Get_CameraUserInfo``; camera-1, 2026-12-07.
    """
    if stored:
        return camprim.get_camera_user_info(cam.link, info)
    return camprim.get_camera_info(cam.link, info)


def set_setting(cam: Cam, info: camprim.InfoId, value: int) -> int:
    """Write a setting as a menu change does (stored, then current) and read the stored value back.

    Proof: camera, the arm scripts of every release run.

    The way to change a setting: it writes both values as a menu change does and checks the result. Only the values
    the allow-list lists for the id, or a value read from this camera in this run, are sent.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).
        info: The setting's info id (``camprim.InfoId``); it must be in the allow-list's ``settings``.
        value: The value to write.

    Returns:
        The stored value read back (equal to ``value``).

    Raises:
        PermissionError: a value that the allow-list does not list for ``info`` and that was not read in this run.
        ReplyError: the value read back differs.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> set_setting(cam, InfoId(447), 1)
        1

    Camera:
        ``app Set_CameraUserInfo``, ``app Set_CameraInfo``, ``app Get_CameraUserInfo``; camera, the arm scripts of
        every release run.
    """
    camprim.set_camera_user_info(cam.link, info, value)
    camprim.set_camera_info(cam.link, info, value)
    got = camprim.get_camera_user_info(cam.link, info)
    if got != value:
        raise ReplyError(f"setting {info}: wrote {value}, read back {got}")
    return got


#: The settings that the recipes write: USB Mode and Debug Log.
USB_MODE, DEBUG_LOG = camprim.InfoId(82), camprim.InfoId(447)


def set_usb_mode(cam: Cam, mode: UsbMode) -> int:
    """Set USB Mode. Storage: the camera connects as a disk without its USB screen. Proof: camera 2026-12-11.

    Choose how the camera connects at the next plug: Storage, MTP or Auto (it asks).

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).
        mode: The USB Mode (``UsbMode``).

    Returns:
        The stored value read back.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> set_usb_mode(cam, UsbMode.STORAGE)
        0

    Camera:
        Setting 82; Storage camera 2026-12-11; MTP = 4 set and read back on the camera 2026-12-12.
    """
    return set_setting(cam, USB_MODE, int(mode))


def enable_debug_log(cam: Cam) -> int:
    """Switch the Debug Log On (setting 447); the log is written after the next power cycle. Proof: myset-panel-11.

    Switch it on before a test whose Debug Log you want to read from the card.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        The stored value read back (1).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> enable_debug_log(cam)
        1

    Camera:
        Setting 447 (Debug Log); camera, build myset-panel-11.
    """
    return set_setting(cam, DEBUG_LOG, 1)


def snapshot_settings(cam: Cam) -> dict[camprim.InfoId, tuple[int, ...]]:
    """The settings table: id -> (current, stored, bank 0, bank 1, unknown). Proof: camera 2026-12-07.

    Take it before a test that changes settings, in an earlier connection than the restore.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        Info id -> (current, stored, bank 0, bank 1, unknown).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> snapshot_settings(cam)[InfoId(6)][:2]
        (1536, 1536)

    Camera:
        ``app tool getmodeinfo``; camera 2026-12-07.
    """
    return camprim.getmodeinfo(cam.link)


def restore_settings(
    cam: Cam,
    saved: Mapping[camprim.InfoId, Sequence[int]],
    ids: Iterable[camprim.InfoId],
    guard: Guard,
) -> None:
    """Write back the stored and current values (columns 2 and 1 of ``saved``, a ``snapshot_settings`` table) of
    ``ids``; each stored value is read back.

    ``guard`` is the link's guard (``PtpTransport.guard``): it is told that the values were read from this camera, so
    it lets them be written back, as ``recall`` does in ``camera run``. Only ids of ``settings`` in the allow-list can be
    written. Take the snapshot in an earlier connection: a restore straight after the reads in the same connection
    stopped with a stale status tag (camera 2026-12-11).

    Puts back the settings a test changed, from a ``snapshot_settings`` table.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).
        saved: A ``snapshot_settings`` table: info id -> (current, stored, ...).
        ids: The info ids to write back; each must be in the allow-list's ``settings``.
        guard: The link's guard (``PtpTransport.guard``), told that these values came from this camera.

    Raises:
        PermissionError: a value that the allow-list does not list for its id and that was not read in this run.
        ReplyError: the value read back differs.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> restore_settings(cam, saved, [InfoId(447)], link.guard)

    Camera:
        The same Set lines as ``set_setting``; run through ``camera run`` in the release runs; the stale status tag:
        camera 2026-12-11.
    """
    for info in ids:
        current, stored = saved[info][0], saved[info][1]
        guard.learn(f"app Get_CameraUserInfo {info}", f"value:{stored}")
        guard.learn(f"app Get_CameraInfo {info}", f"value:{current}")
        camprim.set_camera_user_info(cam.link, info, stored)
        camprim.set_camera_info(cam.link, info, current)
        got = camprim.get_camera_user_info(cam.link, info)
        if got != stored:
            raise ReplyError(f"setting {info}: wrote {stored}, read back {got}")


# --- reads


@dataclass(frozen=True)
class Battery:
    """The battery: level in percent, and the voltage as raw 16-bit and 8-bit ADC readings (not volts)."""

    level: int
    vbat16: int
    vbat8: int


def read_battery(cam: Cam) -> Battery:
    """The battery level and voltage. Proof: camera 2026-12-07 (snapshot).

    Check the battery before a long test.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        ``Battery``: the level in percent and the raw 16-bit and 8-bit ADC readings.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> read_battery(cam).level
        100

    Camera:
        ``pwr level`` and ``pwr vbat``; camera 2026-12-07 (snapshot).
    """
    vbat16, vbat8 = camprim.pwr_vbat(cam.link)
    return Battery(camprim.pwr(cam.link, "level"), vbat16, vbat8)


def read_shutter_count(cam: Cam) -> int:
    """The number of pictures the camera has taken (RELEASE of ``sdk api l06``). Proof: every release run.

    The number of pictures the camera has taken in its life.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        The RELEASE counter.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> read_shutter_count(cam)
        13214

    Camera:
        ``sdk api l06`` (API_MAINTENANCE_RELEASE); every release run.
    """
    count = camprim.counters(camprim.sdk_api(cam.link, "l06")).get("RELEASE")
    if count is None:
        raise ReplyError("'sdk api l06': no RELEASE counter in the answer")
    return count


def read_lens(cam: Cam) -> LensInfo:
    """The mounted lens's identity. Proof: camera-3, 2026-12-07.

    Tells which lens is mounted and its firmware.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        ``LensInfo``: 6 id numbers (all 0 with no lens), the serial number and the firmware (1004 = 1.004).

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> read_lens(cam).firmware
        1004

    Camera:
        ``lens confdata lens``; camera-3, 2026-12-07.
    """
    return camprim.lens_confdata(cam.link, "lens")


# --- the card

#: A card sector's size.
SECTOR = 512


def dump_memory(cam: Cam, address: camprim.Address, length: int) -> bytes:
    """Read ``length`` bytes of block 0's RAM from ``address`` through a card file: ``file cd /``, ``file memdump``,
    the file's cluster from ``file ls -l``, then ``file rawread -c`` for each sector. Once per connection (the guard
    allows one memdump per run).

    Proof: camera-2, 2026-12-07 (the camera shell guide, Dump a memory range).

    Reads firmware memory over USB through a card file. Use it once per connection; prefer peek for RAM in the
    uncached view.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).
        address: The start, in block 0's RAM (0x7E421020 to 0x7F1A0FE0).
        length: The byte count, one of the allow-list's ``memdump.lengths``.

    Returns:
        The bytes read.

    Raises:
        PermissionError: a range or a length that the allow-list does not allow, or a second dump.
        ReplyError: a status other than 0 or no file of that size.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> dump_memory(cam, Address(0x7E47B368), 256)[:4]
        b'...'

    Camera:
        ``file memdump`` (0x7E5C3415), ``file ls -l``, ``file rawread -c``; camera-2, 2026-12-07.
    """
    camprim.file_cd_root(cam.link)
    status = camprim.file_memdump(cam.link, address, length)
    if status:
        raise ReplyError(f"file memdump: status 0x{status:04X}")
    entry = next(
        (
            e
            for e in camprim.file_ls(cam.link)
            if e.name == DUMP_FILE and e.size == length
        ),
        None,
    )
    if entry is None:
        raise ReplyError(f"file ls -l: no {DUMP_FILE} of {length} bytes")
    data = b""
    for sector in range(math.ceil(length / SECTOR)):
        read = camprim.file_rawread_cluster(cam.link, entry.cluster, sector)
        if read.status:
            raise ReplyError(
                f"file rawread -c {entry.cluster} {sector}: status 0x{read.status:04X}"
            )
        data += read.data
    if len(data) < length:
        raise ReplyError(f"file rawread: {len(data)} of {length} bytes")
    return data[:length]


#: Where the build label sits (UTF-16LE from 0x7EBB2FEC); the recipe reads it from 0x7EBB2FFA, 82 bytes.
LABEL_AT, LABEL_LENGTH = camprim.Address(0x7EBB2FFA), 82


def read_build_label(cam: Cam) -> str:
    """The firmware's build label (``EPM2Mod ...``), to check that a flash took. Proof: camera 2026-12-07.

    Check that a flash took: the label names the build.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Returns:
        The build label, for example ``EPM2Mod usb-tools-7``.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        ReplyError: the answer did not parse.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> read_build_label(cam)
        'EPM2Mod ...'

    Camera:
        82 bytes at ``LABEL_AT`` 0x7EBB2FFA through ``dump_memory``; camera 2026-12-07.
    """
    raw = dump_memory(cam, LABEL_AT, LABEL_LENGTH)
    return raw.decode("utf-16-le", errors="replace").split("\0")[0].strip()


#: The ON/OFF button's two event words (boot lab 2026-12-12). They run the stock power-off only with no cable: with
#: the cable in, on the USB screen (lab) and in a live session (camera 2026-12-12, usb-tools-6), they and the button
#: itself do nothing.
POWER_EVENTS = (0x0200000C, 0x0201000C)
#: Why a camera connected over USB cannot be switched off by command (camera 2026-12-12, usb-tools-6, MTP): the two
#: ON/OFF event words and the button itself do nothing with the cable in; `sdk api A02 1 3` answered API_ERROR_FAIL;
#: `sdk api A02 1 6` ran the shutdown, the camera left USB after 15.1 s, came back on USB at once and answered
#: nothing while it stayed powered. The shutdown's last step 0x7E45D390 (from 0x7E539EA4) writes the power
#: controller's off command (0x98E00044 = 0x19721030, 0x98E000A4 = 0x20041001) and then spins for ever, so with the
#: plug (a wake source) in, the controller keeps the power on and the camera is left half shut down.
CONNECTED_OFF = (
    "a camera connected over USB cannot be switched off by command: unplug the USB cable (or switch the rig's "
    "detect-line relay off) and the camera switches off by itself"
)


def power_off(cam: Cam) -> None:
    """Refuse: there is no clean power-off over USB (``CONNECTED_OFF``). Kept so callers get the reason.

    Proof: boot lab 2026-12-12 and the camera runs named at ``CONNECTED_OFF`` (the power-off notes of the USB live
    view work).

    Always raises: there is no clean power-off while the cable is in. Unplug the cable instead.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).

    Raises:
        StartError: always.

    Example:
        >>> power_off(cam)
        Traceback (most recent call last):
        ...StartError: a camera connected over USB cannot be switched off by command ...

    Camera:
        ``app evstat 200000c``/``201000c`` (the ON/OFF button's events): boot lab 2026-12-12; never sent over USB.
    """
    raise StartError(CONNECTED_OFF)


#: The longest ``wait_card_idle`` of the movie recipes (s): a photo's save takes 4 to 8 s (camera, MTP runs
#: 2026-12-12).
CARD_WAIT = 15.0


def wait_card_idle(cam: Cam, timeout: float = CARD_WAIT) -> bool:
    """True once the camera does not write a photo to the card (``camprim.media_writing``), looked at with peek every
    ``POLL`` for at most ``timeout`` s; after a 1 it takes ``CLEAR_READS`` reads of 0 in a row. Nothing is sent to the
    shell meanwhile. False after ``timeout`` (said): the caller then sends nothing. The GUI state is not a condition yet: a `mov exec` start in GUI state 0x5302 worked
    (camera movx4), and whether the flag covers the whole save is still to be measured with a peek-only camera probe.

    Why: on usb-tools-6 a card scan (objsync) and a `mov exec` sent while the camera saved a photo each left the camera
    frozen until its battery was pulled (camera 2026-12-12, teth6 and movx6).

    Call it before anything other than a peek after a photo. The movie recipes call it for you.

    Args:
        cam: The recipe context: the link, where lines are said, the wait and the clock (``Cam``).
        timeout: The longest wait, in seconds.

    Returns:
        True when the card is idle; False after ``timeout``.

    Raises:
        PermissionError: the allow-list refused the line, the address or the value; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> wait_card_idle(cam)
        True

    Camera:
        ``camprim.MEDIA_WRITING`` 0xA02B0D08; camera mflag1 2026-12-12; the freezes: teth6 and movx6.
    """
    waited, link, clear, seen = 0.0, cam.link, 0, False
    while True:
        if camprim.media_writing(link):
            cam.writing_at, clear, seen = cam.clock(), 0, True
        else:
            clear += 1
            if clear >= (
                CLEAR_READS if seen else 1
            ):  # a flag never seen at 1 needs no debounce
                break
        if waited >= timeout:
            cam.say(
                f"the camera still writes to the card after {timeout:.0f} s (writing word "
                f"{int(camprim.media_writing(link))}, GUI state 0x{camprim.gui_state(link):04X})"
            )
            return False
        cam.wait(POLL)
        waited += POLL
    if waited:
        cam.say(f"the card was idle after {waited:.2f} s")
    return True
