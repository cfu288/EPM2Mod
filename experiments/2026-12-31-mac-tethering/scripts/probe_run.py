"""What a tether run does today in four cases, on the made-up camera (cli/tests/fakecam.py). No camera is used.

uv run python experiments/2026-12-31-mac-tethering/scripts/probe_run.py
"""

from __future__ import annotations

import errno
import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "cli" / "tests"), str(ROOT / "cli" / "src")]

from fakecam import FakeCamera, FakeLink  # noqa: E402

from epm2mod import camlink, camtether  # noqa: E402

OLD = {"P1010001.JPG": b"old jpeg", "P1010001.ORF": b"old raw"}


def run(
    name: str, plan: Callable[..., list[tuple[float, Callable[[], object]]]]
) -> None:
    """Tether with ``plan``'s actions at their times (made-up seconds) and print how the run ends."""
    top = Path(tempfile.mkdtemp())
    folder, camera, now = top / "Shoot", FakeCamera(OLD), [0.0]
    gone = [False]

    def open_link() -> FakeLink:
        if gone[0]:
            raise camlink.StartError("no camera in USB mode MTP")
        return camera.link()

    tether = camtether.Tether(
        open_link,
        folder,
        say=lambda _: None,
        wait=lambda s: wait(s),
        clock=lambda: now[0],
    )

    def unplug() -> None:
        camera.unplug()
        gone[0] = True

    actions = plan(tether, camera, folder, unplug)

    def wait(seconds: float) -> None:
        now[0] += seconds
        for item in [a for a in actions if now[0] >= a[0]]:
            actions.remove(item)
            print(f"  {now[0]:6.0f} s  {item[1].__name__}")
            item[1]()
        if now[0] > 1000:
            raise SystemExit("the run did not end")

    print(name)
    try:
        tether.run(first_wait=None)
    except Exception as error:  # noqa: BLE001  the state below has its text
        print(f"  {type(error).__name__}")
    state = tether.state()
    print(
        f"  {now[0]:6.0f} s  ended: {state['status']}; photos {state['photos']}; error: {state['error']}"
    )
    shutil.rmtree(top, ignore_errors=True)


def stop_while_away(tether, camera, folder, unplug):  # type: ignore[no-untyped-def]
    return [(5, unplug), (10, tether.stop)]


def folder_gone(tether, camera, folder, unplug):  # type: ignore[no-untyped-def]
    def delete_folder() -> None:
        shutil.rmtree(folder)

    return [(5, delete_folder), (6, camera.shoot)]


def drive_gone(tether, camera, folder, unplug):  # type: ignore[no-untyped-def]
    def remove_drive() -> None:
        shutil.rmtree(folder.parent)

    return [(5, remove_drive), (6, camera.shoot)]


run("Stop while the camera is away", stop_while_away)
run("The folder is deleted, then a photo", folder_gone)
run("The folder's drive goes, then a photo", drive_gone)
full = OSError(errno.ENOSPC, "No space left on device")
with mock.patch.object(camtether.tempfile, "NamedTemporaryFile", side_effect=full):
    run("The Mac's disk is full, then a photo", lambda t, c, f, u: [(6, c.shoot)])
