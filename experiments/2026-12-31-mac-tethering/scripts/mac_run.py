"""Test tethering on a Mac with the camera, with nobody there (DESIGN.md, section 6).

    python3 mac_run.py --mac USER@HOST [--rig USER@HOST]     from another computer
    python3 mac_run.py --here                                in Terminal on the Mac, with no cable steps

Before it starts: EPM2Mod.app of this branch is in Applications and set up, the camera has the webcam firmware, saves
RAW+JPEG and is set to USB Mode MTP, so a new connection shows no USB screen. With --rig, the camera's cable runs from
the rig's relay to the Mac, and the relay is GPIO 27 (high cuts the cable).

It starts the server as the menu does (launch.sh --background --tether FOLDER), so the menu shows each state too. It
takes 8 photos, which stay on the camera's card, and changes no setting. Each step prints PASS, FAIL or NOT RUN; the
answers of the server are in result.json. Apple's Python 3.9, standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

LAUNCH = os.environ.get(
    "EPM2MOD_LAUNCH", "/Applications/EPM2Mod.app/Contents/Resources/launch.sh"
)
SUPPORT = Path(
    os.environ.get(
        "EPM2MOD_SUPPORT", str(Path.home() / "Library/Application Support/EPM2Mod")
    )
)
ADDRESS = "EPM2Mod is open in your browser: "
FOLDER = "epm2-tether-test"
PERSON = """Steps for a person at the Mac, one answer each:
P1. In the menu, select Start Tethering with no folder chosen. The folder dialog opens, and tethering starts after it.
P2. Press the shutter button 3 times. The menu says 3 photos copied, and the photos are in the folder.
P3. Open the camera's MENU, then select Take a Photo. The menu says "Close the menu on the camera, then try again".
    Close it and select Take a Photo again. The photo is copied.
P4. Pull the cable. The small window counts down. Plug it in and select MTP. The window closes by itself.
P5. Choose a folder in Desktop, then one on an external drive. Does macOS ask for permission, and in whose name?
P6. Close the lid for a minute during tethering. What does the menu say, and is the next photo copied?
P7. Use a card with room for one photo, and take 2. What do the camera and the menu say? Then take the card out
    during tethering. What does the menu say?
P8. Select Quit during tethering. The icon goes, and the camera is free for the next start.
P9. Open a newer build over the running menu bar app. The menu is the new version without a new login."""


class Failed(Exception):
    """A step did not give its expected result."""


def server() -> tuple[str, str] | None:
    """The address and the token of the running server, or None."""
    try:
        os.kill(int((SUPPORT / "server.pid").read_text()), 0)
        lines = (SUPPORT / "start.log").read_text().splitlines()
        page = [s for s in lines if s.startswith(ADDRESS)][-1].removeprefix(ADDRESS)
    except (OSError, ValueError, IndexError):
        return None
    base, token = page.split("/#token=")
    return base, token


def call(method: str, path: str, body: object = None) -> dict:
    """One call as the menu bar app makes it; an error's answer too."""
    found = server()
    if found is None:
        raise Failed("no EPM2Mod server runs")
    request = urllib.request.Request(
        found[0] + path,
        json.dumps(body or {}).encode() if method == "POST" else None,
        {
            "X-EPM2-Token": found[1],
            "X-EPM2-Client": "menubar",
            "Content-Type": "application/json",
        },
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        return {"http": error.code, **json.load(error)}
    except OSError as error:
        raise Failed(f"{path}: {error}") from None


def run() -> dict:
    """The tethering run's state, {} for none."""
    return call("GET", "/api/webcam").get("tether") or {}


def until(what: str, seconds: float, ready) -> float:
    """Wait for ``ready()``; return how long it took."""
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        if ready():
            return time.monotonic() - start
        time.sleep(0.25)
    state = run() if server() else "no server"
    raise Failed(f"not {what} after {seconds:g} s: {state}")


class Steps:
    """The steps, in order; each returns what it measured."""

    def __init__(self, folder: Path, cable: bool) -> None:
        self.folder, self.cable, self.asked = folder, cable, 0
        self.is_cut = False
        self.photos = folder / "Photos"
        self.results: list[dict[str, str]] = []

    def step(self, name: str, work, needs_cable: bool = False) -> None:
        """Do one step, print its result and keep it."""
        if needs_cable and not self.cable:
            result, note = "NOT RUN", "needs the rig"
        else:
            try:
                result, note = "PASS", work()
            except Failed as error:
                result, note = "FAIL", str(error)
                if self.is_cut:
                    self.relay("join")  # the next step needs the camera
        self.results.append({"step": name, "result": result, "note": note})
        print(f"{result}: {name}: {note}", flush=True)

    def relay(self, do: str) -> None:
        """Ask the other computer to cut or join the cable, and wait until it has."""
        self.asked, self.is_cut = self.asked + 1, do == "cut"
        done = self.folder / f"relay-{self.asked}"
        print(f"RELAY {do} {done}", flush=True)
        end = time.monotonic() + 60
        while not done.exists():
            if time.monotonic() > end:
                raise Failed("the rig did not answer in 60 s")
            time.sleep(0.2)

    def quit(self) -> None:
        """End the server, and with it the run."""
        if server():
            call("POST", "/api/quit")
            until("gone", 30, lambda: server() is None)

    def start(self, folder: Path | None = None) -> None:
        """Start the server with a run, as Start Tethering does."""
        self.quit()
        folder = folder or self.photos
        arguments = [
            "--background",
            "--width",
            "1920",
            "--tether",
            str(folder),
            "--only",
            "both",
        ]
        subprocess.Popen(
            ["/bin/sh", LAUNCH, *arguments],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # the first start of a new copy downloads Python
        end = time.monotonic() + 300
        while server() is None:
            if time.monotonic() > end:
                raise Failed("no server in 300 s")
            time.sleep(0.25)

    def connected(self, seconds: float = 90) -> float:
        """Wait for the camera; how long it took."""
        return until("connected", seconds, lambda: run().get("status") == "connected")

    def shoot(self) -> float:
        """Take a photo from the Mac and wait for both its files; how long that took."""
        before = run().get("photos", 0)
        call("POST", "/api/tether/shoot")
        return until("copied", 40, lambda: run().get("photos") == before + 1)

    def check_files(self, photos: int) -> str:
        """Each photo is a whole JPEG and a RAW file."""
        jpegs, raws = sorted(self.photos.glob("*.JPG")), sorted(
            self.photos.glob("*.ORF")
        )
        if len(jpegs) != photos or [f.stem for f in jpegs] != [f.stem for f in raws]:
            raise Failed(
                f"{len(jpegs)} JPEG and {len(raws)} RAW files for {photos} photos"
            )
        for file in jpegs:
            data = file.read_bytes()
            if data[:2] != b"\xff\xd8" or b"\xff\xd9" not in data[-65536:]:
                raise Failed(f"{file.name} is not a whole JPEG")
        return f"{photos} photos, each a JPEG and a RAW file"

    def waits(self) -> str:
        """Start with the cable out, then connect."""
        self.relay("cut")
        self.start()
        until("waiting", 30, lambda: run().get("status") == "waiting")
        self.relay("join")
        return f"waiting, then connected {self.connected():.0f} s after the cable"

    def photos_land(self) -> str:
        """Take 3 photos from the Mac."""
        if not server() or run().get("status") != "connected":
            self.start()
            self.connected()
        times = [f"{self.shoot():.1f}" for _ in range(3)]
        return f"{self.check_files(3)}; copied after {', '.join(times)} s"

    def reconnects(self) -> str:
        """Cut the cable for a few seconds."""
        self.relay("cut")
        lost = until("disconnected", 30, lambda: run().get("status") == "reconnecting")
        left = run().get("wait_left")
        self.relay("join")
        back = self.connected()
        self.shoot()
        note = self.check_files(4)
        return (
            f"seen after {lost:.0f} s, {left} s left, back after {back:.0f} s; {note}"
        )

    def stops_while_away(self) -> str:
        """Stop with the cable out."""
        self.relay("cut")
        until("disconnected", 30, lambda: run().get("status") == "reconnecting")
        call("POST", "/api/tether/stop")
        took = until("stopped", 10, lambda: run().get("status") == "stopped")
        error = run().get("error")
        self.relay("join")
        if took > 5 or error:
            raise Failed(f"stopped after {took:.1f} s, error {error}")
        return f"stopped after {took:.1f} s, with no error"

    def video_app(self) -> str:
        """The camera extension asks for the stream during tethering: the run keeps the camera."""
        self.start()
        self.connected()
        request = urllib.request.Request(
            "http://127.0.0.1:8484/stream.h264",
            headers={"User-Agent": "EPM2Mod camera extension"},
        )
        try:
            urllib.request.urlopen(request, timeout=5).close()
        except OSError:
            pass  # no picture comes, as expected
        state = call("GET", "/api/webcam")
        if state["user"] != "tether" or state["problem"] != "busy":
            raise Failed(
                f"the camera's user is {state['user']}, problem {state['problem']}"
            )
        took = self.shoot()
        return f"tethering keeps the camera, and the next photo came after {took:.1f} s"

    def webcam_first(self) -> str:
        """Start Tethering while the webcam runs is refused."""
        call("POST", "/api/tether/stop")
        until(
            "stopped", 30, lambda: run().get("status") not in ("connected", "waiting")
        )
        call("POST", "/api/webcam", {"action": "start", "width": 1920})
        until("live", 60, lambda: call("GET", "/api/webcam")["status"] == "streaming")
        answer = call(
            "POST", "/api/tether/start", {"folder": str(self.photos), "only": "both"}
        )
        call("POST", "/api/webcam", {"action": "stop"})
        until("free", 60, lambda: call("GET", "/api/webcam")["user"] == "")
        if answer.get("http") != 400:
            raise Failed(f"the start was not refused: {answer}")
        return answer["error"]

    def bad_disk(self, size: str, leaves: bool, cause: str) -> str:
        """Tether onto a disk image that is taken away, or is too small for a photo."""
        image, volume = self.folder / f"{size}.dmg", Path("/Volumes/EPM2TEST")
        make = [
            "hdiutil",
            "create",
            "-size",
            size,
            "-fs",
            "HFS+",
            "-volname",
            volume.name,
        ]
        for command in (
            [*make, str(image)],
            ["hdiutil", "attach", "-nobrowse", str(image)],
        ):
            done = subprocess.run(command, capture_output=True, text=True)
            if done.returncode:
                raise Failed(f"{' '.join(command[:2])}: {done.stderr.strip()}")
        detach = ["hdiutil", "detach", "-force", str(volume)]
        try:
            self.start(volume / "Shoot")
            self.connected()
            if leaves:
                self.shoot()
                subprocess.run(detach, capture_output=True, check=True)
            call("POST", "/api/tether/shoot")
            until("failed", 40, lambda: run().get("status") == "failed")
            error = run()["error"]
        finally:
            subprocess.run(detach, capture_output=True)
        if cause not in error or "were not copied" not in error:
            raise Failed(error)
        return error

    def server_ends(self) -> str:
        """The server's end frees the camera for the next start."""
        self.start()
        self.connected()
        start = time.monotonic()
        self.quit()
        took = time.monotonic() - start
        self.start()
        return f"ended in {took:.1f} s, and the next start connected after {self.connected():.0f} s"

    def all(self) -> None:
        """Every step, in order."""
        self.step("1 waits for the camera", self.waits, True)
        self.step("2 photos land", self.photos_land)
        self.step("3 reconnects", self.reconnects, True)
        self.step("4 stops while disconnected", self.stops_while_away, True)
        self.step("5a a video app during tethering", self.video_app)
        self.step("5b tethering during the webcam", self.webcam_first)
        if sys.platform == "darwin":
            self.step(
                "7a the drive is gone", lambda: self.bad_disk("120m", True, "is gone")
            )
            self.step(
                "7b the drive is full", lambda: self.bad_disk("4m", False, "is full")
            )
        self.step("10 the server ends", self.server_ends)
        self.quit()


def on_mac(folder: Path, cable: bool) -> int:
    """Run every step on this Mac; 0 when none failed."""
    if not Path(LAUNCH).is_file():
        print(f"FAIL: no {LAUNCH}: put EPM2Mod in Applications and open it once")
        return 1
    if server() and call("GET", "/api/webcam").get("user"):
        print("FAIL: the camera is in use: stop the webcam and tethering first")
        return 1
    shutil.rmtree(folder / "Photos", ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    steps = Steps(folder, cable)
    try:
        steps.all()
    finally:
        (folder / "result.json").write_text(json.dumps(steps.results, indent=1) + "\n")
    print("\n" + PERSON, flush=True)
    return int(any(r["result"] == "FAIL" for r in steps.results))


def from_here(mac: str, rig: str) -> int:
    """Copy this file to the Mac, run it in its Terminal, and work the rig's relay when it asks."""

    def ssh(host: str, command: str) -> str:
        done = subprocess.run(
            ["ssh", "-n", "-o", "BatchMode=yes", host, command],
            capture_output=True,
            text=True,
        )
        if done.returncode:
            raise SystemExit(f"{host}: {command}: {done.stderr.strip()}")
        return done.stdout

    ssh(mac, f"rm -rf ~/{FOLDER} && mkdir ~/{FOLDER}")
    subprocess.run(
        ["scp", "-q", "-o", "BatchMode=yes", __file__, f"{mac}:{FOLDER}/mac_run.py"],
        check=True,
    )
    # Terminal, not ssh: macOS shows the camera only to a program of the user's login session
    options = "--here" + (" --cable" if rig else "")
    line = (
        f"cd ~/{FOLDER} && python3 -u mac_run.py {options} > log 2>&1; echo $? > ended"
    )
    ssh(
        mac,
        f"cd ~/{FOLDER} && echo {shlex.quote(line)} > run.command && chmod +x run.command && open -a Terminal run.command",
    )
    shown, end = 0, time.monotonic() + 1800
    try:
        while time.monotonic() < end:
            lines = ssh(
                mac,
                f"cd ~/{FOLDER} && touch log && ended=$(cat ended 2>/dev/null); cat log; echo END $ended",
            ).splitlines()
            for text in lines[shown:-1]:
                if text.startswith("RELAY "):
                    _, do, done = text.split(" ", 2)
                    ssh(rig, f"pinctrl set 27 op {'dh' if do == 'cut' else 'dl'}")
                    ssh(mac, f"touch {shlex.quote(done)}")
                print(text, flush=True)
            shown = len(lines) - 1
            if lines[-1] != "END":
                return int(lines[-1].split()[1])
            time.sleep(1)
    finally:
        if rig:
            ssh(rig, "pinctrl set 27 op dl")  # the cable is never left cut
    raise SystemExit("no end in 30 minutes")


def main() -> int:
    """Read the options and run."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--mac", help="the Mac, for ssh")
    where.add_argument("--here", action="store_true", help="this computer is the Mac")
    parser.add_argument(
        "--rig",
        default="",
        help="the rig with the relay in the camera's cable, for ssh",
    )
    parser.add_argument("--cable", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.here:
        return on_mac(Path.home() / FOLDER, args.cable)
    return from_here(args.mac, args.rig)


if __name__ == "__main__":
    raise SystemExit(main())
