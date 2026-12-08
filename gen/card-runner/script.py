"""Card runner scripts: write, check, stage and compare them. A developer tool for the card runner, never in a release
(experiments/2026-12-08-combined-2/NOTES.md).

    uv run python gen/card-runner/script.py expand SRC OUT.TXT
    uv run python gen/card-runner/script.py check SCRIPT.TXT [--record] [--looks EPM2LOOK.BIN] [--allow NAME ...]
    uv run python gen/card-runner/script.py stage SCRIPT.TXT CARDDIR [--name EPM2CMD.TXT] [--looks EPM2LOOK.BIN]
    uv run python gen/card-runner/script.py compare CAMERA_LOG.json SCRIPT.TXT
    uv run python gen/card-runner/script.py blocklist

expand: a source line `key K1 K2 ...` becomes, per key, its press and release words (`app evstat`, the only route the
camera's runner takes for the navigation keys) and a `wait W` after each key (W from `wait-keys W`, default 0.3); other
lines are copied.

check: (1) each line as the camera's runner checks it (allow.py's model of the compiled table); (2) the script run by
the runner itself in the emulator on data/builds/combined-2.json, armed by the row as the owner does, twice: from the lab state, and from a state after a walk that left the menus at other rows; (3) refuses the script when a run does not end with status 0,
the lab stops, a screen it reaches is a destructive one (destructive.json: Card Setup, Reset, a Myset's Set/Reset,
Pixel Mapping, Firmware; a name given in the script as `#!allow NAME`, or with --allow, is let through: only that
screen, and "Myset banks" or "settings" for the two effect checks), a card file other than EPM2CMD.LOG and EPM2LOG.BIN
changes or goes, a Myset bank changes, a setting differs at the end from its value before, or the two runs' screens
differ; (4) with an expectation file SCRIPT.expect.json (written by --record after the screens were looked at), refuses
it when the screen sequence differs from it. Exit status 0 = pass.

stage: check, then copy the script to CARDDIR (and EPM2LOOK.BIN); refuses otherwise.

compare: the camera's Debug Log (`epm2mod log EPM2LOG.BIN --json`) against the expectation: line by line the GUI
state before each line on the camera and in the emulator, and the first line where they differ.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import allow as A  # noqa: E402

BUILD = "combined-2"
STATE = os.path.join(ROOT, "build", "emu", "state", "%s-log.json" % BUILD)
LOG_PUT = 0x7E4C9531          # log_put of log-menu (the third block header 0xcff0f2e6 from 0x7E4C9514; mkspec.py)
LAST = 0x7E4FD096             # PST+86: the runner's last GUI state (u16)
IDS = {"cmd_start": 3329, "cmd_line": 3330, "cmd_done": 3331, "cmd_end": 3332, "gui_state": 5}
KEYS = {"OK": 4, "UP": 5, "DOWN": 6, "LEFT": 7, "RIGHT": 8, "MENU": 0x89, "INFO": 0x1205}
D9, D6 = ["DOWN"] * 9, ["DOWN"] * 6
# Custom Menu J, Run EPM2CMD.TXT, On: the owner's arm (then MENU until live view, by the replay)
ARM = ["MENU", "RIGHT", "OK", "DOWN", "DOWN", "DOWN", "RIGHT"] + D9 + ["RIGHT"] + D6 + ["DOWN", "RIGHT", "DOWN", "OK"]
# another menu history, menus only: Shooting Menu 2 at RC Mode, Bracketing at HDR BKT; then MENU until live view and
# power off (replay.mjs): the state the second run of a check starts from
PRE = ["MENU", "RIGHT", "OK", "DOWN", "RIGHT", "DOWN", "DOWN", "RIGHT"] + ["DOWN"] * 5 + ["MENU", "DOWN", "DOWN", "DOWN"]
DESTRUCTIVE = os.path.join(HERE, "destructive.json")
SETD0 = [[0x7ECD1D9F, 1]]     # the stand-in for start check 15 (experiments/2026-12-04-myset-latch NOTES 1)
KEEP_FILES = {"/EPM2CMD.LOG", "/EPM2LOG.BIN"}
SETTLE = {448}                # the runner's row: On -> Off at the arm


def expand(src: str) -> str:
    """Return the script for a source: `key K...` lines become press, release and a wait per key."""
    out, w = [], "0.3"
    for line in src.splitlines():
        if line.startswith("wait-keys "):
            w = line.split()[1]
        elif line.startswith("key "):
            for k in line.split()[1:]:
                out += ["app evstat %x" % (0x02000000 | KEYS[k]), "app evstat %x" % (0x02010000 | KEYS[k])]
                out += ["wait " + w] if w != "0" else []
        else:
            out.append(line)
    return "\n".join(out) + "\n"


def static_check(text: str) -> list[str]:
    """Return the camera's refusals of the script's lines (allow.py's model of the compiled table)."""
    tab, _ = A.compile_allow(A.load())
    never, bad = A.never_prefixes(), []
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if len(lines) > A.LINES_MAX:
        bad.append("more than %d lines" % A.LINES_MAX)
    for n, raw in enumerate(lines, 1):
        line = raw.strip(" \r")
        if not line or line.startswith("#"):
            continue
        code = A.check(tab, never, line)[0]
        if code not in (0, 0x100):
            bad.append("line %d %r: %s" % (n, line, A.REASONS[code]))
    return bad


def history_state(out: str) -> str:
    """Return a lab state after the PRE walk (another menu history), made once per build in build/emu/state."""
    path = os.path.join(ROOT, "build", "emu", "state", "%s-history.json" % BUILD)
    if not os.path.exists(path):
        replay("", None, PRE, out, state=STATE, state_out=path)
    return path


def replay(text: str, looks: str | None, arm: list[str], out: str, state: str = STATE,
           state_out: str | None = None) -> dict:
    """Run the script by the runner in the lab (replay.mjs) and return its record."""
    card = os.path.join(out, "card")
    os.makedirs(card, exist_ok=True)
    if text:
        with open(os.path.join(card, "EPM2CMD.TXT"), "w") as fh:
            fh.write(text)
    if looks:
        shutil.copy(looks, os.path.join(card, "EPM2LOOK.BIN"))
    cfg = {"bin": os.path.join(ROOT, "build", BUILD + ".BIN"), "state": state, "card": card,
           "out": os.path.join(out, "shots"), "cardout": os.path.join(out, "cardout"), "log_put": LOG_PUT,
           "ids": IDS, "last": LAST, "arm": arm, "setd0": SETD0, "limit_ms": 400000 if text else 3000}
    if state_out:
        cfg["state_out"] = state_out
    with open(os.path.join(out, "cfg.json"), "w") as fh:
        json.dump(cfg, fh)
    env = dict(os.environ, OM_EMU_MODEL="E101")
    env.setdefault("OM_EMU_DIR", os.path.join(ROOT, "emulator", "om-emu"))
    r = subprocess.run([os.path.join(ROOT, "tools", "node.sh"), "node", os.path.join(HERE, "replay.mjs"),
                        os.path.join(out, "cfg.json")], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise SystemExit("replay failed: " + r.stderr[-2000:])
    rec = json.loads(r.stdout)
    with open(os.path.join(out, "replay.json"), "w") as fh:
        json.dump(rec, fh, indent=1)
    return rec


def sequence(rec: dict) -> list[tuple[int, int, str]]:
    """Return (line, GUI state before it, screen hash) per line of a run, and the end as line 0."""
    seq = [(x["line"], x["state"], x["screen"]) for x in rec["lines"]]
    if rec.get("end"):
        seq.append((0, rec["end"]["state"], rec["end"]["screen"]))
    return seq


def judge(rec: dict, allowed: set[str]) -> list[str]:
    """Return the refusals of one run's record."""
    bad = []
    if rec.get("stop"):
        bad.append("the lab stopped: %s" % rec["stop"])
    end = rec.get("end")
    if not end:
        bad.append("the run did not end (no cmd_end)")
    elif (end["counts"] >> 16) & 0xFF:
        bad.append("the run ended with status %d" % ((end["counts"] >> 16) & 0xFF))
    with open(DESTRUCTIVE) as fh:
        dest = {d["hash"]: d["name"] for d in json.load(fh)["screens"] if d["name"] not in allowed}
    for line, _, h in sequence(rec):
        if h in dest:
            bad.append("line %d reaches a destructive screen: %s" % (line, dest[h]))
    b, a = rec["card"]["before"], rec["card"]["after"]
    for p in sorted(set(b) | set(a)):
        if p in KEEP_FILES or (p not in b and p.startswith("/DCIM/")):
            continue
        if b.get(p) != a.get(p):
            bad.append("card file %s %s" % (p, "removed" if p not in a else "added" if p not in b else "changed"))
    if rec["banks"]["before"] != rec["banks"]["after"] and "Myset banks" not in allowed:
        bad.append("a Myset bank changed")
    for i, x, y in rec["user"]["changed"]:
        if i not in SETTLE and "settings" not in allowed:
            bad.append("setting %d is %d at the end, %d before" % (i, y, x))
    return bad


def check(path: str, looks: str | None, allowed: set[str], record: bool, work: str | None = None) -> int:
    """Check a script; print the verdict; return 0 when it passes."""
    text = open(path).read()
    # the script's own allowances: `#!allow NAME` (a screen of destructive.json, "Myset banks" or "settings")
    allowed = allowed | {x[8:].strip() for x in text.split("\n") if x.startswith("#!allow ")}
    if allowed:
        print("allowed for this script:", "; ".join(sorted(allowed)))
    bad = static_check(text)
    if bad:
        print("REFUSED (the camera would refuse it):\n  " + "\n  ".join(bad))
        return 1
    work = work or tempfile.mkdtemp(prefix="cardcheck-")
    runs = {}
    for name, state in (("lab", STATE), ("history", history_state(os.path.join(work, "history-state")))):
        rec = replay(text, looks, ARM, os.path.join(work, name), state=state)
        runs[name] = rec
        bad += ["%s run: %s" % (name, b) for b in judge(rec, allowed)]
    a, b = sequence(runs["lab"]), sequence(runs["history"])
    if [x[1:] for x in a] != [x[1:] for x in b]:
        first = next((x, y) for x, y in zip(a + [None] * len(b), b + [None] * len(a)) if x is None or y is None or x[1:] != y[1:])
        bad.append("the screens depend on the menu history: first at %s (lab) / %s (history)" % first)
    exp = path + ".expect.json"
    if record:
        with open(exp, "w") as fh:
            json.dump({"script_sha256": hashlib.sha256(text.encode()).hexdigest(), "build": BUILD,
                       "lines": [{"line": n, "state": "0x%04x" % s, "screen": h} for n, s, h in a]}, fh, indent=1)
            fh.write("\n")
        print("wrote", exp)
    elif os.path.exists(exp):
        want = json.load(open(exp))
        if want["script_sha256"] != hashlib.sha256(text.encode()).hexdigest():
            bad.append("%s is for another version of the script" % exp)
        got = [{"line": n, "state": "0x%04x" % s, "screen": h} for n, s, h in a]
        for i, (x, y) in enumerate(zip(want["lines"] + [None] * len(got), got + [None] * len(want["lines"]))):
            if x != y:
                bad.append("the screens differ from the expectation first at step %d: expected %s, got %s" % (i, x, y))
                break
    else:
        bad.append("no expectation file %s: look at the screens in %s, then run check --record" % (exp, work))
    print("runs in", work)
    for n in runs:
        r = runs[n]
        print("%s run: %d lines, end %s, screens %d distinct" % (n, len(r["lines"]), r["end"] and hex(r["end"]["counts"]),
                                                                   len({x[2] for x in sequence(r)})))
    if bad:
        print("REFUSED:\n  " + "\n  ".join(bad))
        return 1
    print("PASS")
    return 0


def compare(camera_json: str, path: str) -> int:
    """Print the camera's GUI state before each line beside the expectation; return 1 at a divergence."""
    want = {x["line"]: x for x in json.load(open(path + ".expect.json"))["lines"]}
    text = open(path).read().split("\n")
    ev = [e for e in json.load(open(camera_json))["events"] if e.get("event") in ("cmd_line", "cmd_end")]
    runs = [i for i, e in enumerate(ev) if e["event"] == "cmd_line" and e["args"]["line"]["line"] == 1]
    ev = ev[runs[-1]:] if runs else ev   # the last run in the log
    first, seen = None, 0
    print("%5s  %-8s %-8s  %s" % ("line", "camera", "emulator", "text"))
    for e in ev:
        if e["event"] == "cmd_end":
            print("end    counts %s" % e["args"]["counts"])
            break
        n, verdict = e["args"]["line"]["line"], e["args"]["line"]["verdict"]
        if verdict == 256:
            continue
        cam = int(str(e["args"]["value"]), 16) if isinstance(e["args"]["value"], str) else e["args"]["value"]
        emu = int(want[n]["state"], 16) if n in want else None
        mark = "" if emu == cam else "  <-- differs"
        if mark and first is None:
            first = n
        seen += 1
        print("%5d  0x%04x   %-8s  %s%s" % (n, cam, "0x%04x" % emu if emu is not None else "-", text[n - 1][:60], mark))
    missing = [n for n in want if n and n not in {e["args"]["line"]["line"] for e in ev if e["event"] == "cmd_line"}]
    if missing:
        print("lines with no record on the camera: %s (the log was cut or the run stopped)" % missing[:10])
    print("first divergence: line %d" % first if first else "no divergence in %d lines" % seen)
    return 1 if first or missing else 0


def stage(path: str, card: str, name: str, looks: str | None, allowed: set[str]) -> int:
    """Check, then copy the script (and the look pack) to the card folder."""
    if check(path, looks, allowed, False) != 0:
        print("not staged")
        return 1
    os.makedirs(card, exist_ok=True)
    shutil.copy(path, os.path.join(card, name))
    if looks:
        shutil.copy(looks, os.path.join(card, "EPM2LOOK.BIN"))
    print("staged %s as %s, sha256 %s" % (path, os.path.join(card, name), hashlib.sha256(open(path, "rb").read()).hexdigest()))
    return 0


def blocklist() -> int:
    """Walk to each destructive screen by keys in a run (never the last OK) and write destructive.json."""
    walks = json.load(open(DESTRUCTIVE))["walks"]
    screens, work = [], tempfile.mkdtemp(prefix="cardblock-")
    for w in walks:
        src = "wait-keys 0.6\napp Get_CameraInfo 406\nkey %s\napp Get_CameraInfo 406\nkey %s\n" % (w["keys"], " ".join(["MENU"] * w["back"]))
        rec = replay(expand(src), None, ARM, os.path.join(work, w["name"].replace(" ", "_")))
        hits = [x for x in rec["lines"]]
        # the screen after the walk's last key is the state before the next line: the Get line after the walk
        n_keys = len(w["keys"].split())
        at = 1 + 3 * n_keys + 1   # Get, then press/release/wait per key: the Get after them
        row = next(x for x in hits if x["line"] == at)
        screens.append({"name": w["name"], "hash": row["screen"], "png": os.path.join(work, w["name"].replace(" ", "_"), "shots", row["png"])})
        print(w["name"], row["screen"], screens[-1]["png"])
    data = json.load(open(DESTRUCTIVE))
    data["screens"] = [{"name": s["name"], "hash": s["hash"]} for s in screens]
    with open(DESTRUCTIVE, "w") as fh:
        json.dump(data, fh, indent=1)
        fh.write("\n")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("expand")
    e.add_argument("src")
    e.add_argument("out")
    c = sub.add_parser("check")
    c.add_argument("script")
    c.add_argument("--looks")
    c.add_argument("--allow", action="append", default=[])
    c.add_argument("--record", action="store_true")
    c.add_argument("--work")
    s = sub.add_parser("stage")
    s.add_argument("script")
    s.add_argument("card")
    s.add_argument("--name", default="EPM2CMD.TXT")
    s.add_argument("--looks")
    s.add_argument("--allow", action="append", default=[])
    m = sub.add_parser("compare")
    m.add_argument("camera_json")
    m.add_argument("script")
    sub.add_parser("blocklist")
    a = p.parse_args()
    if a.cmd == "expand":
        with open(a.out, "w") as fh:
            fh.write(expand(open(a.src).read()))
        return 0
    if a.cmd == "check":
        return check(a.script, a.looks, set(a.allow), a.record, a.work)
    if a.cmd == "stage":
        return stage(a.script, a.card, a.name, a.looks, set(a.allow))
    if a.cmd == "compare":
        return compare(a.camera_json, a.script)
    return blocklist()


if __name__ == "__main__":
    sys.exit(main())
