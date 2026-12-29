"""Pre-print check of the E-PM2 harness: motion, collisions, Pi camera view, Gridfinity, fasteners.

Run from anywhere (after viewer/export.sh):
  uv run --with trimesh --with manifold3d --with numpy --with embreex --with rtree --with scipy --with pillow \
      --with shapely python harness/preprint/preprint.py
Writes, next to this file: results.json, collisions.txt, camera_view.png, and ../viewer/animation.json.
Exit 1 when a check fails. Frame: the viewer's (mm, Z up, origin at the tripod socket, see viewer.scad).
"""

import itertools
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import manifold3d as mf
import numpy as np
import trimesh
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STL = ROOT / "viewer" / "stl"
TOL = 0.05  # mm3: touching faces give zero volume; above this is a real overlap

# ---------- v4.2 motion: the ON/OFF lever turns about its shaft and pushes the plunger down until its head lands on the
# bushing (the cap); the plunger rests on the button otherwise. The OK lever is gone (2026-12-14). ----------
REST_ON = -15.0  # degrees off the plunger's head (negative = away)
PARK_ON = -80.0  # ON/OFF lever parked up: the camera and cap lift out under it, and its clamp screw stays out of Movie's fingertip zone (-90 reaches 0.13 mm of it)
OVER = 9.0       # software press: this far past the stop angle (R3 margins); the stop takes it, the servo holds against it
OVER_MAX = 10.0  # R2: overtravel this far past the press must still end on the stop
SWEEP_STEP = 0.5
MX = np.diag([-1.0, 1.0, 1.0, 1.0])  # the exported files are mirrored in X (mirror_out in harness.scad)

PICAM_STD = {"name": "Camera Module 3", "hfov": 66.0, "vfov": 41.0, "focal_mm": 4.74, "pixel_um": 1.4, "res": (4608, 2592), "min_focus_mm": 100.0}
PICAM_WIDE = {"name": "Camera Module 3 Wide", "hfov": 102.0, "vfov": 67.0, "focal_mm": 2.75, "pixel_um": 1.4, "res": (4608, 2592), "min_focus_mm": 50.0}
PICAM = dict(PICAM_WIDE)  # owner 2026-12-10: Camera Module 3 Wide
LCD: dict = {}        # filled from harness.scad: 16:9 active area, place from photo 7a7ee9fb (estimate, +-2 mm)
LCD_BRIEF: dict = {}  # the same, 3 / 2 mm larger on each side: the estimate's uncertainty

PRINTED = ["camera_plate", "top_frame", "cap",
           "lever_onoff", "plunger", "pi_bin", "cam_mast", "cam_arm", "cam_head", "cam_bar", "rb_clip", "elec_bin"]
LOAD_PATH = ["top_frame", "cap", "lever_onoff", "plunger_set", "camera_plate"]
# lifts out together (R6): the camera with its cap
CAMERA_SIDE = ["camera", "lens", "camera_features", "lcd", "buttons", "door", "cap", "plunger"]
NOT_SOLID = {"fingers", "fingers_arrows"}  # R13 zones: checked on their own (run_fingers), not in the collision pairs
LIFT_UP, LIFT_FWD = 17.0, 90.0  # R6 path: up until the open door (18 deg, on the table) clears the front fences, then forward toward the lens


def params() -> dict:
    out = HERE / "params.echo"
    subprocess.run(["openscad", "-D", 'part="none"', "-o", str(out), str(HERE / "params.scad")], check=True, capture_output=True)
    txt = out.read_text()
    out.unlink()
    p = json.loads(re.search(r"PARAMS(\{.*\})", txt).group(1).replace('\\"', '"'))
    LCD.update({"w": p["lcd_w"], "h": p["lcd_h"], "cx": p["lcd_cx"], "cz": p["lcd_cz"]})
    LCD_BRIEF.update({"w": p["lcd_w"] + 6, "h": p["lcd_h"] + 4})  # 72 x 41: covers the lit area read off photo 7a7ee9fb (71 x 40)
    return p


def load_all() -> dict[str, trimesh.Trimesh]:
    """Viewer STLs, mirrored back into the source frame of harness.scad (the frame params are in)."""
    out = {}
    for p in sorted(STL.glob("*.stl")):
        if p.stem == "camera_scan":
            continue  # reference only: the open phone-scan mesh (../../scan/), not a solid for the collision pairs
        m = trimesh.load(p, force="mesh")
        m.apply_transform(MX)
        out[p.stem] = m
    return out


def to_mf(m: trimesh.Trimesh) -> mf.Manifold:
    mesh = mf.Mesh(vert_properties=np.asarray(m.vertices, np.float32), tri_verts=np.asarray(m.faces, np.uint32))
    r = mf.Manifold(mesh)
    if r.status() != mf.Error.NoError:
        raise RuntimeError(f"not a manifold: {r.status()}")
    return r


def rot(axis: str, deg: float, about: tuple[float, float, float]) -> np.ndarray:
    v = {"x": [1, 0, 0], "y": [0, 1, 0], "z": [0, 0, 1]}[axis]
    return trimesh.transformations.rotation_matrix(math.radians(deg), v, about)


def m34(tf: np.ndarray) -> np.ndarray:
    return np.asarray(tf[:3], np.float32)


def overlap(a: mf.Manifold, b: mf.Manifold) -> float:
    return (a ^ b).volume()


def travel_mm(p: dict, g: str, deg: float) -> float:
    """The nose's travel down at a lever angle (0 = first touch on the plunger's head): L (sin(phi + deg) - sin(phi)),
    L and phi of the nose sphere's centre (its lowest point moves as the centre does), so also the plunger's travel."""
    L, phi = p["L_" + g + "3"], math.radians(p["phi_" + g])
    return L * (math.sin(phi + math.radians(deg)) - math.sin(phi))


def stop_deg(p: dict, g: str) -> float:
    """Lever angle at which the plunger has travelled click + stop_over: there its head lands on the bushing."""
    L, phi = p["L_" + g + "3"], math.radians(p["phi_" + g])
    return math.degrees(math.asin(p["stop_" + g] / L + math.sin(phi)) - phi)


def motion_groups(p: dict) -> dict:
    """The ON/OFF lever (rotates about its shaft, along X), door. Positive lever degrees press. The plunger follows
    the lever (plunger_tf)."""
    return {
        "on": {"kind": "rot", "axis": "x", "about": (0, p["on_sy"], p["on_sz"]), "sign": 1,
               "files": ["lever_onoff", "horn_onoff", "screw_lever_onoff"]},
        "door": {"kind": "rot", "axis": "y", "about": (p["door_x0"], 0, p["cam_z"]), "sign": 1, "files": ["door"]},
    }


def group_tf(p: dict, G: dict, name: str, angles: dict) -> np.ndarray:
    g = G[name]
    deg = angles[name]
    if name == "on":  # past the stop the plunger's head sits on the bushing: the lever stops there, the servo holds
        deg = min(deg, stop_deg(p, name))
    return rot(g["axis"], g["sign"] * deg, g["about"])


def plunger_drop(p: dict, deg: float) -> float:
    """How far the plunger is pushed down at a lever angle: none before the nose touches its head, at most the stop."""
    return max(0.0, travel_mm(p, "on", min(deg, stop_deg(p, "on"))))


def plunger_tf(p: dict, angles: dict) -> np.ndarray:
    T = np.eye(4)
    T[2, 3] = -plunger_drop(p, angles["on"])
    return T


def timeline(p: dict) -> list[tuple[float, dict]]:
    """Door opens; ON/OFF presses to its stop and holds (the power switch after a USB update, power on, power off);
    release; ON/OFF parks up."""
    D = p["door_open_deg"]
    pn = stop_deg(p, "on") + OVER
    keys = [  # t, door, on
        (0.0, 0, REST_ON), (1.0, D, REST_ON), (1.5, D, pn), (2.0, D, pn), (2.5, D, REST_ON), (3.0, D, PARK_ON),
    ]
    out = []
    for t in np.round(np.arange(0, 3.0001, 0.05), 3):
        for (t0, *a0), (t1, *a1) in zip(keys, keys[1:]):
            if t0 <= t <= t1:
                f = (t - t0) / (t1 - t0)
                d, n = (x0 + f * (x1 - x0) for x0, x1 in zip(a0, a1))
                out.append((float(t), {"door": d, "on": n}))
                break
    return out


def file_tfs(p: dict, angles: dict) -> dict[str, np.ndarray]:
    G = motion_groups(p)
    out = {f: group_tf(p, G, g, angles) for g in G for f in G[g]["files"]}
    out["plunger"] = plunger_tf(p, angles)
    return out


def intended(a: str, b: str, angles: dict, p: dict) -> str | None:
    s = {a, b}
    # a horn in its lever's tunnel is not an intended overlap: the tunnel is cut to the horn plus its fit, so any overlap
    # is lever material the horn cannot get past (v3.3's lever_ok hid a closed tunnel behind 51 mm3 of it)
    lever_pairs = ({"horn_onoff", "servo_onoff"}, {"screw_lever_onoff", "lever_onoff"}, {"screw_lever_onoff", "horn_onoff"})
    if s in lever_pairs:
        return "horn on its servo, in its lever's tunnel, under the clamp screw"
    if s == {"camera", "camera_features"}:
        return "the shoe, shutter and arrow pad sit on the camera body"
    if s == {"camera", "door"}:
        return "door hinge: the door's hinge end stays inside the camera body"
    if s == {"door", "camera_plate"} and abs(angles["door"] - p["door_open_deg"]) < 0.3:
        return "open door's free end rests on the door ledge"
    if s == {"plunger", "buttons"}:
        return "the plunger's tip pushes ON/OFF in to the stop (click + 0.3 mm)"
    if s == {"plunger", "camera"}:
        return "the plunger's tip 0.3 mm into the button's hole in the top plate at the stop: the button is pressed in"
    if s == {"camera", "lens"}:
        return "the lens sits in its mount"
    if s == {"camera", "lens_keepout"}:
        return "the camera's own grip reaches into the 65 mm keep-out: a lens that wide would touch the grip, not the rig"
    if s == {"lens_keepout", "lens"}:
        return "the mounted 17 mm lens sits inside its own keep-out"
    if s == {"cable_usb_camera", "usb_keepout"}:
        return "the USB plug and its bend are the keep-out"
    if s == {"cable_usb_camera", "cable_usb_extension"}:
        return "plug joint at relay 1"
    if "relay" in s and s & {"cable_usb_camera", "cable_usb_extension"}:
        return "cable plugs into relay 1 (cut 5 V wire)"
    if "breadboard" in s and s & {"cable_servo_onoff", "cable_servo_supply", "cable_signals"}:
        return "lead plugged into the breadboard"
    if "pi_zero" in s and s & {"cable_usb_extension", "cable_pi_power", "cable_signals"}:
        return "lead plugged into the Pi"
    if "servo_onoff" in s and "cable_servo_onoff" in s:
        return "servo lead leaves its own servo"
    if s == {"cable_servo_onoff", "cable_servo_supply"}:
        return "leads meet on the breadboard"
    if "cable_ribbon" in s and s & {"pi_zero", "pi_camera"}:
        return "ribbon end in its connector"
    if s == {"camera_plate", "cable_usb_camera"}:
        return "USB cable held in the strain-relief clip"
    return None


def run_motion_and_collisions(p: dict, meshes: dict) -> dict:
    parts = {k: to_mf(v) for k, v in meshes.items()}
    moving = set(file_tfs(p, {"door": 0, "on": 0}))
    names = sorted(parts)

    def check_pose(angles: dict, pairs: list) -> list[dict]:
        tf = file_tfs(p, angles)
        placed = {k: (v.transform(m34(tf[k])) if k in tf else v) for k, v in parts.items()}
        res = []
        for a, b in pairs:
            v = overlap(placed[a], placed[b])
            if v > TOL:
                res.append({"a": a, "b": b, "mm3": round(v, 2), "intended": intended(a, b, angles, p)})
        return res

    all_pairs = list(itertools.combinations(names, 2))
    moving_pairs = [pr for pr in all_pairs if pr[0] in moving or pr[1] in moving]
    out: dict = {"static": [], "keyframes": [], "sweeps": {}}
    D = p["door_open_deg"]
    rest = {"door": D, "on": REST_ON}
    out["static"] = check_pose(rest, all_pairs)
    out["static_pairs"] = len(all_pairs)
    out["stop_deg"] = {"on": round(stop_deg(p, "on"), 2)}
    out["press_deg"] = {"on": round(stop_deg(p, "on") + OVER, 2)}

    def sweep(g: str, lo: float, hi: float, others: list[dict]) -> list[dict]:
        G = motion_groups(p)
        mine = {f for k, d in G.items() if k == g or d.get("lever") == g for f in d["files"]} | ({"plunger"} if g == "on" else set())
        rows = []
        for a in np.arange(lo, hi + 1e-9, SWEEP_STEP):
            for o in others:
                ang = dict(o)
                ang[g] = float(a)
                for c in check_pose(ang, [pr for pr in moving_pairs if pr[0] in mine or pr[1] in mine]):
                    rows.append({"deg": round(float(a), 2), "others": o, **c})
        return rows

    pn = stop_deg(p, "on") + OVER
    out["sweeps"]["on"] = sweep("on", PARK_ON - 5, pn + OVER_MAX, [{"door": D}])
    out["sweeps"]["door"] = sweep("door", 0, D, [{"on": REST_ON}])
    for t, ang in timeline(p):
        out["keyframes"].append({"t": t, "angles": {k: round(v, 3) for k, v in ang.items()}, "overlaps": check_pose(ang, moving_pairs)})

    out["travel"] = run_press(p, parts)

    # clearance of the lever at rest and at press to everything but its own group and its plunger
    clear = {}
    G = motion_groups(p)
    for g in ("on",):
        own = {f for k, d in G.items() if k == g or d.get("lever") == g for f in d["files"]} | {"servo_onoff", "buttons", "plunger"}
        lever = "lever_onoff"
        for label, a in (("rest", REST_ON), ("press", pn)):
            ang = dict(rest)
            ang[g] = a
            tf = file_tfs(p, ang)
            m = parts[lever].transform(m34(tf[lever]))
            best = (99.0, "")
            for n in names:
                if n in own:
                    continue
                o = parts[n].transform(m34(tf[n])) if n in tf else parts[n]
                d = m.min_gap(o, 10.0)
                if d < best[0]:
                    best = (round(d, 2), n)
            clear[f"{g}_{label}"] = {"min_gap_mm": best[0], "to": best[1]}
    out["lever_clearance"] = clear
    out["tolerance"] = run_tolerance(p, parts)
    out["liftout"] = run_liftout(p, parts)
    return out


def placed_at(p: dict, parts: dict, name: str, angles: dict) -> mf.Manifold:
    tf = file_tfs(p, angles)
    return parts[name].transform(m34(tf[name])) if name in tf else parts[name]


def lands_deg(p: dict, parts: dict, base: dict) -> float:
    """Lever angle at which the plunger's head first touches the bushing (gap 0.005 mm), by bisection; the plunger is
    moved down the lever's travel without the stop clamp, so the bisection finds where the meshes meet."""
    def head_gap(a: float) -> float:
        T = np.eye(4)
        T[2, 3] = -max(0.0, travel_mm(p, "on", a))
        return parts["plunger"].transform(m34(T)).min_gap(parts["cap"], 5.0)
    lo, hi = 0.0, stop_deg(p, "on") + 1.0
    for _ in range(30):
        mid = (lo + hi) / 2
        if head_gap(mid) > 0.005:
            lo = mid
        else:
            hi = mid
    return hi


def run_press(p: dict, parts: dict) -> dict:
    """R2 on the meshes: at lever angle 0 the nose just touches the plunger's head and the plunger's tip rests on ON/OFF;
    the head lands on the bushing when the tip has travelled click + stop_over; half a degree before, the head is
    still clear; at the stop the tip is in the button."""
    base = {"door": p["door_open_deg"], "on": REST_ON}
    st = stop_deg(p, "on")
    ang = lambda a: dict(base, on=a)  # noqa: E731
    L, phi = p["L_on3"], math.radians(p["phi_on"])
    horiz = p["on_sy"] - p["on_tip"][1]
    r = {"phi_deg": round(p["phi_on"], 2), "lever_mm": round(p["L_on_tip"], 2), "click_mm": p["on_click"], "stop_mm": p["stop_on"],
         "plunger_mm": {"body_d": p["pl_d"], "bore_d": p["pl_bore"], "head_d": round(p["pl_head_d"], 2), "tip_to_head": round(p["pl_len"], 2)},
         "stop_deg": round(st, 3), "press_deg": round(st + OVER, 3),
         "nose_to_head_at_0_mm": round(placed_at(p, parts, "lever_onoff", ang(0.0)).min_gap(placed_at(p, parts, "plunger", ang(0.0)), 5.0), 3),
         "tip_to_button_at_rest_mm": round(placed_at(p, parts, "plunger", ang(REST_ON)).min_gap(parts["buttons"], 5.0), 3),
         "plunger_to_cap_at_0_mm (the bore side clearance; the head is 0.8 mm over the bushing)": round(placed_at(p, parts, "plunger", ang(0.0)).min_gap(parts["cap"], 5.0), 3),
         "plunger_to_cap_half_deg_before_stop_mm": round(placed_at(p, parts, "plunger", ang(st - 0.5)).min_gap(parts["cap"], 5.0), 3),
         "head_lands_deg": round(lands_deg(p, parts, base), 3),
         "tip_in_button_at_stop_mm3": round(overlap(placed_at(p, parts, "plunger", ang(st)), parts["buttons"]), 3),
         "nose_slide_on_head_over_stroke_mm": round(L * (math.cos(phi) - math.cos(phi + math.radians(st))), 3),
         "force_at_lowest_stall_N": round(0.137 / (horiz / 1000), 2)}  # 1.4 kg cm at 4.8 V (PARTS.md), over the horizontal arm: the head takes a vertical push
    r["tip_travel_when_head_lands_mm"] = round(travel_mm(p, "on", r["head_lands_deg"]), 3)
    r["pass"] = bool(r["nose_to_head_at_0_mm"] <= 0.05 and r["tip_to_button_at_rest_mm"] <= 0.05 and r["tip_in_button_at_stop_mm3"] > 0
                     and r["plunger_to_cap_half_deg_before_stop_mm"] > 0.005 and abs(r["nose_slide_on_head_over_stroke_mm"]) <= 1.0
                     and r["force_at_lowest_stall_N"] >= 6.0 and abs(r["tip_travel_when_head_lands_mm"] - r["stop_mm"]) <= 0.05)
    return {"on": r}


def run_tolerance(p: dict, parts: dict) -> dict:
    """R3: the servo off its place. Across the press (X and Y, both ways), on the meshes: the lever at its stop is moved
    sideways in 0.05 mm steps until it meets the cap or the plunger's head beside its nose, or its nose tip leaves the
    head's top; that shift is the margin. Along the press: a servo too far still ends on the stop; one 1.5 mm too near
    and 3 degrees short must still push the head onto the bushing. The plunger itself is set by the cap: its margin on
    the button (how far ON/OFF may sit from its modelled place before the tip meets the top plate or the bezel) is
    reported, not gated: the cap locates on the camera, not on the servo."""
    st = stop_deg(p, "on")
    at = {"door": p["door_open_deg"], "on": st}
    lv, pl = placed_at(p, parts, "lever_onoff", at), placed_at(p, parts, "plunger", at)
    obst = parts["cap"] + pl
    tip = np.array(p["on_tip"], float)
    head_r = p["pl_head_d"] / 2
    lat = {}
    for ax in (0, 1):
        for sgn in (1, -1):
            s = 0.0
            while s < 3.0:  # 3 mm is plenty: report "3.05" as at least 3
                d = [0.0, 0.0, 0.0]
                d[ax] = sgn * (s + 0.05)
                off = np.hypot(*(tip[:2] + d[:2] - np.array(p["pl_c"], float)))
                if off > head_r - 0.5 or overlap(lv.translate(d), obst) > TOL:
                    break
                s += 0.05
            lat[f"{'+-'[sgn < 0]}{'XY'[ax]}"] = round(s, 2)
    # the plunger at its stop against the top plate (the button's hole cut in it) and the bezel ring
    c, r_btn = p["btn_on"], p["onoff_d"] / 2
    cam = (parts["camera"] + parts["camera_features"]) - mf.Manifold.cylinder(4.0, r_btn, r_btn, 48).translate([c[0], c[1], p["cam_top"] - 3.0])
    plat = {}
    for ax in (0, 1):
        for sgn in (1, -1):
            s = 0.0
            while s < r_btn:
                d = [0.0, 0.0, 0.0]
                d[ax] = sgn * (s + 0.05)
                if overlap(pl.translate(d), cam) > TOL:
                    break
                s += 0.05
            plat[f"{'+-'[sgn < 0]}{'XY'[ax]}"] = round(s, 2)
    cmd = st + OVER
    worst = travel_mm(p, "on", cmd - 3.0) - 1.5
    out = {"lateral_mm (source frame)": lat, "lateral_min_mm": min(lat.values()),
           "press_axis_too_far_mm": "any: ends on the stop", "commanded_travel_mm": round(travel_mm(p, "on", cmd), 2),
           "rest_gap_mm": round(-travel_mm(p, "on", REST_ON), 2), "push_at_R3_corner_mm": round(worst, 2),
           "R3_corner_reaches_stop": bool(worst >= p["stop_on"]),
           "plunger_on_button_lateral_mm (not gated)": plat, "plunger_on_button_min_mm": min(plat.values())}
    out["pass"] = bool(out["lateral_min_mm"] >= 1.5 and out["R3_corner_reaches_stop"])
    return {"on": out}


def run_liftout(p: dict, parts: dict) -> dict:
    """R6: tripod screw out, ON/OFF lever parked up; the camera with its cap and the plunger in it goes up LIFT_UP, then
    forward LIFT_FWD (1 mm steps)."""
    skip = {"usb_keepout", "cable_usb_camera", "lens_keepout", "tripod_access", "screws_cage_cap"}  # the side frame's two cap screws come out first
    ang = {"door": p["door_open_deg"], "on": PARK_ON}
    tf = file_tfs(p, ang)
    placed = {k: (v.transform(m34(tf[k])) if k in tf else v) for k, v in parts.items()}
    path = [(0, 0, dz) for dz in np.arange(0.5, LIFT_UP + 0.01, 1.0)] + [(0, -dy, LIFT_UP) for dy in np.arange(1.0, LIFT_FWD + 0.01, 1.0)]
    res = {}
    for label, movers, steps in (("camera with cap", set(CAMERA_SIDE), path),):
        hits = {}
        for d in steps:
            T = np.eye(4)
            T[:3, 3] = d
            for a in movers & set(placed):
                ma = placed[a].transform(m34(T))
                for b in placed:
                    if b in movers or b in skip:
                        continue
                    v = overlap(ma, placed[b])
                    if v > TOL:
                        hits.setdefault(f"{a} x {b}", [round(float(c), 1) for c in d])
        res[label] = hits or "clear"
    return res


def run_door(p: dict, meshes: dict) -> dict:
    """R9: open the battery door from 0 in 0.1 degree steps until it meets the camera plate, the baseplate or the table
    (Z = 0). Reports what it rests on; passes when that is the angle the model draws (door_open_deg), so the collision,
    view and floating checks see the door where it really is. R9's ledge clause is on_ledge."""
    parts = {k: to_mf(meshes[k]) for k in ("door", "camera_plate", "baseplate")}
    G = motion_groups(p)
    for a in np.arange(0.0, 40.0, 0.1):
        d = parts["door"].transform(m34(group_tf(p, G, "door", {"door": float(a)})))
        hit = [k for k in ("camera_plate", "baseplate") if d.min_gap(parts[k], 1.0) <= 0.05]
        if d.bounding_box()[2] <= 0.0:
            hit.append("table")
        if hit and a > 1.0:
            return {"rests_deg": round(float(a), 1), "on": hit, "model_deg": round(p["door_open_deg"], 2), "on_ledge": hit == ["camera_plate"],
                    "free_end_gap_mm": round(p["door_len"] * math.sin(math.radians(float(a))), 1),
                    "pass": bool(abs(a - p["door_open_deg"]) <= 0.3)}  # the model draws the door where it really rests
    return {"rests_deg": None, "pass": False}


def run_ribbon() -> dict:
    """R15: the Pi camera ribbon. Length at the planned setting and over every arm setting (height, reach and tilt in
    their slots), the cable to buy, and the direction the ribbon leaves each connector (along it: no twist). Clearance
    to every part, the lens keep-out, the screen view and the fingertip zones is in the collision, R5, R8 and R13 checks,
    which include the ribbon as a cable."""
    out = HERE / "ribbon.echo"
    subprocess.run(["openscad", "-D", 'part="none"', "-o", str(out), str(HERE / "ribbon.scad")], check=True, capture_output=True)
    r = json.loads(re.search(r"RIBBON(\{.*\})", out.read_text()).group(1).replace('\\"', '"'))
    out.unlink()
    unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)  # noqa: E731
    r["pi_straight"] = bool(abs(unit(r["pi_out"]) @ [0, 1, 0]) > 0.999)  # leaves the Pi's connector along +Y, flat
    r["module_straight"] = bool(unit(r["mod_in"]) @ unit(r["mod_axis"]) > 0.999)  # enters the module's connector along its slot
    r["pi_faces_mast"] = r["pi_conn_y"] < r["mast_front_y"]
    r["clip_under_arm_mm"] = round(r["arm_bottom"] - r["clip_top"], 2)
    r["pass"] = bool(r["max"][0] <= r["buy"] and r["loop"] >= 0 and r["pi_straight"] and r["module_straight"] and r["pi_faces_mast"] and r["clip_under_arm_mm"] > 0)
    return r


def run_floating(p: dict, meshes: dict) -> dict:
    """R16: no floating part. Every printed part and every mounted reference body (and every cable) must reach the
    baseplate through a chain of contacts: two bodies touch when their gap is 0.2 mm or less (an overlap counts: a
    screw in its hole, a plug in its socket). Screws are bodies of their own, so a screwed joint is a chain through the
    screw. A cable counts as held when it touches a held body, but nothing is held through a cable. Keep-out volumes are
    not parts and are left out. Levers at rest, door open."""
    skip = {"lens_keepout", "tripod_access", "usb_keepout"}
    D = p["door_open_deg"]
    tf = file_tfs(p, {"door": D, "on": REST_ON})
    parts = {k: (to_mf(v).transform(m34(tf[k])) if k in tf else to_mf(v)) for k, v in meshes.items() if k not in skip}
    names = sorted(parts)
    edges: dict[str, set] = {n: set() for n in names}
    near: dict[str, tuple] = {}
    for a, b in itertools.combinations(names, 2):
        g = parts[a].min_gap(parts[b], 5.0)
        for x, y in ((a, b), (b, a)):
            if g < near.get(x, (99.0, ""))[0]:
                near[x] = (round(g, 3), y)
        if g <= 0.2:
            edges[a].add(b)
            edges[b].add(a)
    seen, todo = {"baseplate"}, ["baseplate"]
    while todo:
        for m in edges[todo.pop()] - seen:
            seen.add(m)
            if not m.startswith("cable"):  # a cable hangs on what it touches; it holds nothing up
                todo.append(m)
    floating = sorted(set(names) - seen)
    return {"bodies": len(names), "exempt_keep_outs": sorted(skip | NOT_SOLID), "floating": {n: {"nearest": near[n][1], "gap_mm": near[n][0]} for n in floating},
            "pass": not floating}


def run_fingers(p: dict, meshes: dict, zones: dict) -> dict:
    """R13: each free button's fingertip cylinder (15 mm, 20 mm along its normal) against every rig body, with the
    ON/OFF lever at rest and parked. v4.2: OK and the arrow pad are free buttons too (no OK lever). Per button: what blocks it
    (mm3) and the nearest rig body (mm). The camera plate is the floor the zones stand on (they are cut at its top)."""
    ignore = {"camera", "lens", "camera_features", "buttons", "lcd", "door", "lens_keepout", "tripod_access", "usb_keepout"}
    btn = {k: np.array(v) for k, v in p["btn"].items()}
    out = {}
    for pose_name, ang in (("rest", {"door": p["door_open_deg"], "on": REST_ON}),
                           ("ON/OFF parked", {"door": p["door_open_deg"], "on": PARK_ON})):
        tf = file_tfs(p, ang)
        placed = {k: (to_mf(m).transform(m34(tf[k])) if k in tf else to_mf(m)) for k, m in meshes.items() if k not in ignore}
        for name, c in btn.items():
            top = c[2] >= p["cam_top"] - 0.01
            z0 = 2.0 if name == "shutter" else 1.0  # zones start at the button's top (shutter 2 mm proud, others 1)
            cyl = trimesh.creation.cylinder(radius=7.5, height=20.0, sections=48)
            cyl.apply_translation([0, 0, 10.0 + z0])
            if not top:
                cyl.apply_transform(rot("x", -90, (0, 0, 0)))
            cyl.apply_translation(c)
            zm = to_mf(cyl)
            if not top:  # cut at the camera plate's top: the plate is the floor a fingertip rests on
                zm = zm ^ mf.Manifold.cube([400, 400, 400]).translate([-200, -200, p["cam_z"]])
            hits, gap = {}, (99.0, "")
            for k, mm in placed.items():
                v = overlap(zm, mm)
                if v > TOL:
                    hits[k] = round(v, 2)
                if k != "camera_plate":
                    g = zm.min_gap(mm, 10.0)
                    if g < gap[0]:
                        gap = (round(g, 2), k)
            out.setdefault(name, {})[pose_name] = {"blocked_by": hits or "free", "nearest_mm": gap[0], "nearest": gap[1]}
    return out


def tip_mm(p: dict) -> dict:
    return {"on_mm_per_deg": round(p["L_on3"] * math.pi / 180, 3)}


def write_animation(p: dict) -> dict:
    """Per-file transforms in the EXPORTED (mirrored) frame: T_exp = MX T MX."""
    tl = timeline(p)
    G = motion_groups(p)
    anim = {"units": "mm", "frame": "viewer frame (manifest.json); each matrix is row-major 4x4, applied to the STL as exported",
            "duration_s": tl[-1][0],
            "story": "0-1 s battery door opens to its ledge; 1-1.5 s the ON/OFF lever pushes the plunger onto ON/OFF until "
                     "its head lands on the bushing; 1.5-2 s it holds; 2-2.5 s back to rest; 2.5-3 s the lever parks up "
                     "(the camera and cap, with the plunger, can then lift out)",
            "parts": {}}
    for g, d in G.items():
        for f in d["files"]:
            anim["parts"][f"stl/{f}.stl"] = [[t, np.round(MX @ group_tf(p, G, g, ang) @ MX, 5).tolist()] for t, ang in tl]
    anim["parts"]["stl/plunger.stl"] = [[t, np.round(MX @ plunger_tf(p, ang) @ MX, 5).tolist()] for t, ang in tl]
    (ROOT / "viewer" / "animation.json").write_text(json.dumps(anim, separators=(",", ":")))
    return anim


# ---------- Pi camera view ----------
def picam_pose(p: dict, arm_z: float, reach: float, tilt: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Lens front centre, optical axis, image right, image up. Head local frame as in cam_module() in harness.scad."""
    T = np.array([p["mast_x"] + p["mast_t"] + p["arm_t"], p["mast_y"] - reach, arm_z])
    R = rot("x", tilt, (0, 0, 0))[:3, :3]
    lens = T + R @ np.array([16.0, -26.5, 2.25])
    f = R @ np.array([0, -1.0, 0])
    up = R @ np.array([0, 0, 1.0])
    right = np.cross(f, up)
    return lens, f, right, up


def lcd_points(p: dict, w: float, h: float, step: float = 1.0) -> np.ndarray:
    xs = np.arange(LCD["cx"] - w / 2, LCD["cx"] + w / 2 + 1e-9, step)
    zs = np.arange(LCD["cz"] - h / 2, LCD["cz"] + h / 2 + 1e-9, step) + p["cam_z"]
    X, Z = np.meshgrid(xs, zs)
    return np.stack([X.ravel(), np.full(X.size, p["cam_rear"]), Z.ravel()], axis=1)


def project(pts, lens, f, r, u):
    d = pts - lens
    z = d @ f
    return d @ r / z, d @ u / z, np.linalg.norm(d, axis=1)


def view_eval(p, scene, labels, lens, f, r, u, w, h):
    pts = lcd_points(p, w, h)
    x, y, dist = project(pts, lens, f, r, u)
    inside = (np.abs(np.degrees(np.arctan(x))) <= PICAM["hfov"] / 2) & (np.abs(np.degrees(np.arctan(y))) <= PICAM["vfov"] / 2) & (dist > 0)
    tgt = pts + np.array([0, 0.05, 0])
    dirs = tgt - lens
    L = np.linalg.norm(dirs, axis=1)
    dirs /= L[:, None]
    org = lens + dirs * 0.5
    locs, iray, itri = scene.ray.intersects_location(org, dirs, multiple_hits=False)
    blocked = np.zeros(len(pts), bool)
    blocker = {}
    if len(iray):
        t = np.linalg.norm(locs - org[iray], axis=1)
        hit = t < (L[iray] - 0.5 - 0.1)
        blocked[iray[hit]] = True
        for ri, ti in zip(iray[hit], itri[hit]):
            blocker[labels[ti]] = blocker.get(labels[ti], 0) + 1
    fpx = PICAM["focal_mm"] / (PICAM["pixel_um"] / 1000)
    # pixels per mm along the LCD's X and Z, from neighbouring points 1 mm apart
    px = np.stack([x * fpx, y * fpx], 1)
    nx = len(np.arange(LCD["cx"] - w / 2, LCD["cx"] + w / 2 + 1e-9, 1.0))
    grid = px.reshape(-1, nx, 2)
    ppmm_x = np.linalg.norm(np.diff(grid, axis=1), axis=2)
    ppmm_z = np.linalg.norm(np.diff(grid, axis=0), axis=2)
    return {"in_frame_pct": round(100 * inside.mean(), 2), "visible_pct": round(100 * (~blocked).mean(), 2),
            "dist_min_mm": round(float(dist.min()), 1), "dist_max_mm": round(float(dist.max()), 1),
            "ppmm_x_min": round(float(ppmm_x.min()), 1), "ppmm_z_min": round(float(ppmm_z.min()), 1),
            "blockers": {k: v for k, v in sorted(blocker.items(), key=lambda kv: -kv[1])}}


def build_scene(meshes: dict, p: dict, angles: dict, skip: set) -> tuple[trimesh.Trimesh, list[str]]:
    tf = file_tfs(p, angles)
    ms, labels = [], []
    for k, m in meshes.items():
        if k in skip:
            continue
        m = m.copy()
        if k in tf:
            m.apply_transform(tf[k])
        ms.append(m)
        labels += [k] * len(m.faces)
    return trimesh.util.concatenate(ms), labels


def run_view(p: dict, meshes: dict) -> dict:
    skip = {"pi_camera", "cam_head", "cam_arm", "cam_bar", "screws", "lens_keepout", "tripod_access", "lcd"}
    D = p["door_open_deg"]
    rest = {"door": D, "on": REST_ON}
    # the arm, head and their screws move with the pose; the screws file also holds fixed screws, so keep it out of the
    # pose search and check it at the chosen pose below
    scene, labels = build_scene(meshes, p, rest, skip)
    best = None
    far = 0.0
    for z in np.arange(p["arm_z_min"], p["arm_z_max"] + 1e-9, 5.0):
        for reach in np.arange(50, p["arm_len"] - 21 + 1e-9, 3.0):
            for tilt in np.arange(-5, 65 + 1e-9, 5.0):
                lens, f, r, u = picam_pose(p, z, reach, tilt)
                pts = lcd_points(p, LCD_BRIEF["w"], LCD_BRIEF["h"], 4.0)
                x, y, dist = project(pts, lens, f, r, u)
                ok = (np.degrees(np.abs(np.arctan(x))).max() <= PICAM["hfov"] / 2 - 1.5
                                   and np.degrees(np.abs(np.arctan(y))).max() <= PICAM["vfov"] / 2 - 1.5
                                   and ((pts - lens) @ f > 0).all())
                far = max(far, float(dist.min()))
                if not ok or dist.min() < PICAM["min_focus_mm"] * 1.1:
                    continue
                v = view_eval(p, scene, labels, lens, f, r, u, LCD["w"], LCD["h"])
                key = (v["visible_pct"], v["ppmm_z_min"])
                if best is None or key > best[0]:
                    best = (key, float(z), float(reach), float(tilt), v)
    return {"camera": PICAM["name"], "farthest_nearest_point_any_pose_mm": round(far, 1),
            "best": {"arm_z": best[1], "arm_reach": best[2], "tilt": best[3], "metrics": best[4]} if best else None}


def view_at_pose(p: dict, meshes: dict, out_png: Path | None) -> dict:
    """Metrics at the pose in harness.scad, at every keyframe; PNG at the worst keyframe."""
    lens, f, r, u = picam_pose(p, p["arm_z"], p["arm_reach"], p["tilt"])
    res = {"pose": {"arm_z": p["arm_z"], "arm_reach": p["arm_reach"], "tilt": p["tilt"],
                    "lens": np.round(lens, 1).tolist(), "axis": np.round(f, 3).tolist()}, "keyframes": []}
    worst = None
    for t, ang in timeline(p)[::2]:
        scene, labels = build_scene(meshes, p, ang, {"pi_camera", "lens_keepout", "tripod_access", "lcd"})
        v = view_eval(p, scene, labels, lens, f, r, u, LCD["w"], LCD["h"])
        vb = view_eval(p, scene, labels, lens, f, r, u, LCD_BRIEF["w"], LCD_BRIEF["h"])
        res["keyframes"].append({"t": t, "lcd": v, "lcd_brief_size": {k: vb[k] for k in ("in_frame_pct", "visible_pct")}})
        if worst is None or v["visible_pct"] < worst[0]:
            worst = (v["visible_pct"], t, ang)
    res["worst_t"] = worst[1]
    if out_png:
        render(p, meshes, worst[2], lens, f, r, u, out_png, f"t = {worst[1]} s")
    return res


PALETTE = {"printed": (232, 185, 35), "camera": (90, 96, 104), "lcd": (30, 60, 110), "servo": (60, 120, 200),
           "finger": (217, 72, 72), "cable": (30, 30, 30), "board": (40, 140, 80), "other": (160, 160, 160)}


def color_of(name: str) -> tuple:
    if name.startswith("lever") or name.startswith("horn") or name.startswith("screw_lever") or name.startswith("plunger"):
        return PALETTE["finger"]
    if name.startswith("servo"):
        return PALETTE["servo"]
    if name.startswith("cable"):
        return PALETTE["cable"]
    if name in PRINTED:
        return PALETTE["printed"]
    if name in ("camera", "lens", "door", "buttons", "camera_features"):
        return PALETTE["camera"]
    if name in ("pi_zero", "breadboard", "relay"):
        return PALETTE["board"]
    return PALETTE["other"]


def render(p, meshes, ang, lens, f, r, u, out_png: Path, note: str) -> None:
    W, H = 1152, 648  # 4608 x 2592 / 4
    scene, labels = build_scene(meshes, p, ang, {"pi_camera", "usb_keepout", "lens_keepout", "tripod_access", "lcd"})
    fpx = PICAM["focal_mm"] / (PICAM["pixel_um"] / 1000) / 4
    jj, ii = np.meshgrid(np.arange(W), np.arange(H))
    dx = (jj.ravel() + 0.5 - W / 2) / fpx
    dy = -(ii.ravel() + 0.5 - H / 2) / fpx
    dirs = f[None, :] + dx[:, None] * r[None, :] + dy[:, None] * u[None, :]
    dirs /= np.linalg.norm(dirs, axis=1)[:, None]
    org = np.repeat((lens + f * 0.5)[None, :], len(dirs), 0)
    locs, iray, itri = scene.ray.intersects_location(org, dirs, multiple_hits=False)
    img = np.full((H * W, 3), 235, np.uint8)
    n = scene.face_normals[itri]
    shade = 0.35 + 0.65 * np.abs((n * dirs[iray]).sum(1))
    cols = np.array([color_of(labels[t]) for t in itri], float)
    lab = np.array([labels[t] for t in itri])
    on_lcd = (lab == "camera") & (np.abs(locs[:, 1] - p["cam_rear"]) < 0.05) & \
        (np.abs(locs[:, 0] - LCD["cx"]) <= LCD["w"] / 2) & (np.abs(locs[:, 2] - p["cam_z"] - LCD["cz"]) <= LCD["h"] / 2)
    cols[on_lcd] = PALETTE["lcd"]
    grid = on_lcd & ((np.mod(locs[:, 0] - LCD["cx"], 10) < 0.4) | (np.mod(locs[:, 2] - p["cam_z"] - LCD["cz"], 10) < 0.4))
    cols[grid] = (120, 170, 240)
    img[iray] = np.clip(cols * shade[:, None], 0, 255).astype(np.uint8)
    im = Image.fromarray(img.reshape(H, W, 3)).transpose(Image.FLIP_LEFT_RIGHT)  # source frame is mirrored: show the real view
    d = ImageDraw.Draw(im)
    d.text((10, 10), f"{PICAM['name']} ({PICAM['hfov']:.0f} x {PICAM['vfov']:.0f} deg), arm_z {p['arm_z']}, reach {p['arm_reach']}, tilt {p['tilt']}; {note}", fill=(0, 0, 0))
    d.text((10, 24), f"real view (not mirrored). Dark blue + 10 mm grid: LCD active area {LCD['w']} x {LCD['h']} (16:9, place estimated); red: lever and plunger; blue: servo; yellow: printed", fill=(0, 0, 0))
    im.save(out_png)


# ---------- Gridfinity ----------
def run_gridfinity(p: dict, meshes: dict) -> dict:
    """Foot profile against the standard (kennetek gridfinity-rebuilt standard.scad: 0.8 chamfer, 1.8 straight,
    2.15 chamfer, top 41.5 mm, r 3.75) and the cell each foot stands in on the 3 x 9 baseplate."""
    pitch = p["gf_pitch"]
    row1 = p["cp_cy"] - 3 * pitch
    spec = [(0.01, 35.6), (0.79, 37.2 - 0.02), (1.5, 37.2), (2.59, 37.2), (4.74, 41.5 - 0.02)]
    out = {}
    plate_x, plate_y = (-1.5 * pitch, 1.5 * pitch), (row1 - pitch / 2, row1 + 8.5 * pitch)
    for k in ["camera_plate", "pi_bin", "elec_bin"]:  # source frame
        m = meshes[k]
        mm = to_mf(m)
        feet = []
        for comp in mm.slice(0.01).decompose():
            (minx, miny), (maxx, maxy) = np.array(comp.bounds()).reshape(2, 2)
            cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
            col = (cx + pitch) / pitch
            row = (cy - row1) / pitch + 1
            feet.append({"cell": f"col {round(col) + 1} row {round(row)}",
                         "off_grid_mm": round(float(max(abs(col - round(col)), abs(row - round(row))) * pitch), 3),
                         "size": [round(maxx - minx, 2), round(maxy - miny, 2)]})
        prof = []
        for z, w in spec:
            sizes = sorted({round(float(min(np.ptp(np.array(c.bounds()).reshape(2, 2), axis=0))), 2) for c in mm.slice(z).decompose()})
            prof.append({"z": z, "spec_mm": w, "model_mm": sizes})
        b = m.bounds
        out[k] = {"feet": feet, "profile": prof,
                  "inside_baseplate": bool(b[0][0] >= plate_x[0] - 1e-6 and b[1][0] <= plate_x[1] + 1e-6 and b[0][1] >= plate_y[0] and b[1][1] <= plate_y[1]),
                  "bounds_xy": np.round(b[:, :2], 2).tolist()}
    others = {}
    for k in PRINTED:
        b = meshes[k].bounds
        others[k] = {"bounds_xy": np.round(b[:, :2], 2).tolist(),
                     "inside_baseplate": bool(b[0][0] >= plate_x[0] - 1e-6 and b[1][0] <= plate_x[1] + 1e-6 and b[0][1] >= plate_y[0] and b[1][1] <= plate_y[1])}
    return {"bins": out, "all_parts": others, "baseplate_xy": [plate_x, plate_y]}


# ---------- thin walls and overhangs, in print pose ----------
def run_print_geometry() -> dict:
    out = {}
    for f in sorted((ROOT / "stl").glob("*.stl")):
        m = trimesh.load(f, force="mesh")
        # wall thickness: from points on each face, inward along the normal, to the next surface
        pts, fi = trimesh.sample.sample_surface_even(m, 4000, seed=1)
        n = m.face_normals[fi]
        org = pts - n * 0.01
        locs, iray, _ = m.ray.intersects_location(org, -n, multiple_hits=False)
        th = np.full(len(pts), np.inf)
        th[iray] = np.linalg.norm(locs - org[iray], axis=1)
        limit = 1.6 if f.stem in LOAD_PATH else 1.2  # owner: no wall under 1.6 mm on a load path
        thin = np.isfinite(th) & (th < limit - 0.02)  # 0.02: the ray step
        # overhang: faces facing down steeper than 45 degrees from vertical, above the bed
        zmin = m.bounds[0][2]
        down = (m.face_normals[:, 2] < -math.cos(math.radians(45))) & (m.triangles_center[:, 2] > zmin + 0.2)
        thin_pts = pts[thin]
        out[f.stem] = {"size": np.round(m.extents, 1).tolist(), "volume_cm3": round(m.volume / 1000, 2), "watertight": bool(m.is_watertight),
                       "bed_contact_mm2": round(float(m.area_faces[(m.face_normals[:, 2] < -0.999) & (m.triangles_center[:, 2] < zmin + 0.01)].sum()), 0),
                       "min_wall_mm": round(float(th[np.isfinite(th)].min()), 2), "limit_mm": limit, "thin_pct": round(100 * thin.mean(), 1),
                       "thin_at": np.round(thin_pts[:5], 1).tolist(),
                       "overhang_mm2": round(float(m.area_faces[down].sum()), 0)}
    return out


# ---------- enclosed voids: a cavity a part must enter has to open to the outside ----------
def section_xy(m: trimesh.Trimesh, z: float):
    """The part's cross-section at height z (print pose) as one shapely geometry, or None."""
    from shapely.ops import unary_union
    sec = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if sec is None:
        return None
    return unary_union(sec.to_2D(to_2D=np.eye(4))[0].polygons_full)


def run_voids(root: Path = ROOT, layer: float = 0.2) -> dict:
    """Every print STL in print pose, sliced every layer: each hole inside a section (an interior ring) is followed up
    and down through the layers where it overlaps itself. It is enclosed when material closes it both below its
    lowest layer and above its highest one (a pocket or a sealed tunnel): nothing can be pushed into it from outside.
    A through hole, a slot, a blind pilot or a window open on one side is not. The horn tunnels get their own check:
    at lv_mid (the horn arm's middle layer) the lever's section has no hole bigger than a round pilot, so the tunnel
    reaches the outline and the horn arm slides in from the edge, its hub outside the lever."""
    from shapely.geometry import Polygon
    p = params()
    out: dict = {}
    for f in sorted((root / "stl").glob("*.stl")):
        m = trimesh.load(f, force="mesh")
        z0, z1 = m.bounds[:, 2]
        holes: list[dict] = []
        prev: list[tuple[Polygon, dict]] = []
        for z in np.arange(z0 + layer / 2, z1, layer):
            g = section_xy(m, float(z))
            cur = []
            for poly in (getattr(g, "geoms", [g]) if g is not None else []):
                for r in poly.interiors:
                    h = Polygon(r)
                    if h.area < 0.05:
                        continue
                    track = next((t for q, t in prev if q.intersects(h)), None)
                    if track is None:
                        track = {"z": [float(z), float(z)], "area_mm2": 0.0, "pt": h.representative_point()}
                        holes.append(track)
                    track["z"][1] = float(z)
                    track["area_mm2"] = max(track["area_mm2"], h.area)
                    cur.append((h, track))
            prev = cur
        rows = []
        for t in holes:
            def solid(zz: float) -> bool:
                if zz <= z0 or zz >= z1:
                    return False
                g = section_xy(m, zz)
                return bool(g is not None and g.contains(t["pt"]))
            enclosed = solid(t["z"][0] - layer) and solid(t["z"][1] + layer)
            if enclosed:
                rows.append({"at_xy": [round(t["pt"].x, 1), round(t["pt"].y, 1)], "z": [round(v, 1) for v in t["z"]], "area_mm2": round(t["area_mm2"], 1)})
        out[f.stem] = {"enclosed": rows}
        if f.stem == "lever_onoff":
            z = 2 + (p["horn_t"] + p["horn_fit"]) / 2  # lv_mid: the lever's servo-side face is the bed
            g = section_xy(m, z)
            big = [round(Polygon(r).area, 1) for poly in getattr(g, "geoms", [g]) for r in poly.interiors if Polygon(r).area > 3 * math.pi * (p["m3_tap"] / 2) ** 2]
            out[f.stem]["tunnel_open"] = not big
            out[f.stem]["holes_at_lv_mid_mm2"] = big
    out["pass"] = all(not v["enclosed"] and v.get("tunnel_open", True) for k, v in out.items() if k != "pass")
    return out


# ---------- R21: cage walls 1.8 mm, except round the SG90 tab pilots (the servo sets that 1.6 mm) ----------
CAGE = ["camera_plate", "top_frame"]   # v4.1: the side frames are part of the camera plate, the hanger part of the top frame
CAGE_REGION = {"camera_plate": lambda q: np.abs(q[:, 0]) >= 62.5}   # the camera plate: its side frames and their joins only
CAGE_WALL = 1.8


def run_cage_walls(p: dict, meshes: dict) -> dict:
    """Rays from 4000 surface points of each cage part (assembly frame), inward along the normal, to the next surface.
    A point thinner than CAGE_WALL fails unless it lies within 2.6 mm of an SG90 tab pilot's axis (both along X)."""
    pil = [(p["on_sy"], z) for z in p["on_pilot_z"]]
    out = {}
    for k in CAGE:
        m = meshes[k]
        pts, fi = trimesh.sample.sample_surface_even(m, 4000, seed=1)
        n = m.face_normals[fi]
        org = pts - n * 0.01
        locs, iray, _ = m.ray.intersects_location(org, -n, multiple_hits=False)
        th = np.full(len(pts), np.inf)
        th[iray] = np.linalg.norm(locs - org[iray], axis=1)
        thin = np.isfinite(th) & (th < CAGE_WALL - 0.02)
        near_pilot = np.zeros(len(pts), bool)
        for y, z in pil:
            near_pilot |= np.hypot(pts[:, 1] - y, pts[:, 2] - z) < 2.6
        bad = thin & ~near_pilot & CAGE_REGION.get(k, lambda q: np.ones(len(q), bool))(pts)
        out[k] = {"min_wall_mm": round(float(th[np.isfinite(th)].min()), 2), "min_wall_off_pilots_mm": round(float(th[np.isfinite(th) & ~near_pilot].min()), 2),
                  "thin_off_pilots": int(bad.sum()), "at": np.round(pts[bad][:5], 1).tolist()}
    out["pass"] = all(v["thin_off_pilots"] == 0 for k, v in out.items() if k != "pass")
    return out


# ---------- print files are the assembly parts, turned: no mirror image ----------
def run_handedness(root: Path = ROOT) -> dict:
    """Each print file (print-now/ and stl/) against its assembly mesh (viewer/stl/, mirrored back like load_all): ICP
    with a rotation and translation only, and again with a reflection allowed. A print file is a mirror image when the
    reflection fits clearly better. Seeded, so the verdict repeats. Parts with no assembly mesh are listed, not judged."""
    out: dict = {}
    for d in ("print-now", "stl"):
        for f in sorted((root / d).glob("*.stl")):
            v = root / "viewer" / "stl" / f.name
            if not v.exists():
                out[f"{d}/{f.name}"] = {"checked": False, "why": "no assembly mesh"}
                continue
            a, b = trimesh.load(f, force="mesh"), trimesh.load(v, force="mesh")
            costs = {}
            for refl in (False, True):
                np.random.seed(1)
                costs[refl] = float(trimesh.registration.mesh_other(a, b, samples=1000, scale=False, reflection=refl, icp_first=20, icp_final=60)[1])
            mirrored = costs[True] < 0.5 * costs[False] and costs[False] - costs[True] > 0.01
            out[f"{d}/{f.name}"] = {"checked": True, "rigid_cost": round(costs[False], 4), "with_reflection_cost": round(costs[True], 4), "mirrored": mirrored}
    out["pass"] = not any(r.get("mirrored") for r in out.values() if isinstance(r, dict))
    return out


# ---------- fasteners: thread engagement and grip along each screw axis ----------
def run_fasteners(p: dict, meshes: dict) -> list[dict]:
    """Screw list from the screws files: each M3 is found as a head (d 5.5) with its shank. For each, rays parallel to
    the axis at r 1.0 (inside the pilot: must be free), r 1.45 (between pilot 1.4 and thread 1.5: tapped material) and
    r 2.2 (inside the head, outside a 1.7 clearance hole: all material the screw passes)."""
    printed_parts = [meshes[k] for k in PRINTED]

    def inside_any(q: np.ndarray) -> np.ndarray:
        """Per part: a concatenation of touching parts breaks the ray-parity test."""
        r = np.zeros(len(q), bool)
        for m in printed_parts:
            lo, hi = m.bounds
            near = np.all((q >= lo - 1e-6) & (q <= hi + 1e-6), axis=1)
            if near.any():
                r[near] |= m.contains(q[near])
        return r
    screws = []
    for name in ("screws", "screw_lever_onoff", "screws_cage_cap"):
        for body in meshes[name].split(only_watertight=False):
            screws.append(body)
    rows = []
    for b in screws:
        # axis: the longest principal direction; head = the end with the wide cross-section
        c = b.center_mass
        ev = np.linalg.eigh(b.moment_inertia)[1]
        cand = [ev[:, i] for i in range(3)]
        ext = [np.ptp(b.vertices @ a) for a in cand]
        a = cand[int(np.argmax(ext))]
        s = b.vertices @ a
        lo, hi = s.min(), s.max()
        rad = lambda sv: np.linalg.norm((b.vertices - c) - np.outer((b.vertices - c) @ a, a), axis=1)[np.abs(s - sv) < 0.6].max()
        if rad(lo + 0.3) < rad(hi - 0.3):
            a, s = -a, -s
            lo, hi = s.min(), s.max()
        head_top = c + a * (lo - c @ a)  # a now points from head to tip
        r_all = np.linalg.norm((b.vertices - c) - np.outer((b.vertices - c) @ a, a), axis=1)
        shank_start = head_top + a * 3.0
        length = hi - lo - 3.0
        perp = np.cross(a, [0, 0, 1.0] if abs(a[2]) < 0.9 else [1.0, 0, 0])
        perp /= np.linalg.norm(perp)
        perp2 = np.cross(a, perp)

        def material(r: float, start: np.ndarray, L: float) -> float:
            """Length along [0, L] where all four rays at radius r are inside printed material."""
            ss = np.linspace(0.05, L - 0.05, int(L / 0.1))
            inside = np.ones(len(ss), bool)
            for d in (perp, -perp, perp2, -perp2):
                q = start[None, :] + d * r + np.outer(ss, a)
                inside &= inside_any(q)
            return float(inside.sum() * (ss[1] - ss[0]))

        def any_material(r: float, start, L) -> float:
            ss = np.linspace(0.05, L - 0.05, int(L / 0.1))
            inside = np.zeros(len(ss), bool)
            for d in (perp, -perp, perp2, -perp2):
                inside |= inside_any(start[None, :] + d * r + np.outer(ss, a))
            return float(inside.sum() * (ss[1] - ss[0]))

        under_head = any_material(2.2, shank_start - a * 0.3, 0.8)
        rows.append({"at": np.round(shank_start, 1).tolist(), "axis": np.round(a, 2).tolist(), "length_mm": round(length, 1),
                     "thread_mm": round(material(1.45, shank_start, length), 1),
                     "bottoming_mm": round(material(1.0, shank_start, length), 1),
                     "head_seated": under_head > 0.1})
    return rows


def write_collisions(m: dict) -> list[str]:
    """collisions.txt: every overlap above TOL, intended ones with their reason; returns the defects."""
    L = [f"Pairwise mesh intersection (manifold3d), viewer/stl in assembly position. Overlap counted above {TOL} mm3;",
         "touching faces (screw head on a face, camera on the plate, foot in the baseplate) give 0 and are not listed.",
         f"Static (levers at rest, door on its ledge): {m['static_pairs']} pairs.", ""]
    defects = []
    for x in m["static"]:
        L.append(f"  {'intended' if x['intended'] else 'DEFECT  '}  {x['a']} x {x['b']}: {x['mm3']} mm3" + (f"  ({x['intended']})" if x["intended"] else ""))
        if not x["intended"]:
            defects.append(f"static {x['a']} x {x['b']}")
    L += ["", f"Keyframes: {len(m['keyframes'])} (every 0.05 s of viewer/animation.json), moving parts against all parts."]
    seen: dict = {}
    for k in m["keyframes"]:
        for o in k["overlaps"]:
            key = (o["a"], o["b"], o["intended"])
            seen.setdefault(key, []).append(k["t"])
    for (a, b, why), ts in sorted(seen.items()):
        L.append(f"  {'intended' if why else 'DEFECT  '}  {a} x {b}: t {min(ts)}-{max(ts)} s" + (f"  ({why})" if why else ""))
        if not why:
            defects.append(f"keyframe {a} x {b}")
    L += ["", f"Sweeps, {SWEEP_STEP} deg steps (the ON/OFF lever from parked to past the press, with the plunger; the door):"]
    for g, rows in m["sweeps"].items():
        agg: dict = {}
        for r in rows:
            agg.setdefault((r["a"], r["b"], r["intended"]), []).append(r["deg"])
        for (a, b, why), ds in sorted(agg.items()):
            lo, hi = min(ds), max(ds)
            plan = {"on": (PARK_ON, m["press_deg"]["on"] + OVER_MAX)}.get(g, (-1e9, 1e9))
            inside_plan = hi >= plan[0] and lo <= plan[1]
            tag = "intended" if why else ("DEFECT  " if inside_plan else "limit   ")
            L.append(f"  {g:4s} {tag}  {a} x {b}: {lo} to {hi} deg" + (f"  ({why})" if why else ("" if inside_plan else "  (outside the planned travel: software limit)")))
            if tag.startswith("DEFECT"):
                defects.append(f"sweep {g} {a} x {b}")
    L += ["", f"Lift-out (tripod screw out, ON/OFF lever parked up, everything else in place): up {LIFT_UP:.0f} mm, then {LIFT_FWD:.0f} mm toward the lens, 1 mm steps:"]
    for k, v in m["liftout"].items():
        L.append(f"  {k}: {v if v == 'clear' else 'BLOCKED ' + str(v)}")
        if v != "clear":
            defects.append(f"lift-out {k}")
    L += ["", f"Result: {'PASS' if not defects else 'FAIL: ' + '; '.join(defects)}"]
    (HERE / "collisions.txt").write_text("\n".join(L) + "\n")
    return defects


def main() -> int:
    p = params()
    meshes = load_all()
    zones = {k: meshes.pop(k) for k in NOT_SOLID if k in meshes}
    res: dict = {"params": p, "tip": tip_mm(p)}
    what = sys.argv[1:] or ["motion", "fingers", "view", "gridfinity", "printgeo", "cagewalls", "voids", "handedness", "fasteners", "ribbon", "floating", "door"]
    if "motion" in what:
        res["motion"] = run_motion_and_collisions(p, meshes)
        res["collision_defects"] = write_collisions(res["motion"])
        write_animation(p)
    if "search" in what:
        res["view_search"] = {}
        for cam in (PICAM_STD, PICAM_WIDE):
            PICAM.clear()
            PICAM.update(cam)
            res["view_search"][cam["name"]] = r = run_view(p, meshes)
        PICAM.clear()
        PICAM.update(PICAM_STD if "std" in what else PICAM_WIDE)
    if "view" in what:
        res["view"] = view_at_pose(p, meshes, HERE / "camera_view.png")
    if "fingers" in what:
        res["fingers"] = run_fingers(p, meshes, zones)
    if "gridfinity" in what:
        res["gridfinity"] = run_gridfinity(p, meshes)
    if "printgeo" in what:
        res["printgeo"] = run_print_geometry()
    if "cagewalls" in what:
        res["cagewalls"] = run_cage_walls(p, meshes)
    if "handedness" in what:
        res["handedness"] = run_handedness()
    if "voids" in what:
        res["voids"] = run_voids()
    if "fasteners" in what:
        res["fasteners"] = run_fasteners(p, meshes)
    if "ribbon" in what:
        res["ribbon"] = run_ribbon()
    if "floating" in what:
        res["floating"] = run_floating(p, meshes)
    if "door" in what:
        res["door"] = run_door(p, meshes)
    old = json.loads((HERE / "results.json").read_text()) if (HERE / "results.json").exists() else {}
    old.update(res)
    (HERE / "results.json").write_text(json.dumps(old, indent=1, default=str))
    print(json.dumps({k: v for k, v in res.items() if k != "params"}, indent=1, default=str)[:20000])
    mo = res.get("motion", {})
    failed = (res.get("collision_defects") or not res.get("ribbon", {"pass": True})["pass"] or not res.get("floating", {"pass": True})["pass"]
              or not res.get("door", {"pass": True})["pass"] or not res.get("voids", {"pass": True})["pass"] or not res.get("handedness", {"pass": True})["pass"] or not res.get("cagewalls", {"pass": True})["pass"] or not all(v["pass"] for v in mo.get("travel", {}).values()) or not all(v["pass"] for v in mo.get("tolerance", {}).values()))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
