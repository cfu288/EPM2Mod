"""USB live view: show the camera's live view on this computer over the USB cable (``epm2mod camera live``).

It needs the firmware build usb-tools-3 (``camlink.BUILD``). The link (``camlink.Transport``) opens a session, the
start checks run (``start_session``: firmware, battery), and 0x9487 live asks the camera to start shooting while the
cable stays in. The default source is the movie encoder's 1920 x 1080 H.264 stream (``camh264``): the camera records
a movie that, with live's writes-off bit, writes nothing to the card. The fallback source ``pages`` reads the
screen's video page with 0x9484 peek: the word ``SHOWN`` names the page that the display shows, one of ``PAGES``;
each page is 1024 x 768 packed YUYV with lines of ``STRIDE`` bytes, and live view fills the left ``LIVE_WIDTH``
columns of its top 720 x 480.

Frames are served on 127.0.0.1 (``server``): ``/`` is a page with the picture only (a browser source in OBS),
``/controls`` adds the camera controls, ``/stream.mjpg`` is motion JPEG (a media source), ``/latency`` flashes the
screen for the delay test. The controls (``Controls``) send only allow-listed shell lines through the link's guard.

The ideas of streaming the shown screen buffer as motion JPEG come from Mark One by Charlie Gleason (MIT,
https://github.com/superhighfives/mark-one); no Mark One code is copied here. JPEG encoding of the pages uses
Pillow (the optional dependency group ``usb``).
"""

from __future__ import annotations

import collections
import contextlib
import io
import json
import queue
import re
import socket
import statistics
import sys
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import camprim, camrecipes, camshell
from .camtether import Watcher
from .camlink import (
    BAD_PARAMETER,
    BUILD,
    BUSY,
    LIVE,
    NOT_SUPPORTED,
    OK,
    WRITES_OFF,
    StartError,
    Transport,
)
from .camshell import SETUP
from .errors import UnavailableError

#: The word that holds the address of the shown video page.
SHOWN = camprim.SHOWN
#: The two video pages (memory area Video, uncached view).
PAGES = (0xBD73E000, 0xBD8BE000)
#: The image in a page: 720 x 480 packed YUYV (Y0 Cb Y1 Cr), lines of 2,048 bytes.
WIDTH, HEIGHT, STRIDE = 720, 480, 2048
#: The columns that live view fills with the cable in, measured on the camera's frames (2026-12-11).
LIVE_WIDTH = 540
#: One read of the image's 480 whole lines.
FRAME_BYTES = HEIGHT * STRIDE
#: The pages' frame sizes: the 540 x 480 live view area shows a 4:3 picture, scaled to square pixels.
PAGE_SIZES = {640: (640, 480), 960: (960, 720)}
#: The widths the H.264 source offers (16:9).
H264_WIDTHS = (640, 960, 1280, 1920)
#: How many frames in a row may name no video page before the command stops.
MISSES = 50
#: The pause after a frame that named no video page: 50 misses wait 10 s for the camera to start shooting.
MISS_PAUSE = 0.2
#: The frame ages the server keeps (capture to send), for the --profile line.
AGES = 1000
#: The send buffer of a /stream.mjpg connection: about two frames, so a slow viewer gets the newest frame.
STREAM_BUFFER = 0x20000
#: The lowest battery level (percent, ``pwr level``) at which a session starts.
BATTERY_MIN = 10
#: A gap between served frames longer than this breaks R1 (seconds).
FREEZE = 2.0
#: The settings the page and ``camera control`` offer: info id and name.
CONTROLS = {2: "Exposure compensation", 43: "Shooting mode", 9: "White balance"}
#: The shell lines of a half press (focus) and of a photo, as the card runner took a picture (2026-12-07).
HALF = tuple(camrecipes.key_line(press) for press in camrecipes.HALF)
PHOTO = tuple(camrecipes.key_line(press) for press in camrecipes.PHOTO)

#: The viewer: one request at a time, each for the newest frame after the one shown, so no frame waits in a queue.
#: ``{controls}`` is empty on ``/`` (a clean picture for OBS) and holds the control bar on ``/controls``.
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>E-PM2 live view</title>
<style>html,body{margin:0;height:100%;background:#000;overflow:hidden}
#view{width:100vw;height:100vh;object-fit:contain;display:block}
#bar{position:fixed;left:0;right:0;bottom:0;display:flex;gap:.5em;flex-wrap:wrap;padding:.5em;
background:rgba(0,0,0,.6);color:#fff;font:14px system-ui,sans-serif}
#bar label{display:flex;gap:.3em;align-items:center}</style></head>
<body><img id="view" alt="The camera's live view">{controls}
<script>
const view = document.getElementById("view");
let after = 0;
async function next() {
  try {
    const answer = await fetch("/frame.jpg?after=" + after, {cache: "no-store"});
    if (answer.ok) {
      after = Number(answer.headers.get("X-Frame-Number")) || after;
      const url = URL.createObjectURL(await answer.blob());
      view.onload = () => URL.revokeObjectURL(url);
      view.src = url;
    }
  } catch (error) {
    await new Promise((done) => setTimeout(done, 500));
  }
  next();
}
next();
</script></body></html>
"""
#: The control bar of ``/controls``: the settings from ``/api/controls``, focus and photo, and the newest photo's
#: JPEG from ``/api/photos`` (tethering).
BAR = """<div id="bar"><span id="said" role="status"></span></div>
<img id="shot" alt="The newest photo" hidden
style="position:fixed;right:.5em;bottom:3.5em;max-width:25vw;max-height:25vh;border:2px solid #fff">
<script>
const bar = document.getElementById("bar"), said = document.getElementById("said");
async function post(path, body) {
  const answer = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body || {})});
  const text = JSON.parse(await answer.text());
  said.textContent = answer.ok ? JSON.stringify(text) : text.error;
}
fetch("/api/controls").then((reply) => reply.text()).then(JSON.parse).then((controls) => {
  for (const c of controls.settings) {
    const label = document.createElement("label");
    label.textContent = c.name;
    const pick = document.createElement("select");
    for (const v of c.values) {
      const o = document.createElement("option");
      o.value = v; o.textContent = v; o.selected = v === c.current;
      pick.append(o);
    }
    pick.onchange = () => post("/api/setting", {id: c.id, value: Number(pick.value)});
    label.append(pick);
    bar.insertBefore(label, said);
  }
  for (const [name, path] of [["Focus", "/api/focus"], ["Photo", "/api/photo"]]) {
    const b = document.createElement("button");
    b.textContent = name; b.onclick = () => post(path);
    bar.insertBefore(b, said);
  }
});
const shot = document.getElementById("shot");
let shown = 0;
setInterval(async () => {
  const answer = await fetch("/api/photos?after=" + shown).catch(() => null);
  if (!answer || !answer.ok) return;
  for (const p of JSON.parse(await answer.text()).photos) {
    shown = p.number;
    if (p.name.toUpperCase().endsWith(".JPG")) { shot.src = "/api/photos/" + p.number; shot.hidden = false; }
  }
}, 2000);
</script>"""
#: The delay test: the screen turns white and black each second; each change is reported with its time.
LATENCY = b"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Live view delay test</title>
<style>html,body{margin:0;height:100%;background:#000;cursor:none}</style></head>
<body><script>
let white = false;
function flip() {
  white = !white;
  document.body.style.background = white ? "#fff" : "#000";
  // the time of the paint that shows the change: the frame after the next one
  requestAnimationFrame(() => requestAnimationFrame(() => {
    fetch("/api/mark", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({t: (performance.timeOrigin + performance.now()) / 1000, level: white ? 1 : 0})});
  }));
}
setInterval(flip, 1000);
</script></body></html>
"""


def start_session(
    link: Transport,
    save_movie: bool = False,
    say: Callable[[str], None] = print,
) -> None:
    """Check the firmware, send live (with the writes-off bit unless ``save_movie``), then check the battery.

    The battery is read after live because over MTP the shell answers only in a session that ran live; a session
    that stops on a low battery closes, and CloseSession turns the card writes back on.

    Raises:
        StartError: the cause and the fix.
    """
    if not link.has_op(LIVE):  # peek raises StartError on a firmware without it
        raise StartError(
            f"this camera's firmware has no USB live view: flash the build {BUILD}"
        )
    parameter = 1 if save_movie else 1 | WRITES_OFF
    code = camprim.live(link, camprim.LiveMode(parameter))
    if code == BAD_PARAMETER and not save_movie:
        raise StartError(
            f"this camera's firmware cannot keep the live view recording off the card: flash the build {BUILD} "
            "(or add --save-movie to record it to the card)"
        )
    if code == NOT_SUPPORTED:
        raise StartError(
            f"this camera's firmware has no USB live view: flash the build {BUILD}"
        )
    if code == BUSY:
        raise StartError(
            "the camera did not take the start (0x2019): unplug the cable, switch the camera off and on, plug "
            "it in, choose Storage, then run again"
        )
    if code != OK:
        raise StartError(f"0x9487 live answered 0x{code:04X}: {camshell.RESET}")
    # the battery after live: over MTP the shell answers only once live has run (usb-tools-4)
    try:
        level: int | None = camprim.pwr(link, "level")
    except camprim.ReplyError:
        level = None  # an answer without the level: the start goes on, as the camera has a level to show
    if level is not None and level < BATTERY_MIN:
        raise StartError(
            f"the battery is at {level} %: charge it or power the camera from a mains adapter, "
            "then run again"
        )
    say(
        "asked the camera to start shooting with the cable in"
        + ("" if save_movie else "; its movie writes nothing to the card")
    )


#: The page of the last frame read, for reading the pages in turn while the shown-page word reads 0.
_LAST = [0]


def read_frame(link: Transport, chunk: int = FRAME_BYTES) -> bytes | None:
    """Return the live view area of the shown page (480 rows of ``LIVE_WIDTH`` YUYV pixels), or None when the
    shown-page word names no video page.

    The page's 480 lines are read in pieces of ``chunk`` bytes and cropped here. When the shown page changed during
    the read (the display moved to the other page), the read is made once more from the new page.
    """
    page = camprim.shown_page(link)
    if page not in PAGES:
        # With the cable in and the LCD off (after live) the word names no video page (0, or the USB screen's
        # 0xBE016000) while both pages hold live view (camera, 2026-12-11): read the page the last frame did not
        # come from
        page = PAGES[_LAST[0] == PAGES[0]]
    area = b""
    for _ in range(2):
        raw = b"".join(
            link.peek(page + at, min(chunk, FRAME_BYTES - at))
            for at in range(0, FRAME_BYTES, chunk)
        )
        area = b"".join(
            raw[y * STRIDE : y * STRIDE + 2 * LIVE_WIDTH] for y in range(HEIGHT)
        )
        after = camprim.shown_page(link)
        if after == page or after not in PAGES:
            break
        page = after
    _LAST[0] = page
    # shortcut: a frame torn twice in a row is shown as read; the H.264 source has no tearing
    return area


def jpeg(yuyv: bytes, quality: int = 85, size: tuple[int, int] = (640, 480)) -> bytes:
    """Return a JPEG of ``size`` of 480 rows of packed YUYV (full-range BT.601, as the camera's own JPEGs).

    Rows wider than ``LIVE_WIDTH`` (a whole page's 720 columns) are cropped to the live view area first.

    Raises:
        UnavailableError: when Pillow is not installed.
    """
    try:
        from PIL import Image
    except ImportError:
        raise UnavailableError(f"Pillow is not installed: {SETUP}") from None
    width = len(yuyv) // (2 * HEIGHT)
    planes = [
        Image.frombytes("L", (width, HEIGHT), yuyv[0::2]),
        Image.frombytes("L", (width // 2, HEIGHT), yuyv[1::4]),
        Image.frombytes("L", (width // 2, HEIGHT), yuyv[3::4]),
    ]
    if width > LIVE_WIDTH:
        planes = [
            plane.crop((0, 0, LIVE_WIDTH * plane.width // width, HEIGHT))
            for plane in planes
        ]
    planes = [plane.resize(size, Image.Resampling.BILINEAR) for plane in planes]
    out = io.BytesIO()
    Image.merge("YCbCr", planes).save(out, "JPEG", quality=quality)
    return out.getvalue()


class Latest:
    """The newest JPEG, for any number of viewers: a frame replaces the one before, so nothing queues up."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Start with no frame."""
        self.frame, self.number, self.captured = b"", 0, 0.0
        self.changed = threading.Condition()
        self.clock = clock
        #: The age of each frame sent (seconds from its capture to the end of its send), newest last.
        self.ages: collections.deque[float] = collections.deque(maxlen=AGES)

    def put(self, index: int, frame: bytes, captured: float) -> None:
        """Publish a frame captured (read from the camera) at ``captured`` (``clock`` time); ``index`` is unused."""
        with self.changed:
            self.frame, self.number, self.captured = frame, self.number + 1, captured
            self.changed.notify_all()

    def after(self, number: int, timeout: float = 5.0) -> tuple[bytes, int, float]:
        """Return the newest frame newer than ``number``, its number and capture time (the same frame after
        ``timeout``)."""
        with self.changed:
            if number > self.number:  # a page of an earlier run: start again
                number = 0
            self.changed.wait_for(lambda: self.number > number, timeout)
            return self.frame, self.number, self.captured

    def sent(self, captured: float) -> None:
        """Keep the age of a frame just sent."""
        self.ages.append(self.clock() - captured)

    def age_line(self) -> str:
        """The median and largest age of the frames sent since the last call, in milliseconds."""
        ages = sorted(self.ages)
        self.ages.clear()
        if not ages:
            return "no frames sent"
        return f"sent {len(ages)} frames, age {1000 * ages[len(ages) // 2]:.0f} ms (max {1000 * ages[-1]:.0f} ms)"


class Report:
    """What a session delivered, for the acceptance criteria: each served frame (the encoder's number, when, size,
    mean luma), the frames dropped on the computer and missed on the camera, the restarts, and the delay test's
    screen changes (``mark``)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Start empty."""
        self.clock = clock
        self.frames: list[tuple[int, float, float]] = []  # (number, served at, luma)
        self.size: tuple[int, int] = (0, 0)
        self.dropped = self.missed = 0
        self.restarts: list[tuple[float, float]] = []
        self.marks: list[tuple[float, int]] = (
            []
        )  # (clock time of the screen change, 1 white or 0 black)
        #: The recorders of the session (``camh264.Recorder``): their ``skipped`` counts, for D1.
        self.recorders: list[Any] = []
        self.lock = threading.Lock()

    def served(
        self, number: int, at: float, size: tuple[int, int], level: float
    ) -> None:
        """Keep one served frame."""
        with self.lock:
            self.frames.append((number, at, level))
            self.size = size

    def mark(self, epoch: float, level: int) -> None:
        """Keep a screen change of the delay test, given in seconds since the epoch."""
        with self.lock:
            self.marks.append((epoch - (time.time() - self.clock()), level))

    def delays(self) -> list[float]:
        """For each screen change, the time until the first served frame whose luma crossed the middle between the
        darkest and the brightest frame of the test toward it (a missing crossing gives no delay).
        """
        with self.lock:
            frames, marks = list(self.frames), sorted(self.marks)
        if not frames or not marks:
            return []
        test = [f for f in frames if f[1] >= marks[0][0]]
        if not test:
            return []
        middle = (min(f[2] for f in test) + max(f[2] for f in test)) / 2
        out = []
        for i, (at, level) in enumerate(marks):
            end = marks[i + 1][0] if i + 1 < len(marks) else float("inf")
            hit = next(
                (
                    f[1]
                    for f in test
                    if at <= f[1] < end and (f[2] > middle) == bool(level)
                ),
                None,
            )
            if hit is not None:
                out.append(hit - at)
        return out

    def summary(self) -> dict[str, Any]:
        """The numbers the criteria Q1, L1 and R1 are judged on."""
        with self.lock:
            frames, restarts = list(self.frames), list(self.restarts)
        times = [f[1] for f in frames]
        seconds = times[-1] - times[0] if len(times) > 1 else 0.0
        numbered = [f[0] for f in frames if f[0]]
        # frames the encoder made: the span of numbers in each recording (numbers start again after a restart)
        made = 0
        if numbered:
            first = last = numbered[0]
            for n in numbered[1:]:
                if n < last:
                    made += last - first + 1
                    first = n
                last = n
            made += last - first + 1
        gaps = [b - a for a, b in zip(times, times[1:])]
        delays = self.delays()
        return {
            "frames": len(frames),
            "seconds": round(seconds, 3),
            "fps": round((len(frames) - 1) / seconds, 2) if seconds else 0.0,
            "size": list(self.size),
            "encoded": made,
            "dropped_share": round(1 - len(numbered) / made, 5) if made else None,
            "dropped_on_computer": self.dropped,
            "missed_on_camera": self.missed,
            "longest_gap": round(max(gaps), 3) if gaps else 0.0,
            "gaps_over_2s": sum(g > FREEZE for g in gaps),
            "restarts": len(restarts),
            "restart_gaps": [
                round(
                    max(
                        (
                            b - a
                            for a, b in zip(times, times[1:])
                            if a <= end and b >= s
                        ),
                        default=0.0,
                    ),
                    3,
                )
                for s, end in restarts
            ],
            "writes_skipped": [r.skipped for r in self.recorders],
            "delay_median": round(statistics.median(delays), 3) if delays else None,
            "delays": len(delays),
        }

    def lines(self) -> list[str]:
        """The summary in words, one criterion a line."""
        s = self.summary()
        out = [
            f"Q1: {s['frames']} frames of {s['size'][0]} x {s['size'][1]} in {s['seconds']:.0f} s, {s['fps']} fps"
            + (
                f"; {s['encoded']} encoded, {100 * s['dropped_share']:.2f} % dropped"
                if s["dropped_share"] is not None
                else ""
            ),
            f"R1: longest gap {s['longest_gap']} s, {s['gaps_over_2s']} gaps over {FREEZE:.0f} s, "
            f"{s['restarts']} restarts (gaps {s['restart_gaps']} s)",
        ]
        if s["delay_median"] is not None:
            out.append(
                f"L1: median delay {s['delay_median']} s over {s['delays']} screen changes, from the change to "
                "the frame served (the viewer adds one frame time)"
            )
        return out

    def write(self, path: Path) -> None:
        """Write the summary and every frame as JSON."""
        with self.lock:
            data: dict[str, Any] = {
                "summary": None,
                "frames": [list(f) for f in self.frames],
                "restarts": [list(r) for r in self.restarts],
                "marks": [list(m) for m in self.marks],
            }
        data["summary"] = self.summary()
        path.write_text(json.dumps(data) + "\n", encoding="utf-8")


class Controls:
    """Camera controls while streaming: the settings of ``CONTROLS``, a half press and a photo, each sent through
    the link's guard (only allow-listed lines and values)."""

    def __init__(
        self,
        link: Transport,
        allow: camshell.AllowList,
        wait: Callable[[float], None] = time.sleep,
    ) -> None:
        """Use ``link``; ``allow`` gives the values offered."""
        self.link, self.allow, self.wait = link, allow, wait
        self.cam = camrecipes.Cam(link, wait=wait)
        self.current: dict[int, int] = {}
        #: Called after a photo: a photo ends a movie recording, so the H.264 source checks it at once.
        self.on_photo: Callable[[], None] | None = None
        #: When set (``camh264.Recorder.photo``), it takes the photo: given the key presses, it runs them around what
        #: the recording needs (a `mov exec` recording is ended first and started again after the save).
        self.around_photo: Callable[[Callable[[], list[str]]], list[str]] | None = None

    def read(self, info: int) -> int | None:
        """Read one setting (the guard then also allows writing that value back); None without a value."""
        try:
            return camprim.get_camera_info(self.link, camprim.InfoId(info))
        except camprim.ReplyError:
            return None

    def offer(self) -> dict[str, Any]:
        """The controls: each setting's name, the values the guard allows and the value now; the two actions."""
        settings = []
        for info, name in CONTROLS.items():
            now = self.read(info)
            values = set(self.allow.values.get(info, frozenset()))
            if now is not None:
                values.add(now)
                self.current[info] = now
            settings.append(
                {"id": info, "name": name, "values": sorted(values), "current": now}
            )
        return {"settings": settings, "actions": ["focus", "photo"]}

    def set(self, info: int, value: int) -> dict[str, Any]:
        """Write a setting and read it back.

        Raises:
            PermissionError: a setting that is not offered, or a value the guard refuses (nothing is sent).
        """
        if info not in CONTROLS:
            raise PermissionError(f"setting {info} is not one of {sorted(CONTROLS)}")
        with contextlib.suppress(
            camprim.ReplyError
        ):  # the read-back below gives the value
            camprim.set_camera_info(self.link, camprim.InfoId(info), value)
        return {"id": info, "value": value, "read": self.read(info)}

    def focus(self) -> dict[str, Any]:
        """A half press of the shutter button: the camera focuses."""
        return {"lines": list(HALF), "answers": camrecipes.focus(self.cam)}

    def photo(self) -> dict[str, Any]:
        """A full press of the shutter button: the camera takes a photo, written to the card as usual."""

        def take() -> list[str]:
            """The photo's key presses."""
            return camrecipes.take_photo(self.cam)

        try:
            answers = take() if self.around_photo is None else self.around_photo(take)
            return {"lines": list(PHOTO), "answers": answers}
        finally:
            if self.on_photo is not None:
                self.on_photo()


def server(
    latest: Latest,
    port: int,
    controls: Controls | None = None,
    report: Report | None = None,
    watcher: Watcher | None = None,
) -> ThreadingHTTPServer:
    """Return a server on 127.0.0.1:``port`` (0: any free port) for the pages, the frames, the controls and the
    photos (``/api/photos?after=N``: the photos numbered above N; ``/api/photos/N``: photo N's file).

    A request whose Host is not 127.0.0.1 or localhost gets 403: another website cannot reach the camera through a
    name that it points at this computer. A POST needs the JSON content type and, when it has an Origin, a local
    one, so a form on another website cannot press the shutter.
    """
    say_lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        """The paths."""

        def log_message(self, format: str, *args: object) -> None:
            """Print no request lines."""

        def local(self) -> bool:
            """True for a request to this computer's own name."""
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            if host not in ("127.0.0.1", "localhost"):
                self.send_error(403)
                return False
            return True

        def do_GET(self) -> None:
            """Answer one GET."""
            if not self.local():
                return
            path = self.path.split("?")[0]
            if path == "/":
                self.reply(
                    "text/html; charset=utf-8", PAGE.replace("{controls}", "").encode()
                )
            elif path == "/controls":
                self.reply(
                    "text/html; charset=utf-8", PAGE.replace("{controls}", BAR).encode()
                )
            elif path == "/latency":
                self.reply("text/html; charset=utf-8", LATENCY)
            elif path == "/frame.jpg":
                after = re.search(r"[?&]after=(\d+)", self.path)
                frame, number, captured = latest.after(
                    int(after.group(1)) if after else 0
                )
                self.reply("image/jpeg", frame, number)
                latest.sent(captured)
            elif path == "/stream.mjpg":
                self.stream()
            elif path == "/api/controls" and controls is not None:
                self.act(controls.offer)
            elif path == "/api/photos" and watcher is not None:
                after = re.search(r"[?&]after=(\d+)", self.path)
                self.act(lambda: watcher.listing(int(after.group(1)) if after else 0))
            elif path.startswith("/api/photos/") and watcher is not None:
                self.photo(watcher, path.rsplit("/", 1)[1])
            else:
                self.send_error(404)

        def photo(self, watcher: Watcher, number: str) -> None:
            """Send photo ``number``'s file, read from the card now."""
            try:
                with say_lock:
                    photo, data = watcher.fetch(int(number))
            except (KeyError, ValueError) as error:
                self.answer(404, {"error": str(error)})
            except UnavailableError as error:
                self.answer(503, {"error": str(error)})
            else:
                jpeg = photo.name.upper().endswith(".JPG")
                kind = "image/jpeg" if jpeg else "application/octet-stream"
                self.reply(kind, data, name=photo.name)

        def do_POST(self) -> None:
            """Answer one POST: a control or a screen change of the delay test."""
            if not self.local():
                return
            origin = self.headers.get("Origin")
            if (
                origin
                and not re.fullmatch(r"http://(127\.0\.0\.1|localhost)(:\d+)?", origin)
            ) or not (self.headers.get("Content-Type") or "").startswith(
                "application/json"
            ):
                self.send_error(403)
                return
            try:
                body = json.loads(
                    self.rfile.read(int(self.headers.get("Content-Length") or 0))
                    or b"{}"
                )
                if not isinstance(body, dict):
                    raise ValueError("not an object")
            except ValueError:
                self.answer(400, {"error": "the body is not a JSON object"})
                return
            path = self.path.split("?")[0]
            if path == "/api/mark" and report is not None:
                report.mark(float(body.get("t", 0)), int(body.get("level", 0)))
                self.answer(200, {})
            elif controls is None:
                self.send_error(404)
            elif path == "/api/setting":
                self.act(lambda: controls.set(int(body["id"]), int(body["value"])))
            elif path == "/api/focus":
                self.act(controls.focus)
            elif path == "/api/photo":
                self.act(controls.photo)
            else:
                self.send_error(404)

        def act(self, call: Callable[[], dict[str, Any]]) -> None:
            """Run a control, one at a time; answer its result, or the refusal or error in one sentence."""
            try:
                with say_lock:
                    self.answer(200, call())
            except (PermissionError, KeyError, ValueError) as error:
                self.answer(400, {"error": str(error)})
            except camrecipes.CameraStateError as error:
                if controls is not None:
                    controls.cam.say(str(error))
                self.answer(
                    409, {"error": str(error)}
                )  # nothing was sent: the camera state did not allow it
            except UnavailableError as error:
                self.answer(503, {"error": str(error)})

        def answer(self, status: int, data: dict[str, Any]) -> None:
            """Send JSON."""
            body = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def reply(
            self, kind: str, body: bytes, number: int = 0, name: str = ""
        ) -> None:
            """Send one body (a frame with its number, a photo with its file name)."""
            self.send_response(200)
            if number:
                self.send_header("X-Frame-Number", str(number))
            if name:
                self.send_header("X-File-Name", name)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def stream(self) -> None:
            """Send each new frame as one part of a multipart/x-mixed-replace answer, until the viewer leaves."""
            self.send_response(200)
            self.send_header(
                "Content-Type", "multipart/x-mixed-replace; boundary=frame"
            )
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            # a small send buffer: while a slow viewer reads, frames are not kept for it; it gets the newest next
            self.connection.setsockopt(
                socket.SOL_SOCKET, socket.SO_SNDBUF, STREAM_BUFFER
            )
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            number = 0
            try:
                while True:
                    frame, number, captured = latest.after(number)
                    self.wfile.write(
                        b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n"
                        % len(frame)
                        + frame
                        + b"\r\n"
                    )
                    self.wfile.flush()
                    latest.sent(captured)
            except OSError:  # the viewer closed the page
                return

    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.daemon_threads = True
    return httpd


class Profile:
    """Where the time goes: seconds spent reading and encoding, and the frames each handled."""

    def __init__(self) -> None:
        """Start at zero."""
        self.read = self.encode = 0.0
        self.reads = self.encoded = self.dropped = 0
        self.frame_bytes = 0
        #: Durations and gaps in seconds by name, since the last ``gaps`` line (the H.264 source fills them).
        self.samples: dict[str, list[float]] = {}

    def note(self, name: str, seconds: float) -> None:
        """Keep one duration or gap of the series ``name``."""
        self.samples.setdefault(name, []).append(seconds)

    def gaps(self) -> str:
        """Per series since the last call: count, median, 90th percentile and largest in ms, and how many were over
        100 ms; then forget them."""
        parts = []
        for name, values in self.samples.items():
            if values:
                v = sorted(values)
                parts.append(
                    f"{name} n={len(v)} p50 {1000 * v[len(v) // 2]:.0f} p90 {1000 * v[len(v) * 9 // 10]:.0f} "
                    f"max {1000 * v[-1]:.0f} >100ms {sum(x > 0.1 for x in v)}"
                )
        self.samples = {}
        return "; ".join(parts)

    def line(self) -> str:
        """One line: milliseconds per frame read and per frame encoded, and the frames dropped."""
        read = 1000 * self.read / max(self.reads, 1)
        encode = 1000 * self.encode / max(self.encoded, 1)
        return (
            f"read {read:.1f} ms/frame ({self.frame_bytes} bytes), encode {encode:.1f} ms/frame, "
            f"dropped {self.dropped}"
        )


def run(
    link: Transport,
    put: Callable[[int, bytes, float], None],
    frames: int = 0,
    chunk: int = FRAME_BYTES,
    say: Callable[[str], None] = lambda text: print(text, file=sys.stderr),
    clock: Callable[[], float] = time.monotonic,
    profile: Profile | None = None,
    size: tuple[int, int] = (640, 480),
    wait: Callable[[float], None] = time.sleep,
    report: Report | None = None,
) -> tuple[int, float]:
    """Read the video pages and give each JPEG to ``put(index, jpeg, captured)`` (``captured``: the ``clock`` time
    its read ended); ``frames`` 0 runs until interrupted.

    Reads run on this thread and JPEG encoding on a worker thread, so a read never waits for an encode: when the
    encoder is behind, the oldest waiting frame is dropped. Every 2 s it says the frame rate. Returns the frames
    given to ``put`` and the seconds taken.

    Raises:
        UnavailableError: as the link, and when ``MISSES`` frames in a row name no video page.
    """
    show = profile is not None
    profile = profile or Profile()
    report = report or Report(clock)
    profile.frame_bytes = (
        FRAME_BYTES + 8
    )  # the page and the shown-page word before and after
    waiting: queue.Queue[tuple[bytes, float] | None] = queue.Queue(maxsize=2)
    done = threading.Event()
    failed: list[BaseException] = []
    count = [0]

    def encoder() -> None:
        """Encode each waiting frame and give it to ``put``, until None comes."""
        try:
            while (item := waiting.get()) is not None:
                yuyv, captured = item
                at = clock()
                frame = jpeg(yuyv, size=size)
                profile.encode += clock() - at
                profile.encoded += 1
                put(count[0], frame, captured)
                report.served(0, clock(), size, 0.0)
                count[0] += 1
                if frames and count[0] >= frames:
                    break
        except BaseException as error:  # noqa: B902 - handed to the reader thread
            failed.append(error)
        done.set()

    worker = threading.Thread(target=encoder, daemon=True)
    worker.start()
    start = last = clock()
    shown = misses = 0
    try:
        while not done.is_set():
            at = clock()
            yuyv = read_frame(link, chunk)
            profile.read += clock() - at
            if yuyv is None:
                misses += 1
                wait(MISS_PAUSE)
                if misses >= MISSES:
                    raise UnavailableError(
                        f"the shown-page word 0x{SHOWN:08X} named no video page {MISSES} times in a row: put the "
                        "camera in shooting mode, then run again"
                    )
                continue
            misses = 0
            profile.reads += 1
            while True:
                try:
                    waiting.put_nowait((yuyv, clock()))
                    break
                except queue.Full:
                    with contextlib.suppress(queue.Empty):
                        waiting.get_nowait()
                        profile.dropped += 1
                        report.dropped += 1
            now = clock()
            if now - last >= 2:
                rate = (count[0] - shown) / (now - last)
                say(f"{rate:.1f} fps" + (f", {profile.line()}" if show else ""))
                last, shown = now, count[0]
    finally:
        with contextlib.suppress(queue.Full):
            waiting.put_nowait(None)
        if done.is_set() or failed:
            worker.join(5)
    if failed:
        raise failed[0]
    return count[0], clock() - start


def write_frames(out: Path) -> Callable[[int, bytes, float], None]:
    """Return a ``put`` that writes frame-0001.jpg, frame-0002.jpg, ... into ``out``."""
    out.mkdir(parents=True, exist_ok=True)

    def put(index: int, frame: bytes, captured: float) -> None:
        """Write one frame."""
        (out / f"frame-{index + 1:04d}.jpg").write_bytes(frame)

    return put
