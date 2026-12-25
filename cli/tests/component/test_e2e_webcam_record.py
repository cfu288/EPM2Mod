"""The Mac webcam checks of the e2e suite (tests/e2e/test_webcam.py) on made-up session files: the PASS and FAIL
lines they give release record, and the sealed record they give release check, with W13 as an accepted known issue.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

import pytest

from conftest import write_record
from fake_encoder import Clock, FakeLink, FakeRam
from fakecam import FakeCamera
from e2e import test_webcam as T
from support import camera_check

from epm2mod import camempty, cammovie, camrecipes, camruns, camwebcam, macptp, testplan

SHA = "ab" * 32
#: The soak and tether ids of the release test plan for webcam-7-pin-hole-wb.
PLAN_IDS = ["W2", "W3", "W4", "W5", "W7", "W8", "W9", "W13", "W14", "RULE"]
PLAN = (
    "# Release test plan for b\n\nBuild: `b`.\nSince: `v1`.\n\n"
    + testplan.COLUMNS
    + f"| `usb-tools-12` | webcam | {' '.join(PLAN_IDS)} | x | yes | |\n"
    + "\n## Known issues\n\n| Criterion | Accepted | Measured |\n|---|---|---|\n"
    + "| W13 | owner, 2026-12-15 | 5.07-5.50 s |\n"
    + "\n## Invariance\n\n| Criterion | What | Success |\n|---|---|---|\n"
    + "".join(f"| {cid} | x | y |\n" for cid in testplan.INVARIANTS)
)
INVARIANT_LINES = "the run ended with status 0\n" + "".join(
    f"PASS      {cid}\n" for cid in testplan.INVARIANTS
)


def soak_report() -> dict[str, Any]:
    """A soak that passes: 1,100 s at 29.97 fps, then flat temperature samples over two table wraps."""
    rows, t, n = [], 0.0, 0
    while t < 1100:
        n += 1
        rows.append((n, t - 0.02, t))
        t += 1001 / 30000
    samples = [
        {"at": s, "body": 500.0, "video_samples": ((i % 20) + 1) * 50}
        for i, s in enumerate(range(0, 3600, 60))
    ]
    return {
        "product": 0x012F,
        "width": 1920,
        "height": 1080,
        "frames": rows,
        "missed": 0,
        "restarts": [],
        "skipped": 2000,
        "free_before": 5,
        "free_after": 5,
        "switch_after": 0,
        "clients": {"127.0.0.1 OBS": 30000},
        "lines": [(0.0, "start: x"), (1100.0, "end: y")],
        "ended": "stopped",
        "samples": samples,
    }


def test_the_empty_movie_check_sees_a_file_that_no_start_would_delete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The check of 2026-12-25 read the MTP list, which has no 0-byte file of this connection, and passed."""
    ram = FakeRam()
    link = FakeLink(ram, Clock(ram))
    monkeypatch.setattr(macptp, "JOURNAL", tmp_path / "camera-restore.json")
    link.live(1)
    before = T.empty_movies(link)
    assert [m[0] for m in before] == ["PC120001.MOV", "PC120003.MOV"]
    cam = camrecipes.Cam(link, say=lambda _: None, wait=link.clock.wait, clock=link.clock)
    session = cammovie.MovieRecorder(link, cam)
    session.journal = macptp.JOURNAL
    session.start()
    session.finish()
    assert T.stray_movies(link, before) == []
    (tmp_path / camempty.NOTES).unlink()  # as a session that does not note its file
    listed = [n for n, (_, size) in T._movies(link).items() if size == 0]
    assert listed == ["PC120001.MOV", "PC120003.MOV"]  # what the old check saw
    assert len(T.stray_movies(link, before)) == 1


class WebcamRecord(unittest.TestCase):
    """The soak and the tethered session give release record every plan id, and W13's FAIL refuses no release."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.reports = self.root / "reports"
        self.old, T.REPORTS = T.REPORTS, self.reports  # type: ignore[misc]
        self.addCleanup(setattr, T, "REPORTS", self.old)

    def photo_pause(self, pauses: list[float]) -> list[tuple[str, Any, Any]]:
        """Run test_photo_pause on a saved tethered session with these pauses; its measures."""
        session = dict(soak_report(), photos=[[10.0 * i, 10.0 * i + p, True] for i, p in enumerate(pauses)])
        self.reports.mkdir(parents=True, exist_ok=True)
        (self.reports / "tether.json").write_text(json.dumps({"report": session}))
        seen: list[tuple[str, Any, Any]] = []
        T.test_photo_pause(lambda f, m, e: seen.append((f, m, e)))
        return seen

    def test_the_soak_gives_each_of_its_plan_ids_a_pass(self) -> None:
        got = T.plan_lines("soak", T.soak_checks(soak_report()))
        self.assertEqual(sorted(got), sorted(c for c in PLAN_IDS if c != "W13"))
        self.assertTrue(all(got.values()), got)

    def test_rule_is_judged_on_the_samples_the_stop_read(self) -> None:
        """Mac run 024: the judge stopped on "pass"; the two end samples after the stop moved the slope over
        FLAT_SLOPE. RULE keeps the stop's verdict; without a saved decision every sample counts."""
        report = soak_report()
        stopped = len(report["samples"])
        verdict, why = camwebcam.stop_rule(report["samples"], 3600.0)
        self.assertEqual(verdict, "pass")
        last = report["samples"][-1]
        report["samples"] += [dict(last, at=last["at"] + 6, body=520.0, event=e) for e in ("midpoint", "end")]
        self.assertEqual(camwebcam.stop_rule(report["samples"], 3606.0)[0], "continue")
        stop = {"verdict": verdict, "why": why, "samples": stopped, "elapsed": 3600.0}
        rule = dict((cid, (ok, text)) for cid, ok, text in T.soak_checks(report, stop))["RULE"]
        self.assertEqual(rule, (True, why))
        self.assertFalse(dict((c, ok) for c, ok, _ in T.soak_checks(report))["RULE"])

    def test_a_slow_photo_pause_is_a_fail_line_that_the_known_issue_allows(self) -> None:
        T.plan_lines("soak", T.soak_checks(soak_report()))
        measures = self.photo_pause([5.13, 5.20])
        self.assertEqual(measures, [("W13", "2 photos, stream back after 5.13 s, 5.20 s", "PASS")])
        reads = [(self.reports / f"{n}.read").read_text() for n in ("soak", "tether")]
        self.assertIn("FAIL      W13", reads[1])
        text = testplan.with_result(PLAN, SHA, [INVARIANT_LINES, *reads])
        self.assertEqual(testplan.result_problems(text, {SHA}), [])
        without = testplan.with_result(PLAN.replace("| W13 | owner", "| W99 | owner"), SHA, [INVARIANT_LINES, *reads])
        self.assertIn("the criterion W13: FAIL", testplan.result_problems(without, {SHA}))

    def test_one_of_two_fast_photos_is_incomplete(self) -> None:
        self.assertEqual(self.photo_pause([4.1]), [("W13", "1 of 2 photos", "PASS")])

    def test_a_missing_check_cannot_pass(self) -> None:
        saved = {"stdout": "PASS      complete files\n", "status": 0, "report": {}}
        measure = mock.Mock()
        T._tether_checks(saved, measure)
        _, actual, expected = measure.call_args.args
        self.assertNotEqual(actual, expected)
        self.assertIn("all shots landed", expected)

    def test_a_quick_photo_pause_passes(self) -> None:
        self.assertEqual(self.photo_pause([4.1, 4.2])[0][1:], ("PASS", "PASS"))

    def test_the_sealed_record_passes_with_the_known_issue_as_an_expected_failure(self) -> None:
        (self.root / "data" / "builds").mkdir(parents=True)
        (self.root / "data" / "builds" / "b.json").write_text(json.dumps({"label": "2027.02.15"}))
        soak = dict(camera_check("SOAK", {"W3": True}, {"W3": True}), unit="soak")
        tether = dict(camera_check("TETHER", {"complete files": "PASS"}, {"complete files": "PASS"}), unit="tether")
        tether["side_effects"]["after"] = dict(tether["side_effects"]["after"], shutter=12)
        pause = dict(
            camera_check("PHOTO_PAUSE", "2 photos, stream back after 5.13 s, 5.20 s", "PASS"),
            unit="photo_pause",
            outcome="skipped",
            reason=f"xfail: {T.PAUSE_KNOWN}",
            side_effects=None,
        )
        path = write_record("webcam-pin", "b", SHA, [soak, tether, pause], self.root)
        doc = json.loads(path.read_text())
        self.assertEqual(camruns.problems(doc), [])
        self.assertEqual([c["verdict"] for c in doc["checks"]], ["passed", "passed", "skipped"])
        self.assertEqual(doc["wear"]["used"]["shutter"], 2)
        self.assertEqual(camruns.release_problems(path.parent, "b", [SHA]), [])


class ClearNewFiles(unittest.TestCase):
    """021 to 027 left their tether photos on the card (60 files to 87): a webcam check's end deletes its new files."""

    def test_refused_refresh_cannot_authorize_deletion(self) -> None:
        with mock.patch.object(T.camrecipes, "sync_objects", return_value=0x2019), mock.patch.object(
            T.camprim, "object_handles"
        ) as handles, self.assertRaisesRegex(RuntimeError, "0x2019"):
            T.clear_new_files(mock.Mock(), set(), Path("."))
        handles.assert_not_called()

    def test_new_files_go_once_copied_and_older_files_stay(self) -> None:
        from fakecam import FakeCamera

        camera = FakeCamera({"P1010001.JPG": b"old"})
        link = camera.link()
        before = set(T._card(link))
        camera.card.update({"P1010002.JPG": b"jpeg", "P1010002.ORF": b"raw!"})
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "P1010002.JPG").write_bytes(b"jpeg")  # the tether's copy; the ORF has none and is copied
            self.assertEqual(T.clear_new_files(link, before, folder), [])
            self.assertEqual((folder / "P1010002.ORF").read_bytes(), b"raw!")
        self.assertEqual(sorted(camera.card), ["P1010001.JPG"])


if __name__ == "__main__":
    unittest.main()


class ToUsbScreen(unittest.TestCase):
    """Before the USB update the camera restarts with the cable in and must come back at its USB screen."""

    def run_step(self, after: int) -> tuple[FakeCamera, int]:
        """From live view left by a webcam session (0x5100), a restart that lands on GUI state ``after``."""
        camera = FakeCamera()
        camera.usb, camera.settings[82], camera.flash[82], camera.gui = "mtp", [4, 4], 4, 0x5100
        restart = camera.restart

        def restart_to(gui: int = after) -> None:
            restart()
            camera.gui = gui

        camera.restart = restart_to  # type: ignore[method-assign]
        with mock.patch.object(camrecipes, "SWITCH_POLL", 0):
            state = T.to_usb_screen(SimpleNamespace(opener=camera.open), [].append)  # type: ignore[arg-type]
        return camera, state

    def test_the_usb_screen_after_the_restart(self) -> None:
        camera, state = self.run_step(0x6005)
        self.assertEqual(state, 0x6005)
        link = camera.connected
        assert link is not None
        self.assertEqual(camera.usb, "mtp")
        self.assertTrue(link.closed)
        self.assertEqual(link.lived, [])  # no live 3 or live 1, which leave the USB screen

    def test_live_view_fails_the_check(self) -> None:
        with self.assertRaises(pytest.fail.Exception) as raised:
            self.run_step(0x5100)
        self.assertIn("0x5100", str(raised.exception))


def test_the_flash_output_is_kept_and_shown() -> None:
    """test_usb_update captured `camera flash`'s output, so the owner never saw the presses after the write (stderr).
    Both streams are kept as one text, in order."""
    import sys

    code = "import sys; print('to stdout', flush=True); print('press ON/OFF', file=sys.stderr)"
    done = T.run_shown([sys.executable, "-c", code], None, 30)
    assert done.returncode == 0 and done.stdout == "to stdout\npress ON/OFF\n"


def test_the_flash_command_names_the_build_with_an_image_made_elsewhere() -> None:
    """test_usb_update left out the build's name with EPM2_E2E_IMAGE, and `camera flash` stops with "--image-on-stdin
    needs the image's name" before it writes anything."""
    from epm2mod import cli

    for image in ("", "/path/to/image.bin"):
        args = cli.build_parser("epm2mod", True).parse_args(T.flash_args("webcam-14", "2027.03.03", image))
        assert args.build == "webcam-14" and args.image_on_stdin == ("2027.03.03" if image else None)


class _Menubar:
    """The menu bar app's switch as camdevice.Device gives it: whether it runs, its login item, the calls."""

    program = Path("/path/to/EPM2Mod")

    def __init__(self, running: bool, login: str) -> None:
        self.running, self.login = running, login
        self.calls: list[str] = []

    def menubar_status(self) -> str:
        return "on" if self.running else "off"

    def menubar(self, on: bool) -> None:
        self.calls.append("on" if on else "off")
        self.running, self.login = on, "on" if on else "off"

    def run(self, args: list[str]) -> str:
        if args[1:] == ["menubar", "status"]:
            return self.login + "\n"
        self.calls.append(" ".join(args[1:]))
        self.login = "off"
        return "done\n"


@pytest.mark.parametrize("login", ["on", "off"])
def test_the_app_check_turns_the_menu_bar_app_off_and_back(login: str) -> None:
    """Camera task 063: the menu bar app kept the webcam's address from the checkout's `epm2mod serve`. The app check
    turns it off for the run and back on as it was (Start at Login too), also when the check fails."""
    device = _Menubar(True, login)
    with pytest.raises(AssertionError):
        with T.menubar_off(device):  # type: ignore[arg-type]
            assert not device.running
            raise AssertionError("the check failed")
    assert device.running and device.login == login
    assert device.calls == ["off", "on"] + ([] if login == "on" else ["menubar login off"])


def test_the_app_check_leaves_a_menu_bar_app_that_is_off() -> None:
    device = _Menubar(False, "off")
    with T.menubar_off(device):  # type: ignore[arg-type]
        pass
    assert device.calls == [] and not device.running
