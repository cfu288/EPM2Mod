"""The environments a check runs in: the fake camera (``fake``), the boot lab (``emulator``) and the E-PM2 over the
cable (``camera``). Environments are fixtures, not levels: a check asks for what it needs with ``env.need(...)``,
and an environment without it skips the check with its reason, so one check runs wherever it can be expressed.
"""

from __future__ import annotations

import contextlib
import json
import re
import shutil
import sys
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator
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


BUILDS = ROOT / "data" / "builds"


def build_of_label(label: str | None) -> tuple[str, str]:
    """(the build description whose label the camera reports, '') or ('', why there is none or more than one)."""
    names = sorted(
        f.stem
        for f in BUILDS.glob("*.json")
        if label and json.loads(f.read_text()).get("label") == label
    )
    if len(names) == 1:
        return names[0], ""
    if not names:
        return (
            "",
            f"the camera runs {label or 'no EPM2Mod build'}, which no build description in data/builds has",
        )
    return (
        "",
        f"the camera runs {label}, the label of {', '.join(names)}: name the one it runs with --build",
    )


def build_check(build: str, label: str | None) -> str:
    """'' when the camera's label ``label`` is the one of build description ``build``, else why not."""
    path = BUILDS / f"{build}.json"
    if not path.is_file():
        return f"no build description data/builds/{build}.json"
    want = json.loads(path.read_text()).get("label")
    return (
        ""
        if label == want
        else f"the camera runs {label or 'no EPM2Mod build'}, not {build} ({want})"
    )


#: Where the camera checks save each run's raw records (verdicts are recomputed from them).
REPORTS = ROOT / "build" / "test-reports" / "e2e"
#: What each release run may change (shutter, settings, pictures), by its key in expected.json.
EXPECTED: dict[str, Any] = json.loads(
    (Path(__file__).parent / "e2e" / "expected.json").read_text()
)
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
    #: the emulator's lab run folder (its card after the run: cardout/), for the screen copies to compare with
    lab: Path | None = None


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

    def table(self) -> dict[int, str]:
        """The settings table now (``settings_table``), where the environment has one."""
        return {}

    def restore(self, before: dict[int, str]) -> list[str]:
        """Write back every setting that differs from ``before`` (``restore_table``); one line per setting."""
        return []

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
            labs = re.findall(r"^lab run: .* in (\S+)$", output, re.M)
            self.results[name] = ScriptResult(
                done.returncode == 0,
                output,
                camera,
                lab=Path(labs[0]) if labs else None,
            )
        return self.results[name]

    def close(self) -> None:
        """Remove the scratch folder."""
        shutil.rmtree(self.scratch, ignore_errors=True)


class CameraEnv(Env):
    """The E-PM2 over the cable, on the machine it is plugged into: the cable runner, with our session in USB mode MTP
    shooting from the computer (live 1) so the camera shows still live view, keys and the shell answer. The camera is
    found in either USB mode (``camlink.connect_any``); a check that needs the other mode switches to it with the cable
    left in (``switch``, ``camrecipes.usb_switch``).
    """

    name = "camera"
    can = {"cam": "", "photos": "", "script": ""}

    def __init__(self, build: str, link: Any = None) -> None:
        """Open the link (or use ``link``: the self-check's fake camera), start our session, refuse another build."""
        from epm2mod import camlink, camshell, cammovie

        super().__init__(build)
        self.allow = camshell.AllowList.load(
            json.loads((ROOT / "data" / "cam" / "allow.json").read_text())
        )
        self.lock = threading.Lock()
        self.switches = 0
        self.link: Any
        try:
            self.mode, self.link = (
                ("mtp", link) if link else camlink.connect_any(self.allow)
            )
        except (
            Exception
        ) as error:  # no camera, no agent, no USB backend: every camera check says why
            pytest.exit(
                f"camera: no camera link ({error}); plug the camera in",
                returncode=2,
            )
        self.cam = camrecipes.Cam(self.link, say=lambda _: None)
        if link and build:  # the self-check's fake camera runs the build it is given
            label = json.loads((BUILDS / f"{build}.json").read_text()).get("label")
        else:
            label = cammovie.firmware_label(self.link.peek)
        found, why = (
            (build, build_check(build, label)) if build else build_of_label(label)
        )
        if why:
            self.link.close()
            pytest.exit(f"camera: {why}", returncode=2)
        self.build = found
        self.setup_read = local_setup()
        self.started = time.monotonic()
        self.connects = 1
        self.found = self.mode  # the USB mode the session gives back at its end
        self.switch("mtp")
        camrecipes.start_shooting(self.cam)
        #: the settings table at the session's start: close() writes every difference back (SIGINT included)
        self.start_table = self.table()
        self.scratch = Path(tempfile.mkdtemp(prefix="epm2-camera-"))
        self.results: dict[str, ScriptResult] = {}
        #: the settings table before and after each script (SETS)
        self.tables: dict[str, tuple[str, str]] = {}

    def opener(self, mode: str) -> Any:
        """A new link in USB mode ``mode`` (``camlink.connect``)."""
        from epm2mod import camlink

        return camlink.connect(self.allow, mode)

    def switch(self, mode: str) -> None:
        """Switch the camera to USB mode ``mode`` with the cable left in; nothing when it is in that mode.

        Over MTP our session is open again after the switch; in Storage the link is None where this computer has no
        shell there (macOS without root), and the checks that need the cable skip.
        """
        if mode == self.mode:
            return
        self.mark(f"usb switch to {mode}")
        with self.lock:
            link = camrecipes.usb_switch(
                self.cam, self.mode, mode, self.opener  # type: ignore[arg-type]
            )
            self.mode, self.link, self.switches = mode, link, self.switches + 1
            self.cam = camrecipes.Cam(link, say=lambda _: None) if link else None
        self.mark(f"usb in {mode}")

    @contextlib.contextmanager
    def released(self) -> Iterator[None]:
        """Close our link while a check runs the shipped CLI or app, which opens its own; open it again after.

        The side-effect snapshots pause meanwhile: the CLI's and the app's own reports hold the samples.
        """
        from epm2mod import camprim

        self.mark("link released")
        with self.lock:
            with contextlib.suppress(Exception):  # the link may be gone already
                camprim.live(self.link, 0x200)
            self.link.close()
            self.link = None
        try:
            yield
        finally:
            with self.lock:
                self.link = self.opener("mtp")
                self.cam = camrecipes.Cam(self.link, say=lambda _: None)
                camrecipes.start_shooting(self.cam)
            self.mark("link back")

    def snapshot(self) -> dict[str, Any]:
        """Temperature (raw, sensor level, state), battery, heap, shutter count, card free space, GUI state, live-view
        minutes and USB connects (the settings table: before and after a script, ``settings``). Empty while the link
        is released or in a mode without a shell.
        """
        with self.lock:
            return self._snapshot() if self.link is not None else {}

    def _snapshot(self) -> dict[str, Any]:
        """The snapshot, on the open link."""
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
            "usb_switches": self.switches,
            "setup": self.setup_read,
        }

    def settings(self) -> str:
        """The whole settings table (``app tool getmodeinfo``)."""
        return camprim.app_tool_getmodeinfo(self.link)

    def table(self) -> dict[int, str]:
        """The settings table now; empty while the link is released or in a mode without a shell."""
        with self.lock:
            return settings_table(self.settings()) if self.link is not None else {}

    def restore(self, before: dict[int, str]) -> list[str]:
        """Write back every setting that differs from ``before``, a table read from this camera; one line each."""
        if not before or self.link is None:
            return []
        with self.lock:
            return restore_table(self.link, before)

    def restore_from(self, record: Path) -> None:
        """Make ``close`` write back the table before the run of a saved record (``REPORTS/NAME.json``): its values
        were read from this camera, so the guard may write them back."""
        table = {
            int(k): v
            for k, v in json.loads(record.read_text())["before"]["table"].items()
        }
        rows = "".join(f"@D{i},{v}\n" for i, v in sorted(table.items()))
        self.link.guard.learn("app tool getmodeinfo", f"@S\n{rows}@E\n")
        self.start_table = table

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
            handles = camprim.object_handles(self.link)
            before["card"] = sorted(
                camprim.object_info(self.link, h).name for h in handles
            )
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
                after_table = settings_table(self.settings())
                # every other setting the run changed (by keys and menus) goes back too: SETS still sees after_table
                restored = restore_table(self.link, before["table"])
            camrecipes.sync_objects(self.cam)  # type: ignore[arg-type]  # the run's photos join the list
            after = {"table": after_table, **self.snapshot()}
            # a screen grab may replace a file of an earlier run under its old handle: fetch the run's grabs by name
            grabs = {
                o.args[0].split()[2]
                for o in test.ops
                if o.kind == "shell" and camrun.GRAB.fullmatch(o.args[0])
            }
            now = camprim.object_handles(self.link)
            photos = self.photos(
                name,
                sorted(
                    (now - handles)
                    | {
                        h
                        for h in now & handles
                        if camprim.object_info(self.link, h).name in grabs
                    }
                ),
            )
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
                "photos": photos,
                "restored": restored,
                "cable": {
                    "lines": notes.lines,
                    "stopped": notes.stopped,
                    "stopped_op": notes.stopped_op,
                    "card_only": notes.card_only,
                },
            }
            path = REPORTS / f"{name}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record, indent=1, default=str))
            saved_record = json.loads(path.read_text())
            per = recompute(saved_record, saved_record["source"])
            left = card_only(saved_record)
            for cid in per:
                if cid in left:
                    per[cid] = f"SKIP: {left[cid]}"
                elif per[cid] == "NO RECORD" and saved_record["cable"]["stopped"]:
                    per[cid] = (
                        f"NO RECORD: the run stopped, {saved_record['cable']['stopped']}"
                    )
            events = [e for step in saved_record["events"].values() for e in step]
            want = EXPECTED.get(RUN_KEYS.get(name, ""), {})
            for cid, why in invariance(
                saved_record["before"], saved_record["after"], want, events
            ).items():
                per[cid] = "PASS" if not why else f"FAIL: {why}"
            for (script, cid), check in PHOTO_CHECKS.items():
                if script == name and not per[cid].startswith("SKIP"):
                    why = check(saved_record["photos"])
                    if why:
                        per[cid] = f"FAIL: {why}"
            for (script, cid), (file, present) in CARD_NEEDS.items():
                if (
                    script == name
                    and (file in saved_record["before"]["card"]) != present
                ):
                    per[cid] = (
                        f"SKIP: the run needs {file} {'on' if present else 'off'} the card, which no cable line "
                        "changes: the card runner's run prepares the card"
                    )
            for cid, stop in SCREEN_CHECKS.get(name, {}).items():
                per[cid] = self.screen(name, stop) or per.get(cid, "PASS")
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

    def screen(self, name: str, stop: int) -> str:
        """'' when the camera's screen copy of a stop equals the emulator's replay of it in every pixel of the menu
        and information planes; else 'FAIL: ...', or 'SKIP: ...' without an emulator on this machine.
        """
        try:
            replay = EmulatorEnv(self.build).run_script(name)
        except Exception as error:  # no stock firmware or emulator set up here
            return f"SKIP: no emulator on this machine to replay {name} ({error})"
        if (
            replay.lab is None
        ):  # the check's last lines say why (no stock firmware, a refused line)
            tail = " | ".join(replay.output.strip().splitlines()[-3:])
            return f"SKIP: the emulator gave no lab run of {name}: {tail}"
        try:
            why = same_screen(REPORTS / name, replay.lab / "cardout", stop)
        except (
            subprocess.CalledProcessError
        ) as error:  # a grab file of the wrong length, as a stale MTP object
            why = f"stop {stop}: tools/grab2png.py refused the dump ({error.stderr.decode(errors='replace')[-200:]})"
        return f"FAIL: {why}" if why else ""

    def photos(self, name: str, new: list[int]) -> list[dict[str, Any]]:
        """Fetch the run's new files over MTP into the report folder; each with its name, size and, for a JPEG, its
        EXIF ImageDescription (the film simulation's name) and ISO."""
        import io

        from PIL import Image

        out = []
        folder = REPORTS / name
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob(
            "EPM2S*.BIN"
        ):  # an earlier session's grabs must not stand in for this run's
            old.unlink()
        for handle in new:
            info = camprim.object_info(self.link, handle)
            entry: dict[str, Any] = {
                "handle": handle,
                "name": info.name,
                "size": info.size,
            }
            if info.name.upper().startswith("EPM2S") and info.name.upper().endswith(
                ".BIN"
            ):
                (folder / info.name).write_bytes(
                    camprim.read_object(self.link, handle, info.size)
                )
            if info.name.upper().endswith(".JPG"):
                data = camprim.read_object(self.link, handle, info.size)
                (folder / info.name).write_bytes(data)
                exif = Image.open(io.BytesIO(data)).getexif()
                entry["description"] = str(exif.get(0x010E, "")).strip()
                entry["iso"] = exif.get_ifd(0x8769).get(0x8827)
            out.append(entry)
        return out

    def close(self) -> None:
        """Write back the session's start table (``restore.txt`` in REPORTS lists what was done), end our session and
        the link, and give the camera back in the USB mode it was found in."""
        if self.link is None:
            return
        if self.mode == "mtp":
            lines = self.restore(self.start_table)
            REPORTS.mkdir(parents=True, exist_ok=True)
            (REPORTS / "restore.txt").write_text("".join(f"{x}\n" for x in lines))
            print(
                "camera settings at the end: "
                + ("\n  ".join(["", *lines]) if lines else "as at the start"),
                file=sys.__stderr__,
            )
        if self.found != self.mode:
            self.switch(self.found)  # the restart ends our session
            if self.link is not None:
                self.link.close()
            return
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


def _saved_run(record: dict[str, Any], source: str) -> tuple[Any, Any]:
    """The parsed script and the ``Run`` of a saved run record (``Run`` as JSON)."""
    from epm2mod import camscript, paths

    repo = paths.RepoPaths(ROOT)
    form = camscript.Format.load(json.loads(repo.location("script_tables").read_text()))
    run = camscript.Run(
        results={int(k): camscript.Result(**v) for k, v in record["results"].items()},
        end_state=record["end_state"],
        status=record["status"],
        events={int(k): v for k, v in record["events"].items()},
        notes=record["notes"],
    )
    return camscript.parse(source, form), run


def recompute(record: dict[str, Any], source: str) -> dict[str, str]:
    """The verdict per criterion, from a saved run record (``Run`` as JSON) and its script source: the verdicts of a
    camera run come only from what was saved."""
    from epm2mod import camscript

    return dict(camscript.verdicts(*_saved_run(record, source))[1])


def card_only(record: dict[str, Any]) -> dict[str, str]:
    """The criteria of a saved run that only the card runner can prove, and why: every expectation of theirs with no
    record follows the line where the run stopped at the playback key, and none fails.
    """
    from epm2mod import camscript

    cable = record.get("cable") or {}
    stop = cable.get("stopped_op") if cable.get("card_only") else None
    test, run = _saved_run(record, record["source"])
    rows, _ = camscript.verdicts(test, run)
    out = {}
    for c in test.criteria:
        mine = [(e, v) for e, v, _ in rows if c in e.criteria]
        missing = [e for e, v in mine if v == camscript.NONE]
        if not missing or any(v == camscript.FAIL for _, v in mine):
            continue
        if stop is not None and all(e.op >= stop for e in missing):
            out[c] = str(cable["card_only"])
    return out


def invariance(
    before: dict[str, Any],
    after: dict[str, Any],
    want: dict[str, Any],
    events: list[dict[str, Any]],
) -> dict[str, str]:
    """SHUT, SETS, CARD and LOG of one run: '' for each that holds, else what differs.

    ``before`` and ``after`` hold the snapshots and the settings tables (``table``: {id: values}); ``want`` is the
    run's entry of cli/tests/e2e/expected.json (shutter, settings, pictures); ``events`` the run's log records.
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
    # a saved record's table has string keys (JSON), the declared ids are numbers
    extra = [i for i in changed if int(i) not in set(want.get("settings", []))]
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


#: Settings that the suite does not write back, and what to do on the camera instead. 43, the shooting mode, follows
#: the mode screen, not a Set (run_script leaves it out too). 1000-1007 are not in the allow-list; they are the Myset
#: banks' state (inferred: experiments/2026-12-07-sdk-api/NOTES.md lists 1000-1003 as the bank state, and stress-1's
#: Reset of Myset1 to Myset4 set all eight from 1 to 0 on the camera, e2e run 1 2026-12-14).
BY_HAND = {
    43: "set the shooting mode again on the camera",
    **{
        i: "save the Mysets again: MENU > SETUP > Shooting Menu 1 > Reset/Myset > Myset1 to Myset4 > RIGHT > Set > OK"
        for i in range(1000, 1008)
    },
}


def restore_table(link: Any, before: dict[int, str]) -> list[str]:
    """Write back each current and stored value (columns 1 and 2) that differs from ``before``, an ``app tool
    getmodeinfo`` table read from this camera, stored value first as the cable runner's ``set``; then read the table
    again. One line per setting that differed: restored, its flash copies only (columns 3 and 4, which no cable line
    writes), or to restore by hand and how. ``[]`` when nothing differed.
    """
    now = settings_table(camprim.app_tool_getmodeinfo(link))
    differ = sorted(i for i in before if i in now and before[i] != now[i])
    why: dict[int, str] = {}
    for i in differ:
        want, have = before[i].split(","), now[i].split(",")
        for column, stored in ((1, True), (0, False)):
            if want[column] == have[column] or i in why:
                continue
            if i in BY_HAND:
                why[i] = BY_HAND[i]
                continue
            try:
                camprim.set_setting(link, i, int(want[column]), stored)
            except PermissionError as error:
                why[i] = f"set it on the camera ({error})"
    after = settings_table(camprim.app_tool_getmodeinfo(link)) if differ else now
    lines = []
    for i in differ:
        was = f"{now[i]} -> {before[i]}"
        if after.get(i) == before[i]:
            lines.append(f"{i}: restored ({was})")
        elif after.get(i, "").split(",")[:2] == before[i].split(",")[:2]:
            lines.append(
                f"{i}: restored; its flash copies differ, which no cable line writes ({after.get(i)}, was {before[i]})"
            )
        else:
            lines.append(
                f"{i}: restore by hand: {why.get(i, 'the write did not hold')} ({after.get(i)}, was {before[i]})"
            )
    return lines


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


#: The film simulations of the release look pack that the scripts' photos must name (EXIF ImageDescription):
#: release-2's three new ones, release-3's Custom1 (ART6), regression-shipped's ART BKT entries ART1 and ART2.
LOOK_NAMES = ("Nostalgic Neg.", "Classic Neg.", "Bleach Bypass")
RAW_NAME = "Nostalgic Neg."
ABK_NAMES = ("Portra 400", "Velvia")


def _look(photos: list[dict[str, Any]]) -> str:
    """LOOK: each new film simulation names one of the run's JPEGs."""
    found = {p.get("description") for p in photos}
    missing = sorted(set(LOOK_NAMES) - found)
    return (
        f"names missing: {missing}; found {sorted(str(f) for f in found)}"
        if missing
        else ""
    )


def _raw(photos: list[dict[str, Any]]) -> str:
    """RAW: the one JPEG of the run (RAW Data Edit's) names Custom1's film simulation."""
    jpegs = [p for p in photos if "description" in p]
    if len(jpegs) != 1:
        return f"{len(jpegs)} JPEGs, expected 1 (the development)"
    return (
        ""
        if jpegs[0]["description"] == RAW_NAME
        else f"ImageDescription {jpegs[0]['description']!r}, expected {RAW_NAME!r}"
    )


def _abk(photos: list[dict[str, Any]]) -> str:
    """ABK: after the run's ORF, ART BKT develops 3 JPEGs (the Picture Mode, ART1, ART2), each named once."""
    orf = max(
        (i for i, p in enumerate(photos) if p["name"].upper().endswith(".ORF")),
        default=None,
    )
    if orf is None:
        return "no ORF in the run"
    names = [p.get("description") for p in photos[orf + 1 :] if "description" in p]
    wrong = [n for n in ABK_NAMES if names.count(n) != 1]
    if len(names) != 1 + len(ABK_NAMES) or wrong:
        return f"{len(names)} JPEGs after the ORF ({names}), expected {1 + len(ABK_NAMES)} with {list(ABK_NAMES)} once each"
    return ""


#: The screen copies that must equal the emulator's replay, by script: criterion -> the stop of its dump.
SCREEN_CHECKS = {"release-1": {"HLP": 6, "STK": 7}}


def same_screen(camera: Path, lab: Path, stop: int) -> str:
    """'' when the dumps EPM2S<stop>A/B.BIN of the camera and the lab give equal pictures (tools/grab2png.py), else
    what differs."""
    from PIL import Image, ImageChops

    pictures = []
    for folder, tag in ((camera, "c"), (lab, "l")):
        a, b = folder / f"EPM2S{stop}A.BIN", folder / f"EPM2S{stop}B.BIN"
        if not (a.is_file() and b.is_file()):
            return f"stop {stop}: no dump in {folder}"
        out = Path(tempfile.mkdtemp()) / tag
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools" / "grab2png.py"),
                str(a),
                str(b),
                str(out),
            ],
            check=True,
            capture_output=True,
        )
        pictures.append([Image.open(f"{out}-p{n}.png").convert("RGB") for n in (0, 1)])
    for n, (c, r) in enumerate(zip(*pictures)):
        box = ImageChops.difference(c, r).getbbox()
        if box:
            return f"stop {stop} page {n}: pixels differ in {box}"
    return ""


#: The card files a criterion needs on the card (True) or off it (False), by (script, criterion): stress-2's MISSING
#: loads looks with no EPM2LOOK.BIN; in e2e run 1 the card held the release look pack, and Load Looks applied it.
CARD_NEEDS = {("stress-2", "MISSING"): ("EPM2LOOK.BIN", False)}
#: The checks of a run's photos, by (script, criterion): each gives '' or what differs.
PHOTO_CHECKS: dict[tuple[str, str], Any] = {
    ("release-2", "LOOK"): _look,
    ("release-3", "RAW"): _raw,
    ("regression-shipped", "ABK"): _abk,
}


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
    "soak": Budget(
        "proves the webcam runs past the table wraps until the heat is flat",
        live_view_min=125,
    ),
    "stress-2": Budget(
        "proves Preset MF's mode guards and Load Looks without a look pack",
        shutter=0,
        live_view_min=5,
    ),
}
