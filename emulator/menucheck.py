#!/usr/bin/env python3
"""The menu comparison: do two menu crawls (emulator/boot/crawl-all.sh) show the same screens? Python standard
library only. tools/menu-check.sh runs it for the builds that a change touches.

  menucheck.py hashes CRAWL_DIR OUT.tsv       write the hash list of a crawl output folder: one line "NAME SHA256"
                                              for each screen NAME.png
  menucheck.py compare BASE NEW [--description data/builds/NAME.json]
                                              BASE, NEW: a hash list, or a folder of hash lists that together are
                                              one crawl (the parts that SHARD=i/n makes)

Exit status of compare: 0 pass, 1 fail, 2 wrong arguments. The rule (RULE below is printed with --rule):

  A screen is one PNG file of the crawl. Its name says where the crawl found it: the unit (tabs, sm1, sm2, pb,
  cust, custrows00 to custrows15, acc, setup), then the cursor position on each level, for example sm2.03.01.
    1. Units other than custrowsNN are compared name by name: a screen differs (other bytes), is lost (in the
       base only) or is added (in the new crawl only).
    2. The custrowsNN units walk the rows of the Custom Menu, which is one long list, 8 rows a unit. One more row
       moves every later row to another name, so these units are compared by content: a screen is lost when no
       custrowsNN screen of the new crawl has its bytes, and added in the reverse case. It is listed under the
       first name that shows it. When no screen is lost or added, the names are compared as in 1, so a screen
       that only moved is found too.
  The new crawl passes when it has no such screen. When the change is intended, the build description lists the
  screens in "menu_differs": {"screens": [{"prefix": TEXT, "why": TEXT}, ...]}. A screen is declared when its
  name starts with a prefix. The new crawl then passes only if every differing, lost and added screen is declared
  and every prefix has one or more of them: a declaration that nothing uses fails.
"""
import argparse
import hashlib
import json
import os
import sys

RULE = __doc__.split("Exit status of compare: 0 pass, 1 fail, 2 wrong arguments. ", 1)[1]
ROWS = "custrows"  # the units of rule 2
SHOWN = 200  # the most screens that one result prints


def hashes(folder):
    """Return {screen name: sha256 of its PNG file} of a crawl output folder."""
    found = {}
    for name in sorted(os.listdir(folder)):
        if name.endswith(".png"):
            with open(os.path.join(folder, name), "rb") as f:
                found[name[:-4]] = hashlib.sha256(f.read()).hexdigest()
    return found


def read_lists(path):
    """Return {screen name: sha256} of a hash list, or of every *.tsv hash list in a folder."""
    files = sorted(os.path.join(path, f) for f in os.listdir(path) if f.endswith(".tsv")) if os.path.isdir(path) else [path]
    found = {}
    for file in files:
        with open(file) as f:
            for line in f:
                name, digest = line.split()
                if name in found:
                    raise ValueError(f"{file}: the screen {name} is in two hash lists")
                found[name] = digest
    if not found:
        raise ValueError(f"{path}: no screens")
    return found


def differences(base, new):
    """Return the screens that the rule finds, sorted: (name, "differs" | "is lost" | "is added") each."""
    found = []

    def by_name(names):
        for name in names:
            if name not in new:
                found.append((name, "is lost"))
            elif name not in base:
                found.append((name, "is added"))
            elif base[name] != new[name]:
                found.append((name, "differs"))

    names = set(base) | set(new)
    rows = {name for name in names if name.startswith(ROWS)}
    by_name(names - rows)
    for mine, other, what in ((base, new, "is lost"), (new, base, "is added")):
        theirs = {other[name] for name in rows if name in other}
        seen = set()
        for name in sorted(rows & set(mine)):
            if mine[name] not in theirs and mine[name] not in seen:
                found.append((name, what))
            seen.add(mine[name])
    if not any(name in rows for name, _ in found):
        by_name(rows)
    return sorted(found)


def check(base, new, declared=()):
    """Return (problems, found): the lines that say why the new crawl fails (none: it passes), and differences()."""
    found = differences(base, new)
    problems = [f"{name} {what}" for name, what in found if not any(name.startswith(p) for p in declared)]
    unused = [p for p in declared if not any(name.startswith(p) for name, _ in found)]
    return problems + [f"a declared difference did not happen: no screen whose name starts with {p}" for p in unused], found


def main(argv):
    ap = argparse.ArgumentParser(prog="menucheck.py", description=__doc__.split("\n")[0])
    ap.add_argument("--rule", action="store_true", help="print the comparison rule and stop")
    ap.add_argument("command", nargs="?", choices=("hashes", "compare"))
    ap.add_argument("first", nargs="?", help="hashes: the crawl output folder. compare: the base's hash list(s)")
    ap.add_argument("second", nargs="?", help="hashes: the hash list to write. compare: the new crawl's hash list(s)")
    ap.add_argument("--description", help="compare: the build description of the new crawl; its menu_differs is the declaration")
    a = ap.parse_args(argv)
    if a.rule:
        print(RULE)
        return 0
    if not (a.command and a.first and a.second):
        ap.print_usage(sys.stderr)
        return 2
    if a.command == "hashes":
        found = hashes(a.first)
        with open(a.second, "w") as f:
            f.writelines(f"{name} {digest}\n" for name, digest in found.items())
        print(f"{a.second}: {len(found)} screens")
        return 0
    declared = []
    if a.description:
        with open(a.description) as f:
            declared = [entry["prefix"] for entry in (json.load(f).get("menu_differs") or {}).get("screens", [])]
    try:
        base, new = read_lists(a.first), read_lists(a.second)
    except (OSError, ValueError) as e:
        print(f"menucheck.py: {e}", file=sys.stderr)
        return 2
    problems, found = check(base, new, declared)
    print(f"base {a.first}: {len(base)} screens; new {a.second}: {len(new)} screens; {len(found)} differ, are lost or are added; declared prefixes: {' '.join(declared) or 'none'}")
    for name, what in found[:SHOWN]:
        print(f"  {name} {what}")
    if len(found) > SHOWN:
        print(f"  ... and {len(found) - SHOWN} more")
    if problems:
        print(f"FAIL: {len(problems)} not as declared")
        for line in problems[:SHOWN]:
            print(f"  {line}")
        if len(problems) > SHOWN:
            print(f"  ... and {len(problems) - SHOWN} more")
        return 1
    print("PASS" + (": every difference is declared, and each declared prefix has one" if found else ": the same screens"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
