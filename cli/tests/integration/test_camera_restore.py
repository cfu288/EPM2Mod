"""``camrestore`` on the firmware itself: after use, use that stopped halfway, a wrong menu or another
shooting mode, the camera has the second camera's settings again, also after it was switched off and on.

    uv run pytest --on emulator tests/integration/test_camera_restore.py                 # the quick part, as in CI
    uv run pytest --on emulator tests/integration/test_camera_restore.py --starts all -n 8 --build NAME   # before a flash
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import fanout
from envs import ROOT
from feature_checks import FN, FN_ROW, UTILITY, show_custom_menu
from featurelab import Lab, LabLink
from featurecases import Bench

from epm2mod import camrecipes, camrestore
from epm2mod.cammenu import DIALS
from epm2mod.errors import UnavailableError

sys.path.insert(0, str(ROOT / "cli" / "tests" / "features"))
import test_mysets  # noqa: E402

pytestmark = pytest.mark.on("emulator")
STATES = camrestore.state_ids(ROOT / "data" / "cam" / "restore.tsv")
#: The film simulations of the card's look pack.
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

    def use(self, halfway: bool) -> None:
        """What test cases do to a camera, in one go: other settings, two Mysets saved over the ones there, another shooting
        mode and its aperture, film simulations loaded, Fn on a Myset. ``halfway`` stops with the Myset on and the menu open.
        """
        lab = self.lab
        lab.mode("P")
        lab.ask("put", values={111: 101, 363: 0, 9: 1, 2: 170, 406: 1, 447: 1, 458: 3})
        show_custom_menu(lab)
        for n in (1, 2):
            lab.ask("put", values={i: v for i, v in test_mysets.SAVED[n].items() if i != 43})
            lab.menu("Shooting Menu 1", "Reset/Myset", f"Myset{n}", choose="Set")
        lab.menu("Custom Menu", "Button/Dial", "Button Function", FN_ROW, choose="Myset1")
        lab.menu("Custom Menu", UTILITY, "Load Looks", choose="Load")
        lab.ask("run", ms=2500)
        lab.mode("A")
        lab.key("UP RIGHT RIGHT OK")
        lab.live_view()
        lab.key(FN, 1500)
        if halfway:
            lab.key("MENU RIGHT OK")
        else:
            lab.key(FN, 1500)


@pytest.fixture
def camera(
    bench: Bench, tmp_path: Path, request: pytest.FixtureRequest
) -> Iterator[Camera]:
    """The second camera, or the one that the test names."""
    made = Camera(
        bench.image, bench.texts, tmp_path, getattr(request, "param", "second-camera")
    )
    with made.lab:
        yield made


@pytest.mark.parametrize(
    ("camera", "halfway"),
    [
        ("second-camera", True),
        *(
            pytest.param(*x, marks=pytest.mark.starts("all"))
            for x in (("second-camera", False), ("test-camera", True), ("test-camera", False))
        ),
    ],
    indirect=["camera"],
)
def test_after_use(camera: Camera, halfway: bool) -> None:
    """The restore takes back settings, the shooting mode and the Mysets. The test camera has four saved Mysets, whose
    settings the use overwrites."""
    camera.use(halfway)
    camera.check()


@pytest.mark.parametrize("on_the_screen", [0, 1], ids=["Mysets for iAUTO Off", "Mysets for iAUTO On"])
def test_the_shooting_mode_by_keys(camera: Camera, on_the_screen: int) -> None:
    """From a Myset that Fn put on in P, A, S or M, and from every other mode, the keys of the mode screen choose the wanted
    mode. With Mysets for iAUTO On, the place of iAUTO has the Mysets, and OK there puts the Myset on again (camera run 074,
    2026-12-26)."""
    lab, wrong = camera.lab, []
    lab.ask("put", values={442: on_the_screen})
    lab.menu("Shooting Menu 1", "Reset/Myset", "Myset1", choose="Set")
    lab.menu("Custom Menu", "Button/Dial", "Button Function", FN_ROW, choose="Myset1")
    for before, wanted in ("PM", "AP", "SA", "MS", "PP"):
        lab.mode(before)
        kept = lab.ask("get", id=108)
        lab.key(FN, 1500)
        assert lab.dial() == 53, f"no Myset from {before}: mode dial {lab.dial()}"
        camrestore.choose_mode(camera.cam, DIALS[wanted])
        found = lab.dial(), lab.ask("get", id=108) == kept
        if found != (DIALS[wanted], before == wanted):
            wrong.append(f"Myset from {before}, {wanted} wanted: {found}")
    for before in ("ART", "SCN", "movie", *(() if on_the_screen else ("iAUTO",))):
        lab.mode(before)
        camrestore.choose_mode(camera.cam, DIALS["S"])
        if lab.dial() != DIALS["S"]:
            wrong.append(f"{before}: {lab.dial()}")
    assert not wrong, wrong


@pytest.mark.parametrize("on_the_screen", [0, 1], ids=["Mysets for iAUTO Off", "Mysets for iAUTO On"])
def test_a_restore_with_a_myset_on(camera: Camera, on_the_screen: int) -> None:
    """The restore by keys leaves a Myset that is on, whichever way my camera offers Mysets."""
    lab = camera.lab
    lab.ask("put", values={442: on_the_screen})
    lab.menu("Shooting Menu 1", "Reset/Myset", "Myset1", choose="Set")
    lab.menu("Custom Menu", "Button/Dial", "Button Function", FN_ROW, choose="Myset1")
    camera.saved = camrestore.take(camera.link, "mtp")
    lab.ask("put", values={442: 1 - on_the_screen})
    lab.key(FN, 1500)
    assert lab.dial() == 53
    result = camrestore.restore(camera.cam, camera.saved, "mtp", STATES, ordinary=True)
    assert not result.left and lab.dial() == camera.saved["dial"]


@pytest.mark.starts("all")
def test_the_ordinary_lines_and_keys(camera: Camera) -> None:
    """With only the lines that ran on a camera before, every value in use goes back, and the mode by keys. The rest are
    copies for other shooting modes, each named with its line."""
    camera.use(False)  # it changes the aperture of A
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
    ["ART", *(pytest.param(m, marks=pytest.mark.starts("all")) for m in ("SCN", "movie", "iAUTO"))],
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


def test_the_links_to_lenses(camera: Camera) -> None:
    """The lenses that were linked to my Mysets are linked again after a restore, also when the camera then restarts without a
    power-off."""

    def put(links: bytes) -> None:
        camera.lab.ask("poke", at=camrestore.LINKS_AT, bytes=[*links])

    mine = struct.pack("<IHHIHH", 0x10020000, 17, 17, 0x10070000, 45, 45).ljust(40, b"\0") + b"MLN1"
    put(mine)
    camera.saved = camrestore.take(camera.link, "mtp")
    put(bytes(camrestore.LINKS_SIZE))
    assert camera.differ() == {camrestore.LINKS}
    assert not camera.restore().left
    with pytest.raises(UnavailableError):
        camera.link.shell("file reboot")
    assert not camera.differ()
    assert camrestore.read_links(camera.link) == mine.hex()


@pytest.mark.starts("all")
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
