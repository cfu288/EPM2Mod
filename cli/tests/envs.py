"""The environments a check runs in: the fake camera (``fake``), the boot lab (``emulator``) and the E-PM2 over the
cable (``camera``). Environments are fixtures, not levels: a check asks for what it needs with ``env.need(...)``,
and an environment without it skips the check with its reason, so one check runs wherever it can be expressed.
"""

from __future__ import annotations

from typing import Any

import pytest

from epm2mod import camprim, camrecipes


class Env:
    """One environment. ``cam`` is the recipe context where there is one; ``build`` the build under test."""

    name = "none"
    #: capability -> "" when present, else why it is missing. cam: keys, settings and the GUI state through a
    #: camrecipes.Cam; photos: the card's new files; script: a card script run with its Debug Log read back.
    can: dict[str, str] = {}

    def __init__(self, build: str) -> None:
        """Remember the build; a subclass opens its link."""
        self.build = build
        self.cam: camrecipes.Cam | None = None

    def need(self, *capabilities: str) -> camrecipes.Cam:
        """Skip the running check unless this environment has every capability; return its ``cam`` (if any)."""
        for c in capabilities:
            why = self.can.get(c, f"no {c}")
            if why:
                pytest.skip(f"{self.name}: {why}")
        return self.cam  # type: ignore[return-value]

    def snapshot(self) -> dict[str, Any]:
        """The side effects this environment can read now: the camera's state, card and counters."""
        return {}

    def close(self) -> None:
        """End the environment's link."""


class FakeEnv(Env):
    """The made-up E-PM2 of ``fakecam.py``: settings, keys, photos and the card, as the camera records show them."""

    name = "fake"
    can = {
        "cam": "",
        "photos": "",
        "script": "the fake camera does not model the firmware's features (Mysets, Load Looks, Preset MF)",
    }

    def __init__(self, build: str) -> None:
        """Make the fake camera with an empty card and open a link to it."""
        from fakecam import FakeCamera

        super().__init__(build)
        self.camera = FakeCamera()
        self.link = self.camera.link()
        self.cam = camrecipes.Cam(self.link, say=lambda _: None, wait=lambda _: None)

    def snapshot(self) -> dict[str, Any]:
        """GUI state, settings, card files, free bytes and the raw sensor temperature."""
        return {
            "gui": hex(camprim.gui_state(self.link)),
            "settings": {k: list(v) for k, v in self.camera.settings.items()},
            "card": {n: len(d) for n, d in sorted(self.camera.card.items())},
            "free": self.camera.free,
            "temperature_raw": self.camera.sensor,
        }

    def new_files(self, before: set[str]) -> list[str]:
        """The card's files that were not in ``before``, once the camera has finished writing."""
        for _ in range(50):  # the save takes a few link calls
            if not camprim.media_writing(self.link):
                break
        return sorted(set(self.camera.card) - before)

    def files(self) -> set[str]:
        """The card's files now."""
        return set(self.camera.card)


class EmulatorEnv(Env):
    """The boot lab: the gate tools and ``epm2mod script check`` (step 2 of the conversion)."""

    name = "emulator"
    can = {
        "cam": "the boot lab has no cable link",
        "photos": "the boot lab has no picture pipeline",
        "script": "not wired yet (step 2)",
    }


class CameraEnv(Env):
    """The E-PM2 over the cable in USB mode MTP: the cable runner (step 3 of the conversion)."""

    name = "camera"
    can = {
        "cam": "not wired yet (step 3)",
        "photos": "not wired yet (step 3)",
        "script": "not wired yet (step 3)",
    }


ENVS: dict[str, type[Env]] = {
    "fake": FakeEnv,
    "emulator": EmulatorEnv,
    "camera": CameraEnv,
}
#: The environment of each level when --env is not given.
DEFAULT = {"component": "fake", "integration": "emulator", "e2e": "camera"}
