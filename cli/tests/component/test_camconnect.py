"""``camconnect``: one opener that reads the allow-list of the data root it is given and always closes the link."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakecam import FakeCamera  # noqa: E402

from epm2mod import camconnect, camlink  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
ALLOW = ROOT / "data" / "cam" / "allow.json"


class Data:
    """A data root that names only the allow-list."""

    def __init__(self, allow: Path) -> None:
        self.cam_allow = allow


class Connected(unittest.TestCase):
    def setUp(self) -> None:
        self.camera = FakeCamera()
        self.camera.usb = "mtp"
        self.allows: list[object] = []

        def connect(allow: object, mode: str) -> object:
            self.allows.append(allow)
            return self.camera.open(mode)

        patcher = mock.patch.object(camlink, "connect", connect)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_allow_list_comes_from_the_data_root_given(self) -> None:
        data = json.loads(ALLOW.read_text("utf-8"))
        data["lines"] = data["lines"][:1]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "allow.json"
            path.write_text(json.dumps(data), "utf-8")
            with camconnect.connected(Data(path)):  # type: ignore[arg-type]
                pass
        self.assertEqual(len(getattr(self.allows[0], "patterns")), 1)

    def test_the_link_closes_when_the_block_raises(self) -> None:
        with self.assertRaises(RuntimeError):
            with camconnect.connected(Data(ALLOW)) as link:  # type: ignore[arg-type]
                raise RuntimeError("stop")
        self.assertTrue(getattr(link, "closed"))

    def test_a_link_that_is_gone_does_not_hide_the_error(self) -> None:
        def gone() -> None:
            raise UnavailableError("the camera left USB")

        with self.assertRaisesRegex(RuntimeError, "stop"):
            with camconnect.connected(Data(ALLOW)) as link:  # type: ignore[arg-type]
                link.close = gone  # type: ignore[method-assign]
                raise RuntimeError("stop")

    def test_storage_without_a_shell_there_is_an_error(self) -> None:
        with mock.patch.object(camlink, "connect", lambda allow, mode: None):
            with self.assertRaisesRegex(UnavailableError, "USB mode Storage"):
                camconnect.open_link(Data(ALLOW), "storage")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
