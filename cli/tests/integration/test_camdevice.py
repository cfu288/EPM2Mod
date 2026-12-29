"""The switch of the camera for Zoom, Meet and FaceTime (``camdevice``) and its server calls (section 12 of the
webcam design note, checks W29 to W32)."""

from __future__ import annotations

import json
import plistlib
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from support import ROOT
from test_serve import Running

from epm2mod import camdevice as D
from epm2mod import serve
from epm2mod.paths import RepoPaths

ID = D.EXTENSION_ID
#: ``systemextensionsctl list`` as macOS 15.7 prints it (the owner's Mac, 2026-12-13, after the approval; team IDs
#: replaced), with OBS's camera beside ours.
ON = (
    "2 extension(s)\n"
    "--- com.apple.system_extension.cmio (Go to 'System Settings > General > Login Items & Extensions > Camera"
    " Extensions' to modify these system extension(s))\n"
    "enabled\tactive\tteamID\tbundleID (version)\tname\t[state]\n"
    "*\t*\tTEAMID0001\tcom.obsproject.obs-studio.mac-camera-extension (32.0.4/20197751539)\tOBS Virtual Camera"
    "\t[activated enabled]\n"
    f"*\t*\tTEAMID0002\t{ID} (20261213.1858/20261213.1858)\tEPM2Mod E-PM2\t[activated enabled]\n"
)
OURS = ON.splitlines()[-1] + "\n"
WAITING = ON.replace(OURS, OURS.replace("*\t*", "\t").replace("[activated enabled]", "[activated waiting for user]"))
#: The same listing with the extension of an earlier build of the app enabled (the owner's Mac, 2026-12-17).
EARLIER_LINE = OURS.replace("20261213.1858/20261213.1858", "2026.12.16/49948065746")
EARLIER = ON.replace(OURS, EARLIER_LINE)
#: The new build's extension enabled, the earlier one going at the next restart.
REPLACED = ON.replace(
    OURS,
    EARLIER_LINE.replace("*\t*", "\t").replace("[activated enabled]", "[terminated waiting to uninstall on reboot]")
    + OURS.replace("20261213.1858/20261213.1858", "2026.12.17/49978183930"),
)
OLD = ON.replace(OURS, OURS.replace("*\t*", "\t").replace("[activated enabled]", "[terminated waiting to uninstall on reboot]"))


class Process:
    """A stand-in for the app's program: running until ``end``."""

    def __init__(self, args: list[str]) -> None:
        self.args = args
        self.returncode: int | None = None
        self.stdout: Any = None

    def poll(self) -> int | None:
        return self.returncode

    def end(self, code: int, output: str) -> None:
        import io

        self.returncode = code
        self.stdout = io.StringIO(output)


class Fixture:
    """A device in /Applications on macOS 15 with a fake listing, program and clock."""

    def __init__(self, folder: Path, place: str = "/Applications/EPM2Mod.app", macos: int = 15) -> None:
        self.listing = ""
        self.spawned: list[Process] = []
        #: The program's runs to their end (``menubar ...``) and what ``menubar status`` prints.
        self.ran: list[list[str]] = []
        self.menubar = "off"
        #: The menu bar app runs (``menubar running``).
        self.running = False
        self.now = 0.0
        app = folder / "EPM2Mod.app"
        (app / "Contents" / "MacOS").mkdir(parents=True)
        (app / "Contents" / "MacOS" / "EPM2Mod").write_text("")
        self.device = D.Device(app, macos, self._list, self._spawn, lambda: self.now, self._run)  # type: ignore[arg-type]
        resolved = Path(place)
        self.patch = mock.patch.object(Path, "resolve", lambda self: resolved if self == app else self)

    def _list(self) -> str:
        return self.listing

    def _run(self, args: list[str]) -> str:
        self.ran.append(args[1:])
        if args[1:] == ["menubar", "status"]:
            return self.menubar + "\n"
        if args[1:] == ["menubar", "running"]:
            return "yes\n" if self.running else "no\n"
        self.menubar = "on" if args[1:] == ["menubar", "on"] else "off"
        self.running = self.menubar == "on"
        return ""

    def bundle(self, build: str) -> None:
        """Put a camera extension of bundle version ``build`` into the app."""
        info = (
            self.device.app  # type: ignore[operator]
            / f"Contents/Library/SystemExtensions/{ID}.systemextension/Contents"
        )
        info.mkdir(parents=True)
        (info / "Info.plist").write_bytes(plistlib.dumps({"CFBundleVersion": build}))

    def _spawn(self, args: list[str]) -> Process:
        self.spawned.append(Process(args))
        return self.spawned[-1]

    def status(self) -> str:
        self.now += D.CACHE + 1  # a fresh listing each time
        with self.patch:
            return self.device.status()

    def turn(self, on: bool) -> dict[str, Any]:
        with self.patch:
            return self.device.turn(on)


class ParseList(unittest.TestCase):
    """The extension's state from ``systemextensionsctl list``."""

    def test_states(self) -> None:
        """Enabled is on, waiting for user is waiting, absent or uninstalling is off."""
        self.assertEqual(D.parse_list(ON), "on")
        self.assertEqual(D.parse_list(WAITING), "waiting")
        self.assertEqual(D.parse_list(OLD), "off")
        self.assertEqual(D.parse_list("0 extension(s)\n"), "off")

    def test_most_active_line_counts(self) -> None:
        """An old version waiting to be removed beside the new one: the new one's state."""
        self.assertEqual(D.parse_list(OLD + OURS), "on")

    def test_another_build(self) -> None:
        """With this app's build given: only another build enabled is update; this build enabled is on."""
        self.assertEqual(D.parse_list(EARLIER, "49978183930"), "update")
        self.assertEqual(D.parse_list(REPLACED, "49978183930"), "on")
        self.assertEqual(D.parse_list(EARLIER, "49948065746"), "on")
        self.assertEqual(D.parse_list(OLD, "20261213.1858"), "off")

    def test_other_extensions_are_ignored(self) -> None:
        """Another app's camera extension does not switch ours on."""
        self.assertEqual(D.parse_list(ON.replace(OURS, "")), "off")


class Device(unittest.TestCase):
    """Every state the page shows (W29, W30)."""

    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.f = Fixture(Path(self.folder.name))

    def tearDown(self) -> None:
        self.folder.cleanup()

    def test_unavailable_outside_the_app_or_before_macos_13(self) -> None:
        """No app, or macOS 12: unavailable, and a request is refused."""
        self.assertEqual(D.Device(None, 15).status(), "unavailable")
        old = Fixture(Path(self.folder.name) / "old", macos=12)
        self.assertEqual(old.status(), "unavailable")
        with self.assertRaises(ValueError):
            old.turn(True)

    def test_move_when_not_in_applications(self) -> None:
        """Opened from the disk image: move, and no request reaches macOS."""
        dmg = Fixture(Path(self.folder.name) / "dmg", place="/Volumes/EPM2Mod/EPM2Mod.app")
        self.assertEqual(dmg.status(), "move")
        with self.assertRaises(ValueError):
            dmg.turn(True)
        self.assertEqual(dmg.spawned, [])

    def test_on_through_the_approval(self) -> None:
        """off, turning on, waiting, then on once the program ends; the program gets `camera activate`."""
        f = self.f
        self.assertEqual(f.status(), "off")
        self.assertEqual(f.turn(True)["status"], "turning-on")
        self.assertEqual(f.spawned[0].args[1:], ["camera", "activate"])
        self.assertTrue(f.spawned[0].args[0].endswith("EPM2Mod.app/Contents/MacOS/EPM2Mod"))
        f.listing = WAITING
        self.assertEqual(f.status(), "waiting")
        f.listing = ON
        f.spawned[0].end(0, "waiting for the approval in System Settings\ndone\n")
        self.assertEqual(f.status(), "on")

    def test_a_second_press_sends_nothing_more(self) -> None:
        """While a request is going, another one is not sent."""
        self.f.turn(True)
        self.f.turn(True)
        self.assertEqual(len(self.f.spawned), 1)

    def test_off(self) -> None:
        """on, turning off, then off; the program gets `camera deactivate`."""
        f = self.f
        f.listing = ON
        self.assertEqual(f.status(), "on")
        self.assertEqual(f.turn(False)["status"], "turning-off")
        self.assertEqual(f.spawned[0].args[1:], ["camera", "deactivate"])
        f.listing = OLD
        f.spawned[0].end(0, "done\n")
        self.assertEqual(f.status(), "off")

    def test_refusal_shows_the_programs_line_until_the_next_press(self) -> None:
        """macOS refuses: error with the program's last line; the next press clears it."""
        f = self.f
        f.turn(True)
        f.spawned[0].end(1, "failed: The operation couldn’t be completed. (OSSystemExtensionError 8)\n")
        self.assertEqual(f.status(), "error")
        with f.patch:
            self.assertIn("OSSystemExtensionError 8", f.device.state()["error"])
        f.turn(True)
        self.assertEqual(f.status(), "turning-on")

    def test_a_refused_removal_is_done_when_nothing_is_left(self) -> None:
        """macOS refuses the removal: an error while it still lists the extension, else the webcam is off."""
        for listing, status in ((ON, "error"), (OLD, "off")):
            f = self.f
            f.listing = ON
            f.turn(False)
            f.listing = listing
            f.spawned[-1].end(1, "failed: x (OSSystemExtensionError 4)\n")
            self.assertEqual(f.status(), status)

    def test_restart_to_finish(self) -> None:
        """F17: macOS finishes the request at the next start: restart, until the listing shows it done."""
        f = self.f
        f.turn(True)
        f.spawned[0].end(0, "done; restart the Mac to finish\n")
        self.assertEqual(f.status(), "restart")
        f.listing = ON
        self.assertEqual(f.status(), "on")

    def test_no_answer_in_10_minutes_is_not_an_error(self) -> None:
        """The program gives up waiting (exit 3) while the approval is still open: waiting, from the listing."""
        f = self.f
        f.turn(True)
        f.listing = WAITING
        f.spawned[0].end(3, "no answer in 10 minutes\n")
        self.assertEqual(f.status(), "waiting")

    def test_listing_is_reused_for_2_s(self) -> None:
        """The page asks every second; macOS is asked at most every CACHE seconds."""
        calls: list[int] = []
        device = D.Device(None, 15, lambda: calls.append(1) or ON, clock=lambda: 0.0)
        device._listed()
        device._listed()
        self.assertEqual(len(calls), 1)

    def test_menubar(self) -> None:
        """B3: the menu bar app's state comes from `menubar status`; on and off run the program; outside
        /Applications it is unavailable and refused."""
        f = self.f
        with f.patch:
            self.assertEqual(f.device.state()["menubar"], "off")
            self.assertEqual(f.device.menubar(True)["menubar"], "on")
            f.now += D.CACHE + 1
            self.assertEqual(f.device.menubar(False)["menubar"], "off")
        self.assertIn(["menubar", "on"], f.ran)
        self.assertIn(["menubar", "off"], f.ran)
        dmg = Fixture(Path(self.folder.name) / "dmg", place="/Volumes/EPM2Mod/EPM2Mod.app")
        with dmg.patch:
            self.assertEqual(dmg.device.state()["menubar"], "unavailable")
            with self.assertRaises(ValueError):
                dmg.device.menubar(True)
        self.assertEqual(dmg.ran, [])

    def test_menubar_refusal(self) -> None:
        """macOS refuses the login item: the program's line is the error."""
        f = self.f
        f._run = lambda args: "failed: Operation not permitted\n"  # type: ignore[method-assign]
        f.device.run = f._run
        with f.patch, self.assertRaisesRegex(ValueError, "Operation not permitted"):
            f.device.menubar(True)

    def test_menubar_answer_is_reused_for_2_s(self) -> None:
        """The page asks every second; the program runs at most every CACHE seconds."""
        f = self.f
        with f.patch:
            f.device.menubar_status()
            f.device.menubar_status()
        self.assertEqual(f.ran.count(["menubar", "status"]), 1)

    def test_menubar_stopped(self) -> None:
        """A login item that is not running is stopped; running without the login item (Start at Login off) is on."""
        f = self.f
        f.menubar = "on"
        with f.patch:
            self.assertEqual(f.device.menubar_status(), "stopped")
            f.menubar, f.running, f.now = "off", True, f.now + D.CACHE + 1
            self.assertEqual(f.device.menubar_status(), "on")

    def test_launch_replaces_another_build(self) -> None:
        """The app opens with the webcam set up and an earlier build's extension enabled: update, then this
        build's activation request goes by itself, and the state is on once macOS lists this build."""
        f = self.f
        f.bundle("49978183930")
        f.listing, f.menubar, f.running = EARLIER, "on", True
        self.assertEqual(f.status(), "update")
        with f.patch:
            f.device.launch()
        self.assertEqual(f.spawned[0].args[1:], ["camera", "activate"])
        self.assertEqual(f.status(), "updating")
        with f.patch:
            self.assertTrue(f.device.state()["update"])
        f.listing = REPLACED
        f.spawned[0].end(0, "replacing version 49948065746 with 49978183930\ndone\n")
        self.assertEqual(f.status(), "on")

    def test_launch_starts_a_stopped_menubar_app(self) -> None:
        """The app opens with the webcam set up and the menu bar app not running: it starts; the extension of
        this build is left alone."""
        f = self.f
        f.bundle("20261213.1858")
        f.listing, f.menubar = ON, "on"
        with f.patch:
            f.device.launch()
            self.assertEqual(f.device.state()["menubar"], "on")
        self.assertIn(["menubar", "on"], f.ran)
        self.assertEqual(f.spawned, [])

    def test_launch_does_nothing_before_the_setup(self) -> None:
        """Not set up (no login item): the app's start changes nothing, also with an earlier build enabled."""
        f = self.f
        f.bundle("49978183930")
        f.listing = EARLIER
        with f.patch:
            f.device.launch()
        self.assertEqual((f.spawned, [r for r in f.ran if r != ["menubar", "status"] and r != ["menubar", "running"]]), ([], []))

    def test_no_sudo(self) -> None:
        """W1: the switch never asks for admin rights."""
        self.assertNotIn("sudo", Path(D.__file__).read_text())


class Server(unittest.TestCase):
    """``/api/camera-device`` (W29)."""

    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        static = Path(self.folder.name)
        (static / "index.html").write_text("<!doctype html>")
        self.f = Fixture(static)
        self.server = Running(serve.App(RepoPaths(ROOT), static=static, list_cards=lambda: [], device=self.f.device))

    def tearDown(self) -> None:
        self.server.close()
        self.folder.cleanup()

    def test_state_and_on(self) -> None:
        """GET gives the state with the macOS version; POST on starts the request (202)."""
        with self.f.patch:
            state = json.loads(self.server.request("GET", "/api/camera-device")[1])
            self.assertEqual(state, {"status": "off", "error": "", "update": False, "macos": 15, "menubar": "off"})
            status, body = self.server.request("POST", "/api/camera-device", {"action": "on"})
        self.assertEqual(status, 202)
        self.assertEqual(json.loads(body)["status"], "turning-on")

    def test_menubar_on_and_remove(self) -> None:
        """B3: menubar-on starts the menu bar app; remove takes it out and asks macOS to remove the camera."""
        self.f.listing = ON
        with self.f.patch:
            status, body = self.server.request("POST", "/api/camera-device", {"action": "menubar-on"})
            self.assertEqual((status, json.loads(body)["menubar"]), (200, "on"))
            status, body = self.server.request("POST", "/api/camera-device", {"action": "remove"})
        self.assertEqual(status, 202)
        self.assertIn(["menubar", "off"], self.f.ran)
        self.assertEqual(self.f.spawned[-1].args[1:], ["camera", "deactivate"])

    def test_needs_the_token_and_an_action(self) -> None:
        """No token: 403; an unknown action: 400."""
        self.assertEqual(self.server.request("POST", "/api/camera-device", {"action": "on"}, token=False)[0], 403)
        self.assertEqual(self.server.request("POST", "/api/camera-device", {"action": "dance"})[0], 400)

    def test_default_app_has_no_switch(self) -> None:
        """An app made without a device (a checkout, Linux): unavailable."""
        app = serve.App(RepoPaths(ROOT), static=Path(self.folder.name), list_cards=lambda: [])
        self.assertEqual(app.device.state()["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
