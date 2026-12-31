"""Compare the date that the camera's code draws with film.py, on the owner's two target rows and on black, white and gray.

    uv run python experiments/2026-12-31-raw-edit-aspect-date/scripts/date_check.py IMAGE.BIN WORK

IMAGE has the build raw-edit-colors-6. The emulator runs DATE_INIT and DATE_LINE of its date (gen/raw-edit-colors/date.s) on each
background. Every byte must equal the model in this file, and the picture must be within the limits below of film.py. WORK/date.png shows both, film.py above and the camera's code below: look at it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (HERE, ROOT / "gen" / "raw-edit-colors", ROOT / "cli" / "tests"):
    sys.path.insert(0, str(p))
import film  # noqa: E402
import look  # noqa: E402

STOP, BLOCK, TEXT, PICTURE = 0x7E880000, 0x7E881000, 0x7E8D0000, 0x7F119000  # places in the emulator that nothing uses
W, H, EDGE = 900, 224, 64  # the area, and how far it goes beyond the digits
#: film.py's own picture changes when it is stored as the camera stores it (8 bits, one color for two pixels). 99 % and 99.9 % of the pixels
#: of the camera's picture may be this many codes further off than that, in red, green and blue
MORE = 2
ORDER = (2, 3, 4, 5, 6, 4, 8, 9)
Array = np.ndarray


def flat(*color: int) -> Array:
    out = np.zeros((H, W, 3), np.uint8)
    out[:] = color
    return out


def cases() -> list[tuple[str, str, Array]]:
    """Name, date, background."""
    three = flat(200, 203, 206)
    three[:, 158:] = 118, 122, 120
    three[:, 548:] = 52, 60, 50
    return [
        ("the reference's date and background", "1984:03:09", flat(140, 151, 171)), ("light gray, mid gray, dark green", "2026:11:09", three),
        ("black", "2026:11:09", flat(5, 5, 5)), ("white", "2026:11:09", flat(255, 255, 255)), ("red, all bars", "2028:08:28", flat(190, 60, 50)),
        ("zeros", "2000:10:30", flat(120, 120, 120)),
    ]  # fmt: skip


def shown(date: str) -> str:
    """The eight places: no 0 in front of a month or a day."""
    return "".join(" " if date[k] == ":" or (k in (5, 8) and date[k] == "0") else date[k] for k in ORDER)


def packed(rgb: Array) -> Array:
    """Y Cb Y Cr, as the camera keeps the picture."""
    p = np.asarray(Image.fromarray(rgb).convert("YCbCr"))
    out = np.zeros((H, 2 * W), np.uint8)
    out[:, 0::2], out[:, 1::4], out[:, 3::4] = p[:, :, 0], p[:, ::2, 1], p[:, ::2, 2]
    return out


def colors(pack: Array) -> Array:
    p = np.stack([pack[:, 0::2], np.repeat(pack[:, 1::4], 2, 1), np.repeat(pack[:, 3::4], 2, 1)], 2)
    return np.asarray(Image.fromarray(p, "YCbCr").convert("RGB")).astype(int)


def model(pack: Array, text: str) -> Array:
    """What date.s does, with the same integers."""
    v = np.arange(256)
    a, b, c = look.CUBIC
    lin = np.maximum(((((v * a >> 8) + b) * v >> 8) + c) * v >> 8, v * 318 >> 7)
    root, i = look.roots(), np.arange(256)
    r = (i & 7)[:, None]
    light = (root[i >> 3] * (8 - r) + root[(i >> 3) + 1] * r) >> 3
    light = np.vstack([light * light >> 3, [[0, 0, 0]]])
    code = np.minimum(np.searchsorted(lin, np.arange(8192), "right") - 1, 255)
    q = np.full((H, W), 65535)
    for n, digit in enumerate(text):
        for k, (x, y, w, h) in enumerate(look.BARS):
            if digit == " " or not look.SEGMENTS[int(digit)] >> k & 1:
                continue
            row = np.arange(H) * 4 - 4 * EDGE
            near = np.clip(row, 4 * y, 4 * (y + h))
            left = 407 * n + 4 * x + ((384 - near) * 18 >> 8)
            t = np.arange(W)[None] * 4 - 4 * EDGE - left[:, None]
            t = t - np.clip(t, 0, 4 * w)
            d = t * t + ((row - near) ** 2)[:, None]
            q = np.where((np.abs(t) < 256) & (np.abs(row - near) < 256)[:, None], np.minimum(q, d), q)
    out = pack.astype(int)
    last = np.full(H, 255)
    for x in range(0, W, 2):
        on = q[:, x : x + 2].min(1) < 255 * 255
        y0, cb, y1, cr = (out[:, 2 * x + k].copy() for k in range(4))
        add = 359 * (cr - 128) >> 8, (-183 * (cr - 128) - 88 * (cb - 128)) >> 8, 454 * (cb - 128) >> 8
        last[~on] = 255
        for k, y in enumerate((y0, y1)):
            last = np.where(on, (q[:, x + k] // last + last + 1) >> 1, last)
            red, green, blue = (code[np.minimum(lin[np.clip(y + add[n], 0, 255)] + light[last, n], 8191)] for n in range(3))
            new = np.maximum(77 * red + 150 * green + 29 * blue + 128 >> 8, y)
            out[on, 2 * x + 2 * k] = new[on]
            if not k:
                out[on, 2 * x + 1] = (((blue - new) * 144 + 128 >> 8) + 128)[on]
                out[on, 2 * x + 3] = (((red - new) * 182 + 128 >> 8) + 128)[on]
    return out.astype(np.uint8)


def against_film(pack: Array, background: Array, text: str) -> tuple[Array, list[float], bool]:
    """The picture of film.py, and how far ours is from it: the mean, 99 %, 99.9 % and the most."""
    width = film.bars(text, look.HIGH)[1]
    target = np.asarray(film.stamp(Image.fromarray(background), text, look.HIGH, EDGE + width, EDGE + look.HIGH))
    ours, stored = (np.abs(colors(p) - target.astype(int)) for p in (pack, packed(target)))
    near = all(np.percentile(ours, k) <= np.percentile(stored, k) + MORE for k in (99, 99.9))
    return target, [round(float(f(ours)), 2) for f in (np.mean, lambda x: np.percentile(x, 99), lambda x: np.percentile(x, 99.9), np.max)], near


def main(image: Path, work: Path) -> int:
    from featurelab import Lab

    work.mkdir(parents=True, exist_ok=True)
    names = json.loads((ROOT / "data" / "specs" / "raw-edit-colors.json").read_text())["_symbols"]
    syms = {k: int(v, 16) for k, v in names.items()}
    lab, bad, sheet = Lab(image), 0, []
    lab.ask("poke", at=STOP, bytes=[0xCB])  # nop

    def run(at: int, regs: dict[int, int]) -> int:
        """Call a routine; how many instructions it took."""
        lab.ask("piece", at=at, to=STOP, regs=regs, stack={0: STOP}, most=30_000_000)
        return int(lab.ask("insns"))

    for name, date, background in cases():
        pack, text = packed(background), shown(date)
        lab.ask("poke", at=TEXT, bytes=list(date.encode() + bytes(2) + bytes(ORDER)))
        for y in range(H):
            lab.ask("poke", at=PICTURE + 2 * W * y, bytes=pack[y].tolist())
        first = run(syms["DATE_INIT"], {4: BLOCK, 5: TEXT, 6: TEXT + 12})
        lines = sum(run(syms["DATE_LINE"], {0: y, 4: BLOCK, 5: PICTURE + 2 * W * y}) for y in range(H))
        got = np.stack([np.frombuffer(lab.peek(PICTURE + 2 * W * y, 2 * W), np.uint8) for y in range(H)])
        same = int((got != model(pack, text)).sum())
        target, off, near = against_film(got, background, text)
        darker = int((got[:, ::2] < pack[:, ::2]).sum())
        ok = not same and near and not darker
        bad += not ok
        print("ok  " if ok else "FAIL", f"{name}: {same} bytes differ from the model, {darker} pixels darker | codes from film.py: mean, 99 %, 99.9 %, most", off,
              "| instructions", first, "+", lines, "| pairs written", int((got != pack).reshape(H, -1, 4).any(2).sum()))  # fmt: skip
        sheet += [target, colors(got).astype(np.uint8), np.full((6, W, 3), 255, np.uint8)]
    Image.fromarray(np.concatenate(sheet)).save(work / "date.png")
    lab.process.kill()
    return bad


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()))
