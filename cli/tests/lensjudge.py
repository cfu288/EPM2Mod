"""What the Debug Log of each step of the camera run with two lenses must say (lensswaps.py;
experiments/2026-12-26-lens-myset/NOTES.md, 9.4), and what the store of the links holds.

Each judge takes the records of one step in the order the camera wrote them, and gives a dict: what must be true, and
whether it is. A step passes when all of it is true. ``dial`` is the mode dial's state of the expected Myset (53 to 56).
"""

from __future__ import annotations

import struct
from collections.abc import Callable
from typing import Any

Record = dict[str, Any]
Verdict = dict[str, bool]
#: What the lens rule did (myset_lens, at.what).
NEW, SAME, NO_LINK = "nothing new", "same lens as at power-off", "no link"
ASKED = "Myset asked for"
#: The GUI state of the sleeping camera, as its real logs have it.
ASLEEP = 0x2002
#: The mode dial's state of Myset1, and what the rule calls that Myset (at.held).
MYSET1, HELD1 = 53, 16
EVENTS = ("boot", "gui_state", "lens_report", "myset_lens", "myset_link", "myset_mode")
#: The store (gen/myset/lens.s): four links of 8 bytes, the last lens, the Myset a lens switched on, the signature.
STORE, STORED, SIGNATURE = 0x60404400, 44, b"MLN1"


# ---- one record


def gui(r: Record) -> int:
    """The new GUI state, or -1."""
    return int(str(r["args"]["state"]), 0) if r["event"] == "gui_state" else -1


def decision(r: Record) -> tuple[int, str, int] | None:
    """What the lens rule did: (the lens, what, the Myset that a lens switched on)."""
    if r["event"] != "myset_lens":
        return None
    at = r["args"]["at"]
    return int(str(r["args"]["lens"]), 0), str(at["what"]), int(at["held"])


def asks(r: Record) -> bool:
    """The rule asked for a Myset."""
    return (decision(r) or (0, "", 0))[1] == ASKED


def dialed(r: Record) -> int:
    """The mode dial's state after a finished mode change, or 0."""
    return int(r["args"]["mode"]["dial"]) if r["event"] == "myset_mode" else 0


def reported(r: Record) -> int | None:
    """The lens that the driver reported: its model, 0 when none is attached."""
    if r["event"] != "lens_report":
        return None
    return int(str(r["args"]["lens"]), 0) if r["args"]["state"]["attached"] else 0


def first(
    log: list[Record], test: Callable[[Record], Any], after: int | None = -1
) -> int | None:
    """The place of the first record after ``after`` that passes; None when none does, or when ``after`` is None."""
    if after is None:
        return None
    return next((i for i, r in enumerate(log) if i > after and test(r)), None)


def ordered(records: list[Record]) -> list[Record]:
    """The records that a judge reads: those of the main processor, whose order is certain."""
    return [r for r in records if r.get("cpu", 0) == 0 and r.get("event") in EVENTS]


# ---- what several steps need


def brings(
    log: list[Record], lens: int, dial: int, after: int | None = -1
) -> Verdict:
    """After ``after`` the rule asked for this lens's Myset, and the next mode change went there."""
    want = (lens, ASKED, dial - MYSET1 + HELD1)
    asked = first(log, lambda r: decision(r) == want, after)
    done = first(log, dialed, asked)
    return {
        "its Myset was asked for": asked is not None,
        "then the mode changed to it": done is not None and dialed(log[done]) == dial,
        "no other Myset was asked for": all(decision(r) == want for r in log if asks(r)),
    }


def changed(
    log: list[Record], lens: int, after: int | None = -1
) -> tuple[int | None, Verdict]:
    """After ``after`` the camera reported that the lens was gone, and then this lens: where, and the verdict."""
    off = first(log, lambda r: reported(r) == 0, after)
    on = first(log, lambda r: reported(r) == lens, off)
    return on, {
        "the lens was reported gone": off is not None,
        "then this lens was reported": on is not None,
    }


def quiet(log: list[Record]) -> Verdict:
    """Nothing switched on."""
    return {
        "no Myset was asked for": not any(map(asks, log)),
        "the mode did not change": not any(map(dialed, log)),
    }


# ---- the steps


def link(records: list[Record], lens: int, dial: int) -> Verdict:
    """Steps 1 and 5: Link Lens."""
    log = ordered(records)
    made = [
        (
            int(str(r["args"]["lens"]), 0),
            r["args"]["to"]["what"],
            r["args"]["to"]["myset"],
        )
        for r in log
        if r["event"] == "myset_link"
    ]
    at = first(log, lambda r: r["event"] == "myset_link")
    return {
        "one link was made, of this lens to this Myset": made
        == [(lens, "linked", dial - MYSET1)],
        **brings(log, lens, dial, at),
    }


def reattached(records: list[Record], lens: int, dial: int) -> Verdict:
    """Step 3: the same lens off and on."""
    log = ordered(records)
    on, seen = changed(log, lens)
    return seen | brings(log, lens, dial, on)


def unlinked(records: list[Record], lens: int) -> Verdict:
    """Step 4: a lens with no link."""
    log = ordered(records)
    on, seen = changed(log, lens)
    ruled = first(log, lambda r: (decision(r) or ())[:2] == (lens, NO_LINK), on)
    return seen | {"then the rule found no link": ruled is not None} | quiet(log)


def same_start(records: list[Record], lens: int) -> Verdict:
    """A start with the lens from power-off. A Myset that was on may load again, as without the feature."""
    log = ordered(records)
    seen = first(log, lambda r: (decision(r) or (0,))[0])
    return {
        "the camera started": first(log, _boot) is not None,
        "the rule knew the lens from power-off": seen is not None
        and (decision(log[seen]) or ())[:2] == (lens, SAME),
        "no Myset was asked for": not any(map(asks, log)),
    }


def start_and_sleep(
    records: list[Record], one: tuple[int, int], two: tuple[int, int]
) -> Verdict:
    """One start, each time with (the lens, the mode dial's state of its Myset): the first lens was attached while the
    camera was off, and the second while it slept."""
    log = ordered(records)
    boot = first(log, _boot)
    came = first(log, lambda r: two[0] in _lenses(r), boot)
    sleeps = [i for i, r in enumerate(log) if gui(r) == ASLEEP]
    slept = max((i for i in sleeps if came is None or i < came), default=None)
    before, after = log[:slept], [] if slept is None else log[slept:]
    seen = first(log, lambda r: (decision(r) or (0,))[0], boot)
    menu = first(log, lambda r: gui(r) >> 8 == 0x57, boot)
    woke = first(after, lambda r: gui(r) >> 12 == 5)
    off = first(after, lambda r: gui(r) >> 12 == 2, woke)
    awake = after[:off]
    return {
        "the camera started": boot is not None,
        "the first lens that the rule saw was the first one": seen is not None
        and (decision(log[seen]) or ())[:2] == (one[0], ASKED),
        "no menu was open before that": seen is not None
        and not (menu is not None and menu < seen),
        **{f"the first lens: {k}": v for k, v in brings(before, *one, boot).items()},
        "it slept and woke": woke is not None,
        **{f"the second lens: {k}": v for k, v in brings(awake, *two).items()},
    }


def _boot(r: Record) -> bool:
    return bool(r["event"] == "boot")


def _lenses(r: Record) -> tuple[int, ...]:
    """The lens that a record names."""
    ruled = decision(r)
    return (ruled[0] if ruled else 0, reported(r) or 0)


# ---- the store


def links(store: bytes) -> list[int]:
    """The lens linked to each Myset, 0 for none. Without the signature there is no link."""
    if store[40:] != SIGNATURE:
        return [0] * 4
    return [struct.unpack_from("<I", store, 8 * n)[0] for n in range(4)]


def left(before: bytes, after: bytes) -> tuple[list[str], list[str]]:
    """What of the run is still in the store: (what still has an effect, what has none), each with the way to remove it."""
    page = "Shooting Menu 1, Reset/Myset"
    works = [
        f"Myset{n} is linked to the lens 0x{lens:08x}: {page}, Myset{n}, Reset (this also takes the Myset's settings)"
        for n, lens in enumerate(links(after), 1)
        if lens
    ]
    last, held = struct.unpack_from("<II", after, 32)
    signed = after[40:] == SIGNATURE
    if signed and held:
        works.append(
            f"Myset{held - HELD1 + 1} counts as switched on by a lens: choose P on the mode screen"
        )
    idle = []
    if signed and after != before and not works:
        idle.append(
            f"the last lens 0x{last:08x} is kept, which does nothing without a link: {page}, Reset, Full removes it "
            "(this also resets the camera's settings)"
        )
    return works, idle


def empty(store: bytes) -> bool:
    """The store has no link and holds no Myset: no signature and one byte value all over, or signed with neither."""
    if store[40:] != SIGNATURE:
        return len(set(store)) == 1
    return not any(links(store)) and not any(store[36:40])
