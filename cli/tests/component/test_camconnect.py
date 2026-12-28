"""``camconnect``: one opener that reads the allow-list of the data root it is given and always closes the link."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakecam import FakeCamera  # noqa: E402

from epm2mod import camconnect, camlink, camrecipes, camshell, cli  # noqa: E402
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

        def connect(allow: object, mode: str, restart: bool = True) -> object:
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
        with mock.patch.object(camlink, "connect", lambda allow, mode, restart=True: None):
            with self.assertRaisesRegex(UnavailableError, "USB mode Storage"):
                camconnect.open_link(Data(ALLOW), "storage")  # type: ignore[arg-type]


class CameraWrap:
    """The made-up camera behind the PTP operations a ``camlink.PtpTransport`` sends: live, peek and shell lines."""

    def __init__(self, link: object) -> None:
        self.link, self.sent, self.answer = link, [], ""

    def request(
        self, code: int, params: list[int], send: bytes | None = None, receive: bool = False, limit: int = 0
    ) -> tuple[int, list[int], bytes]:
        self.sent.append((code, list(params)))
        if code == camlink.LIVE:
            return getattr(self.link, "live")(params[0]), [], b""
        if code == camlink.PEEK:
            return camlink.OK, [], getattr(self.link, "peek")(params[0], params[1])
        if code == camshell.SHELL:
            assert send is not None
            self.answer = getattr(self.link, "shell")(send.decode())
            return camlink.OK, [0], b""
        if code == camshell.READBACK:
            return camlink.OK, [], self.answer.encode("latin-1")
        raise AssertionError(hex(code))


class EndsTheSession(unittest.TestCase):
    """A command that opened our live session ends it (live 0x200) before the link closes, on every exit. The camera shows
    live view, so live 3 brings its picture back."""

    ENDS = [camlink.OPEN_ONLY, camlink.END_SESSION, camlink.OPEN_ONLY, "closed"]

    def run_cli(self, *argv: str, fail: bool = False) -> list[object]:
        camera = FakeCamera()
        camera.usb = "mtp"
        camera.settings[82] = [255, 255]
        events: list[object] = []

        def connect(allow: camshell.AllowList, mode: str, restart: bool = True) -> camlink.PtpTransport:
            wrap = CameraWrap(camera.open(mode))
            link = camlink.PtpTransport(wrap, camshell.Guard(allow, may_grab=True), lambda: events.append("closed"))
            link.product = camshell.MTP_PID
            events.append(wrap)
            return link

        def broken(cam: object) -> object:
            raise UnavailableError("the camera stopped answering")

        with mock.patch.object(camlink, "connect", connect), mock.patch.object(
            camrecipes, "read_battery", broken if fail else camrecipes.read_battery
        ), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["--project", str(ROOT), *argv])
        wrap = events[0]
        lives = [params[0] for code, params in getattr(wrap, "sent") if code == camlink.LIVE]
        return [*lives, events[-1]]

    def test_battery(self) -> None:
        self.assertEqual(self.run_cli("camera", "battery"), self.ENDS)

    def test_battery_that_fails(self) -> None:
        self.assertEqual(
            self.run_cli("camera", "battery", fail=True), self.ENDS
        )

    def test_usb_mode(self) -> None:
        self.assertEqual(self.run_cli("camera", "usb-mode", "auto"), self.ENDS)



class UsbModeRead(unittest.TestCase):
    def test_a_bare_usb_mode_only_reads(self) -> None:
        camera = FakeCamera()
        camera.usb = "mtp"
        camera.settings[82] = [255, 255]
        out = io.StringIO()
        with mock.patch.object(camlink, "connect", lambda allow, mode, restart=True: camera.open(mode)), contextlib.redirect_stdout(
            out
        ), contextlib.redirect_stderr(io.StringIO()):
            status = cli.main(["--project", str(ROOT), "camera", "usb-mode"])
        self.assertEqual((status, out.getvalue().strip()), (0, "USB Mode auto (255)"))
        lines = [str(e[1]) for e in getattr(camera.connected, "log", []) if e[0] == "shell"]
        self.assertEqual(lines, ["app Get_CameraUserInfo 82"])


if __name__ == "__main__":
    unittest.main()
