"""The camera run of raw-edit-crop-date-2 with nobody at the camera: read the RAM that no code loads or names on each kind of screen, and
develop a synthetic RAW six times, all over the USB cable.

    python probe_run.py run RAW OUT        RAW: cli/tests/features/raw_colors.ORF.xz; OUT: a new folder for the JPEGs and log.json
    python probe_run.py put-back OUT       only the last step again: the settings back and the run's files off the card

Set PYTHONPATH to cli/src of this checkout. The camera is in USB mode MTP. The checkout needs data/ of this branch, but no
assembler. probe_judge.py judges OUT on a computer. The plain 4:3 comes first, then 65:24, then the date, then 4:3 again without a
restart, then Olympus's filter Soft Focus. A height of 1696 follows only when 1704 failed. The RAM is only read. When a step does not end in time, the camera restarts and the next part goes on.
"""

from __future__ import annotations

import contextlib
import json
import lzma
import re
import subprocess
import sys
import time
import traceback
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from epm2mod import camdevelop, camprim, camrecipes, camrestore
from epm2mod.camera import Camera
from epm2mod.camlink import PC_SCREENS
from epm2mod.cammenu import DIALS
from epm2mod.lutcheck import DEVELOP
from epm2mod.paths import RepoPaths

ROOT = Path(__file__).resolve().parents[3]
REPO = RepoPaths(ROOT)
BUILD, LABEL = "raw-edit-crop-date-2", "2027.04.08"
CARD_RAW = "LUTC9999.ORF"  # the only name under which the camera takes a RAW over USB
TAKEN = b"2026:11:09 14:54:20"  # the date in the RAW, which its JPEGs keep
#: The RAM between the parts of the firmware that the start loads (docs/reference/code-space-map.md, section 1). The first one has the 24 KB
#: at 0x7E4CA000 that raw-edit-crop-date-1 found in use.
GAPS = ((0x7E4C9800, 0x7E4D0000), (0x7E881000, 0x7E8DA000), (0x7ECB1000, 0x7ECCB800), (0x7F034000, 0x7F05C000), (0x7F06B000, 0x7F080000),
        (0x7F0EB800, 0x7F100000), (0x7F119000, 0x7F14B000))  # fmt: skip
BLOCK = 0x400
EDITS_AT, EDITS, EDIT_BYTES = 0x603A0E38 + 8 * 0x5F0 + 4, 15003, 27  # Custom1's edits: the pointer to them, the first info id
HALATION, CHOICE = 15028, 15056
ASPECT, CROP = 515, 8
PICTURE_MODE, NATURAL, SOFT_FOCUS = 509, 2, 101
PREVIEW, SETTLE = 40, 3  # s: the longest wait for a preview, and the wait after its record
#: What the slot starts from: Natural in Custom1, no other edits, Debug Log On, and no clearing of the edits.
VALUES = {**DEVELOP, PICTURE_MODE: NATURAL, 511: 0, 447: 1, 293: 0}
#: name -> (aspect code, halation, choice of the height)
JOBS = {
    "1-plain": (1, 0, 0), "2-wide": (CROP, 0, 0), "2b-wide-1696": (CROP, 0, 1), "3-date": (1, 3, 0), "4-wide-date": (CROP, 3, 0),
    "4b-wide-date-1696": (CROP, 3, 1), "5-plain": (1, 0, 0), "6-soft-focus": (1, 0, 0),
}  # fmt: skip


def say(*what: object) -> None:
    print(time.strftime("%H:%M:%S"), *what, flush=True)


def connect() -> Any:
    return Camera.connect(REPO, wait=90)


def press_power() -> None:
    """Two presses of ON/OFF by the servo of the test rig."""
    for _ in range(2):
        subprocess.run(["sudo", sys.executable, str(Path.home() / "rig" / "press.py"), "1"], check=True)
        time.sleep(12)


def edits(camera: Any) -> list[int]:
    """The first 27 bytes of Custom1's edits and the byte that chooses the height."""
    at = camera.word(EDITS_AT)
    raw = camera.peek(at, CHOICE - EDITS + 1)
    return [int.from_bytes(raw[k : k + 1], "little", signed=True) for k in (*range(EDIT_BYTES), CHOICE - EDITS)]


def put_edits(camera: Any, values: list[int]) -> None:
    """Write those that differ; the row's own values are the only ones that the allow-list takes."""
    for info, new, now in zip((*range(EDITS, EDITS + EDIT_BYTES), CHOICE), values, edits(camera)):
        if new != now:
            camprim.set_setting(camera.link, info, new, stored=False)
    if edits(camera) != values:
        raise SystemExit(f"the edits read {edits(camera)}, not {values}")


class Run:
    """The state of one run, kept in OUT, so that put-back works in another process."""

    def __init__(self, out: Path) -> None:
        self.out, self.kept = out, out / "log.json"
        self.log: dict[str, Any] = json.loads(self.kept.read_text()) if self.kept.exists() else {"jobs": {}, "own": []}
        self.last: list[bytes] | None = None  # what the last look at the RAM read
        self.restarted, self.when = False, ""

    def save(self) -> None:
        self.kept.write_text(json.dumps(self.log, indent=1))

    def begin(self, raw: Path) -> None:
        """Keep the camera's state, write the RAW to the card, and restart, because playback lists it only then."""
        with connect() as camera:
            label = camera.firmware()[0]
            if label != LABEL:
                raise SystemExit(f"the camera runs {label}, not {LABEL}: nothing changed")
            say("health", camera.health())
            if camera.gui() in PC_SCREENS:
                camera.restart()  # after a power cut the USB screen does not give way to live view
            camera.live_view()
            camera.sync()
            files = camera.files()
            if any(f.name == CARD_RAW for f in files):
                raise SystemExit(f"{CARD_RAW} is on the card already: nothing changed")
            folders = [f.folder for f in files if re.fullmatch(r"\d{3}[^/\\]{5}", f.folder)]
            if not folders:
                raise SystemExit("no picture on the card: nothing changed")
            (self.out / "before.json").write_text(json.dumps(camera.snapshot()))
            self.log |= {"edits": edits(camera), "files": [[f.folder, f.name, f.size] for f in files], "begun": True}
            self.save()
            self.when = "before the run"
            self.look(camera)
            self.log["ART2"] = camera.looks()[1]  # 6-soft-focus uses it: a look pack may have replaced Soft Focus
            data = raw.read_bytes()
            data = lzma.decompress(data) if raw.suffix == ".xz" else data
            self.log["raw"] = [max(folders), CARD_RAW, len(data)]
            self.save()
            camera.write_card([(f"DCIM/{max(folders)}/{CARD_RAW}", data)])
            camera.restart()

    def look(self, camera: Any) -> None:
        """Compare each 1 KB of the RAM with the last look, and note the blocks that changed. Reads only."""
        now = [camera.peek(low, high - low) for low, high in GAPS]
        if self.last is None or self.restarted:
            (self.out / f"ram-{len(list(self.out.glob('ram-*.bin')))}.bin").write_bytes(b"".join(now))
        if self.last is not None:
            for (low, _), new, old in zip(GAPS, now, self.last):
                if new != old:
                    blocks = [hex(low + at) for at in range(0, len(new), BLOCK) if new[at : at + BLOCK] != old[at : at + BLOCK]]
                    self.log.setdefault("changes", []).append({"when": self.when, "restart": self.restarted, "blocks": blocks})
                    say("RAM changed", "over a restart," if self.restarted else "WITHOUT a restart,", self.when, len(blocks), "blocks from", blocks[0])
        self.last, self.restarted = now, False
        self.log.setdefault("looks", {}).setdefault(self.when, 0)
        self.log["looks"][self.when] += 1

    @contextlib.contextmanager
    def watching(self, camera: Any) -> Iterator[None]:
        """Look at the RAM after each wait of the camera's tools, so also many times during a development."""
        real = camera.cam.wait

        def wait(seconds: float) -> None:
            real(seconds)
            self.look(camera)

        camera.cam.wait = wait
        try:
            yield
        finally:
            camera.cam.wait = real
            self.save()

    def tour(self) -> None:
        """Watch the RAM on the screens that need no development. Takes no photo and no movie."""
        with connect() as camera:
            cam, key = camera.cam, camprim.Key
            self.restarted, self.when = True, "the USB screen"
            for _ in range(4):
                self.look(camera)
                cam.wait(0.5)
            self.when = "live view"
            camera.live_view()
            with self.watching(camera):
                camera.until(lambda: False, SETTLE)
                self.when = "half press"
                camrecipes.press_key(cam.link, key.SHUTTER_HALF, cam.wait, 2.0)
                camera.until(lambda: False, SETTLE)
                self.when = "menu"
                camera.press("MENU")
                camera.live_view()
                self.when = "playback"
                camdevelop.press(cam, key.PLAYBACK, 5.0)
                camdevelop.leave_to_live(cam, "leave playback", lambda c: camdevelop.press(c, key.PLAYBACK), "the playback key")
                before = {state: name for name, state in DIALS.items()}.get(camera.dial())
                if before:  # else a Myset is on, and only the put-back can choose it again
                    self.when = "movie mode"
                    camera.mode("movie")
                    camera.until(lambda: False, SETTLE)
                    self.when = "live view again"
                    camera.mode(before)

    def visit(self, names: list[str], show: str = "") -> None:
        """Open RAW Data Edit once and develop these jobs; then show the last JPEG in playback for a screenshot with this name."""
        with connect() as camera:
            cam, key = camera.cam, camprim.Key
            camera.live_view()  # after a restart the camera shows its USB screen
            files = camera.files()
            last = max(files, key=lambda f: (f.folder, f.name[4:8]))
            if [last.folder, last.name, last.size] != self.log["raw"]:
                raise RuntimeError(f"the last picture is {last.path}, not the RAW of the run")
            for info, value in VALUES.items():
                if (camprim.get_setting(cam.link, info, stored=True), camprim.get_setting(cam.link, info, stored=False)) != (value, value):
                    camrecipes.write_setting(cam, info, value)
            self.restarted, self.when = True, "RAW Data Edit"
            with self.watching(camera):
                camrecipes.to_raw_data_edit(cam)
                for name in names:
                    self.develop(camera, name, name != names[0])
                self.when = "after the developments"
                camdevelop.leave_menu(cam, "leave the menu")
            if show:
                camera.restart()  # playback then lists the new JPEGs for certain, and opens on the last one
                camera.live_view()
                camdevelop.press(cam, key.PLAYBACK, 5.0)
                camera.screenshot().save(self.out / f"{show}.png")
                say("screenshot", show)
                camdevelop.leave_to_live(cam, "leave playback", lambda c: camdevelop.press(c, key.PLAYBACK), "the playback key")
            self.clean(camera)

    def clean(self, camera: Any, all_of_it: bool = False) -> None:
        """Take the run's JPEGs off the card, each by its exact folder, name and size; also its RAW with ``all_of_it``."""
        camera.live_view()  # a delete needs our session
        camera.sync()
        before, removed = {tuple(f) for f in self.log["files"]}, 0
        raw = tuple(self.log.get("raw", ()))
        for file in camera.files():
            entry = (file.folder, file.name, file.size)
            if entry in before or (entry == raw and not all_of_it):
                continue
            # a JPEG that came after its time limit: only a development of this RAW has this date
            late = file.name.upper().endswith(".JPG") and TAKEN in camera.read_file(file)[:65536]
            if entry == raw or list(entry) in self.log["own"] or late:
                camera.remove_file(file)
                removed += 1
                say("removed", file.path)
        if removed and not all_of_it:
            camera.restart()  # playback forgets the JPEGs that are gone, and the RAW is the last picture again

    def develop(self, camera: Any, name: str, again: bool) -> None:
        """One development with Custom1; its JPEG is in OUT and still on the card."""
        cam, key = camera.cam, camprim.Key
        aspect, halation, choice = JOBS[name]
        say(name)
        with camera.logging(REPO, BUILD) as records:
            if again:
                camrecipes.menu_key(cam, key.OK, 2.0, "OK: Reset")
            camrecipes.write_setting(cam, ASPECT, aspect)
            camrecipes.write_setting(cam, PICTURE_MODE, SOFT_FOCUS if name == "6-soft-focus" else NATURAL)
            put_edits(camera, [0] * (HALATION - EDITS) + [halation, 0, choice])
            steps = camdevelop.ROWS.index("Custom1") - camprim.get_setting(cam.link, camdevelop.RAW_CURSOR, stored=False)
            for _ in range(abs(steps)):
                camrecipes.menu_key(cam, key.DOWN if steps > 0 else key.UP, 0.6, "to Custom1")

            def ends() -> int:
                return sum(r.get("event") == "raw_crop_end" for r in records)

            try:
                camrecipes.menu_key(cam, key.OK, 0, "OK: the preview")
                self.when = f"{name}, preview"
                if not camera.until(lambda: ends() > 0, PREVIEW):
                    raise RuntimeError(f"{name}: the preview did not end in {PREVIEW} s")
                camera.until(lambda: False, SETTLE)
                self.when = f"{name}, JPEG"
                files = camera.new_files(lambda: camrecipes.menu_key(cam, key.OK, 0, "OK: Yes") or 1)
                if len(files) != 1:
                    raise RuntimeError(f"{name}: {len(files)} new JPEGs")
                camera.until(lambda: False, SETTLE)
            finally:
                self.log["jobs"][name] = {
                    "log": [r for r in records if r.get("event", "").startswith(("raw_", "art_"))], "lost": getattr(records, "lost", 0),
                }  # fmt: skip
                self.save()
        (file,) = files
        self.log["own"].append([file.folder, file.name, file.size])
        self.log["jobs"][name]["file"] = file.path
        self.save()
        (self.out / f"{name}.jpg").write_bytes(camera.read_file(file))

    def recover(self) -> None:
        """Restart a camera whose step did not end; with the servo when it does not answer."""
        try:
            with connect() as camera:
                camera.restart()
        except Exception as error:  # noqa: BLE001
            say("no restart over USB:", repr(error))
            press_power()
        with connect() as camera:
            self.clean(camera)
        self.log.setdefault("recovered", 0)
        self.log["recovered"] += 1
        self.save()

    def put_back(self) -> bool:
        """Take the run's files off the card, each by its exact folder, name and size, and give every setting back."""
        with connect() as camera:
            self.clean(camera, all_of_it=True)
            before = {tuple(f) for f in self.log["files"]}
            put_edits(camera, self.log["edits"])
            result = camera.restore(json.loads((self.out / "before.json").read_text()), camera.states)
            camera.live_view()
            camera.sync()
            now = {(f.folder, f.name, f.size) for f in camera.files()}
            same = now == before and edits(camera) == self.log["edits"] and not result.left
            say("settings not back:", list(result.left), "| files gone:", sorted(before - now), "| files new:", sorted(now - before))
            say("health", camera.health())
        self.log["put back"] = same
        self.save()
        return same


def main(raw: Path, out: Path) -> int:
    out.mkdir(parents=True)
    run, failed = Run(out), []
    try:
        run.begin(raw)

        def visit(names: list[str], show: str = "") -> None:
            """One visit; after a failure the camera restarts and the next one goes on."""
            try:
                run.visit(names, show)
            except Exception:  # noqa: BLE001
                traceback.print_exc()
                failed.append(names)
                run.recover()

        def done(name: str) -> bool:
            return "file" in run.log["jobs"].get(name, {})

        try:
            run.tour()
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            failed.append(["the screens"])
            run.recover()
        visit(["1-plain", "2-wide"], "playback")
        if not done("1-plain"):
            raise RuntimeError("the plain 4:3 development failed: no other one follows")
        if not done("2-wide"):
            visit(["2b-wide-1696"], "playback-1696")
        wide = ["4-wide-date"] if done("2-wide") else ["4b-wide-date-1696"] if done("2b-wide-1696") else []
        visit(["3-date", *wide, "5-plain"])
        visit(["6-soft-focus"])
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        failed.append("run")
    finally:
        same = run.put_back() if run.log.get("begun") else True
    say("END, failed:", failed or "nothing", "| put back:", same)
    return int(bool(failed) or not same)


if __name__ == "__main__":
    if sys.argv[1] == "run":
        sys.exit(main(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()))
    sys.exit(int(not Run(Path(sys.argv[2]).resolve()).put_back()))
