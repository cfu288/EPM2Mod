"""The root entry's rules against the made-up camera: each test fails when its rule is taken out of ``rootentry``.

- the data root is the install's, never the current folder;
- no project lookup from the current folder at all;
- an image needs Olympus's sha256, a camera-tested sha256 of the install's data, or CI's signature;
- exactly one Olympus device on the bus;
- the write goes only after the camera's check passed;
- the install is root's alone.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakecam import FakeCamera  # noqa: E402
from support import make_container  # noqa: E402

from epm2mod import camlink, catalogue, flashgate, paths, rootentry  # noqa: E402
from epm2mod.errors import CheckError  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
IMAGE = make_container([bytes(range(256)) * 300, b"\x01" * 4096])
SHA = hashlib.sha256(IMAGE).hexdigest()


def install_data(tmp: Path) -> Path:
    """A data root like the install's: this checkout's data, with one more build, camera-tested as ``IMAGE``."""
    top = tmp / "src"
    (top / "data" / "builds").mkdir(parents=True)
    shutil.copy(ROOT / "epm2mod.json", top)
    for entry in (ROOT / "data").iterdir():
        if entry.name != "builds":
            (top / "data" / entry.name).symlink_to(entry)
    for entry in (ROOT / "data" / "builds").iterdir():
        (top / "data" / "builds" / entry.name).symlink_to(entry)
    tested = json.loads((ROOT / "data" / "builds" / "card-looks.json").read_text())
    tested["sha256"] = SHA
    (top / "data" / "builds" / "install-only.json").write_text(json.dumps(tested))
    return top


class Bench:
    """The made-up camera in USB mode Storage on a bus of one device."""

    def __init__(self) -> None:
        self.camera = FakeCamera()
        self.camera.usb = "storage"
        self.camera.settings[82] = [0, 0]
        self.camera.flash[82] = 0
        self.opened = 0
        self.link: object = None
        self.devices: list[int] | None = None
        self.now = 0.0
        self.bus = rootentry.Bus(
            products=self.products,
            storage=self.storage,
            say=lambda text: None,
            wait=self.wait,
            clock=lambda: self.now,
        )

    def products(self) -> list[int]:
        if self.devices is not None:
            return self.devices
        return {"mtp": [0x012F], "storage": [0x012E]}.get(self.camera.usb, [])

    def storage(self, allow: object) -> object:
        self.opened += 1
        self.link = self.camera.open("storage")
        return self.link

    def wait(self, seconds: float) -> None:
        self.now += seconds

    def ops(self) -> list[int]:
        return [e[1] for e in getattr(self.link, "log", []) if e[0] == "firmup"]


@pytest.fixture
def bench(monkeypatch: pytest.MonkeyPatch) -> Bench:
    """The bench, with the install check passed (its own test is below) and the install's data this checkout's."""
    monkeypatch.setattr(rootentry, "check_install", lambda roots: None)
    monkeypatch.setattr(rootentry, "DATA", ROOT)
    return Bench()


def run(bench: Bench, *argv: str, stdin: bytes = b"") -> int:
    return rootentry.main(list(argv), lambda: stdin, bench.bus)


def test_the_data_root_is_the_install_never_the_current_folder(
    bench: Bench, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rootentry, "DATA", install_data(tmp_path))
    monkeypatch.chdir(ROOT)  # a checkout whose builds do not hold the image
    assert run(bench, "flash", stdin=flashgate.frame(IMAGE, b"")) == 0
    assert bench.camera.written == IMAGE


def test_no_project_lookup_from_the_current_folder(
    bench: Bench, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def lookup(*args: object, **kwargs: object) -> None:
        raise AssertionError("the root entry looked for a project")

    monkeypatch.setattr(paths, "find_root", lookup)
    monkeypatch.setattr(catalogue, "locate", lookup)
    monkeypatch.chdir(tmp_path)
    assert run(bench, "usb-switch", "mtp") == 0
    assert bench.camera.usb == "mtp"


def test_an_image_without_a_known_sha256_or_signature_is_refused_before_usb(bench: Bench) -> None:
    assert run(bench, "flash", stdin=flashgate.frame(IMAGE, b"not a signature")) == 5
    assert bench.opened == 0 and bench.camera.written is None


def test_a_signed_image_is_written(bench: Bench, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = tmp_path / "key"
    keygen = str(flashgate.SSH_KEYGEN)
    import subprocess

    subprocess.run([keygen, "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    (tmp_path / "sha").write_text(SHA)
    subprocess.run([keygen, "-q", "-Y", "sign", "-f", str(key), "-n", flashgate.NAMESPACE, str(tmp_path / "sha")], check=True)
    signers = tmp_path / "allowed_signers"
    signers.write_text(f"{flashgate.IDENTITY} {(tmp_path / 'key.pub').read_text()}")
    monkeypatch.setattr(flashgate, "SIGNERS", signers)
    signature = (tmp_path / "sha.sig").read_bytes()
    assert run(bench, "flash", stdin=flashgate.frame(IMAGE, signature)) == 0
    assert bench.camera.written == IMAGE


def test_two_olympus_devices_are_refused(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rootentry, "DATA", ROOT)
    monkeypatch.setattr(flashgate, "known", lambda data: {SHA: "test"})
    bench.devices = [0x012E, 0x012E]
    assert run(bench, "flash", stdin=flashgate.frame(IMAGE, b"")) == 5
    assert run(bench, "usb-switch", "mtp") == 5
    assert bench.opened == 0


def test_the_write_goes_only_after_the_check_passed(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(flashgate, "known", lambda data: {SHA: "test"})
    bench.camera.check_passes = lambda image: False
    assert run(bench, "flash", stdin=flashgate.frame(IMAGE, b"")) == 6
    assert camlink.FIRMUP_CHECK in bench.ops()
    assert camlink.FIRMUP_WRITE not in bench.ops()
    assert bench.camera.written is None


def test_the_write_follows_a_passed_check_once(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(flashgate, "known", lambda data: {SHA: "test"})
    assert run(bench, "flash", stdin=flashgate.frame(IMAGE, b"")) == 0
    ops = bench.ops()
    assert ops.count(camlink.FIRMUP_WRITE) == 1 and ops.index(camlink.FIRMUP_CHECK) < ops.index(camlink.FIRMUP_WRITE)


def test_another_firmware_model_is_refused(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> None:
    other = bytearray(IMAGE)
    other[2:4] = b"\x20\x20"
    monkeypatch.setattr(flashgate, "known", lambda data: {hashlib.sha256(other).hexdigest(): "test"})
    assert run(bench, "flash", stdin=flashgate.frame(bytes(other), b"")) == 5
    assert bench.opened == 0


def test_only_the_two_command_lines_run(bench: Bench) -> None:
    for argv in (["flash", "/tmp/x.BIN"], ["usb-switch", "storage"], ["usb-switch"], []):
        assert run(bench, *argv) == 2
    assert bench.opened == 0


def test_the_install_must_be_roots_alone(tmp_path: Path) -> None:
    me = os.getuid()
    folder = tmp_path / "install"
    folder.mkdir()
    code = folder / "code.py"
    code.write_text("")
    os.chmod(folder, 0o755)
    os.chmod(code, 0o644)
    rootentry.check_install([folder], owner=me, above=False)
    if me != 0:
        with pytest.raises(CheckError, match="not owned by root"):
            rootentry.check_install([folder], above=False)
    os.chmod(code, 0o664)
    with pytest.raises(CheckError, match="code.py"):
        rootentry.check_install([folder], owner=me, above=False)
    os.chmod(code, 0o644)
    os.chmod(tmp_path, 0o775)  # a folder above the install that its group can write
    with pytest.raises(CheckError, match=f"{tmp_path} is not"):
        rootentry.check_install([folder], owner=me)


def test_the_entry_runs_the_install_with_python_isolated() -> None:
    script = (ROOT / "tools" / "root" / "epm2mod-root").read_text()
    shebang = script.splitlines()[0]
    assert shebang == f"#!{flashgate.ROOT_INSTALL}/venv/bin/python3 -I"
    assert f'"{rootentry.DATA}/cli/src"' in script
    assert re.search(r"from epm2mod\.rootentry import main", script)
