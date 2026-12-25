"""The restore file: the owner's settings that a webcam or tethering session changed, while it runs.

A session writes them here before it changes any, by camera serial, and takes them out once they are back. When a
session was killed, the next session with that camera, webcam or tethering, writes them back first (``restore``).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path

from . import camrecipes
from .camrecipes import Cam
from .fileio import write_json

#: One setting's (stored, current) values.
Pair = tuple[int, int]
#: The settings that a session may change, by their name in the file, and their info ids.
SETTINGS = {
    "debug log": camrecipes.DEBUG_LOG,
    "brightness": camrecipes.MONITOR_BRIGHTNESS,
    "rec view": camrecipes.REC_VIEW,
    "movie button": 48,
    "movie format": 405,
    "movie size": 45,
    "image quality": camrecipes.QUALITY,
    "raw with jpeg": camrecipes.RAW_WITH_JPEG,
}


def read(path: Path | None) -> dict[str, dict[str, Pair]]:
    """Return the values that wait in ``path``, by camera serial. The key "" holds those of an unknown camera: of a
    file from before the serials (name to value), or of a camera that gives none."""
    try:
        raw = json.loads(path.read_text()) if path else {}
    except (OSError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        return {}
    old = {k: [v, v] for k, v in raw.items() if isinstance(v, int)}
    found = {}
    for serial, values in ({"": old} | raw).items():
        if isinstance(values, dict):
            found[serial] = {
                name: (value[0], value[1])
                for name, value in values.items()
                if name in SETTINGS
                and isinstance(value, list)
                and len(value) == 2
                and all(isinstance(v, int) for v in value)
            }
    return {serial: values for serial, values in found.items() if values}


def keep(path: Path | None, serial: str, values: Mapping[str, Pair]) -> None:
    """Make ``values`` the entry of the camera ``serial`` (none: no entry). The other cameras' entries stay; an
    unknown camera's goes, since the start said it (``restore``)."""
    if path is None:
        return
    doc = {k: v for k, v in read(path).items() if k not in ("", serial)}
    if values:
        doc[serial] = dict(values)
    if doc:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, doc)
    else:
        path.unlink(missing_ok=True)


def write_back(
    cam: Cam, values: Mapping[str, Pair], say: Callable[[str], None], why: str
) -> dict[str, Pair]:
    """Write ``values`` back to the camera, one line each; return those that did not go back."""
    failed = {}
    for name, value in values.items():
        if camrecipes.write_back(cam, SETTINGS[name], value).ok:
            say(f"{why}: {name} back to {value[0]}")
        else:
            failed[name] = value
    return failed


def restore(
    cam: Cam, path: Path | None, serial: str, say: Callable[[str], None]
) -> dict[str, Pair]:
    """Write back what a killed session with this camera left in ``path``; return the values that did not go back,
    which stay in the file.

    Another camera's values stay in the file until that camera is back. Values of an unknown camera are never
    written: one line names them, and they leave the file.
    """
    waiting = read(path)
    if unknown := waiting.get(""):
        values = ", ".join(f"{name} {value[0]}" for name, value in unknown.items())
        say(
            f"restore: a session that did not end left the settings of an unknown camera ({values}): nothing "
            "written, set them on that camera's menu"
        )
    mine = waiting.get(serial, {}) if serial else {}
    if mine:
        say("restore: a session that did not end left this camera's settings")
    failed = write_back(cam, mine, say, "restore")
    keep(path, serial, failed)
    return failed
