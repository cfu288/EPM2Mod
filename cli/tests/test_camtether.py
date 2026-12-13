"""Tests of tethering (``epm2mod.camtether``) against the made-up camera; the names follow the design's test plan.

    uv run python -m unittest discover -s cli/tests
"""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fakecam import FakeCamera, FakeLink  # noqa: E402

from epm2mod import camlink, camrecipes, camtether, cli  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402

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

    def test_a_shot_outside_live_view_sends_no_key(self) -> None:
        self.camera.gui = 0x6003
        with self.assertRaises(camrecipes.NotInLiveView):
            tether(self.camera, self.dir, self.clock, shoot=1)
        self.assertTrue(self.camera.connected and self.camera.connected.closed)


class NameClash(Base):
    def test_another_file_of_that_name_is_kept(self) -> None:  # R3
        (self.dir / "P1010101.JPG").write_bytes(b"someone else's")
        tether(self.camera, self.dir, self.clock, shoot=1)
        self.assertEqual(self.written(), ["P1010101-2.JPG", "P1010101.JPG", "P1010101.ORF"])
        self.assertEqual((self.dir / "P1010101.JPG").read_bytes(), b"someone else's")


class ShortRead(Base):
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
        tether(self.camera, self.dir, self.clock, shoot=1, only="raw")
        self.assertEqual(self.written(), ["P1010101.ORF"])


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
                self.assertRegex(str(entry[1]), r"^ui key skey 25[67] [01]$")
            if entry[0] == "live":
                self.assertIn(entry[1], (1,))


class ReportKeys(Base):
    def test_the_report_holds_each_objsync_and_file(self) -> None:  # R14
        report = tether(self.camera, self.dir, self.clock, shoot=1)
        self.assertTrue(any(e["event"] == "objsync" for e in report.events))
        self.assertEqual({"handle", "name", "size", "found", "written", "path", "t"}, set(report.files[0]))
        path = self.dir / "run.json"
        camtether.write_report(report, path, camtether.verdict(report, shoot=1))
        self.assertIn('"checks"', path.read_text())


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
