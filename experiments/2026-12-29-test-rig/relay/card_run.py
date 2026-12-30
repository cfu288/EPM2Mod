"""Run a card script with the USB cable out, with nobody there: card_run.py EPM2CMD.BIN OUT_FOLDER SECONDS.
The relay (GPIO27) cuts the cable's 5 V, which switches the camera off. The servo presses ON/OFF; the stored arm (setting
448 = 2) starts the script at live view. A second press switches the camera off, and the relay gives the 5 V back. The
camera comes back in USB mode Storage, because a file of 3 MB takes an hour over MTP; then it goes back to MTP."""
import json, subprocess, sys, time
from pathlib import Path
from epm2mod.camera import Camera
from epm2mod.paths import RepoPaths
R=RepoPaths(Path.home()/"epm2-tools"); out=Path(sys.argv[2]); out.mkdir(parents=True,exist_ok=True)
FILES="EPM2LOG.BIN EPM2S1A.BIN EPM2S1B.BIN EPM2S1E.BIN EPM2S1F.BIN".split()
def say(*a): print(time.strftime("%T"),*a,flush=True)
def sh(*a): return subprocess.run(a,check=True,capture_output=True,text=True).stdout
def relay(cut): sh("pinctrl","set","27","op","dh" if cut else "dl"); say("USB power","cut" if cut else "on")
def press(): sh("sudo","-n","python3",str(Path.home()/"rig/press.py"),"1"); say("pressed ON/OFF")
with Camera.connect(R,wait=60) as c:
    (out/"BEFORE.json").write_text(json.dumps(c.snapshot())); say("gui",hex(c.gui()))
    c.write_card([("EPM2CMD.BIN",Path(sys.argv[1]).read_bytes())])
    say("armed",c.set({448:2})); say(c.usb_mode("storage"))
try:
    relay(True); time.sleep(8); press(); time.sleep(int(sys.argv[3])); press(); time.sleep(8)
finally: relay(False)
try:
    disk=None
    for _ in range(60):
        time.sleep(2)
        found=[d.name for d in Path("/sys/block").glob("sd*") if Path(f"/dev/{d.name}1").exists()]
        if found: disk=found[0]; break
    say("disk",disk)
    if disk:
        sh("sudo","-n","mount","-o","ro",f"/dev/{disk}1","/mnt/cam")
        try:
            for n in FILES:
                f=Path("/mnt/cam")/n
                if f.exists(): (out/n).write_bytes(f.read_bytes()); say(n,f.stat().st_size,time.ctime(f.stat().st_mtime))
                else: say(n,"missing")
        finally: sh("sudo","-n","umount","/mnt/cam")
finally: say("back in MTP",Camera.usb_switch(R,"mtp",say=say))
with Camera.connect(R,wait=60) as c:
    say("gui",hex(c.gui()),"arm",c.get(448))
    say("left",c.restore(json.loads((out/"BEFORE.json").read_text()),c.states).left)
    (out/"AFTER.json").write_text(json.dumps(c.snapshot()))
say("done")
