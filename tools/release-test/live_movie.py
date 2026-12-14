"""Run kind movie: a normal movie with the card writes on is recorded whole, and its run file. macOS, USB mode MTP.
No hands.

    uv run python tools/release-test/live_movie.py OUT.json [SECONDS] --sha256 HEX --port direct|dock --cable TEXT

It reads every side effect (sides.read), opens our session shooting with the card writes ON (live 1), presses the
movie key, records SECONDS (default 20), presses it again, waits until the camera has written the card, makes the MTP
list show the new file (objsync), reads it back with GetPartialObject, reads every side effect again and writes
OUT.json with the movie's raw measurements (size, seconds, bytes read, first 16 bytes, offset of "moov"). It prints
no verdict: `release_check.py --live OUT.json HEX` decides (plan movie). The movie stays on the card. Research code.
"""

import sys
import time

import live_sides as sides
from epm2mod import cammovie, camprim, camrecipes, macptp

out = sys.argv[1]
rest = sys.argv[2:]
seconds = float(rest.pop(0)) if rest and not rest[0].startswith("--") else 20.0
opts = dict(zip(rest[::2], rest[1::2]))
began = time.monotonic()
start = sides.read_now("start", 0.0)
watch = sides.UsbWatch()
watch.start()


def movies(link):
    """The card's MOV files over MTP: name -> (handle, size)."""
    found = {}
    for h in camprim.object_handles(link):
        info = camprim.object_info(link, h)
        if info.name.upper().endswith(".MOV"):
            found[info.name] = (h, info.size)
    return found


raw, ended, took, shooting, phases = {}, "clean", 0.0, None, []
link = macptp.open_mtp(sides.ALLOW)
try:
    rec = cammovie.MovieRecorder(link, camrecipes.Cam(link, say=lambda t: print(t, flush=True)))
    print(f"live 1: 0x{camprim.live(link, 1):04X}", flush=True)  # shooting with the cable in, card writes ON
    shooting = time.monotonic()
    before = movies(link)
    rec._wait_state(cammovie.RECORD_STATES, cammovie.LIVE_WAIT)
    rec._press_start("start (a normal movie)")
    pressed = time.monotonic()
    time.sleep(seconds)
    rec._press("stop (a normal movie)")
    took = time.monotonic() - pressed
    phases = [{"name": "movie", "from": round(pressed - began, 1), "to": round(pressed - began + took, 1)}]
    camrecipes.wait_card_idle(rec.cam, 30.0)
    time.sleep(3.0)  # the camera closes the file after the stop
    print(f"objsync: 0x{camprim.objsync(link):04X}", flush=True)
    new = {n: v for n, v in movies(link).items() if n not in before}
    if len(new) == 1:
        handle, size = next(iter(new.values()))
        data = camprim.read_object(link, handle, size)
        raw = {"name": next(iter(new)), "size": size, "seconds": round(took, 2), "read": len(data),
               "head": data[:16].hex(), "moov": data.find(b"moov")}
    else:
        raw = {"new_movies": sorted(new), "seconds": round(took, 2)}
except Exception as error:  # the run file records why the session ended; HEAT fails it
    ended = "%s: %s" % (type(error).__name__, error)
finally:
    live_view = 0.0 if shooting is None else time.monotonic() - shooting
    camprim.live(link, cammovie.END_SESSION)
    link.close()
watch.stop.set()
end = sides.read_now("end", time.monotonic() - began)
sides.write(out, kind="movie", plan="movie", build_sha256=opts["--sha256"], setup=sides.setup(opts["--port"], opts["--cable"]),
            ended=ended, reads=[start, end], samples=[], usb=watch.events, live_view_s=round(live_view, 1), movie=raw, phases=phases)
