"""``epm2mod camera webcam ARGS`` with each photo step's start and end on stderr, for test_photo_steps.

Each step is one line ``STEP START END NAME``: seconds from the session's start. Moved here from the webcam-6
photo-pause notes (experiments/2026-12-13-webcam-rebuild/results/webcam-6-photo-pause/wcsteps.py).
"""

from __future__ import annotations

import functools
import sys
import time
from typing import Any

from epm2mod import cammovie, camprim, camrecipes, camwebcam, cli

#: When the session started (``camwebcam.run``), on the monotonic clock.
BEGAN: list[float] = []


def since() -> float:
    """Seconds from the session's start; -1 before it."""
    return time.monotonic() - BEGAN[0] if BEGAN else -1.0


def timed(owner: Any, name: str, label: str, note: bool = False) -> None:
    """Replace ``owner.name`` with a version that writes one STEP line; ``note`` adds its first two arguments."""
    original = getattr(owner, name)

    @functools.wraps(original)
    def step(*args: Any, **kwargs: Any) -> Any:
        started = since()
        try:
            return original(*args, **kwargs)
        finally:
            extra = " ".join(str(a) for a in args[1:3]) if note else ""
            print(
                f"STEP {started:8.3f} {since():8.3f} {label} {extra}".rstrip(),
                file=sys.stderr,
                flush=True,
            )

    setattr(owner, name, step)


def main(argv: list[str]) -> int:
    """Run the webcam with the photo steps timed."""
    run = camwebcam.run

    def started(*args: Any, **kwargs: Any) -> Any:
        BEGAN.append(time.monotonic())
        return run(*args, **kwargs)

    camwebcam.run = started  # type: ignore[assignment]
    timed(camrecipes, "take_photo", "shutter (take_photo)")
    timed(camrecipes, "wait_card_idle", "card idle reads")
    timed(camprim, "ui_key", "ui_key", note=True)
    recorder = cammovie.MovieRecorder
    timed(recorder, "photo", "recorder.photo (whole)")
    timed(recorder, "_press", "press", note=True)
    timed(recorder, "_wait_state", "wait for live view (_wait_state)")
    timed(recorder, "start_recording", "start key (start_recording)")
    return cli.main(["camera", "webcam", *argv])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
