"""How the camera cases read a file of the card's root (``Camera.read_file``)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

import pytest

from epm2mod import camprim, camrecipes
from epm2mod.camera import Camera
from epm2mod.errors import UnavailableError

DATA = bytes(range(256)) * 4
CAMERA = Camera(camrecipes.Cam(cast(Any, None)))


def answers(monkeypatch: pytest.MonkeyPatch, lost: Callable[[int], bool]) -> None:
    """A camera with ``DATA`` in A.BIN at sector 100; ``lost``: whether answer n lacks its row 3."""
    asked = iter(range(100))

    def sector(_: object, lba: int) -> str:
        data, skip = DATA[(lba - 100) * 512 :][:512], lost(next(asked))
        rows = [f"{at:04x} | {data[at:at + 16].hex(' ')}" for at in range(0, 512, 16) if not (skip and at == 48)]
        return "\n".join(["status = 0x0000", *rows])

    listing = "0x10 2 131072 x DCIM/\n0x20 5 1024 x A.BIN\nstatus = 0x0000"
    monkeypatch.setattr(camprim, "shell", lambda *_: "")
    monkeypatch.setattr(camprim, "file_ls_l", lambda _: listing)
    monkeypatch.setattr(camprim, "file_rawread_c", lambda *_: "LBA: 100")
    monkeypatch.setattr(camprim, "file_rawread", sector)


def test_a_sector_with_a_lost_row_is_read_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without it the bytes after the row shift, and a good file looks wrong."""
    answers(monkeypatch, lambda n: n == 1)
    assert CAMERA.read_file("A.BIN") == DATA


def test_a_sector_that_never_comes_whole_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """It says so and gives no bytes."""
    answers(monkeypatch, lambda n: n > 0)
    with pytest.raises(UnavailableError, match="sector 101: 31 of 32 rows"):
        CAMERA.read_file("A.BIN")
