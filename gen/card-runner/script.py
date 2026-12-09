"""Card runner scripts: compile, check, stage and read them. A developer tool for the card runner, never in a release
(experiments/2026-12-08-runner-2/NOTES.md, docs/dev/camera-scripts.md).

    uv run python gen/card-runner/script.py [--build NAME] [--disable-ibis] check SOURCE [--looks EPM2LOOK.BIN] [--work DIR]
    uv run python gen/card-runner/script.py [--build NAME] stage SOURCE CARDDIR [--looks EPM2LOOK.BIN]
    uv run python gen/card-runner/script.py [--build NAME] read EPM2LOG.BIN SOURCE [--lab CARDDIR/../lab.json]
    uv run python gen/card-runner/script.py [--build NAME] show EPM2CMD.BIN
    uv run python gen/card-runner/script.py [--build NAME] blocklist

A source (source.py gives its form) is a test: steps, expectations, criterion ids. --build names the build
description the script is for; without it the source's `build` line does. --disable-ibis (before the command, as
`epm2mod make NAME --disable-ibis`) is for the build's variant: its menus have one row less, so a walk differs, and
its stamp differs, so the camera runs only a script that was checked on its own variant.

check: (1) each operation as the shell line it stands for must pass `epm2mod cam`'s guard (data/cam/allow.json and
camshell.NEVER) and no shell line may start with an entry of the camera's deny-list (deny.json); (2) the compiled
script runs by the runner itself in the emulator on the build's image, armed by the row, three times: from the lab
state (mode P), from a state after a walk that left the menus at other rows, and from mode M; (3) it is refused when a run does not end with
status 0, the lab stops, a screen it reaches is a destructive one (destructive.json; a name in the source's `changes`
line is let through, and "Myset banks" or "settings" for the two effect checks), a card file other than EPM2LOG.BIN
changes or goes (a script may add a screen grab's files, EPM2S1A.BIN to EPM2S9H.BIN), a Myset bank changes, a setting differs at the end from its value before, the camera does not start
again after the run (the values a script stores must not stop the start), the screens of the first two runs differ, or an
`expect` of the source does not pass on the emulator's own Debug Log (but those marked `camera`). A run's result is
kept in build/emu/check-cache/ under the hash of the image, the script and the lab state. Exit status 0 = pass.

stage: check, then write the compiled script with its stamp to CARDDIR as EPM2CMD.BIN (and EPM2LOOK.BIN), and the
emulator's GUI state per operation beside CARDDIR as lab.json. The stamp is written by no other command: the camera
runs only a file that passed the check for its own build.

read: (EPM2LOG.BIN, or the JSON that `epm2mod log FILE --json` wrote) the transcript of the last run in a Debug Log and the verdict per criterion (PASS, FAIL, NO RECORD). A run that
was cut short has no end record: the transcript says which operation was the last and each criterion keeps the
verdict its records give. --lab prints where the camera's GUI state differs from the emulator's. Exit status 0: the
run ended with status 0 and every expectation passed.

show: a compiled file as source lines.

blocklist: walk to each destructive screen by keys in a run (never the last OK) and write destructive.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import source as S  # noqa: E402
from epm2mod import camshell  # noqa: E402

BUILD = "runner-2"            # the default of --build
LOG_PUT = 0x7E4C9531          # log_put of log-menu (the third block header 0xcff0f2e6 from 0x7E4C9514; mkspec.py)
RUN_BYTE = 0x7E4FD095         # PST+85: a run is under way
MAGIC = b"EPC\x02"
SIZE_MAX = 2048
KEY_OPS = [4, 5, 6, 7, 8, 0x89, 0x1205, 0x0B]   # operations 0x00-0x07 (runner.s KEYT)
SKEY = {0x100: 256, 0x101: 257}                 # the shutter halves go by `ui key skey`, the route camera-tested
STATUS = {0: "every operation ran", 2: "a shell line is on the camera's deny-list: nothing ran",
          3: "no EPM2CMD.BIN in the card's root", 4: "EPM2CMD.BIN is longer than 2048 B",
          5: "live view did not show within 120 s", 6: "the console capture is in use or has no memory",
          7: "EPM2CMD.BIN does not read or is shorter than its header",
          8: "EPM2CMD.BIN is not a script of this format, or an operation is malformed",
          9: "the stamp is not this build's stamp of the file: stage the script again for this build"}
D9, D6 = ["DOWN"] * 9, ["DOWN"] * 6
# Custom Menu J, Run Custom Script, On: the owner's arm (then MENU until live view, by the replay)
ARM = ["MENU", "RIGHT", "OK", "DOWN", "DOWN", "DOWN", "RIGHT"] + D9 + ["RIGHT"] + D6 + ["DOWN", "RIGHT", "DOWN", "OK"]
# another menu history, menus only: Shooting Menu 2 at RC Mode, Bracketing at HDR BKT; then MENU until live view and
# power off (replay.mjs): the state the second run of a check starts from
PRE = ["MENU", "RIGHT", "OK", "DOWN", "RIGHT", "DOWN", "DOWN", "RIGHT"] + ["DOWN"] * 5 + ["MENU", "DOWN", "DOWN", "DOWN"]
DESTRUCTIVE = os.path.join(HERE, "destructive.json")
SETD0 = [[0x7ECD1D9F, 1]]     # the stand-in for start check 15 (experiments/2026-12-04-myset-latch NOTES 1)
KEEP_FILES = {"/EPM2LOG.BIN"}
GRAB_FILE = re.compile("/" + camshell.GRAB_FILE)   # a screen grab's card files: a script may add them
SETTLE = {448, 447}           # the runner's row (On -> Off at the arm) and Debug Log (the runner sets it to On)


VARIANT = ""                  # --disable-ibis: "-no-stabilizer", the build's variant (its menus have one row less)


def build_file(name: str) -> str:
    """Return the path of a file in build/."""
    return os.path.join(ROOT, "build", name)


def image() -> str:
    """Return the firmware file the emulator runs: `epm2mod make BUILD [--disable-ibis]` writes it."""
    return build_file(BUILD + VARIANT + ".BIN")


def state_file(kind: str = "log") -> str:
    """Return the lab state of the build: English, P, Debug Log On (made by emulator/mkstate and the row)."""
    return os.path.join(ROOT, "build", "emu", "state", "%s%s-%s.json" % (BUILD, VARIANT, kind))


def runner_spec() -> dict:
    """Return the card runner's spec of the build: it names the log dictionary and the stamp's start value."""
    specs = json.load(open(os.path.join(ROOT, "data", "builds", BUILD + ".json")))["specs"]
    spec = json.load(open(os.path.join(ROOT, specs[-1])))
    if "_stamp_seed" not in spec:
        raise SystemExit("data/builds/%s.json does not end with a card runner spec that has a stamp" % BUILD)
    return spec


def stamp_seed() -> int:
    """Return the start value of a script's stamp for the build, or for its Disable IBIS variant.

    The runner adds one byte of the firmware to the spec's seed; the variant's specs change that byte.
    """
    spec = runner_spec()
    seed, byte = int(spec["_stamp_seed"], 16), int(spec["_stamp_byte"]["value"], 16)
    if VARIANT:
        desc = json.load(open(os.path.join(ROOT, "data", "builds", BUILD + ".json")))
        ops = [x for s in desc["no_stabilizer"]["specs"] for x in json.load(open(os.path.join(ROOT, s)))["ops"]]
        (byte,) = [int(x["new"], 16) for x in ops if x.get("_addr") == spec["_stamp_byte"]["address"]]
    return (seed + byte) & 0xFFFFFFFF


def event_ids() -> dict[str, int]:
    """Return the event ids of the build's log dictionary."""
    with open(os.path.join(ROOT, "data", "logdict", "events-%s.json" % runner_spec()["_build_id"])) as fh:
        return {e["name"]: e["id"] for e in json.load(fh)["events"]}


def stamp(body: bytes, seed: int) -> int:
    """Return the stamp of a file's bytes from offset 8, as runner.s computes it."""
    h = seed
    for b in body:
        h = (h * 33 + b) & 0xFFFFFFFF
    return h


def shell_lines(o: S.Op) -> list[str]:
    """Return the shell lines an operation stands for (what `epm2mod cam` would send for it)."""
    if o.kind == "key":
        return ["app evstat %x" % (0x02000000 | o.args[0]), "app evstat %x" % (0x02010000 | o.args[0])]
    if o.kind in ("down", "up"):
        return ["ui key skey %d %d" % (SKEY[o.args[0]], o.kind == "up")]
    if o.kind in ("set", "setc"):
        return ["app Set_CameraInfo %d %d" % o.args] + (["app Set_CameraUserInfo %d %d" % o.args] if o.kind == "set" else [])
    if o.kind == "get":
        return ["app Get_CameraInfo %d" % o.args]
    return [o.args[0]] if o.kind == "shell" else []


def encode(t: S.Test) -> tuple[bytes, dict[int, int]]:
    """Return the operations of a test as the camera reads them, and the operation number at each offset."""
    out, at = bytearray(), {}
    for i, o in enumerate(t.ops):
        at[len(out)] = i
        if o.kind == "key":
            if o.args[0] not in KEY_OPS:
                raise S.SourceError("line %d: `key` takes OK UP DOWN LEFT RIGHT MENU INFO FN; the shutter halves are `down` and `up`" % o.line)
            out.append(KEY_OPS.index(o.args[0]))
        elif o.kind in ("down", "up"):
            if o.args[0] not in SKEY:
                raise S.SourceError("line %d: `down` and `up` take HALF or FULL" % o.line)
            line = shell_lines(o)[0].encode()
            out += bytes([0x80 | len(line)]) + line
        elif o.kind in ("wait", "pace"):
            out += struct.pack("<BH", 0x30 if o.kind == "wait" else 0x31, o.args[0])
        elif o.kind in ("set", "setc"):
            if not (0 <= o.args[0] <= 0xFFFF and 0 <= o.args[1] <= 0xFFFF):
                raise S.SourceError("line %d: a setting's id and value are 0 to 65535" % o.line)
            out += struct.pack("<BHH", 0x32 if o.kind == "set" else 0x33, *o.args)
        elif o.kind == "get":
            out += struct.pack("<BH", 0x34, o.args[0])
        else:
            out += bytes([0x80 | len(o.args[0])]) + o.args[0].encode()
    return bytes(out), at


def compile_test(t: S.Test, seed: int) -> tuple[bytes, dict[int, int]]:
    """Return the file for the card (header with the stamp, operations) and the operation number at each offset."""
    for s in range(1, len(t.steps)):
        first = next((o for o in t.ops if o.step == s), None)
        if first is not None and first.kind in ("wait", "pace"):
            raise S.SourceError("line %d: a step starts with an operation that leaves a record, not a wait" % first.line)
    ops, at = encode(t)
    body = struct.pack("<HH", len(ops), len(t.ops)) + ops
    data = MAGIC + struct.pack("<I", stamp(body, seed)) + body
    if len(data) > SIZE_MAX:
        raise S.SourceError("the compiled script has %d B; the camera reads %d" % (len(data), SIZE_MAX))
    return data, {12 + k: v for k, v in at.items()}


def decode(data: bytes) -> list[tuple[int, S.Op]]:
    """Return (offset, operation) for each operation of a compiled file."""
    if data[:4] != MAGIC or len(data) != 12 + struct.unpack_from("<H", data, 8)[0]:
        raise SystemExit("not a compiled script of this format")
    out, p = [], 12
    while p < len(data):
        b, at = data[p], p
        if b < 8:
            op, p = S.Op("key", (KEY_OPS[b],), 0, 0), p + 1
        elif b in (0x30, 0x31, 0x34):
            op, p = S.Op({0x30: "wait", 0x31: "pace", 0x34: "get"}[b], struct.unpack_from("<H", data, p + 1), 0, 0), p + 3
        elif b in (0x32, 0x33):
            op, p = S.Op("set" if b == 0x32 else "setc", struct.unpack_from("<HH", data, p + 1), 0, 0), p + 5
        elif b > 0x80:
            op, p = S.Op("shell", (data[p + 1:p + 1 + (b & 0x7F)].decode("ascii"),), 0, 0), p + 1 + (b & 0x7F)
        else:
            raise SystemExit("offset %d: 0x%02x is not an operation" % (p, b))
        out.append((at, op))
    return out


def deny_prefixes() -> list[str]:
    """Return the line prefixes the camera refuses (deny.json)."""
    with open(os.path.join(HERE, "deny.json")) as fh:
        d = json.load(fh)
    return [e["prefix"] for e in d["shell"]] + ["sdk api " + e["prefix"] for e in d["sdk_api"]]


def static_check(t: S.Test) -> list[str]:
    """Return why the guard of `epm2mod cam` or the camera's deny-list refuses an operation of the test."""
    with open(os.path.join(ROOT, "data", "cam", "allow.json")) as fh:
        guard = camshell.Guard(camshell.AllowList.load(json.load(fh)), card_script=True)
    deny, bad = deny_prefixes(), []
    for o in t.ops:
        for line in shell_lines(o):
            why = guard.check(line)
            if why is None and any(line.startswith(p) for p in deny):
                why = "on the camera's deny-list"
            if why is None and line.startswith(("app Set_CameraInfo 448 ", "app Set_CameraUserInfo 448 ")):
                why = "a script must not write the runner's own row: it would arm another run"
            if why:
                bad.append("line %d %r (%r): %s" % (o.line, S.op_text(o), line, why))
            guard.learn(line)
    return bad


def replay(data: bytes | None, looks: str | None, arm: list[str], out: str, state: str | None = None,
           state_out: str | None = None, wait: bool = True, limit_ms: int = 600000) -> dict | subprocess.Popen:
    """Run the compiled script by the runner in the lab (replay.mjs) and return its record (or the process)."""
    card = os.path.join(out, "card")
    os.makedirs(card, exist_ok=True)
    if data:
        with open(os.path.join(card, "EPM2CMD.BIN"), "wb") as fh:
            fh.write(data)
    if looks:
        shutil.copy(looks, os.path.join(card, "EPM2LOOK.BIN"))
    ids = event_ids()
    cfg = {"bin": image(), "state": state or lab_state(), "card": card,
           "out": os.path.join(out, "shots"), "cardout": os.path.join(out, "cardout"), "log_put": LOG_PUT,
           "ids": {k: ids[k] for k in ("cmd_start", "cmd_op", "cmd_end", "gui_state")}, "run": RUN_BYTE,
           "arm": arm, "setd0": SETD0, "limit_ms": limit_ms if data else 3000}
    if state_out:
        cfg["state_out"] = state_out
    with open(os.path.join(out, "cfg.json"), "w") as fh:
        json.dump(cfg, fh)
    env = dict(os.environ, OM_EMU_MODEL="E101")
    env.setdefault("OM_EMU_DIR", os.path.join(ROOT, "emulator", "om-emu"))
    p = subprocess.Popen([os.path.join(ROOT, "tools", "node.sh"), "node", os.path.join(HERE, "replay.mjs"),
                          os.path.join(out, "cfg.json")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    return finish(p, out) if wait else p


def finish(p: subprocess.Popen, out: str) -> dict:
    """Wait for a replay and return its record."""
    stdout, stderr = p.communicate()
    if p.returncode != 0:
        raise SystemExit("replay failed: " + stderr[-2000:])
    rec = json.loads(stdout)
    with open(os.path.join(out, "replay.json"), "w") as fh:
        json.dump(rec, fh, indent=1)
    return rec


def lab_state() -> str:
    """Return the lab state of the build, made once: emulator/mkstate (English, P), then Debug Log set to On."""
    path = state_file()
    if not os.path.exists(path):
        base = state_file("p")
        subprocess.run([os.path.join(ROOT, "emulator", "mkstate"), image(), base, "p"], check=True)
        on = ARM[:16] + ["RIGHT"] + D6 + ["RIGHT", "DOWN", "OK"]      # Custom Menu J, Debug Log, On
        replay(None, None, on, tempfile.mkdtemp(prefix="cardstate-"), state=base, state_out=path)
    return path


def history_state(out: str) -> str:
    """Return a lab state after the PRE walk (another menu history), made once per build in build/emu/state."""
    path = state_file("history")
    if not os.path.exists(path):
        replay(None, None, PRE, out, state_out=path)
    return path


def mode_state(out: str) -> str:
    """Return the lab state in shooting mode M (MENU, up, OK on the mode screen), made once per build."""
    path = state_file("mode-m")
    if not os.path.exists(path):
        replay(None, None, ["MENU", "UP", "OK"], out, state_out=path)
    return path


def raw(v: object) -> int:
    """Return a decoded record argument as its 32-bit word."""
    if isinstance(v, dict):
        v = v["raw"]
    return (int(v, 16) if isinstance(v, str) else int(v)) & 0xFFFFFFFF  # type: ignore[call-overload]


def log_events(path: str) -> list[dict]:
    """Return the records of the last run in a Debug Log file, in time order: from its start record on."""
    if path.endswith(".json"):                   # the output of `epm2mod log FILE --json`, made where the dictionary is
        with open(path) as fh:
            decoded = fh.read()
    else:
        r = subprocess.run([sys.executable, "-m", "epm2mod", "log", path, "--json"], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit("epm2mod log failed: " + r.stderr[-2000:])
        decoded = r.stdout
    ev = [e for e in json.loads(decoded)["events"] if "event" in e]
    starts = [e for e in ev if e["event"] == "cmd_start"]
    ends = [e for e in ev if e["event"] == "cmd_end"]
    if not starts:
        why = " (the last end record: %s)" % STATUS.get(raw(ends[-1]["args"]["end"]) & 0xFF) if ends else ""
        raise SystemExit("%s has no start record of a run%s" % (path, why))
    session = sorted((e for e in ev if e["session"] == starts[-1]["session"]), key=lambda e: (e["time_us"], e["seq"]))
    return session[max(i for i, e in enumerate(session) if e["event"] == "cmd_start"):]


def run_of(t: S.Test, events: list[dict], at: dict[int, int]) -> S.Run:
    """Return the run that the runner's records describe: a result per operation, the end, the events per step."""
    run, cur = S.Run(), None
    answers: dict[int, tuple[int, bytearray]] = {}
    for e in events:
        a = e["args"]
        if e["event"] == "cmd_op":
            cur = at.get(raw(a["op"]) & 0xFFFF)
            if cur is not None:
                w = raw(a["at"])
                run.results[cur] = S.Result(state=w & 0xFFFF, cursor=w >> 16, time_us=e["time_us"])
        elif e["event"] == "cmd_val":
            i = at.get(raw(a["op"]) & 0xFFFF)
            if i in run.results:
                v = raw(a["value"])
                v -= (v & 0x80000000) << 1
                if t.ops[i].kind == "get":
                    run.results[i].value = v
                else:
                    run.results[i].ret = v
                    answers[i] = (raw(a["op"]) >> 16, bytearray())
                    run.results[i].answer = ""
        elif e["event"] == "cmd_data" and cur in answers:
            n, buf = answers[cur]
            buf += struct.pack("<II", raw(a["text0"]), raw(a["text4"]))
            run.results[cur].answer = bytes(buf[:n]).decode("latin-1").rstrip()
        elif e["event"] == "cmd_end":
            run.status, run.end_state = raw(a["end"]) & 0xFF, raw(a["state"]) & 0xFFFF
            break
        elif cur is not None and not e["event"].startswith("cmd_"):
            run.events.setdefault(t.ops[cur].step, []).append(e)
    for s in range(len(t.steps)):                # a step counts when its first operation has a record
        first = next((i for i, o in enumerate(t.ops) if o.step == s and o.kind not in ("wait", "pace")), None)
        if first in run.results:
            run.events.setdefault(s, [])
        else:
            run.events.pop(s, None)
    if run.status:
        run.notes.append("status %d: %s" % (run.status, STATUS.get(run.status, "?")))
    return run


def load(src: str) -> tuple[S.Test, bytes, dict[int, int]]:
    """Return a source's test, its compiled file for the build and the operation number at each offset."""
    global BUILD
    t = S.parse(open(src).read())
    BUILD = BUILD or t.build
    if not BUILD:
        raise SystemExit("%s has no `build` line: give --build" % src)
    data, at = compile_test(t, stamp_seed())
    return t, data, at


def judge(rec: dict, allowed: set[str]) -> list[str]:
    """Return the refusals of one run's record."""
    bad = []
    if rec.get("stop"):
        bad.append("the lab stopped: %s" % rec["stop"])
    end = rec.get("end")
    if not end:
        bad.append("the run did not end (no cmd_end)")
    elif end["status"]:
        bad.append("the run ended with status %d: %s" % (end["status"], STATUS.get(end["status"], "?")))
    elif rec.get("run_byte"):
        bad.append("the flush and the end signal did not end after the run")
    restart = rec.get("restart")
    if restart is not None and (restart["stop"] or not restart["live_view"]):
        bad.append("the camera does not start again after the run: %s" % restart)
    with open(DESTRUCTIVE) as fh:
        d = json.load(fh)
    if d.get("build") != BUILD:
        bad.append("destructive.json is of build %s: run `script.py --build %s blocklist`" % (d.get("build"), BUILD))
    dest = {x["hash"]: x["name"] for x in d["screens"] if x["name"] not in allowed}
    for x in rec["ops"] + ([end] if end else []):
        if x["screen"] in dest:
            bad.append("the operation at offset %d reaches a destructive screen: %s" % (x["offset"], dest[x["screen"]]))
    b, a = rec["card"]["before"], rec["card"]["after"]
    for p in sorted(set(b) | set(a)):
        if p in KEEP_FILES or (p not in b and (p.startswith("/DCIM/") or GRAB_FILE.fullmatch(p))):
            continue
        if b.get(p) != a.get(p):
            bad.append("card file %s %s" % (p, "removed" if p not in a else "added" if p not in b else "changed"))
    if rec["banks"]["before"] != rec["banks"]["after"] and "Myset banks" not in allowed:
        bad.append("a Myset bank changed")
    for i, x, y in rec["user"]["changed"]:
        if i not in SETTLE and "settings" not in allowed:
            bad.append("setting %d is %d at the end, %d before" % (i, y, x))
    return bad


def check(src: str, looks: str | None, work: str | None = None) -> tuple[int, bytes, list[dict]]:
    """Check a source; print the verdict; return (0 when it passes, the compiled file, the lab run's operations)."""
    t, data, at = load(src)
    print("%s: %d operations in %d steps, %d B compiled, for build %s%s" % (t.name, len(t.ops), len(t.steps) - 1, len(data), BUILD, VARIANT))
    if t.changes:
        print("allowed for this script:", "; ".join(sorted(t.changes)))
    bad = static_check(t)
    if bad:
        print("REFUSED (the guard of `epm2mod cam` or the camera's deny-list):\n  " + "\n  ".join(bad))
        return 1, data, []
    work = work or tempfile.mkdtemp(prefix="cardcheck-")
    states = {"lab": lab_state(), "history": history_state(os.path.join(work, "history-state")),
              "mode M": mode_state(os.path.join(work, "mode-state"))}
    runs, procs = {}, {}
    cache = os.path.join(ROOT, "build", "emu", "check-cache")
    os.makedirs(cache, exist_ok=True)
    for name, state in states.items():
        h = hashlib.sha256()
        for part in (open(image(), "rb").read(), data, open(state, "rb").read(),
                     open(os.path.join(HERE, "replay.mjs"), "rb").read(), open(looks, "rb").read() if looks else b"",
                     json.dumps(ARM).encode()):
            h.update(hashlib.sha256(part).digest())
        kept = os.path.join(cache, h.hexdigest()[:24])
        if os.path.exists(os.path.join(kept, "replay.json")):
            runs[name] = (json.load(open(os.path.join(kept, "replay.json"))), kept)
        else:
            procs[name] = (replay(data, looks, ARM, kept, state=state, wait=False), kept)
    for name, (p, kept) in procs.items():       # the runs at the same time
        runs[name] = (finish(p, kept), kept)
    for name, (rec, kept) in runs.items():
        bad += ["%s run: %s" % (name, b) for b in judge(rec, t.changes)]
        log = os.path.join(kept, "cardout", "EPM2LOG.BIN")
        if not os.path.exists(log):
            bad.append("%s run: no EPM2LOG.BIN on the card" % name)
            continue
        run = run_of(t, log_events(log), at)
        text, _ = S.report(t, run, camera=False)
        with open(os.path.join(kept, "transcript.txt"), "w") as fh:
            fh.write(text + "\n")
        bad += ["%s run: expect %s (line %d): %s, %s" % (name, e.text, e.line, v, why)
                for e, v, why in S.verdicts(t, run, camera=False)[0] if v != S.PASS]
        print("%s run: %d records of operations, end %s, %d distinct screens, in %s" % (
            name, len(rec["ops"]), rec["end"] and rec["end"]["status"], len({x["screen"] for x in rec["ops"]}), kept))
    a, b = ([(x["offset"], x["state"], x["screen"]) for x in runs[n][0]["ops"]] for n in ("lab", "history"))
    if a != b:
        first = next((x, y) for x, y in zip(a + [None] * len(b), b + [None] * len(a)) if x != y)
        bad.append("the screens depend on the menu history: first at %s (lab) / %s (history)" % first)
    skipped = [e for e in t.expects if e.camera]
    if skipped:
        print("left to the camera: " + "; ".join("%s [%s]" % (e.text, " ".join(e.criteria)) for e in skipped))
    if bad:
        print("REFUSED:\n  " + "\n  ".join(bad))
        return 1, data, runs["lab"][0]["ops"]
    print("PASS")
    return 0, data, runs["lab"][0]["ops"]


def stage(src: str, card: str, looks: str | None, work: str | None) -> int:
    """Check, then write the stamped script (and the look pack) to the card folder, and lab.json beside it."""
    status, data, ops = check(src, looks, work)
    if status != 0:
        print("not staged")
        return 1
    os.makedirs(card, exist_ok=True)
    with open(os.path.join(card, "EPM2CMD.BIN"), "wb") as fh:
        fh.write(data)
    if looks:
        shutil.copy(looks, os.path.join(card, "EPM2LOOK.BIN"))
    with open(os.path.join(os.path.dirname(os.path.abspath(card)), "lab.json"), "w") as fh:
        json.dump({"build": BUILD + VARIANT, "script_sha256": hashlib.sha256(data).hexdigest(),
                   "ops": [{"offset": x["offset"], "state": x["state"]} for x in ops]}, fh, indent=1)
    for name in sorted(os.listdir(card)):
        p = os.path.join(card, name)
        if os.path.isfile(p):
            print("staged %s %d B sha256 %s" % (p, os.path.getsize(p), hashlib.sha256(open(p, "rb").read()).hexdigest()))
    return 0


def read(log: str, src: str, lab: str | None) -> int:
    """Print the transcript and the verdict per criterion of a source for the last run in a Debug Log."""
    t, data, at = load(src)
    events = log_events(log)
    run = run_of(t, events, at)
    want = struct.unpack_from("<I", data, 4)[0]
    got = raw(events[0]["args"]["stamp"])
    if got != want:
        run.notes.append("THE LOG IS OF ANOTHER SCRIPT OR BUILD: its stamp is 0x%08X, this source's is 0x%08X" % (got, want))
    if lab:
        emu = {at[x["offset"]]: x["state"] for x in json.load(open(lab))["ops"] if x["offset"] in at}
        diff = [(i, r.state, emu[i]) for i, r in sorted(run.results.items()) if i in emu and r.state != emu[i]]
        run.notes.append("GUI state as in the emulator at every operation" if not diff else
                         "GUI state differs from the emulator first at operation %d (%s): 0x%04x, emulator 0x%04x; %d differ"
                         % (diff[0][0], S.op_text(t.ops[diff[0][0]]), diff[0][1], diff[0][2], len(diff)))
    out, status = S.report(t, run)
    print(out)
    return 1 if got != want else status


def blocklist() -> int:
    """Walk to each destructive screen by keys in a run (never the last OK) and write destructive.json."""
    d = json.load(open(DESTRUCTIVE))
    seed = stamp_seed()
    work, procs, screens = tempfile.mkdtemp(prefix="cardblock-"), [], []
    for w in d["walks"]:
        t = S.parse("pace 0.6\nget 406\nkey %s\nget 406\nkey %s\n" % (w["keys"], " ".join(["MENU"] * w["back"])))
        out = os.path.join(work, w["name"].replace(" ", "_").replace("/", "_"))
        procs.append((w, out, replay(compile_test(t, seed)[0], None, ARM, out, wait=False)))
    for w, out, p in procs:
        rec = finish(p, out)
        row = rec["ops"][1 + len(w["keys"].split())]     # the get after the walk: the screen the walk's last key made
        assert row["code"] == 0x34 and rec["end"] and rec["end"]["status"] == 0, (w["name"], rec["end"], rec["stop"])
        screens.append({"name": w["name"], "hash": row["screen"]})
        print(w["name"], row["screen"], os.path.join(out, "shots", row["png"]))
    d["build"], d["screens"] = BUILD, screens
    with open(DESTRUCTIVE, "w") as fh:
        json.dump(d, fh, indent=1)
        fh.write("\n")
    return 0


def main() -> int:
    global BUILD, VARIANT
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--build", default="")
    p.add_argument("--disable-ibis", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("src")
    c.add_argument("--looks")
    c.add_argument("--work")
    s = sub.add_parser("stage")
    s.add_argument("src")
    s.add_argument("card")
    s.add_argument("--looks")
    s.add_argument("--work")
    r = sub.add_parser("read")
    r.add_argument("log")
    r.add_argument("src")
    r.add_argument("--lab")
    w = sub.add_parser("show")
    w.add_argument("file")
    sub.add_parser("blocklist")
    a = p.parse_args()
    BUILD, VARIANT = a.build, "-no-stabilizer" if a.disable_ibis else ""
    try:
        if a.cmd == "check":
            return check(a.src, a.looks, a.work)[0]
        if a.cmd == "stage":
            return stage(a.src, a.card, a.looks, a.work)
        if a.cmd == "read":
            return read(a.log, a.src, a.lab)
        if a.cmd == "show":
            for at, op in decode(open(a.file, "rb").read()):
                print("%4d  %s" % (at, S.op_text(op)))
            return 0
        BUILD = BUILD or "runner-2"
        return blocklist()
    except S.SourceError as e:
        print("script.py:", e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
