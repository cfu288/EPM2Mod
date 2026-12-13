"""``epm2mod camera usb-mode`` on a fake camera: it reads and writes setting 82 through the layer-2 recipes."""

from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import ROOT  # noqa: E402

from epm2mod import camlink, camshell, cli  # noqa: E402

ALLOW = camshell.AllowList.load(json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8")))


class Camera:
    """A shell link that keeps setting 82's current and stored values and checks each line with the guard."""

    def __init__(self, stored: int = 255) -> None:
        self.values = {"Info": stored, "UserInfo": stored}
        self.lines: list[str] = []
        self.guard = camshell.Guard(ALLOW)
        self.closed = False

    def shell(self, line: str) -> str:
        assert self.guard.check(line) is None, line
        self.lines.append(line)
        got = re.fullmatch(r"app (Get|Set)_Camera(User)?Info 82(?: (\d+))?", line)
        assert got, line
        key = "UserInfo" if got[2] else "Info"
        if got[1] == "Set":
            self.values[key] = int(got[3])
        answer = f"value:{self.values[key]}\n"
        self.guard.learn(line, answer)
        return answer

    def close(self) -> None:
        self.closed = True


class UsbModeTests(unittest.TestCase):
    def run_cli(self, camera: Camera, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with mock.patch.object(camlink, "open_shell", lambda allow, transport="auto": camera):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                status = cli.main(["--project", str(ROOT), "camera", "usb-mode", *argv])
        return status, out.getvalue()

    def test_shows_the_stored_mode(self) -> None:
        camera = Camera(stored=255)
        status, text = self.run_cli(camera)
        self.assertEqual(status, 0, text)
        self.assertEqual(text.strip(), "USB Mode is Auto: at the next plug-in it shows the selection screen and asks how to connect")
        self.assertEqual(camera.lines, ["app Get_CameraUserInfo 82"])
        self.assertTrue(camera.closed)

    def test_sets_mtp_and_reads_it_back(self) -> None:
        camera = Camera(stored=0)
        status, text = self.run_cli(camera, "mtp")
        self.assertEqual(status, 0, text)
        self.assertEqual(camera.values, {"Info": 4, "UserInfo": 4})
        self.assertEqual(
            camera.lines,
            ["app Set_CameraUserInfo 82 4", "app Set_CameraInfo 82 4", "app Get_CameraUserInfo 82"],
        )
        self.assertIn("USB Mode is MTP: at the next plug-in it skips the selection screen", text)

    def test_json(self) -> None:
        status, text = self.run_cli(Camera(stored=0), "--json")
        self.assertEqual(status, 0, text)
        document = json.loads(text)
        self.assertEqual((document["mode"], document["value"]), ("storage", 0))


if __name__ == "__main__":
    unittest.main()
