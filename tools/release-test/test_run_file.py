# /// script
# dependencies = ["pytest"]
# ///
"""Every check of one saved run file, one pytest case each. Research code.

    uv run --with pytest pytest tools/release-test/test_run_file.py --run-file RUN.json --build-sha256 HEX

conftest.py gives the fixtures of runchecks.py.
"""

import pytest

import runchecks

CHECKS = ["SEAL", "SHUT", "SETS", "CARD", "LOG", "WEAR", "HEAT", "SNAP", "RATE", "GAP", "SPAN", "SIZE", "MOVIE"]


@pytest.mark.parametrize("cid", CHECKS)
def test_check(cid, run_doc, run_plan, build_sha256):
    """The check ``cid`` passes; a check the run's plan does not ask for passes."""
    runchecks.assert_check(cid, run_doc, run_plan, build_sha256)


def test_side_effects_shown(run_doc):
    """The run's side effects, printed with -s next to the verdicts."""
    print("\n".join(runchecks.summary(run_doc)))
