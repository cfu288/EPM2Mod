"""The screen over USB (usb-lcd): read the Backlit LCD timer's words and judge LCD1-LCD3 of the release test plan.

usb-lcd starts the stock Backlit LCD timer while the camera is connected in MTP with no session of ours, stops it
while our session holds live view, and starts it again in live view after the session (its Debug Log event
``usb_lcd``, action 1, 4 or 5, and 6). A peek reads the timer's mode word (1: on) and its level word (1: dimmed);
a peek opens no session, so it changes neither.
"""

from __future__ import annotations

import struct
from collections.abc import Callable, Sequence
from typing import Any

from . import camprim
from .camlink import Transport

#: Backlit LCD, the seconds before the screen dims (setting 161: 8, 30, 60; 255 Hold).
BACKLIT_LCD = 161
#: The save mode (1: the timer runs) and the level (0 bright, 1 dimmed), uncached view (camera 047, 047c).
MODE, LEVEL = 0xA05A5C70, 0xA05A5C74
#: The timer's longest delay after its time that LCD1 and LCD3 accept (s; camera 047c: 9 s for 8 s).
SLACK = 3.0
#: usb_lcd's actions: started in the PC sub-app, stopped for our session, our session and no timer, started in
#: live view after our session.
STARTED, STOPPED, NO_TIMER, STARTED_LIVE = 1, 4, 5, 6

#: One reading: seconds after the event, the mode word, the level word.
Reading = tuple[float, int, int]


def read_timer(link: Transport) -> tuple[int, int]:
    """Return the timer's mode and level words, in one peek.

    Raises:
        UnavailableError: the link failed.
    """
    mode, level = struct.unpack("<II", camprim.peek(link, MODE, 8))
    return mode, level


def watch(
    link: Transport,
    seconds: float,
    wait: Callable[[float], None],
    clock: Callable[[], float],
    every: float = 1.0,
) -> list[Reading]:
    """Read the timer every ``every`` s for ``seconds``; each reading's time is counted from the first.

    Raises:
        UnavailableError: the link failed.
    """
    start, out = clock(), []
    while True:
        mode, level = read_timer(link)
        out.append((round(clock() - start, 2), mode, level))
        if clock() - start >= seconds:
            return out
        wait(every)


def _dimmed(readings: Sequence[Reading], backlit: int) -> float | None:
    """The time of the first reading with the timer on and the screen dimmed, if it is within the time + SLACK."""
    for t, mode, level in readings:
        if mode == 1 and level == 1 and t <= backlit + SLACK:
            return t
    return None


def actions(records: Sequence[dict[str, Any]]) -> list[tuple[int, int]]:
    """The usb_lcd records' (action, live_on), in order, from decoded Debug Log records."""
    out = []
    for r in records:
        if r.get("event") != "usb_lcd":
            continue
        what, state = r["args"]["what"], r["args"]["state"]
        action = what["action"] if isinstance(what, dict) else what >> 16 & 0xFF
        live = state["live_on"] if isinstance(state, dict) else state >> 24 & 0xFF
        out.append((action, live))
    return out


def screen_checks(
    backlit: int,
    idle: Sequence[Reading],
    idle_records: Sequence[dict[str, Any]],
    session_records: Sequence[dict[str, Any]],
    after: Sequence[Reading],
    after_records: Sequence[dict[str, Any]],
) -> list[tuple[str, bool, str]]:
    """Judge LCD1-LCD3 from what the camera showed.

    Args:
        backlit: setting 161, the Backlit LCD time (s) the check set.
        idle: the timer read from the moment the camera was back in MTP with no session (a cable-in restart).
        idle_records: the Debug Log records since then.
        session_records: the Debug Log records of a webcam session.
        after: the timer read from the end of that session (its live 0x200).
        after_records: the Debug Log records after the session's end.

    Returns:
        (criterion, passed, what was measured) for LCD1, LCD2 and LCD3. LCD1: the timer starts in MTP (action 1)
        and the screen is dimmed within the time + ``SLACK``. LCD2: during the session the log has action 4 or 5
        and never 1 or 6. LCD3: after the session the log has action 6 and the screen is dimmed within the time +
        ``SLACK``.

    Example:
        >>> [v[0] for v in screen_checks(8, idle, idle_log, session_log, after, after_log) if not v[1]]
        []

    Camera:
        None: judges readings. Camera task 047c measured each line on usb-lcd-frames 2027.02.22.
    """
    first = _dimmed(idle, backlit)
    started = [a for a, _ in actions(idle_records)]
    during = [a for a, live in actions(session_records) if live == 1]
    later = [a for a, _ in actions(after_records)]
    dimmed = _dimmed(after, backlit)
    return [
        (
            "LCD1",
            STARTED in started and first is not None,
            f"actions {sorted(set(started))}; dimmed at {first} s (time {backlit} s)",
        ),
        (
            "LCD2",
            bool(during) and set(during) <= {STOPPED, NO_TIMER},
            f"actions in the session {sorted(set(during))}",
        ),
        (
            "LCD3",
            STARTED_LIVE in later and dimmed is not None,
            f"actions after {sorted(set(later))}; dimmed at {dimmed} s (time {backlit} s)",
        ),
    ]


def dark_after_light(
    records: Sequence[dict[str, Any]], backlit: int, keys: int = 0
) -> tuple[bool, str]:
    """Judge from the Debug Log that a webcam session's screen went dark again each time it was lit (webcam-16).

    Args:
        records: The decoded records of one whole webcam session, in order.
        backlit: Setting 161, the Backlit LCD time (s). Not Hold.
        keys: The fewest times the screen must have been lit and gone dark again: the presses on the camera, each
            made while the screen was dark.

    Returns:
        (passed, what was measured). It passes when the session starts dark (usb_screen action 3), every light (action
        11 a key, 9 the wake request) is followed by dark (action 3) within the time + ``SLACK``, counted from the
        first of its records, and the session's end has its record (action 4). A light may still be on at the end, as
        the computer's stop key lights the screen, when it is not older than that. The log cannot show a backlight
        that the camera lights by itself: SCRN switches it off again within 5 s, without a record.

    Example:
        >>> dark_after_light(records, 8, keys=1)
        (True, 'lit 1 time(s), dark again after [8.1] s; lit at the end: no')

    Camera:
        None: judges records. The rules are gen/usb-screen/scrn.s; lab gen/usb-screen/lab.mjs, K1-K5.
    """
    dark: list[float] = []
    lit: float | None = None
    started = False
    limit = backlit + SLACK
    for r in records:
        if r.get("event") != "usb_screen":
            continue
        what, now = r["args"]["what"], r["time_us"] / 1e6
        action = what["action"]
        if action == 3:
            started = True
            if lit is not None:
                dark.append(round(now - lit, 1))
                lit = None
        elif action in (9, 11) and started and lit is None:
            lit = now
        elif action == 4 and started:
            left = None if lit is None else round(now - lit, 1)
            passed = (
                len(dark) >= keys
                and all(t <= limit for t in dark)
                and (left is None or left <= limit)
            )
            return passed, (
                f"lit {len(dark)} time(s), dark again after {dark} s; "
                f"lit at the end: {'no' if left is None else f'for {left} s'}"
            )
    return False, (
        "no end of the session (usb_screen action 4)"
        if started
        else "no webcam session (usb_screen action 3)"
    )
