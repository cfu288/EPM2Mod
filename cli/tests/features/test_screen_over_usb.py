"""The camera's own screen while it is plugged in over USB in MTP: dark after the Backlit LCD time, lit by a press. The
Debug Log and the backlight's own state decide; nobody looks at the screen (epm2mod.camscreen).
"""

from __future__ import annotations

import webcamlab as web
from fanout import Profile
from featurecases import Bench, CameraCase, NotRun, boot_lab, case
from featurelab import event_words

from epm2mod import camlink, camprim, camrecipes, camscreen, camshot
from epm2mod.testcases import CAMERA, EMULATOR

FEATURE = "screen over USB"
BACKLIT = web.SCREEN_BACKLIT
#: Fewer bright pixels than this in the drawn planes: the screen shows no icons (INFO can hide them). A camera had 12,393 (2026-12-30).
ICONS = 1000


def judge(c: CameraCase, found: web.ScreenSession, criterion: str) -> None:
    """Judge one criterion of camscreen on a session's records, or ``SCR8`` on the readings of the backlight."""
    watch, r = found.watch, found.watch.records
    names = ("webcam start", "webcam", "photo", "after the photo", "after")
    webcam = [x for name in names for x in r.get(name, [])]
    phases = {name: r.get(name, []) for name in ("plug", "tether", "idle")}
    phases["webcam"] = webcam
    # a record that was lost could hide what is judged
    c.require("no Debug Log record lost", watch.lost == 0, watch.lost)
    checks = camscreen.session_checks(BACKLIT, phases, True)
    checks.append(camscreen.light_checks(BACKLIT, watch.samples, watch.presses))
    c.check("the screen", [v for v in checks if v[0] == criterion])


def no_session(c: CameraCase) -> web.ScreenSession:
    """Plugged in with no session: the screen goes dark; then a press, and dark again."""
    c.start({camscreen.BACKLIT_LCD: BACKLIT})
    watch = web.ScreenWatch(event_words(c.env.env.build))
    try:
        with c.released():
            link = watch.use(c.env.env.opener("mtp"), "plug")
            watch.start_at(link)
            camrecipes.open_session(camrecipes.Cam(link, say=lambda _: None))
            camprim.live(link, camlink.END_SESSION)
            watch.until(0, web.SCREEN_DARK)
            watch.use(link, "idle")
            camrecipes.open_session(camrecipes.Cam(link, say=lambda _: None))
            watch.press(
                link, "no session", lambda: camprim.live(link, camlink.END_SESSION)
            )
            watch.use(None)
            link.close()
    finally:
        watch.stop()
    if not watch.samples:
        raise NotRun(f"no reading of the backlight: {watch.error}")
    return web.ScreenSession(watch)


@case(FEATURE, on=CAMERA, seconds=45, cable=True)
def test_picture_behind_the_icons(c: CameraCase) -> None:
    """While I shoot from the computer, the camera's screen shows what the lens sees behind the icons, and is not black."""
    c.start({})
    link = c.env.link
    planes, palettes, _ = camshot.read(link.peek)
    drawn = int((camshot.compose(planes, palettes, (0, 0, 0)).max(axis=2) > 200).sum())
    c.require("the icons show", drawn > ICONS, f"{drawn} bright pixels")
    picture = camshot.has_picture(link.peek)
    if not picture:
        # a fault or a dark room: opening live view again brings back a picture that went black (camera 2026-12-28)
        camprim.live(link, 1)
        c.lab.wait(3)
        why = (
            "a picture"
            if camshot.has_picture(link.peek)
            else "black again after live 1"
        )
        c.require("light for the lens", why == "a picture", why)
    c.measure("live view behind the icons", picture, True)


@case(
    FEATURE,
    on=CAMERA,
    seconds=50,
    shares="no session",
    cable=True,
    covers=["screen_over_usb/time-passes"],
)
def test_dark_after_my_time(c: CameraCase) -> None:
    """Plugged in, my camera's screen goes dark after my Backlit LCD time."""
    judge(c, c.once("no session", no_session), "SCR1")


@case(
    FEATURE,
    on=CAMERA,
    seconds=0,
    shares="no session",
    cable=True,
    covers=["screen_over_usb/key"],
)
def test_a_press_lights_it(c: CameraCase) -> None:
    """A button press lights the dark screen."""
    judge(c, c.once("no session", no_session), "SCR2")


@case(
    FEATURE,
    on=CAMERA,
    seconds=0,
    shares="no session",
    cable=True,
    covers=["screen_over_usb/time-passes"],
)
def test_the_backlight_follows(c: CameraCase) -> None:
    """The backlight itself is on and off when the firmware says so."""
    judge(c, c.once("no session", no_session), "SCR8")


TETHER = "tethered photos"


@case(
    FEATURE,
    on=CAMERA,
    seconds=0,
    shutter=2,
    shares=TETHER,
    uses=("tethering",),
    cable=True,
    covers=["screen_over_usb/tethering-starts"],
)
def test_tethering_starts_lit(c: CameraCase) -> None:
    """When I start to tether, the dark screen lights, and it goes dark after my Backlit LCD time."""
    judge(c, c.once(TETHER, web.two_tethered_photos), "SCR3")


@case(
    FEATURE,
    on=CAMERA,
    seconds=0,
    shutter=2,
    shares=TETHER,
    uses=("tethering",),
    cable=True,
    covers=["screen_over_usb/tethering-key"],
)
def test_a_press_while_tethering(c: CameraCase) -> None:
    """While I tether, a button press lights the dark screen."""
    judge(c, c.once(TETHER, web.two_tethered_photos), "SCR6")


@case(
    FEATURE,
    on=CAMERA,
    seconds=0,
    shutter=2,
    shares=TETHER,
    uses=("tethering",),
    cable=True,
    covers=["screen_over_usb/tethering-starts"],
)
def test_the_backlight_follows_while_tethering(c: CameraCase) -> None:
    """While I tether, the backlight itself is on and off when the firmware says so."""
    judge(c, c.once(TETHER, web.two_tethered_photos), "SCR8")


WEBCAM = "webcam photo"
WITH = ("webcam", "tethering")


@case(
    FEATURE,
    on=CAMERA,
    seconds=100,
    shutter=1,
    shares=WEBCAM,
    uses=WITH,
    cable=True,
    covers=["screen_over_usb/webcam-starts"],
)
def test_dark_in_a_webcam_session(c: CameraCase) -> None:
    """While the webcam streams, the screen is dark, also after a photo, and a press lights it for my Backlit LCD time only."""
    judge(c, c.once(WEBCAM, web.photo_in_a_webcam_session), "SCR4")


@case(
    FEATURE,
    on=CAMERA,
    seconds=0,
    shutter=1,
    shares=WEBCAM,
    uses=WITH,
    cable=True,
    covers=["screen_over_usb/webcam-starts"],
)
def test_the_backlight_is_off_in_a_webcam_session(c: CameraCase) -> None:
    """While the webcam streams, the backlight itself is off."""
    judge(c, c.once(WEBCAM, web.photo_in_a_webcam_session), "SCR8")


@case(
    FEATURE,
    on=CAMERA,
    seconds=0,
    shutter=1,
    shares=WEBCAM,
    uses=WITH,
    cable=True,
    covers=["screen_over_usb/webcam-starts"],
)
def test_no_timer_in_a_webcam_session(c: CameraCase) -> None:
    """While the webcam streams, the camera does not start its own Backlit LCD time."""
    r = c.once(WEBCAM, web.photo_in_a_webcam_session).watch.records
    session = [
        x
        for n in ("webcam start", "webcam", "photo", "after the photo")
        for x in r.get(n, [])
    ]
    during = [a for a, live in camscreen.actions(session) if live == 1]
    bright = [a for a in during if a not in (camscreen.STOPPED, camscreen.NO_TIMER)]
    c.require("records of the session", bool(session), len(session))
    c.measure("starts of the Backlit LCD timer in the session", bright, [])


def lab(bench: Bench) -> list[str]:
    """Every order of plugging in, tethering, webcam and key presses, by the firmware alone (gen/usb-screen/scrn.s)."""
    out, start = str(bench.folder / "usb-screen"), bench.state(Profile("stock"))
    return boot_lab(bench, "usb-screen", str(bench.image), start, out)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=("O1 ",),
    covers=["screen_over_usb/time-passes"],
)
def test_rule_dark(bench: Bench) -> list[str]:
    """Plugged in with no session, the firmware switches the screen off after the Backlit LCD time."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=(
        "O2 ",
        "KC1 ",
        "KC2 ",
    ),
    needs=("O1 ",),
    covers=["screen_over_usb/key"],
)
def test_rule_key(bench: Bench) -> list[str]:
    """A key lights the dark screen, whether I press it or the computer does."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=(
        "S1 ",
        "S3 ",
    ),
    covers=["screen_over_usb/webcam-starts"],
)
def test_rule_webcam_dark(bench: Bench) -> list[str]:
    """A webcam session keeps the screen dark, also when it was dark before."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=("S2 ",),
    covers=["screen_over_usb/webcam-ends"],
)
def test_rule_webcam_end(bench: Bench) -> list[str]:
    """The end of a webcam session lights the screen."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=(
        "K2 ",
        "K3 ",
        "K4 ",
        "K6 ",
    ),
    covers=["screen_over_usb/webcam-key"],
)
def test_rule_webcam_key(bench: Bench) -> list[str]:
    """In a webcam session a key lights the screen for the Backlit LCD time, at most for a minute."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=("K1 ",),
    covers=["screen_over_usb/webcam-movie-button"],
)
def test_rule_computer_key(bench: Bench) -> list[str]:
    """The key with which the computer starts the recording does not light the screen."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=("K5 ",),
    covers=["screen_over_usb/webcam-key-then-ends"],
)
def test_rule_key_then_end(bench: Bench) -> list[str]:
    """After a key, the end of the webcam session leaves the screen lit."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=(
        "TE1 ",
        "TE2 ",
        "TE3 ",
        "TE4 ",
    ),
    covers=["screen_over_usb/tethering-starts", "screen_over_usb/tethering-key"],
)
def test_rule_tethering(bench: Bench) -> list[str]:
    """While I tether, the screen follows the Backlit LCD time and my keys, as in normal use."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=(
        "W1 ",
        "TE5 ",
    ),
    needs=("O1 ",),
    covers=["screen_over_usb/tethering-starts"],
)
def test_rule_wake(bench: Bench) -> list[str]:
    """When tethering starts, the computer lights the dark screen."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=("W2 ",),
    covers=["screen_over_usb/webcam-wake"],
)
def test_rule_wake_in_a_session(bench: Bench) -> list[str]:
    """When the computer lights the screen in a webcam session, it goes dark again after the Backlit LCD time."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=("TE6 ",),
    covers=["screen_over_usb/webcam-after-tethering"],
)
def test_rule_webcam_after_tethering(bench: Bench) -> list[str]:
    """A webcam session after tethering is dark, and tethering after it is lit."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it needs the cable out",
    tool="usb-screen",
    lines=("L1 ",),
    needs=("O1 ",),
    covers=["screen_over_usb/cable-out"],
)
def test_rule_unplug(bench: Bench) -> list[str]:
    """When I pull the cable while the screen is dark, it lights."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it needs a firmware update",
    tool="usb-screen",
    lines=(
        "U1 ",
        "FL1 ",
    ),
    needs=("O1 ",),
    covers=["screen_over_usb/update-starts"],
)
def test_rule_update(bench: Bench) -> list[str]:
    """From the first step of a firmware update to its end, the screen is lit."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=("T1 ",),
    covers=["screen_over_usb/task-busy"],
)
def test_rule_busy_start(bench: Bench) -> list[str]:
    """When the camera cannot start the screen's task at once, it starts it with the next key."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=("R1 ",),
    covers=["screen_over_usb/task-taken"],
)
def test_rule_refused(bench: Bench) -> list[str]:
    """When the camera uses that task for something else, the screen stays as Olympus has it."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it needs USB mode Storage",
    tool="usb-screen",
    lines=("N1 ",),
    covers=["screen_over_usb/storage"],
)
def test_rule_storage(bench: Bench) -> list[str]:
    """In USB mode Storage, the screen is as Olympus has it."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=("N2 ",),
    covers=["screen_over_usb/hold"],
)
def test_rule_hold(bench: Bench) -> list[str]:
    """With Backlit LCD on Hold and no session, the screen stays lit."""
    return lab(bench)


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="it drives the firmware's own task step by step; the cases above measure the backlight on the camera",
    tool="usb-screen",
    lines=("F1 ",),
    covers=["screen_over_usb/any-order"],
)
def test_rule_no_freeze(bench: Bench) -> list[str]:
    """In none of these orders does the camera freeze."""
    return lab(bench)
