"""What the emulator cases of the features share (tests/features): the keys and menu rows that the guides name, set-ups, and
the settings that follow others."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path

from fanout import Profile
from featurelab import Lab, eventually

from epm2mod.cammenu import DIALS

ROOT = Path(__file__).resolve().parents[2]

PASM = ("P", "A", "S", "M")
PASM_DIALS = {DIALS[m] for m in PASM}
#: The GUI state (its high byte) while interval shooting waits for the shutter button: no Fn function runs there.
INTERVAL_WAIT = 0x5B
FN, MOVIE_BUTTON = "CUSTOM2", "CUSTOM1"
#: The settings of the functions of Fn and the movie button, and the values for Myset1 (Myset2 is the next) and Preset MF.
FN_FUNCTION, MOVIE_FUNCTION = 47, 48
MYSET1, PRESET_MF = 2263, 621
#: The rows of Button Function: Fn and the movie button.
FN_ROW, MOVIE_ROW = "@A01E@Function", "@A025@Function"
#: Settings no check holds to their value: 1034 follows the screens (docs/reference/camera-shell.md), and Olympus's
#: interval code clears 488 when a sequence ends (experiments/2026-11-13-intervalometer/NOTES.md section 3).
FOLLOWS = frozenset({488, 1034})
#: Settings that the firmware derives from the AF mode and its rules: the focus mode in use, the AF mode before MF, and
#: 564 and 692, which change with them.
FOLLOW_AF = frozenset({25, 564, 667, 676, 692})
#: Setting 291 and the focus mode in use (25) in S-AF and in MF.
S_AF, MF = 0, 1
#: Rows of the Custom Menu, and the way to the Info Settings.
EXPOSURE, UTILITY = "Exp/@A019@/ISO", "@A008@ Utility"
INFO_SETTINGS = ("Custom Menu", "Disp/@A006@/PC", "@A024@/Info Settings")
TIME_LAPSE = ("Shooting Menu 2", "Time Lapse Settings")

Setup = Callable[[Lab, Profile], None]


def in_pasm(p: Profile) -> bool:
    """The start settings in P, A, S or M: ``when`` of a case that these modes are needed for."""
    return p.dial in PASM


def with_card(p: Profile) -> bool:
    """The start settings with a card."""
    return p.card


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


def show_custom_menu(lab: Lab, _: Profile | None = None) -> None:
    """A set-up: the Custom Menu shown (Menu Display)."""
    lab.live_view()
    if (
        lab.ask("get", id=283) != 1
    ):  # a camera takes this write only from its own menu (data/cam/allow.json)
        lab.ask("put", values={283: 1})


def ready(lab: Lab, p: Profile) -> None:
    """A set-up: P, A, S or M, the Custom Menu shown, and interval shooting off, because no Fn function runs while it
    waits."""
    show_custom_menu(lab)
    if p.dial not in PASM:
        lab.mode("P")
    if lab.ask("gui") >> 8 == INTERVAL_WAIT:
        lab.menu(*TIME_LAPSE, choose="Off")


def log_on(lab: Lab) -> None:
    """A set-up: Custom Menu > Debug Log On, which ``Lab.expect_event`` needs. The firmware reads the setting while the menu
    is open."""
    lab.ask("put", values={447: 1})
    lab.open_menu("Shooting Menu 1")
    lab.live_view()


def focus_mode(lab: Lab, mode: int) -> None:
    """A set-up: this AF Mode in use, in P. It takes effect at a change of the shooting mode."""
    for dial in ("A", "P"):
        lab.ask("put", values={291: mode, 672: 0, 677: 0})
        lab.mode(dial)
    in_use = lab.ask("tag", tag=0xC021)
    assert in_use == mode, f"focus mode {in_use} is in use, not {mode}"


def alive(lab: Lab) -> None:
    """The camera still answers its keys: the full menu opens and closes."""
    lab.open_menu("Shooting Menu 1")
    lab.live_view()


@eventually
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
