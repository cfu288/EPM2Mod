"""The signing workflow signs what ``flashgate.signed`` verifies, and only in the environment the owner approves.

A signature in another namespace, or of the sha256 with a line end, would never verify; a signing job outside the
``flash-signing`` environment would sign with no approval.
"""

from __future__ import annotations

import re

from support import ROOT

from epm2mod import flashgate

WORKFLOW = (ROOT / ".github" / "workflows" / "flash-sign.yml").read_text()


def sign_job() -> str:
    """Return the text of the workflow's sign job."""
    return WORKFLOW[WORKFLOW.index("\n  sign:") :]


def test_the_namespace_is_the_one_the_gate_verifies() -> None:
    assert f"-n {flashgate.NAMESPACE} " in sign_job()


def test_the_message_is_the_sha256_with_no_line_end() -> None:
    assert re.search(r"printf '%s' \"\$SHA\" >", sign_job())


def test_only_the_approved_environment_holds_the_key() -> None:
    assert "environment: flash-signing" in sign_job()
    assert WORKFLOW.count("FLASH_SIGNING_KEY") == WORKFLOW[WORKFLOW.index("\n  sign:") :].count(
        "FLASH_SIGNING_KEY"
    )


def test_the_three_start_up_checks_run_before_the_signature() -> None:
    check = WORKFLOW[: WORKFLOW.index("\n  sign:")]
    assert "emulator/hookcheck.py" in check
    assert "epm2mod build check" in check  # boot-test and update-path-test
    assert "needs: check" in sign_job()
