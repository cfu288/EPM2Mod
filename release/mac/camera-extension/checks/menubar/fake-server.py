"""An EPM2Mod server for menubar-check (Apple's Python 3.9, standard library only).

It writes the address line to start.log as `epm2mod serve` does, takes the stream's port (8484; the menu bar app must
have freed it), answers GET and POST /api/webcam, and records each POST with whether it carried the token and the
menu bar app's header. After a stop or POST /api/quit it ends, as a background server ends when its session is
over. It answers the tethering calls the same way, and `--tether FOLDER --only KIND` starts a run as the server does; the
file tether-state in the records folder holds the JSON fields to change in the run. While the file start-error is in the records folder, a start fails with its text as the error, and the error
stays after the stop.
"""

import json
import os
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

SUPPORT = os.environ["EPM2MOD_SUPPORT"]
RECORD = os.environ["EPM2MOD_RECORD"]
TOKEN = "fake-token"
state = {"status": "idle", "error": "", "problem": "", "width": 1920, "mirror": False, "user": "", "tether": None}


def tether_start(folder, only):
    """A run that is connected at once; one at a time."""
    state.update(user="tether", tether={"status": "connected", "folder": folder, "only": only, "photos": 0})


if "--tether" in sys.argv:
    tether_start(sys.argv[sys.argv.index("--tether") + 1], sys.argv[sys.argv.index("--only") + 1])


def record(line):
    """Append one line to the calls record."""
    with open(os.path.join(RECORD, "calls"), "a") as out:
        out.write(line + "\n")


stream = socket.socket()
# as the server's ThreadingHTTPServer does: the knocks' closed connections may still wait on the port
stream.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try:
    stream.bind(("127.0.0.1", int(os.environ.get("MENUBAR_CHECK_PORT", "8484"))))
    stream.listen()
    record("stream port: bound")
except OSError as error:
    record(f"stream port: {error}")


class Handler(BaseHTTPRequestHandler):
    """The webcam's and tethering's calls only."""

    def log_message(self, *args):
        pass

    def answer(self, code=200, body=None):
        change = os.path.join(RECORD, "tether-state")
        if state["tether"] is not None and os.path.exists(change):
            with open(change) as text:
                state["tether"].update(json.load(text))
        body = json.dumps(state if body is None else body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.answer()

    def do_POST(self):
        if self.path == "/api/quit":
            record(f"POST quit token={str(self.headers.get('X-EPM2-Token') == TOKEN).lower()}")
            self.answer()
            threading.Thread(target=end, daemon=True).start()
            return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
        token = self.headers.get("X-EPM2-Token") == TOKEN
        menubar = self.headers.get("X-EPM2-Client") == "menubar"
        marks = f"token={str(token).lower()} menubar={str(menubar).lower()}"
        if self.path.startswith("/api/tether/"):
            self.tether(self.path.rsplit("/", 1)[1], body, marks)
            return
        extra = body.get("width", "") if "on" not in body else f"on={str(body['on']).lower()}"
        record(f"POST {body.get('action')} {extra} {marks}".replace("  ", " "))
        failure = os.path.join(RECORD, "start-error")
        if body.get("action") == "start" and os.path.exists(failure):
            with open(failure) as text:
                state.update(status="error", error=text.read().strip())
        elif body.get("action") == "start":
            state.update(status="streaming", width=body.get("width", 1920), user="webcam")
        elif body.get("action") == "mirror":
            state["mirror"] = body.get("on") is True
        elif body.get("action") == "size":
            state["width"] = body.get("width")
        elif body.get("action") == "stop":
            if state["status"] != "error":
                state["status"] = "stopped"
            state["user"] = ""
            threading.Thread(target=end, daemon=True).start()
        self.answer()


    def tether(self, action, body, marks):
        """The tethering calls, as serve.py answers them."""
        record(" ".join(filter(None, ["POST", "tether", action, body.get("folder"), body.get("only"), marks])))
        run = state["tether"]
        going = run is not None and run["status"] in ("waiting", "connected", "reconnecting")
        if action == "start" and (going or state["user"] == "webcam"):
            self.answer(400, {"error": "the camera is in use: stop the other one first"})
        elif action == "start":
            tether_start(body["folder"], body["only"])
            self.answer(202, state["tether"])
        elif action == "shoot":
            run["photos"] += 1
            self.answer(200, run)
        else:
            if going:
                run["status"] = "stopped"
            else:
                state["tether"] = None
            state["user"] = ""
            self.answer(200, {})
            threading.Thread(target=end, daemon=True).start()


def end():
    """Stop as a background server does after its session: the pid file goes, then the process."""
    time.sleep(1)
    os.remove(os.path.join(SUPPORT, "server.pid"))
    os._exit(0)


server = HTTPServer(("127.0.0.1", 0), Handler)
with open(os.path.join(SUPPORT, "start.log"), "w") as log:
    log.write(f"EPM2Mod is open in your browser: http://127.0.0.1:{server.server_port}/#token={TOKEN}\n")
server.serve_forever()
