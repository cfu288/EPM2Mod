"""Each criterion of the camera scripts in tools/release-test (scenarios.json), in the integration level's environment."""

from __future__ import annotations

import pytest

import checks
from checks import Measure
from envs import Env


@pytest.mark.xdist_group(
    "emulator"
)  # one lab at a time: the runs share the build's image and states
@pytest.mark.parametrize(
    ("script", "cid"), checks.CRITERIA, ids=[f"{s}:{c}" for s, c in checks.CRITERIA]
)
def test_criterion(
    env: Env, measure: Measure, script: str, cid: str, record_property: object
) -> None:
    """A criterion of a camera script passes."""
    record_property("scenario", checks.SCENARIOS[script][cid])  # type: ignore[operator]
    checks.criterion(env, measure, script, cid)
