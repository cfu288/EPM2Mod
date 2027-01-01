"""The camera run of raw-edit-probe-2: develop the synthetic RAW with every variant over the USB cable, then judge the JPEGs.

    uv run python experiments/2026-12-30-raw-edit-hsl/scripts/camera_run.py run LUTC9999.ORF OUT
    uv run python experiments/2026-12-30-raw-edit-hsl/scripts/camera_run.py judge OUT
    uv run python experiments/2026-12-30-raw-edit-hsl/scripts/camera_run.py self-check OUT

run: LUTC9999.ORF is the file of make_raw.py (the camera takes a RAW under this name only). The camera is in USB mode MTP with
Debug Log On and in live view. OUT gets the JPEGs and log.json. The run loads its own look pack, Portra 400 in ART1, puts the old one
and every setting back, and removes its files. It needs no assembler and little memory, so a small computer can do it.
judge: from OUT, on a computer with 4 GB of free memory and Olympus's firmware in its cache. The limits are in `judge` below, and PROBE-2.md says what a failure means.
self-check: the judge on pictures that the model makes. Right ones must pass and mixed-up ones must fail.
"""

from __future__ import annotations

import json
import re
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

sys.path.insert(0, str(ROOT / "gen" / "raw-edit-probe"))
import variants as P  # noqa: E402

VARIANT = 293
NATURAL, FILM = 2, 100  # the Picture Modes: Natural and ART1
#: The only name under which the camera takes a RAW over USB.
CARD_RAW = "LUTC9999.ORF"
#: The longest wait for a preview, in seconds.
DEVELOPS = 20
PREVIEW = 10  # s; the preview was on the screen 12 s after OK at the latest (2026-12-30)
#: The words that a development changes and must put back: address -> Olympus's word (the two tables: any word outside the copy).
STOCK = {P.STAR: 0xFFFF, P.STAR + 4: 0x10000, P.STAR + 8: 0x7E71E76D, P.STAR + 12: 0x1FFFF, P.SOFT + 0x20: P.ENLARGE, P.SOFT + 0x2C: P.SOFT_ADD}  # fmt: skip


def plan() -> list[tuple[str, int, str]]:
    """The developments for one Picture Mode: name of the JPEG, variant, row."""
    return [*(("%02d" % n, n, "Custom1") for n in range(len(P.VARIANTS) + 1)), ("00-again", 0, "Custom1")]


def look_pack() -> bytes:
    """Portra 400 in ART1."""
    from epm2mod.looks import records
    from epm2mod.paths import RepoPaths

    return records.pack_choices(RepoPaths(ROOT), ["ART1=portra-400"])[0]


def run(raw: Path, out: Path) -> None:
    """Develop, and read each JPEG back."""
    from epm2mod import camprim
    from epm2mod.camera import Camera
    from epm2mod.paths import RepoPaths

    if out.exists():
        sys.exit(f"{out} exists: give a new folder")
    with Camera.connect(RepoPaths(ROOT), wait=20) as camera, camera.restored() as left:
        out.mkdir(parents=True)
        old = camera.load_looks(look_pack())
        (out / "owner-EPM2LOOK.BIN").write_bytes(old)  # to put back by hand if the run breaks off
        folders = [i.name for h in camprim.object_handles(camera.link) if (i := camprim.object_info(camera.link, h)).folder]
        folder = max(f for f in folders if re.fullmatch(r"\d{3}[^/\\]{5}", f))
        try:
            remove_raw(camera)
            camera.write_card([(f"DCIM/{folder}/{CARD_RAW}", raw.read_bytes())])
            camera.restart()  # playback lists the RAW after a restart
            for mode in (NATURAL, FILM):
                develop(camera, out, mode, plan())
        finally:
            remove_raw(camera)
            camera.load_looks(old)
    print("not put back:", left or "nothing")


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
    values = {**DEVELOP, 111: mode, 509: mode, 511: 0, VARIANT: 0}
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
            words = {hex(a): camera.word(a) for a in (*STOCK, P.STANDARD, P.FILM)}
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


def values(n: int) -> np.ndarray:
    """The 24 values of a variant."""
    one, flags = P.VARIANTS[n - 1][:2]
    v = np.tile(one, (8, 1))
    if flags & P.EVERY_SECOND:
        v[1::2] *= -1
    if flags & P.BLUE:
        v[np.arange(8) != 5] = 0
    return v


def stock_table(mode: int) -> bytes:
    """Natural's color table, from the firmware of the computer's cache; a film simulation has none."""
    if mode == FILM:
        return bytes(hsl.T.TABLE_BYTES)
    from epm2mod.container import parse

    blk = parse(next((ROOT / "firmware" / "stock").rglob("*1600*")).read_bytes()).blocks[0].payload
    return blk[0x7E76C3C8 - 0x7E421020 :][: hsl.T.TABLE_BYTES]


def curves(x: np.ndarray, back: bool = False) -> np.ndarray:
    """The chroma curves of the film simulation, which come after the color stage; or the way back."""
    from epm2mod.looks import lookfile

    look = next(one for one in lookfile.unpack(look_pack()) if one.slot == 0)
    knots = np.frombuffer(look.chroma, np.uint8).astype(float)  # type: ignore[union-attr]
    out = x.copy()
    for k, at in ((1, 0), (2, 49)):
        a, b = knots[at : at + 11], knots[at + 16 : at + 27]
        out[k] = np.interp(x[k] + 128, *((b, a) if back else (a, b))) - 128
    return out


def edited(x: np.ndarray, n: int, mode: int, levels: str = "signed") -> np.ndarray:
    """The model's colors for a variant, from those of the same development without an edit."""
    base, table = stock_table(mode), hsl.T.decode
    z = curves(x, back=True) if mode == FILM else x
    now = table(base)
    for _ in range(12 * (mode == NATURAL)):  # the color before Olympus's regions
        z = z - (np.array(hsl.stage(now, *z)) - x)
    after = table(hsl.edited_table(base, values(n), bool(P.VARIANTS[n - 1][1] & P.SIGNED)))
    y = np.array(hsl.stage(after, *z, levels=levels))
    return curves(y) if mode == FILM else y


def in_range(x: np.ndarray) -> np.ndarray:
    """Which colors no channel clips."""
    y, cb, cr = x
    rgb = np.array([y + 1.402 * cr, y - 0.344136 * cb - 0.714136 * cr, y + 1.772 * cb])
    return np.all((rgb > 5) & (rgb < 250), 0)


GRADIENTS = ("wheel 100", "wheel 40", "sky", "sunset", "skin", "leaves")


def color(before: np.ndarray, after: np.ndarray, n: int, mode: int) -> list[tuple[str, float, float, float]]:
    """The checks of a per-color edit: (name, measured, least, most)."""
    x, y = (np.concatenate([bins(part(p, a), 110, 10).reshape(3, -1) for a in GRADIENTS], 1) for p in (before, after))
    q = edited(x, n, mode)
    good = in_range(x) & in_range(y) & in_range(q) & (x[0] < 205)

    def rest(model: np.ndarray) -> float:
        return float(np.sqrt(np.square(model - y)[:, good].mean()))

    print("      the change is %.2f codes" % rest(x))
    if P.VARIANTS[n - 1][1] & P.SIGNED:
        print("      with levels read as unsigned %.2f, with minuses as zero %.2f" % tuple(rest(edited(x, n, mode, k)) for k in ("unsigned", "zero")))
    want = q - x
    out = [
        ("size of the change, 1 = the model's", float((want * (y - x))[:, good].sum() / np.square(want[:, good]).sum()), 0.9, 1.15),
        ("rest after the model, codes", rest(q), 0, 1 if mode == FILM else 2),
    ]
    # the model of the same small blocks gives the steps that the edit itself makes. In the first run the smooth edits of ART1
    # were up to 4 codes over it and the hard borders in Natural 7 to 14
    steps = []
    for a in GRADIENTS:
        old, new = (bins(part(p, a), 8, 110)[:, 0] for p in (before, after))
        model = edited(old, n, mode)
        ok = in_range(old) & in_range(new) & in_range(model)
        size = [np.sqrt(np.square(np.diff(p, axis=1)).sum(0)) for p in (new, model)]
        steps.append(float(np.max((size[0] - size[1])[ok[1:] & ok[:-1]], initial=0)))
    old, new = (bins(part(p, "gray steps", 0)[:, 80:180, 90:], 277, 100)[:, 0] for p in (before, after))
    off = abs(new - edited(old, n, mode))[1:, old[0] < 205].max()
    return [*out, ("steps in a gradient, more than the model's, codes", max(steps), 0, 6), ("grays: Cb and Cr off the model, codes", float(off), 0, 1.5)]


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


def judge(out: Path) -> int:
    """Print each check with its limit; 1 when one fails."""
    log = json.loads((out / "log.json").read_text()) if (out / "log.json").exists() else {}
    failed = 0

    def check(name: str, value: float | str, low: float | str, high: float | str) -> None:
        nonlocal failed
        ok = low <= value <= high  # type: ignore[operator]
        failed += not ok
        print("  %-4s %-40s %s, limit %s to %s" % ("ok" if ok else "FAIL", name, round(value, 2) if isinstance(value, float) else value, low, high))

    for mode in sorted({int(p.name.split("-")[0]) for p in out.glob("*.jpg")}):
        files = {p.stem.split("-", 1)[1]: p for p in out.glob(f"{mode}-*.jpg")}
        zero = load(files["00"])
        if "00-again" in files:
            print(f"{mode} 00-again")
            check("pixels that differ from before", int((load(files["00-again"]) != zero).any(0).sum()), 0, 0)
        for n, (hue_sat_lum, flags, grain, halo, picture, threshold) in enumerate(P.VARIANTS, 1):
            if "%02d" % n not in files:
                continue
            got = load(files["%02d" % n])
            print(f"{mode} {n:02d} {hue_sat_lum} flags {flags} grain {grain} halation {halo} picture {picture} threshold {threshold}")
            both = bool(flags & P.GRAIN and flags & P.HALO)
            if any(hue_sat_lum) and not both:
                for one in color(zero, got, n, mode):
                    check(*one)
            if flags & P.GRAIN:
                (m0, s0, _), (m1, s1, _) = noise(zero), noise(got)
                share = grain / 64 * (2**0.5 if flags & P.CANCEL else 1)
                check("noise that the grain adds, codes", max(s1 * s1 - s0 * s0, 0) ** 0.5, 3.5 * share, 7 * share)
                if not both:
                    check("brightness that the grain adds, codes", m1 - m0, -1.5, 1.5)
                    wheel = [float(np.hypot(*part(p, "wheel 40")[1:]).mean()) for p in (zero, got)]
                    check("chroma of the wheel, 1 = as before", wheel[1] / wheel[0], 0.93, 1.03)
            if flags & P.HALO:
                y, cb, cr = (float(v) for v in ring(got) - ring(zero))
                check("light beside the bright area, codes", y, 1.5, 120)
                check("its red (Cr), codes", cr, 1, 90)
                check("its blue (Cb), codes", cb, -60, 0)
                if not both:  # below the threshold nothing glows
                    move = max(float(abs(part(got, a, 200) - part(zero, a, 200)).mean()) for a in ("flat dark", "flat middle"))
                    check("areas under the threshold, codes", move, 0, 1)
                    check("spots darker than before, percent", spots(zero, got), 0, 0.1)
    for name, one in log.items():
        failed += logged(name, one)
    print("%d checks failed" % failed)
    return int(failed > 0)


def logged(name: str, one: dict) -> int:
    """The words are back, and the log has the records of the development."""
    mode, what = name.split("-", 1)
    bad = [a for a, w in one["words"].items() if int(a, 16) in STOCK and STOCK[int(a, 16)] != w]
    bad += [a for a, w in one["words"].items() if int(a, 16) not in STOCK and w == P.RAM]
    variant = int(what) if what.isdigit() else 0
    by: dict[str, list] = {}
    for r in one["log"]:
        by.setdefault(r["event"][len("raw_probe_") :], []).append(r)
    if not variant:
        if by:
            bad.append("records without an edit")
    else:
        if not by.get("start") or len(by["start"]) != len(by.get("end", [])):
            bad.append("%d starts, %d ends" % (len(by.get("start", [])), len(by.get("end", []))))
        color, flags = P.VARIANTS[variant - 1][:2]
        adds = 2 * bool(flags & P.GRAIN) + bool(flags & P.HALO)
        if len(by.get("add", [])) != adds:
            bad.append("%d adds, not %d" % (len(by.get("add", [])), adds))
        stock = 0x38F if int(mode) == NATURAL else 0
        after = (stock & 0x3F | 0x40 if flags & P.SIGNED else 0x41) if any(color) else stock
        masks = {tuple(int(r["args"]["records"][k], 16) for k in ("before", "after")) for r in by.get("table", [])}
        if masks != {(stock, after)}:
            bad.append(f"regions in use {[tuple(map(hex, m)) for m in masks]}, not {(hex(stock), hex(after))}")
        ms = [(b["time_us"] - a["time_us"]) // 1000 for a, b in zip(by.get("start", []), by.get("end", []))]
        glow = [(r["args"]["middle"], r["args"]["pixels"]) for r in by.get("glow", [])]
        print(f"  {name}: preview and JPEG {ms} ms" + (f", (middle of the small picture as 0 Cr Cb Y, pixels over the threshold) {glow}" if glow else ""))
    if bad:
        print(f"  FAIL {name}: " + "; ".join(map(str, bad)))
    return bool(bad)


def self_check(out: Path) -> None:
    """Judge pictures of the model, then the same ones under wrong names."""
    import contextlib
    import io

    picture = np.clip(make_raw.rgb(), 0, 255)[8:3464, 16:4624]
    base = np.array(hsl.ycc(np.moveaxis(picture, 2, 0).reshape(3, -1))).reshape(3, 3456, 4608).astype(np.float32)
    rng = np.random.default_rng(0)
    first, second = (np.abs(rng.normal(0, 33, base[0].shape)) for _ in range(2))  # mean 26, spread 20, as the camera's
    for sub in ("right", "wrong"):
        (out / sub).mkdir(parents=True, exist_ok=True)

    def make(n: int, levels: str = "signed") -> np.ndarray:
        """What the camera should give for a variant."""
        x = base.copy()
        if n:
            color, flags, grain, halo, picture, threshold = P.VARIANTS[n - 1]
            if any(color):
                x = edited(base.reshape(3, -1), n, FILM, levels).reshape(base.shape)
            x[0] = x[0] * picture / 256 + first * grain / 256 - second * grain / 256 * bool(flags & P.CANCEL)
            light = Image.fromarray(np.uint8(np.clip((x[0] - threshold) * 2 * bool(halo), 0, 160))).reduce(8).filter(ImageFilter.GaussianBlur(8))
            glow = np.asarray(light.resize((4608, 3456), Image.Resampling.BILINEAR), np.float32) * halo / 256
            x += [glow, -glow * 7 / 16, glow * 0.75]
        return np.uint8(np.clip(np.rint(x + np.array([0, 128, 128])[:, None, None]), 0, 255))

    def save(sub: str, n: int, pixels: np.ndarray) -> None:
        Image.fromarray(np.moveaxis(pixels, 0, 2), "YCbCr").save(out / sub / f"100-{n:02d}.jpg", quality=95, subsampling=1)

    some = (0, 1, 2, 5, 7, 8, 11, 12, 13)
    for n in some:
        save("right", n, make(n))
    for n, other in zip(some[1:], (2, 0, None, 5, 0, 8, 0, 11)):
        if other is None:
            save("wrong", n, make(n, "unsigned"))
        else:
            (out / "wrong" / f"100-{n:02d}.jpg").write_bytes((out / "right" / f"100-{other:02d}.jpg").read_bytes())
    (out / "wrong" / "100-00.jpg").write_bytes((out / "right" / "100-00.jpg").read_bytes())
    assert judge(out / "right") == 0
    with contextlib.redirect_stdout(said := io.StringIO()):
        judge(out / "wrong")
    groups = re.split(r"\n(?=100 )", said.getvalue())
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
