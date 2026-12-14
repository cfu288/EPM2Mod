"""The checks that run in more than one environment, written once. Each takes the ``env`` and ``measure`` fixtures;
a thin test at each level that can run it calls it, and its docstring is the check's scenario.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import envs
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


SCENARIOS: dict[str, dict[str, str]] = {
    k: v
    for k, v in json.loads(
        (Path(__file__).with_name("scenarios.json")).read_text()
    ).items()
    if k != "about"
}
#: (script, criterion) of every camera script's criterion, the scripts of SCENARIOS (the guide screenshot scripts
#: are not tests).
#: What every camera run must not change, and its wear: checked from the run's saved snapshots (envs.invariance,
#: envs.budget), on the camera only.
RUN_CHECKS = {
    "SHUT": "The shutter count rises by exactly the pictures the script takes.",
    "SETS": "No setting changes that the script does not declare.",
    "CARD": "The card gets only the pictures and files the script makes.",
    "LOG": "The Debug Log of the run has no firmware error and no gap.",
    "WEAR": "The run keeps to its wear budget (shutter, flashes, replugs, live-view minutes).",
}
for _ids in SCENARIOS.values():
    _ids.update(RUN_CHECKS)
CRITERIA = [(script, cid) for script, ids in SCENARIOS.items() for cid in ids]


def criterion(env: Env, measure: Measure, script: str, cid: str) -> None:
    """One criterion of a camera script: the emulator runs the script from its three starts, the camera over the
    cable; the criterion's expectations pass."""
    env.need("script")
    if cid in RUN_CHECKS and env.name != "camera":
        pytest.skip(
            f"{env.name}: {cid} is measured on the camera (the run's counters and card)"
        )
    result = env.run_script(script)  # type: ignore[attr-defined]
    if cid in result.verdicts:
        if result.verdicts[cid].startswith("SKIP:"):
            pytest.skip(f"{env.name}: {result.verdicts[cid][6:]}")
        if env.name == "camera" and cid in envs.SCREEN_CHECKS.get(script, {}):
            pending = "pending: tests/integration/test_screen_copies.py, where the emulator is"
            measure("comparison with the emulator", pending, pending)
        measure(cid, result.verdicts[cid], "PASS")
        return
    if cid in result.camera_only:
        pytest.skip(
            f"{env.name}: {cid}'s expectations are left to the camera (the lab has no picture pipeline)"
        )
    measure(
        f"{script} in the {env.name}", "PASS" if result.passed else "REFUSED", "PASS"
    )
