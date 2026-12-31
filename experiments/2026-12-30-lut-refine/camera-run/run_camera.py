"""Develop the kit's RAWs in the camera with its look packs, unattended, over MTP. Run it again after a cut: it goes on.

    python run_camera.py KIT RUN CHECKOUT --plan pilot      the pilot's batches (KIT/plan-pilot.json)
    python run_camera.py KIT RUN CHECKOUT --plan pilot --check       no camera: the kit, the packages and the disk
    python run_camera.py KIT RUN CHECKOUT --put-back        only put the camera back as it was before the first start

CHECKOUT is the epm2mod checkout whose ``Camera`` runs (develop, load_looks, take_off, snapshot, restore).

First start: the settings snapshot, the look pack in the camera and the card's file list go to RUN. Each batch: wait while the
camera is warm, load the batch's look pack, put its RAW on the card, develop it with ART BKT (Natural and 12 film simulations),
copy the 13 JPEGs to RUN/NAME and delete each from the card after its copy was read back, and compare the colours of Natural
that an earlier batch had too (KIT/natural.json: of the pilot). Every end, an error and Ctrl-C too: the RAW leaves the card, and the look pack and settings go
back, each also when another fails. Only these files are deleted: every LUTC9999.ORF, a name that only test RAWs have, also one that was
there before the run, and new JPEGs that carry the RAW's time. The camera refuses to delete while a menu or a photo shows, so live view
opens first. The camera ends on its USB screen.
RUN/log.jsonl has one line per batch: times, bytes, temperature, Natural's difference.

Exit status: 0 all batches done and the camera put back; 1 stopped or not put back (the last line says what to do)."""
import argparse, hashlib, json, re, shutil, signal, sys, time
from pathlib import Path

LOOK_FILE = "EPM2LOOK.BIN"
RAW_NAME, RAW_TIME = "LUTC9999.ORF", "2026:11:09 14:54:20"     # the time in the donor's header, which its JPEGs keep
JPEGS, NATURAL_LIMIT = 13, 1.0
COOL_EVERY, COOL_MOST = 120, 3600


class Stop(Exception):
    """The run ends here; the message is for the person who started it."""


def say(text): print(time.strftime("%H:%M:%S"), text, flush=True)
sha = lambda data: hashlib.sha256(data).hexdigest()


def save(path, data):
    """Write a file whole or not at all."""
    part = path.with_name(path.name + ".part"); part.write_bytes(data if isinstance(data, bytes) else json.dumps(data, indent=1).encode()); part.replace(path)


def colours_of(jpeg, layout_file):
    """Natural's colours by raw value, read at a quarter of the size: equal raw values develop alike in every RAW."""
    import numpy as np
    import reader
    L = reader.layout_of(layout_file)
    try: rgb, _ = reader.read(jpeg, L, shrink=4)
    except ValueError as error: raise Stop(f"Natural cannot be read: {error}") from error
    return {" ".join(map(str, r)): c.tolist() for r, c, k in zip(L.raw.astype(int), rgb, L.kind) if k != 29 and np.isfinite(c[0])}


def natural_difference(a, b):
    """The mean dE2000 of the colours that both have."""
    import numpy as np
    from epm2mod import lutcheck
    both = sorted(set(a) & set(b))
    get = lambda d: lutcheck._lab(np.array([d[k] for k in both], float))
    return float(np.mean(lutcheck._de(get(a), get(b))))


class Run:
    def __init__(self, camera, kit, run, develop_settings, states, wait=time.sleep):
        self.c, self.kit, self.run, self.values, self.states, self.wait = camera, kit, run, develop_settings, states, wait

    def pictures(self):
        self.c.sync(); return self.c.files()

    def ready(self):
        """Live view, where the camera deletes files and takes the keys."""
        self.c._shoot(); self.c.live_view()

    def usb_screen(self):
        """End on the USB screen, where a firmware install starts: a restart with the cable in leads there."""
        if not 0x6000 <= self.c.gui() < 0x6100: self.c.restart()
        if not 0x6000 <= (gui := self.c.gui()) < 0x6100: raise Stop(f"the camera shows GUI state 0x{gui:04X}, not its USB screen")
        say("the camera shows its USB screen")

    def names(self):
        """The paths of the pictures, and the names of the files in the card's root."""
        return {f.path for f in self.pictures()} | {n.upper() for n in self.c.root_files(whole=True)}

    def remove(self, f):
        """Delete a picture, from live view: with a menu or a photo on the screen the camera answers 0x2019."""
        for last in (False, False, True):
            self.ready()
            try: return self.c.remove_file(f)
            except Exception:
                if last: raise
                self.wait(3)

    def begin(self):
        """Save what the end puts back, once; then take a test RAW and this run's leftovers off the card."""
        if not (self.run / "before.json").exists():
            names = self.names(); had = sorted(n for n in names if not n.upper().endswith(RAW_NAME))
            # the last picture's folder, not the newest: after number 9999 the camera opens the next one, which stays, empty
            folders = [n[:8] for n in had if re.fullmatch(r"\d{3}[^/]{5}/.*", n)]
            if not folders: raise Stop("the card has no picture: take one photo first")
            save(self.run / "folder.json", max(folders))
            save(self.run / "owner-look-pack.bin", self.c._look_pack()); save(self.run / "card-before.json", had)
            if LOOK_FILE in had: save(self.run / LOOK_FILE, self.c.read_file(LOOK_FILE))
            save(self.run / "before.json", self.c.snapshot())          # last: it marks the backup as whole
            say(f"saved the settings, the look pack and the names of {len(had)} files in {self.run}")
        self.clear()

    def ours(self):
        """The files on the card that this run made."""
        had = set(json.loads((self.run / "card-before.json").read_text())); out = []
        for f in self.pictures():
            if f.path in had: continue
            if f.name.upper() == RAW_NAME or f.name.upper().endswith(".JPG") and self.c.photo_info(f).taken == RAW_TIME: out.append(f)
        return out

    def clear(self):
        for f in self.ours():
            self.remove(f); say(f"removed {f.path}, left on the card")

    def cool(self):
        """Wait until the image sensor is not warm; return the last reading."""
        start = time.monotonic(); waited = 0
        while True:
            t = self.c.health().temperature
            if t is None: raise Stop("the camera does not give its temperature")
            say(t.line())
            if t.level < 2 and t.sensor > t.attention: return t
            if waited >= COOL_MOST: raise Stop("the camera did not cool down in an hour")
            self.wait(COOL_EVERY); waited += COOL_EVERY

    def batch(self, b):
        """Develop one batch; its folder exists only when all 13 JPEGs are in it and on no card."""
        times, mark = {}, time.monotonic()
        def lap(name):
            nonlocal mark
            now = time.monotonic(); times[name] = round(now - mark, 1); mark = now
        warm = self.cool(); pack, raw = (self.kit / b["pack"]).read_bytes(), (self.kit / b["raw"]).read_bytes()
        lap("temperature"); self.ready(); self.c.load_looks(pack); lap("look pack")
        folder = json.loads((self.run / "folder.json").read_text()); self.c.write_card([(f"DCIM/{folder}/{RAW_NAME}", raw)])
        there = [f for f in self.pictures() if f.name.upper() == RAW_NAME]
        if [f.size for f in there] != [len(raw)]: raise Stop(f"the camera lists {[(f.name, f.size) for f in there]}, not one RAW of {len(raw)} bytes")
        # playback does not list a file written over USB, and RAW Data Edit opens playback's last picture: start again
        self.c.restart(); there = [f for f in self.pictures() if f.name.upper() == RAW_NAME]
        if len(there) != 1: raise Stop("the RAW is not on the card after the restart")
        lap("RAW to the card")
        try: made = self.c.develop(there[0], self.values, "ART BKT")
        finally: lap("develop")
        if len(made) != JPEGS: raise Stop(f"{len(made)} JPEGs, not {JPEGS}")
        part = self.run / (b["name"] + ".part"); shutil.rmtree(part, ignore_errors=True)
        wrong = [f.name for f in made if self.c.photo_info(f).taken != RAW_TIME]
        self.ready(); copies = self.c.take_off(sorted(made, key=lambda f: f.handle), part); lap("JPEGs off the card")
        if wrong: raise Stop(f"the camera developed another picture, not {RAW_NAME} ({len(wrong)} JPEGs): their copies are in {part}")
        self.remove(next(f for f in self.pictures() if f.name.upper() == RAW_NAME))
        for n, p in enumerate(copies): p.rename(part / f"{n:02d}.jpg")       # 00 Natural, 01 to 12 the ART entries
        jpegs = [(part / f"{n:02d}.jpg").read_bytes() for n in range(JPEGS)]
        seen, kept = colours_of(jpegs[0], self.kit / b["layout"]), self.run / "natural.json"
        first = {k: v for p in (self.kit / "natural.json", kept) if p.exists() for k, v in json.loads(p.read_text()).items()}
        drift = natural_difference(first, seen) if len(set(first) & set(seen)) >= 5 else None
        if drift is None or not kept.exists(): save(kept, {**seen, **first})
        lap("Natural")
        line = dict(batch=b["name"], raw=b["raw"], raw_sha=sha(raw), pack_sha=sha(pack), seconds=times, bytes=sum(map(len, jpegs)), sha=[sha(j) for j in jpegs], natural=drift and round(drift, 3), temperature=warm.line(),
                    at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        with open(self.run / "log.jsonl", "a") as f: f.write(json.dumps(line) + "\n")
        say(f"{b['name']}: {sum(times.values()):.0f} s {times}, {line['bytes'] / 1e6:.0f} MB, Natural " + ("has no colour of an earlier batch" if drift is None else f"{drift:.3f} from the earlier batches"))
        if (drift or 0) > NATURAL_LIMIT: raise Stop(f"Natural moved by {drift:.2f} (limit {NATURAL_LIMIT}): the camera does not develop as before; {part} is kept")
        part.rename(self.run / b["name"])

    def put_back(self):
        """Take this run's files off the card, and put the look pack and the settings back, each also when another fails; return what
        did not go back."""
        had, looks, left = set(json.loads((self.run / "card-before.json").read_text())), (self.run / "owner-look-pack.bin").read_bytes(), []
        def attempt(what, step, tell=True):
            try: step()
            except Exception as error: say(f"{what}: {type(error).__name__}: {error}"); left.extend([f"{what}: {error}"] * tell)
        def look_file():
            # a cut while the camera loaded a look pack leaves the run's own file here
            there = LOOK_FILE in self.names()
            if LOOK_FILE not in had:
                if there: self.c.remove_file(LOOK_FILE)
            elif not there or self.c.read_file(LOOK_FILE) != (self.run / LOOK_FILE).read_bytes(): self.c.write_card([(LOOK_FILE, (self.run / LOOK_FILE).read_bytes())])
        def same_looks():
            if self.c._look_pack() != looks: raise Stop("the camera holds other film simulations than before")
        attempt("files of this run", self.clear, tell=False)            # again below, after a possible restart
        attempt("film simulations", lambda: (self.ready(), self.c.load_looks(looks))); attempt("the card's look pack", look_file)
        attempt("settings", lambda: left.extend(map(str, self.c.restore(json.loads((self.run / "before.json").read_text()), self.states).left)))
        attempt("files of this run", self.clear); attempt("USB screen", self.usb_screen); attempt("film simulations", same_looks)
        try: has = self.names()
        except Exception as error: return [*left, f"the card's files cannot be listed: {error}"]
        return [*left, *(f"gone from the card: {n}" for n in sorted(had - has)), *(f"new on the card: {n}" for n in sorted(has - had))]


def check(kit, plan, run):
    """What can be checked without the camera."""
    import numpy, PIL  # noqa: F401  the reader needs them
    for b in plan:
        for k in ("raw", "pack", "layout"):
            if sha((kit / b[k]).read_bytes()) != b[k + "_sha"]: raise Stop(f"{b[k]} is not the file of the plan: copy the kit again")
    todo = [b for b in plan if not (run / b["name"]).exists()]
    need, free = len(todo) * 95e6, shutil.disk_usage(run).free
    if free < need + 5e8: raise Stop(f"{free / 1e9:.1f} GB free, {need / 1e9 + .5:.1f} GB needed for {len(todo)} batches")
    say(f"kit whole; {len(todo)} of {len(plan)} batches to do, up to {need / 1e9:.1f} GB"); return todo


def go(connect, kit, run, plan, values, states, only_put_back=False, wait=time.sleep):
    """Run the batches of ``plan`` that are not done; return the exit status."""
    run.mkdir(parents=True, exist_ok=True); why = None
    todo = [] if only_put_back else check(kit, plan, run)
    if only_put_back and not (run / "before.json").exists(): raise Stop(f"{run} has no backup: this run did not change the camera")
    if not todo and not only_put_back: say("all batches are done"); return 0
    try:
        with connect() as camera:
            camera.health()                                     # opens the session that the file list and the look pack need
            r = Run(camera, kit, run, values, states(camera), wait)
            try:
                r.begin()
                for b in todo: r.batch(b)
            except (Exception, KeyboardInterrupt) as error:
                why = f"{type(error).__name__}: {error}"; say(f"STOPPED: {why}")
            if (run / "before.json").exists():
                left = r.put_back(); save(run / "put-back.json", left); say("the camera is put back" if not left else "NOT PUT BACK: " + "; ".join(left) + "\nRun the put-back command when the camera is on USB again.")
                if left: why = why or "not put back"
            else: r.usb_screen()                                # it stopped before the backup was whole
    except (Exception, KeyboardInterrupt) as error:
        why = f"{why or ''} {type(error).__name__}: {error}".strip()
        say(f"STOPPED: {why}\nThe camera is not put back. When it is on USB again, run the same command: it goes on after the last whole batch. Or add --put-back to only put it back.")
    done = sum((run / b["name"]).exists() for b in plan); say(f"{done} of {len(plan)} batches done")
    return int(why is not None or done < len(plan) and not only_put_back)


def main():
    a = argparse.ArgumentParser(); a.add_argument("kit", type=Path); a.add_argument("run", type=Path); a.add_argument("checkout", type=Path)
    a.add_argument("--plan", default="pilot"); a.add_argument("--check", action="store_true"); a.add_argument("--put-back", action="store_true"); a = a.parse_args()
    def stop(*_): raise KeyboardInterrupt("a stop signal")
    signal.signal(signal.SIGTERM, stop); plan = json.loads((a.kit / f"plan-{a.plan}.json").read_text())
    try:
        if a.check: a.run.mkdir(parents=True, exist_ok=True); check(a.kit, plan, a.run); return 0
        from epm2mod import lutcheck
        from epm2mod.camera import Camera
        from epm2mod.paths import RepoPaths
        repo = RepoPaths(a.checkout.resolve())
        return go(lambda: Camera.connect(repo, wait=60, say=lambda s: print("   ", s, flush=True)), a.kit, a.run, plan, lutcheck.DEVELOP, lambda c: c.states, a.put_back)
    except Stop as error: say(f"STOPPED: {error}"); return 1


if __name__ == "__main__": sys.exit(main())
