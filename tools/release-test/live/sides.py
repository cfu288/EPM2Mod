"""The side-effect reads of a USB-live run, and its run file (runfile.py). macOS, USB mode MTP. Research code.

Needs the camera modules of the webcam work (camprim, camrecipes, camwebcam, macptp); run from a checkout that has
them. The run tools (webcam.py, movie.py, app.sh) import it; app.sh calls it as a program:

    uv run python tools/release-test/live/sides.py read PHASE PART.json     # add a start or end read
    uv run python tools/release-test/live/sides.py watch USB.json           # log USB attaches until SIGTERM
    uv run python tools/release-test/live/sides.py finish PART.json OUT.json --plan PLAN --sha256 HEX \
        --port direct|dock --cable TEXT --report REPORT.json --served SERVED.json [--usb USB.json] [--ended TEXT]

A read opens our session only (live 3), reads the shutter count and settings table (the snapshot lines), battery,
temperature, card files, free space, build label and the decoded Debug Log, and ends the session.
"""

import json
import platform
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from epm2mod import camprim, camrecipes, camshell, camwebcam, macptp
from epm2mod.camlink import END_SESSION

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
import runfile  # noqa: E402

ALLOW = camshell.AllowList.load(json.loads((ROOT / "data/cam/allow.json").read_text()))
EPM2_ID = re.compile(r"E-PM2@\w+\s+<class \w+, id (0x[0-9a-f]+)")


def debug_log(link, handles):
    """The decoded events of the card's EPM2LOG.BIN (``epm2mod log decode``), or [] when there is none."""
    found = [(h, i) for h, i in handles if i.name.upper() == "EPM2LOG.BIN"]
    if not found:
        return []
    handle, info = found[0]
    with tempfile.NamedTemporaryFile(suffix=".BIN") as fh:
        fh.write(camprim.read_object(link, handle, info.size))
        fh.flush()
        done = subprocess.run(["uv", "run", "--no-sync", "epm2mod", "log", "decode", fh.name, "--json"],
                              capture_output=True, text=True, check=True)
    return json.loads(done.stdout)["events"]


def read(link, phase, at):
    """One camera read of every side effect (runfile.py ``reads``)."""
    camprim.live(link, 3)  # our session only: nothing starts shooting
    try:
        snap = camshell.take_snapshot(lambda line: camprim.shell(link, line), ALLOW)
        cam = camrecipes.Cam(link, say=lambda text: None)
        battery = camrecipes.read_battery(cam)
        t = camrecipes.read_temperature(cam)
        handles = [(h, camprim.object_info(link, h)) for h in sorted(camprim.object_handles(link))]
        return {
            "phase": phase,
            "at": round(at, 1),
            "shutter": snap["counters"]["RELEASE"],
            "settings": snap["settings"],
            "battery": {"level": battery.level, "vbat16": battery.vbat16, "vbat8": battery.vbat8},
            "temperature": {"body": t.body, "sensor": t.sensor, "level": t.level, "state": t.state, "warn": t.warn,
                            "lock": t.lock},
            "card": {i.name: i.size for _, i in handles if not i.folder},
            "free": camprim.free_bytes(link),
            "label": camwebcam.firmware_label(lambda address, n: camprim.peek(link, address, n)),
            "log": debug_log(link, handles),
        }
    finally:
        camprim.live(link, END_SESSION)


def read_now(phase, at):
    """Open the camera, read it, close it."""
    link = macptp.open_mtp(ALLOW)
    try:
        return read(link, phase, at)
    finally:
        link.close()


class UsbWatch(threading.Thread):
    """Polls the Mac's USB registry (``ioreg``) every second; each new registry id of an E-PM2 is an attach, each id
    gone a detach. shortcut: a replug shorter than the poll is missed; read IOKit notifications if one ever is."""

    def __init__(self):
        super().__init__(daemon=True)
        self.began, self.events, self.stop = time.monotonic(), [], threading.Event()

    def ids(self):
        out = subprocess.run(["ioreg", "-p", "IOUSB", "-w0"], capture_output=True, text=True).stdout
        return set(EPM2_ID.findall(out))

    def run(self):
        seen = self.ids()
        while not self.stop.wait(1.0):
            now = self.ids()
            at = round(time.monotonic() - self.began, 1)
            self.events += [{"at": at, "event": "detach", "id": i} for i in sorted(seen - now)]
            self.events += [{"at": at, "event": "attach", "id": i} for i in sorted(now - seen)]
            seen = now


def setup(port, cable):
    """The run's setup: the Mac's model and macOS version (measured), its port and cable (stated)."""
    model = subprocess.run(["sysctl", "-n", "hw.model"], capture_output=True, text=True).stdout.strip()
    return {"mac": "%s, macOS %s" % (model, platform.mac_ver()[0]), "port": port, "cable": cable}


def write(out, **doc):
    """Seal the run file and write it."""
    doc = runfile.seal(dict(doc, schema=runfile.SCHEMA, started=time.strftime("%Y-%m-%dT%H:%M:%S%z")))
    Path(out).write_text(json.dumps(doc, indent=1) + "\n")
    print("run file: %s (sha256 %s)" % (out, doc["sha256"]))


def stream_of(report):
    """The run file's ``stream`` and ``live_view_s`` from a camwebcam report."""
    served = [row[2] for row in report.get("frames", [])]
    span = served[-1] - served[0] if len(served) > 1 else 0.0
    return {"served": served, "width": report.get("width"), "height": report.get("height")}, span


def main(argv):
    """The program form, for app.sh."""
    if argv[:1] == ["read"] and len(argv) == 3:
        part = Path(argv[2])
        doc = json.loads(part.read_text()) if part.exists() else {"reads": [], "began": time.time()}
        doc["reads"].append(read_now(argv[1], time.time() - doc["began"]))
        part.write_text(json.dumps(doc) + "\n")
        return 0
    if argv[:1] == ["watch"] and len(argv) == 2:
        watch = UsbWatch()
        signal.signal(signal.SIGTERM, lambda *_: watch.stop.set())
        watch.start()
        watch.join()
        Path(argv[1]).write_text(json.dumps(watch.events) + "\n")
        return 0
    if argv[:1] == ["finish"] and len(argv) >= 3:
        opts = dict(zip(argv[3::2], argv[4::2]))
        part = json.loads(Path(argv[1]).read_text())
        report = json.loads(Path(opts["--report"]).read_text())
        reader = json.loads(Path(opts["--served"]).read_text())  # what OBS's address served: times, frame size
        usb = json.loads(Path(opts["--usb"]).read_text()) if "--usb" in opts else []
        ended = opts.get("--ended") or ("clean" if report.get("ended") == "stopped" else report.get("ended", "?"))
        times = reader["served"]
        write(argv[2], kind="app", plan=opts["--plan"], build_sha256=opts["--sha256"],
              setup=setup(opts["--port"], opts["--cable"]), ended=ended, reads=part["reads"],
              samples=report.get("samples", []), usb=usb,
              live_view_s=times[-1] - times[0] if len(times) > 1 else 0.0, stream=reader)
        return 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
