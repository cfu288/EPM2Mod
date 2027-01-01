"""Run the date stamp of stamp.s in a development in the emulator, and save the corner that it draws.

    uv run python experiments/2026-12-31-raw-edit-aspect-date/scripts/stamp.py IMAGE.BIN WORK [ASPECT]

IMAGE.BIN: raw-edit-colors-4. WORK: a scratch folder outside the repository. The code goes into the unused RAM at 0x7E4CA000 of
the emulated camera. The image hardware does not run, so the photo under the date is empty.
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lab as A  # noqa: E402
import common as C  # noqa: E402
from test_raw_colors import store  # noqa: E402

L = A.L
AT, PASS1_WORD = 0x7E4CA000, 0x7E857E64
SYMS = {"HEIGHT_OF": 0x7E719234, "WIDTH_OF": 0x7E719220, "PASS1": 0x7E721701}
W, H = 4608, 3456
TALL, WIDE, THICK, MARGIN = 112, 64, 14, 160
AT_X = (0, 80, 224, 304, 448, 528)  # yy mm dd
LENGTH = AT_X[-1] + WIDE
ORANGE = (150, 48, 200)  # Y, Cb, Cr
#: x, y, width, height of the bars a to g, in pixels
BARS = (
    (8, 0, 48, THICK), (WIDE - THICK, 6, THICK, 46), (WIDE - THICK, 60, THICK, 46), (8, TALL - THICK, 48, THICK),
    (0, 60, THICK, 46), (0, 6, THICK, 46), (8, 49, 48, THICK),
)  # fmt: skip
SEGMENTS = (0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F)


def assemble(work: Path) -> tuple[dict[int, bytes], dict[str, int]]:
    """The prototype's bytes by address, and its symbols."""
    y, cb, cr = ORANGE
    even = [(x & ~1, top, w & ~1, h) for x, top, w, h in BARS]
    data = "\n".join((
        f"COLOR = {y | cb << 8 | y << 16 | cr << 24:#x}",
        "BARS: " + "\n".join(".long %d\n.short %d,%d" % (2 * (W * t + x), w // 2, h) for x, t, w, h in even),
        "DIGITS: .byte " + ",".join(f"{i},{x // 4}" for i, x in zip((2, 3, 5, 6, 8, 9), AT_X)),
        "SEGMENTS: .byte " + ",".join(map(str, SEGMENTS)),
    ))  # fmt: skip
    fields = {"data": data, "line": 2 * W, "top": H // 2 - MARGIN - TALL, "left": W - 2 * (MARGIN + LENGTH)}
    syms, section = C.link_asm(str(work), "stamp", (HERE / "stamp.s").read_text() % fields, [(".text", AT)], AT, SYMS.items())
    return {AT: section(".text")}, syms


def main(image: Path, work: Path, aspect: str = "1") -> None:
    photos = work / "card" / "DCIM" / "100OLYMP"
    photos.mkdir(parents=True, exist_ok=True)
    shutil.copy(L.RAW, photos)
    subprocess.run([str(A.ROOT / "emulator" / "mkstate"), str(image), str(work / "p.json"), "p"], check=True, capture_output=True)
    code, syms = assemble(work)
    print("code and tables of the stamp:", syms["END"] - syms["STAMP"], "B")
    run = L.Run(image, work, code)
    lab = run.lab
    lab.ask("put", values={A.CUSTOM1_ASPECT: int(aspect), 293: 0})  # 293: else the first use after a reset clears the values
    store(lab, 1, [0] * 25 + [3, 0])  # Halation +3, so that the place of Soft Focus runs
    lab.ask("poke", at=PASS1_WORD, bytes=list(struct.pack("<I", syms["SPY"])))
    lab.ask("poke", at=syms["TAKE"], bytes=list(struct.pack("<I", 0xBDC0C800)))  # the take of lab.py's run
    for at, name in ((SYMS["PASS1"], "pass 1"), (0x7E7293DE, "new picture"), (0x7E714E4E, "jpeg"), (syms["STAMP"], "stamp")):
        lab.ask("watch", at=at, name=name)
    fill = bytes(range(1, 252)) * 90  # 0x7E4CA800 to 0x7E4CFFFF: does anything write there?
    fill = fill[: 0x7E4D0000 - AT - 0x800]
    lab.ask("poke", at=AT + 0x800, bytes=list(fill))
    while run.cursor > 1:
        lab.key("UP")
        run.cursor -= 1
    for step, ms in (("preview", 8000), ("save", 15000)):
        lab.ask("events")
        lab.key("OK", ms)
        print(step, [(e[0], *(f"{x:X}" for x in e[1:])) for e in lab.ask("events")])
        note = struct.unpack("<6I", run.peek(syms["NOTE"], 24))
        print("  request %X state %X picture %X, %X size %X format %X" % note)
    print("the unused RAM is unchanged:", run.peek(AT + 0x800, len(fill)) == fill)
    picture = note[2]
    x0, y0 = W // 2, H // 2
    top = run.peek(A.HEIGHT + 40 * (int(aspect) - 1), 2)
    y0 += struct.unpack("<H", top)[0] // 2 - MARGIN - TALL - 20
    x0 = W - MARGIN - LENGTH - 20
    size = LENGTH + 40
    rows = [np.frombuffer(run.peek(picture + 2 * (W * y + x0), 2 * size), np.uint8) for y in range(y0, y0 + TALL + 40)]
    yc = np.stack(rows).reshape(len(rows), size // 2, 4).astype(float)
    luma = yc[:, :, (0, 2)].reshape(len(rows), size)
    cb, cr = (np.repeat(yc[:, :, k], 2, axis=1) - 128 for k in (1, 3))
    rgb = np.stack([luma + 1.402 * cr, luma - 0.344 * cb - 0.714 * cr, luma + 1.772 * cb], -1) * (luma > 0)[..., None]
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).save(work / f"stamp-{aspect}.png")
    print("pixels drawn:", int((luma > 0).sum()), "of", luma.size)
    lab.process.kill()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), *sys.argv[3:])
