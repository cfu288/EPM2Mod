"""``epm2mod lut camera-check`` against the made-up camera (``fakecam``): the test RAW and the look pack go on the card
in Storage, the camera switches to MTP with the cable in, the keys develop the RAW, the JPEGs come back over MTP, and
the camera and the card end as they were; a region of a slot that the camera renders off the model fails and is named.

The made-up camera writes 13 JPEGs of the test RAW when ART BKT is confirmed: Natural as the model data's reading, then
each slot as the model predicts it (made-up tone tables).

    uv run python -m unittest discover -s cli/tests -p test_lutcheck.py
"""

import contextlib
import importlib.util
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from collections.abc import Sequence

import numpy as np
import support
from PIL import Image

import fakecam

from epm2mod import camlink, camprim, camrecipes, lutcheck, lutfit, testraw

ROOT = support.ROOT
_spec = importlib.util.spec_from_file_location("lut_camera_shell", ROOT / "tools" / "lut_camera_shell.py")
assert _spec and _spec.loader
SHELL_TOOL = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SHELL_TOOL)  # the macOS root program of the check, run in the tests as the helper runs it
LAYOUT = testraw.load_layout(ROOT / "data" / "films" / "pb130001-layout.json")
MODEL = json.loads((ROOT / "data" / "films" / "lut-model.json").read_text())
TABLES = {"base": [round(1023 * (i / 255) ** (1 / 2.2)) for i in range(256)], "identity": [4 * i for i in range(256)]}
ACCURACY = lutcheck.load_accuracy(ROOT / "data" / "films" / "lut-model-accuracy.json")
LUTS = ROOT / "web" / "packages" / "ui" / "src" / "test" / "luts"
RAW = b"ORF" * 1000  # the test RAW's bytes do not matter to the fake camera


#: The EXIF white balance (WhiteBalance, LightSource) that the camera writes for setting 9: 0 Auto as the model data's
#: reading, 1 Manual, Tungsten (lut-check run 4, camera 2026-12-14).
WB_EXIF = {0: (0, 0), 1: (1, 3)}


def jpeg(colours: np.ndarray, wb: int = 0) -> bytes:
    """Return a Large JPEG of the test RAW whose model patches have the given colours (no lens bend), with the EXIF
    the camera writes at White Balance ``wb`` (setting 9)."""
    all_colours = np.full((len(LAYOUT.pos), 3), 128.0)
    all_colours[LAYOUT.model] = colours
    grid = np.zeros((LAYOUT.rows, LAYOUT.cols, 3))
    grid[LAYOUT.pos[:, 0], LAYOUT.pos[:, 1]] = all_colours
    out = io.BytesIO()
    image = np.kron(grid, np.ones((LAYOUT.patch, LAYOUT.patch, 1))).round().astype(np.uint8)
    Image.fromarray(image).save(out, "JPEG", quality=95, exif=wb_exif(wb))
    return out.getvalue()


def wb_exif(wb: int) -> Image.Exif:
    """Return the EXIF the camera writes at White Balance ``wb`` (setting 9), exposure compensation ±0."""
    exif = Image.Exif()
    ifd = exif.get_ifd(0x8769)
    ifd[0xA403], ifd[0x9208] = WB_EXIF[wb]
    ifd[0x9204] = 0.0
    return exif


def restamp(data: bytes, wb: int) -> bytes:
    """Return the JPEG ``data`` saved again with the EXIF of White Balance ``wb``."""
    out = io.BytesIO()
    with Image.open(io.BytesIO(data)) as image:
        image.save(out, "JPEG", quality=95, exif=wb_exif(wb))
    return out.getvalue()


def slot(art: int, name: str) -> lutcheck.Slot:
    """Fit a test LUT on the model data with the made-up tables (fast) and return it as a slot."""
    cube = lutfit.read_lut(name, (LUTS / name).read_text())[0]
    settings = lutfit.load_settings(ROOT / "data" / "films" / "lut-fit-settings.json")
    fit = lutfit.fit_lut(small_model(), TABLES, cube, settings, fast=True)
    return lutcheck.Slot(art, name.removesuffix(".cube"), fit, cube)


def small_model() -> dict:
    """Return the model data with every 32nd patch (for a fit in seconds)."""
    data = json.loads(json.dumps(MODEL))
    p = data["patches"]
    keep = range(0, len(p["kind"]), 32)
    data["patches"] = {key: [v for i in keep for v in p[key][3 * i : 3 * i + 3]] for key in ("u", "jpg")} | {
        key: [p[key][i] for i in keep] for key in ("kind", "weight")
    }
    return data


class LutCamera(fakecam.FakeCamera):
    """The made-up camera with a card folder, the menu and RAW Data Edit → ART BKT by keys.

    - MENU from live view (0x5100) gives the top menu (0x5701), and with Load Looks 0 the camera loads the pack and
      writes 1 (V lab, webcam-5). MENU in the menu stays there (camera run 3, 2026-12-14); a half press leaves it.
    - RIGHT, OK opens the full menu at its remembered tab and row (cursor bytes; row 255 the tab column); Playback Menu
      (tab 2) → Edit (row 2) → OK, Sel. Image → OK, the RAW menu → OK, RAW Data Edit's list at setting 527's row →
      ART BKT (row 3) → OK, Yes: 13 JPEGs with the EXIF white balance of setting 9 (``WB_EXIF``), one save every few
      link calls. The media-writing flag stays 0 (lut-check run 4, camera 2026-12-14; emulator, webcam-5). The run
      state (lutcheck.RUN_STATE) reads ACT 1 from the OK on ART BKT, K counts the saves and ACT goes 0 after the last
      (emulator, webcam-7); without ``state_seen`` it reads 0 all through, as runs 5 and 9 read it. Every screen is 0x5701 (V lab, webcam-5, 2026-12-14).
      It develops only with the look pack loaded, the test RAW on the card and Image quality LF (10 = 2).
    """

    def __init__(self, folder: Path, jpegs: Sequence[bytes]) -> None:
        super().__init__(writing_reads=4)
        self.top, self.jpegs = folder, list(jpegs)
        self.gui = 0x5100
        ids = [*lutcheck.DEVELOP, 82, 449, 22, 447]
        # the owner's camera before run 9: Image quality MN (10 = 5), Gradation Auto (159, 681 = 1), Noise Filter Standard
        start = {9: 0, 10: 5, 159: 1, 681: 1, 2: 170, 384: 2, 385: 1, 111: 100, 363: 1, 406: 1, 527: 1, 82: 0, 449: 1, 429: 1}
        self.settings = {i: [start.get(i, 0)] * 2 for i in ids}
        self.flash = {k: v[0] for k, v in self.settings.items()}
        self.keys: list[int] = []
        self.queue: list[tuple[str, bytes]] = []
        self.gap = 0
        self.loaded = False
        self.half_leaves, self.menu_leaves = True, False
        #: the menu: its level, the cursor bytes (tab, row; 255 the tab column) and a list's cursor
        self.level, self.right, self.menu_tab, self.menu_row, self.cursor = "", False, 0, 255, 0
        #: the ART BKT run's ACT and K (lutcheck.RUN_STATE)
        self.act, self.saves, self.state_seen = 0, 0, True
        #: Sel. Image: how many places before the last picture it shows; the RAWs developed, in order; restarts
        self.back, self.developed, self.number, self.restarts_done = 0, [], 2, 0
        self.picked = ""

    def restart(self) -> None:
        super().restart()
        self.restarts_done += 1
        self.gui = 0x5100
        self.card = {p.name: p.read_bytes() for p in (self.top / "DCIM").glob("*/*") if p.is_file()}

    def link(self) -> fakecam.FakeLink:
        self.connected = LutLink(self)
        return self.connected

    def key(self, code: int) -> None:
        """A key's release: the menu path to RAW Data Edit as the lab showed it (webcam-5, 2026-12-14)."""
        k = camprim.Key
        live = 0x5000 <= self.gui < 0x5700
        if code == k.SHUTTER_HALF:  # a half press leaves the menu (dry walk 1), unless not half_leaves
            if self.gui == 0x5701 and self.half_leaves:
                self.gui, self.level = 0x5100, ""
            return
        if live:
            if code == k.MENU:
                self.gui, self.level, self.right = 0x5701, "top", False  # a new GUI state: Load Looks 0 loads the pack
                if self.settings[lutcheck.LOAD_LOOKS][1] == 0 and (self.top / "EPM2LOOK.BIN").exists():
                    self.settings[lutcheck.LOAD_LOOKS] = [1, 1]
                    self.loaded = True
            return
        if self.gui != 0x5701:
            return
        if code == k.MENU:  # inside the menu MENU goes back a level (camera run 3), unless menu_leaves
            if self.menu_leaves:
                self.gui, self.level = 0x5100, ""
            return
        level = self.level
        if level == "top":
            if code == k.RIGHT:
                self.right = True
            elif code == k.OK and self.right:
                self.level = "full" if self.menu_row == 255 else "rows"
        elif level == "full":
            if code in (k.DOWN, k.UP):
                self.menu_tab = (self.menu_tab + (1 if code == k.DOWN else -1)) % 6
            elif code == k.RIGHT:
                self.level, self.menu_row = "rows", 0
        elif level == "rows":
            if code in (k.DOWN, k.UP):
                self.menu_row = max(0, min(5, self.menu_row + (1 if code == k.DOWN else -1)))
            elif code == k.LEFT:
                self.level, self.menu_row = "full", 255
            elif code == k.OK and (self.menu_tab, self.menu_row) == (2, 2):
                self.level = "edit"
        elif level == "edit" and code == k.OK:
            self.level, self.back = "picker", 0  # Sel. Image opens on the card's last picture (V lab, 2026-12-17)
        elif level == "picker" and code == k.LEFT:
            self.back += 1
        elif level == "picker" and code == k.OK:
            # the card's pictures in playback order: by folder, then file number; LEFT from the first wraps (V lab)
            order = sorted((p.parent.name, p.stem[-4:], p.name) for p in (self.top / "DCIM").glob("*/*"))
            name = order[-1 - self.back % len(order)][2] if order else ""
            if name.startswith("LUTC") and name.endswith(".ORF"):
                self.level, self.picked = "rawmenu", name
        elif level == "rawmenu" and code == k.OK:
            self.level, self.cursor = "rawlist", self.settings[lutcheck.RAW_CURSOR][1]
        elif level == "rawlist":
            if code in (k.DOWN, k.UP):
                self.cursor = max(0, min(4, self.cursor + (1 if code == k.DOWN else -1)))
            elif code == k.OK and self.cursor == 3:
                self.level, self.cursor = "yesno", 0
                self.act, self.saves = 1, 0
        elif level == "yesno" and code == k.OK and self.cursor == 0:
            self.level, self.cursor = "reset", 0
            if self.loaded and self.settings[10][1] == 2:
                wb = self.settings[9][1]
                jpegs = self.jpegs if wb == 0 else [restamp(data, wb) for data in self.jpegs]
                self.queue = [(f"PC14{n:04d}.JPG", data) for n, data in enumerate(jpegs, self.number)]
                self.number += len(self.queue)
                self.developed.append(self.picked)
                self.act = int(bool(self.queue))
        elif level == "reset":
            if code == k.DOWN:
                self.cursor = 1
            elif code == k.OK and self.cursor == 1:
                self.level = "picker"

    def step(self) -> None:
        super().step()
        if self.writing_left or not self.queue:
            return
        if self.gap:
            self.gap -= 1
            return
        name, data = self.queue.pop(0)
        self.card[name] = data
        self.saves += 1
        self.act = int(bool(self.queue))
        folder = self.top / "DCIM" / "101OLYMP"  # after LUTC9999 the camera opens a new folder (lab, webcam-5)
        folder.mkdir(exist_ok=True)
        (folder / name).write_bytes(data)
        self.gap = 3


class LutLink(fakecam.FakeLink):
    """A link that also hands the other keys' releases to the camera; live 1 on the USB screen starts shooting again
    (the camera operator, 2026-12-14)."""

    def peek(self, address: int, length: int) -> bytes:
        camera = self.camera
        if address == lutcheck.RUN_STATE and camlink.peek_allowed(address, length):
            self._alive()
            seen = camera.state_seen  # type: ignore[attr-defined]
            return bytes([camera.act, 2, camera.saves, 0] if seen else 4)  # type: ignore[attr-defined]
        if address in (lutcheck.MENU_TAB, lutcheck.MENU_ROW):
            self._alive()
            return bytes([camera.menu_tab if address == lutcheck.MENU_TAB else camera.menu_row])  # type: ignore[attr-defined]
        return super().peek(address, length)

    def live(self, parameter: int) -> int:
        answer = super().live(parameter)
        if parameter & 0xFF == 1 and self.camera.gui == 0x6005:  # type: ignore[attr-defined]
            self.camera.gui = 0x5100  # type: ignore[attr-defined]
        return answer

    def shell(self, line: str) -> str:
        words = line.split()
        if words[:3] == ["ui", "key", "skey"] and words[4] == "1":
            self._alive()
            self.log.append(("shell", line))
            self.camera.key(int(words[3]))  # type: ignore[attr-defined]
            return ""
        return super().shell(line)


class FakeCard:
    """The camera's card as a folder; on this computer only while the camera is in Storage."""

    def __init__(self, folder: Path, camera: LutCamera | None = None, pack: bytes | None = b"OWNER") -> None:
        self.top, self.camera, self.mounted, self.mounts = folder, camera, False, 0
        (folder / "DCIM" / "100OLYMP").mkdir(parents=True)
        (folder / "DCIM" / "100OLYMP" / "P1010001.JPG").write_bytes(b"\xff" * 64)
        if pack is not None:
            (folder / "EPM2LOOK.BIN").write_bytes(pack)

    def present(self) -> bool:
        return self.camera is None or self.camera.usb == "storage"

    def mount(self) -> Path:
        if not self.present():
            raise lutcheck.CheckError("/dev/disk10s1 did not mount")
        self.mounted, self.mounts = True, self.mounts + 1
        return self.top

    def unmount(self) -> None:
        self.mounted = False

    def files(self) -> dict[str, bytes]:
        """Every file and folder of the card (a folder as b"<folder>")."""
        return {p.relative_to(self.top).as_posix(): p.read_bytes() if p.is_file() else b"<folder>" for p in self.top.rglob("*")}


def lookfile_count(data: bytes) -> int:
    """The number of film simulations in a look pack."""
    from epm2mod.looks import lookfile

    return len(lookfile.unpack(data))


class Clock:
    """A made-up clock that each wait moves."""

    def __init__(self) -> None:
        self.now = 0.0

    def wait(self, seconds: float) -> None:
        self.now += seconds

    def __call__(self) -> float:
        return self.now


class CameraCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.slots = [slot(1, "velvia-like.cube"), slot(2, "dimmed-white.cube")]
        natural = np.array(MODEL["patches"]["jpg"], float).reshape(-1, 3)
        cls.natural = jpeg(natural)
        cls.predicted = [lutcheck.predict(s.fit, MODEL, TABLES) for s in cls.slots]
        filler = [cls.natural] * (lutcheck.JPEGS - 1 - len(cls.slots))
        cls.jpegs = [cls.natural, *(jpeg(p) for p in cls.predicted), *filler]

    def check(
        self,
        card: FakeCard,
        camera: LutCamera,
        backup: Path,
        storage: lutcheck.Storage | None = None,
        walk: bool = False,
        raws: Sequence[bytes] = (RAW,),
    ) -> tuple[list[bytes], list[str]]:
        """Run the check over the made-up cable; return the JPEGs and what the check said."""
        said: list[str] = []
        clock = Clock()

        def cam_of(link: camlink.Transport) -> camrecipes.Cam:
            return camrecipes.Cam(link, said.append, clock.wait, clock)

        got = lutcheck.run(
            card,
            storage or lutcheck.DirectStorage(camera.open, cam_of),
            camera.open,
            None if walk else lutcheck.pack(self.slots),
            raws,
            backup,
            said.append,
            clock.wait,
            clock,
            lutcheck.walk if walk else None,
        )
        return got, said

    def setup(self, tmp: str, **kw: object) -> tuple[FakeCard, LutCamera]:
        folder = Path(tmp) / "card"
        folder.mkdir()
        camera = LutCamera(folder, self.jpegs, **kw)  # type: ignore[arg-type]
        card = FakeCard(folder, camera)
        return card, camera

    def test_the_check_develops_over_the_cable_with_no_hands_and_leaves_camera_and_card_as_they_were(self) -> None:
        # the develop's White Balance is the reading's Auto: at 1 (Tungsten) the Natural JPEG was dE 19 off, lut-check run 4
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            before, settings = card.files(), {k: list(v) for k, v in camera.settings.items()}
            got, said = self.check(card, camera, Path(tmp) / "backup")
            self.assertEqual(card.files(), before)  # the JPEGs and the RAW are gone; the owner's pack is back
        result = lutcheck.score(got, self.slots, LAYOUT, MODEL, TABLES, ACCURACY)
        self.assertTrue(result.passed, result)
        self.assertTrue(got == self.jpegs)  # not assertEqual: a diff of the JPEGs' bytes takes minutes
        self.assertEqual(camera.usb, "storage")  # it ends in the USB mode it started in
        settings[449] = [0, 0]  # the owner's pack loads again at the camera's next screen
        self.assertEqual(camera.settings, settings)
        self.assertTrue(any(line.startswith("develop: OK: ART BKT (Yes / No) → GUI 0x5701") for line in said), said)
        self.assertIn("develop: the ART BKT run reads ACT 1, K 0", said)
        self.assertIn("develop: save 13 done at", " ".join(said))
        self.assertIn("develop: 13 new JPEGs on the card", said)

    def test_several_raws_develop_in_one_session_with_two_restarts_newest_first(self) -> None:
        # camera task 042 (2026-12-17): one restart pair per RAW cost about 22 restarts for ten RAWs on the owner's Mac
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            before, settings = card.files(), {k: list(v) for k, v in camera.settings.items()}
            got, said = self.check(card, camera, Path(tmp) / "backup", raws=(RAW, RAW, RAW))
            self.assertEqual(card.files(), before)  # the three RAWs and 39 JPEGs gone; the owner's pack back
        self.assertEqual(camera.developed, ["LUTC9999.ORF", "LUTC9998.ORF", "LUTC9997.ORF"])
        self.assertTrue(got == self.jpegs * 3)
        self.assertEqual(camera.restarts_done, 2)  # Storage to MTP, MTP to Storage
        settings[449] = [0, 0]
        self.assertEqual((camera.usb, camera.settings), ("storage", settings))  # USB Mode and Keep Warm Color back
        self.assertIn("develop 3 of 3: 13 new JPEGs on the card", said)
        lefts = [line for line in said if "the picture before" in line]
        self.assertEqual(len(lefts), 14 + 28)  # the second steps past 1 RAW and 13 JPEGs, the third past 2 and 26

    def test_the_develop_has_keep_warm_color_off_and_the_owners_value_comes_back(self) -> None:
        # with Keep Warm Color On, WB Auto developed site scene 1 6 dE warmer (fuji-films NOTES.md §9)
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            seen: list[int] = []
            key = camera.key

            def watch(code: int) -> None:
                seen.append(camera.settings[429][1])
                key(code)

            camera.key = watch  # type: ignore[method-assign]
            self.check(card, camera, Path(tmp) / "backup")
        self.assertIn(0, seen)
        self.assertEqual(camera.settings[429], [1, 1])

    def test_a_card_folder_with_a_picture_numbered_like_ours_is_refused_before_anything_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            (Path(tmp) / "card" / "DCIM" / "100OLYMP" / "P1019998.JPG").write_bytes(b"\xff")
            before = card.files()
            with self.assertRaises(lutcheck.CheckError) as caught:
                self.check(card, camera, Path(tmp) / "backup", raws=(RAW, RAW))
            self.assertEqual(card.files(), before)
        self.assertIn("numbered 9998 or higher", str(caught.exception))
        self.assertEqual(camera.restarts_done, 0)

    def test_a_run_state_of_0_at_yes_no_stops_before_yes_and_puts_everything_back(self) -> None:
        # lut-check runs 5 and 9 (2026-12-14) read ACT 0 at Yes / No; run 9 then pressed on blind and the shell died
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            camera.state_seen = False
            before, settings = card.files(), {k: list(v) for k, v in camera.settings.items()}
            with self.assertRaises(lutcheck.CheckError) as caught:
                self.check(card, camera, Path(tmp) / "backup")
            self.assertEqual(card.files(), before)
        self.assertIn("did not start an ART BKT run", str(caught.exception))
        self.assertEqual(camera.queue, [])  # Yes was not pressed: nothing developed
        settings[449] = [0, 0]
        self.assertEqual((camera.usb, camera.settings), ("storage", settings))

    def test_the_develop_has_the_readings_quality_gradation_and_noise_filter_and_the_owners_come_back(self) -> None:
        # lut-check run 3: at Image quality Medium the develop gave 2560 × 1920 JPEGs; run 9: at Gradation Auto the
        # Natural JPEG was 4.34 off the reading; the reading's JPEG is LF, Gradation Normal, Noise Filter Off
        ids = (10, 159, 681, 105, 314, 143)
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            owner = {i: list(camera.settings[i]) for i in ids}
            seen: list[dict[int, int]] = []
            key = camera.key

            def watch(code: int) -> None:
                seen.append({i: camera.settings[i][1] for i in ids})
                key(code)

            camera.key = watch  # type: ignore[method-assign]
            self.check(card, camera, Path(tmp) / "backup")
        self.assertIn({10: 2, 159: 0, 681: 0, 105: 0, 314: 0, 143: -2}, seen)  # at the develop's keys
        self.assertEqual({i: camera.settings[i] for i in ids}, owner)  # the camera's own values back
        self.assertEqual(owner[10], [5, 5])  # MN, the owner's value: the allow-list lets it be written back

    def test_the_dry_walk_passes_every_screen_with_no_development_and_no_setting_written(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            before, settings = card.files(), {k: list(v) for k, v in camera.settings.items()}
            got, said = self.check(card, camera, Path(tmp) / "backup", walk=True)
            self.assertEqual(card.files(), before)
        self.assertEqual(got, [])
        self.assertEqual(camera.settings, settings)  # USB Mode back; Load Looks and every develop setting untouched
        self.assertFalse(camera.loaded)
        steps = [line.split(" → ")[0] for line in said if line.startswith("walk: ") and " → GUI " in line]
        self.assertEqual(steps[0], "walk: MENU: the menu")
        self.assertEqual(steps[-1], "walk: OK: ART BKT (Yes / No)")
        self.assertIn("walk: DOWN 2: from row 1 to ART BKT", steps)  # RAW Data Edit's list opened at its row 1 (527)
        self.assertIn("walk: leave the menu without Yes: the half press gave 0x5100", said)

    def test_the_check_puts_the_menu_place_back_where_it_found_it(self) -> None:
        # e2e run 2 rerun: the walk to RAW Data Edit leaves the full menu at the Playback Menu's Edit, where the
        # camera's owner would find it next; the check puts back the place it read at the start
        for walk in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                card, camera = self.setup(tmp)
                camera.menu_tab, camera.menu_row = 1, 4
                _, said = self.check(card, camera, Path(tmp) / "backup", walk=walk)
            self.assertIn("menu tab 2 row 2", " ".join(said))  # the walk moved it to the Playback Menu's Edit
            self.assertEqual((camera.menu_tab, camera.menu_row), (1, 4), walk)
            self.assertIn(f"{'walk' if walk else 'develop'}: menu place back to tab 1, row 4", said)

    def test_when_the_half_press_does_not_leave_the_menu_menu_is_pressed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            camera.half_leaves, camera.menu_leaves = False, True
            got, said = self.check(card, camera, Path(tmp) / "backup")
        self.assertEqual(len(got), lutcheck.JPEGS)
        self.assertIn("develop: leave the menu: MENU gave 0x5100", said)

    def test_the_menu_path_starts_from_any_remembered_tab_and_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            camera.menu_tab, camera.menu_row = 4, 3  # the full menu opens on Custom Menu's row 3
            got, said = self.check(card, camera, Path(tmp) / "backup", walk=True)
        self.assertIn("LEFT: the tab column", " ".join(said))
        self.assertIn("menu tab 2 row 2", " ".join(said))  # the walk reached the Playback Menu's Edit
        self.assertEqual((camera.menu_tab, camera.menu_row), (4, 3))  # and the place went back after it

    def test_a_develop_that_writes_no_jpeg_stops_the_check_and_cleans_up(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            camera.jpegs = []
            before = card.files()
            with self.assertRaises(lutcheck.CheckError) as caught:
                self.check(card, camera, Path(tmp) / "backup")
            self.assertEqual(card.files(), before)
        self.assertIn("stopped after 0 of 13 saves", str(caught.exception))
        self.assertEqual((camera.usb, camera.settings[10]), ("storage", [5, 5]))

    def test_a_run_that_stops_early_presses_no_key_on_its_screen(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            camera.jpegs = camera.jpegs[:5]  # the run stops after frame 5 (a full card, ...)
            keys: list[int] = []
            key = camera.key

            def watch(code: int) -> None:
                keys.append(code)
                key(code)

            camera.key = watch  # type: ignore[method-assign]
            with self.assertRaises(lutcheck.CheckError) as caught:
                self.check(card, camera, Path(tmp) / "backup")
        self.assertIn("stopped after 5 of 13 saves", str(caught.exception))
        yes = len(keys) - 1 - keys[::-1].index(camprim.Key.OK)  # the last OK is Yes
        self.assertNotIn(camprim.Key.DOWN, keys[yes + 1 :])  # no DOWN: No after the stop

    def test_ctrl_c_during_the_develop_puts_the_camera_and_card_back(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            before = card.files()
            key = camera.key

            def ctrl_c(code: int) -> None:
                if code == camprim.Key.DOWN:
                    raise KeyboardInterrupt
                key(code)

            camera.key = ctrl_c  # type: ignore[method-assign]
            with self.assertRaises(KeyboardInterrupt):
                self.check(card, camera, Path(tmp) / "backup")
            self.assertEqual(card.files(), before)
        self.assertEqual((camera.usb, camera.settings[10], camera.settings[111]), ("storage", [5, 5], [100, 100]))

    def test_a_camera_not_in_storage_is_refused_before_anything_is_written(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            camera.usb = "mtp"
            before = card.files()
            with self.assertRaises(lutcheck.CheckError) as caught:
                self.check(card, camera, Path(tmp) / "backup")
            self.assertEqual(card.files(), before)
        self.assertIn("USB mode Storage", str(caught.exception))

    def test_on_macos_the_storage_steps_go_through_the_cable_helper(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card, camera = self.setup(tmp)
            before = card.files()
            requests = Path(tmp) / "usb-live"
            (requests / "in").mkdir(parents=True)
            (requests / "out").mkdir()
            seen: list[str] = []
            clock = Clock()

            def helper(_: float) -> None:  # serve.sh: run each request with the program's own functions
                for probe in sorted((requests / "in").glob("*.probe")):
                    words = probe.read_text().split()
                    seen.append(" ".join(words))
                    probe.unlink()
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out):
                        status = SHELL_TOOL.main(
                            words[1:], camera.open, lambda link: camrecipes.Cam(link, lambda _: None, clock.wait, clock)
                        )
                    (requests / "out" / f"{probe.stem}.log").write_text(out.getvalue() + f"exit {status}\n")

            storage = lutcheck.RequestStorage(requests / "in", requests / "out", "tools/lut_camera_shell.py", "buildtest", helper)
            got, _ = self.check(card, camera, Path(tmp) / "backup", storage)
            self.assertEqual(card.files(), before)
        self.assertEqual(len(got), lutcheck.JPEGS)
        self.assertEqual(seen, ["tools/lut_camera_shell.py to-mtp", "tools/lut_camera_shell.py finish --reload 0:0"])
        self.assertEqual(camera.usb, "storage")

    def test_the_root_tool_runs_its_own_set_up_and_says_why_it_stops(self) -> None:
        # the default path loads the allow-list and opens Storage; with no camera it stops with exit 1 and a reason
        err = io.StringIO()
        with contextlib.redirect_stderr(err), mock.patch.object(
            lutcheck.camlink, "connect", side_effect=lutcheck.UnavailableError("no camera 07b4:012e on USB")
        ):
            self.assertEqual(SHELL_TOOL.main(["finish", "0:0"]), 1)
        self.assertIn("no camera 07b4:012e", err.getvalue())

    def test_the_command_wires_the_run_on_each_platform_and_scores_its_jpegs(self) -> None:
        from epm2mod import cli

        seen: list[tuple[str, str]] = []

        def run(card, storage, connect, look_pack, raw, backup, say, session):  # type: ignore[no-untyped-def]
            seen.append((type(card).__name__, type(storage).__name__))
            self.assertEqual(lookfile_count(look_pack), len(self.slots))
            return list(self.jpegs)

        inputs = (None, None, MODEL, TABLES)
        with tempfile.TemporaryDirectory() as tmp:
            for platform in ("linux", "darwin"):
                out, err = io.StringIO(), io.StringIO()
                with mock.patch.object(lutcheck, "run", run), mock.patch.object(cli, "_lut_inputs", return_value=inputs), \
                        mock.patch.object(cli.sys, "platform", platform), mock.patch.object(lutcheck, "test_slots", return_value=self.slots), \
                        contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):  # fmt: skip
                    status = cli.main(["--project", str(ROOT), "lut", "camera-check", "--json", "--requests", tmp])
                self.assertEqual(status, 0, err.getvalue())
                self.assertTrue(json.loads(out.getvalue())["passed"])
                kept = err.getvalue().split("the JPEGs are in ")[1].split(":")[0]
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(cli, "_lut_inputs", return_value=inputs), mock.patch.object(lutcheck, "test_slots", return_value=self.slots), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):  # fmt: skip
                self.assertEqual(cli.main(["--project", str(ROOT), "lut", "camera-check", "--score", kept]), 0, err.getvalue())
            shutil.rmtree(kept)
        self.assertEqual(seen, [("UdisksCard", "DirectStorage"), ("DiskutilCard", "RequestStorage")])

    def test_camera_develop_writes_each_raws_13_jpegs_to_a_folder_of_its_name_on_each_platform(self) -> None:
        from epm2mod import cli

        seen: list[tuple[str, str, int, bytes]] = []

        def run(card, storage, connect, look_pack, raws, backup, say):  # type: ignore[no-untyped-def]
            seen.append((type(card).__name__, type(storage).__name__, len(raws), look_pack))
            return [bytes([n]) for n in range(lutcheck.JPEGS * len(raws))]

        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp)
            (top / "A.ORF").write_bytes(RAW)
            (top / "B.ORF").write_bytes(RAW)
            (top / "EPM2LOOK.BIN").write_bytes(b"PACK")
            for platform in ("linux", "darwin"):
                out, err = io.StringIO(), io.StringIO()
                with mock.patch.object(lutcheck, "run", run), mock.patch.object(cli.sys, "platform", platform), \
                        contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):  # fmt: skip
                    status = cli.main(["--project", str(ROOT), "camera", "develop", "--pack", str(top / "EPM2LOOK.BIN"),
                                       "--out", str(top / "out"), "--requests", tmp, str(top / "A.ORF"), str(top / "B.ORF")])
                self.assertEqual(status, 0, err.getvalue())
            self.assertEqual(sorted(p.name for p in (top / "out" / "B").iterdir())[-1], "12.JPG")
            self.assertEqual((top / "out" / "B" / "00.JPG").read_bytes(), bytes([13]))
        self.assertEqual(seen, [("UdisksCard", "DirectStorage", 2, b"PACK"), ("DiskutilCard", "RequestStorage", 2, b"PACK")])

    def test_a_run_that_stops_still_writes_its_log_lines(self) -> None:
        # lut-check over the cable runs 1 and 2 (2026-12-14) stopped with exit 6 and wrote no --log line
        from epm2mod import cli

        def run(*_: object, **__: object) -> list[bytes]:
            raise lutcheck.CheckError("walk: OK: Edit: the camera shows GUI state 0x6005")

        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "camera.log"
            with mock.patch.object(lutcheck, "run", run), mock.patch.object(cli, "_lut_inputs", return_value=(None, None, MODEL, TABLES)), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):  # fmt: skip
                status = cli.main(["--project", str(ROOT), "lut", "camera-check", "--log", str(log)])
            lines = log.read_text().splitlines()
        self.assertEqual(status, 6)
        self.assertEqual(len(lines), len(lutcheck.CHECKED_MODULES))
        self.assertRegex(lines[0], r"^Tested: cli/src/epm2mod/camlink\.py [0-9a-f]{64} FAIL commit \w+: stopped: walk: OK: Edit")

    def test_jpegs_that_stop_the_score_still_write_their_log_lines(self) -> None:
        # lut-check run 4 (2026-12-14) stopped at the Natural check after the develop and wrote no --log line
        from epm2mod import cli

        with tempfile.TemporaryDirectory() as tmp:
            kept, log = Path(tmp) / "kept", Path(tmp) / "camera.log"
            lutcheck.save_jpegs([restamp(self.jpegs[0], 1), *self.jpegs[1:]], kept)
            with mock.patch.object(cli, "_lut_inputs", return_value=(None, None, MODEL, TABLES)), \
                    mock.patch.object(lutcheck, "test_slots", return_value=self.slots), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):  # fmt: skip
                status = cli.main(["--project", str(ROOT), "lut", "camera-check", "--score", str(kept), "--log", str(log)])
            lines = log.read_text().splitlines()
        self.assertEqual(status, 6)
        self.assertEqual(len(lines), len(lutcheck.CHECKED_MODULES))
        self.assertIn("FAIL", lines[0])
        self.assertIn("WhiteBalance 1 (the reading's 0), LightSource 3 (the reading's 0)", lines[0])

    def test_the_run_state_is_the_built_art_bkt_specs_act_ph_and_k(self) -> None:
        # runs 5 and 9 peeked the older spec's ACT (0x7EBB2CC8), which webcam-5 and webcam-7 do not build
        specs = json.loads((ROOT / "data" / "builds" / "webcam-5.json").read_text())["specs"]
        (spec,) = [s for s in specs if "raw-edit-art-bkt" in s]
        symbols = json.loads((ROOT / spec).read_text())["_symbols"]
        uncached = [int(symbols[n], 16) + 0x40000000 for n in ("ACT", "PH", "K")]
        self.assertEqual(uncached, [lutcheck.RUN_STATE + i for i in range(3)])

    def test_the_camera_card_on_macos_is_found_by_dcim_and_the_camera_disk_not_by_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            volumes = Path(tmp)
            for name in ("Extreme SSD", "UNTITLED", "NO DCIM"):
                (volumes / name).mkdir()
            (volumes / "Extreme SSD" / "DCIM").mkdir()
            (volumes / "UNTITLED" / "DCIM").mkdir()
            disks = {
                str(volumes / "Extreme SSD"): {"MediaName": "Extreme SSD", "DeviceNode": "/dev/disk5s1"},
                # as diskutil answered on the camera (2026-12-13): the partition has no media name, its disk does
                str(volumes / "UNTITLED"): {"MediaName": "", "DeviceNode": "/dev/disk7s1", "ParentWholeDisk": "disk7"},
                "disk7": {"MediaName": "E-PM2", "IORegistryEntryName": "OLYMPUS E-PM2 Media"},
                "/dev/disk7s1": {"MountPoint": str(volumes / "UNTITLED")},
            }
            card = lutcheck.DiskutilCard(lambda target: disks.get(target, {}), volumes)
            self.assertEqual(card._find(), "/dev/disk7s1")
            disks["disk7"] = {"MediaName": "Generic SD", "IORegistryEntryName": "Generic SD Media"}
            with self.assertRaises(lutcheck.CheckError):
                lutcheck.DiskutilCard(lambda target: disks.get(target, {}), volumes)._find()

    def test_a_region_off_the_model_fails_and_is_named(self) -> None:
        off = self.predicted[0].copy()
        off[:, 0] = np.clip(off[:, 0] + 25, 0, 255)  # the camera's reds come out stronger than the model's
        jpegs = [self.natural, jpeg(off), *self.jpegs[2:]]
        result = lutcheck.score(jpegs, self.slots, LAYOUT, MODEL, TABLES, ACCURACY)
        self.assertFalse(result.passed)
        self.assertIn("All colors", result.slots[0].failed)
        self.assertEqual(result.slots[1].failed, ())

    def test_another_white_balance_stops_the_check(self) -> None:
        natural = np.array(MODEL["patches"]["jpg"], float).reshape(-1, 3) * [1.08, 1.0, 0.9]
        with self.assertRaises(lutcheck.CheckError):
            lutcheck.score([jpeg(np.clip(natural, 0, 255)), *self.jpegs[1:]], self.slots, LAYOUT, MODEL, TABLES, ACCURACY)

    def test_the_committed_test_fits_make_a_pack_of_12(self) -> None:
        slots = lutcheck.test_slots(LUTS, ROOT / "data" / "films" / "lut-check")
        self.assertEqual([s.art for s in slots], list(range(1, 13)))
        data = lutcheck.pack(slots)
        self.assertLessEqual(len(data), 0x10000)  # a pack of 12 film simulations
        self.assertTrue(all(len(s.name.encode()) <= 16 for s in slots))

    def test_the_evidence_lines_name_each_file_with_its_sha256(self) -> None:
        files = [(p.relative_to(ROOT).as_posix(), p) for p in lutcheck.checked_files()]
        lines = lutcheck.evidence(files, True, "commit abc1234")
        self.assertEqual(len(lines), len(lutcheck.CHECKED_MODULES))
        self.assertRegex(lines[0], r"^Tested: cli/src/epm2mod/camlink\.py [0-9a-f]{64} PASS commit abc1234$")


class LoadJpegs(unittest.TestCase):
    def test_the_camera_s_own_names_load_in_the_order_they_were_saved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for k in (13, 1, 10, 2):
                (folder / f"PC14{k:04d}.JPG").write_bytes(bytes([k]))
            (folder / "SHA256SUMS").write_text("")
            self.assertEqual(lutcheck.load_jpegs(folder), [b"\x01", b"\x02", b"\x0a", b"\x0d"])

    def test_the_names_save_jpegs_writes_load_natural_first(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = [bytes([k]) for k in range(lutcheck.JPEGS)]
            lutcheck.save_jpegs(data, Path(tmp))
            self.assertEqual(lutcheck.load_jpegs(Path(tmp)), data)


class ModelRefit(unittest.TestCase):
    def test_the_model_refitted_to_a_camera_check_comes_closer_to_the_camera(self) -> None:
        slots = [slot(1, "velvia-like.cube")]
        camera = {**MODEL, "satPerGain": MODEL["satPerGain"] * 1.08}
        natural = jpeg(np.array(MODEL["patches"]["jpg"], float).reshape(-1, 3))
        shot = [jpeg(lutcheck.predict(s.fit, camera, TABLES)) for s in slots]
        jpegs = [natural, *shot, *[natural] * (lutcheck.JPEGS - 1 - len(shot))]
        with tempfile.TemporaryDirectory() as tmp:
            lutcheck.save_jpegs(jpegs, Path(tmp))
            jpegs = lutcheck.load_jpegs(Path(tmp))
        before = lutcheck.camera_error(jpegs, slots, LAYOUT, MODEL, TABLES)
        refitted = lutcheck.refit_model(jpegs, slots, LAYOUT, MODEL, TABLES, rounds=4)
        after = lutcheck.camera_error(jpegs, slots, LAYOUT, refitted, TABLES)
        self.assertLess(after["all"], 0.6 * before["all"], (before, after))  # JPEG rounding leaves about 0.4
        self.assertAlmostEqual(refitted["satPerGain"] / MODEL["satPerGain"], 1.08, delta=0.03)


if __name__ == "__main__":
    unittest.main()


class UdisksCardFindTest(unittest.TestCase):
    """The card finder asks lsblk for the tree (partitions as the disk's children), as the camera's disk is listed."""

    def test_find_asks_for_the_tree_and_returns_the_camera_partition(self) -> None:
        tree = {
            "blockdevices": [
                {"name": "nvme0n1", "path": "/dev/nvme0n1", "fstype": None, "vendor": None, "model": "WD"},
                {
                    "name": "sda",
                    "path": "/dev/sda",
                    "fstype": None,
                    "vendor": "OLYMPUS ",
                    "model": "E-PM2",
                    "children": [{"name": "sda1", "path": "/dev/sda1", "fstype": "exfat"}],
                },
            ]
        }
        seen: list[list[str]] = []

        def run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
            seen.append(args)
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps(tree))

        with mock.patch("subprocess.run", run):
            self.assertEqual(lutcheck.UdisksCard()._find(), "/dev/sda1")
        self.assertIn("--tree", seen[0])
        self.assertIn("NAME", seen[0][seen[0].index("-o") + 1].split(","))
