"""The camera as a webcam on a Mac (docs/guide/webcam.md), through the shipped command."""

from __future__ import annotations

import contextlib
import json
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

import support
import webcamlab as web
from cameralab import CameraLab
from envs import REPORTS, ROOT
from fanout import Profile
from featurecases import Bench, CameraCase, NotRun, boot_lab, case

from epm2mod import (
    camlink,
    cammovie,
    camprim,
    camrecipes,
    camrestore,
    camrun,
    camtether,
    camwebcam,
)
from epm2mod.errors import UnavailableError
from epm2mod.testcases import CAMERA, EMULATOR, SOAK

#: How long the stream case runs (s), of which the start took 11 s on 2026-12-25, and the least time between its first and its last frame.
STREAM_S, SPAN = 42, 25.0
#: Another function of the movie button (48; Magnify) and a Motion JPEG movie quality (45, 405), which a webcam cannot record with,
#: and the GUI's states in a recording.
MINE, RECORDING = {48: 2267, 45: 3, 405: 1}, (0x5301, 0x5302)
AS_MINE = "with Magnify on the movie button and Motion JPEG as the movie quality"
WEBCAM = [sys.executable, "-m", "epm2mod", "camera", "webcam", "--port", str(web.PORT)]
#: A viewer makes the webcam decode each picture, which a small test computer cannot do in time (Pi Zero W: 3 of 30 a second,
#: camera task 104). Without one it reads each frame and decodes only the first.
VIEWER = sys.platform == "darwin"


def session(
    c: CameraCase,
    seconds: int,
    *more: str,
    switched_on: bool = False,
    then: Callable[[Any, Any], None] | None = None,
) -> dict[str, Any]:
    """Run ``epm2mod camera webcam`` for ``seconds``, on a Mac with a viewer on its stream; its report, or {}. ``switched_on``: the
    camera restarts before it, so the webcam opens the first live view, as after the cable goes in.
    """
    # one file for each session: a failure in it needs its times
    name = f"webcam-session-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json"
    report = REPORTS / "cases" / name
    report.parent.mkdir(parents=True, exist_ok=True)
    empty = web.empty_movies(c.env.link)
    stop, counts = threading.Event(), {}  # type: ignore[var-annotated]
    url = f"http://127.0.0.1:{web.PORT}/stream.mjpg"
    viewer = threading.Thread(
        target=support.read_stream, args=(url, stop, counts), daemon=True
    )
    with c.released():
        if switched_on:
            web.to_usb_screen(c.env.env, c.env.env.said.append, c)
        if VIEWER:
            viewer.start()
        try:
            done = subprocess.run(
                [*WEBCAM, "--seconds", str(seconds), "--report", str(report), *more],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=seconds + 120,
            )
        finally:
            stop.set()
        after = web.live_view_after(c.env.env)
        if then:
            then(c.env.env, c.env.env.said.append)
    c.notes["the session's report"] = name
    report.with_suffix(".log").write_text(done.stderr)
    c.notes["the command's last lines"] = done.stderr.splitlines()[-4:]
    stray = web.stray_movies(c.env.link, empty)
    c.measure("empty movies that no later start deletes", stray, [], True)
    found: dict[str, Any] = json.loads(report.read_text()) if report.exists() else {}
    if not found.get("frames"):
        raise AssertionError(f"no stream: {done.stderr.splitlines()[-4:]}")
    return {**found, "live view after": after}


def stream(c: CameraCase) -> dict[str, Any]:
    """A session of ``STREAM_S``, which several cases look at."""
    return session(c, STREAM_S)


def full_hd(c: CameraCase, report: dict[str, Any]) -> tuple[str, bool, str]:
    """W3 without the session's start. The first read finds the 60 frames that the camera recorded before it: the oldest are
    overwritten and count in ``missed``, and the others leave at once. In a short session both weigh too much. So a missed
    frame is a hole in the numbers of the frames that came, and the rate counts from 1 s after the first one.
    """
    rows = report["frames"]
    steps = [b[0] - a[0] - 1 for a, b in zip(rows, rows[1:])]
    holes = sum(n for n in steps if n > 0)  # below 0: a recording that starts again
    c.notes["frames lost before the first read"] = report["missed"] - holes
    steady = [r for r in rows if r[1] > rows[0][1] + 1]
    late = {**report, "frames": steady, "missed": holes}
    return next(v for v in camwebcam.verdicts(late, SPAN) if v[0] == "W3")


def judge(c: CameraCase, report: dict[str, Any], *ids: str) -> None:
    """Judge criteria of camwebcam.verdicts on a session's report. Without a viewer, W4 looks from the second frame on: a small
    computer decodes the first picture for 0.8 s before it serves the next (camera task 104).
    """
    judged = camwebcam.verdicts(report, SPAN)
    if not VIEWER:
        later = camwebcam.verdicts({**report, "frames": report["frames"][1:]}, SPAN)
        judged = [v for v in judged if v[0] != "W4"] + [
            v for v in later if v[0] == "W4"
        ]
    if "W3" in ids:
        judged = [v for v in judged if v[0] != "W3"] + [full_hd(c, report)]
    c.check("the stream", [v for v in judged if v[0] in ids])


@case(
    "webcam",
    on=CAMERA,
    when=SOAK,
    seconds=100,
    shares="stream",
    cable=True,
    covers=["webcam/picture"],
)
def test_full_hd(c: CameraCase) -> None:
    """My Mac shows the camera in Full HD at 30 frames a second."""
    judge(c, c.once("stream", stream), "W2", "W3")


@case(
    "webcam",
    on=CAMERA,
    when=SOAK,
    seconds=0,
    shares="stream",
    mac=True,
    covers=["webcam/picture"],
)
def test_an_app_gets_the_picture(c: CameraCase) -> None:
    """An app on my Mac that opens the stream gets its pictures."""
    judge(c, c.once("stream", stream), "W7")


@case(
    "webcam",
    on=CAMERA,
    when=SOAK,
    seconds=0,
    shares="stream",
    cable=True,
    covers=["webcam/picture"],
)
def test_no_gap(c: CameraCase) -> None:
    """The picture never stands still for more than half a second."""
    judge(c, c.once("stream", stream), "W4")


@case(
    "webcam",
    on=CAMERA,
    when=SOAK,
    seconds=0,
    shares="stream",
    cable=True,
    covers=["webcam/picture"],
)
def test_no_delay(c: CameraCase) -> None:
    """The Mac has each picture at once: half of them within 50 ms."""
    judge(c, c.once("stream", stream), "W9")


@case(
    "webcam",
    on=CAMERA,
    seconds=100,
    shares="stream",
    cable=True,
    covers=["webcam/card-untouched"],
)
def test_nothing_on_the_card(c: CameraCase) -> None:
    """The webcam writes nothing to my card."""
    judge(c, c.once("stream", stream), "W5")


@case(
    "webcam",
    on=CAMERA,
    seconds=0,
    shares="stream",
    cable=True,
    covers=["webcam/stop"],
)
def test_ends_when_asked(c: CameraCase) -> None:
    """When I stop the webcam, the camera ends its recording, and its screen shows live view again."""
    report = c.once("stream", stream)
    judge(c, report, "W8", "W14")
    c.measure("live view after the webcam", report["live view after"], "a picture")


@case(
    "webcam",
    on=CAMERA,
    when=SOAK,
    seconds=0,
    shares="stream",
    cable=True,
    covers=["webcam/every-frame"],
)
def test_every_frame_whole(c: CameraCase) -> None:
    """The Mac gets each frame once and whole, by the camera's own list of frames."""
    report = c.once("stream", stream)
    c.require("the frame list was on", report.get("cuts", {}).get("listed"), "off")
    frames = camwebcam.frame_checks(report)
    # FL4 and FL5 count over minutes of frames: ``test_soak`` judges them
    c.check("the frame list", [v for v in frames if v[0] in ("FL1", "FL2", "FL3")])


def button(env: Any, say: Any) -> str:
    """What a press of the movie button does after a session, over a link that leaves the camera as the session did: no live
    1, which makes it ask again which button records. Magnify leaves the GUI in live view, and there OK enlarges the picture
    instead of opening a menu (seen in the emulator, 2026-12-26)."""
    link = env.opener("mtp")
    cam = camrecipes.Cam(link, say=say)
    lab, live = CameraLab(link, cam.wait), camrun.STILL_LIVE_VIEW
    try:
        camrecipes.open_session(cam)
        if not lab.until(lambda: camprim.gui_state(link) == live, 10):
            return f"no live view: GUI state 0x{camprim.gui_state(link):04X}"
        lab.key("CUSTOM1")
        if (state := camprim.gui_state(link)) != live:
            if state in RECORDING:
                lab.key("CUSTOM1")  # end the movie, which is on the card now
            return f"GUI state 0x{state:04X}"
        lab.key("OK")
        enlarged = camprim.gui_state(link) == live
        # MENU closes Magnify, and a half press leaves any menu
        for key in (camprim.Key.MENU,) * enlarged + (camprim.Key.SHUTTER_HALF,):
            for level in (0, 1):
                camprim.ui_key(link, key, level)
                cam.wait(camrun.PACE)
        lab.until(lambda: camprim.gui_state(link) == live)
        return "magnifies" if enlarged else "does nothing"
    finally:
        with contextlib.suppress(UnavailableError):
            camprim.live(link, 0x200)
        link.close()


def with_my_settings(c: CameraCase) -> tuple[dict[str, Any], dict[int, int], str]:
    """A session on a camera that I switched on with ``MINE``: its report, those settings after it, and what the movie button
    then does."""
    c.put(MINE)
    pressed: list[str] = []
    try:
        report = session(
            c,
            24,
            switched_on=True,
            then=lambda env, say: pressed.append(button(env, say)),
        )
    except AssertionError as error:
        raise AssertionError(f"{AS_MINE}: {error}") from error
    if "GUI state" in pressed[0]:
        c.env.expect(1, ("MOV",))  # the end takes the movie off the card
    return report, {i: c.lab.ask("get", id=i) for i in MINE}, pressed[0]


def streams_with(c: CameraCase, *ids: int) -> str:
    """The webcam streams from that camera, and leaves these settings as they were; what the movie button does after it."""
    report, now, pressed = c.once("my settings", with_my_settings)
    c.measure(f"the webcam streams {AS_MINE}", len(report["frames"]) > 100, True)
    c.measure(
        "my settings after the session",
        {i: now[i] for i in ids},
        {i: MINE[i] for i in ids},
        True,
    )
    return str(pressed)


@case(
    "webcam",
    on=CAMERA,
    seconds=100,
    shares="my settings",
    cable=True,
    covers=["webcam/movie-button-function"],
)
def test_movie_button_on_magnify(c: CameraCase) -> None:
    """The webcam starts on a camera that I switched on with another function, such as Magnify, on my movie button, and the
    button magnifies after it, with the cable still in."""
    pressed = streams_with(c, 48)
    c.measure("the button after the session", pressed, "magnifies")


@case(
    "webcam",
    on=CAMERA,
    seconds=0,
    shares="my settings",
    cable=True,
    covers=["webcam/motion-jpeg"],
)
def test_motion_jpeg(c: CameraCase) -> None:
    """The webcam starts when my movie quality is Motion JPEG."""
    streams_with(c, 45, 405)


@case(
    "webcam",
    on=CAMERA,
    seconds=0,
    shutter=1,
    shares="webcam photo",
    uses=("tethering", "screen over USB"),
    cable=True,
    covers=["webcam/photo-lands"],
)
def test_photo_lands(c: CameraCase) -> None:
    """A photo that I take from the Mac during the stream lands in my folder, whole and once."""
    photos = c.once("webcam photo", web.photo_in_a_webcam_session).photos
    c.measure("photos landed", len(photos.completed), 1)
    c.check("the files", camtether.verdict(photos, shoot=1))


@case(
    "webcam",
    on=CAMERA,
    seconds=0,
    shutter=1,
    shares="webcam photo",
    uses=("tethering", "screen over USB"),
    cable=True,
    covers=["webcam/photo"],
)
def test_picture_back_after_a_photo(c: CameraCase) -> None:
    """After a photo, the webcam's picture comes back."""
    report = c.once("webcam photo", web.photo_in_a_webcam_session).stream
    back = [round(b - a, 2) for a, b, taken in report.photos if taken and b is not None]
    c.measure("photos after which the picture came back", len(back), 1)
    # the owner accepted more than 5 s as a known issue on 2026-12-15 (W13)
    c.notes["known issue W13, the picture back within 5 s: seconds"] = back


@case(
    "webcam",
    on=CAMERA,
    seconds=90,
    cable=True,
    covers=["webcam/camera-off"],
)
def test_back_after_the_camera_left(c: CameraCase) -> None:
    """When the camera goes off in the middle of the stream and comes back, the picture comes back by itself."""
    lines: list[str] = []

    def steps(session: Any, links: list[Any], stop: threading.Event) -> None:
        """A restart over the cable stands in for a pulled one."""
        stop.wait(4)

        def restart() -> Any:
            """Restart, and wait for the picture; the link of the stream after it."""
            first = len(links)
            with contextlib.suppress(
                UnavailableError
            ):  # it restarts and gives no answer
                camprim.file_reboot(links[-1])
            end = time.monotonic() + 60
            while time.monotonic() < end and (len(links) == first or session.quiet()):
                time.sleep(0.2)
            return links[-1]

        c.restarts(links[-1], restart)
        stop.wait(4)

    # the restart has no power-off save, so it brings back what is in the flash: the case's start state, saved here
    camrestore.save(c.env.link)
    with c.released():
        report = web.webcam(c.env.env, lines, steps)
    c.notes["the last lines"] = lines[-4:]
    if not report.frames:
        raise NotRun(f"no stream: {lines[-3:]}")
    c.measure("the camera left and came back", len(report.reconnects), 1)
    after = [f for f in report.frames for _, up in report.reconnects if f[2] > up]
    c.measure("frames after it", bool(after), True)


@case(
    "webcam",
    on=CAMERA,
    seconds=80,
    movie=True,
    covers=["webcam/normal-movie"],
)
def test_normal_movie(c: CameraCase) -> None:
    """A movie that I record with the movie button, with the cable in, is saved whole on the card (the test itself gives the
    button this function)."""
    link, cam = c.env.link, c.env.cam
    before = web.movies(link)
    recorder = cammovie.MovieRecorder(link, cam)
    c.start(cammovie.RECORD_SETTINGS)
    recorder._wait_state(cammovie.RECORD_STATES, cammovie.LIVE_WAIT)
    recorder._rearm()  # live view was open before the button got this function
    c.env.expect(1, ("MOV",))
    recorder._press_start("start (a normal movie)")
    began = time.monotonic()
    c.lab.wait(10)
    recorder._press("stop (a normal movie)")
    took = time.monotonic() - began
    c.lab.until(lambda: len(web.movies(link)) > len(before), 30)
    camrecipes.wait_card_idle(cam, 30.0)
    new = {n: v for n, v in web.movies(link).items() if n not in before}
    c.measure("new movies", len(new), 1)
    moved = c.env.move({handle: (name, size) for name, (handle, size) in new.items()})
    c.measure("the movie read back whole and deleted", [*moved], [*new])
    for name, copy in moved.items():
        c.check(
            "the movie",
            cammovie.movie_verdicts(new[name][1], took, copy.read_bytes()),
        )


@case(
    "webcam",
    on=EMULATOR,
    not_on_camera="it reads the firmware file, not a running camera",
    tool="frame-list",
    lines=("",),
)
def test_nothing_else_writes_the_frame_list(bench: Bench) -> list[str]:
    """No other part of the firmware writes where the camera keeps its list of frames."""
    out, start = str(bench.folder / "frame-list"), bench.state(Profile("stock"))
    return boot_lab(bench, "frame-list", str(bench.image), start, out)


@case(
    "webcam",
    on=CAMERA,
    when=SOAK,
    seconds=7500,
    cable=True,
    covers=["webcam/long-session"],
)
def test_soak(c: CameraCase) -> None:
    """The webcam streams for an hour and more, past two resets of the movie's tables, until the camera's heat stays level."""
    from epm2mod import macptp

    report, latest, stop = camwebcam.Report(), camwebcam.Latest(), threading.Event()
    lines: list[str] = []
    decision: dict[str, Any] = {}
    env = c.env.env

    def decide(began: float) -> None:
        """Ask the stop rule once a minute, and keep the decision with the samples it read."""
        while not stop.wait(60):
            samples, elapsed = list(report.samples), time.monotonic() - began
            verdict, why = camwebcam.stop_rule(samples, elapsed)
            if verdict != "continue":
                decision.update(
                    verdict=verdict, why=why, samples=len(samples), elapsed=elapsed
                )
                stop.set()

    def open_link() -> Any:
        """The camera, as the command opens it; its USB product goes into the report."""
        link = env.same(camlink.connect(env.allow, "mtp"))
        report.product = link.product
        return link

    empty, before = web.empty_movies(c.env.link), web.list_ram(c.env.link)
    with c.released():
        server = camwebcam.serve(latest, report, web.PORT)
        viewer: tuple[str, threading.Event, dict[str, int]] = (
            f"http://127.0.0.1:{web.PORT}/stream.mjpg",
            stop,
            {},
        )
        if VIEWER:
            threading.Thread(
                target=support.read_stream, args=viewer, daemon=True
            ).start()
        threading.Thread(target=decide, args=(time.monotonic(),), daemon=True).start()
        try:
            camwebcam.run(
                lambda: cammovie.open_recorder(
                    open_link, web.say(lines), journal=macptp.JOURNAL
                ),
                camwebcam.Decoder(1920),
                latest,
                report,
                stop,
                seconds=camwebcam.STOP_CAP + 120,  # the rule fails at its cap first
                say=web.say(lines),
            )
        finally:
            stop.set()
            server.shutdown()
    saved = report.__dict__
    (REPORTS / "cases" / "soak.json").write_text(
        json.dumps({"report": saved, "lines": lines}, default=str)
    )
    checks = web.soak_checks(saved, decision or None)
    c.check("the stream", [v for v in checks if VIEWER or v[0] != "W7"])
    frames = camwebcam.frame_checks(saved)
    c.check(
        "the frame list",
        [*frames, web.list_ram_check(before, web.list_ram(c.env.link))],
    )
    c.measure(
        "empty movie files that no later start deletes",
        web.stray_movies(c.env.link, empty),
        [],
    )
