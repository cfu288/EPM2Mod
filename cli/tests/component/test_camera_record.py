"""``Camera.record`` and ``epm2mod camera record``: a video of the camera's screen, on made-up memory."""

from __future__ import annotations

import contextlib
import fractions
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from test_screenshot_tools import BRIGHT, PALETTES, camera_with, planes

from epm2mod import cammovie, camrecord, camshot, cli
from epm2mod.camera import Camera
from epm2mod.errors import FileError, UnavailableError
from featurecases import case

pytest.importorskip("av")

ROOT = Path(__file__).resolve().parents[3]


def frames(path: Path) -> list[tuple[float, Any]]:
    """The time and the picture of each frame of a video."""
    import av

    with av.open(str(path)) as file:
        return [(float(f.time or 0), f.to_ndarray(format="rgb24")) for f in file.decode(video=0)]


def test_the_video_has_the_screen_at_the_true_speed(tmp_path: Path) -> None:
    """The picture changes 0.6 s after the start and the recording ends 0.6 s later, in the video too."""
    import av

    camera, path = camera_with(camshot.PAGES[0]), tmp_path / "screen.mp4"
    memory = camera.link.camera.memory  # type: ignore[attr-defined]
    with camera.record(path) as video:
        assert not video.wait(0.6)
        memory[camshot.SHOWN] = camshot.PAGES[1].to_bytes(4, "little")
        video.wait(0.6)
    shown = frames(path)
    assert len(shown) == video.frames + 1  # the last picture stands until the end
    assert shown[0][0] == 0 and abs(shown[-1][0] - video.seconds) < 0.01 and video.seconds >= 1.2
    gray = [int(picture[300, 300].mean()) for _, picture in shown]
    assert abs(gray[0] - BRIGHT[0]) < 4 and abs(gray[-1] - BRIGHT[1]) < 4
    changed = next(at for (at, _), g in zip(shown, gray) if g > 120)
    assert 0.55 < changed < 0.9
    with av.open(str(path)) as file:
        assert file.streams.video[0].display_aspect_ratio == fractions.Fraction(16, 9)
    assert not [x for x in camera.link.log if x[0] in ("shell", "live", "read")]  # type: ignore[attr-defined]


def test_the_file_is_as_long_as_the_recording(tmp_path: Path) -> None:
    """The file names the true length when the time between two frames varies, as it does on a slow computer."""
    import av

    gaps = iter([0.2, 0.25, 0.9, 0.2, 1.0, 0.3, 0.2, 0.6, 0.2])
    ramp = bytes(n // 8 if n % 2 == 0 else 128 for n in range(2048))

    def read() -> tuple[bytes, bytes, bytes]:
        time.sleep(next(gaps, 0.2))
        nonlocal ramp
        ramp = ramp[16:] + ramp[:16]  # the picture moves, so that the encoder may use B-frames
        return bytes(1792 * camshot.H), PALETTES, ramp * camshot.H

    with camrecord.recording(read, tmp_path / "gaps.mp4") as video:
        video.wait(3.6)
    with av.open(str(tmp_path / "gaps.mp4")) as file:
        assert file.duration is not None
        assert abs(file.duration / av.time_base - video.seconds) < 0.1


def test_the_video_has_the_same_colors_as_a_screenshot(tmp_path: Path) -> None:
    camera = camera_with(camshot.PAGES[0])
    red = bytes([76, 85, 76, 255]) * (camshot.PAGE_SIZE // 4)
    camera.link.camera.memory[camshot.PAGES[0]] = red  # type: ignore[attr-defined]
    with camera.record(tmp_path / "red.mp4") as video:
        video.wait(0.1)
    wanted = camera.screenshot().getpixel((300, 300))
    assert isinstance(wanted, tuple)
    assert abs(frames(tmp_path / "red.mp4")[0][1][300, 300].astype(int) - wanted).max() <= 6


def test_live_view_gives_the_page_that_was_drawn_last(tmp_path: Path) -> None:
    """Live view draws the two pages in turn and names neither: each new picture is in the video."""
    camera = camera_with(0xB596A940)
    memory = camera.link.camera.memory  # type: ignore[attr-defined]
    memory |= {page: bytes([40, 128]) * (camshot.PAGE_SIZE // 2) for page in camshot.PAGES}
    drawn = [80, 120, 160, 200, 240, 80]
    with camera.record(tmp_path / "live.mp4") as video:
        for n, gray in enumerate(drawn):
            memory[camshot.PAGES[n % 2]] = bytes([gray, 128]) * (camshot.PAGE_SIZE // 2)
            video.wait(0.3)
    seen = [int(picture[300, 300].mean()) for _, picture in frames(tmp_path / "live.mp4")]
    order = [round(g / 40) * 40 for n, g in enumerate(seen) if n == 0 or abs(g - seen[n - 1]) > 10]
    assert order == [40, *drawn]


@pytest.mark.parametrize("menu", camshot.PAGES)
def test_a_closing_menu_keeps_its_picture(menu: int) -> None:
    """While a menu closes, the camera no longer names its page. The other page has an older picture."""
    camera = camera_with(0xB596A940)
    memory = camera.link.camera.memory  # type: ignore[attr-defined]
    (other,) = {*camshot.PAGES} - {menu}
    newest = camshot.newest_page(camera.peek)

    def draw(page: int, gray: int) -> None:
        memory[page] = bytes([gray, 128]) * (camshot.PAGE_SIZE // 2)

    def shows() -> int:
        """The brightness of the picture that is read."""
        return camshot.read(camera.peek, newest)[2][0]

    draw(menu, 40), draw(other, 40)
    assert shows() == 40  # live view
    draw(other, 80), draw(menu, 120)
    memory[camshot.SHOWN] = menu.to_bytes(4, "little")
    assert shows() == 120  # the menu
    memory[camshot.SHOWN] = (0xB596A940).to_bytes(4, "little")
    assert [shows(), shows()] == [120, 120]
    draw(other, 160)
    assert shows() == 160  # live view again


def test_keys_get_their_turn_on_the_link(tmp_path: Path) -> None:
    """The recording reads without a break, and one lock guards the link: a key waits for one read, not for many."""
    camera = camera_with(camshot.PAGES[0])
    lock, real, reads = threading.Lock(), camera.link.peek, [0]

    def peek(address: int, length: int) -> bytes:
        with lock:
            reads[0] += 1
            time.sleep(0.005)
            return real(address, length)

    camera.link.peek = peek  # type: ignore[method-assign]
    before_ours = []
    with camera.record(tmp_path / "keys.mp4"):
        for _ in range(100):
            start = reads[0]
            camera.gui()
            before_ours.append(reads[0] - start - 1)
            time.sleep(0.003)
    assert max(before_ours) <= 3, before_ours


@case(
    "camera API",
    "When the cable comes out while my program records the screen, the video has what came before.",
    covers=["camera_api/record-cut"],
)
def test_a_pulled_cable_leaves_a_whole_video(tmp_path: Path) -> None:
    camera, path = camera_with(camshot.PAGES[0]), tmp_path / "cut.mp4"
    with pytest.raises(UnavailableError, match="the recording stopped after .* has what came before"):
        with camera.record(path) as video:
            video.wait(0.3)
            camera.link.camera.unplug()  # type: ignore[attr-defined]
            assert video.wait(5), "the recording went on without a camera"
    assert len(frames(path)) == video.frames + 1 > 2


@case(
    "camera API",
    "My program cannot record the screen while the camera records a movie or is a webcam.",
    covers=["camera_api/record-refused"],
)
def test_no_recording_while_a_movie_or_the_webcam_records(tmp_path: Path) -> None:
    with pytest.raises(UnavailableError, match="no recording: the camera records a movie"):
        with camera_with(camshot.PAGES[0], movie=6).record(tmp_path / "no.mp4"):
            pass
    assert not list(tmp_path.iterdir())
    camera = camera_with(camshot.PAGES[0])
    with pytest.raises(UnavailableError, match="stopped after .* records a movie"):
        with camera.record(tmp_path / "part.mp4") as video:
            camera.link.camera.memory[cammovie.MOV_STATE] = b"\x06\0\0\0"  # type: ignore[attr-defined]
            assert video.wait(5)


def test_an_error_of_the_block_is_not_hidden(tmp_path: Path) -> None:
    with pytest.raises(KeyError, match="my own"):
        with camera_with(camshot.PAGES[0]).record(tmp_path / "block.mp4"):
            raise KeyError("my own")
    assert frames(tmp_path / "block.mp4")


def test_a_failing_encoder_ends_the_recording(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(camshot, "compose", lambda *_: 1 / 0)
    with pytest.raises(UnavailableError, match="division by zero"):
        with camera_with(camshot.PAGES[0]).record(tmp_path / "x.mp4") as video:
            assert video.wait(5)


def test_what_is_missing_is_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    camera = camera_with(camshot.PAGES[0])
    with pytest.raises(FileError, match="cannot be written"):
        with camera.record(tmp_path / "no-folder" / "x.mp4"):
            pass
    monkeypatch.setitem(sys.modules, "av", None)
    with pytest.raises(UnavailableError, match="av is needed to record a video.*--extra webcam"):
        with camera.record(tmp_path / "x.mp4"):
            pass


@pytest.mark.parametrize("ctrl_c", [False, True])
def test_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], ctrl_c: bool
) -> None:
    camera, path = camera_with(camshot.PAGES[0]), tmp_path / "command.mp4"
    monkeypatch.setattr(Camera, "connect", lambda *_, **__: contextlib.nullcontext(camera))
    monkeypatch.setattr(Camera, "live_view", lambda _: None)
    if ctrl_c:
        wait = camrecord.Recording.wait

        def interrupted(video: camrecord.Recording, seconds: float | None = None) -> bool:
            wait(video, 0.2)
            raise KeyboardInterrupt

        monkeypatch.setattr(camrecord.Recording, "wait", interrupted)
    args = ["--project", str(ROOT), "camera", "record", str(path)]
    assert cli.main(args if ctrl_c else [*args, "--seconds", "0.2"]) == 0
    out = capsys.readouterr().out
    assert out.startswith(f"{path}: 0.") and out.endswith(f" {len(frames(path)) - 1} frames\n")
