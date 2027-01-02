"""The camera cases on the firmware in the emulator, over a stand-in for the cable (featurelab.LabLink), before they run on
a camera: from two cameras' settings, with an answer that comes late, a camera that reacts late, and a stop halfway.

The emulator takes no photo: ``Rehearsal.shoot`` gives the values that the case expects. All else is the firmware's.
"""

from __future__ import annotations

import contextlib
import dataclasses
import importlib
import itertools
import random
import sys
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any
from unittest import mock

import fanout
import pytest
import settingsblock
from PIL import Image
from cameralab import CameraLab
from envs import ROOT, Recorded, held_is_left, let_go
from feature_checks import UTILITY, spec
from featurecases import MF, Bench, Body, CameraCase, run_camera
from featurelab import Lab, LabLink, event_words

from epm2mod import camprim, camrecipes, camrestore, camrun, testcases
from epm2mod.camera import FILES_OF, Camera
from epm2mod.cammenu import TEXT_IDS
from epm2mod.testcases import CARD

pytestmark = pytest.mark.on("emulator")
FOLDER = ROOT / "cli" / "tests" / "features"
sys.path.insert(0, str(FOLDER))
import test_lens_mysets  # noqa: E402
from test_raw_art_bkt import ART_ENTRIES, CURSOR, CUSTOM1, CUSTOM1_MODE  # noqa: E402
from test_spot_metering import METERING, MIDDLE  # noqa: E402

#: The cases that can run over the cable, by id, without those that need a Mac or a movie.
CASES: dict[str, Any] = {
    f.id: f
    for file in sorted(FOLDER.glob("test_*.py"))
    for f in vars(importlib.import_module(file.stem)).values()
    if getattr(f, "emulated", False)
    and CARD not in [m.args[0] for m in f.pytestmark if m.name == "when"]
}
#: name -> (the longest a cable call takes, the longest the camera takes to act on a key after the cable call ended), in
#: seconds of the camera's time.
TIMING = {"quick": (0.0, 0.0), "slow answers": (0.6, 0.0), "late keys": (0.05, 1.5)}

#: The tilt sensor's reading: 3 degrees to one side (x, y, z; 1024 is 1 g on a camera).
TILT = [54, 1023, 0]


class Halfway(Exception):
    """The case stops here, as when a step of it fails."""


class SlowLink(LabLink):
    """The stand-in cable with other timing: each call takes up to ``call`` s, and the camera acts on a key up to ``key`` s
    after the call for it ended: a case that goes on too early fails here."""

    def __init__(
        self, lab: Lab, folder: Path, call: float, key: float, seed: int
    ) -> None:
        super().__init__(lab, folder)
        self.folder = folder
        #: the keys that the camera has not acted on yet: when it will, and the line
        self.keys: list[tuple[float, str]] = []
        self.lag = 0.0
        #: stop the case at this many shell lines from now, once
        self.stop_after: int | None = None
        self.call, self.late, self.random, self.now = (
            call,
            key,
            random.Random(seed),
            0.0,
        )

    def wait(self, seconds: float) -> None:
        end = self.now + seconds
        while self.keys and self.keys[0][0] <= end:
            due, line = self.keys.pop(0)
            super().wait(max(0.0, due - self.now))
            self.now = max(self.now, due)
            super().shell(line)
        super().wait(end - self.now)
        self.now = end

    def live(self, parameter: int) -> int:
        """Live 1 leaves playback on the camera (camrun.leave_playback); the lab's playback key does it here."""
        if parameter == 1 and self.lab.ask("gui") >> 12 == 3:
            self.lab.key("PLAY", 1500)
        return super().live(parameter)

    def _pass(self, most: float) -> None:
        if most:
            self.wait(round(self.random.uniform(0, most), 2))

    def shell(self, line: str) -> str:
        if self.stop_after is not None:
            self.stop_after -= 1
            if self.stop_after < 0:
                self.stop_after = None
                raise Halfway
        # a line of a saved Myset changes no screen, and one case can send hundreds
        self._pass(self.call / 10 if line.startswith("prm setval") else self.call)
        if self.late and line.startswith("ui key"):
            if line.endswith(
                " 0"
            ):  # its release comes as much later: a longer hold would repeat an arrow
                self.lag = self.random.uniform(0, self.late)
            due = self.now + self.lag
            self.keys.append((max([due, *(at for at, _ in self.keys)]), line))
            return ""
        return super().shell(line)

    def peek(self, address: int, length: int) -> bytes:
        self._pass(self.call / 10)
        if address == camrecipes.POWER_WORDS:  # the lab has no battery
            words = (0x101, 100, 0x200, 1, 0, 0, 0x80, 0)
            return b"".join(w.to_bytes(2, "little") for w in words)[:length]
        return super().peek(address, length)


class Rehearsal(Body):
    """The open camera of a case, in the emulator: photos as the case expects them, in the image quality that the camera has."""

    def __init__(self, link: Any, words: Any, card: Path) -> None:
        self.folder = card
        self.link, self.words, self.taken = link, words, 0
        self.shots = 0
        self.raw = ""  #: the time in the RAW that the case keeps on the card, which the camera then develops
        self.kept: dict[str, Any] = {}
        self.expected: set[str] = set()
        self.cam = camrecipes.Cam(
            link, say=lambda _: None, wait=link.wait, clock=lambda: link.now
        )

    def state(self) -> dict[str, Any]:
        """The camera's list of its settings, and the same from the blocks that a session on a camera reads."""
        listed = camrestore.read(self.link, "mtp")
        assert settingsblock.differ(listed, settingsblock.read_blocks(self.link)) == []
        return listed

    def restore(self, state: dict[str, Any]) -> list[str]:
        names = camrestore.state_ids(ROOT / "data" / "cam" / "restore.tsv")
        result = camrestore.restore(self.cam, state, "mtp", names, ordinary=True)
        held_is_left(result)
        return result.lines()

    def card(self) -> dict[str, int]:
        return {}

    def shutter_count(self, link: Any) -> int:
        return self.shots

    def opener(self, mode: str) -> Any:
        return self.link

    @contextlib.contextmanager
    def released(self) -> Iterator[None]:
        yield
        camrun.to_live_view(self.link, self.link.wait, camrun.PACE)

    def collect(
        self,
        case: CameraCase,
        count: int,
        act: Callable[[], object],
        keep: bool = False,
        kinds: Sequence[str] = (),
    ) -> list[dict[str, Any]]:
        """The keys go to the firmware; its shot or development runs with no picture. The photos have what ``PHOTOS`` gives."""
        if "take_photo" in act.__code__.co_names:
            assert camprim.gui_state(self.link) >> 8 in (
                0x51,
                0x5B,
            ), "no live view for the photo"
            self.shots += (
                case.shutter if count > 1 else 1
            )  # one press can take several photos
            if (
                case.lab.ask("get", id=25) != MF
            ):  # the emulator does not focus: the frame goes to the middle target
                self.link.lab.ask("put", values={337: 0})
        elif self.raw:  # the lab develops only when the Debug Log was Off at its start
            lab = self.link.lab
            lab.ask("put", values={447: 0})
            lab.restart(self.link.folder / "state.json")
            lab.ask("engine")
            lab.live_view()
            lab.ask("put", values={447: 1})  # from here on it logs, as a camera does
            case.rings = camrun.Rings(self.link, self.words)
            act()
        else:
            act()
            self.link.wait(20.0)
        self.taken += 1
        kinds = kinds or FILES_OF[camrecipes.picture_quality(self.cam)]
        if keep or "JPG" not in kinds:  # a RAW has no EXIF that the cases read
            time = f"2026:12:25 11:00:{self.taken:02d}"
            self.raw = time if keep else ""
            return [
                {"name": f"P{self.taken}{n}.ORF", "taken": time} for n in range(count)
            ]
        return [
            {"name": f"P{self.taken}{n}.JPG", **p}
            for n, p in enumerate(self.photos(case, count))
        ]

    def names(self) -> list[str]:
        return [f.name for f in self.folder.rglob("DCIM/*/*.*")]

    def begin(self) -> None:
        self.start = getattr(self, "start", None) or self.state()

    def write_card_file(self, name: str, data: bytes) -> None:
        pass

    def screenshot(self, camera: Camera) -> str:
        return ""  # test_screenshot.py

    def clear(self) -> tuple[list[str], list[str]]:
        return [], []

    def end(self) -> None:
        pass

    def root(self) -> list[str]:
        return []

    def found(self) -> dict[str, Any]:
        return self.start

    def back(self) -> list[str]:
        self.link.stop_after = None
        let_go(self.link)
        camrun.to_live_view(self.link, self.link.wait, camrun.PACE)
        return [x for x in self.restore(self.start) if x.startswith(camrestore.LEFT)]

    def photos(self, case: CameraCase, count: int) -> list[dict[str, Any]]:
        """What a camera would save with the settings that the firmware has now, in a room where 1/10 s at ISO 200 is right
        and the right side is 2 EV brighter."""

        def get(number: int) -> int:
            return int(case.lab.ask("get", id=number))

        limit = 0 if get(6) else get(653)
        right = get(METERING) == 1 and get(85) != MIDDLE
        seconds = 0.1 / 4 if right else 0.1
        at_limit = min(seconds, 60 / 2 ** ((limit - 1) / 3)) if limit else seconds
        modes = [
            (
                get(CUSTOM1_MODE)
                if count == 1 and get(CURSOR) == CUSTOM1 and self.taken > 1
                else get(111)
            )
        ]
        modes += (
            [mode for entry, mode in ART_ENTRIES.items() if get(entry)]
            if count > 1
            else []
        )
        # 105 and 197 are 2 EV apart, and the middle is as light as in a well-exposed photo (test_spot_metering.TOO_DARK)
        picture = Image.new("L", (640, 480), 105)
        picture.paste(197, (400, 0, 640, 480))
        picture.save(path := f"{self.link.folder}/{self.taken}.jpg")
        return [
            {
                "path": path,
                "film": case.film(modes[n] if n < len(modes) else get(111)),
                "bias": round(get(2) / 256, 1),
                "iso": round(200 * seconds / at_limit),
                "seconds": at_limit,
                "white balance": [532, 492],
                "taken": self.raw or f"2026:12:25 12:00:{self.taken + n:02d}",
            }
            for n in range(count)
        ]


def run(
    bench: Bench,
    name: str,
    profile: fanout.Profile,
    timing: str,
    seed: int,
    stop: int | None = None,
    quality: Mapping[int, int] | None = None,
) -> tuple[CameraCase, str, str]:
    """Run a camera case in the emulator; the run, its outcome and the reason. ``quality``: the camera and its Mysets have
    these values of the image quality."""
    if name in testcases.absent_cases(ROOT, bench.build):
        pytest.skip(f"{bench.build} does not have the specs of this case")
    words, test = event_words(bench.build), CASES[name]
    folder = Path(tempfile.mkdtemp(dir=bench.folder))
    card = bench.card(test.card)
    for info, value in (quality or {}).items():
        profile.settings[info][:] = [value] * 4  # type: ignore[index]
    if test.card.startswith("raw"):
        # displays that wait for a picture, which the lab does not decode
        zero = [27, 254, 255, 256]
        if test.card in ("raw", "raw looks"):
            # with all eight Mysets saved, the lab does not open the picture of Sel. Image; the camera does
            zero += range(1000, 1008)
        if test.card == "raw looks":
            zero.append(
                449
            )  # Load Looks On: the film simulations are there from the start
        off = {i: [0] * 4 for i in zero}
        profile = dataclasses.replace(profile, settings={**profile.settings, **off})
    start: dict[str, Any] = {
        "state": bench.state(profile),
        "card": str(card),
        "tilt": TILT,
        "noPictures": test.card.startswith("raws"),
    }
    with Lab(bench.image, texts=bench.texts, **start) as lab:
        lens = spec("snap-focus")
        asks = [lens["LG"], spec("snap-focus-2")["LG2"]]
        lab.ask("lens", ask=asks, reply=lens["CB"], focal=17)
        if test.card == "looks":  # a camera with film simulations, as the case needs it
            lab.menu("Custom Menu", UTILITY, "Load Looks", choose="Load")
            lab.ask("run", ms=2500)
        if test.card.startswith("raw"):
            lab.ask("engine")
        lab.live_view()
        if name.startswith(f"{test_lens_mysets.FEATURE}."):
            # only here: with a lens, mysets.movie_button stops at 0x7E69053A, where the movie exposure divides by
            # statistics of the picture that the emulator does not have
            test_lens_mysets.put_on(lab, test_lens_mysets.L17)
        if name.split(".")[0] in ("playback over USB", "Light Box"):
            lab.ask("put", values={82: 4})  # USB Mode MTP
            lab.ask("cable")
        link: Any = Recorded(SlowLink(lab, folder, *TIMING[timing], seed))
        for info, value in (quality or {}).items():
            for n in range(1, 9):
                at = 2 * (camrestore.LAST_STORED + 1) * n + info
                link.shell(f"prm setval {at:04x}85d4 {value:x}")
        case = CameraCase(
            Rehearsal(link, words, card),
            CameraLab(link, link.wait, lambda: link.now),
            test.shutter,
        )
        ready = case.ready

        def then_stop() -> None:
            ready()
            link.stop_after = stop

        case.ready = then_stop  # type: ignore[method-assign]
        # the files of the lab's card hold no time, by which Camera.develop checks them (test_camera_actions)
        same = mock.Mock(taken="2026:12:25 11:00:01")
        with mock.patch("epm2mod.camphoto.read", return_value=same):
            outcome, reason = run_camera(test.check, case, test.shares)
        # a step can fail in the put-back of the case itself: the session's end does it again
        left = case.env.back() if stop else []
        assert not left, f"{outcome}: {reason}: {left}"
        print(f"{name}: {link.now:.0f} s of the camera's time")
    return case, outcome, reason


def rehearse(
    bench: Bench,
    name: str,
    profile: fanout.Profile,
    timing: str,
    seed: int,
    quality: Mapping[int, int] | None = None,
) -> None:
    """Run a camera case; what the emulator can give must pass."""
    case, outcome, reason = run(bench, name, profile, timing, seed, quality=quality)
    skip = CASES[name].camera_only or ("-",)
    wrong = [
        m
        for m in case.measures
        if m["measured"] != m["expected"] and not m["field"].startswith(skip)
    ]
    assert (
        outcome != "not run" and not reason and not wrong
    ), f"{outcome}: {reason} {wrong}"


def test_the_text_ids(bench: Bench) -> None:
    """The ids by which the camera cases find menu rows are the firmware's. An older build may not have all of them."""
    found = {t: [i for i, x in enumerate(bench.texts) if x == t] for t in TEXT_IDS}
    assert not {t: i for t, i in found.items() if not set(i) <= set(TEXT_IDS[t])}


def in_ci(name: str, start: str, timing: str, seed: int) -> bool:
    """CI runs each case with quick answers from both cameras' settings, and with the other timings from one camera's. The
    cases that share a session run it once."""
    shared = CASES[name].shares
    first = next(
        n for n, f in CASES.items() if n == name or (shared and f.shares == shared)
    )
    return (
        seed == 0 and name == first and (timing == "quick" or start == "second-camera")
    )


@pytest.mark.parametrize(
    ("name", "start", "timing", "seed"),
    [
        pytest.param(*x, marks=() if in_ci(*x) else pytest.mark.starts("all"))
        for x in itertools.product(
            CASES, ("test-camera", "second-camera"), TIMING, range(3)
        )
    ],
)
def test_a_case_passes_and_puts_the_camera_back(
    bench: Bench, name: str, start: str, timing: str, seed: int
) -> None:
    """Each camera case passes on the firmware from both cameras' settings, whatever the timing."""
    rehearse(bench, name, fanout.camera(start), timing, seed)


@pytest.mark.parametrize(
    "quality",
    [{10: 1, 22: 1}, {10: 4, 22: 0}, {10: 1, 22: 0}],
    ids=["RAW and JPEG", "RAW", "JPEG"],
)
@pytest.mark.parametrize(
    "name",
    [
        (
            n
            if n.startswith("mysets")
            else pytest.param(n, marks=pytest.mark.starts("all"))
        )
        for n, f in CASES.items()
        if f.shutter and f.seconds
    ],
)
def test_a_case_in_each_image_quality(
    bench: Bench, name: str, quality: Mapping[int, int]
) -> None:
    """A case that takes photos passes, whichever files the camera and its Mysets save."""
    rehearse(bench, name, fanout.camera("test-camera"), "quick", 0, quality)


@pytest.mark.parametrize(
    "lines",
    [
        25,
        pytest.param(60, marks=pytest.mark.starts("all")),
        pytest.param(120, marks=pytest.mark.starts("all")),
    ],
)
@pytest.mark.parametrize(
    "name",
    [
        (
            n
            if n == "mysets.photo_in_a_myset"
            else pytest.param(n, marks=pytest.mark.starts("all"))
        )
        for n in CASES
    ],
)
def test_a_case_that_stops_halfway_puts_the_camera_back(
    bench: Bench, name: str, lines: int
) -> None:
    """Whatever step of a case fails, the camera has the second camera's settings again."""
    case, outcome, _ = run(
        bench, name, fanout.camera("second-camera"), "quick", 0, lines
    )
    back = {m["field"]: m["measured"] for m in case.measures}
    if "settings not put back" in back:
        assert back["settings not put back"] == []
    else:  # the step was one of the put-back: the session's end did it, and no result says "passed"
        assert outcome == "failed"
