"""The firmware gate of the build under test (--build, default the pinned build) in the emulator: the checks that
must pass before a build reaches a camera (docs/dev/testing.md, "What keeps the camera safe").
"""

from __future__ import annotations

import json

import pytest

from checks import Measure
from envs import ROOT, Env

pytestmark = pytest.mark.xdist_group(
    "emulator"
)  # one lab at a time: the checks share the build's image


def _tool(env: Env, *args: str, timeout: float = 3600) -> tuple[int, str]:
    """Run a checkout command in the emulator environment; return its exit status and output."""
    env.need("script")
    done = env.tool(*args, timeout=timeout)  # type: ignore[attr-defined]
    return done.returncode, done.stdout + done.stderr


def test_load_order(env: Env, measure: Measure) -> None:
    """No code that runs early in start-up jumps to code the camera loads later."""
    status, out = _tool(
        env, "python", "emulator/hookcheck.py", f"data/builds/{env.build}.json"
    )
    measure("hookcheck exit status", status, 0)


def test_starts_and_updates(env: Env, measure: Measure) -> None:
    """The Disable IBIS image starts as stock does, and the camera can still load a firmware update from it."""
    status, out = _tool(env, "epm2mod", "build", "check", env.build, "--disable-ibis")
    if status == 3:  # not made yet
        _tool(env, "epm2mod", "build", "make", env.build, "--disable-ibis")
        status, out = _tool(
            env, "epm2mod", "build", "check", env.build, "--disable-ibis"
        )
    measure("build check exit status", status, 0)


def test_touch_and_list(env: Env, measure: Measure) -> None:
    """A touch on a Myset row of the mode screen loads that Myset, and the list marks the Myset that is on."""
    status, out = _tool(env, "bash", "tools/release-test/lab/run.sh", env.build)
    if "nothing to check" in out:
        pytest.skip(f"{env.build} has no myset-touch")
    measure(
        "lab cases that failed",
        [x for x in out.splitlines() if x.startswith("FAIL")],
        [],
    )


@pytest.mark.slow
def test_console_as_stock(env: Env, measure: Measure) -> None:
    """Every console and sdk api command answers as on the stock camera."""
    status, out = _tool(env, "python", "tools/release-test/console_check.py", env.build)
    measure(
        "console check",
        "PASS" if status == 0 else out.strip().splitlines()[-4:],
        "PASS",
    )


@pytest.mark.slow
def test_menus_as_base(env: Env, measure: Measure) -> None:
    """Every menu screen equals the base build's, apart from the screens the build declares."""
    description = json.loads(
        (ROOT / "data" / "builds" / f"{env.build}.json").read_text()
    )
    base = description.get("menu_differs", {}).get("base")
    if not base:
        pytest.skip(f"{env.build} names no base build in menu_differs")
    crawl = "build/emu/out/crawl/p-nocard-full"
    builds = [f"data/builds/{b}.json" for b in (base, env.build)]
    status, out = _tool(
        env, "zsh", "emulator/boot/crawl-all.sh", "p-nocard-full", *builds, timeout=7200
    )
    assert status == 0, out[-2000:]
    lists = []
    for b in (base, env.build):
        lists.append(f"{env.scratch}/{b}.tsv")  # type: ignore[attr-defined]
        status, out = _tool(
            env, "python", "emulator/menucheck.py", "hashes", f"{crawl}/{b}", lists[-1]
        )
        assert status == 0, out[-2000:]
    status, out = _tool(
        env,
        "python",
        "emulator/menucheck.py",
        "compare",
        *lists,
        "--description",
        builds[1],
    )
    verdict = [x for x in out.splitlines() if x.startswith(("PASS", "FAIL"))]
    measure(
        "menu comparison", verdict[-1].split(":")[0] if verdict else out[-300:], "PASS"
    )
