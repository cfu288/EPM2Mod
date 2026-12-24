"""The e2e run's length: the slow tests are left out unless asked for, and the fast tests' declared times fit the
run's budget (envs.MINUTES, envs.RUN_MINUTES)."""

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


def test_the_slow_tests_run_only_when_asked_for(fast: set[str]) -> None:
    """Camera runs 061b to 065 each ran the hour-long soak because nobody gave -m "not slow"."""
    assert SOAK not in fast and "tests/e2e/test_webcam.py::test_tether" in fast
    assert fast == collected("tests/e2e", "-m", "not slow")
    assert collected("tests/e2e", "-m", "slow") == {SOAK} == collected(SOAK)
    assert collected("tests/e2e", "-m", "slow or not slow") == fast | {SOAK}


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
        {"unit": "release-1", "minutes": 6.0, "slow": False},
        {"unit": "release-1", "minutes": 1.0, "slow": False},
        {"unit": "soak", "minutes": 61.0, "slow": True},
    ]
    lines = time_report(rows)
    assert "7.0 min  (declared 7.5)" in lines[0] and "61.0 min  (slow" in lines[1]
    assert "7.0 min  (budget 45" in lines[-1]
    over = time_report([*rows, {"unit": "tether", "minutes": 40.0, "slow": False}])
    assert over[-1].startswith("WARNING: the run took 2.0 min more than its budget of 45 min")
    assert time_report([{"unit": "photo", "minutes": None, "slow": False}]) == []
