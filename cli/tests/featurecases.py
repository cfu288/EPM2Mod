"""The test cases of the features, and how one runs in each environment. A case is one behavior of one feature: it has one
reason to fail. Its name and its sentence (the docstring's first line) say what the photographer gets.

``@case(FEATURE, on=...)`` says where a test can run, and ``when=...`` when it runs. ``--on``, ``--when`` and ``--feature``
select by them (conftest.py).

- COMPUTER: our code with a made-up camera. A test without the decorator runs there too.
- EMULATOR: the firmware in the emulator, from several start settings (fanout.py). The test is a function of (lab, profile)
  and its set-up is ``given``. With ``tool`` it judges lines of a boot lab in ``gen/``, for what the emulator's keys cannot
  reach.
- CAMERA: over the cable. A test for the camera alone is a function of its ``CameraCase``.

What else changed beside the behavior is a second result of the case: in the emulator what differs from the last release
(``something_else``), on the camera a setting, a file or an error that the case did not put back (``CameraCase.finish``).
"""

from __future__ import annotations

import contextlib
import dataclasses
import itertools
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

import fanout
import webcamlab
from cameralab import CameraLab
from envs import (
    REPORTS,
    ROOT,
    STOCK_ERRORS,
    clock_unset,
)
from fanout import Profile
from featurelab import Lab, event_words, serve

import emuenv  # type: ignore[import-not-found]  # featurelab puts emulator/ on the path

from epm2mod import (
    camempty,
    camprim,
    camrecipes,
    camrestore,
    camrun,
    camscript,
    macptp,
    scriptlab,
    testcases,
)
from epm2mod.camera import Camera
from epm2mod.cammenu import DIALS
from epm2mod.paths import RepoPaths
from epm2mod.pipeline import build_image, load_specs
from epm2mod.stock import read_stock
from epm2mod.testcases import CAMERA, COMPUTER, EMULATOR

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
{end}"""
#: The camera scripts, by the kind of card: what each does after ``SCRIPT``'s step. Movie mode: from P.
SCRIPTS = {
    "script": "",
    "unstamped script": "",
    "script into movie mode": """
step "Movie mode, on the mode screen"
  key MENU LEFT OK
  wait 1
""",
    "script into playback": """
step "Playback"
  camera-only "playback: the lab needs its stand-in for the pictures"
  shell ui key skey 135 0
  shell ui key skey 135 1
  wait 2
""",
}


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


#: The least that a movie file has: its type, and no frames.
MOVIE = b"\0\0\0\x14ftypqt  \0\0\0\0qt  " + b"\0\0\0\x08mdat\0\0\0\x08moov"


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
        self.build, self.words = build, event_words(build)
        self.folder = folder
        folder.mkdir(exist_ok=True)
        self.image = folder / "image.BIN"
        self.image.write_bytes(applied.image)
        self.writer = Lab(self.image)
        self.stock = self.writer.table()
        # the English texts, which the checks name menu rows by, with the build's own
        self.state(Profile("english", {1009: [1]}))
        self._server: subprocess.Popen[str] | None = None
        state = str(folder / "state.json")
        with Lab(self.image, server=self.server(), state=state) as lab:
            self.texts: list[str] = lab.ask("texts")
        self._cards: dict[str, Path] = {}

    def server(self) -> subprocess.Popen[str]:
        """The lab server that the runs share: half of a short run went into the start of a new one, whose compiled code
        is slow at first. Each run starts a new camera in it."""
        if self._server is None:
            self._server = serve()
        return self._server

    def drop_server(self) -> None:
        """End the shared lab server; the next run starts another."""
        if self._server is not None:
            self._server.kill()
            self._server.communicate()
            self._server = None

    def card(self, kind: str) -> Path:
        """A card of a kind: empty, looks (a look pack) or damaged looks, raw (one RAW), raws (two), raws and a
        movie (the newest file), or a camera script (``SCRIPTS``)."""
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
        if kind in SCRIPTS:
            # compiled and stamped only: `epm2mod script stage` also checks it in the emulator, for minutes
            paths = RepoPaths(ROOT)
            tables = json.loads(paths.location("script_tables").read_text())
            form = camscript.Format.load(tables)
            seed = scriptlab.stamp_seed(paths, paths.build(self.build), not STANDARD)
            test = camscript.parse(
                SCRIPT.format(build=self.build, end=SCRIPTS[kind]), form
            )
            data, _ = camscript.compile_test(test, seed, form)
            if (
                kind == "unstamped script"
            ):  # as one that was checked for another firmware
                data = data[:-1] + bytes([data[-1] ^ 1])
            (card / scriptlab.SCRIPT_FILE).write_bytes(data)
        raw = ROOT / "emulator" / "testraw" / "PB130001.ORF"
        photos = card / "DCIM" / "100OLYMP"
        if kind.startswith("raw"):
            photos.mkdir(parents=True)
            shutil.copy(raw, photos)
        if kind.startswith("raws"):
            shutil.copy(raw, photos / "PB130002.ORF")
        if kind == "raws and a movie":
            (photos / "PB130003.MOV").write_bytes(MOVIE)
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
        """Start the camera from the profile, do the set-up, run the check, and read the state it leaves. After a run that
        did not pass, the next one gets a new lab server."""
        got = None
        try:
            got = self._run(check, profile, card, given)
            return got
        finally:
            if got is None or got.state != "passed":
                self.drop_server()

    def _run(
        self, check: Check, profile: Profile, card: str, given: Check | None
    ) -> Outcome:
        """``run`` on the shared lab server."""
        start: dict[str, Any] = {
            "state": self.state(profile),
            "card": str(self.card(card)) if profile.card else None,
            **({} if profile.clock else {"rtc": None}),
        }
        with Lab(
            self.image, self.texts, server=self.server(), settled=True, **start
        ) as lab:
            lab.words = self.words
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
        """End the labs."""
        self.drop_server()
        self.writer.__exit__(None, None, None)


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
    new, old = testcases.specs(ROOT, build), testcases.specs(ROOT, against)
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


def case(
    feature: str,
    sentence: str = "",
    *,
    on: str | tuple[str, ...] = COMPUTER,
    when: str = "",
    given: Check | None = None,
    starts: Callable[[Profile], bool] = lambda _: True,
    card: str = "empty",
    only_alone: bool = False,
    new: bool = False,
    tool: str = "",
    lines: tuple[str, ...] = (),
    needs: tuple[str, ...] = (),
    seconds: int = 0,
    shutter: int = 0,
    shares: str = "",
    uses: tuple[str, ...] = (),
    covers: Sequence[str] = (),
    mac: bool = False,
    cable: bool = False,
    movie: bool = False,
    camera_only: tuple[str, ...] = (),
    not_on_camera: str = "",
) -> Callable[[Callable[..., Any]], Any]:
    """Make a test function a case of a feature: one behavior, which its ``sentence`` (else the docstring) says.

    Args:
        on: where it can run: ``COMPUTER``, ``EMULATOR``, ``CAMERA`` or some of them. On the computer the function stays
            an ordinary test. One that can run in the emulator takes (lab, profile), and on the camera it gets the camera's
            ``lab``: its set-up must then work there without writing memory. One for the camera alone takes the ``CameraCase``.
        when: ``SOAK``, ``SLOW`` or ``PERSON`` (it needs one):
            it runs only when ``--when`` names that. ``CARD``: it must pass for a release too, a card script runs it with
            the cable out, and it takes the ``CardRun`` (cardrun.py).
        given: the set-up; when it breaks, the case did not run.
        starts: which start settings it takes (fanout.py).
        card: the kind of card (``Bench.card``).
        only_alone: it runs only from the settings that features.json gives it: a known fault (``known``), which must
            fail until it is fixed, or a start that the combinations leave out (``alone``), which must pass.
        new: the last release has no such behavior, so there is nothing to compare what else changed with.
        tool: the function runs the boot lab ``gen/TOOL/lab.mjs`` on its ``Bench``, once for all its cases, and returns
            its lines (``PASS TEXT`` or ``FAIL TEXT``).
        lines: the texts with which the lines start that the case judges.
        needs: as ``lines``, for its set-up: when one of them fails, the case did not run.
        seconds: what it may take on the camera; 0 when it shares the work of another case.
        shutter: how many times it presses the shutter on the camera.
        shares: the name of what it shares with other camera cases (``CameraCase.once``).
        uses: the other features it needs on the camera.
        covers: the ids of the transitions in the feature's state chart that it checks, in order. It is for the reader:
            nothing that runs or counts follows it.
        mac: it runs on a Mac only.
        cable: it looks at the USB link itself, so it has no rehearsal in the emulator.
        movie: it records a movie, which the emulator cannot.
        camera_only: the measures that the emulator cannot give (tests/integration/test_camera_cases.py).
        not_on_camera: why a case of the emulator cannot run on the camera. A release runs every other case on both.
    """
    where = (on,) if isinstance(on, str) else on
    if (EMULATOR in where and CAMERA not in where) != bool(not_on_camera):
        raise ValueError(
            "a case of the emulator runs on the camera too, or says why not (not_on_camera)"
        )

    def make(check: Callable[..., Any]) -> Any:
        name = check.__name__.removeprefix("test_")
        said = sentence or (check.__doc__ or "").strip().split("\n\n")[0]
        marks = [pytest.mark.case(feature, said)]
        if (
            tool or EMULATOR not in where
        ):  # else each of its start settings says where it is
            marks.append(pytest.mark.on(*where))
        if when:
            marks.append(pytest.mark.when(when))
        test: Any = check
        if tool:

            @pytest.mark.xdist_group(tool)
            def test(request: pytest.FixtureRequest) -> None:
                _judge_lines(request, check, tool, lines, needs)

        elif EMULATOR in where:
            params = [] if only_alone else _params(feature, name, starts)
            params += _alone(feature, name)
            if CAMERA in where:
                assert starts(
                    ON_CAMERA
                ), f"{name}: not from the camera's start settings"
                params.append(
                    pytest.param(ON_CAMERA, id=CAMERA, marks=pytest.mark.on(CAMERA))
                )

            @pytest.mark.parametrize("profile", params)
            def test(request: pytest.FixtureRequest, profile: Profile) -> None:
                if profile is ON_CAMERA:
                    run = request.getfixturevalue("camera_case")
                    run(f"{feature}.{name}", test.check, shutter, shares)
                else:
                    _judge(
                        request, check, profile, f"{feature}.{name}", card, given, new
                    )

        elif CAMERA in where:

            def test(camera_case: Callable[..., None]) -> None:
                camera_case(f"{feature}.{name}", check, shutter, shares)

        if test is not check:
            test.__name__, test.__doc__ = check.__name__, check.__doc__
            test.__module__ = check.__module__
        if CAMERA in where:
            both = EMULATOR in where
            test.check = (
                on_the_camera(f"{feature}.{name}", check, given) if both else check
            )
            test.id = f"{feature}.{name}"
            test.shares, test.shutter, test.card = shares, shutter, card
            test.seconds, test.camera_only = seconds, camera_only
            test.emulated = not (mac or cable or movie)
        if mac:
            only = sys.platform != "darwin"
            marks.append(pytest.mark.skipif(only, reason="a Mac only"))
        for mark in marks:
            test = mark(test)
        return test

    return make


def _params(feature: str, name: str, starts: Callable[[Profile], bool]) -> list[Any]:
    """The start settings of a case, each with the ``--starts`` that takes it."""
    found = [p for p in [*fanout.named(), *fanout.generated(feature)] if starts(p)]
    kinds = {p.name: "few" for p in found[:FEW]}
    first = [p.name for p in found if p.name == QUICK] or [*kinds][:1]
    kinds |= {name: "one" for name in first}
    return [
        pytest.param(
            p,
            id=p.name,
            marks=[
                pytest.mark.on(EMULATOR),
                pytest.mark.starts(kinds.get(p.name, "all")),
            ],
        )
        for p in found
    ]


def _alone(feature: str, name: str) -> list[Any]:
    """The starts of a case that run alone, each from its own settings; one of a known fault must fail."""
    about = fanout.FEATURES[feature]
    return [
        pytest.param(
            fanout.of_levels(start, own["levels"]),
            id=start,
            marks=[
                pytest.mark.on(EMULATOR),
                pytest.mark.starts("few"),
                *([pytest.mark.xfail(reason=own["why"], strict=True)] if fault else []),
            ],
        )
        for fault, key in ((True, "known"), (False, "alone"))
        for start, own in about.get(key, {}).items()
        if own["check"] == name
    ]


def _judge(
    request: pytest.FixtureRequest,
    check: Check,
    profile: Profile,
    name: str,
    card: str,
    given: Check | None,
    new: bool,
) -> None:
    """Run a case in the emulator and judge its behavior; then what else changed, against the last release, which is
    reported by itself (``something_else``)."""
    base = request.config.getoption("write_baseline")
    keep = request.node.user_properties
    if STANDARD and name.startswith("Disable IBIS."):
        pytest.skip("the standard image does not have Disable IBIS")
    if new and base:
        pytest.skip("the last release does not have this")
    bench: Bench = request.getfixturevalue("bench")
    got = bench.run(check, profile, card, given)
    keep += [("measured", line) for line in got.measured]
    if got.state == "not run":
        pytest.fail(f"not run: {got.why}", pytrace=False)
    if got.state == "failed":
        pytest.fail(got.why + shrunk(bench, check, profile, card, given), pytrace=False)
    if base:
        keep.append(("baseline", json.dumps([got.measured, got.end])))
        return
    other = [] if new else something_else(name, profile.name, bench.build, got)
    keep.append(("something else", "; ".join(other)))
    if other:
        pytest.fail("something else changed: " + "; ".join(other), pytrace=False)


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


def _judge_lines(
    request: pytest.FixtureRequest,
    check: Callable[[Bench], list[str]],
    tool: str,
    ids: tuple[str, ...],
    needs: tuple[str, ...],
) -> None:
    """Judge a case by lines of its boot lab, which runs once for all its cases."""
    bench: Bench = request.getfixturevalue("bench")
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
            pytest.fail(f"not run: no {name}: {_LINES[key][-1:]}", pytrace=False)
        return hits

    broken = [x for n in needs for x in found(n) if x.startswith("FAIL")]
    if broken:
        pytest.fail(f"not run: {broken[0][:300]}", pytrace=False)
    judged = [x for n in ids for x in found(n)]
    request.node.user_properties += [("measured", line[:200]) for line in judged]
    wrong = [x for x in judged if x.startswith("FAIL")]
    assert not wrong, "\n".join(wrong)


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
            "OM_EMU_DIR": emuenv.require_om_emu(),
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


# ---- on the camera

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
#: these is no change that the user sees (data/cam/restore.tsv, docs/reference/camera-shell.md). 696 is the number of Live Bulb
#: pictures, from the ISO: 24 at 200, 14 at 800 (V: 0x7E7045F4, table 0x7E826B94).
DERIVED = frozenset({25, 57, 78, 82, 448, 488, 564, 667, 676, 692, 696, 1034})
#: The name of the state that every camera case of a session starts from and leaves (``CameraCase.ready``), beside what the
#: cases share.
HOME = "the state between the cases"
#: What a change of the shooting mode changes: the aperture, the shutter time, the mode's own settings, and the flash mode in
#: use (16, and 540, which the flash code reads beside it; 542 in SCN, V lab 2026-12-29). From S, 16 and 540 change in P alone, only their current value,
#: and come back with S (camera and lab, 2026-12-25).
MODE = frozenset({3, 4, 16, 24, 26, 43, 108, 540, 542})
#: At this battery level (percent) or a lower one no case starts. The firmware knows only 100, 75, 50 and 1. It refuses a
#: photo and a movie at 1, and in run 072 (2026-12-25, a real battery) the camera left USB at 50. A raw floor of 118 stood
#: here until 2026-12-26. It read A/D channel 13, which is a temperature (``pwr tmp``), and not channel 4, the battery
#: (``pwr vbat``), so it guarded nothing.
BATTERY = 50
#: The file that camera cases write into the card's root: a camera script's place, which no photographer uses, and its
#: bytes, by which it is known (envs.CameraEnv.clear).
WRITTEN = ("EPM2CMD.BIN", b"".join(n.to_bytes(4, "big") for n in range(1000)))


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
        self.counted = 0  #: the shots before a restart
        #: whether the case ends in the change to the USB screen that ``screen_change`` describes
        self.leaves_for_usb_screen = False
        self.preconditions: dict[str, str] = {}
        self.measures: list[dict[str, Any]] = []
        #: values that explain the measures and decide nothing
        self.notes: dict[str, Any] = {}
        self.records: list[dict[str, Any]] = []
        self.wrote: set[int] = set()
        #: the settings to put back at its end; None while it has written nothing
        self.state: dict[str, Any] | None = None
        self.changed_mode = False
        #: the state from which nothing else may change, when it is another one than ``state``
        self.after_set_up: dict[str, Any] | None = None
        self.rings = camrun.Rings(env.link, env.words)
        self.lab.words = env.words
        #: the case's own ways back, such as out of a Myset: ``finish`` takes them, also when the case failed
        self.ways_back: list[Callable[[], None]] = []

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
            self.lab.cam.link = self.env.link
            if (
                self.env.link is not None
            ):  # else it did not come back, or another one did
                self.rings = camrun.Rings(self.env.link, self.env.words)

    def ready(self) -> None:
        """Check what every case needs, and remember the camera as it is."""
        power = camrecipes.read_power(self.env.cam)
        self.require("battery level", power.level > BATTERY, f"{power.level} %")
        self.health("start")
        answer = camprim.sdk_api(self.env.link, "E01")
        self.require("clock", not (why := clock_unset(answer)), why or "set")
        dial = self.lab.dial()
        self.require("no Myset on", dial not in range(53, 57), f"mode dial {dial}")
        state, _ = camrun.to_live_view(self.env.link, self.lab.wait, camrun.PACE)
        self.require(
            "live view", state == camrun.STILL_LIVE_VIEW, f"GUI state 0x{state:04X}"
        )
        self.card, self.shots = self.env.card(), self.env.shutter_count(self.env.link)
        self.env.begin()
        if (
            HOME not in self.env.kept
        ):  # the session's first case: every case starts from here, and the session ends with
            self.state = self.env.state()  # until the start state is whole
            self.start({})  # the camera as its owner left it (envs.CameraEnv.close)
            self.env.kept[HOME] = self.env.state()
        self.state = self.env.kept[HOME]

    def keep_screen(self) -> None:
        """Save what the camera's screen shows, for a case that fails. It can show the room, so it stays out of git. A
        screenshot that cannot be taken changes no result."""
        try:
            self.notes["the screen when it failed"] = self.env.screenshot(self.lab)
        except Exception as error:
            self.notes["the screen when it failed"] = f"no screenshot: {error}"

    def health(self, when: str) -> None:
        """Note the camera's memory, temperatures, backlight and battery, for the test report."""
        found = dataclasses.asdict(self.lab.health())
        for name, value in found.items():
            if value is not None:  # an answer that cannot be read fails no case
                self.notes.setdefault(name, {})[when] = value

    def start(self, values: Mapping[int, int]) -> None:
        """Put the camera in the case's start state: mode P, ``START`` and ``values``. The AF mode takes effect at a
        change of the shooting mode, so A comes first."""
        want = {**START, **values}
        self.changed_mode = True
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
        # what follows the name's end may be no text at all, so decode only the name
        units = [text[i : i + 2] for i in range(0, len(text), 2)]
        name = itertools.takewhile(lambda unit: unit != b"\0\0", units)
        return b"".join(name).decode("utf-16-le").strip()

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
        press: Callable[[], object] | None = None,
        keep: bool = False,
        kinds: Sequence[str] = (),
    ) -> list[dict[str, Any]]:
        """Press the shutter once (or do what ``press`` does) and wait until the camera has saved ``count`` shots; each with
        the EXIF of its JPEG. ``keep``: they stay on the card until the case ends, for the camera to use. ``kinds``: the
        files of each, when they do not follow the image quality.

        Raises:
            NotRun: the autofocus found nothing to focus on, so the camera took no photo.
        """
        before = self.env.shutter_count(self.env.link)
        act = press or (lambda: camrecipes.take_photo(self.env.cam))
        made: list[dict[str, Any]] = self.env.collect(self, count, act, keep, kinds)
        autofocus = self.lab.ask("get", id=25) != MF
        if (
            press is None
            and autofocus
            and self.env.shutter_count(self.env.link) == before
        ):
            raise NotRun("light: the autofocus found nothing to focus on")
        return made

    def photo(
        self,
        field: str,
        expected: list[Mapping[str, Any]],
        press: Callable[[], object] | None = None,
        kinds: Sequence[str] = (),
    ) -> None:
        """``take`` a photo for each of ``expected``, and measure the values that each must have, as one measure."""
        made = self.take(len(expected), press, kinds=kinds)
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
        """Measure what else changed, put the camera back, and measure that too, whatever breaks on the way."""
        now: dict[str, Any] = {}
        try:
            for way in (lambda: None, *reversed(self.ways_back)):
                camrun.to_live_view(self.env.link, self.lab.wait, camrun.PACE)
                way()
            self.health("end")
            self.log("")
            now = self.env.state()
            self.rest(now)
        finally:
            try:
                left = self.put_back(now or self.env.state())
                self.measure(NOT_BACK[0], left, [], True)
                state, _ = camrun.to_live_view(
                    self.env.link, self.lab.wait, camrun.PACE
                )
                live_view = hex(camrun.STILL_LIVE_VIEW)
                self.measure(NOT_BACK[3], hex(state), live_view, True)
            finally:
                self.notes["taken off the card at the end"], stay = self.env.clear()
                self.measure(NOT_BACK[1], stay, [], True)
                self.lab.until(lambda: self.env.card() == self.card)
                self.measure(NOT_BACK[2], self.env.card(), self.card, True)
                if not stay:
                    self.env.end()

    def restarts(self, before: Any, restart: Callable[[], Any]) -> None:
        """Do ``restart``, which answers the new link, and count the shots on both sides of it. ``before``: the link until
        then. ``file reboot`` leaves out the power-off save, and ``prm psave 8`` saves the settings only: the count (0x8344,
        in the EEROM bank) goes back to its last saved value."""
        self.counted += self.env.shutter_count(before) - self.shots
        self.shots = 0  # a camera that stays away gives no count, and a whole count as the rise fails the case
        self.shots = self.env.shutter_count(restart())

    def rest(self, now: dict[str, Any]) -> None:
        """Measure what else changed: the settings that the case did not write, the shutter count, and errors."""
        allowed = self.wrote | DERIVED | (MODE if self.changed_mode else set())
        was = self.after_set_up or self.state
        assert was is not None
        other = {
            i: [row[:2], now["settings"][i][:2]]
            for i, row in was["settings"].items()
            if int(i) not in allowed
            and row[:2] != now["settings"][i][:2]
            and not self.lab.replaced_all  # as CameraLab.mode says
        }
        self.measure("other settings changed", other, {}, True)
        rise = self.counted + self.env.shutter_count(self.env.link) - self.shots
        self.measure("shutter count", rise, self.shutter, True)
        stock_change = screen_change(self.records) if self.leaves_for_usb_screen else []
        errors = [
            r["args"].get("code")
            for r in self.records
            if r["event"] == "fw_error" and r not in stock_change
        ]
        stock = [e for e in errors if int(str(e), 0) in STOCK_ERRORS]
        self.measure(
            "firmware errors in the Debug Log",
            [e for e in errors if e not in stock],
            [],
            True,
        )

    def put_back(self, now: dict[str, Any]) -> list[str]:
        """Give the camera its settings from before the case; what is left different. Writing what changed and one reading are
        enough for most cases: a reading takes 3 s, and the full restore reads three times and goes through the modes.
        """

        home = self.state
        assert home is not None

        def todo(state: dict[str, Any]) -> list[camrestore.Change]:
            found = camrestore.changes(home, state, {})
            return [c for c in found if c.info not in DERIVED]

        if not (changed := todo(now)):
            return []
        if now["dial"] == home["dial"]:
            guard = self.env.link.guard
            lines = [c.line for c in changed if camrestore.ORDINARY.match(c.line)]
            guard.granted = frozenset(lines)  # each value is one that this camera had
            try:
                for line in lines:  # a Myset's flag comes after its values
                    camprim.shell(self.env.link, line)
            finally:
                guard.granted = frozenset()
            # the camera's own copies for other shooting modes (mcon) stay as they are, as in envs.differs. Not the aperture
            # and the shutter time: the user finds those in the other modes, and the full restore writes them there
            rest = todo(self.env.state())
            own = camrestore.OWN_MODES
            if all(c.line.startswith("mcon ") and c.info not in own for c in rest):
                return []
        said = self.env.restore(home)
        return [x for x in said if x.startswith(camrestore.LEFT)]


def run_camera(
    check: Callable[[CameraCase], None], case: CameraCase, shares: str = ""
) -> tuple[str, str]:
    """Run a camera case; return its outcome (passed, failed or not run) and the reason when it did not pass.

    The camera is put back in every case that wrote something, also when the case stops halfway. When that fails, the case
    failed, whatever it was before. A case whose shared part (``shares``) is there already does not touch the camera.
    """
    reason, began, stopped, broken = "", False, False, False
    try:
        if shares not in case.env.kept:
            case.ready()
        began = True
        check(case)
    except NotRun as why_not:
        reason, stopped = str(why_not), True
    except Exception as error:
        reason, stopped = f"{type(error).__name__}: {error}", not began
    wrong = [m for m in case.measures if m["measured"] != m["expected"]]
    if began and case.state is not None and (wrong or reason) and not stopped:
        case.keep_screen()
    try:
        if case.state is not None:
            case.finish()
    except Exception as error:
        reason = "; ".join(filter(None, (reason, f"at the end: {error!r}")))
        broken = True
    if stopped and not broken and not not_put_back(case.measures):
        return "not run", reason
    ok = testcases.passed({"measures": case.measures, "reason": reason})
    return "passed" if ok else "failed", reason


#: The measures of a camera that is not as it was before the case. No other case may run on it.
NOT_BACK = (
    "settings not put back",
    "files left on the card",
    "card",
    "screen at the end",
)


def not_put_back(measures: list[dict[str, Any]]) -> list[str]:
    """What a case left changed on the camera, one line each."""
    return [
        f"{m['field']}: {m['measured']}, was {m['expected']}"
        for m in measures
        if m["field"] in NOT_BACK and m["measured"] != m["expected"]
    ]


#: The start settings of a case for both environments on the camera: ``CameraCase.start`` makes them.
ON_CAMERA = Profile(CAMERA)


def on_the_camera(
    name: str, check: Check, given: Check | None
) -> Callable[[CameraCase], None]:
    """A case of the emulator as one of the camera: the same set-up and body, with the camera's ``lab``.

    What the case may change is what it changed in the emulator on the last release. All else that changes is something
    else (``CameraCase.finish``).
    """

    def run(c: CameraCase) -> None:
        c.start({})
        c.lab.replaced_all = False
        try:
            if given is not None:
                given(c.lab, ON_CAMERA)
            c.after_set_up = c.env.state()
        except Exception as error:
            raise NotRun(f"set-up: {error}") from error
        for start in baseline()["cases"].get(name, {}).values():
            c.wrote |= {int(i) for i in start["end"]["settings"]}
        try:
            check(c.lab, ON_CAMERA)
        finally:
            c.notes["measured"] = c.lab.measured

    return run


class Body:
    """What a ``CameraCase`` needs of the open camera beside its keys: state, card, shutter count and photos."""

    def __init__(self, env: Any, kept: dict[str, Any] | None = None) -> None:
        """Use an open envs.CameraEnv; ``kept`` holds what the cases of the session share (``CameraCase.once``)."""
        self.env, self.link, self.cam, self.words = env, env.link, env.cam, env.words
        self.kept = {} if kept is None else kept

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

    def begin(self) -> None:
        """A new file on the card is the case's from now on, until ``end``."""
        self.env.begin()

    def write_card_file(self, name: str, data: bytes) -> None:
        """Write a file into the card's root, which ``clear`` removes."""
        self.env.write_card_file(name, data)

    def screenshot(self, camera: Camera) -> str:
        """Save the camera's screen beside the other files of the cases; its name. None while a firmware is installed."""
        if self.env.installs:
            return "no screenshot: a firmware update"
        picture = camera.screenshot()
        folder = REPORTS / "cases"
        folder.mkdir(parents=True, exist_ok=True)
        name = time.strftime("screen-%Y%m%d-%H%M%S.png", time.gmtime())
        picture.save(folder / name)
        return name

    def expect(self, shots: int, kinds: Sequence[str] = ()) -> None:
        """The case makes this many shots or movies now, by another way than ``collect``."""
        self.env.expect(shots, kinds)

    def move(self, new: dict[int, tuple[str, int]]) -> dict[str, Path]:
        """Move the case's own photos and movies, object -> (name, size), into the reports folder."""
        moved: dict[str, Path] = self.env.move(new)
        return moved

    def clear(self) -> tuple[list[str], list[str]]:
        """Take the case's files off the card: (the names taken, those that stay)."""
        found: tuple[list[str], list[str]] = self.env.clear()
        return found

    def end(self) -> None:
        """Nothing of the case is on the card."""
        self.env.end()

    def root(self) -> list[str]:
        """The names of the files in the card's root."""
        names: list[str] = self.env.camera.root_files()
        return names

    def found(self) -> dict[str, Any]:
        """The state in which the session found the camera."""
        state: dict[str, Any] = self.env.start_state
        return state

    def back(self) -> list[str]:
        """Put the camera back as the session found it; what did not go back."""
        left: list[str] = self.env.back()
        return left

    def names(self) -> list[str]:
        """The names of the photos and movies on the card, also of the empty movies that the camera's list leaves out."""
        listed = [name for name, _ in self.env.files().values()]
        return listed + [m[0] for m in webcamlab.empty_movies(self.link)]

    def card(self) -> dict[str, int]:
        """The files in the camera's list and the free bytes. The next webcam session deletes the empty movies of an earlier
        one, so they do not count."""
        webcam = {m[0] for m in camempty.noted(macptp.JOURNAL, self.env.serial)}
        return {
            "files": sum(
                bool(size) or name not in webcam
                for name, size in self.env.files().values()
            ),
            "free bytes": camprim.free_bytes(self.link),
        }

    def shutter_count(self, link: Any) -> int:
        """The shutter count."""
        return Camera(camrecipes.Cam(link)).shutter_count()

    def collect(
        self,
        case: CameraCase,
        count: int,
        act: Callable[[], object],
        keep: bool = False,
        kinds: Sequence[str] = (),
    ) -> list[dict[str, Any]]:
        """Do ``act`` and wait for its files: until ``count`` shots are whole and the camera is idle, or for ``SAVED`` s
        without a new file. A verified copy goes into the reports folder and then the file off the card, at once or, with
        ``keep``, at the case's end. Each shot comes back once, with its JPEG's EXIF when it has one.

        Raises:
            AssertionError: there are more shots than ``count`` or fewer, so one may be the owner's: none was removed.
        """

        def shoot() -> int:
            """Do ``act``; the number of files to come."""
            self.env.expect(count, kinds)
            files_to_come: int = count * len(self.env.made["kinds"])
            act()
            return files_to_come

        new = case.lab.new_files(shoot, meanwhile=lambda: case.log(""))
        files = {f.handle: (f.name, f.size) for f in new}
        if keep:
            self.env.own(files)
            handles = {n: h for h, (n, _) in files.items()}
            # one piece of the file is enough: its time is in the first 4 KB
            return [
                {
                    "name": n,
                    "taken": taken(camprim.read_object(self.link, handles[n], 1)),
                }
                for n in one_a_shot(handles)
            ]
        moved = self.move(files)
        return [
            {"name": n, "path": str(moved[n]), **exif(moved[n])}
            for n in one_a_shot(moved)
        ]


#: Olympus's live view task writes these when a stop (0x7E599C38) or a start (0x7E5998AC) comes in the wrong state, and
#: does nothing else; both functions are stock 1.6's.
STOP_REFUSED, START_REFUSED = 0x25000A24, 0x25000A23


def screen_change(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The two errors of one way: with the cable in, the end of an interval sequence goes to the USB screen, which stops a
    live view that has ended (at most 1 s after ``iv_end``), and our live 1 then starts it from there (at most 0.5 s after).
    One of each at most; an error at any other time is not one of them."""

    def near(event: str, first: int, last: int, **args: Any) -> bool:
        """Whether this event came from ``first`` to ``last`` us after the error."""
        return any(
            r["event"] == event
            and first <= r["time_us"] - at <= last
            and args.items() <= {**r["args"], **r["args"].get("what", {})}.items()
            for r in records
            if isinstance(r["args"].get("what", {}), dict)
        )

    found: list[dict[str, Any]] = []
    for r in sorted(records, key=lambda r: int(r["time_us"])):
        if r["event"] != "fw_error" or len(found) == 2:
            continue
        at, code = r["time_us"], int(str(r["args"].get("code")), 0)
        if not found:
            to_usb = near("usb_lcd", 0, 500_000, gui="0x6005")
            stop = code == STOP_REFUSED and near("iv_end", -1_000_000, 0) and to_usb
            found += [r] if stop else []
        elif code == START_REFUSED and near("usb_live_start", -500_000, 0, parameter=1):
            found.append(r)
    return found


def one_a_shot(names: Iterable[str]) -> list[str]:
    """One file of each shot, its JPEG when it has one: the files of a shot differ only in their ending."""
    return list(
        {n.rpartition(".")[0]: n for n in sorted(names, reverse=True)}.values()
    )[::-1]


def taken(head: bytes) -> str:
    """The time of the shot (DateTimeOriginal, to the second) from the first bytes of a RAW or a JPEG, "" without one."""
    found = re.search(rb"(\d{4}:\d\d:\d\d \d\d:\d\d:\d\d)\0", head)
    return found[1].decode() if found else ""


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
    """The record of one run of a camera case, for ``testcases.add``; ``about`` holds the image and the code."""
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
