"""Golden transcripts of the camera features: the lines, ``live`` parameters, state reads and said lines that the
recorder, the controls and the session start send in each test scenario of ``test_camh264`` and ``test_camlive``.

    uv run python -m unittest cli/tests/test_camgolden.py

The golden file was written from the code before the layered camera API (``camprim``, ``camrecipes``), so this test
proves that the features send the same lines in the same order after it. When a camera-tested change alters what a
feature sends, write the file again from that change and review the difference:

    EPM2MOD_WRITE_GOLDEN=1 uv run python -m unittest cli/tests/test_camgolden.py
"""

from __future__ import annotations

import json
import os
import re
import sys
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_camh264  # noqa: E402
import test_camlive  # noqa: E402

from epm2mod import camh264, camlive  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "camera-transcripts.json"
#: The scenarios: each test of these classes. Tests that make no fake camera have an empty transcript.
CLASSES = (
    test_camh264.RecorderTests,
    test_camh264.DirectTests,
    test_camh264.StallTests,
    test_camlive.StartTests,
    test_camlive.ControlTests,
)
#: Too slow and timed by the real clock; it makes no fake camera.
SKIP = {"test_the_run_starts_a_stopped_recording_within_2_s"}


class Said(list[str]):
    """A list of said lines that also logs each line into a transcript."""

    def __init__(self, events: list[str]) -> None:
        super().__init__()
        self.events = events

    def append(self, text: str) -> None:
        # a movie line's duration is timed by the real clock: kept out of the comparison
        self.events.append("say " + re.sub(r"\(\d+\.\d\d s\)", "(N s)", text))
        super().append(text)


def _data_read(address: int) -> bool:
    """True for a read of stream or page data (not a state word): left out of the transcript."""
    base = test_camh264.RecCamera.BASE
    return (
        base <= address < base + camh264.RING_SPAN
        or address in camlive.PAGES
        or camlive.PAGES[0] <= address < camlive.PAGES[0] + 0x300000
    )


@contextmanager
def logged() -> Iterator[list[list[str]]]:
    """Log every fake camera's shell lines, live parameters, state reads and said lines while the block runs."""
    cams: list[list[str]] = []
    patches = []
    for fake in (test_camh264.RecCamera, test_camlive.FakeLink):
        init, shell, live, peek = fake.__init__, fake.shell, fake.live, fake.peek

        def new_init(self: Any, *a: Any, _init: Any = init, **k: Any) -> None:
            self.events = []
            cams.append(self.events)
            _init(self, *a, **k)
            if isinstance(getattr(self, "said", None), list):
                self.said = Said(self.events)

        def new_shell(self: Any, line: str, _shell: Any = shell) -> str:
            self.events.append(f"> {line}")
            answer: str = _shell(self, line)
            return answer

        def new_live(self: Any, parameter: int, _live: Any = live) -> int:
            self.events.append(f"live 0x{parameter:X}")
            code: int = _live(self, parameter)
            return code

        def new_peek(self: Any, address: int, length: int, _peek: Any = peek) -> bytes:
            if not _data_read(address):
                self.events.append(f"peek 0x{address:08X} {length}")
            data: bytes = _peek(self, address, length)
            return data

        for name, value in (
            ("__init__", new_init),
            ("shell", new_shell),
            ("live", new_live),
            ("peek", new_peek),
        ):
            patches.append(mock.patch.object(fake, name, value))
    for p in patches:
        p.start()
    try:
        yield cams
    finally:
        for p in reversed(patches):
            p.stop()


def transcripts() -> dict[str, list[list[str]]]:
    """Run each scenario and return its fake cameras' transcripts, by test name."""
    out: dict[str, list[list[str]]] = {}
    loader = unittest.TestLoader()
    for case in CLASSES:
        for name in loader.getTestCaseNames(case):
            if name in SKIP:
                continue
            with logged() as cams:
                result = unittest.TestResult()
                case(name).run(result)
            problems = result.errors + result.failures
            assert not problems, problems[0][1]
            out[f"{case.__name__}.{name}"] = cams
    return out


class GoldenTests(unittest.TestCase):
    """The features send what they sent before the layered camera API."""

    def test_the_same_transcripts(self) -> None:
        got = transcripts()
        if os.environ.get("EPM2MOD_WRITE_GOLDEN"):
            GOLDEN.parent.mkdir(exist_ok=True)
            GOLDEN.write_text(json.dumps(got, indent=1) + "\n", "utf-8")
        want = json.loads(GOLDEN.read_text("utf-8"))
        self.assertEqual(sorted(got), sorted(want))
        for name in want:
            with self.subTest(name):
                self.assertEqual(got[name], want[name])


if __name__ == "__main__":
    unittest.main()
