"""The card runner's allow-list in the firmware: compiled from data/cam/allow.json and camshell.NEVER, and a model of
the camera's check that reads the compiled bytes (the unit test compares it with camshell's Guard).

A line is checked as the camera checks it (runner.s, CHECK):
  1. length 1..127 and printable ASCII (codes 4, 5);
  2. `send ` in front is dropped; `wait S` is a step (0..60 s, else code 7); `expect`, `save`, `until` are code 8;
  3. a never-send prefix: camshell.NEVER expanded to literal prefixes (code 1), then the runner's own (code 9);
  4. the allow patterns: tokens split at single spaces; a setting pattern also checks the value (code 3);
     no pattern: code 2.
"""

from __future__ import annotations

import json
import os
import re
import struct
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
from epm2mod import camshell  # noqa: E402

ALLOW_JSON = os.path.join(ROOT, "data", "cam", "allow.json")
LINE_MAX, LINES_MAX, WAIT_MAX_MS = 127, 250, 60000  # 250 lines: a key takes three (press, release, wait); counters are u8
# Refused on the camera although the USB tool sends it after `file cd /`: `file memdump` writes the card, and a second
# card write in one boot sometimes failed in the lab (sdk-api NOTES 10.2). This one is in the firmware's own prefix
# table (code 9).
RUNNER_PREFIXES = ("file memdump",)
# The runner's own row (setting 448): `epm2mod cam` may arm a run over USB, but a script must not arm the next run
# itself, so its writes are left out of the camera's table (code 2).
RUNNER_SETTINGS = (448,)
# Keys a run may press. The shutter halves and Fn by `ui key skey` or `app evstat` (lab: each reached the app's event
# entry and gave the prompt back); the navigation keys (OK, the arrows, MENU, INFO) by `app evstat` only, by the owner's
# decision of 2026-12-08: a press word and then a release word, as a hand press gives them. In a run in the lab
# `app key m` sends the press alone (the mode screen opened, closed and opened again: the key's repeat), and a
# `ui key skey` level of MENU or an arrow did not act as a hand press either (experiments/2026-12-08-combined-2/NOTES.md),
# so those routes stay out. A script that presses the navigation keys can walk a live menu to Format, All Erase, Reset
# or Pixel Mapping, so each script is checked on the host before it goes to the card (gen/card-runner/script.py check,
# an emulator replay on the build). `app key` but Fn, `ui key okey` and the movie key stay out of the camera's table
# (code 2); power, playback, magnify and erase are not in allow.json's keys or lines at all.
RUN_KEYS = (256, 257, 11)
NAV_KEYS = (4, 5, 6, 7, 8, 137, 4613)


def _nav_lines() -> tuple[str, ...]:
    """Return the prefixes of the key lines the camera refuses: `app key` but Fn, `ui key okey`, `ui key skey` of every
    key but RUN_KEYS, and `app evstat` of every key but RUN_KEYS and NAV_KEYS."""
    with open(ALLOW_JSON) as f:
        data = json.load(f)
    keys = [int(k) for k in data["keys"]]
    fn = "app key zd"  # Fn on this body (sdk-api NOTES, the key table)
    letters = [e["line"] for e in data["lines"] if e["line"].startswith("app key ") and e["line"] != fn]
    return (
        tuple(letters)
        + ("ui key okey",)
        + tuple(f"ui key skey {k} " for k in keys if k not in RUN_KEYS)
        + tuple(f"app evstat {0x02000000 | s | k:x}" for k in keys if k not in RUN_KEYS + NAV_KEYS
                for s in (0, 0x10000))
    )


#: Every prefix the camera refuses that `epm2mod cam` sends: the camera's line set is the host's minus these.
RUNNER_NEVER = RUNNER_PREFIXES + _nav_lines() + tuple(
    f"app Set_Camera{u}Info {i} " for i in RUNNER_SETTINGS for u in ("", "User"))
COMPUTER_STEPS = ("expect", "save", "until")
REASONS = {
    1: "on the never-send list",
    2: "not in the allow-list",
    3: "a value the allow-list does not name for this setting",
    4: "longer than 127 characters",
    5: "not printable ASCII",
    6: "more than 250 lines",
    7: "wait takes 0 to 60 seconds",
    8: "expect, save and until run only on a computer",
    9: "refused on the camera: it writes the card",
}
# token kinds of the compiled patterns
LIT, DEC, NUM, ALT, WORD, DIR, SETV, INFO = 1, 2, 3, 4, 5, 6, 7, 8  # NUM: no placeholder uses it now
INFO_MAX = 1034  # the highest info id the camera's table can hold (INFOMAP after the patterns, one bit per id)


def expand(rx: str) -> list[str]:
    """Return the literal prefixes a NEVER rule matches: `^`, literals, `\\.`, `[ab]`, `(a|b)` (nested), `\\b`
    (dropped: a prefix also refuses longer words) and `(?!...)` (dropped: refuses more). Anything else raises."""
    assert rx.startswith("^"), rx
    pos = 1

    def seq(stop: str) -> list[str]:
        nonlocal pos
        out = [""]
        while pos < len(rx) and rx[pos] not in stop:
            c = rx[pos]
            if rx.startswith("(?!", pos):
                depth, pos = 1, pos + 3
                while depth:
                    depth += {"(": 1, ")": -1}.get(rx[pos], 0)
                    pos += 1
                continue
            if c == "(":
                pos += 1
                alts = seq("|)")
                while rx[pos] == "|":
                    pos += 1
                    alts += seq("|)")
                pos += 1
                out = [a + b for a in out for b in alts]
            elif c == "[":
                end = rx.index("]", pos)
                chars = rx[pos + 1 : end]
                assert re.fullmatch(r"[A-Za-z0-9]+", chars), rx
                out, pos = [a + b for a in out for b in chars], end + 1
            elif c == "\\":
                nxt = rx[pos + 1]
                if nxt == "Z":  # the end of the line: a prefix refuses more
                    assert pos + 2 == len(rx), rx
                elif nxt != "b":
                    assert nxt in ".-", rx
                    out = [a + nxt for a in out]
                pos += 2
            else:
                # a top-level `|` (a group's `|` ends seq) or a later `^` would become a literal character
                assert c not in "*+?{}$.|^", "NEVER rule %r has a construct the runner cannot expand" % rx
                out, pos = [a + c for a in out], pos + 1
        return out

    got = seq("")
    assert pos == len(rx)
    return got


def never_prefixes() -> list[str]:
    """Return the camera's never-send prefixes of camshell.NEVER, each checked against its rule."""
    out: list[str] = []
    for rule in camshell.NEVER:
        for p in expand(rule):
            assert re.search(rule, p + " x") or re.search(rule, p), (rule, p)
            if p not in out:
                out.append(p)
    return out


def _tok(kind: int, *data: int, words: tuple[str, ...] = ()) -> bytes:
    b = bytes([kind, *data])
    if kind == LIT:
        (w,) = words
        b += bytes([len(w)]) + w.encode()
    elif kind == ALT:
        b += bytes([len(words)]) + b"".join(bytes([len(w)]) + w.encode() for w in words)
    return b


def refused(line: str) -> bool:
    """Return whether the camera refuses a line that the USB tool may send (RUNNER_NEVER)."""
    return line.startswith(RUNNER_NEVER)


def compile_allow(data: dict) -> tuple[bytes, list[str]]:
    """Return the compiled patterns (u16 length, tokens; a 0 length ends the list) and the source line of each."""
    keys = [int(k) for k in data["keys"]]
    keywords = tuple(f"{0x02000000 | s | k:x}" for k in keys for s in (0, 0x10000))
    holders = {
        "<n>": [_tok(DEC, 1, 5)],
        "<bit>": [_tok(ALT, words=("0", "1"))],
        "<word>": [_tok(WORD)],
        "<dir>": [_tok(DIR)],
        "<lba>": [_tok(DEC, 1, 10)],
        "<keyword>": [_tok(ALT, words=tuple(w for w in keywords if not refused("app evstat " + w)))],
        "<skey>": [_tok(ALT, words=tuple(str(k) for k in keys if not refused(f"ui key skey {k} 0")))],
    }
    sets = [(int(k), v["values"]) for k, v in data["settings"].items() if "values" in v and int(k) not in RUNNER_SETTINGS]
    setv = bytes([SETV, len(sets)]) + b"".join(
        struct.pack("<HB", i, len(vs)) + struct.pack("<%dH" % len(vs), *vs) for i, vs in sets
    )
    subs = camshell.placeholders(data)
    for name in ("<num>", "<sector>"):  # an alternation of literal words
        words = tuple(w for w in re.sub(r"^\(\?:(.*)\)$", r"\1", subs[name]).split("|")) if "|" in subs[name] else tuple(
            str(d) for d in range(10) if re.fullmatch(subs[name], str(d)))
        assert all(re.fullmatch(subs[name], w) for w in words), name
        holders[name] = [_tok(ALT, words=words)]
    info = [k for k in range(100000) if re.fullmatch(subs["<info>"], str(k))]
    assert info == sorted(data["info_ids"]) and info[-1] <= INFO_MAX and not re.fullmatch(subs["<info>"], "01")
    holders["<info>"] = [bytes([INFO])]
    infomap = bytearray(INFO_MAX // 8 + 1)
    for k in info:
        infomap[k >> 3] |= 1 << (k & 7)
    # sdk api: every query alone, then per argument the queries that ran with it (camshell.query_patterns)
    args: dict[str, list[str]] = data.get("sdk_query_args", {})
    queries = [[_tok(ALT, words=tuple(data["sdk_queries"]))]]
    for arg in sorted({a for v in args.values() for a in v}):
        names = tuple(q for q in data["sdk_queries"] if arg in args.get(q, ()))
        queries.append([_tok(ALT, words=names)] + [_tok(LIT, words=(w,)) for w in arg.split(" ")])
    out, src = b"", []
    for entry in data["lines"]:
        line = entry["line"]
        if any(line.startswith(p) for p in RUNNER_NEVER + tuple(never_prefixes())):
            continue
        variants: list[list[bytes]] = [[]]
        for word in line.split(" "):
            assert word, line
            if word == "<query>":
                variants = [v + q for v in variants for q in queries]
            elif word == "<setting>":
                variants = [v + [setv] for v in variants]
            elif word.startswith("<"):
                assert word in holders, "allow.json placeholder %s inside a word or unknown: %r" % (word, line)
                variants = [v + holders[word] for v in variants]
            else:
                assert "<" not in word, line
                variants = [v + [_tok(LIT, words=(word,))] for v in variants]
        for v in variants:
            body = b"".join(v)
            out += struct.pack("<H", 2 + len(body)) + body
            src.append(line)
    return out + b"\0\0" + bytes(infomap), src


def prefix_table(prefixes: list[str]) -> bytes:
    """Return {u8 length, characters} per prefix and a 0 byte."""
    return b"".join(bytes([len(p)]) + p.encode() for p in prefixes) + b"\0"


def load() -> dict:
    """Return the allow-list data file."""
    with open(ALLOW_JSON) as f:
        return json.load(f)


# ---- the model of the camera's check, on the compiled bytes ----


def _match_token(kind: int, tab: bytes, at: int, tok: str) -> tuple[bool, int]:
    """Return whether tok fits the token at tab[at], and the offset of the next token."""
    if kind == LIT:
        n = tab[at + 1]
        return tok == tab[at + 2 : at + 2 + n].decode(), at + 2 + n
    if kind == DEC:
        lo, hi = tab[at + 1], tab[at + 2]
        return tok.isdigit() and tok.isascii() and lo <= len(tok) <= hi, at + 3
    if kind == NUM:  # pragma: no cover - not compiled since <num> became a word list
        hexd = "0123456789abcdefABCDEF"
        ok = (tok.isdigit() and 1 <= len(tok) <= 5) or (
            3 <= len(tok) <= 6 and tok[:2] == "0x" and all(c in hexd for c in tok[2:])
        )
        return ok, at + 1
    if kind == ALT:
        n, p, ok = tab[at + 1], at + 2, False
        for _ in range(n):
            ln = tab[p]
            ok = ok or tok == tab[p + 1 : p + 1 + ln].decode()
            p += 1 + ln
        return ok, p
    if kind == INFO:
        ok = tok.isdigit() and len(tok) <= 4 and (tok == "0" or tok[0] != "0") and int(tok) <= INFO_MAX
        ok = ok and bool(_infomap(tab)[int(tok) >> 3] >> (int(tok) & 7) & 1)
        return ok, at + 1
    if kind == WORD:
        return 1 <= len(tok) <= 32 and all(c.isalnum() or c in "_.-" for c in tok), at + 1
    if kind == DIR:
        return tok in ("/", "..") or (
            1 <= len(tok) <= 8 and all(c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_" for c in tok)
        ), at + 1
    raise AssertionError(kind)


def _infomap(tab: bytes) -> bytes:
    """Return the info-id bitmap that follows the patterns' end mark."""
    at = 0
    while (size := struct.unpack_from("<H", tab, at)[0]) != 0:
        at += size
    return tab[at + 2 :]


def _pattern(tab: bytes, p: int, end: int, toks: list[str]) -> int | None:
    """Return None if the pattern at tab[p:end] does not fit, else 0, or 3 for a setting value it does not name."""
    i = 0
    while p < end:
        kind = tab[p]
        if kind == SETV:  # the id token and the value token, always last
            if i + 2 != len(toks):
                return None
            v = toks[i + 1]
            if not (v.isdigit() and len(v) <= 5) or (v[0] == "0" and v != "0"):
                return None
            n, q = tab[p + 1], p + 2
            for _ in range(n):
                sid, nv = struct.unpack_from("<HB", tab, q)
                if toks[i] == str(sid):
                    return 0 if int(toks[i + 1]) in struct.unpack_from("<%dH" % nv, tab, q + 3) else 3
                q += 3 + 2 * nv
            return None
        if i >= len(toks):
            return None
        ok, p = _match_token(kind, tab, p, toks[i])
        if not ok:
            return None
        i += 1
    return 0 if i == len(toks) else None


def match(tab: bytes, line: str) -> int:
    """Return 0 (allowed), 2 (no pattern) or 3 (a setting value not named) for a shell line: the first pattern
    that fits decides."""
    toks, at = line.split(" "), 0
    while True:
        (size,) = struct.unpack_from("<H", tab, at)
        if size == 0:
            return 2
        r = _pattern(tab, at + 2, at + size, toks)
        if r is not None:
            return r
        at += size


def check(tab: bytes, never: list[str], line: str) -> tuple[int, str, int]:
    """Return (code, the shell line, wait ms) for one stripped line of EPM2CMD.TXT: code 0 runs the shell line,
    code 0x100 waits ms, else a refusal code of REASONS."""
    if len(line) > LINE_MAX:
        return 4, line, 0
    if not all(0x20 <= ord(c) <= 0x7E for c in line):
        return 5, line, 0
    if line.startswith("send "):
        line = line[5:]
    m = re.fullmatch(r"wait (\d{1,2})(?:\.(\d{1,3}))?", line)
    if line.startswith("wait "):
        if not m:
            return 7, line, 0
        ms = int(m[1]) * 1000 + int((m[2] or "0").ljust(3, "0"))
        return (0x100, line, ms) if ms <= WAIT_MAX_MS else (7, line, 0)
    if line.split(" ")[0] in COMPUTER_STEPS:
        return 8, line, 0
    if any(line.startswith(p) for p in never):
        return 1, line, 0
    if line.startswith(RUNNER_PREFIXES):
        return 9, line, 0
    return match(tab, line), line, 0


SAMPLES = {
    "<n>": ["447", "0", "12345", "123456", "x1"],
    "<num>": ["0x0db1", "3505", "0x0db2", "3506", "0x12345", "0xg1", "0X1F"],
    "<sector>": ["0", "7", "8", "07", "x"],
    "<bit>": ["0", "1", "2"],
    "<word>": ["abc", "a.b-c_d", "x" * 33, "a/b"],
    "<dir>": ["/", "..", "DCIM", "dcim", "ABCDEFGHI", "."],
    "<lba>": ["0", "1234567890", "12345678901"],
    "<keyword>": ["2000101", "2010100", "3000101", "200010"],
    "<skey>": ["256", "257", "4617", "999"],
    "<setting>": ["6 1536", "6 1537", "447 1", "447 2", "9 1", "06 1536", "6 01536", "6 00", "6 0", "6 123456", "6",
                  "111 100", "111 101", "363 1", "406 1", "414 0", "469 1", "469 2", "448 0", "448 1", "449 0"],
    "<query>": ["M17", "M17 3", "M17 123456", "q01", "F07", "XYZ", "l06", "M09 1", "M09 2", "M09 01", "F20 2",
                "F20 3", "A06 1 1", "A06 1", "A06 1 2", "B22 0", "B22 1", "B02 1", "B02 10", "F13 1 1", "l06 1"],
    "<info>": ["447", "0", "1034", "1035", "0447", "00", "12345", "x", "6"] + [str(k) for k in range(1036)],
    "<memaddr>": ["7e47b368", "7E47B368"],
    "<memlen>": ["256", "99999"],
}


def corpus(data: dict) -> list[str]:
    """Return test lines: every allow line with valid and invalid fills, never-send lines and edge cases."""
    out: list[str] = []
    for entry in data["lines"]:
        words = entry["line"].split(" ")
        holes = [i for i, w in enumerate(words) if w.startswith("<")]
        first = [w if i not in holes else SAMPLES[w][0] for i, w in enumerate(words)]
        out.append(" ".join(first))
        for h in holes:
            for s in SAMPLES[words[h]][1:]:
                out.append(" ".join(s if i == h else w for i, w in enumerate(first)))
        out += [" ".join(first) + " x", " ".join(first[:-1]), " ".join(first).upper(), "  ".join(first)]
    keys = [int(k) for k in data["keys"]]  # every key at both levels, by both routes
    out += [f"ui key skey {k} {b}" for k in keys for b in (0, 1)]
    out += [f"app evstat {0x02000000 | s | k:x}" for k in keys for s in (0, 0x10000)]
    for p in never_prefixes() + list(RUNNER_NEVER):
        out += [p, p + " x", p + "x 1"]
    out += ["help", "help x", "", "x" * 128, "app key m\t", "sdk api", "sdk api M", "echo hello", "echo",
            "app Get_CameraInfo 447", "app Set_CameraUserInfo 6 0", "app Set_CameraInfo 447 0", "ui key skey 12 0",
            "app key p", "app key e", "file cd /DCIM", "file ls", "lens data lens 255", "lens confdata lens"]
    seen: set[str] = set()
    return [x for x in out if not (x in seen or seen.add(x))]  # type: ignore[func-returns-value]
