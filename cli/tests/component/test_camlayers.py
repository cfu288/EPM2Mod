"""Tests of the camera layers 0 to 2 (camlink, macptp, camprim, camrecipes) against made-up cameras.

    uv run --directory cli pytest tests/component/test_camlayers.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakecam import FakeCamera  # noqa: E402
from support import ROOT  # noqa: E402

from epm2mod import camlink, camprim, camrecipes, camshell, macptp  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402

ALLOW = camshell.AllowList.load(json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8")))
FAKE = str(Path(__file__).parents[1] / "fake_ptp_helper.py")


def helper(*argv: str) -> tuple[camlink.PtpTransport, subprocess.Popen[bytes]]:
    """A transport over the stand-in helper process."""
    proc = subprocess.Popen(
        [sys.executable, FAKE, *argv], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    assert proc.stdin is not None and proc.stdout is not None
    stdin = proc.stdin

    def close() -> None:
        stdin.close()
        proc.wait(10)

    return macptp.over(proc.stdout, stdin, close, ALLOW), proc


class Sent:
    """A link that records each call and answers 0x2001 (every call reaches it: it checks nothing)."""

    def __init__(self) -> None:
        self.sent: list[object] = []
        self.guard = camshell.Guard(ALLOW)

    def peek(self, address: int, length: int) -> bytes:
        self.sent.append(("peek", address))
        return bytes(length)

    def live(self, parameter: int) -> int:
        self.sent.append(("live", parameter))
        return camlink.OK

    def shell(self, line: str) -> str:
        self.sent.append(("shell", line))
        return ""

    def read(self, code: int, params: object) -> tuple[int, bytes]:
        self.sent.append(("read", code))
        return camlink.OK, b""

    def events(self) -> bytes:
        return b""

    def close(self) -> None:
        pass


class AllowList(unittest.TestCase):
    """Layer 1 sends only what the allow-list allows (R13 of the tether design); layer 0 checks nothing."""

    def test_refusals_send_nothing(self) -> None:
        link = Sent()
        for call in [
            lambda: camprim.peek(link, 0x7E421020, 4),  # cached view
            lambda: camprim.peek(link, 0xA0000001, 4),  # odd
            lambda: camprim.peek(link, 0xA0000000, camlink.PEEK_MAX + 2),
            lambda: camprim.live(link, 7),
            lambda: camprim.shell(link, "pwr off"),  # the never-send list
            lambda: camprim.shell(link, "sdk api F07"),  # formats the card
        ]:
            with self.assertRaises(PermissionError):
                call()
        self.assertEqual(link.sent, [])

    def test_only_listed_ops(self) -> None:
        for code, params in [(0x100B, []), (0x100C, []), (0x1007, [1, 0])]:  # Delete without a handle, SendObjectInfo, short
            self.assertFalse(camprim.allowed_op(code, params))
        self.assertTrue(camprim.allowed_op(camlink.OBJSYNC, []))
        self.assertTrue(camprim.allowed_op(0x101B, [3, 0, camprim.CHUNK]))

    def test_allowed_calls_pass(self) -> None:
        link = Sent()
        camprim.objsync(link)
        camprim.ui_key(link, camprim.Key.SHUTTER_HALF, 0)
        self.assertEqual(link.sent, [("read", camlink.OBJSYNC), ("shell", "ui key skey 256 0")])

    def test_events_parse(self) -> None:
        raw = bytes.fromhex("1000000004000240ffffffff05000000") + b"\x01"  # one event (transaction id, handle 5), a stray byte
        self.assertEqual(camlink.parse_events(raw), [(0x4002, [5])])


class Helper(unittest.TestCase):
    """The macOS link's frames, over the stand-in helper."""

    def test_peek_live_shell_and_events(self) -> None:
        link, proc = helper()
        self.assertEqual(camprim.peek_u16(link, 0xBE421020), 0x5678)
        self.assertEqual(camprim.live(link, 1), camlink.OK)
        self.assertIn("Level : 00000064", camprim.shell(link, "pwr level"))
        camprim.ui_key(link, camprim.Key.SHUTTER_FULL, 1)  # the stand-in adds P3.JPG and an ObjectAdded
        self.assertEqual(camprim.added_handles(link), [5])
        self.assertEqual(camprim.object_info(link, 5), camprim.ObjectInfo("P3.JPG", 3000, False, 2))
        link.close()
        sent = proc.stderr.read().decode() if proc.stderr else ""
        self.assertNotIn("pwr off", sent)
        self.assertIn("9487 [512]", sent)  # close ended our session

    def test_product_and_one_session_end(self) -> None:
        link, proc = helper()
        self.assertEqual(link.product, 303)
        camprim.live(link, 1)
        camprim.live(link, camlink.END_SESSION)
        link.close()  # the session already ended: close sends no second end
        sent = proc.stderr.read().decode() if proc.stderr else ""
        self.assertEqual(sent.count("9487 [512]"), 1)

    def test_a_helper_without_events(self) -> None:
        link, _ = helper("old")
        self.assertEqual(link.events(), b"")
        link.close()

    def test_failure_sentence(self) -> None:
        with self.assertRaises(camlink.StartError) as caught:
            helper("fail", "no Olympus camera in USB mode MTP: connect it")
        self.assertIn("USB mode MTP", str(caught.exception))

    def test_a_helper_that_stops(self) -> None:
        link, proc = helper()
        proc.kill()
        proc.wait()
        with self.assertRaises(UnavailableError):
            camprim.gui_state(link)


class SmallReads(unittest.TestCase):
    def test_a_peek_asks_for_no_more_than_its_bytes(self) -> None:
        """A read of 2 MiB for 2 bytes takes 19 ms more on the Raspberry Pi (camera task 103)."""
        wrap = mock.Mock()
        wrap.request.return_value = (camlink.OK, [], b"\x01\x51")
        link = camlink.PtpTransport(wrap, mock.Mock(), lambda: None)
        self.assertEqual(link.peek(0xBE421020, 2), b"\x01\x51")
        self.assertEqual(wrap.request.call_args.kwargs["limit"], 2)


class NewSession(unittest.TestCase):
    def test_it_closes_then_opens_and_forgets_ours(self) -> None:
        wrap = mock.Mock()
        wrap.request.return_value = (camlink.OK, [], b"")
        link = camlink.PtpTransport(wrap, mock.Mock(), lambda: None)
        link.live(3)
        link.new_session()
        self.assertEqual([c.args for c in wrap.request.call_args_list[1:]], [(0x1003, []), (0x1002, [1])])
        self.assertFalse(link.lived or link.opened)

    def test_a_refused_session_is_an_error(self) -> None:
        wrap = mock.Mock()
        wrap.request.return_value = (0x2002, [], b"")
        with self.assertRaisesRegex(UnavailableError, "OpenSession answered 0x2002"):
            camlink.PtpTransport(wrap, mock.Mock(), lambda: None).new_session()


class ClosedLink(unittest.TestCase):
    def test_a_closed_link_sends_nothing(self) -> None:
        """pyusb claims the interface again for a call after the close, and the next link found it busy (camera task 104)."""
        wrap, closer = mock.Mock(), mock.Mock()
        wrap.request.return_value = (camlink.OK, [], b"\x01\x51")
        link = camlink.PtpTransport(wrap, mock.Mock(), closer)
        link.close()
        wrap.reset_mock()
        for call in (
            lambda: link.peek(0xBE421020, 2),
            lambda: link.live(1),
            lambda: link.shell("ver"),
            lambda: link.read(0x1007, []),
            link.events,
            lambda: link.firmup(camlink.FIRMUP_OPS[0], []),
        ):
            with self.assertRaisesRegex(UnavailableError, "closed"):
                call()
        link.close()
        self.assertEqual(wrap.mock_calls, [])
        closer.assert_called_once()


class ShippedHelper(unittest.TestCase):
    """Only the app writes its helper file: macOS ties the camera permission to that file's code (2026-12-17)."""

    def place(self, helper: bytes | None, shipped: bytes | None, signed: set[str], rebuild: bool = False) -> tuple[str, str, bytes | None]:
        """Run ``helper_binary`` on fake files; return the chosen file's name, the line, and ``HELPER``'s bytes after.
        ``signed``: the names ("helper", "shipped") that ``signed`` calls signed."""
        from unittest import mock

        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder) / "home"
            home.mkdir()
            names = {home / "ptp_helper": "helper", Path(folder) / "ptp_helper": "shipped"}
            if helper is not None:
                (home / "ptp_helper").write_bytes(helper)
            if shipped is not None:
                (Path(folder) / "ptp_helper").write_bytes(shipped)
            with mock.patch.multiple(macptp, HOME=home, HELPER=home / "ptp_helper",
                                     UNSIGNED=home / "ptp_helper-unsigned", SHIPPED=Path(folder) / "ptp_helper"), \
                    mock.patch.object(macptp, "blocked", return_value=False), \
                    mock.patch.object(macptp, "signed", side_effect=lambda path: names.get(path) in signed and path.exists()), \
                    mock.patch.object(macptp, "_compile", side_effect=lambda built: built.write_bytes(b"built")):
                path, line = macptp.helper_binary(rebuild=rebuild)
                after = (home / "ptp_helper").read_bytes() if (home / "ptp_helper").exists() else None
                return path.name, line, after

    def test_signed_reads_the_team(self) -> None:
        """codesign's lines for the app's helper and for swiftc's ad hoc build (macOS 15.7, 2026-12-17)."""
        from unittest import mock

        def signed(team: str) -> bool:
            answer = subprocess.CompletedProcess([], 0, "", f"Signature=x\nTeamIdentifier={team}\n")
            with mock.patch.object(macptp.subprocess, "run", return_value=answer):
                return macptp.signed(Path(__file__))

        self.assertTrue(signed("DRQ753V879"))
        self.assertFalse(signed("not set"))

    def test_a_notarized_helper_from_the_internet_is_not_blocked(self) -> None:
        """spctl's answers for a quarantined helper (macOS 15.7, 2027-01-01): as an app it rejects each program."""
        from unittest import mock

        def blocked(notarized: bool) -> bool:
            def run(command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
                refused = command[0] == "spctl" and not (notarized and "install" in command)
                return subprocess.CompletedProcess(command, 3 if refused else 0)

            with mock.patch.object(macptp.subprocess, "run", side_effect=run):
                return macptp.blocked(Path("ptp_helper"))

        self.assertFalse(blocked(notarized=True))
        self.assertTrue(blocked(notarized=False))

    def test_the_app_copies_its_signed_helper(self) -> None:
        name, line, after = self.place(None, b"app", {"shipped"})
        self.assertEqual((name, after), ("ptp_helper", b"app"))
        self.assertTrue(line.startswith("copied the shipped helper to "))

    def test_the_app_restores_its_helper_over_another_one(self) -> None:
        name, line, after = self.place(b"adhoc", b"app", {"shipped"})
        self.assertEqual((name, after), ("ptp_helper", b"app"))
        self.assertIn("restored the app's signed helper", line)

    def test_the_app_keeps_its_own_copy(self) -> None:
        self.assertEqual(self.place(b"app", b"app", {"shipped", "helper"}), ("ptp_helper", "", b"app"))

    def test_a_checkout_uses_the_installed_apps_helper(self) -> None:
        name, line, after = self.place(b"app", None, {"helper"}, rebuild=True)
        self.assertEqual((name, after), ("ptp_helper", b"app"))
        self.assertIn("never replaces it", line)

    def test_a_checkout_builds_its_own_file(self) -> None:
        name, line, after = self.place(b"adhoc", None, set(), rebuild=True)
        self.assertEqual((name, after), ("ptp_helper-unsigned", b"adhoc"))
        self.assertTrue(line.startswith("built "))

    def test_an_unsigned_shipped_helper_never_replaces_the_apps_file(self) -> None:
        name, _, after = self.place(None, b"zip", set())
        self.assertEqual((name, after), ("ptp_helper-unsigned", None))


def cam_for(camera: FakeCamera) -> tuple[camrecipes.Cam, list[float]]:
    """A recipe context with a made-up clock that each wait moves."""
    now = [0.0]

    def wait(s: float) -> None:
        now[0] += s

    return camrecipes.Cam(camera.link(), say=lambda _: None, wait=wait, clock=lambda: now[0]), now


class WedgedAgent(unittest.TestCase):
    """An agent that sees no camera while macOS lists the E-PM2 is restarted once (camera run A1, 2026-12-13)."""

    def run_open(self, on_usb: bool) -> tuple[list[object], object]:
        import tempfile
        from unittest import mock

        tries: list[object] = []
        good = object()

        def open_once(allow: object, sock: Path) -> object:
            tries.append(sock)
            if len(tries) == 1:
                raise camlink.StartError(macptp.NO_CAMERA + ": connect it, switch it on and choose MTP")
            return good

        with tempfile.TemporaryDirectory() as folder:
            sock = Path(folder) / "ptp-agent.sock"
            sock.touch()
            with mock.patch.object(macptp, "_open_mtp", open_once), mock.patch.object(
                macptp, "camera_on_usb", return_value=on_usb
            ), mock.patch.object(macptp.subprocess, "run") as run, mock.patch.object(macptp.time, "sleep"):
                try:
                    got: object = macptp.open_mtp(ALLOW, sock)
                except camlink.StartError as error:
                    got = error
        return [call.args[0] for call in run.call_args_list], got if len(tries) == 2 else (tries, got)

    def test_restarts_the_agent_once(self) -> None:
        commands, got = self.run_open(on_usb=True)
        self.assertEqual(commands[0][:3], ["launchctl", "kickstart", "-k"])
        self.assertTrue(commands[0][3].endswith("/" + macptp.LABEL))
        self.assertNotIsInstance(got, Exception)

    def test_no_camera_on_the_bus_is_no_camera(self) -> None:
        commands, (tries, got) = self.run_open(on_usb=False)  # type: ignore[misc]
        self.assertEqual(commands, [])
        self.assertIsInstance(got, camlink.StartError)


class LeftSocket(unittest.TestCase):
    """An unloaded agent's socket is no running agent (soak 045: the server's stop left it, and the next read said
    "restarting it", then "no Olympus camera in USB mode MTP" with the camera in MTP)."""

    def test_uninstall_removes_the_socket(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as folder:
            sock = Path(folder) / "ptp-agent.sock"
            sock.touch()
            with mock.patch.object(macptp, "SOCKET", sock), mock.patch.object(
                macptp, "PLIST", Path(folder) / "agent.plist"
            ), mock.patch.object(macptp.subprocess, "run"):
                done = macptp.agent_uninstall()
            self.assertFalse(sock.exists())
            self.assertIn(f"removed {sock}", done)

    def test_a_socket_with_no_listener_says_the_agent_is_not_running(self) -> None:
        """The socket goes, no restart is tried, and the error names the agent and how to start it."""
        import socket
        from unittest import mock

        with tempfile.TemporaryDirectory() as folder:
            sock = Path(folder) / "s"
            server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            server.bind(str(sock))
            server.close()  # the file stays, nothing listens

            def helper() -> tuple[Path, str]:
                raise camlink.StartError(macptp.NO_CAMERA + " (a helper outside the login session)")

            with mock.patch.object(macptp.sys, "platform", "darwin"), mock.patch.object(
                macptp, "agent_pid", return_value=None
            ), mock.patch.object(macptp, "helper_binary", helper), mock.patch.object(
                macptp, "camera_on_usb", return_value=True
            ), mock.patch.object(macptp.subprocess, "run") as run:
                with self.assertRaises(camlink.StartError) as caught:
                    macptp.open_mtp(ALLOW, sock)
            self.assertFalse(sock.exists())
            self.assertEqual(run.call_args_list, [])
            self.assertIn("the camera agent is not running", str(caught.exception))
            self.assertIn("epm2mod camera agent install", str(caught.exception))


class StaleHelpers(unittest.TestCase):
    """What an earlier start left holding the camera ends before this start opens it (owner's Mac, 2026-12-16)."""

    #: A Mac after a force-quit: the old server and its helper, an orphaned helper, a second ``ptp_helper serve``,
    #: the agent (pid 200), this server (301 under 300), and a Terminal command with its own helper.
    ROWS = [
        (1, 0, "/sbin/launchd"),
        (100, 1, "/x/EPM2Mod/.uv/bin/uv run --no-project python -m epm2mod serve"),
        (101, 100, "/x/EPM2Mod/.uv/python/bin/python3.12 -m epm2mod serve"),
        (102, 101, "/x/EPM2Mod/ptp_helper stdio"),
        (103, 1, "/x/EPM2Mod/ptp_helper stdio"),
        (200, 1, "/x/EPM2Mod/ptp_helper serve /x/EPM2Mod/ptp-agent.sock"),
        (201, 1, "/old/EPM2Mod/ptp_helper serve /old/ptp-agent.sock"),
        (300, 1, "/y/EPM2Mod/.uv/bin/uv run --no-project python -m epm2mod serve"),
        (301, 300, "/y/EPM2Mod/.uv/python/bin/python3.12 -m epm2mod serve"),
        (399, 1, "/usr/bin/python3 -m epm2mod camera live"),
        (400, 399, "/x/EPM2Mod/ptp_helper stdio"),
    ]

    def test_two_helpers_and_an_old_server(self) -> None:
        """The old server, the orphan and the second serve helper end; the agent, this server and a command stay."""
        self.assertEqual(
            [pid for pid, _ in macptp.stale(self.ROWS, 301, 200)], [100, 101, 103, 201]
        )

    def test_a_checkouts_helper_counts(self) -> None:
        """A checkout's own helper file (``UNSIGNED``) left running is found as the app's is."""
        rows = [(500, 1, "/x/EPM2Mod/ptp_helper-unsigned serve /x/EPM2Mod/ptp-agent.sock")]
        self.assertEqual([pid for pid, _ in macptp.stale(rows, 301, 200)], [500])

    def test_term_first_then_kill(self) -> None:
        """Each gets SIGTERM; the one that does not end in time gets SIGKILL."""
        import signal
        from unittest import mock

        alive = {100, 101, 103, 201}
        sent: list[tuple[int, int]] = []

        def kill(pid: int, sig: int) -> None:
            if pid not in alive:
                raise ProcessLookupError
            if sig:
                sent.append((pid, sig))
            if sig == signal.SIGKILL or (sig == signal.SIGTERM and pid != 101):
                alive.discard(pid)  # 101 ignores SIGTERM: it is stuck

        with mock.patch.object(macptp.os, "getpid", return_value=301):
            done = macptp.end_stale(
                Path("/nonexistent"), lambda: self.ROWS, lambda: 200, kill, lambda _: None, wait=1.0
            )
        self.assertEqual(
            sent,
            [(100, signal.SIGTERM), (101, signal.SIGTERM), (103, signal.SIGTERM), (201, signal.SIGTERM),
             (101, signal.SIGKILL)],
        )
        self.assertEqual(alive, set())
        self.assertIn("killed pid 101, which did not end in 1 s", done)

    def test_a_stale_socket(self) -> None:
        """A socket with no agent behind it is removed; the agent's own socket stays."""
        with tempfile.TemporaryDirectory() as folder:
            sock = Path(folder) / "ptp-agent.sock"
            sock.touch()
            macptp.end_stale(sock, lambda: [], lambda: 200, lambda *_: None, lambda _: None)
            self.assertTrue(sock.exists())
            done = macptp.end_stale(sock, lambda: [], lambda: None, lambda *_: None, lambda _: None)
            self.assertFalse(sock.exists())
            self.assertEqual(done, [f"removed {sock}: no agent answers on it"])

    def test_a_killed_app_closes_the_session(self) -> None:
        """When the app is killed (no handler runs), its helper's input ends and the helper closes the session."""
        import os
        import signal

        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "helper.log"
            app = subprocess.Popen(
                [sys.executable, "-c",
                 "import subprocess, sys, time\n"
                 f"h = subprocess.Popen([sys.executable, {FAKE!r}], stdin=subprocess.PIPE, stdout=subprocess.PIPE, "
                 f"stderr=open({str(log)!r}, 'w'))\n"
                 "h.stdout.read(4)\n"
                 "print(h.pid, flush=True)\n"
                 "time.sleep(60)\n"],
                stdout=subprocess.PIPE, text=True,
            )
            assert app.stdout is not None
            helper_pid = int(app.stdout.readline())
            app.send_signal(signal.SIGKILL)
            app.wait()
            for _ in range(100):
                try:
                    os.kill(helper_pid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.1)
            else:
                self.fail("the helper still runs after its app was killed")
            self.assertIn("CloseSession", log.read_text())

    def test_a_held_agent_is_restarted_instead_of_stalling(self) -> None:
        """An agent that sends no hello (an earlier client holds it) is busy, and open_mtp restarts it once."""
        import socket
        import threading
        from unittest import mock

        with tempfile.TemporaryDirectory() as folder:
            sock = Path(folder) / "a.sock"
            server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            server.bind(str(sock))
            server.listen(1)
            held: list[socket.socket] = []
            threading.Thread(target=lambda: held.append(server.accept()[0]), daemon=True).start()
            with mock.patch.object(macptp.sys, "platform", "darwin"), mock.patch.object(macptp, "HELLO_WAIT", 0.3):
                with self.assertRaises(camlink.StartError) as raised:
                    macptp._open_mtp(ALLOW, sock)
            server.close()
        self.assertTrue(str(raised.exception).startswith(macptp.AGENT_BUSY))

        # the agent runs but its socket does not answer: no helper of this process is started beside it
        with mock.patch.object(macptp.sys, "platform", "darwin"), mock.patch.object(
            macptp, "agent_pid", return_value=200
        ), mock.patch.object(macptp.subprocess, "Popen") as popen:
            with self.assertRaises(camlink.StartError) as raised:
                macptp._open_mtp(ALLOW, Path("/nonexistent"))
        popen.assert_not_called()
        self.assertTrue(str(raised.exception).startswith(macptp.AGENT_BUSY))

        tries: list[int] = []

        def open_once(allow: object, path: Path) -> object:
            tries.append(1)
            if len(tries) == 1:
                raise camlink.StartError(f"{macptp.AGENT_BUSY}: {camlink.REPLUG}")
            return "link"

        with mock.patch.object(macptp, "_open_mtp", open_once), mock.patch.object(
            macptp.subprocess, "run"
        ) as run, mock.patch.object(macptp.time, "sleep"):
            self.assertEqual(macptp.open_mtp(ALLOW, Path("/nonexistent")), "link")
        self.assertEqual(run.call_args_list[0].args[0][:3], ["launchctl", "kickstart", "-k"])

    def test_a_read_only_open_leaves_a_held_agent_alone(self) -> None:
        """Camera run 054: a Debug Log read during a webcam session restarted the agent and broke the stream. With
        restart off the open fails and names the other session; nothing is restarted."""
        from unittest import mock

        def busy(allow: object, path: Path) -> object:
            raise camlink.StartError(f"{macptp.AGENT_BUSY}: {camlink.REPLUG}")

        with mock.patch.object(macptp, "_open_mtp", busy), mock.patch.object(macptp.subprocess, "run") as run:
            with self.assertRaises(camlink.StartError) as raised:
                macptp.open_mtp(ALLOW, Path("/nonexistent"), restart=False)
        run.assert_not_called()
        self.assertIn("another client's session holds it", str(raised.exception))


class Sentences(unittest.TestCase):
    """The user's sentences of the camera link (the end-to-end criteria, DESIGN.md section 13)."""

    def opened(self, helper_says: str) -> str:
        from unittest import mock

        def fails(allow: object, sock: Path) -> object:
            raise camlink.StartError(helper_says)

        with mock.patch.object(macptp, "_open_mtp", fails), mock.patch.object(macptp, "camera_on_usb", return_value=False):
            with self.assertRaises(camlink.StartError) as raised:
                macptp.open_mtp(ALLOW, Path("/nonexistent"))
        return str(raised.exception)

    def test_x6_x17_x18_no_camera_names_the_plug_in_order(self) -> None:
        text = self.opened(macptp.NO_CAMERA + ": connect it (ImageCaptureCore sees cameras only in the user's login session)")
        order = ["unplug the cable", "switch the camera off", "plug the cable back in",
                 "switch the camera on", "USB screen press up or down to MTP", "press OK"]
        self.assertEqual([w for w in order if w in text], order)
        self.assertLess(text.index("unplug"), text.index("switch the camera on"))
        self.assertNotIn("ImageCaptureCore", text)

    def test_x19_a_failed_session_names_the_apps_to_quit(self) -> None:
        text = self.opened("the camera's session: The operation couldn't be completed.")
        self.assertIn("quit Photos and Image Capture", text)
        self.assertNotIn("couldn't be completed", text)


class TemperatureReading(unittest.TestCase):
    """``camrecipes.read_temperature`` parses the three answers as the lab and the camera print them."""

    def test_parse(self) -> None:
        from unittest import mock

        answers = {
            "per ccdtemp get-prm": "state   : 00000000\ntemp    : 00000200\nth lock : 000000B0\nth warn : 000000C5\nth attn1: 000000DE",
            "per ccdtemp all-st": "state     : 00000002\ntemp      : 000000C0\nexec_flag : 00000000\nnow_event : 00000001",
            "sdk api A27": "CameraCommon::getTemperatureState, 1\nCAMERA_TEMP_WARNING",
        }
        # the body comes from the battery task's channel-13 word (0x78 x 4), not from the shell's pwr tmp
        words = bytes(12) + bytes([0x78, 0]) + bytes(2)
        with mock.patch.object(camprim, "shell", lambda link, line: answers[line]), mock.patch.object(
            camprim, "peek", lambda link, address, length: words
        ):
            got = camrecipes.read_temperature(camrecipes.Cam(object()))  # type: ignore[arg-type]
        self.assertEqual((got.body, got.sensor, got.level, got.state), (0x1E0, 0xC0, 2, "WARNING"))
        self.assertEqual((got.lock, got.warn, got.attention), (0xB0, 0xC5, 0xDE))
        self.assertAlmostEqual(camrecipes.Temperature(0x200, 0, 0, "SAFE", 0, 0, 0).body_celsius, 25.0, delta=0.1)


class HeapReading(unittest.TestCase):
    def test_counts(self) -> None:
        text = "sc heapshow\nsmall_bm[00]  : 0xffffffc6 0x00000000\nlarge_bm[00]  : 0x0000000f\nmiddle_bm[00] : 0x00000001 0x80000000\nUSR> "
        got = camrecipes.heap_counts(text)
        self.assertEqual((got["small_bits"], got["small_set"], got["small_longest_clear"]), (64, 28, 32))
        self.assertEqual((got["large_set"], got["large_longest_clear"]), (4, 28))
        self.assertEqual((got["middle_set"], got["middle_longest_clear"]), (2, 62))

    def test_an_answer_mixed_with_console_output_is_refused(self) -> None:
        """e2e run 2: the accelerometer's check printed "ACC:I2C" into a bitmap line; that answer is refused."""
        mixed = "small_bm[00]  : 0x00000000ACC:I2C NG? LIFE:\n 0x00000000\nUSR> "
        with self.assertRaises(camprim.ReplyError):
            camrecipes.heap_counts(mixed)


class Recipes(unittest.TestCase):
    """The layer 2 rules."""

    def test_idle_needs_two_zero_reads(self) -> None:
        camera = FakeCamera(writing_reads=3)
        cam, _ = cam_for(camera)
        camera.shoot()
        self.assertTrue(camrecipes.wait_card_idle(cam))
        flags = [e[1] for e in cam.link.log if e[0] == "flag"]  # type: ignore[attr-defined]
        self.assertEqual(flags, [1, 1, 0, 0])

    def test_idle_times_out(self) -> None:
        camera = FakeCamera(writing_reads=10_000)
        cam, now = cam_for(camera)
        camera.shoot()
        self.assertFalse(camrecipes.wait_card_idle(cam, timeout=1.0))
        self.assertGreaterEqual(now[0], 1.0)

    def test_photo_needs_live_view(self) -> None:
        camera = FakeCamera()
        camera.gui = 0x6003  # the USB screen
        cam, _ = cam_for(camera)
        with self.assertRaises(camrecipes.NotInLiveView):
            camrecipes.take_photo(cam)
        self.assertFalse([e for e in cam.link.log if e[0] == "shell"])  # type: ignore[attr-defined]

    def test_photo_sends_the_four_levels(self) -> None:
        camera = FakeCamera()
        cam, _ = cam_for(camera)
        camrecipes.take_photo(cam)
        lines = [e[1] for e in cam.link.log if e[0] == "shell"]  # type: ignore[attr-defined]
        self.assertEqual(lines, ["ui key skey 256 0", "ui key skey 257 0", "ui key skey 257 1", "ui key skey 256 1"])
        self.assertEqual(len(camera.pending), 2)


class Settings(unittest.TestCase):
    """The settings recipe: set for a block, read back, write the old values back."""

    def test_set_and_restore(self) -> None:
        camera = FakeCamera()
        cam, _ = cam_for(camera)
        with camrecipes.settings_for(cam, {**camrecipes.RAW_AND_JPEG, camrecipes.DEBUG_LOG: 1}) as restored:
            self.assertEqual(camera.settings, {10: [1, 1], 22: [1, 1], 447: [1, 1]})
        self.assertEqual(camera.settings, {10: [4, 4], 22: [0, 0], 447: [0, 0]})
        self.assertEqual([(r.info, r.saved, r.ok) for r in restored], [(447, (0, 0), True), (22, (0, 0), True), (10, (4, 4), True)])

    def test_a_restore_after_a_reconnect_writes_a_value_the_lab_never_saw(self) -> None:
        camera = FakeCamera()
        camera.settings[10] = [3, 3]  # 3 is not in the allow-list's values for 10 (the lab's picker never wrote it)
        cam, _ = cam_for(camera)
        with camrecipes.settings_for(cam, {camrecipes.QUALITY: 1}) as restored:
            cam.link = camera.link()  # the cable came out and back: a new link with a new guard
        self.assertEqual([(r.info, r.ok, r.error) for r in restored], [(10, True, None)])
        self.assertEqual(camera.settings[10], [3, 3])

    def test_image_quality_mn_and_lf_are_written_on_a_link_that_never_read_them(self) -> None:
        # 5 (MN) is the owner's value that run 9 failed to write back; 2 (LF) is the LUT check's develop (lab picker)
        for value in (5, 2):
            camera = FakeCamera()
            cam, _ = cam_for(camera)
            camrecipes.write_setting(cam, camrecipes.QUALITY, value)
            self.assertEqual(camera.settings[10], [value, value])

    def test_a_restore_that_does_not_stay_is_recorded(self) -> None:
        camera = FakeCamera()
        cam, _ = cam_for(camera)
        with camrecipes.settings_for(cam, {camrecipes.DEBUG_LOG: 1}) as restored:
            camera.stuck.add(447)  # the camera keeps 1
        self.assertEqual((restored[0].read_back, restored[0].ok), ((1, 1), False))

    def test_restore_after_a_failure(self) -> None:
        camera = FakeCamera()
        cam, _ = cam_for(camera)
        with self.assertRaises(RuntimeError), camrecipes.settings_for(cam, {camrecipes.DEBUG_LOG: 1}):
            raise RuntimeError("the block failed")
        self.assertEqual(camera.settings[447], [0, 0])

    def test_a_value_that_does_not_stay(self) -> None:
        camera = FakeCamera()
        camera.stuck.add(447)
        cam, _ = cam_for(camera)
        with self.assertRaises(camrecipes.SettingNotSet), camrecipes.settings_for(cam, {camrecipes.DEBUG_LOG: 1}):
            pass

    def test_an_unlisted_value_sends_nothing(self) -> None:
        camera = FakeCamera()
        cam, _ = cam_for(camera)
        with self.assertRaises(PermissionError):
            camrecipes.write_setting(cam, camrecipes.DEBUG_LOG, 7)
        self.assertFalse([e for e in cam.link.log if e[0] == "shell" and "Set" in str(e[1])])  # type: ignore[attr-defined]


if __name__ == "__main__":
    unittest.main()
