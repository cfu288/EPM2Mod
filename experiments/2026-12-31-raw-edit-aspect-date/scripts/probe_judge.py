"""Judge the JPEGs and the log of probe_run.py.

    uv run python experiments/2026-12-31-raw-edit-aspect-date/scripts/probe_judge.py OUT           exit status 0 = all right
    uv run python experiments/2026-12-31-raw-edit-aspect-date/scripts/probe_judge.py self-check    right pictures must pass, wrong ones must fail

A person looks at playback.png, and at date.png and date-wide.png, which the judge writes: the program does not judge how they look.
"""

from __future__ import annotations

import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

W, H = 4608, 3456
DATE = "261109"  # of the RAW
# the date as gen/raw-edit-crop-date/mkspec.py draws it
TALL, WIDE, THICK, MARGIN, AT_X = 112, 64, 14, 160, (0, 80, 224, 304, 448, 528)
LENGTH, ORANGE = AT_X[-1] + WIDE, (150, 48, 200)
BARS = (
    (8, 0, 48, THICK), (WIDE - THICK, 6, THICK, 46), (WIDE - THICK, 60, THICK, 46), (8, TALL - THICK, 48, THICK),
    (0, 60, THICK, 46), (0, 6, THICK, 46), (8, 49, 48, THICK),
)  # fmt: skip
SEGMENTS = (0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F)
PASS1 = 0x7E721701
Check = tuple[str, object, bool]


def digits() -> np.ndarray:
    """Where the date has color, in a box of its size."""
    out = np.zeros((TALL, LENGTH), bool)
    for x, digit in zip(AT_X, DATE):
        for k, (bx, by, w, h) in enumerate(BARS):
            if SEGMENTS[int(digit)] >> k & 1:
                out[by : by + h, x + bx : x + bx + w] = True
    return out


def load(path: Path) -> np.ndarray:
    """The JPEG's own Y, Cb, Cr, H x W x 3; raises when the file is cut off."""
    with Image.open(path) as image:
        image.draft("YCbCr", image.size)
        return np.asarray(image, np.float32)


def box(picture: np.ndarray, border: int = 0) -> np.ndarray:
    """The place of the date, with a border."""
    y, x = picture.shape[0] - MARGIN - TALL, W - MARGIN - LENGTH
    return picture[y - border : y + TALL + border, x - border : x + LENGTH + border]


def sizes(path: Path, height: int) -> list[Check]:
    """The size in the compressed picture and in the EXIF block, and the thumbnail."""
    with Image.open(path) as image:
        tags = image.getexif().get_ifd(0x8769)
        exif = (tags.get(0xA002), tags.get(0xA003))
        out: list[Check] = [
            ("size in the compressed picture", image.size, image.size == (W, height)),
            ("size in the EXIF block", exif, exif == (W, height)),
        ]
    data = path.read_bytes()
    start = data.index(b"Exif\0\0") + 6
    order = "<" if data[start : start + 2] == b"II" else ">"
    read = lambda form, at: struct.unpack_from(order + form, data, start + at)  # noqa: E731
    first = read("I", 4)[0]
    second = read("I", first + 2 + 12 * read("H", first)[0])[0]
    found = {tag: value for tag, _, _, value in (read("HHII", second + 2 + 12 * k) for k in range(read("H", second)[0]))}
    at = start + found[0x201]
    thumb = np.asarray(Image.open(io.BytesIO(data[at : at + found[0x202]])).convert("L"), float)
    bar = round((120 - 160 * height / W) / 2)
    dark = float(np.r_[thumb[: max(bar - 3, 0)], thumb[120 - max(bar - 3, 0) :]].max(initial=0))
    out.append(("thumbnail", (thumb.shape[::-1], "bars at most", dark), thumb.shape == (120, 160) and dark < 40))
    return out


def middle(wide: np.ndarray, whole: np.ndarray) -> list[Check]:
    """65:24 is the middle of the 4:3 picture, at the same scale."""
    height = wide.shape[0]
    top = (H - height) // 2
    a = wide[100:-100, 100:-100:3, 0]
    miss = {}
    for dy in range(-12, 13):
        for dx in (-8, -4, -2, -1, 0, 1, 2, 4, 8) if abs(dy) < 3 else (0,):
            b = whole[top + dy + 100 : top + dy + height - 100, 100 + dx : W - 100 + dx : 3, 0]
            miss[dy, dx] = float(np.abs(a - b[:, : a.shape[1]]).mean())
    best = min(miss, key=miss.__getitem__)
    return [
        ("place of the crop: down, right of the middle", best, best[1] == 0 and abs(best[0]) <= 2),
        ("mean difference from the 4:3 picture, codes", round(miss[best], 2), miss[best] < 2),
    ]


def dated(picture: np.ndarray, plain: np.ndarray, most: float = 30) -> list[Check]:
    """The date is there: its shape, its color, and a glow around it. ``plain``: the same picture without it; ``most``: the reddest that
    the glow may be on average."""
    want, now, old = digits(), box(picture), box(plain)
    change = now - old
    inner = want & np.roll(want, 5, 0) & np.roll(want, -5, 0) & np.roll(want, 5, 1) & np.roll(want, -5, 1)
    color = now[inner].mean(0)
    # the halation adds light of its own: Y + g, Cb - 0.44 g, Cr + 0.75 g, with g up to about 25 here
    right = 140 <= color[0] <= 200 and 15 <= color[1] <= 75 and 185 <= color[2] <= 245
    shape = np.abs(now - np.array(ORANGE)).sum(2) < np.abs(now - old[~want].mean(0)).sum(2)
    far = want | np.roll(want, 4, 0) | np.roll(want, -4, 0) | np.roll(want, 4, 1) | np.roll(want, -4, 1)
    sure = inner | ~far
    match = float((shape == want)[sure].mean())
    ring = np.ones((TALL + 80, LENGTH + 80), bool)
    ring[20:-20, 20:-20] = False
    glow = (box(picture, 40) - box(plain, 40))[ring].mean(0)
    away = (picture - plain)[picture.shape[0] - MARGIN - TALL - 500 : picture.shape[0] - MARGIN - TALL - 400, W - MARGIN - LENGTH : W - MARGIN]
    return [
        ("color of the digits, Y Cb Cr", [round(float(c)) for c in color], bool(right)),
        ("share of the pixels that are digits or background as they must be", round(match, 4), match > 0.98),
        ("change inside the box, between the digits", [round(float(c), 1) for c in change[~far].mean(0)], True),
        ("glow 20 to 40 pixels outside the box, Y Cb Cr", [round(float(c), 1) for c in glow], 1 <= glow[2] <= most and glow[0] > 0),
        ("light 400 pixels above, Cr", round(float(np.abs(away[..., 2]).mean()), 2), True),
    ]


def played(screen: np.ndarray, picture: np.ndarray) -> list[Check]:
    """The playback screen shows this picture. ``screen`` is its brightness, 480 x 720; the histogram covers the lower half."""
    best = (-1.0, 0)
    small = Image.fromarray(np.clip(picture[..., 0], 0, 255).astype(np.uint8))
    for wide in range(540, 721, 6):
        height = min(round(wide * picture.shape[0] / picture.shape[1]), 480)
        top, left = (480 - height) // 2, (720 - wide) // 2
        rows = slice(top + 4, 180)
        want = np.asarray(small.resize((wide, height), Image.Resampling.BOX), float)[4 : 180 - top]
        best = max(best, (float(np.corrcoef(want.flat, screen[rows, left : left + wide].flat)[0, 1]), wide))
    bar = screen[: max((480 - round(best[1] * picture.shape[0] / picture.shape[1])) // 2 - 4, 0), 100:620]
    dark = float(np.median(bar)) if bar.size else 0.0  # the 4:3 photo of the same scene has picture there
    return [
        ("playback shows this photo: likeness, width on the screen", (round(best[0], 3), best[1]), best[0] > 0.9),
        ("black above it", dark, dark < 25),
    ]


def records(log: dict, name: str, wide: int, date: bool) -> list[Check]:
    """The Debug Log of one job."""
    found = log["jobs"][name]["log"]
    get = lambda event: [r["args"] for r in found if r["event"] == event]  # noqa: E731
    ends = {(a["result"], int(a["pass"], 16)) for a in get("raw_crop_end")}
    size = {(a["photo"]["width"], a["photo"]["height"]) for a in get("raw_crop_size")}
    return [
        ("log: refusals", get("raw_crop_no"), not get("raw_crop_no")),
        ("log: result and pass table", sorted(ends), ends == {(0, PASS1)}),
        ("log: size", sorted(size), size == ({(W, wide)} if wide else set())),
        ("log: the date", get("raw_crop_date") + get("raw_crop_glow"), bool(get("raw_crop_date")) == bool(get("raw_crop_glow")) == date),
        ("log: records lost", log["jobs"][name]["lost"], not log["jobs"][name]["lost"]),
    ]


def judge(out: Path) -> int:
    log, bad = json.loads((out / "log.json").read_text()), 0

    def show(name: str, checks: list[Check]) -> None:
        nonlocal bad
        print(name)
        for what, found, ok in checks:
            bad += not ok
            print("  ", "ok  " if ok else "FAIL", what, found)

    have = {p.stem: p for p in sorted(out.glob("*.jpg"))}
    show("the run", [
        ("the camera had to restart after a failure", log.get("recovered", 0), not log.get("recovered")),
        ("the camera is as before", log.get("put back"), bool(log.get("put back"))),
        ("the JPEGs", list(have), {"1-plain", "3-date", "5-plain", "6-soft-focus"} <= have.keys() and len(have) == 6),
    ])  # fmt: skip
    moved = lambda restart: sorted({b for c in log.get("changes", []) if c["restart"] == restart for b in c["blocks"]})  # noqa: E731
    print("the RAM between the parts of the firmware, read only:", log.get("looks"))
    for what, blocks in (("without a restart", moved(False)), ("over a restart", moved(True))):
        first = [b for b in blocks if int(b, 16) < 0x7E4D0000]
        print("   blocks of 1 KB that changed", what, len(blocks), "| in 0x7E4C9800-0x7E4D0000", first)
    print("   ART2, which 6-soft-focus used:", log.get("ART2"))
    pictures = {}
    for name, path in have.items():
        wide = 0 if "wide" not in name else 1696 if "1696" in name else 1704
        checks = records(log, name, wide, "date" in name)
        try:
            checks += sizes(path, wide or H)
            pictures[name] = load(path)
        except (OSError, ValueError, KeyError, struct.error) as error:
            checks.append(("the file opens to its end", type(error).__name__, False))
        show(name, checks)
    plain = pictures.get("1-plain")
    if plain is None:
        return bad + 1
    wide_plain = next((pictures[n] for n in ("2-wide", "2b-wide-1696") if n in pictures), None)
    if wide_plain is not None:
        show("65:24 without the date", middle(wide_plain, plain))
        screen = next((p for p in (out / "playback.png", out / "playback-1696.png") if p.exists()), None)
        if screen is None:
            show("playback", [("a screenshot", None, False)])
        else:
            show("playback", played(np.asarray(Image.open(screen).convert("L"), float), wide_plain))
    if "3-date" in pictures:
        show("the date in 4:3", dated(pictures["3-date"], plain))
        Image.fromarray(box(pictures["3-date"], 120).astype(np.uint8), "YCbCr").convert("RGB").save(out / "date.png")
    for name in ("4-wide-date", "4b-wide-date-1696"):
        if name in pictures and wide_plain is not None:
            show("the date in 65:24", dated(pictures[name], wide_plain, 60))  # the bright square beside it glows too
            Image.fromarray(box(pictures[name], 120).astype(np.uint8), "YCbCr").convert("RGB").save(out / "date-wide.png")
    if "5-plain" in pictures:
        differ = float(np.abs(pictures["5-plain"] - plain).max()) if pictures["5-plain"].shape == plain.shape else 999
        show("4:3 at the end", [("largest difference from the first one, codes", differ, differ == 0)])
    print("PASS" if not bad else f"FAIL: {bad} checks")
    return bad


def self_check() -> int:
    """The checks of the pictures on synthetic ones, saved as JPEG as the camera does."""
    rng = np.random.default_rng(1)
    y, x = np.mgrid[:H, :W].astype(np.float32)
    whole = np.stack([90 + 60 * np.sin(x / 97) * np.cos(y / 61), 128 + 20 * np.sin(x / 300), 128 + 20 * np.cos(y / 200)], 2)
    whole[3000:, 3600:] = (20, 128, 128)
    whole += rng.normal(0, 1, whole.shape)

    def jpeg(p: np.ndarray) -> np.ndarray:
        file = io.BytesIO()
        Image.fromarray(np.clip(p, 0, 255).astype(np.uint8), "YCbCr").save(file, "JPEG", quality=95, subsampling=1)
        file.seek(0)
        return load(file)  # type: ignore[arg-type]

    def stamped(p: np.ndarray, color: tuple[int, ...] = ORANGE, glow: float = 20, down: int = 0) -> np.ndarray:
        out = p.copy()
        top, left = p.shape[0] - MARGIN - TALL + down, W - MARGIN - LENGTH
        out[top : top + TALL, left : left + LENGTH][digits()] = color
        out[top - 60 : top + TALL + 60, left - 60 : left + LENGTH + 60] += np.array([1, -0.44, 0.75], np.float32) * glow
        return out

    crop = (H - 1704) // 2
    good, wide = jpeg(whole), jpeg(whole[crop:-crop])
    squeezed = np.asarray(Image.fromarray(np.clip(whole, 0, 255).astype(np.uint8), "YCbCr").resize((W, 1704)), np.float32)
    screen = np.zeros((480, 720))
    screen[107:373] = np.asarray(Image.fromarray(np.clip(wide[..., 0], 0, 255).astype(np.uint8)).resize((720, 266)), float)
    other = np.asarray(Image.fromarray(np.clip(good[..., 0], 0, 255).astype(np.uint8)).resize((640, 480)), float)
    other = np.pad(other, ((0, 0), (40, 40)))
    for shown in (screen, other):
        shown[185:423, 105:615] = 255  # the histogram
    cases = {
        "playback": (played(screen, wide), True),
        "playback of the 4:3 photo": (played(other, wide), False),
        "crop": (middle(wide, good), True),
        "crop 40 lines too low": (middle(jpeg(whole[crop + 40 : crop + 40 + 1704]), good), False),
        "squeezed, not cropped": (middle(squeezed, good), False),
        "date": (dated(jpeg(stamped(whole)), good), True),
        "date in blue": (dated(jpeg(stamped(whole, (150, 200, 48))), good), False),
        "no date": (dated(good, good), False),
        "no glow": (dated(jpeg(stamped(whole, glow=0)), good), False),
        "date 20 lines too low": (dated(jpeg(stamped(whole, down=20)), good), False),
    }
    bad = 0
    for name, (checks, want) in cases.items():
        passed = all(ok for *_, ok in checks)
        bad += passed != want
        print(
            "ok  " if passed == want else "FAIL", name, "->", "passes" if passed else "fails", [(w, f) for w, f, ok in checks if not ok] if not passed else ""
        )
    return bad


if __name__ == "__main__":
    sys.exit(min(1, self_check() if sys.argv[1] == "self-check" else judge(Path(sys.argv[1]))))
