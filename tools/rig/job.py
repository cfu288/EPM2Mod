"""Runs on the rig's Raspberry Pi: one job at a time, which goes on when the SSH connection that started it ends.

    python3 job.py tests BUILD SHA256 COMMIT [PYTEST OPTIONS]   run the camera tests
    python3 job.py flash NAME LABEL SHA256 COMMIT < IMAGE       update the camera's firmware
    python3 job.py stop                                         ask the tests to stop; they put the camera back first
    python3 job.py received < MANIFEST                          check the files that ``rig.py sync`` copied
    python3 job.py changed                                      list what changed here since then
    python3 job.py results PATH...                              send these files and the newest run's own as a tar

Each job writes one run file, ~/runs/DATE-NAME.jsonl, in the format of ``rig.py``, and keeps a lock on it. The lock on the folder
~/runs lets one job run at a time. The system drops both locks when the last program of the job ends, also after a crash.
A process list would not do: each SSH session of the rig's login has its own.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import signal
import subprocess
import sys
import tarfile
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any, NoReturn

ROOT = Path(__file__).resolve().parents[2]
RUNS = Path.home() / "runs"
STOP = RUNS / "stop"
PYTHON = Path.home() / "epm2-venv" / "bin" / "python"
#: What the last ``sync`` copied: {"commit", "files": {path: sha256}}.
MANIFEST = ROOT / ".rig-synced.json"
#: The folders in which a job changes files of the checkout.
RESULTS = ("docs/camera-runs/cases", "docs/camera-log")


class Refused(Exception):
    """The job does not start, or it ends before its work. The text says why."""


class Job:
    """The run file of a job, and the programs that it starts."""

    def __init__(self, file: int, gate: int, path: Path = RUNS) -> None:
        """``file`` and ``gate``: the open run file and folder, both locked. ``path``: where the run file is."""
        self.file, self.gate, self.path = file, gate, path

    def put(self, event: str, **values: Any) -> None:
        """Write one event."""
        line = json.dumps({"t": round(time.time(), 2), "e": event, **values})
        os.write(self.file, line.encode() + b"\n")

    def start(self, words: list[str | Path], folder: Path = ROOT) -> subprocess.Popen[bytes]:
        """Start a program. It holds the locks too, so they last as long as it does."""
        env = {
            **os.environ,
            "PYTHONPATH": f"{ROOT / 'cli' / 'src'}:{ROOT / 'tools' / 'rig'}",
            "PYTHONUNBUFFERED": "1",
            "RIG_RUN_FDS": f"{self.file},{self.gate}",
        }
        print("$", *words, flush=True)
        return subprocess.Popen(words, cwd=folder, env=env, stdin=subprocess.DEVNULL, pass_fds=(self.file, self.gate))

    def call(self, *words: str | Path) -> int:
        """Run a program to its end."""
        return self.start(list(words)).wait()


def lock_runs() -> int:
    """The folder of the run files, open and locked."""
    RUNS.mkdir(exist_ok=True)
    gate = os.open(RUNS, os.O_RDONLY)
    try:
        fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(gate)
        raise Refused("another job is running") from None
    return gate


Work = Callable[[Job, Callable[[str], None]], dict[str, Any]]


def launch(name: str, about: dict[str, Any], work: Work) -> int:
    """Start a job and wait until it says that it is under way, or that it refused. ``work`` gets the job and what to call
    once it is under way, and returns the values of the last event."""
    gate = lock_runs()
    STOP.unlink(missing_ok=True)
    path = RUNS / f"{time.strftime('%Y%m%d-%H%M%S')}-{name}.jsonl"
    file = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND, 0o644)
    fcntl.flock(file, fcntl.LOCK_EX)
    answer, tell = os.pipe()
    if os.fork():
        os.close(tell)
        with os.fdopen(answer) as said:
            text = said.read()
        print(text or "the job ended at once: see its log")
        return 0 if text.startswith("started") else 1
    detach(path.with_suffix(".log"))

    def ready(text: str) -> None:
        """Answer the connection that started the job, if it is still there."""
        nonlocal tell
        if tell >= 0:
            try:
                os.write(tell, text.encode())
            except OSError:
                pass
            os.close(tell)
            tell = -1

    job = Job(file, gate, path)
    last: dict[str, Any] = {"exit": 1}
    try:
        job.put("session", lock=True, **about)
        last = work(job, lambda text: ready(f"started {path.name}: {text}"))
    except Refused as why:
        last["problem"] = str(why)
    except BaseException as error:  # the run file must say that the job ended
        traceback.print_exc()
        last["problem"] = f"{type(error).__name__}: {error}"
    finally:
        job.put("end", **last)
        ready(f"not started: {last.get('problem', 'see its log')}")
        sys.stdout.flush()
        os._exit(0)


def detach(log: Path) -> None:
    """Leave the connection: a session of our own, and our output in a file."""
    os.setsid()
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    null, out = os.open(os.devnull, os.O_RDONLY), os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    for source, target in ((null, 0), (out, 1), (out, 2)):
        os.dup2(source, target)


def synced() -> dict[str, Any]:
    """What the last ``sync`` copied."""
    if not MANIFEST.is_file():
        return {"commit": "", "files": {}}
    found: dict[str, Any] = json.loads(MANIFEST.read_text())
    return found


def same_commit(commit: str) -> None:
    """Refuse a job of another commit than the one that is here."""
    if synced()["commit"] != commit:
        raise Refused("the rig has another commit: run sync first")


SET_MTP = "cd ~/epm2mod && PYTHONPATH=cli/src ~/epm2-venv/bin/python tools/rig/usb_mode.py --set"


def tests(build: str, sha256: str, commit: str, options: list[str]) -> int:
    """The camera tests: lamp on, the right build, pytest, and the camera back on its USB screen."""

    def work(job: Job, ready: Callable[[str], None]) -> dict[str, Any]:
        same_commit(commit)
        job.put("step", name="Turning on the lamp")
        lamp = job.call("rig", "lamp-on") == 0
        job.put("lamp", on=lamp)
        if not lamp:
            raise Refused("the lamp did not turn on, so no test ran")
        job.put("step", name="Checking which build the camera runs")
        if job.call(PYTHON, "-m", "epm2mod", "camera", "state", "--expect-build", build):
            raise Refused(f"the camera does not answer over USB, or it does not run {build}")
        job.put("step", name="Checking that USB Mode is MTP")
        if job.call(PYTHON, ROOT / "tools" / "rig" / "usb_mode.py"):
            raise Refused(f"USB Mode is not MTP, so a restart can stop at the USB menu. To set it, run on the rig: {SET_MTP}")
        ready("the tests are loading")
        job.put("step", name="Loading the tests, which can take 10 minutes")
        words: list[str | Path] = [PYTHON, "-m", "pytest", "-o", "addopts=", "-p", "run_report", "--on", "camera"]
        run = job.start([*words, "--build", build, "--sha256", sha256, *options], ROOT / "cli")
        code = wait(job, run)
        job.put("step", name="Putting the camera on its USB screen")
        if job.call(PYTHON, ROOT / "tools" / "rig" / "quiet.py"):
            return {"exit": code or 1, "problem": "the camera did not go to its USB screen"}
        return {"exit": code}

    return launch(build, {"kind": "tests", "title": f"Camera tests of {build}", "build": build, "image": sha256, "commit": commit}, work)


def flash(name: str, label: str, sha256: str, commit: str, image: bytes) -> int:
    """Update the camera's firmware with ``flash.sh``, which has the rules. Nothing stops it once it writes."""

    def work(job: Job, ready: Callable[[str], None]) -> dict[str, Any]:
        same_commit(commit)
        if hashlib.sha256(image).hexdigest() != sha256:
            raise Refused("the image did not arrive as it was sent")
        run = job.path.with_suffix("")
        file = job.path.with_suffix(".BIN")
        file.write_bytes(image)
        ready("status shows each step")
        code = job.call("sh", ROOT / "tools" / "rig" / "flash.sh", name, label, sha256, file, run)
        file.unlink()
        if code == 3:
            return {"exit": code, "problem": "nothing was written to the camera. Its log says why"}
        if code:
            return {"exit": code, "problem": "the firmware was written, but not all is well. Read its log before anybody presses a button"}
        return {"exit": 0}

    about = {"kind": "flash", "title": f"Firmware update to {name}", "build": name, "image": sha256, "commit": commit}
    return launch(f"flash-{name}", about, work)


def wait(job: Job, run: subprocess.Popen[bytes]) -> int:
    """Wait for the tests. A stop request interrupts them as Ctrl-C does, once: they then put the camera back."""
    while (code := run.poll()) is None:
        if STOP.exists():
            STOP.unlink()
            job.put("step", name="Stopping: the tests put the camera back first")
            run.send_signal(signal.SIGINT)
        time.sleep(1)
    return code


def stop() -> int:
    """Ask the tests to stop."""
    try:
        os.close(lock_runs())
    except Refused:
        newest = max(RUNS.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, default=None)
        with newest.open() if newest else open(os.devnull) as lines:
            kind = json.loads(lines.readline() or "{}").get("kind")
        if kind != "tests":
            raise Refused("only tests can be stopped, and another job is running") from None
        STOP.touch()
        print("asked the tests to stop: they put the camera back first")
        return 0
    raise Refused("no job is running")


def sha256_of(path: Path) -> str:
    """The sha256 of a file, or "" when it is not there."""
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def received(manifest: dict[str, Any]) -> int:
    """Compare every file with the sender's checksum, remove the files of the last copy that are gone from the commit, and
    compile the rest, so that the first run starts quickly."""
    gate = lock_runs()
    files: dict[str, str] = manifest["files"]
    before = synced()["files"]
    MANIFEST.unlink(missing_ok=True)  # until all is well, no job finds its commit here
    wrong = [name for name, sha in files.items() if sha256_of(ROOT / name) != sha]
    if wrong:
        raise Refused(f"{len(wrong)} of {len(files)} files are not as sent, such as {wrong[0]}: run sync again")
    gone = [name for name in before if name not in files]
    for name in gone:
        (ROOT / name).unlink(missing_ok=True)
    job = Job(gate, gate)
    job.call(PYTHON, "-m", "compileall", "-q", "cli", "tools")
    # pytest compiles the test files itself, in another way
    job.start([PYTHON, "-m", "pytest", "-o", "addopts=", "--on", "camera", "--collect-only", "-qq"], ROOT / "cli").wait()
    new = MANIFEST.with_suffix(".new")
    new.write_text(json.dumps(manifest))
    new.replace(MANIFEST)
    print(f"{len(files)} files of {manifest['commit'][:9]} are as sent, {len(gone)} old ones removed")
    return 0


def changed() -> dict[str, str]:
    """{path: sha256} of the results that a job added or changed since the last ``sync``."""
    known = synced()["files"]
    found = {str(p.relative_to(ROOT)): p for folder in RESULTS for p in (ROOT / folder).glob("*.*") if p.suffix != ".new"}
    now = {name: sha256_of(path) for name, path in sorted(found.items())}
    return {name: sha for name, sha in now.items() if known.get(name) != sha}


def results(names: list[str]) -> int:
    """Send these files, then the run file, the log and the failure pictures of the newest run."""
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as tar:
        for name in names:
            tar.add(ROOT / name, name)
        runs = sorted(RUNS.glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
        if not runs:
            return 0
        for path in (runs[-1], runs[-1].with_suffix(".log")):
            if path.is_file():
                tar.add(path, f"build/rig/{path.name}")
        began = json.loads(runs[-1].open().readline() or '{"t": 0}')["t"]
        reports = ROOT / "build" / "test-reports" / "camera"
        for path in [*reports.glob("cases/screen-*.png"), *reports.glob("flight-*.jsonl")]:
            if path.stat().st_mtime >= began:
                tar.add(path, str(path.relative_to(ROOT)))
    return 0


def main(words: list[str]) -> int:
    """Run one command."""
    try:
        match words:
            case ["tests", build, sha256, commit, *options]:
                return tests(build, sha256, commit, options)
            case ["flash", name, label, sha256, commit]:
                return flash(name, label, sha256, commit, sys.stdin.buffer.read())
            case ["stop"]:
                return stop()
            case ["received"]:
                return received(json.load(sys.stdin))
            case ["changed"]:
                print(json.dumps(changed()))
                return 0
            case ["results", *names]:
                return results(names)
    except Refused as why:
        print(f"refused: {why}", file=sys.stderr)
        return 1
    print(__doc__, file=sys.stderr)
    return 2


def end(code: int) -> NoReturn:
    """Leave with this exit status."""
    sys.stdout.flush()
    sys.exit(code)


if __name__ == "__main__":
    end(main(sys.argv[1:]))
