"""Make the synthetic RAW of the raw-edit-probe camera run: gradients, gray steps, flat areas and lamps in the dark.

    uv run --with numba python experiments/2026-12-30-raw-edit-hsl/scripts/make_raw.py OUT.ORF

It uses the header of the repository's test RAW, so no private photo is involved. AREAS gives the place of each area in RAW
pixels (x0, y0, x1, y1); a JPEG pixel is 16 to the left and 8 up, before the lens correction of the camera, which moves the
corners by tens of pixels. Colors are given in sRGB of the picture that a plain development would show, roughly.
"""

from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

W, H = 4640, 3472
#: name -> (x0, y0, x1, y1)
AREAS = {
    "wheel 100": (100, 80, 4540, 330),
    "wheel 40": (100, 330, 4540, 580),
    "sky": (100, 600, 2300, 850),
    "sunset": (2340, 600, 4540, 850),
    "skin": (100, 870, 2300, 1120),
    "leaves": (2340, 870, 4540, 1120),
    "gray steps": (100, 1140, 4540, 1400),
    "flat dark": (100, 1500, 1000, 2300),
    "flat middle": (1040, 1500, 1940, 2300),
    "flat light": (100, 2400, 1000, 3300),
    "white": (1040, 2400, 1940, 3300),
    "center": (2220, 1636, 2420, 1836),
    "night": (2500, 1500, 4540, 3400),
}
#: The bright areas in "night": the middle and half the size. All of them are white, and one lamp is orange.
LAMPS = ((2700, 1650, 6), (2900, 1650, 12), (3150, 1650, 25), (3500, 1700, 50), (3100, 2250, 130), (3950, 2650, 300))
ORANGE = (4250, 1700, 25)
GRAYS = 16
WB = np.array([528 / 256, 1.0, 460 / 256])
M = np.array([418, -140, -22, -56, 360, -48, 14, -132, 374]).reshape(3, 3) / 256.0  # the camera's color matrix


def rgb() -> np.ndarray:
    """The picture as 8-bit sRGB numbers, H x W x 3."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import hsl

    out = np.full((H, W, 3), 60.0)
    for name, (x0, y0, x1, y1) in AREAS.items():
        t = np.linspace(0, 1, x1 - x0)
        if name.startswith("wheel"):
            a, c = 2 * np.pi * t, int(name.split()[1])
            cb, cr = c * np.cos(a), c * np.sin(a)
            row = np.stack([128 + 1.402 * cr, 128 - 0.344136 * cb - 0.714136 * cr, 128 + 1.772 * cb], 1)
        elif name in hsl.PATHS:
            stops = np.array(hsl.PATHS[name], float)
            row = np.stack([np.interp(t * (len(stops) - 1), range(len(stops)), stops[:, k]) for k in range(3)], 1)
        elif name == "gray steps":
            row = np.repeat((np.minimum(t * GRAYS, GRAYS - 1).astype(int) * 255 / (GRAYS - 1))[:, None], 3, 1)
        else:
            flat = {"flat dark": 60, "flat middle": 128, "flat light": 190, "white": 400, "night": 14}
            row = np.array([[210, 40, 40]] if name == "center" else [[flat[name]] * 3], float)
        out[y0:y1, x0:x1] = row
    yy, xx = np.ogrid[:H, :W]
    for x, y, r in LAMPS:
        lamp = np.maximum(abs(xx - x), abs(yy - y)) < r if r > 100 else (xx - x) ** 2 + (yy - y) ** 2 < r * r
        out[lamp] = 400
    x, y, r = ORANGE
    out[(xx - x) ** 2 + (yy - y) ** 2 < r * r] = (400, 220, 60)
    return out


def main(target: Path) -> None:
    """Write the RAW."""
    root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root / "experiments" / "2026-11-09-film-portra"))
    import orfcodec

    s = np.clip(rgb(), 0, None) / 255
    linear = np.where(s < 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4) * 1465  # 18 % gray = 264, as make_mock.py
    raw = np.clip(np.rint(linear @ np.linalg.inv(M).T / WB), 0, 3790).astype(np.int32)
    img = 255 + raw[:, :, 1]
    img[0::2, 0::2] = 255 + raw[0::2, 0::2, 0]
    img[1::2, 1::2] = 255 + raw[1::2, 1::2, 2]
    strip = orfcodec.encode(img)
    assert (orfcodec.decode(strip, H, W) == img).all()
    model = root / "emulator" / "testraw" / "PB130001.ORF"
    said = subprocess.run(["exiftool", "-s3", "-n", "-StripOffsets", "-StripByteCounts", str(model)], capture_output=True, text=True, check=True)
    off, size = map(int, said.stdout.split())
    data = model.read_bytes()
    assert off + size == len(data)
    strip[:7] = np.frombuffer(data[off : off + 7], np.uint8)
    head = bytearray(data[:off])
    (ifd,) = struct.unpack_from("<I", head, 4)
    at = head.index(struct.pack("<HHII", 0x0117, 4, 1, size), ifd)  # StripByteCounts
    struct.pack_into("<I", head, at + 8, len(strip))
    target.write_bytes(bytes(head) + strip.tobytes())
    print("wrote %s, %d bytes" % (target, target.stat().st_size))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
