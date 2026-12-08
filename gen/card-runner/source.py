"""The source form of a card runner test: its steps, its expectations and the verdict per acceptance criterion.

A developer tool for the card runner, never in a release. script.py compiles a source for the camera and reads a run
back; this module is the part that does not depend on how the run reached the camera.

    test     NAME
    build    NAME                    the build description the test is checked for (script.py --build wins)
    criteria ID ...                  every id needs at least one expect
    changes  NAME; NAME              destructive screens (destructive.json), "Myset banks", "settings": allowed here
    pace     SECONDS                 the wait after each key (default 0.3)
    require  ID == VALUE [ID ...]    a get and an expect before the first step: a wrong start fails the criteria

    step "TITLE"
      key K ...                      press and release each key, then the pace wait (OK UP DOWN LEFT RIGHT MENU INFO FN)
      down K / up K                  one half of a press (HALF and FULL: the shutter halves)
      wait SECONDS                   at most 60
      set ID VALUE [current]         both stores, or the current one only
      get ID [as NAME]               NAME keeps the value this run reads, for a later expect
      shell LINE                     one shell line
      expect get ID OP VALUE [IDS]   a get, and what it must answer; VALUE is a number or a NAME of an earlier get
      expect value NAME OP VALUE [IDS]
                                     the value a named get read, against a number or another NAME (no operation)
      expect state OP VALUE [IDS]    the GUI state after the operation before this line
      expect cursor OP VALUE [IDS]   the menu cursor bytes after it: tab << 8 | row (the next operation's record)
      expect ret OP VALUE [IDS]      the return value of the last shell line
      expect answer /REGEX/ [IDS]    the answer of the last shell line (its first 96 bytes)
      expect event NAME [FIELD OP VALUE ...] [count OP N] [IDS]
                                     Debug Log events of this step with those fields (count >= 1 without `count`)

OP is == != >= <=. [IDS] names the criteria an expectation proves, as `[C1 C2]`. The word `camera` after it marks an
expectation that the emulator cannot meet (a picture): the emulator check skips it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

KEYS = {"OK": 4, "UP": 5, "DOWN": 6, "LEFT": 7, "RIGHT": 8, "MENU": 0x89, "INFO": 0x1205, "FN": 0x0B,
        "HALF": 0x100, "FULL": 0x101}
OPS = {"==": lambda a, b: a == b, "!=": lambda a, b: a != b, ">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b}
PASS, FAIL, NONE = "PASS", "FAIL", "NO RECORD"


class SourceError(Exception):
    """A source line that cannot be compiled."""


@dataclass
class Op:
    """One operation the camera runs: kind key, down, up, wait, pace, set, setc (current store only), get, shell."""

    kind: str
    args: tuple[Any, ...]
    line: int
    step: int


@dataclass
class Expect:
    """One expectation: what it reads (kind, args), the operation it belongs to, and the criteria it proves."""

    kind: str
    args: tuple[Any, ...]
    op: int
    step: int
    line: int
    text: str
    criteria: tuple[str, ...]
    camera: bool


@dataclass
class Test:
    """A parsed source."""

    name: str = ""
    build: str = ""
    criteria: tuple[str, ...] = ()
    changes: set[str] = field(default_factory=set)
    steps: list[str] = field(default_factory=list)
    ops: list[Op] = field(default_factory=list)
    expects: list[Expect] = field(default_factory=list)
    names: dict[str, int] = field(default_factory=dict)


def _num(text: str) -> int:
    return int(text, 0)


def _seconds(text: str, line: int) -> int:
    ms = round(float(text) * 1000)
    if not 0 <= ms <= 60000:
        raise SourceError("line %d: a wait is 0 to 60 s" % line)
    return ms


def parse(text: str) -> Test:
    """Return the test of a source text.

    Raises:
        SourceError: a line that is not of the form above, or a criterion without an expect.
    """
    t = Test(steps=["(before the first step)"])
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip() if not raw.lstrip().startswith(("shell ", "expect answer")) else raw.strip()
        if not line:
            continue
        verb, _, rest = line.partition(" ")
        rest = rest.strip()
        step = len(t.steps) - 1
        try:
            if verb in ("test", "build"):
                setattr(t, "name" if verb == "test" else "build", rest)
            elif verb == "criteria":
                t.criteria = tuple(rest.split())
            elif verb == "changes":
                t.changes |= {x.strip() for x in rest.split(";") if x.strip()}
            elif verb == "pace":
                t.ops.append(Op("pace", (_seconds(rest, n),), n, step))
            elif verb == "step":
                t.steps.append(rest.strip('"'))
            elif verb == "key":
                t.ops += [Op("key", (KEYS[k],), n, step) for k in rest.split()]
            elif verb in ("down", "up"):
                t.ops.append(Op(verb, (KEYS[rest],), n, step))
            elif verb == "wait":
                t.ops.append(Op("wait", (_seconds(rest, n),), n, step))
            elif verb == "set":
                w = rest.split()
                if len(w) not in (2, 3) or w[2:] not in ([], ["current"]):
                    raise SourceError("line %d: set ID VALUE [current]" % n)
                t.ops.append(Op("setc" if w[2:] else "set", (_num(w[0]), _num(w[1])), n, step))
            elif verb == "get":
                w = rest.split()
                if len(w) == 3 and w[1] == "as" and w[2].isidentifier():
                    t.names[w[2]] = len(t.ops)
                elif len(w) != 1:
                    raise SourceError("line %d: get ID [as NAME]" % n)
                t.ops.append(Op("get", (_num(w[0]),), n, step))
            elif verb == "shell":
                if not 0 < len(rest) <= 127 or not rest.isascii() or not rest.isprintable():
                    raise SourceError("line %d: a shell line has 1 to 127 printable ASCII characters" % n)
                t.ops.append(Op("shell", (rest,), n, step))
            elif verb in ("expect", "require"):
                _expect(t, verb, rest, n, step)
            else:
                raise SourceError("line %d: %r is not a source line" % (n, line))
        except (KeyError, ValueError, IndexError) as e:
            raise SourceError("line %d: %r: %s" % (n, line, e)) from e
    proved = {c for e in t.expects for c in e.criteria}
    unknown = sorted(proved - set(t.criteria))
    if unknown:
        raise SourceError("criteria %s are not in the `criteria` line" % ", ".join(unknown))
    missing = [c for c in t.criteria if c not in proved]
    if missing:
        raise SourceError("no expect proves: " + ", ".join(missing))
    return t


def _expect(t: Test, verb: str, rest: str, n: int, step: int) -> None:
    m = re.fullmatch(r"(.*?)\s*(?:\[([^\]]*)\])?\s*(camera)?", rest)
    assert m is not None
    body, crit, camera = m[1], tuple((m[2] or "").split()), bool(m[3])
    if verb == "require":
        body = "get " + body
    kind, _, arg = body.partition(" ")
    w = arg.split()

    def add(kind: str, args: tuple[Any, ...], op: int) -> None:
        if op < 0:
            raise SourceError("line %d: no operation before this expect" % n)
        t.expects.append(Expect(kind, args, op, step, n, body, crit, camera))

    def val(text: str) -> int | str:
        if text in t.names:
            return text
        return _num(text)

    if kind == "get":
        want = val(w[2])
        t.ops.append(Op("get", (_num(w[0]),), n, step))
        add("get", (OPS[w[1]] and w[1], want), len(t.ops) - 1)
    elif kind == "value":
        add("get", (OPS[w[1]] and w[1], val(w[2])), t.names[w[0]])
    elif kind in ("state", "cursor"):
        add(kind, (OPS[w[0]] and w[0], _num(w[1])), len(t.ops) - 1)
    elif kind in ("ret", "answer"):
        shells = [i for i, o in enumerate(t.ops) if o.kind == "shell"]
        if not shells:
            raise SourceError("line %d: no shell line before this expect" % n)
        if kind == "ret":
            add("ret", (OPS[w[0]] and w[0], _num(w[1])), shells[-1])
        else:
            rx = re.fullmatch(r"/(.*)/", arg)
            if not rx:
                raise SourceError("line %d: expect answer /REGEX/" % n)
            re.compile(rx[1])
            add("answer", (rx[1],), shells[-1])
    elif kind == "event":
        conds, count = [], (">=", 1)
        for i in range(1, len(w), 3):
            c = (w[i], OPS[w[i + 1]] and w[i + 1], w[i + 2])
            if c[0] == "count":
                count = (c[1], _num(c[2]))
            else:
                conds.append(c)
        add("event", (w[0], tuple(conds), count), max(len(t.ops) - 1, 0))
    else:
        raise SourceError("line %d: expect get, value, state, cursor, ret, answer or event" % n)


@dataclass
class Result:
    """What a run left for one operation: the GUI state before it, and its value, return value or answer."""

    state: int | None = None
    cursor: int | None = None
    value: int | None = None
    ret: int | None = None
    answer: str | None = None
    time_us: int | None = None


@dataclass
class Run:
    """The records of one run: results by operation number, the end, and the Debug Log events by step."""

    results: dict[int, Result] = field(default_factory=dict)
    end_state: int | None = None
    status: int | None = None
    events: dict[int, list[dict[str, Any]]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def _field(args: dict[str, Any], path: str) -> Any:
    v: Any = args
    for k in path.split("."):
        v = v[k]
    if isinstance(v, dict):
        v = v["raw"]
    return int(v, 16) if isinstance(v, str) and v.startswith("0x") else v


def _same(v: Any, op: str, want: str) -> bool:
    try:
        return bool(OPS[op](int(v), int(want, 0)))
    except (ValueError, TypeError):
        return bool(OPS[op](str(v), want))


def judge(t: Test, e: Expect, run: Run) -> tuple[str, str]:
    """Return (PASS, FAIL or NO RECORD, what was found) for one expectation."""
    r = run.results.get(e.op)
    if e.kind == "event":
        name, conds, (cop, cn) = e.args
        if e.step not in run.events:
            return NONE, "no record of this step"
        hits = [x for x in run.events[e.step] if x["event"] == name
                and all(_same(_field(x["args"], f), op, v) for f, op, v in conds)]
        seen = [x["args"] for x in run.events[e.step] if x["event"] == name]
        ok = OPS[cop](len(hits), cn)
        return (PASS if ok else FAIL), "%d of %d %s events fit%s" % (len(hits), len(seen), name, "" if ok or not seen else
                                                                    ": " + str(seen[:3])[:300])
    if e.kind in ("state", "cursor"):
        later = [i for i in sorted(run.results) if i > e.op and run.results[i].state is not None]
        if e.kind == "cursor":
            got = run.results[later[0]].cursor if later else None
        else:
            got = run.results[later[0]].state if later else run.end_state
        if got is None:
            return NONE, "no record after this operation"
        return (PASS if OPS[e.args[0]](got, e.args[1]) else FAIL), "%s 0x%04x" % (e.kind, got)
    if r is None:
        return NONE, "no record of this operation"
    if e.kind == "answer":
        if r.answer is None:
            return NONE, "no answer in the records"
        return (PASS if re.search(e.args[0], r.answer) else FAIL), "answer %r" % r.answer[:96]
    got = r.value if e.kind == "get" else r.ret
    if got is None:
        return NONE, "the record has no value"
    want, named = e.args[1], ""
    if isinstance(want, str):                    # the value an earlier get of this run read
        ref = run.results.get(t.names[want])
        if ref is None or ref.value is None:
            return NONE, "no record of %s" % want
        want, named = ref.value, ", %s is %d" % (want, ref.value)
    return (PASS if OPS[e.args[0]](got, want) else FAIL), "%s %d%s" % ("value" if e.kind == "get" else "ret", got, named)


def verdicts(t: Test, run: Run, camera: bool = True) -> tuple[list[tuple[Expect, str, str]], dict[str, str]]:
    """Return each expectation with its verdict, and the verdict per criterion.

    A criterion fails when one of its expectations fails, has NO RECORD when one of them has no record and none
    fails, and passes otherwise. With camera False the expectations marked `camera` are left out (the emulator).
    """
    rows = [(e, *judge(t, e, run)) for e in t.expects if camera or not e.camera]
    out = {}
    for c in t.criteria:
        mine = [v for e, v, _ in rows if c in e.criteria]
        out[c] = FAIL if FAIL in mine else NONE if NONE in mine or not mine else PASS
    return rows, out


def op_text(o: Op) -> str:
    """Return an operation as its source line."""
    names = {v: k for k, v in KEYS.items()}
    if o.kind in ("key", "down", "up"):
        return "%s %s" % (o.kind, names[o.args[0]])
    if o.kind in ("wait", "pace"):
        return "%s %g" % (o.kind, o.args[0] / 1000)
    if o.kind in ("set", "setc"):
        return "set %d %d%s" % (o.args + ("",) if o.kind == "set" else o.args + (" current",))
    return "%s %s" % (o.kind, o.args[0])


def report(t: Test, run: Run, camera: bool = True) -> tuple[str, int]:
    """Return the transcript with the verdict per criterion, and the exit status (0: the run ended with status 0 and
    every expectation passed)."""
    rows, crit = verdicts(t, run, camera)
    by_op: dict[int, list[tuple[Expect, str, str]]] = {}
    for row in rows:
        by_op.setdefault(row[0].op, []).append(row)
    out = ["test %s" % t.name] + run.notes
    last = max(run.results, default=-1)
    for s, title in enumerate(t.steps):
        ops = [(i, o) for i, o in enumerate(t.ops) if o.step == s]
        if not ops and not any(e.step == s for e, _, _ in rows):
            continue
        out.append('step "%s"%s' % (title, "" if s not in run.events else "  (%d events)" % len(run.events[s])))
        for i, o in ops:
            r = run.results.get(i)
            got = ""
            if r is not None:
                got = "  <" + " ".join(x for x in (
                    "state 0x%04x" % r.state if r.state is not None else "",
                    "cursor 0x%04x" % r.cursor if r.cursor is not None else "",
                    "value %d" % r.value if r.value is not None else "",
                    "ret %d" % r.ret if r.ret is not None else "",
                    "answer %r" % r.answer if r.answer is not None else "") if x) + ">"
            elif o.kind not in ("wait", "pace"):
                got = "  <no record>" if i <= last or run.status is not None else "  <not reached>"
            out.append("  %-28s%s" % (op_text(o), got))
            for e, v, why in by_op.get(i, []):
                out.append("    %-9s expect %s %s (%s)" % (v, e.text, "[%s]" % " ".join(e.criteria), why))
    out.append("")
    if run.status is None:
        out.append("the run has no end record: it was cut short after operation %d (%s)" % (
            last, op_text(t.ops[last]) if 0 <= last < len(t.ops) else "none ran"))
    else:
        out.append("the run ended with status %d" % run.status)
    for c, v in crit.items():
        out.append("%-9s %s" % (v, c))
    return "\n".join(out), 0 if all(v == PASS for _, v, _ in rows) and run.status == 0 else 1
