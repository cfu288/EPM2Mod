"""Tests of tethering (``epm2mod.camtether``) against the made-up camera; the names follow the design's test plan.

    uv run --directory cli pytest tests/component/test_camtether.py
"""

from __future__ import annotations

import errno
import json
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
from collections.abc import Callable
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from fakecam import FakeCamera, FakeLink  # noqa: E402

from epm2mod import camlink, camrecipes, camtether, cli  # noqa: E402
from epm2mod.errors import FileError, UnavailableError  # noqa: E402
from featurecases import case  # noqa: E402

OLD = {"P1010001.JPG": b"old jpeg", "P1010001.ORF": b"old raw"}


class Clock:
    """A made-up clock that each wait moves, and that can run an action at a set time."""

    def __init__(self) -> None:
        self.now = 0.0
        self.at: list[tuple[float, object]] = []

    def wait(self, s: float) -> None:
        self.now += s
        for when, action in list(self.at):
            if self.now >= when:
                self.at.remove((when, action))
                action()  # type: ignore[operator]


def tether(camera: FakeCamera, folder: Path, clock: Clock, **kw: object) -> camtether.Report:
    """Run the tether on the made-up camera, each new link from ``camera.link``."""

    def open_link() -> FakeLink:
        if camera.unplugged:
            raise camlink.StartError("no camera in USB mode MTP")
        return camera.link()

    return camtether.run(open_link, folder, say=lambda _: None, wait=clock.wait, clock=lambda: clock.now, **kw)  # type: ignore[arg-type]


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.camera = FakeCamera(OLD)
        self.camera.unplugged = False  # type: ignore[attr-defined]
        self.clock = Clock()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def written(self) -> list[str]:
        return sorted(p.name for p in self.dir.iterdir())


class HandPress(Base):
    def test_a_press_on_the_camera_lands_both_files(self) -> None:  # R1
        self.clock.at.append((2.0, self.camera.shoot))
        report = tether(self.camera, self.dir, self.clock, count=1)
        self.assertEqual(self.written(), ["P1010101.JPG", "P1010101.ORF"])
        self.assertTrue(all(ok for _, ok, _ in camtether.verdict(report, count=1)))
        for f in report.files:
            self.assertEqual((self.dir / f["name"]).read_bytes(), self.camera.card[f["name"]])  # R4


class Shoot(Base):
    def test_shots_from_the_computer(self) -> None:  # R2, R6
        report = tether(self.camera, self.dir, self.clock, shoot=2)
        self.assertEqual(len(self.written()), 4)
        self.assertEqual(len(report.shots), 2)
        self.assertTrue(all(s["latency_s"] <= camtether.LATENCY_MAX for s in report.shots))
        self.assertTrue(all(ok for _, ok, _ in camtether.verdict(report, shoot=2)))

    def test_a_shot_waits_for_live_view_after_live_1(self) -> None:
        self.camera.start_reads = 20  # about 1 s of GUI 0x0002 at the 0.05 s poll (camera 2026-12-14)
        report = tether(self.camera, self.dir, self.clock, shoot=1)
        self.assertEqual(len(report.shots), 1)
        gui = [entry[1] for entry in self.camera.connected.log if entry[0] == "gui"]  # type: ignore[union-attr]
        self.assertEqual(gui[1:22], [0x0002] * 20 + [0x5300])  # the first read is before live 1

    def test_no_live_view_after_live_1_is_a_clear_error(self) -> None:
        self.camera.start_reads = 10_000
        with self.assertRaisesRegex(camrecipes.NotInLiveView, r"no live view after 10 s \(GUI state 0x2\)"):
            tether(self.camera, self.dir, self.clock, shoot=1)

    def test_one_moment_gets_a_wait_before_live(self) -> None:
        self.camera.gui = 0x6003
        self.clock.at.append((1.0, lambda: setattr(self.camera, "gui", 0x6005)))
        tether(self.camera, self.dir, self.clock, shoot=1)
        log = self.camera.connected.log  # type: ignore[union-attr]
        self.assertNotIn(("new session",), log)
        self.assertGreater(log.index(("live", 1)), 10)

    def test_one_moment_that_stays_gets_one_new_session(self) -> None:
        self.camera.gui = 0x6003
        report = tether(self.camera, self.dir, self.clock, shoot=1)
        log = self.camera.connected.log  # type: ignore[union-attr]
        self.assertEqual((log.count(("new session",)), len(report.shots)), (1, 1))
        self.assertLess(log.index(("new session",)), log.index(("live", 1)))

    def test_one_moment_for_good_asks_for_a_replug(self) -> None:
        self.camera.gui, self.camera.session_helps = 0x6003, False
        with self.assertRaisesRegex(camlink.StartError, "still shows One Moment: unplug the cable"):
            tether(self.camera, self.dir, self.clock, shoot=1)
        log = self.camera.connected.log  # type: ignore[union-attr]
        self.assertNotIn(("live", 1), log)

    def test_a_shot_outside_live_view_sends_no_key(self) -> None:
        self.camera.gui = 0x6001
        with self.assertRaises(camrecipes.NotInLiveView):
            tether(self.camera, self.dir, self.clock, shoot=1)
        self.assertTrue(self.camera.connected and self.camera.connected.closed)


    def test_transport_drop_does_not_repeat_the_shutter(self) -> None:
        with mock.patch.object(camrecipes, "take_photo", side_effect=UnavailableError("gone")) as take:
            with self.assertRaisesRegex(camtether.CameraGone, "disconnected while taking a photo: check the card"):
                tether(self.camera, self.dir, self.clock, shoot=1)
        take.assert_called_once()

    def test_quality_and_delayed_companion(self) -> None:
        for quality, only, expected in (
            ("jpeg", "both", ["JPG"]), ("raw", "both", ["ORF"]),
            ("both", "jpeg", ["JPG"]), ("both", "raw", ["ORF"]),
            ("both", "both", ["JPG", "ORF"]),
        ):
            with self.subTest(quality=quality, only=only):
                folder = self.dir / (quality + only)
                camera, clock = FakeCamera(OLD), Clock()
                camera.unplugged = False  # type: ignore[attr-defined]

                def publish(ext: str) -> None:
                    camera.card["P1." + ext] = b"image"
                    camera.free -= 5

                def shoot(cam: camrecipes.Cam) -> None:
                    publish(expected[0])
                    if len(expected) == 2:
                        clock.at.append((clock.now + 3, lambda: publish("ORF")))

                with mock.patch.object(camrecipes, "picture_quality", return_value=quality), mock.patch.object(
                    camrecipes, "take_photo", shoot
                ):
                    report = tether(camera, folder, clock, only=only, count=1, shoot=1)
                self.assertEqual(report.completed, ["P1"])
                self.assertEqual(report.shots[0]["files"], ["P1." + ext for ext in expected])
                if len(expected) == 2:
                    self.assertGreaterEqual(report.shots[0]["latency_s"], 3)


class NameClash(Base):
    def test_reject_paths_and_unsafe_names(self) -> None:
        for name in ("../a.JPG", "/a.JPG", "a/b.JPG", "a..b.JPG", "a\x00.JPG", ""):
            with self.subTest(name=name), self.assertRaises(ValueError):
                camtether.save(self.dir, name, b"photo")

    def test_staging_and_destination_symlinks_are_never_followed(self) -> None:
        folder = self.dir / "Capture"
        folder.mkdir()
        target = self.dir / "original"
        target.write_bytes(b"old")
        stage = camtether.incoming(folder)
        stage.mkdir()
        for parent in (stage, folder):
            (parent / "P.JPG").symlink_to(target)
        self.assertEqual(camtether.save(folder, "P.JPG", b"new"), folder / "P-2.JPG")
        self.assertEqual(target.read_bytes(), b"old")


    @case("tethering", "Tethering never writes over a file in my folder.", covers=["tethering/same-name"])
    def test_another_file_of_that_name_is_kept(self) -> None:  # R3
        (self.dir / "P1010101.JPG").write_bytes(b"someone else's")
        tether(self.camera, self.dir, self.clock, shoot=1)
        self.assertEqual(self.written(), ["P1010101-2.JPG", "P1010101.JPG", "P1010101.ORF"])
        self.assertEqual((self.dir / "P1010101.JPG").read_bytes(), b"someone else's")


class ShortRead(Base):
    @case("tethering", "A photo that did not arrive whole does not land in my folder.", covers=["tethering/part-of-a-file"])
    def test_a_short_file_is_refused(self) -> None:  # R4
        self.camera.card["P1010101.ORF"] = b"r" * 5000  # over one 1024-byte piece of the fake
        self.camera.short_reads.add("P1010101.ORF")
        cam = camrecipes.Cam(self.camera.link(), say=lambda _: None, wait=self.clock.wait, clock=lambda: self.clock.now)
        watcher = camtether.Watcher(cam, camtether.Report(0.0))
        handle = max(cam.link.handles)  # type: ignore[attr-defined]
        with self.assertRaises(UnavailableError):
            watcher.fetch(camtether.Photo(handle, "P1010101.ORF", 5000, "list"))
        self.assertEqual(self.written(), [])


class Only(Base):
    def test_raw_only(self) -> None:  # R5
        report = tether(self.camera, self.dir, self.clock, shoot=1, only="raw")
        self.assertEqual(self.written(), ["P1010101.ORF"])
        self.assertEqual(report.skipped, ["P1010101.JPG"])


class Baseline(Base):
    def test_files_from_before_never_land(self) -> None:  # R7
        # a photo saved before the start but missing from the stale list of the connection
        link = self.camera.link()
        self.camera.card["P1010050.JPG"] = b"before the start"
        self.camera.connected = link
        report = tether(self.camera, self.dir, self.clock, shoot=1)
        self.assertNotIn("P1010050.JPG", self.written())
        self.assertNotIn("P1010001.JPG", self.written())
        self.assertTrue(all(ok for _, ok, _ in camtether.verdict(report, shoot=1)))


class Reconnect(Base):
    @case("tethering", "A photo that I take with the cable out lands once when I plug it in again.", covers=["tethering/cable-out"])
    def test_a_photo_shot_with_the_cable_out_lands_once(self) -> None:  # R8, R9
        def pull_and_shoot() -> None:
            self.camera.unplug()
            self.camera.unplugged = True  # type: ignore[attr-defined]
            self.camera.writing_reads = 1
            self.camera.shoot()
            self.camera.step()  # saved with no cable

        def plug() -> None:
            self.camera.unplugged = False  # type: ignore[attr-defined]

        self.clock.at += [(2.0, self.camera.shoot), (20.0, pull_and_shoot), (25.0, plug), (40.0, self.camera.shoot)]
        report = tether(self.camera, self.dir, self.clock, count=3)
        self.assertEqual(
            self.written(),
            ["P1010101.JPG", "P1010101.ORF", "P1010102.JPG", "P1010102.ORF", "P1010103.JPG", "P1010103.ORF"],
        )
        self.assertEqual(report.reconnects, 1)
        self.assertTrue(all(ok for _, ok, _ in camtether.verdict(report, count=3)))


    @case("tethering", "Another camera is not taken for the one that I unplugged.", covers=["tethering/other-camera"])
    def test_another_camera_is_not_taken_for_the_one_that_left(self) -> None:
        """Another camera is plugged in while the run waits: none of its photos land and none of the first camera's
        settings are written to it; the first camera, back later, goes on and gets its settings back."""
        mine, other = self.camera, FakeCamera({"P2020001.JPG": b"its old photo"})
        other.serial, other.settings[447] = "ABC000002", [0, 0]
        other.unplugged = False  # type: ignore[attr-defined]
        plugged = [mine]

        def open_link() -> FakeLink:
            if plugged[0].unplugged:  # type: ignore[attr-defined]
                raise camlink.StartError("no camera in USB mode MTP")
            return plugged[0].link()

        def swap() -> None:
            mine.unplug()
            plugged[0] = other

        self.clock.at += [(5.0, swap), (20.0, lambda: plugged.__setitem__(0, mine)), (30.0, mine.shoot)]
        camtether.run(open_link, self.dir, count=1, settings={camrecipes.DEBUG_LOG: 1}, say=lambda _: None,
                      wait=self.clock.wait, clock=lambda: self.clock.now)
        self.assertEqual(self.written(), ["P1010101.JPG", "P1010101.ORF"])
        assert other.connected is not None
        self.assertEqual({e[0] for e in other.connected.log}, {"read"})  # its serial, and nothing else
        self.assertEqual((mine.settings[447], other.settings[447]), ([0, 0], [0, 0]))


class Bounded(Base):
    def test_a_file_that_never_reads_in_full_ends_the_run(self) -> None:  # bounded retries
        self.camera.short_reads |= {"P1010101.JPG", "P1010101.ORF"}
        self.camera.card_size = 5000  # type: ignore[attr-defined]
        self.clock.at.append((2.0, self.camera.shoot))
        orig = self.camera.step

        def big() -> None:
            orig()
            for name in ("P1010101.JPG", "P1010101.ORF"):
                if name in self.camera.card and len(self.camera.card[name]) < 5000:
                    self.camera.card[name] = b"x" * 5000

        self.camera.step = big  # type: ignore[method-assign]
        with self.assertRaises(camtether.CameraGone):
            tether(self.camera, self.dir, self.clock, count=1)
        self.assertEqual(self.written(), [])

    def ends(self, *steps: tuple[float, Callable[[], object]]) -> str:
        """Tether into a folder of its own with ``steps``; return the error that ends the run."""
        self.clock.at += steps
        with self.assertRaises(FileError) as caught:
            tether(self.camera, self.dir / "Shoot 12", self.clock)
        return str(caught.exception)

    LEFT = "P1010101.JPG and any later photos were not copied. They are still on the camera's card"

    @case("tethering", "When the folder for my photos is gone, tethering ends and names the photo that is still on the card.",
          covers=["tethering/folder-gone"])
    def test_a_folder_that_is_gone(self) -> None:
        error = self.ends((2.0, lambda: shutil.rmtree(self.dir / "Shoot 12")), (3.0, self.camera.shoot))
        self.assertEqual(error, f'the folder "Shoot 12" is gone: {self.LEFT}')

    def test_a_full_disk_and_a_folder_that_takes_no_files(self) -> None:
        for number, cause in (
            (errno.ENOSPC, 'the disk with the folder "Shoot 12" is full'),
            (errno.EACCES, 'EPM2Mod cannot write in the folder "Shoot 12"'),
        ):
            with self.subTest(cause), mock.patch.object(
                camtether.tempfile, "NamedTemporaryFile", side_effect=OSError(number, "x")
            ):
                self.setUp()
                self.assertEqual(self.ends((3.0, self.camera.shoot)), f"{cause}: {self.LEFT}")

    def test_a_folder_that_cannot_be_made(self) -> None:
        (self.dir / "file").write_text("")
        with self.assertRaisesRegex(FileError, 'the folder "Shoot" is gone'):
            tether(self.camera, self.dir / "file" / "Shoot", self.clock)

    @case("tethering", "When the camera does not come back, tethering ends and says so.", covers=["tethering/never-back"])
    def test_a_camera_that_never_comes_back(self) -> None:
        def pull() -> None:
            self.camera.unplug()
            self.camera.unplugged = True  # type: ignore[attr-defined]

        self.clock.at.append((2.0, pull))
        with self.assertRaises(camtether.CameraGone):
            tether(self.camera, self.dir, self.clock, count=1)
        self.assertGreater(self.clock.now, camtether.RECONNECT_WAIT)


class Settings(Base):
    def test_raw_jpeg_and_debug_log_for_the_run_then_back(self) -> None:
        seen: list[dict[int, list[int]]] = []
        self.clock.at.append((2.0, lambda: seen.append({k: list(v) for k, v in self.camera.settings.items()})))
        self.clock.at.append((3.0, self.camera.shoot))
        values = {**camrecipes.RAW_AND_JPEG, camrecipes.DEBUG_LOG: 1}
        report = tether(self.camera, self.dir, self.clock, count=1, settings=values)
        self.assertEqual(seen, [{10: [1, 1], 22: [1, 1], 447: [1, 1]}])
        self.assertEqual(self.camera.settings, {10: [4, 4], 22: [0, 0], 447: [0, 0]})
        self.assertEqual(report.settings, {"10": 1, "22": 1, "447": 1})
        self.assertEqual([(r["info"], r["ok"]) for r in report.settings_restored], [(447, True), (22, True), (10, True)])
        self.assertIn(("settings restored", True), [(n, p) for n, p, _ in camtether.verdict(report, count=1)])

    def test_the_command_leaves_the_brightness_as_the_owner_set_it(self) -> None:
        self.assertEqual(camtether.command_settings(raw_jpeg=False, debug_log=False), {})
        self.camera.settings[31] = [2, 2]  # the owner's brightness
        values = camtether.command_settings(raw_jpeg=True, debug_log=True)
        self.assertEqual(values, {10: 1, 22: 1, 447: 1})
        seen: list[list[int]] = []
        self.clock.at.append((2.0, lambda: seen.append(list(self.camera.settings[31]))))
        self.clock.at.append((3.0, self.camera.shoot))
        report = tether(self.camera, self.dir, self.clock, count=1, settings=values)
        self.assertEqual((seen, self.camera.settings[31]), ([[2, 2]], [2, 2]))
        self.assertNotIn(31, [r["info"] for r in report.settings_restored])
        link = self.camera.connected
        assert link is not None
        self.assertFalse([e for e in link.log if e[0] == "shell" and re.search(r"Set_Camera\w*Info 31 ", str(e[1]))])

    def test_a_setting_that_is_not_written_back_fails_the_check(self) -> None:
        self.clock.at.append((1.0, lambda: self.camera.stuck.add(447)))  # the camera keeps Debug Log On
        self.clock.at.append((2.0, self.camera.shoot))
        report = tether(self.camera, self.dir, self.clock, count=1, settings={camrecipes.DEBUG_LOG: 1})
        check = [(p, d) for n, p, d in camtether.verdict(report, count=1) if n == "settings restored"]
        self.assertEqual(check, [(False, "447: saved (0, 0), read back (1, 1)")])


class Killed(Base):
    """A killed run leaves RAW+JPEG and Debug Log On on the camera: the next start gives the owner's values back."""

    def setUp(self) -> None:
        super().setUp()
        self.camera.settings.update({10: [5, 5], 22: [0, 0], 447: [0, 0]})
        self.owner = {k: list(v) for k, v in self.camera.settings.items()}
        self.journal = self.dir.with_suffix(".json")
        self.addCleanup(self.journal.unlink, missing_ok=True)
        left: list[tuple[str, dict[int, list[int]]]] = []

        def kill() -> None:
            left.append((self.journal.read_text(), {k: list(v) for k, v in self.camera.settings.items()}))

        self.clock.at += [(2.0, kill), (3.0, self.camera.shoot)]
        tether(self.camera, self.dir, self.clock, count=1, journal=self.journal,
               settings=camtether.command_settings(raw_jpeg=True, debug_log=True))
        self.assertEqual((self.camera.settings, self.journal.exists()), (self.owner, False))  # a normal end
        text, self.camera.settings = left[0]  # the file and the camera as the kill leaves them
        self.journal.write_text(text)
        self.assertEqual(self.camera.settings[10], [1, 1])

    @case("tethering", "When tethering dies, its next start puts my settings back.", covers=["tethering/program-dies"])
    def test_the_next_command_restores_with_no_settings_of_its_own(self) -> None:
        self.camera.card["P1010200.JPG"] = b"shot after the kill"
        with (
            mock.patch("epm2mod.camconnect.open_link", lambda paths: ("mtp", self.camera.link())),
            mock.patch("epm2mod.macptp.JOURNAL", self.journal),
        ):
            status = cli.main(["camera", "tether", str(self.dir), "--shoot", "1"])
        self.assertEqual(status, 0)
        self.assertEqual((self.camera.settings, self.journal.exists()), (self.owner, False))

    def test_the_next_run_with_the_same_settings_gives_the_owner_s_back(self) -> None:
        self.clock.at.append((self.clock.now + 2.0, self.camera.shoot))
        report = tether(self.camera, self.dir, self.clock, count=1, journal=self.journal,
                        settings=camrecipes.RAW_AND_JPEG)
        self.assertEqual((self.camera.settings, self.journal.exists()), (self.owner, False))
        self.assertTrue(all(r["ok"] for r in report.settings_restored))

    def test_another_camera_gets_nothing(self) -> None:
        self.camera.serial = "ABC000002"
        before = {k: list(v) for k, v in self.camera.settings.items()}
        self.clock.at.append((self.clock.now + 2.0, self.camera.shoot))
        tether(self.camera, self.dir, self.clock, count=1, journal=self.journal)
        self.assertEqual((self.camera.settings, self.journal.exists()), (before, True))

    def test_a_value_that_does_not_go_back_waits(self) -> None:
        self.camera.stuck.add(10)
        self.clock.at.append((self.clock.now + 2.0, self.camera.shoot))
        tether(self.camera, self.dir, self.clock, count=1, journal=self.journal)
        self.assertEqual(json.loads(self.journal.read_text()), {"ABC000001": {"image quality": [5, 5]}})


class Quality(Base):
    def test_a_quality_change_on_the_camera_shows_during_the_run(self) -> None:
        tether = camtether.Tether(self.camera.link, self.dir, say=lambda _: None, wait=self.clock.wait, clock=lambda: self.clock.now)
        self.clock.at.append((3.0, lambda: self.camera.settings.__setitem__(22, [1, 1])))  # RAW+JPEG set on the camera
        self.clock.at.append((30.0, tether.stop))
        tether.run()
        self.assertEqual(tether.camera_saves, "both")


class Freeze(Base):
    def test_no_objsync_unless_two_zero_reads_came_before(self) -> None:  # R10
        self.clock.at += [(2.0, self.camera.shoot), (5.0, self.camera.shoot)]
        tether(self.camera, self.dir, self.clock, count=2)
        self.assertFalse(self.camera.frozen)
        for link in self.links():
            flags: list[int] = []
            for entry in link.log:
                if entry[0] == "flag":
                    flags.append(int(entry[1]))  # type: ignore[call-overload]
                if entry[:2] == ("read", camlink.OBJSYNC):
                    self.assertEqual(flags[-2:], [0, 0])

    def test_a_busy_card_sends_no_objsync(self) -> None:  # R10
        self.camera.writing_reads = 10_000
        link = self.camera.link()
        cam = camrecipes.Cam(link, say=lambda _: None, wait=self.clock.wait, clock=lambda: self.clock.now)
        self.camera.shoot()
        with self.assertRaises(camrecipes.CardBusy):
            camrecipes.sync_objects(cam, timeout=2.0)
        self.assertNotIn(("read", camlink.OBJSYNC), link.log)
        self.assertFalse(self.camera.frozen)

    def links(self) -> list[FakeLink]:
        return [self.camera.connected] if self.camera.connected else []


class Quiet(Base):
    def test_a_quiet_poll_sends_nothing(self) -> None:  # R11
        link = self.camera.link()
        cam = camrecipes.Cam(link, say=lambda _: None, wait=self.clock.wait, clock=lambda: self.clock.now)
        restarting = [False]
        watcher = camtether.Watcher(cam, camtether.Report(0.0), quiet=lambda: restarting[0])
        watcher.start()
        before = len(link.log)
        restarting[0] = True
        self.camera.shoot()
        self.assertEqual(watcher.poll(), [])
        self.assertEqual(len(link.log), before)


class Screen(Base):
    """What the camera's screen rule sees (gen/usb-screen/scrn.s): live 1, never the webcam's 0x101, and one wake."""

    def calls(self) -> list[tuple[object, ...]]:
        link = self.camera.connected
        assert link is not None
        return [entry for entry in link.log if entry[0] in ("live", "wake")]

    def test_a_session_asks_for_the_stock_screen_and_lights_it_once(self) -> None:
        self.camera.start_reads = 3
        self.clock.at += [(2.0, self.camera.shoot), (60.0, self.camera.shoot)]
        tether(self.camera, self.dir, self.clock, count=2)
        self.assertEqual(self.calls(), [("live", 1), ("wake",)])  # no wake is sent again during the session
        link = self.camera.connected
        assert link is not None
        self.assertIn(("gui", 0x5300), link.log[: link.log.index(("wake",))])  # after live view came

    def test_a_reconnect_lights_it_once_more(self) -> None:
        def plug() -> None:
            self.camera.unplugged = False  # type: ignore[attr-defined]

        def pull() -> None:
            self.camera.unplug()
            self.camera.unplugged = True  # type: ignore[attr-defined]

        self.clock.at += [(2.0, self.camera.shoot), (20.0, pull), (25.0, plug), (40.0, self.camera.shoot)]
        tether(self.camera, self.dir, self.clock, count=2)
        self.assertEqual(self.calls(), [("live", 1), ("wake",)])

    def test_firmware_without_the_wake_request_still_tethers(self) -> None:
        self.camera.wake_answer = camlink.NOT_SUPPORTED
        self.clock.at.append((2.0, self.camera.shoot))
        report = tether(self.camera, self.dir, self.clock, count=1)
        self.assertEqual(len(report.completed), 1)


class ReadOnly(Base):
    def test_only_reads_live_and_the_shutter_keys(self) -> None:  # R13
        self.clock.at.append((2.0, self.camera.shoot))
        tether(self.camera, self.dir, self.clock, shoot=1, count=2)
        link = self.camera.connected
        assert link is not None
        for entry in link.log:
            if entry[0] == "read":
                self.assertIn(entry[1], camlink.READ_OPS)
            if entry[0] == "shell":
                # keys and reads only: the shutter, the image quality, the temperatures
                self.assertRegex(str(entry[1]), r"^(ui key skey 25[67] [01]|app Get_CameraInfo (10|22)|pwr tmp|per ccdtemp (get-prm|all-st)|sdk api A27)$")
            if entry[0] == "live":
                self.assertIn(entry[1], (1,))


class Temperature(Base):
    def test_a_minute_sample_and_a_clean_stop_before_the_heat_shutdown(self) -> None:
        report = tether(self.camera, self.dir, self.clock, shoot=1)
        samples = [e for e in report.events if e["event"] == "temperature"]
        self.assertTrue(samples)
        self.assertEqual((samples[0]["sensor"], samples[0]["state"]), (0x200, "SAFE"))
        self.camera.sensor = 0xB0 + camtether.TEMPERATURE_LOCK_MARGIN  # near the lock threshold
        run = camtether.Tether(lambda: self.camera.link(), self.dir, say=lambda _: None, wait=self.clock.wait, clock=lambda: self.clock.now)  # type: ignore[arg-type]
        run.shots_asked = 5
        run.run()
        self.assertIn("too hot", run.error or "")
        self.assertTrue(all(r["ok"] for r in run.report.settings_restored))  # every setting written back


class ReportKeys(Base):
    def test_the_report_holds_each_objsync_and_file(self) -> None:  # R14
        report = tether(self.camera, self.dir, self.clock, shoot=1)
        self.assertTrue(any(e["event"] == "objsync" for e in report.events))
        self.assertEqual({"handle", "name", "size", "found", "written", "path", "t"}, set(report.files[0]))
        path = self.dir / "run.json"
        camtether.write_report(report, path, camtether.verdict(report, shoot=1))
        self.assertIn('"checks"', path.read_text())


class Atomic(Base):
    def test_a_file_is_written_outside_the_folder_and_moved_in_whole(self) -> None:  # R15
        folder = self.dir / "Capture"
        folder.mkdir()
        seen: list[list[str]] = []
        real = Path.hardlink_to

        def spy(path: Path, source: str) -> None:
            seen.append(sorted(p.name for p in folder.iterdir()))  # what a watcher of the folder sees meanwhile
            self.assertNotEqual(Path(source).parent, folder)
            self.assertEqual(Path(source).stat().st_size, 100)
            real(path, source)

        with mock.patch.object(Path, "hardlink_to", spy):
            camtether.save(folder, "P1.JPG", b"a" * 100)
            camtether.save(folder, "P2.JPG", b"b" * 100)
        self.assertEqual(seen, [[], ["P1.JPG"]])
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["P1.JPG", "P2.JPG"])
        self.assertEqual(camtether.incoming(folder).parent, folder.parent)


class Session(Base):
    """The installer page's run: a thread holds the link; shoot, stop and state come from another."""

    def test_wait_for_the_camera_shoot_and_stop(self) -> None:
        self.camera.unplugged = True  # type: ignore[attr-defined]

        def open_link() -> FakeLink:
            if self.camera.unplugged:  # type: ignore[attr-defined]
                raise camlink.StartError("no camera in USB mode MTP")
            return self.camera.link()

        tether = camtether.Tether(open_link, self.dir, say=lambda _: None, wait=lambda s: time.sleep(0.001))
        thread = threading.Thread(target=tether.run, kwargs={"first_wait": None})
        thread.start()
        self.assertEqual(tether.state()["status"], camtether.WAITING)
        self.camera.unplugged = False  # type: ignore[attr-defined]
        self.until(lambda: tether.state()["status"] == camtether.CONNECTED)
        tether.shoot()
        self.until(lambda: tether.state()["photos"] == 1)
        tether.stop()
        thread.join(5)
        state = tether.state()
        self.assertEqual((state["status"], state["files"], state["shots_waiting"]), (camtether.STOPPED, 2, 0))
        self.assertIsNone(state["wait_left"])
        self.assertEqual((state["skipped"], state["last_skipped"]), (0, None))
        tether.status, tether.lost_at = camtether.RECONNECTING, tether.clock() - 60
        self.assertIn(tether.state()["wait_left"], (239, 240))
        self.assertIn("P1010101", state["last"])
        self.assertEqual(state["camera_saves"], "raw")  # the made-up camera's 10 = 4

    @case("tethering", "When I take a photo from the Mac with a menu open on the camera, tethering goes on.",
          covers=["tethering/menu-open"])
    def test_a_shot_with_a_menu_open_goes_on(self) -> None:
        """Take Photo with a menu open on the camera takes none and says so; the run goes on, and the next one works."""
        tether = camtether.Tether(self.camera.link, self.dir, say=lambda _: None, wait=lambda s: time.sleep(0.001))
        thread = threading.Thread(target=tether.run, kwargs={"first_wait": None})
        thread.start()
        self.until(lambda: tether.state()["status"] == camtether.CONNECTED)
        live, self.camera.gui = self.camera.gui, 0x5701 + 0x1000
        tether.shoot()
        self.until(lambda: tether.state()["menu_open"])
        self.assertEqual((tether.state()["status"], tether.state()["shots_waiting"]), (camtether.CONNECTED, 0))
        self.camera.gui = live
        self.until(lambda: not tether.state()["menu_open"])
        tether.shoot()
        self.until(lambda: tether.state()["photos"] == 1)
        tether.stop()
        thread.join(5)
        self.assertEqual((tether.state()["status"], tether.state()["error"]), (camtether.STOPPED, None))

    @case("tethering", "When I stop tethering while the camera is disconnected, it ends at once.",
          covers=["tethering/stop-while-away"])
    def test_stop_while_the_camera_is_away(self) -> None:
        away = [False]

        def open_link() -> FakeLink:
            if away[0]:
                raise camlink.StartError("no camera in USB mode MTP")
            return self.camera.link()

        tether = camtether.Tether(open_link, self.dir, say=lambda _: None, wait=lambda s: time.sleep(0.001))
        thread = threading.Thread(target=tether.run, kwargs={"first_wait": None})
        thread.start()
        self.until(lambda: tether.state()["status"] == camtether.CONNECTED)
        away[0] = True
        self.camera.unplug()
        self.until(lambda: tether.state()["status"] == camtether.RECONNECTING)
        tether.stop()
        thread.join(2)
        self.assertFalse(thread.is_alive())
        state = tether.state()
        self.assertEqual((state["status"], state["error"], state["stopping"]), (camtether.STOPPED, None, False))

    def test_the_state_names_the_file_that_is_copied(self) -> None:
        tether = camtether.Tether(self.camera.link, self.dir, say=lambda _: None, wait=lambda s: time.sleep(0.001))
        seen: list[object] = []
        save = camtether.save

        def slow(folder: Path, name: str, data: bytes) -> Path | None:
            tether.stop()
            seen.append((tether.state()["copying"], tether.state()["stopping"]))
            return save(folder, name, data)

        tether.shoot()
        with mock.patch.object(camtether, "save", slow):
            tether.run()
        self.assertEqual(sorted(seen), [("P1010101.JPG", True), ("P1010101.ORF", True)])
        self.assertIsNone(tether.state()["copying"])
        self.assertEqual(self.written(), ["P1010101.JPG", "P1010101.ORF"])  # Stop finishes the files that are there

    def test_stop_before_a_camera_comes(self) -> None:
        def open_link() -> FakeLink:
            raise camlink.StartError("no camera in USB mode MTP")

        tether = camtether.Tether(open_link, self.dir, say=lambda _: None, wait=lambda s: time.sleep(0.001))
        thread = threading.Thread(target=tether.run, kwargs={"first_wait": None})
        thread.start()
        tether.stop()
        thread.join(5)
        self.assertEqual((tether.state()["status"], tether.state()["error"]), (camtether.STOPPED, None))

    def until(self, test: Callable[[], bool]) -> None:
        for _ in range(5000):
            if test():
                return
            time.sleep(0.001)
        self.fail("timed out")


class FakeStream:
    """A made-up webcam stream: it owns the link; a photo ends the recording, and the stream is quiet until it
    restarts ``pause`` s later (the POC's photo pause was 3.8 s with tether, camera 2026-12-13)."""

    def __init__(self, camera: FakeCamera, clock: Clock, pause: float = 3.8) -> None:
        self.camera, self.clock, self.pause = camera, clock, pause
        self.current: FakeLink | None = camera.link()
        self.until = 0.0
        self.photos = 0
        self.while_quiet: list[tuple[object, ...]] = []  # link calls made while quiet

        stream = self
        original = self.current

        class Watched:
            def __getattr__(self, name: str) -> object:
                attr = getattr(original, name)
                if not callable(attr):
                    return attr

                def call(*args: object) -> object:
                    if stream.quiet():
                        stream.while_quiet.append((name, *args))
                    return attr(*args)

                return call

        self.watched = Watched()

    def link(self) -> object:
        return self.watched if self.current is not None else None

    def quiet(self) -> bool:
        return self.clock.now < self.until

    def photo(self) -> None:
        self.photos += 1
        self.until = self.clock.now + self.pause
        self.camera.shoot()


class WithWebcam(Base):
    def test_two_photos_from_the_computer_during_the_stream(self) -> None:  # R11, T3
        stream = FakeStream(self.camera, self.clock)
        tether = camtether.Tether(
            lambda: (_ for _ in ()).throw(AssertionError("a stream run opens no link")),  # type: ignore[arg-type]
            self.dir, say=lambda _: None, wait=self.clock.wait, clock=lambda: self.clock.now, stream=stream,  # type: ignore[arg-type]
        )
        tether.shots_asked = 2
        report = tether.run()
        self.assertEqual(stream.photos, 2)
        self.assertEqual(len(self.written()), 4)  # both photos, JPEG and ORF
        self.assertEqual(stream.while_quiet, [])  # nothing sent during a pause
        self.assertTrue(all(ok for _, ok, _ in camtether.verdict(report, shoot=2)))
        link = stream.current
        assert link is not None
        self.assertFalse(link.closed)  # the stream's link stays open
        self.assertNotIn(("live", 1), link.log)  # the stream started shooting, not the tether
        self.assertNotIn(("wake",), link.log)  # and a webcam session's screen stays off


class Layers(unittest.TestCase):
    def test_features_call_no_layer_1_action(self) -> None:
        src = Path(camtether.__file__).read_text() + Path(cli.__file__).read_text()
        self.assertIsNone(re.search(r"camprim\.(ui_key|objsync|live)\(", src))


class NoSudo(unittest.TestCase):
    def test_no_sudo_on_the_tether_path(self) -> None:  # R12
        for name in ("camera tether", "camera agent"):
            command = cli.COMMANDS[name]
            self.assertNotIn("sudo", " ".join(command.examples) + command.summary)
        self.assertNotIn("sudo", Path(camtether.__file__).read_text())


if __name__ == "__main__":
    unittest.main()
