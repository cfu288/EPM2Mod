"""``camwebcam.OnDemand``: the app's webcam makes its PyAV decoder only for a motion JPEG client."""

from __future__ import annotations

from unittest import mock

from epm2mod import camwebcam as W
from epm2mod.camlink import StartError


def test_no_decoder_until_a_motion_jpeg_client_reads() -> None:
    latest, made = W.Latest(), mock.Mock()
    made.jpegs.return_value = [(b"jpeg", 1920, 1080)]
    make = mock.Mock(return_value=made)
    lazy = W.OnDemand(make, latest, mock.Mock())
    lazy.skip()
    assert lazy.jpegs(b"unit") == []
    make.assert_not_called()
    latest.readers = 1
    assert lazy.jpegs(b"unit") == [(b"jpeg", 1920, 1080)]
    assert lazy.jpegs(b"unit") == [(b"jpeg", 1920, 1080)]
    make.assert_called_once_with()


def test_a_failed_download_is_said_once_and_the_session_goes_on() -> None:
    latest, said = W.Latest(), mock.Mock()
    make = mock.Mock(side_effect=StartError("PyAV did not download"))
    lazy = W.OnDemand(make, latest, said)
    latest.readers = 1
    assert lazy.jpegs(b"unit") == []
    assert lazy.jpegs(b"unit") == []
    make.assert_called_once_with()
    said.assert_called_once_with("motion JPEG: PyAV did not download")
