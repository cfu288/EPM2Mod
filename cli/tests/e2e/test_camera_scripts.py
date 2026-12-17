"""Each criterion of the camera scripts in tools/release-test (scenarios.json), in the e2e level's environment."""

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
    try:
        checks.criterion(env, measure, script, cid)
    finally:  # the run's end status goes in the record (release record's "the run ended with status N")
        run = getattr(env, "results", {}).get(script)
        if run is not None and run.status is not None:
            record_property("status", run.status)  # type: ignore[operator]


@pytest.mark.xdist_group("emulator")
def test_label(env: Env, measure: Measure) -> None:
    """The camera's Firmware label is the build's (LABEL)."""
    checks.label(env, measure)


@pytest.mark.xdist_group("emulator")
def test_flow(env: Env, measure: Measure) -> None:
    """After the session's camera scripts, only declared settings differ and the shutter rose by their pictures (FLOW)."""
    checks.flow(env, measure)
