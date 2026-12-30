"""The camera run of raw-edit-probe-1: develop the synthetic RAW with every variant over the USB cable, then judge the JPEGs.

    uv run python experiments/2026-12-30-raw-edit-hsl/scripts/camera_run.py run LUTC9999.ORF OUT
    uv run python experiments/2026-12-30-raw-edit-hsl/scripts/camera_run.py judge OUT
    uv run python experiments/2026-12-30-raw-edit-hsl/scripts/camera_run.py self-check OUT

run: LUTC9999.ORF is the file of make_raw.py (the camera takes a RAW under this name only). OUT gets the JPEGs and log.json, then
the judge runs. The camera is in USB mode MTP with Debug Log On and in live view. The run loads its own look pack: Portra 400 in ART1,
and in ART3 an entry with Natural's own values (`look_pack`). It puts the look pack and every setting back and removes its files.
judge: again from OUT, without the camera. The limits are in `judge` below, and PROBE.md says what a failure means.
self-check: the judge on pictures that the model makes. Right ones must pass and mixed-up ones must fail.
"""

from __future__ import annotations

import importlib.util
import json
import re
import struct
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import hsl  # noqa: E402
import make_raw  # noqa: E402

_spec = importlib.util.spec_from_file_location("probe", ROOT / "gen" / "raw-edit-probe" / "mkspec.py")
assert _spec and _spec.loader
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

VARIANT = 293
NATURAL, FILM, NEUTRAL = 2, 100, 102  # the Picture Modes: Natural, ART1 and ART3
#: The only name under which the camera takes a RAW over USB.
CARD_RAW = "LUTC9999.ORF"
#: The longest wait for a preview, in seconds.
DEVELOPS = 20
PREVIEW = 10  # s; the preview was on the screen 12 s after OK at the latest (2026-12-30)
LAST = 19  # the edits; variant 20 is Natural's color table, for `TABLE_JOBS`
#: The words that a development changes and must put back: address -> Olympus's word (the two tables: any word outside the copy).
STOCK = {P.STAR: 0xFFFF, P.STAR + 4: 0x10000, P.STAR + 8: 0x7E71E76D, P.STAR + 12: 0x1FFFF, P.SOFT + 0x20: P.ENLARGE, P.SOFT + 0x2C: P.SOFT_ADD}  # fmt: skip
#: The sums of Natural's table that the emulator logged for variants 1 to 10 (scripts/probecheck.py).
SUMS = dict(enumerate("BDEFDA9A 0EA3979D 1EA7879D 1EA7879D 16A58F9D F2A3979D 1EA66B9D 88A5019D 5DC3F77D CFA6B69D".split(), 1))


def plan() -> list[tuple[str, int, str]]:
    """The developments for one Picture Mode: name of the JPEG, variant, row."""
    edits = [("%02d" % n, n, "Custom1") for n in range(LAST + 1)]  # 0, then all-zero values, then the edits
    return [("current-before", 0, "Current"), *edits, ("00-again", 0, "Custom1"), ("current-after", LAST, "Current")]


#: The test of Natural's color table: the entry with Natural's values, without the table (as film simulations are) and with it.
TABLE_JOBS = [("00", 0, "Custom1"), ("20", 20, "Custom1")]


def look_pack() -> bytes:
    """Portra 400 in ART1. In ART3 the values that give the image engine Natural's settings in the emulator, but for the table."""
    from epm2mod.looks import lookfile, records
    from epm2mod.paths import RepoPaths

    x = [0, 0, 0, 0, 64, 128, 192] + [255] * 9
    chroma = bytes([*x, *x, *[0] * 4, *[128] * 13, *x, *x, *[0] * 4, *[128] * 12])  # Natural's straight lines
    line, axis = tuple(range(1024)), (0, 3, 0, 0, 0, 0)
    neutral = lookfile.ColourLook(2, "NATURAL", 282, axis, axis, (256, 0, 0, 0, 256, 0, 0, 0, 256), chroma, (line, line, line))
    return lookfile.pack([*records.pack_choices(RepoPaths(ROOT), ["ART1=portra-400"])[1], neutral])


def run(raw: Path, out: Path) -> None:
    """Develop, and read each JPEG back."""
    from epm2mod import camprim
    from epm2mod.camera import Camera
    from epm2mod.paths import RepoPaths

    if out.exists():
        sys.exit(f"{out} exists: give a new folder")
    coverage = ROOT / "emulator" / "testraw" / "PB130001.ORF"
    with Camera.connect(RepoPaths(ROOT), wait=20) as camera, camera.restored() as left:
        out.mkdir(parents=True)
        old = camera.load_looks(look_pack())
        (out / "owner-EPM2LOOK.BIN").write_bytes(old)  # to put back by hand if the run breaks off
        folders = [i.name for h in camprim.object_handles(camera.link) if (i := camprim.object_info(camera.link, h)).folder]
        folder = max(f for f in folders if re.fullmatch(r"\d{3}[^/\\]{5}", f))
        try:
            for source, to, jobs in (
                (raw, out, {NATURAL: plan(), FILM: plan(), NEUTRAL: TABLE_JOBS}),
                (coverage, out / "coverage", {NATURAL: TABLE_JOBS[:1], NEUTRAL: TABLE_JOBS}),
            ):
                remove_raw(camera)
                camera.write_card([(f"DCIM/{folder}/{CARD_RAW}", source.read_bytes())])
                camera.restart()  # playback lists the RAW after a restart
                for mode, some in jobs.items():
                    develop(camera, to, mode, some)
        finally:
            remove_raw(camera)
            camera.load_looks(old)
    print("not put back:", left or "nothing")
    sys.exit(judge(out))


def remove_raw(camera: Any) -> None:
    """Take the run's RAW off the card."""
    for file in camera.files():
        if file.name == CARD_RAW:
            camera.remove_file(file)


def develop(camera: Any, out: Path, mode: int, jobs: list[tuple[str, int, str]]) -> None:
    """Develop the card's last picture with each job in one Picture Mode; ``out`` gets the JPEGs and log.json.

    After a save, Reset goes back to the list with the same RAW, as the camera case of Sharpness does for two JPEGs. How many
    times the camera does that is not known: in the emulator, webcam-19 too leaves RAW Data Edit after the third JPEG. So when a
    preview does not come, the script leaves the menu, takes the JPEGs off the card (the RAW must be its last picture),
    restarts the camera and goes on with the same job.
    """
    out.mkdir(parents=True, exist_ok=True)
    while jobs:
        made = visit(camera, out, mode, jobs)
        if not made:
            raise SystemExit(f"{mode}-{jobs[0][0]}: no JPEG in a fresh RAW Data Edit")
        for name, file in made.items():
            (out / f"{mode}-{name}.jpg").write_bytes(camera.read_file(file))
        for file in made.values():
            camera.remove_file(file)
        jobs = jobs[len(made) :]
        camera.restart()  # playback forgets the JPEGs that are gone


def visit(camera: Any, out: Path, mode: int, jobs: list[tuple[str, int, str]]) -> dict[str, Any]:
    """Open RAW Data Edit once and do jobs until a preview does not come; the JPEG of each that is done."""
    from epm2mod import camdevelop, camprim, camrecipes
    from epm2mod.lutcheck import DEVELOP
    from epm2mod.paths import RepoPaths

    cam, key = camera.cam, camprim.Key
    kept = out / "log.json"
    log: dict[str, dict] = json.loads(kept.read_text()) if kept.exists() else {}
    made: dict[str, Any] = {}
    values = {**DEVELOP, 111: NATURAL if mode == NEUTRAL else mode, 509: mode, 511: 0, VARIANT: 0}
    camera.live_view()  # after a restart the camera shows its USB screen
    with camrecipes.settings_for(cam, values) as restored:
        camrecipes.to_raw_data_edit(cam)
        for name, variant, row in jobs:
            with camera.logging(RepoPaths(ROOT), P.BUILD) as records:
                if made:
                    camrecipes.menu_key(cam, key.OK, 2.0, "OK: Reset")
                camera.set({VARIANT: variant})
                steps = camdevelop.ROWS.index(row) - camprim.get_setting(cam.link, camdevelop.RAW_CURSOR, stored=False)
                for _ in range(abs(steps)):
                    camrecipes.menu_key(cam, key.DOWN if steps > 0 else key.UP, 0.6, "to " + row)
                camrecipes.menu_key(cam, key.OK, 0, f"OK: {mode}-{name}, the preview")
                edit = bool(variant) and row == "Custom1"
                if not edit:  # the camera logs no record at the end of a development without an edit, unlike the emulator
                    camera.until(lambda: False, PREVIEW)
                elif not camera.until(lambda: any(r.get("event") == "raw_probe_end" for r in records), DEVELOPS):
                    print(f"{mode}-{name}: no preview after {len(made)} JPEGs")
                    break
                camera.until(lambda: False, 3)
                seen = [tuple(r["args"]["use"][k] for k in ("variant", "row", "mode")) for r in records if r.get("event") == "raw_probe_start"]
                if seen != ([(variant, 1, mode)] if edit else []):
                    raise SystemExit(f"{mode}-{name}: the preview's log says {seen}")
                files = camera.new_files(lambda: camrecipes.menu_key(cam, key.OK, 0, "OK: Yes") or 1)
                if made and not files:
                    print(f"{mode}-{name}: no JPEG after {len(made)} others")
                    break
                if len(files) != 1:
                    raise SystemExit(f"{mode}-{name}: {len(files)} new JPEGs")
                (made[name],) = files
                camera.until(lambda: False, 3)
            words = {hex(a): camera.word(a) for a in (*STOCK, P.SYMS["STANDARD"], P.SYMS["FILM"])}
            log[f"{mode}-{name}"] = {"log": [r for r in records if r.get("event", "").startswith("raw_probe")], "words": words}
            kept.write_text(json.dumps(log, indent=1))
        camdevelop.leave_menu(cam, "leave the menu")
    if left := [r for r in restored if not r.ok]:
        print("not put back:", left)
    return made


def load(path: Path) -> np.ndarray:
    """A JPEG's own Y, Cb - 128 and Cr - 128, 3 x H x W."""
    with Image.open(path) as image:
        image.draft("YCbCr", image.size)
        assert image.mode == "YCbCr" and image.size == (4608, 3456), (path, image.mode, image.size)
        return np.moveaxis(np.asarray(image, np.float32), 2, 0) - np.array([0, 128, 128], np.float32)[:, None, None]


def part(picture: np.ndarray, name: str, margin: int = 70) -> np.ndarray:
    """An area of the RAW without its border, where the lens correction can show the neighbor."""
    x0, y0, x1, y1 = make_raw.AREAS[name]
    return picture[:, y0 - 8 + margin : y1 - 8 - margin, x0 - 16 + margin : x1 - 16 - margin]


def bins(area: np.ndarray, across: int, down: int) -> np.ndarray:
    """The means of blocks."""
    _, h, w = area.shape
    area = area[:, : h // down * down, : w // across * across]
    return area.reshape(3, h // down, down, w // across, across).mean((2, 4))


def edited(x: np.ndarray, n: int, whole: bool) -> np.ndarray:
    """The model's colors for variant ``n``."""
    values, flags = P.VARIANTS[n - 1][:2]
    v = np.tile(values, (8, 1))
    if flags & 3 == P.EVERY_SECOND:
        v[1::2] *= -1
    if flags & 3 == P.BLUE:
        v[np.arange(8) != 5] = 0
    return np.array(hsl.stage(hsl.decoded(hsl.records(v)), *x, whole))


def in_range(x: np.ndarray) -> np.ndarray:
    """Which colors no channel clips."""
    y, cb, cr = x
    rgb = np.array([y + 1.402 * cr, y - 0.344136 * cb - 0.714136 * cr, y + 1.772 * cb])
    return np.all((rgb > 5) & (rgb < 250), 0)


GRADIENTS = ("wheel 100", "wheel 40", "sky", "sunset", "skin", "leaves")


def color(before: np.ndarray, after: np.ndarray, n: int, mode: int) -> list[tuple[str, float, float, float]]:
    """The checks of a per-color edit: (name, measured, least, most)."""
    x, y = (np.concatenate([bins(part(p, a), 10, 10).reshape(3, -1) for a in GRADIENTS], 1) for p in (before, after))
    good = in_range(x) & in_range(y) & (x[0] < 205)
    x, y = x[:, good], y[:, good]
    want = edited(x, n, False) - x
    rest = [float(np.sqrt(np.square(edited(x, n, whole) - y).mean())) for whole in (True, False)]
    print("      model with whole positions misses %.2f codes, with exact ones %.2f, the change is %.2f" % (*rest, np.sqrt(np.square(y - x).mean())))
    out = [
        ("size of the change, 1 = the model's", float((want * (y - x)).sum() / np.square(want).sum()), 0.8, 1.2),
        ("rest after the model, codes", min(rest), 0, 3 if mode == NATURAL else 2),
    ]
    step = max(np.sqrt(np.square(np.diff(bins(part(after, a), 8, 110)[:, 0], axis=1)).sum(0)).max() for a in GRADIENTS)
    return [*out, ("largest step in a gradient, codes", float(step), 0, 3.5), grays(before, after)]


def grays(before: np.ndarray, after: np.ndarray) -> tuple[str, float, float, float]:
    """The largest move of a gray step in Cb or Cr."""
    d = np.diff([bins(part(p, "gray steps", 0)[:, 80:180, 90 + 0 :], 277, 100)[1:, 0] for p in (before, after)], axis=0)
    return ("grays: largest move in Cb or Cr", float(abs(d).max()), 0, 1)


def noise(picture: np.ndarray) -> tuple[float, float, float]:
    """Brightness of the middle gray area: its mean and deviation; the darkest thousandth of the white area."""
    area = part(picture, "flat middle")[0]
    return float(area.mean()), float(area.std()), float(np.quantile(part(picture, "white")[0], 0.001))


def ring(picture: np.ndarray) -> np.ndarray:
    """The mean color 50 to 90 pixels to the left of the large bright area (less the lens correction)."""
    x, y, r = make_raw.LAMPS[-1]
    return picture[:, y - 200 : y + 200, x - 16 - r - 90 : x - 16 - r - 50].mean((1, 2))


def spots(before: np.ndarray, after: np.ndarray) -> float:
    """The share of the picture, in percent, that is 12 codes darker than before."""
    return float((after[0] < before[0] - 12).mean() * 100)


def off(natural: np.ndarray, other: np.ndarray) -> tuple[float, float]:
    """How far a picture is from Natural's: rms in codes, and the mean hue difference of its yellow-greens (CIELAB 90 to 120 degrees)."""
    from epm2mod.lutfit import srgb_to_lab

    def lab(x: np.ndarray) -> Any:
        y, cb, cr = x
        return srgb_to_lab(*np.clip([y + 1.402 * cr, y - 0.344136 * cb - 0.714136 * cr, y + 1.772 * cb], 0, 255))

    (_, a, b), (_, c, d) = lab(natural), lab(other)
    hue = np.degrees(np.arctan2(b, a))
    green = (hue > 90) & (hue < 120) & (np.hypot(a, b) > 15)
    turn = (np.degrees(np.arctan2(d, c)) - hue + 180) % 360 - 180
    return float(np.sqrt(np.square(other - natural).mean())), float(turn[green].mean())


def judge(out: Path) -> int:
    """Print each check with its limit; 1 when one fails."""
    log = json.loads((out / "log.json").read_text()) if (out / "log.json").exists() else {}
    failed = 0

    def check(name: str, value: float | str, low: float | str, high: float | str) -> None:
        nonlocal failed
        ok = low <= value <= high  # type: ignore[operator]
        failed += not ok
        print("  %-4s %-40s %s, limit %s to %s" % ("ok" if ok else "FAIL", name, round(value, 2) if isinstance(value, float) else value, low, high))

    for mode in sorted({int(p.name.split("-")[0]) for p in out.glob("*.jpg")} - {NEUTRAL}):
        files = {p.stem.split("-", 1)[1]: p for p in out.glob(f"{mode}-*.jpg")}
        zero = load(files["00"])
        glow = {}
        for name in ("01", "00-again", "current-after"):
            if name in files:
                other = load(files["current-before"]) if name == "current-after" else zero
                print(f"{mode} {name}")
                check("pixels that differ from before", int((load(files[name]) != other).any(0).sum()), 0, 0)
        for n in range(2, LAST + 1):
            if "%02d" % n not in files:
                continue
            got = load(files["%02d" % n])
            values, flags, grain, halo = P.VARIANTS[n - 1]
            print(f"{mode} {n:02d} {values} flags {flags} grain {grain} halation {halo}")
            both = bool(flags & P.GRAIN and flags & P.HALO)
            if any(values) and not both:
                for one in color(zero, got, n, mode):
                    check(*one)
            if flags & P.GRAIN:
                (m0, s0, _), (m1, s1, low) = noise(zero), noise(got)
                added = max(s1 * s1 - s0 * s0, 0) ** 0.5
                if grain == 0:
                    move = max(float(abs(part(got, a).mean((1, 2)) - part(zero, a).mean((1, 2))).max()) for a in make_raw.AREAS if a.startswith("flat"))
                    check("flat areas: largest move of Y, Cb, Cr", move, 0, 1)
                    check("chroma of the wheel, 1 = as before", float(np.hypot(*part(got, "wheel 100")[1:]).mean() / np.hypot(*part(zero, "wheel 100")[1:]).mean()), 0.95, 1.05)  # fmt: skip
                else:
                    share = grain / 64
                    check("noise that the grain adds, codes", added, 2.5 * share, 7.5 * share)
                    if not both:
                        check("brightness that the grain adds, codes", m1 - m0, 0, 12 * share)
                        check("grays: largest move in Cb or Cr", grays(zero, got)[1], 0, 1.5)
                check("darkest thousandth of the white area", low, 200, 255)
            if flags & P.HALO:
                y, cb, cr = (float(v) for v in ring(got) - ring(zero))
                glow[n] = y
                if halo == 0:
                    check("light beside the bright area, codes", abs(y), 0, 1)
                else:
                    check("light beside the bright area, codes", y, 3, 120)
                    if flags & P.TINT:
                        check("its red (Cr), codes", cr, 1.5, 60)
                    else:
                        check("its color (Cb, Cr), codes", max(abs(cb), abs(cr)), 0, 2)
                if flags & P.TINT and not both:  # below the threshold nothing glows
                    move = float(abs(part(got, "flat dark", 200) - part(zero, "flat dark", 200)).mean())
                    check("an area with no bright spot near, codes", move, 0, 1)
                if not both:
                    check("spots darker than before, percent", spots(zero, got), 0, 0.1)
        if {17, 18} <= set(glow):
            check("light of 18 against 17", glow[18] / max(glow[17], 0.1), 1.4, 2.4)
    for folder in (out, out / "coverage"):
        three = [folder / name for name in ("2-00.jpg", "102-00.jpg", "102-20.jpg")]
        if all(p.exists() for p in three):
            natural, without, with_table = (bins(load(p), 96, 72).reshape(3, -1) for p in three)
            print(f"an entry with Natural's values against Natural, {'coverage RAW' if folder != out else 'synthetic RAW'}")
            print("       without Natural's table: rest %.2f codes, yellow-green hue %.1f degrees off" % off(natural, without))
            rest, hue = off(natural, with_table)
            check("with Natural's table: rest, codes", rest, 0, 0.5)
            check("with it: yellow-green hue, degrees off", hue, -0.5, 0.5)
    if (out / "coverage" / "log.json").exists():
        log |= {f"{k} (coverage)": v for k, v in json.loads((out / "coverage" / "log.json").read_text()).items()}
    for name, one in log.items():
        failed += logged(name, one)
    print("%d checks failed" % failed)
    return int(failed > 0)


def logged(name: str, one: dict) -> int:
    """The words are back, and the log has the records of the development."""
    mode, what = name.removesuffix(" (coverage)").split("-", 1)
    bad = [a for a, w in one["words"].items() if int(a, 16) in STOCK and STOCK[int(a, 16)] != w]
    bad += [a for a, w in one["words"].items() if int(a, 16) not in STOCK and w == P.RAM]
    variant = int(what) if what.isdigit() else 0
    by = {}
    for r in one["log"]:
        by.setdefault(r["event"][len("raw_probe_") :], []).append(r)
    if not variant:
        if by:
            bad.append("records without an edit")
    else:
        if not by.get("start") or len(by["start"]) != len(by.get("end", [])):
            bad.append("%d starts, %d ends" % (len(by.get("start", [])), len(by.get("end", []))))
        flags = P.VARIANTS[variant - 1][1]
        adds = bool(flags & P.GRAIN) + bool(flags & P.HALO)
        if len(by.get("add", [])) != adds:
            bad.append("%d adds, not %d" % (len(by.get("add", [])), adds))
        tables = {(r["args"]["records"]["before"], r["args"]["sum"]) for r in by.get("table", [])}
        if int(mode) == NATURAL and variant in SUMS and tables and tables != {("0x038F", "0x" + SUMS[variant])}:
            bad.append(f"table {tables}")
        if variant == 20:
            if tables != {("0x038F", "0x" + SUMS[1])}:
                bad.append(f"not Natural's table: {tables}")
        elif int(mode) != NATURAL and any(int(b, 16) for b, _ in tables):
            bad.append("the ART entry has no film simulation")
        ms = [(b["time_us"] - a["time_us"]) // 1000 for a, b in zip(by.get("start", []), by.get("end", []))]
        middle = [hex(struct.unpack(">I", struct.pack("<I", int(r["args"]["middle"], 16)))[0]) for r in by.get("glow", [])]
        print(f"  {name}: preview and JPEG {ms} ms" + (f", middle of the small picture (Y Cb Y Cr) {middle}, pairs {[r['args']['pairs'] for r in by['glow']]}" if middle else ""))  # fmt: skip
    if bad:
        print(f"  FAIL {name}: " + "; ".join(map(str, bad)))
    return bool(bad)


def self_check(out: Path) -> None:
    """Judge pictures of the model, then the same ones under wrong names."""
    import contextlib
    import io

    picture = np.clip(make_raw.rgb(), 0, 255)[8:3464, 16:4624]
    base = np.moveaxis(np.array(hsl.ycc(np.moveaxis(picture, 2, 0).reshape(3, -1))).reshape(3, 3456, 4608), 0, 0).astype(np.float32)
    rng = np.random.default_rng(0)
    grain = np.abs(rng.normal(0, 20, base[0].shape)) + 8
    light = Image.fromarray(np.uint8(np.maximum(base[0] - P.THRESHOLD, 0) * 2)).reduce(8).filter(ImageFilter.GaussianBlur(8))
    light = np.asarray(light.resize((4608, 3456), Image.Resampling.BILINEAR), np.float32)
    for sub in ("right", "wrong"):
        (out / sub).mkdir(parents=True, exist_ok=True)

    def make(n: int) -> np.ndarray:
        """What the camera should give for a variant."""
        values, flags, g, h = P.VARIANTS[n - 1] if n else ((0, 0, 0), 0, 0, 0)
        x = edited(base.reshape(3, -1), n, False).reshape(base.shape) if any(values) else base.copy()
        x[0] += grain * g / 256
        glow = light * h / 256
        x += [glow, -glow * (7 / 16) * bool(flags & P.TINT), glow * 0.75 * bool(flags & P.TINT)]
        return np.uint8(np.clip(np.rint(x + np.array([0, 128, 128])[:, None, None]), 0, 255))

    some = (0, 1, 2, 9, 11, 12, 13, 16, 17, 18)
    for n in some:
        image = Image.fromarray(np.moveaxis(make(n), 0, 2), "YCbCr")
        image.save(out / "right" / f"100-{n:02d}.jpg", quality=95, subsampling=1)
    for n, other in zip(some[1:], (2, 0, 2, 12, 0, 12, 0, 16, 0)):
        (out / "wrong" / f"100-{n:02d}.jpg").write_bytes((out / "right" / f"100-{other:02d}.jpg").read_bytes())
    (out / "wrong" / "100-00.jpg").write_bytes((out / "right" / "100-00.jpg").read_bytes())
    turned = base + np.stack([0 * base[0], 0.05 * base[2], -0.05 * base[1]])  # the hue 3 degrees off, as without Natural's table
    for sub, twenty in (("right", base), ("wrong", turned)):
        for name, x in (("2-00", base), ("102-00", turned), ("102-20", twenty)):
            pixels = np.uint8(np.clip(np.rint(x + np.array([0, 128, 128])[:, None, None]), 0, 255))
            Image.fromarray(np.moveaxis(pixels, 0, 2), "YCbCr").save(out / sub / f"{name}.jpg", quality=95, subsampling=1)
    assert judge(out / "right") == 0
    with contextlib.redirect_stdout(said := io.StringIO()):
        judge(out / "wrong")
    assert said.getvalue().count("FAIL with ") == 2  # Natural's table: rest and hue
    groups = re.split(r"\n(?=100 |an entry)", said.getvalue())
    passed = [g.splitlines()[0] for g in groups if "FAIL" not in g]
    print(said.getvalue())
    assert not passed, passed
    print("self-check passed")


if __name__ == "__main__":
    what, *rest = sys.argv[1:]
    if what == "run":
        run(Path(rest[0]), Path(rest[1]))
    elif what == "judge":
        sys.exit(judge(Path(rest[0])))
    else:
        self_check(Path(rest[0]))
