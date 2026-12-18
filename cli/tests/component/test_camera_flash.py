"""``epm2mod camera flash`` against the made-up camera: the image gate, the checks before a write, one write recipe over
MTP and over Storage (through a stand-in for the root entry), and the label after."""

from __future__ import annotations

import datetime
import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakecam import FakeCamera  # noqa: E402

from epm2mod import camflash, camlink, camrecipes, camshell, flashgate  # noqa: E402
from epm2mod.errors import CheckError, UnavailableError  # noqa: E402
from epm2mod.paths import RepoPaths  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
DATA = RepoPaths(ROOT)
#: The build the made-up camera runs before the write: it has the USB operations (usb-tools-12).
RUNNING = "2027.02.15"
IMAGE = bytes(range(256)) * 700  # three chunks of SendObjectSplit
NEW = "2027.02.99"


@pytest.fixture
def known(monkeypatch: pytest.MonkeyPatch) -> None:
    """``IMAGE`` is a camera-tested build: no start-up checks."""
    real = flashgate.known
    monkeypatch.setattr(flashgate, "known", lambda data: {**real(data), hashlib.sha256(IMAGE).hexdigest(): "test"})


class Bench:
    """The made-up camera on a made-up computer: its bus, its clock, and the owner's presses after the write."""

    def __init__(self, tmp: Path, mtp_ops: bool, shell_in_storage: bool = False) -> None:
        self.camera = FakeCamera()
        self.camera.usb = "mtp"
        self.camera.settings[82] = [4, 4]
        self.camera.flash[82] = 4
        self.camera.memory[0xBEBB300A] = RUNNING.encode("utf-16-le")
        self.camera.next_label = NEW.encode("utf-16-le")
        self.camera.firmup_mtp = mtp_ops
        self.now, self.said, self.root_calls, self.ejected = 0.0, [], [], 0
        self.links: list[object] = []
        self.host = camflash.Host(
            open_link=self.open_link,
            products=self.products,
            root=self.root,
            eject=self.eject,
            storage_shell=shell_in_storage,
            log=tmp,
            say=self.said.append,
            wait=self.wait,
            clock=lambda: self.now,
            today=lambda: datetime.date(2026, 12, 18),
            root_ready=lambda: True,
            checks=self.checks,
        )
        self.checked: list[str] = []
        self.check_fails = False
        self.shell_in_storage = shell_in_storage

    def checks(self, data: object, image: camflash.Image, say: object) -> None:
        """The start-up checks, made up: the emulator runs only inside the real command (pre-flash), never here."""
        self.checked.append(image.sha)
        if self.check_fails:
            raise CheckError("boot-test failed")

    def open_link(self, mode: str) -> object:
        if mode == "storage" and not self.shell_in_storage:
            if self.camera.usb == "storage":
                return None  # macOS without root: confirmed by the product id
            raise UnavailableError("no camera 07b4:012e on USB")
        link = self.camera.open(mode)
        self.links.append(link)
        return link

    def products(self) -> list[int]:
        return {"mtp": [camshell.MTP_PID], "storage": [camshell.PID]}.get(self.camera.usb, [])

    def wait(self, seconds: float) -> None:
        self.now += seconds
        if self.camera.written is not None and self.camera.usb == "none" and self.now > 60:
            self.camera.power_cycle()  # the owner's two presses

    def eject(self) -> None:
        self.ejected += 1

    def root(self, argv: list[str], stdin: bytes) -> int:
        """A stand-in for the root entry: the same recipes on a Storage link."""
        self.root_calls.append(argv)
        while self.camera.down:  # the camera is still starting after the switch
            self.camera.down -= 1
        link = self.camera.open("storage")
        cam = camrecipes.Cam(link, self.said.append, self.wait, lambda: self.now)
        if argv == ["flash"]:
            camrecipes.flash(cam, link, flashgate.read_image(stdin))
            return 0
        opener = lambda mode: None if self.camera.usb == mode else self.camera.open(mode)  # noqa: E731
        camrecipes.usb_switch(cam, "storage", "mtp", opener)
        return 0

    def ops(self) -> list[int]:
        return [e[1] for link in self.links + [self.camera.connected] if link for e in getattr(link, "log") if e[0] == "firmup"]


def image(label: str = NEW) -> camflash.Image:
    return camflash.Image("test-build", IMAGE, label)


def test_over_mtp_when_the_running_build_has_the_operations(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    camflash.flash(DATA, image(), bench.host)
    assert bench.camera.written == IMAGE
    assert bench.root_calls == [] and bench.ejected == 0
    assert bench.camera.usb == "mtp"
    log = (tmp_path / "2026-12-18-test-build-usb.md").read_text()
    assert "Candidate, not flashed." in log and f"the camera reads label {NEW}" in log


def test_a_known_image_goes_over_storage_through_the_root_entry(tmp_path: Path, known: None) -> None:
    bench = Bench(tmp_path, mtp_ops=False)
    camflash.flash(DATA, image(), bench.host)
    assert bench.camera.written == IMAGE
    assert bench.root_calls == [["flash"], ["usb-switch", "mtp"]]
    assert bench.ejected == 1
    assert bench.camera.usb == "mtp"


def test_a_candidate_goes_over_storage_in_process_where_this_computer_has_the_shell(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=False, shell_in_storage=True)
    camflash.flash(DATA, image(), bench.host)
    assert bench.camera.written == IMAGE and bench.root_calls == []
    assert bench.camera.usb == "mtp"


def test_the_write_goes_once_and_only_after_the_check_passed(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    camflash.flash(DATA, image(), bench.host)
    ops = bench.ops()
    assert ops.count(camlink.FIRMUP_WRITE) == 1
    assert ops.index(camlink.FIRMUP_CHECK) < ops.index(camlink.FIRMUP_WRITE)


def test_a_failed_check_sends_no_write(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.check_passes = lambda data: False
    with pytest.raises(camrecipes.FlashFailed, match="did not pass"):
        camflash.flash(DATA, image(), bench.host)
    assert camlink.FIRMUP_WRITE not in bench.ops()
    assert bench.camera.written is None


def test_olympus_firmware_and_camera_tested_builds_are_known() -> None:
    known = flashgate.known(DATA)
    assert known["34d339ac3986ba8c10f494dbe2e4ae8f143ebf5bbfaa356e3ff9b7f40fc3e300"].startswith("OLY_E_101")
    pinned = DATA.build("webcam-7-pin-hole-wb")
    assert pinned.no_stabilizer is not None and pinned.no_stabilizer.sha256 in known


def test_a_low_battery_is_refused_before_any_firmware_operation(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.battery_level = 50
    with pytest.raises(CheckError, match="battery is at 50 %"):
        camflash.flash(DATA, image(), bench.host)
    assert bench.ops() == []


def test_an_unknown_running_build_is_refused(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.memory[0xBEBB300A] = "2001.01.01".encode("utf-16-le")
    with pytest.raises(CheckError, match="no known build"):
        camflash.flash(DATA, image(), bench.host)
    assert bench.ops() == []


def test_another_label_after_the_write_is_an_error(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    with pytest.raises(UnavailableError, match="did not take"):
        camflash.flash(DATA, image("2027.01.01"), bench.host)
    assert "Not proved" in (tmp_path / "2026-12-18-test-build-usb.md").read_text()


def test_storage_without_a_root_entry_is_refused_in_mtp(tmp_path: Path, known: None) -> None:
    bench = Bench(tmp_path, mtp_ops=False)
    bench.host.root_ready = lambda: False
    with pytest.raises(UnavailableError, match="no root entry"):
        camflash.flash(DATA, image(), bench.host)
    assert bench.camera.usb == "mtp" and bench.root_calls == []


def test_a_candidate_runs_the_start_up_checks_before_the_camera_is_opened(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.check_fails = True
    with pytest.raises(CheckError, match="boot-test failed"):
        camflash.flash(DATA, image(), bench.host)
    assert bench.checked == [hashlib.sha256(IMAGE).hexdigest()] and bench.links == []


def test_a_known_image_skips_the_start_up_checks(tmp_path: Path, known: None) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    camflash.flash(DATA, image(), bench.host)
    assert bench.checked == [] and bench.camera.written == IMAGE


def test_a_candidate_never_goes_to_the_root_entry(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=False)
    with pytest.raises(CheckError, match="writes only Olympus's firmware and camera-tested builds"):
        camflash.flash(DATA, image(), bench.host)
    assert bench.root_calls == [] and bench.camera.usb == "mtp"


def test_the_camera_side_of_a_checked_flash_runs_no_checks(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    camflash.flash(DATA, image(), bench.host, checked=True)
    assert bench.checked == [] and bench.camera.written == IMAGE


def test_flash_on_checks_here_and_sends_only_the_image(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[list[str], bytes]] = []
    checked: list[str] = []
    monkeypatch.setattr(camflash, "startup_checks", lambda data, img, say: checked.append(img.name))

    class Done:
        returncode = 0

    def run(argv: list[str], input: bytes) -> Done:
        calls.append((argv, input))
        return Done()

    monkeypatch.setattr(camflash.subprocess, "run", run)
    assert camflash.flash_on(DATA, image(), "USER@HOST:/path/to/epm2-tools", lambda text: None) == 0
    assert checked == ["test-build"]
    (argv, sent), = calls
    assert argv[:2] == ["ssh", "USER@HOST"] and sent == IMAGE
    assert "camera flash test-build --image-on-stdin 2027.02.99" in argv[2]


def test_start_up_checks_refuse_an_image_that_is_not_a_build(tmp_path: Path) -> None:
    with pytest.raises(CheckError, match="not a build"):
        camflash.startup_checks(DATA, image(), lambda text: None)


def test_a_passed_image_is_not_checked_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from epm2mod import pipeline

    data = RepoPaths(ROOT)
    monkeypatch.setattr(camflash, "PASSED", tmp_path / "passed")
    description = DATA.build("webcam-7-pin-hole-wb")
    img = camflash.Image("webcam-7-pin-hole-wb", IMAGE, "2027.02.15", description)
    (tmp_path / "passed").mkdir()
    (tmp_path / "passed" / img.sha).write_text("webcam-7-pin-hole-wb 2026-12-18")

    def never(*args: object, **kwargs: object) -> None:
        raise AssertionError("a check ran again")

    monkeypatch.setattr(pipeline, "build_image", never)
    camflash.startup_checks(data, img, lambda text: None)
