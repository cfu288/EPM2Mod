"""Append the card runner's rows to tools/space-ledger (candidates, pointer waivers, superseded) from the two specs.
Research code, run once after gen/card-runner/mkspec.py.

    uv run python experiments/2026-12-07-card-runner/scripts/ledger_rows.py
"""
import json
import re

ops = json.load(open("data/specs/custom-menu-rows-7.json"))["ops"] + json.load(open("data/specs/card-runner.json"))["ops"]
src = "experiments/2026-12-07-card-runner/NOTES.md section 3"
words = [(o["_addr"], o["expect"], re.search(r", (\w+)'s handler word", o["_note"])[1]) for o in ops if "handler word" in o["_note"]]
cand = [m.groups() for o in ops if (m := re.search(r"handlers (\w+)-(\w+) \(0x([0-9A-F]{8})-0x([0-9A-F]{8})", o["_note"]))]
with open("tools/space-ledger/candidates.tsv", "a") as f:
    for a, b, lo, hi in cand:
        f.write(f"{lo}\t{hi}\tcode\tchecked\t{src}\t`sdk api` handlers {a}-{b} of the take-first list, whole handlers in address "
                "order: each one's only reference is its word in the `sdk api` table (pointer waivers), which "
                "data/specs/custom-menu-rows-7.json or data/specs/card-runner.json points at a stock `clr d0` / `retf`; "
                "the strict reference test of gen/card-runner/mkspec.py (every byte offset, four aliases, no call, jump "
                "or branch from outside) passes for each. The handlers held the card runner's code and tables on the "
                "camera on 2026-12-07 (one run of data/builds/card-runner.json, label 2026.12.22: "
                "docs/camera-log/2026-12-07-card-runner.md)\n")
with open("tools/space-ledger/pointer-waivers.tsv", "a") as f:
    for a, e, nm in words:
        x = int(a, 16)
        f.write(f"{x:08X}\t{x + 4:08X}\t{e}\thandler word of {nm} in the `sdk api` table 0x7EBF8180 (636 x 12 B; reader "
                f"0x7E9A074B, a debug shell command): the one reference to its handler's bytes, which hold the card runner "
                f"({src}); the spec that writes the bytes points this word at a stock stub\n")
with open("tools/space-ledger/superseded.tsv", "a") as f:
    f.write("data/specs/custom-menu-rows-6.json\tdata/specs/custom-menu-rows-7.json\tcustom-menu-rows-7 is custom-menu-rows-6 "
            "with one more added row (Run EPM2CMD.TXT in group J): the same operations, its item table one row longer and "
            "moved into `sdk api` handler bytes (n13-), its child list one entry longer and moved to 0x7EBF1FC0, the Debug "
            "Log value list in place at 0x7EE3CF04 (experiments/2026-12-07-card-runner/NOTES.md)\n")
print(cand, len(words))
