"""Write data/cam/shell-commands.tsv: every word the camera's shell (U_SHELL) accepts, found by running the stock firmware.

    uv run python gen/shell-inventory/inventory.py WORKDIR [-j N]
    uv run python gen/shell-inventory/inventory.py WORKDIR --check     fail if the committed file differs

WORKDIR  scratch folder for the raw emulator reports (outside the repository); crawl.json and family-NAME.json there are
         reused when their firmware and probe.mjs sha256 match, so a second run only rebuilds the table (empty the folder to crawl again).

How (the strcmp oracle): the shell compares a typed word with the words it knows by calling strcmp. The lab types
`PATH qzqz` (qzqz matches nothing, so the dispatcher tries every word it has) and records each string strcmp compared
with qzqz, and each code address that read qzqz (a parser that is not strcmp shows up there: column `reads`). Each
word found is typed the same way in turn, down to 4 words. Then every command runs bare (`PATH`) and its outcome is
recorded: the validation that each listed command answers in the lab, or what it did instead. `sdk api` queries are
listed but not run here: experiments/2026-12-07-sdk-api ran them (data/cam/sdk-api.tsv).

Columns: command; depth (words); handler (the function word next to the name in a {name, handler} table, else empty);
site (the return address of the strcmp that matched the word: the branch of an inline dispatcher); listed (the
parent's help or usage text names the word); help (the line that describes it, not a list of words); arguments (keyword: the sub-words; else what read the
next word: number, sscanf, or none); outcome (the bare command in the lab: answers, restarts, no prompt, fault, not
run); answer (the first line it printed); allow (data/cam/allow.json has a line that starts with this command).
Needs the emulator (uv run epm2mod repo init) and the stock firmware (uv run epm2mod repo fetch-stock).
"""

import argparse
import concurrent.futures
import csv
import io
import json
import os
import re
import struct
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "emulator"))
import emuenv  # noqa: E402

PROBE = "qzqz"
OUT = os.path.join(ROOT, "data", "cam", "shell-commands.tsv")
ALLOW = os.path.join(ROOT, "data", "cam", "allow.json")
TOOL = os.path.join(ROOT, "gen", "shell-inventory", "probe.mjs")
BASE = 0x7E421020  # block 0 runtime base
MAX_DEPTH = 4
LEAF_PARENTS = {("sdk", "api")}  # 636 queries: run by experiments/2026-12-07-sdk-api, listed in data/cam/sdk-api.tsv
# Code that reads the probed word, by range: strcmp and its copy are the keyword compares; the rest parse numbers.
READERS = [
    (0x7E500DCA, 0x7E500DE9, "keyword"),
    (0x7E50831A, 0x7E508346, "keyword"),
    (0x7E4FFDFE, 0x7E500832, "sscanf"),
    (0x7E500832, 0x7E500A80, "number"),
    (0x7ECCC18A, 0x7ECCC1C8, "number"),
    (0x7E507E81, 0x7E507EC0, "number"),
    (0x7E500E01, 0x7E500E20, "string"),
    (0x7E426400, 0x7E4264A0, "string"),
]
COLUMNS = ["command", "depth", "handler", "site", "listed", "help", "arguments", "outcome", "answer", "allow", "reads"]
ENV = {"E101_RTC": "2026-01-01T00:00:00", "E101_NOFLASHWRITE": "1"}


def run_lines(lines):
    """Run LINES in the lab and return {line: report}. A line that does not give the prompt back runs again first in a
    fresh boot (a line before it may have left the shell broken); its report there is the one kept."""
    out, todo = {}, list(lines)
    while todo:
        try:
            p = subprocess.run(
                emuenv.tool_command(TOOL, todo), env=emuenv.tool_env("stock", ENV), capture_output=True, text=True, timeout=3600
            )
        except subprocess.TimeoutExpired as t:  # keep the lines that did report
            p = subprocess.CompletedProcess(t.cmd, -1, (t.stdout or b"").decode(errors="replace"), "timeout")
        # split on newlines only: splitlines() also splits on \x0c, which a console can hold inside a report
        got = [json.loads(x) for x in p.stdout.split("\n") if x.startswith("{")]
        got = [g for g in got if "line" in g]
        for g in got:
            out[g["line"]] = g
        done = len(got)
        if done > 1 and not got[-1]["prompt"]:
            done -= 1  # the failing line, not first in its boot: run it again first in the next boot
        elif done == 0:  # the boot itself failed: record the line as not run and go on
            out[todo[0]] = {"line": todo[0], "prompt": False, "stop": {"why": "boot: " + p.stderr[-200:]}, "words": [], "reads": [], "console": ""}
            done = 1
        todo = todo[done:]
    return out


def crawl_family(family):
    """Return {line: report} for one family: probe each node down to MAX_DEPTH words, run each command bare."""
    reports = {}
    level = [(family,)]
    while level:
        lines = []
        for path in level:
            lines += [" ".join(path + (PROBE,)), " ".join(path)]
        got = run_lines(lines)
        # a node whose probe read nothing may check its argument count first: probe again with arguments after it
        pad = [" ".join(path + (PROBE, "0", "0", "0")) for path in level if not got[" ".join(path + (PROBE,))]["words"]
               and not got[" ".join(path + (PROBE,))]["reads"] and got[" ".join(path + (PROBE,))]["prompt"]]
        if pad:
            got.update(run_lines(pad))
        reports.update(got)
        nxt = []
        for path in level:
            for word, _, _ in words_of(reports, path):
                child = path + (word,)
                if len(child) < MAX_DEPTH and word != "help" and path not in LEAF_PARENTS and child != path:
                    nxt.append(child)
        # the words that are not typed further (a help, the last level) still run bare
        bare = [" ".join(path + (w[0],)) for path in level if path not in LEAF_PARENTS for w in words_of(reports, path)]
        bare = [x for x in bare if x not in reports and tuple(x.split()) not in nxt]
        if bare:
            reports.update(run_lines(bare))
        level = nxt
    return reports



def words_of(reports, path):
    """Return the [word, site, string address] the shell compared with the probe after PATH (both probe forms)."""
    seen, out = set(), []
    for line in (" ".join(path + (PROBE,)), " ".join(path + (PROBE, "0", "0", "0"))):
        for w in reports.get(line, {}).get("words", []):
            # an empty name (per, sdk: the bare family's entry, its help) is not a word one can type after PATH
            if w[0] not in seen and w[0] != PROBE and w[0].strip():
                seen.add(w[0])
                out.append(w)
    return out


def block0():
    d = emuenv.blocks("stock")
    man = json.load(open(os.path.join(d, "manifest.json")))
    f = next(b["file"] for b in man["blocks"] if struct.unpack_from("<H", bytes.fromhex(b["header"]), 20)[0] == 0x0100)
    return open(os.path.join(d, f), "rb").read()


def handler(blk, addr):
    """Return the handler of the {name, handler} table entry whose name word is ADDR, or '' (no such entry)."""
    want, hits = struct.pack("<I", addr), set()
    o = blk.find(want)
    while o >= 0:
        if o % 4 == 0 and o + 8 <= len(blk):
            h = struct.unpack_from("<I", blk, o + 4)[0]
            if BASE <= h < BASE + len(blk):
                hits.add(h)
        o = blk.find(want, o + 1)
    return "0x%08X" % hits.pop() if len(hits) == 1 else ""


def text(report):
    """Return what a line printed, without its echo and the prompt."""
    t = report.get("console", "").replace("\r", "")
    t = t.split("\n", 1)[1] if "\n" in t else ""
    return t.replace("USR> ", "").strip()


def outcome(report):
    if report is None:
        return "not run"
    if report.get("stop"):
        return "lab fault: " + str(report["stop"].get("why", ""))[:60]
    if report.get("rebooted"):
        return "restarts the camera"
    if not report.get("prompt"):
        return "no prompt within 3 s (waits, or powers off)"
    return "answers"


def kinds(reports, path):
    """Return how the word after PATH is read: the reader kinds of the probe's read addresses, and unknown readers."""
    ks, unknown = [], []
    for line in (" ".join(path + (PROBE,)), " ".join(path + (PROBE, "0", "0", "0"))):
        for pc in reports.get(line, {}).get("reads", []):
            a = int(pc, 16)
            k = next((k for lo, hi, k in READERS if lo <= a < hi), None)
            if k is None:
                unknown.append(pc)
            elif k not in ks:
                ks.append(k)
    return ks, sorted(set(unknown))


def allow_heads():
    data = json.load(open(ALLOW))
    heads = [e["line"].split() for e in data["lines"]]
    queries = set(data["sdk_queries"])
    return heads, queries


def covered(path, heads, queries):
    if len(path) == 3 and path[:2] == ("sdk", "api"):
        return path[2] in queries
    for h in heads:
        if len(h) >= len(path) and all(a == b or a.startswith("<") for a, b in zip(h, path)):
            return True
    return False


def build(reports):
    """Return the TSV text of the inventory from the crawl's reports."""
    blk = block0()
    heads, queries = allow_heads()
    rows, help_root = [], text(reports.get("help", {}))

    def walk(path, parent_text):
        sibs = {w[0] for w in words_of(reports, path)}
        for word, site, saddr in words_of(reports, path):
            child = path + (word,)
            line = " ".join(child)
            if child in seen:
                continue
            seen.add(child)
            rx = re.compile(r"(?<![\w])" + re.escape(word) + r"(?![\w])")
            hits = [l.strip() for l in parent_text.splitlines() if rx.search(l)]
            # the help line that describes the word, not a list of the words (it names 3 or more of them)
            hl = next((l for l in hits if len(sibs & set(re.findall(r"[\w-]+", l))) < 3), "")
            subs = words_of(reports, child)
            ks, unknown = kinds(reports, child)
            if subs:
                args = "keyword: " + " ".join(w[0] for w in subs)
            elif path in LEAF_PARENTS:
                args = "see data/cam/sdk-api.tsv"
            else:
                args = ", ".join(k for k in ks if k != "keyword") or "none read"
            bare = reports.get(line)
            ans = text(bare).splitlines()[0][:120] if bare and text(bare) else ""
            rows.append([line, str(len(child)), handler(blk, int(saddr, 16)), site, "yes" if hits else "no", hl[:160],
                         args, "sdk-api.tsv" if path in LEAF_PARENTS else outcome(bare), ans,
                         "yes" if covered(child, heads, queries) else "no", " ".join(unknown)])
            ctext = "\n".join(text(reports.get(x, {})) for x in (line, line + " " + PROBE, line + " help"))
            walk(child, ctext)

    seen = set()
    walk((), help_root)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, escapechar="\\")
    w.writerow(COLUMNS)
    for r in rows:
        w.writerow([c.replace("\t", " ") for c in r])
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("workdir")
    ap.add_argument("-j", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.workdir, exist_ok=True)
    cache = os.path.join(a.workdir, "crawl.json")
    sha = emuenv.sha256(emuenv.STOCK_BIN)
    reports = None
    if os.path.exists(cache):
        d = json.load(open(cache))
        reports = d["reports"] if d.get("sha256") == sha and d.get("tool") == emuenv.sha256(TOOL) else None
    if reports is None:
        root = run_lines([PROBE, "help"])
        families = [w[0] for w in root[PROBE]["words"]]
        if len(families) != 54:  # the dispatcher's table holds 54: fewer means the lab did not run the line
            sys.exit(f"the shell compared qzqz with {len(families)} families, not 54: {root[PROBE]}")
        reports = dict(root)
        tool = emuenv.sha256(TOOL)

        def family(name):  # a finished family is kept in WORKDIR, so a crawl that stops goes on from there
            path = os.path.join(a.workdir, f"family-{name}.json")
            if os.path.exists(path):
                d = json.load(open(path))
                if d.get("sha256") == sha and d.get("tool") == tool:
                    return d["reports"]
            got = crawl_family(name)
            json.dump({"sha256": sha, "tool": tool, "reports": got}, open(path, "w"))
            return got

        with concurrent.futures.ThreadPoolExecutor(a.j) as pool:
            for got in pool.map(family, families):
                reports.update(got)
        json.dump({"sha256": sha, "tool": emuenv.sha256(TOOL), "reports": reports}, open(cache, "w"))
    tsv = build(reports)
    if a.check:
        if open(OUT).read() != tsv:
            sys.exit(f"{os.path.relpath(OUT, ROOT)} differs from the generator's output: run {sys.argv[0]} WORKDIR")
        print("up to date")
        return
    with open(OUT, "w") as f:
        f.write(tsv)
    print("wrote", os.path.relpath(OUT, ROOT), tsv.count("\n") - 1, "commands")


if __name__ == "__main__":
    main()
