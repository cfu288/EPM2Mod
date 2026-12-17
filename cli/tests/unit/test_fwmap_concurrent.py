"""tools/fwmap.py build with other builders and readers at the same time: on the desktop (2026-12-14) parallel tests
rebuilt build/map in place, so one read an empty linear.txt and another found ptrs.tsv removed."""

from __future__ import annotations

import importlib.util
import multiprocessing
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def fwmap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    """tools/fwmap.py with its map in ``tmp_path``, the build replaced by a slow writer of every file."""
    spec = importlib.util.spec_from_file_location("fwmap", ROOT / "tools" / "fwmap.py")
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    module.OUT = str(tmp_path / "map")
    builds = tmp_path / "builds"

    def build_into() -> None:
        with builds.open("a") as f:
            f.write("1")
        for name in module.FILES:
            (Path(module.OUT) / name).write_text("x\n")
            time.sleep(0.01)
        (Path(module.OUT) / module.STAMP).write_text(module.inputs() + "\n")

    monkeypatch.setattr(module, "build_into", build_into)
    return module


def builders(fwmap, n: int, if_stale: bool) -> list[multiprocessing.process.BaseProcess]:  # type: ignore[no-untyped-def]
    """``n`` builds started at once, each in a process of its own, as parallel test workers run them."""
    fork = multiprocessing.get_context("fork")
    out = [fork.Process(target=fwmap.cmd_build, args=(SimpleNamespace(if_stale=if_stale),)) for _ in range(n)]
    for b in out:
        b.start()
    return out


def test_builders_and_readers_at_once_see_whole_files(fwmap) -> None:  # type: ignore[no-untyped-def]
    """Two builds and a reader at once: the reader never finds a file of the map missing or empty."""
    fwmap.cmd_build(SimpleNamespace(if_stale=False))
    folder, seen = Path(fwmap.OUT), []
    running = builders(fwmap, 2, False)
    while any(b.is_alive() for b in running):
        for name in fwmap.FILES:
            path = folder / name
            if not path.is_file() or not path.read_text():
                seen.append(name)
    assert [b.exitcode for b in running] == [0, 0]
    assert seen == [] and fwmap.map_fresh()


def test_a_builder_that_waited_finds_the_map_fresh(fwmap) -> None:  # type: ignore[no-untyped-def]
    """With --if-stale, a build that waited for another does not build again."""
    running = builders(fwmap, 3, True)
    for b in running:
        b.join()
    assert (Path(fwmap.OUT).parent / "builds").read_text() == "1"
