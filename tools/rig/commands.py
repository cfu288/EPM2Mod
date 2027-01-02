"""The commands of ``rig.py`` that change something on the rig or in this checkout."""

from __future__ import annotations

import hashlib
import io
import json
import re
import shlex
import subprocess
import tarfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
#: The checkout on the rig, below the home folder of its login.
THERE = "epm2mod"
JOB = f"epm2-venv/bin/python {THERE}/tools/rig/job.py"
CASES = "docs/camera-runs/cases/"
#: What no camera test needs: the web app (the tests import only its scripts), third-party sources, and research.
LEFT_OUT = re.compile(r"web/(?!scripts/)|third_party/|experiments/")
#: What the rig may write in this checkout.
WELCOME = re.compile(
    r"(docs/camera-runs/cases/\w[^/]*\.json|docs/camera-log/\w[^/]*\.md|build/rig/\w[^/]*\.(jsonl|log)"
    r"|build/test-reports/camera/(cases/)?\w[^/]*\.(png|jsonl))"
)
#: {path: sha256} of the results that ``fetch`` took from the rig into this checkout.
FETCHED = ROOT / "build" / "rig" / "fetched.json"


class Refused(Exception):
    """The command did not do its work. The text says why."""


def remote(ssh: list[str], words: str, data: bytes | None = None, kept: bool = True) -> bytes:
    """Run a command on the rig; return its output (``kept``) or show it."""
    done = subprocess.run(
        [*ssh, "epm2rig", words],
        input=data,
        stdin=subprocess.DEVNULL if data is None else None,
        stdout=subprocess.PIPE if kept else None,
    )
    if done.returncode == 255:
        raise Refused("no connection to the rig. Use status to see whether a job runs")
    if done.returncode:
        raise Refused("the rig refused it, see above")
    return done.stdout or b""


def git(*words: str) -> str:
    """What git says about this checkout."""
    return subprocess.run(["git", "-C", str(ROOT), *words], check=True, capture_output=True, text=True).stdout


def commit() -> str:
    """The commit of this checkout, which must have no other changes."""
    if git("status", "--porcelain", "--untracked-files=no"):
        raise Refused("commit your changes first: the rig runs a commit")
    return git("rev-parse", "HEAD").strip()


def run(ssh: list[str], build: str, sha256: str, options: list[str]) -> int:
    """Start the camera tests."""
    words = ["tests", build, sha256, commit(), *options]
    remote(ssh, f"{JOB} {shlex.join(words)}", kept=False)
    return 0


def flash(ssh: list[str], build: str, disable_ibis: bool) -> int:
    """Update the firmware of the camera on the rig. The start-up checks and the line in the camera log come first."""
    from epm2mod import camflash
    from epm2mod.errors import Epm2ModError
    from epm2mod.paths import RepoPaths

    data = RepoPaths(ROOT)
    try:
        image = camflash.resolve(data, build, disable_ibis)
    except Epm2ModError as why:
        raise Refused(str(why)) from None
    if not camflash.checks_passed(data, image.sha).startswith(f"{image.name} "):
        raise Refused(f"the start-up checks have not passed on {image.name} {image.sha}")
    logs = [line for p in (ROOT / "docs" / "camera-log").glob("*.md") for line in p.read_text().splitlines()]
    if not any(image.sha in line and "Candidate, not flashed" in line for line in logs):
        raise Refused(f"the camera log has no line 'Candidate, not flashed.' with {image.sha}")
    words = ["flash", image.name, image.label or "none", image.sha, commit()]
    remote(ssh, f"{JOB} {shlex.join(words)}", image.data, kept=False)
    return 0


def stop(ssh: list[str]) -> int:
    """Stop the camera tests."""
    remote(ssh, f"{JOB} stop", kept=False)
    return 0


def changed(ssh: list[str]) -> dict[str, str]:
    """{path: sha256} of the results on the rig that are newer than its last copy of a commit."""
    found: dict[str, str] = json.loads(remote(ssh, f"[ ! -e {THERE}/tools/rig/job.py ] && echo '{{}}' || {JOB} changed"))
    return found


def fetched() -> dict[str, str]:
    """What ``fetch`` took before."""
    return dict(json.loads(FETCHED.read_text())) if FETCHED.is_file() else {}


def sync(ssh: list[str]) -> int:
    """Copy the files of this commit to the rig, and compare each one there with its checksum."""
    head, known = commit(), fetched()
    new = [name for name, sha in changed(ssh).items() if known.get(name) != sha and sha != sha256_of(ROOT / name)]
    if new:
        raise Refused(f"the rig has {len(new)} new results, such as {new[0]}: run fetch and commit them first")
    names = [n for n in git("ls-files", "-z").split("\0") if n and (ROOT / n).is_file() and not LEFT_OUT.match(n)]
    # the lock of the jobs, so that no job starts while the files change
    receive = "mkdir -p runs && flock -n runs rsync"
    copied = subprocess.run(
        ["rsync", "-a", "--from0", "--files-from=-", "-e", shlex.join(ssh), "--rsync-path", receive, f"{ROOT}/", f"epm2rig:{THERE}/"],
        input="\0".join(names).encode(),
    )
    if copied.returncode:
        raise Refused("the copy failed. If a job is running on the rig, wait for its end")
    manifest = {"commit": head, "files": {n: sha256_of(ROOT / n) for n in names}}
    remote(ssh, f"{JOB} received", json.dumps(manifest).encode(), kept=False)
    return 0


def sha256_of(path: Path) -> str:
    """The sha256 of a file, or "" when it is not there."""
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def merged(ours: dict[str, Any], theirs: dict[str, Any]) -> dict[str, Any] | None:
    """A case's file with the attempts of both, when one only goes on from the other. Else None. Causes and fixes are
    written in a checkout, so those of both stay."""
    mine, other = ([a["sha256"] for a in doc["attempts"]] for doc in (ours, theirs))
    short = min(len(mine), len(other))
    if mine[:short] != other[:short]:
        return None
    newer = theirs if len(other) >= len(mine) else ours
    fixes = {**theirs.get("fixes", {}), **ours.get("fixes", {})}
    return {**newer, "fixes": fixes} if fixes else dict(newer)


def take(name: str, data: bytes) -> str:
    """Put one result into the checkout; return what a person has to do, or ""."""
    path = ROOT / name
    if path.is_file() and path.read_bytes() != data:
        both = merged(json.loads(path.read_bytes()), json.loads(data)) if name.startswith(CASES) else None
        # a log that only grew
        if both is None and not data.startswith(path.read_bytes()):
            aside = ROOT / "build" / "rig" / "both-changed" / name
            aside.parent.mkdir(parents=True, exist_ok=True)
            aside.write_bytes(data)
            return f"{name} changed here and on the rig. The rig's version is {aside.relative_to(ROOT)}: merge it by hand"
        if both is not None:
            data = (json.dumps(both, indent=1) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return ""


def fetch(ssh: list[str]) -> int:
    """Copy the results that are new on the rig into this checkout, with the newest run's log and failure pictures."""
    new = changed(ssh)
    packed = remote(ssh, f"{JOB} results {shlex.join(new)}")
    hands, count = [], 0
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        for member in tar:
            file = tar.extractfile(member) if member.isfile() else None
            if file is None or not WELCOME.fullmatch(member.name):
                raise Refused(f"the rig sent a file that has no place here: {member.name}")
            data = file.read()
            if member.name in new:
                new[member.name] = hashlib.sha256(data).hexdigest()  # a job may have changed it in between
                hands += [said] if (said := take(member.name, data)) else []
                count += 1
            else:
                (ROOT / member.name).parent.mkdir(parents=True, exist_ok=True)
                (ROOT / member.name).write_bytes(data)
    FETCHED.parent.mkdir(parents=True, exist_ok=True)
    FETCHED.write_text(json.dumps({**fetched(), **new}, indent=1))
    print(f"{count} results in the checkout. The log of the newest run is in build/rig")
    print("\n".join(hands), end="\n" if hands else "")
    return 1 if hands else 0
