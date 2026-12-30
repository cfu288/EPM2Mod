"""RAW Data Edit over the cable: the keys, screens and waits of ``Camera.develop`` and of ``epm2mod lut camera-check``.

Every step checks the screen it gave before the next key. ``develop`` starts and ends in live view of the cable-in
shooting session (live 1).
"""

from __future__ import annotations

from collections.abc import Callable, Container, Sequence
from dataclasses import dataclass

from . import camlink, camprim, camrecipes
from .errors import UnavailableError

#: The menu's GUI state, on every screen of the menu path to RAW Data Edit (V lab, webcam-5, 2026-12-14; V camera for
#: the top menu, dry walk 1).
MENU_STATE = camrecipes.MENU_STATE
#: The USB screen: the PC sub-app's MTP state, where the camera is when our session does not shoot (usb-tools spec).
PC_STATE = 0x6005
#: Live view's GUI states, without the menu's 0x57xx (``camrecipes.LIVE_VIEW_STATES`` holds them all).
LIVE_STATES = range(0x5000, 0x5700)
#: The longest wait for one screen change (s), and for the half press to leave the menu before the other way is tried.
STATE_WAIT, LEAVE_WAIT = 10.0, 3.0
#: The longest wait for the JPEGs of ART BKT, 13 at most: about 2.5 s each (lut-check run 3, camera 2026-12-13).
DEVELOP_WAIT = 180.0
#: The ART BKT run's state bytes ACT, PH, K (the ART BKT spec's third revision, its ``_symbols``, the spec of webcam-5
#: and webcam-7) in peek's uncached view (+0x40000000). In the emulator (webcam-7, both views) they read 1, 2, 0 at
#: Yes / No after the OK on ART BKT, ACT 1 with K counting the saves during the run, and ACT 0 after it stops. Runs 5
#: and 9 read 0 at 0xBEBB2CC8: the address of the older ART BKT spec, not built. RAW Data Edit's saves
#: leave the media-writing flag 0 (lut-check run 4, camera 2026-12-14: 0 rises in 180 s while 13 JPEGs saved).
RUN_STATE = 0xBEBB2CF4


class DevelopError(UnavailableError):
    """A screen, the menu or the development was not as it must be."""


def press(cam: camrecipes.Cam, key: camprim.Key, pause: float = 0.0) -> int:
    """Press and release a key as a hand does, wait ``pause`` s, and return the GUI state, which is logged."""
    camrecipes.press_key(cam.link, key, cam.wait)
    if pause:
        cam.wait(pause)
    state = camprim.gui_state(cam.link)
    cam.say(f"{key.name} → GUI state 0x{state:04X}")
    return state


def wait_state(
    cam: camrecipes.Cam, want: Container[int], what: str, timeout: float = STATE_WAIT
) -> int:
    """Wait until the GUI state is in ``want``; return it.

    Raises:
        DevelopError: the state is not in ``want`` after ``timeout`` (the message holds the state read).
    """
    state = camrecipes.wait_gui(cam, want, timeout)
    if state not in want:
        raise DevelopError(
            f"{what}: the camera shows GUI state 0x{state:04X} after {timeout:.0f} s"
        )
    return state


def wait_saves(cam: camrecipes.Cam, timeout: float) -> int:
    """Wait until the ART BKT run stops (``RUN_STATE``'s ACT reads 0), logging each finished save; return how many
    saves finished (K). The card is idle at the return when it came. ``to_yes_no`` saw ACT 1.

    Raises:
        DevelopError: the run is still on after ``timeout`` s.
    """
    start, act, seen, saves = cam.clock(), 1, 0, 0
    while act and cam.clock() - start < timeout:
        cam.wait(camrecipes.POLL)
        act, _, saves = camprim.peek(cam.link, RUN_STATE, 4)[:3]
        if saves != seen:
            seen = saves
            cam.say(f"develop: save {saves} done at {cam.clock() - start:.1f} s")
    if act:
        raise DevelopError(
            f"develop: the ART BKT run is still on after {timeout:.0f} s ({saves} saves)"
        )
    camrecipes.wait_card_idle(cam)
    return int(saves)


def reopen(cam: camrecipes.Cam, what: str) -> int:
    """From the USB screen (``PC_STATE``, our session's shooting ended): start the cable-in shooting session again
    (live 0x101) and wait for live view; return its state.

    Raises:
        DevelopError: live did not answer done, or no live view came.
    """
    answer = camprim.live(cam.link, 1 | camlink.WRITES_OFF)
    if answer != camlink.OK:
        raise DevelopError(
            f"{what}: live 0x101 answered 0x{answer:04X} on the USB screen"
        )
    state = wait_state(cam, LIVE_STATES, f"{what}: live 0x101 again")
    cam.say(
        f"{what}: the USB screen came; live 0x101 again gave live view 0x{state:04X}"
    )
    return state


def leave_to_live(
    cam: camrecipes.Cam,
    what: str,
    other: Callable[[camrecipes.Cam], object],
    other_name: str,
) -> int:
    """Go back to shooting with a half press of the shutter button, as the camera's manual and the release tests'
    hand steps do from playback and from the menu; if neither live view nor the USB screen comes in ``LEAVE_WAIT`` s,
    try ``other``. When the USB screen comes, start the shooting session again (``reopen``). Return the live view
    state. Each try is logged.

    Camera: the half press left the menu (dry walk 1, 2026-12-14) and playback right after the playback key (run 3);
    after three INFO presses and an OK in playback the camera showed the USB screen 0x6005 (dry walk 1), the PC
    sub-app's MTP state (usb-tools spec), from which live 1 starts shooting again (the camera operator, 2026-12-14).
    A second playback press left the camera in playback (run 2), and a second MENU in the menu (run 3).

    Raises:
        DevelopError: the camera did not come back to live view.
    """
    out = {*LIVE_STATES, PC_STATE}
    press(cam, camprim.Key.SHUTTER_HALF)
    try:
        state = wait_state(cam, out, f"{what} (half press)", LEAVE_WAIT)
        cam.say(f"{what}: the half press gave 0x{state:04X}")
    except DevelopError as error:
        cam.say(f"{error}; trying {other_name}")
        other(cam)
        state = wait_state(cam, out, f"{what} (half press, then {other_name})")
        cam.say(f"{what}: {other_name} gave 0x{state:04X}")
    return reopen(cam, what) if state == PC_STATE else state


def leave_menu(cam: camrecipes.Cam, what: str) -> int:
    """Leave the menu for shooting (``leave_to_live``; else MENU, as the release test's card script did)."""
    return leave_to_live(cam, what, lambda c: press(c, camprim.Key.MENU), "MENU")


MENU_TAB, MENU_ROW = camrecipes.MENU_TAB, camrecipes.MENU_ROW
#: RAW Data Edit's cursor (setting 527: 0 the first row; remembered by the camera).
RAW_CURSOR = 527


@dataclass(frozen=True)
class Step:
    """One key of the navigation, as the card script that developed the test RAW on the camera presses it
    (the LUT camera check's card script of feat/lut-camera-check, camera 2026-12-13; regression-shipped steps LOOK and ABK,
    camera 2026-12-10): the key, the script's wait after it, and the GUI states it must give
    (None: any)."""

    name: str
    key: camprim.Key
    pause: float
    want: Container[int] | None


#: RAW Data Edit's rows that develop, in the order of its cursor (then No): V lab, webcam-5, 2026-12-14.
ROWS = ("Current", "Custom1", "Custom2", ART_BKT := "ART BKT")
#: ART BKT's rows ART1 to ART12: it develops one JPEG as the camera is set, and one more for each that is On.
ART_ENTRIES = (*range(414, 425), 469)


def key_step(name: str, key: camprim.Key, pause: float) -> Step:
    """A key of the menu path: every screen of it is the menu sub-app's (0x5701, V lab)."""
    return Step(name, key, pause, {MENU_STATE})


#: Load Looks (Custom Menu J): 0 loads the card's EPM2LOOK.BIN at the next GUI state, and the camera then writes 1.
LOAD_LOOKS = 449
#: The longest wait for the look pack to load after MENU, MENU (the release test waited 8 s, camera 2026-12-10).
LOAD_WAIT = 15.0
#: Into the menu: with Load Looks 0 the new GUI state loads the card's pack (the script: key MENU MENU, wait 8).
OPEN_MENU = (Step("MENU: the menu", camprim.Key.MENU, 0.6, {MENU_STATE}),)


def load_card_looks(cam: camrecipes.Cam, what: str) -> None:
    """From live view, have the camera load the look pack on its card, and wait until it says that it did.

    Raises:
        DevelopError: a screen was not as expected, or the camera did not load the pack in ``LOAD_WAIT`` s.
        UnavailableError: the link failed.
    """
    camprim.set_setting(cam.link, LOAD_LOOKS, 0, stored=False)
    navigate(cam, OPEN_MENU, what)
    leave_menu(cam, f"{what}: leave the menu")
    start = cam.clock()
    while camprim.get_setting(cam.link, LOAD_LOOKS, stored=False) != 1:
        if cam.clock() - start >= LOAD_WAIT:
            raise DevelopError(
                f"Load Looks still reads 0 after {LOAD_WAIT:.0f} s: the look pack did not load"
            )
        cam.wait(0.5)


def to_yes_no(cam: camrecipes.Cam, row: str, what: str) -> None:
    """From live view, by the manual's menu path to RAW Data Edit (``camrecipes.to_raw_data_edit``), then to the Yes / No
    of ``row``. The arrows go by RAW Data Edit's cursor (setting 527), so its remembered row does not matter.

    Raises:
        DevelopError: a screen, a tab or a row was not as expected.
    """
    k = camprim.Key
    try:
        camrecipes.to_raw_data_edit(cam)
    except camrecipes.WalkError as error:
        raise DevelopError(f"{what}: {error}") from None
    cursor = camprim.get_setting(cam.link, RAW_CURSOR, stored=False)
    if not 0 <= cursor <= 4:
        raise DevelopError(f"{what}: RAW Data Edit's cursor reads {cursor}")
    place = ROWS.index(row)
    key = k.DOWN if cursor < place else k.UP
    for n in range(abs(place - cursor)):
        navigate(
            cam,
            (key_step(f"{key.name} {n + 1}: from row {cursor} to {row}", key, 0.6),),
            what,
        )
    navigate(cam, (key_step(f"OK: {row} (Yes / No)", k.OK, 1.5),), what)
    act, _, saves = camprim.peek(cam.link, RUN_STATE, 4)[:3]
    cam.say(f"{what}: the ART BKT run reads ACT {act}, K {saves}")
    # only the OK on the ART BKT row starts a run; the list wraps, so a wrong start row lands elsewhere
    if row == ART_BKT and act != 1:
        raise DevelopError(
            f"{what}: the OK did not start an ART BKT run (ACT {act} at 0x{RUN_STATE:08X}): RAW Data Edit's cursor "
            "was not on ART BKT, so Yes was not pressed"
        )


_K = camprim.Key
#: Yes: the development starts.
YES = (Step("OK: Yes", _K.OK, 0.0, {MENU_STATE}),)
#: Reset / No after the development: No (the script's step END: key DOWN OK, wait 2).
NO_RESET = (
    Step("DOWN: No", _K.DOWN, 0.6, {MENU_STATE}),
    Step("OK: No (do not reset)", _K.OK, 2.0, {MENU_STATE}),
)


def screen(cam: camrecipes.Cam) -> str:
    """Return the GUI state, the menu's tab and row, and RAW Data Edit's cursor, as one logged word list."""
    link = cam.link
    state = camprim.gui_state(link)
    tab, row = camprim.peek(link, MENU_TAB, 1)[0], camprim.peek(link, MENU_ROW, 1)[0]
    cursor = camprim.get_setting(link, RAW_CURSOR, stored=False)
    return f"GUI 0x{state:04X} menu tab {tab} row {row} RAW cursor {cursor}"


def navigate(
    cam: camrecipes.Cam, steps: Sequence[Step], what: str, log: bool = True
) -> None:
    """Press each step's key, wait its pause, wait for its GUI states, and log the screen after it (unless not
    ``log``: the reads would take the time the first card write needs to be seen).

    Raises:
        DevelopError: a step did not give its GUI state (nothing more is pressed).
    """
    for step in steps:
        camrecipes.press_key(cam.link, step.key, cam.wait)
        if log:
            watch(cam, step.pause, f"{what}: {step.name}")
        elif step.pause:
            cam.wait(step.pause)
        if step.want is not None:
            try:
                wait_state(cam, step.want, f"{what}: {step.name}")
            except DevelopError:
                cam.say(
                    f"{what}: {step.name} → {screen(cam)} (not the expected screen)"
                )
                raise
        if log:
            cam.say(f"{what}: {step.name} → {screen(cam)}")


def watch(cam: camrecipes.Cam, seconds: float, what: str) -> None:
    """Wait ``seconds``, reading the GUI state every ``camrecipes.POLL`` s, and log each change with its time."""
    start, last = cam.clock(), camprim.gui_state(cam.link)
    while cam.clock() - start < seconds:
        cam.wait(camrecipes.POLL)
        state = camprim.gui_state(cam.link)
        if state != last:
            cam.say(
                f"{what}: GUI 0x{last:04X} → 0x{state:04X} at {cam.clock() - start:.2f} s"
            )
            last = state


def put_back_menu(cam: camrecipes.Cam, place: tuple[int, int], what: str) -> None:
    """Put the full menu's remembered place back where it was (``camrecipes.to_menu_place``): the way to
    RAW Data Edit leaves it at the Playback Menu's Edit, where the camera's owner would find it. Log, not raise, a
    failure, so that a step's own error is the one reported."""
    try:
        camrecipes.to_menu_place(cam, *place)
        cam.say(f"{what}: menu place back to tab {place[0]}, row {place[1]}")
    except (camrecipes.WalkError, UnavailableError) as error:
        cam.say(f"{what}: menu place not put back ({error})")


def back_out(cam: camrecipes.Cam, what: str) -> None:
    """After a failed step: try to go back to live view, and log, not raise, when that fails too, so that the step's
    own error is the one reported."""
    try:
        leave_menu(cam, what)
        cam.say(f"{what}: back in live view, {screen(cam)}")
    except (UnavailableError, PermissionError) as error:
        cam.say(f"{what}: {error}")


def develop(cam: camrecipes.Cam, row: str) -> int:
    """From live view, develop the card's last picture with ``row`` of RAW Data Edit; return how many JPEGs to wait for.

    After ART BKT, all of them are on the card and the camera is in live view again. After another row, the camera still
    saves its one JPEG, and the menu is open.

    Raises:
        DevelopError: a screen or the ART BKT run was not as expected, and the menu can still be open.
        UnavailableError: the link failed.
    """
    what = "develop"
    entries = ART_ENTRIES if row == ART_BKT else ()
    most = 1 + sum(camprim.get_setting(cam.link, i, stored=False) for i in entries)
    to_yes_no(cam, row, what)
    navigate(cam, YES, what, log=False)
    if row != ART_BKT:
        return most
    saves = wait_saves(cam, DEVELOP_WAIT)
    cam.say(f"develop: the run stopped after {saves} saves, {screen(cam)}")
    # the stock shows Reset / No only after the last frame (raw-edit-art-bkt STOP)
    if saves != most:
        raise DevelopError(
            f"develop: the ART BKT run stopped after {saves} of {most} saves: No is not pressed on an "
            "unknown screen"
        )
    navigate(cam, NO_RESET, what)
    leave_menu(cam, "develop: leave the menu")
    cam.say(f"develop: back in live view, {screen(cam)}")
    return most
