"""live 1, then the GUI state every 0.5 s for 8 s; then write 31 = -7 and back, polling again. MTP, no root."""
import json, time
from pathlib import Path
from epm2mod import camshell, camrecipes, camprim, macptp
allow = camshell.AllowList.load(json.loads(Path("data/cam/allow.json").read_text()))
link = macptp.open_mtp(allow)
def poll(tag):
    t0 = time.monotonic(); seen = []
    while time.monotonic() - t0 < 8:
        seen.append(f"{time.monotonic()-t0:.1f}:{camprim.gui_state(link):#x}"); time.sleep(0.5)
    print(tag, " ".join(seen))
try:
    cam = camrecipes.Cam(link, say=print)
    print("gui before", hex(camprim.gui_state(link)))
    camrecipes.start_shooting(cam)
    poll("after live 1:")
    old = camprim.get_setting(link, 31, stored=True)
    camrecipes.write_setting(cam, 31, -7)
    poll("after 31=-7:")
    camrecipes.write_setting(cam, 31, old)
    print("31 back to", old)
finally:
    link.close()
