"""Tests of ``tools/rig.py``: the page and the status of the camera test rig, with a folder in place of the rig."""

from __future__ import annotations

import fcntl
import http.client
import json
import os
import re
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
import rig as tool  # noqa: E402

PLAN = [
    {"id": i, "name": f"mysets / {i}", "sentence": f"Sentence {i}.", "seconds": 20}
    for i in ("a", "b", "c", "d")
]


def home(tmp_path: Path, lines: list[dict[str, Any]] | None) -> tuple[tool.Rig, Path]:
    """A rig whose ssh runs the words on this computer, in a folder that has one run file with these lines."""
    file = tmp_path / "runs" / "run.jsonl"
    file.parent.mkdir()
    if lines is not None:
        file.write_text("".join(json.dumps(x) + "\n" for x in lines))
    return tool.Rig(["env", f"HOME={tmp_path}", "sh", "-c"]), file


def read(rig: tool.Rig) -> str:
    """The page after one look at the rig, with the connection still open."""
    rig.beats = 0
    rig.read_once(lambda: rig.beats == 2)
    rig.connected = True
    return tool.body(rig)


def test_a_run_with_each_verdict(tmp_path: Path) -> None:
    """The page counts the cases, names the one that runs, and gives the reason of a failure."""
    rig, _ = home(
        tmp_path,
        [
            {"t": 1, "e": "plan", "title": "Release", "cases": PLAN},
            {"t": 2, "e": "start", "id": "a"},
            {"t": 3, "e": "case", "id": "a", "verdict": "PASS", "seconds": 9},
            {"t": 3, "e": "case", "id": "b", "verdict": "FAIL", "reason": "ISO: <b>200"},
            {"t": 4, "e": "start", "id": "c"},
        ],
    )
    text = read(rig)
    assert "Tests are running" in text and "Cases done: 2 of 4" in text
    assert 'viewBox="0 0 4 1"' in text and 'aria-label="Cases done: 2 of 4: 1 passed, 1 failed, 0 not run"' in text
    assert '<rect class="PASS" x="0" width="1"' in text and '<rect class="FAIL" x="1" width="1"' in text
    assert "ISO: &lt;b&gt;200" in text  # and nothing from the rig is markup
    assert "<h2>Now</h2><p><b>mysets / c</b>" in text and "To go (1)" in text
    assert "A pass counts only after the run has ended" in text
    assert tool.lines(rig)[1] == "Cases done: 2 of 4; 1 failed, 0 not run, 1 passed"


@pytest.mark.parametrize("lines", [[], None])
def test_before_the_first_case(
    tmp_path: Path, lines: list[dict[str, Any]] | None
) -> None:
    """An empty file is a job that has only just begun. Without a file there is none on record."""
    rig, _ = home(tmp_path, lines)
    said = "No job on record" if lines is None else "A job is running"
    assert said in read(rig)


def test_a_run_that_was_killed(tmp_path: Path) -> None:
    """The lock tells a run that works from one that stopped without its last line."""
    rig, file = home(
        tmp_path, [{"t": 1, "e": "session", "lock": True}, {"t": 2, "e": "start", "id": "a"}]
    )
    with file.open("a") as run:
        fcntl.flock(run, fcntl.LOCK_EX)
        assert "Tests are running" in read(rig)
    assert "The job stopped before its end" in read(rig)
    assert "Last case seen" in tool.body(rig)


def test_the_camera_is_not_back(tmp_path: Path) -> None:
    """A run that left something on the camera does not look like a good end."""
    rig, _ = home(
        tmp_path,
        [{"t": 1, "e": "tests", "left": ["USB Mode"]}, {"t": 2, "e": "end", "exit": 1}],
    )
    text = read(rig)
    assert "the camera is not as it was" in text and "USB Mode" in text


def test_a_half_line_and_a_new_file(tmp_path: Path) -> None:
    """A line counts once it is whole, and a new run replaces the one before."""
    rig, file = home(tmp_path, [{"t": 1, "e": "start", "id": "a"}])
    with file.open("a") as out:
        out.write('{"t": 2, "e": "ca')
    assert "Cases done: 0" in read(rig)
    with file.open("a") as out:
        out.write('se", "id": "a", "verdict": "PASS"}\n')
    assert "Cases done: 1" in read(rig)
    later = file.with_name("next.jsonl")
    later.write_text("")
    os.utime(later, (file.stat().st_mtime + 9,) * 2)
    assert "A job is running" in read(rig) and not rig.run.results


def test_no_connection(tmp_path: Path) -> None:
    """With the rig off the page says so. After a lost connection it keeps the last state, with its age."""
    off = tool.Rig(["false"])
    off.read_once()
    assert "No contact with the rig yet" in tool.body(off)
    rig, _ = home(tmp_path, [{"t": 1, "e": "start", "id": "a"}])
    read(rig)
    rig.connected = False
    text = tool.body(rig)
    assert "Connection lost. This is from" in text and "Last case seen" in text
    assert "A job was active at the last contact" in text


def test_status(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """``--wait`` comes back when the job has ended. With the rig off, the exit status is 1."""
    rig, _ = home(tmp_path, [{"t": 1, "e": "end", "problem": "the lamp"}])
    assert tool.status(rig, wait=True) == 0
    assert "The job ended early: the lamp" in capsys.readouterr().out
    assert tool.status(tool.Rig(["false"]), wait=False) == 1


def test_a_case_that_hangs(tmp_path: Path) -> None:
    """A case that runs far longer than planned is named, although the run keeps writing."""
    began = time.time() - 300
    rig, _ = home(
        tmp_path,
        [{"t": began, "e": "plan", "cases": PLAN}, {"t": began, "e": "start", "id": "a"}],
    )
    assert "takes much longer than planned" in read(rig)


def test_damaged_lines() -> None:
    """A line that is not ours is left out."""
    rig = tool.Rig(["false"])
    for line in (b"no json", b"[1]", b'{"e": "start"}', b'{"e": "plan", "cases": 3}', b'{"e": "alive"}'):
        rig.take(line)
    assert rig.run.state() == "none"


def test_the_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Another address or another site's form gets nothing. A photo needs a run that ended, and stays in memory."""
    rig, file = home(tmp_path, [{"t": 1, "e": "start", "id": "a"}])
    read(rig)
    hosts: set[str] = set()
    server = ThreadingHTTPServer(("127.0.0.1", 0), tool.handler(rig, hosts))
    good = f"127.0.0.1:{server.server_port}"
    hosts.add(good)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def ask(method: str, path: str, host: str = good, origin: str = "") -> tuple[int, bytes]:
        link = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        link.request(method, path, headers={"Host": host, "Origin": origin})
        answer = link.getresponse()
        found = answer.status, answer.read()
        link.close()
        return found

    monkeypatch.setattr(tool, "PHOTO", r"echo x >> taken; printf '\377\330photo'")
    monkeypatch.chdir(tmp_path)
    try:
        assert ask("GET", "/")[0] == 200
        assert ask("GET", "/", "evil.example")[0] == 403
        assert ask("GET", "/../rig.py")[0] == 404
        ask("POST", "/photo", origin=f"http://{good}")
        assert not (tmp_path / "taken").exists()  # a run is active
        with file.open("a") as out:
            out.write('{"t": 2, "e": "end"}\n')
        read(rig)
        assert ask("POST", "/photo", origin="http://evil.example")[0] == 403
        assert ask("POST", "/photo")[0] == 403
        assert ask("GET", "/photo.jpg")[0] == 404
        assert ask("POST", "/photo", origin=f"http://{good}")[0] == 303
        assert ask("GET", "/photo.jpg") == (200, b"\xff\xd8photo")
        assert (tmp_path / "taken").read_text() == "x\n"
    finally:
        server.shutdown()
        server.server_close()


def test_the_pi_camera_is_busy(tmp_path: Path) -> None:
    """While another program has the lock, the photo fails at once and the page says why."""
    rig, _ = home(tmp_path, [{"t": 1, "e": "end"}])
    (tmp_path / "rig").mkdir()
    (tmp_path / "rig" / "screen.sh").write_text("printf '\\377\\330ok' > \"$1\"\n")
    read(rig)
    rig.command = ["env", "-C", str(tmp_path), "sh", "-c"]
    with (tmp_path / "pi-camera.lock").open("w") as other:
        fcntl.flock(other, fcntl.LOCK_EX)
        rig.take_photo()
        assert rig.photo is None and "Another program" in tool.body(rig)
    rig.take_photo()
    assert rig.photo and rig.photo[1] == b"\xff\xd8ok"


def test_the_look_of_the_other_pages() -> None:
    """The page has the fonts and colors of the website: its copy of the theme holds the same values."""
    theme = (ROOT / "web/packages/ui/src/theme.css").read_text()
    copied = re.findall(r"(--(?:font|color)-[a-z-]+): ?([^;}]+)", tool.STYLE)
    assert copied and [f"{name}: {value.strip()}" for name, value in copied if f"{name}: {value.strip()};" not in theme] == []
