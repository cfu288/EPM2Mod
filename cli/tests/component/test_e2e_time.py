"""The e2e run's length: the slow tests and those that need a person are left out unless asked for, and the declared
times of the others fit the run's budget (envs.MINUTES, envs.RUN_MINUTES)."""

from __future__ import annotations

import subprocess
import sys

import envs
import pytest
from conftest import HERE, time_report


def collected(*args: str) -> set[str]:
    """The node ids that ``pytest ARGS`` in cli/ would run; no camera is opened."""
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "--collect-only", "-q", *args],
        cwd=HERE.parent,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return {line for line in done.stdout.splitlines() if "::" in line}


@pytest.fixture(scope="module")
def fast() -> set[str]:
    """What a plain ``pytest tests/e2e`` runs."""
    return collected("tests/e2e")


SOAK = "tests/e2e/test_webcam.py::test_soak"
UPDATE = "tests/e2e/test_webcam.py::test_usb_update"
PERSON = {UPDATE, "tests/e2e/test_camera_scripts.py::test_taps"}


def test_the_slow_tests_run_only_when_asked_for(fast: set[str]) -> None:
    """Camera runs 061b to 065 each ran the hour-long soak because nobody gave -m "not slow"."""
    assert SOAK not in fast and "tests/e2e/test_webcam.py::test_tether" in fast
    assert fast == collected("tests/e2e", "-m", "not slow and not person")
    assert collected("tests/e2e", "-m", "slow") == {SOAK} == collected(SOAK)
    assert collected("tests/e2e", "-m", "slow or not slow") == fast | {SOAK} | PERSON


def test_the_tests_that_need_a_person_run_only_when_asked_for(fast: set[str]) -> None:
    """A regression run needs nobody at the camera (the owner's rule, 2026-12-25)."""
    assert not PERSON & fast
    assert collected("tests/e2e", "-m", "person") == PERSON
    assert collected(UPDATE) == {UPDATE}


def test_an_install_runs_the_update_alone() -> None:
    """--install opens the camera on another build, so no other test may run on it."""
    install = ("--install", "--build", "webcam-16", "--sha256", "ab" * 32)
    assert collected(UPDATE, *install) == {UPDATE}
    for wrong in (("tests/e2e", *install), (UPDATE, "--install")):
        with pytest.raises(AssertionError, match="--install"):
            collected(*wrong)


def test_the_declared_times_fit_the_run(fast: set[str]) -> None:
    """Every fast e2e test declares its minutes, and the sum is within the run's budget."""
    units = {
        n.split("[")[1].split(":")[0] if "::test_criterion[" in n else n.split("::test_")[1].split("[")[0]
        for n in fast
    }
    assert units == set(envs.MINUTES), "declare each fast e2e test's time in envs.MINUTES, or mark the test slow"
    total = sum(envs.MINUTES.values())
    assert total <= envs.RUN_MINUTES, f"{total:g} min declared: shorten a test or mark it slow"


def test_an_overrun_is_a_warning_and_the_soak_is_not_counted() -> None:
    """The report sums a script's criteria, leaves the slow tests out of the total, and warns over the budget."""
    rows = [
        {"unit": "release-1", "minutes": 6.0, "asked_for": False},
        {"unit": "release-1", "minutes": 1.0, "asked_for": False},
        {"unit": "soak", "minutes": 61.0, "asked_for": True},
    ]
    lines = time_report(rows)
    assert "7.0 min  (declared 7.5)" in lines[0] and "61.0 min  (not in the budget)" in lines[1]
    assert "7.0 min  (budget 45" in lines[-1]
    over = time_report([*rows, {"unit": "tether", "minutes": 40.0, "asked_for": False}])
    assert over[-1].startswith("WARNING: the run took 2.0 min more than its budget of 45 min")
    assert time_report([{"unit": "photo", "minutes": None, "asked_for": False}]) == []
