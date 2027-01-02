"""Runs on the rig's Raspberry Pi: print the newest run file as it grows, until the SSH connection ends.

    python3 - 'PATTERN' [POSITION] < watch.py

PATTERN is relative to the home folder. A run file has one JSON object per line. Before the lines of a file, and again
every few seconds, comes a line of our own: {"e": "alive", "file", "position", "size", "changed", "now", "held", "camera"}.
``held`` says whether a program has the file's lock, and ``camera`` whether an Olympus camera is on USB. POSITION, from an earlier "alive" line, goes on from there.

It only reads, and it has the lowest priority, so the run keeps the processor.
"""

import fcntl
import glob
import json
import os
import sys
import time

BEAT = 10.0


def newest(pattern):
    """The path of the run file that changed last, or None."""
    found = glob.glob(os.path.expanduser("~/" + pattern))
    return max(found, key=os.path.getmtime, default=None)


def held(file):
    """Whether another program has the lock of an open file. A program that ends, also by a crash, loses it."""
    try:
        fcntl.flock(file, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except OSError:
        return True
    fcntl.flock(file, fcntl.LOCK_UN)
    return False


def on_usb():
    """Whether an Olympus camera is on USB. The system knows it, so nothing opens the camera."""
    for path in glob.glob("/sys/bus/usb/devices/*/idVendor"):
        try:
            with open(path) as vendor:
                if vendor.read().strip() == "07b4":
                    return True
        except OSError:
            pass  # unplugged at this moment
    return False


def watch(pattern, position="", out=sys.stdout.buffer, beats=None):
    """Write the lines and the beats to ``out``. It ends after ``beats`` beats."""
    known, _, start = position.partition(":")
    name, file, offset, due = None, None, 0, 0.0
    while beats is None or beats > 0:
        path = newest(pattern)
        number = str(os.stat(path).st_ino) if path else ""
        if number != name or (file and os.fstat(file.fileno()).st_size < offset):
            offset = int(start) if name is None and number == known and start else 0
            file, name = open(path, "rb") if path else None, number
            if file and os.fstat(file.fileno()).st_size < offset:
                offset = 0
            beat(file, name, offset, out)  # which file the lines below are from
            due = 0.0
        if file:
            file.seek(offset)
            for line in file:
                if not line.endswith(b"\n"):
                    break  # the run is still writing it
                offset += len(line)
                out.write(line)
        if time.monotonic() >= due:
            beat(file, name, offset, out)
            due = time.monotonic() + BEAT
            beats = None if beats is None else beats - 1
        out.flush()
        if beats != 0:
            time.sleep(1)


def beat(file, name, offset, out):
    """Write one "alive" line."""
    line = {"e": "alive", "now": time.time(), "file": name, "position": f"{name}:{offset}", "camera": on_usb()}
    if file:
        about = os.fstat(file.fileno())
        line.update(size=about.st_size, changed=about.st_mtime, held=held(file))
    out.write(json.dumps(line).encode() + b"\n")


if __name__ == "__main__":
    os.nice(19)
    try:
        # an hour, then the reader connects again: a watcher whose connection died without notice does not stay
        watch(*sys.argv[1:], beats=360)
    except BrokenPipeError:
        os._exit(0)  # the connection ended
