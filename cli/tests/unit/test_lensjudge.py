"""The judges of the camera run with two lenses (tests/lensjudge.py): each passes a good log, and each thing that a judge
asks for is missing from at least one broken log."""

from __future__ import annotations

import struct
from collections.abc import Callable
from typing import Any

import lensjudge as judge
import pytest
from lensjudge import ASKED, NEW, NO_LINK, SAME, Record, Verdict

ONE, TWO, THREE = 0x10020000, 0x10070000, 0x10140000  # the first, the second and another lens
D1, D2, P = 53, 54, 1  # the mode dial's state of Myset1, Myset2 and P


def ruled(lens: int, what: str, held: int = 0) -> Record:
    at = {"what": what, "mode": 9, "held": held, "reason": 3}
    return {"event": "myset_lens", "args": {"lens": hex(lens), "at": at}}


def asked(lens: int, dial: int) -> Record:
    return ruled(lens, ASKED, dial - 37)


def mode(dial: int) -> Record:
    return {"event": "myset_mode", "args": {"mode": {"dial": dial, "last": 0}}}


def report(lens: int) -> Record:
    state = {"id4": 0, "id5": 0, "attached": int(bool(lens))}
    return {"event": "lens_report", "args": {"lens": hex(lens), "state": state}}


def linked(lens: int, myset: int, what: str = "linked") -> Record:
    return {"event": "myset_link", "args": {"lens": hex(lens), "to": {"what": what, "myset": myset}}}


def gui(*states: int) -> list[Record]:
    return [{"event": "gui_state", "time_us": 7, "args": {"state": f"0x{s:08x}"}} for s in states]


BOOT: Record = {"event": "boot", "args": {}}
GONE = report(0)
#: A sleep and a wake, and a power-off, as the camera's own logs have them (NOTES.md, 2.4).
SLEEP, WAKE = gui(0x0002, 0x2000, 0x2002), gui(0x0002, 0x1000, 0x1002, 0x1003, 0x0002, 0x5000, 0x5100)
OFF = gui(0x0002, 0x2000, 0x2001)
ON1, ON2 = [asked(ONE, D1), mode(D1)], [asked(TWO, D2), mode(D2)]
UP = [BOOT, *gui(0x1000, 0x5000, 0x5100)]

Judge = Callable[[list[Record]], Verdict]
#: Step: its judge, a good log, and broken ones.
STEPS: dict[str, tuple[Judge, list[Record], list[list[Record]]]] = {
    "1, 5 link": (
        lambda log: judge.link(log, ONE, D1),
        [*gui(0x5701), linked(ONE, 0), *gui(0x5100), *ON1],
        [
            ON1,  # it switches on, and no link was made
            [linked(TWO, 0), *ON1],
            [linked(ONE, 1), *ON1],
            [linked(ONE, 0, "refused"), *ON1],
            [*ON1, linked(ONE, 0)],
            [linked(ONE, 0), mode(D1), asked(ONE, D1)],
            [linked(ONE, 0), asked(ONE, D1), mode(9)],
            [linked(ONE, 0), asked(TWO, D2), *ON1],
        ],
    ),
    "3 the same lens": (
        lambda log: judge.reattached(log, ONE, D1),
        [GONE, ruled(0, "no lens now"), report(ONE), *ON1],
        [
            [report(ONE), *ON1],  # no removal
            [report(ONE), GONE, *ON1],
            [GONE, report(TWO), *ON1],
            [GONE, *ON1, report(ONE)],  # it switched on before the lens was there
            [GONE, report(ONE), asked(TWO, D1), mode(D1)],
            [GONE, report(ONE), asked(ONE, D1), mode(P), mode(D1)],
        ],
    ),
    "4 no link": (
        lambda log: judge.unlinked(log, TWO),
        [GONE, report(TWO), ruled(TWO, NO_LINK, 16)],
        [
            [report(TWO), ruled(TWO, NO_LINK)],
            [GONE, report(ONE), ruled(TWO, NO_LINK)],
            [GONE, report(TWO)],
            [GONE, report(TWO), ruled(TWO, NO_LINK), asked(ONE, D1)],
            [GONE, report(TWO), ruled(TWO, NO_LINK), mode(D1)],  # Myset1 loaded again
        ],
    ),
    "the lens from power-off at a start": (
        lambda log: judge.same_start(log, ONE),
        [BOOT, ruled(0, "no lens since the start"), report(ONE), ruled(ONE, SAME), mode(D1), ruled(ONE, NEW)],
        [
            [ruled(ONE, SAME)],  # no start
            [BOOT, ruled(0, "no lens since the start")],  # the lens never came
            [BOOT, ruled(TWO, SAME)],
            [BOOT, ruled(ONE, NO_LINK)],
            [BOOT, ruled(ONE, SAME), *ON1],
        ],
    ),
    "a start and a sleep": (
        lambda log: judge.start_and_sleep(log, (ONE, D1), (TWO, D2)),
        [*UP, *ON1, *SLEEP, *WAKE, ruled(ONE, SAME), *SLEEP, *WAKE, report(TWO), *ON2, *OFF],
        [
            [*ON1, *SLEEP, *WAKE, *ON2, *OFF],  # no start
            [*UP, *SLEEP, *WAKE, *ON2, *OFF],  # the first lens did nothing
            [*UP, ruled(ONE, SAME), *ON1, *SLEEP, *WAKE, *ON2, *OFF],
            [*UP, *gui(0x5700), *ON1, *SLEEP, *WAKE, *ON2, *OFF],
            [*UP, asked(ONE, D1), *SLEEP, *WAKE, *ON2, *OFF],
            [*UP, *ON1, asked(TWO, D2), *SLEEP, *WAKE, *ON2, *OFF],  # the second lens came before the sleep
            [*UP, *ON1, *ON2, *OFF],  # no sleep
            [*UP, *ON1, *SLEEP, *gui(0x2001)],  # it never woke
            [*UP, *ON1, *SLEEP, *WAKE, report(TWO), *OFF],
            [*UP, *ON1, *SLEEP, *WAKE, asked(TWO, D2), *OFF, mode(D2)],  # after the power-off
            [*UP, *ON1, *SLEEP, *WAKE, asked(TWO, D2), mode(9), *OFF],
            [*UP, *ON1, *SLEEP, *WAKE, *ON1, *ON2, *OFF],
        ],
    ),
}


@pytest.mark.parametrize("step", STEPS)
def test_a_judge(step: str) -> None:
    """The good log passes, no broken one does, and no part of the verdict is always true."""
    says, good, broken = STEPS[step]
    assert [k for k, ok in says(good).items() if not ok] == []
    failed: set[str] = set()
    for n, log in enumerate(broken):
        wrong = {k for k, ok in says(log).items() if not ok}
        assert wrong, f"broken log {n} passes"
        failed |= wrong
    assert set(says(good)) - failed == set()


def test_the_other_processor_does_not_count() -> None:
    """The order of the two processors' records is not certain, so a judge reads one of them."""
    assert judge.ordered([{**ON1[0], "cpu": 1}, {**ON1[1], "cpu": 0}]) == [{**ON1[1], "cpu": 0}]


def store(links: tuple[int, ...] = (), last: int = 0, held: int = 0, sign: bytes = b"MLN1") -> bytes:
    links += (0,) * (4 - len(links))
    return b"".join(struct.pack("<II", x, 0) for x in links) + struct.pack("<II", last, held) + sign


EMPTY = bytes(44)


@pytest.mark.parametrize(
    ("after", "works", "idle"),
    [
        (EMPTY, 0, 0),
        (store(last=ONE), 0, 1),
        (store((0, TWO), ONE), 1, 0),
        (store((ONE, TWO), ONE, 17), 3, 0),
        (store((ONE,), sign=b"\xff" * 4), 0, 0),  # no signature, no link
    ],
)
def test_what_is_left(after: bytes, works: int, idle: int) -> None:
    """Each thing that the run left is named with its menu path."""
    found: tuple[Any, ...] = judge.left(EMPTY, after)
    assert [len(x) for x in found] == [works, idle], found
    assert all("Myset" in line and ("Reset" in line or "mode screen" in line) for x in found for line in x)


def test_an_empty_store() -> None:
    assert all(map(judge.empty, (EMPTY, b"\xff" * 44, store(), store(last=ONE))))
    assert not any(map(judge.empty, (store((ONE,)), store(held=16), store((ONE,), sign=b"abcd"))))
