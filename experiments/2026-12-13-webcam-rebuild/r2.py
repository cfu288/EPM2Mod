"""Camera run R2 of DESIGN.md section 5: recovery and normal movies (W6, W10, W13). macOS, USB mode MTP, agent.

    uv run python experiments/2026-12-13-webcam-rebuild/r2.py OUT.json

It prints each hand step, waits for Enter and notes the time. It writes the session report and the verdicts into
OUT.json and exits 1 if one fails.
"""

import json
import sys
import threading
import time
from pathlib import Path

from epm2mod import cammovie, camprim, camshell, camwebcam, macptp

ROOT = Path(__file__).resolve().parents[2]
allow = camshell.AllowList.load(json.loads((ROOT / "data/cam/allow.json").read_text()))
out = {"steps": []}
kept = {}  # the user's Debug Log value, across every session of the run
began = time.monotonic()


def step(text):
    """Print a hand step, wait for Enter, note when."""
    input(f"\n>>> {text}\n    Press Enter when done. ")
    out["steps"].append((time.monotonic() - began, text))
    return time.monotonic() - began


def session():
    """Start a webcam session in a thread; return (stop event, thread, report)."""
    stop, report = threading.Event(), camwebcam.Report()
    say = lambda text: print(text, file=sys.stderr, flush=True)  # noqa: E731
    thread = threading.Thread(
        target=camwebcam.run,
        args=(
            lambda: cammovie.open_recorder(lambda: macptp.open_mtp(allow), say, kept),
            camwebcam.Decoder(640),
            camwebcam.Latest(),
            report,
            stop,
        ),
        kwargs={"say": say},
        daemon=True,
    )
    thread.start()
    return stop, thread, report


def served_after(report, at, within):
    """True if a frame was served between ``at`` and ``at + within`` (report times are from the session start)."""
    return any(at < row[2] <= at + within for row in report.frames)


def movies():
    """The card's MOV files over MTP: name -> size."""
    link = macptp.open_mtp(allow)
    try:
        infos = [camprim.object_info(link, h) for h in camprim.object_handles(link)]
    finally:
        link.close()
    return {i.name: i.size for i in infos if i.name.upper().endswith(".MOV")}


step("Switch the camera off, plug the cable in, switch the camera on.")
stop, thread, report = session()
start = time.monotonic()
time.sleep(15)
t0 = time.monotonic() - start
step("Press the shutter button fully once.")
pressed = time.monotonic() - start
time.sleep(10)
window = [row[2] for row in report.frames if row[2] >= t0]
gap13 = max((b - a for a, b in zip(window, window[1:])), default=99.0)
w13 = gap13 <= 5.0 and served_after(report, pressed, 10.0)
step("Pull the cable. Switch the camera off, plug the cable in, switch it on.")
time.sleep(25)
w10 = bool(report.reconnects) and served_after(report, report.reconnects[-1][1], 20.0)
stop.set()
thread.join()
before = movies()

step("Pull the cable. Press the movie button, wait 10 s, press it again.")
step("Switch the camera off, plug the cable in, switch it on.")
stop, thread, _ = session()
time.sleep(15)
step("Pull the cable. Press the movie button, wait 10 s, press it again.")
step("Switch the camera off, plug the cable in, switch it on.")
time.sleep(15)
stop.set()
thread.join()
stop, thread, _ = session()
time.sleep(15)
step(
    "Pull the battery and the cable. Put the battery back, switch the camera on, press the movie button, wait "
    "10 s, press it again."
)
step("Switch the camera off, plug the cable in, switch it on.")
time.sleep(15)
stop.set()
thread.join()
after = movies()
new = {n: s for n, s in after.items() if n not in before}
w6 = len([s for s in new.values() if s > 1_000_000]) >= 3

out.update(
    report=report.__dict__,
    movies_new=new,
    verdicts=[("W6", w6, f"new MOV files {new}"), ("W10", w10, f"reconnects {report.reconnects}"),
              ("W13", w13, f"longest gap around the shutter press {gap13:.2f} s")],
)
Path(sys.argv[1]).write_text(json.dumps(out, indent=1) + "\n")
for rid, ok, what in out["verdicts"]:
    print(f"{rid} {'PASS' if ok else 'FAIL'}: {what}")
sys.exit(0 if w6 and w10 and w13 else 1)
