"""Tests of the commands of ``tools/rig.py`` and of ``tools/rig/job.py``, with a folder and made-up programs in place of the rig."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "rig"))
import commands  # noqa: E402
import rig as tool  # noqa: E402

#: In place of the tests: one passes, one fails, one does not run, and one waits until the file "go" is there.
SUITE = """
import time
from pathlib import Path
import pytest
case = pytest.mark.case
@case("mysets", "Fn loads it.")
def test_a(): pass
@case("mysets", "Fn leaves it.")
def test_b(): assert 1 == 2, "ISO: measured 1, expected 2"
@case("lens", "It moves.")
def test_c(): pytest.skip("not run: no lens")
@case("lens", "It waits.")
def test_d():
    while not Path.home().joinpath("go").exists(): time.sleep(0.05)
"""
CONFTEST = """
import pytest
LEFT, STRAYS = pytest.StashKey(), pytest.StashKey()
def pytest_addoption(parser):
    for name in ("--on", "--build", "--sha256"): parser.addoption(name)
def pytest_configure(config):
    config.stash[LEFT], config.stash[STRAYS] = [], ["P1010001.JPG"]
"""


def script(path: Path, text: str) -> None:
    """Write a program."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


@pytest.fixture
def rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The home folder of a made-up rig, and a checkout beside it that ``commands`` works in."""
    home, here = tmp_path / "home", tmp_path / "checkout"
    # ssh without a network: it runs the words in the home folder of the rig
    path = f"{tmp_path}/bin:{os.environ['PATH']}"
    script(
        tmp_path / "bin" / "ssh",
        f'#!/bin/sh\nshift\ncd "{home}" && HOME="{home}" PATH="{path}" exec sh -c "$*"\n',
    )
    script(
        tmp_path / "bin" / "rig",
        """#!/bin/sh
case $1 in press) echo press >> "$HOME/trace" ;; *) [ ! -e "$HOME/no-lamp" ] ;; esac
""",
    )
    script(
        tmp_path / "bin" / "rpicam-still",
        '#!/bin/sh\necho photo >> "$HOME/trace"\n',
    )
    # the waits of flash.sh take no time here, and each look at the clock is 50 s later
    script(tmp_path / "bin" / "sleep", "#!/bin/sh\nexec /bin/sleep 0.01\n")
    script(
        tmp_path / "bin" / "date",
        """#!/bin/sh
n=$(($(cat "$HOME/clock" 2>/dev/null || echo 0) + 50)); echo $n > "$HOME/clock"; echo $n
""",
    )
    script(
        home / "epm2-venv" / "bin" / "python",
        f"""#!/bin/sh
case "$*" in
  *"epm2mod camera state"*) [ ! -e "$HOME/no-camera" ] ;;
  */usb_mode.py) [ ! -e "$HOME/no-mtp" ] ;;
  */quiet.py) touch "$HOME/quiet" ;;
  "- "*) cat > /dev/null; echo snippet >> "$HOME/trace"; [ $# = 1 ] || touch "$3" ;;
  */packs.py*) echo packs >> "$HOME/trace" ;;
  */ok_screen.py*) [ ! -e "$HOME/no-ok" ] && [ "$(grep -c photo "$HOME/trace")" -gt 2 ] ;;
  *"camera flash"*) cat > "$HOME/sent"; [ ! -e "$HOME/no-write" ] || exit 5
    echo "written; the camera left USB"; echo written >> "$HOME/trace"
    while [ "$(grep -c press "$HOME/trace")" -lt 2 ]; do /bin/sleep 0.05; done ;;
  *) exec "{sys.executable}" "$@" ;;
esac
""",
    )
    shutil.copytree(
        ROOT / "tools" / "rig",
        here / "tools" / "rig",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    script(here / "cli" / "tests" / "test_suite.py", SUITE)
    script(here / "cli" / "tests" / "conftest.py", CONFTEST)
    script(here / ".gitignore", "build/\n__pycache__/\n")
    subprocess.run(["git", "init", "-q", here], check=True)
    monkeypatch.setenv("PATH", path)
    monkeypatch.setattr(commands, "ROOT", here)
    monkeypatch.setattr(commands, "FETCHED", here / "build" / "rig" / "fetched.json")
    save(here)
    return home


def save(here: Path) -> None:
    """Commit everything in the checkout."""
    who = ["-c", "user.name=T", "-c", "user.email=t@example.com"]
    for words in (["add", "-A"], [*who, "commit", "-qm", "x", "--no-verify"]):
        subprocess.run(["git", "-C", here, *words], check=True)


SSH = ["ssh"]


def events(home: Path) -> list[dict[str, Any]]:
    """The newest run file."""
    file = max((home / "runs").glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    return [json.loads(x) for x in file.read_text().splitlines()]


def until_end(home: Path) -> list[dict[str, Any]]:
    """The run file once the job ended."""
    for _ in range(300):
        if (found := events(home)) and found[-1]["e"] == "end":
            time.sleep(0.1)  # the locks go with the process
            return found
        time.sleep(0.1)
    raise AssertionError(f"the job did not end: {events(home)}")


def test_a_run(rig: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The run goes on after its connection ended, and its file has the lamp, each verdict with its reason, and the end."""
    commands.sync(SSH)
    assert commands.run(SSH, "b", "ab12", []) == 0
    with pytest.raises(commands.Refused):
        commands.run(SSH, "b", "ab12", [])  # one job at a time
    with pytest.raises(commands.Refused):
        commands.sync(SSH)
    shown = tool.Rig(["ssh", "epm2rig"])
    while not shown.run.now_running or len(shown.run.results) < 3:
        shown.beats = 0
        shown.read_once(lambda: shown.beats == 2)
    assert shown.run.state() == "running" and shown.run.held
    (rig / "go").touch()
    found = until_end(rig)
    by = {
        k: [x for x in found if x["e"] == k] for k in ("case", "lamp", "plan", "tests")
    }
    assert [x["verdict"] for x in by["case"]] == ["PASS", "FAIL", "SKIP", "PASS"]
    assert "ISO: measured 1, expected 2" in by["case"][1]["reason"]
    assert by["case"][2]["reason"].endswith("not run: no lens")
    assert by["lamp"][0]["on"] is True
    assert by["plan"][0]["cases"][0]["name"] == "mysets / a"
    assert by["tests"][0]["strays"] == ["P1010001.JPG"]
    assert found[-1]["exit"] == 1 and (rig / "quiet").exists()
    shown.beats = 0
    shown.read_once(lambda: shown.beats == 2)
    shown.connected = True
    text = tool.body(shown)
    assert "The lamp was turned on for this run." in text
    assert "These files stay on the card: P1010001.JPG" in text


@pytest.mark.parametrize(
    "missing, why",
    [
        ("no-lamp", "lamp did not turn on"),
        ("no-camera", "does not run b"),
        ("no-mtp", "usb_mode.py --set"),
    ],
)
def test_it_does_not_start(
    rig: Path, missing: str, why: str, capfd: pytest.CaptureFixture[str]
) -> None:
    """Without the lamp, the right build or USB Mode MTP no test runs, and the command says so."""
    commands.sync(SSH)
    (rig / missing).touch()
    with pytest.raises(commands.Refused):
        commands.run(SSH, "b", "ab12", [])
    assert why in capfd.readouterr().out
    found = until_end(rig)
    assert why in found[-1]["problem"] and not [x for x in found if x["e"] == "plan"]


def test_stop(rig: Path) -> None:
    """A stop interrupts the tests as Ctrl-C does, and the camera still goes to its USB screen."""
    commands.sync(SSH)
    with pytest.raises(commands.Refused):
        commands.stop(SSH)
    commands.run(SSH, "b", "ab12", ["-k", "test_d"])
    while not [x for x in events(rig) if x["e"] == "start"]:
        time.sleep(0.05)
    assert commands.stop(SSH) == 0
    found = until_end(rig)
    assert [x["problem"] for x in found if x["e"] == "tests"] == ["KeyboardInterrupt"]
    assert found[-1]["exit"] == 2 and (rig / "quiet").exists()


def test_sync_is_exact(rig: Path) -> None:
    """Another commit, a change that is not committed, and a file that is gone."""
    here = commands.ROOT
    commands.sync(SSH)
    (here / "cli" / "tests" / "test_suite.py").unlink()
    with pytest.raises(commands.Refused):
        commands.sync(SSH)
    save(here)
    with pytest.raises(commands.Refused):
        commands.run(SSH, "b", "ab12", [])
    commands.sync(SSH)
    assert not (rig / "epm2mod" / "cli" / "tests" / "test_suite.py").exists()


def case_file(*names: str, **more: Any) -> str:
    """A case's file with these attempts."""
    return json.dumps({"case": "c", "attempts": [{"sha256": n} for n in names], **more})


def test_fetch(rig: Path) -> None:
    """Results come back, keep what was written here, and sync never writes over one that was not fetched."""
    here = commands.ROOT
    name = "docs/camera-runs/cases/c.json"
    script(here / name, case_file("1"))
    save(here)
    commands.sync(SSH)
    assert commands.changed(SSH) == {}
    there = rig / "epm2mod" / name
    there.write_text(case_file("1", "2"))
    (here / name).write_text(case_file("1", fixes={"1": "why"}))
    save(here)
    with pytest.raises(commands.Refused):
        commands.sync(SSH)
    assert commands.fetch(SSH) == 0
    got = json.loads((here / name).read_text())
    assert len(got["attempts"]) == 2 and got["fixes"] == {"1": "why"}
    save(here)
    commands.sync(SSH)
    assert json.loads(there.read_text()) == got
    there.write_text(case_file("1", "2", "3"))
    (here / name).write_text(case_file("1", "2", "4"))
    assert commands.fetch(SSH) == 1  # a person merges these
    assert (here / "build/rig/both-changed" / name).is_file()
    assert json.loads((here / name).read_text())["attempts"][2] == {"sha256": "4"}


@pytest.mark.parametrize(
    "name, good",
    [
        ("docs/camera-runs/cases/mysets.fn.json", True),
        ("docs/camera-log/2027-01-02-x-usb.md", True),
        ("build/x.BIN", False),
        ("cli/src/epm2mod/cli.py", False),
        ("docs/camera-log/../../x.md", False),
    ],
)
def test_what_the_rig_may_write(name: str, good: bool) -> None:
    """The rig cannot put any other file into the checkout."""
    assert bool(commands.WELCOME.fullmatch(name)) is good


def flash(home: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Update the made-up camera; return what happened to it, in order."""
    from epm2mod import camflash

    image = camflash.Image("b", b"firmware", "2027.01.02")
    monkeypatch.setattr(camflash, "resolve", lambda *_: image)
    with pytest.raises(commands.Refused, match="start-up checks"):
        commands.flash(SSH, "b", False)
    passed = commands.ROOT / camflash.PASSED / image.sha
    script(passed, "b 2027-01-02 00:00 UTC\n")
    with pytest.raises(commands.Refused, match="camera log"):
        commands.flash(SSH, "b", False)
    line = f"| 2027-01-02 | b | {image.sha} | Candidate, not flashed. |\n"
    script(commands.ROOT / "docs" / "camera-log" / "2027-01-02-b.md", line)
    save(commands.ROOT)
    commands.sync(SSH)
    assert commands.flash(SSH, "b", False) == 0
    with pytest.raises(commands.Refused):
        commands.stop(SSH)  # nothing may interrupt an update
    until_end(home)
    assert (home / "sent").read_bytes() == image.data
    return (home / "trace").read_text().split()


def test_flash(rig: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """ON/OFF is pressed only after the write and three photos in a row with OK. The backup comes before the write."""
    done = flash(rig, monkeypatch)
    # the third photo is the first one with OK here
    photos = ["photo"] * 5
    before, after = ["snippet", "packs"], ["snippet", "packs"]
    assert done == [*before, "written", *photos, "press", "press", *after]
    assert events(rig)[-1]["exit"] == 0


def test_flash_without_ok(rig: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When no photo shows OK, the press comes 10 minutes after the write and not earlier."""
    (rig / "no-ok").touch()
    done = flash(rig, monkeypatch)
    # one look at the clock for each photo, 50 s apart: 11 photos fit in less than 600 s
    assert done.count("photo") == 11 and done.index("press") > 11


def test_flash_refused(rig: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When the camera refuses the update, nothing is pressed."""
    (rig / "no-write").touch()
    done = flash(rig, monkeypatch)
    assert "press" not in done and "photo" not in done
    assert "nothing was written" in events(rig)[-1]["problem"]
