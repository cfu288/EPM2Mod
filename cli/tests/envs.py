"""The environments a check runs in: the fake camera (``fake``), the boot lab (``emulator``) and the E-PM2 over the
cable (``camera``). Environments are fixtures, not levels: a check asks for what it needs with ``env.need(...)``,
and an environment without it skips the check with its reason, so one check runs wherever it can be expressed.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from epm2mod import camprim, camrecipes
from epm2mod.errors import UnavailableError

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "tools" / "release-test"
#: The release look pack's film simulations (tools/release-test/README.md, the release test's look pack).
RELEASE_FILMS = {
    "ART1": "portra-400",
    "ART2": "velvia",
    "ART4": "gold-200",
    "ART5": "superia-400",
    "ART6": "nostalgic-neg",
    "ART7": "classic-neg",
    "ART8": "bleach-bypass",
}


#: Where the camera checks save each run's raw records (verdicts are recomputed from them).
REPORTS = ROOT / "build" / "test-reports" / "e2e"
#: What each release run may change (shutter, settings, pictures), by its key in expected.json.
EXPECTED: dict[str, Any] = json.loads((SCRIPTS / "expected.json").read_text())
RUN_KEYS = {
    "release-1": "run1",
    "release-2": "run2",
    "release-3": "run3",
    "regression-shipped": "regression",
    "regression-lss": "lss",
}


@dataclass
class ScriptResult:
    """One script's run: passed, its output, and the criteria whose expectations are left to the camera."""

    passed: bool
    output: str
    camera_only: set[str] = field(default_factory=set)
    #: criterion -> PASS or FAIL with the measured value, where the run gives one verdict per criterion (the camera)
    verdicts: dict[str, str] = field(default_factory=dict)


class Env:
    """One environment. ``cam`` is the recipe context where there is one; ``build`` the build under test."""

    name = "none"
    #: capability -> "" when present, else why it is missing. cam: keys, settings and the GUI state through a
    #: camrecipes.Cam; photos: the card's new files; script: a card script run with its Debug Log read back.
    can: dict[str, str] = {}

    def __init__(self, build: str) -> None:
        """Remember the build; a subclass opens its link."""
        self.build = build
        self.cam: camrecipes.Cam | None = None
        #: the event snapshots since the session started (``mark``); the side-effect fixture takes each check's
        self.marks: list[dict[str, Any]] = []

    def need(self, *capabilities: str) -> camrecipes.Cam:
        """Skip the running check unless this environment has every capability; return its ``cam`` (if any)."""
        for c in capabilities:
            why = self.can.get(c, f"no {c}")
            if why:
                pytest.skip(f"{self.name}: {why}")
        return self.cam  # type: ignore[return-value]

    def snapshot(self) -> dict[str, Any]:
        """The side effects this environment can read now: the camera's state, card and counters."""
        return {}

    def mark(self, event: str) -> None:
        """A snapshot at an event (a photo, a step, a reconnect, a temperature state change), for the report."""
        self.marks.append({"t": time.time(), "event": event, **self.snapshot()})

    def close(self) -> None:
        """End the environment's link."""


class FakeEnv(Env):
    """The made-up E-PM2 of ``fakecam.py``: settings, keys, photos and the card, as the camera records show them."""

    name = "fake"
    can = {
        "cam": "",
        "photos": "",
        "script": "the fake camera does not model the firmware's features (Mysets, Load Looks, Preset MF)",
    }

    def __init__(self, build: str) -> None:
        """Make the fake camera with an empty card and open a link to it."""
        from fakecam import FakeCamera

        super().__init__(build)
        self.camera = FakeCamera()
        self.link = self.camera.link()
        self.cam = camrecipes.Cam(self.link, say=lambda _: None, wait=lambda _: None)

    def snapshot(self) -> dict[str, Any]:
        """GUI state, settings, card files, free bytes and the raw sensor temperature."""
        return {
            "gui": hex(camprim.gui_state(self.link)),
            "settings": {k: list(v) for k, v in self.camera.settings.items()},
            "card": {n: len(d) for n, d in sorted(self.camera.card.items())},
            "free": self.camera.free,
            "temperature_raw": self.camera.sensor,
        }

    def new_files(self, before: set[str]) -> list[str]:
        """The card's files that were not in ``before``, once the camera has finished writing."""
        for _ in range(50):  # the save takes a few link calls
            if not camprim.media_writing(self.link):
                break
        return sorted(set(self.camera.card) - before)

    def files(self) -> set[str]:
        """The card's files now."""
        return set(self.camera.card)


class EmulatorEnv(Env):
    """The boot lab: the gate tools and ``epm2mod script check``, on the build's Disable IBIS image."""

    name = "emulator"
    can = {
        "cam": "the boot lab has no cable link",
        "photos": "the boot lab has no picture pipeline",
        "script": "",
    }

    def __init__(self, build: str) -> None:
        """Remember the build; the script results are kept for the session (one lab run per script)."""
        super().__init__(build)
        self.results: dict[str, ScriptResult] = {}
        self.scratch = Path(tempfile.mkdtemp(prefix="epm2-emulator-"))

    def tool(
        self, *args: str, timeout: float = 1800
    ) -> subprocess.CompletedProcess[str]:
        """Run a command of the checkout (``uv run ...``) from the repository root; return its result."""
        return subprocess.run(
            ["uv", "run", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def looks(self) -> Path:
        """The release look pack (release test NOTES section 1), made once."""
        pack = self.scratch / "EPM2LOOK.BIN"
        if not pack.exists():
            films = [f"--film={slot}={film}" for slot, film in RELEASE_FILMS.items()]
            made = self.tool("epm2mod", "films", "set", "-o", str(pack), *films)
            assert made.returncode == 0, made.stdout + made.stderr
        return pack

    def run_script(self, name: str) -> ScriptResult:
        """``epm2mod script check`` of tools/release-test/NAME.src, its build line set to this build."""
        if name not in self.results:
            text = (SCRIPTS / f"{name}.src").read_text()
            lines = [x for x in text.split("\n") if not x.startswith("build ")]
            at = next(i for i, x in enumerate(lines) if x.startswith("test "))
            source = self.scratch / f"{name}.src"
            source.write_text(
                "\n".join(
                    lines[: at + 1] + [f"build    {self.build}"] + lines[at + 1 :]
                )
            )
            done = self.tool(
                "epm2mod",
                "script",
                "check",
                str(source),
                "--build",
                self.build,
                "--disable-ibis",
                "--looks",
                str(self.looks()),
            )
            output = done.stdout + done.stderr
            camera = (
                set(
                    re.findall(
                        r"\[([A-Z][A-Z0-9]*)\]",
                        output.split("left to the camera:", 1)[-1].split("\n", 1)[0],
                    )
                )
                if "left to the camera:" in output
                else set()
            )
            self.results[name] = ScriptResult(done.returncode == 0, output, camera)
        return self.results[name]

    def close(self) -> None:
        """Remove the scratch folder."""
        shutil.rmtree(self.scratch, ignore_errors=True)


class CameraEnv(Env):
    """The E-PM2 over the cable in USB mode MTP (macOS, the per-user agent): the cable runner, with our session
    shooting from the computer (live 1) so the camera shows still live view, keys and the shell answer.
    """

    name = "camera"
    can = {"cam": "", "photos": "", "script": ""}

    def __init__(self, build: str, link: Any = None) -> None:
        """Open the link (or use ``link``: the self-check's fake camera), start our session, refuse another build."""
        from epm2mod import camshell, cammovie, macptp

        super().__init__(build)
        description = json.loads(
            (ROOT / "data" / "builds" / f"{build}.json").read_text()
        )
        allow = camshell.AllowList.load(
            json.loads((ROOT / "data" / "cam" / "allow.json").read_text())
        )
        try:
            if link is None and sys.platform != "darwin":
                # shortcut: the MTP link exists for macOS only (the per-user helper); Linux needs a PTP-over-USB
                # transport in the CLI before the camera checks can run there
                raise UnavailableError(
                    f"no MTP link on {sys.platform} yet (macOS only)"
                )
            self.link = link or macptp.open_mtp(allow)
        except (
            Exception
        ) as error:  # no camera, no agent, not macOS: every camera check says why
            pytest.exit(
                f"camera: no camera link ({error}); plug the camera in, USB mode MTP",
                returncode=2,
            )
        self.cam = camrecipes.Cam(self.link, say=lambda _: None)
        label = (
            description.get("label")
            if link
            else cammovie.firmware_label(self.link.peek)
        )
        if label != description.get("label"):
            self.link.close()
            pytest.exit(
                f"camera: the camera runs {label or 'no EPM2Mod build'}, not {build} ({description.get('label')})",
                returncode=2,
            )
        camrecipes.start_shooting(self.cam)
        self.setup_read = local_setup()
        self.started = time.monotonic()
        self.connects = 1
        self.scratch = Path(tempfile.mkdtemp(prefix="epm2-camera-"))
        self.results: dict[str, ScriptResult] = {}
        #: the settings table before and after each script (SETS)
        self.tables: dict[str, tuple[str, str]] = {}

    def snapshot(self) -> dict[str, Any]:
        """Temperature (raw, sensor level, state), battery, heap, shutter count, card free space, GUI state, live-view
        minutes and USB connects (the settings table: before and after a script, ``settings``).
        """
        t = camrecipes.read_temperature(self.cam)  # type: ignore[arg-type]
        b = camrecipes.read_battery(self.cam)  # type: ignore[arg-type]
        counters = dict(
            re.findall(
                r"API_MAINTENANCE_(\w+)\s+0x([0-9A-Fa-f]+)",
                camprim.shell(self.link, "sdk api l06"),
            )
        )
        return {
            "gui": hex(camprim.gui_state(self.link)),
            "temperature": {
                "body_raw": t.body,
                "sensor_raw": t.sensor,
                "level": t.level,
                "state": t.state,
            },
            "battery": {"level": b.level, "vbat16": b.vbat16, "vbat8": b.vbat8},
            "heap": camrecipes.read_heap(self.cam),  # type: ignore[arg-type]
            "shutter": int(counters["RELEASE"], 16) if "RELEASE" in counters else None,
            "flashes": int(counters["STROBE"], 16) if "STROBE" in counters else None,
            "free": camprim.free_bytes(self.link),
            "card_files": len(camprim.object_handles(self.link)),
            "live_view_min": round((time.monotonic() - self.started) / 60, 2),
            "usb_connects": self.connects,
            "setup": self.setup_read,
        }

    def settings(self) -> str:
        """The whole settings table (``app tool getmodeinfo``)."""
        return camprim.app_tool_getmodeinfo(self.link)

    def run_script(self, name: str) -> ScriptResult:
        """Run tools/release-test/NAME.src over the cable with the Debug Log On; one verdict per criterion."""
        from epm2mod import camrun, camscript, paths, scriptlab
        from epm2mod.eventlog import load_dictionary

        if name not in self.results:
            repo = paths.RepoPaths(ROOT)
            form = camscript.Format.load(
                json.loads(repo.location("script_tables").read_text())
            )
            source = (SCRIPTS / f"{name}.src").read_text()
            test = camscript.parse(source, form)
            words = load_dictionary(
                scriptlab.build_events(repo, repo.build(self.build))
            )
            # the ids the script writes, both stores, are written back after it (a Myset bank or the shooting mode
            # is not: the scripts that change those say so in their `changes` line)
            written = sorted(
                {o.args[0] for o in test.ops if o.kind in ("set", "setc")} - {43}
            )
            saved = {
                i: (
                    camprim.get_setting(self.link, i, True),
                    camprim.get_setting(self.link, i, False),
                )
                for i in written
            }
            before = {"table": settings_table(self.settings()), **self.snapshot()}
            try:
                with camrecipes.settings_for(self.cam, {camrecipes.DEBUG_LOG: 1}):  # type: ignore[arg-type]
                    steps = {i: o.step for i, o in enumerate(test.ops)}
                    run, notes = camrun.run(
                        self.link,
                        test,
                        form,
                        words,
                        on_op=lambda i: (
                            self.mark(f"{name} step {steps[i]}")
                            if i == 0 or steps[i] != steps[i - 1]
                            else None
                        ),
                    )
            finally:
                for i, (stored, current) in saved.items():
                    camprim.set_setting(self.link, i, stored, True)
                    camprim.set_setting(self.link, i, current, False)
            after = {"table": settings_table(self.settings()), **self.snapshot()}
            # the raw record is saved first; every verdict is computed from the saved file
            record = {
                "script": name,
                "source": source,
                "results": {i: vars(r) for i, r in run.results.items()},
                "end_state": run.end_state,
                "status": run.status,
                "events": run.events,
                "notes": run.notes,
                "before": before,
                "after": after,
            }
            path = REPORTS / f"{name}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record, indent=1, default=str))
            saved_record = json.loads(path.read_text())
            per = recompute(saved_record, saved_record["source"])
            events = [e for step in saved_record["events"].values() for e in step]
            want = EXPECTED.get(RUN_KEYS.get(name, ""), {})
            for cid, why in invariance(
                saved_record["before"], saved_record["after"], want, events
            ).items():
                per[cid] = "PASS" if not why else f"FAIL: {why}"
            worn = budget(
                BUDGETS.get(name, Budget("")),
                saved_record["before"],
                saved_record["after"],
            )
            per["WEAR"] = "PASS" if not worn else "FAIL: " + "; ".join(worn)
            text = "\n".join(
                notes.lines + ([notes.stopped] if notes.stopped else []) + run.notes
            )
            self.results[name] = ScriptResult(run.status == 0, text, set(), per)
        return self.results[name]

    def close(self) -> None:
        """End our session and the link."""
        try:
            camprim.live(self.link, 0x200)
        finally:
            self.link.close()


ENVS: dict[str, type[Env]] = {
    "fake": FakeEnv,
    "emulator": EmulatorEnv,
    "camera": CameraEnv,
}
#: The environment of each level when --env is not given.
DEFAULT = {"component": "fake", "integration": "emulator", "e2e": "camera"}


# ---- what a camera run is judged by, beside each script's own criteria


#: The two firmware errors every start of a stock camera logs (DMA copies with a cached address: release test).
STOCK_ERRORS = {0x19000C02, 0x19000C03}


def local_setup() -> dict[str, Any]:
    """The machine the camera is plugged into, read from it: host OS, Python, and the camera's USB bus and ports."""
    import platform

    setup: dict[str, Any] = {
        "os": platform.platform(),
        "python": platform.python_version(),
    }
    try:
        import libusb_package
        import usb.core

        dev = usb.core.find(
            idVendor=0x07B4, backend=libusb_package.get_libusb1_backend()
        )
        if dev is not None:
            setup["usb"] = {
                "bus": dev.bus,
                "ports": list(dev.port_numbers or ()),
                "speed": dev.speed,
                "product": dev.idProduct,
            }
    except Exception as error:  # no USB backend: the setup says so
        setup["usb"] = f"not read: {error}"
    return setup


def recompute(record: dict[str, Any], source: str) -> dict[str, str]:
    """The verdict per criterion, from a saved run record (``Run`` as JSON) and its script source: the verdicts of a
    camera run come only from what was saved."""
    from epm2mod import camscript, paths

    repo = paths.RepoPaths(ROOT)
    form = camscript.Format.load(json.loads(repo.location("script_tables").read_text()))
    test = camscript.parse(source, form)
    run = camscript.Run(
        results={int(k): camscript.Result(**v) for k, v in record["results"].items()},
        end_state=record["end_state"],
        status=record["status"],
        events={int(k): v for k, v in record["events"].items()},
        notes=record["notes"],
    )
    return dict(camscript.verdicts(test, run)[1])


def invariance(
    before: dict[str, Any],
    after: dict[str, Any],
    want: dict[str, Any],
    events: list[dict[str, Any]],
) -> dict[str, str]:
    """SHUT, SETS, CARD and LOG of one run: '' for each that holds, else what differs.

    ``before`` and ``after`` hold the snapshots and the settings tables (``table``: {id: values}); ``want`` is the
    run's entry of tools/release-test/expected.json (shutter, settings, pictures); ``events`` the run's log records.
    """
    out = {}
    rise = (after["shutter"] or 0) - (before["shutter"] or 0)
    shots = want.get("shutter", 0) if isinstance(want.get("shutter"), int) else rise
    out["SHUT"] = (
        "" if rise == shots else f"the shutter count rose by {rise}, expected {shots}"
    )
    changed = sorted(
        i
        for i in set(before["table"]) | set(after["table"])
        if before["table"].get(i) != after["table"].get(i)
    )
    extra = [i for i in changed if i not in set(want.get("settings", []))]
    out["SETS"] = (
        ""
        if not extra
        else "changed and not declared: "
        + ", ".join(
            f"{i} ({before['table'].get(i)} -> {after['table'].get(i)})" for i in extra
        )
    )
    files = after["card_files"] - before["card_files"]
    pictures = want.get("pictures", 0) + want.get("orf_count", 0)
    out["CARD"] = (
        ""
        if files <= pictures + len(want.get("dumps", [])) + 2
        else f"{files} files new, expected at most {pictures}"
    )
    errors = [e["args"].get("code") for e in events if e.get("event") == "fw_error"]
    errors = [
        c
        for c in errors
        if (int(c, 16) if isinstance(c, str) else c) not in STOCK_ERRORS
    ]
    gaps = [e for e in events if e.get("marker") == "gap"]
    out["LOG"] = "; ".join(
        ([f"firmware errors: {errors}"] if errors else [])
        + ([f"{len(gaps)} gap markers"] if gaps else [])
    )
    return out


def settings_table(answer: str) -> dict[int, str]:
    """{info id: values} of an ``app tool getmodeinfo`` answer (``@D<id>,<current>,<stored>,...``)."""
    return {
        int(m[1]): m[2]
        for m in re.finditer(r"^@D(\d+),(-?\d+(?:,-?\d+)*)\s*$", answer, re.M)
    }


@dataclass
class Budget:
    """What a camera check may wear, and what it gives back for it (the benefit line in the report)."""

    benefit: str
    shutter: int = 0
    flashes: int = 0
    replugs: int = 0
    live_view_min: float = 10.0


def budget(
    declared: Budget, before: dict[str, Any], after: dict[str, Any]
) -> list[str]:
    """What the run wore beyond ``declared``: one line per counter, empty when it kept to it."""
    used = {
        "shutter": (after.get("shutter") or 0) - (before.get("shutter") or 0),
        "flashes": (after.get("flashes") or 0) - (before.get("flashes") or 0),
        "replugs": (after.get("usb_connects") or 0) - (before.get("usb_connects") or 0),
        "live_view_min": (after.get("live_view_min") or 0)
        - (before.get("live_view_min") or 0),
    }
    return [
        f"{k}: used {v}, budget {getattr(declared, k)}"
        for k, v in used.items()
        if v > getattr(declared, k)
    ]


#: The soak stop rule: at least this many sample-table resets, then the sensor temperature flat for FLAT_S; at
#: most CAP_S in all. Flat: the raw reading's slope over FLAT_S is under FLAT_SLOPE counts a minute.
RESETS, FLAT_S, CAP_S, FLAT_SLOPE = 2, 15 * 60, 2 * 3600, 0.5


def stop_rule(
    samples: list[dict[str, Any]], resets: int, elapsed_s: float
) -> tuple[bool, str]:
    """Whether a soak run stops now, and its verdict: PASS (enough resets, temperature flat), FAIL (the cap with the
    temperature still rising, with its slope), HEAT (the sensor reached the warning level: stop before it locks), or
    '' to go on. ``samples`` have ``t`` (s) and ``temperature.sensor_raw`` and ``temperature.level``.
    """
    if samples and samples[-1]["temperature"]["level"] >= 2:
        return (
            True,
            "HEAT: the sensor reached its warning level; the run stopped before the camera locks",
        )
    recent = (
        [s for s in samples if s["t"] >= samples[-1]["t"] - FLAT_S] if samples else []
    )
    slope = 0.0
    if len(recent) >= 2 and recent[-1]["t"] > recent[0]["t"]:
        xs = [s["t"] for s in recent]
        ys = [s["temperature"]["sensor_raw"] for s in recent]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        den = sum((x - mx) ** 2 for x in xs)
        slope = (
            60 * sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0
        )
    covered = bool(recent) and recent[-1]["t"] - recent[0]["t"] >= FLAT_S * 0.9
    if resets >= RESETS and covered and abs(slope) < FLAT_SLOPE:
        return (
            True,
            f"PASS: {resets} table resets, the temperature flat ({slope:+.2f} counts a minute)",
        )
    if elapsed_s >= CAP_S:
        return (
            True,
            f"FAIL: the cap of {CAP_S // 60} min with {resets} resets, the temperature slope {slope:+.2f} counts a minute",
        )
    return False, ""


#: What each camera script may wear, and why it is worth it.
BUDGETS = {
    "release-1": Budget(
        "proves the Myset release's mode screen, saves and loads",
        shutter=1,
        live_view_min=8,
    ),
    "release-2": Budget(
        "proves Fn, the record button, Preset MF and Load Looks",
        shutter=1,
        live_view_min=8,
    ),
    "release-3": Budget(
        "proves RAW Data Edit names the film simulation", shutter=1, live_view_min=6
    ),
    "regression-shipped": Budget(
        "proves every feature shipped before the Myset release still works",
        shutter=3,
        live_view_min=8,
    ),
    "regression-lss": Budget(
        "proves Lowest S/S Setting alone", shutter=2, live_view_min=4
    ),
    "stress-1": Budget(
        "proves the Myset buttons refuse unsaved and conflicting Mysets",
        shutter=0,
        live_view_min=5,
    ),
    "stress-2": Budget(
        "proves Preset MF's mode guards and Load Looks without a look pack",
        shutter=0,
        live_view_min=5,
    ),
}
