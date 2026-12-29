"""Release gate for the E-PM2 harness: refuses (exit 1) unless every check passes.

Usage: uv run python release/check_release.py [ROOT] [--bed X Y Z]
ROOT is the package folder (default: the folder above this script).
Checks, in the order of the 3d-model-release-gate skill:
  1 completeness, 2 retired, 3 regeneration, 4 printability, 5 real reference geometry,
  6 fit (pairwise intersections in OpenSCAD), 7 hardware against the inventory, 9 README table,
  10 handedness (no print file is a mirror image of its assembly part), 11 stiffness (preprint/stiffness.json),
  6b ON/OFF placement (the cap's bore and fit_onoff's hole on the ON/OFF estimate; the plunger tip on the button).
Check 8 (design intent) is a review step and is recorded in the manifest, not computed.
"""

import argparse
import hashlib
import itertools
import json
import re
import struct
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MAX_OVERLAP_MM3 = 0.05  # touching faces give a zero-volume intersection; anything above this is a clash


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def triangles(p: Path) -> list[tuple[tuple[float, ...], ...]]:
    data = p.read_bytes()
    if data[:5] == b"solid" and (b"facet" in data[:400] or b"endsolid" in data[:400]):  # ASCII, possibly empty
        nums = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data)
        v = [tuple(float(c) for c in n) for n in nums]
        return [tuple(v[i : i + 3]) for i in range(0, len(v), 3)]
    n = struct.unpack("<I", data[80:84])[0]
    out = []
    for i in range(n):
        f = struct.unpack("<12f", data[84 + 50 * i : 84 + 50 * i + 48])
        out.append((f[3:6], f[6:9], f[9:12]))
    return out


def mesh_stats(p: Path) -> tuple[bool, float, tuple[float, float, float]]:
    """Closed and consistently oriented (every directed edge has its reverse once), volume, bbox size."""
    tris = triangles(p)
    if not tris:
        return False, 0.0, (0.0, 0.0, 0.0)
    key = lambda v: tuple(round(c, 4) for c in v)  # noqa: E731
    edges: Counter = Counter()
    vol = 0.0
    for a, b, c in tris:
        ka, kb, kc = key(a), key(b), key(c)
        for e in ((ka, kb), (kb, kc), (kc, ka)):
            edges[e] += 1
        vol += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6
    closed = all(n == 1 and edges[(e[1], e[0])] == 1 for e, n in edges.items())
    pts = [v for t in tris for v in t]
    size = tuple(max(q[i] for q in pts) - min(q[i] for q in pts) for i in range(3))
    return closed, vol, size  # type: ignore[return-value]


def same_shape(a: Path, b: Path, td: Path) -> bool:
    """OpenSCAD 2021 triangulates hulls differently on each run, so bytes differ: compare the solids instead.
    Equal when both one-sided differences are empty or below MAX_OVERLAP_MM3."""
    for x, y in ((a, b), (b, a)):
        scad = td / "diff.scad"
        scad.write_text(f'difference() {{ import("{x.resolve()}"); import("{y.resolve()}"); }}\n')
        out = td / "diff.stl"
        out.unlink(missing_ok=True)
        rc, log = openscad(["-o", str(out), str(scad)], td)
        if "Current top level object is empty" in log:
            continue
        if rc != 0 or not out.exists() or abs(mesh_stats(out)[1]) > MAX_OVERLAP_MM3:
            return False
    return True


def bbox(p: Path) -> tuple[tuple[float, ...], tuple[float, ...]]:
    pts = [v for t in triangles(p) for v in t]
    return tuple(min(q[i] for q in pts) for i in range(3)), tuple(max(q[i] for q in pts) for i in range(3))


HOLE_TOL = 0.5  # the cap's bore and fit_onoff's hole are centred within this of the ON/OFF estimate (mm)
EYE_TOL = 0.5  # how far off the head's centre the top frame may be set by eye (mm)


def onoff_placement(root: Path, td: Path) -> list[str]:
    """6b: probe the cap and fit_onoff along X and Y from the ON/OFF estimate; check that the plunger's tip lands on
    the button, not its bezel, for any ON/OFF place left once fit_onoff has been checked on the camera (onoff_uf)."""
    echo = td / "onoff.echo"
    rc, log = openscad(["-D", 'part="none"', "-D", 'a="onoff_echo"', "-o", str(echo), "release/check.scad"], root)
    m = re.search(r"ECHO: onoff = \[([^\]]*)\]", log + (echo.read_text() if echo.exists() else ""))
    if rc != 0 or not m:
        return [f"6b onoff: no echo: {log.strip()[-200:]}"]
    x, y, ux, uy, uf, d, tip_r, bore, pl_d, head_r, nose_r, fx, fy = (float(v) for v in m.group(1).split(","))
    fails: list[str] = []
    for part, body in (("cap", "cap"), ("fit", "fit_onoff")):
        edge = {}
        for side in ("xm", "xp", "ym", "yp"):
            out = td / f"probe_{part}_{side}.stl"
            rc, log = openscad(["-D", 'part="none"', "-D", f'a="{body}"', "-D", f'b="probe_{part}_{side}"', "-o", str(out), "release/check.scad"], root)
            if rc != 0 or not out.exists() or "Current top level object is empty" in log:
                fails.append(f"6b onoff: {body} has no wall on the {side} side of ON/OFF")
                continue
            lo, hi = bbox(out)
            edge[side] = {"xm": hi[0], "xp": lo[0], "ym": hi[1], "yp": lo[1]}[side]
        if len(edge) < 4:
            continue
        cx, cy = (edge["xm"] + edge["xp"]) / 2, (edge["ym"] + edge["yp"]) / 2
        tx, ty = (fx, fy) if body == "fit_onoff" else (x, y)  # the measuring plate is centred on its own prediction, fo_c
        off = ((cx - tx) ** 2 + (cy - ty) ** 2) ** 0.5
        print(f"  6b {body}: opening X {edge['xm']:.2f}..{edge['xp']:.2f}, Y {edge['ym']:.2f}..{edge['yp']:.2f}, centre {off:.2f} mm off its target")
        if off > HOLE_TOL:
            fails.append(f"6b onoff: {body}'s opening centre is {off:.2f} mm off the ON/OFF estimate (limit {HOLE_TOL})")
    # tip on the button: the tip (radius tip_r) sits within half the bore's play of the axis
    margin = d / 2 - tip_r - (bore - pl_d) / 2
    photo = (ux**2 + uy**2) ** 0.5
    print(f"  6b tip on ON/OFF: margin {margin:.2f} mm; left after fit_onoff {uf}; photo measurement {photo:.2f} (+-{ux} / +-{uy})")
    if margin < uf:
        fails.append(f"6b onoff: the plunger's tip can land on the bezel: margin {margin:.2f} < {uf} left after fit_onoff")
    if photo > margin:
        print(f"NOTE 6b onoff: the photo alone ({photo:.2f} mm) exceeds the tip's margin ({margin:.2f}): print fit_onoff and check it before the cap")
    if head_r - nose_r < EYE_TOL:
        fails.append(f"6b onoff: the lever's nose can slip off the plunger's head ({head_r} - {nose_r} < {EYE_TOL})")
    return fails


def openscad(args: list[str], cwd: Path) -> tuple[int, str]:
    r = subprocess.run(["openscad", *args], cwd=cwd, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--bed", nargs=3, type=float, default=[270, 270, 270])  # Snapmaker U1 (owner, 2026-12-09)
    ap.add_argument("--skip-fit", action="store_true", help="for the negative tests only")
    args = ap.parse_args()
    root = Path(args.root)
    man = json.loads((root / "release" / "manifest.json").read_text())
    fails: list[str] = []
    blocked: list[str] = []

    # 1 completeness
    have = {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    want = {f["path"] for f in man["files"]}
    for m in sorted(want - have):
        fails.append(f"1 completeness: missing {m}")
    for x in sorted(have - want):
        fails.append(f"1 completeness: not in manifest {x}")
    for f in man["files"]:
        if f.get("sha256") and (root / f["path"]).exists() and sha(root / f["path"]) != f["sha256"]:
            fails.append(f"1 completeness: {f['path']} hash differs from the manifest")

    # 2 retired
    retired = {r["sha256"]: r["name"] for r in man["retired"]}
    for p in sorted(have):
        h = sha(root / p)
        if h in retired:
            fails.append(f"2 retired: {p} is retired {retired[h]}")
        if any(Path(p).name == Path(r["name"]).name and r.get("name_retired", False) for r in man["retired"]):
            fails.append(f"2 retired: name {p} is retired")

    # 3 regeneration and 4 printability
    stls = [f for f in man["files"] if f["path"].endswith(".stl") and "part" in f]  # print parts; viewer meshes below
    with tempfile.TemporaryDirectory() as td:
        for f in stls:
            p = root / f["path"]
            if not p.exists():
                continue
            out = Path(td) / "regen.stl"
            rc, log = openscad(["-D", f'part="{f["part"]}"', "--export-format", "binstl", "-o", str(out), f["source"]], root)  # ASCII loses precision: CGAL then fails on import
            if rc != 0 or "ERROR" in log or not out.exists():
                fails.append(f"3 regeneration: {f['path']} does not render: {log.strip()[-200:]}")
            elif sha(out) != sha(p) and not same_shape(out, p, Path(td)):
                fails.append(f"3 regeneration: {f['path']} differs from its source")
            if "WARNING" in log:
                fails.append(f"3 regeneration: {f['path']} renders with a warning: {log.strip()[-200:]}")
            closed, vol, size = mesh_stats(p)
            if not closed:
                fails.append(f"4 printability: {f['path']} is not closed")
            if vol <= 0:
                fails.append(f"4 printability: {f['path']} volume {vol:.1f}")
            if not all(s <= b for s, b in zip(sorted(size), sorted(args.bed))):
                fails.append(f"4 printability: {f['path']} {size} larger than bed {args.bed}")
            print(f"  {f['path']}: closed={closed} volume={vol / 1000:.1f} cm3 size={tuple(round(s, 1) for s in size)}")

        # 5 real reference geometry
        for ref in man["references"]:
            if ref["status"] != "real":
                blocked.append(f"5 reference: {ref['what']}: {ref['status']} ({ref['note']})")

        # 6 fit
        if not args.skip_fit:
            bodies = man["fit_bodies"]
            skip = {tuple(sorted(s)) for s in man["fit_skip"]}
            pairs = [pr for pr in itertools.combinations(bodies, 2) if tuple(sorted(pr)) not in skip]

            def overlap(pr: tuple[str, str]) -> str | None:
                a, b = pr
                out = Path(td) / f"{a}-{b}.stl"
                rc, log = openscad(["-D", 'part="none"', "-D", f'a="{a}"', "-D", f'b="{b}"', "-o", str(out), "release/check.scad"], root)
                if "Current top level object is empty" in log:
                    return None
                if rc != 0 or not out.exists():
                    return f"6 fit: {a} x {b} did not evaluate: {log.strip()[-200:]}"
                vol = abs(mesh_stats(out)[1])
                return f"6 fit: {a} overlaps {b} by {vol:.2f} mm3" if vol > MAX_OVERLAP_MM3 else None

            with ThreadPoolExecutor(16) as ex:
                fails += [x for x in ex.map(overlap, pairs) if x]
            print(f"  fit: {len(pairs)} pairs checked")

        # 6b ON/OFF placement
        fails += onoff_placement(root, Path(td))

    # 7 hardware
    inv = man["hardware"]["inventory"]
    for item in man["hardware"]["needed"]:
        have_n = inv.get(item["part"]) if isinstance(inv, dict) else None
        if have_n == "available":
            continue
        if have_n == "buy":
            print(f"NOTE 7 hardware: {item['part']} x {item['qty']} is not on hand and must be bought (stated up front)")
            continue
        if have_n is None:
            blocked.append(f"7 hardware: {item['part']} x {item['qty']}: owner inventory unknown")
        elif have_n < item["qty"]:
            fails.append(f"7 hardware: {item['part']} need {item['qty']}, have {have_n}")

    # 9 viewer: parts.json carries each viewer STL byte for byte; a printed part has the volume of its print STL
    vdir = root / "viewer"
    if (vdir / "manifest.json").exists():
        import base64

        vman = json.loads((vdir / "manifest.json").read_text())
        packed = {f["file"]: f["data"] for f in json.loads((vdir / "parts.json").read_text())["files"]}
        for f in vman["files"]:
            vp = vdir / f["file"]
            if not vp.exists() or f["file"] not in packed or base64.b64decode(packed[f["file"]]) != vp.read_bytes():
                fails.append(f"9 viewer: {f['file']} missing or differs from parts.json")
                continue
            sp = root / "stl" / Path(f["file"]).name
            if f["group"] == "printed part" and sp.exists():
                va, vb = abs(mesh_stats(vp)[1]), abs(mesh_stats(sp)[1])
                tol = man.get("viewer_volume_tol", {}).get(f"stl/{sp.name}", {}).get("tol", 0.002)  # a stated, reasoned exception per file
                if abs(va - vb) > tol * vb:
                    fails.append(f"9 viewer: {f['file']} volume {va:.0f} differs from stl/{sp.name} {vb:.0f} mm3")

    # 10 handedness: every print file is its assembly part turned, never its mirror image (preprint.run_handedness)
    hand = subprocess.run(["uv", "run", "--no-project", "--with", "trimesh", "--with", "numpy", "--with", "scipy", "--with", "rtree",
                           "--with", "networkx", "--with", "manifold3d", "--with", "pillow", "python", "-c",
                           "import json,sys; sys.path.insert(0, 'preprint'); import preprint; print('HAND' + json.dumps(preprint.run_handedness()))"],
                          cwd=root, capture_output=True, text=True)
    m_h = re.search(r"HAND(\{.*\})", hand.stdout)
    if not m_h:
        fails.append(f"10 handedness: the check did not run: {(hand.stdout + hand.stderr).strip()[-200:]}")
    else:
        for k, v in json.loads(m_h.group(1)).items():
            if isinstance(v, dict) and v.get("mirrored"):
                fails.append(f"10 handedness: {k} is the mirror image of its assembly part")
    # 11 stiffness (R17, R18): preprint/stiffness.json for the cage passes and was computed from the current sources
    sj = root / "preprint" / "stiffness.json"
    if not sj.exists():
        fails.append("11 stiffness: preprint/stiffness.json missing (run preprint/stiffness.py)")
    else:
        st = json.loads(sj.read_text())
        cage, val = st.get("cage", {}), st.get("validate", {})
        stale = [k for k, h in cage.get("sources_sha256", {}).items() if not (root / k).exists() or sha(root / k) != h]
        if not cage.get("sources_sha256") or stale:
            fails.append(f"11 stiffness: the result is not for the current sources {stale}")
        if not val.get("pass"):
            fails.append("11 stiffness: the cantilever validation did not pass")
        for g, t in cage.get("tips", {}).items():
            if not t.get("pass"):
                fails.append(f"11 stiffness: {g} tip moves {t.get('press_total_mm')} mm (press) / {t.get('stall_total_mm')} mm (stall) with joint play, limit {cage.get('limit_mm')} mm")
        if not cage.get("tips"):
            fails.append("11 stiffness: no cage result")
    # 9 README table
    readme = (root / man["readme"]).read_text()
    for f in stls:
        if f"`{Path(f['path']).name}`" not in readme:
            fails.append(f"9 readme: {f['path']} not in the parts table of {man['readme']}")

    for x in fails:
        print("FAIL", x)
    for x in blocked:
        print("BLOCKED", x)
    if fails or blocked:
        print(f"GATE: NOT PASSED ({len(fails)} failed, {len(blocked)} blocked). Nothing may be packaged.")
        return 1
    print("GATE: PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
