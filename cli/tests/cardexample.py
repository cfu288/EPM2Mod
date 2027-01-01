"""A camera case that a card script runs (``when=CARD``), for the tests of the program that judges one (cardcase.py)."""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from cardrun import CardRun
from envs import ROOT

from epm2mod import testcases

sys.path.insert(0, str(ROOT / "cli" / "tests" / "features"))
SCRIPT = Path(__file__).with_name("component") / "card_example.src"
CASE = dataclasses.replace(
    next(c for c in testcases.cases(ROOT) if c.id == "Light Box.two_photos"),
    when=testcases.CARD,
)
#: What the case finds on the display: a picture on the left, and one on the right.
PICTURES = [True, True]


def check(c: CardRun) -> None:
    """The example's measures."""
    c.measure("INFO shows the Light Box", c.value(27) == 11, True)
    c.measure("a picture on the left and on the right", PICTURES, [True, True])


def add(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the example a case of the suite, in place of the one that it is made from."""
    known = testcases.cases
    monkeypatch.setattr(
        testcases,
        "cases",
        lambda root: [CASE if c.id == CASE.id else c for c in known(root)],
    )
    monkeypatch.setattr(testcases, "card_script", lambda case: SCRIPT)
    monkeypatch.setattr(
        "features.test_light_box.test_two_photos", SimpleNamespace(check=check)
    )
