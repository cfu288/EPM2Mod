#!/usr/bin/env python3
"""Shows what the camera test rig does: a page for the browser, and the same in the terminal.

    python tools/rig.py serve  [--ssh-config FILE] [--port 8377] [--host NAME]
    python tools/rig.py status [--ssh-config FILE]

It reads the run file of the test run over one SSH connection to the host ``epm2rig``, which ``--ssh-config`` describes. It never
opens the camera. The page is for this computer only (127.0.0.1). ``--host`` allows one more name in the address, for a proxy on
this computer such as ``tailscale serve``. For developers with a rig: it is not part of the package.

A run file has one JSON object per line, each with "t" (the time) and "e":

    {"e": "plan", "title", "cases": [{"id", "name", "sentence", "seconds"}]}
    {"e": "start", "id"}
    {"e": "case", "id", "verdict": "PASS" | "FAIL" | "SKIP", "reason", "seconds"}
    {"e": "end", "left": [what the session did not put back]}

The run holds a lock on its file when its first line has "lock": true. ``rig/watch.py`` sends the lines and adds "alive" lines.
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
from waitlog import WaitLog  # noqa: E402

Event = dict[str, Any]
RUN_FILES = "waitlog/*.jsonl"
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
        self.locks = False
        self.held = False
        self.changed = 0.0

    def apply(self, event: Event) -> None:
        """Take one event. An unknown one changes nothing."""
        kind = event.get("e")
        self.locks = self.locks or event.get("lock") is True
        if kind == "alive":
            self.held, self.changed = event.get("held", False), event.get("changed", 0.0)
        elif kind == "plan":
            self.title = event.get("title", "")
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
        """``none``, ``loading``, ``running``, ``ended``, or ``stopped``: it ended without saying so."""
        if not self.file:
            return "none"
        if self.end:
            return "ended"
        if self.locks and not self.held:
            return "stopped"
        return "running" if self.started else "loading"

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

    def __init__(self, command: list[str], plan: Event | None = None) -> None:
        """``command`` starts ssh; the words of the program on the rig come after it."""
        self.command = command
        self.lock = threading.Lock()
        self.run = Run()
        self.adapter = WaitLog(plan or {})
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
                # a file with "e" is in the format above
                for e in [event] if "e" in event else self.adapter.events(event):
                    self.run.apply(e)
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
            self.adapter = WaitLog(self.adapter.plan)
            for e in self.adapter.opening(event["file"]):
                self.run.apply(e)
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
        if self.run.state() != "ended":
            return "a test run may be using the rig"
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
    run, now = rig.run, rig.clock()
    quiet = now - run.changed
    if rig.heard is None:
        return "No contact with the rig yet", "The rig may be off, or still starting."
    state = run.state()
    if state == "none":
        return "No test run on record", "Other work on the rig does not show here."
    if state == "ended":
        left = run.end.get("left") if run.end else None
        if left is None:
            return "The run ended", "It did not say whether the camera is back as it was."
        if left:
            return "The run ended, but the camera is not as it was", "; ".join(map(str, left))
        return "The run ended", "The camera is back as it was."
    if state == "stopped":
        return "The run stopped before its end", "The cases that are left did not run."
    if not rig.online():
        return "A run was active at the last contact", "It goes on without this page, if the rig is on."
    if quiet > QUIET:
        return f"No news from the run for {span(quiet)}", "It may have ended, or it may be stuck."
    if state == "loading":
        return "Loading the tests", "The first case starts after that. It can take 10 minutes."
    if not run.now_running and len(run.results) == run.total():
        return "Every case has a result", "The record of this run does not say when it ends."
    late = run.now_running and overdue(rig, run.now_running)
    return "Tests are running", "The case below takes much longer than planned." if late else ""


def overdue(rig: Rig, case: Event) -> bool:
    """Whether a case runs for more than three times its planned time, and for two minutes at least. Tests that wait for the
    camera keep writing, so ``QUIET`` does not see them."""
    planned: int = rig.run.plan.get(case["id"], {}).get("seconds", 0)
    return bool(planned and rig.clock() - case["t"] > max(3 * planned, 120))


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


def status(rig: Rig) -> list[str]:
    """The same as the page, in lines for the terminal."""
    run = rig.run
    out = [" ".join(x for x in headline(rig) if x)]
    if run.started:
        out.append(f"{counts(run)}; " + ", ".join(f"{len(run.of(v))} {word.lower()}" for v, word in VERDICTS.items()))
    if case := run.now_running:
        out.append(f"now: {run.name(case['id'])}, started {span(rig.clock() - case['t'])} ago")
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
    if run.started:
        ran = f", for {span(rig.clock() - run.started)}" if run.state() == "running" and rig.online() else ""
        out.append(f"<p><b>{e(counts(run))}</b>{ran}</p><dl>")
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
                why = f'<br><span class="why">{e(r.get("reason") or "No reason recorded for this run")}</span>'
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


STYLE = """
:root{color-scheme:light dark;--soft:light-dark(#555,#aaa);--line:light-dark(#d5d5d5,#444);--bad:light-dark(#b00020,#ff8a80);
--good:light-dark(#14692c,#7ddc93)}
body{font:16px/1.5 system-ui,sans-serif;max-width:46rem;margin:0 auto;padding:1rem;overflow-wrap:anywhere}
h1{font-size:1.5rem;line-height:1.25;margin:.5rem 0}h2{font-size:1.1rem;margin:0}p{margin:.4rem 0}
.soft{color:var(--soft)}.link{color:var(--good)}.lost,.why{color:var(--bad)}.lost{font-weight:bold}
dl{display:flex;gap:.5rem;margin:1rem 0}dl div{flex:1;border:1px solid var(--line);border-radius:.5rem;padding:.5rem}
dt{color:var(--soft)}dd{margin:0;font-size:1.6rem;font-weight:bold}.FAIL dd{color:var(--bad)}.PASS dd{color:var(--good)}
section,details{border-top:1px solid var(--line);padding:.8rem 0}summary{font-size:1.1rem;font-weight:bold;cursor:pointer}
ul{list-style:none;padding:0;margin:.5rem 0}li{padding:.4rem 0}button{font:inherit;padding:.6rem 1rem}
.photo{position:relative;aspect-ratio:1612/1000;overflow:hidden}
.photo img{position:absolute;top:50%;left:50%;width:62.03%;transform:translate(-50%,-50%) rotate(90deg)}
"""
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
        f'<body><p id="gone" class="lost" role="alert" hidden></p><main>{body(rig)}</main></body></html>'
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
            policy = "default-src 'none'; img-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; "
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


def main(argv: list[str] | None = None) -> int:
    """Run one command."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("command", choices=["serve", "status"])
    parser.add_argument("--ssh-config", help="the ssh settings with the host epm2rig (default: your own)")
    parser.add_argument("--plan", type=Path, help="the case list of a run whose file does not have it")
    parser.add_argument("--port", type=int, default=8377)
    parser.add_argument("--host", action="append", default=[], metavar="NAME", help="one more name that the page answers to")
    args = parser.parse_args(argv)
    settings = ["-F", args.ssh_config] if args.ssh_config else []
    alive = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=3"]
    rig = Rig(["ssh", *settings, *alive, "epm2rig"], json.loads(args.plan.read_text()) if args.plan else None)
    if args.command == "status":
        # the first "alive" line names the file, the second one comes after its lines
        rig.read_once(lambda: rig.beats == 2)
        print("\n".join(status(rig)))
        return 0 if rig.heard is not None else 1
    threading.Thread(target=rig.read_always, daemon=True).start()
    hosts = {f"127.0.0.1:{args.port}", f"localhost:{args.port}", *(h.lower() for h in args.host)}
    ThreadingHTTPServer(("127.0.0.1", args.port), handler(rig, hosts)).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
