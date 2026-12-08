"""Check a card runner run: EPM2CMD.LOG against EPM2CMD.TXT (what the runner must have run or refused), and the Debug
Log's cmd_* records. Research code.

    uv run python experiments/2026-12-07-card-runner/scripts/read_run.py DIR [--test1]

DIR holds EPM2CMD.TXT, EPM2CMD.LOG and (optional) EPM2LOG.BIN, as copied from the card. --test1 also checks the answers
that the camera test file experiments/2026-12-07-card-runner/EPM2CMD.TXT is for: the shutter count went up by one, the
ISO was set and set back. Prints one line per check and a VERDICT line; exit 0 when every check passed.
"""

import json
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "card-runner"))
import allow as A  # noqa: E402

STATUS = {0: "passed", 2: "a line was refused: nothing ran", 3: "no EPM2CMD.TXT", 4: "file longer than 4096 B",
          5: "no live view in 120 s", 6: "no capture memory", 7: "EPM2CMD.TXT does not read"}


def expected(txt):
    """Return the steps the runner must take: ('run', line), ('wait', ms), ('#', text); or only ('refused', line, code,
    number) when a line is refused (the runner checks every line before it runs one)."""
    tab, _ = A.compile_allow(A.load())
    never = A.never_prefixes()
    out = []
    # the firmware's count loop turns every NUL into a 1 and keeps the line number of the last one: that line is refused
    # with code 5 (comments too); another line with a NUL is checked as usual (its 1 is not printable)
    nul = txt[:txt.rfind(b"\0")].count(b"\n") + 1 if b"\0" in txt else 0
    raw = txt.split(b"\n")
    if raw and raw[-1] == b"":
        raw.pop()
    for n, b in enumerate(raw, 1):
        line = b.replace(b"\0", b"\1").decode("latin1").strip(" \r")  # the runner turns a NUL into a 1
        if not line:
            continue
        if n > A.LINES_MAX:
            return [("refused", line[:127], 6, n)]
        if n == nul:
            return [("refused", line[:127], 5, n)]
        if line.startswith("#"):
            out.append(("#", line[:127]))
            continue
        code, shell, ms = A.check(tab, never, line)
        if code == 0x100:
            out.append(("wait", ms))
        elif code:
            return [("refused", line[:127], code, n)]
        else:
            out.append(("run", shell))
    return out


def counts_differ(cut, want, ran, refused):
    """Return whether the exit line's counts differ from the expected steps (a cut log is not compared)."""
    return not cut and (sum(1 for x in want if x[0] == "run") != ran or sum(1 for x in want if x[0] == "refused") != refused)


def main():
    d = sys.argv[1]
    test1 = "--test1" in sys.argv
    fails, say = [], print
    txt = open(os.path.join(d, "EPM2CMD.TXT"), "rb").read() if os.path.exists(os.path.join(d, "EPM2CMD.TXT")) else None
    path = os.path.join(d, "EPM2CMD.LOG")
    if not os.path.exists(path):
        say("FAILED: no EPM2CMD.LOG on the card")
        return 1
    raw = open(path, "rb").read()
    say(f"EPM2CMD.LOG: {len(raw)} bytes ({'whole sectors' if len(raw) % 512 == 0 else 'NOT whole sectors'})")
    text = raw.decode("latin1").rstrip(" \n")
    lines = text.split("\n")
    m = re.match(r"# exit (\d+): ran (\d+), refused (\d+)$", lines[-1])
    if not m:
        fails.append("the last line is not '# exit N: ran R, refused F'")
        m = (None, "-1", "-1", "-1")
    status, ran, refused = int(m[1]), int(m[2]), int(m[3])
    label = json.load(open(os.path.join(ROOT, "data", "builds", os.environ.get("RUNNER_BUILD", "card-runner") + ".json")))["label"]
    if f"(test build {label})" not in lines[0]:
        fails.append(f"the log's header is not of build {label}: a log of another build (stale?): {lines[0]!r}")
    say(f"exit {status} ({STATUS.get(status, '?')}), {ran} lines run, {refused} refused")
    # the log's own steps
    got, i = [], 0
    body = lines[2:-1] if len(lines) > 2 and lines[1].startswith("# EPM2CMD.TXT:") else lines[1:-1]
    while i < len(body):
        ln = body[i]
        if ln.startswith("> "):
            j = i + 1
            while j < len(body) and not (body[j].startswith("> ") or body[j].startswith("REFUSED line ")
                                         or (body[j].startswith("# ") and j == len(body) - 1)):
                j += 1
            got.append(("run", ln[2:], "\n".join(body[i + 1:j])))
            i = j
        elif ln.startswith("REFUSED line "):
            got.append(("refused", ln))
            i += 1
        else:
            got.append(("#", ln))
            i += 1
    if txt is not None and status in (0, 2):
        # comments are compared as part of the text: an answer may hold a line that starts with '#'
        want = [w for w in expected(txt) if w[0] in ("run", "refused")]
        g = [x for x in got if x[0] in ("run", "refused")]
        cut = "# the log is cut" in text
        if cut:  # a cut log ends early: its steps are the first ones asked; the counts come from the exit line
            want = want[:len(g)]
            say("the log is cut (20480 bytes): the steps in it are compared, the rest is in the exit line and the Debug Log")
        ok = len(g) == len(want)
        for a, b in zip(g, want):
            if a[0] != b[0] or (a[0] == "run" and a[1] != b[1]):
                ok = False
            elif a[0] == "refused" and a[1] != "REFUSED line %d '%s': %s" % (b[3], b[1], A.REASONS[b[2]]):
                ok = False
        say(f"steps: {len(g)} in the log, {len(want)} expected from EPM2CMD.TXT and the allow-list: {'equal' if ok else 'DIFFER'}")
        if not ok:
            fails.append("the log's steps differ from what EPM2CMD.TXT asks")
        if counts_differ(cut, want, ran, refused):
            fails.append("the counts of the exit line differ")
    answers = {x[1]: x[2] for x in got if x[0] == "run"}
    runs = [x for x in got if x[0] == "run"]
    if test1:
        rel = [re.search(r"RELEASE\s*[:=]?\s*(0x[0-9A-Fa-f]+|\d+)", x[2]) for x in runs if x[1] == "sdk api l06"]
        vals = [int(r[1], 0) for r in rel if r]
        if len(vals) == 2:
            say(f"shutter count {vals[0]} -> {vals[1]} ({vals[1] - vals[0]:+d})")
            if vals[1] - vals[0] != 1:
                fails.append("the shutter count did not go up by one: the posted shutter press took no picture")
        else:
            fails.append("two shutter counts not found")
        isos = [re.search(r"value:(-?\d+)", x[2]) for x in runs if x[1] == "app Get_CameraInfo 6"]
        isos = [int(v[1]) for v in isos if v]
        say(f"ISO reads: {isos}")
        if len(isos) != 3 or isos[1] != 1536:
            fails.append("the ISO was not read as set (1536 after the set)")
        elif isos[0] != isos[2]:
            say(f"note: ISO read {isos[0]} before and {isos[2]} after: the test sets Auto back, the camera had {isos[0]}")
        focus = [x[2] for x in runs if x[1] == "sdk api M09 1"]
        if focus:
            f = re.search(r"isFocus\s*,\s*(\S+)", focus[0])
            say(f"after the half press: isFocus {f[1] if f else '?'}")
    log = os.path.join(d, "EPM2LOG.BIN")
    if os.path.exists(log):
        js = json.loads(subprocess.run(["uv", "run", "epm2mod", "log", log, "--json"], cwd=ROOT, capture_output=True,
                                       text=True, check=True).stdout)
        ev = [e for e in js["events"] if str(e.get("event", "")).startswith("cmd_")]
        for e in ev:
            say(f"  {e['time_us'] / 1e6:8.2f} s  {e['event']:9s} {json.dumps(e['args'])}")
        ends = [e for e in ev if e["event"] == "cmd_end"]
        if not ends:
            fails.append("no cmd_end in the Debug Log (Debug Log Off, or a line did not return: see the last cmd_line)")
        else:
            c = ends[-1]["args"]["counts"]
            if (c["run"], c["refused"], c["status"]) != (ran, refused, status):
                fails.append("cmd_end differs from the exit line")
            if ends[-1]["args"]["log"]["bytes"] != len(raw):
                fails.append("cmd_end's bytes differ from EPM2CMD.LOG's size")
            if ends[-1]["args"]["log"]["cut"] != ("# the log is cut" in text):
                fails.append("cmd_end's cut differs from the log")
        if any(e["event"] == "cmd_card" for e in ev):
            say("card errors were logged (cmd_card)")
    say("VERDICT: " + ("the run is as EPM2CMD.TXT asks" if not fails else "FAILED: " + "; ".join(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
