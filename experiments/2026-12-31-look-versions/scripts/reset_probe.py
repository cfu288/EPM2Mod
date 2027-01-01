"""Does Reset Full clear the stored look pack, on Olympus firmware and on EPM2Mod? Usage: reset_probe.py OLYMPUS.BIN EPM2MOD.BIN STATE.json WORKDIR (a state of world_states.py with a pack loaded)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import world_states as W
from featurelab import Lab
stock,image,state,work=sys.argv[1:]
def names(lab): return W.names(lab)
def full(lab):
    lab.live_view(); lab.texts=lab.ask("texts"); lab.menu("Shooting Menu 1","Reset/Myset"); lab.press("RIGHT"); lab.select("Reset"); lab.press("RIGHT")
    print("  rows",[(lab.texts[t],s,lab.texts[v] if v else "") for t,s,v in lab.rows()], lab.page()[0]); lab.select("Full"); lab.press("OK")
    print("  after OK, page",lab.page()[0],hex(lab.gui())); lab.press("OK UP"); lab.press("OK"); lab.live_view(); lab.ask("settle",ms=3000,quiet=500); print("  gui",hex(lab.gui()))
STORE=0x603F8000
for title,first in (("Olympus",stock),("EPM2Mod",image)):
    with Lab(Path(first),state=state) as lab:
        print(title,"before",lab.peek(STORE,4),names(lab)[:3]); t=lab.ask("texts"); print("  Load Looks row text in this firmware:", "Load Looks" in t)
        lab.ask("put",values={363:1,47:621}); before=lab.table(); full(lab); print("  settings changed by the reset:",sum(before[k]!=v for k,v in lab.table().items()),"store",lab.peek(STORE,4)); lab.ask("off",file=work+"/r.json")
    with Lab(Path(image),state=work+"/r.json") as lab: print(title,"reset, then EPM2Mod started:",lab.peek(STORE,4),names(lab)[:3])
