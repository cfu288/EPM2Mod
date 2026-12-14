"""Serve one JPEG at 30 fps on http://127.0.0.1:PORT/stream.mjpg, in the wire format of camwebcam.send_mjpeg.

The reader check reads it in place of a camera:
    /usr/bin/python3 fake-stream.py JPEG SECONDS [PORT]
It runs on Apple's Python 3.9 because on macOS 15 another process could not connect to a server of a non-Apple
Python, with curl as the client (GitHub's runner and the owner's Mac, 2026-12-13). camwebcam needs Python 3.10.
"""

import http.server
import sys
import threading
import time

BOUNDARY = "epm2frame"  # camwebcam.BOUNDARY
JPEG = open(sys.argv[1], "rb").read()
PART = f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\nContent-Length: {len(JPEG)}\r\n\r\n".encode() + JPEG + b"\r\n"


class Handler(http.server.BaseHTTPRequestHandler):
    """One client: the response head of camwebcam.send_mjpeg, then a part every 1/30 s."""

    def log_message(self, format: str, *args: object) -> None:
        """Print nothing per request."""

    def do_GET(self) -> None:
        """Serve the stream."""
        self.send_response(200)
        self.send_header("Content-Type", f"multipart/x-mixed-replace; boundary={BOUNDARY}")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        due = time.monotonic()
        try:
            while True:
                self.wfile.write(PART)
                due += 1 / 30
                time.sleep(max(0.0, due - time.monotonic()))
        except OSError:
            pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[3]) if len(sys.argv) > 3 else 8484), Handler)
server.daemon_threads = True
threading.Thread(target=server.serve_forever, daemon=True).start()
time.sleep(float(sys.argv[2]))
