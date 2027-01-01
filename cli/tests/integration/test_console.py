"""The console as on stock (criterion CON): each of the 1,546 inventory lines (emulator/boot/console-lines.txt)
and the sequence ``exp still on``, a shot, ``exp still info`` answer on the build's Disable IBIS image as on stock 1.6.

Each boot runs ``:`` and then one chunk: 12 inventory lines in file order, or the shot sequence. The chunks and the
timing are those of the myset-panel-8 run (experiments/2026-12-09-exp-restore/NOTES.md, section 6), because a line's
answer can depend on the lines before it in the same boot. Each line's prompt and console text are compared after
addresses, heap pointers and numbers of 4 or more digits are masked. Lines in DECLARED may differ. 260 boots: run it
on a computer with many cores.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest

from envs import Measure
from envs import ROOT, Env

sys.path.insert(0, str(ROOT / "emulator"))
import emuenv  # type: ignore[import-not-found]  # noqa: E402

#: The whole module on the lab's one worker: it uses the lab's shared files (conftest.ungrouped).
pytestmark = [pytest.mark.on("emulator"), pytest.mark.xdist_group("emulator")]

SCRIPTS = ROOT / "emulator" / "boot"
RUNNER = SCRIPTS / "console_run.mjs"
CHUNK = 12
SHOT = [
    "exp still on",
    "@hold S1",
    "@hold S2",
    "@wait 1500",
    "@free S2",
    "@free S1",
    "exp still info",
    "exp movie aeprm",
    "exp all",
    "sdk 1 dispHistory",
]
_P7 = "myset-panel-7 changes it the same way: event order, timing or the flash exposure bias"
#: The only lines that may differ, and why (stock against stock: 0 differences, NOTES section 6).
DECLARED = {
    "bc dbginfo": "the IBIS state of the Disable IBIS variant; equal with the standard variant",
    **{
        line: _P7
        for line in (
            "sdk dbgall",
            "sdk dbgfw",
            "sdk shutdown_api",
            "dbgall",
            "sdk api M09 1 1 1 1",
            "sdk api l10 1 1 1 1 1 1 1",
            "sdk api l11",
            "sdk api l11 1 1 1 1 1 1 1",
            "sdk api l12",
            "sdk api m01",
            "sdk api m01 1 1 1 1",
            "sdk api m02",
        )
    },
    **{
        line: "Sharpness in RAW Data Edit has its code in the place of this command of the PENPAL accessory"
        for line in (
            "sdk api p03",
            "sdk api p03 1 1 1 1",
            "sdk api p05",
            "sdk api p05 1 1 1 1",
            "sdk api p06",
            "sdk api p07",
            "sdk api p08",
            "sdk api p09",
            "sdk api p09 1 1 1 1",
            "sdk api p10",
            "sdk api p11",
        )
    },
    **{
        line: "Our code is in the place of this command of CustomPrint. The owner is okay with removing print commands and "
        "developer tools for printing (2026-12-30)"
        for line in (
            "sdk api n01",
            "sdk api n02",
            "sdk api n03",
            "sdk api n03 1 1 1 1",
            "sdk api n04",
            "sdk api n05",
            "sdk api n05 1 1 1 1",
            "sdk api n06",
            "sdk api n06 1 1 1 1",
            "sdk api n07",
            "sdk api n07 1 1 1 1",
            "sdk api n08",
            "sdk api n09",
            "sdk api n09 1 1 1 1",
            "sdk api n10",
            "sdk api n10 1 1 1 1",
            "sdk api n11",
            "sdk api n12",
            "sdk api n12 1 1 1 1",
            "sdk api n26",
            "sdk api n28",
            "sdk api n28 1 1 1 1",
            "sdk api n29",
            "sdk api n30",
            "sdk api n31",
            "sdk api n32",
            "sdk api n33",
            "sdk api n34",
        )
    },
    "sdk api n13 1 1 1 1": "works, and prints values that n12 set on stock; n12 is one of the removed print commands "
    "(owner, 2026-12-30)",
    **{
        line: "Playback over USB has its code in the place of this command of the PENPAL accessory"
        for line in ("sdk api p04", "sdk api p34")
    },
    **{
        line: "`flash running` prints without end, also after the next lines; only the place where one line's text ends "
        "moves by a byte or a loop, and the joined text is as on stock"
        for line in ("flash running", "flash speed", "flash trace")
    },
    **{
        line: "Saturation in RAW Data Edit has its code in the place of this command of the PENPAL accessory"
        for line in (
            "sdk api p01",
            "sdk api p01 1 1 1 1",
            "sdk api p32",
            "sdk api p32 1 1 1 1 1",
            "sdk api p33",
            "sdk api p33 1 1 1 1 1",
        )
    },
    **{
        line: "the edits of RAW Data Edit have their code in the place of this command of the PENPAL accessory"
        for line in (
            "sdk api p13",
            "sdk api p13 1 1 1 1",
            "sdk api p14",
            "sdk api p15",
            "sdk api p16",
            "sdk api p17",
            "sdk api p17 1 1 1 1",
            "sdk api p18",
            "sdk api p19",
            "sdk api p19 1 1 1 1",
            "sdk api p20",
            "sdk api p20 1 1 1 1",
            "sdk api p21",
            "sdk api p22",
            "sdk api p23",
            "sdk api p23 1 1 1 1",
            "sdk api p24",
            "sdk api p25",
            "sdk api p25 1 1 1 1",
            "sdk api p26",
            "sdk api p27",
            "sdk api p28",
            "sdk api p28 1 1 1 1",
            "sdk api p29",
            "sdk api p30",
            "sdk api p30 1 1 1 1",
            "sdk api p31",
            "sdk api p31 1 1 1 1 1",
        )
    },
}
MASK = re.compile(r"0x[0-9a-fA-F]+|\b[0-9a-fA-F]{5,}\b|\b\d{4,}\b")

Report = list[dict[str, Any]]


def mask(text: str) -> str:
    """``text`` with addresses, heap pointers, timers and counters replaced by '#'. Small numbers stay."""
    return MASK.sub("#", text)


def chunks() -> list[list[str]]:
    """The chunks of lines, one per boot."""
    lines = (SCRIPTS / "console-lines.txt").read_text().splitlines()
    return [lines[i : i + CHUNK] for i in range(0, len(lines), CHUNK)] + [SHOT]


def boot(image: str, chunk: list[str]) -> Report:
    """Run one chunk in a fresh boot of ``image``; its report lines, ``:`` first."""
    try:
        out = subprocess.run(
            emuenv.tool_command(str(RUNNER), [":", *chunk]),
            env=emuenv.tool_env(image),
            capture_output=True,
            text=True,
            timeout=1800,
        ).stdout
    except subprocess.TimeoutExpired as e:
        raw = e.stdout or b""
        out = raw.decode("latin-1") if isinstance(raw, bytes) else raw
    # newlines only: console text can hold U+0085 or U+2028, which splitlines() also splits on
    return [json.loads(x) for x in out.split("\n") if x.startswith("{")]


def differences(
    cs: list[list[str]], stock: list[Report], build: list[Report]
) -> tuple[int, list[tuple[str, str]]]:
    """(lines compared, [(line, what differs)]) for the reports of each chunk on stock and on the build."""
    n, diff = 0, []
    for c, chunk in enumerate(cs):
        for i, line in enumerate([":", *chunk]):
            a = stock[c][i] if i < len(stock[c]) else None
            b = build[c][i] if i < len(build[c]) else None
            n += 1
            if a is None and b is None:
                continue
            if a is None or b is None:
                which = "stock" if a is None else "the build"
                diff.append((line, f"boot {c}: no report on {which}"))
            elif a["prompt"] != b["prompt"]:
                diff.append(
                    (
                        line,
                        f"boot {c}: prompt back on stock {a['prompt']}, on the build {b['prompt']}",
                    )
                )
            elif mask(a["console"]) != mask(b["console"]):
                diff.append((line, f"boot {c}: the console text differs"))
    return n, diff


def test_compare_masks_numbers_and_names_the_line() -> None:
    """The comparison masks addresses and counters, and names a line whose text or report differs."""
    assert (
        mask("p 0x7e44b0da 1612950916 ab12cd 1911 enableS: 1") == "p # # # # enableS: 1"
    )

    def rep(console: str) -> dict[str, Any]:
        """One line's report."""
        return {"line": "x", "prompt": True, "console": console}

    cs = [["bc dbginfo", "a"]]
    stock = [[rep(""), rep("enable: 1"), rep("t 1911")]]
    changed = [[rep(""), rep("enable: 0"), rep("t 1942")]]
    assert differences(cs, stock, changed) == (
        3,
        [("bc dbginfo", "boot 0: the console text differs")],
    )
    short = [[rep(""), rep("enable: 1")]]
    assert differences(cs, stock, short)[1] == [("a", "boot 0: no report on the build")]


@pytest.mark.when("slow")
def test_console_as_stock(env: Env, measure: Measure) -> None:
    """Every console and sdk api command answers as on the stock camera."""
    env.need("script")
    image = ROOT / "build" / f"{env.build}-no-stabilizer.BIN"
    if not image.exists():
        made = env.tool("epm2mod", "build", "make", env.build, "--disable-ibis")  # type: ignore[attr-defined]
        assert made.returncode == 0, made.stdout + made.stderr
    images = ["stock", str(image)]
    for im in images:
        emuenv.blocks(im)  # unpack once, before the parallel boots
    cs = chunks()
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        runs = {im: [pool.submit(boot, im, c) for c in cs] for im in images}
        reports = {im: [f.result() for f in fs] for im, fs in runs.items()}
    n, diff = differences(cs, reports["stock"], reports[str(image)])
    measure(
        f"undeclared differences in {n} lines",
        [f"{line}: {what}" for line, what in diff if line not in DECLARED],
        [],
    )
