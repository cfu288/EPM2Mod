"""The edit Mist in Python: a glow around the lights of a picture, in the color of each light. GLOW in gen/raw-edit-colors/develop.s does
the same steps with whole numbers (mist_check.py compares the two).

    uv run python experiments/2026-12-31-raw-edit-aspect-date/scripts/mist.py [SHEETS]

Without SHEETS it checks the limits below on a night scene and a day scene made from numbers. The exit status is 0 if all pass. With SHEETS,
a folder, it also writes night.png and day.png: no edit, the red halation of raw-edit-colors-7 at 7, Mist Low and High. The numbers of Mist are in
gen/raw-edit-colors/glow.py. The enlargement of
the small picture is a bilinear one here. The image hardware of the camera can differ.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "gen" / "raw-edit-colors"))
import glow as G  # noqa: E402

W, H, SMALL = 1600, 1200, 10
TO_YCC = np.array([[0.299, 0.587, 0.114], [-0.168736, -0.331264, 0.5], [0.5, -0.418688, -0.081312]])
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
                last = np.zeros_like(a[0])
                for i in order:
                    last = last + (((a[i] << 8) - last) * part >> 5)
                    a[i] = last + 128 >> 8
            a = np.moveaxis(a, 0, axis)
    return a


def layer(strength: np.ndarray, color: np.ndarray) -> np.ndarray:
    """Light in a color whose strongest channel counts as 1, to the power 4."""
    top = color.max(2)
    q = (color << 8) // np.maximum(top, 1)[..., None]
    for _ in range(2):
        q = q * q >> 8
    return strength[..., None] * q


def mist(small: np.ndarray, focal: int = 0) -> tuple[np.ndarray, int, int]:
    """The small picture (Y, Cb, Cr) as a glow, and the log's numbers: the brightest pixel and the pixels over the start."""
    near, wide, strong, half, weak, *_ = G.row(focal)
    rgb_, y = split(small), small[..., 0].astype(int)
    top_channel = rgb_.max(2)
    top = int(top_channel.max())
    m = np.clip((top_channel - G.START) * G.GAIN >> 6, 0, 255)
    count = int((m > 0).sum())
    # the color comes from the colored pixels: a clipped lamp has its color only at its edge
    weight = m * ((top_channel - rgb_.min(2)) * G.PURE // np.maximum(top_channel, 1) + G.PALE) >> 8
    color = rgb_ * weight[..., None]
    light, haze = smooth(m << 8, near), smooth(m << 8, wide)
    out = layer((light * strong << 4) // (light + (half << 8)), smooth(color, near)) + layer(haze * weak >> 12, smooth(color, wide))
    room = 255 - np.maximum(y, m)  # a place that is bright itself gets less
    out = np.minimum((out >> 8) * room[..., None] >> 8, 254 * 16)
    back = np.array(G.FROM_RGB).reshape(3, 3)
    return (out @ back.T + [1024, 128 * 2048 + 1024, 128 * 2048 + 1024]) >> 11, top, count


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
    return f


def camera(light: np.ndarray) -> np.ndarray:
    """Linear light as Y, Cb, Cr: the sensor clips, then a tone curve."""
    x = (1 - np.exp(-2.2 * np.clip(light, 0, 1))) / (1 - np.exp(-2.2))
    return np.rint(255 * x**0.5) @ TO_YCC.T + [0, 128, 128]


def shrink(ycc: np.ndarray) -> np.ndarray:
    """The small picture, 160 x 120."""
    return np.clip(np.rint(ycc.reshape(H // SMALL, SMALL, W // SMALL, SMALL, 3).mean((1, 3))), 0, 255).astype(int)


def rgb(ycc: np.ndarray) -> np.ndarray:
    """Y, Cb, Cr as R, G, B."""
    return np.clip(np.rint((ycc - [0, 128, 128]) @ np.linalg.inv(TO_YCC).T), 0, 255).astype(int)


def add(ycc: np.ndarray, layer: np.ndarray, weight: int) -> np.ndarray:
    """The picture with the enlarged glow and its weight of 256."""
    big = [np.asarray(Image.fromarray(layer[..., k].astype(np.float32)).resize((W, H), Image.Resampling.BILINEAR)) for k in range(3)]
    return rgb(ycc + weight / 256 * (np.stack(big, 2) - [0, 128, 128]))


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
    most = lambda ys, xs: abs(change[slice(*ys), slice(*xs)]).max()  # noqa: E731
    check("night, the middle of the white lamp: change, 0", abs(change[away(WHITE) < 22]).max(), lambda v: v == 0)
    check("night, far from the lights: change, 2 or less", most((1000, H), (0, W)), lambda v: v <= 2)
    ycc = camera(day())
    change = add(ycc, mist(shrink(ycc))[0], G.row(0)[-1]) - rgb(ycc)
    for what, ys, xs, limit in (
        ("the red area", (705, 995), (205, 495), 30), ("beside the red area", (720, 980), (130, 195), 50),
        ("the ground below the horizon", (601, 640), (20, 700), 50), ("the dark window in the white wall", (670, 740), (1015, 1065), 110),
        ("10 pixels beside the wall", (650, 800), (1308, 1314), 65), ("the middle of the wall", (780, 880), (1100, 1280), 2),
        ("the sky away from the clouds", (20, 60), (1300, W), 35),
    ):  # fmt: skip
        check(f"day, {what}: change, {limit} or less", most(ys, xs), lambda v, limit=limit: v <= limit)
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
    results = limits()
    for what, value, ok in results:
        print("ok  " if ok else "FAIL", what, "|", value)
    if len(sys.argv) > 1:
        sheet("night", night(), ((100, 210), (655, 385), (925, 215), (1200, 210)), Path(sys.argv[1]))
        sheet("day", day(), ((930, 540), (150, 640), (240, 150), (1180, 560)), Path(sys.argv[1]))
    sys.exit(not all(ok for *_, ok in results))
