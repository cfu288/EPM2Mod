"""What each shipped feature must do, whatever the camera's settings were: one function per check.

A check gets a camera that has just started from a profile (fanout.Profile) and is in live view. It does what the
feature's guide says (docs/guide), finds menu rows by their text, and asserts what the photographer gets. It decides
from the camera what to expect: a guide's limit (a gray row, a button that does nothing in movie mode) is checked too.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path

from fanout import Profile
from featurelab import DIALS, GRAY, Lab

ROOT = Path(__file__).resolve().parents[2]

PASM = ("P", "A", "S", "M")
PASM_DIALS = {DIALS[m] for m in PASM}
#: The GUI state (its high byte) while interval shooting waits for the shutter button: no Fn function runs there.
INTERVAL_WAIT = 0x5B
FN, MOVIE_BUTTON = "CUSTOM2", "CUSTOM1"
#: The rows of Button Function: Fn and the movie button.
FN_ROW, MOVIE_ROW = "@A01E@Function", "@A025@Function"
#: Settings no check holds to their value: 1034 follows the screens (docs/reference/camera-api.md), and Olympus's
#: interval code clears 488 when a sequence ends (experiments/2026-11-13-intervalometer/NOTES.md section 3).
FOLLOWS = frozenset({488, 1034})
#: Settings that the firmware derives from the AF mode and its rules: the focus mode in use, the AF mode before MF, and
#: 564 and 692, which change with them.
FOLLOW_AF = frozenset({25, 564, 667, 676, 692})
#: Setting 291 and the focus mode in use (25) in MF.
MF = 1
#: What the checks save in Myset1 and Myset2: exposure compensation, WB, AF target, highlight.
SAVED: dict[int, dict[int, int]] = {
    1: {2: 170, 9: 1, 85: 31, 384: 2},
    2: {2: -170, 9: 2, 85: 12, 384: -2},
}


def spec(name: str) -> dict[str, int]:
    """The addresses a patch spec gives by name."""
    data = json.loads((ROOT / "data" / "specs" / f"{name}.json").read_text())
    return {k: int(v, 16) for k, v in data["_symbols"].items()}


def changed(before: Mapping[int, list[int]], after: Mapping[int, list[int]]) -> str:
    """The settings whose current or stored value differs, as text; '' when none does."""
    return ", ".join(
        f"setting {i} {before[i][:2]} -> {after[i][:2]}"
        for i in before
        if i not in FOLLOWS and before[i][:2] != after[i][:2]
    )


def show_custom_menu(lab: Lab) -> None:
    """Switch the Custom Menu on in Menu Display when it is hidden, as the guides say."""
    if not lab.ask("get", id=283):
        lab.menu(
            "Setup Menu",
            "@A00E@/@A000@ Menu Display",
            "@A00E@ Menu Display",
            choose="On",
        )


def alive(lab: Lab) -> None:
    """The camera still answers its keys: the full menu opens and closes."""
    lab.open_menu("Shooting Menu 1")
    lab.live_view()


def save_myset(lab: Lab, n: int) -> None:
    """Save Myset n by the menu with its own values, then give the camera its values back."""
    kept = {i: lab.ask("get", id=i) for i in SAVED[n]}
    lab.ask("put", values=SAVED[n])
    lab.menu("Shooting Menu 1", "Reset/Myset", f"Myset{n}", choose="Set")
    assert lab.ask("get", id=999 + n) == 1, f"Reset/Myset did not save Myset{n}"
    lab.ask("put", values=kept)


def holds(lab: Lab, n: int) -> None:
    """Myset n is on, with the settings saved in it."""
    assert lab.dial() == 52 + n, f"Myset{n} is not on: mode dial {lab.dial()}"
    got = {i: lab.ask("get", id=i) for i in SAVED[n]}
    assert got == SAVED[n], f"Myset{n} is on with {got}, saved {SAVED[n]}"


def left(lab: Lab, dial: int, before: Mapping[int, list[int]]) -> None:
    """The camera has the shooting mode and every setting from before. A mode change ends interval shooting, as
    Olympus's own change to iAUTO does, and with it what the firmware held back meanwhile (C-AF, ART BKT, drive).
    """
    assert lab.dial() == dial, f"the mode dial is {lab.dial()}, before {dial}"
    after = lab.table()
    if (
        before[482][0] and not after[482][0]
    ):  # the values in use follow other rules now: compare the stored ones
        before = {i: r[1:2] for i, r in before.items() if i not in FOLLOW_AF | {482}}
        after = {i: r[1:2] for i, r in after.items()}
    differ = changed(before, after)
    assert not differ, f"not back as before: {differ}"


def myset_button(lab: Lab, p: Profile, key: str, row: str) -> None:
    """One press of the button switches to Myset1 with its settings, the next brings every setting back."""
    if p.dial not in PASM:
        lab.mode("P")
    show_custom_menu(lab)
    save_myset(lab, 1)
    lab.menu("Custom Menu", "Button/Dial", "Button Function", row, choose="Myset1")
    if p.dial not in PASM:
        if p.dial == "iAUTO" and lab.ask("get", id=442):
            return  # with a Myset saved, iAUTO is not on the mode screen (docs/guide/mysets.md, Limits)
        lab.mode(p.dial)
        lab.key(key, 1500)
        assert (
            lab.dial() == DIALS[p.dial]
        ), "the button changed a mode that is not P, A, S or M"
        lab.mode("P")
    if lab.ask("gui") >> 8 == INTERVAL_WAIT:
        lab.key(key, 1500)
        assert (
            lab.dial() in PASM_DIALS
        ), "the button works while interval shooting waits"
        lab.menu("Shooting Menu 2", "Time Lapse Settings", choose="Off")
    dial, before = lab.dial(), lab.table()
    lab.key(key, 1500)
    holds(lab, 1)
    lab.key(key, 1500)
    left(lab, dial, before)
    alive(lab)


def myset_fn(lab: Lab, p: Profile) -> None:
    """Fn set to Myset1 switches to it and back."""
    myset_button(lab, p, FN, FN_ROW)


def myset_movie_button(lab: Lab, p: Profile) -> None:
    """The movie button set to Myset1 switches to it and back."""
    myset_button(lab, p, MOVIE_BUTTON, MOVIE_ROW)


def two_mysets(lab: Lab, p: Profile) -> None:
    """Save Myset1 and Myset2, switch Mysets for iAUTO on and go to the Mysets' place on the mode screen."""
    if p.dial not in PASM:
        lab.mode("P")
    show_custom_menu(lab)
    save_myset(lab, 1)
    save_myset(lab, 2)
    lab.menu("Custom Menu", "Button/Dial", "Mysets for iAUTO", choose="On")


def myset_mode_screen(lab: Lab, p: Profile) -> None:
    """The mode screen loads each saved Myset, and MENU, OK brings every setting back."""
    two_mysets(lab, p)
    dial, before = lab.dial(), lab.table()
    for n in (1, 2):
        lab.place("iAUTO")
        for _ in range(4):
            if lab.ask("peek", at=0x7F00E0DC, n=1)[0] == 15 + n:
                break
            lab.key("DOWN")
        lab.key("OK", 1500)
        holds(lab, n)
        lab.live_view()
        lab.key("MENU", 600)
        lab.key("OK", 1500)
        left(lab, dial, before)
    alive(lab)


def myset_touch(lab: Lab, p: Profile) -> None:
    """A touch on a Myset's row of the mode screen loads that Myset."""
    two_mysets(lab, p)
    saved = [n for n in range(1, 5) if lab.ask("get", id=999 + n) == 1]
    height = 394 // len(saved)
    for n in (2, 1):
        y = 480 - height * len(saved) + height * saved.index(n) + height // 2
        lab.place("iAUTO")
        lab.ask("touch", code=42, x=180, y=y)
        lab.key("OK", 1500)
        holds(lab, n)
        lab.live_view()


#: setting 451 -> the distance Preset MF sends the lens to, in mm.
DISTANCES = {0: 2000, 6: 1000}


def snap_focus(lab: Lab, p: Profile) -> None:
    """Fn set to Preset MF switches to MF at the preset distance; the next press brings every setting back."""
    if p.dial not in PASM:
        lab.mode("P")
    show_custom_menu(lab)
    lab.menu(
        "Custom Menu", "Button/Dial", "Button Function", FN_ROW, choose="Preset MF"
    )
    at = spec("snap-focus")
    lab.ask("lens", ask=at["LG"], reply=at["CB"], focal=17)
    if lab.ask("gui") >> 8 == INTERVAL_WAIT:
        waiting = lab.table()
        lab.key(FN, 1500)
        lab.key(FN, 1500)
        if waiting[291][1] != MF:
            left(lab, lab.dial(), waiting)
        lab.menu("Shooting Menu 2", "Time Lapse Settings", choose="Off")
    if p.dial not in PASM and not (p.dial == "iAUTO" and lab.ask("get", id=442)):
        lab.mode(p.dial)
    dial, before = lab.dial(), lab.table()
    lab.key(FN, 1500)
    if dial in (DIALS["SCN"], DIALS["movie"]):
        left(lab, dial, before)
        alive(lab)
        return
    state = lab.ask("peek", at=0xBE4FD0A8, n=16)
    target, reached = (int.from_bytes(state[i : i + 4], "little") for i in (8, 12))
    assert lab.ask("tag", tag=0xC021) == MF, "Fn did not switch to MF"
    # 1: the check of the distance waits for the next refreshes of live view, which the lab does not have in S and M
    assert state[0] in (1, 2), f"Preset MF shows an error: state {state[0]}"
    assert (
        target == reached == DISTANCES[before[451][0]]
    ), f"sent to {target} mm, reached {reached} mm"
    lab.key(FN, 1500)
    if (
        before[291][0] == MF
    ):  # from MF the second press goes to S-AF, as Olympus's MF function does
        assert lab.ask("tag", tag=0xC021) != MF, "the second press stays in MF"
        before = {i: r for i, r in before.items() if i not in FOLLOW_AF | {291}}
    left(lab, dial, before)
    alive(lab)


def interval(lab: Lab, p: Profile) -> None:
    """Time Lapse Settings On waits for the shutter button; Off brings every setting back. Where the guide says that it
    is unavailable, its row is gray or absent.
    """
    before = lab.table()
    lab.open_menu("Shooting Menu 2")
    ready = any(
        lab.texts[i] == "Time Lapse Settings" and s != GRAY for i, s, _ in lab.rows()
    )
    lab.live_view()
    off = p.dial not in PASM or not p.clock
    assert ready != off, f"Time Lapse Settings can{'' if ready else ' not'} be set"
    if off:
        return
    lab.menu("Shooting Menu 2", "Time Lapse Settings", choose="On")
    assert lab.ask("get", id=482) == 1
    assert (
        lab.ask("gui") == 0x5B00
    ), f"no wait for the shutter button: GUI state 0x{lab.ask('gui'):04X}"
    lab.menu("Shooting Menu 2", "Time Lapse Settings", choose="Off")
    assert (
        lab.ask("gui") >> 8 == 0x51
    ), f"interval shooting did not end: GUI state 0x{lab.ask('gui'):04X}"
    left(lab, DIALS[p.dial], before)


#: The end of the live-view parameters' refresh, where the peaking latch runs, and where that routine returns to.
LATCH, LATCH_END = 0x7E6ECF91, 0x7E6C33F5
OFF = 1


def peaking(lab: Lab, p: Profile) -> None:
    """In MF the live view asks for the lines in the chosen color, before and after a menu; otherwise not."""
    if p.dial == "movie":
        return  # the latch reads the movie layer's state, which the lab does not have: camera only
    for _ in range(2):
        focus, color = lab.ask("tag", tag=0xC021), lab.ask("get", id=458)
        lab.ask("piece", at=LATCH, to=LATCH_END, stack={32: LATCH_END})
        on, _r, _l2, drawn = lab.ask("peek", at=0x602BE8C4, n=4)
        assert (
            focus == lab.ask("get", id=291) or p.dial not in PASM
        ), f"focus mode in use {focus}"
        assert on == (
            focus == 1 and color != OFF
        ), f"lines {on} at focus mode {focus}, Peaking {color}"
        assert not on or drawn == color, f"lines in color {drawn}, Peaking {color}"
        alive(lab)


def lost_clock(lab: Lab, p: Profile) -> None:
    """Time Lapse Settings was On when the clock was lost: the camera starts in its shooting mode, and works."""
    lab.live_view()
    in_use = lab.ask("get", id=24)
    assert in_use == lab.ask(
        "get", id=43
    ), f"the dial is P, the shooting mode in use {in_use}"
    lab.mode("A")
    alive(lab)


CHECKS: dict[str, Callable[[Lab, Profile], None]] = {
    f.__name__: f
    for f in (
        myset_fn,
        myset_movie_button,
        myset_mode_screen,
        myset_touch,
        snap_focus,
        interval,
        peaking,
        lost_clock,
    )
}
