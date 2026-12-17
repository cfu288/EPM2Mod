"""The shared checks of checks.py in the component level's environment (envs.DEFAULT; --env overrides it)."""

from __future__ import annotations

import checks
from checks import Measure
from envs import Env


def test_photo(env: Env, measure: Measure) -> None:
    """A shutter press over the cable saves one JPEG and one ORF to the card."""
    checks.photo(env, measure)


def test_setting_back(env: Env, measure: Measure) -> None:
    """A setting the test turns on reads back on, and has its own value again after the test."""
    checks.setting_back(env, measure)


def test_unsaved(env: Env, measure: Measure) -> None:
    """Fn bound to a Myset that was never saved is refused."""
    checks.unsaved(env, measure)
