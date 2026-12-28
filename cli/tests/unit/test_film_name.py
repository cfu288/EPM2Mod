"""The film name that the camera cases read from the camera's memory (``CameraCase.film``)."""

from __future__ import annotations

from types import SimpleNamespace

from featurecases import ART_TEXTS, CameraCase


def test_what_follows_the_name_need_not_be_text() -> None:
    """The bytes are the camera's, 2026-12-28: a half character follows the name's end."""
    name = "Superia 400".encode("utf-16-le")
    after = bytes.fromhex("0000fb25a6dde1a559e98f06a59f292dcde18527a7b1c56eefb0")
    memory = name + after + bytes(80 - len(name + after))
    lab = SimpleNamespace(word=lambda _: 0, peek=lambda _, size: memory[:size])
    case = SimpleNamespace(lab=lab)
    assert CameraCase.film(case, next(iter(ART_TEXTS))) == "Superia 400"  # type: ignore[arg-type]
