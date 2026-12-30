"""The picture on the camera's screen: ``epm2mod.camshot``, ``Camera.screenshot``, and the converters of a camera script's
screen dumps (tools/grab2png.py, tools/shot2png.py), on made-up memory.

    uv run --directory cli pytest tests/component/test_screenshot_tools.py
"""

from __future__ import annotations

import io
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from fakecam import FakeCamera
from PIL import Image

from epm2mod import cammovie, camrecipes, camshot
from epm2mod.camera import Camera
from epm2mod.errors import UnavailableError

ROOT = Path(__file__).resolve().parents[3]
WHITE, CLEAR = 15 << 24 | 128 << 16 | 128 << 8 | 255, 128 << 16 | 128 << 8
#: Each page's own brightness, so that a picture says which page it came from.
BRIGHT = (60, 180)


def planes() -> bytes:
    """The drawn planes: one white pixel of the menu at (2, 1) and one white pixel of the frames at (4, 0)."""
    out = bytearray(camshot.PLANES_SIZE)
    frames = 2 * camshot.P8 + 2 * camshot.P4
    out[frames:] = b"\x77" * (2 * camshot.P4)
    out[896 + 2] = 0x81  # the high bit is no part of the color
    out[frames + 2] = 0x72  # x = 4 is the low half of byte 2: color 2, white
    return bytes(out)


PALETTES = struct.pack("<296I", CLEAR, WHITE, *[CLEAR] * 294)
VIDEO = b"".join(bytes([y, 128]) * (camshot.PAGE_SIZE // 2) for y in BRIGHT)


def test_the_planes_over_the_video_page() -> None:
    parts = b"".join(planes()[at : at + size] for at, size in camshot.VISIBLE)
    red = bytes([76, 85, 76, 255]) * (camshot.PAGE_VISIBLE // 4)
    screen = camshot.compose(parts, PALETTES, red)
    assert screen.shape == (480, 720, 3)
    assert np.abs(screen[0, 0].astype(int) - [254, 0, 0]).max() <= 1
    white = np.argwhere(screen.min(axis=2) > 200).tolist()
    assert white == [[0, 4], [1, 2]]
    assert camshot.compose(parts, PALETTES, bytes(camshot.PAGE_VISIBLE))[0, 0].tolist() == list(camshot.GRAY)


def camera_with(shown: int, movie: int = 0) -> Camera:
    body = FakeCamera({})
    body.memory = {
        camshot.PLANES: planes(),
        camshot.PALETTES: PALETTES,
        camshot.PAGES[0]: VIDEO,
        camshot.SHOWN: shown.to_bytes(4, "little"),
        cammovie.MOV_STATE: movie.to_bytes(4, "little"),
    }
    return Camera(camrecipes.Cam(body.link(), lambda _: None))


@pytest.mark.parametrize(("shown", "page"), [(camshot.PAGES[0], 0), (camshot.PAGES[1], 1), (0xB596A940, 0)])
def test_a_screenshot_has_the_page_that_shows(shown: int, page: int) -> None:
    """It sends no shell line and no live, and refuses no screen."""
    camera = camera_with(shown)
    picture = camera.screenshot()
    assert picture.size == (720, 480) and picture.getpixel((300, 300)) == (BRIGHT[page],) * 3
    assert not [x for x in camera.link.log if x[0] in ("shell", "live", "read")]  # type: ignore[attr-defined]


def test_no_screenshot_while_a_movie_or_the_webcam_records() -> None:
    with pytest.raises(UnavailableError, match="records a movie or streams"):
        camera_with(camshot.PAGES[0], movie=6).screenshot()


@pytest.mark.parametrize(("module", "name"), [("numpy", "numpy"), ("PIL", "PIL")])
def test_a_missing_package_is_named(monkeypatch: pytest.MonkeyPatch, module: str, name: str) -> None:
    """The release folder has neither."""
    camera = camera_with(camshot.PAGES[0])
    monkeypatch.setitem(sys.modules, module, None)
    with pytest.raises(UnavailableError, match=f"{name} is needed for a screenshot"):
        camera.screenshot()


def tool(name: str, *args: object) -> str:
    done = subprocess.run([sys.executable, str(ROOT / "tools" / name), *map(str, args)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_the_tools_on_card_files(tmp_path: Path) -> None:
    """The video page that part F names, else the JPEG of part D, else gray; and both pages of the planes alone."""
    file = io.BytesIO()
    Image.new("RGB", (640, 480), (200, 30, 30)).save(file, "JPEG", quality=95)
    menu = bytearray(883200)
    menu[0xAC840 : 0xAC840 + len(file.getvalue())] = file.getvalue()
    state = bytearray(512)
    struct.pack_into("<I", state, camshot.SHOWN - 0xA0505F40, camshot.PAGES[1])
    for part, data in {"A": planes(), "B": PALETTES, "D": menu, "E": VIDEO, "F": state}.items():
        (tmp_path / f"EPM2S1{part}.BIN").write_bytes(data)
    out = tmp_path / "out.png"

    def back() -> tuple[str, int]:
        says = tool("shot2png.py", tmp_path, 1, out).splitlines()[1]
        return says, Image.open(out).getpixel((300, 300))[0]  # type: ignore[index]

    assert back() == ("picture: video page 1", BRIGHT[1])
    (tmp_path / "EPM2S1E.BIN").unlink()
    says, red = back()
    assert says == "picture: the JPEG of part D" and abs(red - 200) < 4
    (tmp_path / "EPM2S1D.BIN").unlink()
    assert back() == ("picture: a flat gray", 176)

    tool("grab2png.py", tmp_path / "EPM2S1A.BIN", tmp_path / "EPM2S1B.BIN", tmp_path / "grab", "--video", "10,20,30")
    first, second = (Image.open(tmp_path / f"grab-p{n}.png") for n in (0, 1))
    assert first.getpixel((2, 1)) == (255, 255, 255) and second.getpixel((2, 1)) == (10, 20, 30)
