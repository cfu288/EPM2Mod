"""Each shipped feature from different start settings, in the boot lab, on the build's Disable IBIS image, or on its
standard image with FANOUT_IMAGE=standard.

``features.json`` lists what each feature depends on; its checks (``feature_checks.py``) start from stock defaults, the
settings of two real cameras, and combinations that hold every pair of values of those factors (``fanout.py``).

    uv run pytest tests/integration/test_settings_fanout.py                       # the quick part, as in CI
    uv run pytest tests/integration/test_settings_fanout.py -m "" -n 20 --build NAME     # all of it, before a flash

A failure names the feature, the profile and the smallest set of settings that still fails.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import fanout
from envs import ROOT
from fanout import FEATURES, Profile
from feature_checks import CHECKS
from featurelab import DIALS, Lab

from epm2mod.paths import RepoPaths
from epm2mod.pipeline import build_image, load_specs
from epm2mod.stock import read_stock

#: Run the build's standard image, which starts the image stabilizer.
STANDARD = os.environ.get("FANOUT_IMAGE") == "standard"
#: The checks whose card is not empty: a look pack, a RAW.
CARDS = ("load_looks", "raw_art_bkt", "light_box")


class Bench:
    """One image, and a lab of it that writes the start state of any profile."""

    def __init__(self, build: str, folder: Path) -> None:
        paths = RepoPaths(ROOT)
        description = paths.build(build)
        if not STANDARD:
            description = description.with_no_stabilizer()
        applied, _ = build_image(
            description,
            load_specs(paths, description),
            read_stock(paths, description.stock_firmware),
        )
        self.folder = folder
        self.image = folder / "image.BIN"
        self.image.write_bytes(applied.image)
        self.writer = Lab(self.image)
        self.stock = self.writer.table()
        # the English texts, which the checks name menu rows by, with the build's own
        self.state(Profile("english", {1009: [1]}))
        with Lab(self.image, state=str(folder / "state.json")) as lab:
            self.texts: list[str] = lab.ask("texts")
        self.cards = {name: folder / name for name in ("empty", *CARDS)}
        for card in self.cards.values():
            card.mkdir()
        pack = self.cards["load_looks"] / "EPM2LOOK.BIN"
        films = [sys.executable, "-m", "epm2mod", "films", "set", "-o", str(pack)]
        subprocess.run(
            [*films, "--film=ART1=portra-400"], check=True, capture_output=True
        )
        raw = ROOT / "emulator" / "testraw" / "PB130001.ORF"
        for check, names in (
            ("raw_art_bkt", [raw.name]),
            ("light_box", [raw.name, "PB130002.ORF"]),  # two pictures to compare
        ):
            photos = self.cards[check] / "DCIM" / "100OLYMP"
            photos.mkdir(parents=True)
            for name in names:
                shutil.copy(raw, photos / name)

    def state(self, profile: Profile) -> str:
        """Write the profile's start state and return its file."""
        self.writer.ask("load", table=self.stock)
        self.writer.ask("load", table=dict(profile.settings), dial=DIALS[profile.dial])
        file = str(self.folder / "state.json")
        self.writer.ask("state", file=file)
        return file

    def run(self, check: str, profile: Profile) -> Exception | None:
        """Start the camera from the profile and run the check; its failure, or None."""
        start: dict[str, Any] = {
            "state": self.state(profile),
            "card": (
                str(self.cards.get(check, self.cards["empty"]))
                if profile.card
                else None
            ),
            **({} if profile.clock else {"rtc": None}),
        }
        with Lab(self.image, texts=self.texts, **start) as lab:
            try:
                CHECKS[check](lab, profile)
            except Exception as error:
                lab.ask("shot", file=str(self.folder / "failure.png"))
                return error
        return None


@pytest.fixture(scope="session")
def bench(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Bench]:
    """The build under test (--build, else the pinned build)."""
    build = request.config.getoption("--build")
    if not build:
        pinned = json.loads((ROOT / "data" / "pinned-build.json").read_text())
        build = Path(pinned["build"]).stem
    made = Bench(build, tmp_path_factory.mktemp("bench"))
    with made.writer:
        yield made


QUICK = [fanout.camera("second-camera")]
CASES = [
    pytest.param(
        feature,
        check,
        profile,
        id=f"{check}-{profile.name}",
        marks=[] if profile in QUICK else [pytest.mark.slow],
    )
    for feature, about in FEATURES.items()
    for check in about["checks"]
    for profile in [*fanout.named(), *fanout.generated(feature)]
]
KNOWN = [
    pytest.param(
        feature,
        fault["check"],
        fanout.of_levels(name, fault["levels"]),
        id=name,
        marks=[pytest.mark.slow, pytest.mark.xfail(reason=fault["why"], strict=True)],
    )
    for feature, about in FEATURES.items()
    for name, fault in about.get("known", {}).items()
]


@pytest.mark.parametrize(("feature", "check", "profile"), CASES + KNOWN)
def test_feature(bench: Bench, feature: str, check: str, profile: Profile) -> None:
    """A feature works, or does nothing where its guide says so, from this profile's settings."""
    if STANDARD and check == "no_stabilizer":
        pytest.skip("the standard image does not have Disable IBIS")
    error = bench.run(check, profile)
    if error is None:
        return
    if (
        os.environ.get("FANOUT_SHRINK") == "0"
    ):  # many failures at once: first see their messages
        pytest.fail(f"{feature}: {check} from {profile}: {error}", pytrace=False)
    least = fanout.shrink(
        profile, bench.stock, lambda p: type(bench.run(check, p)) is type(error)
    )
    again = bench.run(check, least)
    pytest.fail(
        f"{feature}: {check} from the profile {profile.name}: {error}\n"
        f"least settings that fail: {least}\nwith them: {again}",
        pytrace=False,
    )
