"""Regression cases in the emulator and on the camera (tests/regression). A case is one behavior of one feature: it has one
reason to fail. Its name and its sentence (the docstring's first line) say what the photographer gets.

- ``@emulator(FEATURE)``: a function of (lab, profile) on the firmware in the emulator, from several start settings
  (fanout.py). Its set-up is ``given``: when that breaks, the case did not run.
- ``@probe(FEATURE, TOOL, LINES)``: lines of a boot lab in ``gen/TOOL``, for what the emulator's keys cannot reach.
- ``@camera(FEATURE, seconds=N)``: over the cable, for what the emulator cannot do.

What else changed beside the behavior is a second result of the case: in the emulator what differs from the last release
(``something_else``), on the camera a setting, a file or an error that the case did not put back (``CameraCase.finish``).
A case that a fake shows is an ordinary test of tests/unit, tests/component or tests/integration with the mark
``case(FEATURE, SENTENCE)``.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

import fanout
from cameralab import CameraLab
from envs import (
    REPORTS,
    ROOT,
    STOCK_ERRORS,
    clock_unset,
    evidence_path,
    keep_and_delete,
    pinned,
)
from fanout import Profile
from featurelab import DIALS, Lab

from epm2mod import (
    camlink,
    camprim,
    camrecipes,
    camrestore,
    camrun,
    camscript,
    regression,
    scriptlab,
)
from epm2mod.paths import RepoPaths
from epm2mod.pipeline import build_image, load_specs
from epm2mod.stock import read_stock

#: Run the build's standard image, which starts the image stabilizer.
STANDARD = os.environ.get("FANOUT_IMAGE") == "standard"
Check = Callable[[Lab, Profile], None]
#: The start settings that CI runs, and how many ``--starts few`` takes: stock, two cameras and one combination.
QUICK, FEW = "second-camera", 4
#: Settings that count or follow the time, so two runs of one case may differ in them (feature_checks.FOLLOWS).
UNSTEADY = frozenset({488, 1034})
#: The camera script of the card "script": it sets the exposure compensation to +0.7.
SCRIPT = """test     case
build    {build}
criteria C1
changes  settings

step "Exposure compensation +0.7"
  get 2
  set 2 170
  wait 1
  expect get 2 == 170 [C1]
"""


class NotRun(Exception):
    """The set-up of a case, the camera or the room is not as the case needs it: it did not run, and it did not fail."""


@dataclass
class Outcome:
    """What one run of an emulator case gave.

    Attributes:
        state: ``passed`` or ``failed`` for the behavior of its sentence; ``not run`` when its set-up broke.
        why: the reason when it did not pass.
        measured: what the check judged.
        end: the state it left: the mode dial, the GUI state, and each setting that differs from after the set-up, as
            [current, stored].
    """

    state: str
    why: str = ""
    measured: list[str] = field(default_factory=list)
    end: dict[str, Any] = field(default_factory=dict)


#: What the last release did in each emulator case: {case: {start: {measured, end}}} (``--write-baseline``).
BASELINE = ROOT / "docs" / "release-tests" / "baseline.json"


def differences(old: Mapping[str, Any], new: Outcome) -> list[str]:
    """What the camera does otherwise than in the last release beside the behavior itself, one line each."""
    out = []
    if old["measured"] != new.measured:
        out.append(f"measured {new.measured}, before {old['measured']}")
    for name in ("dial", "gui"):
        if old["end"][name] != new.end[name]:
            out.append(f"{name} {new.end[name]}, before {old['end'][name]}")
    was, now = old["end"]["settings"], new.end["settings"]
    for i in sorted(was.keys() | now.keys(), key=int):
        if int(i) not in UNSTEADY and was.get(i) != now.get(i):
            unchanged = "as after the set-up"
            out.append(
                f"setting {i} {now.get(i, unchanged)}, before {was.get(i, unchanged)}"
            )
    return out


class Bench:
    """One image, and a lab of it that writes the start state of any profile."""

    def __init__(self, build: str, folder: Path) -> None:
        paths = RepoPaths(ROOT)
        description = paths.build(build)
        if not STANDARD:
            description = description.with_no_stabilizer()
        applied, _ = build_image(
            description,
            load_specs(paths, description),
            read_stock(paths, description.stock_firmware),
        )
        self.build = build
        self.folder = folder
        folder.mkdir(exist_ok=True)
        self.image = folder / "image.BIN"
        self.image.write_bytes(applied.image)
        self.writer = Lab(self.image)
        self.stock = self.writer.table()
        # the English texts, which the checks name menu rows by, with the build's own
        self.state(Profile("english", {1009: [1]}))
        with Lab(self.image, state=str(folder / "state.json")) as lab:
            self.texts: list[str] = lab.ask("texts")
        self._cards: dict[str, Path] = {}

    def card(self, kind: str) -> Path:
        """A card of a kind: empty, looks (a look pack) or damaged looks, raw (one RAW), raws (two), script (a camera script)
        or unstamped script."""
        if kind in self._cards:
            return self._cards[kind]
        card = self._cards[kind] = self.folder / f"card-{kind.replace(' ', '-')}"
        card.mkdir()
        if kind.endswith("looks"):
            pack = card / "EPM2LOOK.BIN"
            films = [sys.executable, "-m", "epm2mod", "films", "set", "-o", str(pack)]
            names = ("portra-400", "gold-200", "superia-400", "kodachrome")
            films += [f"--film=ART{n}={x}" for n, x in zip((1, 2, 3, 6), names)]
            subprocess.run(films, check=True, capture_output=True)
            if kind == "damaged looks":  # one bit of a film simulation
                bits = bytearray(pack.read_bytes())
                bits[len(bits) // 2] ^= 1
                pack.write_bytes(bits)
        if kind.endswith("script"):
            # compiled and stamped only: `epm2mod script stage` also checks it in the emulator, for minutes
            paths = RepoPaths(ROOT)
            tables = json.loads(paths.location("script_tables").read_text())
            form = camscript.Format.load(tables)
            seed = scriptlab.stamp_seed(paths, paths.build(self.build), not STANDARD)
            test = camscript.parse(SCRIPT.format(build=self.build), form)
            data, _ = camscript.compile_test(test, seed, form)
            if (
                kind == "unstamped script"
            ):  # as one that was checked for another firmware
                data = data[:-1] + bytes([data[-1] ^ 1])
            (card / scriptlab.SCRIPT_FILE).write_bytes(data)
        raw = ROOT / "emulator" / "testraw" / "PB130001.ORF"
        for name in {"raw": [raw.name], "raws": [raw.name, "PB130002.ORF"]}.get(
            kind, []
        ):
            photos = card / "DCIM" / "100OLYMP"
            photos.mkdir(parents=True, exist_ok=True)
            shutil.copy(raw, photos / name)
        return card

    def state(self, profile: Profile) -> str:
        """Write the profile's start state and return its file."""
        self.writer.ask("load", table=self.stock)
        self.writer.ask("load", table=dict(profile.settings), dial=DIALS[profile.dial])
        file = str(self.folder / "state.json")
        self.writer.ask("state", file=file)
        return file

    def run(
        self,
        check: Check,
        profile: Profile,
        card: str = "empty",
        given: Check | None = None,
    ) -> Outcome:
        """Start the camera from the profile, do the set-up, run the check, and read the state it leaves."""
        start: dict[str, Any] = {
            "state": self.state(profile),
            "card": str(self.card(card)) if profile.card else None,
            **({} if profile.clock else {"rtc": None}),
        }
        with Lab(self.image, texts=self.texts, **start) as lab:
            try:
                if given is not None:
                    given(lab, profile)
                before = lab.table()
            except Exception as error:
                return Outcome("not run", f"set-up: {error}")
            try:
                check(lab, profile)
            except NotRun as why:
                return Outcome("not run", str(why))
            except Exception as error:
                lab.ask("shot", file=str(self.folder / "failure.png"))
                text = str(error) or type(error).__name__
                return Outcome("failed", text, lab.measured)
            changed = {
                str(i): row[:2]
                for i, row in lab.table().items()
                if row[:2] != before[i][:2]
            }
            end = {"dial": lab.dial(), "gui": lab.ask("gui"), "settings": changed}
            return Outcome("passed", "", lab.measured, end)

    def close(self) -> None:
        """End the lab."""
        self.writer.__exit__(None, None, None)


def open_bench(config: pytest.Config, factory: pytest.TempPathFactory) -> Bench:
    """The image of the build under test (--build, else the pinned build)."""
    build = config.getoption("--build")
    if not build:
        build = pinned()
    return Bench(build, factory.mktemp("bench"))


@pytest.fixture(scope="session")
def bench(
    pytestconfig: pytest.Config, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Bench]:
    """The build under test, for the tests that import this fixture."""
    made = open_bench(pytestconfig, tmp_path_factory)
    yield made
    made.close()


def baseline() -> dict[str, Any]:
    """The last release's results (``BASELINE``): its ``build`` and the ``cases``."""
    if not BASELINE.is_file():
        return {"build": "", "cases": {}}
    doc: dict[str, Any] = json.loads(BASELINE.read_text())
    return doc


def declared(build: str, against: str) -> list[dict[str, str]]:
    """The differences from the last release that the build declares: ``case_differs`` of docs/release-tests/BUILD.json,
    each with its ``case`` (FEATURE.NAME), the ``what`` it starts with, the ``spec`` that makes it and ``why``. One
    whose spec is the same in both builds explains nothing and is left out."""
    path = ROOT / "docs" / "release-tests" / f"{build}.json"
    if not path.is_file():
        return []
    rows: list[dict[str, str]] = json.loads(path.read_text()).get("case_differs", [])
    new, old = regression.specs(ROOT, build), regression.specs(ROOT, against)
    return [r for r in rows if new.get(r["spec"]) != old.get(r["spec"])]


def something_else(case: str, start: str, build: str, got: Outcome) -> list[str]:
    """What else changed in a case that passed: what the camera does otherwise than in the last release, without what the
    build declares."""
    base = baseline()
    old = base["cases"].get(case, {}).get(start)
    if old is None:
        return ["the last release has no result for this start: --write-baseline"]
    rows = [r for r in declared(build, base["build"]) if r["case"] == case]
    return [
        d
        for d in differences(old, got)
        if not any(d.startswith(r["what"]) for r in rows)
    ]


def named(test: Any, check: Callable[..., Any], feature: str) -> Any:
    """Give a case's test function the name, the sentence and the place of the function that it was made from."""
    test.__name__, test.__doc__ = check.__name__, check.__doc__
    test.__module__, test.feature = check.__module__, feature
    return test


def emulator(
    feature: str,
    card: str = "empty",
    given: Check | None = None,
    when: Callable[[Profile], bool] = lambda _: True,
    only_known: bool = False,
    new: bool = False,
) -> Callable[[Check], Any]:
    """Make a check a case of a feature in the emulator, from the start settings that ``when`` lets through.

    ``given`` is the set-up: when it breaks, the case did not run. The check judges the one behavior of its sentence. What
    else changed is judged after it, against the last release, and reported by itself (``something_else``); a case is
    ``new`` when the last release has no such behavior to compare with. ``card`` is the kind of card (``Bench.card``). A
    known fault (features.json) runs alone, from its own settings, and must fail until it is fixed; with ``only_known``
    the case is nothing but such a fault.
    """

    def make(check: Check) -> Any:
        name = check.__name__.removeprefix("test_")
        case = f"{feature}.{name}"
        every = [] if only_known else [*fanout.named(), *fanout.generated(feature)]
        starts = [p for p in every if when(p)]
        kinds = {p.name: "few" for p in starts[:FEW]}
        first = [p.name for p in starts if p.name == QUICK] or [*kinds][:1]
        kinds |= {name: "one" for name in first}
        params = [
            pytest.param(
                p, id=p.name, marks=pytest.mark.starts(kinds.get(p.name, "all"))
            )
            for p in starts
        ] + [
            pytest.param(
                fanout.of_levels(known, fault["levels"]),
                id=known,
                marks=[
                    pytest.mark.starts("few"),
                    pytest.mark.xfail(reason=fault["why"], strict=True),
                ],
            )
            for known, fault in fanout.FEATURES[feature].get("known", {}).items()
            if fault["check"] == name
        ]

        @pytest.mark.integration
        @pytest.mark.parametrize("profile", params)
        def test(
            bench: Bench,
            profile: Profile,
            pytestconfig: pytest.Config,
            record_property: Callable[[str, object], None],
        ) -> None:
            if STANDARD and feature == "Disable IBIS":
                pytest.skip("the standard image does not have Disable IBIS")
            if new and pytestconfig.getoption("write_baseline"):
                pytest.skip("the last release does not have this")
            got = bench.run(check, profile, card, given)
            for line in got.measured:
                record_property("measured", line)
            if got.state == "not run":
                pytest.fail(f"not run: {got.why}", pytrace=False)
            if got.state == "failed":
                pytest.fail(
                    got.why + shrunk(bench, check, profile, card, given),
                    pytrace=False,
                )
            if pytestconfig.getoption("write_baseline"):
                record_property("baseline", json.dumps([got.measured, got.end]))
                return
            other = [] if new else something_else(case, profile.name, bench.build, got)
            record_property("something else", "; ".join(other))
            if other:
                pytest.fail(
                    "something else changed: " + "; ".join(other), pytrace=False
                )

        return named(test, check, feature)

    return make


def shrunk(
    bench: Bench, check: Check, profile: Profile, card: str, given: Check | None
) -> str:
    """The smallest settings with which the case still fails, with FANOUT_SHRINK=1; "" without it."""
    if os.environ.get("FANOUT_SHRINK") != "1":
        return ""
    least = fanout.shrink(
        profile,
        bench.stock,
        lambda p: bench.run(check, p, card, given).state == "failed",
    )
    return f"\nleast settings that fail: {least}"


#: The lines of the boot-lab checks that ran in this process, by build and check.
_LINES: dict[tuple[str, str], list[str]] = {}


def probe(
    feature: str, tool: str, *ids: str, needs: tuple[str, ...] = ()
) -> Callable[[Callable[[Bench], list[str]]], Any]:
    """Make a case of a feature from a few checks of a boot lab of its own (``gen/TOOL/lab.mjs``). The function runs the
    lab, once for all its cases, and returns its lines (``PASS TEXT`` or ``FAIL TEXT``). The case judges the lines whose
    text starts with one of ``ids``. ``needs`` are the checks of its set-up: when one of them fails, it did not run.
    """

    def make(check: Callable[[Bench], list[str]]) -> Any:
        @pytest.mark.integration
        @pytest.mark.starts("one")
        @pytest.mark.xdist_group(tool)
        def test(bench: Bench, record_property: Callable[[str, object], None]) -> None:
            key = (bench.build, tool)
            if key not in _LINES:
                _LINES[key] = check(bench)

            def found(name: str) -> list[str]:
                """The lines of a check; without one the lab stopped before it."""
                hits = [
                    x
                    for x in _LINES[key]
                    if x[:5] in ("PASS ", "FAIL ") and x[5:].startswith(name)
                ]
                if not hits:
                    pytest.fail(
                        f"not run: no {name}: {_LINES[key][-1:]}", pytrace=False
                    )
                return hits

            broken = [x for n in needs for x in found(n) if x.startswith("FAIL")]
            if broken:
                pytest.fail(f"not run: {broken[0][:300]}", pytrace=False)
            judged = [x for n in ids for x in found(n)]
            for line in judged:
                record_property("measured", line[:200])
            wrong = [x for x in judged if x.startswith("FAIL")]
            assert not wrong, "\n".join(wrong)

        return named(test, check, feature)

    return make


def boot_lab(
    bench: Bench, tool: str, *args: str, blocks: bool = False, **env: str
) -> list[str]:
    """Run a boot-lab check of ``gen/`` on the bench's image; its lines, and one more when it did not end well. ``blocks``:
    the lab reads the unpacked image (emulator/emu-run)."""
    if blocks:
        run = [sys.executable, str(ROOT / "emulator" / "emu-run"), str(bench.image)]
    else:
        run = [str(ROOT / "tools" / "node.sh"), "node"]
        env |= {
            "OM_EMU_DIR": str(ROOT / "emulator" / "om-emu"),
            "OM_EMU_MODEL": "E101",
        }
    done = subprocess.run(
        [*run, str(ROOT / "gen" / tool / "lab.mjs"), *args],
        cwd=ROOT,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        timeout=900,
    )
    lines = done.stdout.splitlines()
    if done.returncode:
        lines.append(f"exit status {done.returncode}: {done.stderr[-500:]}")
    return lines


# ---- the camera level

#: The settings every camera case starts from, whatever the camera has: live view that waits for nothing, one picture a
#: press, one LN JPEG, MF (S-AF refuses the shot in a dim room) and the Debug Log On.
START: dict[int, int] = {
    482: 0,  # Time Lapse Settings
    406: 0,  # ART BKT
    555: 0,  # drive
    549: 0,
    625: 0,
    10: 1,  # LN
    22: 0,  # no RAW with it
    291: 1,  # AF Mode MF
    672: 0,
    677: 0,
    447: 1,  # Debug Log
}
#: Settings that the camera derives from others (the focus mode in use, the lens, the last screen): a change of one of
#: these is no change that the user sees (data/cam/restore.tsv, docs/reference/camera-api.md).
DERIVED = frozenset({25, 57, 78, 82, 448, 488, 564, 667, 676, 692, 1034})
#: The name of the state that every camera case of a session starts from and leaves (``CameraCase.ready``), beside what the
#: cases share.
HOME = "the state between the cases"
#: What a change of the shooting mode changes: the aperture, the shutter time, the mode's own settings, and the flash mode in
#: use (16, and 540, which the flash code reads beside it). From S, 16 and 540 change in P alone, only their current value,
#: and come back with S (camera and lab, 2026-12-25).
MODE = frozenset({3, 4, 16, 24, 26, 43, 108, 540})
#: The battery's raw reading (channel 13) below which no case starts, and its level word (percent), which the camera's own
#: refusals follow. The word says little: in run 072 (2026-12-25, a real battery) the raw reading fell from 137 to 112 in
#: 36 minutes, the word still said 50, and then the camera left USB at a webcam start. 118 was 10 to 15 minutes before
#: that. The dummy battery reads 126 to 128.
BATTERY_RAW, BATTERY = 118, 25
#: The longest wait for a photo's bytes on the card (s): a 60" exposure and its noise reduction (camrun.SHOT_WAIT).
SAVED = camrun.SHOT_WAIT


#: The menu texts of the loaded language (a table of addresses), and the text of each ART entry's name by its Picture Mode.
#: A film simulation that Load Looks puts in an entry replaces that text.
TEXT_TABLE = 0x7FF3D000
ART_TEXTS = dict(
    zip(
        (*range(100, 110), 119, 120),
        (67, 68, 66, 65, 64, 69, 61, 60, 63, 62, 1452, 1717),
    )
)
#: What a JPEG without a film simulation has as its ImageDescription, and the names of Olympus's own filters.
NO_FILM = "OLYMPUS DIGITAL CAMERA"
#: Setting 25, the focus mode in use, in MF.
MF = 1


class CameraCase:
    """One run of a camera case: its preconditions, its start state, what it measured, and the camera put back.

    ``lab`` presses the keys and reads the settings (cameralab.CameraLab). ``env`` is the open camera (envs.CameraEnv).
    """

    def __init__(self, env: Any, lab: CameraLab, shutter: int = 0) -> None:
        self.env, self.lab, self.shutter = env, lab, shutter
        self.preconditions: dict[str, str] = {}
        self.measures: list[dict[str, Any]] = []
        #: values that explain the measures and decide nothing
        self.notes: dict[str, Any] = {}
        self.records: list[dict[str, Any]] = []
        self.wrote: set[int] = set()
        self.rings = camrun.Rings(env.link, env.words)

    def require(self, name: str, ok: bool, found: object) -> None:
        """A precondition, checked before the case does anything with it.

        Raises:
            NotRun: it does not hold; the message says what was found.
        """
        if not ok:
            raise NotRun(f"{name}: {found}")
        self.preconditions[name] = str(found)

    def measure(
        self, field: str, measured: Any, expected: Any, other: bool = False
    ) -> None:
        """Keep a measured value beside the expected one; the verdict is computed from them. ``other``: it is not the
        case's behavior but something else that must not change, a result of its own."""
        kept = {"field": field, "measured": measured, "expected": expected}
        self.measures.append({**kept, "other": True} if other else kept)

    def check(self, field: str, checks: list[tuple[str, bool, str]]) -> None:
        """Measure a list of (criterion, passed, what was found) as one value; what was found goes into the notes."""
        self.notes[field] = {name: found for name, _, found in checks}
        self.measure(
            field,
            {name: ok for name, ok, _ in checks},
            {name: True for name, _, _ in checks} or {"a check": True},
        )

    @contextlib.contextmanager
    def released(self) -> Iterator[None]:
        """Close our link while a check runs the shipped command or app, which opens its own; then use the new one."""
        self.log("")
        try:
            with self.env.released():
                yield
        finally:  # also after a failure: the camera is put back over the new link
            self.lab.link = self.env.link
            self.rings = camrun.Rings(self.env.link, self.env.words)

    def ready(self) -> None:
        """Check what every case needs, and remember the camera as it is."""
        power = camrecipes.read_power(self.env.cam)
        self.require("battery level", power.level >= BATTERY, f"{power.level} %")
        self.require("battery voltage", power.ch13 >= BATTERY_RAW, f"raw {power.ch13}")
        answer = camprim.sdk_api(self.env.link, "E01")
        self.require("clock", not (why := clock_unset(answer)), why or "set")
        dial = self.lab.dial()
        self.require("no Myset on", dial not in range(53, 57), f"mode dial {dial}")
        state, _ = camrun.to_live_view(self.env.link, self.lab.wait, camrun.PACE)
        self.require(
            "live view", state == camrun.STILL_LIVE_VIEW, f"GUI state 0x{state:04X}"
        )
        self.card = self.env.card()
        if (
            HOME not in self.env.kept
        ):  # the session's first case: every case starts from here, and the session ends with
            self.start({})  # the camera as its owner left it (envs.CameraEnv.close)
            self.env.kept[HOME] = self.env.state()
        self.state = self.env.kept[HOME]
        self.shots = self.env.shutter_count()

    def start(self, values: Mapping[int, int]) -> None:
        """Put the camera in the case's start state: mode P, ``START`` and ``values``. The AF mode takes effect at a
        change of the shooting mode, so A comes first."""
        want = {**START, **values}
        self.wrote |= MODE
        self.put(want)
        if self.lab.ask("get", id=25) == want[291] and self.lab.dial() == DIALS["P"]:
            return
        self.lab.mode("A")
        self.put(want)
        self.lab.mode("P")
        self.put(want)

    def put(self, values: Mapping[int, int]) -> None:
        """Write settings, which the case may then leave changed until its end."""
        self.wrote |= set(values)
        self.lab.ask("put", values=dict(values))

    def film(self, picture_mode: int) -> str:
        """The film name that a photo in this Picture Mode (setting 111) records: the name that the ART menu shows, or
        Olympus's own text outside ART."""
        if picture_mode not in ART_TEXTS:
            return NO_FILM
        table = self.lab.word(TEXT_TABLE)
        text = self.lab.peek(self.lab.word(table + 4 * ART_TEXTS[picture_mode]), 80)
        return text.decode("utf-16-le").split("\0")[0].strip()

    def myset(self, n: int) -> dict[int, int]:
        """The settings stored in Myset n, by id."""
        values = camrestore.unpack(camrestore.read_mysets(self.env.link))
        block = 2 * (camrestore.LAST_STORED + 1)
        mine = values[block * n : block * n + camrestore.LAST_STORED + 1]
        return {i: v - (v >> 31 << 32) for i, v in enumerate(mine)}

    def log(self, event: str) -> list[dict[str, Any]]:
        """The Debug Log's records of an event since the case began."""
        self.records += self.rings.poll()
        return [r for r in self.records if r["event"] == event]

    def take(
        self,
        count: int,
        press: Callable[[], None] | None = None,
        keep: bool = False,
    ) -> list[dict[str, Any]]:
        """Press the shutter once (or do what ``press`` does) and wait until the camera has saved ``count`` files; the
        photos with their EXIF. ``keep``: they stay on the card until the case ends, for the camera to use.

        Raises:
            NotRun: the autofocus found nothing to focus on, so the camera took no photo.
        """
        before = self.env.shutter_count()
        act = press or (lambda: camrecipes.take_photo(self.env.cam))
        made: list[dict[str, Any]] = self.env.collect(self, count, act, keep)
        autofocus = self.lab.ask("get", id=25) != MF
        if press is None and autofocus and self.env.shutter_count() == before:
            raise NotRun("light: the autofocus found nothing to focus on")
        return made

    def photo(
        self,
        field: str,
        expected: list[Mapping[str, Any]],
        press: Callable[[], None] | None = None,
    ) -> None:
        """``take`` a photo for each of ``expected``, and measure the values that each must have, as one measure."""
        made = self.take(len(expected), press)
        got = [
            {k: photo.get(k) for k in want} for photo, want in zip(made, expected)
        ] + [{"more": p["name"]} for p in made[len(expected) :]]
        self.measure(field, got, [dict(e) for e in expected])
        self.notes[field] = [
            {k: v for k, v in p.items() if k in ("name", "film", "iso", "seconds")}
            for p in made
        ]

    def once(self, name: str, act: Callable[[CameraCase], Any]) -> Any:
        """What ``act`` gives. Cases that look at the same photos or the same stream share it in a session: the first one
        does it, and the others judge its result without the camera (``camera``: ``shares``). A case that runs alone does
        it itself.

        Raises:
            NotRun: it did not work for the case that did it.
        """
        kept = self.env.kept
        if name not in kept:
            kept[name] = NotRun(f"the case before it did not get its {name}")
            kept[name] = act(self)
        if isinstance(kept[name], NotRun):
            raise kept[name]
        return kept[name]

    def finish(self) -> None:
        """Measure what else changed, put the camera back, and measure that too."""
        camrun.to_live_view(self.env.link, self.lab.wait, camrun.PACE)
        self.log("")
        allowed = self.wrote | DERIVED
        now = self.env.state()
        other = {
            i: [row[:2], now["settings"][i][:2]]
            for i, row in self.state["settings"].items()
            if int(i) not in allowed and row[:2] != now["settings"][i][:2]
        }
        self.measure("other settings changed", other, {}, True)
        self.env.clear_kept_files()
        rise = self.env.shutter_count() - self.shots
        self.measure("shutter count", rise, self.shutter, True)
        errors = [
            r["args"].get("code") for r in self.records if r["event"] == "fw_error"
        ]
        stock = [e for e in errors if int(str(e), 0) in STOCK_ERRORS]
        self.measure(
            "firmware errors in the Debug Log",
            [e for e in errors if e not in stock],
            [],
            True,
        )
        self.measure("settings not put back", self.put_back(now), [], True)
        self.lab.until(lambda: self.env.card() == self.card)
        self.measure("card", self.env.card(), self.card, True)

    def put_back(self, now: dict[str, Any]) -> list[str]:
        """Give the camera its settings from before the case; what is left different. Writing what changed and one reading are
        enough for most cases: a reading takes 3 s, and the full restore reads three times and goes through the modes.
        """

        def todo(state: dict[str, Any]) -> list[camrestore.Change]:
            found = camrestore.changes(self.state, state, {})
            return [c for c in found if c.info not in DERIVED]

        if not (changed := todo(now)):
            return []
        if now["dial"] == self.state["dial"]:
            guard = self.env.link.guard
            lines = {c.line for c in changed if c.line.startswith(camrestore.ORDINARY)}
            guard.granted = frozenset(lines)  # each value is one that this camera had
            try:
                for line in sorted(lines):
                    camprim.shell(self.env.link, line)
            finally:
                guard.granted = frozenset()
            if not todo(self.env.state()):
                return []
        said = self.env.restore(self.state)
        return [x for x in said if x.startswith(camrestore.LEFT)]


def run_camera(
    check: Callable[[CameraCase], None], case: CameraCase, shares: str = ""
) -> tuple[str, str]:
    """Run a camera case; return its outcome (passed, failed or not run) and the reason when it did not pass.

    The camera is put back in every case, also when the case stops halfway. A case whose shared part (``shares``) is there
    already does not touch the camera.
    """
    reason, touches = "", shares not in case.env.kept
    try:
        if touches:
            case.ready()
    except Exception as error:
        why = str(error) if isinstance(error, NotRun) else repr(error)
        return "not run", why
    broken = False
    try:
        check(case)
    except NotRun as why_not:
        reason, broken = str(why_not), True
    except Exception as error:
        reason = f"{type(error).__name__}: {error}"
    try:
        if touches:
            case.finish()
    except Exception as error:
        reason = "; ".join(filter(None, (reason, f"at the end: {error!r}")))
    if broken:
        return "not run", reason
    ok = regression.passed({"measures": case.measures, "reason": reason})
    return "passed" if ok else "failed", reason


def camera(
    feature: str,
    *,
    seconds: int,
    shutter: int = 0,
    shares: str = "",
    uses: tuple[str, ...] = (),
    mac: bool = False,
    movie: bool = False,
    card: str = "empty",
    camera_only: tuple[str, ...] = (),
) -> Callable[[Callable[[CameraCase], None]], Any]:
    """Make a function a camera case of a feature: at most ``seconds`` long, with ``shutter`` presses of the shutter, and
    with the other features that it ``uses``. ``shares``: the name of what it shares with other cases
    (``CameraCase.once``); the seconds stand at the first of them, and the others have 0.
    """

    def make(check: Callable[[CameraCase], None]) -> Any:
        @pytest.mark.e2e
        def test(camera_case: Callable[..., None]) -> None:
            name = check.__name__.removeprefix("test_")
            camera_case(f"{feature}.{name}", check, shutter, shares)

        if mac:
            only = pytest.mark.skipif(sys.platform != "darwin", reason="a Mac only")
            test = only(test)
        named(test, check, feature)
        test.check, test.shares = check, shares
        test.seconds, test.shutter, test.card = seconds, shutter, card
        test.camera_only, test.emulated = camera_only, not (mac or movie)
        return test

    return make


class Body:
    """What a ``CameraCase`` needs of the open camera beside its keys: state, card, shutter count and photos."""

    def __init__(self, env: Any, kept: dict[str, Any] | None = None) -> None:
        """Use an open envs.CameraEnv; ``kept`` holds what the cases of the session share (``CameraCase.once``)."""
        self.env, self.link, self.cam, self.words = env, env.link, env.cam, env.words
        self.kept = {} if kept is None else kept
        #: the files that stay on the card until the case ends: (object, name, size)
        self.on_card: list[tuple[int, str, int]] = []

    @contextlib.contextmanager
    def released(self) -> Iterator[None]:
        """The camera is free for another program; its new link is ours after."""
        try:
            with self.env.released():
                yield
        finally:
            self.link, self.cam = self.env.link, self.env.cam

    def state(self) -> dict[str, Any]:
        """The settings and the Mysets now."""
        return camrestore.read(self.link, "mtp")

    def restore(self, state: dict[str, Any]) -> list[str]:
        """Put them back; one line for each that differed."""
        lines: list[str] = self.env.restore(state)
        return lines

    def card(self) -> dict[str, int]:
        """The files in the camera's list and the free bytes."""
        return {
            "files": len(camprim.object_handles(self.link)),
            "free bytes": camprim.free_bytes(self.link),
        }

    def shutter_count(self) -> int:
        """The shutter count."""
        answer = camprim.sdk_api(self.link, "l06")
        found = re.search(r"API_MAINTENANCE_RELEASE\s+0x([0-9A-Fa-f]+)", answer)
        assert found, f"no shutter count: {answer[:120]}"
        return int(found[1], 16)

    def collect(
        self,
        case: CameraCase,
        count: int,
        act: Callable[[], None],
        keep: bool = False,
    ) -> list[dict[str, Any]]:
        """Do ``act`` and wait for its files: until there are ``count`` and the camera is idle, or for ``SAVED`` s without
        a new one. A verified copy goes into the reports folder and then the file off the card, at once or, with
        ``keep``, at the case's end; each JPEG's EXIF comes back.
        """
        before = camprim.object_handles(self.link)
        act()
        new: set[int] = set()
        start = time.monotonic()
        while time.monotonic() - start < SAVED:
            case.log("")
            case.lab.wait(camrun.POLL)
            if camrun.recording(self.link):
                start = time.monotonic()
                continue
            if camrecipes.sync_objects(self.cam) != camlink.OK:
                continue
            found = camprim.object_handles(self.link) - before
            if found != new:
                new, start = found, time.monotonic()
            if len(new) >= count:
                break
        out = []
        for handle in sorted(new):
            info = camprim.object_info(self.link, handle)
            if info.folder:
                continue
            if keep:
                self.on_card.append((handle, info.name, info.size))
                out.append({"name": info.name})
                continue
            copy = self._take(handle, info.name, info.size)
            out.append({"name": info.name, "path": str(copy), **exif(copy)})
        return sorted(out, key=lambda p: str(p["name"]))

    def _take(self, handle: int, name: str, size: int) -> Path:
        """Move a file from the card into the reports folder."""
        copy = evidence_path(REPORTS / "cases", name)
        keep_and_delete(self.link, handle, size, copy)
        return copy

    def clear_kept_files(self) -> None:
        """Move the files off the card that stayed there for the case."""
        while self.on_card:
            self._take(*self.on_card.pop())

    def halves(self) -> list[bool]:
        """For the left and the right half of the camera's video page: whether it shows a picture and no flat color."""
        page = camrun.read_ram(self.link, VIDEO_PAGE, VIDEO_ROW * 480)
        out = []
        for at in (0, VIDEO_ROW // 2):
            rows = [
                page[y * VIDEO_ROW + at :][: VIDEO_ROW // 2] for y in range(120, 360, 8)
            ]
            out.append(len(set(b"".join(rows))) > 16)
        return out


#: The video page that playback draws (release-3's screen copies, stop E), and the bytes of a row of it.
VIDEO_PAGE, VIDEO_ROW = 0xBD73E000, 1440


def exif(path: Path) -> dict[str, Any]:
    """The values of a JPEG that the cases judge: ``film`` (ImageDescription), ``iso``, ``seconds`` and ``bias`` (EV)."""
    from PIL import Image

    if path.suffix.upper() != ".JPG":
        return {}
    data = Image.open(path).getexif()
    shot = data.get_ifd(0x8769)

    def number(tag: int) -> float | None:
        """A fraction as a number."""
        value = shot.get(tag)
        return None if value is None else round(float(value), 4)

    return {
        "film": str(data.get(0x010E, "")).strip(),
        "iso": shot.get(0x8827),
        "seconds": number(0x829A),
        "bias": number(0x9204),
        "taken": str(shot.get(0x9003, "")),
        "white balance": white_balance(path.read_bytes()),
    }


def white_balance(jpeg: bytes) -> list[int]:
    """The red and blue levels that the camera developed a JPEG with (Olympus's ImageProcessing tag 0x0100); empty when
    the file has none."""
    at = jpeg.find(b"OLYMPUS\0II")
    if at < 0:
        return []

    def entries(offset: int) -> dict[int, tuple[int, int]]:
        """An IFD's {tag: (count, value or offset)}; offsets count from the maker note's start."""
        rows = struct.unpack_from("<H", jpeg, at + offset)[0]
        found = [
            struct.unpack_from("<HHII", jpeg, at + offset + 2 + 12 * n)
            for n in range(rows)
        ]
        return {tag: (count, value) for tag, _, count, value in found}

    count, value = entries(entries(12)[0x2040][1]).get(0x0100, (0, 0))
    if count == 2:  # two 16-bit numbers lie in the entry itself
        return [value & 0xFFFF, value >> 16]
    return list(struct.unpack_from(f"<{count}H", jpeg, at + value))[:2]


def attempt(
    case_id: str,
    case: CameraCase,
    outcome: tuple[str, str],
    seconds: float,
    about: Mapping[str, Any],
) -> dict[str, Any]:
    """The record of one run of a camera case, for ``regression.add``; ``about`` holds the image and the code."""
    return {
        "case": case_id,
        "day": time.strftime("%Y-%m-%d %H:%M", time.gmtime()),
        **about,
        "outcome": outcome[0],
        "reason": outcome[1],
        "seconds": round(seconds, 1),
        "preconditions": case.preconditions,
        "measures": case.measures,
        "notes": case.notes,
    }
