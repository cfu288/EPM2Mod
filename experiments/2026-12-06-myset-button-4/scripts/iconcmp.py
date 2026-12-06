"""iconcmp.py BEFORE.png AFTER.png...: are the shooting icons of BEFORE still there in each AFTER screenshot?

    uv run --no-project --with pillow python experiments/2026-12-06-myset-button-4/scripts/iconcmp.py A.png B.png

It compares the two icon columns of the emulator's live-view screenshot (720 x 480): the left one (flash, metering,
AF mode, ISO) and the right one (stabilizer, Picture Mode, white balance, drive, aspect, quality, movie quality).
Exit status 0 when both columns are equal in every AFTER, 1 when a pixel differs. Research code.
"""
import sys

from PIL import Image, ImageChops

COLUMNS = {"left": (0, 80, 110, 280), "right": (640, 80, 720, 420)}


def main():
    before = Image.open(sys.argv[1]).convert("RGB")
    assert before.size == (720, 480), before.size
    bad = 0
    for path in sys.argv[2:]:
        after = Image.open(path).convert("RGB")
        for name, box in COLUMNS.items():
            a, b = before.crop(box), after.crop(box)
            lit = sum(1 for i in range(0, len(a.tobytes()), 3) if max(a.tobytes()[i:i + 3]) > 128)
            d = ImageChops.difference(a, b).tobytes()
            diff = sum(1 for i in range(0, len(d), 3) if max(d[i:i + 3]) > 32)
            print("%s, %s column: %d bright pixels before, %d pixels differ" % (path, name, lit, diff))
            bad += diff > 0
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
