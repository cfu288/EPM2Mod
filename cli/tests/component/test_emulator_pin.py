"""The tests run only on the emulator commit that the checkout pins (``emulator/emuenv.py``)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import featurelab  # noqa: F401  (puts emulator/ on the path)
import emuenv  # type: ignore[import-not-found]


def git(folder: Path, *args: str) -> str:
    """Run git in ``folder`` without the user's configuration; its output."""
    names = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    done = subprocess.run(["git", "-C", str(folder), *names, *args], capture_output=True, text=True, check=True)
    return done.stdout.strip()


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, list[str]]:
    """A checkout that pins the first of its emulator's two commits: the checkout, the emulator, the commits."""
    for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
        monkeypatch.delenv(name, raising=False)
    emulator = tmp_path / "emulator" / "om-emu"
    emulator.mkdir(parents=True)
    git(tmp_path, "init", "-q")
    git(emulator, "init", "-q")
    commits = []
    for text in ("one", "two"):
        git(emulator, "commit", "-q", "--allow-empty", "--no-verify", "-m", text)
        commits.append(git(emulator, "rev-parse", "HEAD"))
    git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{commits[0]},emulator/om-emu")
    return tmp_path, emulator, commits


def test_another_commit_is_refused(checkout: tuple[Path, Path, list[str]]) -> None:
    repo, emulator, (pinned, other) = checkout
    problem = emuenv.commit_problem(str(repo), str(emulator))
    assert other[:9] in problem and pinned[:9] in problem
    git(emulator, "checkout", "-q", pinned)
    assert emuenv.commit_problem(str(repo), str(emulator)) == ""


def test_a_folder_chosen_on_purpose_is_not_checked(checkout: tuple[Path, Path, list[str]], tmp_path: Path) -> None:
    repo, _, _ = checkout
    other = tmp_path / "mine"
    other.mkdir()
    assert emuenv.commit_problem(str(repo), str(other)) == ""


def test_a_git_hook_does_not_hide_the_commit(checkout: tuple[Path, Path, list[str]], monkeypatch: pytest.MonkeyPatch) -> None:
    """A hook sets GIT_DIR, and git then answers for the checkout, whatever folder it is asked about."""
    repo, emulator, (_, other) = checkout
    monkeypatch.setenv("GIT_DIR", str(repo / ".git"))
    assert other[:9] in emuenv.commit_problem(str(repo), str(emulator))
