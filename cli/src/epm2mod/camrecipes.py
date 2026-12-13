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

from . import camlink, camprim
from .camlink import OBJSYNC, OK, StartError, Transport, object_handles, object_info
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
    """Return True once MOV_TASK reaches state 2 with the ready function, polling every ``POLL`` for up to
    ``wait_for``.

    Call this before sending a movie start command yourself; ``send_start`` already calls it.

    Args:
        cam: The recipe context containing the link, output sink, wait function, and clock (``Cam``).
        wait_for: Maximum wait time in seconds.

    Returns:
        True when MOV_TASK is ready; False if ``wait_for`` elapses first (the current state and function are
        reported).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Wait until MOV_TASK leaves state 5 (starting) and return its new state, or return 5 if ``wait_for`` elapses.

    MOV_TASK holds an initial stop command sent in state 5 and never replies, so stopping a recording waits for this
    first.

    Args:
        cam: The recipe context containing the link, output sink, wait function, and clock (``Cam``).
        wait_for: Maximum wait time in seconds.

    Returns:
        MOV_TASK's state number once it is no longer 5, or 5 after the wait.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Send the movie task's start command once it is ready (``movie_ready``), returning None if the allow-list
    rejected it.

    Use ``start_recording`` unless you need the camera's reply text. This waits for MOV_TASK, the card, and any
    pending photo save, then sends ``mov exec 1``.

    Args:
        cam: The recipe context containing the link, output sink, wait function, and clock (``Cam``).

    Returns:
        The movie task's reply (``MovReply``), or None if the allow-list rejected the line.

    Raises:
        NotInLiveView: The camera is not in live view.
        RecordingNotReady: MOV_TASK did not become ready (state 2 with ``MOV_FN_READY``) within ``MOV_READY_WAIT``
            s.
        UnavailableError: The link failed, or the command received no reply within ``camprim.LINE_WAIT`` s.
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        CardBusy: The camera was still writing to the card after ``CARD_WAIT`` s; the movie command was not sent.
        PhotoPending: A movie start was attempted within ``PHOTO_WAIT`` s of a photo whose save was not observed;
            nothing was sent.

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
    """Start a movie recording using the movie task's own command, returning True if the movie task accepted it.

    Proof: camera 2026-12-12 (movx1, c4314440).

    Starts a PC-controlled recording below the GUI layer, so no menu or movie button state is required. Do not take
    a photo while it is running; stop the recording first.

    Args:
        cam: The recipe context containing the link, output sink, wait function, and clock (``Cam``).

    Returns:
        True if the movie task accepted the start command.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.
        CardBusy: The camera was still writing to the card after ``CARD_WAIT`` s; the movie command was not sent.
        PhotoPending: A movie start was attempted within ``PHOTO_WAIT`` s of a photo whose save was not observed;
            nothing was sent.
        NotInLiveView: The camera is not in live view; nothing was sent.
        RecordingNotReady: MOV_TASK is not in the state required by the movie command; the command was not sent.

    Example:
        >>> start_recording(cam)
        True

    Camera:
        ``mov exec 1``; camera 2026-12-12 (movx1, c4314440).
    """
    reply = send_start(cam)
    return reply is not None and START in reply.text


def second_end(cam: Cam) -> bool:
    """Send the second end command of a stock stop once MOV_TASK is waiting for it in state 10 with ``MOV_ENDED``.
    Returns True once MOV_TASK is ready again.

    This is part of ``stop_recording``; call it on its own only when MOV_TASK is already waiting in state 10 after a
    first end.

    Args:
        cam: Recipe context: the link, where lines are written, the wait, and the clock (``Cam``).

    Returns:
        True when the end command was accepted and MOV_TASK is ready again.

    Raises:
        RecordingNotReady: MOV_TASK did not start waiting for the second end within ``MOV_READY_WAIT`` s.
        CardBusy: The camera was still writing to the card after ``CARD_WAIT`` s.
        UnavailableError: The link failed or the camera did not respond.
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.

    Example:
        >>> second_end(cam)
        True

    Camera:
        Second RECORD_END of the stock stop (0x7E6C576B, 0x7E6C5797); camera 2026-12-12, movx3.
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
    """Stop a recording the same way the stock stop does: wait out state 5, send the first end in state 6 with the
    recording function, then call ``second_end``. Returns True when both ends are accepted and MOV_TASK is ready
    again.

    Proof: camera 2026-12-12 (movx3, 7fcbf8d3).

    Use this to stop a recording started by ``start_recording``. It sends both end commands that the stock stop
    sends; a single end leaves MOV_TASK waiting in state 10.

    Args:
        cam: Recipe context: the link, where lines are written, the wait, and the clock (``Cam``).

    Returns:
        True when both ends were accepted and MOV_TASK is ready again; False when the camera responded to an end
        without accepting it.

    Raises:
        RecordingNotReady: MOV_TASK is not recording (state 6 with ``MOV_FN_RECORDING``), or it did not wait for the
            second end.
        UnavailableError: The link failed or the camera did not respond.
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        CardBusy: The camera was still writing to the card after ``CARD_WAIT`` s; the movie line was not sent.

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
    """Finish the remaining steps of a stock stop after the encoder stops on its own, leaving MOV_TASK in state 2
    before the next start.

    Call this before starting a new recording when the previous one stopped on its own, since MOV_TASK may still be
    recording or waiting for a second end. ``start_after_stop`` calls this automatically.

    Args:
        cam: Recipe context: the link, where lines are written, the wait, and the clock (``Cam``).

    Raises:
        UnavailableError: The link failed or the camera did not respond.
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        CardBusy: The camera was still writing to the card after ``CARD_WAIT`` s; the movie line was not sent.
        RecordingNotReady: MOV_TASK is not in the state required by the movie line; the line was not sent.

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
    """Start a recording after a previous one has ended (either on its own or via a stop). Finishes any remaining end
    steps, starts the new recording, and if MOVREC is still running the old recording (after a photo), ends it like
    a stock stop and starts again. Returns True when started.

    Proof: camera 2026-12-12 (movx4).

    Use this for every recording start after the first one in a session, including after taking a photo.

    Args:
        cam: Recipe context: the link, where lines are written, the wait, and the clock (``Cam``).

    Returns:
        True when the new recording has started.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.
        CardBusy: The camera was still writing to the card after ``CARD_WAIT`` s; the movie line was not sent.
        PhotoPending: A movie start was attempted within ``PHOTO_WAIT`` s of a photo whose save was not seen;
            nothing was sent.
        NotInLiveView: The camera is not in live view; nothing was sent.
        RecordingNotReady: MOV_TASK is not in the state required by the movie line; the line was not sent.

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
    """End the current recording and immediately start a new one (creating a new movie file) by calling
    ``stop_recording`` followed at once by ``start_after_stop``. After both ends, MOV_TASK is in state 2 and the
    encoder has stopped, so no extra wait is needed. If ending fails, nothing further is sent.

    Proof: camera 2026-12-12 (run1000: a restart every 600 s; run1100: immediate start after both ends).

    Use this to begin a new movie file before the camera's own recording limit stops the recording.

    Args:
        cam: Recipe context: the link, where lines are written, the wait, and the clock (``Cam``).

    Raises:
        StartError: The end or start command was not accepted.
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.
        CardBusy: The camera was still writing to the card after ``CARD_WAIT`` s; the movie line was not sent.
        PhotoPending: A movie start was attempted within ``PHOTO_WAIT`` s of a photo whose save was not seen;
            nothing was sent.
        NotInLiveView: The camera is not in live view; nothing was sent.
        RecordingNotReady: MOV_TASK is not in the state required by the movie line; the line was not sent.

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
    """Read and report MOVREC's stop words along with MOV_TASK's function and state on a single line (for use when a
    recording stopped on its own).

    Call this when a recording stops on its own; the line it outputs explains why it stopped.

    Args:
        cam: Recipe context: the link, where lines are written, the wait, and the clock (``Cam``).

    Returns:
        A mapping of name to word containing ``camprim.STOP_WORDS`` along with MOV_TASK's function and state.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the shell line for a key level (``camprim.ui_key``).

    Use this to display or log the line that a key press sends.

    Args:
        press: A key and its level: (``camprim.Key``, 0 for pressed or 1 for released).

    Returns:
        The shell line, for example ``ui key skey 257 0``.

    Raises:
        None.

    Example:
        >>> key_line((Key.SHUTTER_FULL, 0))
        'ui key skey 257 0'

    Camera:
        None: builds the ``ui key skey`` command text without sending anything.
    """
    return f"ui key skey {int(press[0])} {press[1]}"


def press_keys(cam: Cam, presses: Iterable[KeyPress], gap: float = 0.25) -> list[str]:
    """Send a sequence of key levels spaced ``gap`` s apart without being interrupted mid-sequence by Ctrl-C, and
    return the camera's responses.

    Proof: camera 2026-12-12 (a photo during ``camera live``).

    This is the basis for every key recipe. Use ``focus``, ``take_photo``, or ``press_movie_button`` for those
    specific actions; use this function for other keys, such as menu navigation.

    Args:
        cam: Recipe context: the link, where lines are written, the wait, and the clock (``Cam``).
        presses: Key levels to send in order, each as (``camprim.Key``, 0 for pressed or 1 for released).
        gap: Delay between consecutive levels, in seconds.

    Returns:
        The camera's response to each key level.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Half-press the shutter button to focus the camera.

    Focuses the camera just like a manual half-press of the shutter button.

    Args:
        cam: The recipe context: the link, where lines are logged, the wait, and the clock (``Cam``).

    Returns:
        The camera's response to each of the two levels.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> focus(cam)
        ['', '']

    Camera:
        ``ui key skey 256`` 0 and 1; camera 2026-12-12.
    """
    return press_keys(cam, HALF)


def take_photo(cam: Cam) -> list[str]:
    """Fully press the shutter button to take a photo and save it to the card as usual.

    Takes a photo just like pressing the shutter button. It refuses to run during a recording started with
    ``start_recording``; ``camh264.Recorder.photo`` stops that recording, takes the photo, and restarts it.

    Args:
        cam: The recipe context: the link, where lines are logged, the wait, and the clock (``Cam``).

    Returns:
        The camera's response to each of the four levels (half, full, release full, release half).

    Raises:
        NotInLiveView: The camera is not in live view.
        DirectRecordingActive: A recording started by this ``Cam`` with `mov exec` is still running (MOV_TASK state
            6 or 10). End it first (as ``camh264.Recorder.photo`` does).
        UnavailableError: The link failed or the camera did not respond.
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.

    Example:
        >>> take_photo(cam)
        ['', '', '', '']

    Camera:
        ``ui key skey`` 256 and 257; camera 2026-12-12 (photos during ``camera live``; hangs with ``mov exec``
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
    """Press and release the movie button as if by hand (held for 0.5 s), logging each line and its response.

    Proof: camera 2026-12-11.

    Starts or stops a recording just like the movie button. ``camh264.Recorder`` uses this by default.

    Args:
        cam: The recipe context: the link, where lines are logged, the wait, and the clock (``Cam``).
        why: A label for the logged lines, such as "start" or "stop".

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the camera to plain live view (a GUI state in ``LIVE_VIEWS``) within ``wait_for`` s, and return the
    resulting state.

    In ``FOCUSING``, a half press and release exits focusing; in ``AFTER_SHOT``, a single movie button press exits
    without starting a recording (camera, MTP runs 2026-12-12).

    Call this before pressing the movie button, because pressing it on another screen has a different effect.

    Args:
        cam: The recipe context: the link, where lines are logged, the wait, and the clock (``Cam``).
        wait_for: Maximum wait time, in seconds.

    Returns:
        The final GUI state: either a state in ``LIVE_VIEWS`` or whatever state remains after the wait.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> hex(return_to_live_view(cam, 5.0))
        '0x5300'

    Camera:
        ``camprim.GUI_STATE``; 0x5302 -> 0x5300 after a movie press with the cable connected (camera MTP run
        2026-12-12).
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
    """Read a setting's current or stored value. Proof: camera-1, 2026-12-07.

    Use this function to read a camera setting. For what each value means, see the settings table in the camera API
    reference.

    Args:
        cam: The recipe context: the link, where lines are logged, the wait, and the clock (``Cam``).
        info: The setting's info ID (``camprim.InfoId``), which must be in the allow-list's ``info_ids``.
        stored: True to read the stored value (the one restored by a mode change), or False for the current value.

    Returns:
        The setting's value.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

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
    """Write a setting the way a menu change does (stored value, then current value) and read the stored value back.

    Proof: camera, the arm scripts of every release run.

    Use this function to change a setting: it updates both values just like a menu change and verifies the result.
    Only values listed for this ID in the allow-list, or a value previously read from this camera during the same
    run, are sent.

    Args:
        cam: The recipe context: the link, where lines are logged, the wait, and the clock (``Cam``).
        info: The setting's info ID (``camprim.InfoId``), which must be in the allow-list's ``settings``.
        value: The value to write.

    Returns:
        The stored value read back (equal to ``value``).

    Raises:
        PermissionError: The value is not listed for ``info`` in the allow-list and was not read during this run.
        ReplyError: The value read back does not match.
        UnavailableError: The link failed or the camera did not respond.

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
    """Set USB Mode. In Storage mode, the camera connects as a disk without showing its USB screen. Proof: camera
    2026-12-11.

    Chooses how the camera connects the next time it is plugged in: Storage, MTP, or Auto (prompts on screen).

    Args:
        cam: The recipe context: the link, where lines are logged, the wait, and the clock (``Cam``).
        mode: The USB Mode (``UsbMode``).

    Returns:
        The stored value read back.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> set_usb_mode(cam, UsbMode.STORAGE)
        0

    Camera:
        Setting 82; Storage on camera 2026-12-11; MTP = 4 set and read back on camera 2026-12-12.
    """
    return set_setting(cam, USB_MODE, int(mode))


def enable_debug_log(cam: Cam) -> int:
    """Turn Debug Log On (setting 447); the log is written after the next power cycle. Proof: myset-panel-11.

    Enable this before a test when you want to read the Debug Log from the card afterward.

    Args:
        cam: The recipe context: the link, where lines are logged, the wait, and the clock (``Cam``).

    Returns:
        The stored value read back (1).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's response could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> enable_debug_log(cam)
        1

    Camera:
        Setting 447 (Debug Log); camera, build myset-panel-11.
    """
    return set_setting(cam, DEBUG_LOG, 1)


def snapshot_settings(cam: Cam) -> dict[camprim.InfoId, tuple[int, ...]]:
    """Return the settings table mapping each id to (current, stored, bank 0, bank 1, unknown). Verified on camera
    2026-12-07.

    Take a snapshot before a test that changes settings, in an earlier connection than the restore.

    Args:
        cam: The recipe context (``Cam``): the link, where lines are output, the wait, and the clock.

    Returns:
        A mapping of info id -> (current, stored, bank 0, bank 1, unknown).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's reply could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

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
    """Write back the stored and current values (columns 2 and 1 of ``saved``, a ``snapshot_settings`` table) for
    ``ids``; each stored value is read back.

    ``guard`` is the link's guard (``PtpTransport.guard``). It is informed that the values were read from this
    camera so it allows them to be written back, just as ``recall`` does in ``camera run``. Only ids listed under
    ``settings`` in the allow-list can be written. Take the snapshot in an earlier connection: restoring immediately
    after the reads in the same connection stopped with a stale status tag (camera 2026-12-11).

    Restores settings changed by a test from a ``snapshot_settings`` table.

    Args:
        cam: The recipe context (``Cam``): the link, where lines are output, the wait, and the clock.
        saved: A ``snapshot_settings`` table mapping info id -> (current, stored, ...).
        ids: The info ids to write back; each must be in the allow-list's ``settings``.
        guard: The link's guard (``PtpTransport.guard``), informed that these values came from this camera.

    Raises:
        PermissionError: A value is not listed for its id in the allow-list and was not read during this run.
        ReplyError: The value read back does not match.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> restore_settings(cam, saved, [InfoId(447)], link.guard)

    Camera:
        Uses the same Set lines as ``set_setting``; run through ``camera run`` in the release runs; stale status tag
        observed on camera 2026-12-11.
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
    """Return the battery level and voltage. Verified on camera 2026-12-07 (snapshot).

    Use this to check the battery before a long test.

    Args:
        cam: The recipe context (``Cam``): the link, where lines are output, the wait, and the clock.

    Returns:
        ``Battery``: the battery level in percent, along with the raw 16-bit and 8-bit ADC readings.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's reply could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> read_battery(cam).level
        100

    Camera:
        ``pwr level`` and ``pwr vbat``; camera 2026-12-07 (snapshot).
    """
    vbat16, vbat8 = camprim.pwr_vbat(cam.link)
    return Battery(camprim.pwr(cam.link, "level"), vbat16, vbat8)


def read_shutter_count(cam: Cam) -> int:
    """Return the number of pictures the camera has taken (the RELEASE value of ``sdk api l06``). Verified on every
    release run.

    Reports the total number of pictures the camera has taken over its lifetime.

    Args:
        cam: The recipe context (``Cam``): the link, where lines are output, the wait, and the clock.

    Returns:
        The RELEASE counter.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's reply could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the identity of the mounted lens. Verified on camera-3, 2026-12-07.

    Reports which lens is mounted and its firmware version.

    Args:
        cam: The recipe context (``Cam``): the link, where lines are output, the wait, and the clock.

    Returns:
        ``LensInfo``: 6 id numbers (all 0 when no lens is mounted), the serial number, and the firmware version
        (1004 = 1.004).

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's reply could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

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
    """Read ``length`` bytes of block 0's RAM starting at ``address`` through a card file: run ``file cd /`` and ``file
    memdump``, get the file's cluster from ``file ls -l``, and read each sector with ``file rawread -c``. Limited to
    once per connection (the guard allows one memdump per run).

    Verified on camera-2, 2026-12-07 (the camera shell guide, Dump a memory range).

    Reads firmware memory over USB through a card file. Use it once per connection; prefer peek for RAM in the
    uncached view.

    Args:
        cam: The recipe context (``Cam``): the link, where lines are output, the wait, and the clock.
        address: Start address in block 0's RAM (0x7E421020 to 0x7F1A0FE0).
        length: Number of bytes to read; must be one of the allow-list's ``memdump.lengths``.

    Returns:
        The bytes read.

    Raises:
        PermissionError: The address range or length is not allowed by the allow-list, or a second dump was
            attempted.
        ReplyError: The command returned a status other than 0, or no file of that size was found.
        UnavailableError: The link failed or the camera did not respond.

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
    """Return the firmware's build label (``EPM2Mod ...``) to check that a flash took effect. Verified on camera
    2026-12-07.

    Use this to confirm that a flash took effect: the label names the build.

    Args:
        cam: The recipe context (``Cam``): the link, where lines are output, the wait, and the clock.

    Returns:
        The build label, for example ``EPM2Mod usb-tools-7``.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        ReplyError: The camera's reply could not be parsed.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> read_build_label(cam)
        'EPM2Mod ...'

    Camera:
        Reads 82 bytes at ``LABEL_AT`` 0x7EBB2FFA through ``dump_memory``; camera 2026-12-07.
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
    """Refuse to power off: there is no clean power-off over USB (``CONNECTED_OFF``). Kept so callers receive the
    reason.

    Verified in the boot lab on 2026-12-12 and in the camera runs named at ``CONNECTED_OFF`` (the power-off notes of
    the USB live view work).

    Always raises an error: there is no clean power-off while the cable is connected. Unplug the cable instead.

    Args:
        cam: The recipe context (``Cam``): the link, where lines are output, the wait, and the clock.

    Raises:
        StartError: Always raised.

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


class DeleteFailed(UnavailableError):
    """The camera did not delete an empty movie file (DeleteObject answered another code than 0x2001)."""


@dataclass(frozen=True)
class CardSnapshot:
    """The card's objects at a session's start: their handles and file names."""

    handles: frozenset[int]
    names: frozenset[str]


def card_snapshot(cam: Cam) -> CardSnapshot:
    """Read the objects currently on the card once it is idle and the object list is up to date.

    Take this snapshot at the start of a session with movie card writes disabled: ``delete_empty_movies`` deletes
    only objects that are not in it.

    Args:
        cam: The recipe context: the link, where lines are output, the wait, and the clock (``Cam``).

    Returns:
        The handles and file names of the objects on the card.

    Raises:
        CardBusy: The camera was still writing to the card after ``CARD_WAIT`` s; nothing was sent.
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> len(card_snapshot(cam).names)
        412

    Camera:
        objsync (0x9489), GetObjectHandles (0x1007), and GetObjectInfo (0x1008). Not yet run on the camera.
    """
    sync_objects(cam)
    handles = object_handles(cam.link)
    return CardSnapshot(
        frozenset(handles), frozenset(object_info(cam.link, h)[0] for h in handles)
    )


def delete_empty_movies(cam: Cam, start: CardSnapshot, keep_newest: bool) -> list[str]:
    """Delete the empty movie files left on the card by this session, reporting each file deleted or kept.

    When movie card writes are off, each recording start leaves a 0-byte .MOV file (36 on the camera, 2026-12-13). A
    file is deleted only when all of the following hold: its name ends in .MOV, its size is 0 bytes, and neither its
    handle nor its name is in ``start``. Every other new file is kept and reported. Call this after a stop or a
    restart.

    Args:
        cam: Recipe context: the link, line output, wait, and clock (``Cam``).
        start: The ``card_snapshot`` from the start of the session.
        keep_newest: True while a recording is running; keeps the newest empty movie file, which may belong to that
            recording.

    Returns:
        The names of the deleted files.

    Raises:
        CardBusy: The camera was still writing to the card after ``CARD_WAIT`` s; nothing was sent.
        DeleteFailed: The camera failed to delete a file; subsequent files are not attempted.
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> delete_empty_movies(cam, start, keep_newest=False)
        ['PC130001.MOV', 'PC130002.MOV']

    Camera:
        DeleteObject (0x100B, ``camprim.delete_object``) after objsync, GetObjectHandles, and GetObjectInfo. Not yet
        run on the camera.
    """
    sync_objects(cam)
    empty: list[tuple[str, int]] = []
    for handle in sorted(object_handles(cam.link) - start.handles):
        name, size, _ = object_info(cam.link, handle)
        if name in start.names:
            continue  # listed again under a new handle: it was there before the session
        if name.upper().endswith(".MOV") and size == 0:
            empty.append((name, handle))
        else:
            cam.say(f"card: kept {name} ({size} bytes): not an empty movie file")
    empty.sort()
    if keep_newest and empty:
        cam.say(
            f"card: kept {empty[-1][0]} (0 bytes): it may be the running recording's"
        )
        empty = empty[:-1]
    deleted = []
    for name, handle in empty:
        answer = camprim.delete_object(cam.link, camprim.ObjectHandle(handle))
        if answer != OK:
            raise DeleteFailed(
                f"card: {name} not deleted (answer 0x{answer:04X}): delete it on the camera"
            )
        cam.say(
            f"card: deleted {name} (0 bytes, made by this session with the card writes off)"
        )
        deleted.append(name)
    return deleted


def sync_objects(cam: Cam, timeout: float = CARD_WAIT) -> int:
    """Ask the camera to rebuild its object list (usb-tools-6 objsync) once the card is idle.

    Use this when the card's free space has changed so the camera lists the new photo and sends ObjectAdded. Because
    this scans the card, the request waits until the camera finishes saving the photo (``wait_card_idle``, with the
    ``CLEAR_READS`` debounce) and is not sent while the camera is still writing.

    Args:
        cam: The recipe context providing the link, line output, wait, and clock (``Cam``).
        timeout: Maximum time to wait for the card to become idle, in seconds.

    Returns:
        The camera's PTP response: 0x2001 if the list was rebuilt; 0x2019 if the scan came back short (try again
        later); 0x2005 if the firmware does not support objsync.

    Raises:
        CardBusy: The camera was still writing to the card after ``timeout`` s; nothing was sent.
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> sync_objects(cam)
        8193

    Camera:
        PTP operation 0x9489 (``camlink.OBJSYNC``) from usb-tools-6. Sending it while a photo was being saved froze
        the camera until the battery was pulled (camera 2026-12-12, teth6); it has not yet been run on the camera
        after a save.
    """
    if not wait_card_idle(cam, timeout):
        raise CardBusy(
            "objsync: not sent, the camera still writes to the card",
            _words(cam, camprim.MEDIA_WRITING),
            "wait until the camera has saved the photo; the next poll asks again",
        )
    return cam.link.read(OBJSYNC, [])[0]


def wait_card_idle(cam: Cam, timeout: float = CARD_WAIT) -> bool:
    """Return True once the camera is no longer writing a photo to the card (``camprim.media_writing``). The flag is
    checked with peek every ``POLL`` for at most ``timeout`` s; after seeing a 1, it requires ``CLEAR_READS``
    consecutive reads of 0. Nothing is sent to the shell in the meantime. If ``timeout`` expires, it reports this
    and returns False; the caller then sends nothing. The GUI state is not checked yet: starting `mov exec` in GUI
    state 0x5302 worked (camera movx4), and whether the flag covers the entire save still needs to be measured with
    a peek-only camera probe.

    Why: on usb-tools-6, a card scan (objsync) and a `mov exec` sent while the camera was saving a photo each froze
    the camera until its battery was pulled (camera 2026-12-12, teth6 and movx6).

    Call this after taking a photo before doing anything other than a peek. The movie recipes call it for you.

    Args:
        cam: The recipe context: the link, message output, wait, and clock (``Cam``).
        timeout: Maximum wait time, in seconds.

    Returns:
        True when the card is idle; False after ``timeout``.

    Raises:
        PermissionError: The allow-list rejected the line, address, or value; nothing was sent.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> wait_card_idle(cam)
        True

    Camera:
        ``camprim.MEDIA_WRITING`` 0xA02B0D08; camera mflag1 2026-12-12; freezes: teth6 and movx6.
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


# --- the LUT camera check: a look pack onto the card, then Load Looks (camera-check)

#: Load Looks: 0 loads EPM2LOOK.BIN at the next GUI state; it reads 1 once loaded (the allow-list).
LOAD_LOOKS = camprim.InfoId(449)
#: How long Load Looks takes at most.
LOAD_WAIT = 8.0


def put_card_file(
    cam: Cam, name: str, data: bytes, parent: int = camlink.ROOT_FOLDER
) -> int:
    """Write a file to the card over the cable once the card is idle, in place of a file of that name.

    The link writes only the files of ``camlink.WRITABLE``: the look pack and a card script in the card's root, and the
    LUT check's test RAW in a picture folder.

    Args:
        cam: The recipe context (``Cam``).
        name: The file name, one of ``camlink.WRITABLE``.
        data: The file's bytes.
        parent: The folder's handle (``camlink.picture_folder``), or ``camlink.ROOT_FOLDER`` for the card's root.

    Returns:
        The handle of the new file.

    Raises:
        CardBusy: The camera was still writing a photo after ``CARD_WAIT``; nothing was written.
        PermissionError: ``camlink.WRITABLE`` does not allow the file there; nothing was sent.
        UnavailableError: The link failed or the camera did not answer an operation with 0x2001.

    Example:
        >>> put_card_file(cam, "EPM2LOOK.BIN", Path("EPM2LOOK.BIN").read_bytes())
        12

    Camera:
        SendObjectInfo, SendObject, DeleteObject (``camlink.put_file``): untested on camera.
    """
    if not wait_card_idle(cam):
        raise CardBusy(
            f"write {name}",
            _words(cam, camprim.MEDIA_WRITING),
            "wait until the camera has saved the photo, then run the check again",
        )
    handle = camlink.put_file(cam.link, name, data, parent)
    cam.say(f"wrote {name} ({len(data)} bytes) as handle {handle}")
    return handle


#: The card runner's row: 0 arms a run, which starts at the next live view (the allow-list).
RUNNER = camprim.InfoId(448)


def start_card_script(cam: Cam) -> None:
    """Start the card's EPM2CMD.BIN now: arm the card runner, then open and close the menu so live view opens again.

    Args:
        cam: The recipe context (``Cam``).

    Raises:
        PermissionError: The allow-list rejected a line; nothing was sent.
        ReplyError: The camera answered a line with text that does not parse.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> start_card_script(cam)

    Camera:
        Setting 448 = 0 arms a run that starts at live view (the card runner's guide, the Run Custom Script row);
        arming it over the cable during a session, and the menu's MENU MENU to reopen live view: untested on camera.
    """
    camprim.set_camera_info(cam.link, RUNNER, 0)
    press_keys(cam, ((Key.MENU, 0), (Key.MENU, 1), (Key.MENU, 0), (Key.MENU, 1)))


def load_looks(cam: Cam) -> bool:
    """Load the card's look pack, as Custom Menu J → Load Looks → Load does, and wait until the camera has it.

    Args:
        cam: The recipe context (``Cam``).

    Returns:
        True once Load Looks reads 1 (loaded); False after ``LOAD_WAIT``.

    Raises:
        PermissionError: The allow-list rejected a line; nothing was sent.
        ReplyError: The camera answered a setting line with text that does not parse, or another value.
        UnavailableError: The link failed or the camera did not respond.

    Example:
        >>> load_looks(cam)
        True

    Camera:
        ``set 449 0 current`` and MENU MENU as in the release tests' regression card script (step LOOK,
        camera 2026-12-10); over the cable: untested on camera.
    """
    camprim.set_camera_info(cam.link, LOAD_LOOKS, 0)
    press_keys(cam, ((Key.MENU, 0), (Key.MENU, 1), (Key.MENU, 0), (Key.MENU, 1)))
    waited = 0.0
    while camprim.get_camera_info(cam.link, LOAD_LOOKS) != 1:
        if waited >= LOAD_WAIT:
            cam.say(f"Load Looks did not finish in {LOAD_WAIT:.0f} s")
            return False
        cam.wait(POLL)
        waited += POLL
    return True
