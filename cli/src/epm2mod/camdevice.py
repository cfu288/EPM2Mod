"""The camera "EPM2Mod E-PM2" for Zoom, Meet and FaceTime: the switch on the app's Webcam screen.

The camera is a macOS camera extension inside EPM2Mod.app. It shows the picture
of the webcam's stream (``camwebcam``, http://127.0.0.1:8484/stream.mjpg). macOS installs it only on a request from
that app's own program, and only once the user allows it in System Settings. So ``Device`` runs
the app's program (``Contents/MacOS/EPM2Mod``) with ``camera activate`` (or ``deactivate``) and reads the extension's state from
``systemextensionsctl list``; neither needs admin rights.

States for the page: ``unavailable`` (not the Mac app, or macOS before 13), ``move`` (the app is not in
/Applications, where macOS requires it), ``off``, ``turning-on``, ``waiting`` (for the approval), ``on``,
``update`` (macOS runs the extension of another build of the app), ``updating`` (the request to replace it is
going), ``restart`` (macOS finishes the request after a restart of the Mac), ``turning-off``, ``error`` (with the program's
line).

The menu bar app (``EPM2Mod Webcam``, a login item inside the app) runs the webcam every day. The same program
switches it: ``EPM2Mod menubar on|off|status|running`` (status prints ``on``, ``off`` or ``approval`` for the login
item; running prints ``yes`` or ``no``).
"""

from __future__ import annotations

import os
import platform
import plistlib
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

#: The camera extension's bundle ID.
EXTENSION_ID = "io.github.cfu288.epm2mod.camera.extension"
#: How long a ``systemextensionsctl list`` answer is reused (s): the page asks every second.
CACHE = 2.0
#: The program's states that mean a request is going.
TURNING = ("turning-on", "turning-off")


def parse_list(text: str, build: str = "") -> str:
    """The extension's state in ``systemextensionsctl list`` output: ``on``, ``waiting``, ``update`` or ``off``.

    With several lines for the extension (an old version waiting to be removed), the most active one counts.

    Args:
        text: The command's output.
        build: This app's extension's bundle version; "" counts every line.

    Returns:
        ``on`` for "[activated enabled]", ``waiting`` for "[activated waiting for user]", ``update`` when only
        another build is enabled, else ``off``.
    """
    states = set()
    for line in text.splitlines():
        if EXTENSION_ID not in line:
            continue
        found = re.search(r"\[([^\]]*)\]\s*$", line)
        tag = found.group(1) if found else ""
        version = re.search(r"\(([^()/]*)/([^()]*)\)", line)
        if build and (version is None or version.group(2) != build):
            if tag == "activated enabled":
                states.add("update")
            continue
        if tag == "activated enabled":
            states.add("on")
        elif "waiting for user" in tag:
            states.add("waiting")
    for state in ("on", "waiting", "update"):
        if state in states:
            return state
    return "off"


def bundled_build(app: Path) -> str:
    """The bundle version of the camera extension inside ``app``, or "" when it has none."""
    plist = (
        app
        / "Contents/Library/SystemExtensions"
        / f"{EXTENSION_ID}.systemextension/Contents/Info.plist"
    )
    try:
        return str(plistlib.loads(plist.read_bytes()).get("CFBundleVersion", ""))
    except (OSError, plistlib.InvalidFileException):
        return ""


def mac_major() -> int:
    """The macOS major version, or 0 on another system."""
    if sys.platform != "darwin":
        return 0
    version = platform.mac_ver()[0]
    return int(version.split(".")[0]) if version else 0


def list_extensions() -> str:
    """The output of ``systemextensionsctl list`` (no admin rights needed)."""
    return subprocess.run(
        ["systemextensionsctl", "list"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    ).stdout


class Device:
    """The switch: its state, and the requests to macOS through the app's program.

    Args:
        app: EPM2Mod.app (``EPM2MOD_APP``, which the app sets when it starts), or None outside the app.
        macos: The macOS major version (``mac_major``).
        listing: Returns ``systemextensionsctl list``'s output.
        spawn: Starts the app's program with its arguments; default ``subprocess.Popen``.
        clock: Seconds, for the listing's cache.
    """

    def __init__(
        self,
        app: Path | None,
        macos: int,
        listing: Callable[[], str] = list_extensions,
        spawn: Callable[[list[str]], subprocess.Popen[str]] | None = None,
        clock: Callable[[], float] = time.monotonic,
        run: Callable[[list[str]], str] | None = None,
    ) -> None:
        """Make the switch; nothing is asked of macOS until ``state`` or ``turn``."""
        self.app = app
        self.macos = macos
        self.listing = listing
        self.spawn = spawn or (
            lambda args: subprocess.Popen(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
        )
        self.clock = clock
        #: Runs the app's program to its end and returns its output.
        self.run = run or (
            lambda args: subprocess.run(
                args, capture_output=True, text=True, timeout=20, check=False
            ).stdout
        )
        self.menubar_cached: tuple[float, str] | None = None
        self.lock = threading.Lock()
        self.process: subprocess.Popen[str] | None = None
        self.action = ""
        self.error = ""
        self.cached: tuple[float, str] | None = None
        #: The last request finished, but macOS completes it only after a restart of the Mac.
        self.restart = False
        #: This app's extension's bundle version (``bundled_build``), read at the first listing.
        self.build: str | None = None

    @property
    def program(self) -> Path | None:
        """The app's program, or None outside the Mac app."""
        if self.app is None:
            return None
        path = self.app / "Contents" / "MacOS" / "EPM2Mod"
        return path if path.is_file() else None

    def _listed(self) -> str:
        """``parse_list`` of the listing, reused for ``CACHE`` seconds."""
        now = self.clock()
        if self.cached is None or now - self.cached[0] > CACHE:
            if self.build is None:
                self.build = bundled_build(self.app) if self.app else ""
            self.cached = (now, parse_list(self.listing(), self.build))
        return self.cached[1]

    def status(self) -> str:
        """The switch's state (the module's list of states)."""
        if self.macos < 13 or self.program is None or self.app is None:
            return "unavailable"
        if not str(self.app.resolve()).startswith("/Applications/"):
            return "move"
        with self.lock:
            process = self.process
            if process is not None and process.poll() is not None:
                output = (process.stdout.read() if process.stdout else "").strip()
                if process.returncode not in (
                    0,
                    3,
                ):  # 3: no answer yet; the listing tells
                    self.error = output.splitlines()[-1] if output else "no answer"
                    self.error += f" (exit {process.returncode})"
                # macOS finishes the request at the next start ("done; restart the Mac to finish")
                self.restart = "restart the Mac" in output
                self.process = None
                self.cached = None
                process = None
            # a refused removal of an extension that macOS does not list has nothing left to do
            if self.error and self.action == "deactivate" and self._listed() == "off":
                self.error = ""
            if self.error:
                return "error"
            listed = self._listed()
            if process is not None:
                if self.action == "activate":
                    return (
                        "on"
                        if listed == "on"
                        else (
                            "waiting"
                            if listed == "waiting"
                            else "updating" if listed == "update" else "turning-on"
                        )
                    )
                return "turning-off"
            if self.restart and listed != (
                "on" if self.action == "activate" else "off"
            ):
                return "restart"
            return listed

    def menubar_status(self) -> str:
        """The menu bar app: ``on`` (running), ``stopped`` (a login item that is not running), ``approval`` (turned
        off under Login Items), ``off``, or ``unavailable`` where the camera is; reused for ``CACHE`` seconds.
        """
        if self.status() in ("unavailable", "move") or self.program is None:
            return "unavailable"
        now = self.clock()
        if self.menubar_cached is None or now - self.menubar_cached[0] > CACHE:
            program = str(self.program)
            running = self.run([program, "menubar", "running"]).strip() == "yes"
            login = self.run([program, "menubar", "status"]).strip()
            answer = (
                "on"
                if running
                else (
                    "stopped"
                    if login == "on"
                    else "approval" if login == "approval" else "off"
                )
            )
            self.menubar_cached = (now, answer)
        return self.menubar_cached[1]

    def launch(self) -> None:
        """At the app's start, when the webcam is set up (the menu bar app is a login item): replace the extension
        of another build with this app's (macOS replaces it without asking when the version is greater), and start
        the menu bar app when it is not running. A refusal shows in ``state``."""
        menubar = self.menubar_status()
        if menubar not in ("on", "stopped"):
            return
        if self.status() == "update":
            self.turn(True)
        if menubar == "stopped":
            try:
                self.menubar(True)
            except ValueError as error:
                print(f"menu bar app: {error}", file=sys.stderr, flush=True)

    def menubar(self, on: bool) -> dict[str, Any]:
        """``POST /api/camera-device`` ``menubar-on`` or ``menubar-off``: start the menu bar app and add it to the
        login items, or quit it and take it out.

        Raises:
            ValueError: the menu bar app is not available here (not in /Applications, or macOS before 13), or macOS
                refused it (the program's line).
        """
        if self.menubar_status() == "unavailable":
            raise ValueError(
                "the menu bar app needs EPM2Mod in the Applications folder, on macOS 13 or later"
            )
        assert self.program is not None
        answer = self.run([str(self.program), "menubar", "on" if on else "off"])
        self.menubar_cached = None
        failed = [line for line in answer.splitlines() if line.startswith("failed:")]
        if failed:
            raise ValueError(failed[-1])
        return self.state()

    def state(self) -> dict[str, Any]:
        """``GET /api/camera-device``: the state, the program's error, the macOS major version, the menu bar
        app's state (``menubar_status``), and ``update``: macOS runs the extension of another build of the app.
        """
        status = self.status()
        return {
            "status": status,
            "error": self.error if status == "error" else "",
            "update": status not in ("unavailable", "move")
            and self._listed() == "update",
            "macos": self.macos,
            "menubar": self.menubar_status(),
        }

    def turn(self, on: bool) -> dict[str, Any]:
        """``POST /api/camera-device``: ask macOS to switch the camera on (activate) or off (deactivate).

        A request that is going is not repeated; after an error a new request clears it.

        Raises:
            ValueError: the switch is unavailable here, or the app is not in /Applications.
        """
        status = self.status()
        if status in ("unavailable", "move"):
            raise ValueError(
                "the camera for video apps needs EPM2Mod in the Applications folder, on macOS 13 or later"
            )
        program = self.program
        assert program is not None  # status() is unavailable without it
        with self.lock:
            if self.process is None:
                self.action = "activate" if on else "deactivate"
                self.error = ""
                self.restart = False
                self.cached = None
                self.process = self.spawn([str(program), "camera", self.action])
        return self.state()

    def open_settings(self) -> None:
        """Open System Settings where the user allows the camera: macOS 15 and later, Login Items & Extensions;
        macOS 13 and 14, Privacy & Security."""
        if self.status() == "unavailable":
            raise ValueError("System Settings opens from the Mac app only")
        pane = (
            "com.apple.LoginItems-Settings.extension"
            if self.macos >= 15
            else "com.apple.preference.security"
        )
        subprocess.run(
            ["open", f"x-apple.systempreferences:{pane}"], check=False, timeout=10
        )


def make_device() -> Device:
    """The switch of this app: EPM2Mod.app from ``EPM2MOD_APP``, on this Mac's version."""
    app = os.environ.get("EPM2MOD_APP")
    return Device(Path(app) if app else None, mac_major())
