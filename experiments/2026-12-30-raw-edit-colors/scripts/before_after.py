"""Judge JPEGs of the synthetic charts, one for each RAW edit at its lowest and highest value, against what the guide promises.

    uv run --with numpy --with pillow python experiments/2026-12-30-raw-edit-colors/scripts/before_after.py FOLDER

FOLDER has COLOR_PART+-7.jpg (blue_hue-7.jpg), grain_0/1/4/7, mist_off/low/high, sharpness and saturation _-2/_+0/_+2, and crop_*. The
limits come from docs/guide/raw-edits.md and the usual meaning of each color's name, and not from the numbers of the firmware. They were
written before the pictures were opened. The exit status is 0 if all pass.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

#: Each color's hue in degrees, as HSV of the sRGB color with that name
HUES = {"red": 0, "orange": 30, "yellow": 60, "green": 120, "aqua": 180, "blue": 240, "purple": 270, "magenta": 300}
#: Places on the color chart (make_raw.py of raw-edit-hsl) in JPEG pixels, left, top, right, bottom, away from borders
STRONG, PALE, SKY, SUNSET = (150, 170, 4450, 270), (150, 420, 4450, 500), (184, 662, 2214, 772), (2424, 662, 4454, 772)
GRAYS = ((184, 1592, 884, 2192), (1124, 1592, 1824, 2192), (184, 2492, 884, 3192))
results: list[bool] = []


def say(what: str, value: object, ok: object) -> None:
    """One result."""
    results.append(bool(ok))
    print("ok  " if ok else "FAIL", what, "|", value)


class Chart:
    """A JPEG of the color chart: its two rows of hues, a sky and a sunset, 430 places each, and its gray areas."""

    def __init__(self, path: Path) -> None:
        photo = Image.open(path).convert("RGB")
        self.photo = photo
        self.rows = [np.asarray(photo.crop(b).resize((430, 1), Image.Resampling.BOX), float)[0] for b in (STRONG, PALE, SKY, SUNSET)]
        self.gray = np.array([np.asarray(photo.crop(b), float).mean((0, 1)) for b in GRAYS])
        patch = np.asarray(photo.crop(GRAYS[1]).convert("L"), float)
        self.noise, self.detail = float(patch.std()), float(np.asarray(photo.convert("L").filter(ImageFilter.Kernel((3, 3), [0, -1, 0, -1, 4, -1, 0, -1, 0], 1, 128)), float)[1100:1400].std())


def hue(c: np.ndarray) -> np.ndarray:
    """HSV hue in degrees."""
    r, g, b = np.moveaxis(c, -1, 0)
    return np.degrees(np.arctan2(3**0.5 * (g - b), 2 * r - g - b)) % 360


def turn(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Degrees from a to b, -180 to 180."""
    return (b - a + 180) % 360 - 180


def chroma(c: np.ndarray) -> np.ndarray:
    """The distance from gray."""
    return np.hypot(2 * c[..., 0] - c[..., 1] - c[..., 2], 3**0.5 * (c[..., 1] - c[..., 2])) / 2


def light(c: np.ndarray) -> np.ndarray:
    """Y."""
    return c @ [0.299, 0.587, 0.114]


def colors(folder: Path, zero: Chart) -> None:
    """Each color alone: the named color changes as the edit says, the colors on the other side and the grays stay."""
    ways = {}
    for name, at in HUES.items():
        here = [(abs(turn(np.full(430, at), hue(r))) <= 12) & (chroma(r) >= 40) for r in zero.rows]  # paler ones have no sure hue
        far = [abs(turn(np.full(430, at), hue(r))) >= 90 for r in zero.rows]
        rows = [k for k, h in enumerate(here) if h.sum() >= 3]
        say(f"{name}: the chart has the color, in the pale row and another one", [int(h.sum()) for h in here], 1 in rows and len(rows) > 1)
        seen = {}
        for part in ("hue", "saturation", "luminance"):
            for step in ("-7", "+7"):
                new = Chart(folder / f"{name}_{part}{step}.jpg")
                seen[part, step] = [
                    (
                        float(turn(hue(a[h]), hue(b[h])).mean()),
                        float(100 * (chroma(b[h]).mean() / chroma(a[h]).mean() - 1)),
                        float((light(b[h]) - light(a[h])).mean()),
                    )
                    for a, b, h in ((zero.rows[k], new.rows[k], here[k]) for k in rows)
                ]
                most = max(float(abs(b[f] - a[f]).max(-1).mean()) for a, b, f in zip(zero.rows, new.rows, far) if f.any())
                say(f"{name} {part} {step}: colors a quarter turn away or more keep their color, 4 or less", round(most, 1), most <= 4)
                gray = float(abs(new.gray - zero.gray).max())
                say(f"{name} {part} {step}: grays stay, 1.5 or less", round(gray, 1), gray <= 1.5)
        low, high = ([round(x[0], 1) for x in seen["hue", s]] for s in ("-7", "+7"))
        ways[name] = np.sign(high[0])
        say(f"{name} hue -7 and +7: turn in opposite ways, 4 degrees or more", (low, high), all(a * b < 0 and min(abs(a), abs(b)) >= 4 for a, b in zip(low, high)))
        low, high = ([round(x[1]) for x in seen["saturation", s]] for s in ("-7", "+7"))
        say(f"{name} saturation -7: 40 % weaker or more", low, max(low) <= -40)
        say(f"{name} saturation +7: the pale row 10 % stronger or more, no row weaker", high, high[rows.index(1)] >= 10 and min(high) >= -2)
        low, high = ([round(x[2], 1) for x in seen["luminance", s]] for s in ("-7", "+7"))
        say(f"{name} luminance -7: darker by 5 or more", low, max(low) <= -5)
        say(f"{name} luminance +7: brighter by 3 or more", high, min(high) >= 3)
    say("hue +7 turns every color the same way around the circle", {k: int(v) for k, v in ways.items()}, set(ways.values()) in ({1.0}, {-1.0}))


def whole(folder: Path) -> None:
    """Sharpness, Saturation and Grain."""
    for name in ("sharpness", "saturation"):
        a, b, c = (Chart(folder / f"{name}_{v}.jpg") for v in ("-2", "+0", "+2"))
        if name == "sharpness":
            say("sharpness: detail rises from -2 to 0 to +2", [round(x.detail, 2) for x in (a, b, c)], a.detail < b.detail < c.detail)
        else:
            strength = [float(chroma(x.rows[1]).mean()) for x in (a, b, c)]
            say("saturation: pale colors rise by 5 % or more a side", np.round(strength, 1).tolist(), strength[0] * 1.05 < strength[1] and strength[1] * 1.05 < strength[2])
        gray = max(float(abs(x.gray - b.gray).max()) for x in (a, c))
        say(f"{name}: grays stay, 1.5 or less", round(gray, 1), gray <= 1.5)
    grain = [Chart(folder / f"grain_{v}.jpg") for v in (0, 1, 4, 7)]
    noise = [round(g.noise, 2) for g in grain]
    say("grain: more noise at each of 0, 1, 4 and 7, and 6 or more at 7", noise, all(x < y for x, y in zip(noise, noise[1:])) and noise[-1] >= 6)
    gray = max(float(abs(light(g.gray[:2]) - light(grain[0].gray[:2])).max()) for g in grain)
    say("grain: the brightness of dark and middle gray stays, 2 or less", round(gray, 1), gray <= 2)


def mist(folder: Path) -> None:
    """Mist on the chart with lamps: dark, middle gray, white."""
    boxes = ((4500, 3350, 4580, 3430), (2420, 1180, 2480, 1230), (760, 1392, 840, 1472))
    off, low, high = (
        np.array([np.asarray(Image.open(folder / f"mist_{v}.jpg").convert("L").crop(b), float).mean() for b in boxes]) for v in ("off", "low", "high")
    )
    say("mist: the dark gets lighter, 4 or more at High", np.round((low - off, high - off), 1).tolist(), (high - off)[0] >= 4)
    share = (low - off)[0] / max((high - off)[0], 0.1)
    say("mist: Low is half of High, 0.35 to 0.65", round(float(share), 2), 0.35 <= share <= 0.65)
    say("mist: less contrast, the gray surface gets darker at High", round(float((high - off)[1]), 1), (high - off)[1] <= -4)
    say("mist: white stays, 3 or less", round(float(abs(high - off)[2]), 1), abs(high - off)[2] <= 3)


def crops(folder: Path, zero: Chart) -> None:
    """The wide formats and the date."""
    full = np.asarray(zero.photo, float)
    for name, size in (("21x9", (4608, 1976)), ("65x24", (4608, 1704))):
        photo = Image.open(folder / f"crop_{name}.jpg").convert("RGB")
        say(f"crop {name}: its size", photo.size, photo.size == size)
        top = (3456 - photo.height) // 2
        off = float(abs(np.asarray(photo, float) - full[top : top + photo.height]).mean()) if photo.width == 4608 else 999.0
        say(f"crop {name}: it is the middle of the photo, 2 or less", round(off, 2), off <= 2)
    for name, plain in (("4x3 date", zero.photo), ("65x24 date", Image.open(folder / "crop_65x24.jpg").convert("RGB"))):
        photo = Image.open(folder / f"crop_{name}.jpg").convert("RGB")
        if photo.size != plain.size:
            say(f"{name}: the size of the photo without it", photo.size, False)
            continue
        changed = abs(np.asarray(photo, float) - np.asarray(plain, float)).max(-1) > 40
        y, x = np.nonzero(changed)
        say(f"{name}: something is stamped", len(x), len(x) > 1000)
        if len(x):
            place = np.percentile(x, 1) / photo.width, np.percentile(y, 1) / photo.height
            say(f"{name}: only in the lower right corner", np.round(place, 2).tolist(), place[0] >= 0.6 and place[1] >= 0.7)
            r, g, b = np.asarray(photo, float)[changed].mean(0)
            say(f"{name}: orange", [round(v) for v in (r, g, b)], r > g > b and r - b > 60)


if __name__ == "__main__":
    where = Path(sys.argv[1])
    first = Chart(where / "grain_0.jpg")
    colors(where, first)
    whole(where)
    mist(where)
    crops(where, first)
    print(f"{sum(results)} of {len(results)} passed")
    sys.exit(not all(results))
