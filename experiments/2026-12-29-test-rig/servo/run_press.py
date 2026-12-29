"""Press TIMES times to DOWN_US and compare with the camera's reports: run_press.py TIMES DOWN_US. Environment as in calibrate.py."""
import os, subprocess, sys, time
from datetime import datetime as D
L=os.environ["PRESS_LIVE"]; n,us=int(sys.argv[1]),sys.argv[2]
a=len(open(L).read().splitlines()); r=subprocess.run(["ssh",os.environ["RIG_PI"],f"sudo -n python3 ~/rig/press.py {n} {us}; vcgencmd get_throttled"],capture_output=True,text=True); time.sleep(1.5)
new=open(L).read().splitlines()[a:]; ev=[l for l in new if " sample " not in l]
ports=[l for l in ev if " ports " in l]; down=[l for l in ports if "BUTTON DOWN" in l]; logs=[l for l in ev if "usb_onoff" in l]
print(f"asked {n}, downs {len(down)}, usb_onoff events {len(logs)}", r.stdout.strip(), r.stderr[-200:]); t=lambda l:D.strptime(l.split()[0],"%H:%M:%S.%f")
up=[l for l in ports if "BUTTON UP" in l]; print("ups",len(up)); held=[(t(b)-t(a)).total_seconds() for a,b in zip(down,up)]; print("held s",held); print(new[-1])
