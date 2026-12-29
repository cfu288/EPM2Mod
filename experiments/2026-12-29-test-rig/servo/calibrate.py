"""Lower the arm a step at a time until the camera reports the press, then back off: calibrate.py START FLOOR STEP (us).

Environment: RIG_PI is the Pi (USER@HOST), PRESS_LIVE the file that press_sensor.py writes."""
import datetime as d, os, subprocess, sys, time
LIVE, PI = os.environ["PRESS_LIVE"], ["ssh", os.environ["RIG_PI"]]
def move(us): return subprocess.run([*PI, f"sudo -n python3 ~/rig/servo_move.py {us}"], capture_output=True, text=True, timeout=20)
def lines(): return open(LIVE).read().splitlines()
def fresh(ls):
    t = d.datetime.strptime(ls[-1].split()[0], "%H:%M:%S.%f").time(); n = d.datetime.now(d.timezone.utc)
    return abs((n - d.datetime.combine(n.date(), t, d.timezone.utc)).total_seconds()) < 3
start, floor, step = (int(x) for x in sys.argv[1:4])
seen = len(lines()); us = start
def events():
    return [l for l in lines()[seen:] if " sample " not in l]
while True:
    if not fresh(lines()): move(start); print("the sensor is quiet: backed off"); break
    if us - step < floor: move(start); print("limit reached without a press: backed off"); break
    us -= step
    r = move(us)
    if r.returncode: print("move failed", r.stderr[-200:]); move(start); break
    end = time.time() + 1.0; hit = []
    while time.time() < end and not hit: hit = events(); time.sleep(0.02)
    print(us, "us", "PRESS" if hit else "nothing", flush=True)
    if hit:
        time.sleep(0.3); move(start); time.sleep(1.5); print("\n".join(events())); break
