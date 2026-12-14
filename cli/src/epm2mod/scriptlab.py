"""Check a camera script before it goes on a card: the guard of the camera shell, then runs in the emulator.

The compiled script runs by the firmware's own runner in the emulator, armed by its menu row, three times: from the
lab state (mode P), from a state with the remembered values of the owner's camera and the menus left at other rows
(the screens of these two runs must be equal), and from mode M. The check refuses a
script when a run does not end with status 0, the emulator stops, a screen it reaches is a destructive one that the
source does not allow, a card file other than the log changes or goes, a Myset bank changes, a stored setting differs
at the end, the camera does not start again after the run, the screens of the first two runs differ, or an
expectation of the source does not pass on the emulator's log. A run's result is kept under the hash of the image,
the script and the lab state.

The emulator part is a Node helper beside the emulator's other drivers, because the emulator is a Node program: this
module writes its configuration, starts it and reads its record.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

from . import camscript, camshell
from .builds import NO_STABILIZER, BuildDescription
from .camscript import Format, SourceError, Test
from .errors import BuildError, Epm2ModError, UnavailableError
from .eventlog import expand
from .fileio import read_json
from .paths import RepoPaths
from .pipeline import build_image, load_specs
from .stock import read_stock

#: The file names on the card and in the lab.
SCRIPT_FILE, LOG_FILE = "EPM2CMD.BIN", "EPM2LOG.BIN"
#: The events of the runner that the emulator helper watches.
WATCHED = ("cmd_start", "cmd_op", "cmd_end", "gui_state", "cmd_shown")


@dataclass(frozen=True)
class Lab:
    """What a check needs besides the source.

    Attributes:
        base: the name of the image's build.
        variant: the ending of the build's variant for a broken stabilizer, or "".
        image: the firmware file the emulator runs.
        seed: the start value of a script's stamp for that image.
        form: the compiled form.
        settings: the emulator set-up of the build (the ``lab`` part of the table file).
        guard: the allow-list of the camera shell.
        deny: the line prefixes the camera refuses.
        screens: the walks to the destructive screens (`destructive_screens` makes their frame hashes).
        event_ids: the event numbers of the build's log dictionary.
        decode: turns the bytes of a log file into its decoded records.
        states: the folder of emulator states.
        cache: the folder of kept runs.
        helper: the Node helper that runs a script in the emulator.
        node: the command that runs Node.
        emulator: the emulator's folder.
        state_tool: the tool that makes the first emulator state of an image.
    """

    base: str
    variant: str
    image: Path
    seed: int
    form: Format
    settings: Mapping[str, Any]
    guard: camshell.AllowList
    deny: tuple[str, ...]
    screens: Mapping[str, Any]
    event_ids: Mapping[str, int]
    decode: Callable[[bytes], list[dict[str, Any]]]
    states: Path
    cache: Path
    helper: Path
    node: Path
    emulator: Path
    state_tool: Path

    @property
    def build(self) -> str:
        """The name of the image's build, with the variant's ending."""
        return self.base + self.variant

    def file(self, key: str) -> str:
        """Return the name of a file that a check writes, from the set-up."""
        return str(self.settings["files"][key])

    def walk(self, name: str) -> list[str]:
        """Return the keys of a named walk of the set-up."""
        return str(self.settings[name]).split()


def build_events(paths: RepoPaths, description: BuildDescription) -> Any:
    """Return the expanded event dictionary of a build: that of its last spec with a build id (specs after the card
    runner may add events, as cmd_shown)."""
    build_id = runner_spec(paths, description).get("_build_id")
    for spec in reversed(description.specs):
        raw = read_json(paths.spec_file(spec))
        if "_build_id" in raw:
            build_id = raw["_build_id"]
            break
    dictionary = paths.events.with_name(f"events-{build_id}.json")
    return expand(read_json(dictionary), read_json(paths.event_definitions))


def runner_spec(paths: RepoPaths, description: BuildDescription) -> dict[str, Any]:
    """Return the build's last spec that has a card runner stamp; specs after it (text fixes) leave the runner as is.

    Raises:
        BuildError: no spec of the build has a card runner stamp.
    """
    for spec in reversed(description.specs):
        raw = read_json(paths.spec_file(spec))
        if "_stamp_seed" in raw:
            return dict(raw)
    raise BuildError(
        f"the build {description.name} has no card runner spec with a stamp"
    )


def stamp_seed(
    paths: RepoPaths, description: BuildDescription, no_stabilizer: bool
) -> int:
    """Return the start value of a script's stamp for a build, or for its variant for a broken stabilizer.

    The runner adds one byte of the firmware to the seed of its spec; the variant's specs change that byte, so the
    camera runs only a script that was checked on its own variant.

    Raises:
        BuildError: the build has no card runner spec with a stamp, or the variant does not change the byte once.
    """
    runner = runner_spec(paths, description)
    byte = runner["_stamp_byte"]
    add = int(byte["value"], 16)
    if no_stabilizer:
        changed = [
            int(op["new"], 16)
            for spec in description.with_no_stabilizer().specs
            if spec not in description.specs
            for op in read_json(paths.spec_file(spec))["ops"]
            if op.get("_addr") == byte["address"]
        ]
        if len(changed) != 1:
            raise BuildError(
                f"{description.name}: the variant does not change the stamp byte once"
            )
        add = changed[0]
    return (int(runner["_stamp_seed"], 16) + add) & 0xFFFFFFFF


def open_lab(
    paths: RepoPaths,
    description: BuildDescription,
    no_stabilizer: bool,
    decode: Callable[[bytes], list[dict[str, Any]]],
) -> Lab:
    """Return the lab of a build: its image, made into the output folder, and the project's tables and tools.

    Raises:
        BuildError: the build has no card runner.
        StockError: the stock firmware is missing or wrong.
    """
    tables = read_json(paths.location("script_tables"))
    variant = NO_STABILIZER if no_stabilizer else ""
    tested = description.with_no_stabilizer() if no_stabilizer else description
    applied, _ = build_image(
        tested, load_specs(paths, tested), read_stock(paths, tested.stock_firmware)
    )
    image = paths.output / f"{description.name}{variant}.BIN"
    image.parent.mkdir(parents=True, exist_ok=True)
    image.write_bytes(applied.image)
    events = build_events(paths, description)
    return Lab(
        base=description.name,
        variant=variant,
        image=image,
        seed=stamp_seed(paths, description, no_stabilizer),
        form=Format.load(tables),
        settings=tables["lab"],
        guard=camshell.AllowList.load(read_json(paths.cam_allow)),
        deny=deny_prefixes(read_json(paths.location("script_deny"))),
        screens=read_json(paths.location("script_screens")),
        event_ids={e["name"]: e["id"] for e in events["events"]},
        decode=decode,
        states=paths.output / "emu" / "state",
        cache=paths.output / "emu" / "check-cache",
        helper=paths.location("script_helper"),
        node=paths.location("node_tool"),
        emulator=paths.location("emulator"),
        state_tool=paths.location("state_tool"),
    )


def deny_prefixes(raw: Any) -> tuple[str, ...]:
    """Return the line prefixes the camera refuses, from the parsed deny-list."""
    shell = [e["prefix"] for e in raw["shell"]]
    return tuple(shell + ["sdk api " + e["prefix"] for e in raw["sdk_api"]])


# the writes of the runner's own row (setting 448): the stored arm is written over the USB cable only
ARM_WRITES = ("app Set_CameraInfo 448 ", "app Set_CameraUserInfo 448 ")
# a screen grab's card files, which a script may add
GRAB_FILE = re.compile("/" + camshell.GRAB_FILE)


#: The playback key, which faults the emulator. A source may press it only after its ``camera-only`` line, which the
#: emulator check does not replay; the camera's deny-list still applies.
PLAYBACK = ("ui key skey 135 0", "ui key skey 135 1")


def static_check(t: Test, lab: Lab) -> list[str]:
    """Return why the guard of the camera shell or the camera's deny-list refuses an operation of the test."""
    guard, bad = camshell.Guard(lab.guard, may_grab=True), []
    for i, o in enumerate(t.ops):
        for line in camscript.shell_lines(o, lab.form):
            why = guard.check(line)
            if line in PLAYBACK:
                camera_part = t.camera_from is not None and i >= t.camera_from
                why = (
                    None
                    if camera_part
                    else "the playback key faults the emulator: press it only after a camera-only line"
                )
            if why is None and any(line.startswith(p) for p in lab.deny):
                why = "on the camera's deny-list"
            if why is None and line.startswith(ARM_WRITES):
                why = "a script must not write the runner's own row: it would arm another run"
            if why:
                text = camscript.op_text(o, lab.form)
                bad.append(f"line {o.line} {text!r} ({line!r}): {why}")
            guard.learn(line)
    return bad


def start(
    lab: Lab,
    data: bytes | None,
    keys: list[str],
    out: Path,
    state: Path,
    state_out: Path | None = None,
    looks: bytes | None = None,
) -> subprocess.Popen[str]:
    """Start the emulator helper: the walk ``keys``, then the run of the script ``data`` (None: the walk only)."""
    card = out / "card"
    card.mkdir(parents=True, exist_ok=True)
    if data:
        (card / SCRIPT_FILE).write_bytes(data)
    if looks:
        (card / "EPM2LOOK.BIN").write_bytes(looks)
    cfg: dict[str, Any] = {
        "bin": str(lab.image),
        "state": str(state),
        "card": str(card),
        "out": str(out / "shots"),
        "cardout": str(out / "cardout"),
        "log_put": int(lab.settings["log_put"], 16),
        "ids": {k: lab.event_ids[k] for k in WATCHED if k in lab.event_ids},
        "run": int(lab.settings["run_byte"], 16),
        "arm": keys,
        "setd0": [[int(a, 16), v] for a, v in lab.settings["setd0"]],
        "limit_ms": 600000 if data else 3000,
    }
    if state_out:
        cfg["state_out"] = str(state_out)
    (out / lab.file("config")).write_text(json.dumps(cfg), encoding="utf-8")
    env = dict(os.environ, OM_EMU_MODEL="E101")
    env.setdefault("OM_EMU_DIR", str(lab.emulator))
    try:
        return subprocess.Popen(
            [str(lab.node), "node", str(lab.helper), str(out / lab.file("config"))],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
    except OSError as error:
        raise UnavailableError(f"the emulator helper does not start: {error}") from None


def finish(process: subprocess.Popen[str], out: Path, lab: Lab) -> dict[str, Any]:
    """Wait for the emulator helper and return its record.

    Raises:
        UnavailableError: the helper failed.
    """
    stdout, stderr = process.communicate()
    if process.returncode != 0:
        raise UnavailableError("the emulator run failed: " + stderr[-2000:])
    record: dict[str, Any] = json.loads(stdout)
    (out / lab.file("record")).write_text(
        json.dumps(record, indent=1), encoding="utf-8"
    )
    return record


def _state(lab: Lab, kind: str) -> Path:
    """Return the path of an emulator state of the build."""
    return lab.states / f"{lab.build}-{kind}.json"


def lab_states(lab: Lab, work: Path) -> dict[str, Path]:
    """Return the three states a check starts from, each made once per build: English, mode P, Debug Log On;
    the same after the writes of ``history_sets`` (values the owner's camera holds) and another menu walk; the same
    in mode M."""
    first = _state(lab, "log")
    if not first.exists():
        base = _state(lab, "p")
        lab.states.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.run(
                [str(lab.state_tool), str(lab.image), str(base), "p"], check=True
            )
        except (OSError, subprocess.CalledProcessError) as error:
            raise UnavailableError(
                f"the emulator state was not made: {error}"
            ) from None
        keys = lab.walk("debug_log_on")
        finish(
            start(lab, None, keys, work / "log-state", base, first),
            work / "log-state",
            lab,
        )
    states = {"lab": first}
    for name, kind, walk in (
        ("history", "history-sets", "history"),
        ("mode M", "mode-m", "mode_m"),
    ):
        path = _state(lab, kind)
        if not path.exists():
            out = work / f"{kind}-state"
            sets = lab.settings.get(f"{walk}_sets", [])
            if (
                sets
            ):  # the writes need the runner: a script of the writes, then the walk's keys
                data = history_script(lab, walk, sets)
                finish(start(lab, data, lab.walk("arm"), out, first, path), out, lab)
            else:
                finish(start(lab, None, lab.walk(walk), out, first, path), out, lab)
        states[name] = path
    return states


def history_script(lab: Lab, walk: str, sets: list[list[int]]) -> bytes:
    """Return the compiled script that writes ``sets`` and then presses the keys of the walk ``walk``."""
    lines = ["test start", "pace 0.6", 'step "the start"']
    lines += [f"  set {i} {v}" for i, v in sets]
    lines.append("  key " + " ".join(lab.walk(walk)))
    data, _ = camscript.compile_test(
        camscript.parse("\n".join(lines) + "\n", lab.form), lab.seed, lab.form
    )
    return data


def destructive_screens(lab: Lab, work: Path) -> list[dict[str, str]]:
    """Return the name and frame hash of each destructive screen on the lab's image, made once per image and walks.

    The hashes are kept beside the emulator states, so a new build needs no step of its own.

    Raises:
        Epm2ModError: a walk's run did not end with status 0.
    """
    h = hashlib.sha256()
    for part in (
        lab.image.read_bytes(),
        json.dumps(lab.screens["walks"]).encode(),
        lab.helper.read_bytes(),
    ):
        h.update(hashlib.sha256(part).digest())
    kept = lab.states / f"screens-{h.hexdigest()[:24]}.json"
    if kept.exists():
        return list(json.loads(kept.read_text(encoding="utf-8")))
    screens = screen_hashes(lab, list(lab.screens["walks"]), work)
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_text(json.dumps(screens, indent=1) + "\n", encoding="utf-8")
    return screens


def judge(
    record: Mapping[str, Any],
    lab: Lab,
    allowed: set[str],
    screens: list[dict[str, str]],
) -> list[str]:
    """Return the refusals of one run's record; ``screens`` are the destructive screens of the lab's image."""
    bad = []
    status = lab.form.status
    if record.get("stop"):
        bad.append(f"the lab stopped: {record['stop']}")
    end = record.get("end")
    if not end:
        bad.append("the run did not end (no cmd_end)")
    elif end["status"]:
        bad.append(
            f"the run ended with status {end['status']}: {status.get(end['status'], '?')}"
        )
    elif record.get("run_byte"):
        bad.append("the flush and the end signal did not end after the run")
    elif "cmd_shown" in lab.event_ids and not record.get("shown"):
        bad.append(
            "the run did not open the Firmware screen after cmd_end (no cmd_shown)"
        )
    restart = record.get("restart")
    if restart is not None and (restart["stop"] or not restart["live_view"]):
        bad.append(f"the camera does not start again after the run: {restart}")
    listed = {x["hash"]: x["name"] for x in screens if x["name"] not in allowed}
    for x in list(record["ops"]) + ([end] if end else []):
        if x["screen"] in listed:
            bad.append(
                f"the operation at offset {x['offset']} reaches a destructive screen: {listed[x['screen']]}"
            )
    before, after = record["card"]["before"], record["card"]["after"]
    keep = set(lab.settings["keep_files"])
    for p in sorted(set(before) | set(after)):
        if p in keep or (
            p not in before and (p.startswith("/DCIM/") or GRAB_FILE.fullmatch(p))
        ):
            continue
        if before.get(p) != after.get(p):
            what = (
                "removed"
                if p not in after
                else "added" if p not in before else "changed"
            )
            bad.append(f"card file {p} {what}")
    if (
        record["banks"]["before"] != record["banks"]["after"]
        and "Myset banks" not in allowed
    ):
        bad.append("a Myset bank changed")
    settle = set(lab.settings["settle"])
    for i, x, y in record["user"]["changed"]:
        if i not in settle and "settings" not in allowed:
            bad.append(f"setting {i} is {y} at the end, {x} before")
    return bad


@dataclass
class Checked:
    """The result of a check.

    Attributes:
        test: the parsed source.
        data: the compiled file.
        lines: what to print: the runs, then PASS or the refusals.
        refusals: why the script is refused; empty when it passes.
    """

    test: Test
    data: bytes
    lines: list[str]
    refusals: list[str]


def compiled(text: str, lab: Lab) -> tuple[Test, bytes, dict[int, int]]:
    """Return a source's test, its compiled file for the lab's image and the operation number at each offset.

    Raises:
        SourceError: the source is not of its form, or names another build.
    """
    t = camscript.parse(text, lab.form)
    if t.build and t.build != lab.base:
        raise SourceError(f"the source is for the build {t.build}, not {lab.base}")
    data, at = camscript.compile_test(t, lab.seed, lab.form)
    return t, data, at


def check(text: str, lab: Lab, looks: bytes | None = None) -> Checked:
    """Check a source: the guard, then the three emulator runs (with ``looks`` as the card's look pack, if given).

    Raises:
        SourceError: the source does not compile.
        UnavailableError: the emulator does not run.
    """
    t, data, at = compiled(text, lab)
    lines = [
        f"{t.name}: {len(t.ops)} operations in {len(t.steps) - 1} steps, {len(data)} B compiled, for build {lab.build}"
    ]
    if t.changes:
        lines.append("allowed for this script: " + "; ".join(sorted(t.changes)))
    bad = static_check(t, lab)
    if bad:
        return Checked(t, data, lines, bad)
    full = data
    if t.camera_from is not None:
        # the lab replays the part before `camera-only`: the same bytes up to there, so the offsets are the same
        head = Test(
            name=t.name, build=t.build, steps=t.steps, ops=t.ops[: t.camera_from]
        )
        data, at = camscript.compile_test(head, lab.seed, lab.form)
        lines.append(
            f"camera-only from line {t.ops[t.camera_from].line if t.camera_from < len(t.ops) else 0} "
            f"({t.camera_reason}): {len(t.ops) - t.camera_from} operations, "
            f"{len(full) - len(data)} B not replayed in the emulator"
        )
    with tempfile.TemporaryDirectory(prefix="scriptcheck-") as folder:
        states = lab_states(lab, Path(folder))
        destructive = destructive_screens(lab, Path(folder))
    arm = lab.walk("arm")
    runs: dict[str, tuple[dict[str, Any], Path]] = {}
    started: dict[str, tuple[subprocess.Popen[str], Path]] = {}
    lab.cache.mkdir(parents=True, exist_ok=True)
    for name, state in states.items():
        h = hashlib.sha256()
        for part in (
            lab.image.read_bytes(),
            data,
            state.read_bytes(),
            lab.helper.read_bytes(),
            json.dumps(arm).encode(),
            looks or b"",
        ):
            h.update(hashlib.sha256(part).digest())
        kept = lab.cache / h.hexdigest()[:24]
        if (kept / lab.file("record")).exists():
            runs[name] = (
                json.loads((kept / lab.file("record")).read_text(encoding="utf-8")),
                kept,
            )
        else:
            started[name] = (start(lab, data, arm, kept, state, looks=looks), kept)
    for name, (process, kept) in started.items():  # the runs at the same time
        runs[name] = (finish(process, kept, lab), kept)
    for name in states:
        record, kept = runs[name]
        bad += [f"{name} run: {b}" for b in judge(record, lab, t.changes, destructive)]
        log = kept / "cardout" / LOG_FILE
        if not log.exists():
            bad.append(f"{name} run: no {LOG_FILE} on the card")
            continue
        try:
            events = camscript.last_run(lab.decode(log.read_bytes()), lab.form)
        except Epm2ModError as error:
            bad.append(f"{name} run: {error}")
            continue
        run = camscript.run_of(t, events, at, lab.form)
        transcript = camscript.report(t, run, lab.form, camera=False)
        (kept / lab.file("transcript")).write_text(transcript + "\n", encoding="utf-8")
        bad += [
            f"{name} run: expect {e.text} (line {e.line}): {v}, {why}"
            for e, v, why in camscript.verdicts(t, run, camera=False)[0]
            if v != camscript.PASS
        ]
        screens = len({x["screen"] for x in record["ops"]})
        end = record["end"] and record["end"]["status"]
        lines.append(
            f"{name} run: {len(record['ops'])} records of operations, end {end}, {screens} distinct screens, in {kept}"
        )
    a, b = (
        [(x["offset"], x["state"], x["screen"]) for x in runs[n][0]["ops"]]
        for n in ("lab", "history")
    )
    if a != b:
        pairs = zip(a + [None] * len(b), b + [None] * len(a))
        first = next((x, y) for x, y in pairs if x != y)
        bad.append(
            f"the screens depend on the menu history: first at {first[0]} (lab) / {first[1]} (history)"
        )
    skipped = [e for e in t.expects if e.camera]
    if skipped:
        texts = "; ".join(f"{e.text} [{' '.join(e.criteria)}]" for e in skipped)
        lines.append("left to the camera: " + texts)
    return Checked(t, full, lines, bad)


def stage(checked: Checked, card: Path) -> list[str]:
    """Write a checked script into a card folder; return a line for each staged file.

    Raises:
        Epm2ModError: the check did not pass.
    """
    if checked.refusals:
        raise Epm2ModError("the script did not pass its check: nothing is staged")
    walks = [o.line for o in checked.test.ops if o.kind == "walk"]
    if walks:
        raise Epm2ModError(
            f"line {walks[0]}: a walk is the cable runner's, the card runner has none: nothing is staged"
        )
    card.mkdir(parents=True, exist_ok=True)
    (card / SCRIPT_FILE).write_bytes(checked.data)
    lines = []
    for path in sorted(p for p in card.iterdir() if p.is_file()):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"staged {path} {path.stat().st_size} B sha256 {digest}")
    return lines


def screen_hashes(
    lab: Lab, walks: list[dict[str, Any]], work: Path
) -> list[dict[str, str]]:
    """Walk to each destructive screen by keys in a run (never the last OK) and return its name and frame hash.

    Raises:
        Epm2ModError: a walk's run did not end with status 0.
    """
    states = lab_states(lab, work)
    started = []
    for n, w in enumerate(walks):
        back = " ".join(["MENU"] * int(w["back"]))
        text = f"pace 0.6\nget 406\nkey {w['keys']}\nget 406\nkey {back}\n"
        t = camscript.parse(text, lab.form)
        data, _ = camscript.compile_test(t, lab.seed, lab.form)
        out = work / f"walk-{n}"
        started.append((w, out, start(lab, data, lab.walk("arm"), out, states["lab"])))
    screens = []
    for w, out, process in started:
        record = finish(process, out, lab)
        row = record["ops"][
            1 + len(w["keys"].split())
        ]  # the get after the walk: the screen its last key made
        end = record["end"]
        if row["code"] != lab.form.ops["get"] or not end or end["status"] != 0:
            raise Epm2ModError(
                f"the walk to {w['name']} did not run: {end}, {record['stop']}"
            )
        if row["screen"] == record["ops"][0]["screen"]:
            raise Epm2ModError(
                f"the walk to {w['name']} ends on the screen it started from"
            )
        screens.append({"name": str(w["name"]), "hash": str(row["screen"])})
    hashes = [x["hash"] for x in screens]
    if len(set(hashes)) != len(hashes):
        raise Epm2ModError(
            f"two walks to destructive screens end on the same screen: {hashes}"
        )
    return screens
