"""The camera's screen copies (the screen grabs a camera run saved) against the emulator's replay of the same script,
on any machine with the emulator: the step after a camera run that the camera's machine may not have.

    uv run pytest tests/integration/test_screen_copies.py   # reads build/test-reports/e2e/NAME.json and NAME/
"""

from __future__ import annotations

import hashlib
import json

import pytest

import envs
from checks import Measure

CASES = [
    (script, cid, stop)
    for script, stops in envs.SCREEN_CHECKS.items()
    for cid, stop in stops.items()
]


@pytest.mark.xdist_group("emulator")
@pytest.mark.parametrize(
    ("script", "cid", "stop"), CASES, ids=[f"{s}:{c}" for s, c, _ in CASES]
)
def test_screen_copy(measure: Measure, script: str, cid: str, stop: int) -> None:
    """The camera's screen copy of a stop equals the emulator's replay in every pixel of the menu and information
    planes."""
    record_path = envs.REPORTS / f"{script}.json"
    if not record_path.is_file():
        pytest.skip(
            f"no camera run of {script} here: copy {record_path} and its folder from the machine with the camera"
        )
    record = json.loads(record_path.read_text())
    folder = envs.REPORTS / script
    for p in record["photos"]:
        if "sha256" in p:  # the files are the run's, as its record names them
            data = (folder / p["name"]).read_bytes()
            measure(p["name"], hashlib.sha256(data).hexdigest(), p["sha256"])
    replay = envs.EmulatorEnv(record["build"]).run_script(script)
    if (
        replay.lab is None
    ):  # no stock firmware here, or the check refused the script: its last lines say which
        pytest.fail("the emulator gave no lab run: " + replay.output[-300:])
    measure(cid, envs.same_screen(folder, replay.lab / "cardout", stop), "")
