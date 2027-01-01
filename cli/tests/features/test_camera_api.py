"""The Python interface of the camera (``epm2mod.camera.Camera``). A second reading judges what each method says: the shell's
own table of settings, the photo's EXIF by another reader, the Debug Log.

``unit/test_camera_api_covered.py`` fails for a public method with no transition here that a case covers. Many are covered by
the cases of the features that use them. The refusals that need no firmware are in ``component/test_camera_actions.py``.
"""

from __future__ import annotations

import datetime
import math
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
from cameralab import CameraLab
from envs import REPORTS, ROOT
from fanout import Profile
from feature_checks import with_card
from featurecases import DERIVED, UNSTEADY, CameraCase, NotRun, case
from featurelab import Lab, LabLink
from PIL import Image

from epm2mod import camphoto, camrecipes, camscreen, camshot
from epm2mod.camera import LOOK_PACK, Camera, Setting
from epm2mod.cammenu import DIALS, LIVE_VIEW
from epm2mod.errors import Epm2ModError, UsageError
from epm2mod.looks import lookfile
from epm2mod.paths import RepoPaths
from epm2mod.testcases import CAMERA, EMULATOR

FEATURE = "camera API"
BIAS, SHUTTER, ISO, PICTURE_MODE = 2, 4, 6, 111
#: Exposure compensation +0.7 and 0, and shutter time and ISO of 1/250 s at 800, as the settings have them.
PLUS, ZERO, AT_250, AT_800 = 170, 0, 2048, 2048
#: The tag numbers of the EXIF values that ``photo_info`` reads.
EXPOSURE_TIME, F_NUMBER, ISO_SPEED, TAKEN, COMPENSATION, LENS_NAME = (
    0x829A,
    0x829D,
    0x8827,
    0x9003,
    0x9204,
    0xA434,
)
#: The film simulations of ``pack``, by ART entry; Kodachrome is in Pin Hole's place.
FILMS = {1: "Portra 400", 2: "Gold 200", 3: "Superia 400", 6: "Kodachrome"}
PIN_HOLE = 105


def api(lab: Lab) -> Camera:
    """``Camera`` on this camera: the lab of a camera case is one, and the emulator's gets one on its shell. The case may
    change any setting, which its end puts back."""
    if isinstance(lab, CameraLab):
        lab.replaced_all = True
        return lab
    link, now = LabLink(lab, Path(tempfile.mkdtemp())), [0.0]

    def wait(seconds: float) -> None:
        now[0] += seconds
        link.wait(seconds)

    cam = camrecipes.Cam(link, lambda _: None, wait, lambda: now[0])
    camera = Camera(cam, shooting=True)
    camera._opener = lambda: lambda _: cast(Any, link)  # type: ignore[method-assign]
    return camera


def rows(lab: Lab) -> dict[int, list[int]]:
    """The settings that a program changes, current and stored, as the shell's own table has them."""
    return {i: row[:2] for i, row in lab.table().items() if i not in DERIVED | UNSTEADY}


@case(
    FEATURE,
    on=(EMULATOR, CAMERA),
    seconds=60,
    new=True,
    covers=[
        "camera_api/get",
        "camera_api/set",
        "camera_api/can-set",
        "camera_api/expose",
        "camera_api/refused-value",
    ],
)
def test_settings(lab: Lab, p: Profile) -> None:
    """My program reads and writes settings and the exposure, and a value that is not allowed changes nothing."""
    camera = api(lab)
    camera.mode("S")
    for value in (PLUS, ZERO):
        [(_, now)] = camera.set({BIAS: value})
        assert lab.table()[BIAS][:2] == [value, value] == [now.current, now.stored]
        found = camera.get(BIAS)
        assert (found.current, found.stored) == (value, value) and camera.can_set(found)
    camera.expose(shutter=1 / 250, iso=800, bias=0.7)
    table = lab.table()
    got = [table[i][0] for i in (SHUTTER, ISO, BIAS)]
    lab.saw("shutter time, ISO and compensation", got)
    assert got == [AT_250, AT_800, PLUS]
    before = rows(lab)
    with pytest.raises(Epm2ModError):
        camera.set({ISO: AT_800, BIAS: 12345})
    with pytest.raises(UsageError):
        camera.expose(iso=800, shutter=1 / 77)
    assert not camera.can_set(Setting(BIAS, "", 12345, 12345))
    assert rows(lab) == before, "a refused value changed a setting"
    camera.mode("P")


def fails_halfway(camera: Camera) -> list[str]:
    """A program that changes a setting and the shooting mode, and then fails; what ``restored`` says is not put back."""
    old, saved = camera.get(BIAS), camera.snapshot()
    with pytest.raises(ZeroDivisionError), camera.restored() as left:
        camera.set({BIAS: ZERO if old.current else PLUS})
        camera.mode("A")
        assert camera.dial() == DIALS["A"] and camera.get(BIAS) != old
        assert BIAS in [change.info for change, _ in camera.restore_plan(saved)]
        raise ZeroDivisionError
    # the camera writes its log file when it goes off for the restart, and the emulator's card then starts again without it
    return [line for line in left if "EPM2LOG.BIN" not in line]


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="camera API.a_restart does the same over the cable, where the camera restarts",
    starts=with_card,
    new=True,
    covers=[
        "camera_api/restored",
        "camera_api/snapshot",
        "camera_api/restore",
        "camera_api/restore-plan",
    ],
)
def test_restored(lab: Lab, p: Profile) -> None:
    """When my program fails halfway, the camera has my settings and my shooting mode again."""
    camera = api(lab)
    camera.mode("P")
    before = rows(lab)
    left = fails_halfway(camera)
    lab.saw("not put back", left)
    after = rows(lab)
    differ = {i: (row, after[i]) for i, row in before.items() if row != after[i]}
    assert not left and not differ and lab.dial() == DIALS["P"], f"{left} {differ}"


def pack() -> bytes:
    """A look pack with ``FILMS``: the one that the emulator's card "looks" has (``Bench.card``)."""
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / LOOK_PACK
        make = [sys.executable, "-m", "epm2mod", "films", "set", "-o", str(file)]
        make += [
            "--firmware",
            "2026.12.29",
        ]  # do not look for a camera: the case has it
        make += [
            f"--film=ART{n}={name.lower().replace(' ', '-')}"
            for n, name in FILMS.items()
        ]
        made = subprocess.run(make, capture_output=True, text=True)
        if made.returncode:  # such as a copy of the repository without its release tags
            raise NotRun(f"no look pack: {made.stderr.strip()}")
        return file.read_bytes()


@case(
    FEATURE,
    on=(EMULATOR, CAMERA),
    seconds=170,
    card="looks",
    starts=with_card,
    new=True,
    cable=True,
    covers=[
        "camera_api/looks", "camera_api/load-looks", "camera_api/film", "camera_api/refused-film", "camera_api/peek",
        "camera_api/word",
    ],
)  # fmt: skip
def test_looks_load_and_go_back(lab: Lab, p: Profile) -> None:
    """My program loads a look pack and chooses a film simulation by its name, and then puts my film simulations back."""
    camera, new = api(lab), pack()
    names = camera.looks()
    old = camera.load_looks(new)
    REPORTS.mkdir(parents=True, exist_ok=True)
    kept = REPORTS / f"before-{LOOK_PACK}"
    kept.write_bytes(
        old
    )  # for ``load_looks``, when the camera does not come through this case
    lab.saw("the film simulations from before", kept.name)
    try:
        now = camera.looks()
        lab.saw("ART menu", now)
        in_pack = [look.name for look in lookfile.unpack(new)]
        assert sorted(in_pack) == sorted(FILMS.values())
        assert {n: now[n - 1] for n in FILMS} == FILMS
        camera.film(FILMS[6])
        assert (lab.dial(), lab.table()[PICTURE_MODE][0]) == (DIALS["ART"], PIN_HOLE)
        with pytest.raises(Epm2ModError, match="ART menu"):
            camera.film("No such film")
        camera.mode("P")
    finally:
        if not isinstance(lab, CameraLab):  # its card gets a file only at a start
            folder = Path(tempfile.mkdtemp())
            (folder / "card").mkdir()
            (folder / "card" / LOOK_PACK).write_bytes(old)
            lab.restart(folder / "state.json", card=str(folder / "card"))
            assert camera.looks() == now, "the film simulations went with the restart"
        assert camera.load_looks(old) == new
    assert camera.looks() == names


@case(
    FEATURE,
    on=(EMULATOR, CAMERA),
    seconds=60,
    new=True,
    starts=lambda p: p.clock,
    covers=[
        "camera_api/health",
        "camera_api/clock",
        "camera_api/logging",
        "camera_api/gui",
        "camera_api/screenshot",
    ],
)
def test_what_the_camera_says(lab: Lab, p: Profile) -> None:
    """My program reads the clock, the camera's health, its Debug Log and its screen."""
    camera = api(lab)
    lab.ask("put", values={447: 1})  # Debug Log On
    before = camera.clock()
    with camera.logging(RepoPaths(ROOT)) as records:
        camera.live_view()
        assert camera.gui() >> 8 in LIVE_VIEW
        health = camera.health()
        camera.open_menu("Shooting Menu 1")
        lab.ask("run", ms=1000)
        assert camera.gui() == camrecipes.MENU_STATE
        shown = np.asarray(camera.screenshot()).astype(int)
        camera.until(lambda: False, 4)
        camera.live_view()
    after = camera.clock()
    assert (
        before and after and 4 <= (after - before).total_seconds() <= 40
    ), f"{before} {after}"
    lab.saw("the clock runs", True)
    # over USB the firmware logs no gui_state (gen/log-pc-off), but it logs how live view stops for the menu
    opened = {"gui_state", "shoot_cbs"} & {r["event"] for r in records}
    lab.saw("records lost", records.lost)
    assert records.lost == 0 and opened, "the menu is not in the Debug Log"
    memory = health.memory
    assert (
        health.battery.level in (1, 50, 75, 100)
        and 0 < memory["small_set"] < memory["small_bits"]
    )
    # what the menu draws over live view has its own color in the picture, whatever is behind it
    camera.open_menu("Shooting Menu 1")
    lab.ask("run", ms=1000)
    planes, palettes, _ = camshot.read(camera.peek)
    on_black, on_white = (
        camshot.compose(planes, palettes, (n, n, n)).astype(int) for n in (0, 255)
    )
    solid = (on_black == on_white).all(axis=2)
    lab.saw("size of the screenshot", shown.shape[:2])
    assert shown.shape[:2] == (480, 720) and solid.sum() > 5000
    assert (np.abs(shown - on_black).max(axis=2)[solid] <= 1).mean() > 0.99
    camera.live_view()


@case(FEATURE, on=CAMERA, seconds=60, cable=True, covers=["camera_api/record"])
def test_a_video_of_the_screen(c: CameraCase) -> None:
    """My program opens a menu while it records the screen, and the video shows it at the true speed."""
    import av

    c.start({})
    c.lab.live_view()
    path = Path(tempfile.mkdtemp()) / "screen.mp4"
    with c.lab.record(path) as video:
        video.wait(1)
        opening = time.monotonic()
        c.lab.press("MENU")
        opened = time.monotonic()
        video.wait(max(1.0, video.started + 5.2 - opened))
    menu = np.asarray(c.lab.screenshot()).astype(int)
    c.lab.live_view()
    with av.open(str(path)) as file:
        shape = str(file.streams.video[0].display_aspect_ratio)
        length = (file.duration or 0) / av.time_base
        shown = [(f.time, f.to_ndarray(format="rgb24")) for f in file.decode(video=0)]
    # the part of each frame that is as on the screenshot of the mode screen
    alike = [float((np.abs(p - menu).max(axis=2) < 24).mean()) for _, p in shown]
    first = next((at for (at, _), a in zip(shown, alike) if a > 0.9), -1.0)
    c.notes["frames, seconds, a second"] = (
        video.frames,
        round(video.seconds, 1),
        round(video.frames / video.seconds, 1),
    )
    c.notes["alike"] = [round(a, 2) for a in alike]
    c.measure("the shape", shape, "16/9")
    c.measure("each frame that was read is there", len(shown), video.frames + 1)
    c.measure("5 seconds or more", video.seconds >= 5, True)
    c.measure("the length", abs(length - video.seconds) < 0.1, True)
    c.measure("live view at the start", alike[0] < 0.6, True)
    c.measure("the menu at the end", alike[-1] > 0.9, True)
    # a read takes a part of a second, and its frame has the time of its start
    c.measure(
        "the menu at its time",
        opening - 0.5 < video.started + first < opened + 0.5,
        True,
    )


@case(FEATURE, on=CAMERA, seconds=45, cable=True, covers=["camera_api/health-dark"])
def test_the_backlight(c: CameraCase) -> None:
    """My program knows when the camera's screen is dark and when a press lights it. The emulator has no backlight."""
    c.start({camscreen.BACKLIT_LCD: 8})
    c.measure(
        "dark after the Backlit LCD time",
        c.lab.until(lambda: not c.lab.health().lit, 20),
        True,
    )
    c.lab.press("MENU")
    c.measure("lit after a press", c.lab.until(lambda: c.lab.health().lit, 3), True)
    c.lab.live_view()


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="camera API.a_photo has a lens and a focus that locks",
    new=True,
    covers=["camera_api/no-lens", "camera_api/no-focus"],
)
def test_no_lens(lab: Lab, p: Profile) -> None:
    """Without a lens my program gets no lens and no focus, and the shutter button is not left pressed."""
    camera = api(lab)
    shots = camera.shutter_count()
    camera.mode("P")
    found = camera.focus()
    lab.saw("locked", found.locked)
    assert camera.lens() is None and not found.locked and found.aperture is None
    assert camera.shutter_count() == shots
    camera.open_menu("Shooting Menu 1")  # a key works only when no other is held
    camera.live_view()


@case(
    FEATURE,
    on=EMULATOR,
    not_on_camera="camera API.a_restart restarts the camera over the cable",
    new=True,
    covers=["camera_api/restart"],
)
def test_the_settings_stay_after_a_restart(lab: Lab, p: Profile) -> None:
    """After a restart by my program the camera has the settings that the program wrote."""
    camera = api(lab)
    lab.ask("put", values={82: 4})  # USB Mode MTP
    camera.set({BIAS: PLUS})
    camera.restart()
    assert lab.table()[BIAS][:2] == [PLUS, PLUS]
    camera.live_view()


@case(
    FEATURE,
    on=CAMERA,
    seconds=80,
    shutter=1,
    cable=True,
    covers=[
        "camera_api/photo", "camera_api/new-files", "camera_api/files", "camera_api/sync", "camera_api/photo-info",
        "camera_api/take-off", "camera_api/free-bytes", "camera_api/lens", "camera_api/focus", "camera_api/clock-set",
        "camera_api/shutter-count", "camera_api/photo-exposure",
    ],
)  # fmt: skip
def test_a_photo(c: CameraCase) -> None:
    """My program focuses, takes a photo with its own exposure and moves it to my computer. The photo has that exposure, the
    lens and the time that the program read. The emulator has no USB, picture, card list or lens.
    """
    camera, hour = c.lab, datetime.timedelta(hours=1)
    c.start({291: 0})  # S-AF
    camera.expose(iso=800, bias=0.7)
    c.wrote |= {
        ISO,
        BIAS,
        337,
    }  # the camera moves its Magnify frame (337) to the AF target when the focus locks
    now = camera.clock()
    assert now
    try:
        ahead = camera.clock(set=now + hour)
        focus = camera.focus()
        c.require("light: the autofocus locks", focus.locked, focus)
        shots, free = c.env.shutter_count(c.env.link), camera.free_bytes()
        c.env.expect(1)
        files = camera.photo()
    finally:
        back = camera.clock()
        camera.clock(set=(back or now + hour) - hour)
    assert ahead and back
    kinds = c.env.env.made["kinds"]
    c.measure("one shot more", c.env.shutter_count(c.env.link) - shots, 1)
    c.measure(
        "the files of the shot", sorted(f.name[-3:].upper() for f in files), kinds
    )
    c.measure(
        "they fill the card",
        free - camera.free_bytes() >= sum(f.size for f in files),
        True,
    )
    photo = next(f for f in files if f.name.upper().endswith(".JPG"))
    info, listed = camera.photo_info(photo), camera.files()
    c.measure("in the camera's list", photo in listed, True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=REPORTS))
    taken_off = camera.take_off(files, folder)
    camera.sync()
    c.measure("still on the card", [f.name for f in camera.files() if f in files], [])
    c.measure(
        "the sizes of the copies",
        [f.stat().st_size for f in taken_off],
        [f.size for f in files],
    )
    with Image.open(folder / photo.name) as picture:
        picture.load()  # the copy is whole
        film = str(picture.getexif()[0x010E]).strip("\0 ")
        exif = picture.getexif().get_ifd(0x8769)
    seconds, aperture = float(exif[EXPOSURE_TIME]), float(exif[F_NUMBER])
    want = camphoto.Photo(
        film,
        int(exif[ISO_SPEED]),
        seconds,
        float(exif[COMPENSATION]),
        str(exif[LENS_NAME]).strip("\0 "),
        str(exif[TAKEN]),
    )
    c.measure("what the photo says", str(info), str(want))
    c.measure("ISO and compensation", [want.iso, round(want.bias or 0, 1)], [800, 0.7])
    lens = camera.lens()
    c.measure("the lens", lens.name if lens else None, want.lens)
    when = datetime.datetime.strptime(want.taken, "%Y:%m:%d %H:%M:%S")
    c.measure(
        "the time of the photo",
        ahead <= when + datetime.timedelta(seconds=1) and when <= back,
        True,
    )
    c.notes["the focus"], c.notes["the photo"] = str(focus), f"{seconds} s f/{aperture}"
    # focus() lets go of the button, so the photo meters again: near the border of two steps the program then chooses
    # another aperture or shutter time, and the light can change by a little. So compare the two values as one exposure
    # (camera 2026-12-31: f/3.5 and 1/101 s, then f/3.2 and 1/100 s). The case sets the ISO. The limit is the half stop
    # that the camera showed between the two on 2026-12-30, and the rounding of the numbers
    said = (focus.aperture or math.nan) ** 2 / focus.shutter
    taken = aperture**2 / seconds
    c.measure(
        "the exposure that focus said, within half a stop",
        abs(math.log2(said / taken)) <= 0.5 + 0.1,
        True,
    )


@case(
    FEATURE,
    on=CAMERA,
    seconds=120,
    cable=True,
    covers=[
        "camera_api/connect", "camera_api/state", "camera_api/usb-switch", "camera_api/usb-mode", "camera_api/firmware",
        "camera_api/battery", "camera_api/log", "camera_api/released", "camera_api/restart", "camera_api/restored",
        "camera_api/snapshot", "camera_api/restore", "camera_api/restore-plan",
    ],
)  # fmt: skip
def test_a_restart(c: CameraCase) -> None:
    """My program opens the camera and restarts it over the cable. When it fails halfway, the camera has my settings and my
    shooting mode again. The emulator has no USB."""
    paths = RepoPaths(ROOT)
    c.start({})
    mine = rows(c.lab)
    with c.released():
        c.measure(
            "USB Mode when it is MTP already",
            Camera.usb_switch(paths, "mtp", c.env.env.said.append),
            4,
        )
        state = Camera.state(paths)
        with Camera.connect(paths, say=c.env.env.said.append, wait=20) as camera:
            label = camera.firmware()[0]
            c.measure("USB mode", camera.usb_mode()[0], "mtp")
            c.measure("battery", camera.battery().level in (50, 75, 100), True)
            before, _, _ = camera.log(paths, build=c.env.env.build)

            def restart() -> object:
                """The restart; the new link."""
                camera.restart()
                return camera.link

            c.restarts(camera.link, restart)
            after, _, _ = camera.log(paths, build=c.env.env.build)
            c.measure("the label after it", camera.firmware()[0], label)
            left: list[str] = []

            def fail() -> object:
                """The program that fails, whose put-back restarts the camera; the new link."""
                left.extend(fails_halfway(camera))
                return camera.link

            c.restarts(camera.link, fail)
            c.measure("what restored says is not put back", left, [])
    now = rows(c.lab)
    c.measure(
        "settings that differ", {i: r for i, r in now.items() if r != mine[i]}, {}
    )
    c.measure("shooting mode", c.lab.dial(), DIALS["P"])
    c.measure("the state says the same label", label and label in str(state), True)
    # the log also holds the records of earlier starts: the last record is the one with the highest number
    ends = [
        max((r for r in records if r["cpu"] == 0), key=lambda r: r["seq"])["time_us"]
        for records in (before, after)
    ]
    c.notes["the last records (us)"] = ends
    c.measure(
        "a new start in the Debug Log",
        "boot" in {r["event"] for r in after} and ends[1] < ends[0],
        True,
    )
