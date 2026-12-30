"""``Camera.screenshot`` on the firmware in the emulator: the same picture as the emulator's own screenshot."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from fanout import camera as profile
from featurecases import Bench
from featurelab import Lab, LabLink
from PIL import Image

from epm2mod import camrecipes
from epm2mod.camera import Camera


@pytest.mark.on("emulator")
def test_the_menu_is_the_emulators_own_picture(bench: Bench, tmp_path: Path) -> None:
    """Each pixel of two menu pages; another page is another picture."""
    shots = []
    with Lab(bench.image, texts=bench.texts, state=bench.state(profile("test-camera"))) as lab:
        camera = Camera(camrecipes.Cam(LabLink(lab, tmp_path), lambda _: None), shooting=True)
        for tab in ("Shooting Menu 1", "Shooting Menu 2"):
            lab.open_menu(tab)
            lab.ask("run", ms=1000)
            lab.ask("shot", file=str(tmp_path / "own.png"))
            own = np.asarray(Image.open(tmp_path / "own.png").convert("RGB")).astype(int)
            shots.append(np.asarray(camera.screenshot()).astype(int))
            # the emulator rounds the colors of a palette at another step
            assert np.abs(shots[-1] - own).max() <= 1, tab
    assert np.abs(shots[0] - shots[1]).max() > 100
