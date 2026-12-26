"""``epm2mod camera flash`` against the made-up camera: the image gate, the checks before a write, one write recipe over
MTP, the card route with the owner's card update, and the label after."""

from __future__ import annotations

import datetime
import fcntl
import hashlib
import os
import pty
import select
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakecam import ALLOW, FakeCamera, FakeLink  # noqa: E402
from support import firmware_code, make_container  # noqa: E402

from epm2mod import camflash, camlink, camprim, camrecipes, cards, cardio, camshell, flashlock  # noqa: E402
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
            confirm=self.confirm,
        )
        #: the owner's answer to the screen question, and what was true each time it was asked
        self.answer = True
        self.asked: list[dict[str, object]] = []
        self.checked: list[str] = []
        self.check_fails = False

    def confirm(self, question: str) -> bool:
        """The owner looks at the camera and answers ``answer``."""
        with flashlock.free(self.host.screen_lock) as free:
            self.asked.append({"backlight": self.camera.backlight, "lock free": free, "ops": list(self.ops())})
        return self.answer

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


def test_live_view_after_the_owners_answer_stops_the_upload(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    answer = bench.confirm

    def confirm(question: str) -> bool:
        bench.camera.gui = 0x5100  # a webcam session started while the owner looked
        return answer(question)

    bench.host.confirm = confirm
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
    # the camera's side runs on a terminal, so the owner can answer the screen question there
    assert flash[:3] == ["ssh", "-t", "USER@HOST"]
    assert "camera flash test-build --image-on-stdin 2027.02.99 < /tmp/tmp.abc" in flash[3]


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

# ---- the screen gate: the write over MTP goes only with the lock held, the backlight on and the owner's yes


def test_the_write_goes_with_the_backlight_on_and_the_owners_yes(tmp_path: Path) -> None:
    """A camera whose backlight was switched off: the flash switches it on before anything is uploaded."""
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.backlight = 0
    camflash.flash(DATA, image(), bench.host)
    assert bench.camera.lit_at_write == 1 and bench.camera.written == IMAGE
    (asked,) = bench.asked
    # asked once, with the backlight already on, the lock held, and nothing but the probe sent yet: the probe
    # (0x911C) goes first, so webcam-10's firmware holds the screen on from before the question (usb-screen, action 8)
    assert asked == {"backlight": 1, "lock free": False, "ops": asked["ops"]} and set(asked["ops"]) == {camlink.FIRMUP_MODE}
    with flashlock.free(bench.host.screen_lock) as free:
        assert free  # the lock is let go once the camera is back


@pytest.mark.parametrize("answer", ["no", "backlight refused", "lock held"])
@case("USB update", "Without a lit screen and my yes, nothing is written.", covers=["usb_update/answer-no"])
def test_no_write_without_the_lock_the_backlight_and_a_yes(tmp_path: Path, answer: str) -> None:
    """Each failed part of the gate stops the flash before the upload: nothing goes to the camera's flash."""
    bench = Bench(tmp_path, mtp_ops=True)
    other = None
    if answer == "no":
        bench.answer = False
    elif answer == "backlight refused":
        bench.camera.backlight_answer = "CameraCommon::ctrlLcdBacklight, 1\nAPI_ERROR_FAILED"
    else:
        other = open(bench.host.screen_lock, "w")  # another program holds the lock and never lets go
        fcntl.flock(other, fcntl.LOCK_EX)
    with pytest.raises(CheckError, match="nothing was written"):
        camflash.flash(DATA, image(), bench.host)
    assert set(bench.ops()) == {camlink.FIRMUP_MODE} and bench.camera.written is None
    if other is not None:
        assert bench.asked == [] and bench.now >= camflash.LOCK_WAIT
        other.close()


def test_no_backlight_off_while_the_flash_holds_the_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The webcam server's off (camprim.backlight 0) is refused during a flash, and sent again after it."""
    monkeypatch.setenv("EPM2MOD_SUPPORT", str(tmp_path))
    bench = Bench(tmp_path, mtp_ops=True)
    offs: list[str] = []

    def owner(question: str) -> bool:
        with pytest.raises(PermissionError, match="screen lock"):
            camprim.backlight(bench.camera.connected, 0)
        offs.append("refused")
        return True

    bench.host.confirm = owner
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


# ---- Backlit LCD: Hold while the owner looks and the camera updates, the camera's own value back on every path


def _watch_backlit(bench: Bench) -> list[list[int]]:
    """Record setting 161 (stored, current) each time the owner is asked."""
    seen: list[list[int]] = []
    answer = bench.confirm

    def confirm(question: str) -> bool:
        seen.append(list(bench.camera.settings[camflash.BACKLIT_LCD]))
        return answer(question)

    bench.host.confirm = confirm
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


@pytest.mark.parametrize("path", ["answered n", "backlight refused", "lock held", "check failed", "Ctrl-C"])
def test_backlit_lcd_is_back_when_nothing_is_written(tmp_path: Path, path: str) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.settings[camflash.BACKLIT_LCD] = [30, 30]
    other = None
    error: type[BaseException] = CheckError
    if path == "answered n":
        bench.answer = False
    elif path == "backlight refused":
        bench.camera.backlight_answer = "CameraCommon::ctrlLcdBacklight, 1\nAPI_ERROR_FAILED"
    elif path == "lock held":
        other = open(bench.host.screen_lock, "w")
        fcntl.flock(other, fcntl.LOCK_EX)
    elif path == "check failed":
        bench.camera.check_passes = lambda data: False
        error = camrecipes.FlashFailed
    else:

        def interrupt(question: str) -> bool:
            raise KeyboardInterrupt

        bench.host.confirm = interrupt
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


# ---- the owner's answer on a real terminal (a pseudo-terminal): a terminal is not seekable


def _read_until(fd: int, marker: bytes) -> bytes:
    """Read the terminal's other side until ``marker`` shows (the question), at most 10 s."""
    seen, end = b"", time.monotonic() + 10
    while marker not in seen and time.monotonic() < end:
        if select.select([fd], [], [], 0.1)[0]:
            seen += os.read(fd, 1024)
    return seen


@pytest.mark.parametrize("typed, answer", [(b"y\n", True), (b"yes\n", True), (b"n\n", False), (b"\n", False)])
def test_the_owner_answers_on_a_terminal(typed: bytes, answer: bool) -> None:
    """The question shows on the terminal, and the answer typed after it decides."""
    master, slave = os.openpty()
    result: list[bool] = []
    asking = threading.Thread(target=lambda: result.append(camflash.ask_owner("Lit?", os.ttyname(slave))))
    asking.start()
    assert b"Lit? [y/N] " in _read_until(master, b"[y/N] ")
    os.write(master, typed)
    asking.join(10)
    os.close(master), os.close(slave)
    assert result == [answer]


def test_a_y_typed_before_the_question_does_not_count() -> None:
    """Only an answer to this question counts: input waiting before it is dropped."""
    master, slave = os.openpty()
    os.write(master, b"y\n")
    time.sleep(0.2)
    result: list[bool] = []
    asking = threading.Thread(target=lambda: result.append(camflash.ask_owner("Lit?", os.ttyname(slave))))
    asking.start()
    _read_until(master, b"[y/N] ")
    os.write(master, b"n\n")
    asking.join(10)
    os.close(master), os.close(slave)
    assert result == [False]


def test_the_camera_side_of_mac_reads_the_y_from_its_terminal_not_its_stdin(tmp_path: Path) -> None:
    """As ssh -t runs the camera's side: a pseudo-terminal as its controlling terminal and stdin from the image file
    (`< FILE`). The operator types y on the terminal after the question shows; the image's bytes never answer."""
    image_file = tmp_path / "image.bin"
    image_file.write_bytes(b"y\n" * 100)  # stdin that would say yes if it were read
    pid, master = pty.fork()
    if pid == 0:  # the camera's side
        try:
            fd = os.open(image_file, os.O_RDONLY)
            os.dup2(fd, 0)
            os._exit(0 if camflash.ask_owner(camflash.SCREEN_QUESTION) else 1)
        finally:
            os._exit(2)
    shown = _read_until(master, b"[y/N] ")
    os.write(master, b"y\n")
    _, status = os.waitpid(pid, 0)
    os.close(master)
    assert camflash.SCREEN_QUESTION.encode() in shown
    assert os.waitstatus_to_exitcode(status) == 0


@pytest.mark.parametrize("typed, status", [(b"y\n", 0), (b"n\n", 5)])
def test_confirm_only_asks_on_the_terminal_and_opens_no_camera(tmp_path: Path, typed: bytes, status: int) -> None:
    """``--confirm-only`` on the camera's side of --mac: the question shows on the terminal, y exits 0 and n 5, and
    no camera link opens (there is no camera here)."""
    image_file = tmp_path / "image.bin"
    image_file.write_bytes(b"y\n" * 100)
    pid, master = pty.fork()
    if pid == 0:
        try:
            os.dup2(os.open(image_file, os.O_RDONLY), 0)
            os.chdir(ROOT)
            argv = ["camera", "flash", "test-build", "--image-on-stdin", "none", "--confirm-only"]
            os.execv(sys.executable, [sys.executable, "-m", "epm2mod", *argv])
        finally:
            os._exit(2)
    assert b"[y/N] " in _read_until(master, b"[y/N] ")
    os.write(master, typed)
    _, code = os.waitpid(pid, 0)
    os.close(master)
    assert os.waitstatus_to_exitcode(code) == status


def test_flash_on_passes_confirm_only_to_the_camera_side(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    class Done:
        returncode = 0
        stdout = b"/tmp/tmp.abc\n"

    def run(argv: list[str], input: bytes = b"", capture_output: bool = False) -> Done:
        calls.append(argv)
        return Done()

    monkeypatch.setattr(camflash, "startup_checks", lambda data, img, say: None)
    monkeypatch.setattr(camflash.subprocess, "run", run)
    assert camflash.flash_on(DATA, image(), "USER@HOST:/path/to/dir", lambda text: None, confirm_only=True) == 0
    assert "--image-on-stdin 2027.02.99 --confirm-only < /tmp/tmp.abc" in calls[1][3]
