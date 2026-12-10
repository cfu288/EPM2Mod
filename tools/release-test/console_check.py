"""console_check.py NAME [--image BIN] [-j N] [--keep DIR] [--selftest]: the release criterion CON. Research code.

CON: in the emulator, each of the 1,546 inventory lines (console-lines.txt) and the sequence `exp still on`, a shot,
`exp still info` answer on the build as on stock 1.6. The build is the Disable IBIS image build/NAME-no-stabilizer.BIN;
it is made with `uv run epm2mod build make NAME --disable-ibis` when it is missing, or given with --image.

Each boot runs `:` and then one chunk: 12 inventory lines in file order, or the shot sequence. The chunks and the
timing are those of the myset-panel-8 run (experiments/2026-12-09-exp-restore/NOTES.md, section 6), because a line's
answer can depend on the lines before it in the same boot. Each line's prompt and console text are compared after
addresses, heap pointers and numbers of 4 or more digits are masked. Lines in DECLARED may differ.
Prints `PASS      CON` or `FAIL      CON`, then one indented line per undeclared difference. Exit status 0 on PASS.
Run it on a computer with many cores: 260 boots. Needs Node and the om-emu set-up (emulator/README.md).
"""

import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "emulator"))
import emuenv  # noqa: E402

RUNNER = os.path.join(HERE, "console_run.mjs")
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

_P7 = (
    "myset-panel-7 changes it the same way: event order, timing or the flash exposure bias",
    "experiments/2026-12-09-exp-restore/NOTES.md section 6 (stock against stock: 0 differences)",
)
# The only lines that may differ: (line, why, evidence).
DECLARED = [
    ("bc dbginfo", "the IBIS state of the Disable IBIS variant; equal with the standard variant", _P7[1]),
    *(
        (line, *_P7)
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
    ),
]

MASK = re.compile(r"0x[0-9a-fA-F]+|\b[0-9a-fA-F]{5,}\b|\b\d{4,}\b")


def mask(text):
    """Return TEXT with addresses, heap pointers, timers and counters replaced by '#'. Small numbers stay."""
    return MASK.sub("#", text)


def chunks():
    """Return the chunks of lines, one per boot."""
    lines = open(os.path.join(HERE, "console-lines.txt")).read().splitlines()
    return [lines[i : i + CHUNK] for i in range(0, len(lines), CHUNK)] + [SHOT]


def boot(image, chunk):
    """Run one chunk in a fresh boot of IMAGE; return its report lines, `:` first."""
    try:
        p = subprocess.run(
            emuenv.tool_command(RUNNER, [":", *chunk]),
            env=emuenv.tool_env(image),
            capture_output=True,
            text=True,
            timeout=1800,
        )
        out = p.stdout
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("latin-1") if isinstance(e.stdout, bytes) else (e.stdout or "")
    # Split on newlines only: console text can hold U+0085 or U+2028, which splitlines() also splits on.
    return [json.loads(x) for x in out.split("\n") if x.startswith("{")]


def differences(cs, stock, build):
    """Return (lines compared, [(line, what differs)]) for the reports of each chunk on stock and on the build."""
    n, diff = 0, []
    for k, chunk in enumerate(cs):
        for i, line in enumerate([":", *chunk]):
            a = stock[k][i] if i < len(stock[k]) else None
            b = build[k][i] if i < len(build[k]) else None
            n += 1
            if a is None and b is None:
                continue
            if a is None or b is None:
                diff.append((line, f"boot {k}: no report on {'stock' if a is None else 'the build'}"))
            elif a["prompt"] != b["prompt"]:
                diff.append((line, f"boot {k}: prompt back on stock {a['prompt']}, on the build {b['prompt']}"))
            elif mask(a["console"]) != mask(b["console"]):
                diff.append((line, f"boot {k}: the console text differs"))
    return n, diff


def selftest():
    assert mask("p 0x7e44b0da 1612950916 ab12cd 1911 enableS: 1") == "p # # # # enableS: 1"
    rep = lambda c, p=True: {"line": "x", "prompt": p, "console": c}  # noqa: E731
    cs = [["bc dbginfo", "a"]]
    st = [[rep(""), rep("enable: 1"), rep("t 1911")]]
    assert differences(cs, st, [[rep(""), rep("enable: 0"), rep("t 1942")]]) == (
        3,
        [("bc dbginfo", "boot 0: the console text differs")],
    )
    assert differences(cs, st, [[rep(""), rep("enable: 1")]])[1] == [("a", "boot 0: no report on the build")]
    assert len(DECLARED) == 13
    print("selftest ok")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("name", nargs="?")
    ap.add_argument("--image", help="the build's .BIN; default build/NAME-no-stabilizer.BIN, made when missing")
    ap.add_argument("-j", "--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--keep", help="write the reports of both images to this folder (console text: never commit)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.name and not a.image:
        ap.error("give NAME or --image")
    image = a.image or os.path.join(REPO, "build", f"{a.name}-no-stabilizer.BIN")
    if not a.image and not os.path.exists(image):
        subprocess.run(
            ["uv", "run", "epm2mod", "build", "make", a.name, "--disable-ibis"], cwd=REPO, check=True, stdout=sys.stderr
        )
    images = ["stock", image]
    for im in images:
        emuenv.blocks(im)  # unpack once, before the parallel boots
    cs = chunks()
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        runs = {im: [pool.submit(boot, im, c) for c in cs] for im in images}
        reps = {im: [f.result() for f in fs] for im, fs in runs.items()}
    if a.keep:
        os.makedirs(a.keep, exist_ok=True)
        for tag, im in zip(("stock", "build"), images):
            json.dump(reps[im], open(os.path.join(a.keep, f"{tag}.json"), "w"))
    n, diff = differences(cs, reps["stock"], reps[image])
    allowed = {d[0] for d in DECLARED}
    bad = [d for d in diff if d[0] not in allowed]
    print(
        f"{n} lines compared in {len(cs)} boots per image, {len(diff) - len(bad)} declared differences", file=sys.stderr
    )
    print(f"{'FAIL' if bad else 'PASS'}      CON")
    for line, what in bad:
        print(f"          {line}: {what}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
