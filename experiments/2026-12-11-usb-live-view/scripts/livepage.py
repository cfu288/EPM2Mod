"""livepage.py [MINUTES] [SIZE]: the live-view test page and the H.264 stream together, for MINUTES (default 15).

The probe form for the cable helper (plain arguments, as livestream.py). It starts the local app's development server
(web/apps/local, `npm run dev`, installing the web packages first when they are missing) on 127.0.0.1:5173, then
`epm2mod camera live --source h264 --profile` on 127.0.0.1:8484, the port the page reads. Open
http://127.0.0.1:5173/?poc=live: it shows the stream, the frames it draws per second, the gaps between them and a
millisecond clock to film beside the stream. The command's --profile lines (every 2 s) give the camera side: peek,
poll, unit gap, decode, encode and put gap. Both stop after MINUTES, or within a second of a file stop-stream
appearing in the folder it runs in, as a Ctrl-C would stop them. SIZE is 640 (640 x 360, default) or 960 (960 x 540).
"""

import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from epm2mod.cli import main

minutes = int(sys.argv[1]) if len(sys.argv) > 1 else 15
size = sys.argv[2] if len(sys.argv) > 2 else "640"
ROOT = Path(__file__).resolve().parents[3]
WEB, NODE = ROOT / "web", ROOT / "tools" / "node.sh"
STOP = "stop-stream"  # in the folder the probe runs in


def stop(_signum: int, _frame: object) -> None:
    raise KeyboardInterrupt


def watch() -> None:
    """Send the stream the alarm as soon as the stop file appears."""
    while not os.path.exists(STOP):
        time.sleep(1)
    os.remove(STOP)
    signal.alarm(1)


if not (WEB / "node_modules").is_dir():
    subprocess.run([str(NODE), "npm", "ci"], cwd=WEB, check=True)
page = subprocess.Popen(
    [str(NODE), "npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173", "--strictPort"],
    cwd=WEB / "apps" / "local",
    start_new_session=True,  # its own process group: npm and vite stop with it
)
print("page: http://127.0.0.1:5173/?poc=live", file=sys.stderr, flush=True)
signal.signal(signal.SIGALRM, stop)
signal.alarm(minutes * 60)
threading.Thread(target=watch, daemon=True).start()
try:
    status = main(["camera", "live", "--source", "h264", "--size", size, "--profile"])
finally:
    os.killpg(page.pid, signal.SIGTERM)
    page.wait(10)
sys.exit(status)
