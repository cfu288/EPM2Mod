"""`epm2mod camera webcam ARGS` with card writes ON (live 1 for 0x101), and with each photo step's start and end logged (STEP lines, seconds from the run's start)."""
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
    if k.get("session") is None:  # this probe: photos through the stream's own request, no tether (objsync waits for an idle card)
        import threading
        session = k["session"] = camwebcam.Session()
        def shots():
            while session.recorder is None:
                time.sleep(0.2)
            for n in (1, 2):
                time.sleep(10)
                print(f"PROBE photo {n} asked at {rel():.3f}", file=sys.stderr, flush=True)
                session.photo()
                while session.quiet():
                    time.sleep(0.1)
        threading.Thread(target=shots, daemon=True).start()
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
live0 = camprim.live
def live(link, parameter):
    if parameter == 0x101:  # this probe: card writes ON, so the muxer gates never act
        print("PROBE live 0x101 sent as live 1 (card writes on)", file=sys.stderr, flush=True)
        parameter = 1
    return live0(link, parameter)
camprim.live = live
sys.exit(cli.main(["camera", "webcam", *sys.argv[1:]]))
