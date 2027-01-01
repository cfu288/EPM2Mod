"""Whether a camera case's result counts (epm2mod.testcases), and what code a case depends on (epm2mod.codedeps)."""

from __future__ import annotations

import functools
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import cardexample
import pytest

import support

from epm2mod import codedeps, stock, testcases
from epm2mod.errors import UnavailableError
from epm2mod.paths import RepoPaths
from epm2mod.testcases import Case

CASE = Case("mysets", "fn", "Fn loads my Myset.", ("camera",), "release", 30, "", ("film simulations",), (), Path("x.py"))
SPECS = {"myset": "1", "snap": "1", "menu": "1"}
ROOT = Path(__file__).resolve().parents[3]
HAVE_STOCK = stock.stock_path(RepoPaths(ROOT), stock.EPM2_V16).is_file()
OWNERS = {"myset": "mysets", "snap": "snap focus", "log": "Debug Log"}
CODE = {"a.py:f": "1"}


def attempt(ok: bool = True, **changes: Any) -> dict[str, Any]:
    """One run of ``CASE``."""
    return {
        "case": CASE.id,
        "day": "2026-12-25 10:00",
        "build": "b1",
        "specs": SPECS,
        "code": CODE,
        "reason": "",
        "seconds": 20.0,
        "preconditions": {"clock": "set"},
        "measures": [{"field": "dial", "measured": 53 if ok else 1, "expected": 53}],
        **changes,
    }


def judged(
    tmp_path: Path, *attempts: dict[str, Any], fixes: Any = None, specs: Any = SPECS, code: Any = CODE, known: Any = lambda a: True
) -> tuple[str, str]:
    """The case's state after these runs. ``fixes`` explains the first one."""
    for a in attempts:
        file = testcases.add(tmp_path, a)
    doc = json.loads(file.read_text())
    if fixes:
        doc["fixes"] = {doc["attempts"][0]["sha256"]: fixes}
    return testcases.state(CASE, doc, specs, code, OWNERS, known)


def test_a_pass_counts(tmp_path: Path) -> None:
    assert judged(tmp_path, attempt())[0] == "passed"


def test_a_case_that_never_ran_is_due(tmp_path: Path) -> None:
    assert testcases.state(CASE, testcases.load(tmp_path, CASE.id), SPECS, CODE, OWNERS, lambda a: True)[0] == "due"


@pytest.mark.parametrize(
    ("specs", "state"),
    [
        ({**SPECS, "snap": "2"}, "passed"),  # another feature's
        ({**SPECS, "myset": "2"}, "due"),
        ({**SPECS, "menu": "2"}, "due"),  # no feature's own: in doubt, due
        ({**SPECS, "log": "1"}, "due"),  # every camera case reads the log
        ({"snap": "1", "menu": "1"}, "due"),
    ],
)
def test_another_image(tmp_path: Path, specs: dict[str, str], state: str) -> None:
    assert judged(tmp_path, attempt(), specs=specs)[0] == state


def test_changed_code_makes_it_due_and_is_named(tmp_path: Path) -> None:
    state, why = judged(tmp_path, attempt(), code={"a.py:f": "2"})
    assert state == "due" and "a.py:f" in why


def test_the_definitions_of_the_events(tmp_path: Path) -> None:
    """A new event leaves a result valid; a changed or a removed one does not, nor does a version that git does not have, nor
    a change of another file."""
    file = tmp_path / testcases.EVENTS
    file.parent.mkdir(parents=True)

    def git(*args: str) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=tmp_path, check=True, capture_output=True)

    def used() -> dict[str, str]:
        return {testcases.EVENTS: testcases._one_hash([f"{testcases.EVENTS} {codedeps.digest_of(file.read_bytes())}"])}

    def judge(now: dict[str, Any], **more: str) -> str:
        file.write_text(json.dumps(now))
        testcases.events_kept.cache_clear()
        same = functools.partial(testcases.events_kept, tmp_path)
        return testcases.state(CASE, doc, SPECS, used() | more, OWNERS, lambda a: True, same)[0]

    old = {"play-1": {"id": 1, "doc": "Play"}, "stop-1": {"id": 2}}
    file.write_text(json.dumps(old))
    git("init", "-q")
    git("add", "-A")
    git("commit", "-qm", "the events of the run")
    doc = json.loads(testcases.add(tmp_path, attempt(code=used())).read_text())
    assert judge(old | {"list-1": {"id": 3}}) == "passed"
    assert judge(old | {"list-1": {"id": 3}}, **{"a.py": "2"}) == "due"
    assert judge(old | {"play-1": {"id": 1, "doc": "Other"}}) == "due"
    assert judge({"play-1": old["play-1"]}) == "due"
    shutil.rmtree(tmp_path / ".git")
    file.write_text(json.dumps(old))
    assert judge(old) == "passed"  # nothing changed: it needs no history
    with pytest.raises(UnavailableError, match="history"):
        judge(old | {"list-1": {"id": 3}})


def test_a_failure_stays_and_a_lucky_pass_is_flaky(tmp_path: Path) -> None:
    assert judged(tmp_path, attempt(ok=False))[0] == "failed"
    assert judged(tmp_path, attempt())[0] == "flaky"
    assert judged(tmp_path, attempt())[0] == "flaky"  # one more pass explains nothing


def test_a_fix_needs_a_cause_and_a_change(tmp_path: Path) -> None:
    fix = {"cause": "a fixed wait", "commit": "abc"}
    failed = attempt(ok=False, code={"a.py:f": "0"})
    assert judged(tmp_path / "1", failed, attempt(), fixes=fix)[0] == "passed"
    assert judged(tmp_path / "2", attempt(ok=False), attempt(), fixes=fix)[0] == "flaky"  # nothing changed
    assert judged(tmp_path / "3", failed, attempt(), fixes={"commit": "abc"})[0] == "flaky"  # no cause
    accepted = {"cause": "Unknown.", "accepted": "2026-12-28"}
    assert judged(tmp_path / "4", attempt(ok=False), attempt(), fixes=accepted)[0] == "passed"
    again = judged(tmp_path / "5", attempt(ok=False), attempt(), attempt(ok=False, day="2026-12-29 10:00"), attempt(), fixes=accepted)
    assert again[0] == "flaky"  # only that one attempt


def test_a_precondition_that_the_case_now_checks(tmp_path: Path) -> None:
    fix = {"cause": "a dark room", "precondition": "light"}
    lit = attempt(preconditions={"clock": "set", "light": "LV 8"})
    assert judged(tmp_path / "1", attempt(ok=False), lit, fixes=fix)[0] == "passed"
    assert judged(tmp_path / "2", attempt(ok=False), attempt(), fixes=fix)[0] == "flaky"


def test_any_later_pass_with_the_fix_settles_a_failure(tmp_path: Path) -> None:
    """A pass from before the fix settles nothing, and it does not stand in the way of a later one that has the fix."""
    light = {"cause": "a dark room", "precondition": "light"}
    failed, lucky, lit = attempt(ok=False), attempt(), attempt(preconditions={"clock": "set", "light": "LV 8"})
    assert judged(tmp_path / "1", failed, lucky, lucky, fixes=light)[0] == "flaky"
    assert judged(tmp_path / "2", failed, lucky, lit, fixes=light)[0] == "passed"
    assert judged(tmp_path / "3", failed, lucky, lit)[0] == "flaky"  # no cause
    assert judged(tmp_path / "4", failed, lucky, {**lit, "measures": attempt(ok=False)["measures"]}, lucky, fixes=light)[0] == "flaky"
    old = {"a.py:f": "0"}
    code = {"cause": "a fixed wait", "commit": "abc"}
    assert judged(tmp_path / "5", attempt(ok=False, code=old), attempt(code=old), fixes=code, code=old)[0] == "flaky"
    assert judged(tmp_path / "6", attempt(ok=False, code=old), attempt(code=old), attempt(), fixes=code)[0] == "passed"


def test_an_edited_attempt_does_not_count(tmp_path: Path) -> None:
    doc = json.loads(testcases.add(tmp_path, attempt(ok=False)).read_text())
    doc["attempts"][0]["measures"][0]["measured"] = 53
    state, why = testcases.state(CASE, doc, SPECS, CODE, OWNERS, lambda a: True)
    assert state == "failed" and "seal" in why


def test_a_record_names_no_home_folder(tmp_path: Path) -> None:
    """The records are public, and a path of the Mac holds its owner's name."""
    home = f"{Path.home()}/reports/P1010001.JPG"
    file = testcases.add(tmp_path, {**attempt(), "notes": {"copy": home}}, home)
    testcases.hold(tmp_path, attempt()["case"], home)
    doc = json.loads(file.read_text())
    assert str(Path.home()) not in file.read_text() and doc["attempts"][0]["notes"]["copy"] == "~/reports/P1010001.JPG"
    assert testcases.record_problems(doc) == []


def test_a_seal_holds_for_settings_by_number(tmp_path: Path) -> None:
    """Run 2 of 2026-12-25: {45: 3, 405: 1} came back from the file with its keys as text, in another order."""
    settings = [{"field": "my settings", "measured": {45: 3, 405: 1}, "expected": {45: 3, 405: 1}}]
    attempt_ = attempt(measures=settings)
    assert testcases.record_problems(json.loads(testcases.add(tmp_path, attempt_).read_text())) == []


def test_an_image_that_is_none_of_the_build_does_not_count(tmp_path: Path) -> None:
    state, why = judged(tmp_path, attempt(image="ab" * 32), known=lambda a: False)
    assert state == "due" and "abababababab" in why


def test_an_attempt_that_measured_nothing_is_no_pass(tmp_path: Path) -> None:
    assert judged(tmp_path, attempt(measures=[]))[0] == "failed"


FILES = {
    "epm2mod.json": '{"cam_allow": "data/cam/allow.json"}',
    "data/cam/allow.json": "{}",
    "data/logdict/events.json": "{}",
    "cli/src/epm2mod/cli.py": 'from . import cam\nHANDLERS = {"camera webcam": _webcam, "lut fit": _fit}\n'
    "def _webcam():\n    cam.stream()\ndef _fit():\n    pass\n",
    "cli/src/epm2mod/cam.py": "WAIT = 3\ndef stream():\n    return WAIT\ndef other():\n    pass\n"
    "class Link:\n    def read(self):\n        return helper()\n    def close(self):\n        pass\ndef helper():\n    pass\n",
    "cli/tests/features/test_x.py": "from epm2mod import cam\nfrom epm2mod.cam import Link\n"
    'def test_a():\n    """Doc."""\n    Link().read()  # note\n    open("allow.json")\n'
    'def test_b():\n    run(["uv", "epm2mod", "camera", "webcam"])\n',
}


def reached(root: Path, name: str, **changed: str) -> dict[str, str]:
    """What a test of the small checkout ``FILES`` depends on; ``changed`` replaces text in a file (by its stem)."""
    for file, text in FILES.items():
        path = root / file
        path.parent.mkdir(parents=True, exist_ok=True)
        old, _, new = changed.get(path.stem, "").partition("=>")
        path.write_text(text.replace(old, new) if old else text)
    return codedeps.reach(codedeps.Code(root), [(root / "cli/tests/features/test_x.py", name)])


def test_the_code_of_a_case(tmp_path: Path) -> None:
    """Its calls into epm2mod, the method it uses of a class and what that calls; not the rest of the module."""
    names = {k.rsplit("/", 1)[-1] for k in reached(tmp_path, "test_a")}
    assert names == {"test_x.py:test_a", "cam.py:Link", "cam.py:Link.read", "cam.py:helper", "allow.json"}


def test_a_command_line_leads_to_its_handler(tmp_path: Path) -> None:
    names = {k.rsplit("/", 1)[-1] for k in reached(tmp_path, "test_b")}
    assert {"cli.py:_webcam", "cam.py:stream", "cam.py:WAIT"} <= names and "cli.py:_fit" not in names


def test_what_changes_a_hash(tmp_path: Path) -> None:
    before = reached(tmp_path, "test_a")
    assert reached(tmp_path, "test_a", test_x="# note=># other") == before
    assert reached(tmp_path, "test_a", test_x="Doc.=>Other.") == before
    assert reached(tmp_path, "test_a", cam="WAIT = 3=>WAIT = 4") == before  # test_a does not reach it
    assert reached(tmp_path, "test_a", cam="return helper()=>return 1") != before
    assert reached(tmp_path, "test_a", allow="{}=>[]") != before




#: Who can read the pinned build among what the camera cases reach. No case runs the installer, its server, or films set
#: without --firmware, so none of them runs in a case. A new name here needs that proof again, or the pin has to count.
READ_THE_PIN = {
    "cli/src/epm2mod/builds.py:pinned_description",
    "cli/src/epm2mod/builds.py:pinned_path",
    "cli/src/epm2mod/paths.py:RepoPaths.pinned",
    "cli/src/epm2mod/paths.py:RepoPaths.pinned_build",
    "cli/src/epm2mod/catalogue.py:Locator",
    "cli/src/epm2mod/catalogue.py:build_to_install",
    "cli/src/epm2mod/pipeline.py:restore",
    "cli/src/epm2mod/cli.py:_camera_firmware",
    "cli/src/epm2mod/serve.py:App",
    "cli/src/epm2mod/serve.py:make_webcam",
    "cli/src/epm2mod/testplan.py:_pinned_at",  # the pins of the final releases, which no later pin changes
}
#: Who uses the firmware date: the error text that names it, and the server.
READ_THE_LABEL = {"cli/src/epm2mod/cammovie.py:Firmware", "cli/src/epm2mod/serve.py:webcam_firmware"}


def test_what_reads_the_pin() -> None:
    """No case gains a reader of the pinned build, or of the firmware date that the pin sets, without a look at it."""
    code = codedeps.Code(ROOT)
    found = set().union(*(testcases.reached(code, c) for c in CAMERA))
    pins, labels = set(), set()
    for (file, name), uses in code.uses.items():
        where = f"{file.relative_to(ROOT).as_posix()}:{name}"
        named = uses.names | {n for _, n in uses.nodes}
        if where in found and (
            named & {"pinned", "pinned_build", "pinned_path", "pinned_description"}
            or ROOT / codedeps.PINNED_FILE in uses.files
        ):
            pins.add(where)
        if where in found and codedeps.PINNED_LABEL in named:
            labels.add(where)
    assert pins <= READ_THE_PIN, pins - READ_THE_PIN
    assert labels <= READ_THE_LABEL, labels - READ_THE_LABEL


NEEDED = [c.id for c in testcases.cases(ROOT) if testcases.CAMERA in c.on and c.when not in testcases.ASKED]


def every_hash(root: Path) -> dict[str, object]:
    """The code of each case that a release needs, on the camera and in the emulator."""
    code, found = codedeps.Code(root), testcases.cases(root)
    out: dict[str, object] = {f"camera {c.id}": testcases.depends(code, c) for c in found if c.id in NEEDED}
    return out | {f"emulator {c.id}": testcases.emulator_code(code, c) for c in found if "emulator" in c.on}


def test_a_pin_makes_no_result_due_and_any_other_change_does(tmp_path: Path) -> None:
    """What the pin of a build changes, in a copy of this checkout, and then one other change to each of the same files."""
    for name in ("cli/src", "cli/tests", "data", "tools", "emulator/boot"):
        shutil.copytree(ROOT / name, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__", "node_modules"))
    shutil.copy(ROOT / "epm2mod.json", tmp_path)

    def change(file: str, pattern: str, new: str) -> None:
        text, count = re.subn(pattern, new, (tmp_path / file).read_text(), flags=re.M)
        assert count, f"{file} has no {pattern}"
        (tmp_path / file).write_text(text)

    before, build = every_hash(tmp_path), "data/builds/webcam-17.json"
    assert len([k for k in before if k.startswith("camera ")]) == len(NEEDED)
    pinned = Path(json.loads((ROOT / codedeps.PINNED_FILE).read_text())["build"]).stem
    change(codedeps.PINNED_FILE, pinned, "webcam-17-pinned")
    change("cli/src/epm2mod/cammovie.py", r'^WEBCAM_LABEL = .*', 'WEBCAM_LABEL = "2099.01.01"')
    change("cli/src/epm2mod/cli.py", rf'(^ *"epm2mod camera .*){pinned}', r"\1webcam-17-pinned")
    change("data/cam/script-arm.txt", pinned, "webcam-17-pinned")
    change(build, r"\A\{", '{"camera_tested": "2099-01-01", "sha256": "0",')
    (tmp_path / "data/builds/README.md").write_text("generated")
    assert every_hash(tmp_path) == before

    specs = testcases.specs(tmp_path, "webcam-17")
    change("data/specs/frame-list.json", '"new": "f81060', '"new": "f81061')
    assert testcases.specs(tmp_path, "webcam-17") != specs
    change("cli/src/epm2mod/cammovie.py", r"^LABEL, LABEL_BYTES = .*", "LABEL, LABEL_BYTES = 0xBEBB300A, 22")
    now = every_hash(tmp_path)
    assert now["camera webcam.normal_movie"] != before["camera webcam.normal_movie"]


def test_the_soak_counts_until_the_streaming_code_changes(tmp_path: Path) -> None:
    """The owner's rule of 2026-12-25; a change of the rest of the suite makes the other cases due, not the soak."""
    for name in ("cli/src", "cli/tests", "data/cam", "data/logdict"):
        shutil.copytree(ROOT / name, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(ROOT / "epm2mod.json", tmp_path)

    cases = [next(c for c in testcases.cases(tmp_path) if c.id == f"webcam.{n}") for n in ("soak", "normal_movie")]

    def after(file: str, old: str, new: str) -> tuple[dict[str, str], dict[str, str]]:
        path = tmp_path / "cli" / file
        text = path.read_text()
        assert old in text, (file, old)
        path.write_text(text.replace(old, new, 1))
        code = codedeps.Code(tmp_path)
        found = testcases.depends(code, cases[0]), testcases.depends(code, cases[1])
        path.write_text(text)
        return found

    soak, movie = after("tests/envs.py", "class", "class")
    for file, old, new in (
        ("tests/features/test_webcam.py", "c.lab.movie(10)", "c.lab.movie(11)"),
        ("src/epm2mod/camera.py", "MOVIE_OPEN = (5", "MOVIE_OPEN = (4, 5"),
        ("tests/featurecases.py", "BATTERY = 50", "BATTERY = 49"),
    ):
        now = after(file, old, new)
        assert now[0] == soak and now[1] != movie, file
    for file, old, new in (
        ("src/epm2mod/cammovie.py", "def _rearm(self)", "def _rearm(self, *_: object)"),
        ("src/epm2mod/camwebcam.py", "FLAT_SLOPE, STOP_CAP = 2, 15, 0.1", "FLAT_SLOPE, STOP_CAP = 2, 15, 0.2"),
        ("src/epm2mod/camprim.py", "MOVIE = 4617", "MOVIE = 4618"),
        ("tests/features/test_webcam.py", "camwebcam.STOP_CAP + 120", "camwebcam.STOP_CAP + 60"),
        ("tests/webcamlab.py", 'if v[0] != "W13"', 'if v[0] != "W12"'),
    ):
        assert after(file, old, new)[0] != soak, file


def test_every_spec_of_the_newest_build_has_a_place() -> None:
    """A spec that features.json does not list would leave a change without a case."""
    assert [x for x in testcases.uncovered(ROOT, "webcam-17", []) if "this spec" in x] == []


def test_a_build_runs_only_the_cases_that_it_has_the_specs_for(monkeypatch: pytest.MonkeyPatch) -> None:
    """A case goes when its feature, one that it uses or a spec of its own is not in the build. The rest of the feature stays."""
    specs = dict.fromkeys(("myset-button-2", "light-box-row-2", "light-box-switch", "light-box-dial"), "")
    cycle, box = "mysets.fn_goes_through_my_saved_mysets", "Light Box.two_photos"
    for more, gone in (((), {cycle, box}), (("myset-cycle-3",), {box}), (("playback-cable-2",), {cycle})):
        monkeypatch.setattr(testcases, "specs", lambda *_, have=specs | dict.fromkeys(more, ""): have)
        absent = testcases.absent_cases(ROOT, "x")
        assert absent & {cycle, box} == gone
        assert not absent & {"mysets.fn", "Light Box.info_skips_the_light_box_when_off"}


def test_the_cases_have_names_and_sentences() -> None:
    found = testcases.cases(ROOT)
    features = json.loads((ROOT / testcases.FEATURES).read_text())["features"]
    assert len({c.id for c in found}) == len(found)
    for c in found:
        assert c.sentence.endswith(".") and c.feature in features, c.id


def test_a_case_on_the_computer_has_one_verdict() -> None:
    """A failed ``subTest`` is no failure of its test in the report, so a case has none."""
    for c in testcases.cases(ROOT):
        if c.on != (testcases.COMPUTER,):
            continue  # the others are plain functions
        body = re.search(rf"def test_{c.name}\(.*?(?=\n    def |\ndef |\Z)", c.file.read_text(), re.S)
        assert body and "subTest" not in body[0], c.id


CAMERA = [c for c in testcases.cases(ROOT) if testcases.CAMERA in c.on and not c.when]


def test_each_shared_part_has_its_time_once() -> None:
    """The first case of a shared part has its seconds, and a case that shares nothing has its own."""
    for c in CAMERA:
        with_it = [x for x in CAMERA if c.shares and x.shares == c.shares]
        assert sum(x.seconds > 0 for x in with_it or [c]) == 1, c.id


def test_the_time_that_the_camera_cases_took() -> None:
    """A case that took longer than it says would break the limit unseen. A run of older code says nothing about it."""
    code = codedeps.Code(ROOT)
    for c in CAMERA:
        for run in testcases.load(ROOT, c.id)["attempts"][-1:]:
            if run["code"] != testcases.depends(code, c):
                continue
            assert not c.seconds or run["seconds"] <= c.seconds, f"{c.id} took {run['seconds']} s"


def over_the_limit(minutes: dict[str, float], labels: dict[str, str], pinned: str) -> list[str]:
    """The builds that can still be released and whose emulator cases took too long. The limit holds for the pinned build and
    for the build with the newest label of those with a record; every other one was replaced."""
    newest = max(minutes, key=lambda build: labels[build])
    return [b for b in {pinned, newest} if minutes.get(b, 0) > testcases.EMULATOR_LIMIT]


def test_the_emulator_cases_of_a_release_take_10_minutes_at_most() -> None:
    """The time that --record-cases kept for the builds that can still be released."""
    minutes, labels = {}, {}
    for file in (ROOT / "docs" / "release-tests").glob("*.json"):
        if ran := json.loads(file.read_text()).get("emulator_cases"):
            minutes[file.stem] = ran["minutes"]
            labels[file.stem] = json.loads((ROOT / "data" / "builds" / file.name).read_text())["label"]
    pinned = Path(json.loads((ROOT / "data" / "pinned-build.json").read_text())["build"]).stem
    assert over_the_limit(minutes, labels, pinned) == []
    newest = max(labels, key=lambda build: labels[build])
    for build in (newest, pinned):  # the same data with one of the two too slow
        assert over_the_limit(minutes | {build: 10.1}, labels, pinned) == [build]
    assert over_the_limit({"old": 10.6, "new": 8.3}, {"old": "2027.03.25", "new": "2027.04.01"}, pinned) == []


#: What puts the camera back after a case, and after a session.
END = ("tests/envs.py:CameraEnv.close", "tests/envs.py:CameraEnv.back")
BACK = (
    "tests/featurecases.py:CameraCase.put_back",
    "tests/envs.py:CameraEnv.restore",
    "tests/envs.py:CameraEnv.clear",
    "tests/envs.py:CameraEnv.move",
    "tests/envs.py:held_is_left",
    "src/epm2mod/camrestore.py:restore",
)


def test_what_a_camera_case_depends_on() -> None:
    """Its own steps, the code that takes and reads its photo, and no other feature's case."""
    case = next(c for c in testcases.cases(ROOT) if c.id == "mysets.photo_in_a_myset")
    code = codedeps.Code(ROOT)
    found = testcases.reached(code, case)
    for name in (
        "cli/tests/features/test_mysets.py:test_photo_in_a_myset",
        "cli/tests/featurecases.py:Body.collect",
        "cli/tests/featurecases.py:exif",
        "cli/tests/featurecases.py:CameraCase.finish",
        "cli/src/epm2mod/camera.py:Camera.select",
        "cli/src/epm2mod/camrecipes.py:take_photo",
        "data/cam/allow.json",
    ):
        assert name in found, name
    assert not [k for k in found if "camwebcam" in k or "test_webcam" in k or "/testcases.py:rows" in k]
    # what puts the camera back gives a measure of the case, so it counts; the end of the session gives none
    assert {f"cli/{x}" for x in BACK} <= found.keys() and not found.keys() & {f"cli/{x}" for x in END}
    of_back = [c for c in CAMERA if c.feature == testcases.PUT_BACK]
    assert of_back and all({f"cli/{x}" for x in (*BACK, *END)} <= testcases.reached(code, c).keys() for c in of_back)
    files = testcases.depends(code, case)
    assert set(files) == {k.split(":")[0] for k in found} and not [f for f in files if f.startswith("build/")]


BOTH = """
@case("mysets", {about}given=set_up)
def test_x(lab: Lab, p: Profile) -> None:
    helper(lab)
def set_up(lab: Lab, p: Profile) -> None: {given}
def helper(lab: Lab) -> None: ...
"""


def test_what_the_decorator_says_makes_no_result_due(tmp_path: Path) -> None:
    """Where and when a test runs, its seconds and the transitions it covers are about the test; its set-up is part of it."""

    def digests(about: str, given: str = "...") -> dict[str, str]:
        file = tmp_path / "cli" / "tests" / "features" / "test_x.py"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(BOTH.format(about=about, given=given))
        return codedeps.reach(codedeps.Code(tmp_path), [(file, "test_x")])

    (tmp_path / "epm2mod.json").write_text((ROOT / "epm2mod.json").read_text())
    plain = digests("")
    assert {k.split(":")[1] for k in plain} >= {"test_x", "set_up", "helper"}
    assert digests('on=(EMULATOR, CAMERA), when=RELEASE, seconds=9, uses=("webcam",), covers=["mysets/fn-on"], ') == plain
    changed = digests("", "lab.key(FN)")
    assert {k.split(":")[1] for k in plain if plain[k] != changed[k]} == {"set_up"}


def test_covers_is_read_and_changes_no_run() -> None:
    """``covers`` names the state chart's transitions, for the reader: the marks that select a test do not hold it."""
    from featurecases import case

    def test_x() -> None:
        """One behavior."""

    plain = case("mysets")(test_x).pytestmark
    test_x.__dict__.clear()
    assert case("mysets", covers=["mysets/fn-on"])(test_x).pytestmark == plain


def test_a_release_needs_the_case_of_a_card_script(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without a record it is due, and the table says that no session runs it."""
    cardexample.add(monkeypatch)
    case = cardexample.CASE
    monkeypatch.setattr(testcases, "cases", lambda root: [case])
    monkeypatch.setattr(testcases, "load", lambda root, name: {"case": name, "attempts": [], "fixes": {}})
    (row,) = testcases.rows(ROOT, "webcam-17")
    assert (row.on, row.state, row.missing) == (testcases.CAMERA, "due", True)
    assert [x for x in testcases.problems(ROOT, "webcam-17") if x.startswith(f"{case.id} (camera): due")]
    assert testcases.table(ROOT, "webcam-17")[-1].endswith(f"cable out: {case.id}.")


def test_the_script_of_a_case_is_part_of_its_code(monkeypatch: pytest.MonkeyPatch) -> None:
    """A changed script makes the result due; a change of what drives the camera over the cable does not."""
    cardexample.add(monkeypatch)
    case = cardexample.CASE
    found = testcases.reached(codedeps.Code(ROOT), case)
    assert testcases.card_script(case).relative_to(ROOT).as_posix() in found and "cli/tests/cardrun.py:measured" in found
    assert not [k for k in found if "CameraEnv" in k or "run_camera" in k]


def test_a_pass_in_the_emulator_is_none_on_the_camera(monkeypatch: pytest.MonkeyPatch) -> None:
    """A case that can run at both places has a result for each."""
    both = [c for c in testcases.cases(ROOT) if {testcases.EMULATOR, testcases.CAMERA} <= set(c.on)]
    monkeypatch.setattr(testcases, "emulator_code", lambda *_: "same")
    needed = {f"{c.file.relative_to(ROOT / 'cli').as_posix()}::test_{c.name}": {"stock"} for c in both}
    monkeypatch.setattr(testcases, "required_starts", lambda *_: needed)
    passed = {c.id: {"code": "same", "starts": ["stock"]} for c in both}
    base = json.loads((ROOT / testcases.BASELINE).read_text())["build"]
    record = {"emulator_cases": {"against": base, "specs": testcases.specs(ROOT, "webcam-17"), "cases": passed}}
    monkeypatch.setattr(testcases, "load", lambda *_: {"attempts": [], "fixes": {}})
    monkeypatch.setattr(json, "loads", lambda text, real=json.loads: record if '"emulator_cases"' in text else real(text))
    assert both and {r.state for r in testcases.emulator_rows(ROOT, "webcam-17", both)} == {testcases.GOOD}
    assert {r.state for r in testcases.camera_rows(ROOT, "webcam-17", both)} == {"due"}


def test_a_difference_needs_a_changed_spec() -> None:
    """docs/release-tests/webcam-17.json declares what card-runner-end-6 changed since v2026.12.11."""
    import featurecases

    rows = featurecases.declared("webcam-17", "myset-panel-14")
    assert {row["spec"] for row in rows} == {"card-runner-end-6"}
    assert featurecases.declared("webcam-17", "webcam-17") == []


def test_what_else_changed() -> None:
    from featurecases import Outcome, differences

    def end(**settings: list[int]) -> dict[str, Any]:
        return {"dial": 1, "gui": 0x5100, "settings": {k[1:]: v for k, v in settings.items()}}

    old = {"measured": ["dial: 53"], "end": end(s2=[5, 0], s1034=[1, 1])}
    assert differences(old, Outcome("passed", "", ["dial: 53"], end(s2=[5, 0], s1034=[2, 2]))) == []
    assert differences(old, Outcome("passed", "", ["dial: 53"], end(s9=[1, 1]))) == [
        "setting 2 as after the set-up, before [5, 0]",
        "setting 9 [1, 1], before as after the set-up",
    ]


def test_which_features_run_from_every_start() -> None:
    """The features whose specs changed since the last release; USB's own changes concern no other."""
    changed = testcases.changed_features(ROOT, "webcam-17", "myset-panel-14")
    assert {"film simulations", "Run Custom Script", "webcam"} <= changed and "mysets" not in changed


def recorded(root: Path, runs: dict[str, dict[str, bool | None]], minutes: float = 1.0) -> dict[str, Any]:
    """What docs/release-tests/BUILD.json of a small checkout holds after a session with these runs."""
    file = testcases.record_emulator(root, "webcam-17", runs, minutes, ["a", "b"])
    found: dict[str, Any] = json.loads(file.read_text())
    return found


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """The files of this checkout, with its own docs/release-tests."""
    (tmp_path / "data").mkdir()
    for name in ("cli", "emulator", "gen", "epm2mod.json", *(f"data/{x.name}" for x in (ROOT / "data").iterdir() if x.name != "builds")):
        (tmp_path / name).symlink_to(ROOT / name)
    shutil.copytree(ROOT / "data" / "builds", tmp_path / "data" / "builds")  # a test changes one
    (tmp_path / "docs" / "release-tests").mkdir(parents=True)
    (tmp_path / testcases.BASELINE).write_text('{"build": "myset-panel-14"}')
    return tmp_path


def test_the_record_of_the_emulator_cases(checkout: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A case counts from every start that a release needs, by name; a later failure takes it out, and a part of a run does
    not."""

    def state() -> str:
        (row,) = testcases.emulator_rows(checkout, "webcam-17", [case])
        return row.state

    build = checkout / "data/builds/webcam-17.json"
    doc = json.loads(build.read_text())
    for image in (doc, doc.get("no_stabilizer", {})):
        image.pop("sha256", None)  # as before its pin
    build.write_text(json.dumps(doc))
    case = next(c for c in testcases.cases(checkout) if c.id == "mysets.fn")
    every: dict[str, bool | None] = {"stock": True, "second-camera": True}
    needed = {"tests/features/test_mysets.py::test_fn": {"stock", "second-camera"}}
    monkeypatch.setattr(testcases, "required_starts", lambda *_: needed)
    recorded(checkout, {case.id: {}})
    assert state() == "due"  # nothing ran
    assert "mysets.fn" not in recorded(checkout, {case.id: {"stock": True, "second-camera": None}})["emulator_cases"]["cases"]
    assert state() == "due"
    doc = recorded(checkout, {case.id: every})
    assert doc["emulator_cases"]["cases"][case.id]["starts"] == ["second-camera", "stock"]
    assert doc["images"]["sha256"] == ["a", "b"] and testcases.images(checkout, "webcam-17") == ("a", "b")
    assert state() == "passed"
    recorded(checkout, {case.id: {"stock": True, "second-camera": None}})
    assert state() == "passed"
    needed["tests/features/test_mysets.py::test_fn"] = {"stock", "second-camera", "test-camera"}
    assert state() == "due"  # a release needs another start since
    needed["tests/features/test_mysets.py::test_fn"].remove("test-camera")
    recorded(checkout, {case.id: {"stock": False, "second-camera": None}})
    assert state() == "due"
    recorded(checkout, {case.id: every})
    (checkout / testcases.BASELINE).write_text('{"build": "webcam-16"}')  # another last release: other starts
    assert state() == "due"


def test_the_minutes_are_those_of_the_last_complete_run(checkout: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A session that ran each needed case from each needed start sets the minutes, faster or slower. A part of one, such as
    with -k or --feature, never lowers them, whatever the file already holds."""
    fn, save = "tests/features/test_mysets.py::test_fn", "tests/features/test_mysets.py::test_save"
    monkeypatch.setattr(testcases, "required_starts", lambda *_: {fn: {"stock", "second-camera"}, save: {"stock"}})
    whole: dict[str, dict[str, bool | None]] = {"mysets.fn": {"stock": True, "second-camera": True}, "mysets.save": {"stock": True}}

    def minutes(runs: dict[str, dict[str, bool | None]], took: float) -> float:
        return float(recorded(checkout, runs, took)["emulator_cases"]["minutes"])

    assert minutes(whole, 19.9) == 19.9
    assert minutes(whole, 8.0) == 8.0  # faster
    assert minutes(whole, 9.0) == 9.0  # slower
    assert minutes({"mysets.fn": whole["mysets.fn"]}, 2.0) == 9.0  # -k or --feature: a case is missing
    assert minutes({}, 1.0) == 9.0
    a_start_missing = whole | {"mysets.fn": {"stock": True, "second-camera": None}}
    assert minutes(a_start_missing, 2.0) == 9.0
    assert minutes(a_start_missing, 12.0) == 12.0  # a part that took longer counts
    assert minutes(whole | {"mysets.save": {"stock": False}}, 7.0) == 7.0  # a case that failed ran


def result(name: str, on: str, outcome: str = "passed", starts: tuple[str, ...] = ("stock",)) -> dict[str, Any]:
    """One check's result, as the report has it."""
    return {
        "feature": "level gauge", "id": name, "on": on, "outcome": outcome, "starts": list(starts), "reason": "", "scenario": "x",
        "something else": "", "seconds": 1.0, "measured": [],
    }  # fmt: skip


def test_each_environment_has_its_own_result() -> None:
    """A run in both: the emulator's record holds the emulator's starts alone, and the report has a line for each."""
    import conftest

    here = [result("info[stock]", testcases.EMULATOR, starts=("stock", "test-camera"))]
    assert conftest.passed_starts(here) == {"stock": True, "test-camera": None}
    assert conftest.passed_starts([result("info[stock]", testcases.EMULATOR, "skipped")]) == {"stock": None}
    lines = conftest.report_lines([*here, result("info[camera]", testcases.CAMERA, "failed")])
    assert ["PASS" in x for x in lines if ": x (" in x] == [True, False] and "on the camera" in lines[-2]


def test_a_case_on_the_computer_is_no_recorded_pass() -> None:
    """Nothing here looked at it, so the table does not count it as passed; it does not hold a release either."""
    found = [r for r in testcases.rows(ROOT, "webcam-17") if r.on == testcases.COMPUTER]
    assert found and {(r.state, r.missing) for r in found} == {(testcases.IN_CI, False)}


@pytest.mark.skipif(not (HAVE_STOCK or os.environ.get("CI")), reason=support.STOCK_NEEDED)
def test_the_images_kept_for_a_build_are_its_images() -> None:
    """The camera's results count only for these (docs/release-tests/BUILD.json, ``images``)."""
    import conftest

    for file in (ROOT / "docs" / "release-tests").glob("*.json"):
        kept = json.loads(file.read_text()).get("images")
        if kept and kept["specs"] == testcases.specs(ROOT, file.stem):
            assert kept["sha256"] == conftest.both_images(file.stem), file.name


def test_the_recorded_starts_are_those_of_a_release() -> None:
    """Each recorded case has the starts that --when release takes, by name."""
    for file in (ROOT / "docs" / "release-tests").glob("*.json"):
        ran = json.loads(file.read_text()).get("emulator_cases", {})
        if ran.get("against") != json.loads((ROOT / testcases.BASELINE).read_text())["build"]:
            continue
        needed = testcases.required_starts(ROOT, file.stem)
        for c in testcases.cases(ROOT):
            if c.id in ran["cases"]:
                node = f"{c.file.relative_to(ROOT / 'cli').as_posix()}::test_{c.name}"
                assert set(ran["cases"][c.id]["starts"]) == needed[node], f"{file.name}: {c.id}"
