"""Fixtures for every level of the test suite (unit, component, integration, e2e): the saved run of a test.

    uv run --with pytest pytest cli/tests/e2e --run-file RUN.json --build-sha256 HEX

``run_doc`` is the saved run file of ``--run-file``, ``run_plan`` its entry of tools/release-test/expected.json
"live", and ``build_sha256`` the firmware it ran on. A test without ``--run-file`` that asks for them is skipped, so
the e2e level runs only when it is asked for. The checks are ``epm2mod.runchecks``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from epm2mod import runchecks

EXPECTED = Path(__file__).resolve().parents[2] / "tools" / "release-test" / "expected.json"


def pytest_configure(config: Any) -> None:
    """The level markers that this file's fixtures serve."""
    config.addinivalue_line("markers", "e2e: runs on the real camera or checks a saved camera run (opt-in)")


def pytest_addoption(parser: Any) -> None:
    """--run-file and --build-sha256."""
    parser.addoption("--run-file", help="a saved run file to check")
    parser.addoption("--build-sha256", help="the sha256 of the firmware that the run used")


@pytest.fixture
def run_doc(request: Any) -> dict[str, Any]:
    """The saved run file of --run-file."""
    path = request.config.getoption("--run-file")
    if not path:
        pytest.skip("no --run-file: the saved run of a camera run")
    doc: dict[str, Any] = json.loads(Path(path).read_text())
    return doc


@pytest.fixture
def run_plan(run_doc: dict[str, Any]) -> dict[str, Any]:
    """The run's plan: its entry of expected.json "live"."""
    return runchecks.plan_of(run_doc, EXPECTED)


@pytest.fixture
def build_sha256(request: Any) -> str:
    """The firmware's sha256 of --build-sha256."""
    sha: str | None = request.config.getoption("--build-sha256")
    if not sha:
        pytest.fail("give --build-sha256 HEX with --run-file")
    return sha
