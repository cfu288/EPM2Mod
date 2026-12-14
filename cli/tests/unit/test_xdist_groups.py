"""The suite refuses a boot-lab test without its xdist group: with -n, ungrouped lab tests raced on the build's
emulator files (82 failures on the desktop, 2026-12-14)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from conftest import ungrouped


def item(path: Path, grouped: bool) -> SimpleNamespace:
    """A collected test of ``path``, with or without an xdist_group mark."""
    return SimpleNamespace(
        fspath=path,
        nodeid=f"{path.name}::t",
        get_closest_marker=lambda name: object() if grouped else None,
    )


def test_a_lab_test_without_a_group_is_named(tmp_path: Path) -> None:
    """A lab test with no group is named; one with a group, and a test that does not use the lab, are not."""
    folder = tmp_path / "integration"
    folder.mkdir()
    lab, other = folder / "test_lab.py", folder / "test_other.py"
    lab.write_text("from envs import EmulatorEnv\n")
    other.write_text("def test_x(): pass\n")
    assert ungrouped([item(lab, False), item(lab, True), item(other, False)]) == ["test_lab.py::t"]

