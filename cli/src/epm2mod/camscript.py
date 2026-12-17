"""Camera scripts: the source form of a test, its compiled file for the camera, and the verdict of a run.

A camera script is a test that the camera's card runner (a developer tool in the firmware) runs from the card. This
module has no file paths: it turns a source text into the bytes the runner reads, and the records of a run into a
verdict per acceptance criterion. ``scriptlab`` runs a compiled script in the emulator.

The source form::

    test     NAME
    build    NAME                    the build the test is for; the command refuses another one
    criteria ID ...                  every id needs at least one expect
    changes  NAME; NAME              destructive screens, "Myset banks", "settings": allowed for this test
    pace     SECONDS                 the wait after each key (default 0.3)
    require  ID == VALUE [ID ...]    a get and an expect before the first step

    step "TITLE"
      key K ...                      press and release each key, then the pace wait
      down K / up K                  one half of a press of the shutter button (HALF, FULL)
      wait SECONDS                   at most 60
      set ID VALUE [current]         both stores, or the current one only
      get ID [as NAME]               NAME keeps the value this run reads, for a later expect
      shell LINE                     one shell line
      expect get ID OP VALUE [IDS]   a get, and what it must answer; VALUE is a number or a NAME of an earlier get
      expect value NAME OP VALUE [IDS]
      expect state OP VALUE [IDS]    the GUI state after the operation before this line
      expect cursor OP VALUE [IDS]   the menu cursor bytes after it: tab << 8 | row
      expect ret OP VALUE [IDS]      the return value of the last shell line
      expect answer /REGEX/ [IDS]    the answer of the last shell line (its first 96 bytes)
      expect event NAME [FIELD OP VALUE ...] [count OP N] [IDS]
                                     log events of this step with those fields (count >= 1 without ``count``)
      camera-only "REASON"           the first line of a step, once in a source: from this step on the test runs on
                                     the camera only. The emulator check replays the operations before it, and every
                                     expect from this step on is a ``camera`` one. Only after it may a shell line press
                                     the playback key, which stops the emulator
      walk NAME                      after ``camera-only``: the cable runner takes the menu path NAME
                                     (``WALKS``: raw-data-edit, from live view to RAW Data Edit's list). The card
                                     file has no walk, so a script with one is not staged on a card

OP is == != >= <=. [IDS] names the criteria an expectation proves, as ``[C1 C2]``. The word ``camera`` after it marks
an expectation that the emulator cannot meet (a picture): the emulator check leaves it out.
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from .errors import Epm2ModError

#: The comparisons of an expectation.
OPS: dict[str, Callable[[Any, Any], bool]] = {
    "==": lambda a, b: bool(a == b),
    "!=": lambda a, b: bool(a != b),
    ">=": lambda a, b: bool(a >= b),
    "<=": lambda a, b: bool(a <= b),
}
PASS, FAIL, NONE = "PASS", "FAIL", "NO RECORD"
#: The bytes of a compiled file before its operations: magic, stamp, bytes and number of operations.
HEADER = 12
#: The menu paths of ``walk`` lines; camrecipes.WALKS holds their keys.
WALKS = ("raw-data-edit",)


class SourceError(Epm2ModError):
    """A source line that cannot be compiled, or a file that is not a compiled script."""


@dataclass(frozen=True)
class Format:
    """The compiled form, as the firmware's runner reads it (one table file for both).

    Attributes:
        magic: the first four bytes of a file.
        size_max: the longest file the camera reads.
        keys: the keys of ``key``, in operation order: name and event code.
        shutter: the halves of the shutter button of ``down`` and ``up``: name and key number.
        ops: the first byte of ``wait``, ``pace``, ``set``, ``set_current``, ``get`` and ``shell``.
        status: the text of each status number of a run's end record.
    """

    magic: bytes
    size_max: int
    keys: tuple[tuple[str, int], ...]
    shutter: tuple[tuple[str, int], ...]
    ops: Mapping[str, int]
    status: Mapping[int, str]

    @classmethod
    def load(cls, raw: Any) -> Format:
        """Return the format of the parsed table file.

        Raises:
            SourceError: the file does not have the form.
        """
        try:
            form = raw["format"]
            return cls(
                form["magic"].encode("ascii") + bytes([form["version"]]),
                int(form["size_max"]),
                tuple((str(k["name"]), int(k["code"])) for k in form["keys"]),
                tuple((str(n), int(v)) for n, v in form["shutter"].items()),
                {str(n): int(v) for n, v in form["ops"].items()},
                {int(n): str(v) for n, v in raw["status"].items()},
            )
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise SourceError(f"the script table is not of its form: {error}") from None

    @property
    def names(self) -> dict[str, int]:
        """Each key name of a source with its code."""
        return dict(self.keys + self.shutter)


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
    camera_from: int | None = None
    camera_step: int | None = None
    camera_reason: str = ""


def _seconds(text: str, line: int) -> int:
    """Return a wait in milliseconds."""
    ms = round(float(text) * 1000)
    if not 0 <= ms <= 60000:
        raise SourceError(f"line {line}: a wait is 0 to 60 s")
    return ms


def parse(text: str, form: Format) -> Test:
    """Return the test of a source text.

    Raises:
        SourceError: a line that is not of the form, or a criterion without an expect.
    """
    keys = form.names
    t = Test(steps=["(before the first step)"])
    for n, raw in enumerate(text.splitlines(), 1):
        keeps_hash = raw.lstrip().startswith(("shell ", "expect answer"))
        line = raw.strip() if keeps_hash else raw.split("#", 1)[0].strip()
        if not line:
            continue
        verb, _, rest = line.partition(" ")
        rest = rest.strip()
        step = len(t.steps) - 1
        try:
            if verb == "test":
                t.name = rest
            elif verb == "build":
                t.build = rest
            elif verb == "criteria":
                t.criteria = tuple(rest.split())
            elif verb == "changes":
                t.changes |= {x.strip() for x in rest.split(";") if x.strip()}
            elif verb == "pace":
                t.ops.append(Op("pace", (_seconds(rest, n),), n, step))
            elif verb == "step":
                t.steps.append(rest.strip('"'))
            elif verb == "key":
                t.ops += [Op("key", (keys[k],), n, step) for k in rest.split()]
            elif verb in ("down", "up"):
                t.ops.append(Op(verb, (keys[rest],), n, step))
            elif verb == "wait":
                t.ops.append(Op("wait", (_seconds(rest, n),), n, step))
            elif verb == "set":
                w = rest.split()
                if len(w) not in (2, 3) or w[2:] not in ([], ["current"]):
                    raise SourceError(f"line {n}: set ID VALUE [current]")
                kind = "setc" if w[2:] else "set"
                t.ops.append(Op(kind, (int(w[0], 0), int(w[1], 0)), n, step))
            elif verb == "get":
                w = rest.split()
                if len(w) == 3 and w[1] == "as" and w[2].isidentifier():
                    t.names[w[2]] = len(t.ops)
                elif len(w) != 1:
                    raise SourceError(f"line {n}: get ID [as NAME]")
                t.ops.append(Op("get", (int(w[0], 0),), n, step))
            elif verb == "shell":
                if (
                    not 0 < len(rest) <= 127
                    or not rest.isascii()
                    or not rest.isprintable()
                ):
                    raise SourceError(
                        f"line {n}: a shell line has 1 to 127 printable ASCII characters"
                    )
                t.ops.append(Op("shell", (rest,), n, step))
            elif verb in ("expect", "require"):
                _expect(t, verb, rest, n, step)
            elif verb == "camera-only":
                _camera_only(t, rest, n, step)
            elif verb == "walk":
                if rest not in WALKS:
                    raise SourceError(f"line {n}: walk takes {' '.join(WALKS)}")
                if t.camera_from is None:
                    raise SourceError(
                        f"line {n}: `walk` comes after `camera-only`: the emulator does not replay it"
                    )
                t.ops.append(Op("walk", (rest,), n, step))
            else:
                raise SourceError(f"line {n}: {line!r} is not a source line")
        except (KeyError, ValueError, IndexError) as error:
            raise SourceError(f"line {n}: {line!r}: {error}") from error
    if t.camera_step is not None:
        for e in t.expects:
            e.camera = e.camera or e.step >= t.camera_step
    proved = {c for e in t.expects for c in e.criteria}
    unknown = sorted(proved - set(t.criteria))
    if unknown:
        raise SourceError(
            f"criteria {', '.join(unknown)} are not in the `criteria` line"
        )
    missing = [c for c in t.criteria if c not in proved]
    if missing:
        raise SourceError("no expect proves: " + ", ".join(missing))
    return t


def _camera_only(t: Test, rest: str, n: int, step: int) -> None:
    """Mark the step from which the test runs on the camera only: the emulator check replays the operations before it.

    Raises:
        SourceError: a second marker, one that is not the first line of a step, or one without a reason.
    """
    if t.camera_from is not None:
        raise SourceError(f"line {n}: `camera-only` is once in a source")
    if (
        step == 0
        or any(o.step == step for o in t.ops)
        or any(e.step == step for e in t.expects)
    ):
        raise SourceError(f"line {n}: `camera-only` is the first line of a step")
    if not rest.strip('"'):
        raise SourceError(f'line {n}: camera-only "REASON"')
    t.camera_from, t.camera_step, t.camera_reason = len(t.ops), step, rest.strip('"')


def _expect(t: Test, verb: str, rest: str, n: int, step: int) -> None:
    """Add the expectation of an ``expect`` or ``require`` line (and the get it needs)."""
    m = re.fullmatch(r"(.*?)\s*(?:\[([^\]]*)\])?\s*(camera)?", rest)
    assert m is not None
    body, crit, camera = m[1], tuple((m[2] or "").split()), bool(m[3])
    if verb == "require":
        body = "get " + body
    kind, _, arg = body.partition(" ")
    w = arg.split()

    def add(kind: str, args: tuple[Any, ...], op: int) -> None:
        """Add the expectation to the operation ``op``."""
        if op < 0:
            raise SourceError(f"line {n}: no operation before this expect")
        t.expects.append(Expect(kind, args, op, step, n, body, crit, camera))

    def val(text: str) -> int | str:
        """Return a number, or the name of an earlier get."""
        return text if text in t.names else int(text, 0)

    def cmp(text: str) -> str:
        """Return a comparison that exists."""
        OPS[text]
        return text

    if kind == "get":
        want = val(w[2])
        t.ops.append(Op("get", (int(w[0], 0),), n, step))
        add("get", (cmp(w[1]), want), len(t.ops) - 1)
    elif kind == "value":
        add("get", (cmp(w[1]), val(w[2])), t.names[w[0]])
    elif kind in ("state", "cursor"):
        add(kind, (cmp(w[0]), int(w[1], 0)), len(t.ops) - 1)
    elif kind in ("ret", "answer"):
        shells = [i for i, o in enumerate(t.ops) if o.kind == "shell"]
        if not shells:
            raise SourceError(f"line {n}: no shell line before this expect")
        if kind == "ret":
            add("ret", (cmp(w[0]), int(w[1], 0)), shells[-1])
        else:
            rx = re.fullmatch(r"/(.*)/", arg)
            if not rx:
                raise SourceError(f"line {n}: expect answer /REGEX/")
            re.compile(rx[1])
            add("answer", (rx[1],), shells[-1])
    elif kind == "event":
        conds, count = [], (">=", 1)
        for i in range(1, len(w), 3):
            c = (w[i], cmp(w[i + 1]), w[i + 2])
            if c[0] == "count":
                count = (c[1], int(c[2], 0))
            else:
                conds.append(c)
        add("event", (w[0], tuple(conds), count), max(len(t.ops) - 1, 0))
    else:
        raise SourceError(
            f"line {n}: expect get, value, state, cursor, ret, answer or event"
        )


def op_text(o: Op, form: Format) -> str:
    """Return an operation as its source line."""
    names = {v: k for k, v in form.names.items()}
    if o.kind in ("key", "down", "up"):
        return f"{o.kind} {names[o.args[0]]}"
    if o.kind in ("wait", "pace"):
        return f"{o.kind} {o.args[0] / 1000:g}"
    if o.kind in ("set", "setc"):
        return "set %d %d" % o.args + ("" if o.kind == "set" else " current")
    return f"{o.kind} {o.args[0]}"


# ---- the compiled file


def stamp(body: bytes, seed: int) -> int:
    """Return the stamp of a file's bytes from offset 8, as the runner computes it."""
    h = seed
    for b in body:
        h = (h * 33 + b) & 0xFFFFFFFF
    return h


def shell_lines(o: Op, form: Format) -> list[str]:
    """Return the shell lines an operation stands for (what the camera shell over USB would get for it)."""
    if o.kind == "key":
        code = o.args[0]
        return [
            f"app evstat {0x02000000 | code:x}",
            f"app evstat {0x02010000 | code:x}",
        ]
    if o.kind in ("down", "up"):
        return ["ui key skey %d %d" % (o.args[0], o.kind == "up")]
    if o.kind in ("set", "setc"):
        both = ["app Set_CameraUserInfo %d %d" % o.args] if o.kind == "set" else []
        return ["app Set_CameraInfo %d %d" % o.args] + both
    if o.kind == "get":
        return ["app Get_CameraInfo %d" % o.args[0]]
    return [o.args[0]] if o.kind == "shell" else []


def encode(t: Test, form: Format) -> tuple[bytes, dict[int, int]]:
    """Return the operations of a test as the camera reads them, and the operation number at each offset."""
    key_ops = [code for _, code in form.keys]
    shutter = {code for _, code in form.shutter}
    out, at = bytearray(), {}
    for i, o in enumerate(t.ops):
        at[len(out)] = i
        if o.kind == "key":
            if o.args[0] not in key_ops:
                names = " ".join(name for name, _ in form.keys)
                raise SourceError(
                    f"line {o.line}: `key` takes {names}; the shutter halves are `down` and `up`"
                )
            out.append(key_ops.index(o.args[0]))
        elif o.kind in ("down", "up"):
            if o.args[0] not in shutter:
                raise SourceError(f"line {o.line}: `down` and `up` take HALF or FULL")
            line = shell_lines(o, form)[0].encode()
            out += bytes([form.ops["shell"] | len(line)]) + line
        elif o.kind in ("wait", "pace"):
            out += struct.pack("<BH", form.ops[o.kind], o.args[0])
        elif o.kind in ("set", "setc"):
            if not (0 <= o.args[0] <= 0xFFFF and 0 <= o.args[1] <= 0xFFFF):
                raise SourceError(
                    f"line {o.line}: a setting's id and value are 0 to 65535"
                )
            code = form.ops["set" if o.kind == "set" else "set_current"]
            out += struct.pack("<BHH", code, *o.args)
        elif o.kind == "get":
            out += struct.pack("<BH", form.ops["get"], o.args[0])
        elif o.kind == "walk":
            continue  # the cable runner's: scriptlab.stage refuses a script with one
        else:
            out += bytes([form.ops["shell"] | len(o.args[0])]) + o.args[0].encode()
    return bytes(out), at


def compile_test(t: Test, seed: int, form: Format) -> tuple[bytes, dict[int, int]]:
    """Return the file for the card (header with the stamp, operations) and the operation number at each offset.

    Raises:
        SourceError: the test does not fit the compiled form.
    """
    for s in range(1, len(t.steps)):
        first = next((o for o in t.ops if o.step == s), None)
        if first is not None and first.kind in ("wait", "pace"):
            raise SourceError(
                f"line {first.line}: a step starts with an operation that leaves a record, not a wait"
            )
    ops, at = encode(t, form)
    body = struct.pack("<HH", len(ops), len(t.ops)) + ops
    data = form.magic + struct.pack("<I", stamp(body, seed)) + body
    if len(data) > form.size_max:
        raise SourceError(
            f"the compiled script has {len(data)} B; the camera reads {form.size_max}"
        )
    return data, {HEADER + k: v for k, v in at.items()}


def decode(data: bytes, form: Format) -> list[tuple[int, Op]]:
    """Return (offset, operation) for each operation of a compiled file.

    Raises:
        SourceError: the bytes are not a compiled script.
    """
    if (
        data[:4] != form.magic
        or len(data) < HEADER
        or len(data) != HEADER + struct.unpack_from("<H", data, 8)[0]
    ):
        raise SourceError("not a compiled script of this format")
    key_ops = [code for _, code in form.keys]
    short = {form.ops[k]: k for k in ("wait", "pace", "get")}
    sets = {form.ops["set"]: "set", form.ops["set_current"]: "setc"}
    out, p = [], HEADER
    try:
        while p < len(data):
            b, at = data[p], p
            if b < len(key_ops):
                op, p = Op("key", (key_ops[b],), 0, 0), p + 1
            elif b in short:
                op, p = Op(short[b], struct.unpack_from("<H", data, p + 1), 0, 0), p + 3
            elif b in sets:
                op, p = Op(sets[b], struct.unpack_from("<HH", data, p + 1), 0, 0), p + 5
            elif b > form.ops["shell"]:
                n = b & 0x7F
                op, p = (
                    Op("shell", (data[p + 1 : p + 1 + n].decode("ascii"),), 0, 0),
                    p + 1 + n,
                )
            else:
                raise SourceError(f"offset {p}: 0x{b:02x} is not an operation")
            out.append((at, op))
    except (struct.error, UnicodeDecodeError):
        raise SourceError(f"offset {p}: the operation is cut short") from None
    return out


# ---- a run and its verdict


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
    """The records of one run: results by operation number, the end, the stamp, and the log events by step."""

    results: dict[int, Result] = field(default_factory=dict)
    end_state: int | None = None
    status: int | None = None
    stamp: int | None = None
    events: dict[int, list[dict[str, Any]]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def raw(v: object) -> int:
    """Return a decoded record argument as its 32-bit word."""
    if isinstance(v, dict):
        v = v["raw"]
    return (int(v, 16) if isinstance(v, str) else int(v)) & 0xFFFFFFFF  # type: ignore[call-overload]


def last_run(events: list[dict[str, Any]], form: Format) -> list[dict[str, Any]]:
    """Return the records of the last run in a decoded log, in time order: from its start record on.

    Raises:
        SourceError: the log has no start record of a run.
    """
    ev = [e for e in events if "event" in e]
    starts = [e for e in ev if e["event"] == "cmd_start"]
    if not starts:
        ends = [e for e in ev if e["event"] == "cmd_end"]
        why = ""
        if ends:
            text = form.status.get(raw(ends[-1]["args"]["end"]) & 0xFF)
            why = f" (the last end record: {text})"
        raise SourceError(f"the log has no start record of a run{why}")
    session = sorted(
        (e for e in ev if e["session"] == starts[-1]["session"]),
        key=lambda e: (e["time_us"], e["seq"]),
    )
    first = max(i for i, e in enumerate(session) if e["event"] == "cmd_start")
    return session[first:]


def run_of(
    t: Test, events: list[dict[str, Any]], at: Mapping[int, int], form: Format
) -> Run:
    """Return the run that the runner's records describe: a result per operation, the end, the events per step."""
    run = Run()
    cur: int | None = None
    answers: dict[int, tuple[int, bytearray]] = {}
    for e in events:
        a = e["args"]
        if e["event"] == "cmd_start":
            run.stamp = raw(a["stamp"])
        elif e["event"] == "cmd_op":
            cur = at.get(raw(a["op"]) & 0xFFFF)
            if cur is not None:
                w = raw(a["at"])
                run.results[cur] = Result(
                    state=w & 0xFFFF, cursor=w >> 16, time_us=e["time_us"]
                )
        elif e["event"] == "cmd_val":
            i = at.get(raw(a["op"]) & 0xFFFF)
            if i is not None and i in run.results:
                v = raw(a["value"])
                v -= (v & 0x80000000) << 1
                if t.ops[i].kind == "get":
                    run.results[i].value = v
                else:
                    run.results[i].ret = v
                    answers[i] = (raw(a["op"]) >> 16, bytearray())
                    run.results[i].answer = ""
        elif e["event"] == "cmd_data" and cur in answers:
            assert cur is not None
            n, buf = answers[cur]
            buf += struct.pack("<II", raw(a["text0"]), raw(a["text4"]))
            run.results[cur].answer = bytes(buf[:n]).decode("latin-1").rstrip()
        elif e["event"] == "cmd_end":
            run.status = raw(a["end"]) & 0xFF
            run.end_state = raw(a["state"]) & 0xFFFF
            break
        elif cur is not None and not e["event"].startswith("cmd_"):
            run.events.setdefault(t.ops[cur].step, []).append(e)
    for s in range(len(t.steps)):  # a step counts when its first operation has a record
        first = next(
            (
                i
                for i, o in enumerate(t.ops)
                if o.step == s and o.kind not in ("wait", "pace")
            ),
            None,
        )
        if first in run.results:
            run.events.setdefault(s, [])
        else:
            run.events.pop(s, None)
    if run.status:
        run.notes.append(f"status {run.status}: {form.status.get(run.status, '?')}")
    return run


def _field(args: dict[str, Any], path: str) -> Any:
    """Return the field of a record's arguments that a dotted path names."""
    v: Any = args
    for k in path.split("."):
        v = v[k]
    if isinstance(v, dict):
        v = v["raw"]
    return int(v, 16) if isinstance(v, str) and v.startswith("0x") else v


def _same(v: Any, op: str, want: str) -> bool:
    """Compare a field with the text of a source, as numbers when both are."""
    try:
        return OPS[op](int(v), int(want, 0))
    except (ValueError, TypeError):
        return OPS[op](str(v), want)


def judge(t: Test, e: Expect, run: Run) -> tuple[str, str]:
    """Return (PASS, FAIL or NO RECORD, what was found) for one expectation."""
    r = run.results.get(e.op)
    if e.kind == "event":
        name, conds, (cop, cn) = e.args
        if e.step not in run.events:
            return NONE, "no record of this step"
        seen = [x["args"] for x in run.events[e.step] if x["event"] == name]
        hits = [
            x for x in seen if all(_same(_field(x, f), op, v) for f, op, v in conds)
        ]
        ok = OPS[cop](len(hits), cn)
        more = "" if ok or not seen else ": " + str(seen[:3])[:300]
        return (
            PASS if ok else FAIL
        ), f"{len(hits)} of {len(seen)} {name} events fit{more}"
    if e.kind in ("state", "cursor"):
        later = [
            i
            for i in sorted(run.results)
            if i > e.op and run.results[i].state is not None
        ]
        if e.kind == "cursor":
            got = run.results[later[0]].cursor if later else None
        else:
            got = run.results[later[0]].state if later else run.end_state
        if got is None:
            return NONE, "no record after this operation"
        return (
            PASS if OPS[e.args[0]](got, e.args[1]) else FAIL
        ), f"{e.kind} 0x{got:04x}"
    if r is None:
        return NONE, "no record of this operation"
    if e.kind == "answer":
        if r.answer is None:
            return NONE, "no answer in the records"
        ok = bool(re.search(e.args[0], r.answer))
        return (PASS if ok else FAIL), f"answer {r.answer[:96]!r}"
    got = r.value if e.kind == "get" else r.ret
    if got is None:
        return NONE, "the record has no value"
    want, named = e.args[1], ""
    if isinstance(want, str):  # the value an earlier get of this run read
        ref = run.results.get(t.names[want])
        if ref is None or ref.value is None:
            return NONE, f"no record of {want}"
        want, named = ref.value, f", {want} is {ref.value}"
    what = "value" if e.kind == "get" else "ret"
    return (PASS if OPS[e.args[0]](got, want) else FAIL), f"{what} {got}{named}"


def verdicts(
    t: Test, run: Run, camera: bool = True
) -> tuple[list[tuple[Expect, str, str]], dict[str, str]]:
    """Return each expectation with its verdict, and the verdict per criterion.

    A criterion fails when one of its expectations fails, has NO RECORD when one of them has no record and none
    fails, and passes otherwise. With camera False the expectations marked ``camera`` are left out (the emulator).
    """
    rows = [(e, *judge(t, e, run)) for e in t.expects if camera or not e.camera]
    out = {}
    for c in t.criteria:
        mine = [v for e, v, _ in rows if c in e.criteria]
        out[c] = FAIL if FAIL in mine else NONE if NONE in mine or not mine else PASS
    return rows, out


def passed(t: Test, run: Run, camera: bool = True) -> bool:
    """Return True if the run ended with status 0 and every expectation passed."""
    rows, _ = verdicts(t, run, camera)
    return run.status == 0 and all(v == PASS for _, v, _ in rows)


def report(t: Test, run: Run, form: Format, camera: bool = True) -> str:
    """Return the transcript: each source operation with what the run left, each expectation with its verdict,
    and the verdict per criterion."""
    rows, crit = verdicts(t, run, camera)
    by_op: dict[int, list[tuple[Expect, str, str]]] = {}
    for row in rows:
        by_op.setdefault(row[0].op, []).append(row)
    out = [f"test {t.name}"] + run.notes
    last = max(run.results, default=-1)
    for s, title in enumerate(t.steps):
        ops = [(i, o) for i, o in enumerate(t.ops) if o.step == s]
        if not ops and not any(e.step == s for e, _, _ in rows):
            continue
        count = "" if s not in run.events else f"  ({len(run.events[s])} events)"
        out.append(f'step "{title}"{count}')
        for i, o in ops:
            r = run.results.get(i)
            got = ""
            if r is not None:
                parts = (
                    f"state 0x{r.state:04x}" if r.state is not None else "",
                    f"cursor 0x{r.cursor:04x}" if r.cursor is not None else "",
                    f"value {r.value}" if r.value is not None else "",
                    f"ret {r.ret}" if r.ret is not None else "",
                    f"answer {r.answer!r}" if r.answer is not None else "",
                )
                got = "  <" + " ".join(x for x in parts if x) + ">"
            elif o.kind not in ("wait", "pace"):
                reached = i <= last or run.status is not None
                got = "  <no record>" if reached else "  <not reached>"
            out.append(f"  {op_text(o, form):<28}{got}")
            for e, v, why in by_op.get(i, []):
                ids = " ".join(e.criteria)
                out.append(f"    {v:<9} expect {e.text} [{ids}] ({why})")
    out.append("")
    if run.status is None:
        where = op_text(t.ops[last], form) if 0 <= last < len(t.ops) else "none ran"
        out.append(
            f"the run has no end record: it was cut short after operation {last} ({where})"
        )
    else:
        out.append(f"the run ended with status {run.status}")
    out += [f"{v:<9} {c}" for c, v in crit.items()]
    return "\n".join(out)
