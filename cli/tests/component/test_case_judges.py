"""What camera cases decide from a photo, from the Debug Log and from the picture on the display."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from cameralab import CameraLab
from fakecam import FakeCamera
from features import test_spot_metering as spot
from PIL import Image

import featurecases

USB, LIVE = {"what": {"gui": "0x6005"}}, {"what": {"parameter": 1}}


def log(*rows: tuple[float, str, Any]) -> list[dict[str, Any]]:
    """Debug Log records at these seconds; an error has its code."""
    return [{"time_us": int(t * 1e6), "event": e, "args": {"code": a} if e == "fw_error" else a} for t, e, a in rows]


#: The end of the interval sequence of camera run 084, and our live 1 after it (2026-12-26).
END = [
    (81.69, "iv_end", {}),
    (81.92, "fw_error", "0x25000A24"),
    (81.96, "usb_lcd", USB),
    (85.20, "usb_live_start", LIVE),
    (85.21, "fw_error", "0x25000A23"),
]


@pytest.mark.parametrize(
    ("rows", "known"),
    [
        (END, 2),
        ([*END, (90.0, "usb_live_start", LIVE), (90.1, "fw_error", "0x25000A23")], 2),  # one of each at most
        ([(70.0, "fw_error", "0x25000A24"), *END], 2),  # one in the sequence
        (END[1:], 0),  # no sequence ended
        ([r for r in END if r[1] != "usb_lcd"], 0),  # no USB screen
        ([(t, e, "0x25000A25" if e == "fw_error" else a) for t, e, a in END], 0),
    ],
)
def test_the_errors_of_the_way_to_the_usb_screen(rows: Any, known: int) -> None:
    found = featurecases.screen_change(log(*rows))
    assert [r["time_us"] for r in found] == [81_920_000, 85_210_000][:known]


def scene(folder: Path, middle: int, **parts: tuple[int, tuple[int, int, int, int]]) -> dict[int, float]:
    """The light at the targets of a photo with these gray levels in these boxes of 640 x 480."""
    picture = Image.new("L", (640, 480), middle)
    for level, box in parts.values():
        picture.paste(level, box)
    picture.resize((4608, 3456)).save(folder / "p.jpg", quality=95)
    return spot.light(folder / "p.jpg")


def test_the_light_at_the_targets(tmp_path: Path) -> None:
    """The column at the right is target 30 to 34, the row at the top 0, 5 to 30; black and white parts have no light."""
    at = scene(tmp_path, 60, right=(200, (465, 0, 640, 480)), white=(255, (465, 380, 640, 480)), black=(0, (0, 0, 180, 480)))
    assert {0, 1, 2, 3, 4, 34}.isdisjoint(at) and {spot.MIDDLE, 30, 31, 32} <= set(at)
    assert at[31] - at[spot.MIDDLE] == pytest.approx(3.82, abs=0.05)  # 2.2 x log2(200 / 60)
    assert spot.second_target(at, spot.MIDDLE) in (30, 31, 32)


def test_a_darker_target_when_none_is_brighter(tmp_path: Path) -> None:
    at = scene(tmp_path, 160, dark=(60, (0, 0, 180, 480)))
    assert spot.second_target(at, spot.MIDDLE) in range(5)


def test_the_allow_list_has_each_target_that_the_case_can_pick(tmp_path: Path) -> None:
    """It refused target 30, which only a rehearsal of 30 minutes showed (2026-12-26)."""
    camera = FakeCamera()
    camera.settings[85] = [spot.MIDDLE, spot.MIDDLE]
    lab = CameraLab(camera.link(), lambda _: None, lambda: 0.0)
    can_pick = scene(tmp_path, 120)  # no part of it is black or white
    assert len(can_pick) == spot.TARGETS
    for target in can_pick:
        lab.ask("put", values={85: target})  # raises when the allow-list refuses it


def test_an_even_scene_has_no_contrast(tmp_path: Path) -> None:
    at = scene(tmp_path, 120)
    assert abs(at[spot.second_target(at, spot.MIDDLE)] - at[spot.MIDDLE]) < spot.CONTRAST


@pytest.mark.parametrize("page", [0xBD73E000, 0xA2753200])
def test_the_picture_that_the_display_names(monkeypatch: pytest.MonkeyPatch, page: int) -> None:
    """A picture on the left and a flat right half, in the buffer of the display's address and in no other."""
    row, width = featurecases.ROWS.get(page, featurecases.OTHER_ROW)

    def read(_: Any, at: int, n: int) -> bytes:
        if at == featurecases.SHOWN:
            return page.to_bytes(4, "little")
        y, x = divmod(at - page, row)
        assert 0 <= y < 480
        return bytes((k * 7 + y) % 251 if k < width // 2 else 16 for k in range(x, x + n))

    monkeypatch.setattr(featurecases.camrun, "read_ram", read)
    body = object.__new__(featurecases.Body)
    body.link = None
    assert body.halves() == [True, False]


@pytest.mark.parametrize(
    ("info", "column", "restores"),
    [
        (10, 2, False),  # the camera's copy for another shooting mode, which no restore sends
        (4, 3, True),  # the shutter time that the user finds in S
        (10, 1, True),  # the stored value did not hold
    ],
)
def test_the_full_restore_runs_only_for_what_it_can_write(info: int, column: int, restores: bool) -> None:
    """Its readings took 7 s at the end of nearly every case (camera run 084)."""
    home: dict[str, Any] = {"settings": {"4": [9] * 4, "10": [5] * 4, "111": [2] * 4}, "dial": 1, "mysets": None}
    changed, after = copy.deepcopy(home), copy.deepcopy(home)
    changed["settings"]["111"][:2] = [3, 3]
    after["settings"][str(info)][column] = 1
    changed["settings"][str(info)][column] = 1
    env = mock.MagicMock()
    env.link.guard.check.return_value = None
    env.state.return_value, env.restore.return_value = after, []
    case = featurecases.CameraCase.__new__(featurecases.CameraCase)
    case.env, case.state = env, home
    assert case.put_back(changed) == []
    assert env.restore.called == restores
