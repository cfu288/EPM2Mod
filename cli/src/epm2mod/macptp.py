"""The camera over USB mode MTP on macOS, with no root: ImageCaptureCore through the helper ``ptp_helper.swift``.

macOS gives the camera's MTP interface to ImageCaptureCore, which any user may use, and only in the user's login
(GUI) session. The helper does one PTP transaction per frame (the frame format is in ``ptp_helper.swift``);
``HelperWrap`` has ``camshell.Wrap.request``'s shape, so ``camlink.LiveSession``, ``camshell.Session`` and
``camlink.PtpTransport`` work over it unchanged, with the same checks and the same shell allow-list.

``open_mtp`` connects to the per-user launch agent's socket (``SOCKET``) when the agent runs, so a command started
from ssh or another program still reaches the camera; otherwise it starts the helper itself, which works from a
Terminal of the login session. ``agent_install`` compiles the helper with swiftc (the Xcode command line tools) to
``HELPER`` and loads the agent with launchctl, in the user's own folders: no admin rights. The owner runs it from
a Terminal of the login session: after a reinstall from ssh the agent saw no camera (2026-12-12, cause not known).

Camera-tested 2026-12-11 (the MTP probe of the USB live view experiment): in MTP mode the camera answers 0x9484 peek
through ImageCaptureCore, though GetDeviceInfo does not list it, at 28.6 MB/s.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import socket
import struct
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import IO, Any

from . import camshell
from .camlink import LiveSession, PtpTransport, StartError
from .errors import UnavailableError

#: The launch agent's label, and where the helper, its socket and the agent's log live (the user's own folders).
LABEL = "org.epm2mod.ptp-agent"
HOME = Path.home() / "Library" / "Application Support" / "EPM2Mod"
SOCKET = HOME / "ptp-agent.sock"
#: The compiled helper: one fixed name, so the permission macOS attaches to it holds across sessions.
HELPER = HOME / "ptp_helper"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
#: The helper's source, next to this module.
SOURCE = Path(__file__).with_name("ptp_helper.swift")
#: With the environment variable EPM2MOD_PTP_DEBUG set, each transaction is logged on stderr: op, parameters, the
#: bytes sent, the answer code, its parameter count and the bytes received.
DEBUG = bool(os.environ.get("EPM2MOD_PTP_DEBUG"))
#: The shell's operations, and why they fail over MTP (camera 2026-12-12: an empty response through ImageCaptureCore).
SHELL_OPS = (camshell.SHELL, camshell.READBACK)
SHELL_OVER_MTP = (
    "the camera's shell (0x902B, 0x902A) does not answer over USB mode MTP: the firmware hands these operations to "
    "its factory responder only when they come through the Storage wrapper, so the build needs a change first"
)
#: The longest answer a frame may carry (peek's 2 MiB and its header).
FRAME_MAX = 0x210000


class HelperWrap:
    """PTP transactions in frames over a pipe to the helper (or the agent's socket), as ``camshell.Wrap`` makes them."""

    def __init__(self, reader: IO[bytes], writer: IO[bytes]) -> None:
        """Use the helper's output ``reader`` and input ``writer``."""
        self.reader, self.writer = reader, writer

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


def helper_binary(rebuild: bool = False) -> Path:
    """The compiled helper, at the one fixed path ``HELPER``: macOS keeps the user's permission for the camera on
    that file, so it is replaced only by ``agent_install`` (``rebuild``), and built here only when it is missing.

    Raises:
        StartError: when swiftc is missing or fails.
    """
    if HELPER.exists() and not rebuild:
        return HELPER
    HOME.mkdir(parents=True, exist_ok=True)
    built = HELPER.with_name(HELPER.name + ".new")
    try:
        answer = subprocess.run(
            ["swiftc", "-O", str(SOURCE), "-o", str(built)],
            capture_output=True,
            text=True,
            timeout=600,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise StartError(
            f"the MTP helper needs swiftc ({error}): run 'xcode-select --install' once, then run again"
        ) from None
    if answer.returncode:
        raise StartError(
            f"swiftc could not build the MTP helper: {answer.stderr.strip()[-500:]}"
        )
    built.replace(HELPER)
    HELPER.with_name("ptp_helper.sha256").write_text(
        hashlib.sha256(SOURCE.read_bytes()).hexdigest() + "\n", encoding="utf-8"
    )
    return HELPER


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
    return info


def open_mtp(allow: camshell.AllowList, sock: Path = SOCKET) -> PtpTransport:
    """Open the camera over MTP: through the launch agent's socket when it answers, else a helper of this process.

    Raises:
        StartError: not macOS, no helper, no camera in MTP mode, or no session.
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
        _hello(wrap)
    except BaseException:
        close()
        raise
    return PtpTransport(
        LiveSession(wrap), camshell.Session(wrap), camshell.Guard(allow), close
    )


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
    """Compile the helper and load the launch agent in the user's login session; return what was done.

    Raises:
        StartError: not macOS, no swiftc, or launchctl refused.
    """
    if sys.platform != "darwin":
        raise StartError("the camera agent is for macOS")
    binary = helper_binary(rebuild=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_text(
        PLIST_TEXT.format(
            label=LABEL, binary=binary, socket=SOCKET, log=HOME / "ptp-agent.log"
        ),
        encoding="utf-8",
    )
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", f"{domain}/{LABEL}"], capture_output=True)
    answer = subprocess.run(
        ["launchctl", "bootstrap", domain, str(PLIST)], capture_output=True, text=True
    )
    if answer.returncode:
        raise StartError(
            f"launchctl did not load the agent ({answer.stderr.strip()}): log in on the Mac's screen, then run "
            "again"
        )
    return [f"built {binary}", f"wrote {PLIST}", f"loaded {LABEL} in {domain}"]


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
