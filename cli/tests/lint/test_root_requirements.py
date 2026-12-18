"""The root entry's pinned requirements are what uv.lock locks: the owner installs them with pip and their hashes."""

from __future__ import annotations

import shlex
import subprocess

from support import ROOT

REQUIREMENTS = ROOT / "tools" / "root" / "requirements.txt"


def test_the_requirements_match_the_lock() -> None:
    command = REQUIREMENTS.read_text().splitlines()[1].lstrip("# ")
    argv = shlex.split(command)
    assert argv[:2] == ["uv", "export"] and "--frozen" in argv
    out = argv.index("-o")
    done = subprocess.run(
        argv[:out] + argv[out + 2 :] + ["--quiet"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    body = REQUIREMENTS.read_text().split("\n", 2)[2]
    assert done.stdout.split("\n", 2)[2] == body, (
        "tools/root/requirements.txt is out of date: run "
        "uv export --frozen --package epm2mod --extra usb --no-dev --no-emit-project -o tools/root/requirements.txt"
    )
