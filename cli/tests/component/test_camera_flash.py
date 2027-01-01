"""``epm2mod camera flash`` against the made-up camera: the image gate, the checks before a write, one write recipe over
MTP, the card route with the owner's card update, and the label after."""

from __future__ import annotations

import argparse
import datetime
import fcntl
import hashlib
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakecam import ALLOW, FakeCamera, FakeLink  # noqa: E402
from support import firmware_code, make_container  # noqa: E402

from epm2mod import camflash, camlink, camprim, camrecipes, cards, cardio, camshell, cli, flashlock  # noqa: E402
from epm2mod.camera import Camera  # noqa: E402
from epm2mod.errors import CheckError, UnavailableError  # noqa: E402
from epm2mod.paths import RepoPaths  # noqa: E402
from featurecases import case  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
DATA = RepoPaths(ROOT)
#: The build the made-up camera runs before the write: it has the USB operations (usb-tools-12).
RUNNING = "2027.02.15"
IMAGE = make_container([bytes(range(256)) * 700])  # an E-PM2 container of three chunks of SendObjectSplit
NEW = "2027.02.99"


@pytest.fixture
def known(monkeypatch: pytest.MonkeyPatch) -> None:
    """``IMAGE`` is a camera-tested build: no start-up checks."""
    real = camflash.known
    monkeypatch.setattr(camflash, "known", lambda data: {**real(data), hashlib.sha256(IMAGE).hexdigest(): "test"})


class Bench:
    """The made-up camera on a made-up computer: its bus, its card, its clock, and the owner's hands."""

    def __init__(self, tmp: Path, mtp_ops: bool) -> None:
        self.camera = FakeCamera()
        self.camera.usb = "mtp"
        self.camera.settings[82] = [4, 4]
        self.camera.settings[camflash.BACKLIT_LCD] = [8, 8]  # the stock 8 s
        self.camera.flash[82] = 4
        self.camera.memory[0xBEBB300A] = RUNNING.encode("utf-16-le")
        self.camera.next_label = NEW.encode("utf-16-le")
        self.camera.firmup_mtp = mtp_ops
        self.camera.gui = 0x6005  # the USB screen, where every good MTP flash started
        self.card = tmp / "card"
        (self.card / "DCIM").mkdir(parents=True)
        self.now, self.said, self.ejected = 0.0, [], []
        self.links: list[object] = []
        self.host = camflash.Host(
            open_link=self.open_link,
            products=self.products,
            card=self.mount,
            eject=self.ejected.append,
            log=tmp,
            say=self.said.append,
            wait=self.wait,
            clock=lambda: self.now,
            today=lambda: datetime.date(2026, 12, 18),
            checks=self.checks,
            screen_lock=tmp / "flash.lock",
            on_off=lambda: self.said.append("ON/OFF"),
        )
        #: what was true each time the flash read the backlight
        self.looks: list[dict[str, object]] = []
        self.camera.looked = self.look
        self.checked: list[str] = []
        self.check_fails = False

    def look(self) -> None:
        """The flash reads the backlight."""
        with flashlock.free(self.host.screen_lock) as free:
            self.looks.append({"backlight": self.camera.backlight, "lock free": free, "ops": list(self.ops())})

    def checks(self, data: object, image: camflash.Image, say: object) -> None:
        """The start-up checks, made up: the emulator runs only inside the real command (pre-flash), never here."""
        self.checked.append(image.sha)
        if self.check_fails:
            raise CheckError("boot-test failed")

    def open_link(self, mode: str) -> object:
        if mode == "storage":
            if self.camera.usb == "storage":
                return None  # macOS without root: confirmed by the product id
            raise UnavailableError("no camera 07b4:012e on USB")
        link = self.camera.open(mode)
        self.links.append(link)
        return link

    def mount(self) -> Path:
        assert self.camera.usb == "storage"
        return self.card

    def products(self) -> list[int]:
        return {"mtp": [camshell.MTP_PID], "storage": [camshell.PID]}.get(self.camera.usb, [])

    def wait(self, seconds: float) -> None:
        self.now += seconds
        if self.camera.written is not None and self.camera.usb == "none" and self.now > 60:
            self.camera.power_cycle()  # the owner's two presses
        update = self.card / cardio.FIRMWARE
        if self.ejected and self.camera.usb == "storage" and update.is_file() and self.camera.written is None:
            # the owner's card update, then the plug-in in MTP
            self.camera.written = update.read_bytes()
            self.camera.flash[82] = 4
            self.camera.power_cycle()

    def ops(self) -> list[int]:
        return [e[1] for link in self.links + [self.camera.connected] if link for e in getattr(link, "log") if e[0] == "firmup"]


def image(label: str = NEW) -> camflash.Image:
    return camflash.Image("test-build", IMAGE, label)


def test_over_mtp_when_the_running_build_has_the_operations(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    camflash.flash(DATA, image(), bench.host)
    assert bench.camera.written == IMAGE
    assert bench.ejected == []
    assert bench.camera.usb == "mtp"
    log = (tmp_path / "2026-12-18-test-build-usb.md").read_text()
    assert "Candidate, not flashed." in log and f"the camera reads label {NEW}" in log


@case("USB update", "The update writes the new firmware once, after the camera checked it.", covers=["usb_update/write"])
def test_the_write_goes_once_and_only_after_the_check_passed(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    camflash.flash(DATA, image(), bench.host)
    ops = bench.ops()
    assert ops.count(camlink.FIRMUP_WRITE) == 1
    assert ops.index(camlink.FIRMUP_CHECK) < ops.index(camlink.FIRMUP_WRITE)


@case("USB update", "When the camera finds the firmware damaged, nothing is written.", covers=["usb_update/check-fails"])
def test_a_failed_check_sends_no_write(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.check_passes = lambda data: False
    with pytest.raises(camrecipes.FlashFailed, match="did not pass"):
        camflash.flash(DATA, image(), bench.host)
    assert camlink.FIRMUP_WRITE not in bench.ops()
    assert bench.camera.written is None


@case("USB update", "When I pull the cable while the firmware goes over, nothing is written.", covers=["usb_update/cable-out-upload"])
def test_the_cable_pulled_in_the_upload_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    real, parts = FakeLink.firmup, 0

    def pulled(link: FakeLink, code: int, *args: object, **more: object) -> object:
        nonlocal parts
        parts += code == camlink.FIRMUP_SPLIT
        if parts == 2:
            link.gone = True
        return real(link, code, *args, **more)

    monkeypatch.setattr(FakeLink, "firmup", pulled)
    with pytest.raises(UnavailableError):
        camflash.flash(DATA, image(), bench.host)
    assert camlink.FIRMUP_WRITE not in bench.ops() and bench.camera.written is None


@case("USB update", "Started from live view, the update stops before it does anything.", covers=["usb_update/live-view"])
def test_live_view_left_by_a_webcam_session_is_refused_before_any_firmware_operation(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.gui = 0x5100
    with pytest.raises(camrecipes.FlashFailed, match="GUI state 0x5100, not its USB screen.*End any webcam session"):
        camflash.flash(DATA, image(), bench.host)
    assert bench.ops() == [] and bench.camera.written is None


def test_the_usb_screen_is_allowed_and_said_before_each_step(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    camflash.flash(DATA, image(), bench.host)
    assert bench.said.count("flash: GUI state 0x6005") == 2 and bench.camera.written == IMAGE


def test_live_view_after_the_light_check_stops_the_upload(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    # a webcam session started meanwhile
    bench.camera.looked = lambda: setattr(bench.camera, "gui", 0x5100)
    with pytest.raises(camrecipes.FlashFailed, match="0x5100"):
        camflash.flash(DATA, image(), bench.host)
    assert camlink.FIRMUP_INFO not in bench.ops() and camlink.FIRMUP_SPLIT not in bench.ops()


def test_olympus_firmware_and_camera_tested_builds_are_known() -> None:
    known = camflash.known(DATA)
    assert known["34d339ac3986ba8c10f494dbe2e4ae8f143ebf5bbfaa356e3ff9b7f40fc3e300"].startswith("OLY_E_101")
    pinned = DATA.build("webcam-7-pin-hole-wb")
    assert pinned.no_stabilizer is not None and pinned.no_stabilizer.sha256 in known


@case("USB update", "With a low battery, the update stops before it does anything.", covers=["usb_update/battery-low"])
def test_a_low_battery_is_refused_before_any_firmware_operation(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.battery_level = 50
    with pytest.raises(CheckError, match="battery is at 50 %"):
        camflash.flash(DATA, image(), bench.host)
    assert bench.ops() == []


def test_a_firmware_with_no_label_is_refused(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.memory[0xBEBB300A] = bytes(20)
    with pytest.raises(CheckError, match="no EPM2Mod label"):
        camflash.flash(DATA, image(), bench.host)
    assert bench.ops() == []


@case("USB update", "When the camera does not run the new version after the update, I am told so.", covers=["usb_update/wrong-version"])
def test_another_label_after_the_write_is_an_error(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    with pytest.raises(UnavailableError, match="did not take"):
        camflash.flash(DATA, image("2027.01.01"), bench.host)
    assert "Not proved" in (tmp_path / "2026-12-18-test-build-usb.md").read_text()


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
        stdout = b"/tmp/tmp.abc\n"

    def run(argv: list[str], input: bytes = b"", capture_output: bool = False) -> Done:
        calls.append((argv, input))
        return Done()

    monkeypatch.setattr(camflash.subprocess, "run", run)
    assert camflash.flash_on(DATA, image(), "USER@HOST:/path/to/epm2-tools", lambda text: None) == 0
    assert checked == ["test-build"]
    (copy, sent), (flash, _) = calls
    assert copy[:2] == ["ssh", "USER@HOST"] and sent == IMAGE
    # the camera's side runs on a terminal, so that Ctrl-C there ends it
    assert flash[:3] == ["ssh", "-t", "USER@HOST"]
    assert "camera flash test-build --image-on-stdin 2027.02.99 < /tmp/tmp.abc" in flash[3]


def test_the_computer_with_the_camera_keeps_the_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """After a flash that another computer checked, the camera cases here find its pass; after a failed flash they do not."""
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=SimpleNamespace(read=lambda: IMAGE)))
    ctx: Any = SimpleNamespace(checkout=lambda: RepoPaths(tmp_path))
    names = {"build": "test-build", "image_on_stdin": NEW, "olympus_firmware": False, "no_stabilizer": False, "mac": None}
    sha = hashlib.sha256(IMAGE).hexdigest()

    def fails(*_: object, **__: object) -> None:
        raise CheckError("no")

    monkeypatch.setattr(Camera, "flash", fails)
    with pytest.raises(CheckError):
        cli._cam_flash(argparse.Namespace(**names), ctx)
    assert camflash.checks_passed(RepoPaths(tmp_path), sha) == ""
    monkeypatch.setattr(Camera, "flash", lambda *_, **__: None)
    assert cli._cam_flash(argparse.Namespace(**names), ctx) == 0
    assert camflash.checks_passed(RepoPaths(tmp_path), sha).startswith("test-build ")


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


@pytest.mark.parametrize("no_stabilizer", [False, True])
def test_the_menus_of_both_images_of_a_build_are_compared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_stabilizer: bool
) -> None:
    from epm2mod import pipeline

    monkeypatch.setattr(camflash, "PASSED", tmp_path / "passed")
    description = RepoPaths(ROOT).build("webcam-19")
    assert description.menu_differs is not None
    if no_stabilizer:
        description = description.with_no_stabilizer()
    img = camflash.Image(description.name, IMAGE, "2027.03.12", description)
    monkeypatch.setattr(camflash, "read_stock", lambda *_: b"")
    monkeypatch.setattr(pipeline, "load_specs", lambda *_: [])
    monkeypatch.setattr(pipeline, "build_image", lambda *_: (IMAGE, img.sha))
    monkeypatch.setattr(pipeline, "check_free_space", lambda *_: "free space: pass")
    monkeypatch.setattr(pipeline, "check_in_emulator", lambda *_: [])
    ran: list[list[str]] = []

    def run(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        ran.append(argv)
        return subprocess.CompletedProcess(argv, 0, "pass", "")

    monkeypatch.setattr(camflash.subprocess, "run", run)
    said: list[str] = []
    camflash.startup_checks(RepoPaths(ROOT), img, said.append)
    assert ran[-1][1:] == ["flash", "webcam-19"]
    assert "flash: menu comparison: pass" in said


def test_the_card_route_without_the_mtp_operations(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bench = Bench(tmp_path, mtp_ops=False)
    monkeypatch.setenv(cards.TEST_CARDS_ENV, str(bench.card))
    camflash.flash(DATA, image(), bench.host)
    assert (bench.card / cardio.FIRMWARE).read_bytes() == IMAGE
    assert bench.ejected == [bench.card]
    assert bench.camera.written == IMAGE and bench.camera.usb == "mtp"
    assert bench.ops() == [camlink.FIRMUP_MODE]  # only the probe: no write over USB
    assert any("Press and hold OK" in line for line in bench.said)
    assert f"the camera reads label {NEW}" in (tmp_path / "2026-12-18-test-build-usb.md").read_text()


def test_the_card_route_runs_the_start_up_checks_too(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=False)
    bench.check_fails = True
    with pytest.raises(CheckError):
        camflash.flash(DATA, image(), bench.host)
    assert not (bench.card / cardio.FIRMWARE).exists() and bench.camera.usb == "mtp"


class CardWrites:
    """0x948B cardwrite of a webcam-9 camera, as cardw.s answers it, on the made-up camera's card."""

    def __init__(self, camera: FakeCamera) -> None:
        self.camera, self.path, self.data = camera, "", b""

    def request(self, code, params, send=None, receive=False, limit=0):  # noqa: ANN001, ANN201 (a PtpLink)
        assert code == 0x948B
        if params == [1]:
            self.path, self.data = send.decode("ascii"), b""
            return 0x2001, [0], b""
        if params == [2]:
            self.data += send
            return 0x2001, [len(self.data)], b""
        self.camera.card[self.path] = self.data
        return 0x2001, [len(self.data)], b""


def test_the_card_route_over_mtp_when_the_running_build_writes_card_files(tmp_path: Path) -> None:
    """A build with card writes over MTP (webcam-9) but, made up here, no update operations: the camera writes the
    update file to its card over MTP, with no switch to USB mode Storage, and the owner starts the card update."""
    import threading

    bench = Bench(tmp_path, mtp_ops=False)
    bench.camera.memory[0xBEBB300A] = b"2027.02.26".decode().encode("utf-16-le")
    bench.camera.memory.update(firmware_code(["data/specs/usb-card-write.json"]))
    writes = CardWrites(bench.camera)
    opened = bench.open_link

    def open_link(mode: str) -> object:
        link = opened(mode)
        if link is not None:
            link.wrap, link.lock = writes, threading.Lock()  # type: ignore[attr-defined]
        return link

    bench.host.open_link = open_link
    waited = bench.wait

    def wait(seconds: float) -> None:  # the owner's card update of the file the camera wrote
        update = bench.camera.card.get("C:\\" + cardio.FIRMWARE.replace("/", "\\"))
        if update is not None and bench.camera.usb == "mtp" and bench.camera.written is None:
            bench.camera.usb = "none"  # step 1: the cable out
        elif update is not None and bench.camera.written is None:
            bench.camera.written = update  # the card update, then the plug-in in MTP
            bench.camera.power_cycle()
        waited(seconds)

    bench.host.wait = wait
    camflash.flash(DATA, image(), bench.host)
    assert bench.camera.card["C:\\DCOLYMP\\E1019999.BIN"] == IMAGE
    assert bench.ejected == [] and bench.camera.usb == "mtp"  # no Storage, no card on the computer
    assert bench.ops() == [camlink.FIRMUP_MODE]
    assert any("Press and hold OK" in line for line in bench.said)

# ---- the screen gate: the write over MTP goes only with the lock held, the backlight read as on


def test_the_write_goes_with_the_backlight_on(tmp_path: Path) -> None:
    """A camera whose backlight was switched off: the flash switches it on before anything is uploaded."""
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.backlight = 0
    camflash.flash(DATA, image(), bench.host)
    assert bench.camera.lit_at_write == 1 and bench.camera.written == IMAGE
    (look,) = bench.looks
    # read once, with the backlight already on, the lock held, and nothing but the probe sent yet: the probe
    # (0x911C) goes first, so webcam-10's firmware holds the screen on from before the reading (usb-screen, action 8)
    assert look == {"backlight": 1, "lock free": False, "ops": look["ops"]} and set(look["ops"]) == {camlink.FIRMUP_MODE}
    # the caller presses ON/OFF once the camera left USB to write
    assert bench.said.index("ON/OFF") == bench.said.index("flash: written; the camera left USB to update itself") + 1
    with flashlock.free(bench.host.screen_lock) as free:
        assert free  # the lock is let go once the camera is back


@pytest.mark.parametrize("fault", ["dark", "backlight refused", "lock held"])
@case("USB update", "Without a lit screen, nothing is written.", covers=["usb_update/screen-dark"])
def test_no_write_without_the_lock_and_a_lit_screen(tmp_path: Path, fault: str) -> None:
    """Each failed part of the gate stops the flash before the upload: nothing goes to the camera's flash."""
    bench = Bench(tmp_path, mtp_ops=True)
    other = None
    if fault == "dark":  # the camera says yes and stays dark
        bench.camera.looked = lambda: setattr(bench.camera, "backlight", 0)
    elif fault == "backlight refused":
        bench.camera.backlight_answer = "CameraCommon::ctrlLcdBacklight, 1\nAPI_ERROR_FAILED"
    else:
        other = open(bench.host.screen_lock, "w")  # another program holds the lock and never lets go
        fcntl.flock(other, fcntl.LOCK_EX)
    with pytest.raises(CheckError, match="nothing was written"):
        camflash.flash(DATA, image(), bench.host)
    assert set(bench.ops()) == {camlink.FIRMUP_MODE} and bench.camera.written is None
    if other is not None:
        assert bench.looks == [] and bench.now >= camflash.LOCK_WAIT
        other.close()


def test_no_backlight_off_while_the_flash_holds_the_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The webcam server's off (camprim.backlight 0) is refused during a flash, and sent again after it."""
    monkeypatch.setenv("EPM2MOD_SUPPORT", str(tmp_path))
    bench = Bench(tmp_path, mtp_ops=True)
    offs: list[str] = []

    def another() -> None:
        with pytest.raises(PermissionError, match="screen lock"):
            camprim.backlight(bench.camera.connected, 0)
        offs.append("refused")

    bench.camera.looked = another
    camflash.flash(DATA, image(), bench.host)
    assert offs == ["refused"] and bench.camera.lit_at_write == 1
    link = bench.open_link("mtp")
    assert "API_SUCCESS" in camprim.backlight(link, 0) and bench.camera.backlight == 0


def test_the_write_operation_needs_the_proof(tmp_path: Path) -> None:
    """The transport refuses UpdateInitiate without camlink.ScreenLit and sends nothing."""
    sent: list[int] = []

    class Wrap:
        def request(self, code, params, send=None, receive=False, limit=0):  # noqa: ANN001, ANN201 (a PtpLink)
            sent.append(code)
            return camlink.OK, [], b""

    link = camlink.PtpTransport(Wrap(), camshell.Guard(ALLOW), lambda: None)  # type: ignore[arg-type]
    with pytest.raises(PermissionError, match="lit screen"):
        link.firmup(camlink.FIRMUP_WRITE, [])
    assert sent == []
    link.firmup(camlink.FIRMUP_WRITE, [], lit=camlink.ScreenLit())
    assert sent == [camlink.FIRMUP_WRITE]


def test_the_flash_waits_for_a_backlight_send_on_its_way(tmp_path: Path) -> None:
    """A sender holds the lock shared while it sends: the flash takes the lock only after that send ends."""
    path = tmp_path / "flash.lock"
    sender = open(path, "w")
    fcntl.flock(sender, fcntl.LOCK_SH)
    waits: list[float] = []

    def sleep(seconds: float) -> None:
        waits.append(seconds)
        sender.close()  # the send ends

    with flashlock.hold(path, 30.0, sleep, lambda: 0.0):
        with flashlock.free(path) as free:
            assert not free
    assert waits == [0.2]


# ---- Backlit LCD: Hold while the camera updates, the camera's own value back on every path


def _watch_backlit(bench: Bench) -> list[list[int]]:
    """Record setting 161 (stored, current) each time the flash reads the backlight."""
    seen: list[list[int]] = []
    bench.camera.looked = lambda: seen.append(list(bench.camera.settings[camflash.BACKLIT_LCD]))
    return seen


def test_backlit_lcd_is_hold_for_the_write_and_back_after_the_restart(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    seen = _watch_backlit(bench)
    camflash.flash(DATA, image(), bench.host)
    assert seen == [[camflash.HOLD, camflash.HOLD]] and bench.camera.written == IMAGE
    assert bench.camera.settings[camflash.BACKLIT_LCD] == [8, 8]
    said = "\n".join(bench.said)
    assert said.index("set to Hold; it was 8 (stored), 8 (current)") < said.index("flash: written;")
    assert said.index("flash: written;") < said.index("setting 161 written back to 8 (stored) and 8 (current)")


@pytest.mark.parametrize("path", ["dark", "backlight refused", "lock held", "check failed", "Ctrl-C"])
def test_backlit_lcd_is_back_when_nothing_is_written(tmp_path: Path, path: str) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.settings[camflash.BACKLIT_LCD] = [30, 30]
    other = None
    error: type[BaseException] = CheckError
    if path == "dark":
        bench.camera.looked = lambda: setattr(bench.camera, "backlight", 0)
    elif path == "backlight refused":
        bench.camera.backlight_answer = "CameraCommon::ctrlLcdBacklight, 1\nAPI_ERROR_FAILED"
    elif path == "lock held":
        other = open(bench.host.screen_lock, "w")
        fcntl.flock(other, fcntl.LOCK_EX)
    elif path == "check failed":
        bench.camera.check_passes = lambda data: False
        error = camrecipes.FlashFailed
    else:

        def interrupt() -> None:
            raise KeyboardInterrupt

        bench.camera.looked = interrupt
        error = KeyboardInterrupt
    with pytest.raises(error):
        camflash.flash(DATA, image(), bench.host)
    assert bench.camera.written is None
    assert bench.camera.settings[camflash.BACKLIT_LCD] == [30, 30]
    assert any("set to Hold; it was 30" in line for line in bench.said)
    assert "setting 161 written back to 30 (stored) and 30 (current)" in bench.said
    if other is not None:
        other.close()


@case("USB update", "When the camera does not come back after the update, I am told how to get my settings back.", covers=["usb_update/never-back"])
def test_a_camera_that_never_comes_back_gets_the_restore_command(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.host.wait = lambda seconds: setattr(bench, "now", bench.now + seconds)  # no presses: no restart
    with pytest.raises(UnavailableError):
        camflash.flash(DATA, image(), bench.host)
    assert bench.camera.written == IMAGE
    assert bench.camera.settings[camflash.BACKLIT_LCD] == [camflash.HOLD, camflash.HOLD]
    (hint,) = [line for line in bench.said if "may still be Hold" in line]
    assert "send app Set_CameraUserInfo 161 8\\nsend app Set_CameraInfo 161 8\\n" in hint
    assert "epm2mod camera run backlit " in hint


def test_a_failed_restore_after_the_restart_gets_the_restore_command(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    waited = bench.wait

    def wait(seconds: float) -> None:
        waited(seconds)
        if bench.camera.written is not None:
            bench.camera.stuck.add(camflash.BACKLIT_LCD)  # the camera back on its update keeps Hold

    bench.host.wait = wait
    camflash.flash(DATA, image(), bench.host)
    assert any("setting 161 not written back to 8" in line for line in bench.said)
    assert any("may still be Hold, not 8 s" in line for line in bench.said)


def test_another_camera_after_the_write_keeps_its_own_backlit_lcd(tmp_path: Path) -> None:
    """The owner plugs in another camera while the flash waits: the first one's Backlit LCD is not written to it."""
    bench = Bench(tmp_path, mtp_ops=True)
    waited = bench.wait

    def wait(seconds: float) -> None:
        waited(seconds)
        if bench.camera.written is not None:
            bench.camera.serial = "ABC000002"
            bench.camera.settings[camflash.BACKLIT_LCD] = [60, 60]

    bench.host.wait = wait
    camflash.flash(DATA, image(), bench.host)
    assert bench.camera.settings[camflash.BACKLIT_LCD] == [60, 60]
    assert any("may still be Hold, not 8 s" in line for line in bench.said)


def test_camera_flash_gives_the_callers_step_to_the_flash(monkeypatch: pytest.MonkeyPatch) -> None:
    """``Camera.flash`` adds nothing of its own: the image, the ON/OFF step and ``checked`` reach ``camflash``."""
    got: list[object] = []
    monkeypatch.setattr(camflash, "flash", lambda data, img, host, checked: got.extend((data, img, host.on_off, host.log, checked)))
    step, firmware = lambda: None, image()
    Camera.flash(DATA, firmware, step, checked=True)
    assert got == [DATA, firmware, step, DATA.camera_log, True]
