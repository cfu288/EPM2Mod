"""`camera tether --shoot 1` with one change: after live 1, wait (up to 5 s) for a live-view GUI state before the shot."""
import json, sys, time
from pathlib import Path
from epm2mod import camshell, camrecipes, camprim, camtether, macptp
orig = camrecipes.start_shooting
def start_and_wait(cam):
    orig(cam)
    t0 = time.monotonic()
    while camprim.gui_state(cam.link) not in camrecipes.LIVE_VIEW_STATES and time.monotonic() - t0 < 5:
        time.sleep(0.25)
    print(f"live view after {time.monotonic() - t0:.2f} s: {camprim.gui_state(cam.link):#x}")
camrecipes.start_shooting = start_and_wait
allow = camshell.AllowList.load(json.loads(Path("data/cam/allow.json").read_text()))
folder = Path(sys.argv[1])
report = camtether.run(lambda: macptp.open_mtp(allow), folder, shoot=1, settings=camtether.command_settings(False, False))
checks = camtether.verdict(report, 1, None)
camtether.write_report(report, folder / "report.json", checks)
for name, ok, detail in checks:
    print("PASS" if ok else "FAIL", name, detail)
sys.exit(0 if all(ok for _, ok, _ in checks) else 1)
