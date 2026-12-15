"""The battery recipe reads the level and the raw voltage, as the camera answered on 2026-12-13."""

from __future__ import annotations

import json
import unittest

from support import ROOT

from epm2mod import camprim, camrecipes, camshell

DATA = json.loads((ROOT / "data" / "cam" / "allow.json").read_text())
ANSWERS = {"pwr level": "Level : 00000064\n", "pwr vbat": "vbat16 : 000002DF\nvbat8  : 000000B7\n"}


class Link:
    """Answers the two battery lines as the camera did."""

    def __init__(self, answers: dict[str, str]) -> None:
        """Use ``answers`` by line."""
        self.guard = camshell.Guard(camshell.AllowList.load(DATA))
        self.answers = answers

    def shell(self, line: str) -> str:
        """The answer to ``line``."""
        return self.answers[line]


class Battery(unittest.TestCase):
    """read_battery."""

    def test_camera_answer(self) -> None:
        """Level 0x64, vbat16 0x2DF, vbat8 0xB7."""
        cam = camrecipes.Cam(Link(ANSWERS))  # type: ignore[arg-type]
        self.assertEqual(camrecipes.read_battery(cam), camrecipes.Battery(100, 0x2DF, 0xB7))

    def test_missing_field(self) -> None:
        """An answer without vbat16 is a ReplyError."""
        cam = camrecipes.Cam(Link({**ANSWERS, "pwr vbat": "vbat8  : 000000B7\n"}))  # type: ignore[arg-type]
        with self.assertRaises(camprim.ReplyError):
            camrecipes.read_battery(cam)


    def test_a_foreign_console_line_is_skipped(self) -> None:
        """The Mac run 021 (2026-12-15): the accelerometer driver's "ACC:I2C NG? LIFE: 00000009" came in the battery
        answer and crashed the parse; it is skipped and the battery's own lines are read."""
        noisy = {**ANSWERS, "pwr vbat": "ACC:I2C NG? LIFE: 00000009\n" + ANSWERS["pwr vbat"]}
        cam = camrecipes.Cam(Link(noisy))  # type: ignore[arg-type]
        self.assertEqual(camrecipes.read_battery(cam), camrecipes.Battery(100, 0x2DF, 0xB7))


if __name__ == "__main__":
    unittest.main()
