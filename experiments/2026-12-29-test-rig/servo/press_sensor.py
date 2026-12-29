"""ON/OFF as a live sensor: peeks only after live 1; no photo, no key. Lines go to stdout, flushed. Stops at ~/usb-probe/102/stop, SIGINT
or after LIMIT s. From the folder cli of the checkout, the agent on and the app off."""
import struct, sys, time
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / "tests"))
import envs
from epm2mod import camconnect, camlink, camprim, camrecipes, camrun, scriptlab
from epm2mod.errors import UnavailableError
from epm2mod.eventlog import load_dictionary
from epm2mod.paths import RepoPaths
U, LIMIT, STOP = 0x40000000, 40 * 60, Path.home() / "usb-probe/102/stop"
def say(text, t=None):
    t = t or time.time(); print(time.strftime("%H:%M:%S", time.gmtime(t)) + f".{int(t % 1 * 1000):03d} {text}", flush=True)
repo = RepoPaths(Path.cwd().parent); words = load_dictionary(scriptlab.build_events(repo, repo.build("webcam-19"))); STOP.unlink(missing_ok=True)
link = camlink.connect(camconnect.allow_list(repo), "mtp"); why = "the time limit"
try:
    cam = camrecipes.Cam(link, say=lambda s: print("#", s, flush=True)); camrecipes.open_session(cam); envs.sync(cam); camrecipes.start_shooting(cam)
    time.sleep(1); rings = camrun.Rings(link, words)
    ports = lambda: link.peek(0x604F3C24 + U, 1)[0]
    given = lambda: link.peek(0x604154E8 + U, 2)[0]
    count = lambda: struct.unpack_from("<I", link.peek(camrun.RINGS[0], 8), 4)[0]
    idle = {ports() for _ in range(20)}
    if len(idle) != 1: raise SystemExit(f"the port byte is not steady: {idle}")
    up = idle.pop(); now = [up, given(), count()]
    first = beat = time.time(); n = 0; worst = 0.0; last = first
    print("READY", flush=True); say(f"idle: ports 0x{up:02x} (bit 0 = ON/OFF), input {now[1]}, GUI 0x{camprim.gui_state(link):04X}")
    while time.time() - first < LIMIT:
        if STOP.exists(): why = "the stop file"; break
        t = time.time(); worst = max(worst, t - last); last = t
        p, i = ports(), given(); n += 1
        if p != now[0]:
            say(f"ports 0x{now[0]:02x} -> 0x{p:02x}" + ((" BUTTON DOWN" if (p ^ up) & 1 else " BUTTON UP") if (p ^ now[0]) & 1 else ""), t); now[0] = p
        if i != now[1]: say(f"input {now[1]} -> {i}", t); now[1] = i
        if n % 4 == 0 and (c := count()) != now[2]:
            now[2] = c
            for e in rings.poll():
                if e.get("event") in ("usb_onoff", "usb_screen"): say(f"log {e['event']} {e['args']}" + (" (written when the button goes down)" if e["event"] == "usb_onoff" else ""))
        if n % 50 == 0:
            t = time.time(); say(f"sample {n} mean {(t - beat) / 50 * 1000:.0f} ms, longest {worst * 1000:.0f} ms, ports 0x{p:02x}, input {i}, GUI 0x{camprim.gui_state(link):04X}")
            beat, worst = time.time(), 0.0
except (UnavailableError, OSError) as error: why = f"LINK LOST: {error}"
except KeyboardInterrupt: why = "an interrupt"
finally:
    say(f"STOPPED by {why}"); link.close()
