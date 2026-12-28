"""The card's file count that the camera cases compare (``Body.card``)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from featurecases import Body

from epm2mod import camempty, camprim


def test_an_empty_movie_that_the_webcam_deletes_does_not_count(monkeypatch: pytest.MonkeyPatch) -> None:
    """The webcam deletes its old empty movie in the middle of a case: the count stays the same (camera, 2026-12-28).
    Any other file that goes does change it."""
    noted = [("PC280295.MOV", 0, 0)]
    monkeypatch.setattr(camempty, "noted", lambda *_: noted)
    monkeypatch.setattr(camprim, "free_bytes", lambda _: 100)
    files = {1: ("PC280001.JPG", 5), 2: ("PC280295.MOV", 0), 3: ("PC280100.MOV", 0)}
    body = SimpleNamespace(link=None, env=SimpleNamespace(serial="", files=lambda: files))
    before = Body.card(body)  # type: ignore[arg-type]
    del files[2]
    noted.clear()
    assert Body.card(body) == before == {"files": 2, "free bytes": 100}  # type: ignore[arg-type]
    del files[3]
    assert Body.card(body) != before  # type: ignore[arg-type]
