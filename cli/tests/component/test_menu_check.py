"""``tools/menu-check.sh release NAME`` skips the crawl only when the base commit records the same pass and nothing it read
has changed.

The script runs in a small repository of its own. A stand-in for ``uv`` makes each image from a text file and passes each
comparison, and a stand-in for the crawl leaves a file that shows that it ran.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from support import ROOT

UV = """#!/bin/sh
case "$*" in
  *"build make"*) for name; do :; done; mkdir -p build; cp "images/$name" "build/$name.BIN" ;;
  *" hashes "*) for file; do :; done; echo screen > "$file" ;;
esac
"""
DECLARED = "docs/release-tests/new.json"


class Repository:
    """A repository with a last release (build ``old``) and a pinned build ``new`` whose pass main records."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.write("tools/menu-check.sh", (ROOT / "tools" / "menu-check.sh").read_text(), 0o755)
        self.write("emulator/boot/crawl-all.sh", "#!/bin/sh\nmkdir -p build\ntouch build/crawled\n", 0o755)
        self.write("bin/uv", UV, 0o755)
        self.write("tools/node.sh", "")
        self.write(".nvmrc", "26")
        self.write(".gitignore", "build/\n")
        for name in ("old", "new"):
            self.write(f"images/{name}", name)
            self.write(f"data/builds/{name}.json", "{}")
        self.pin("old")
        self.git("init", "-q", "-b", "main")
        self.commit("release")
        self.git("tag", "v2026.01.01")
        self.pin("new")
        self.write(DECLARED, json.dumps({"menu_differs": {"screens": ["a"]}}))
        self.commit("pin")
        assert self.crawls()  # this run records the pass
        self.commit("record")

    def write(self, path: str, text: str, mode: int = 0o644) -> None:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        file.chmod(mode)

    def pin(self, name: str) -> None:
        self.write("data/pinned-build.json", json.dumps({"build": f"data/builds/{name}.json"}))

    def git(self, *args: str) -> None:
        who = ["-c", "user.name=test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", *who, *args], cwd=self.root, check=True, capture_output=True)

    def commit(self, text: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "--allow-empty", "-m", text)

    def crawls(self, base: str | None = "main") -> bool:
        """Run the comparison; return whether it crawled."""
        env = {k: v for k, v in os.environ.items() if k not in ("CI_BASE", "EMU_OUT", "EMU_STATE")}
        env["PATH"] = f"{self.root / 'bin'}:{env['PATH']}"
        shutil.rmtree(self.root / "build", ignore_errors=True)
        done = subprocess.run(
            ["tools/menu-check.sh", "release", "new"],
            cwd=self.root,
            env=env | ({"CI_BASE": base} if base else {}),
            capture_output=True,
            text=True,
        )
        assert done.returncode == 0, done.stdout + done.stderr
        return (self.root / "build" / "crawled").exists()


@pytest.fixture
def repository(tmp_path: Path) -> Repository:
    made = Repository(tmp_path)
    made.git("switch", "-q", "-c", "change")
    return made


def test_an_unrelated_change_does_not_crawl_again(repository: Repository) -> None:
    repository.write("README.md", "text")
    repository.commit("unrelated")
    assert not repository.crawls()


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("images/new", "another image"),
        ("images/old", "another image of the last release"),
        ("emulator/boot/crawl.mjs", "another crawl"),
        ("tools/node.sh", "another Node"),
        (DECLARED, json.dumps({"menu_differs": {"screens": ["a", "b"]}})),
    ],
)
def test_a_change_of_what_the_comparison_reads_crawls(repository: Repository, path: str, text: str) -> None:
    repository.write(path, text)
    repository.commit("change")
    assert repository.crawls()


def test_a_record_that_only_the_change_holds_is_not_proof(repository: Repository) -> None:
    repository.write("images/new", "another image")
    repository.crawls()  # records the pass of the new image, on the branch only
    repository.commit("image and its record")
    assert repository.crawls()


def test_a_run_by_hand_crawls(repository: Repository) -> None:
    assert repository.crawls(base=None)
