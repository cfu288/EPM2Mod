"""Camera run: a normal movie on webcam-2 (card writes on) is recorded whole. macOS, USB mode MTP. No hands.

    uv run python experiments/2026-12-13-webcam-rebuild/moviecheck.py [SECONDS]

It opens our session shooting with the card writes ON (live 1), presses the movie key, records SECONDS (default 20),
presses it again, waits until the camera has written the card, makes the MTP list show the new file (objsync), reads
it back with GetPartialObject and judges it (cammovie.movie_verdicts): at least 1 MB per second, every byte read,
QuickTime 'ftyp' at its start and a 'moov' box. Prints PASS or FAIL and exits 0 or 1. The movie stays on the card.
"""

import json
import sys
import time
from pathlib import Path

from epm2mod import cammovie, camprim, camrecipes, camshell, macptp

ROOT = Path(__file__).resolve().parents[2]
seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 20.0
allow = camshell.AllowList.load(json.loads((ROOT / "data/cam/allow.json").read_text()))
link = macptp.open_mtp(allow)
rec = cammovie.MovieRecorder(link, camrecipes.Cam(link, say=lambda t: print(t, flush=True)))


def movies():
    """The card's MOV files over MTP: name -> (handle, size)."""
    out = {}
    for h in camprim.object_handles(link):
        info = camprim.object_info(link, h)
        if info.name.upper().endswith(".MOV"):
            out[info.name] = (h, info.size)
    return out


ok = False
try:
    answer = camprim.live(link, 1)  # shooting with the cable in, card writes ON
    print(f"live 1: 0x{answer:04X}", flush=True)
    before = movies()
    rec._wait_state(cammovie.RECORD_STATES, cammovie.LIVE_WAIT)
    rec._press_start("start (a normal movie)")
    began = time.monotonic()
    time.sleep(seconds)
    rec._press("stop (a normal movie)")
    took = time.monotonic() - began
    camrecipes.wait_card_idle(rec.cam, 30.0)
    time.sleep(3.0)  # the camera closes the file after the stop
    print(f"objsync: 0x{camprim.objsync(link):04X}", flush=True)
    new = {n: v for n, v in movies().items() if n not in before}
    print(f"new movies: {new}", flush=True)
    if len(new) == 1:
        name, (handle, size) = next(iter(new.items()))
        data = camprim.read_object(link, handle, size)
        results = cammovie.movie_verdicts(size, took, data)
        for check, passed, what in results:
            print(f"{'PASS' if passed else 'FAIL'} {check}: {what}", flush=True)
        ok = all(p for _, p, _ in results)
    else:
        print(f"FAIL: {len(new)} new movie files, not 1", flush=True)
finally:
    camprim.live(link, cammovie.END_SESSION)
    link.close()
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
