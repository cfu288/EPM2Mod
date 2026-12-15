"""Camera run: a 180 s webcam session with its own viewer (check W7) and no gap over 0.5 s. macOS, USB mode MTP. No
hands.

    uv run python experiments/2026-12-13-webcam-rebuild/webcam180.py REPORT.json [SECONDS]

It runs `camera webcam` in this process (port 8484), reads its stream with camwebcam.read_stream for the whole run,
saves the report and judges it with camwebcam.verdicts for a run of SECONDS - 30 (default 180). Exit 0 on PASS.
"""

import json
import sys
import threading
from pathlib import Path

from epm2mod import cammovie, camshell, camwebcam, macptp

ROOT = Path(__file__).resolve().parents[2]
out = Path(sys.argv[1])
seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 180.0
allow = camshell.AllowList.load(json.loads((ROOT / "data/cam/allow.json").read_text()))
latest, report, stop = camwebcam.Latest(), camwebcam.Report(), threading.Event()
server = camwebcam.serve(latest, report, 8484)
kept = {}


def open_link():
    """The camera over MTP; its product id into the report."""
    link = macptp.open_mtp(allow)
    report.product = link.product
    return link


counts = {}
viewer = threading.Thread(target=camwebcam.read_stream, args=("http://127.0.0.1:8484/stream.mjpg", stop, counts),
                          daemon=True)
viewer.start()
try:
    camwebcam.run(lambda: cammovie.open_recorder(open_link, print, kept), camwebcam.Decoder(1920), latest, report,
                  threading.Event(), seconds=seconds, say=lambda t: print(t, flush=True))
finally:
    stop.set()
    server.shutdown()
    report.save(out)
results = camwebcam.verdicts(json.loads(out.read_text()), seconds - 30)
for rid, ok, what in results:
    print(f"{rid} {'PASS' if ok else 'FAIL'}: {what}")
print(f"viewer: {counts}")
sys.exit(0 if all(ok for _, ok, _ in results) else 1)
