"""Helpers that the test modules share."""

from __future__ import annotations

import contextlib
import io
import json
import os
import struct
import subprocess
import sys
import threading
import unittest
import urllib.request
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


def firmware_map() -> None:
    """Make build/map with tools/fwmap.py, the step of ``uv run epm2mod repo init``, when it is absent or stale.

    Needs Olympus's firmware and the MN103 objdump.

    Raises:
        AssertionError: if the map tool fails; the text holds its output.
    """
    tool = ROOT / "tools" / "fwmap.py"
    # --if-stale: one build at a time; a test that waited for another's build finds the map fresh
    made = subprocess.run(
        [sys.executable, tool, "build", "--if-stale"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if made.returncode != 0:
        raise AssertionError(
            f"tools/fwmap.py build failed, so the firmware map is missing:\n{made.stdout}{made.stderr}"
        )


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


def camera_check(
    cid: str = "SHUT", measured: Any = 0, expected: Any = 0
) -> dict[str, Any]:
    """One check result as the suite keeps it (conftest.py), run on the camera with one measure."""
    snap = {
        "shutter": 10,
        "usb_connects": 1,
        "live_view_min": 0.0,
        "setup": {"os": "test"},
    }
    return {
        "id": cid,
        "scenario": "the shutter count holds",
        "outcome": "passed" if measured == expected else "failed",
        "reason": "",
        "unit": "release-1",
        "measures": [{"field": "shutter", "measured": measured, "expected": expected}],
        "side_effects": {
            "env": "camera",
            "before": snap,
            "after": dict(snap, live_view_min=2.0),
            "changed": ["live_view_min"],
            "samples": [{"t": 1.0, "temperature": {"state": "SAFE"}, "card_files": 3}],
        },
    }


def firmware_code(specs: list[str]) -> dict[int, bytes]:
    """Return what ``specs`` (repository paths) write into block 0, as peek reads it: {even uncached address: bytes}."""
    code = {}
    for spec in specs:
        for op in json.loads((ROOT / spec).read_text())["ops"]:
            if op["type"] == "bytes" and op["block"] == 0:
                # block 0 runs at 0x7E421020; peek reads its uncached view, 0x40000000 higher
                at, data = 0xBE421020 + int(op["offset"], 0), bytes.fromhex(op["new"])
                code[at & ~1] = bytes(at & 1) + data
    return code


def write_camera_run(folder: Path, build: str, sha256: str, name: str = "pin") -> Path:
    """Write into ``folder`` (the camera runs folder) a passing record of a camera run of ``build``; return it."""
    from epm2mod import camruns

    budget: dict[str, float] = {
        "shutter": 1,
        "flashes": 0,
        "replugs": 0,
        "live_view_min": 8,
    }
    doc = camruns.make(
        name, "2026-11-10", build, "2026.11.10", [sha256], [camera_check()], budget
    )
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"2026-11-10-{name}-{build}.json"
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return path


def write_plan(folder: Path, build: str) -> None:
    """Write into ``folder`` (the release test plans folder) a plan of ``build`` that leaves no test to another run."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{build}.md").write_text(f"# Release test plan for {build}\n")


#: The built-in viewer's read timeout (s): longer than a session's start, 6.07 s on the camera (2026-12-13).
READ_TIMEOUT = 30.0


def read_stream(url: str, stop: threading.Event, counts: dict[str, int]) -> None:
    """Read the motion JPEG stream at ``url`` until ``stop``, counting its JPEG parts in ``counts["parts"]``.

    A built-in viewer for runs with no OBS (check W7), started in a thread. It reconnects after an error.

    Args:
        url: The stream's address.
        stop: Ends the reading when set.
        counts: Gets "parts", the JPEG parts read, and "errors".

    Camera:
        None: reads the computer's own server.
    """
    counts.setdefault("parts", 0)
    counts.setdefault("errors", 0)
    while not stop.is_set():
        try:
            # longer than a session's start (6.07 s on the camera): the first part comes only then
            with urllib.request.urlopen(url, timeout=READ_TIMEOUT) as answer:
                while not stop.is_set():
                    head = answer.readline()
                    if not head:
                        break
                    if head.lower().startswith(b"content-length:"):
                        length = int(head.split(b":")[1])
                        answer.readline()
                        answer.read(length)
                        counts["parts"] += 1
        except OSError as error:
            # the kind too: the 180 s run of 2026-12-13 logged one error and nothing else
            counts["errors"] += 1
            kind = f"error {type(error).__name__}"
            counts[kind] = counts.get(kind, 0) + 1
            stop.wait(1.0)
