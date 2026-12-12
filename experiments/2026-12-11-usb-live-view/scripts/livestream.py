"""livestream.py [MINUTES] [PORT] [SIZE]: serve `epm2mod camera live --source h264` for MINUTES (default 15) on
127.0.0.1:PORT (8765), SIZE 640 (640 x 360, default) or 960 (960 x 540): the movie stream, recorded to the card meanwhile.

The probe form of the live stream for the cable helper, which waits for each request to end: the stream stops by
itself after MINUTES, or within a second of a file stop-stream appearing in the folder it runs in, as a Ctrl-C would stop it.
"""

import os
import signal
import sys
import threading
import time

from epm2mod.cli import main

minutes = int(sys.argv[1]) if len(sys.argv) > 1 else 15
port = sys.argv[2] if len(sys.argv) > 2 else "8765"
size = sys.argv[3] if len(sys.argv) > 3 else "640"


def stop(_signum: int, _frame: object) -> None:
    raise KeyboardInterrupt


STOP = "stop-stream"  # in the folder the stream runs in


def watch() -> None:
    """Send the stream the alarm as soon as the stop file appears."""
    while not os.path.exists(STOP):
        time.sleep(1)
    os.remove(STOP)
    signal.alarm(1)


signal.signal(signal.SIGALRM, stop)
signal.alarm(minutes * 60)
threading.Thread(target=watch, daemon=True).start()
sys.exit(main(["camera", "live", "--source", "h264", "--size", size, "--port", port]))
