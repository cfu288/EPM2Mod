"""The checks that run in more than one environment, written once. Each takes the ``env`` and ``measure`` fixtures;
a thin test at each level that can run it calls it, and its docstring is the check's scenario.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from envs import Env

from epm2mod import camprim, camrecipes

Measure = Callable[[str, Any, Any], None]


def photo(env: Env, measure: Measure) -> None:
    """A shutter press over the cable saves one JPEG and one ORF to the card."""
    cam = env.need("cam", "photos")
    before = env.files()  # type: ignore[attr-defined]
    camrecipes.take_photo(cam)
    new = env.new_files(before)  # type: ignore[attr-defined]
    measure("new files", [n.rsplit(".", 1)[1] for n in new], ["JPG", "ORF"])


def setting_back(env: Env, measure: Measure) -> None:
    """A setting the test turns on reads back on, and has its own value again after the test."""
    cam = env.need("cam")
    saved = camprim.get_setting(cam.link, camrecipes.DEBUG_LOG, stored=True)
    with camrecipes.settings_for(cam, {camrecipes.DEBUG_LOG: 1}):
        measure(
            "Debug Log during",
            camprim.get_setting(cam.link, camrecipes.DEBUG_LOG, stored=False),
            1,
        )
    measure(
        "Debug Log after",
        camprim.get_setting(cam.link, camrecipes.DEBUG_LOG, stored=True),
        saved,
    )


def unsaved(env: Env, measure: Measure) -> None:
    """Fn bound to a Myset that was never saved is refused."""
    env.need(
        "script"
    )  # stress-1.src's UNSAVED: script check (emulator, step 2), the cable runner (camera, step 3)
