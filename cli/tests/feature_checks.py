"""What each shipped feature must do, whatever the camera's settings were: one function per check.

A check gets a camera that has just started from a profile (fanout.Profile) and is in live view. It does what the
feature's guide says (docs/guide), finds menu rows by their text, and asserts what the photographer gets. It decides
from the camera what to expect: a guide's limit (a gray row, a button that does nothing in movie mode) is checked too.
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path

from fanout import Profile
from featurelab import DIALS, GRAY, Lab, NoRow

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
#: Rows of the Custom Menu, and the way to the Info Settings.
EXPOSURE, UTILITY = "Exp/@A019@/ISO", "@A008@ Utility"
INFO_SETTINGS = ("Custom Menu", "Disp/@A006@/PC", "@A024@/Info Settings")
#: The value of setting 28 on the Level Gauge screen.
GAUGE = 11
#: Metering (1: spot) and the kind of spot metering (0 Spot, 1 Hilight, 2 Shadow).
METERING, SPOT_KIND = 1, 607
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


def level_gauge(lab: Lab, p: Profile) -> None:
    """With its row On, INFO reaches the Level Gauge screen in live view; with it Off, INFO never does."""
    show_custom_menu(lab)
    for value in ("On", "Off"):
        lab.menu(*INFO_SETTINGS, "LV-Info", "Level Gauge", choose=value)
        shown = set()
        for _ in range(8):
            lab.key("INFO")
            shown.add(lab.ask("get", id=28))
        assert (GAUGE in shown) == (
            value == "On"
        ), f"{value}: INFO showed the screens {sorted(shown)}"
    alive(lab)


def exposure(lab: Lab, dial: int, light: int) -> tuple[int, int]:
    """The shutter speed and ISO (1/256 EV) that Olympus's still exposure routine 0x7E693D00 picks in P or A with ISO
    Auto, f/4 or wider, at a light value, with the camera's own settings. Its arguments are those of
    experiments/2026-11-17-auto-iso-min-shutter/scripts/expcal.py; the lab answers for the lens and the flash.
    """

    def halves(at: int, *values: int) -> None:
        lab.ask(
            "poke", at=at, bytes=[b for v in values for b in (v & 255, v >> 8 & 255)]
        )

    base = 0x00019000
    arg, mode, wanted, bv, p16, still, p24, lens, aperture = (
        base + 0x100 * i for i in range(9)
    )
    lab.ask("poke", at=base, bytes=[0] * 0x900)
    words = (mode, wanted, bv, 0, p16, still, p24)
    halves(arg, *(h for w in words for h in (w & 0xFFFF, w >> 16)))
    lab.ask("poke", at=mode + 3, bytes=[dial])
    sync = lab.ask("tag", tag=0x94BA)
    halves(mode + 16, sync, 0, 0x0900, 0x0600, 0x0600)
    halves(wanted, 0x0600, 0, 0x0400, 0, 0, 85, 0, 0)
    halves(bv, *[light] * 6)
    halves(aperture, 0, 0x02B0, 0x0900)
    # `call 0x7E693D00,[d2,d3,a2,a3],68`, as its callers write it, and a stop after it
    call = base + 0xF00
    distance = (0x7E693D00 - call).to_bytes(4, "little")
    lab.ask("poke", at=call, bytes=[0xDD, *distance, 0xF0, 68, 0xCA, 0])
    lab.ask(
        "piece",
        at=call,
        to=call + 7,
        regs={4: arg},
        stubs={
            0x7E51FD09: [0, lens],
            0x7E53840B: [34, 0],
            0x7E51F366: [0, aperture],
            0x7E5224D5: [0, 0],
            0x7E5E2976: [sync, 0],
            0x7E426D4B: [0, 0],
            0x7E550957: [0, 0],
        },
    )
    got = lab.ask("peek", at=still, n=6)
    return got[2] | got[3] << 8, got[4] | got[5] << 8


#: A light (1/256 EV) where Olympus's Auto goes below 1/250 and ISO Auto still has room to rise.
LIGHT = 0x300


def lowest_shutter(lab: Lab, p: Profile) -> None:
    """In P and A with ISO Auto the shutter speed stays at the row's value while the ISO rises."""
    show_custom_menu(lab)
    lab.menu("Custom Menu", EXPOSURE, "Lowest S/S Setting")
    lab.key("RIGHT")
    lab.key("UP")
    lab.key("OK", 600)
    lab.live_view()
    limit = lab.ask("get", id=653)
    assert limit > 0, "the row did not store a shutter speed"
    for dial in (3, 4):
        lab.ask("put", values={653: 0})
        stock, _ = exposure(lab, dial, LIGHT)
        lab.ask("put", values={653: 43})  # 1/250
        shutter, iso = exposure(lab, dial, LIGHT)
        assert stock < 0x800, f"mode {dial}: Auto gives Tv {stock / 256:.2f}"
        assert 0x800 <= shutter < 0x856, f"mode {dial}: Tv {shutter / 256:.2f}, not 8"
        assert iso > 0x600, f"mode {dial}: the ISO did not rise ({iso:#x})"


#: The spot zone builder's hook, the stock routine it ends in, and the words it reads (gen/spot-core/spot.s).
SPOT_HOOK, SPOT_ZONES = 0x7E690920, 0x7E690A62
SENSOR_MODE, TAKE_FOCUS = 0x605A7254, 0x60515FA8


def spot_metering(lab: Lab, p: Profile) -> None:
    """With its row On, spot metering reads the grid at the selected AF target; with it Off, at the center."""
    show_custom_menu(lab)
    if p.dial in ("iAUTO", "SCN", "movie"):  # as Olympus's own Metering row
        try:
            lab.menu("Custom Menu", EXPOSURE, "Spot Metering")
        except NoRow:
            return
        raise AssertionError(f"the Spot Metering row is not gray in {p.dial}")
    grid, focus = 0x00019000, 0x00019800
    lab.ask("poke", at=focus, bytes=[0] * 64)
    lab.ask("poke", at=SENSOR_MODE, bytes=[0] * 4)
    lab.ask("poke", at=TAKE_FOCUS, bytes=list(focus.to_bytes(4, "little")))
    single = lab.ask("tag", tag=0x84D1) == 0 and not lab.ask("tag", tag=0x6761)
    target = lab.ask("tag", tag=0x88B2)
    column, row = divmod(target, 5)
    cells = [
        max(0, min(14, v))
        for v in (
            (37160 + 28800 * row) // 10000 - 2,
            (29900 + 21600 * column) // 10000 - 2,
        )
    ]
    for i, name in enumerate(("Spot", "Spot Hilight", "Spot Shadow")):
        lab.ask("put", values={METERING: 1, SPOT_KIND: i})
        for value in ("On", "Off"):
            lab.menu("Custom Menu", EXPOSURE, "Spot Metering", name, choose=value)
            regs = lab.ask(
                "piece", at=SPOT_HOOK, to=SPOT_ZONES, regs={4: grid, 5: 0x7E7DA8E8}
            )
            moved = (regs[4] - grid) // 2
            want = 18 * cells[0] + cells[1] - 133 if value == "On" and single else 0
            assert (
                moved == want
            ), f"{name} {value}, target {target}: the spot moved {moved} cells, not {want}"


def load_looks(lab: Lab, p: Profile) -> None:
    """Load Looks puts the look pack's names in the ART list, and they stay after a restart without the card."""
    show_custom_menu(lab)
    if not p.card:
        lab.menu("Custom Menu", UTILITY, "Load Looks", choose="Load")
        lab.ask("run", ms=2500)
        assert "Portra 400" not in lab.ask("texts")
        alive(lab)
        return
    lab.menu("Custom Menu", UTILITY, "Load Looks", choose="Load")
    lab.ask("run", ms=2500)
    assert lab.ask("get", id=449) == 1, "Load Looks did not end"
    assert "Portra 400" in lab.ask("texts"), "ART1 does not have the look pack's name"
    alive(lab)
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json", card=None)
    assert "Portra 400" in lab.ask("texts"), "the look pack is gone after a restart"


def debug_log(lab: Lab, p: Profile) -> None:
    """The Debug Log row On writes EPM2LOG.BIN to the card."""
    show_custom_menu(lab)
    lab.menu("Custom Menu", UTILITY, "Debug Log", choose="On")
    alive(lab)
    if p.card:
        assert "/EPM2LOG.BIN" in lab.ask("files"), "no EPM2LOG.BIN on the card"
    lab.menu("Custom Menu", UTILITY, "Debug Log", choose="Off")


#: The settings of the ART BKT entries, ART1 to ART12 -> the Picture Mode of each.
ART_ENTRIES = dict(zip((*range(414, 425), 469), (*range(100, 110), 119, 120)))


def raw_art_bkt(lab: Lab, p: Profile) -> None:
    """RAW Data Edit's ART BKT saves the current Picture Mode, then the film simulations that are On."""
    if not p.card:
        return
    # two limits of the lab, not of the camera: with the Debug Log On from the start it develops nothing (the camera
    # does: criterion ABK in docs/camera-runs/2026-12-15-e2e-regression-shipped.json), and playback's histogram
    # display (setting 27) waits for ever for the picture
    lab.ask("put", values={27: 0, 447: 0})
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json")
    lab.ask("engine")
    lab.live_view()
    for key, wait in (("PLAY", 1500), ("OK", 900), ("OK", 1500)):
        lab.key(key, wait)
    for _ in range((3 - lab.ask("get", id=527)) % 4):
        lab.key("DOWN")
    lab.key("OK", 8000)
    lab.key("OK", 15000)
    files = [f for f in lab.ask("files") if f.endswith(".JPG")]
    # the lab fails every third save of a session (emulator/artbkt-test), so a run ends at 3
    # an entry that is the current Picture Mode is not developed twice, as in Olympus's ART bracket
    current = lab.ask("get", id=111)
    others = [i for i, mode in ART_ENTRIES.items() if mode != current]
    want = min(3, 1 + sum(lab.ask("get", id=i) for i in others))
    assert len(files) >= want, f"{len(files)} JPEGs, not {want}"


#: The value of setting 27 on the Light Box display, and the INFO presses that pass every display of playback.
LIGHT_BOX, DISPLAYS = 11, 6


def light_box(lab: Lab, p: Profile) -> None:
    """With its row On, INFO in playback reaches the Light Box; with it Off, INFO never does."""
    if not p.card:
        return
    show_custom_menu(lab)
    for value in ("On", "Off"):
        lab.menu(*INFO_SETTINGS, "@A011@ Info", "Light Box", choose=value)
        # the displays Overall, histogram and Highlight&Shadow wait for the picture, which the lab does not decode
        lab.ask("put", values={27: 0, 254: 0, 255: 0, 256: 0})
        with tempfile.TemporaryDirectory() as folder:
            lab.restart(Path(folder) / "state.json", noPictures=True)
        lab.live_view()
        lab.key("PLAY", 1500)
        shown = set()
        for _ in range(DISPLAYS):
            lab.key("INFO", 900)
            shown.add(lab.ask("get", id=27))
        assert (LIGHT_BOX in shown) == (
            value == "On"
        ), f"{value}: INFO showed the displays {sorted(shown)}"
        with tempfile.TemporaryDirectory() as folder:
            lab.restart(Path(folder) / "state.json", noPictures=False)


def no_stabilizer(lab: Lab, p: Profile) -> None:
    """Disable IBIS: Image Stabilizer is gray."""
    lab.open_menu("Shooting Menu 2")
    gray = [s == GRAY for i, s, _ in lab.rows() if lab.texts[i] == "Image Stabilizer"]
    assert gray == [True], "Image Stabilizer is not gray"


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
        level_gauge,
        lowest_shutter,
        spot_metering,
        load_looks,
        debug_log,
        raw_art_bkt,
        light_box,
        no_stabilizer,
    )
}
