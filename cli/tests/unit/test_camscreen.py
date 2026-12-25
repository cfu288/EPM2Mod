"""camscreen: the Backlit LCD timer's words and the judge of LCD1-LCD3, from readings as camera task 047c took them."""

from __future__ import annotations

import struct
import unittest
import unittest.mock
from typing import Any

from epm2mod import camscreen


def record(action: int, live: int) -> dict[str, Any]:
    """A decoded usb_lcd record as camrun.Rings gives it."""
    return {
        "event": "usb_lcd",
        "args": {
            "what": {"gui": "0x5100", "action": action, "pc": 2},
            "state": {"backlit_lcd": 8, "mode": 0, "level": 0, "live_on": live},
        },
    }


#: 047c: mode 1 at once, level 1 about 9 s after live 0x200 (the timer's 8 s plus the start).
DIMS = [(0.0, 1, 0), (4.0, 1, 0), (9.0, 1, 1), (11.0, 1, 1)]


class Judge(unittest.TestCase):
    def test_047c_passes(self) -> None:
        got = camscreen.screen_checks(
            8, DIMS, [record(1, 0)], [record(4, 1), record(5, 1)], DIMS, [record(5, 1), record(6, 0)]
        )
        self.assertEqual([v[0] for v in got if not v[1]], [], got)

    def test_047b_fails_lcd3(self) -> None:
        """047b: the timer stopped in the session and nothing started it after: mode 0 on every reading."""
        dark = [(t, 0, 0) for t in range(0, 22, 2)]
        got = {cid: ok for cid, ok, _ in camscreen.screen_checks(8, DIMS, [record(1, 0)], [record(4, 1)], dark, [])}
        self.assertEqual(got, {"LCD1": True, "LCD2": True, "LCD3": False})

    def test_a_start_inside_the_session_fails_lcd2(self) -> None:
        got = {cid: ok for cid, ok, _ in camscreen.screen_checks(8, DIMS, [record(1, 0)], [record(1, 1)], DIMS, [record(6, 0)])}
        self.assertFalse(got["LCD2"])

    def test_dimmed_too_late_fails(self) -> None:
        late = [(0.0, 1, 0), (12.0, 1, 1)]
        got = {cid: ok for cid, ok, _ in camscreen.screen_checks(8, late, [record(1, 0)], [record(4, 1)], late, [record(6, 0)])}
        self.assertEqual((got["LCD1"], got["LCD3"]), (False, False))


def screen(*steps: tuple[float, int]) -> list[dict[str, Any]]:
    """usb_screen records, (seconds, action), among the others of a session."""
    out: list[dict[str, Any]] = [record(5, 1)]
    for t, action in steps:
        out.append({"event": "usb_screen", "time_us": int(t * 1e6), "args": {"what": {"action": action, "live_on": 1}}})
    return out


class DarkAfterLight(unittest.TestCase):
    def judge(self, *steps: tuple[float, int], keys: int = 0) -> bool:
        return camscreen.dark_after_light(screen(*steps), 8, keys)[0]

    def test_a_key_lights_it_and_it_goes_dark(self) -> None:
        self.assertTrue(self.judge((1, 3), (30, 11), (38.5, 3), (60, 11), (60.5, 11), (69, 3), (90, 4), keys=2))

    def test_the_time_counts_from_the_last_press(self) -> None:
        """A photo's keys light the screen several times over some seconds; the time starts again at each."""
        self.assertTrue(self.judge((1, 3), (20, 11), (23, 11), (27, 11), (35.5, 3), (50, 4), keys=1))
        self.assertFalse(self.judge((1, 3), *((t, 11) for t in range(20, 56, 5)), (60, 3), (90, 4)))

    def test_a_photo_and_the_stop_key(self) -> None:
        self.assertTrue(self.judge((1, 3), (20, 11), (28.5, 3), (50, 11), (54, 4)))
        self.assertTrue(self.judge((1, 3), (50, 4)))  # a photo that did not light it

    def test_a_screen_that_stays_lit_fails(self) -> None:
        self.assertFalse(self.judge((1, 3), (20, 11), (60, 4)))
        self.assertFalse(self.judge((1, 3), (20, 11), (60, 3), (90, 4)))

    def test_something_that_lights_it_again_and_again_fails(self) -> None:
        self.assertFalse(self.judge((1, 3), *((t, 11) for t in range(6, 60)), (60, 4)))

    def test_a_key_that_did_not_light_it_fails(self) -> None:
        self.assertFalse(self.judge((1, 3), (50, 4), keys=1))

    def test_a_log_without_the_whole_session_fails(self) -> None:
        self.assertFalse(self.judge((1, 3), (20, 11), (28, 3)))
        self.assertFalse(self.judge((50, 4)))


def phase(*steps: tuple[float, int, int]) -> list[dict[str, Any]]:
    """usb_screen records, (seconds, action, live_on)."""
    return [
        {"event": "usb_screen", "time_us": int(t * 1e6), "args": {"what": {"action": a, "live_on": live}}}
        for t, a, live in steps
    ]


LIVE_1 = {"event": "usb_live_start", "time_us": 0, "args": {"what": {"parameter": 1}}}


def good() -> dict[str, list[dict[str, Any]]]:
    """The records of a good run of the screen test, by phase."""
    return {
        "plug": phase((13.2, 1, 0)),
        "webcam": phase((30, 3, 1), (52, 11, 1), (60.5, 3, 1), (62, 11, 1), (70.5, 3, 1), (90, 4, 0), (98, 1, 0)),
        "tether": [LIVE_1, *phase((100, 2, 1), (100.5, 9, 1), (109, 1, 1), (110, 2, 1), (118.5, 1, 1), (120, 2, 1))],
        "idle": phase((130, 1, 0), (131, 2, 1), (139.5, 1, 0)),
    }


class Session(unittest.TestCase):
    def failed(self, phases: dict[str, list[dict[str, Any]]], photo: bool = True) -> list[str]:
        return [cid for cid, ok, _ in camscreen.session_checks(8, phases, photo) if not ok]

    def test_a_good_run_passes(self) -> None:
        self.assertEqual(self.failed(good()), [])

    def test_each_criterion_names_its_own_fault(self) -> None:
        for name, records, wrong in (
            ("plug", [], ["SCR1"]),
            ("idle", phase((131, 2, 1), (150, 1, 0)), ["SCR1"]),
            ("idle", phase((130, 1, 0)), ["SCR1", "SCR2"]),
            ("tether", phase((100.5, 9, 1), (109, 1, 1), (110, 2, 1), (118.5, 1, 1)), ["SCR3"]),
            ("tether", [LIVE_1, *phase((100, 2, 1), (100.5, 9, 1), (109, 1, 1))], ["SCR6"]),
            ("tether", [LIVE_1, *phase((99, 3, 1), (100.5, 9, 1), (109, 1, 1), (110, 2, 1), (118.5, 1, 1))], ["SCR6"]),
            ("webcam", phase((30, 3, 1), (52, 11, 1), (60.5, 3, 1), (90, 4, 0)), ["SCR4", "SCR7"]),
        ):
            with self.subTest(name, wrong=wrong):
                self.assertEqual(self.failed({**good(), name: records}), wrong)
        self.assertEqual(self.failed(good(), photo=False), ["SCR7"])

    def test_a_refused_task_fails_all(self) -> None:
        bad = {**good(), "plug": phase((2, 10, 0), (13.2, 1, 0))}
        self.assertEqual(self.failed(bad), ["SCR1", "SCR2", "SCR3", "SCR4", "SCR6", "SCR7"])


class LightItself(unittest.TestCase):
    """SCR8: the backlight's state beside usb-screen's flag, read every 0.25 s."""

    PRESSES = [("webcam 1", 0.6, 9.0)]

    def judge(self, *spans: tuple[str, int, int, float], presses: Any = PRESSES) -> bool:
        """``spans``: (phase, held off, lit, seconds), one after another."""
        samples, t = [], 0.0
        for name, held, lit, seconds in spans:
            for _ in range(int(seconds * 4)):
                samples.append((t, name, held, lit))
                t += 0.25
        return camscreen.light_checks(8, samples, presses)[1]

    def test_dark_and_lit_as_recorded(self) -> None:
        self.assertTrue(self.judge(("webcam", 1, 0, 10), ("webcam", 0, 1, 8), ("webcam", 1, 1, 0.5), ("webcam", 1, 0, 5)))

    def test_a_light_with_no_record_fails(self) -> None:
        for name in ("webcam", "tether", "idle", "after"):
            self.assertFalse(self.judge((name, 1, 0, 5), (name, 1, 1, 2), (name, 1, 0, 5)))

    def test_the_start_and_a_photo_may_light_it_until_the_next_off(self) -> None:
        for name in ("webcam start", "photo"):
            self.assertTrue(self.judge((name, 1, 0, 1), (name, 1, 1, 5), (name, 1, 0, 5)))
            self.assertFalse(self.judge((name, 1, 0, 1), (name, 1, 1, 8), (name, 1, 0, 5)))

    def test_a_state_that_never_changes_proves_nothing(self) -> None:
        self.assertFalse(self.judge(("webcam", 1, 0, 10), presses=[("webcam 1", None, None)]))
        self.assertFalse(self.judge(("webcam", 1, 0, 10), presses=[]))
        self.assertFalse(self.judge(("webcam", 0, 1, 10)))

    def test_read_light_needs_both_outputs_and_a_steady_flag(self) -> None:
        def read(first: int, second: int, pwm: int, port: int) -> tuple[int, int]:
            table = bytearray(camscreen.PORT_ON + 1)
            table[camscreen.PWM_ON], table[camscreen.PORT_ON] = pwm, port
            answers = iter([bytes([1, first]), bytes(table), bytes([1, second])])
            with unittest.mock.patch("epm2mod.camprim.peek", lambda link, a, n: next(answers)):
                return camscreen.read_light(None)  # type: ignore[arg-type]

        self.assertEqual(read(1, 1, 0, 0), (1, 0))
        self.assertEqual(read(1, 1, 1, 1), (1, 1))
        self.assertEqual(read(1, 1, 1, 0), (1, 0))
        self.assertEqual(read(1, 0, 1, 1), (0, 1))


class Update(unittest.TestCase):
    FLASH = [
        {"event": "usb_fw_op", "time_us": 0, "args": {}},
        *phase((1, 8, 0)),
        {"event": "usb_fw_screen", "time_us": 0, "args": {"what": {"op": "0x9123", "result": "0x0000"}, "on": 1}},
        {"event": "boot", "time_us": 0, "args": {}},
        *phase((12, 1, 0)),
    ]

    def test_the_last_update_is_judged_up_to_the_restart(self) -> None:
        self.assertTrue(all(ok for _, ok, _ in camscreen.update_checks([*phase((0, 1, 0)), *self.FLASH])))

    def test_an_off_during_the_update_fails(self) -> None:
        bad = [*self.FLASH[:2], *phase((5, 1, 0)), *self.FLASH[2:]]
        self.assertEqual([ok for _, ok, _ in camscreen.update_checks(bad)], [True, False])

    def test_no_update_fails_both(self) -> None:
        self.assertEqual([ok for _, ok, _ in camscreen.update_checks(phase((1, 8, 0)))], [False, False])


class Watch(unittest.TestCase):
    def test_watch_reads_until_its_time(self) -> None:
        now = [0.0]
        words = iter([(1, 0), (1, 0), (1, 1), (1, 1)])

        class Link:
            def peek(self, address: int, length: int) -> bytes:
                assert (address, length) == (camscreen.MODE, 8)
                return struct.pack("<II", *next(words))

        def wait(s: float) -> None:
            now[0] += s

        with unittest.mock.patch("epm2mod.camprim.peek", lambda link, a, n: link.peek(a, n)):
            got = camscreen.watch(Link(), 3.0, wait, lambda: now[0])  # type: ignore[arg-type]
        self.assertEqual(got, [(0.0, 1, 0), (1.0, 1, 0), (2.0, 1, 1), (3.0, 1, 1)])



if __name__ == "__main__":
    unittest.main()
