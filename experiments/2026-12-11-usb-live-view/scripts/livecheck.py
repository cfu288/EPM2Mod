"""livecheck.py OUT [SECONDS] [SIZE] [SOURCE]: run USB live view for SECONDS (default 300) and report the POC criteria.

    uv run python experiments/2026-12-11-usb-live-view/scripts/livecheck.py /path/to/out 300
    uv run python experiments/2026-12-11-usb-live-view/scripts/livecheck.py /path/to/out 0      # report only
    uv run python experiments/2026-12-11-usb-live-view/scripts/livecheck.py --self-test

The probe form for the cable helper (plain arguments, as liveframes.py). It runs `epm2mod camera live`'s loop
(camlive.run, with gather when the camera has it), writes each JPEG into OUT and the timing into OUT/timing.json, then
reports PASS or FAIL with numbers for the criteria below. SOURCE is h264 (default: the movie encoder's stream, which
records a movie to the card while it runs; the frames have the movie's 16:9 shape) or pages (the video pages, 4:3):

P1  the frames are SIZE wide and 4:3 (pages) or 16:9 (h264) high, and a dark round object on a light background, in the
    middle of the picture, is round within 2 % (bounding box width / height)
P2  at least 24 fps (decoded frames for h264) over the whole run, which is at least 300 s; the worst 10 s window and
    the bytes per frame (read per frame for pages, per access unit for h264) too
P2a encoding never blocks the reads: the encoder is faster per frame than the reads and drops under 1 % of them
P3  with motion, at least 90 % of consecutive frames differ (mean absolute difference over 1 of 255)
P4  no tearing: no frame that matches the frame before on some rows and the frame after on the others (one part
    of the picture new, the rest old). Point the camera at a moving high-contrast pattern that fills the whole picture

SECONDS 0 reports on the frames and timing already in OUT. Exit status 0 when every criterion passes.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

MIN_FPS, MIN_SECONDS, ROUND, DIFFER, NOISE = 24.0, 300.0, 0.02, 0.90, 1.0
#: A row matches a neighbouring frame when its mean difference is at most SAME (JPEG noise); a tear needs TEAR_ROWS
#: matching rows on each side.
SAME, TEAR_ROWS, SEAM = 2.5, 20, 8


def gray(path: Path) -> np.ndarray:
    """The frame's luma as float32."""
    with Image.open(path) as image:
        return np.asarray(image.convert("L"), dtype=np.float32)


def _erode(mask: np.ndarray, r: int) -> np.ndarray:
    """``mask`` eroded by a (2r + 1) square."""
    out = mask.copy()
    for d in range(-r, r + 1):
        out &= np.roll(mask, d, 0)
    rows = out.copy()
    for d in range(-r, r + 1):
        out &= np.roll(rows, d, 1)
    return out


ANGLES = np.linspace(0, 2 * np.pi, 120, endpoint=False)


def _rays(mask: np.ndarray, cx: float, cy: float) -> np.ndarray:
    """How far the mask goes from (cx, cy) along each of ``ANGLES``; a ray that reaches the picture's edge is inf."""
    h, w = mask.shape
    out = []
    for a in ANGLES:
        c, s = np.cos(a), np.sin(a)
        r = 0
        while True:
            x, y = int(round(cx + (r + 1) * c)), int(round(cy + (r + 1) * s))
            if not (0 <= x < w and 0 <= y < h):
                r = np.inf
                break
            if not mask[y, x]:
                break
            r += 1
        out.append(r)
    return np.array(out, float)


def _ellipse(mask: np.ndarray, cx: float, cy: float) -> tuple[float, float, float, float, float] | None:
    """Fit an axis-aligned ellipse to the mask's edge seen from (cx, cy), leaving out rays that leak into other dark
    things (over 15 % from the median). Returns (share of rays kept, x semi-axis, y semi-axis, centre x, centre y)."""
    r = _rays(mask, cx, cy)
    med = float(np.median(r))
    if not np.isfinite(med) or med < 15:
        return None
    keep = (r > 0.85 * med) & (r < 1.15 * med)
    x, y = r[keep] * np.cos(ANGLES[keep]), r[keep] * np.sin(ANGLES[keep])  # from the centre, which is inside
    (a2, b2, c, d), *_ = np.linalg.lstsq(np.stack([x * x, y * y, x, y], 1), np.ones_like(x), rcond=None)
    if a2 <= 0 or b2 <= 0:
        return None
    k = 1 + c * c / (4 * a2) + d * d / (4 * b2)
    return float(keep.mean()), float(np.sqrt(k / a2)), float(np.sqrt(k / b2)), cx - c / (2 * a2), cy - d / (2 * b2)


def roundness(frame: np.ndarray) -> float | None:
    """Width / height of the largest dark disc in the picture, or None when there is none.

    For each darkness threshold, the deepest point of the dark area is the centre guess; an ellipse is fitted to the
    area's edge as seen from there, leaving out the directions where the dark area joins something else (a hand, a
    dark backing). The threshold whose edge is most round-like wins; it counts when at least 75 % of the directions
    agree.
    """
    best: tuple[float, float] | None = None
    for t in range(35, 100, 10):
        mask = frame < t
        mask = _erode(~_erode(~mask, 2), 2)  # close thin gaps (reflections)
        core, last = mask, None
        while core.any():
            last, core = core, _erode(core, 2)
        if last is None:
            continue
        ys, xs = np.nonzero(last)
        fit = _ellipse(mask, float(np.median(xs)), float(np.median(ys)))
        if fit is not None:
            fit = _ellipse(mask, fit[3], fit[4]) or fit
        if fit is not None and fit[0] >= 0.75 and (best is None or fit[0] > best[0]):
            best = (fit[0], fit[1] / fit[2])
    return None if best is None else best[1]


def torn(before: np.ndarray, frame: np.ndarray, after: np.ndarray) -> int | None:
    """The row where ``frame`` switches from being ``before`` to being ``after`` (or back): a tear, or None.

    A row "is" a neighbour when it differs from it by no more than JPEG noise (``SAME``) while it differs from the
    other neighbour clearly (over ``3 * SAME``). Moving things and motion blur match neither neighbour, and a static
    edge matches both, so neither counts. A tear needs at least ``TEAR_ROWS`` such rows on each side, with at least
    90 % of each side's rows agreeing, and the switch must happen between two rows: ``SEAM`` rows on each side of
    it match their part (an object moving up or down leaves a band that matches neither frame).
    """
    da = np.abs(frame - before).mean(axis=1)
    dc = np.abs(frame - after).mean(axis=1)
    label = np.where((da <= SAME) & (dc > 3 * SAME), -1, np.where((dc <= SAME) & (da > 3 * SAME), 1, 0))
    old, new = np.cumsum(label == -1), np.cumsum(label == 1)
    n = len(label)
    best, at = 0, None
    for k in range(max(TEAR_ROWS, SEAM + 1), n - max(TEAR_ROWS, SEAM + 1)):
        for top, bottom in ((new, old), (old, new)):
            above, below = top[k - 1], bottom[n - 1] - bottom[k - 1]
            mixed_above, mixed_below = bottom[k - 1], top[n - 1] - top[k - 1]
            agree = above + below - mixed_above - mixed_below
            # at a tear the picture switches between two rows; a moving band (a cable passing) leaves rows that
            # match neither frame between the two parts instead
            seam = top[k - 1] - top[k - 1 - SEAM] >= SEAM - 2 and bottom[k - 1 + SEAM] - bottom[k - 1] >= SEAM - 2
            if above >= TEAR_ROWS and below >= TEAR_ROWS and mixed_above <= 0.1 * above \
                    and mixed_below <= 0.1 * below and seam and agree > best:
                best, at = agree, k
    return at


def report(out: Path, size: int) -> bool:  # noqa: C901 - one criterion after the other
    """Print P1-P4 for the frames and timing in ``out``; return True if all pass."""
    timing = json.loads((out / "timing.json").read_text())
    stamps, prof = timing["stamps"], timing["profile"]
    names = sorted(out.glob("frame-*.jpg"))
    ok = True

    def say(name: str, passed: bool | None, text: str) -> None:
        """One criterion: PASS, FAIL, or SKIP (None: the scene cannot show it)."""
        nonlocal ok
        ok &= passed is not False
        print(f"{name:4s}{'SKIP' if passed is None else 'PASS' if passed else 'FAIL'}  {text}")

    with Image.open(names[0]) as first:
        dims = first.size
    # the disc may be in only some frames: look at up to 40, spread over the run
    sample = names[:: max(1, len(names) // 40)]
    ratios = [r for r in (roundness(gray(name)) for name in sample) if r is not None]
    ratio = float(np.median(ratios)) if ratios else None
    want = (size, size * 3 // 4) if timing.get("source", "pages") == "pages" else (size, round(size * 9 / 32) * 2)
    shape = f"frames {dims[0]} x {dims[1]} (want {want[0]} x {want[1]})"
    if dims != want:
        say("P1", False, shape)
    elif ratio is None:
        say("P1", None, f"{shape}; no round object found: show a dark disc on a light background")
    else:
        say("P1", abs(ratio - 1) <= ROUND, f"{shape}; round object width/height {ratio:.3f}, the median of "
            f"{len(ratios)} of {len(sample)} frames looked at (within {ROUND:.0%} of 1)")
    seconds = stamps[-1] - stamps[0] if len(stamps) > 1 else 0.0
    fps = (len(stamps) - 1) / seconds if seconds else 0.0
    worst = min((np.searchsorted(stamps, t + 10) - i) / 10 for i, t in enumerate(stamps) if t + 10 <= stamps[-1]) \
        if seconds >= 10 else fps
    say("P2", fps >= MIN_FPS and worst >= MIN_FPS and seconds >= MIN_SECONDS,
        f"{fps:.1f} fps over {seconds:.0f} s (worst 10 s: {worst:.1f}; want >= {MIN_FPS:.0f} over >= "
        f"{MIN_SECONDS:.0f} s); {prof['frame_bytes']} bytes per frame read; source {timing.get('source', 'pages')}")
    read = 1000 * prof["read"] / max(prof["reads"], 1)
    encode = 1000 * prof["encode"] / max(prof["encoded"], 1)
    dropped = prof["dropped"] / max(prof["reads"], 1)
    say("P2a", encode < read and dropped < 0.01,
        f"read {read:.1f} ms/frame, encode {encode:.1f} ms/frame on a worker thread, {prof['dropped']} of "
        f"{prof['reads']} reads dropped ({dropped:.1%})")
    differ = tears = 0
    tear_at: list[str] = []
    frames = [gray(names[0]), gray(names[1])] if len(names) > 1 else []
    for i, name in enumerate(names[1:], 1):
        differ += float(np.abs(frames[-1] - frames[-2]).mean()) > NOISE
        if i + 1 < len(names):
            frames.append(gray(names[i + 1]))
            row = torn(frames[-3], frames[-2], frames[-1])
            if row is not None:
                tears += 1
                tear_at.append(f"{name.name}@{row}")
            frames.pop(0)
    pairs = max(len(names) - 1, 1)
    if not differ:
        say("P3", None, "scene static (no motion): move something in front of the camera")
        say("P4", None, "scene static (no motion): a tear cannot show")
        return ok
    say("P3", differ / pairs >= DIFFER, f"{differ} of {pairs} consecutive frames differ ({differ / pairs:.1%}; "
        f"want >= {DIFFER:.0%})")
    say("P4", tears == 0, f"{tears} torn frames" + (f": {', '.join(tear_at[:10])}" if tears else ""))
    return ok


def capture(out: Path, seconds: float, size: int, source: str) -> None:
    """Run live view for ``seconds`` into ``out``: the JPEGs and timing.json."""
    from epm2mod import camh264, camlive, camshell

    out.mkdir(parents=True, exist_ok=True)
    stamps: list[float] = []
    write = camlive.write_frames(out)

    def put(index: int, frame: bytes, captured: float) -> None:
        stamps.append(time.monotonic())
        write(index, frame, captured)
        if stamps[-1] - stamps[0] >= seconds:  # SECONDS of frames, counted from the first one
            raise KeyboardInterrupt  # ends the run as Ctrl-C does

    shell, close = camshell.open_camera(eject=True)
    profile = camlive.Profile()
    try:
        session = camlive.LiveSession(shell.wrap)
        print(camlive.start_shooting(session), file=sys.stderr)
        try:
            if source == "h264":
                # presses the movie button once live view runs, and again when the block ends
                with camh264.recording(shell, session) as base:
                    ring = camh264.reader(session, base, say=lambda text: print(text, file=sys.stderr))
                    camh264.run(ring, put, size, profile=profile)
            else:
                camlive.run(session, put, profile=profile, size=camlive.SIZES[size])
        except KeyboardInterrupt:
            pass
    finally:
        close()
    (out / "timing.json").write_text(json.dumps({"stamps": stamps, "source": source, "size": size,
                                                 "profile": vars(profile)}))


def self_test() -> None:
    """The criteria on made-up frames: a disc, no object, moving stripes under a static edge, one torn frame."""
    h, w = 480, 640
    yy, xx = np.mgrid[0:h, 0:w]
    circle = np.where((xx - 320) ** 2 + (yy - 240) ** 2 < 100 ** 2, 20.0, 230.0)
    assert abs(roundness(circle) - 1) < 0.02, roundness(circle)
    oval = np.where(((xx - 320) / 1.1) ** 2 + (yy - 240) ** 2 < 100 ** 2, 20.0, 230.0)
    assert abs(roundness(oval) - 1.1) < 0.02, roundness(oval)
    held = np.where(((xx - 300) ** 2 + (yy - 170) ** 2 < 100 ** 2) | ((yy > 262) & (yy < 340) & (xx > 90) & (xx < 470)), 30.0,
                    200.0)  # the disc touches a dark backing below it, as in the camera's frame-0500
    assert abs(roundness(held) - 1) < 0.02, roundness(held)
    assert roundness(np.full((h, w), 128.0)) is None, "a plain picture has no object"
    assert roundness(np.where(yy < 240, 20.0, 230.0)) is None, "a dark half touches the edge"

    def scene(t: int) -> np.ndarray:
        """Stripes moving below row 24; a strong static edge (a chart's top) at row 24, as in the camera's run."""
        moving = np.where(((xx + 13 * t) // 20) % 2, 200.0, 60.0)
        return np.where(yy < 24, 240.0, np.where(yy < 30, 10.0, moving))

    frames = [scene(t) for t in range(4)]
    for t in (1, 2):
        assert torn(frames[t - 1], frames[t], frames[t + 1]) is None, "a static edge is no tear"
    assert torn(frames[0], frames[0], frames[0]) is None, "no motion, no tear"
    blur = frames[2].copy()
    blur[100:300] = (frames[1][100:300] + frames[3][100:300]) / 2  # a moving thing smeared over part of the picture
    assert torn(frames[1], blur, frames[3]) is None, "motion blur is no tear"
    band = frames[2].copy()  # a dark band moving down: above it the later picture, below it the earlier one
    band[:150] = frames[3][:150]
    band[150:250] = 30.0
    band[250:] = frames[1][250:]
    assert torn(frames[1], band, frames[3]) is None, "a band moving across is no tear"
    tear = frames[2].copy()
    tear[200:] = frames[1][200:]  # read while the page changed: top the new picture, bottom the old one
    at = torn(frames[1], tear, frames[2])
    assert at is not None and abs(at - 200) <= 2, at
    print("self-test passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        sys.exit(0)
    folder = Path(sys.argv[1])
    run_for = float(sys.argv[2]) if len(sys.argv) > 2 else MIN_SECONDS
    width = int(sys.argv[3]) if len(sys.argv) > 3 else 640
    kind = sys.argv[4] if len(sys.argv) > 4 else "h264"
    if run_for:
        capture(folder, run_for, width, kind)
    sys.exit(0 if report(folder, width) else 1)
