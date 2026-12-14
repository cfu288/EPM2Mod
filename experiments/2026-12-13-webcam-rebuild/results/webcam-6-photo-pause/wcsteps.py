"""`epm2mod camera webcam ARGS` with each photo step's start and end logged (STEP lines, seconds from the run's start)."""
import functools, sys, time
from epm2mod import camprim, camrecipes, cammovie, camwebcam, cli
T = {"began": None}
def rel():
    return time.monotonic() - T["began"] if T["began"] else -1.0
def wrap(owner, name, label=None, args_note=False):
    f = getattr(owner, name)
    @functools.wraps(f)
    def g(*a, **k):
        note = " ".join(str(x) for x in a[1:3]) if args_note else ""
        t0 = rel()
        try:
            r = f(*a, **k)
            return r
        finally:
            print(f"STEP {t0:8.3f} {rel():8.3f} {label or name} {note}".rstrip(), file=sys.stderr, flush=True)
    setattr(owner, name, g)
run0 = camwebcam.run
def run(*a, **k):
    T["began"] = time.monotonic()
    return run0(*a, **k)
camwebcam.run = run
wrap(camrecipes, "take_photo", "shutter (take_photo)")
wrap(camrecipes, "wait_card_idle", "card idle reads")
wrap(camprim, "ui_key", "ui_key", args_note=True)
M = cammovie.MovieRecorder
wrap(M, "photo", "recorder.photo (whole)")
wrap(M, "_press", "press", args_note=True)
wrap(M, "_wait_state", "wait for live view (_wait_state)")
wrap(M, "start_recording", "start key (start_recording)")
sys.exit(cli.main(["camera", "webcam", *sys.argv[1:]]))
