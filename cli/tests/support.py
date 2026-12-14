"""Helpers that the test modules share."""

from __future__ import annotations

import contextlib
import io
import json
import os
import struct
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
# Some tests run a command as a user does in the checkout, where the command finds the project from the working
# folder. So the tests' results do not depend on where the test run was started.
os.chdir(ROOT)
if str(ROOT / "cli" / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "cli" / "src"))

from epm2mod import cli, container  # noqa: E402
from epm2mod.paths import MANIFEST  # noqa: E402

STOCK_NEEDED = "needs Olympus's firmware (uv run epm2mod repo fetch-stock)"
APP_NEEDED = "needs the built app page (cd web && npm ci && npm run build:app)"
OBJDUMP_NEEDED = "needs the MN103 objdump (uv run epm2mod repo init)"
MAP_NEEDED = "needs the firmware map, build/map (uv run epm2mod repo init)"


def needs(present: object, what: str) -> Callable[[type], type]:
    """Return a class decorator for tests that need a file which git does not hold.

    With the file absent the tests are skipped, and ``what`` (the input and
    the command that makes it) is the reason. When the environment has ``CI``
    they fail instead: a run that must prove everything does not skip.
    """
    if present:
        return lambda cls: cls
    if not os.environ.get("CI"):
        return unittest.skip(what)

    def fail(cls: type) -> type:
        def test_input(self: unittest.TestCase) -> None:
            self.fail(f"{cls.__name__} cannot run: {what}")

        return type(cls.__name__, (unittest.TestCase,), {"test_input": test_input})

    return fail


def changed_data() -> set[str] | None:
    """Return the paths under ``data/`` that differ from the merge base with origin's main.

    The paths are relative to the root. Files that git does not hold yet count.
    The result is None when git cannot say (no clone, no ``origin/main``): the
    caller then takes every file as changed.
    """

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout

    try:
        base = git("merge-base", "origin/main", "HEAD").strip()
        listed = git("diff", "--name-only", "--no-renames", base, "--", "data")
        listed += git("ls-files", "--others", "--exclude-standard", "--", "data")
    except (OSError, subprocess.CalledProcessError):
        return None
    return set(listed.splitlines())


def write_manifest(folder: Path, **changes: Any) -> Path:
    """Write into ``folder`` the checkout's project manifest with ``changes``; return the folder."""
    raw = json.loads((ROOT / MANIFEST).read_text(encoding="utf-8")) | changes
    folder.mkdir(parents=True, exist_ok=True)
    (folder / MANIFEST).write_text(json.dumps(raw, indent=1) + "\n", encoding="utf-8")
    return folder


def run_cli(*argv: str) -> tuple[int, str, str]:
    """Run ``epm2mod`` with ``argv`` and return ``(exit_status, stdout, stderr)``."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        status = cli.main(list(argv))
    return status, out.getvalue(), err.getvalue()


def make_container(payloads: list[bytes], tail: bytes = b"TAIL") -> bytes:
    """Return a valid firmware container with the given unscrambled payloads.

    Block ``i`` gets the load address ``0x1000 * (i + 1)`` and the kind
    ``0x0100 + i``. Every header names the E-PM2's model, ``10 10``.
    """
    blocks = []
    for index, payload in enumerate(payloads):
        header = bytearray(container.HEADER_SIZE)
        header[0:2] = container.MAGIC
        header[2:4] = b"\x10\x10"
        struct.pack_into("<I", header, 8, 0x1000 * (index + 1))
        struct.pack_into("<I", header, 12, len(payload))
        struct.pack_into("<H", header, 20, 0x0100 + index)
        trailer = bytes(header[:28]) + bytes(4)
        blocks.append(container.Block(0, bytes(header), trailer, payload, False))
    return container.serialize(container.Container(tuple(blocks), tail))
