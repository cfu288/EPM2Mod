"""Assembly renders for the visual check: back, top, front, right end, 3/4, from the viewer STLs (exported frame).
Run from anywhere: python preprint/views.py [out_dir] [hide,comma,list]. Needs openscad and xvfb-run."""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
STL = HERE.parent / "viewer" / "stl"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
HIDE = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else set()
DEFAULT_HIDE = {"lens_keepout", "tripod_access", "usb_keepout", "fingers", "fingers_arrows", "camera_scan"}


def color(n: str) -> str:
    if n.startswith(("lever", "plunger", "horn", "screw_lever")):
        return "[0.85,0.25,0.25]"
    if n.startswith("servo"):
        return "[0.25,0.45,0.85]"
    if n == "cable_ribbon":
        return "[0.08,0.67,0.75]"
    if n.startswith("cable"):
        return "[0.1,0.1,0.1]"
    if n == "lens":
        return "[0.25,0.25,0.27]"
    if n in ("camera", "door"):
        return "[0.55,0.57,0.6]"
    if n in ("camera_features", "buttons"):
        return "[0.2,0.2,0.22]"
    if n == "lcd":
        return "[0.1,0.3,0.8]"
    if n.startswith("finger"):
        return "[0.2,0.8,0.3,0.35]"
    if n in ("pi_zero", "breadboard", "relay", "pi_camera"):
        return "[0.2,0.6,0.3]"
    if n == "baseplate":
        return "[0.8,0.8,0.8]"
    if n.startswith("screw"):
        return "[0.3,0.3,0.3]"
    if n in ("cap", "ok_bar", "on_bush", "on_nut"):
        return "[1.0,0.6,0.1]"
    return "[0.93,0.75,0.2]"


VIEWS = {  # name: --camera eye/center (exported frame: +Y screen side, -X the camera's right end)
    "front": "0,30,60,90,0,0,520",
    "top": "0,30,60,0,0,0,520",
    "back": "0,30,60,90,0,180,520",
    "back_close": "0,20,45,90,0,180,300",
    "top_close": "0,15,60,0,0,0,300",
    "right": "0,30,60,90,0,270,520",
    "three_quarter": "-10,30,50,55,0,215,650",
    "three_quarter_front": "-10,20,50,60,0,320,650",
}


CAMERA_SET = {"camera", "lens", "camera_features", "lcd", "buttons", "cap", "ok_bar", "on_bush", "on_nut", "plunger",
              "lever_ok", "lever_onoff", "servo_ok", "servo_onoff", "horn_ok", "horn_onoff", "screws_cap", "screw_lever_ok",
              "screw_lever_onoff", "fingers", "fingers_arrows", "door", "camera_plate"}


def main() -> None:
    hide = DEFAULT_HIDE - {h[1:] for h in HIDE if h.startswith("+")} | {h for h in HIDE if not h.startswith("+")}
    only = CAMERA_SET if "cam" in HIDE else None
    if only:
        hide -= {"fingers", "fingers_arrows"}
    lines = [f'color({color(p.stem)}) import("{p}");' for p in sorted(STL.glob("*.stl")) if p.stem not in hide and (only is None or p.stem in only)]
    scad = OUT / "_views.scad"
    scad.write_text("\n".join(lines) + "\n")

    def run(v):
        out = OUT / f"view_{v}{'_cam' if only else ''}.png"
        cam = VIEWS[v]
        if only and "close" not in v:  # closer: the camera and what sits on it
            *c, d = cam.split(",")
            cam = ",".join(c + [str(round(float(d) * 0.55))])
        subprocess.run(["xvfb-run", "-a", "openscad", "--preview", "--projection=o", "--imgsize=1400,1000", "--colorscheme=Tomorrow",
                        f"--camera={cam}", "-o", str(out), str(scad)], capture_output=True)
        return out

    with ThreadPoolExecutor(5) as ex:
        for o in ex.map(run, VIEWS):
            print(o)
    scad.unlink()


if __name__ == "__main__":
    main()
