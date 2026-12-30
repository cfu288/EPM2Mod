"""A made-up JPEG of a RAW: the model's Natural, the camera's lens correction, blending between neighbours, 4:2:2 chroma."""
import io
import numpy as np
from PIL import Image, ImageFilter
import cover, orf, reader
from epm2mod import testraw


def develop(raw_file, blur=.8, tint=0, wide=False):
    """``blur``: the radius of the blending (px). ``tint``: codes added to the left third of the frame, as a fault of the place, or to all of it (``wide``)."""
    q = orf.read_raw(raw_file) - orf.BLACK; q = np.stack([q[0::2, 0::2], q[0::2, 1::2], q[1::2, 1::2]], -1); u, at = np.unique(q.reshape(-1, 3), axis=0, return_inverse=True)
    small = np.clip(np.round(cover.natural(u.clip(0) * orf.WB)), 0, 255).astype(np.uint8)[at.ravel()].reshape(q.shape)
    y, x = np.mgrid[0:testraw.JH, 0:testraw.JW].astype(np.float32); a, b = x.copy(), y.copy()
    for _ in range(12): fx, fy = reader.forward(reader.MAP, a, b); a += x - fx; b += y - fy           # where each JPEG pixel comes from
    img = small[((b + testraw.OY).round().astype(int) // 2).clip(0, len(small) - 1), ((a + testraw.OX).round().astype(int) // 2).clip(0, small.shape[1] - 1)]
    if tint: img = img.copy(); w = testraw.JW // (1 if wide else 3); img[:, :w] = np.clip(img[:, :w].astype(int) + tint, 0, 255)
    out = io.BytesIO(); Image.fromarray(img).filter(ImageFilter.GaussianBlur(blur)).save(out, "JPEG", quality=96, subsampling="4:2:2"); return out.getvalue()
