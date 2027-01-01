"""Rehearse probe_run.py in the emulator, with the Disable IBIS version of the build.

    uv run python experiments/2026-12-31-raw-edit-aspect-date/scripts/probe_rehearse.py WORK [fail-wide|moving]

WORK: a new scratch folder outside the repository; WORK/out gets what the camera run would write. The emulator has no image hardware,
so the JPEGs have the right sizes and no picture. fail-wide: 65:24 at 1704 does not end, so the script must go on with 1696. moving:
one block of the RAM also changes in each restart and in the menu, so the log must name it. In all three the RAM holds noise.
"""

from __future__ import annotations

import base64
import contextlib
import random
import struct
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
for p in ("cli/tests", "cli/tests/features", "cli/tests/integration", "experiments/2026-12-31-raw-edit-aspect-date/scripts"):
    sys.path.insert(0, str(ROOT / p))
import dataclasses  # noqa: E402

import fanout  # noqa: E402
import featurecases  # noqa: E402

featurecases.STANDARD = False
import probe_run as P  # noqa: E402
from featurelab import Lab  # noqa: E402
from test_camera_cases import SlowLink  # noqa: E402

from epm2mod import camlink, camprim, camrecipes, camrestore, camrun  # noqa: E402
from epm2mod.camera import Camera, File  # noqa: E402


class Emulated(Camera):
    """The camera of the run: the emulator writes no file from the computer and restarts in its own way."""

    how = ""
    wides = 0

    def write_card(self, files: Any) -> None:
        for name, data in files:
            assert (self.link.folder_of_card / name).is_file(), name
            assert len(data) == 13549402, len(data)

    def restart(self) -> None:
        link = self.link
        link.lab.ask("put", values={447: 0})  # the emulator develops only when Debug Log was Off at its start
        link.lab.restart(link.folder / "state.json")
        link.lab.ask("engine")
        link.lab.live_view()
        link.lab.ask("put", values={447: 1})
        link.names.clear()
        noise(link.lab)
        if self.how == "moving":
            link.lab.ask("poke", at=0x7E4CF000, bytes=[len(link.names) + 1, 2, 3, 4])

    def screenshot(self) -> Any:
        from PIL import Image

        self.link.lab.ask("shot", file=str(self.link.folder / "shot.png"))
        return Image.open(self.link.folder / "shot.png")

    def read_file(self, file: Any) -> bytes:
        (path,) = (f for f in self.link.lab.ask("files") if f.endswith(f"/{file.name}"))
        return base64.b64decode(self.link.lab.ask("file", path=path))

    def free_bytes(self) -> int:
        return 0


def noise(lab: Any) -> None:
    """Fill the RAM between the parts of the firmware as on the camera, where a start does not leave 0 in it."""
    for k, (low, high) in enumerate(P.GAPS):
        data = random.Random(k).randbytes(high - low)
        for at in range(0, len(data), 0x4000):
            lab.ask("poke", at=low + at, bytes=list(data[at : at + 0x4000]))


def main(work: Path, how: str = "") -> int:
    work.mkdir(parents=True)
    bench = featurecases.Bench(P.BUILD, work / "bench")
    card = work / "card"
    (card / "DCIM" / "100OLYMP").mkdir(parents=True)
    raw = ROOT / "cli" / "tests" / "features" / "raw_colors.ORF.xz"
    import lzma

    (card / "DCIM" / "100OLYMP" / P.CARD_RAW).write_bytes(lzma.decompress(raw.read_bytes()))
    # displays that wait for a picture, which the emulator does not decode (test_camera_cases.py)
    profile = fanout.camera("test-camera")
    off = {i: [0] * 4 for i in (27, 254, 255, 256, *range(1000, 1008), 447)}
    profile = dataclasses.replace(profile, settings={**profile.settings, **off})
    lab = Lab(bench.image, texts=bench.texts, state=bench.state(profile), card=str(card))
    noise(lab)
    lab.ask("engine")
    lab.live_view()
    link = SlowLink(lab, work, 0.0, 0.0, 0)
    link.folder_of_card = card
    Emulated.how = how

    @contextlib.contextmanager
    def connect() -> Iterator[Any]:
        camera = Emulated(camrecipes.Cam(link, say=lambda _: None, wait=link.wait, clock=lambda: link.now), "mtp")
        camera.states = camrestore.state_ids(ROOT / "data" / "cam" / "restore.tsv")
        yield camera

    P.connect = connect
    camprim.nolimit = lambda _: 0  # the emulator has no such operation
    real = Camera.files

    def files(self: Any, known: Any = ()) -> list[Any]:
        """The emulator's list has no sizes and no folders. An owner's photo is there too, and at first not the RAW of the run."""
        names = {f.rpartition("/")[2]: f.split("/")[-2] for f in lab.ask("files") if "/DCIM/" in f}
        found = [dataclasses.replace(f, folder=names[f.name], size=13549402 if f.name == P.CARD_RAW else 1) for f in real(self, known)]
        return [File(99, "PB090001.JPG", 5, "100OLYMP")] + (found if P.Run.started else [])

    Emulated.files = files
    P.Run.started = False
    write = Emulated.write_card

    def started(self: Any, given: Any) -> None:
        P.Run.started = True
        write(self, given)

    Emulated.write_card = started
    if how == "moving":
        look = P.Run.look

        def moved(self: Any, camera: Any) -> None:
            if self.when == "menu" and "menu" not in self.log["looks"]:
                lab.ask("poke", at=0x7E4CA400, bytes=[1, 2, 3, 4])
            look(self, camera)

        P.Run.look = moved
    if how == "fail-wide":
        until = Emulated.until

        def never(self: Any, done: Any, timeout: float = 8.0) -> bool:
            wide = camprim.get_setting(self.link, P.ASPECT, stored=False) == P.CROP and timeout == P.PREVIEW
            if wide and not lab.peek_choice():
                return False
            return until(self, done, timeout)

        lab.peek_choice = lambda: P.edits(Emulated(camrecipes.Cam(link)))[-1]
        Emulated.until = never
    status = P.main(raw, work / "out")
    print("exit status", status)
    lab.process.kill()
    return status


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve(), *sys.argv[2:]))
