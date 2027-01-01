"""Playback while a computer holds the camera over USB in MTP: the photos, not Olympus's print screen
(gen/playback-cable/PLAN.md)."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import test_lens_mysets as lens
import webcamlab as web
from cameralab import CameraLab
from fanout import Profile
from feature_checks import (
    FN_FUNCTION,
    FN,
    PASM_DIALS,
    TIME_LAPSE,
    changed,
    in_pasm,
    log_on,
    with_card,
)
from featurecases import Bench, CameraCase, boot_lab, case
from featurelab import Lab
from lensswaps import ROW, name_rows
from test_mysets import MYSET1_DIAL
from test_myset_cycle import CYCLE, on_cycle, step
from test_raw_sharpness import ROW as STRIP
from test_raw_sharpness import SHARP, develop, developed, no_display
from test_raw_art_bkt import CURSOR, CUSTOM1, CUSTOM1_MODE, PIN_HOLE

from epm2mod import camlink, cammovie, camprim, camrecipes, camrestore, camrun
from epm2mod.camera import HOLD, File
from epm2mod.testcases import CAMERA, EMULATOR

FEATURE = "playback over USB"
PLAYBACK, USB_SCREEN = camrun.PLAYBACK_STATE, camrun.USB_SCREEN
#: The camera shows the first of these for as long as it likes, the lab never (camera 2026-12-30).
LIVE_VIEW = (0x5000, 0x5100)
#: USB Mode (4 = MTP), the display of playback, INFO's displays that wait for a picture, which the lab does not decode, the
#: Light Box row, and its value of the display.
USB_MODE, DISPLAY, WAITING, BOX_ROW, BOX = 82, 27, (254, 255, 256), 257, 11
#: What each row of INFO's displays adds to the two that are always there, without the cable (lab 2026-12-30): setting -> the
#: value of ``DISPLAY``.
ALWAYS, ADDS = {0, 4}, {254: 8, 255: 7, 256: 10, BOX_ROW: BOX}
#: The firmware's USB mode in use, and its value for MTP (gen/playback-cable/PLAN.md).
PC_STATE, MTP = 0x605EFE80, 2
#: What the cases of the lab leave to the camera.
NO_HANDS = "a person has to change the lens"
LAB = "the lab changes the cable, the USB mode or the clock by itself; gen/playback-cable/PLAN.md names the camera case or says why there is none"
#: The Debug Log's record of the choice: USB mode 2 is MTP, and photos 1 is no print screen.
PHOTOS = {"mode": 2, "photos": 1, "webcam": 0}


def lab(bench: Bench) -> list[str]:
    """Playback with the cable in, by the firmware alone, with a stand-in for the USB link (gen/playback-cable/lab.mjs)."""
    out, start = str(bench.folder / "playback-cable"), bench.state(Profile("stock"))
    card = str(bench.card("raws"))
    return boot_lab(bench, "playback-cable", str(bench.image), start, card, out)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=(
        "E1.1 ",
        "E1.2 ",
        "E1.3 ",
        "E1.4 ",
    ),
    covers=["playback_over_usb/play", "playback_over_usb/info"],
)
def test_rule_photos(bench: Bench) -> list[str]:
    """With the cable in, playback shows my photos, and INFO goes through the same displays as without it."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=("E3 ",),
    covers=["playback_over_usb/browse"],
)
def test_rule_browse(bench: Bench) -> list[str]:
    """With the cable in, the arrow pad browses my photos."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=(
        "E4 ",
        "E5 ",
        "E6 ",
        "E16 ",
    ),
    covers=["playback_over_usb/back"],
)
def test_rule_back(bench: Bench) -> list[str]:
    """PLAY, a half press and MENU take me back to live view."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=("E7 ",),
    covers=["playback_over_usb/computer-live"],
)
def test_rule_computer_back(bench: Bench) -> list[str]:
    """When the computer starts live view, playback ends."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=("E14 ",),
    covers=["playback_over_usb/idle"],
)
def test_rule_idle(bench: Bench) -> list[str]:
    """When I leave the camera in playback, it stays there, and PLAY still goes back."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=("E8 ", "E9 "),
    covers=["playback_over_usb/off", "playback_over_usb/cable-out"],
)
def test_rule_off(bench: Bench) -> list[str]:
    """The camera switches off with ON/OFF, and when I pull the cable, as in live view."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=("E10 ",),
    covers=["playback_over_usb/print"],
)
def test_rule_print(bench: Bench) -> list[str]:
    """A cable that I plug in during playback opens the print screen, and I can print from it."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=("E11 ",),
    covers=["playback_over_usb/storage"],
)
def test_rule_storage(bench: Bench) -> list[str]:
    """In USB mode Storage, the playback button does what Olympus made it do."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=("E12 ",),
    covers=["playback_over_usb/webcam"],
)
def test_rule_webcam(bench: Bench) -> list[str]:
    """In a webcam session, the playback button does what it did before."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=("E13 ",),
    covers=["playback_over_usb/no-cable"],
)
def test_rule_no_cable(bench: Bench) -> list[str]:
    """Without the cable, playback is as Olympus has it."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=("E15 ",),
    covers=["playback_over_usb/empty-card"],
)
def test_rule_empty_card(bench: Bench) -> list[str]:
    """With an empty card, PLAY opens playback and goes back to live view."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=(
        "D1 ",
        "D4 ",
        "D7 ",
    ),
    covers=["playback_over_usb/deleted"],
)
def test_rule_deleted(bench: Bench) -> list[str]:
    """After my computer deletes photos or writes a file to the card, PLAY shows the photos that are on the card, and only those."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=("D2 ",),
    covers=["playback_over_usb/deleted-menu"],
)
def test_rule_deleted_menu(bench: Bench) -> list[str]:
    """After my computer deletes the newest photo, a menu starts from the photos that are on the card."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=("D3 ",),
    covers=["playback_over_usb/delete-refused"],
)
def test_rule_delete_waits(bench: Bench) -> list[str]:
    """While a photo or a menu shows, my computer deletes nothing, and the camera says that it is busy."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=("D5 ",),
    covers=["playback_over_usb/list-busy"],
)
def test_rule_list_busy(bench: Bench) -> list[str]:
    """While the camera writes a photo, PLAY never opens an old list of photos."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    tool="playback-cable",
    not_on_camera=LAB,
    lines=("D6 ",),
    covers=["playback_over_usb/deleted-start"],
)
def test_rule_deleted_start(bench: Bench) -> list[str]:
    """After a delete, PLAY and a start, PLAY shows only photos that are on the card."""
    return lab(bench)


def plugged(lab: Lab, pictures: bool = False) -> None:
    """The cable is in, with a computer that holds the camera in MTP. In the lab the camera starts again first, with
    stand-ins for the pictures of playback unless ``pictures``, and with the Debug Log On after that.
    """
    if isinstance(lab, CameraLab):
        return
    lab.ask("put", values={USB_MODE: 4, DISPLAY: 0, **dict.fromkeys(WAITING, 0)})
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json", noPictures=not pictures)
    lab.live_view()
    lab.ask("cable")
    assert lab.peek(PC_STATE, 1) == bytes([MTP]), "the lab's cable is not in"


def live(lab: Lab) -> bool:
    """Live view shows."""
    return lab.gui() in LIVE_VIEW


def photos_show(lab: Lab) -> None:
    """PLAY opens playback, and not the print screen, which has the same GUI state."""
    with lab.expect_event("playback_usb", **PHOTOS):
        lab.key("PLAY", 1500)
    assert lab.until(lambda: lab.gui() == PLAYBACK), hex(lab.gui())


def back(lab: Lab) -> None:
    """PLAY goes back to live view."""
    lab.key("PLAY", 1500)
    assert lab.until(lambda: live(lab)), hex(lab.gui())


def unchanged(lab: Lab, dial: int, before: dict[int, list[int]]) -> None:
    """The shooting mode and the settings are those of before."""
    found = lab.dial(), changed(before, lab.table())
    lab.saw("mode dial and settings after playback", found)
    assert found == (dial, "")


def mysets_and_cable(lab: Lab, p: Profile) -> None:
    """A set-up: the cable in, and Myset1, Myset2 and Myset4 saved, with Myset Cycle on Fn."""
    plugged(lab)
    on_cycle(lab, p)


@case(
    FEATURE,
    on=(EMULATOR, CAMERA),
    seconds=130,
    card="raws",
    given=mysets_and_cable,
    starts=lambda p: in_pasm(p) and p.card,
    new=True,
    covers=["playback_over_usb/myset"],
)
def test_the_myset_stays(lab: Lab, p: Profile) -> None:
    """When I look at my photos with a Myset on, the same Myset is on after it, and Myset Cycle goes on from there."""
    step(lab, 1)
    step(lab, 2)
    dial, before = lab.dial(), lab.table()
    photos_show(lab)
    back(lab)
    unchanged(lab, dial, before)
    step(lab, 4)


def lens_and_cable(lab: Lab, p: Profile) -> None:
    """A set-up: the cable in, and the 17mm attached, whose Myset1 is on."""
    plugged(lab)
    lens.with_17(lab, p)
    log_on(lab)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera=NO_HANDS,
    card="raws",
    given=lens_and_cable,
    starts=lambda p: in_pasm(p) and p.card,
    new=True,
    covers=["playback_over_usb/lens-myset"],
)
def test_a_lens_myset_stays(lab: Lab, p: Profile) -> None:
    """When I look at my photos with the Myset of my lens on, the same Myset is on after it."""
    dial, before, links = lab.dial(), lab.table(), lens.stored(lab)
    photos_show(lab)
    back(lab)
    unchanged(lab, dial, before)
    lens.is_on(lab, 1)
    assert lens.stored(lab) == links


def cable_and_log(lab: Lab, p: Profile) -> None:
    """A set-up: the cable in, and the Debug Log On."""
    plugged(lab)
    log_on(lab)


@case(
    FEATURE,
    on=(EMULATOR, CAMERA),
    seconds=60,
    card="raws",
    given=cable_and_log,
    starts=lambda p: in_pasm(p) and p.card,
    new=True,
    covers=["playback_over_usb/quick"],
)
def test_quick_presses(lab: Lab, p: Profile) -> None:
    """After six quick presses of PLAY the camera shows playback or live view, and PLAY still changes between them."""
    for _ in range(6):
        if isinstance(lab, CameraLab):
            camprim.ui_key(lab.link, camprim.Key.PLAYBACK, 0)
            lab.wait(HOLD)
            camprim.ui_key(lab.link, camprim.Key.PLAYBACK, 1)
        else:
            lab.ask("key", name="PLAY", hold=60, after=60)
    lab.ask("run", ms=4000)
    shown = lab.gui()
    lab.saw("live view after the presses", live(lab))
    assert shown == PLAYBACK or live(lab), hex(shown)
    if shown == PLAYBACK:
        back(lab)
    photos_show(lab)
    back(lab)


def raw_and_cable(lab: Lab, p: Profile) -> None:
    """A set-up: the cable in, a RAW on the card, Custom1 with a film simulation and Sharpness 2, Custom2 with -1."""
    strip = {CUSTOM1_MODE: PIN_HOLE, STRIP[CUSTOM1]: SHARP[CUSTOM1]}
    lab.ask("put", values={447: 0, **strip, SHARP[CUSTOM1]: 2, SHARP[CUSTOM1 + 1]: -1})
    plugged(lab, pictures=True)
    lab.ask("engine")


def to_custom1(lab: Lab) -> None:
    """In the list of RAW Data Edit, the cursor on Custom1."""
    for _ in range((CUSTOM1 - lab.ask("get", id=CURSOR)) % 4):
        lab.key("DOWN")


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it needs a stand-in for the image engine; raw_data_edit_from_playback does it on the camera",
    card="raw",
    given=raw_and_cable,
    starts=no_display,
    new=True,
    covers=["playback_over_usb/raw-data-edit"],
)
def test_raw_data_edit_from_playback_in_the_lab(lab: Lab, p: Profile) -> None:
    """With the cable in, I open RAW Data Edit from playback, and the JPEG has the Sharpness of Custom1."""
    for key, wait in (("PLAY", 1500), ("OK", 900), ("OK", 1500)):
        lab.key(key, wait)
    to_custom1(lab)
    assert develop(lab) == 2


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it needs a stand-in for the image engine; Sharpness in RAW Data Edit.film_simulation does it on the camera",
    card="raw",
    given=raw_and_cable,
    starts=lambda p: no_display(p) and in_pasm(p),
    new=True,
    covers=["playback_over_usb/raw-data-edit"],
)
def test_raw_data_edit_from_the_menu_in_the_lab(lab: Lab, p: Profile) -> None:
    """With the cable in, I open RAW Data Edit from the menu, and the JPEG has the Sharpness of Custom1."""
    link: Any = lab.log_link()
    cam = camrecipes.Cam(link, lambda _: None, link.wait)
    camrecipes.to_raw_data_edit(cam)
    to_custom1(lab)
    assert develop(lab) == 2


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="the lab runs it with and without the cable, and compares the two",
    card="raws",
    starts=lambda p: in_pasm(p) and p.card and p.clock,
    new=True,
    covers=["playback_over_usb/interval"],
)
def test_interval_shooting_as_without_the_cable(lab: Lab, p: Profile) -> None:
    """While interval shooting waits, PLAY and INFO do with the cable in what they do without it."""

    def seen() -> list[str]:
        lab.menu(*TIME_LAPSE, choose="On")
        states = [hex(lab.gui())]
        for key in ("PLAY", "RIGHT", "PLAY"):
            lab.key(key, 1500)
            states.append(hex(lab.gui()))
        lab.menu(*TIME_LAPSE, choose="Off")
        return states

    lab.ask("put", values={482: 0, 283: 1, DISPLAY: 0, **dict.fromkeys(WAITING, 0)})
    with tempfile.TemporaryDirectory() as folder:
        lab.restart(Path(folder) / "state.json", noPictures=True)
    lab.live_view()
    without = seen()
    plugged(lab)
    found = seen()
    lab.saw("GUI states without the cable and with it", (without, found))
    assert found == without and hex(PLAYBACK) in found


def photos(c: CameraCase, count: int) -> None:
    """The newest files on the card are at least ``count`` photos. When they are not, take as many; they stay until the
    case ends."""
    shots: dict[str, set[str]] = {}
    for name in c.env.names():
        stem, _, kind = name.upper().rpartition(".")
        shots.setdefault(stem, set()).add(kind)
    newest = list(shots.values())[-count:]
    if len(newest) == count and all(kinds & {"JPG", "ORF"} for kinds in newest):
        return
    c.shutter += count
    for _ in range(count):
        c.take(1, keep=True)


def play(c: CameraCase) -> None:
    """Press PLAY in live view, and wait for playback."""
    c.lab.key("PLAY", 1500)
    c.lab.until(lambda: c.lab.gui() == PLAYBACK)


def leave_playback(c: CameraCase, how: str) -> None:
    """Measure that this key goes back to live view."""
    c.lab.key(how, 1500)
    c.measure(f"live view after {how}", c.lab.until(lambda: live(c.lab)), True)


def choices(c: CameraCase) -> list[Any]:
    """What the camera chose at each press of PLAY since the case began."""
    records = [r["args"] for r in c.log("playback_usb")]
    return [
        {
            "mode": r["what"]["mode"],
            "photos": r["what"]["photos"],
            "webcam": r["webcam"],
        }
        for r in records
    ]


@case(
    FEATURE,
    on=CAMERA,
    seconds=40,
    card="raws",
    covers=["playback_over_usb/play", "playback_over_usb/browse"],
)
def test_play_shows_my_photos(c: CameraCase) -> None:
    """With the cable in, PLAY shows a photo and stays there while I browse, and I can read the card meanwhile."""
    c.start({})
    photos(c, 2)
    c.log("")
    c.notes["newest file"] = c.env.names()[-1:]
    play(c)
    seen = []
    for key in ("RIGHT", "LEFT"):
        # the print screen came at once, the USB screen after 0.4 s (probes 080 and 082)
        c.lab.wait(2)
        seen.append(c.lab.gui())
        c.lab.key(key, 1500)
    c.measure("GUI states", [*seen, c.lab.gui()], [PLAYBACK] * 3)
    c.measure("the card can be read", bool(c.env.names()), True)
    c.measure("the camera's choice", choices(c), [PHOTOS])


@case(
    FEATURE,
    on=CAMERA,
    seconds=40,
    card="raws",
    covers=["playback_over_usb/back"],
)
def test_back_to_live_view(c: CameraCase) -> None:
    """From playback with the cable in, PLAY, a half press and MENU each go back to live view."""
    c.start({})
    photos(c, 1)
    for key in ("PLAY", "SHUTTER_HALF"):
        play(c)
        c.require("playback", c.lab.gui() == PLAYBACK, hex(c.lab.gui()))
        leave_playback(c, key)
    play(c)
    c.lab.key("MENU", 1500)
    c.measure("the menu opens", c.lab.gui() >> 8, 0x57)
    leave_playback(c, "MENU")


@case(
    FEATURE,
    on=CAMERA,
    seconds=60,
    card="raws",
    covers=["playback_over_usb/info"],
)
def test_info_goes_through_the_displays(c: CameraCase) -> None:
    """With the cable in, INFO goes through the displays that it has without the cable: the Light Box only with its row On."""
    c.start({DISPLAY: 0})
    photos(c, 1)
    for row in (1, 0):
        c.put({BOX_ROW: row, DISPLAY: 0})
        on = {shown for i, shown in ADDS.items() if c.lab.ask("get", id=i)}
        play(c)
        seen: list[int] = []
        while 0 not in seen and len(seen) <= len(ALWAYS | on):
            c.lab.key("INFO", 1500)
            seen.append(c.lab.ask("get", id=DISPLAY))
        field = f"displays with the Light Box row at {row}"
        c.measure(field, sorted(seen), sorted(ALWAYS | on))
        leave_playback(c, "PLAY")


@case(
    FEATURE,
    on=CAMERA,
    seconds=40,
    shutter=1,
    card="raws",
    covers=["playback_over_usb/photo-after"],
)
def test_photo_after_playback(c: CameraCase) -> None:
    """After playback with the cable in, my next photo still arrives on the computer."""
    c.start({})
    photos(c, 1)
    play(c)
    c.require("playback", c.lab.gui() == PLAYBACK, hex(c.lab.gui()))
    leave_playback(c, "PLAY")
    c.measure("photos that arrived", len(c.take(1)), 1)


@case(
    FEATURE,
    on=CAMERA,
    seconds=60,
    movie=True,
    covers=["playback_over_usb/movie", "playback_over_usb/recording"],
)
def test_a_movie_is_the_newest_file(c: CameraCase) -> None:
    """PLAY does not stop a movie that records. After it, PLAY opens playback on the movie and stays there."""
    link, cam, lab = c.env.link, c.env.cam, c.lab
    c.start(cammovie.RECORD_SETTINGS)
    before = web.movies(link)
    recorder = cammovie.MovieRecorder(link, cam)
    recorder._wait_state(cammovie.RECORD_STATES, cammovie.LIVE_WAIT)
    recorder._rearm()  # live view was open before the button got this function

    def end() -> None:
        """End a movie that still records."""
        if recorder.running():
            recorder._press("stop (a movie)")
            camrecipes.wait_card_idle(cam, 30.0)

    c.ways_back.append(end)

    def press(key: camprim.Key) -> None:
        """A short press, without the wait for the card that ``lab.key`` has."""
        camprim.ui_key(link, key, 0)
        lab.wait(HOLD)
        camprim.ui_key(link, key, 1)

    c.env.expect(1, ("MOV",))
    press(camprim.Key.MOVIE)
    # the first frame can come more than a second after the press
    c.require("the movie records", lab.until(recorder.running, 10), "no new frame")
    press(camprim.Key.PLAYBACK)
    lab.wait(2)
    c.measure("the movie still records after PLAY", recorder.running(), True)
    c.measure("the camera's choice while it records", choices(c), [])
    end()
    lab.until(lambda: len(web.movies(link)) > len(before), 30)
    camrecipes.wait_card_idle(cam, 30.0)
    new = {n: v for n, v in web.movies(link).items() if n not in before}
    c.measure("new movies", len(new), 1)
    play(c)
    seen = []
    for _ in range(2):
        lab.wait(2)
        seen.append(lab.gui())
    c.measure("GUI states", seen, [PLAYBACK] * 2)
    c.measure("the camera's choice", choices(c), [PHOTOS])
    leave_playback(c, "PLAY")
    c.env.move({handle: (name, size) for name, (handle, size) in new.items()})


@case(
    FEATURE,
    on=CAMERA,
    seconds=60,
    cable=True,
    covers=["playback_over_usb/computer-reads", "playback_over_usb/computer-live"],
)
def test_the_computer_works_in_playback(c: CameraCase) -> None:
    """While a photo shows, my computer takes a screenshot, reads a file, and opens live view."""
    c.start({})
    photos(c, 1)
    play(c)
    picture = c.lab.screenshot()
    colors = picture.convert("RGB").getcolors(720 * 480) or []
    c.measure("the screenshot", picture.size, (720, 480))
    c.measure("the screenshot shows a picture", len(colors) > 16, True)
    file = min((f for f in c.lab.files() if f.size), key=lambda f: f.size)
    c.measure("bytes of the file", len(c.lab.read_file(file)), file.size)
    c.measure("GUI state after both", c.lab.gui(), PLAYBACK)
    camprim.live(c.env.link, 1)
    c.measure("live view", c.lab.until(lambda: live(c.lab)), True)


@case(
    FEATURE,
    on=CAMERA,
    seconds=90,
    cable=True,
    covers=["playback_over_usb/restart"],
)
def test_a_restart_in_playback(c: CameraCase) -> None:
    """When my computer restarts the camera while a photo shows, it comes back over USB, and PLAY shows my photos."""
    c.start({})
    photos(c, 1)

    def restart() -> Any:
        """Another program opens the camera, shows a photo and restarts the camera; the suite's new link."""
        opener = c.env.env.opener
        with c.released():
            cam = camrecipes.Cam(opener("mtp"), say=lambda _: None)
            camrecipes.start_shooting(cam)
            for value in (0, 1):
                camprim.ui_key(cam.link, camprim.Key.PLAYBACK, value)
                cam.wait(HOLD)
            cam.wait(3)
            shown = camprim.gui_state(cam.link)
            c.measure("GUI state before the restart", shown, PLAYBACK)
            again = camrecipes.restart_camera(cam, "mtp", opener)
            assert again is not None
            shown = camprim.gui_state(again)
            again.close()
            c.measure("GUI state after the restart", shown, USB_SCREEN)
        return c.env.link

    c.restarts(c.env.link, restart)
    state, _ = camrun.to_live_view(c.env.link, c.lab.wait, camrun.PACE)
    c.measure("live view opens", state in LIVE_VIEW, True)
    c.log("")
    c.records.clear()
    play(c)
    c.measure("GUI state after PLAY", c.lab.gui(), PLAYBACK)
    c.measure("the camera's choice", choices(c), [PHOTOS])


@case(
    FEATURE,
    on=CAMERA,
    seconds=75,
    shutter=1,
    card="raw",
    covers=["playback_over_usb/raw-data-edit"],
    camera_only=("the log", "sharpness of the JPEGs"),
)
def test_raw_data_edit_from_playback(c: CameraCase) -> None:
    """With the cable in, I open RAW Data Edit from playback, and the JPEG has the Sharpness of Custom1."""
    c.start({10: 4, 111: 2, 363: 0, CUSTOM1_MODE: PIN_HOLE, 511: 0})
    c.take(1, keep=True)

    def to_the_list(_: camrecipes.Cam) -> None:
        """PLAY, OK for the RAW's menu, OK for RAW Data Edit."""
        for key in ("PLAY", "OK", "OK"):
            c.lab.key(key, 1500)

    developed(c, CUSTOM1, [2], to_the_list)


@case(
    FEATURE,
    on=CAMERA,
    seconds=70,
    covers=["playback_over_usb/snapshot"],
)
def test_a_snapshot_has_the_new_settings(c: CameraCase) -> None:
    """A snapshot of my camera has the settings of Sharpness, Myset Cycle and Mysets by Lens, and a restore puts them back."""
    c.start({})
    linked = any(lens.links(c.lab))
    c.require("no lens is linked, which would switch its Myset on", not linked, linked)
    mine = c.env.state()
    ids = [*SHARP.values(), ROW, FN_FUNCTION]
    was = {i: mine["settings"][str(i)][:2] for i in ids}
    c.measure("the links to lenses are in it", bool(mine["links"]), True)
    other = {SHARP[CUSTOM1]: 2, SHARP[CUSTOM1 + 1]: -2, ROW: 1, FN_FUNCTION: CYCLE}
    new = {i: v if was[i][0] != v else 0 for i, v in other.items()}
    c.put({i: v for i, v in new.items() if i != ROW})
    # the camera takes Mysets by Lens only from its menu
    c.wrote.add(ROW)
    name_rows(c.lab)
    lens.row(c.lab, "On" if new[ROW] else "Off")
    now = c.env.state()["settings"]
    c.measure("the settings changed", {i: now[str(i)][0] for i in ids}, new)
    left = [x for x in c.env.restore(mine) if x.startswith(camrestore.LEFT)]
    c.measure("what the restore left", left, [])
    now = c.env.state()["settings"]
    c.measure("the settings after it", {i: now[str(i)][:2] for i in ids}, was)


def mine(c: CameraCase, count: int) -> list[File]:
    """Take ``count`` photos, which stay on the card; their files, the oldest first. The Debug Log starts again after it."""
    # playback reads the list again, so it no longer has the files that an earlier case removed over USB
    play(c)
    leave_playback(c, "PLAY")
    names = [name for _ in range(count) for name in on_card(c, c.take(1, keep=True))]
    c.log("")
    c.records.clear()
    listed = {f.path: f for f in c.lab.files()}
    return [listed[name] for name in names]


def on_card(c: CameraCase, shots: list[dict[str, Any]]) -> list[str]:
    """The path of the file of each shot, the newest of its name."""
    return [
        max(
            (f for f in c.lab.files() if f.name == shot["name"]), key=lambda f: f.handle
        ).path
        for shot in shots
    ]


def card(c: CameraCase) -> dict[str, int]:
    """The files on the card, path -> size, over a new link. The link leaves the camera's MTP session open, so a photo that
    was erased in the camera stays in this list until the camera starts again (``start_again``).
    """
    with c.released():
        pass
    return {f.path: f.size for f in c.lab.files()}


def start_again(c: CameraCase) -> None:
    """Restart the camera over USB, and open live view: its list for the computer is then right."""

    def restart() -> Any:
        """Another program restarts the camera; the suite's new link."""
        opener = c.env.env.opener
        with c.released():
            cam = camrecipes.Cam(opener("mtp"), say=lambda _: None)
            again = camrecipes.restart_camera(cam, "mtp", opener)
            assert again is not None
            again.close()
        return c.env.link

    c.restarts(c.env.link, restart)
    camrun.to_live_view(c.env.link, c.lab.wait, camrun.PACE)


def lists(c: CameraCase) -> list[tuple[int, int]]:
    """Each time the camera read its list of photos again since the case began: its result, and how many photos went."""
    records = [r["args"] for r in c.log("photo_list")]
    return [(r["result"], r["what"]["before"] - r["what"]["after"]) for r in records]


def shows_a_photo(c: CameraCase) -> None:
    """Measure that playback shows a picture."""
    c.lab.wait(2)
    c.measure("GUI state", c.lab.gui(), PLAYBACK)
    colors = c.lab.screenshot().convert("RGB").getcolors(720 * 480)
    c.measure("a picture shows", colors is None or len(colors) > 16, True)


@case(
    FEATURE,
    on=CAMERA,
    seconds=120,
    shutter=3,
    cable=True,
    covers=["playback_over_usb/deleted", "playback_over_usb/erase"],
)
def test_erase_after_a_delete(c: CameraCase) -> None:
    """Right after three photos my computer deletes the newest. PLAY shows the one before it, I erase that in the camera, and
    every other file on the card is as before."""
    c.start({})
    first, second, third = mine(c, 3)
    before = {f.path: f.size for f in c.lab.files()}
    data = c.lab.read_file(first)
    c.lab.remove_file(third)
    play(c)
    shows_a_photo(c)
    c.measure("the list was read again", lists(c), [(0, 1)])
    c.require("the list is right", lists(c) == [(0, 1)], lists(c))
    c.lab._granted(["app key e"])
    c.lab.wait(1.5)
    c.lab.key("UP", 900)
    c.lab.key("OK", 1500)
    camrecipes.wait_card_idle(c.env.cam, 30.0)
    leave_playback(c, "PLAY")
    start_again(c)
    now = card(c)
    gone = sorted(before.keys() - now.keys())
    c.measure("files that went", gone, sorted([second.path, third.path]))
    left = {path: size for path, size in before.items() if path not in gone}
    c.measure("the other files", now, left)
    again = next(f for f in c.lab.files() if f.path == first.path)
    same = c.lab.read_file(again) == data
    c.measure("the first photo has the same bytes", same, True)


@case(
    FEATURE,
    on=CAMERA,
    seconds=90,
    shutter=3,
    cable=True,
    covers=["playback_over_usb/photo-after-delete"],
)
def test_photo_after_a_delete(c: CameraCase) -> None:
    """After my computer deletes the newest photo and I look at the others, my next photo replaces no file."""
    c.start({})
    first, second = mine(c, 2)
    data = c.lab.read_file(first)
    c.lab.remove_file(second)
    play(c)
    shows_a_photo(c)
    leave_playback(c, "PLAY")
    c.measure("the list was read again", lists(c), [(0, 1)])
    before = card(c)
    (new,) = on_card(c, c.take(1, keep=True))
    now = card(c)
    c.measure("the new photo has a name of its own", new in before, False)
    kept = {path: size for path, size in now.items() if path != new}
    c.measure("the other files", kept, before)
    again = next(f for f in c.lab.files() if f.path == first.path)
    same = c.lab.read_file(again) == data
    c.measure("the first photo has the same bytes", same, True)


@case(
    FEATURE,
    on=CAMERA,
    seconds=60,
    shutter=1,
    cable=True,
    covers=["playback_over_usb/delete-refused", "playback_over_usb/deleted-menu"],
)
def test_a_delete_waits_for_live_view(c: CameraCase) -> None:
    """While a photo or a menu shows, my computer cannot delete a photo, and it stays whole. In live view it can."""
    c.start({})
    (photo,) = mine(c, 1)
    data = c.lab.read_file(photo)

    def answer() -> int:
        """The camera's answer to the delete."""
        return camprim.delete_object(c.env.link, photo.handle)

    play(c)
    answers = [answer()]
    c.lab.key("MENU", 1500)
    c.measure("the menu opens", c.lab.gui() >> 8, 0x57)
    answers.append(answer())
    leave_playback(c, "MENU")
    c.measure("answers in playback and in the menu", answers, [camlink.BUSY] * 2)
    c.measure("deletes in the log", len(c.log("delete_refused")), 2)
    c.measure("the photo is whole", c.lab.read_file(photo) == data, True)
    c.measure("answer in live view", answer(), camlink.OK)
    c.lab.key("MENU", 1500)
    c.measure("the menu opens again", c.lab.gui() >> 8, 0x57)
    c.measure("the list was read again", lists(c), [(0, 1)])
    leave_playback(c, "MENU")


@case(
    FEATURE,
    on=CAMERA,
    seconds=90,
    shutter=2,
    cable=True,
    covers=["playback_over_usb/deleted-start"],
)
def test_a_start_after_a_delete(c: CameraCase) -> None:
    """My computer deletes the newest photo, I look at the others, and the camera starts again: PLAY shows a photo that is on
    the card."""
    c.start({})
    _, second = mine(c, 2)
    c.lab.remove_file(second)
    play(c)
    shows_a_photo(c)
    leave_playback(c, "PLAY")
    before = card(c)

    def restart() -> Any:
        """Another program restarts the camera; the suite's new link."""
        opener = c.env.env.opener
        with c.released():
            cam = camrecipes.Cam(opener("mtp"), say=lambda _: None)
            again = camrecipes.restart_camera(cam, "mtp", opener)
            assert again is not None
            again.close()
        return c.env.link

    c.restarts(c.env.link, restart)
    camrun.to_live_view(c.env.link, c.lab.wait, camrun.PACE)
    c.log("")
    c.records.clear()
    play(c)
    shows_a_photo(c)
    c.measure("the camera's choice", choices(c), [PHOTOS])
    leave_playback(c, "PLAY")
    c.measure("the files", card(c), before)
