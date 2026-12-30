"""Rehearse the camera run (camera_run.py) in the emulator: all its developments for one Picture Mode, by the same keys.

    uv run python experiments/2026-12-30-raw-edit-hsl/scripts/rehearse.py IMAGE.BIN LUTC9999.ORF WORK 2|100|102

WORK: a new scratch folder outside the repository. The JPEGs hold no real picture, so only their number, the Debug Log and the
restored words are checked. A picture buffer that an edit does not give back shows here: the next preview does not come.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import camera_run  # noqa: E402
import labcheck  # noqa: E402  (it adds the test tools' folder to the path)
from featurelab import LabLink  # noqa: E402  isort:skip

from epm2mod import camrecipes  # noqa: E402
from epm2mod.camera import Camera  # noqa: E402


def main(image: Path, raw: Path, work: Path, mode: int) -> int:
    """Run the plan; 1 when a log is not as expected."""
    photos = work / "card" / "DCIM" / "100OLYMP"
    photos.mkdir(parents=True)
    shutil.copy(raw, photos)
    (work / "card" / "EPM2LOOK.BIN").write_bytes(camera_run.look_pack())
    state = [str(camera_run.ROOT / "emulator" / "mkstate"), str(image), str(work / "p.json"), "p"]
    subprocess.run(state, check=True, capture_output=True)
    now = [0.0]
    labs: list[labcheck.Run] = []

    def fresh() -> LabLink:
        """A new camera with only the RAW on its card, as after ``restart`` in the camera run."""
        if labs:
            labs[-1].lab.process.kill()
        labs.append(labcheck.Run(image, work, {}, (mode, mode), mode != camera_run.NATURAL))
        labs[-1].lab.live_view()
        # not in the menu: webcam-19 in the lab makes no JPEG on the way of camera_run.py when Debug Log came on there before
        labs[-1].lab.ask("put", values={447: 1})
        return LabLink(labs[-1].lab, work)

    def wait(seconds: float) -> None:
        now[0] += seconds
        camera.cam.link.wait(seconds)

    def restart() -> None:
        camera.cam.link = fresh()

    camera = Camera(camrecipes.Cam(fresh(), say=lambda _: None, wait=wait, clock=lambda: now[0]), shooting=True)
    camera.read_file = lambda _: b""  # type: ignore[method-assign]
    camera.remove_file = lambda _: None  # type: ignore[method-assign]
    camera.restart = restart  # type: ignore[method-assign]
    plan = camera_run.TABLE_JOBS if mode == camera_run.NEUTRAL else camera_run.plan()
    camera_run.develop(camera, work / "out", mode, plan)
    labs[-1].lab.process.kill()
    log = json.loads((work / "out" / "log.json").read_text())
    failed = sum(camera_run.logged(name, one) for name, one in log.items())
    print("%d developments, %d of them wrong, %d s of camera time without %d restarts" % (len(log), failed, now[0], len(labs) - 1))
    return int(failed > 0 or len(log) != len(plan) or len(list((work / "out").glob("*.jpg"))) != len(plan))


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4])))
