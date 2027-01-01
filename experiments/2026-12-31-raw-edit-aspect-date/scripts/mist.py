"""The edit Mist in Python: a glow around the lamps of a picture, in the color of each lamp, and a weak veil beside everything bright. GLOW in gen/raw-edit-colors/develop.s does
the same steps with whole numbers (mist_check.py compares the two).

    uv run python experiments/2026-12-31-raw-edit-aspect-date/scripts/mist.py [SHEETS [PHOTOS]]

Without SHEETS it checks the limits below on a night scene and a day scene made from numbers. The exit status is 0 if all pass. With SHEETS,
a folder, it also writes night.png and day.png: no edit, the red halation of raw-edit-colors-7 at 7, Mist Low and High. With PHOTOS, the folder of
the JPEGs of PATCHES without Mist (P3250060-off.jpg and so on, the owner's, not in git), it checks the limits on them too.
The numbers of Mist are in gen/raw-edit-colors/glow.py. The enlargement of the small picture is a bilinear one here. On those photos the camera's own
Mist of raw-edit-colors-9 differs from this by 0.5 to 1.2 of 255 (mean of the small picture).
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
TO_YCC = np.array([[0.299, 0.587, 0.114], [-0.168736, -0.331264, 0.5], [0.5, -0.418688, -0.081312]])
#: Places in the photos, as shares of the width and the height: surfaces that keep their color, sky, dark places beside something wide and bright, and
#: lamps in front of something dark, with their own channels and the least that each of them gets
PATCHES = {
    "P3260131": {"surface": {"pink carnation": (0.86, 0.27), "its center": (0.80, 0.25), "dark red": (0.43, 0.35), "its petal": (0.52, 0.36),
                             "light pink": (0.17, 0.62), "leaf": (0.72, 0.93), "green leaf": (0.93, 0.66)},
                 "dark": {"leaf by the window": (0.475, 0.19), "dark leaf": (0.13, 0.75)}},
    "P3290068": {"surface": {"floor, top left": (0.206, 0.083), "floor": (0.30, 0.20)},
                 "dark": {"wall by the skylight": (0.66, 0.5), "beam by the skylight": (0.945, 0.75)}},
    "P3250060": {"sky": {"sky top": (0.4, 0.12), "sky low": (0.55, 0.66)},
                 "lamp": {"red signal": (0.928, 0.665, (0,), 26), "yellow lamp": (0.655, 0.875, (0, 1), 20), "headlight": (0.117, 0.83, (0, 1, 2), 6)}},
    "P3260168": {"sky": {"blue sky": (0.1, 0.1)}},
    "PA300151": {"surface": {"grass": (0.25, 0.5)}, "dark": {"palm crown": (0.73, 0.79)}},
    "PA280249": {"surface": {"big leaf": (0.84, 0.55)}},
}  # fmt: skip
WHITE, BLUE, MAGENTA, RED, GREEN = (190, 300), (1010, 300), (1290, 300), (740, 420), (740, 540)


def split(small: np.ndarray) -> np.ndarray:
    """R, G and B of the small picture, 0 to 255."""
    y, b, r = (small[..., k].astype(int) - o for k, o in enumerate((0, 128, 128)))
    m = G.TO_RGB
    return np.stack([np.clip(y + (m[k] * b + m[k + 1] * r >> 5), 0, 255) for k in (0, 2, 4)], 2)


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


def lamps(strongest: np.ndarray, wide: tuple[int, ...]) -> np.ndarray:
    """How much of a lamp each pixel is, 0 to 255. A sky or a flower has as much around it, so it is none."""
    return np.clip((strongest - np.maximum(G.START, 2 * smooth(strongest, wide))) * G.GAIN >> 6, 0, 255)


def veil(place: np.ndarray, around: np.ndarray) -> np.ndarray:
    """How much brighter the light makes a place that its wide surroundings have more than it. It is the same light for R, G and B, so the
    color stays. In the camera a loop counts the steps."""
    light = np.maximum(around - place * place, 0) * G.VEIL >> 7
    twice, steps = 2 * (place.max(2) + G.TOE)[..., None], np.zeros_like(light)
    for bit in (128, 64, 32, 16, 8, 4, 2, 1):
        more = steps + bit
        steps = np.where(more * (more - 1 + twice) <= light, more, steps)
    return steps


def mist(small: np.ndarray, focal: int = 0) -> tuple[np.ndarray, int, int]:
    """The small picture (Y, Cb, Cr) as the light to add, and the log's numbers: the brightest pixel and the pixels of lamps."""
    near, wide, strong, half, *_ = G.row(focal)
    rgb_ = split(small)
    strongest = rgb_.max(2)
    lamp = lamps(strongest, wide)
    # the color comes from the colored pixels: a clipped lamp has its color only at its edge
    weight = lamp * ((strongest - rgb_.min(2)) * G.PURE // np.maximum(strongest, 1) + G.PALE) >> 8
    light, color = smooth(lamp << 8, (near,)), smooth(rgb_ * weight[..., None], (near,))
    color = (color << 8) // np.maximum(color.max(2), 1)[..., None]  # its strongest channel counts as 1, to the power 4
    for _ in range(2):
        color = color * color >> 8
    glow = ((light * strong << 4) // (light + (half << 8)))[..., None] * color
    glow = glow * (255 - strongest)[..., None] >> 16  # a place that is bright itself gets less
    around = smooth(rgb_ * rgb_ * (255 - lamp)[..., None] >> 8, wide)  # a lamp has its glow already
    out = np.minimum(glow + 16 * veil(smooth(rgb_, (near,)), around), 254 * 16)
    back = np.array(G.FROM_RGB).reshape(3, 3)
    return (out @ back.T + [1024, 128 * 2048 + 1024, 128 * 2048 + 1024]) >> 11, int(strongest.max()), int((lamp > 0).sum())


def halation(small: np.ndarray) -> np.ndarray:
    """The red glow of raw-edit-colors-7, which Mist replaces."""
    y = small[..., 0].astype(int)
    source = np.clip(2 * (y - max(150, 3 * int(y.max()) >> 2)), 0, 160)
    a = source << 8
    for axis in (1, 0):
        a = np.moveaxis(a, axis, 0).copy()
        for order in (range(len(a)), range(len(a) - 1, -1, -1)):
            last = np.zeros_like(a[0])
            for i in order:
                last = last + (a[i] - last >> 1)
                a[i] = last
        a = np.moveaxis(a, 0, axis)
    g = np.clip(3 * ((a >> 8) - source), 0, 160)
    return np.stack([g, 128 - (7 * g >> 4), 128 + (3 * g >> 2)], 2)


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
    """The picture with the enlarged glow and its weight of 256."""
    return rgb(ycc + weight / 256 * (resize(layer, (ycc.shape[1], ycc.shape[0]), Image.Resampling.BILINEAR) - [0, 128, 128]))


def lab(color: np.ndarray) -> tuple[float, float, float]:
    """Lightness, chroma and hue in degrees (CIELAB) of an sRGB color: HSV hardly sees a pink that turns red."""
    c = np.asarray(color) / 255
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    x, y, z = np.cbrt(c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]) / [0.9505, 1, 1.089])
    return 116 * y - 16, float(np.hypot(500 * (x - y), 200 * (y - z))), float(np.degrees(np.arctan2(200 * (y - z), 500 * (x - y))))


def turned(old: np.ndarray, new: np.ndarray) -> float:
    """How many degrees the hue moved."""
    return abs((lab(new)[2] - lab(old)[2] + 180) % 360 - 180)


def limits() -> list[tuple[str, float, bool]]:
    """What Mist High may change in the two scenes: (what, the number, whether it passes)."""
    out: list[tuple[str, float, bool]] = []

    def check(what: str, value: float, ok: Callable[[float], bool]) -> None:
        out.append((what, round(float(value), 2), ok(float(value))))

    ycc = camera(night())
    change = add(ycc, mist(shrink(ycc))[0], G.row(0)[-1]) - rgb(ycc)
    yy, xx = np.mgrid[0:H, 0:W]
    away = lambda at: np.hypot(xx - at[0], yy - at[1])  # noqa: E731
    ring = lambda at, lo, hi: (away(at) >= lo) & (away(at) < hi)  # noqa: E731
    near, far = (change[ring(WHITE, lo, lo + 10)].mean(0) for lo in (34, 60))
    check("white lamp, 10 pixels out: the least of R, G and B that is added, 10 or more", near.min(), lambda v: v >= 10)
    check("white lamp: how far R, G and B differ, 6 or less", max(np.ptp(near), np.ptp(far)), lambda v: v <= 6)
    turn = np.arctan2(yy - WHITE[1], xx - WHITE[0])
    parts = [change[ring(WHITE, 34, 38) & (turn >= a) & (turn < a + np.pi / 8)].mean() for a in np.arange(-8, 8) * np.pi / 8]
    check("white lamp: the weakest part of the ring over the strongest, 0.8 or more", min(parts) / max(parts), lambda v: v >= 0.8)
    for name, at, own, others, side in (
        ("blue", BLUE, [2], [0, 1], yy < H), ("magenta", MAGENTA, [0, 2], [1], yy < H),
        ("red", RED, [0], [1, 2], yy < RED[1]), ("green", GREEN, [1], [0, 2], yy > GREEN[1]),
    ):  # fmt: skip
        for lo in (34, 54):
            added = change[ring(at, lo, lo + 10) & side].mean(0)
            check(f"{name} lamp, {lo - 24} pixels out: the other colors over its own, 0.95 or less", added[others].max() / added[own].min(),
                  lambda v: v <= 0.95)  # fmt: skip
    small_lamp = change[ring((1400, 620), 14, 22)].mean(0)
    check("small white lamp, 5 to 13 pixels out: the least of R, G and B that is added, 12 or more", small_lamp.min(), lambda v: v >= 12)
    most = lambda ys, xs: abs(change[slice(*ys), slice(*xs)]).max()  # noqa: E731
    check("night, the middle of the white lamp: change, 0", abs(change[away(WHITE) < 22]).max(), lambda v: v == 0)
    check("night, far from the lights: change, 10 or less", most((1000, H), (0, W)), lambda v: v <= 10)
    ycc = camera(day())
    change = add(ycc, mist(shrink(ycc))[0], G.row(0)[-1]) - rgb(ycc)
    for what, ys, xs, limit in (
        ("the red area", (705, 995), (205, 495), 30), ("beside the red area", (720, 980), (130, 195), 30),
        ("the ground below the horizon", (601, 640), (20, 540), 20), ("10 pixels beside the wall", (650, 800), (1308, 1314), 25), ("the middle of the wall", (780, 880), (1100, 1280), 2),
        ("the sky away from the clouds", (20, 60), (1300, W), 3), ("the middle of the pink area", (720, 830), (630, 730), 15),
    ):  # fmt: skip
        check(f"day, {what}: change, {limit} or less", most(ys, xs), lambda v, limit=limit: v <= limit)
    window = change[670:740, 1015:1065].mean((0, 1))
    check("day, the dark window in the white wall: brighter by, 20 or more", window.min(), lambda v: v >= 20)
    check("day, the dark window: how far R, G and B differ, 6 or less", np.ptp(window), lambda v: v <= 6)
    return out


def photo_limits(folder: Path) -> list[tuple[str, float, bool]]:
    """What Mist High may change in the photos of PATCHES."""
    out: list[tuple[str, float, bool]] = []
    for name, kinds in PATCHES.items():
        old = np.asarray(Image.open(folder / f"{name}-off.jpg").convert("RGB")).astype(np.float32)
        ycc, (h, w, _) = old @ TO_YCC.T + [0, 128, 128], old.shape
        glow = mist(shrink(ycc))[0]
        low, new = (add(ycc, glow, part) for part in G.row(0)[-2:])
        for kind, places in kinds.items():
            for what, (x, y, *lamp) in places.items():
                px, py = int(x * w), int(y * h)
                if kind == "lamp":  # 2 to 3 pixels of the small picture from its middle, where the photo is dark
                    own, least = lamp
                    away = np.hypot(*np.ogrid[-py : h - py, -px : w - px]) * 160 / w
                    added = np.median((new - old)[(away >= 2) & (away < 3) & (old.max(2) < 100)], 0)
                    light, others = added[list(own)].min(), np.delete(added, list(own))
                    out.append((f"{what}: its own color that is added, {least} or more", round(float(light), 1), bool(light >= least)))
                    if others.size:
                        out.append((f"{what}: the other colors, half of it or less", round(float(others.max()), 1), bool(others.max() <= light / 2)))
                    continue
                box = np.s_[py - 25 : py + 25, px - 25 : px + 25]
                a, half, b = (picture[box].mean((0, 1)) for picture in (old, low, new))
                print("    ", what, a.astype(int), "->", half.astype(int), b.astype(int))
                more, bright, some = lab(b)[1] - lab(a)[1], lab(b)[0] - lab(a)[0], lab(half)[0] - lab(a)[0]
                if kind == "surface":
                    out.append((f"{what}: turn of the hue, 4 degrees or less", round(turned(a, b), 1), turned(a, b) <= 4))
                    out.append((f"{what}: stronger color, 3 or less", round(more, 1), more <= 3))
                elif kind == "dark":
                    out.append((f"{what}: brighter at High, 6 or more", round(bright, 1), bright >= 6))
                    out.append((f"{what}: Low over High, 0.35 to 0.7", round(some / bright, 2), 0.35 <= some / bright <= 0.7))
                else:
                    out.append((f"{what}: stronger color, 1.5 or less", round(more, 1), more <= 1.5))
                    out.append((f"{what}: brighter, 2 or less", round(bright, 1), bright <= 2))
        if "lamp" in kinds:  # no bright outline in the sky around what stands before it
            added, sky = resize(new - old, (160, 120), Image.Resampling.BOX)[:60, :120].max(2), shrink(ycc)[:60, :120, 0] > 110
            value = float(np.percentile(added[sky], 98))
            out.append(("sky, 98 % of it: brighter by, 10 or less", round(value, 1), value <= 10))
    return out


def sheet(name: str, light: np.ndarray, crops: tuple[tuple[int, int], ...], folder: Path) -> None:
    """Four versions of a scene, each with four enlarged places."""
    ycc = camera(light)
    small = shrink(ycc)
    glow, page = mist(small)[0], Image.new("RGB", (1700, 1740), (18, 18, 18))
    draw, font = ImageDraw.Draw(page), ImageFont.load_default(26)
    for i, (text, picture) in enumerate((
        ("No edit", rgb(ycc)), ("raw-edit-colors-7, Halation 7", add(ycc, halation(small), 252)), ("Mist Low", add(ycc, glow, G.row(0)[-2])),
        ("Mist High", add(ycc, glow, G.row(0)[-1])),
    )):  # fmt: skip
        x, y, image = 850 * (i % 2) + 5, 875 * (i // 2), Image.fromarray(picture.astype(np.uint8))
        draw.text((x + 4, y + 4), text, (235, 235, 235), font)
        page.paste(image.resize((840, 630)), (x, y + 40))
        for j, (cx, cy) in enumerate(crops):
            page.paste(image.crop((cx, cy, cx + 180, cy + 165)).resize((207, 190)), (x + j * 211, y + 675))
    page.save(folder / f"{name}.png")


if __name__ == "__main__":
    results = limits() + (photo_limits(Path(sys.argv[2])) if len(sys.argv) > 2 else [])
    for what, value, ok in results:
        print("ok  " if ok else "FAIL", what, "|", value)
    if len(sys.argv) > 1:
        sheet("night", night(), ((100, 210), (655, 385), (925, 215), (1200, 210)), Path(sys.argv[1]))
        sheet("day", day(), ((930, 540), (150, 640), (240, 150), (1180, 560)), Path(sys.argv[1]))
    sys.exit(not all(ok for *_, ok in results))
