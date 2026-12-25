"""The screen over USB (usb-lcd, usb-screen): read the Backlit LCD timer's words and the backlight's state, and judge
the LCD and SCR criteria of the release test plan.

usb-lcd starts the stock Backlit LCD timer while the camera is connected in MTP with no session of ours, stops it
while our session holds live view, and starts it again in live view after the session (its Debug Log event
``usb_lcd``, action 1, 4 or 5, and 6). A peek reads the timer's mode word (1: on) and its level word (1: dimmed);
a peek opens no session, so it changes neither.

usb-screen (webcam-10 on) switches the backlight itself and writes a ``usb_screen`` record each time. The camera's own
code can light it with no record, so ``read_light`` reads the backlight's state too.
"""

from __future__ import annotations

import struct
from collections.abc import Callable, Sequence
from typing import Any

from . import camprim
from .camlink import FIRMUP_WRITE, Transport

#: Backlit LCD, the seconds before the screen dims (setting 161: 8, 30, 60; 255 Hold).
BACKLIT_LCD = 161
#: The save mode (1: the timer runs) and the level (0 bright, 1 dimmed), uncached view (camera 047, 047c).
MODE, LEVEL = 0xA05A5C70, 0xA05A5C74
#: The timer's longest delay after its time that LCD1 and LCD3 accept (s; camera 047c: 9 s for 8 s).
SLACK = 3.0
#: usb_lcd's actions: started in the PC sub-app, stopped for our session, our session and no timer, started in
#: live view after our session.
STARTED, STOPPED, NO_TIMER, STARTED_LIVE = 1, 4, 5, 6

#: The backlight's state: the table of the power control task PER_PCONT (0x60417338, 28 bytes a row, uncached view).
#: Byte 1 of a row is 1 while its output is on. Row 0 is PWM channel 2 (it lights the monitor's backlight), row 6 the
#: port 181 that enables it. V code: every stock backlight on or off goes through this task (0x7E6B0D80 to 0x7E466435,
#: then 0x7E46615E and 0x7E465FCB). V lab 2026-12-25 (gen/usb-screen/lab.mjs, B1): both bytes follow the PWM channel's
#: start and stop. I: memory shows a change within about 0.5 s, as for ``LEVEL`` (the data cache is write-back).
POWER_TABLE, PWM_ON, PORT_ON = 0xA0417338, 1, 6 * 28 + 1
#: usb-screen's flags RUN and OFF (gen/usb-screen/mkspec.py): OFF is 1 while the camera holds its backlight off.
SCREEN_FLAGS = 0xBE4FD0B8
#: usb-screen sends the off again every 5 s in a webcam session, so a light with no record ends within it (s).
RESEND = 5.0
#: Readings of ``read_light`` that lie this close together (s) do not show a light: the off and its state in memory
#: come a moment after the flag.
SETTLE = 0.75
#: The longest a webcam session's screen may stay lit when several presses follow each other, as in a photo (s).
LONGEST = 30.0
#: usb_screen's actions: off by the timer, on by a key, off for a webcam session, on at its end, on for a firmware
#: update, on at the computer's wake request, on by a key in a webcam session.
OFF_TIMER, ON_KEY, OFF_WEBCAM, ON_END, ON_UPDATE, ON_WAKE, ON_WEBCAM_KEY = (
    1,
    2,
    3,
    4,
    8,
    9,
    11,
)
#: usb_screen's refusals: the task did not start.
REFUSED = {7, 10}

#: One reading: seconds after the event, the mode word, the level word.
Reading = tuple[float, int, int]
#: One reading of the backlight: seconds, the test's phase, held off by usb-screen (0 or 1), lit (0 or 1).
Light = tuple[float, str, int, int]
#: One press in the test: its name, the seconds until the backlight was lit and until it was dark (None: it was not).
Press = tuple[str, "float | None", "float | None"]


def read_timer(link: Transport) -> tuple[int, int]:
    """Return the timer's mode and level words, in one peek.

    Raises:
        UnavailableError: the link failed.
    """
    mode, level = struct.unpack("<II", camprim.peek(link, MODE, 8))
    return mode, level


def read_light(link: Transport) -> tuple[int, int]:
    """Return (held off by usb-screen, backlight lit), each 0 or 1.

    The flag is read before and after the state: when it changed in between, the camera is switching, and it counts as
    not held off.

    Raises:
        UnavailableError: the link failed.
    """
    before = camprim.peek(link, SCREEN_FLAGS, 2)[1]
    table = camprim.peek(link, POWER_TABLE, PORT_ON + 1)
    after = camprim.peek(link, SCREEN_FLAGS, 2)[1]
    return (
        int(before == after == 1),
        int(table[PWM_ON] != 0 and table[PORT_ON] != 0),
    )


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
        last of its records (each press starts the time again) and within ``LONGEST`` from the first, and the
        session's end has its record (action 4). A light may still be on at the end, as the computer's stop key lights
        the screen, when it is not older than that. A backlight that the camera lights by itself has no record:
        ``light_checks`` judges it.

    Example:
        >>> dark_after_light(records, 8, keys=1)
        (True, 'lit 1 time(s), dark again after [8.1] s; lit at the end: no')

    Camera:
        None: judges records. The rules are gen/usb-screen/scrn.s; lab gen/usb-screen/lab.mjs, K1-K5.
    """
    dark: list[float] = []
    lit: float | None = None
    last = 0.0
    slow = started = False
    limit = backlit + SLACK
    for r in records:
        if r.get("event") != "usb_screen":
            continue
        what, now = r["args"]["what"], r["time_us"] / 1e6
        action = what["action"]
        if action == 3:
            started = True
            if lit is not None:
                dark.append(round(now - last, 1))
                slow = slow or now - lit > LONGEST
                lit = None
        elif action in (ON_WAKE, ON_WEBCAM_KEY) and started:
            lit, last = now if lit is None else lit, now
        elif action == 4 and started:
            left = None if lit is None else round(now - last, 1)
            passed = (
                len(dark) >= keys
                and all(t <= limit for t in dark)
                and not slow
                and (left is None or left <= limit)
                and (lit is None or now - lit <= LONGEST)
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


def screen_records(records: Sequence[dict[str, Any]]) -> list[tuple[int, int, float]]:
    """The (action, live_on, seconds) of each usb_screen record, in order."""
    out = []
    for r in records:
        if r.get("event") == "usb_screen":
            what = r["args"]["what"]
            out.append((what["action"], what["live_on"], r["time_us"] / 1e6))
    return out


def since_start(records: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """The records from the camera's last start (its ``boot`` record) on; all of them when none is there."""
    for i in range(len(records) - 1, -1, -1):
        if records[i].get("event") == "boot":
            return list(records[i:])
    return list(records)


def _dark_after(
    got: Sequence[tuple[int, int, float]], light: int, live: int, backlit: int
) -> float | None:
    """The seconds from the first record of action ``light`` to the next off by the timer with ``live`` (live_on),
    when that is within the time + ``SLACK``; else None."""
    for i, (action, _, at) in enumerate(got):
        if action == light:
            for a, on, t in got[i + 1 :]:
                if a == OFF_TIMER and on == live:
                    return round(t - at, 1) if t - at <= backlit + SLACK else None
            return None
    return None


def session_checks(
    backlit: int,
    phases: dict[str, list[dict[str, Any]]],
    photo: bool,
) -> list[tuple[str, bool, str]]:
    """Judge SCR1-SCR4, SCR6 and SCR7 from the Debug Log records of each phase of the screen test.

    Args:
        backlit: setting 161, the Backlit LCD time (s) the test set.
        phases: the decoded records of each phase: ``plug`` (after a cable-in restart, no session), ``webcam`` (a
            whole webcam session with two presses and the computer's photo, and the time after it), ``tether``
            (tethered shooting that starts with a dark screen, a press, the photographer's photo) and ``idle`` (no
            session: a press, sent in a session that only opens the shell).
        photo: the computer's photo in the webcam session was taken and the picture came back.

    Returns:
        (criterion, passed, what was measured). SCR1: with no session, off by the timer after the plug and after the
        press. SCR2: that press lights the screen. SCR3: tethered shooting lights a dark screen, and the timer switches
        it off. SCR4: a webcam session is dark, each of two presses lights it, and it goes dark again. SCR6: in
        tethered shooting a press lights the dark screen, it goes dark again, and nothing switches it off for a webcam.
        SCR7: as SCR4 with the computer's photo in the session. An action 7 or 10 (the task did not start) fails all.

    Camera:
        None: judges records. The rules are gen/usb-screen/scrn.s; lab gen/usb-screen/lab.mjs.
    """
    got = {name: screen_records(records) for name, records in phases.items()}
    refused = sorted({a for g in got.values() for a, _, _ in g if a in REFUSED})
    shown = {
        name: " ".join(f"{a}/{on}@{t:.1f}" for a, on, t in g) or "none"
        for name, g in got.items()
    }
    plug, tether, idle = got["plug"], got["tether"], got["idle"]
    starts = [
        r["args"]["what"]["parameter"]
        for r in phases["tether"]
        if r.get("event") == "usb_live_start"
    ]
    first_dark = next(
        (i for i, (a, on, _) in enumerate(tether) if (a, on) == (OFF_TIMER, 1)),
        len(tether),
    )
    webcam, webcam_said = dark_after_light(phases["webcam"], backlit, 2)
    checks = [
        (
            "SCR1",
            any((a, on) == (OFF_TIMER, 0) for a, on, _ in plug)
            and _dark_after(idle, ON_KEY, 0, backlit) is not None,
            f"after the plug: {shown['plug']}; after the press: {shown['idle']}",
        ),
        (
            "SCR2",
            any(a == ON_KEY for a, _, _ in idle),
            f"action/live_on@s: {shown['idle']}",
        ),
        (
            "SCR3",
            1 in starts and _dark_after(tether, ON_WAKE, 1, backlit) is not None,
            f"live starts {starts}; {shown['tether']}",
        ),
        ("SCR4", webcam, webcam_said),
        (
            "SCR6",
            _dark_after(tether[first_dark:], ON_KEY, 1, backlit) is not None
            and all(a != OFF_WEBCAM for a, _, _ in tether),
            f"after the first off: {shown['tether']}",
        ),
        ("SCR7", webcam and photo, f"photo taken: {photo}; {webcam_said}"),
    ]
    if refused:
        return [
            (c, False, f"actions {refused}: refused; {said}") for c, _, said in checks
        ]
    return checks


def light_checks(
    backlit: int, samples: Sequence[Light], presses: Sequence[Press]
) -> tuple[str, bool, str]:
    """Judge SCR8, the backlight itself, from readings of its state (``read_light``) beside usb-screen's flag.

    A light is unrecorded when the state reads lit for more than ``SETTLE`` s while usb-screen holds the backlight
    off. The camera lights it by itself when live view starts (#179); usb-screen sends the off again every
    ``RESEND`` s. So in the phases ``webcam start`` and ``photo`` such a light must end within that time, and in every
    other phase there must be none. A light shorter than about 1 s can pass unseen.

    Args:
        backlit: setting 161, the Backlit LCD time (s) the test set.
        samples: the readings, in order.
        presses: each press on a dark screen; both of its times must be within 3 s and the time + ``SLACK``. They
            also show that the state can be read as lit and as dark.

    Returns:
        (``SCR8``, passed, what was measured).

    Camera:
        None: judges readings.
    """
    spans: list[tuple[str, float]] = []
    start: float | None = None
    last, phase = 0.0, ""
    for t, name, held, lit in [*samples, (0.0, "", 0, 0)]:
        if held and lit and name == phase and start is not None:
            last = t
            continue
        if start is not None and last - start >= SETTLE:
            spans.append((phase, round(last - start, 1)))
        start = t if held and lit else None
        last, phase = t, name
    allowed = {"webcam start", "photo"}
    bad = [s for s in spans if s[0] not in allowed or s[1] > RESEND + 0.5]
    dim = [
        name
        for name, on, off in presses
        if on is None or off is None or on > 3.0 or off > backlit + SLACK
    ]
    dark = sum(1 for _, _, held, lit in samples if held and not lit)
    return (
        "SCR8",
        bool(presses) and dark > 0 and not bad and not dim,
        f"{len(samples)} readings, {dark} dark; lights with no record (phase, s): {spans}; "
        f"presses (name, lit after s, dark after s): {list(presses)}",
    )


def update_checks(records: Sequence[dict[str, Any]]) -> list[tuple[str, bool, str]]:
    """Judge SCRUP and SCR5 from the Debug Log after a firmware update over USB, for the last update in it.

    Returns:
        (criterion, passed, what was measured). SCRUP: the update lit the screen for its update screen (usb_fw_screen
        for 0x9123 with result 0). SCR5: usb-screen lit the screen at the update's first operation (action 8), and
        nothing switched it off until the restart. The firmware that ran before the update did both.
    """
    spans: list[list[dict[str, Any]]] = [[]]
    for r in records:
        if r.get("event") == "boot":
            spans.append([])
        spans[-1].append(r)
    wrote = [s for s in spans if any(r.get("event") == "usb_fw_screen" for r in s)]
    span = wrote[-1] if wrote else []
    first = next((i for i, r in enumerate(span) if r.get("event") == "usb_fw_op"), 0)
    during = span[first:]
    ends = [r["args"]["what"] for r in during if r.get("event") == "usb_fw_screen"]
    done = [a for a, _, _ in screen_records(during)]
    lit = any(
        int(str(w["op"]), 0) == FIRMUP_WRITE and int(str(w["result"]), 0) == 0
        for w in ends
    )
    return [
        ("SCRUP", lit, f"usb_fw_screen {ends or 'none'}"),
        (
            "SCR5",
            ON_UPDATE in done and not {OFF_TIMER, OFF_WEBCAM, *REFUSED} & set(done),
            f"usb_screen actions {done or 'none'}",
        ),
    ]
