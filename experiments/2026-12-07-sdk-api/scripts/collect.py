"""Merge the emulator reports of the `sdk api` runs into one record per command, and write sdk-api.tsv.

    uv run python experiments/2026-12-07-sdk-api/scripts/collect.py TABLE.tsv REFS.tsv ARGC.tsv APIUSE.json OUT.tsv RUNDIR...

TABLE.tsv is `sdkapi.py table`; REFS.tsv has name, aligned entry words, switch-table words, calls into the body;
ARGC.tsv has name, the argc the handler checks first; APIUSE.json is `apiuse.mjs` output. Each RUNDIR is a `run`
output (NAME.json files) or a `chunk` output (items.jsonl); later directories add to earlier ones. overrides.tsv
next to this script sets the class and a note for commands read by hand. OUT-runs.jsonl gets every run.
"""

import collections
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HW = re.compile(r"Lens|Focus|aperture|Flash|Strobe|Hdmi|Evf|Penpal|Cec|EyeFi|3D|Touch|Gesture|Telecon|Shake|Level|Slope", re.I)
DESTRUCTIVE = re.compile(r"erase|delete|format|clear|reset|save|update|write|regist|execute|shutDown|Protect|copy|move.*Image|import", re.I)
QUERY = re.compile(r"^(get|is|can|check|show)", re.I)
NOHW_GROUPS = {"m": "printer", "n": "printer", "p": "PENPAL radio", "t": "FlashAir card", "L": "touch panel (the E-PM2 has none)"}
DESTR_GROUPS = {"i": "self adjust", "j": "life test", "k": "flash write of a BASIC script"}


def text_of(step):
    lines = [x.strip() for x in step.get("console", "").replace("\r", "").split("\n")[1:]]
    return [x for x in lines if x and x != "USR>"]


def load_runs(dirs):
    """Return {name: [(item, steps, life, gui)]}: every run of each command."""
    runs = collections.defaultdict(list)
    for d in dirs:
        for f in glob.glob(os.path.join(d, "*.json")):
            reps = [json.loads(x) for x in open(f) if x.strip()]
            steps = [r for r in reps if r.get("line") not in (None, ":")]
            life = next((r.get("prompt") for r in reps if r.get("line") == "sdk api l01"), None)
            gui = next((r["guicheck"] for r in reps if "guicheck" in r), None)
            for s in steps:
                if s["line"].startswith("sdk api "):
                    runs[s["line"].split()[2]].append((s["line"][8:], [s], life, gui, ""))
        jl = os.path.join(d, "items.jsonl")
        if os.path.exists(jl):
            for x in map(json.loads, open(jl)):
                for s in x["steps"]:
                    if s["line"].startswith("sdk api "):
                        runs[s["line"].split()[2]].append((s["line"][8:], [s], None, None, x["prefix"]))
    return runs


def summarize(name, method, runs):
    """Return (ran, result, targets, hang, usage) for one command from all its runs."""
    if not runs:
        return "not run", "", [], False, ""
    best, usage = None, ""
    for item, steps, life, gui, prefix in runs:
        t = text_of(steps[0])
        if t and t[0].startswith("usage") or (t and "ParamErr" in t[0]):
            usage = " ".join(t)[:300]
            continue
        def rank(r):  # a run whose prompt came back, then one without an API error, then one after its service start
            c = r[1][0].get("console", "")
            return (bool(r[1][0].get("prompt")), "API_ERROR" not in c, bool(r[4]))

        if best is None or rank((item, steps, life, gui, prefix)) > rank(best):
            best = (item, steps, life, gui, prefix)
    hang = all(not r[1][0].get("prompt") for r in runs)
    targets = sorted({x.split(">")[1] for r in runs for x in r[1][0].get("targets", []) if not ("7e9a171d" <= x.split(">")[1] <= "7e9bfa7e")})
    if best is None:
        return "usage only" if usage else "hang", (usage or "no prompt (the shell task waits)"), targets, hang, usage
    item, steps, life, gui, prefix = best
    t = text_of(steps[0])
    stop = steps[0].get("stop")
    if stop and stop.get("why") == "fault":
        res = f"emulator fault (reason {stop.get('code')}) at 0x{stop['pc']:08x}: " + " / ".join(t)[:200]
    elif not steps[0].get("prompt"):
        res = "no prompt (the shell task waits)"
    else:
        res = " / ".join(t)[:300] or "(no output)"
    ran = f"`{item}`" + (f" after `{prefix}`" if prefix else "")
    if steps[0].get("png"):
        res += " [screen changed]"
    return ran, res, targets, hang, usage


def classify(name, method, result, hang):
    g = name[0]
    if g in NOHW_GROUPS:
        return "NEEDS-HARDWARE", NOHW_GROUPS[g]
    if g in DESTR_GROUPS and not QUERY.match(method):
        return "ACTION-DESTRUCTIVE", DESTR_GROUPS[g]
    if "DISABLE_FUNCTION" in result:
        return "DEAD", "the API answers API_ERROR_DISABLE_FUNCTION (compiled out)"
    if HW.search(method):
        return "NEEDS-HARDWARE", "by name"
    if DESTRUCTIVE.search(method) and not QUERY.match(method):
        return "ACTION-DESTRUCTIVE", "by name"
    if QUERY.match(method):
        return "QUERY", "by name"
    return "ACTION-SAFE", "by name"


def main():
    table, refs, argc, apiuse, out, *dirs = sys.argv[1:]
    rows = [x.rstrip("\n").split("\t") for x in open(table)][1:]
    ref = {x.split("\t")[0]: x.rstrip("\n").split("\t")[1:] for x in open(refs)}
    need = {x.split("\t")[0]: x.rstrip("\n").split("\t")[1] for x in open(argc)}
    use = json.load(open(apiuse)) if os.path.exists(apiuse) else {}
    over = {}
    if os.path.exists(os.path.join(HERE, "overrides.tsv")):
        for x in open(os.path.join(HERE, "overrides.tsv")):
            if x.strip() and not x.startswith("#"):
                n, c, note = x.rstrip("\n").split("\t")
                over[n] = (c, note)
    runs = load_runs(dirs)
    cols = ["name", "method", "handler", "size", "entry_words", "switch_words", "calls_in", "sole_ref", "argc",
            "usage", "ran", "result", "api_function", "camera_uses_it", "class", "basis"]
    counts = collections.Counter()
    with open(out, "w") as f:
        f.write("\t".join(cols) + "\n")
        for name, method, handler, size, _, _ in rows:
            e, sw, cl = ref[name]
            ran, res, targets, hang, usage = summarize(name, method, runs.get(name, []))
            cls, basis = over.get(name) or classify(name, method, res, hang)
            seen = ",".join(sorted({p for t in targets for p in use.get(t, {})}))
            sole = "yes" if e == "1" and sw == "0" and cl == "0" else "no"
            counts[cls] += 1
            counts["ran" if ran not in ("not run", "usage only") else ran] += 1
            cells = [name, method, handler, size, e, sw, cl, sole, need.get(name, ""), usage, ran, res,
                     ",".join("0x" + t for t in targets), seen, cls, basis]
            f.write("\t".join(re.sub(r"[\t\r\n]+", " ", c) for c in cells) + "\n")
    with open(os.path.splitext(out)[0] + "-runs.jsonl", "w") as f:  # every run, for reading without the emulator
        for name in sorted(runs):
            for item, steps, life, gui, prefix in runs[name][:20]:  # l01, the sign of life, ran in every boot
                st = steps[0]
                f.write(json.dumps({"name": name, "line": item, "after": prefix, "prompt": st.get("prompt"),
                                    "stop": st.get("stop"), "screen_changed": bool(st.get("png")),
                                    "targets": st.get("targets", []), "console": st.get("console", "")[:2000]}) + "\n")
    print(dict(counts))


if __name__ == "__main__":
    main()
