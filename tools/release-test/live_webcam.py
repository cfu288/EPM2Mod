"""Run kind webcam: a webcam session of SECONDS with its own viewer, and its run file. macOS, USB mode MTP. No hands.

    uv run python tools/release-test/live_webcam.py OUT.json PLAN SECONDS --sha256 HEX --port direct|dock --cable TEXT

PLAN is webcam-1h (3,600 s, during development) or webcam-4h (14,400 s, once when the build is pinned), from
expected.json "live". Before: the camera has the webcam build and is plugged in (camera off, cable in, camera on) in
USB mode MTP. It reads every side effect (sides.read), runs `camera webcam` in this process (port 8484) with a viewer
reading its stream, keeps the session's report (its temperature and battery snapshots, each with its trigger), reads every side effect
again, and writes OUT.json. It prints no verdict: `release_check.py --live OUT.json HEX` decides. Research code.
"""

import json
import sys
import threading
import time

import live_sides as sides
from epm2mod import cammovie, camwebcam, macptp

out, plan, seconds = sys.argv[1], sys.argv[2], float(sys.argv[3])
opts = dict(zip(sys.argv[4::2], sys.argv[5::2]))
began = time.monotonic()
start = sides.read_now("start", 0.0)
watch = sides.UsbWatch()
watch.start()
latest, report, stop = camwebcam.Latest(), camwebcam.Report(), threading.Event()
server = camwebcam.serve(latest, report, 8484)
kept, counts, ended = {}, {}, "clean"


def open_link():
    """The camera over MTP; its product id into the report."""
    link = macptp.open_mtp(sides.ALLOW)
    report.product = link.product
    return link


viewer = threading.Thread(target=camwebcam.read_stream, args=("http://127.0.0.1:8484/stream.mjpg", stop, counts),
                          daemon=True)
viewer.start()
try:
    camwebcam.run(lambda: cammovie.open_recorder(open_link, print, kept), camwebcam.Decoder(1920), latest, report,
                  threading.Event(), seconds=seconds, say=lambda t: print(t, flush=True))
except Exception as error:  # the run file records why the session ended; HEAT fails it
    ended = "%s: %s" % (type(error).__name__, error)
finally:
    stop.set()
    server.shutdown()
if ended == "clean" and report.ended != "stopped":
    ended = report.ended or "no end"
watch.stop.set()
end = sides.read_now("end", time.monotonic() - began)
stream, span = sides.stream_of(report.__dict__)
served = stream["served"]
# the stream is a heavy phase (expected.json "snapshots" "phases"): its snapshots carry its name
phases = [{"name": "stream", "from": served[0], "to": served[-1]}] if served else []
for row in report.samples:
    if served and served[0] <= row["at"] <= served[-1]:
        row["phase"] = "stream"
sides.write(out, kind="webcam", plan=plan, build_sha256=opts["--sha256"], setup=sides.setup(opts["--port"], opts["--cable"]),
            ended=ended, reads=[start, end], samples=report.samples, usb=watch.events, live_view_s=span, stream=stream, phases=phases,
            viewer=counts)
