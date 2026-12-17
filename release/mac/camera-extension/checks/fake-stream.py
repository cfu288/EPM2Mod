"""Serve one JPEG at 30 fps on http://127.0.0.1:PORT/stream.mjpg, in the wire format of camwebcam.send_mjpeg; or,
given a .units file (reader-check make-h264) or a recorded Annex B .h264 file (the camera's encoder output, split at
its access unit delimiters, not mirrored), its H.264 access units at 30 fps over and over, in the wire format of
camwebcam.send_h264.

The reader check reads it in place of a camera:
    /usr/bin/python3 fake-stream.py JPEG|UNITS SECONDS [PORT]
It runs on Apple's Python 3.9 because on macOS 15 another process could not connect to a server of a non-Apple
Python, with curl as the client (GitHub's runner and the owner's Mac, 2026-12-13). camwebcam needs Python 3.10.
"""

import http.server
import re
import sys
import threading
import time

BOUNDARY = "epm2frame"  # camwebcam.BOUNDARY
DATA = open(sys.argv[1], "rb").read()
if sys.argv[1].endswith(".units"):
    PARTS, at = [], 0
    while at < len(DATA):  # each unit: length (4 bytes, big-endian), flags, unit
        size = int.from_bytes(DATA[at : at + 4], "big")
        PARTS.append(DATA[at : at + 5 + size])
        at += 5 + size
    TYPE = "application/octet-stream"
elif sys.argv[1].endswith(".h264"):
    starts = [m.start() for m in re.finditer(b"\x00\x00\x00\x01\x09", DATA)] + [len(DATA)]
    PARTS = [(b - a).to_bytes(4, "big") + b"\x00" + DATA[a:b] for a, b in zip(starts, starts[1:])]
    TYPE = "application/octet-stream"
else:
    PARTS = [f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\nContent-Length: {len(DATA)}\r\n\r\n".encode() + DATA + b"\r\n"]
    TYPE = f"multipart/x-mixed-replace; boundary={BOUNDARY}"


class Handler(http.server.BaseHTTPRequestHandler):
    """One client: the response head of camwebcam.send_mjpeg or send_h264, then a part every 1/30 s."""

    def log_message(self, format: str, *args: object) -> None:
        """Print nothing per request."""

    def do_GET(self) -> None:
        """Serve the stream."""
        self.send_response(200)
        self.send_header("Content-Type", TYPE)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        due = time.monotonic()
        try:
            sent = 0  # each client from the first unit, a keyframe
            while True:
                self.wfile.write(PARTS[sent % len(PARTS)])
                sent += 1
                due += 1 / 30
                time.sleep(max(0.0, due - time.monotonic()))
        except OSError:
            pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[3]) if len(sys.argv) > 3 else 8484), Handler)
server.daemon_threads = True
threading.Thread(target=server.serve_forever, daemon=True).start()
time.sleep(float(sys.argv[2]))
