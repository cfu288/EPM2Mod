"""Serve the built app page with a webcam whose state the screenshot script sets: POST /state {"status", "error"}.

    uv run python experiments/2026-12-13-webcam-rebuild/shots/fakeapp.py PORT
"""

import io
import json
import sys
import threading

from PIL import Image, ImageDraw

from epm2mod import camwebcam, serve
from epm2mod.paths import RepoPaths
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class FakeWebcam:
    """The parts of camwebcam.Controller the server uses; the state is set from outside."""

    def __init__(self):
        self.latest, self.report = camwebcam.Latest(), camwebcam.Report()
        self.status, self.error = "idle", ""
        img = Image.new("RGB", (1280, 720), (70, 90, 110))
        ImageDraw.Draw(img).ellipse((500, 220, 780, 500), fill=(220, 190, 150))
        out = io.BytesIO()
        img.save(out, "JPEG")
        self.jpeg = out.getvalue()
        threading.Thread(target=self._feed, daemon=True).start()

    def _feed(self):
        while True:
            self.latest.put(self.jpeg)
            threading.Event().wait(0.2)

    def start(self, width=1280):
        self.status = "streaming"

    def stop(self):
        self.status = "stopped"

    def state(self):
        return {"status": self.status, "error": self.error, "width": 1280, "fps": 29.9 if self.status == "streaming" else 0}


webcam = FakeWebcam()
app = serve.App(RepoPaths(ROOT), list_cards=lambda: [], webcam=webcam)
app.token = "shots"
httpd = serve.server(app, int(sys.argv[1]))
original = httpd.RequestHandlerClass.do_POST


def do_post(handler):
    if handler.path == "/state":
        body = json.loads(handler.rfile.read(int(handler.headers["Content-Length"])))
        webcam.status, webcam.error = body["status"], body.get("error", "")
        handler._json(200, {"ok": True})
        return
    original(handler)


httpd.RequestHandlerClass.do_POST = do_post
print("ready", flush=True)
httpd.serve_forever()
