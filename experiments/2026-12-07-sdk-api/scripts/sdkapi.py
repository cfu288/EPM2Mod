"""Run `sdk api` shell commands on the E-PM2 firmware in the emulator's boot lab and record what each does.

    uv run python experiments/2026-12-07-sdk-api/scripts/sdkapi.py table                # list the 636 commands
    uv run python experiments/2026-12-07-sdk-api/scripts/sdkapi.py run OUT A13 'l07' 'r08 1'
    uv run python experiments/2026-12-07-sdk-api/scripts/sdkapi.py run OUT --all -j 6  # every command, no arguments
    uv run python experiments/2026-12-07-sdk-api/scripts/sdkapi.py run OUT --file cmds.txt

Each command runs in a fresh boot (so one command cannot spoil the next): boot 3 s of lab time, type `:` (S_SHELL
passes lines to U_SHELL), then `sdk api NAME ARGS`, then the harmless `sdk api l01` as a sign of life, then press MENU
to see that the GUI still answers. OUT/NAME.json holds the report lines of scripts/sdkrun.mjs; OUT/NAME/ holds the
screens that changed. Env: IMAGE (default: stock), E101_STATE, E101_CARD, E101_RTC pass through to the lab.
"""

import argparse
import bisect
import concurrent.futures
import json
import os
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "emulator"))
import emuenv  # noqa: E402

BASE = 0x7E421020  # block 0 runtime base
TABLE, COUNT = 0x7EBF8180, 636  # {short name*, method name*, handler*}
LO, HI = 0x7E9A171D, 0x7E9BFA7E  # the handler range


def block0():
    """Return block 0 of IMAGE (default stock; a .BIN path works too)."""
    d = emuenv.blocks(os.environ.get("IMAGE", "stock"))
    man = json.load(open(os.path.join(d, "manifest.json")))
    f = next(b["file"] for b in man["blocks"] if struct.unpack_from("<H", bytes.fromhex(b["header"]), 20)[0] == 0x0100)
    return open(os.path.join(d, f), "rb").read()


def cstr(blk, a):
    o = a - BASE
    return blk[o : blk.index(b"\0", o)].decode("latin-1")


def table(blk):
    """Return [(short, method, handler, size, refs, inner)] in table order. size: bytes to the next handler
    (approximate). refs: places in block 0 that hold the handler address as a word or reach it by a call or jump
    (static scan, unaligned words too; data decoded as code can add false hits). inner: aligned words, calls and
    jumps from outside the handler to a byte inside it other than its entry (a helper that other code uses; the
    decoded call and jump bytes can be data, so a hit is a lead, not proof)."""
    rows = []
    for i in range(COUNT):
        s, m, h = struct.unpack_from("<III", blk, TABLE - BASE + 12 * i)
        rows.append([cstr(blk, s), cstr(blk, m), h])
    starts = sorted({r[2] for r in rows}) + [HI + 1]
    span = {h: (h, next(x for x in starts if x > h)) for h in starts[:-1]}
    refs = {h: 0 for h in span}
    inner = {h: 0 for h in span}

    def hit(site, t):
        if not LO <= t <= HI:
            return
        h = starts[bisect.bisect_right(starts, t) - 1]
        lo, hi = span[h]
        if t == h:
            refs[h] += 1
        elif not lo <= site < hi:
            inner[h] += 1

    for o in range(len(blk) - 5):
        site = BASE + o
        w = struct.unpack_from("<I", blk, o)[0]
        if o % 4 == 0:
            hit(site, w)
        elif w in span:  # an unaligned word counts for the entry only
            refs[w] += 1
        op = blk[o]
        if op in (0xCD, 0xCC):  # call / jmp d16
            hit(site, (site + struct.unpack_from("<h", blk, o + 1)[0]) & 0xFFFFFFFF)
        elif op in (0xDD, 0xDC):  # call / jmp d32
            hit(site, (site + struct.unpack_from("<i", blk, o + 1)[0]) & 0xFFFFFFFF)
    return [(s, m, h, span[h][1] - h, refs[h], inner[h]) for s, m, h in rows]


def lines_of(cmd):
    """The shell lines of one item: `NAME ARGS` is `sdk api NAME ARGS`; `!LINE` is a raw shell line (`!app key m`);
    `;` separates the steps of a sequence run in one boot."""
    return [x.strip()[1:] if x.strip().startswith("!") else f"sdk api {x.strip()}" for x in cmd.split(";") if x.strip()]


def run_one(out, cmd, image):
    """Run one item (see lines_of) in a fresh boot; return its report lines."""
    name = re.sub(r"[^A-Za-z0-9.-]+", "_", cmd).strip("_")[:80]
    shots = os.path.join(out, name)
    env = emuenv.tool_env(image, {"ISITES": os.path.join(HERE, "isites.txt"), "GUICHECK": "1"})
    args = [shots, ":", *lines_of(cmd), "sdk api l01"]
    p = subprocess.run(emuenv.tool_command(os.path.join(HERE, "sdkrun.mjs"), args), env=env, capture_output=True, text=True, timeout=1800)
    lines = [json.loads(x) for x in p.stdout.split("\n") if x.startswith("{")]
    if p.returncode:
        lines.append({"exit": p.returncode, "stderr": p.stderr[-800:]})
    with open(os.path.join(out, name + ".json"), "w") as f:
        f.write("\n".join(json.dumps(x) for x in lines) + "\n")
    return cmd, lines


def summary(cmd, lines):
    """One line: prompt back for every step, sign of life, GUI, screens, first output line of the last step."""
    rep = {x.get("line"): x for x in lines if "line" in x}
    steps = [rep.get(x, {}) for x in lines_of(cmd)]
    life = rep.get("sdk api l01", {})
    gui = next((x["guicheck"] for x in lines if "guicheck" in x), None)
    text = steps[-1].get("console", "").replace("\r", "").split("\n")[1:3] if steps else []
    pngs = ",".join(x["png"] for x in steps if x.get("png"))
    prompts = "".join("P" if x.get("prompt") else "H" for x in steps)
    return f"{cmd[:40]:40} prompt={prompts} life={life.get('prompt')} gui={gui} png={pngs} {' | '.join(text)[:90]}"


def run_chunks(out, items, prefix, image, size, jobs):
    """Run many items in few boots: up to SIZE items per boot after the PREFIX steps. When a step hangs (no prompt),
    that item is recorded as a hang and the items after it go on in a fresh boot. Writes OUT/items.jsonl."""
    queue = [items[i : i + size] for i in range(0, len(items), size)]
    done, n = [], 0
    env = emuenv.tool_env(image, {"ISITES": os.path.join(HERE, "isites.txt"), "STOPONHANG": "1", "CMDMS": "3000"})
    pre = lines_of(prefix) if prefix else []

    def boot(chunk, k):
        shots = os.path.join(out, f"c{k:03d}")
        steps = [y for x in chunk for y in lines_of(x)]
        p = subprocess.run(
            emuenv.tool_command(os.path.join(HERE, "sdkrun.mjs"), [shots, ":", *pre, *steps]),
            env=env, capture_output=True, text=True, timeout=1800,
        )
        reps = [json.loads(x) for x in p.stdout.split("\n") if x.startswith("{") and '"line"' in x]
        return chunk, k, reps[1 + len(pre) :], reps[1 : 1 + len(pre)]

    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        while queue:
            batch = []
            for chunk in queue:
                batch.append(pool.submit(boot, chunk, n))
                n += 1
            queue = []
            for f in concurrent.futures.as_completed(batch):
                chunk, k, reps, prereps = f.result()
                i = 0
                for item in chunk:
                    m = len(lines_of(item))
                    got = reps[i : i + m]
                    i += m
                    if len(got) < m and chunk.index(item) > 0:  # the boot ended early: run the rest again
                        queue.append(chunk[chunk.index(item) :])
                        break
                    done.append({"item": item, "prefix": prefix, "boot": k, "prefix_ok": all(r.get("prompt") for r in prereps),
                                 "steps": got, "hang": len(got) < m or not all(r.get("prompt") for r in got)})
                    if done[-1]["hang"]:
                        rest = chunk[chunk.index(item) + 1 :]
                        if rest:
                            queue.append(rest)
                        break
                print(f"boot {k}: {len(chunk)} items, {len(done)} done", flush=True)
    with open(os.path.join(out, "items.jsonl"), "w") as f:
        for d in done:
            f.write(json.dumps(d) + "\n")
    return done


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    sub.add_parser("table")
    r = sub.add_parser("run")
    r.add_argument("out")
    r.add_argument("cmds", nargs="*")
    r.add_argument("--all", action="store_true")
    r.add_argument("--file")
    r.add_argument("-j", type=int, default=4)
    c = sub.add_parser("chunk", help="many items in few boots (a hang restarts the boot); writes OUT/items.jsonl")
    c.add_argument("out")
    c.add_argument("--file", required=True)
    c.add_argument("--prefix", default="", help="steps run first in every boot, for example N01 (startPlayService)")
    c.add_argument("--size", type=int, default=25)
    c.add_argument("-j", type=int, default=4)
    a = ap.parse_args()
    blk = block0()
    rows = table(blk)
    if a.what == "table":
        print("name\tmethod\thandler\tsize\trefs\tinner")
        for s, m, h, size, refs, inner in rows:
            print(f"{s}\t{m}\t{h:#010x}\t{size}\t{refs}\t{inner}")
        return 0
    if a.what == "chunk":
        os.makedirs(a.out, exist_ok=True)
        items = [x.strip() for x in open(a.file) if x.strip() and not x.startswith("#")]
        run_chunks(a.out, items, a.prefix, os.environ.get("IMAGE", "stock"), a.size, a.j)
        return 0
    cmds = list(a.cmds)
    if a.all:
        cmds += [s for s, *_ in rows]
    if a.file:
        cmds += [x.strip() for x in open(a.file) if x.strip() and not x.startswith("#")]
    os.makedirs(a.out, exist_ok=True)
    image = os.environ.get("IMAGE", "stock")
    with concurrent.futures.ThreadPoolExecutor(a.j) as pool:
        for cmd, lines in pool.map(lambda c: run_one(a.out, c, image), cmds):
            print(summary(cmd, lines), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
