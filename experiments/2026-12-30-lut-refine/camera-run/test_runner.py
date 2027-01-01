"""The runner against a made-up camera that keeps its card between connections: python test_runner.py KIT plan-pilot2.json

The made-up camera develops the real kit: Natural is a JPEG of the RAW's layout in the model's colours. It can lose the cable at any
call, answer one call with an error, be warm, drift, or hold a test RAW that an earlier run left. It deletes only from live view."""
import contextlib, io, json, shutil, sys, tempfile
from pathlib import Path
from types import SimpleNamespace as N
import numpy as np
import simulate_jpeg
import run_camera as rc

whole_kit = Path(sys.argv[1]).resolve(); PLAN = json.loads((whole_kit / sys.argv[2]).read_text())[:2]; _tmp = tempfile.TemporaryDirectory(); kit = Path(_tmp.name)
for f in {b[k] for b in PLAN for k in ("raw", "layout", "pack")}: (kit / f).symlink_to(whole_kit / f)     # not natural.json: that is the real camera's, not the model's
VALUES = {9: 0}
_natural = {}
def natural(raw, drift):
    """Natural's JPEG of a kit's RAW."""
    b = next(b for b in PLAN if (kit / b["raw"]).stat().st_size == len(raw)); key = b["raw"], drift
    if key not in _natural:
        _natural[key] = simulate_jpeg.develop(kit / b["raw"], tint=drift, wide=True)
    return _natural[key]


class Cut(Exception): pass


class Refused(Exception): pass


class Body:
    """The camera itself: its card, settings and looks outlive a connection."""
    taken = rc.RAW_TIME      # of the JPEGs that the camera develops
    def __init__(self, cut=None, warm=0, drift=0, extra=None, error=None, look_file=b"OWNER FILE"):
        self.card = {"100OLYMP/P1010001.JPG": (b"owner", "2026:01:01 00:00:00"), "100OLYMP/P1010002.ORF": (b"owner raw", "2026:01:02 00:00:00")}
        if look_file: self.card[rc.LOOK_FILE] = look_file, ""
        self.first = dict(self.card); self.card.update(extra or {}); self.error, self.screen = error, "USB screen"
        self.settings, self.looks, self.calls, self.cut, self.warm, self.drift, self.number, self.handles, self.developed = {9: 5}, b"OWNER PACK", 0, cut, warm, drift, 0, {}, 0
    @contextlib.contextmanager
    def connect(self): yield Link(self)


class Link:
    def __init__(self, body): self.b, self.dead, self.link, self.states = body, False, None, {}
    def tick(self):
        """Each camera call; the cable goes at call number ``cut`` and stays out for this connection."""
        self.b.calls += 1
        if self.b.calls == self.b.cut: self.dead = True
        if self.dead: raise Cut(f"the cable at call {self.b.cut}")
        if self.b.calls == self.b.error: raise Refused(f"an error at call {self.b.error}")
    def live(self):
        if self.b.screen != "live": raise Refused(f"answer 0x2019: the camera shows a {self.b.screen}")
    def _shoot(self):
        self.tick()
        if self.b.screen == "USB screen": self.b.screen = "live"
    def gui(self): self.tick(); return {"live": 0x5100, "menu": 0x5701, "USB screen": 0x6005}[self.b.screen]
    def live_view(self): self.tick(); self.b.screen = "live"
    def root_files(self, whole=False): self.tick(); return [n for n in self.b.card if "/" not in n]
    def read_file(self, name): self.tick(); return self.b.card[name][0]
    def sync(self): self.tick()
    def restart(self): self.tick(); self.b.screen = "USB screen"
    def files(self):
        self.tick(); out = []
        for n, (d, _) in self.b.card.items():
            if "/" in n: out.append(N(handle=self.b.handles.setdefault(n, len(self.b.handles) + 1), name=n[9:], path=n, size=len(d)))
        return out
    def _look_pack(self): self.tick(); return self.b.looks
    def snapshot(self): self.tick(); return {"9": self.b.settings[9]}
    def restore(self, saved, states): self.tick(); self.b.settings = {int(k): v for k, v in saved.items()}; return N(left=[])
    def photo_info(self, f): self.tick(); return N(taken=self.b.card[f.path][1])
    def remove_file(self, f):
        self.tick()
        if isinstance(f, str): del self.b.card[f]
        else: self.live(); del self.b.card[f.path]
    def health(self):
        self.tick(); self.b.warm -= 1; hot = self.b.warm >= 0
        return N(temperature=N(level=2 if hot else 0, sensor=100 if hot else 300, attention=200, line=lambda: "warm" if hot else "cool"))
    def load_looks(self, pack):
        """As Camera.load_looks: the pack goes to the card, the camera loads it, and the card gets its own file back."""
        self.live(); self.tick(); old, had = self.b.looks, self.b.card.get(rc.LOOK_FILE); self.b.card[rc.LOOK_FILE] = pack, ""; self.tick(); self.b.looks = pack; self.tick()
        if had: self.b.card[rc.LOOK_FILE] = had
        else: del self.b.card[rc.LOOK_FILE]
        return old
    def write_card(self, files):
        for name, data in files: self.tick(); self.b.card[name.removeprefix("DCIM/")] = (data, rc.RAW_TIME if "/" in name else "")
    def develop(self, raw, values, row):
        assert raw.name == rc.RAW_NAME and row == "ART BKT"
        self.tick(); old = dict(self.b.settings); self.b.settings.update(values); made = []
        data = self.b.card[raw.path][0]; self.b.developed += 1; self.b.screen = "menu"
        for i in range(13):
            self.b.number += 1; n = f"101OLYMP/P101{self.b.number:04d}.JPG"      # the names of the owner's pictures again, in the next folder
            self.b.card[n] = (natural(data, self.b.drift * (self.b.developed > 1)) if i == 0 else b"%d %d" % (i, len(data)) + self.b.looks[:40], self.b.taken)
            self.tick(); made.append(n)
        self.b.settings = old
        return [f for f in self.files() if f.path in made]
    def take_off(self, files, folder):
        folder.mkdir(parents=True, exist_ok=True); out = []
        for f in files: self.tick(); self.live(); (folder / f.name).write_bytes(self.b.card[f.path][0]); del self.b.card[f.path]; out.append(folder / f.name)
        return out


def go(body, run, **kw):
    out = io.StringIO()
    with contextlib.redirect_stdout(out): status = rc.go(body.connect, kit, run, PLAN, VALUES, lambda c: {}, wait=lambda s: None, **kw)
    return status, out.getvalue()
def back(body): return body.card == body.first and body.settings == {9: 5} and body.looks == b"OWNER PACK" and body.screen == "USB screen"
def whole(run): return all(len(list((run / b["name"]).glob("*.jpg"))) == 13 for b in PLAN)


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp); b = Body(); s, text = go(b, tmp / "clean"); assert s == 0 and back(b) and whole(tmp / "clean"), text
    calls = b.calls; want = {f.relative_to(tmp / "clean"): f.read_bytes() for f in (tmp / "clean").glob("*/*.jpg")}
    lines = [json.loads(x) for x in (tmp / "clean/log.jsonl").read_text().splitlines()]; print("clean run:", calls, "camera calls; Natural against the earlier batch:", [x["natural"] for x in lines])
    assert go(b, tmp / "clean")[0] == 0 and b.calls == calls, "a finished run touches the camera again"
    for cut in range(1, calls + 1):
        run = tmp / "cut"; shutil.rmtree(run, ignore_errors=True); b = Body(cut); s, text = go(b, run); assert s == 1, (cut, text)
        s, more = go(b, run)
        if not (back(b)): s, more = go(b, run, only_put_back=True)
        assert back(b), (cut, text, more, list(b.card))
        if not whole(run): s, more = go(b, run)
        got = {f.relative_to(run): f.read_bytes() for f in run.glob("*/*.jpg")}; assert got == want and back(b), (cut, text, more)
    for error in range(1, calls + 1):
        run = tmp / "error"; shutil.rmtree(run, ignore_errors=True); b = Body(error=error); s, text = go(b, run)
        if not back(b): assert s == 1 and "put-back" in text or "not put back" in text, (error, text); s, text = go(b, run, only_put_back=True)
        assert back(b), (error, text, list(b.card))
        if not whole(run): s, text = go(b, run); assert s == 0 and whole(run) and back(b), (error, text)
    print("one failed call at each of", calls, "calls: the camera is put back, and the next start finishes the run")
    print("a cut at each of", calls, "calls: the next start finishes the run with the same JPEGs, and the camera is put back")
    b = Body(warm=3); s, text = go(b, tmp / "warm"); assert s == 0 and text.count("warm") >= 3; print("warm camera: waits, then goes on")
    b = Body(warm=10**6); s, text = go(b, tmp / "hot"); assert s == 1 and "cool down" in text and back(b); print("a camera that stays warm: stops, put back")
    if lines[1]["natural"] is None: print("the two RAWs share no colour: drift is not tested with this kit")
    else: b = Body(drift=9); s, text = go(b, tmp / "drift"); assert s == 1 and "Natural moved" in text and back(b); print("drift: stops, put back")
    b = Body(); b.taken = "2026:12:14 10:00:00"; s, text = go(b, tmp / "wrong"); assert s == 1 and "another picture" in text and back(b); print("another picture developed: stops, put back")
    b = Body(extra={"100OLYMP/" + rc.RAW_NAME: (b"left", ""), "101OLYMP/" + rc.RAW_NAME: (b"left", "")}, look_file=None); s, text = go(b, tmp / "left"); assert s == 0 and back(b) and whole(tmp / "left"), text; print("two LUTC9999.ORF left on the card, no look pack there: removed, and the run is whole")
    b = Body(); shutil.copytree(kit, tmp / "kit2", symlinks=False); (tmp / "kit2" / PLAN[1]["pack"]).write_bytes(b"x"); 
    try: rc.check(tmp / "kit2", PLAN, tmp); raise AssertionError("a changed pack was taken")
    except rc.Stop as e: print("changed kit:", e)
