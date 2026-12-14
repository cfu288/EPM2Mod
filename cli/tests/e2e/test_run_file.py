"""e2e: every check of one saved camera run, one case each (epm2mod.runchecks). Opt-in, never in CI.

    uv run --with pytest pytest -s cli/tests/e2e/test_run_file.py --run-file RUN.json --build-sha256 HEX
"""

from __future__ import annotations

from typing import Any

import pytest

from epm2mod import runchecks

pytestmark = pytest.mark.e2e
CHECKS = ["SEAL", "SHUT", "SETS", "CARD", "LOG", "WEAR", "HEAT", "SNAP", "RATE", "GAP", "SPAN", "SIZE", "MOVIE"]


@pytest.mark.parametrize("cid", CHECKS)
def test_check(cid: str, run_doc: dict[str, Any], run_plan: dict[str, Any], build_sha256: str) -> None:
    """The check ``cid`` passes; a check that the run's plan does not ask for passes."""
    runchecks.assert_check(cid, run_doc, run_plan, build_sha256)


def test_side_effects(run_doc: dict[str, Any]) -> None:
    """The run's side effects, printed with -s next to the verdicts."""
    print("\n".join(runchecks.summary(run_doc)))
