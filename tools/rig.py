#!/usr/bin/env python3
"""The camera test rig from a developer's computer: run the camera tests there, and see them on a page or in the terminal.

    python tools/rig.py sync                               copy this commit to the rig
    python tools/rig.py run BUILD SHA256 [PYTEST OPTIONS]  start the camera tests, such as --when release --due
    python tools/rig.py status [--wait]                    what runs, and what passed and failed
    python tools/rig.py stop                               stop the tests; they put the camera back first
    python tools/rig.py fetch                              copy the results into this checkout
    python tools/rig.py serve [--port 8377] [--host NAME]  the same as status, as a page

Each command goes to the SSH host ``epm2rig``. ``--ssh-config FILE``, before the command, names the ssh settings that have it. A run goes
on when the connection ends. It is for developers with a rig and not part of the package.

The page is for this computer only (127.0.0.1). ``--host`` allows one more name in the address, for a proxy on this computer such as
``tailscale serve``.

``rig/job.py`` writes one run file for each job. It has one JSON object per line, each with "t" (the time) and "e":

    {"e": "session", "lock": true, "kind", "title", "build", "image", "commit"}
    {"e": "step", "name"}
    {"e": "lamp", "on": whether the lamp was turned on for the run}
    {"e": "plan", "cases": [{"id", "name", "sentence", "seconds": the planned time, 0 when unknown}]}
    {"e": "start", "id"}
    {"e": "case", "id", "verdict": "PASS" | "FAIL" | "SKIP", "reason": "" only after PASS, "seconds"}
    {"e": "tests", "left": [what is not put back on the camera], "strays": [files that stay on the card], "problem"}
    {"e": "end", "exit", "problem"}

The job holds a lock on the file. ``rig/watch.py`` sends the lines over one connection and adds "alive" lines.
"""

from __future__ import annotations

import argparse
import html
import json
import shlex
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent / "rig"
sys.path.insert(0, str(HERE))
import commands  # noqa: E402

Event = dict[str, Any]
RUN_FILES = "runs/*.jsonl"
#: A run that writes nothing for this long (s) may be stuck.
QUIET = 900
#: Without a word from the rig for this long (s), the connection counts as lost. watch.py speaks every 10 s.
SILENT = 35
#: One photo of the camera's screen, in the sandbox's memory and never on the card. The lock keeps others off the Pi camera.
PHOTO = (
    "flock -n pi-camera.lock timeout 60 sh rig/screen.sh /dev/shm/screen.jpg >&2 && cat /dev/shm/screen.jpg; "
    "s=$?; rm -f /dev/shm/screen.jpg; exit $s"
)
VERDICTS = {"FAIL": "Failed", "SKIP": "Not run", "PASS": "Passed"}


class Run:
    """What the events of one run file say. ``apply`` takes them in order."""

    def __init__(self, file: str = "") -> None:
        """An empty run. ``file`` is the number of its file on the rig, "" when there is none."""
        self.file = file
        self.title = ""
        self.plan: dict[str, Event] = {}
        self.results: dict[str, Event] = {}
        self.now_running: Event | None = None
        self.started = 0.0
        self.end: Event | None = None
        self.step = ""
        self.lamp: bool | None = None
        self.camera: bool | None = None
        #: what the tests said at their end: ``left``, ``strays`` and ``problem``
        self.tests: Event = {}
        self.locks = False
        self.held = False
        self.changed = 0.0

    def apply(self, event: Event) -> None:
        """Take one event. An unknown one changes nothing."""
        kind = event.get("e")
        self.locks = self.locks or event.get("lock") is True
        if kind == "alive":
            self.held, self.changed = event.get("held", False), event.get("changed", 0.0)
            self.camera = event.get("camera")
        elif kind == "session":
            self.title = event.get("title", "")
        elif kind == "step":
            self.step, self.now_running = event["name"], None
        elif kind == "lamp":
            self.lamp = event["on"]
        elif kind == "tests":
            self.tests = event
        elif kind == "plan":
            self.plan = {c["id"]: c for c in event["cases"]}
        elif kind == "start":
            self.now_running = event
            self.started = self.started or event["t"]
            self.results.pop(event["id"], None)  # it runs again
        elif kind == "case":
            self.results[event["id"]] = event
            self.now_running = None
        elif kind == "end":
            self.end, self.now_running = event, None

    def state(self) -> str:
        """``none``, ``running``, ``ended``, or ``stopped``: it ended without saying so."""
        if not self.file:
            return "none"
        if self.end:
            return "ended"
        if self.locks and not self.held:
            return "stopped"
        return "running"

    def total(self) -> int | None:
        """How many cases the run has, or None when the plan is not of this run."""
        seen = set(self.results) | ({self.now_running["id"]} if self.now_running else set())
        return len(self.plan) if self.plan and seen <= set(self.plan) else None

    def name(self, case: str) -> str:
        """The name that people read."""
        return str(self.plan.get(case, {}).get("name") or case.split("/")[-1])

    def of(self, verdict: str) -> list[Event]:
        """The cases with this verdict, the last one first."""
        return [r for r in reversed(self.results.values()) if r["verdict"] == verdict]


class Rig:
    """The connection to the rig, and the run that it shows."""

    def __init__(self, command: list[str]) -> None:
        """``command`` starts ssh; the words of the program on the rig come after it."""
        self.command = command
        self.lock = threading.Lock()
        self.run = Run()
        self.position = ""
        #: when the rig spoke last, on this computer's clock and on its own
        self.heard: float | None = None
        self.rig_time = 0.0
        self.beats = 0
        self.connected = False
        self.photo: tuple[float, bytes] | None = None
        self.photo_note = ""
        self.photo_lock = threading.Lock()

    def take(self, line: bytes) -> None:
        """Take one line of the rig. A damaged one is left out."""
        try:
            event = json.loads(line)
            if not isinstance(event, dict):
                return
            with self.lock:
                if event.get("e") == "alive":
                    self._alive(event)
                self.run.apply(event)
        except (ValueError, KeyError, TypeError) as error:
            print(f"left out a line: {type(error).__name__}", file=sys.stderr)

    def _alive(self, event: Event) -> None:
        """Note the time and the position. Another file, or one that is shorter now, starts another run."""
        self.heard, self.rig_time, self.connected = time.monotonic(), event["now"], True
        self.beats += 1
        offset = int(event["position"].split(":")[1])
        before = int(self.position.split(":")[1]) if self.position else 0
        if event["file"] != self.run.file or offset < before:
            self.run = Run(event["file"])
        self.position = event["position"]

    def read_once(self, until: Callable[[], bool] = lambda: False) -> None:
        """Read from one connection until it ends, or until ``until`` holds after a line."""
        words = ["python3", "-", RUN_FILES, self.position]
        with subprocess.Popen(
            [*self.command, shlex.join(words)], stdin=subprocess.PIPE, stdout=subprocess.PIPE
        ) as ssh:
            assert ssh.stdin and ssh.stdout
            try:
                ssh.stdin.write((HERE / "watch.py").read_bytes())
                ssh.stdin.close()
                for line in ssh.stdout:
                    self.take(line)
                    if until():
                        break
            except BrokenPipeError:
                pass  # ssh ended at once: the rig is off
            finally:
                self.connected = False
                ssh.terminate()

    def read_always(self) -> None:
        """Keep one connection open. Wait 5 s, then up to a minute, before each new one."""
        pause = 5
        while True:
            before = self.heard
            self.read_once()
            pause = 5 if self.heard != before else min(pause * 2, 60)
            time.sleep(pause)

    def age(self) -> float | None:
        """Seconds since the rig spoke last, or None when it never did."""
        return None if self.heard is None else time.monotonic() - self.heard

    def clock(self) -> float:
        """The time on the rig now."""
        return self.rig_time + (self.age() or 0)

    def online(self) -> bool:
        """Whether the rig speaks to us."""
        age = self.age()
        return self.connected and age is not None and age < SILENT

    def why_no_photo(self) -> str:
        """Why the photo button is off, or ""."""
        if not self.online():
            return "there is no connection to the rig"
        if self.run.state() not in ("ended", "stopped"):
            return "a job may be using the rig"
        return ""

    def take_photo(self) -> None:
        """Take one photo and keep it in memory. Only one at a time."""
        if self.why_no_photo() or not self.photo_lock.acquire(blocking=False):
            return
        try:
            got = subprocess.run([*self.command, PHOTO], capture_output=True, timeout=90, stdin=subprocess.DEVNULL)
            if got.returncode == 0 and got.stdout.startswith(b"\xff\xd8"):
                self.photo, self.photo_note = (time.time(), got.stdout), ""
            else:
                self.photo_note = "The photo failed. Another program may be using the Pi camera."
        except subprocess.TimeoutExpired:
            self.photo_note = "The photo took too long."
        finally:
            self.photo_lock.release()


def span(seconds: float) -> str:
    """A length of time in words that fit a phone."""
    s = max(0, int(seconds))
    if s < 60:
        return f"{s} s"
    return f"{s // 60} min" if s < 3600 else f"{s // 3600} h {s % 3600 // 60} min"


def headline(rig: Rig) -> tuple[str, str]:
    """What the rig does now, and a second sentence, "" when there is nothing to add."""
    run = rig.run
    quiet = rig.clock() - run.changed
    if rig.heard is None:
        return "No contact with the rig yet", "The rig may be off, or still starting."
    state = run.state()
    if state == "none":
        return "No job on record", "Work that was not started with this tool does not show here."
    if state == "ended":
        return ending(run)
    if state == "stopped":
        return "The job stopped before its end", "The camera may not be as it was."
    if not rig.online():
        return "A job was active at the last contact", "It goes on without this page, if the rig is on."
    if quiet > QUIET:
        return f"No news from the job for {span(quiet)}", "It may be stuck."
    if case := run.now_running:
        return "Tests are running", "The case below takes much longer than planned." if overdue(rig, case) else ""
    return "A job is running", run.step


def overdue(rig: Rig, case: Event) -> bool:
    """Whether a case runs for more than three times its planned time, and for two minutes at least. Tests that wait for the
    camera keep writing, so ``QUIET`` does not see them."""
    planned: int = rig.run.plan.get(case["id"], {}).get("seconds", 0)
    return bool(planned and rig.clock() - case["t"] > max(3 * planned, 120))


def ending(run: Run) -> tuple[str, str]:
    """How the job ended."""
    end = run.end or {}
    why = "; ".join(x for x in (run.tests.get("problem"), end.get("problem")) if x)
    if left := run.tests.get("left"):
        return "The run ended, but the camera is not as it was", "; ".join(map(str, left))
    if why:
        return "The job ended early" if not run.results else "The run ended early", why
    if not run.tests:
        return "The job ended", "" if end.get("exit") == 0 else f"It failed with exit status {end.get('exit')}."
    strays = f" These files stay on the card: {', '.join(run.tests['strays'])}." if run.tests.get("strays") else ""
    return "The run ended", f"The camera is back as it was.{strays}"


def around(run: Run) -> list[str]:
    """What else to know about the rig."""
    lamp = {None: "", True: "The lamp was turned on for this run.", False: "The lamp did not turn on."}[run.lamp]
    camera = {None: "", True: "The camera is on USB.", False: "No camera is on USB now."}[run.camera]
    return [x for x in (camera, lamp) if x]


def contact(rig: Rig) -> str:
    """The state of the connection, with the age of what is shown."""
    age = rig.age()
    if age is None:
        return "Not connected"
    return f"Connected, updated {span(age)} ago" if rig.online() else f"Connection lost. This is from {span(age)} ago"


def counts(run: Run) -> str:
    """How far the run is."""
    total = run.total()
    return f"Cases done: {len(run.results)}{'' if total is None else f' of {total}'}"


def lines(rig: Rig) -> list[str]:
    """The same as the page, in lines for the terminal."""
    run = rig.run
    out = [": ".join(x for x in headline(rig) if x)]
    if run.started:
        out.append(f"{counts(run)}; " + ", ".join(f"{len(run.of(v))} {word.lower()}" for v, word in VERDICTS.items()))
    if case := run.now_running:
        out.append(f"now: {run.name(case['id'])}, started {span(rig.clock() - case['t'])} ago")
    if rig.online():
        out += around(run)
    for verdict in ("FAIL", "SKIP"):
        out += [f"{VERDICTS[verdict].lower()}: {run.name(r['id'])} {r.get('reason', '')}".rstrip() for r in run.of(verdict)]
    return out


def listed(title: str, rows: Iterable[str], key: str, is_open: bool) -> str:
    """A list that opens and closes, or "" without rows."""
    rows = list(rows)
    if not rows:
        return ""
    mark = " open" if is_open else ""
    return f'<details id="{key}"{mark}><summary>{title} ({len(rows)})</summary><ul>{"".join(rows)}</ul></details>'


def body(rig: Rig) -> str:
    """The page's content. Each value from the rig goes through ``e``."""

    def e(value: object) -> str:
        return html.escape(str(value))

    run = rig.run
    first, second = headline(rig)
    out = [f'<p class="link {"" if rig.online() else "lost"}">{e(contact(rig))}</p>', f"<h1>{e(first)}</h1>"]
    if second:
        out.append(f"<p>{e(second)}</p>")
    if run.title:
        out.append(f'<p class="soft">{e(run.title)}</p>')
    if rig.online():
        out.append(f'<p class="soft">{e(" ".join(around(run)))}</p>')
    if run.started:
        ran = f", for {span(rig.clock() - run.started)}" if run.state() == "running" and rig.online() else ""
        out.append(f"<p><b>{e(counts(run))}</b>{ran}</p>")
        if total := run.total():
            parts = [(v, len(run.of(v)), word.lower()) for v, word in (("PASS", "Passed"), ("FAIL", "Failed"), ("SKIP", "Not run"))]
            told = e(f"{counts(run)}: " + ", ".join(f"{number} {word}" for _, number, word in parts))
            # SVG, because the page's policy allows no style on an element
            out.append(f'<svg class="bar" role="img" aria-label="{told}" viewBox="0 0 {total} 1" preserveAspectRatio="none">')
            at = 0
            for verdict, number, _ in parts:
                out.append(f'<rect class="{verdict}" x="{at}" width="{number}" height="1"/>')
                at += number
            out.append("</svg>")
        out.append("<dl>")
        for verdict, word in (("PASS", "Passed"), ("FAIL", "Failed"), ("SKIP", "Not run")):
            number = len(run.of(verdict))
            out.append(f'<div class="{verdict if number else ""}"><dt>{word}</dt><dd>{number}</dd></div>')
        out.append("</dl>")
        if not run.end:
            out.append('<p class="soft">A pass counts only after the run has ended and put the camera back as it was.</p>')
    if case := run.now_running:
        about = run.plan.get(case["id"], {})
        usual = f", planned {span(about['seconds'])}" if about.get("seconds") else ""
        word = "Last case seen" if run.state() == "stopped" or not rig.online() else "Now"
        out.append(f'<section><h2>{word}</h2><p><b>{e(run.name(case["id"]))}</b><br>{e(about.get("sentence", ""))}</p>')
        out.append(f'<p class="soft">Started {span(rig.clock() - case["t"])} ago{usual}</p></section>')
    for verdict, word in VERDICTS.items():
        rows = []
        for r in run.of(verdict):
            sentence = run.plan.get(r["id"], {}).get("sentence", "")
            if verdict == "PASS":
                why = ""
            else:
                why = f'<span class="why">{e(r.get("reason", ""))}</span>'
            rows.append(
                f'<li><b>{e(run.name(r["id"]))}</b> <span class="soft">{span(r.get("seconds", 0))}</span><br>{e(sentence)}{why}</li>'
            )
        out.append(listed(word, rows, verdict, verdict != "PASS"))
    if run.total() is not None:
        busy = run.now_running["id"] if run.now_running else ""
        left = [c for i, c in run.plan.items() if i not in run.results and i != busy]
        out.append(listed("To go", [f'<li><b>{e(c["name"])}</b><br>{e(c["sentence"])}</li>' for c in left], "TODO", False))
    out.append("<section><h2>The camera's screen</h2>")
    if rig.photo:
        taken = rig.photo[0]
        out.append(f'<div class="photo"><img src="/photo.jpg?{taken}" alt="Photo of the camera\'s screen"></div>')
        out.append(f'<p class="soft">Taken {span(time.time() - taken)} ago</p>')
    why = rig.why_no_photo()
    off = " disabled" if why else ""
    out.append(f'<form method="post" action="/photo"><button{off}>Take a photo</button></form>')
    note = f"Off because {why}." if why else rig.photo_note
    out.append(f'<p class="soft">{e(note)}</p></section>')
    return "\n".join(out)


#: The look of the website and the installer (docs/dev/design-system.md): the fonts and colors of web/packages/ui/src/theme.css.
#: A copy, because this page has no build step.
STYLE = """
@font-face{font-family:Sora;font-weight:800;src:url(/sora.woff2)}
:root{--font-sans:'Helvetica Neue', Arimo, Helvetica, Arial, sans-serif;--font-display:Sora, 'Helvetica Neue', Arimo, sans-serif;
--color-ink:#000;--color-ink-soft:#444;--color-rule:#ccc;--color-track:#ececec;--color-worst:#8f8f8f;--color-like:#a8473f}
body{font:16px/1.5 var(--font-sans);color:var(--color-ink);background:#fff;margin:0;overflow-wrap:anywhere}
header{border-bottom:1px solid var(--color-rule);padding:.8rem 1rem}header b,h1,h2,dd{font-family:var(--font-display);font-weight:800}
header b{font-size:1.25rem;margin-right:.75rem}main,#gone{max-width:46rem;margin:0 auto;padding:1rem}
h1{font-size:1.875rem;line-height:1.2;margin:.5rem 0}h2{font-size:1.25rem;margin:0}p{margin:.4rem 0}
.soft{color:var(--color-ink-soft)}.link{font-size:.875rem}.lost{font-weight:bold}
.lost,.why{border-left:4px solid var(--color-ink);padding-left:.75rem}.why{display:block;margin-top:.25rem}
.bar{display:block;width:100%;height:1rem;background:var(--color-track)}
.bar .PASS,.PASS dt::before{fill:var(--color-ink);background:var(--color-ink)}.bar .FAIL,.FAIL dt::before{fill:var(--color-like);background:var(--color-like)}
.bar .SKIP,.SKIP dt::before{fill:var(--color-worst);background:var(--color-worst)}
.PASS dt::before,.FAIL dt::before,.SKIP dt::before{content:"";display:inline-block;width:.7rem;height:.7rem;margin-right:.4rem}
dl{display:flex;gap:.5rem;margin:1rem 0}dl div{flex:1;border:1px solid var(--color-rule);padding:.5rem .75rem}
dt{color:var(--color-ink-soft);font-size:.875rem}dd{margin:0;font-size:1.6rem}dl .FAIL{border-color:var(--color-ink)}
section,details{border-top:1px solid var(--color-ink);padding:.8rem 0}summary{font-size:1.1rem;font-weight:bold;cursor:pointer}
ul{list-style:none;padding:0;margin:.5rem 0}li{padding:.6rem 0}li+li{border-top:1px solid var(--color-rule)}
button{font:inherit;color:#fff;background:var(--color-ink);border:1px solid var(--color-ink);padding:.75rem 1.5rem;cursor:pointer}
button:hover{color:var(--color-ink);background:#fff}button:disabled{color:var(--color-ink-soft);background:#fff;
border-color:var(--color-rule);cursor:not-allowed}:focus-visible{outline:2px solid var(--color-ink);outline-offset:2px}
.photo{position:relative;aspect-ratio:1612/1000;overflow:hidden}
.photo img{position:absolute;top:50%;left:50%;width:62.03%;transform:translate(-50%,-50%) rotate(90deg)}
"""
#: The font of the titles, when the web workspace is installed. Without it the page uses the next font of the list.
SORA = "web/node_modules/@fontsource/sora/files/sora-latin-800-normal.woff2"
#: Gets the content again every 5 s, and keeps the lists as the reader left them.
SCRIPT = """
let good = Date.now();
setInterval(async () => {
  const main = document.querySelector("main"), gone = document.querySelector("#gone");
  try {
    const answer = await fetch("/now", {signal: AbortSignal.timeout(4000)});
    if (!answer.ok) throw 0;
    const text = await answer.text(), lists = {};
    main.querySelectorAll("details").forEach(d => lists[d.id] = d.open);
    main.innerHTML = text;
    main.querySelectorAll("details").forEach(d => { if (d.id in lists) d.open = lists[d.id]; });
    good = Date.now(); gone.hidden = true;
  } catch {
    gone.hidden = false;
    gone.textContent = "This page's own server does not answer. What you see is " + Math.round((Date.now() - good) / 1000) + " s old.";
  }
}, 5000);
"""


def page(rig: Rig) -> str:
    """The whole document."""
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        '<title>Camera rig</title><link rel="stylesheet" href="/style.css"><script src="/page.js" defer></script>'
        f'<body><header><b>EPM2Mod</b><span class="soft">Camera rig</span></header><p id="gone" class="lost" role="alert" hidden></p><main>{body(rig)}</main></body></html>'
    )


def handler(rig: Rig, hosts: set[str]) -> type[BaseHTTPRequestHandler]:
    """The server's answers. ``hosts``: what the address of the page may be, with the port where it has one."""

    class Page(BaseHTTPRequestHandler):
        """Read only, but for one photo."""

        timeout = 20

        def log_message(self, format: str, *args: Any) -> None:
            """Keep no log of the requests."""

        def answer(self, status: int, kind: str = "text/plain", data: bytes = b"", **headers: str) -> None:
            """Send one answer that no browser keeps and no other page shows."""
            self.send_response(status)
            policy = "default-src 'none'; img-src 'self'; style-src 'self'; font-src 'self'; script-src 'self'; connect-src 'self'; "
            policy += "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
            sent = {
                "Content-Type": f"{kind}; charset=utf-8" if kind.startswith("text/") else kind,
                "Content-Length": str(len(data)),
                "Cache-Control": "no-store",
                "Content-Security-Policy": policy,
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "same-origin",
                "Cross-Origin-Resource-Policy": "same-origin",
                **headers,
            }
            for name, value in sent.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def known(self) -> bool:
            """Whether the address is ours. A page of another site that points its name at this computer has another one."""
            if self.headers.get("Host", "").lower() in hosts:
                return True
            self.answer(403, data=b"This address is not allowed. Start the server with --host NAME to add it.\n")
            return False

        def do_GET(self) -> None:  # noqa: N802
            """The page, its parts and the last photo."""
            if not self.known():
                return
            path = urlsplit(self.path).path
            if path == "/style.css":
                return self.answer(200, "text/css", STYLE.encode())
            if path == "/sora.woff2":
                font = next((f for d in Path(__file__).resolve().parents if (f := d / SORA).is_file()), None)
                return self.answer(200, "font/woff2", font.read_bytes()) if font else self.answer(404)
            if path == "/page.js":
                return self.answer(200, "text/javascript", SCRIPT.encode())
            if path == "/photo.jpg" and rig.photo:
                return self.answer(200, "image/jpeg", rig.photo[1])
            if path not in ("/", "/now"):
                return self.answer(404, data=b"Not found\n")
            with rig.lock:
                text = page(rig) if path == "/" else body(rig)
            self.answer(200, "text/html", text.encode())

        def do_POST(self) -> None:  # noqa: N802
            """Take a photo, when our own page asks."""
            if not self.known():
                return
            if urlsplit(self.headers.get("Origin", "")).netloc.lower() not in hosts:
                return self.answer(403, data=b"Only the page itself can ask for a photo.\n")
            if self.path != "/photo":
                return self.answer(404, data=b"Not found\n")
            rig.take_photo()
            self.answer(303, Location="/")

    return Page


def status(rig: Rig, wait: bool) -> int:
    """Print what the rig does. ``wait``: come back at the end of the job, at a new failure, or when it seems stuck."""
    before: list[int] = []

    def done() -> bool:
        """Whether there is something to say. The second "alive" line comes after the lines of the file."""
        if rig.beats < 2:
            return False
        failed = len(rig.run.of("FAIL"))
        before[:] = before or [failed]
        quiet = rig.clock() - rig.run.changed > QUIET
        case = rig.run.now_running
        late = quiet or bool(case and overdue(rig, case))
        return not wait or rig.run.state() != "running" or failed > before[0] or late

    began = time.monotonic()
    while not done():
        rig.read_once(done)
        if done() or time.monotonic() - (rig.heard or began) > (QUIET if wait else 0):
            break
        time.sleep(10)
    rig.connected = rig.heard is not None and done()
    print("\n".join(lines(rig)))
    return 0 if rig.connected else 1


def main(argv: list[str] | None = None) -> int:
    """Run one command."""
    parser = argparse.ArgumentParser(description="The camera test rig, from a developer's computer.")
    parser.add_argument("--ssh-config", help="the ssh settings with the host epm2rig (default: your own)")
    commanded = parser.add_subparsers(dest="command", required=True)
    commanded.add_parser("sync", help="copy this commit to the rig")
    run = commanded.add_parser("run", help="start the camera tests")
    run.add_argument("build", help="the build on the camera")
    run.add_argument("sha256", help="the sha256 of the file that was flashed")
    run.add_argument("options", nargs=argparse.REMAINDER, help="for pytest, such as --when release --due")
    shown = commanded.add_parser("status", help="what runs, and what passed and failed")
    shown.add_argument("--wait", action="store_true", help="until the job ends, a case fails, or it seems stuck")
    commanded.add_parser("stop", help="stop the tests; they put the camera back first")
    commanded.add_parser("fetch", help="copy the results into this checkout")
    serve = commanded.add_parser("serve", help="a page with the status")
    serve.add_argument("--port", type=int, default=8377)
    serve.add_argument("--host", action="append", default=[], metavar="NAME", help="one more name that the page answers to")
    args = parser.parse_args(argv)
    settings = ["-F", args.ssh_config] if args.ssh_config else []
    alive = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=3"]
    ssh = ["ssh", *settings, *alive]
    rig = Rig([*ssh, "epm2rig"])
    if args.command == "status":
        return status(rig, args.wait)
    if args.command != "serve":
        try:
            if args.command == "run":
                return commands.run(ssh, args.build, args.sha256, args.options)
            return {"sync": commands.sync, "stop": commands.stop, "fetch": commands.fetch}[args.command](ssh)
        except commands.Refused as why:
            print(f"{args.command}: {why}", file=sys.stderr)
            return 1
    threading.Thread(target=rig.read_always, daemon=True).start()
    hosts = {f"127.0.0.1:{args.port}", f"localhost:{args.port}", *(h.lower() for h in args.host)}
    ThreadingHTTPServer(("127.0.0.1", args.port), handler(rig, hosts)).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
