"""The camera over USB mode MTP on macOS, with no root: ImageCaptureCore through the helper ``ptp_helper.swift``.

macOS gives the camera's MTP interface to ImageCaptureCore, which any user may use, and only in the user's login
(GUI) session. The helper does one PTP transaction per frame (the frame format is in ``ptp_helper.swift``);
``HelperWrap`` has ``camshell.PtpLink``'s ``request``, so ``camlink.PtpTransport`` works over it with the same op
check and the same shell allow-list.

``open_mtp`` connects to the per-user launch agent's socket (``SOCKET``) when the agent runs, so a command started
from ssh or another program still reaches the camera; otherwise it starts the helper itself, which works from a
Terminal of the login session. ``agent_install`` puts the helper in place (``helper_binary``: the app's signed copy,
or a checkout's own swiftc build) and loads the agent with launchctl, in the user's own folders: no admin rights.
After a reinstall from ssh the agent saw no camera (2026-12-12, cause not known then); on 2026-12-17 the same symptom
came from a helper file swapped between a checkout's build and the app's signed copy, which macOS's Removable
Volumes permission refuses (``helper_binary``).

Camera-tested 2026-12-11 (the MTP probe of the USB live view experiment): in MTP mode the camera answers 0x9484 peek
through ImageCaptureCore, though GetDeviceInfo does not list it, at 28.6 MB/s.
"""

from __future__ import annotations

import contextlib
import json
import os
import plistlib
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import IO, Any

from . import camlink, camshell
from .camlink import PtpTransport, StartError
from .errors import UnavailableError

#: The launch agent's label, and where the helper, its socket and the agent's log live (the user's own folders).
LABEL = "org.epm2mod.ptp-agent"
HOME = Path.home() / "Library" / "Application Support" / "EPM2Mod"
SOCKET = HOME / "ptp-agent.sock"
#: The settings that a webcam or tethering session changed, by camera serial, while it runs (``camjournal``).
JOURNAL = HOME / "camera-restore.json"
#: The app's helper, a copy of its signed ``SHIPPED``: one fixed name, so the permission macOS attaches to it holds
#: across sessions and app updates. Only the app writes it (``helper_binary``).
HELPER = HOME / "ptp_helper"
#: The helper of a checkout, or of a release with no signed helper, when no app is installed: its own file.
UNSIGNED = HOME / "ptp_helper-unsigned"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
#: The helper's source, next to this module.
SOURCE = Path(__file__).with_name("ptp_helper.swift")
#: The helper built for Apple silicon and Intel Macs, next to the source in a release (the Installer workflow builds
#: it on a Mac and the disk image signs it); a checkout has none, so swiftc builds it.
SHIPPED = SOURCE.with_name("ptp_helper")
#: With the environment variable EPM2MOD_PTP_DEBUG set, each transaction is logged on stderr: op, parameters, the
#: bytes sent, the answer code, its parameter count and the bytes received.
DEBUG = bool(os.environ.get("EPM2MOD_PTP_DEBUG"))
#: The shell's operations, and what an empty response to them through ImageCaptureCore means (camera 2026-12-12).
SHELL_OPS = (camshell.SHELL, camshell.READBACK)
SHELL_OVER_MTP = (
    "the camera's shell got no answer over USB mode MTP: the cable was pulled or the camera switched off (with a "
    "firmware before usb-tools-5 the shell never answers over MTP)"
)
#: The longest answer a frame may carry: a peek of 2 MiB, and its header.
FRAME_MAX = camlink.PEEK_MAX + 0x10000
#: The request code the helper answers itself, never sending it to the camera: the PTP events since the last ask,
#: as JSON (``HelperWrap.events``). A helper whose hello says ``"events": true`` has it.
EVENTS = 0


class HelperWrap:
    """PTP transactions in frames over a pipe to the helper (or the agent's socket), as ``camshell.Wrap`` makes them."""

    def __init__(self, reader: IO[bytes], writer: IO[bytes]) -> None:
        """Use the helper's output ``reader`` and input ``writer``."""
        self.reader, self.writer = reader, writer
        #: True when the helper's hello said it answers ``EVENTS``.
        self.hears_events = False

    def frame(self) -> tuple[int, list[int], bytes]:
        """Read one frame: code, parameters, data.

        Raises:
            UnavailableError: when the helper ended, sent a bad frame, or failed (code 0: its message).
        """

        def read(size: int) -> bytes:
            """Require a whole field, preserving the agent's hello timeout."""
            try:
                data = self.reader.read(size)
            except TimeoutError:
                raise
            except (OSError, ValueError) as error:
                raise UnavailableError(
                    f"the MTP helper read failed: {error}"
                ) from error
            if len(data) != size:
                raise UnavailableError(
                    "the MTP helper stopped: is the camera still connected?"
                )
            return data

        head = read(4)
        length = struct.unpack("<I", head)[0]
        if not 4 <= length <= FRAME_MAX:
            raise UnavailableError(f"the MTP helper sent a frame of {length} bytes")
        body = read(length)
        code, count = struct.unpack_from("<HH", body)
        if 4 + 4 * count > length:
            raise UnavailableError("the MTP helper sent incomplete parameters")
        params = list(struct.unpack_from(f"<{count}I", body, 4))
        data = body[4 + 4 * count :]
        if code == 0:
            raise UnavailableError(data.decode("utf-8", "replace"))
        return code, params, data

    def request(
        self,
        code: int,
        params: Sequence[int],
        send: bytes | None = None,
        receive: bool = False,
        limit: int = camshell.CAPTURE,
    ) -> tuple[int, list[int], bytes]:
        """Make one PTP transaction; return the response code, its parameters and the data received.

        Ctrl-C waits until the transaction is complete (``camshell.deferred_signals``).

        Raises:
            UnavailableError: as ``frame``, and when the data is longer than ``limit``.
        """
        camshell.refuse_whole_file(code)
        out = send or b""
        body = struct.pack(f"<HH{len(params)}I", code, len(params), *params) + out
        with camshell.deferred_signals():
            try:
                self.writer.write(struct.pack("<I", len(body)) + body)
                self.writer.flush()
            except OSError:  # the helper ended (the camera left, or it was stopped)
                raise UnavailableError(
                    "the MTP helper stopped: is the camera still connected?"
                ) from None
            try:
                answer, rparams, data = self.frame()
            except UnavailableError as error:
                if code in SHELL_OPS and "short PTP response" in str(error):
                    raise UnavailableError(SHELL_OVER_MTP) from None
                raise
        if DEBUG:
            print(
                f"ptp 0x{code:04X} {[hex(p) for p in params]} out {len(out)} B -> 0x{answer:04X} "
                f"{len(rparams)} params, {len(data)} B",
                file=sys.stderr,
            )
        if len(data) > limit:
            raise UnavailableError(
                f"a data length of {len(data)} bytes: {camshell.RESET}"
            )
        return answer, rparams, data

    def events(self) -> bytes:
        """The PTP events the helper heard since the last ask (event containers one after another); empty for a
        helper without ``EVENTS``."""
        if not self.hears_events:
            return b""
        _, _, data = self.request(EVENTS, [], limit=camlink.READ_MAX)
        return bytes.fromhex(json.loads(data or b"{}").get("events", ""))


def helper_binary(rebuild: bool = False) -> tuple[Path, str]:
    """The helper to start, and what was done to put it in place ("" for nothing).

    macOS ties the user's Removable Volumes permission to the helper's path and code: an Allow given to an unsigned
    build pins that build, and the app's signed helper at the same path is then refused ("Failed to match existing
    code requirement", owner's Mac 2026-12-17), and the reverse. So only the app writes ``HELPER``:

    - The app (``SHIPPED`` is signed with a team and macOS starts it) keeps a copy of it at ``HELPER``, and puts it
      back whenever the file there differs.
    - Anything else (a checkout, a release without a signed helper) uses the installed app's helper when ``HELPER``
      is signed, else its own build at ``UNSIGNED``: a copy of ``SHIPPED`` when macOS starts it, else swiftc's,
      made when missing or on ``rebuild``.

    Raises:
        StartError: when there is no helper macOS starts and swiftc is missing or fails.
    """
    if signed(SHIPPED) and not blocked(SHIPPED):
        if HELPER.is_file() and HELPER.read_bytes() == SHIPPED.read_bytes():
            return HELPER, ""
        replaced = HELPER.exists()
        _place(HELPER, lambda built: shutil.copyfile(SHIPPED, built))
        if replaced:
            return (
                HELPER,
                f"restored the app's signed helper to {HELPER}: the file there was another one",
            )
        return HELPER, f"copied the shipped helper to {HELPER}"
    if signed(HELPER):
        return (
            HELPER,
            f"uses the installed app's signed helper {HELPER} (this copy never replaces it)",
        )
    if UNSIGNED.exists() and not rebuild:
        return UNSIGNED, ""
    if SHIPPED.is_file() and not blocked(SHIPPED):
        _place(UNSIGNED, lambda built: shutil.copyfile(SHIPPED, built))
        return UNSIGNED, f"copied the shipped helper to {UNSIGNED}"
    _place(UNSIGNED, _compile)
    return UNSIGNED, f"built {UNSIGNED}"


def _place(path: Path, make: Callable[[Path], object]) -> None:
    """Make the helper at ``path`` through a new file, so a failed make leaves the old one."""
    HOME.mkdir(parents=True, exist_ok=True)
    built = path.with_name(path.name + ".new")
    make(built)
    built.chmod(0o755)
    built.replace(path)


def signed(path: Path) -> bool:
    """Return True if ``path`` is signed with a team's certificate, as the app's helper is; False for an ad hoc
    build (swiftc signs ad hoc), a missing file, or not macOS."""
    if not path.is_file():
        return False
    try:
        answer = subprocess.run(
            ["codesign", "-dv", str(path)], capture_output=True, text=True
        )
    except OSError:  # not macOS
        return False
    team = re.search(r"^TeamIdentifier=(.+)$", answer.stderr, re.M)
    return answer.returncode == 0 and team is not None and team.group(1) != "not set"


def blocked(path: Path) -> bool:
    """Return True if Gatekeeper refuses to start ``path``: it came from the internet (it has the quarantine
    attribute, which a copy keeps: macOS 15.7, 2026-12-12) and is not signed with a Developer ID and notarized.

    The assessment's type is ``install``: ``execute`` is for app bundles and rejects each command line program, the
    app's notarized helper too ("does not seem to be an app", macOS 15.7, 2027-01-01).
    """
    try:
        quarantined = subprocess.run(
            ["xattr", "-p", "com.apple.quarantine", str(path)], capture_output=True
        )
        if quarantined.returncode:
            return False
        assessed = subprocess.run(
            ["spctl", "--assess", "--type", "install", str(path)], capture_output=True
        )
    except OSError:  # not macOS
        return False
    return assessed.returncode != 0


def _compile(built: Path) -> None:
    """Build the helper from ``SOURCE`` into ``built`` with swiftc.

    Raises:
        StartError: when swiftc is missing or fails.
    """
    try:
        answer = subprocess.run(
            ["swiftc", "-O", str(SOURCE), "-o", str(built)],
            capture_output=True,
            text=True,
            timeout=600,
        )
    except (OSError, subprocess.SubprocessError) as error:
        if SHIPPED.is_file():
            raise StartError(
                "macOS does not start the camera helper of this download, because it came from the internet "
                "and is not notarized: install EPM2Mod from the .dmg for macOS, or run 'xcode-select --install' "
                "once so that swiftc builds the helper, then run again"
            ) from None
        raise StartError(
            f"the MTP helper needs swiftc ({error}): run 'xcode-select --install' once, then run again"
        ) from None
    if answer.returncode:
        raise StartError(
            f"swiftc could not build the MTP helper: {answer.stderr.strip()[-500:]}"
        )


def _hello(wrap: HelperWrap) -> dict[str, Any]:
    """The helper's first frame: the camera's product id and name.

    Raises:
        StartError: the helper's message when it found no camera or could not open its session.
    """
    try:
        _, _, data = wrap.frame()
    except UnavailableError as error:
        raise StartError(str(error)) from None
    info: dict[str, Any] = json.loads(data or b"{}")
    wrap.hears_events = bool(info.get("events"))
    return info


#: The start of the helper's message when it finds no camera (ptp_helper.swift, ``open``).
NO_CAMERA = "no Olympus camera in USB mode MTP"


def camera_on_usb(product: int = camshell.MTP_PID) -> bool:
    """Return True when macOS lists an E-PM2 with USB ``product`` on the bus (``ioreg``): 0x012F (303) is MTP,
    0x012E (302) Storage."""
    return any(
        device.get("idProduct") == product and device.get("USB Product Name") == "E-PM2"
        for device in _olympus_devices()
    )


def usb_products() -> list[int]:
    """Return the USB product id of each Olympus device (vendor 0x07B4) that macOS lists on the bus (``ioreg``)."""
    return [int(device.get("idProduct", 0)) for device in _olympus_devices()]


def _olympus_devices() -> list[dict[str, Any]]:
    """Return the ``ioreg`` entry of each USB device with the Olympus vendor id (0x07B4); none when it fails."""
    listing = subprocess.run(["ioreg", "-a", "-p", "IOUSB", "-l"], capture_output=True)
    if listing.returncode or not listing.stdout:
        return []
    try:
        root = plistlib.loads(listing.stdout)
    except plistlib.InvalidFileException:
        return []
    devices = (
        [root]
        if isinstance(root, dict)
        else list(root) if isinstance(root, list) else []
    )
    found = []
    while devices:
        device = devices.pop()
        if device.get("idVendor") == camshell.VID:
            found.append(device)
        devices.extend(device.get("IORegistryEntryChildren", []))
    return found


def open_mtp(
    allow: camshell.AllowList, sock: Path = SOCKET, restart: bool = True
) -> PtpTransport:
    """Open the camera over MTP: through the launch agent's socket when it answers, else a helper of this process.

    An agent that finds no camera while macOS lists the E-PM2 has stopped seeing cameras (camera run A1,
    2026-12-13: after a stop and start it saw none until it was killed): it is restarted once, with a line on
    stderr, and the camera is opened again.

    An agent that sends no hello within ``HELLO_WAIT`` seconds is busy with an earlier client's session (owner's
    Mac, 2026-12-16: an app force-quit 14 h before still held it): it is restarted the same way, which ends that
    session. With ``restart`` False (a read-only reader) a busy agent is left alone and the open fails: camera run
    054 restarted the agent for a Debug Log read and broke a webcam stream.

    Raises:
        StartError: not macOS, no helper, no camera in MTP mode, or no session.
    """
    try:
        return _plain(lambda: _open_mtp(allow, sock))
    except StartError as error:
        busy = str(error).startswith(AGENT_BUSY)
        unseen = str(error).startswith(NO_CAMERA) and camera_on_usb()
        if unseen and not sock.exists():
            # no agent runs: a helper outside the login session sees no camera (soak 045, after the server's stop)
            raise StartError(
                f"{NO_CAMERA}: the camera agent is not running; start it with `epm2mod camera agent install`, "
                "then try again"
            ) from None
        if busy and not restart:
            raise StartError(
                f"{AGENT_BUSY}: another client's session holds it (a webcam or tether session); this read leaves "
                "that session alone: try again when it ends"
            ) from None
        if not (busy or (unseen and sock.exists())):
            raise
    why = (
        "another client's session holds it"
        if busy
        else "it sees no camera while macOS lists the E-PM2"
    )
    print(f"camera agent: {why}; restarting it", file=sys.stderr, flush=True)
    old = _inode(sock)
    subprocess.run(
        ["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/{LABEL}"],
        capture_output=True,
        text=True,
    )
    for _ in range(
        50
    ):  # the new agent makes its socket again (a test connect would open the camera)
        time.sleep(0.2)
        if _inode(sock) not in (None, old):
            break
    return _plain(lambda: _open_mtp(allow, sock))


#: How long a client of the agent's socket waits for the hello: the agent opens the camera in at most 5 s
#: (``ptp_helper.swift``, ``listen``), so a longer wait means an earlier client still holds it.
HELLO_WAIT = 20.0
#: The start of the error when the agent sent no hello in ``HELLO_WAIT`` seconds.
AGENT_BUSY = "the camera helper did not open the camera"

#: The helper's session error that macOS words as "The operation couldn't be completed." (camera 2026-12-13): the
#: cause is not known; another app that holds the camera is the one the user can act on (I).
SESSION_FAILED = "the camera's session:"


def _plain(opener: Callable[[], PtpTransport]) -> PtpTransport:
    """``opener()``, with the helper's own no-camera and session sentences in the user's steps.

    Raises:
        StartError: as ``opener``, in plain words.
    """
    try:
        return opener()
    except StartError as error:
        text = str(error)
        if text.startswith(NO_CAMERA):
            raise StartError(f"{NO_CAMERA}: {camlink.REPLUG}") from None
        if text.startswith(SESSION_FAILED):
            raise StartError(
                "the camera did not open its connection: quit Photos and Image Capture if one is open, then "
                + camlink.REPLUG
            ) from None
        raise


def _inode(path: Path) -> int | None:
    """The inode of ``path``, or None when it is missing."""
    try:
        return path.stat().st_ino
    except OSError:
        return None


def start_helper() -> subprocess.Popen[bytes]:
    """Start a helper of this process on the camera, for when no agent runs."""
    return subprocess.Popen(
        [str(helper_binary()[0]), "stdio"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )


def _open_mtp(allow: camshell.AllowList, sock: Path) -> PtpTransport:
    """``open_mtp`` without the agent's restart.

    Raises:
        StartError: as ``open_mtp``.
    """
    if sys.platform != "darwin":
        raise StartError(
            "this command runs on macOS only: it needs the ImageCaptureCore link to the camera in USB mode MTP"
        )
    link = None
    if sock.exists():
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            client.connect(str(sock))
            link = client
        except OSError:
            client.close()
    if link is None and agent_pid() is not None:
        # the agent runs but its socket did not answer: a helper of this process would be a second one on the camera
        raise StartError(f"{AGENT_BUSY}: {camlink.REPLUG}")
    if link is None and sock.exists():
        # no agent behind the socket (soak 045: left by an agent unloaded earlier): the agent is not running
        with contextlib.suppress(OSError):
            sock.unlink()
    if link is not None:
        link.settimeout(HELLO_WAIT)
        reader, writer = link.makefile("rb"), link.makefile("wb")

        def close() -> None:
            """End the session: the agent sends CloseSession when the client leaves."""
            for part in (writer, reader):
                with contextlib.suppress(OSError):
                    part.close()
            link.close()

        try:
            transport = over(reader, writer, close, allow)
        except TimeoutError:
            raise StartError(f"{AGENT_BUSY}: {camlink.REPLUG}") from None
        link.settimeout(None)
        return transport
    else:
        proc = start_helper()
        assert proc.stdin is not None and proc.stdout is not None
        reader, writer = proc.stdout, proc.stdin

        def close() -> None:
            """End the session: the helper sends CloseSession when its input ends."""
            with contextlib.suppress(OSError):
                writer.close()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    return over(reader, writer, close, allow)


def over(
    reader: IO[bytes],
    writer: IO[bytes],
    close: Callable[[], None],
    allow: camshell.AllowList,
) -> PtpTransport:
    """A transport over a helper's pipe (or the agent's socket), after its hello frame.

    Raises:
        StartError: as ``_hello`` (then ``close`` has run).
    """
    wrap = HelperWrap(reader, writer)
    try:
        info = _hello(wrap)
    except BaseException:
        close()
        raise
    link = PtpTransport(
        wrap, camshell.Guard(allow, may_grab=True), close, wrap.events
    )  # MTP only
    link.product = int(info.get("product", 0))
    return link


#: The command lines of an EPM2Mod server (the app start script runs ``python -m epm2mod serve``; a checkout ``epm2mod
#: serve``) and of the helper's two modes.
SERVER = re.compile(r"(?:-m |/|^)epm2mod serve\b")
STDIO = re.compile(r"ptp_helper\S* stdio\b")
SERVE = re.compile(r"ptp_helper\S* serve\b")


def processes() -> list[tuple[int, int, str]]:
    """Every process of this Mac as (pid, parent pid, command line), from ``ps``."""
    out = subprocess.run(
        ["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True
    ).stdout
    rows = []
    for line in out.splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            rows.append((int(parts[0]), int(parts[1]), parts[2]))
    return rows


def agent_pid() -> int | None:
    """The pid launchd gives the agent now, or None when it is not loaded or not running."""
    try:
        answer = subprocess.run(
            ["launchctl", "print", f"gui/{os.getuid()}/{LABEL}"],
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:  # not macOS
        return None
    found = re.search(r"^\s*pid = (\d+)", answer.stdout, re.M)
    return int(found.group(1)) if answer.returncode == 0 and found else None


def stale(
    rows: Sequence[tuple[int, int, str]], me: int, agent: int | None
) -> list[tuple[int, str]]:
    """The processes of earlier starts that can hold the camera, as (pid, what).

    These are another EPM2Mod server (not this one or its parents), a ``ptp_helper stdio`` whose program is gone
    (parent pid 1), and a ``ptp_helper serve`` that launchd does not run as the agent now. A helper of a running
    command (``epm2mod camera live`` in a Terminal) has a parent, and stays.
    """
    parent = {pid: ppid for pid, ppid, _ in rows}
    mine = set()
    pid: int | None = me
    while pid and pid not in mine:
        mine.add(pid)
        pid = parent.get(pid)
    found = []
    for pid, ppid, command in rows:
        if pid in mine:
            continue
        if SERVER.search(command):
            found.append((pid, "an earlier EPM2Mod server"))
        elif STDIO.search(command) and ppid == 1:
            found.append((pid, "a camera helper whose program has gone"))
        elif SERVE.search(command) and pid != agent:
            found.append((pid, "a camera helper that is not the agent"))
    return found


def end_stale(
    sock: Path = SOCKET,
    rows: Callable[[], list[tuple[int, int, str]]] = processes,
    agent: Callable[[], int | None] = agent_pid,
    kill: Callable[[int, int], None] = os.kill,
    sleep: Callable[[float], None] = time.sleep,
    wait: float = 15.0,
) -> list[str]:
    """End what earlier starts left holding the camera, before this start opens it; return what was done.

    Each process of ``stale`` gets SIGTERM: a server then ends its webcam session as Close does (the camera's
    settings come back), and a helper's session closes when it exits. One still running after ``wait`` seconds gets
    SIGKILL. A socket with no agent behind it is removed, so ``open_mtp`` starts a helper of its own.
    """
    running = agent()
    found = stale(rows(), os.getpid(), running)
    done = []
    for pid, what in found:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            kill(pid, signal.SIGTERM)
            done.append(f"ended {what} (pid {pid})")
    left = {pid for pid, _ in found}
    for _ in range(int(wait / 0.2)):
        left = {pid for pid in left if _alive(pid, kill)}
        if not left:
            break
        sleep(0.2)
    for pid in left:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            kill(pid, signal.SIGKILL)
            done.append(f"killed pid {pid}, which did not end in {wait:.0f} s")
    if running is None and sock.exists():
        with contextlib.suppress(OSError):
            sock.unlink()
            done.append(f"removed {sock}: no agent answers on it")
    return done


def _alive(pid: int, kill: Callable[[int, int], None]) -> bool:
    """Return True if ``pid`` still runs (signal 0 checks without sending)."""
    try:
        kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


PLIST_TEXT = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>{label}</string>
<key>ProgramArguments</key><array><string>{binary}</string><string>serve</string><string>{socket}</string></array>
<key>RunAtLoad</key><true/>
<key>KeepAlive</key><true/>
<key>LimitLoadToSessionType</key><string>Aqua</string>
<key>StandardErrorPath</key><string>{log}</string>
</dict></plist>
"""


def agent_install(rebuild: bool = True) -> list[str]:
    """Put the helper in place (``helper_binary``) and load the launch agent in the user's login session; return
    what was done. ``rebuild``: build a checkout's own helper again even when one is there.

    Raises:
        StartError: not macOS, no helper macOS starts and no swiftc, or launchctl refused.
    """
    if sys.platform != "darwin":
        raise StartError("the camera agent is for macOS")
    domain = f"gui/{os.getuid()}"
    unload(domain)
    binary, made = helper_binary(rebuild=rebuild)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_text(
        PLIST_TEXT.format(
            label=LABEL, binary=binary, socket=SOCKET, log=HOME / "ptp-agent.log"
        ),
        encoding="utf-8",
    )
    answer = subprocess.run(
        ["launchctl", "bootstrap", domain, str(PLIST)], capture_output=True, text=True
    )
    if answer.returncode:
        raise StartError(
            f"launchctl did not load the agent ({answer.stderr.strip()}): log in on the Mac's screen, then run "
            "again"
        )
    return [
        line for line in (made, f"wrote {PLIST}", f"loaded {LABEL} in {domain}") if line
    ]


def agent_start() -> list[str]:
    """At the app's start: load the agent, in place of any earlier one, with this install's helper; return what was
    done. The helper file is replaced only when it is not the app's own signed copy (``helper_binary``). The app's
    quit unloads it (``agent_uninstall``).

    Raises:
        StartError: as ``agent_install``.
    """
    return agent_install(rebuild=False)


def loaded(domain: str) -> bool:
    """Return True if launchd has the agent in ``domain``."""
    service = f"{domain}/{LABEL}"
    return (
        subprocess.run(["launchctl", "print", service], capture_output=True).returncode
        == 0
    )


def unload(
    domain: str, wait: float = 10.0, sleep: Callable[[float], None] = time.sleep
) -> None:
    """Unload the agent from ``domain`` if it is loaded, and wait until launchd has let it go: a bootstrap while
    the old one is still going fails with "Bootstrap failed: 5: Input/output error" (owner's Mac, 2026-12-12).

    Raises:
        StartError: when the agent is still loaded after ``wait`` seconds.
    """
    if not loaded(domain):
        return
    subprocess.run(["launchctl", "bootout", f"{domain}/{LABEL}"], capture_output=True)
    for _ in range(int(wait / 0.2)):
        if not loaded(domain):
            return
        sleep(0.2)
    raise StartError(
        f"launchctl did not unload the running agent {LABEL} within {wait:.0f} s: log out and in, then run again"
    )


def agent_uninstall() -> list[str]:
    """Unload the agent and remove its plist; the compiled helper stays in its folder."""
    subprocess.run(
        ["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], capture_output=True
    )
    done = [f"unloaded {LABEL}"]
    if SOCKET.exists():
        # the helper leaves its socket: one with no agent behind it reads as a wedged agent (soak 045)
        SOCKET.unlink()
        done.append(f"removed {SOCKET}")
    if PLIST.exists():
        PLIST.unlink()
        done.append(f"removed {PLIST}")
    return done


def agent_status() -> str:
    """One line: whether the agent's socket answers."""
    if not SOCKET.exists():
        return f"the camera agent is not running ({SOCKET} does not exist)"
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        client.connect(str(SOCKET))
    except OSError as error:
        return f"the camera agent does not answer on {SOCKET} ({error})"
    finally:
        client.close()
    return f"the camera agent answers on {SOCKET}"
