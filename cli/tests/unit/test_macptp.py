"""Framing, shutdown and USB discovery without a Mac."""

import io
import plistlib
import struct
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

from epm2mod import camshell, macptp
from epm2mod.errors import UnavailableError


@pytest.mark.parametrize(
    "frame",
    [
        b"abc",
        struct.pack("<I", 3),
        struct.pack("<IHH", 8, 0x2001, 1),
        struct.pack("<IHH", 4, 0x2001, 1),
        struct.pack("<IHH", 6, 0x2001, 0) + b"x",
        struct.pack("<IHH", 4, 0, 0),
    ],
)
def test_bad_frame(frame: bytes) -> None:
    """Short reads and impossible parameter counts are transport errors."""
    with pytest.raises(UnavailableError):
        macptp.HelperWrap(io.BytesIO(frame), io.BytesIO()).frame()


def test_read_failure() -> None:
    reader = mock.Mock()
    reader.read.side_effect = ConnectionResetError()
    with pytest.raises(UnavailableError):
        macptp.HelperWrap(reader, io.BytesIO()).frame()


def test_reap_after_timeout(tmp_path: Path) -> None:
    proc = mock.Mock(stdout=io.BytesIO(), stdin=io.BytesIO())
    proc.wait.side_effect = [subprocess.TimeoutExpired("helper", 10), 0]
    with (
        mock.patch.object(sys, "platform", "darwin"),
        mock.patch.object(macptp, "agent_pid", return_value=None),
        mock.patch.object(macptp, "helper_binary", return_value=("helper", [])),
        mock.patch.object(subprocess, "Popen", return_value=proc),
        pytest.raises(UnavailableError),
    ):
        macptp._open_mtp(mock.Mock(), tmp_path / "socket")
    assert proc.method_calls[-3:] == [
        mock.call.wait(10),
        mock.call.kill(),
        mock.call.wait(),
    ]


def test_usb_ids_and_name_must_belong_to_one_device() -> None:
    camera = {
        "USB Product Name": "E-PM2",
        "idVendor": camshell.VID,
        "idProduct": camshell.MTP_PID,
    }
    with mock.patch.object(subprocess, "run") as run:
        run.return_value.returncode = 0
        devices = [
            dict(camera, idProduct=3030),
            dict(camera, idVendor=1),
            dict(camera, **{"USB Product Name": "Other"}),
        ]
        run.return_value.stdout = plistlib.dumps(devices)
        assert not macptp.camera_on_usb()
        devices.append({"IORegistryEntryChildren": [camera]})
        run.return_value.stdout = plistlib.dumps(devices)
        assert macptp.camera_on_usb()
        assert not macptp.camera_on_usb(camshell.PID)


def test_usb_registry_root_dict() -> None:
    camera = {
        "USB Product Name": "E-PM2",
        "idVendor": camshell.VID,
        "idProduct": camshell.MTP_PID,
    }
    root = {"IORegistryEntryName": "Root", "IORegistryEntryChildren": [camera]}
    with mock.patch.object(subprocess, "run") as run:
        run.return_value.returncode = 0
        run.return_value.stdout = plistlib.dumps(root)
        assert macptp.camera_on_usb()


def test_invalid_usb_plist() -> None:
    with mock.patch.object(subprocess, "run") as run:
        run.return_value.returncode = 0
        run.return_value.stdout = b"invalid plist"
        assert not macptp.camera_on_usb()
