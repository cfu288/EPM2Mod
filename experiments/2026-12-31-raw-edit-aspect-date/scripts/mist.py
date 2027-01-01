"""The edit Mist in Python, fitted to photos through a real mist filter. GLOW in gen/raw-edit-colors/develop.s does the same steps with whole
numbers (mist_check.py compares the two).

    uv run python experiments/2026-12-31-raw-edit-aspect-date/scripts/mist.py [SHEETS [PHOTOS [PAIRS]]]

It checks the limits below on a night scene and a day scene made from numbers. The exit status is 0 if all pass. With SHEETS, a folder, it also
writes each picture with Mist Off, Low and High. With PHOTOS, the folder of the JPEGs of PHOTOS without Mist (P3250060-off.jpg and so on, the
owner's), it checks them too. With PAIRS, the folder of the photos with and without a real filter (experiments/2026-12-31-mist-target/NOTES.md has the
sources), it also shows how near High comes to the filter. No photo is in git.
The numbers of Mist are in gen/raw-edit-colors/glow.py. The enlargement of the small picture is a bilinear one here, then the blur that the camera's
enlargement adds (SOFT).
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "gen" / "raw-edit-colors"))
import glow as G  # noqa: E402

W, H = 1600, 1200
#: The blur of the camera's enlargement, the sigma as a share of the longer side: measured on four pairs of JPEGs, Off and High, from the camera
SOFT = 18 / 1600
TO_YCC = np.array([[0.299, 0.587, 0.114], [-0.168736, -0.331264, 0.5], [0.5, -0.418688, -0.081312]])
#: Places in the photos that keep their color (not nearly gray ones, whose hue says little), as shares of the width and the height
PHOTOS = {
    "P3260131": {"pink carnation": (0.86, 0.27), "its center": (0.80, 0.25), "dark red": (0.43, 0.35), "its petal": (0.52, 0.36),
                 "light pink": (0.17, 0.62), "green leaf": (0.93, 0.66)},
    "P3290068": {"floor, top left": (0.206, 0.083), "floor": (0.30, 0.20)},
    "P3250060": {"sky top": (0.4, 0.12), "sky low": (0.55, 0.66)},
    "P3260168": {"blue sky": (0.1, 0.1)},
    "PA300151": {"grass": (0.25, 0.5)},
    "PA280249": {"big leaf": (0.84, 0.55)},
}  # fmt: skip
#: The pairs without and with a Black Pro-Mist 1/4
PAIRS = {"Lanterns": ("lan_no", "lan_bpm")} | {
    n: (f"a_{n}_NoFilter", f"a_{n}_BlackProMist") for n in ("KalinaYard", "Sky2", "KalinaYardCU", "LukaNagasaki")
}
WHITE, BLUE, MAGENTA, RED, GREEN = (190, 300), (1010, 300), (1290, 300), (740, 420), (740, 540)


def smooth(a: np.ndarray, passes: tuple[int, ...]) -> np.ndarray:
    """There and back along the lines and the columns, once for each pass; the last number has 8 more bits."""
    for part in passes:
        for axis in (1, 0):
            a = np.moveaxis(a, axis, 0).copy()
            for order in (range(len(a)), range(len(a) - 1, -1, -1)):
                last = a[order[0]] << 8  # the picture goes on past its border
                for i in order:
                    last = last + (((a[i] << 8) - last) * part >> 5)
                    a[i] = last + 128 >> 8
            a = np.moveaxis(a, 0, axis)
    return a


def mist(small: np.ndarray, focal: int = 0) -> tuple[np.ndarray, int]:
    """The small picture (Y, Cb, Cr) as the layer, and its mean brightness for the log."""
    middle = np.array([0, 128, 128])
    around = smooth(small << 8, (G.row(focal),))
    photo = small - middle
    mean = int(small[..., 0].sum()) // small[..., 0].size
    bright = around[..., :1] >> 8
    halo = np.maximum(np.minimum(bright - photo[..., :1], G.DARK - bright), 0)
    out = around - (middle << 8)
    light = (out[..., :1] * G.BLUR >> 16) + ((G.MEAN + (G.BRIGHT * mean >> 7)) * mean >> 8)
    color = (out[..., 1:] * (G.AROUND + G.COLOR * halo) >> 16) + (photo[..., 1:] * G.PLACE >> 8)
    keep = np.clip(2 * (photo[..., :1] - G.KEEP), 0, 256)
    light += keep * (photo[..., :1] - light) >> 8
    return np.clip(np.concatenate([light, color], 2) + middle, 0, 255), mean


def night() -> np.ndarray:
    """A street with lamps of several colors, in linear light."""
    f = np.zeros((H, W, 3))
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    f += np.array([0.004, 0.006, 0.014]) * (1.6 - yy / H)[..., None]
    rng, x = np.random.default_rng(3), 0
    while x < W:
        wide, top = int(rng.integers(130, 240)), int(rng.integers(330, 560))
        f[top:840, x : x + wide] = np.array([0.012, 0.011, 0.012]) * rng.uniform(0.7, 1.6)
        for wy in range(top + 30, 800, 75):
            for wx in range(x + 18, x + wide - 40, 52):
                if rng.random() < 0.3:
                    f[wy : wy + 42, wx : wx + 28] = np.array([1.0, 0.62, 0.26]) * rng.choice([0.12, 0.25, 0.5])
        x += wide
    f[840:] = np.array([0.02, 0.02, 0.022]) * (1 + 0.5 * (yy[840:] - 840) / 360)[..., None]
    white, red = (40, 34, 27), (38, 1.5, 1)
    for at, size, color in (
        (WHITE, 26, white), ((470, 300), 26, (46, 22, 5)), (RED, 20, (40, 1.6, 1)), ((740, 480), 20, (8, 4.4, 0.3)),
        (GREEN, 20, (1.2, 30, 9)), (BLUE, 24, (2.2, 5, 46)), (MAGENTA, 24, (30, 2.5, 30)), ((1450, 620), 9, white),
        ((1400, 620), 9, white), ((1230, 680), 8, red), ((1190, 680), 8, red),
    ):  # fmt: skip
        away = np.hypot(xx - at[0], yy - at[1])
        disc = np.clip((size - away) / 3 + 0.5, 0, 1) + 0.012 * np.exp(-np.maximum(away - size, 0) / 7)  # and the small blur of a lens
        shine = np.exp(-(((xx - at[0]) / (size * 1.8)) ** 2)) * np.clip((yy - 850) / 60, 0, 1) * np.exp(-np.maximum(yy - 850, 0) / 200)
        f += np.array(color) * (disc + 0.006 * shine)[..., None]
    for ys, xs in ((slice(600, 612), slice(250, 560)), (slice(660, 672), slice(250, 560)), (slice(600, 672), slice(250, 262)),
                   (slice(600, 672), slice(548, 560))):  # fmt: skip
        f[ys, xs] = [0.05, 0.9, 0.8]  # a sign whose light is not clipped to white
    return f


def day() -> np.ndarray:
    """Clouds, a white wall with a dark window, and a red area that is no light."""
    f = np.zeros((H, W, 3))
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    f[:] = np.array([0.12, 0.25, 0.5]) * (1.2 - yy / H * 0.5)[..., None]
    for cx, cy, rx, ry in ((400, 250, 220, 80), (560, 220, 160, 90), (1200, 330, 200, 60)):
        away = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
        f += (1.1 - f) * np.clip(1.4 * (1 - away), 0, 1)[..., None]
    f[600:] = [0.1, 0.16, 0.05]
    f[560:900, 900:1300] = [0.95, 0.9, 0.82]
    f[650:760, 1000:1080] = [0.03, 0.03, 0.04]
    f[700:1000, 200:500] = [0.6, 0.05, 0.03]
    f[650:900, 560:800] = [0.51, 0.0068, 0.061]  # the pink of a carnation, 222, 33, 96
    return f


def camera(light: np.ndarray) -> np.ndarray:
    """Linear light as Y, Cb, Cr: the sensor clips, then a tone curve."""
    x = (1 - np.exp(-2.2 * np.clip(light, 0, 1))) / (1 - np.exp(-2.2))
    return np.rint(255 * x**0.5) @ TO_YCC.T + [0, 128, 128]


def shrink(ycc: np.ndarray) -> np.ndarray:
    """The small picture, 160 x 120 or 120 x 160."""
    size = (160, 120) if ycc.shape[1] > ycc.shape[0] else (120, 160)
    return np.clip(np.rint(resize(ycc, size, Image.Resampling.BOX)), 0, 255).astype(int)


def resize(a: np.ndarray, size: tuple[int, int], how: Image.Resampling) -> np.ndarray:
    """Three channels in another size."""
    return np.stack([np.asarray(Image.fromarray(a[..., k].astype(np.float32)).resize(size, how)) for k in range(3)], 2)


def rgb(ycc: np.ndarray) -> np.ndarray:
    """Y, Cb, Cr as R, G, B."""
    return np.clip(np.rint((ycc - [0, 128, 128]) @ np.linalg.inv(TO_YCC).T), 0, 255).astype(int)


def add(ycc: np.ndarray, layer: np.ndarray, weight: int) -> np.ndarray:
    """The photo with its weight of 256, and the enlarged layer with the rest."""
    large = resize(layer, (ycc.shape[1], ycc.shape[0]), Image.Resampling.BILINEAR)
    return rgb((weight * ycc + (256 - weight) * soft(large, SOFT * max(ycc.shape))) / 256)


def soft(a: np.ndarray, sigma: float) -> np.ndarray:
    """Three channels with a Gaussian blur, which goes on past the border."""
    edge = int(4 * sigma)
    a = np.pad(a, ((edge, edge), (edge, edge), (0, 0)), "edge")
    y, x = np.fft.fftfreq(a.shape[0])[:, None, None], np.fft.fftfreq(a.shape[1])[None, :, None]
    out = np.fft.ifft2(np.fft.fft2(a, axes=(0, 1)) * np.exp(-2 * (np.pi * sigma) ** 2 * (x * x + y * y)), axes=(0, 1)).real
    return out[edge:-edge, edge:-edge]


def steps(picture: np.ndarray) -> list[np.ndarray]:
    """R, G and B at Low and High."""
    ycc = picture @ TO_YCC.T + [0, 128, 128]
    layer = mist(shrink(ycc))[0]
    return [add(ycc, layer, weight) for weight in (G.LOW, G.FULL)]


def lab(color: np.ndarray) -> tuple[float, float, float]:
    """Lightness, chroma and hue in degrees (CIELAB) of an sRGB color: HSV hardly sees a pink that turns red."""
    c = np.asarray(color) / 255
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    x, y, z = np.cbrt(c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]) / [0.9505, 1, 1.089])
    return 116 * y - 16, float(np.hypot(500 * (x - y), 200 * (y - z))), float(np.degrees(np.arctan2(200 * (y - z), 500 * (x - y))))


def turned(old: np.ndarray, new: np.ndarray) -> float:
    """How many degrees the hue moved."""
    return abs((lab(new)[2] - lab(old)[2] + 180) % 360 - 180)


def check(name: str, old: np.ndarray, sheets: Path | None, real: np.ndarray | None = None) -> tuple[np.ndarray, list[tuple[str, float, bool]]]:
    """A picture at High, and what Mist may not do to any picture."""
    low, high = steps(old)
    out = []
    share = [100 * float((x.max(2) >= 250).mean()) for x in (old, low, high)]
    out.append((f"{name}: pixels of 250 or more, in % of the picture, at Low and High over none, 0 or less", round(max(share[1:]) - share[0], 2), max(share[1:]) <= share[0]))
    strength = [np.percentile(np.hypot(*np.moveaxis(x @ TO_YCC[1:].T, 2, 0)), (60, 75, 90)) for x in (old, high)]
    print(f"     {name}: the strength of its colors at the 60th, 75th and 90th percentile, in %:", *np.round(100 * strength[1] / strength[0]).astype(int))
    size = (160, 160 * old.shape[0] // old.shape[1])
    a, b = (resize(x @ TO_YCC.T, size, Image.Resampling.BOX)[..., 0] for x in (old, high))
    near = smooth(np.rint(a).astype(int), (21,)) >= 235
    if near.any():
        worst = float(np.percentile(abs(b - a)[near], 95))
        out.append((f"{name}: change of near-white places, 95 % of them, 25 or less (small lights, NOTES.md)", round(worst, 1), worst <= 25))
    if sheets:
        sheet(sheets / f"{name}.jpg", [("Off", old), ("Low", low), ("High", high)] + ([] if real is None else [("The real filter 1/4", real)]))
    return high, out


def limits(sheets: Path | None) -> list[tuple[str, float, bool]]:
    """The two scenes: (what, the number, whether it passes)."""
    old = rgb(camera(night()))
    high, out = check("night", old, sheets)
    yy, xx = np.mgrid[0:H, 0:W]
    for name, at, own, others, side in (
        ("blue", BLUE, [2], [0, 1], yy < H), ("magenta", MAGENTA, [0, 2], [1], yy < H),
        ("red", RED, [0], [1, 2], yy < RED[1]), ("green", GREEN, [1], [0, 2], yy > GREEN[1]),
    ):  # fmt: skip
        away = np.hypot(xx - at[0], yy - at[1])
        color = high[(away >= 34) & (away < 44) & side].mean(0)
        more = color[own].min() - color[others].max()
        out.append((f"{name} lamp, 10 pixels out: its own color over the others, 10 or more", round(float(more)), bool(more >= 10)))
    return out + check("day", rgb(camera(day())), sheets)[1]


def load(path: Path) -> np.ndarray:
    """A photo with at most 1600 pixels."""
    photo = Image.open(path).convert("RGB")
    photo.thumbnail((1600, 1600), Image.Resampling.BOX)
    return np.asarray(photo).astype(float)


def photo_limits(folder: Path, sheets: Path | None) -> list[tuple[str, float, bool]]:
    """The same for the photos, and the hue of their surfaces at High."""
    out: list[tuple[str, float, bool]] = []
    for name, places in PHOTOS.items():
        old = load(folder / f"{name}-off.jpg")
        high, more = check(name, old, sheets)
        out += more
        h, w, _ = old.shape
        for what, (x, y) in places.items():
            box = np.s_[int(y * h) - 8 : int(y * h) + 8, int(x * w) - 8 : int(x * w) + 8]
            a, b = old[box].mean((0, 1)), high[box].mean((0, 1))
            out.append((f"{what}: turn of the hue, 4 degrees or less", round(turned(a, b), 1), turned(a, b) <= 4))
    return out


def pairs(folder: Path, sheets: Path | None) -> list[tuple[str, float, bool]]:
    """The pairs: the brightness of the darkest 1 %, 5 % and so on without the filter, with it, and with Mist High."""
    out, parts = [], (1, 5, 15, 30, 50, 70, 85, 95, 99)
    for name, (without, through) in PAIRS.items():
        old, real = load(folder / f"{without}.jpg"), load(folder / f"{through}.jpg")
        high, more = check(name, old, sheets, real)
        tones = [np.percentile((x @ TO_YCC[0])[30:-30, 30:-30], parts) for x in (old, real, high)]
        for what, tone in zip(("no filter", "the filter", "Mist High"), tones):
            print(f"     {name:13}{what:11}", *(f"{v:4.0f}" for v in tone))
        before, after = (float(abs(t - tones[1]).mean()) for t in (tones[0], tones[2]))
        out += more + [(f"{name}: mean distance of these tones from the filter, less than the {before:.1f} without the edit", round(after, 1), after < before)]
    return out


def sheet(path: Path, pictures: list[tuple[str, np.ndarray]]) -> None:
    """Four versions of a picture, two beside two."""
    h, w, _ = pictures[0][1].shape
    size = (1000, 1000 * h // w)
    page = Image.new("RGB", (2010, 2 * size[1] + 80), (18, 18, 18))
    draw, font = ImageDraw.Draw(page), ImageFont.load_default(26)
    for i, (text, picture) in enumerate(pictures):
        x, y = 1010 * (i % 2), (size[1] + 40) * (i // 2)
        draw.text((x + 4, y + 4), text, (235, 235, 235), font)
        page.paste(Image.fromarray(np.clip(picture, 0, 255).astype(np.uint8)).resize(size), (x, y + 40))
    page.save(path, quality=90)


if __name__ == "__main__":
    where, photos, filters = (Path(sys.argv[k]) if len(sys.argv) > k else None for k in (1, 2, 3))
    results = limits(where)
    results += photo_limits(photos, where) if photos else []
    results += pairs(filters, where) if filters else []
    for what, value, ok in results:
        print("ok  " if ok else "FAIL", what, "|", value)
    sys.exit(not all(ok for *_, ok in results))
