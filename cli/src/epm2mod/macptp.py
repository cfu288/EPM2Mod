"""The camera over USB mode MTP on macOS, with no root: ImageCaptureCore through the helper ``ptp_helper.swift``.

macOS gives the camera's MTP interface to ImageCaptureCore, which any user may use, and only in the user's login
(GUI) session. The helper does one PTP transaction per frame (the frame format is in ``ptp_helper.swift``);
``HelperWrap`` has ``camshell.PtpLink``'s ``request``, so ``camlink.PtpTransport`` works over it with the same op
check and the same shell allow-list.

``open_mtp`` connects to the per-user launch agent's socket (``SOCKET``) when the agent runs, so a command started
from ssh or another program still reaches the camera; otherwise it starts the helper itself, which works from a
Terminal of the login session. ``agent_install`` compiles the helper with swiftc (the Xcode command line tools) to
``HELPER`` and loads the agent with launchctl, in the user's
own folders: no admin rights. The owner runs it from
a Terminal of the login session: after a reinstall from ssh the agent saw no camera (2026-12-12, cause not known).

Camera-tested 2026-12-11 (the MTP probe of the USB live view experiment): in MTP mode the camera answers 0x9484 peek
through ImageCaptureCore, though GetDeviceInfo does not list it, at 28.6 MB/s.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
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
#: The camera's settings that a webcam session changed, while it runs (``cammovie.MovieRecorder.journal``).
JOURNAL = HOME / "camera-restore.json"
#: The compiled helper: one fixed name, so the permission macOS attaches to it holds across sessions.
HELPER = HOME / "ptp_helper"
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
        head = self.reader.read(4)
        if len(head) != 4:
            raise UnavailableError(
                "the MTP helper stopped: is the camera still connected?"
            )
        length = struct.unpack("<I", head)[0]
        if not 4 <= length <= FRAME_MAX:
            raise UnavailableError(f"the MTP helper sent a frame of {length} bytes")
        body = self.reader.read(length)
        code, count = struct.unpack_from("<HH", body)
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


def helper_binary(rebuild: bool = False) -> Path:
    """The helper, at the one fixed path ``HELPER``: macOS keeps the user's permission for the camera on that file,
    so it is replaced only by ``agent_install`` (``rebuild``), and made here only when it is missing. It is a copy
    of ``SHIPPED`` when the release carries one that macOS starts, else swiftc builds it.

    Raises:
        StartError: when there is no helper macOS starts and swiftc is missing or fails.
    """
    if HELPER.exists() and not rebuild:
        return HELPER
    HOME.mkdir(parents=True, exist_ok=True)
    built = HELPER.with_name(HELPER.name + ".new")
    if SHIPPED.is_file() and not blocked(SHIPPED):
        shutil.copyfile(SHIPPED, built)
        built.chmod(0o755)
    else:
        _compile(built)
    built.replace(HELPER)
    HELPER.with_name("ptp_helper.sha256").write_text(
        hashlib.sha256(SOURCE.read_bytes()).hexdigest() + "\n", encoding="utf-8"
    )
    return HELPER


def blocked(path: Path) -> bool:
    """Return True if Gatekeeper refuses to start ``path``: it came from the internet (it has the quarantine
    attribute, which a copy keeps: macOS 15.7, 2026-12-12) and is not signed with a Developer ID and notarized.
    """
    try:
        quarantined = subprocess.run(
            ["xattr", "-p", "com.apple.quarantine", str(path)], capture_output=True
        )
        if quarantined.returncode:
            return False
        assessed = subprocess.run(
            ["spctl", "--assess", "--type", "execute", str(path)], capture_output=True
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
    listing = subprocess.run(
        ["ioreg", "-p", "IOUSB", "-l", "-w0"], capture_output=True, text=True
    ).stdout
    return (
        '"USB Product Name" = "E-PM2"' in listing
        and f'"idProduct" = {product}' in listing
    )


def open_mtp(allow: camshell.AllowList, sock: Path = SOCKET) -> PtpTransport:
    """Open the camera over MTP: through the launch agent's socket when it answers, else a helper of this process.

    An agent that finds no camera while macOS lists the E-PM2 has stopped seeing cameras (camera run A1,
    2026-12-13: after a stop and start it saw none until it was killed): it is restarted once, with a line on
    stderr, and the camera is opened again.

    Raises:
        StartError: not macOS, no helper, no camera in MTP mode, or no session.
    """
    try:
        return _plain(lambda: _open_mtp(allow, sock))
    except StartError as error:
        if not (str(error).startswith(NO_CAMERA) and sock.exists() and camera_on_usb()):
            raise
    print(
        "camera agent: it sees no camera while macOS lists the E-PM2; restarting it",
        file=sys.stderr,
        flush=True,
    )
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


def _open_mtp(allow: camshell.AllowList, sock: Path) -> PtpTransport:
    """``open_mtp`` without the agent's restart.

    Raises:
        StartError: as ``open_mtp``.
    """
    if sys.platform != "darwin":
        raise StartError(
            "the MTP link runs on macOS (ImageCaptureCore); on this computer choose Storage on the camera's USB "
            "screen"
        )
    link = None
    if sock.exists():
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            client.connect(str(sock))
            link = client
        except OSError:
            client.close()
    if link is not None:
        reader, writer = link.makefile("rb"), link.makefile("wb")

        def close() -> None:
            """End the session: the agent sends CloseSession when the client leaves."""
            for part in (writer, reader):
                with contextlib.suppress(OSError):
                    part.close()
            link.close()

    else:
        proc = subprocess.Popen(
            [str(helper_binary()), "stdio"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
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


def agent_install() -> list[str]:
    """Put the helper in place (``helper_binary``) and load the launch agent in the user's login session; return
    what was done.

    Raises:
        StartError: not macOS, no helper macOS starts and no swiftc, or launchctl refused.
    """
    if sys.platform != "darwin":
        raise StartError("the camera agent is for macOS")
    domain = f"gui/{os.getuid()}"
    unload(domain)
    binary = helper_binary(rebuild=True)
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
    made = (
        "copied the shipped helper to"
        if SHIPPED.is_file() and not blocked(SHIPPED)
        else "built"
    )
    return [f"{made} {binary}", f"wrote {PLIST}", f"loaded {LABEL} in {domain}"]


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
