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
