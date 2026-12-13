"""``epm2mod lut camera-check`` against a fake camera: the look pack goes over the cable, the development's JPEGs come
back, and a region of a slot that the camera renders off the model fails and is named.

The fake camera passes every shell line through the real guard. It keeps the settings, takes the look pack through
the session's write check, lists the card through PTP and writes 13 JPEGs of the test RAW when the ART BKT development
is confirmed: Natural as the model data's reading, then each slot as the model predicts it (the made-up camera of the
tests: made-up tone tables).

    uv run python -m unittest discover -s cli/tests -p test_lutcheck.py
"""

import io
import json
import tempfile
import unittest
from pathlib import Path
from collections.abc import Sequence

import numpy as np
import support
from PIL import Image

from epm2mod import camlink, camrecipes, camscript, camshell, lutcheck, lutfit, testraw

ROOT = support.ROOT
ALLOW = camshell.AllowList.load(json.loads((ROOT / "data" / "cam" / "allow.json").read_text()))
LAYOUT = testraw.load_layout(ROOT / "data" / "films" / "pb130001-layout.json")
MODEL = json.loads((ROOT / "data" / "films" / "lut-model.json").read_text())
TABLES = {"base": [round(1023 * (i / 255) ** (1 / 2.2)) for i in range(256)], "identity": [4 * i for i in range(256)]}
ACCURACY = lutcheck.load_accuracy(ROOT / "data" / "films" / "lut-model-accuracy.json")
LUTS = ROOT / "web" / "packages" / "ui" / "src" / "test" / "luts"
FORM = camscript.Format.load(json.loads((ROOT / "data" / "cam" / "script.json").read_text()))
SOURCE = (ROOT / "data" / "cam" / "lut-camera-check.src").read_text()
RAW = b"ORF" * 1000  # the test RAW's bytes do not matter to the fake camera


def NO_WAIT(_: float) -> None:
    """Wait for nothing."""


def jpeg(colours: np.ndarray) -> bytes:
    """Return a Large JPEG of the test RAW whose model patches have the given colours (no lens bend)."""
    all_colours = np.full((len(LAYOUT.pos), 3), 128.0)
    all_colours[LAYOUT.model] = colours
    grid = np.zeros((LAYOUT.rows, LAYOUT.cols, 3))
    grid[LAYOUT.pos[:, 0], LAYOUT.pos[:, 1]] = all_colours
    out = io.BytesIO()
    image = np.kron(grid, np.ones((LAYOUT.patch, LAYOUT.patch, 1))).round().astype(np.uint8)
    Image.fromarray(image).save(out, "JPEG", quality=95)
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


class FakeCard:
    """The camera's card as a folder; ``mounted`` says whether this computer holds it now."""

    def __init__(self, folder: Path, pack: bytes | None = b"OWNER", script: bytes | None = b"OWNER SCRIPT") -> None:
        self.top, self.mounted, self.mounts = folder, False, 0
        #: After the first mount, how many more tries fail (the camera keeps the card), or None for never back.
        self.away: int | None = 0
        #: False while the camera's disk is not connected (the cable pulled, or the camera off).
        self.connected = True
        (folder / "DCIM" / "100OLYMP").mkdir(parents=True)
        (folder / "DCIM" / "100OLYMP" / "P1010001.JPG").write_bytes(b"\xff" * 64)
        if pack is not None:
            (folder / "EPM2LOOK.BIN").write_bytes(pack)
        if script is not None:
            (folder / "EPM2CMD.BIN").write_bytes(script)

    def mount(self) -> Path:
        if not self.connected:
            raise lutcheck.CheckError("/dev/disk10s1 did not mount")
        if self.mounts and (self.away is None or self.away > 0):
            if self.away is not None:
                self.away -= 1
            raise lutcheck.CheckError("/dev/disk10s1 did not mount")
        self.mounted, self.mounts = True, self.mounts + 1
        return self.top

    def unmount(self) -> None:
        self.mounted = False

    def present(self) -> bool:
        return self.connected

    def files(self) -> dict[str, bytes]:
        return {p.relative_to(self.top).as_posix(): p.read_bytes() for p in self.top.rglob("*") if p.is_file()}


class FakeCamera:
    """A ``camlink.Transport`` over Storage: settings, and the card runner. ``hands`` is the person of the power cycle:
    its first wait pulls the cable, its second starts the camera and plugs the cable back in. At that start, when the
    runner's row is stored armed (2) and the card holds the script and the test RAW, the run writes the 13 JPEGs of a
    development into the card's picture folder. ``starts`` False: the runner never starts. The disk comes back only
    with USB Mode Storage (0); otherwise the camera would show its selection screen."""

    def __init__(self, card: FakeCard, jpegs: Sequence[bytes], starts: bool = True) -> None:
        self.guard = camshell.Guard(ALLOW)
        self.card, self.jpegs, self.starts = card, list(jpegs), starts
        self.lines: list[str] = []
        self.settings: dict[int, int] = {449: 1, 448: 1, 447: 0, 9: 0, 43: 8, 82: 255, 111: 100}  # 43: left in a movie mode
        self.closed = self.waits = 0
        #: The Olympus product ids on USB.
        self.usb = {camlink.STORAGE_PRODUCT}

    def hands(self, _: float) -> None:
        self.waits += 1
        if self.waits == 1:
            assert not self.card.mounted, "the cable is pulled only with the card unmounted"
            self.usb, self.card.connected = set(), False
        elif self.waits == 2:
            files = self.card.files()
            still = 3 <= self.settings[43] <= 6  # the runner starts only in still-shooting live view
            if self.settings[448] == 2 and still and self.starts and {"EPM2CMD.BIN", "DCIM/100OLYMP/LUTC9999.ORF"} <= set(files):
                self.settings[448] = 1
                for k, data in enumerate(self.jpegs):
                    (self.card.top / "DCIM" / "100OLYMP" / f"PC13{k + 2:04d}.JPG").write_bytes(data)
            self.usb = {camlink.STORAGE_PRODUCT} if self.settings[82] == 0 else set()
        elif self.waits == 3:
            self.card.connected = bool(self.usb)

    def peek(self, address: int, length: int) -> bytes:
        return bytes(length)

    def live(self, parameter: int) -> int:
        raise AssertionError("the check opens no live view")

    def replug(self, _: float) -> None:
        self.card.connected = True

    def has_op(self, code: int) -> bool:
        return True

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        return camlink.NOT_SUPPORTED, b""

    def write(self, code: int, params: Sequence[int]) -> int:
        raise AssertionError("the check writes the card as files, never over PTP")

    def events(self) -> tuple[bytes, list[int]]:
        return b"", []

    def close(self) -> None:
        self.closed += 1

    def shell(self, line: str) -> str:
        why = self.guard.check(line)
        if why:
            raise PermissionError(why)
        self.lines.append(line)
        words = line.split()
        if words[:2] in (["app", "Set_CameraInfo"], ["app", "Set_CameraUserInfo"]):
            self.settings[int(words[2])] = int(words[3])
            answer = f"value:{words[3]}\n"
        elif words[:2] in (["app", "Get_CameraInfo"], ["app", "Get_CameraUserInfo"]):
            answer = f"value:{self.settings.get(int(words[2]), 0)}\n"
        else:
            answer = ""
        self.guard.learn(line, answer)
        return answer


def cam_of(link: camlink.Transport) -> camrecipes.Cam:
    return camrecipes.Cam(link, say=lambda _: None, wait=lambda _: None)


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
        self, card: FakeCard, camera: FakeCamera, backup: Path, shell: lutcheck.Shell | None = None
    ) -> tuple[list[bytes], list[str]]:
        """Run the check with the fake person's hands; return the JPEGs and what the check said."""
        said: list[str] = []
        script = lutcheck.card_script(SOURCE, "usb-tools-6", 0x1234, FORM)
        got = lutcheck.run(
            card,
            shell or lutcheck.DirectShell(lambda: camera, cam_of),
            lutcheck.pack(self.slots),
            script,
            RAW,
            backup,
            lambda c: lutcheck.prompt_power_cycle(c, lambda: camera.usb, said.append, camera.hands),
            NO_WAIT,
            said.append,
        )
        return got, said

    def test_a_camera_that_renders_as_the_model_passes_and_the_card_is_left_as_it_was(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card = FakeCard(Path(tmp) / "card")
            before = card.files()
            camera = FakeCamera(card, self.jpegs)
            backup = Path(tmp) / "backup"
            got, said = self.check(card, camera, backup)
            self.assertEqual((backup / "EPM2CMD.BIN").read_bytes(), b"OWNER SCRIPT")
            self.assertEqual(card.files(), before)  # the JPEGs, the RAW and the script are gone; the old files are back
        self.assertEqual(len(got), lutcheck.JPEGS)
        result = lutcheck.score(got, self.slots, LAYOUT, MODEL, TABLES, ACCURACY)
        self.assertTrue(result.passed, result)
        self.assertLess(result.natural, 0.5)
        self.assertEqual(said[1], lutcheck.POWER_CYCLE)
        self.assertIn("app Set_CameraInfo 9 1", camera.lines)  # White Balance Sunny during the run
        self.assertIn("app Set_CameraInfo 448 2", camera.lines)  # the stored arm
        self.assertIn("app Set_CameraInfo 43 3", camera.lines)  # P, so that the runner can start
        self.assertIn("app Set_CameraInfo 447 1", camera.lines)  # Debug Log On for the run
        self.assertEqual((camera.settings[43], camera.settings[447]), (8, 0))  # both back afterwards
        self.assertEqual([camera.settings[i] for i in (9, 82, 111, 448)], [0, 255, 100, 1])  # back afterwards
        self.assertEqual(camera.settings[449], 0)  # the owner's pack loads again at the camera's next screen
        self.assertEqual((card.mounts, camera.closed), (2, 2))  # the arm's connection, then the restore's

    def test_a_card_script_that_does_not_run_stops_the_check_and_cleans_up(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card = FakeCard(Path(tmp) / "card", pack=None)
            before = card.files()
            camera = FakeCamera(card, self.jpegs, starts=False)
            with self.assertRaises(lutcheck.CheckError) as caught:
                self.check(card, camera, Path(tmp) / "backup")
            self.assertEqual(card.files(), before)
        self.assertIn("0 of 13 JPEGs", str(caught.exception))
        self.assertEqual((camera.settings[9], camera.settings[82]), (0, 255))

    def test_a_camera_that_never_leaves_usb_stops_the_check_and_cleans_up(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card = FakeCard(Path(tmp) / "card")
            before = card.files()
            camera = FakeCamera(card, self.jpegs)
            camera.hands = NO_WAIT  # type: ignore[method-assign]
            with self.assertRaises(lutcheck.CheckError) as caught:
                self.check(card, camera, Path(tmp) / "backup")
            self.assertEqual(card.files(), before)
        self.assertIn("did not leave USB", str(caught.exception))
        self.assertEqual((camera.settings[9], camera.settings[448]), (0, 1))

    def test_a_card_that_does_not_come_back_leaves_the_settings_restored_and_says_what_is_left(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card = FakeCard(Path(tmp) / "card")
            card.away = None  # the disk is back, but its card never mounts
            camera = FakeCamera(card, self.jpegs, starts=False)
            backup = Path(tmp) / "backup"
            with self.assertRaises(lutcheck.CheckError) as caught:
                self.check(card, camera, backup)
            self.assertEqual((backup / "EPM2LOOK.BIN").read_bytes(), b"OWNER")
        message = str(caught.exception)
        self.assertIn("did not come back", message)
        self.assertIn("DCIM/100OLYMP/LUTC9999.ORF", message)
        self.assertIn(str(backup), message)
        self.assertEqual([camera.settings[i] for i in (9, 82, 448)], [0, 255, 1])  # restored with no card

    def test_on_macos_the_disk_gone_after_the_unmount_comes_back_with_the_power_cycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card = FakeCard(Path(tmp) / "card")
            before = card.files()
            camera = FakeCamera(card, self.jpegs)
            unmount = card.unmount
            card.unmount = lambda: (unmount(), setattr(card, "connected", False))  # type: ignore[method-assign]
            got, _ = self.check(card, camera, Path(tmp) / "backup")
            self.assertEqual(card.files(), before)
        self.assertEqual(len(got), lutcheck.JPEGS)

    def test_on_macos_a_failed_arm_restores_the_settings_then_asks_for_a_replug(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card = FakeCard(Path(tmp) / "card")
            before = card.files()
            camera = FakeCamera(card, self.jpegs)
            answer = camera.shell

            def shell(line: str) -> str:  # the link fails at the arm's write
                if "448 2" in line:
                    raise camlink.UnavailableError("the link failed")
                return answer(line)

            camera.shell = shell  # type: ignore[method-assign]
            unmount = card.unmount
            card.unmount = lambda: (unmount(), setattr(card, "connected", False))  # type: ignore[method-assign]
            said: list[str] = []
            with self.assertRaises(lutcheck.CheckError):
                lutcheck.run(
                    card, lutcheck.DirectShell(lambda: camera, cam_of), lutcheck.pack(self.slots),
                    lutcheck.card_script(SOURCE, "usb-tools-6", 0x1234, FORM), RAW, Path(tmp) / "backup",
                    lambda c: self.fail("no power cycle after a failed arm"), camera.replug, said.append,
                )  # fmt: skip
            self.assertEqual(card.files(), before)
        self.assertIn(lutcheck.REPLUG, said)
        self.assertEqual(camera.settings[9], 0)

    def test_on_macos_a_disk_that_does_not_come_back_is_not_waited_for(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card = FakeCard(Path(tmp) / "card")
            camera = FakeCamera(card, self.jpegs)
            waits: list[float] = []
            with self.assertRaises(lutcheck.CheckError) as caught:
                lutcheck.run(
                    card, lutcheck.DirectShell(lambda: camera, cam_of), lutcheck.pack(self.slots),
                    lutcheck.card_script(SOURCE, "usb-tools-6", 0x1234, FORM), RAW, Path(tmp) / "backup",
                    lambda c: setattr(c, "connected", False), waits.append, lambda _: None,
                )  # fmt: skip
        self.assertEqual(waits, [])
        self.assertIn("did not come back", str(caught.exception))
        self.assertEqual(camera.settings[9], 0)

    def test_a_card_still_mounted_at_the_prompt_is_unmounted_and_does_not_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card = FakeCard(Path(tmp) / "card")
            camera = FakeCamera(card, self.jpegs)
            camera.settings[82] = 0  # USB Mode Storage, as the arm leaves it
            card.mount()
            lutcheck.prompt_power_cycle(card, lambda: camera.usb, lambda _: None, camera.hands)
        self.assertEqual(camera.waits, 3)  # left USB, back in Storage, then the card

    def test_the_camera_on_usb_is_read_from_ioreg(self) -> None:
        text = """+-o Root  <class IORegistryEntry>
  +-o Extreme SSD@01100000  <class IOUSBHostDevice>
      "idProduct" = 4402
      "idVendor" = 1921
  +-o E-PM2@01200000  <class IOUSBHostDevice>
      "idProduct" = 302
      "idVendor" = 1972
"""
        self.assertEqual(lutcheck.usb_products_of_ioreg(text), {0x012E})
        self.assertEqual(lutcheck.usb_products_of_ioreg(text.split("  +-o E-PM2")[0]), set())

    def test_a_card_that_comes_back_late_is_cleaned_up(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card = FakeCard(Path(tmp) / "card")
            before = card.files()
            card.away = 3
            camera = FakeCamera(card, self.jpegs)
            got, _ = self.check(card, camera, Path(tmp) / "backup")
            self.assertEqual(card.files(), before)
        self.assertEqual(len(got), lutcheck.JPEGS)

    def test_on_macos_the_shell_steps_go_through_the_cable_helper(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            card = FakeCard(Path(tmp) / "card")
            before = card.files()
            requests = Path(tmp) / "usb-live"
            (requests / "in").mkdir(parents=True)
            (requests / "out").mkdir()
            camera = FakeCamera(card, self.jpegs)
            seen: list[str] = []

            def helper(_: float) -> None:  # serve.sh: run each request with the program's own functions
                for probe in sorted((requests / "in").glob("*.probe")):
                    words = probe.read_text().split()
                    folder = (requests / "in" / f"{probe.stem}.dir").read_text().strip()
                    seen.append(" ".join([folder, *words]))
                    probe.unlink()
                    link = camera
                    if words[1] == "arm":
                        saved = lutcheck.save_settings(link)
                        lutcheck.shell_arm(link, cam_of(link), saved)
                        text = "saved " + " ".join(lutcheck.saved_words(saved)) + "\nexit 0\n"
                    else:
                        reload = "--reload" in words
                        rest = [w for w in words[2:] if w != "--reload"]
                        lutcheck.shell_restore(link, cam_of(link), lutcheck.saved_of(rest), reload)
                        text = "exit 0\n"
                    (requests / "out" / f"{probe.stem}.log").write_text(text)

            shell = lutcheck.RequestShell(
                requests / "in", requests / "out", "tools/lut_camera_shell.py", "buildtest", helper
            )
            got, _ = self.check(card, camera, Path(tmp) / "backup", shell)
            self.assertEqual(card.files(), before)
        self.assertEqual(len(got), lutcheck.JPEGS)
        self.assertEqual(seen[0], "buildtest tools/lut_camera_shell.py arm")
        self.assertTrue(seen[1].startswith("buildtest tools/lut_camera_shell.py restore --reload 9=0:0 43=8:8 82=255:255 111="))
        self.assertEqual(len(seen), 2)
        self.assertEqual(camera.settings[9], 0)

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

    def test_the_card_script_compiles_with_its_build_and_stamp(self) -> None:
        data = lutcheck.card_script(SOURCE, "usb-tools-6", 0x1234, FORM)
        self.assertLessEqual(len(data), FORM.size_max)
        test = camscript.parse(SOURCE.replace("BUILD", "usb-tools-6"), FORM)
        self.assertEqual(test.build, "usb-tools-6")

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
