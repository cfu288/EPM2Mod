"""Check the build raw-edit-crop-date-2 in the emulator: the sizes, the pixels of the date, its glow, and what is back after it.

    uv run python experiments/2026-12-31-raw-edit-aspect-date/scripts/probe_check.py IMAGE.BIN WORK

The image hardware does not run. So the photo is empty, and the date and its glow are the only things in it.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import lab as A  # noqa: E402
from test_raw_colors import store  # noqa: E402

found = importlib.util.spec_from_file_location("crop_date", ROOT / "gen" / "raw-edit-crop-date" / "mkspec.py")
G = importlib.util.module_from_spec(found)
found.loader.exec_module(G)
DATE = "261109"
#: name -> (aspect code, halation, choice of the height, height)
JOBS = {
    "4:3": (1, 0, 0, 3456), "16:9 date": (3, 3, 0, 2592), "65:24": (8, 0, 0, 1704), "65:24 low": (8, 0, 1, 1696), "4:3 date": (1, 3, 0, 3456),
    "65:24 date": (8, 3, 0, 1704), "4:3 again": (1, 0, 0, 3456),
}  # fmt: skip


def digits() -> np.ndarray:
    """Where the date has color, in a box of its size."""
    out = np.zeros((G.TALL, G.LENGTH), bool)
    for x, digit in zip(G.AT_X, DATE):
        for k, (bx, by, w, h) in enumerate(G.BARS):
            if G.SEGMENTS[int(digit)] >> k & 1:
                out[by : by + h, x + bx : x + bx + w] = True
    return out


def main(image: Path, work: Path) -> int:
    photos = work / "card" / "DCIM" / "100OLYMP"
    photos.mkdir(parents=True, exist_ok=True)
    shutil.copy(A.L.RAW, photos)
    subprocess.run([str(ROOT / "emulator" / "mkstate"), str(image), str(work / "p.json"), "p"], check=True, capture_output=True)
    syms = {k: int(v, 16) for k, v in json.loads((ROOT / "data/specs/raw-edit-crop-date.json").read_text())["_symbols"].items()}
    bad = []
    for name, (aspect, glow, choice, height) in JOBS.items():
        run = A.L.Run(image, work, {})
        lab = run.lab
        tables = run.peek(0x7E857E00, 0x100), run.peek(0x7E8585E0, 0x40)
        lab.ask("put", values={A.CUSTOM1_ASPECT: aspect, 293: 0})
        store(lab, 1, [0] * 25 + [glow] + [0] * (G.CHOICE - G.HALATION - 1) + [choice])
        for at, what in {**A.PLACES, syms["LOG"]: "log"}.items():
            lab.ask("watch", at=at, name=what)
        while run.cursor > 1:
            lab.key("UP")
            run.cursor -= 1
        lab.ask("events")
        lab.key("OK", 8000)
        seen = lab.ask("events")
        ok = True
        if glow:
            logged = {e[1]: e[2] for e in seen if e[0] == "log"}  # event id -> its first argument
            picture, small = (logged[next(v["id"] for v in G.EVENTS if v["name"] == n)] for n in ("raw_crop_date", "raw_crop_glow"))
            top, left = height // 2 + G.H // 2 - G.MARGIN - G.TALL, G.W - G.MARGIN - G.LENGTH
            rows = np.stack(
                [np.frombuffer(run.peek(picture + 2 * (G.W * y + left - 20), 2 * (G.LENGTH + 40)), np.uint8) for y in range(top - 20, top + G.TALL + 20)]
            )
            quad = rows.reshape(len(rows), -1, 4)
            luma, want = quad[:, :, (0, 2)].reshape(len(rows), -1), np.pad(digits(), 20)
            right = (luma == 150) == want
            pairs = want.reshape(len(rows), -1, 2).all(2)
            chroma = bool((quad[pairs][:, 1] == 48).all() and (quad[pairs][:, 3] == 200).all())
            ok &= bool(right.all()) and chroma
            light = np.frombuffer(run.peek(small, 4 * 160 * 120), np.uint8).reshape(120, 160, 4)[:, :, 0].astype(float)
            y, x = (float((light * k).sum() / max(light.sum(), 1)) * 28.8 + 14.4 for k in np.mgrid[:120, :160])
            off = x - (left + G.LENGTH / 2), y - (top + G.TALL / 2)
            print("   glow: at most %d, its middle is %.0f, %.0f pixels from the date's" % (light.max(), *off))
            ok &= 20 <= light.max() <= 90 and max(map(abs, off)) < 60
            print("   date: %d pixels, %d wrong, color %s" % (want.sum(), (~right).sum(), chroma))
        lab.key("OK", 15000)
        for f in lab.ask("files"):
            if f.endswith(".JPG"):
                sizes = {k: v for k, v in A.exif(base64.b64decode(lab.ask("file", path=f))).items() if k in (0xA002, 0xA003)}
                ok &= sizes == {0xA002: 4608, 0xA003: height}
                print("  ", f, sizes)
        ok &= not any(run.peek(syms["STATE"], 8))
        ok &= (run.peek(0x7E857E00, 0x100), run.peek(0x7E8585E0, 0x40)) == tables
        print("ok  " if ok else "FAIL", name, "events", len(seen), sorted({e[0] for e in seen}))
        bad += [] if ok else [name]
        lab.process.kill()
    return len(bad)


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()))
