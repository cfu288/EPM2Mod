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


def sign(tmp: Path, sha: str, namespace: str = flashgate.NAMESPACE) -> tuple[bytes, Path]:
    """Sign ``sha`` with a new key, as CI does; return the signature and an allowed-signers file for the key."""
    key = tmp / "key"
    if not key.exists():
        subprocess.run(
            [str(flashgate.SSH_KEYGEN), "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True
        )
    message = tmp / "sha"
    message.write_text(sha)
    subprocess.run(
        [str(flashgate.SSH_KEYGEN), "-q", "-Y", "sign", "-f", str(key), "-n", namespace, str(message)],
        check=True,
    )
    signers = tmp / "allowed_signers"
    signers.write_text(f"{flashgate.IDENTITY} {(tmp / 'key.pub').read_text()}")
    return (tmp / "sha.sig").read_bytes(), signers


@pytest.fixture
def signed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> bytes:
    """CI's signature of ``IMAGE``, with its key as the trusted one."""
    signature, signers = sign(tmp_path, hashlib.sha256(IMAGE).hexdigest())
    monkeypatch.setattr(flashgate, "SIGNERS", signers)
    return signature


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
        )
        self.shell_in_storage = shell_in_storage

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
            image, _ = flashgate.unframe(stdin)
            camrecipes.flash(cam, link, image)
            return 0
        opener = lambda mode: None if self.camera.usb == mode else self.camera.open(mode)  # noqa: E731
        camrecipes.usb_switch(cam, "storage", "mtp", opener)
        return 0

    def ops(self) -> list[int]:
        return [e[1] for link in self.links + [self.camera.connected] if link for e in getattr(link, "log") if e[0] == "firmup"]


def image(label: str = NEW) -> camflash.Image:
    return camflash.Image("test-build", IMAGE, label)


def test_over_mtp_when_the_running_build_has_the_operations(tmp_path: Path, signed: bytes) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    camflash.flash(DATA, image(), signed, bench.host)
    assert bench.camera.written == IMAGE
    assert bench.root_calls == [] and bench.ejected == 0
    assert bench.camera.usb == "mtp"
    log = (tmp_path / "2026-12-18-test-build-usb.md").read_text()
    assert "Candidate, not flashed." in log and f"the camera reads label {NEW}" in log


def test_over_storage_through_the_root_entry_without_the_mtp_operations(tmp_path: Path, signed: bytes) -> None:
    bench = Bench(tmp_path, mtp_ops=False)
    camflash.flash(DATA, image(), signed, bench.host)
    assert bench.camera.written == IMAGE
    assert bench.root_calls == [["flash"], ["usb-switch", "mtp"]]
    assert bench.ejected == 1
    assert bench.camera.usb == "mtp"


def test_over_storage_in_process_where_this_computer_has_the_shell(tmp_path: Path, signed: bytes) -> None:
    bench = Bench(tmp_path, mtp_ops=False, shell_in_storage=True)
    camflash.flash(DATA, image(), signed, bench.host)
    assert bench.camera.written == IMAGE and bench.root_calls == []
    assert bench.camera.usb == "mtp"


def test_the_write_goes_once_and_only_after_the_check_passed(tmp_path: Path, signed: bytes) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    camflash.flash(DATA, image(), signed, bench.host)
    ops = bench.ops()
    assert ops.count(camlink.FIRMUP_WRITE) == 1
    assert ops.index(camlink.FIRMUP_CHECK) < ops.index(camlink.FIRMUP_WRITE)


def test_a_failed_check_sends_no_write(tmp_path: Path, signed: bytes) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.check_passes = lambda data: False
    with pytest.raises(camrecipes.FlashFailed, match="did not pass"):
        camflash.flash(DATA, image(), signed, bench.host)
    assert camlink.FIRMUP_WRITE not in bench.ops()
    assert bench.camera.written is None


def test_an_unsigned_image_is_refused_before_the_camera_is_opened(tmp_path: Path) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    with pytest.raises(CheckError, match="no valid CI signature"):
        camflash.flash(DATA, image(), b"", bench.host)
    assert bench.links == []


def test_a_signature_of_another_namespace_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    signature, signers = sign(tmp_path, hashlib.sha256(IMAGE).hexdigest(), namespace="other")
    monkeypatch.setattr(flashgate, "SIGNERS", signers)
    with pytest.raises(CheckError):
        flashgate.allowed(DATA, IMAGE, signature)


def test_olympus_firmware_and_camera_tested_builds_need_no_signature() -> None:
    known = flashgate.known(DATA)
    assert known["34d339ac3986ba8c10f494dbe2e4ae8f143ebf5bbfaa356e3ff9b7f40fc3e300"].startswith("OLY_E_101")
    pinned = DATA.build("webcam-7-pin-hole-wb")
    assert pinned.no_stabilizer is not None and pinned.no_stabilizer.sha256 in known


def test_a_low_battery_is_refused_before_any_firmware_operation(tmp_path: Path, signed: bytes) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.battery_level = 50
    with pytest.raises(CheckError, match="battery is at 50 %"):
        camflash.flash(DATA, image(), signed, bench.host)
    assert bench.ops() == []


def test_an_unknown_running_build_is_refused(tmp_path: Path, signed: bytes) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    bench.camera.memory[0xBEBB300A] = "2001.01.01".encode("utf-16-le")
    with pytest.raises(CheckError, match="no known build"):
        camflash.flash(DATA, image(), signed, bench.host)
    assert bench.ops() == []


def test_another_label_after_the_write_is_an_error(tmp_path: Path, signed: bytes) -> None:
    bench = Bench(tmp_path, mtp_ops=True)
    with pytest.raises(UnavailableError, match="did not take"):
        camflash.flash(DATA, image("2027.01.01"), signed, bench.host)
    assert "Not proved" in (tmp_path / "2026-12-18-test-build-usb.md").read_text()


def test_a_menu_build_needs_its_menu_comparison(tmp_path: Path) -> None:
    description = DATA.build("armed-1")
    assert description.menu_differs is not None
    with pytest.raises(CheckError, match="flash mode on armed-1"):
        camflash.menus_checked(DATA, camflash.Image("armed-1", IMAGE, "x", description))


def test_the_frame_holds_the_signature_and_the_image() -> None:
    assert flashgate.unframe(flashgate.frame(IMAGE, b"sig")) == (IMAGE, b"sig")
    with pytest.raises(CheckError):
        flashgate.unframe(b"99\nshort")


def test_storage_without_a_root_entry_is_refused_in_mtp(tmp_path: Path, signed: bytes) -> None:
    bench = Bench(tmp_path, mtp_ops=False)
    bench.host.root_ready = lambda: False
    with pytest.raises(UnavailableError, match="no root entry"):
        camflash.flash(DATA, image(), signed, bench.host)
    assert bench.camera.usb == "mtp" and bench.root_calls == []
