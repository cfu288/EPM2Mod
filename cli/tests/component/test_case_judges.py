"""What camera cases decide from a photo, from the Debug Log and from the picture on the display."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from cameralab import CameraLab
from fakecam import FakeCamera
from features import test_light_box as light_box
from features import test_spot_metering as spot
from PIL import Image

from epm2mod.camrecipes import CardBusy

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


@pytest.mark.parametrize(
    ("setting", "gui", "opens"), [(48, 0x5100, 1), (48, 0x5701, 0), (47, 0x5100, 0)]
)
def test_live_view_opens_again_for_a_new_movie_button(
    setting: int, gui: int, opens: int
) -> None:
    """Otherwise the movie button still records (camera task 104). In a menu, live 1 would close it."""
    camera = FakeCamera()
    camera.settings[setting], camera.gui = [44, 44], gui
    link = camera.link()
    CameraLab(link, lambda _: None, lambda: 0.0).ask("put", values={setting: 2263})
    assert camera.settings[setting] == [2263, 2263]
    assert link.log.count(("live", 1)) == opens


@pytest.mark.parametrize(
    "flag",
    [0xA02B1FA8, 0xA0269CEC],
    ids=["a file command over USB", "a photo"],
)
@pytest.mark.parametrize("busy", [(0, 0), (0, 5), (0.5, 5), (0, 1000)])
def test_fn_waits_for_the_card(flag: int, busy: tuple[float, float]) -> None:
    """Stock loses the press of a Myset button while the card is in use (camera, probe 087). ``busy``: when the flag is 1.
    It rises only after the shutter: until then the GUI alone shows the shot."""
    camera, now = FakeCamera(), [0.0]
    link = camera.link()
    camera.memory |= {
        at: value.to_bytes(4, "little")
        for at, value in ((0xA02B1FF0, 0x60260000), (0xA0260078, 0x60269CCC))
    }

    def wait(seconds: float) -> None:
        now[0] += seconds
        camera.memory[flag] = int(busy[0] <= now[0] < busy[1]).to_bytes(4, "little")
        camera.gui = 0x5101 if now[0] < busy[0] else 0x5100

    wait(0)
    lab = CameraLab(link, wait, lambda: now[0])
    if busy[1] > 30:
        with pytest.raises(
            CardBusy, match="Fn not pressed: a .* used the card for 30 s"
        ):
            lab.key("CUSTOM2")
        assert ("shell", "ui key skey 11 0") not in link.log
    else:
        lab.card_free()
        # 1 s from the last read that saw the card in use, which is up to 0.3 s old when the use ends
        assert busy[1] + 0.7 <= now[0] <= busy[1] + 1.5
        lab.key("CUSTOM2")
        assert ("shell", "ui key skey 11 0") in link.log


def test_an_even_scene_has_no_contrast(tmp_path: Path) -> None:
    at = scene(tmp_path, 120)
    assert abs(at[spot.second_target(at, spot.MIDDLE)] - at[spot.MIDDLE]) < spot.CONTRAST


def display(page: int, *pictures: tuple[int, int, int]) -> tuple[bytes, bytes]:
    """The resizer's job and both video pages: made-up pictures (first column, width, values) on this page, and one photo on
    the whole display on the other page."""
    pages = bytearray(b"\x10\x80" * light_box.PAGE_BYTES)
    for at, parts in ((page, pictures), (1 - page, [(90, 540, 160)])):
        for left, width, values in parts:
            for y in range(480):
                start = at * light_box.PAGE_BYTES + y * light_box.ROW + 2 * left
                pages[start : start + 2 * width] = bytes((k * 7 + y) % values for k in range(2 * width))
    job = bytearray(512)
    job[light_box.PAGE_WORD : light_box.PAGE_WORD + 4] = (light_box.PAGES + page * light_box.PAGE_BYTES).to_bytes(4, "little")
    return bytes(job), bytes(pages)


@pytest.mark.parametrize("page", [0, 1])
def test_the_two_pictures_of_the_light_box(page: int) -> None:
    """The layout of the camera run of 2026-12-11: 360 pixels each, and the right picture is a dark one."""
    assert light_box.halves(*display(page, (0, 360, 160), (360, 360, 20))) == [True, True]
    assert light_box.halves(*display(page, (0, 360, 160))) == [True, False]
    assert light_box.halves(*display(page, (90, 540, 160))) == [False, False]  # one photo on the whole display
    assert light_box.halves(b"", b"") == [False, False]  # the script wrote no files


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
