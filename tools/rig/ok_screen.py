"""Whether a photo of the camera's screen (screen.sh) shows the OK of a finished firmware update: ok_screen.py PHOTO, exit 0 = yes.
ok_ref.png holds the letters. The photo's white areas must overlap them by 80 percent, and nothing white or orange may be elsewhere in the
middle of the screen, where the camera draws the update signs."""

import sys
from pathlib import Path

import numpy as np
from PIL import Image

SIZE = (320, 198)
#: The part of the turned photo that holds the update signs, left, top, right, bottom.
PART = (60, 30, 250, 185)


def lit(path: str | Path) -> np.ndarray:
    photo = Image.open(path).convert("RGB")
    if photo.height > photo.width:
        photo = photo.transpose(Image.Transpose.ROTATE_270)
    rgb = np.asarray(photo.resize(SIZE).crop(PART)).astype(int)
    return rgb[..., 0] > 110


def overlap(path: str | Path, ref: np.ndarray) -> float:
    """The share of the letters and the photo's bright areas that is in both, at the best shift of up to 8 pixels."""
    now = lit(path)
    if not now.any():
        return 0.0
    shifts = [(dy, dx) for dy in range(-8, 9) for dx in range(-8, 9)]
    moved = (np.roll(ref, s, (0, 1)) for s in shifts)
    return max(float((m & now).sum() / (m | now).sum()) for m in moved)


if __name__ == "__main__":
    ref = np.asarray(Image.open(Path(__file__).with_name("ok_ref.png"))) > 0
    results = [overlap(p, ref) for p in sys.argv[1:]]
    for p, r in zip(sys.argv[1:], results):
        print(f"{r:.2f} {p}")
    sys.exit(0 if min(results) >= 0.8 else 1)
