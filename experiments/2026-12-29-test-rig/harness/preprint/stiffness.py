"""Stiffness check (R17, R18), v4.2: linear-elastic finite elements of the ON/OFF press, plunger and cage.

Run: uv run --no-project --with scikit-fem --with trimesh --with manifold3d --with numpy --with scipy --with pyamg \
    --with rtree --with embreex python preprint/stiffness.py [cage|validate ...]
Model (fea_core.py): every body from fea.scad (source frame, horn fit closed) filled into one grid of 1 mm cubes
(trilinear hex elements). Bodies listed in BONDS share nodes where they touch. Every other pair is kept apart (the cells
of the second body that touch the first are dropped). The SG90 with its horn is a rigid body and bonds to the hanger
through its tabs only; its gear play is not in it. The camera is rigid: the cap's pads on it are fixed, and the camera
plate is fixed at Z 5, the top of its Gridfinity feet in the baseplate.
PETG: 1.5 GPa, the Prusament PETG sheet's lowest printed value (see E_PETG); parts printed solid.
v4.2 bodies: the camera plate with both side frames, the top frame with the ON/OFF hanger, the cap with the plunger's
bushing, the plunger at its stop (head on the bushing; its body drawn 3.5 mm across so it stays apart from the bore),
the ON/OFF lever. The OK side is gone.
Load cases:
  stall: the head lies on the bushing and the servo stalls at its highest torque, T = 0.186 N m (1.9 kg cm, the
         received SG90): F = T / r (r: the nose's horizontal distance from the shaft) pushes the head down and, opposite,
         the nose up. The stop path is plunger, bushing, cap, camera: the plunger tip's travel down is how far ON/OFF is
         pushed past the stop. The drive path (lever, servo, hanger, top frame, side frames) gives too: that is how much
         further the servo turns, which the commanded overtravel must cover.
  press: before the stop, the button holds the plunger; the lever's push at the lowest torque (0.137 N m / r) acts up on
         the nose: the drive path's give, also covered by the overtravel.
Joints: JOINT_MM per screwed joint or printed contact in series: in the stop path the head on the bushing (one contact);
in the drive path the SG90 tabs on the hanger, the top frame on the side frames, and the horn clamp.
Reported: travels in mm, x 1.1 for the voxel model's stiffness error (validate: -8.4 % on a 3 mm cantilever, -3 % at
6 mm). Passes when the stop path keeps MARGIN under LIMIT_MM with its contact, and the drive path's give with its joints is
under half the commanded overtravel past the stop. Writes stiffness.json next to this file.
"""
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fea_core  # noqa: E402

# PETG (REQUIREMENTS.md, "Material"): Prusament PETG technical data sheet, version 1.1, 16-02-2022
# (https://storage.googleapis.com/prusa3d-content-prod-14e8-wordpress-prusament-prod/2023/10/9f8d2165-tds_prusament-petg_n_en.pdf),
# printed specimens, 100 % infill: tensile modulus 1.5 +-0.1 GPa horizontal, 1.6 vertical xz (ISO 527-1); flexural
# 1.7 / 1.6 GPa (ISO 178). The lowest printed value, 1.5 GPa, with no layer factor on top: the sheet's values are
# already as printed. The owner's filament is not known.
E_PETG = 1500.0
NU = 0.38
E_RIGID = 20000.0      # 15 x PETG: rigid next to the printed parts, and the solver stays well conditioned
PITCH = 1.0
KNOCK = 1.1            # validation: the voxel model is up to 8.4 % too stiff on 3 mm walls at 1 mm cells
LIMIT_MM = 0.15        # R17: half the 0.3 mm stop overtravel past the click
MARGIN = 0.30          # R17, R18: each nose stays 30 % under the limit with its joints (0.105 mm)
JOINT_MM = 0.02        # play of one screwed PETG joint (assumption, not measured; settle it with a dial indicator on one
                       # screwed joint of the rig under the press force)
# v4.2: joints in series, in each path
STOP_JOINTS = ["plunger head on the bushing (printed contact)"]
DRIVE_JOINTS = ["SG90 tabs on the hanger (part of the top frame)", "top frame on the side frames (6 x M3 x 16)", "horn clamp in the lever"]
T_STALL = 0.186
T_LOW = 0.137          # the lowest stall torque, 1.4 kg cm at 4.8 V (PARTS.md)
OVER_DEG = 9.0         # the software press: this far past the stop angle (preprint.py OVER)
RIGID = ["servo_onoff"]
DESIGNS = {
    "cage": {"bodies": ["camera_plate", "top_frame", "cap", "plunger", "lever_onoff"] + RIGID,
             "bonds": [("camera_plate", "top_frame"), ("top_frame", "servo_onoff"), ("servo_onoff", "lever_onoff"), ("camera_plate", "cap"),
                       ("cap", "plunger")]},
}


def export(src: Path, n: str, td: Path) -> trimesh.Trimesh:
    out = td / f"{n}.stl"
    subprocess.run(["openscad", "-q", "-D", f'n="{n}"', "--export-format", "binstl", "-o", str(out), str(src)], check=True, capture_output=True)
    return trimesh.load(out, force="mesh")


def points(src: Path) -> dict:
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "p.echo"
        subprocess.run(["openscad", "-D", 'n="none"', "-o", str(out), str(src)], check=True, capture_output=True)
        return json.loads(re.search(r"FEA(\{.*\})", out.read_text()).group(1).replace('\\"', '"'))


def run(design: str, src: Path = HERE / "fea.scad") -> dict:
    d = DESIGNS[design]
    P = points(src)
    import hashlib
    key = hashlib.sha256((src.read_bytes() + (src.parent.parent / "harness.scad").read_bytes())).hexdigest()[:16]
    cache = Path(tempfile.gettempdir()) / f"epm2-fea-{key}"   # bodies depend only on the two sources
    cache.mkdir(exist_ok=True)
    def get(n):
        f = cache / f"{n}.stl"
        return trimesh.load(f, force="mesh") if f.exists() else export(src, n, cache)
    with ThreadPoolExecutor(8) as ex:
        meshes = dict(zip(d["bodies"], ex.map(get, d["bodies"])))
    counts = {}
    leaky = [n for n, mm in meshes.items() if not mm.is_watertight]
    assert not leaky, f"bodies that are not closed solids (the cell test needs closed meshes): {leaky}"
    L, lo, names = fea_core.voxelize(meshes, PITCH, 5.0)
    bonded = {frozenset(b) for b in d["bonds"]}
    order = names  # the later body of a pair loses its touching cells
    apart = [(a, b) for i, a in enumerate(order) for b in order[i + 1:] if frozenset((a, b)) not in bonded]
    fea_core.separate(L, names, apart)
    m, mat = fea_core.hex_mesh(L, lo, PITCH)
    counts = {nm: int((mat == k).sum()) for k, nm in enumerate(names)}
    empty = [nm for nm, c in counts.items() if c == 0]
    assert not empty, f"bodies with no cells: {empty} ({ {nm: bool(meshes[nm].is_watertight) for nm in empty} })"
    E = np.where(np.isin(mat, [names.index(r) for r in RIGID]), E_RIGID, E_PETG)
    # nodes of each body
    owner = {}
    for k, nm in enumerate(names):
        owner[nm] = np.zeros(m.p.shape[1], bool)
        owner[nm][np.unique(m.t[:, mat == k])] = True
    x = m.p
    fixed = np.isclose(x[2], 5.0) & (np.abs(x[0]) <= 63.0)   # the plate's feet in the baseplate; the side frames' feet (beside it, on the table) are left free
    cap = owner["cap"]
    below = x[2] < P["cam_top"] + 0.6
    fixed |= cap & ((np.abs(x[2] - P["cam_top"]) < 0.6) | (below & (np.abs(x[1] - P["cam_rear"]) < 0.6)) | (below & (np.abs(x[0] - P["cam_right"]) < 0.6)))

    def near(body, p, r):
        dd = np.linalg.norm(x - np.asarray(p, float)[:, None], axis=0)
        sel = owner[body] & (dd <= r)
        if not sel.any():
            sel = owner[body] & (dd <= dd[owner[body]].min() + 1e-6)
        return sel

    res = {"design": design, "cells": counts, "pitch_mm": PITCH, "elements": int(m.t.shape[1]), "E_petg_MPa": E_PETG, "knock": KNOCK, "limit_mm": LIMIT_MM, "tips": {}}
    floating = fea_core.components_without_support(m, fixed)
    assert not floating, f"pieces with no support (element counts): {floating}"
    z = np.array([0.0, 0.0, 1.0])
    tip, shaft = np.array(P["on_tip"], float), np.array(P["on_shaft"], float)
    r_h = float(shaft[1] - tip[1])                      # the nose's horizontal arm: the head takes a vertical push
    F_s, F_p = T_STALL * 1000.0 / r_h, T_LOW * 1000.0 / r_h
    nose = near("lever_onoff", tip + 2.0 * z, 2.5)      # the nose 2 mm up from its tip: a few cells to load and read
    head = near("plunger", np.array(P["head_top"]) - 1.0 * z, 2.5)
    pl_tip = near("plunger", np.array(P["pl_tip"]) + 1.5 * z, 1.8)
    jobs = []
    fn = np.zeros((x.shape[1], 3)); fn[head] -= F_s * z / head.sum(); fn[nose] += F_s * z / nose.sum(); jobs.append(fn)   # stall
    fn = np.zeros((x.shape[1], 3)); fn[nose] += F_p * z / nose.sum(); jobs.append(fn)                                     # press
    U_s, U_p = fea_core.solve(m, E, NU, fixed, jobs, rigid=[owner[r] for r in RIGID])
    t = {"stall_N": round(F_s, 1), "press_N": round(F_p, 1), "nose_arm_mm": round(r_h, 1)}
    t["stall_tip_mm"] = round(-float(U_s[pl_tip].mean(axis=0) @ z) * KNOCK, 4)                       # ON/OFF pushed past the stop
    t["stall_drive_gap_mm"] = round(float((U_s[nose].mean(axis=0) - U_s[head].mean(axis=0)) @ z) * KNOCK, 4)   # the servo turns this much further
    t["press_drive_mm"] = round(float(U_p[nose].mean(axis=0) @ z) * KNOCK, 4)
    t["stop_joints"], t["drive_joints"] = STOP_JOINTS, DRIVE_JOINTS
    t["stall_total_mm"] = round(abs(t["stall_tip_mm"]) + JOINT_MM * len(STOP_JOINTS), 4)
    t["drive_total_mm"] = round(abs(t["stall_drive_gap_mm"]) + JOINT_MM * len(DRIVE_JOINTS), 4)
    t["press_total_mm"] = round(abs(t["press_drive_mm"]) + JOINT_MM * len(DRIVE_JOINTS), 4)
    L_c = float(np.hypot(shaft[1] - tip[1], shaft[2] - (tip[2] + P["on_rtip"])))
    phi = np.arctan2(shaft[2] - (tip[2] + P["on_rtip"]), shaft[1] - tip[1])
    th = np.arcsin(P["stop_on"] / L_c + np.sin(phi)) - phi
    t["overtravel_mm"] = round(float(L_c * (np.sin(phi + th + np.radians(OVER_DEG)) - np.sin(phi + th))), 3)   # nose travel commanded past the stop
    t["margin"] = round(1.0 - t["stall_total_mm"] / LIMIT_MM, 3)
    t["drive_ratio"] = round(max(t["drive_total_mm"], t["press_total_mm"]) / t["overtravel_mm"], 4)
    t["pass"] = bool(t["margin"] >= MARGIN and t["drive_ratio"] <= 0.5)
    res["tips"]["on"] = t
    res["margin_required"] = MARGIN
    res["by_body"] = {f"on_{c}": {nm: round(float(U[owner[nm]].mean(axis=0) @ z) * KNOCK, 4) for nm in names} for c, U in (("stall", U_s), ("press", U_p))}
    res["pass"] = t["pass"]
    res["sources_sha256"] = sources()
    return res


def sources() -> dict:
    """The files the result depends on: the release gate accepts the result only for these exact files."""
    import hashlib
    return {str(f.relative_to(HERE.parent)): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in (HERE.parent / "harness.scad", HERE / "fea.scad", HERE / "fea_core.py", HERE / "stiffness.py")}


def validate() -> dict:
    rows = [fea_core.cantilever(t, PITCH) for t in (10.0, 6.0, 3.0)]
    return {"cantilevers": rows, "pass": all(abs(r["error_pct"]) <= 100 * (KNOCK - 1) for r in rows)}


if __name__ == "__main__":
    names = sys.argv[1:] or ["validate", "cage"]
    allres = {n: (validate() if n == "validate" else run(n)) for n in names}
    old = json.loads((HERE / "stiffness.json").read_text()) if (HERE / "stiffness.json").exists() else {}
    old.update(allres)
    (HERE / "stiffness.json").write_text(json.dumps(old, indent=1, default=float))
    print(json.dumps(allres, indent=1, default=float))
    sys.exit(0 if all(r["pass"] for r in allres.values()) else 1)
