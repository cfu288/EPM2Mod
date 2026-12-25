"""``camrestore`` on the firmware itself: after a release script, a script that stopped halfway, a wrong menu or another
shooting mode, the camera has the second camera's settings again, also after it was switched off and on.

    uv run pytest tests/integration/test_camera_restore.py                               # the quick part, as in CI
    uv run pytest tests/integration/test_camera_restore.py -m "" -n 8 --build NAME       # all of it, before a flash
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import fanout
from envs import ROOT
from featurelab import DIALS, Lab, LabLink, run_script
from test_settings_fanout import Bench, bench  # noqa: F401  (the fixture that builds the image)

from epm2mod import camrecipes, camrestore
from epm2mod.errors import UnavailableError

STATES = camrestore.state_ids(ROOT / "data" / "cam" / "restore.tsv")
NAMES = [
    "release-1",
    "release-2",
    "release-3",
    "regression-shipped",
    "regression-lss",
    "stress-1",
    "stress-2",
]
#: The film simulations that the scripts expect in the look pack.
FILMS = ("ART6=nostalgic-neg", "ART7=classic-neg", "ART8=bleach-bypass")


class Camera:
    """A camera in the lab with one of the two cameras' settings, on the build under test."""

    def __init__(self, image: Path, texts: list[str], folder: Path, name: str) -> None:
        self.folder, profile = folder, fanout.camera(name)
        card = folder / "card"
        photos = card / "DCIM" / "100OLYMP"
        photos.mkdir(parents=True)
        shutil.copy(ROOT / "emulator" / "testraw" / "PB130001.ORF", photos)
        films = [sys.executable, "-m", "epm2mod", "films", "set"]
        films += ["-o", str(card / "EPM2LOOK.BIN"), *(f"--film={f}" for f in FILMS)]
        subprocess.run(films, check=True, capture_output=True)
        with Lab(image) as writer:
            dial = DIALS[profile.dial]
            writer.ask("load", table=dict(profile.settings), dial=dial)
            writer.ask("state", file=str(folder / "start.json"))
        start = str(folder / "start.json")
        self.lab = Lab(image, texts=texts, state=start, card=str(card))
        self.link = LabLink(self.lab, folder)
        self.cam = camrecipes.Cam(
            self.link, say=lambda _: None, wait=self.link.wait
        )
        self.lab.restart(folder / "off.json")
        self.screens = self.look()
        self.lab.restart(folder / "off.json")
        self.lab.ask("engine")
        self.saved = camrestore.take(self.link, "mtp")

    def look(self) -> list[bytes]:
        """The pictures of live view and of the two shooting menus."""
        shot, out = self.folder / "shot.png", []
        for tab in ("", "Shooting Menu 1", "Shooting Menu 2"):
            if tab:
                self.lab.open_menu(tab)
            self.lab.ask("shot", file=str(shot))
            out.append(shot.read_bytes())
        self.lab.live_view()
        return out

    def differ(self) -> set[str]:
        """What is not as in the snapshot now."""
        now = camrestore.read(self.link, "mtp")
        return {c.what for c in camrestore.changes(self.saved, now, {})}

    def restore(self) -> camrestore.Result:
        """Restore the snapshot, as the command does."""
        return camrestore.restore(
            self.cam, self.saved, "mtp", STATES, lambda _: self.link
        )

    def check(self) -> None:
        """Restore; everything is back now, and still after a power-off by the camera's own button."""
        assert self.differ(), "nothing changed, so this proves nothing"
        assert not self.restore().left
        assert not self.differ()
        self.lab.restart(self.folder / "off.json")
        assert not self.differ()
        assert self.look() == self.screens

    def run_script(self, build: str, name: str, stop: int | None) -> None:
        """Run a release script by the cable runner from mode P, to ``stop`` percent of its steps or to its end."""
        if self.lab.dial() != DIALS["P"]:
            self.lab.mode("P")
        for info, value in ((48, 44), (447, 1)):  # the movie button records; Debug Log
            self.lab.ask("put", values={str(info): value})
        assert run_script(self.link, build, name, stop) == ""


@pytest.fixture
def camera(
    bench: Bench, tmp_path: Path, request: pytest.FixtureRequest  # noqa: F811
) -> Iterator[Camera]:
    """The second camera, or the one that the test names."""
    made = Camera(
        bench.image, bench.texts, tmp_path, getattr(request, "param", "second-camera")
    )
    with made.lab:
        yield made


@pytest.fixture
def build(request: pytest.FixtureRequest) -> str:
    """The build's name, for the scripts' log events."""
    pinned = json.loads((ROOT / "data" / "pinned-build.json").read_text())
    return str(request.config.getoption("--build") or Path(pinned["build"]).stem)


#: The one script run that CI makes: it stops with a Myset on and the menu open.
QUICK = ("release-2", 50, "second-camera")


@pytest.mark.parametrize(
    ("camera", "name", "stop"),
    [
        pytest.param(
            camera,
            name,
            stop,
            id=f"{name}-{stop or 'whole'}-{camera}",
            marks=[] if (name, stop, camera) == QUICK else [pytest.mark.slow],
        )
        for camera in ("second-camera", "test-camera")
        for name in NAMES
        for stop in (None, 50)
    ],
    indirect=["camera"],
)
def test_after_a_script(camera: Camera, build: str, name: str, stop: int | None) -> None:
    """A release script changes settings, the shooting mode and the Mysets; the restore takes all of it back. The test
    camera has four saved Mysets, whose settings the scripts overwrite."""
    camera.run_script(build, name, stop)
    camera.check()


@pytest.mark.slow
def test_the_ordinary_lines_and_keys(camera: Camera, build: str) -> None:
    """With only the lines that ran on a camera before, every value in use goes back, and the mode by keys. The rest are
    copies for other shooting modes, each named with its line."""
    camera.run_script(build, "stress-1", None)  # it changes the aperture of A
    result = camrestore.restore(camera.cam, camera.saved, "mtp", STATES, ordinary=True)
    assert not result.left and camera.lab.dial() == DIALS["S"]
    now = camrestore.read(camera.link, "mtp")
    rest = camrestore.changes(camera.saved, now, {})
    assert [f"{c.what}: {c.line}" for c in rest] != [] and len(rest) == len(result.held)
    assert all(c.line.startswith("mcon Set_CameraBankInfo") for c in rest)
    assert not [c for c in rest if c.info == 3]


def test_after_keys_that_went_to_flash_rc_mode(camera: Camera) -> None:
    """Release run 056 (2026-12-22): keys out of step turned Flash RC Mode on, which rewrites nine more settings. The
    cable also comes out during the first restore; the second one does the rest."""
    title = next(t for t in camera.lab.texts if "RC Mode" in t)
    camera.lab.menu("Shooting Menu 2", title, choose="On")
    assert {f"setting {i}" for i in (99, 180, 332, 335, 459, 462)} <= camera.differ()
    camera.link.fail_after = 6
    with pytest.raises(UnavailableError):
        camera.restore()
    assert not camera.link.guard.granted
    camera.link.fail_after = None
    camera.check()


@pytest.mark.parametrize(
    "name",
    ["ART", *(pytest.param(m, marks=pytest.mark.slow) for m in ("SCN", "movie", "iAUTO"))],
)
def test_a_snapshot_in_another_mode(camera: Camera, name: str) -> None:
    """The camera starts again in the mode of the snapshot, which the settings table alone does not say."""
    camera.lab.mode(name)
    camera.saved = camrestore.take(camera.link, "mtp")
    camera.lab.mode("P")
    assert not camera.restore().left
    assert not camera.differ()
    assert camera.lab.dial() == DIALS[name]
    camera.lab.live_view()


@pytest.mark.slow
def test_every_setting_takes_a_write(camera: Camera) -> None:
    """What data/cam/restore.tsv says of each setting: a write changes this one value, and the old value goes back."""

    def differ() -> dict[int, Any]:
        now = camera.lab.table()
        return {i: now[i] for i in now if now[i] != start[i]}

    start = camera.lab.table()
    rows = camera.saved["settings"]
    assert len(rows) == 736
    for key, row in rows.items():
        info = int(key)
        other = row[0] - 1 if row[0] > 0 else row[0] + 1
        stores = ["", "User"] if info <= camrestore.LAST_STORED else [""]
        for store in stores:
            camera.lab.ask("shell", line=f"app Set_Camera{store}Info {info} {other}")
        assert set(differ()) == {info}
        for store, old in zip(stores, row):
            camera.lab.ask("shell", line=f"app Set_Camera{store}Info {info} {old}")
        assert not differ()
