"""Which tests each run takes (``--on``, ``--when``), and that only ``--on camera`` can reach a camera."""

from __future__ import annotations

import functools
import os
import subprocess
import sys
from collections.abc import Collection

import pytest

from epm2mod import macptp, testcases
from epm2mod.testcases import CAMERA, COMPUTER, EMULATOR, PERSON, RELEASE, SOAK

from envs import pinned
from support import ROOT

CASES = testcases.cases(ROOT)


@functools.cache
def taken(*options: str) -> frozenset[str]:
    """The tests that a run with these options takes, as FILE::NAME[PARAMETERS]."""
    command = [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *options]
    out = subprocess.run(command, cwd=ROOT / "cli", capture_output=True, text=True)
    assert out.returncode in (0, 5), out.stdout[-2000:] + out.stderr[-2000:]
    return frozenset(line for line in out.stdout.splitlines() if "::" in line)


def nodes(on: str, when: tuple[str, ...], without: Collection[str] = ()) -> set[str]:
    """The cases that say they can run there, each as FILE::NAME; not those of the features ``without``."""
    found = [c for c in CASES if on in c.on and c.when in when and c.feature not in without]
    return {f"{c.file.relative_to(ROOT / 'cli').as_posix()}::test_{c.name}" for c in found}


def functions(tests: frozenset[str]) -> set[str]:
    """The tests without their parameters."""
    return {t.split("[")[0] for t in tests}


def test_the_default_run_needs_only_this_computer() -> None:
    found = functions(taken())
    assert len(found) > 1000
    assert not found & (nodes(EMULATOR, ("", RELEASE)) | nodes(CAMERA, ("", RELEASE, SOAK, PERSON)))
    assert found == functions(taken("--on", COMPUTER))


def test_an_emulator_run_takes_no_camera_test() -> None:
    found = taken("--on", EMULATOR, "--starts", "all")
    absent = testcases.absent_features(ROOT, pinned())  # a feature that the build lacks runs from no start settings
    assert len(functions(found)) > 50 and nodes(EMULATOR, ("",), absent) <= functions(found)
    only_camera = {n for n in nodes(CAMERA, ("", RELEASE, SOAK, PERSON))} - nodes(EMULATOR, ("",))
    assert only_camera and not functions(found) & only_camera
    assert not [t for t in found if t.endswith("[camera]")]


def test_a_camera_run_leaves_out_the_soak_and_what_needs_a_person() -> None:
    """They run only when their own word is given, and then nothing else does."""
    assert functions(taken("--on", CAMERA)) == nodes(CAMERA, ("", RELEASE))
    assert functions(taken("--on", CAMERA, "--when", RELEASE)) == nodes(CAMERA, (RELEASE,))
    for kind in (SOAK, PERSON):
        assert functions(taken("--on", CAMERA, "--when", kind)) == nodes(CAMERA, (kind,)) != set()
    every = functions(taken("--on", f"{COMPUTER},{EMULATOR},{CAMERA}"))
    assert not every & nodes(CAMERA, (SOAK, PERSON))


def test_a_camera_run_is_one_test_at_a_time() -> None:
    command = [sys.executable, "-m", "pytest", "--on", CAMERA, "-n", "2", "--collect-only", "-p", "no:cacheprovider"]
    out = subprocess.run(command, cwd=ROOT / "cli", capture_output=True, text=True)
    assert out.returncode == 4 and "leave out -n" in out.stderr


@pytest.mark.parametrize(
    ("options", "why"),
    [
        ((), "--build NAME and --sha256 HEX"),
        (("--build", pinned()), "--sha256 HEX"),
        (("--build", pinned(), "--sha256", "ab" * 32), "no image of"),
    ],
)
def test_a_camera_run_names_its_image(options: tuple[str, ...], why: str) -> None:
    """It stops before it opens the camera: a result without the image's sha256 would count for no build."""
    command = [sys.executable, "-m", "pytest", "--on", CAMERA, "--when", RELEASE, "-p", "no:cacheprovider", *options]
    out = subprocess.run(command, cwd=ROOT / "cli", capture_output=True, text=True, env={**os.environ, "COLUMNS": "300"})
    assert out.returncode == 4 and why in out.stderr


def test_the_starts_of_a_release_are_recorded_by_name() -> None:
    """A part of a release run records no case that it did not run from every start."""
    command = [sys.executable, "-m", "pytest", "--on", EMULATOR, "--record-cases", "--build", pinned(), "--collect-only"]
    for more in ((), ("--when", RELEASE, "--starts", "one")):
        out = subprocess.run([*command, *more], cwd=ROOT / "cli", capture_output=True, text=True)
        assert out.returncode == 4 and "--record-cases needs" in out.stderr


def test_the_usb_link_fails_the_test() -> None:
    """This session is not ``--on camera``: pyusb and the Mac's camera agent answer with a failure that no ``except
    Exception`` hides."""
    with pytest.raises(pytest.fail.Exception, match="opened the USB link"):
        macptp._open_mtp(True, macptp.SOCKET)
    with pytest.raises(pytest.fail.Exception, match="opened the USB link"):
        macptp.start_helper()  # what _open_mtp starts when no agent answers, whatever the socket
    find = pytest.importorskip("usb.core").find
    with pytest.raises(pytest.fail.Exception, match="opened the USB link"):
        find(idVendor=0x07B4)
