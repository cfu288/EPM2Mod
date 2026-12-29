#!/usr/bin/env python3
"""Find empty countdown loops (setlb; decrement; compare with 0; loop) in a disassembly made by disasm.sh.

    uv run python -I delays.py WORK/dis/E101.s [CONTEXT=6]

Prints each loop with the instructions before it, so that the loop count and any multiplier can be read.
"""

import re
import sys


def rows(path):
    for line in open(path):
        cells = line.rstrip("\n").split("\t")
        if len(cells) >= 3 and cells[2].strip():
            yield cells[0].strip(": "), cells[2].strip(), (cells[3] if len(cells) > 3 else "").strip()


def is_countdown(body):
    """Only register arithmetic between setlb and the loop instruction, and one step down."""
    names = [name for _, name, _ in body]
    if not body or any(n not in ("add", "sub", "cmp", "nop", "inc", "tst") for n in names):
        return False
    if any("(" in args for _, _, args in body):
        return False
    return any(n == "sub" or n == "inc" or (n == "add" and re.match(r"-?1,", a)) for _, n, a in body)


def main():
    code, context = list(rows(sys.argv[1])), int(sys.argv[2]) if len(sys.argv) > 2 else 6
    for i, (_, name, _) in enumerate(code):
        if name != "setlb":
            continue
        for end in range(i + 1, min(i + 14, len(code))):
            if re.fullmatch(r"l(gt|hi|ne|cc|cs|ls|le|lt|ge|eq|ra)", code[end][1]):
                if is_countdown(code[i + 1 : end]):
                    print("\n".join(" ".join(r) for r in code[max(0, i - context) : end + 1]), "\n")
                break


if __name__ == "__main__":
    main()
