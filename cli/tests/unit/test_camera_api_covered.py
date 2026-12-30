"""Each public method of ``epm2mod.camera.Camera`` has a case (tests/features/states/camera_api.md)."""

from __future__ import annotations

from test_feature_states import TESTS, covers

from epm2mod.camera import Camera


def test_each_method_has_a_case() -> None:
    """A new method comes with a case whose ``covers`` has ``camera_api/METHOD``, written with hyphens."""
    covered = {i for f in TESTS.rglob("test_*.py") for i in covers(f.read_text(encoding="utf-8"), f.name)}
    methods = [name for name in dir(Camera) if not name.startswith("_") and callable(getattr(Camera, name))]
    assert "menu" in methods and "photo" in methods
    missing = [name for name in methods if f"camera_api/{name.replace('_', '-')}" not in covered]
    assert not missing, f"no case covers these methods of Camera: {missing}"


def test_each_row_has_a_case() -> None:
    from test_feature_states import STATES, rows

    covered = {i for f in TESTS.rglob("test_*.py") for i in covers(f.read_text(encoding="utf-8"), f.name)}
    missing = [row[0] for row in rows(STATES / "camera_api.md") if row[0].strip("`") not in covered]
    assert not missing, f"no case covers {missing}"
