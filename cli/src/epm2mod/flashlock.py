"""The screen lock: while ``epm2mod camera flash`` writes firmware, nothing may switch the camera's backlight off.

When the backlight is off, the camera's update screen and end screen stay dark, and the owner must press ON/OFF
without seeing them (webcam-9, 2026-12-19). So the flash holds an exclusive ``flock`` on the lock file from before its
backlight on to the end of the update. Each sender of the backlight off (the menu bar app's screen watch and
``camprim.backlight``) takes a shared lock without waiting for the time of its send, and sends nothing when it cannot
get it. The flash therefore waits for a send that is on its way, and no off goes while it holds the lock.

Windows has no ``flock``: there the flash refuses to take the lock, so no firmware is written over MTP, and a send
finds no lock.
"""

from __future__ import annotations

import contextlib
import os
from collections.abc import Callable, Iterator
from pathlib import Path

from .errors import CheckError

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None  # type: ignore[assignment]

#: The file's name, in the menu bar app's folder (``EPM2MOD_SUPPORT``, else ~/Library/Application Support/EPM2Mod).
NAME = "flash.lock"


def lock_path() -> Path:
    """Return the lock file: in ``EPM2MOD_SUPPORT`` when it is set, else in the app's folder (``macptp.HOME``)."""
    folder = os.environ.get("EPM2MOD_SUPPORT")
    home = Path.home() / "Library" / "Application Support" / "EPM2Mod"
    return (Path(folder) if folder else home) / NAME


@contextlib.contextmanager
def hold(
    path: Path,
    wait: float,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
) -> Iterator[None]:
    """Hold the lock exclusively while the block runs; wait at most ``wait`` s for a sender's shared lock to end.

    Raises:
        CheckError: another process held the lock for ``wait`` s, or this system has no ``flock``; nothing was sent.
    """
    if fcntl is None:
        raise CheckError(
            "this system has no screen lock: write the firmware from macOS or Linux, or by the card"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        start = clock()
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if clock() - start >= wait:
                    raise CheckError(
                        f"another program held the screen lock {path} for {wait:.0f} s: nothing was written"
                    ) from None
                sleep(0.2)
        yield
    finally:
        os.close(fd)


@contextlib.contextmanager
def free(path: Path | None = None) -> Iterator[bool]:
    """Yield True while no flash holds the lock, holding a shared lock for the block; False while a flash holds it.

    A folder that does not exist holds no lock: the flash makes the folder before it takes the lock, and on a Mac the
    app's folder is always there. Without ``flock`` (Windows) no flash can hold it.
    """
    if fcntl is None:
        yield True
        return
    try:
        fd = os.open(path or lock_path(), os.O_RDONLY | os.O_CREAT, 0o644)
    except FileNotFoundError:
        yield True
        return
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True
    finally:
        os.close(fd)
