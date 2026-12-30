"""``camrecipes.usb_switch``, ``camshell.BulkWrap`` and ``epm2mod camera usb-switch`` against the made-up camera."""

from __future__ import annotations

import contextlib
import io
import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakecam import ALLOW, FakeCamera  # noqa: E402

from epm2mod import camconnect, camlink, camrecipes, camshell, cli  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]


def context(camera: FakeCamera, mode: str) -> tuple[camrecipes.Cam, list[str], list[float]]:
    """A recipe context on a link in ``mode``, its said lines and a made-up clock that each wait moves."""
    camera.usb = mode
    camera.settings.setdefault(82, [4, 4] if mode == "mtp" else [0, 0])
    camera.flash.setdefault(82, camera.settings[82][0])
    now, said = [0.0], []

    def wait(seconds: float) -> None:
        now[0] += seconds

    link = camera.open(mode)
    return camrecipes.Cam(link, say=said.append, wait=wait, clock=lambda: now[0]), said, now


def shell_lines(link: object) -> list[str]:
    """The shell lines a fake link was sent."""
    return [str(entry[1]) for entry in getattr(link, "log") if entry[0] == "shell"]


class Restart(unittest.TestCase):
    """``restart_camera``: save, restart and open again in the same USB mode, with no setting written."""

    def test_mtp_restart(self) -> None:
        camera = FakeCamera()
        cam, said, _ = context(camera, "mtp")
        old = cam.link
        new = camrecipes.restart_camera(cam, "mtp", camera.open)
        self.assertEqual(camera.usb, "mtp")
        self.assertEqual([line for line in shell_lines(old) if not line.startswith("sdk")][-2:], ["prm psave 8", "file reboot"])
        self.assertFalse(any("Set_Camera" in line for line in shell_lines(old)))
        self.assertIsNotNone(new)
        self.assertTrue(any(line.startswith("restart: back as mtp") for line in said))


class Switch(unittest.TestCase):
    """The switch writes, saves, restarts and reads back, in that order, and stops with a clear error."""

    def test_storage_to_mtp(self) -> None:
        camera = FakeCamera()
        cam, said, _ = context(camera, "storage")
        old = cam.link
        new = camrecipes.usb_switch(cam, "storage", "mtp", camera.open)
        self.assertEqual(camera.usb, "mtp")
        self.assertEqual(
            shell_lines(old),
            [
                "app Set_CameraUserInfo 82 4",
                "app Set_CameraInfo 82 4",
                "app Get_CameraUserInfo 82",
                "app Get_CameraInfo 82",
                "prm psave 8",
                "file reboot",
            ],
        )
        assert new is not None
        self.assertEqual(getattr(new, "log")[0], ("live", camlink.OPEN_ONLY))
        self.assertEqual(shell_lines(new), ["app Get_CameraUserInfo 82"])
        self.assertTrue(getattr(old, "closed"))
        self.assertEqual(said[-1], "usb-switch: USB Mode reads 4 on the new connection")
        self.assertIn("usb-switch: restarting", said)

    def test_mtp_to_storage_and_back(self) -> None:
        camera = FakeCamera()
        camera.settings[82] = [4, 4]
        camera.flash[82] = 4
        cam, _, _ = context(camera, "mtp")
        new = camrecipes.usb_switch(cam, "mtp", "storage", camera.open)
        assert new is not None
        self.assertEqual((camera.usb, camera.flash[82]), ("storage", 0))
        back = camrecipes.usb_switch(camrecipes.Cam(new, say=lambda _: None, wait=lambda _: None), "storage", "mtp", camera.open)
        self.assertIsNotNone(back)
        self.assertEqual(camera.usb, "mtp")

    def test_already_in_the_mode_sends_nothing(self) -> None:
        camera = FakeCamera()
        cam, _, _ = context(camera, "mtp")
        self.assertIs(camrecipes.usb_switch(cam, "mtp", "mtp", camera.open), cam.link)
        self.assertEqual(getattr(cam.link, "log"), [])

    def test_a_failed_save_does_not_restart(self) -> None:
        camera = FakeCamera()
        camera.psave_answer = "[prm]: status=0001"
        cam, _, _ = context(camera, "storage")
        with self.assertRaisesRegex(camrecipes.SwitchFailed, "prm psave 8 answered"):
            camrecipes.usb_switch(cam, "storage", "mtp", camera.open)
        self.assertNotIn("file reboot", shell_lines(cam.link))
        self.assertEqual(camera.usb, "storage")

    def test_no_restart(self) -> None:
        camera = FakeCamera()
        camera.restarts = False
        cam, _, _ = context(camera, "storage")
        with self.assertRaisesRegex(camrecipes.SwitchFailed, "did not restart"):
            camrecipes.usb_switch(cam, "storage", "mtp", camera.open)

    def test_no_return_within_the_wait(self) -> None:
        camera = FakeCamera()
        cam, _, now = context(camera, "storage")
        camera.down = 1000
        with self.assertRaisesRegex(camrecipes.SwitchFailed, "did not come back as mtp within 20 s"):
            camrecipes.usb_switch(cam, "storage", "mtp", camera.open)
        self.assertGreaterEqual(now[0], camrecipes.SWITCH_WAIT)
        self.assertLess(now[0], camrecipes.SWITCH_WAIT + 1)

    def test_a_lost_usb_mode_is_an_error(self) -> None:
        camera = FakeCamera()
        cam, _, _ = context(camera, "storage")
        real = camera.restart

        def restart_in_mtp_without_the_save() -> None:
            camera.flash[82] = 0  # the bank came back from before the write (camera run 1)
            real()
            camera.usb = "mtp"

        camera.restart = restart_in_mtp_without_the_save  # type: ignore[method-assign]
        with self.assertRaisesRegex(camrecipes.SwitchFailed, "USB Mode reads 0, not 4"):
            camrecipes.usb_switch(cam, "storage", "mtp", camera.open)

    def test_macos_storage_without_root_is_confirmed_by_the_product_id(self) -> None:
        camera = FakeCamera()
        cam, said, _ = context(camera, "mtp")

        def opener(mode: str) -> None:
            camera.open(mode)  # raises until the camera is back as Storage
            return None

        self.assertIsNone(camrecipes.usb_switch(cam, "mtp", "storage", opener))
        self.assertIn("USB Mode not read back", said[-1])

    def test_a_card_write_over_mtp_stops_before_anything_is_written(self) -> None:
        camera = FakeCamera(writing_reads=10**6)
        cam, _, _ = context(camera, "mtp")
        camera.shoot()
        with self.assertRaises(camrecipes.CardBusy):
            camrecipes.usb_switch(cam, "mtp", "storage", camera.open)
        self.assertEqual(shell_lines(cam.link), [])


class Endpoint:
    """A bulk endpoint pair half: OUT keeps what was written; IN gives the queued packets."""

    def __init__(self, packets: list[bytes] | None = None) -> None:
        """Queue ``packets`` for reads."""
        self.packets, self.written = list(packets or []), []

    def write(self, data: bytes) -> int:
        """Keep ``data``."""
        self.written.append(bytes(data))
        return len(data)

    def read(self, size: int, timeout: int = 0) -> bytes:
        """Give the next packet, at most ``size`` bytes of it."""
        packet = self.packets.pop(0)
        if len(packet) > size:
            self.packets.insert(0, packet[size:])
        return packet[:size]


class GatedWrap:
    """The camera's ADJ gate over MTP (gen/usb-tools/usb.s, adjgate): the shell's 0x902B and 0x902A pass only while
    live has opened our session (``live_on``); before that the line stalls the bulk endpoints, and every later request
    fails until a port reset (e2e run 2)."""

    def __init__(self) -> None:
        """A new connection: live_on clear."""
        self.live_on, self.halted, self.sent = False, False, []
        self.gui = 0x6005

    def request(self, code: int, params: list[int], send: bytes | None = None, receive: bool = False,
                limit: int = 0) -> tuple[int, list[int], bytes]:
        """Answer as the camera does."""
        self.sent.append((code, list(params)))
        if self.halted:
            raise UnavailableError("the USB transfer failed ([Errno 32] Pipe error)")
        if code == camlink.LIVE:
            self.live_on = params[0] != camlink.END_SESSION
            return camlink.OK, [], b""
        if code == camlink.PEEK:
            return camlink.OK, [], self.gui.to_bytes(2, "little")
        if code in (camshell.SHELL, camshell.READBACK) and not self.live_on:
            self.halted = True
            raise UnavailableError("the USB transfer failed ([Errno 32] Pipe error)")
        return camlink.OK, [0], b"value:4\0" if code == camshell.READBACK else b""


class OpenOrder(unittest.TestCase):
    """The first shell line of an MTP link comes after live has opened our session."""

    def test_an_mtp_link_opens_its_session_before_the_first_shell_line(self) -> None:
        wrap, closed = GatedWrap(), []
        link = camlink.PtpTransport(wrap, camshell.Guard(ALLOW, may_grab=True), lambda: closed.append(1))
        link.product = camshell.MTP_PID
        self.assertEqual(link.shell("app Get_CameraInfo 82"), "value:4")
        self.assertEqual(link.shell("app Get_CameraInfo 82"), "value:4")
        self.assertEqual(wrap.sent[0], (camlink.LIVE, [camlink.OPEN_ONLY]))
        self.assertEqual([c for c, _ in wrap.sent].count(camlink.LIVE), 1)
        link.close()  # on the USB screen it ends our session, so the next connection starts with live_on clear
        self.assertEqual([p for c, p in wrap.sent if c == camlink.LIVE][-1], [camlink.END_SESSION])
        self.assertEqual(closed, [1])

    def test_a_link_that_ends_in_live_view_brings_the_picture_back(self) -> None:
        """Live view is black after live 0x200, and live 3 brings it back (camera 2026-12-28): also when a session's
        own end sent the 0x200 before the link closes."""
        for ended in (False, True):
            wrap, closed = GatedWrap(), []
            link = camlink.PtpTransport(wrap, camshell.Guard(ALLOW, may_grab=True), lambda: closed.append(1))
            link.product, wrap.gui = camshell.MTP_PID, 0x5100
            link.live(1 | camlink.WRITES_OFF)
            if ended:
                link.live(camlink.END_SESSION)
            link.close()
            lives = [p[0] for c, p in wrap.sent if c == camlink.LIVE]
            self.assertEqual(lives, [0x101, camlink.END_SESSION, camlink.OPEN_ONLY])
            self.assertEqual(closed, [1])

    def test_a_shell_line_after_end_session_opens_the_session_again(self) -> None:
        wrap = GatedWrap()
        link = camlink.PtpTransport(wrap, camshell.Guard(ALLOW, may_grab=True), lambda: None)
        link.product = camshell.MTP_PID
        link.live(camlink.END_SESSION)  # as the e2e suite's close
        link.shell("app Get_CameraInfo 82")
        self.assertFalse(wrap.halted)

    def test_a_storage_link_sends_no_live(self) -> None:
        wrap = GatedWrap()
        wrap.live_on = True  # the Storage wrapper's queue passes the gate as it is
        link = camlink.PtpTransport(wrap, camshell.Guard(ALLOW, may_grab=False), lambda: None)
        link.product = camshell.PID
        link.shell("app Get_CameraInfo 82")
        self.assertNotIn(camlink.LIVE, [c for c, _ in wrap.sent])


class Bulk(unittest.TestCase):
    """PTP containers straight on the bulk endpoints."""

    def test_a_shell_line_and_its_read_back(self) -> None:
        text = b"value:4\0"
        data = struct.pack("<IHHI", 12 + len(text), 2, camshell.READBACK, 1) + text
        packets = [
            struct.pack("<IHHII", 16, 3, 0x2001, 0, 0),
            data[:10],
            data[10:],
            b"",  # a zero-length packet
            struct.pack("<IHHI", 12, 3, 0x2001, 1),
        ]
        out, inn = Endpoint(), Endpoint(packets)
        wrap = camshell.BulkWrap(out, inn)
        session = camshell.Session(wrap)
        self.assertEqual(session.run("app Get_CameraInfo 82"), "value:4")
        command, payload = out.written[0], out.written[1]
        self.assertEqual(struct.unpack_from("<IHHI", command), (20, 1, camshell.SHELL, 0))
        self.assertEqual(payload[12:], b"app Get_CameraInfo 82")
        self.assertEqual(wrap.tid, 2)

    def test_a_long_answer_starts_with_one_usb_request(self) -> None:
        """The first read of a list is one USB request, and the next one asks for the rest; a peek asks for its length."""
        text = bytes(range(256)) * 80  # 20,480 bytes
        whole = struct.pack("<IHHI", 12 + len(text), 2, 0x1007, 0) + text
        first, ok = camshell.ONE_REQUEST, struct.pack("<IHHI", 12, 3, 0x2001, 0)
        inn = mock.Mock()
        inn.read.side_effect = [whole[:first], whole[first:], ok]
        wrap = camshell.BulkWrap(Endpoint(), inn)
        self.assertEqual(wrap.request(0x1007, [1], receive=True, limit=1 << 20)[2], text)
        sizes = [call.args[0] for call in inn.read.call_args_list]
        self.assertEqual(sizes[:2], [first, len(whole) - first + 512])
        inn.read.reset_mock()
        inn.read.side_effect = [whole, ok]
        wrap = camshell.BulkWrap(Endpoint(), inn)
        wrap.request(camshell.PEEK, [0, len(text)], receive=True, limit=len(text))
        self.assertEqual(inn.read.call_args_list[0].args[0], len(text) + 512)

    def test_a_late_answer_is_read_again(self) -> None:
        """The camera's answer showed only at the next read (camera task 106)."""
        inn = mock.Mock()
        inn.read.side_effect = [TimeoutError(), struct.pack("<IHHI", 12, 3, 0x2001, 0)]
        self.assertEqual(camshell.BulkWrap(Endpoint(), inn).request(0x1008, [62]), (0x2001, [], b""))

    def test_the_answer_of_an_earlier_call_is_left_out(self) -> None:
        """A call that failed answers later: the next call takes only its own answer."""
        inn = mock.Mock()
        old = struct.pack("<IHHI", 14, 2, 0x1008, 0) + b"no", struct.pack("<IHHI", 12, 3, 0x2009, 0)
        own = struct.pack("<IHHI", 15, 2, 0x1008, 1) + b"yes", struct.pack("<IHHI", 12, 3, 0x2001, 1)
        inn.read.side_effect = [TimeoutError(), TimeoutError(), *old, *own]
        wrap = camshell.BulkWrap(Endpoint(), inn)
        with self.assertRaises(UnavailableError):
            wrap.request(0x1008, [62], receive=True)
        self.assertEqual(wrap.request(0x1008, [61], receive=True), (0x2001, [], b"yes"))

    def test_a_timeout_is_hung(self) -> None:
        inn = mock.Mock()
        inn.read.side_effect = TimeoutError()
        wrap = camshell.BulkWrap(Endpoint(), inn)
        with self.assertRaisesRegex(UnavailableError, "did not answer in time"):
            wrap.request(camshell.OPEN, [1])


class Events(unittest.TestCase):
    """``camshell.EventDrain`` reads the event endpoint while the link is open."""

    def test_the_drain_keeps_the_events_and_stops_at_close(self) -> None:
        added = struct.pack("<IHHII", 16, 4, 0x4002, 0xFFFFFFFF, 7)
        reads = iter([added, TimeoutError(), added])
        stopped = []

        def read(size: int, timeout: int) -> bytes:
            item = next(reads, None)
            if item is None:
                stopped.append(size)
                raise TimeoutError()
            if isinstance(item, Exception):
                raise item
            return item

        inn = mock.Mock()
        inn.read.side_effect = read
        drain = camshell.EventDrain(inn, wait_ms=5)
        for _ in range(400):
            if stopped:
                break
            drain.done.wait(0.005)
        wrap = camshell.BulkWrap(Endpoint(), Endpoint(), drain)
        self.assertEqual(camlink.parse_events(wrap.events()), [(0x4002, [7])] * 2)
        self.assertEqual(wrap.events(), b"")
        drain.close()
        self.assertFalse(drain.thread.is_alive())

    def test_a_link_without_a_drain_hears_nothing(self) -> None:
        self.assertEqual(camshell.BulkWrap(Endpoint(), Endpoint()).events(), b"")


class Command(unittest.TestCase):
    """``epm2mod camera usb-switch`` on the made-up camera."""

    def run_cli(self, camera: FakeCamera, *argv: str) -> tuple[int, str]:
        """Run the command with ``camlink`` opening the made-up camera."""
        out, err = io.StringIO(), io.StringIO()
        camera.settings.setdefault(82, [0, 0])
        camera.flash.setdefault(82, 0)

        def connect_any(_allow: object) -> tuple[str, object]:
            return camera.usb, camera.open(camera.usb)

        def products() -> list[int]:
            return {"mtp": [camshell.MTP_PID], "storage": [camshell.PID]}.get(camera.usb, [])

        with mock.patch.object(camlink, "connect_any", connect_any), mock.patch.object(
            camlink, "connect", lambda _allow, mode, restart=True: camera.open(mode)
        ), mock.patch.object(camconnect, "usb_products", products), mock.patch.object(
            camconnect, "USB_POLL", 0.0
        ), mock.patch.object(camrecipes, "SWITCH_POLL", 0.0), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = cli.main(["--project", str(ROOT), *argv])
        return status, out.getvalue() + err.getvalue()

    def test_switch_to_mtp(self) -> None:
        camera = FakeCamera()
        status, text = self.run_cli(camera, "camera", "usb-switch", "mtp")
        self.assertEqual(status, 0, text)
        self.assertIn("USB mode mtp: USB Mode reads 4", text)
        self.assertIn("usb-switch: back as mtp", text)
        self.assertEqual(camera.usb, "mtp")

    def test_macos_switches_to_storage_without_root(self) -> None:
        camera = FakeCamera()
        camera.usb, camera.settings[82], camera.flash[82] = "mtp", [4, 4], 4
        with mock.patch.object(sys, "platform", "darwin"), mock.patch("os.geteuid", lambda: 501, create=True), \
                mock.patch.object(camlink, "connect", lambda _allow, mode, restart=True: None if camera.usb == mode == "storage" else camera.open(mode)):
            status, text = self.run_cli(camera, "camera", "usb-switch", "storage")
        self.assertEqual(status, 0, text)
        self.assertEqual(camera.usb, "storage")

    def test_macos_storage_to_mtp_is_the_owners_plug_in(self) -> None:
        camera = FakeCamera()
        camera.usb, camera.settings[82], camera.flash[82] = "storage", [0, 0], 0
        waits = []

        def replug(want: str, timeout: float) -> str:  # the owner chooses MTP on the camera's USB screen
            waits.append(want)
            camera.settings[82], camera.usb = [4, 4], "mtp"
            return "mtp"

        with mock.patch.object(sys, "platform", "darwin"), mock.patch("os.geteuid", lambda: 501, create=True), \
                mock.patch.object(camconnect, "wait_usb", replug):
            status, text = self.run_cli(camera, "camera", "usb-switch", "mtp")
        self.assertEqual(status, 0, text)
        self.assertEqual(waits, ["mtp"])
        self.assertIn("choose MTP on its USB screen", text)
        self.assertIn("USB mode mtp: USB Mode reads 4", text)

    def test_a_failure_exits_6(self) -> None:
        camera = FakeCamera()
        camera.restarts = False
        status, text = self.run_cli(camera, "camera", "usb-switch", "mtp")
        self.assertEqual(status, 6, text)
        self.assertIn("did not restart", text)
        self.assertNotIn("Traceback", text)


class Connect(unittest.TestCase):
    """``camlink.connect`` picks the link the computer has for each class."""

    def test_macos_storage_without_root(self) -> None:
        from epm2mod import macptp

        with mock.patch.object(sys, "platform", "darwin"), mock.patch("os.geteuid", lambda: 501, create=True):
            with mock.patch.object(macptp, "camera_on_usb", return_value=True):
                self.assertIsNone(camlink.connect(ALLOW, "storage"))
            with mock.patch.object(macptp, "camera_on_usb", return_value=False):
                with self.assertRaises(UnavailableError):
                    camlink.connect(ALLOW, "storage")

    def test_connect_any_names_both_reasons(self) -> None:
        def fails(_allow: object, mode: str) -> None:
            raise UnavailableError(f"no {mode}")

        with mock.patch.object(camlink, "connect", fails):
            with self.assertRaisesRegex(UnavailableError, "storage: no storage | mtp: no mtp"):
                camlink.connect_any(ALLOW)


if __name__ == "__main__":
    unittest.main()
