"""The Myset rows of the mode screen in the boot lab, on the build's Disable IBIS image: a touch on a row loads its
Myset (myset-touch), the label over iAUTO names the Myset that is on (myset-label), and the list shows the saved
Mysets for every cursor place and marks the one that is on (myset-list). A case runs only when the build has its spec.

Each case boots the image from a settings state with ``emulator/boot/touch-probe.mjs`` and reads the dial
state (prm tag 0x9954: 1 P, 53-56 Myset1-4, 49 iAUTO), the Debug Log records and the last screen picture. The cases
and the pixel rules are those of experiments/2026-12-10-myset-touch/NOTES.md sections 3, 5 and 7.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from envs import Measure
from envs import ROOT, Env
import featurelab  # noqa: F401  (puts emulator/ on the path)
import emuenv  # type: ignore[import-not-found]

pytestmark = [
    pytest.mark.on("emulator"),
    pytest.mark.xdist_group("emulator"),
]  # one lab at a time: one image and its states

PROBE = ROOT / "emulator" / "boot" / "touch-probe.mjs"
#: The Debug Log switch tests (`movbu (PST+2),dN`) of myset-panel-14's Myset code, so that the list cases' records
#: reach log_put (in another image the probe forces only the addresses that still hold the test).
LIST_LOGAT = (
    "7E793E7F,7E79954E,7E799643,7E7996B3,7E79974A,7E799B2B,7E7D8D10,7E813C1C,7E813D64"
)
CM = "MENU RIGHT OK DOWN DOWN DOWN RIGHT"
ROW_ON = (
    CM + " DOWN RIGHT DOWN DOWN DOWN DOWN RIGHT DOWN OK MENU MENU"
)  # Custom Menu B, Mysets for iAUTO: On
#: Fn Function: Live Guide -> Myset1. Myset Cycle is one more entry between them, in a build that has it.
FN1 = CM + " DOWN RIGHT RIGHT RIGHT" + " UP" * 7 + " UP_IF_CYCLE OK MENU MENU MENU"
PLACE = "MENU RIGHT RIGHT RIGHT"  # from P: the mode screen, the place of iAUTO
ON2 = PLACE + " DOWN OK"  # Myset2 on by the keys (4 saved)
SETTLE = ["w:1500", "logon"]


def k(*keys: str) -> list[str]:
    """The probe steps that press each key of the space-separated ``keys``."""
    return [f"key:{name}" for group in keys for name in group.split()]


def save(n: int) -> str:
    """The keys that save the current settings to Myset ``n``."""
    return "MENU RIGHT OK RIGHT OK" + " DOWN" * n + " RIGHT OK MENU MENU"


def tap(y: int, code: int = 42, x: int = 180) -> list[str]:
    """A touch at (x, y) on the mode screen and the tap's OK: code 42 a Myset row, 45 the P place."""
    return ["w:600", f"touch:{code}:{x}:{y}", "key:OK", "w:1500"]


TAP_P = tap(90, 45, 540)

#: touch (myset-touch): name -> (state, dial wanted, steps); "P" is the dial that the keys give on P.
TOUCH: dict[str, tuple[str, str, list[str]]] = {
    "4 saved, row 1 (y 130)": ("s4", "53", k(PLACE) + tap(130)),
    "4 saved, row 2 (y 230)": ("s4", "54", k(PLACE) + tap(230)),
    "4 saved, row 3 (y 330)": ("s4", "55", k(PLACE) + tap(330)),
    "4 saved, row 4 (y 430)": ("s4", "56", k(PLACE) + tap(430)),
    "4 saved, the text line (y 40): row 1": ("s4", "53", k(PLACE) + tap(40)),
    "4 saved, down to Myset3, row 2 (y 230)": (
        "s4",
        "54",
        k(PLACE, "DOWN DOWN") + tap(230),
    ),
    "3 saved, row 1 (y 150): Myset2": ("s3", "54", k(PLACE) + tap(150)),
    "3 saved, row 2 (y 300): Myset3": ("s3", "55", k(PLACE) + tap(300)),
    "3 saved, row 3 (y 400): Myset4": ("s3", "56", k(PLACE) + tap(400)),
    "2 saved, row 1 (y 200)": ("s2", "53", k(PLACE) + tap(200)),
    "2 saved, row 2 (y 400)": ("s2", "54", k(PLACE) + tap(400)),
    "cursor on the place, press on P (code 45): P": ("s4", "P", k(PLACE) + TAP_P),
    "1 saved (Myset2), y 430: Myset2": ("s1", "54", k(PLACE) + tap(430)),
    "none saved (the place is iAUTO), y 430: iAUTO": ("s0", "49", k(PLACE) + tap(430)),
}

#: label (myset-label, when the build has no myset-list): name -> (the last myset_label record after the final MENU,
#: steps), from s4. The label's box on the screen must agree: white while a Myset is on.
LABEL: dict[str, tuple[str, list[str]]] = {
    "no Myset on: neutral": ("shown 0 mode 9", k("MENU")),
    "Myset1 on by OK on the place: My1": (
        "shown 1 mode 16",
        k(PLACE, "OK") + ["w:1500", "key:MENU"],
    ),
    "left by the mode screen's keys (DOWN to A, OK): neutral": (
        "shown 0 mode 10",
        k(PLACE, "OK") + ["w:1500"] + k("MENU DOWN OK") + ["w:1500", "key:MENU"],
    ),
    "left by MENU, OK: neutral": (
        "shown 0 mode 9",
        k(PLACE, "OK") + ["w:1500"] + k("MENU OK") + ["w:1500", "key:MENU"],
    ),
    "Myset3 on by a touch on its row: My3": (
        "shown 1 mode 18",
        k(PLACE) + tap(330) + ["key:MENU"],
    ),
    "left by a touch on P: neutral": (
        "shown 0 mode 9",
        k(PLACE) + tap(330) + ["key:MENU"] + TAP_P + ["key:MENU"],
    ),
    "Myset1 on by Fn: My1": (
        "shown 1 mode 16",
        k(FN1) + ["w:600", "key:CUSTOM2", "w:1500", "key:MENU"],
    ),
    "left by Fn: neutral": (
        "shown 0 mode 9",
        k(FN1)
        + ["w:600", "key:CUSTOM2", "w:1500", "key:CUSTOM2", "w:1500", "key:MENU"],
    ),
}

#: list (myset-list): name -> (state, rows, wants, steps). rows: the place's rows on the picture, top to bottom:
#: CUR the strip with the blue row (the cursor's row), on the strip with a black row (the Myset that is on), . the
#: strip, plain; - a dark row, ON a pale blue row (the Myset that is on, the cursor elsewhere); x no cell (iAUTO's
#: picture, or live view). wants: rows=, dial=, loads= (myset_mode records), list= and touch= (text that the last
#: myset_list or myset_touch record holds).
LIST: dict[str, tuple[str, int, dict[str, str], list[str]]] = {
    "open, cursor on P: dark list": (
        "s4",
        4,
        {"rows": "-,-,-,-", "list": "mode 9 entry 6"},
        k("MENU"),
    ),
    "cursor on A: dark list": (
        "s4",
        4,
        {"rows": "-,-,-,-", "list": "entry 7"},
        k("MENU DOWN"),
    ),
    "cursor on S: dark list": (
        "s4",
        4,
        {"rows": "-,-,-,-", "list": "entry 8"},
        k("MENU DOWN DOWN"),
    ),
    "cursor on M: dark list": (
        "s4",
        4,
        {"rows": "-,-,-,-", "list": "entry 9"},
        k("MENU DOWN DOWN DOWN"),
    ),
    "cursor on SETUP: dark list": (
        "s4",
        4,
        {"rows": "-,-,-,-", "list": "entry 10"},
        k("MENU RIGHT"),
    ),
    "cursor on movie: dark list": (
        "s4",
        4,
        {"rows": "-,-,-,-", "list": "entry 5"},
        k("MENU LEFT"),
    ),
    "cursor on the place: the strip, Myset1 blue": (
        "s4",
        4,
        {"rows": "CUR,.,.,.", "list": "entry 3 current 16"},
        k(PLACE),
    ),
    "one saved (Myset2), cursor on P: one dark row": (
        "s1",
        1,
        {"rows": "-", "list": "rows 1"},
        k("MENU"),
    ),
    "none saved, cursor on P: iAUTO, no list": ("s0", 1, {"rows": "x"}, k("MENU")),
    "Myset2 on by keys, open: cursor on P, Myset2 marked": (
        "s4",
        4,
        {"rows": "-,ON,-,-", "dial": "54", "list": "mode 17 entry 6"},
        k(ON2) + ["w:1500", "key:MENU"],
    ),
    "Myset2 on, cursor on the place: Myset2 blue": (
        "s4",
        4,
        {"rows": ".,CUR,.,.", "list": "mode 17 entry 3 current 17"},
        k(ON2) + ["w:1500"] + k(PLACE),
    ),
    "Myset2 on, cursor on the place, DOWN: Myset3 blue, Myset2 black": (
        "s4",
        4,
        {"rows": ".,on,CUR,.", "list": "mode 17 entry 3 current 18"},
        k(ON2) + ["w:1500"] + k(PLACE, "DOWN"),
    ),
    "Myset1 on by Fn: Myset1 marked": (
        "s4",
        4,
        {"rows": "ON,-,-,-", "list": "mode 16"},
        k(FN1) + ["w:600", "key:CUSTOM2", "w:1500", "key:MENU"],
    ),
    "left by Fn: no mark": (
        "s4",
        4,
        {"rows": "-,-,-,-", "list": "mode 9"},
        k(FN1)
        + ["w:600", "key:CUSTOM2", "w:1500", "key:CUSTOM2", "w:1500", "key:MENU"],
    ),
    "left by MENU, OK: no mark": (
        "s4",
        4,
        {"rows": "-,-,-,-", "dial": "1", "list": "mode 9"},
        k(ON2) + ["w:1500"] + k("MENU OK") + ["w:1500", "key:MENU"],
    ),
    "left by keys (DOWN to A, OK): no mark": (
        "s4",
        4,
        {"rows": "-,-,-,-", "dial": "2", "list": "mode 10"},
        k(ON2) + ["w:1500"] + k("MENU DOWN OK") + ["w:1500", "key:MENU"],
    ),
    # a touch on a row with the cursor on another place: that press picks the row, the tap (OK) loads it and closes
    # the screen (no cell left on the live view picture)
    "cursor on P, touch row 1: Myset1, screen closed": (
        "s4",
        4,
        {"rows": "x,x,x,x", "dial": "53", "touch": "result 0 code 42 cell 0"},
        k("MENU") + tap(130),
    ),
    "cursor on P, touch row 4: Myset4, screen closed": (
        "s4",
        4,
        {"rows": "x,x,x,x", "dial": "56", "touch": "cell 3"},
        k("MENU") + tap(430),
    ),
    "cursor on A, touch row 2: Myset2": (
        "s4",
        4,
        {"rows": "x,x,x,x", "dial": "54", "touch": "cell 1"},
        k("MENU DOWN") + tap(230),
    ),
    "cursor on S, touch row 3: Myset3": (
        "s4",
        4,
        {"rows": "x,x,x,x", "dial": "55", "touch": "cell 2"},
        k("MENU DOWN DOWN") + tap(330),
    ),
    "cursor on M, touch row 4: Myset4": (
        "s4",
        4,
        {"rows": "x,x,x,x", "dial": "56", "touch": "cell 3"},
        k("MENU DOWN DOWN DOWN") + tap(430),
    ),
    "cursor on SETUP, touch row 3: Myset3": (
        "s4",
        4,
        {"rows": "x,x,x,x", "dial": "55"},
        k("MENU RIGHT") + tap(330),
    ),
    "cursor on P, row 2's top edge (y 186): Myset2": (
        "s4",
        4,
        {"dial": "54", "touch": "cell 1"},
        k("MENU") + tap(186),
    ),
    "cursor on P, row 2's bottom edge (y 283): Myset2": (
        "s4",
        4,
        {"dial": "54", "touch": "cell 1"},
        k("MENU") + tap(283),
    ),
    "cursor on P, row 1's bottom edge (y 185): Myset1": (
        "s4",
        4,
        {"dial": "53", "touch": "cell 0"},
        k("MENU") + tap(185),
    ),
    "3 saved, cursor on P, row 3 (y 400): Myset4": (
        "s3",
        3,
        {"dial": "56", "touch": "cell 2"},
        k("MENU") + tap(400),
    ),
    "2 saved, cursor on P, row 2 (y 400): Myset2": (
        "s2",
        2,
        {"dial": "54", "touch": "cell 1"},
        k("MENU") + tap(400),
    ),
    "one saved, cursor on P, touch: Myset2": (
        "s1",
        1,
        {"rows": "x", "dial": "54"},
        k("MENU") + tap(300),
    ),
    "none saved, cursor on P, touch: iAUTO (stock)": (
        "s0",
        1,
        {"dial": "49"},
        k("MENU") + tap(300),
    ),
    "after a touch load, MENU: the cursor on the Myset's mode (P), Myset3 marked": (
        "s4",
        4,
        {"rows": "-,-,ON,-", "dial": "55", "list": "mode 18 entry 6"},
        k("MENU") + tap(330) + ["key:MENU"],
    ),
    "Myset2 on, touch its row (cursor on P): no second load, screen closed": (
        "s4",
        4,
        {"rows": "x,x,x,x", "dial": "54", "loads": "1"},
        k(ON2) + ["w:1500", "key:MENU"] + tap(230),
    ),
    "Myset2 on, touch row 4 (cursor on P): Myset4": (
        "s4",
        4,
        {"rows": "x,x,x,x", "dial": "56"},
        k(ON2) + ["w:1500", "key:MENU"] + tap(430),
    ),
    "cursor on S, touch P: P (stock)": (
        "s4",
        4,
        {"dial": "P"},
        k("MENU DOWN DOWN") + TAP_P,
    ),
    "cursor on the place, touch P: P (stock)": (
        "s4",
        4,
        {"dial": "P"},
        k(PLACE) + TAP_P,
    ),
    "keys: the place, DOWN DOWN, OK: Myset3": (
        "s4",
        4,
        {"rows": "x,x,x,x", "dial": "55"},
        k(PLACE, "DOWN DOWN OK") + ["w:1500"],
    ),
}

#: banks: a load and a leave change no Myset bank 1-8 (bank 0 holds the settings from before a Myset). The label
#: build loads Myset3 by a touch from the place, the list build with the cursor on P; both leave by a touch on P.
BANKS = {
    "label": k(PLACE) + tap(330) + ["key:MENU"] + TAP_P,
    "list": k("MENU") + tap(330) + ["key:MENU"] + TAP_P,
}

CASES = (
    [("touch", n) for n in TOUCH]
    + [("label", n) for n in LABEL]
    + [("list", n) for n in LIST]
    + [("banks", "label"), ("banks", "list")]
)


def last(pattern: str, text: str) -> str:
    """The last match of ``pattern``'s group 1 in ``text``, stripped; '' when none."""
    found = re.findall(pattern, text, re.M)
    return found[-1].strip() if found else ""


def dial(output: str) -> str:
    """The dial state the probe printed last."""
    return last(r"^tag 0x9954 = (\d+)", output)


def label_box(shot: Path) -> str:
    """'label' when the label's box (plane x 128-226, y 209-259) is mostly white, else 'none'."""
    im = Image.open(shot).convert("RGB")
    px = [im.getpixel((x, y)) for x in range(130, 225) for y in range(212, 257)]
    white = sum(p in ((254, 254, 254), (255, 255, 255)) for p in px)
    return "label" if white > len(px) // 2 else "none"


def rows(shot: Path, n: int) -> str:
    """The classes of the place's ``n`` rows (cells as panel2.s draws them: height 394 / n, from the bottom)."""
    im = Image.open(shot).convert("RGB")
    pixel: Any = im.getpixel
    h = 394 // n
    top = 480 - n * h
    out = []
    for r in range(n):
        y0 = top + r * h
        bg = [pixel((124, y)) for y in range(y0 + 8, y0 + h - 8, 4)]
        text = [
            pixel((x, y))
            for x in range(140, 220)
            for y in range(y0 + h // 2 - 16, y0 + h // 2 + 16)
        ]
        if all(p == (68, 71, 76) for p in bg):
            out.append("-")
        elif all(p == (218, 228, 252) for p in bg):
            out.append("ON")
        elif all(p == (254, 254, 254) for p in bg):
            blue = sum(1 for p in text if p[2] > 200 and p[0] < 80)
            black = sum(1 for p in text if max(p) < 50)
            out.append("CUR" if blue > 20 else "on" if black > 20 else ".")
        else:
            out.append("x")
    return ",".join(out)


def banks_changed(before: Path, after: Path) -> list[int]:
    """The Myset banks (701 settings in 2 planes each) that differ between two dumps."""
    a, b = (json.loads(p.read_text())["banks"] for p in (before, after))
    n = 2 * 701
    return sorted({i // n for i in range(len(a)) if a[i] != b[i]})


class Lab:
    """The build's Disable IBIS image, its settings states s0-s4 and every case's probe output, run in parallel."""

    def __init__(self, build: str) -> None:
        """Make the image and the states, then run each case that the build's specs ask for."""
        description = json.loads(
            (ROOT / "data" / "builds" / f"{build}.json").read_text()
        )
        specs = {Path(s).stem for s in description.get("specs", [])}
        self.cycle = "myset-cycle" in specs
        self.kinds = {"touch"} if "myset-touch" in specs else set()
        if self.kinds:
            self.kinds |= (
                {"list"}
                if "myset-list" in specs
                else {"label"} if "myset-label" in specs else set()
            )
        self.build, self.out = build, Path(tempfile.mkdtemp(prefix="epm2-mysetlab-"))
        self.results: dict[tuple[str, str], tuple[str, Path]] = {}
        if not self.kinds:
            return
        self.image = ROOT / "build" / f"{build}-no-stabilizer.BIN"
        made = subprocess.run(
            ["uv", "run", "epm2mod", "build", "make", build, "--disable-ibis"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        assert made.returncode == 0, made.stdout + made.stderr
        p = self.out / "p.json"
        state = subprocess.run(
            [str(ROOT / "emulator" / "mkstate"), str(self.image), str(p), "p"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        assert (
            state.returncode == 0
        ), f"no settings state for {self.image}: {state.stdout}{state.stderr}"

        def s(name: str) -> str:
            """The path of a settings state."""
            return str(self.out / f"{name}.json")

        self.probe(str(p), k(ROW_ON), state_out=s("s0"))
        saves = {
            "s1": [save(2)],
            "s2": [save(1), save(2)],
            "s3": [save(2), save(3), save(4)],
        }
        with ThreadPoolExecutor() as pool:
            for job in [
                pool.submit(self.probe, s("s0"), k(*keys), state_out=s(n))
                for n, keys in saves.items()
            ]:
                job.result()
        self.probe(s("s2"), k(save(3), save(4)), state_out=s("s4"))
        self.p_dial = dial(
            self.probe(
                s("s4"), ["w:1500", "key:MENU", "w:600", "key:OK", "w:1500", "tag:9954"]
            )
        )
        with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
            jobs = {
                case: pool.submit(self.case, *case)
                for case in CASES
                if self.applies(*case)
            }
            self.results = {case: job.result() for case, job in jobs.items()}

    def applies(self, kind: str, name: str) -> bool:
        """Whether the build has the case's spec."""
        return (name if kind == "banks" else kind) in self.kinds

    def probe(
        self, state: str, steps: list[str], state_out: str = "", logat: str = ""
    ) -> str:
        """One boot of the image from ``state`` through ``steps``; the probe's output."""
        env = {
            **os.environ,
            "OM_EMU_DIR": emuenv.require_om_emu(),
            "OM_EMU_MODEL": "E101",
        }
        if state_out:
            env["STATE_OUT"] = state_out
        if logat:
            env["LOGAT"] = logat
        done = subprocess.run(
            [
                str(ROOT / "tools" / "node.sh"),
                "node",
                str(PROBE),
                str(self.image),
                state,
                *(
                    s.removesuffix("_IF_CYCLE")
                    for s in steps
                    if self.cycle or s != "key:UP_IF_CYCLE"
                ),
            ],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=900,
        )
        assert done.returncode == 0 and (not state_out or Path(state_out).exists()), (
            done.stdout + done.stderr
        )
        return done.stdout

    def case(self, kind: str, name: str) -> tuple[str, Path]:
        """Run one case; its output and its screen picture (or, for banks, the folder of its dumps)."""
        shot = self.out / (re.sub(r"[^a-zA-Z0-9]", "_", f"{kind}-{name}") + ".png")
        s4 = str(self.out / "s4.json")
        if kind == "touch":
            state, _, steps = TOUCH[name]
            return (
                self.probe(
                    str(self.out / f"{state}.json"), SETTLE + steps + ["tag:9954"]
                ),
                shot,
            )
        if kind == "label":
            return (
                self.probe(s4, SETTLE + LABEL[name][1] + ["w:800", f"shot:{shot}"]),
                shot,
            )
        if kind == "list":
            state, _, _, steps = LIST[name]
            steps = SETTLE + steps + ["w:800", f"shot:{shot}", "tag:9954"]
            return (
                self.probe(str(self.out / f"{state}.json"), steps, logat=LIST_LOGAT),
                shot,
            )
        folder = self.out / f"banks-{name}"
        folder.mkdir()
        head = SETTLE if name == "label" else ["w:1500"]
        steps = (
            head
            + [f"dump:{folder / 'b0.json'}"]
            + BANKS[name]
            + [f"dump:{folder / 'b1.json'}"]
        )
        return self.probe(s4, steps, logat=LIST_LOGAT if name == "list" else ""), folder


def verdict(lab: Lab, kind: str, name: str) -> tuple[Any, Any]:
    """What the case measured and what it wants."""
    output, shot = lab.results[(kind, name)]
    if kind == "touch":
        want = TOUCH[name][1]
        return dial(output), lab.p_dial if want == "P" else want
    if kind == "label":
        want = LABEL[name][0]
        got = last(r"log myset_label ([^|\n]*)", output)
        return (got, label_box(shot)), (
            want,
            "label" if want.startswith("shown 1") else "none",
        )
    if kind == "list":
        _, n, wants, _ = LIST[name]
        seen = {
            "rows": rows(shot, n),
            "dial": dial(output),
            "loads": str(len(re.findall(r"log myset_mode ", output))),
            "list": last(r"(log myset_list [^|\n]*)", output),
            "touch": last(r"(log myset_touch [^|\n]*)", output),
        }
        held = {
            key: (
                seen[key]
                if key in ("rows", "dial", "loads")
                else (value if value in seen[key] else seen[key])
            )
            for key, value in wants.items()
        }
        return held, {
            key: lab.p_dial if value == "P" else value for key, value in wants.items()
        }
    return [b for b in banks_changed(shot / "b0.json", shot / "b1.json") if b != 0], []


@pytest.fixture(scope="module")
def labs() -> dict[str, Lab]:
    """The lab of each build this module ran, made by the first case that needs it."""
    return {}


@pytest.mark.parametrize(("kind", "name"), CASES, ids=[f"{k}:{n}" for k, n in CASES])
def test_mode_screen(
    env: Env, measure: Measure, labs: dict[str, Lab], kind: str, name: str
) -> None:
    """A case of the Myset rows on the mode screen gives the dial state, records and screen it wants."""
    env.need("script")
    if env.build not in labs:
        labs[env.build] = Lab(env.build)
    lab = labs[env.build]
    if not lab.applies(kind, name):
        pytest.skip(f"{env.build} has no myset-{name if kind == 'banks' else kind}")
    got, want = verdict(lab, kind, name)
    measure(f"{kind}: {name}", got, want)
