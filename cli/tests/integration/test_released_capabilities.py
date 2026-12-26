"""What a released build offers: its label is the release's date, which no list of builds holds.

uv run --directory cli pytest tests/integration/test_released_capabilities.py
"""

from __future__ import annotations

import ast
import dataclasses
import json
import re
import tempfile
import time
import unittest
from collections.abc import Sequence
from pathlib import Path
from unittest import mock


from epm2mod import camcard, camflash, camlink, cammovie, camprim, camrecipes, camwebcam, container, serve
from epm2mod.builds import BuildDescription, all_descriptions
from epm2mod.paths import RepoPaths
from epm2mod.pipeline import build_image, load_specs
from epm2mod.stock import EPM2_V16, read_stock
from fakecam import FakeCamera, FakeLink
from support import ROOT, needs
from featurecases import case

PATHS = RepoPaths(ROOT)
RELEASED = "2099.12.31"
#: Block 0 of the firmware runs at 0x7E421020; peek reads its uncached view, 0x40000000 higher.
CODE = 0xBE421020


def candidate() -> BuildDescription:
    """The newest build that writes card files and updates over MTP: every capability is in it."""
    full = [
        d
        for d in all_descriptions(PATHS)
        if any("/usb-card-write" in s for s in d.specs) and any("/usb-flash-mtp" in s for s in d.specs)
    ]
    return max(full, key=lambda d: d.label or "")


class ImageLink(FakeLink):
    """The made-up camera running a real image: peek reads the image's code, and it answers the operations the image
    registers."""

    def __init__(self, camera: FakeCamera, code: bytes) -> None:
        super().__init__(camera)
        self.code = code

    def peek(self, address: int, length: int) -> bytes:
        inside = self.code[max(0, address - CODE) :][:length] if address >= CODE else b""
        return inside if len(inside) == length and address not in RAM else super().peek(address, length)

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        if code == camprim.NOLIMIT:  # registered by `mov 0x948A,d0`; with no session it answers 0x2019
            return (0x2019 if b"\xfc\xcc\x8a\x94\x00\x00" in self.code else 0x2005), b""
        return super().read(code, params)

    def nolimit(self) -> int:
        return camprim.nolimit(self)


#: The addresses in the image's range that hold variables: the made-up camera's own values.
RAM = {camprim.GUI_STATE, camrecipes.POWER_WORDS, camrecipes.FIRMUP_VARS}


@needs((ROOT / "firmware/stock/E-PM2" / EPM2_V16.file_name).is_file(), "Olympus's firmware: uv run epm2mod repo init")
class ReleasedBuildTests(unittest.TestCase):
    code: bytes

    @classmethod
    def setUpClass(cls) -> None:
        build = candidate()
        variant = build.no_stabilizer  # a pinned build's variant has its sha256 too
        released = dataclasses.replace(
            build, label=RELEASED, sha256=None, camera_tested=None,
            no_stabilizer=variant and dataclasses.replace(variant, sha256=None),
        )
        applied, _ = build_image(released, load_specs(PATHS, released), read_stock(PATHS, released.stock_firmware))
        cls.code = bytes(container.parse(applied.image).blocks[0].payload)

    def link(self) -> ImageLink:
        camera = FakeCamera()
        camera.usb, camera.gui, camera.firmup_mtp = "mtp", 0x6005, True
        return ImageLink(camera, self.code)

    def test_the_image_shows_the_release_date(self) -> None:
        self.assertEqual(cammovie.firmware_label(self.link().peek), RELEASED)
        self.assertNotIn(RELEASED, [d.label for d in all_descriptions(PATHS)])

    @case("webcam", "A released version offers the webcam.", covers=["webcam/offered"])
    def test_the_webcam_is_offered(self) -> None:
        webcam = camwebcam.Controller(self.link, lambda width: None, port=0)  # type: ignore[arg-type, return-value]
        webcam.check()
        self.wait(lambda: webcam.checked["status"] != "checking")
        self.assertEqual(webcam.checked, {"status": "ok", "error": "", "problem": ""})

    @case("tethering", "A released version offers tethered shooting.", covers=["tethering/offered"])
    def test_tethering_is_offered(self) -> None:
        app = serve.App(PATHS, static=Path(tempfile.gettempdir()), open_camera=self.link, on_usb=lambda: True)
        with mock.patch.object(serve, "TETHER_AVAILABLE", True):
            app.tether_supported()
            self.wait(lambda: not app.reading)
            self.assertTrue(app.tether_supported())

    def test_card_writes_are_offered(self) -> None:
        self.assertTrue(camcard.can_write(self.link().peek))

    def test_a_flash_is_offered(self) -> None:
        link = self.link()
        self.assertEqual(camflash.check_camera(link, lambda _: None), RELEASED)  # type: ignore[arg-type]
        self.assertTrue(camrecipes.firmup_registered(link))

    def wait(self, done) -> None:  # noqa: ANN001
        end = time.monotonic() + 10
        while not done():
            self.assertLess(time.monotonic(), end)
            time.sleep(0.01)


class NoLabelListTests(unittest.TestCase):
    """The tools' source names no build's label but the one the webcam's advice shows, so none decides by a list."""

    def test_the_source_holds_no_build_label(self) -> None:
        labels = {json.loads(p.read_text()).get("label") for p in (ROOT / "data" / "builds").glob("*.json")} - {None}
        found = []
        for path in sorted((ROOT / "cli" / "src" / "epm2mod").rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Constant) and node.value in labels:
                    found.append((path.name, node.value))
        for folder, kinds in (("release/mac", ("swift",)), ("web/apps/local/src", ("ts", "tsx"))):
            for path in sorted(p for kind in kinds for p in (ROOT / folder).rglob(f"*.{kind}")):
                if ".test." not in path.name:
                    dates = re.findall(r"""["'`](\d{4}\.\d{2}\.\d{2})["'`]""", path.read_text(encoding="utf-8"))
                    found += [(path.name, date) for date in dates if date in labels]
        self.assertEqual(found, [("cammovie.py", cammovie.WEBCAM_LABEL)])


if __name__ == "__main__":
    unittest.main()
