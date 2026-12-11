"""release_check.py CAMERA LAB [--run N ...]: the host checks (release_check.py --usb FOLDER: the USB probe; --tch EPM2LOG.BIN: the taps of TCH; --lbl EPM2LOG.BIN: the Myset label LBL; --list EPM2LOG.BIN: the Myset list LIST; --flow FOLDER [--run N ...]: the whole flow FLOW, where N is a run number or `regression`; --regression RUN LAB: the run of regression-shipped.src; --lss RUN: the run of regression-lss.src) of the release test, one verdict line per criterion. Research code.

CAMERA is the folder with the files of the four camera runs, run1/ to run4/. Each holds the run's EPM2LOG.BIN, its
EPM2S*.BIN dumps and JPEGs, arm.log and after.log (the transcripts of host/arm-N.txt and host/after.txt) and
card-before.txt and card-after.txt (the card's files as `SIZE PATH` lines, from the sheet's blocks). LAB holds the
`cardout` folder of each script's emulator lab run, as run1/ to run3/. Prints `PASS      ID` or `FAIL      ID`
as `epm2mod script read` does, with the reason on the next line, indented. Exit status 0 when every line passes.

HLP   run 1, stop 6: the menu planes (parts A and B) equal the emulator replay's in every pixel (help box open)
STK   run 1, stop 7: Button Function, the same
LOOK  run 2: the JPEGs' EXIF ImageDescription holds each of the three new film simulations' names exactly
ISO   run 2: every JPEG has EXIF ISO 100 (the bracket was shot at ISO LOW)
SHUT  each run: the shutter count (sdk api l06, RELEASE) rose by the number in expected.json
SETS  each run: every info id whose values differ between the settings tables of arm.log and after.log is in
      expected.json (a write of the value an id already holds is no change, so a listed id may stay the same)
CARD  each run: no file was deleted, and the files added or changed are EPM2LOG.BIN, EPM2MEM.BIN (the arm's label
      read), the run's dumps and its pictures under DCIM (the JPEGs of expected.json, and at most one ORF)
LOG   each run: one session holds the run (cmd_start), with one boot record, no firmware error other than the two
      stock DMA codes of every start, and no gap marker
RAW   run 3: the JPEG that RAW Data Edit wrote with Custom1 (Picture Mode ART6) has the ImageDescription
      "Nostalgic Neg." (ISOP is the script's alone: the iso_playback event)
ILOW  run 4 (release-4, ISO LOW of iso-low-5; build/iso-low-5/SHEET.md): every LOW ORF carries ISO 200's sensor value
      (maker note FocusInfo 0x0201 starts with 1195), SensorCalibration 512 (256 at ISO 200) and EXIF ISO 100; in
      the M series the LOW RAW over the ISO 200 RAW at the same shutter speed is within 0.05 stop; in A the LOW
      shot took 1.0 +- 0.1 stop more exposure plus that RAW ratio (the highlight cost, 1.33 on the 2013 design);
      and the LN pair's JPEGs are within 0.1 stop of each other; pairs faster than 1/60 s are left out (lamp
      flicker); every LOW iso_frame with the iso_frame_tone after it has gain 256 and tone 0; cmd_end is logged and
      the pictures are at least the logged frames (no hang). Needs exiftool and rawpy.
--regression RUN LAB: RUN is the run's folder (as run1/ above), LAB the `cardout` folder of the script's emulator lab
run. IBS: stop 1, Shooting Menu 2 with Image Stabilizer gray, equals the lab's in every pixel of the menu planes. ABK:
the run wrote 3 JPEGs after its ORF (RAW Data Edit, ART BKT: the current Picture Mode, then ART1 and ART2) and their
ImageDescriptions hold "Portra 400" and "Velvia" once each. SHUT, SETS, CARD and LOG as above, with expected.json
"regression". Its JPEGs numbered before the ORF are the LSS shots.
--lss RUN: SHUT, SETS, CARD and LOG of a run of regression-lss.src, with expected.json "lss".
--shots RUN: SHUT, SETS, CARD and LOG of a run of guide-shots.src (the screen copies for the guides), with
expected.json "shots".
PMF is not checked here: the emulator has no lens, so its live view reads "PreMF: no lens" where the camera shows
the distance; the script proves PMF by the focus mode in use and the snap_drive event, and stop 8 is kept as a picture.
Needs Pillow, numpy, rawpy and exiftool: uv run --with pillow --with numpy --with rawpy python release_check.py CAMERA LAB; --selftest checks the parsers.
"""

import json
import os
import re
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
GRAB = os.path.join(HERE, "..", "grab2png.py")
EXPECTED = os.path.join(HERE, "expected.json")
NAMES = ("Nostalgic Neg.", "Classic Neg.", "Bleach Bypass")
STOCK_ERRORS = {"0x19000C02", "0x19000C03"}  # DMA copy with cached addresses: stock, every start
RAW_NAME = "Nostalgic Neg."  # ART6 of the release look pack, Custom1's Picture Mode in release-3.src
ABK_NAMES = ("Portra 400", "Velvia")  # ART1 and ART2 of the release look pack, On in regression-shipped.src

def pages(folder, stop, out):
    """Return the two page pictures of a dump's parts A and B, or None when a part is missing."""
    a, b = (os.path.join(folder, "EPM2S%d%s.BIN" % (stop, p)) for p in "AB")
    if not (os.path.isfile(a) and os.path.isfile(b)):
        return None
    subprocess.run([sys.executable, GRAB, a, b, out], check=True, capture_output=True)
    return [Image.open("%s-p%d.png" % (out, n)).convert("RGB") for n in (0, 1)]


def same(camera, lab, stop):
    """Return the reason the dumps of a stop differ, or '' when every pixel is equal."""
    with tempfile.TemporaryDirectory() as tmp:
        cam, ref = pages(camera, stop, os.path.join(tmp, "c")), pages(lab, stop, os.path.join(tmp, "l"))
        if cam is None or ref is None:
            return "stop %d: a dump is missing (camera %s, lab %s)" % (stop, cam is not None, ref is not None)
        for n, (c, r) in enumerate(zip(cam, ref)):
            diff = ImageChops.difference(c, r)
            if diff.getbbox():
                r, g, b = diff.split()
                hist = ImageChops.lighter(ImageChops.lighter(r, g), b).histogram()
                count = sum(hist) - hist[0]
                return "stop %d page %d: %d pixels differ, in %s" % (stop, n, count, diff.getbbox())
    return ""


def jpegs(folder):
    """Return (name, ImageDescription, ISO) of each JPEG in a folder."""
    out = []
    for name in sorted(os.listdir(folder)):
        if name.upper().endswith(".JPG"):
            exif = Image.open(os.path.join(folder, name)).getexif()
            out.append((name, str(exif.get(0x010E, "")).strip(), exif.get_ifd(0x8769).get(0x8827)))
    return out


def answers(transcript):
    """Return {line: answer} of a `epm2mod camera run` transcript (`> LINE`, then the answer, then expect lines)."""
    out, line = {}, None
    for text in transcript.splitlines():
        if text.startswith("> "):
            line = text[2:]
            out[line] = ""
        elif line is not None and not text.startswith(("  expect ", "  save ", "  recall ")):
            out[line] += text + "\n"
    return out


def settings(answer):
    """Return {info id: values} of an `app tool getmodeinfo` answer (`@D<id>,<current>,<stored>,...`)."""
    return {int(m[1]): m[2] for m in re.finditer(r"^@D(\d+),(-?\d+(?:,-?\d+)*)\s*$", answer, re.M)}


def release(answer):
    """Return the shutter count of an `sdk api l06` answer, or None."""
    m = re.search(r"API_MAINTENANCE_RELEASE\s+0x([0-9A-Fa-f]+)", answer)
    return int(m[1], 16) if m else None


def listing(path):
    """Return {path: size} of a card listing (`SIZE PATH` lines)."""
    out = {}
    with open(path) as fh:
        for text in fh.read().splitlines():
            if text.strip():
                size, name = text.strip().split(" ", 1)
                out[name] = int(size)
    return out


def read(path):
    """Return a text file's content."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def exposures(run, want):
    """Return a run's expected shutter rise: ``want``, or for "pictures" the picture files the run added to the card."""
    if want != "pictures":
        return want
    new = set(listing(os.path.join(run, "card-after.txt"))) - set(listing(os.path.join(run, "card-before.txt")))
    return len([p for p in new if p.startswith("/DCIM/") and p.upper().endswith((".JPG", ".ORF"))])


def shut(run, want):
    """SHUT of one run: the reason, or ''."""
    before, after = (release(answers(read(os.path.join(run, f))).get("sdk api l06", "")) for f in ("arm.log", "after.log"))
    if before is None or after is None:
        return "no shutter count in arm.log or after.log"
    want = exposures(run, want)
    return "" if after - before == want else "the shutter count rose by %d (%d to %d), expected %d" % (
        after - before, before, after, want)


def sets(run, allowed, taps=()):
    """SETS of one run: the reason, or ''. Two phases when the run folder has after-taps.log (the reads after the taps
    of TCH): the run from arm.log to after.log with ``allowed``, then the taps from after.log to after-taps.log with
    ``taps``, the ids a Myset load and leave may change (expected.json "taps")."""
    phases = [("arm.log", "after.log", set(allowed), "")]
    if os.path.isfile(os.path.join(run, "after-taps.log")):
        phases.append(("after.log", "after-taps.log", set(taps), "the taps: "))
    why = []
    for first, last, ok, label in phases:
        before, after = (settings(answers(read(os.path.join(run, f))).get("app tool getmodeinfo", ""))
                         for f in (first, last))
        if not before or not after:
            why.append("%sno settings table in %s or %s" % (label, first, last))
            continue
        changed = sorted(i for i in set(before) | set(after) if before.get(i) != after.get(i))
        extra = [i for i in changed if i not in ok]
        if extra:
            why.append("%schanged and not declared: %s" % (label, ", ".join(
                "%d (%s -> %s)" % (i, before.get(i), after.get(i)) for i in extra)))
    return "; ".join(why)


def card(run, want):
    """CARD of one run: the reason, or ''."""
    before, after = (listing(os.path.join(run, f)) for f in ("card-before.txt", "card-after.txt"))
    gone = sorted(set(before) - set(after))
    touched = sorted(p for p in after if before.get(p) != after[p])
    allowed = {"/EPM2LOG.BIN", "/EPM2MEM.BIN"} | {"/" + d for d in want["dumps"]}
    pictures = [p for p in touched if p.startswith("/DCIM/")]
    jpg = [p for p in pictures if p.upper().endswith(".JPG")]
    orf = [p for p in pictures if p.upper().endswith(".ORF")]
    other = [p for p in touched if p not in allowed and p not in jpg and p not in orf]
    missing = [d for d in want["dumps"] if "/" + d not in after]
    why = []
    if gone:
        why.append("deleted: %s" % gone)
    if other:
        why.append("written and not expected: %s" % other)
    if missing:
        why.append("dumps missing: %s" % missing)
    if len(jpg) != want["pictures"] or (len(orf) > 1 and want.get("orf") != "any"):
        why.append("%d JPEG and %d ORF written, expected %d JPEG and at most 1 ORF" % (len(jpg), len(orf), want["pictures"]))
    return "; ".join(why)


def log(run):
    """LOG of one run: the reason, or ''."""
    events = decoded(os.path.join(run, "EPM2LOG.BIN"))
    return events if isinstance(events, str) else log_events(events)


def log_events(events):
    """LOG from decoded log events: the reason, or ''."""
    runs = sorted({e.get("session") for e in events if e.get("event") == "cmd_start"})
    if len(runs) != 1:
        return "%d sessions hold a cmd_start, expected 1" % len(runs)
    mine = [e for e in events if e.get("session") == runs[0]]
    why = []
    boots = sum(1 for e in mine if e.get("event") == "boot")
    if boots != 1:
        why.append("%d boot records in the run's session" % boots)
    errors = [e["args"].get("code") for e in mine if e.get("event") == "fw_error" and e["args"].get("code") not in STOCK_ERRORS]
    if errors:
        why.append("firmware errors: %s" % errors)
    # When a gap marker comes before a record of the run, count it (a marker has no session of its own).
    gaps = [e for i, e in enumerate(events) if e.get("marker") == "gap"
            and next((x.get("session") for x in events[i + 1:] if "session" in x), None) == runs[0]]
    if gaps:
        why.append("gap markers: %s" % gaps[:3])
    return "; ".join(why)


def raw(run):
    """RAW: the reason, or ''."""
    try:
        shots = jpegs(run)
    except OSError as e:
        return "a file is missing: %s" % e
    if len(shots) != 1:
        return "%d JPEGs in run 3, expected 1 (the development)" % len(shots)
    return "" if shots[0][1] == RAW_NAME else "ImageDescription %r, expected %r" % (shots[0][1], RAW_NAME)


def abk(run):
    """ABK: the reason, or ''. RAW Data Edit's ART BKT row developed the run's RAW three times: the JPEGs numbered after
    the ORF (the run's LSS shots come before it), in the card's order: DCIM folder number, then file number (a file name
    holds the month and day, so a run across 31 December sorts out of order by name)."""
    order = {os.path.basename(p): (int(p.split("/")[2][:3]), int(os.path.splitext(p)[0][-4:]))
             for p in listing(os.path.join(run, "card-after.txt")) if p.startswith("/DCIM/")}
    orf = max((order[n] for n in os.listdir(run) if n.upper().endswith(".ORF") and n in order), default=None)
    names = [desc for name, desc, _ in jpegs(run) if orf and order.get(name, orf) > orf]
    if len(names) != 1 + len(ABK_NAMES):
        return "%d JPEGs, expected %d: %s" % (len(names), 1 + len(ABK_NAMES), names)
    wrong = [n for n in ABK_NAMES if names.count(n) != 1]
    return "names not found once each: %s; found %s" % (wrong, names) if wrong else ""


def regression(run, lab, want, key="regression"):
    """The verdicts of a regression run: [(criterion, reason or '')]. With ``lab`` None, only the invariance checks."""
    def guard(check):
        try:
            return check()
        except OSError as e:
            return "a file is missing: %s" % e
    part = want[key]
    own = [("IBS", lambda: same(run, lab, 1)), ("ABK", lambda: abk(run))] if lab else []
    return [(cid, guard(check)) for cid, check in own + [
        ("SHUT", lambda: shut(run, part["shutter"])),
        ("SETS", lambda: sets(run, part["settings"])),
        ("CARD", lambda: card(run, part)),
        ("LOG", lambda: log(run))]]


def tags(folder):
    """Return {file: exiftool's -n tags} of each picture in a folder."""
    names = sorted(n for n in os.listdir(folder) if n.upper().endswith((".ORF", ".JPG")))
    if not names:
        return {}
    done = subprocess.run(["exiftool", "-j", "-n", "-U", "-ISO", "-ExposureTime", "-ExposureMode", "-SensorCalibration",
                           "-Olympus_FocusInfo_0x0201", "-DateTimeOriginal"] + [os.path.join(folder, n) for n in names],
                          capture_output=True, text=True)
    return {os.path.basename(r["SourceFile"]): r for r in json.loads(done.stdout or "[]")}


def green(path):
    """Mean of the RAW green pixels above black, from the middle half of the frame."""
    import numpy
    import rawpy
    with rawpy.imread(path) as r:
        img, col = r.raw_image_visible.astype(numpy.float64), r.raw_colors_visible
        black = float(numpy.mean(r.black_level_per_channel))
        h, w = img.shape
        box = (slice(h // 4, 3 * h // 4), slice(w // 4, 3 * w // 4))
        g = img[box][numpy.isin(col[box], (1, 3))]
        return float(numpy.mean(g)) - black, float(r.white_level) - black


def jpeg_green(path):
    """Mean linear green of a JPEG's middle half (sRGB decoded)."""
    import numpy
    a = numpy.asarray(Image.open(path).convert("RGB"), dtype=numpy.float64)[..., 1] / 255.0
    h, w = a.shape
    a = a[h // 4: 3 * h // 4, w // 4: 3 * w // 4]
    return float(numpy.mean(numpy.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)))


def ilow(run):
    """ILOW: the reason, or ''."""
    import math
    t = tags(run)
    orf = {n: r for n, r in t.items() if n.upper().endswith(".ORF")}
    low = {n: r for n, r in orf.items() if r.get("ISO") == 100}
    std = {n: r for n, r in orf.items() if r.get("ISO") == 200}
    why = []
    if not low or not std:
        return "%d LOW and %d ISO 200 ORFs, expected both" % (len(low), len(std))
    for n, r in sorted(low.items()):
        if not str(r.get("Olympus_FocusInfo_0x0201", "")).startswith("1195"):
            why.append("%s: sensor value %s, expected 1195 (ISO 200's)" % (n, r.get("Olympus_FocusInfo_0x0201")))
        if str(r.get("SensorCalibration", "")).split()[-1:] != ["512"]:
            why.append("%s: SensorCalibration %s, expected ... 512" % (n, r.get("SensorCalibration")))
    manual = lambda d: {r.get("ExposureTime"): n for n, r in sorted(d.items()) if r.get("ExposureMode") == 1}
    ml, ms = manual(low), manual(std)
    ratios = []
    for tv in sorted(set(ml) & set(ms)):
        if tv < 1 / 60 - 1e-6:
            continue  # lamp flicker scatters faster pairs by up to 0.25 stop (iso-low NOTES section 13.15)
        (gl, wl), (gs, ws) = green(os.path.join(run, ml[tv])), green(os.path.join(run, ms[tv]))
        if 0.02 * ws < gs < 0.5 * ws and 0.02 * wl < gl < 0.5 * wl:
            ratios.append(math.log2(gl / gs))
    if not ratios:
        why.append("no M pair at one shutter speed with both RAWs between 2 and 50 per cent of white")
    gain = sorted(ratios)[len(ratios) // 2] if ratios else 0.0
    if ratios and abs(gain) > 0.05:
        why.append("LOW RAW over ISO 200 RAW at equal exposure %+.2f stop (median of %d pairs), expected 0 +- 0.05"
                   % (gain, len(ratios)))
    auto = lambda d: [(n, r) for n, r in sorted(d.items()) if r.get("ExposureMode") == 0]
    al, as_ = auto(low), auto(std)
    if al and as_:
        cost = math.log2(al[0][1]["ExposureTime"] / as_[0][1]["ExposureTime"]) + gain
        if abs(cost - 1.0) > 0.1:
            why.append("highlight cost %.2f stop (metered %s s against %s s, plus the RAW ratio), expected 1.0 +- 0.1"
                       % (cost, al[0][1]["ExposureTime"], as_[0][1]["ExposureTime"]))
    else:
        why.append("no metered (A mode) RAW pair")
    jl = [n for n, r in sorted(t.items()) if n.upper().endswith(".JPG") and r.get("ISO") == 100]
    js = [n for n, r in sorted(t.items()) if n.upper().endswith(".JPG") and r.get("ISO") == 200]
    if jl and js:
        d = math.log2(jpeg_green(os.path.join(run, jl[0])) / jpeg_green(os.path.join(run, js[0])))
        if abs(d) > 0.1:
            why.append("LN JPEG at LOW against ISO 200 %+.2f stop, expected within 0.1" % d)
    else:
        why.append("no LN JPEG pair")
    for n in jl:
        if t[n].get("ISO") != 100:
            why.append("%s: EXIF ISO %s" % (n, t[n].get("ISO")))
    done = subprocess.run(["uv", "run", "--no-sync", "epm2mod", "log", "decode", os.path.join(run, "EPM2LOG.BIN"), "--json"],
                          capture_output=True, text=True)
    try:
        ev = json.loads(done.stdout)["events"]
    except (ValueError, KeyError):
        return "; ".join(why + ["the log does not decode"])
    frames = [e["args"] for e in ev if e.get("event") == "iso_frame"]
    if not any(e.get("event") == "cmd_end" for e in ev) or len(t) < len(frames):
        why.append("no hang check: cmd_end %s, %d frames logged, %d pictures" % (
            any(e.get("event") == "cmd_end" for e in ev), len(frames), len(t)))
    pairs, last = [], None
    for e in ev:  # each iso_frame with the iso_frame_tone after it
        if e.get("event") == "iso_frame":
            last = e["args"]
        elif e.get("event") == "iso_frame_tone" and last is not None:
            pairs.append((last, e["args"]))
            last = None
    lowp = [(f, g) for f, g in pairs if str(f.get("iso", {}).get("frame", "")).lower() == "0x0500"]
    badp = [(f, g) for f, g in lowp if f.get("gain", {}).get("digital") != 256 or g.get("flags", {}).get("tone") != 0]
    if not lowp or badp:
        why.append("LOW frame records with gain 256 and tone 0: %s" % ("none" if not lowp else badp[:2]))
    return "; ".join(why)


#: The runs to check (--run N, repeatable); default all. A build that only adds specs to a camera-tested build reruns
#: the added specs' criteria and SHUT, SETS, CARD and LOG; its other runs carry over from the tested build.
RUNS = [1, 2, 3, 4]


def usb(folder):
    """USB: the reason, or ''. The folder is what usb-probe.sh wrote: the camera wrote nothing to the card after a USB
    session with Debug Log On (Debug Log On read back, the card verifies after the copy and in the reader, the copied
    file is unchanged, and there is no EPM2LOG.BIN)."""
    def text(name):
        with open(os.path.join(folder, name)) as fh:
            return fh.read()
    try:
        why = []
        if not text("debug-log-on.log").rstrip().endswith("exit 0"):
            why.append("Debug Log On did not read back")
        for name in ("verify-copy.txt", "verify-reader.txt"):
            if not text(name).rstrip().endswith("exit 0"):
                why.append("%s: the card does not verify" % name)
        before, after = text("probe-before.sha256").strip(), text("probe-after.sha256").strip()
        if before != after:
            why.append("PROBE.BIN changed: %s -> %s" % (before, after))
        if any(line.split()[-1] == "EPM2LOG.BIN" for line in text("root-after.txt").splitlines() if line.strip()):
            why.append("the camera wrote EPM2LOG.BIN after the USB session")
        return "; ".join(why)
    except OSError as e:
        return "a file is missing: %s" % e


def taps(events):
    """TCH from decoded log events: the reason, or ''. In any order of taps:
    - each `picked` myset_touch has mode 16 + cell, and the next myset_screen record is a choice of that mode;
    - each `other_place` or `elsewhere` myset_touch changes nothing itself: no myset_mode record before the next
      myset_screen record;
    - picks of at least two different rows, and at least one `other_place` on P, A, S or M (code 45-48) whose next
      myset_screen record is the stock choice of that mode (9-12)."""
    seq = [e for e in events if e.get("event") in ("myset_touch", "myset_screen", "myset_mode")]
    why, cells, stock = [], set(), False
    for i, e in enumerate(seq):
        if e["event"] != "myset_touch":
            continue
        what, mode = e["args"]["what"], e["args"]["touch"]["mode"]
        after = seq[i + 1:]
        screen = next((x for x in after if x["event"] == "myset_screen"), None)
        before = after[: after.index(screen)] if screen else after
        choice = screen["args"]["what"] if screen and screen["args"]["what"].get("kind") == "choice" else None
        at = "myset_touch seq %s" % e.get("seq")
        if what["result"] == "picked":
            cells.add(what["cell"])
            if mode != 16 + what["cell"]:
                why.append("%s: row %d gave mode %d, expected %d" % (at, what["cell"], mode, 16 + what["cell"]))
            if choice is None or choice["mode"] != mode:
                why.append("%s: the next mode screen record is not the choice of mode %d" % (at, mode))
        elif what["result"] in ("other_place", "elsewhere"):
            if any(x["event"] == "myset_mode" for x in before):
                why.append("%s: a mode change before the mode screen's own record" % at)
            if what["result"] == "other_place" and 45 <= what["code"] <= 48 and choice and choice["mode"] == what["code"] - 36:
                stock = True
    if len(cells) < 2:
        why.append("picks of %d different rows, expected 2 or more" % len(cells))
    if not stock:
        why.append("no tap on P, A, S or M that ends in the stock choice of that mode")
    return "; ".join(why)


def labels(events):
    """LBL from decoded log events: the reason, or ''. The mode dial state comes from the myset_mode records (dial
    53-56 = Myset1-4, 1-4 = P, A, S, M). Each myset_label after a known state must agree with it: shown 1 with mode
    16-19 of that Myset while a Myset is on, shown 0 while none is. At least one label after a Myset was left, and one
    while a Myset is on."""
    dial, left, why, after_leave, while_on = None, False, [], 0, 0
    for e in events:
        if e.get("event") == "myset_mode":
            mode = e["args"]["mode"]
            left = mode["last"] in range(53, 57) and mode["dial"] not in range(53, 57)
            dial = mode["dial"]
        elif e.get("event") == "myset_screen" and e["args"]["what"].get("kind") == "choice":
            # The mode screen's choice comes before the myset_mode record of the switch, and the label is drawn
            # between them, so a choice already sets the state the label must show.
            chosen = e["args"]["what"]["mode"]
            if dial in range(53, 57) and chosen not in range(16, 20):
                left = True
            dial = chosen + 37 if chosen in range(16, 20) else 0
        elif e.get("event") == "myset_label" and dial is not None:
            label, at = e["args"]["label"], "myset_label seq %s" % e.get("seq")
            if dial in range(53, 57):
                while_on += 1
                if label["shown"] != 1 or label["mode"] != dial - 37:
                    why.append("%s: Myset%d is on, the label shows %s mode %s" % (at, dial - 52, label["shown"], label["mode"]))
            else:
                after_leave += left
                if label["shown"] != 0:
                    why.append("%s: no Myset is on, the label shows Myset mode %s" % (at, label["mode"]))
    if not after_leave:
        why.append("no myset_label record after a Myset was left")
    if not while_on:
        why.append("no myset_label record while a Myset is on")
    return "; ".join(why)


def lists(events):
    """LIST from decoded log events: the reason, or ''. The mode dial state comes from the myset_mode records (dial
    53-56 = Myset1-4, 1-4 = P, A, S, M) and the mode screen's choices (16-19 = Myset1-4, 9-12 = P, A, S, M), as in
    labels(). Each myset_list record after a known state must mark that state: list.mode equal to it. The list must be
    drawn with the cursor on another place (list.entry not 3) while a Myset is on, after a Myset was left, and with
    none on; and one `picked` myset_touch must come while the last list was drawn with the cursor elsewhere, followed by
    the mode screen's choice of that Myset (a row loaded with one tap, wherever the cursor was)."""
    state, left, why = None, False, []
    seen = {"on": 0, "left": 0, "none": 0}
    entry, picked = None, 0
    for i, e in enumerate(events):
        kind = e.get("event")
        if kind == "myset_mode":
            mode = e["args"]["mode"]
            left = mode["last"] in range(53, 57) and mode["dial"] not in range(53, 57)
            dial = mode["dial"]
            state = dial - 37 if dial in range(53, 57) else dial + 8 if dial in range(1, 5) else None
        elif kind == "myset_screen" and e["args"]["what"].get("kind") == "choice":
            chosen = e["args"]["what"]["mode"]
            if state in range(16, 20) and chosen not in range(16, 20):
                left = True
            state = chosen
        elif kind == "myset_list":
            lst, at = e["args"]["list"], "myset_list seq %s" % e.get("seq")
            entry = lst["entry"]
            if state is not None and lst["mode"] != state:
                why.append("%s: the mode is %d, the list marks mode %d" % (at, state, lst["mode"]))
            if state is not None and entry != 3:
                seen["on" if state in range(16, 20) else "left" if left else "none"] += 1
        elif kind == "myset_touch" and e["args"]["what"]["result"] == "picked" and entry not in (None, 3):
            mode = e["args"]["touch"]["mode"]
            screen = next((x for x in events[i + 1:] if x.get("event") == "myset_screen"), None)
            if screen and screen["args"]["what"].get("kind") == "choice" and screen["args"]["what"]["mode"] == mode:
                picked += 1
    for k, text in (("on", "while a Myset is on"), ("left", "after a Myset was left"), ("none", "with no Myset on")):
        if not seen[k]:
            why.append("no list drawn with the cursor elsewhere %s" % text)
    if not picked:
        why.append("no row picked and loaded with the cursor on another place")
    return "; ".join(why)


def decoded(path):
    """The decoded events of a camera log file, or the reason it does not decode."""
    done = subprocess.run(["uv", "run", "--no-sync", "epm2mod", "log", "decode", path, "--json"], capture_output=True, text=True)
    try:
        return json.loads(done.stdout)["events"]
    except (ValueError, KeyError):
        return "the log does not decode: %s" % done.stderr.strip()[-200:]


def lst(path):
    """LIST of a camera log file: the reason, or ''."""
    events = decoded(path)
    return events if isinstance(events, str) else lists(events)


def lbl(path):
    """LBL of a camera log file: the reason, or ''."""
    done = subprocess.run(["uv", "run", "--no-sync", "epm2mod", "log", "decode", path, "--json"], capture_output=True, text=True)
    try:
        events = json.loads(done.stdout)["events"]
    except (ValueError, KeyError):
        return "the log does not decode: %s" % done.stderr.strip()[-200:]
    return labels(events)


def tch(path):
    """TCH of a camera log file: the reason, or ''."""
    done = subprocess.run(["uv", "run", "--no-sync", "epm2mod", "log", "decode", path, "--json"], capture_output=True, text=True)
    try:
        events = json.loads(done.stdout)["events"]
    except (ValueError, KeyError):
        return "the log does not decode: %s" % done.stderr.strip()[-200:]
    return taps(events)


def flow(folder, want, runs):
    """FLOW of a whole release flow: the reason, or ''. The folder holds before-flow.log and final-read.log (else
    restore.log), the transcripts of the first and the last cable step, and for a run whose shutter value is
    "pictures" (run 4) its run folder with card-before.txt and card-after.txt. The shutter count must rise by the shutter values of ``runs``,
    and no setting may differ unless expected.json "flow" declares it: restore.txt has put back every setting that the
    flow may change, so a difference is a change the photographer would find."""
    try:
        end = "final-read.log" if os.path.isfile(os.path.join(folder, "final-read.log")) else "restore.log"
        first, last = (answers(read(os.path.join(folder, f))) for f in ("before-flow.log", end))
    except OSError as e:
        return "a file is missing: %s" % e
    why = []
    before, after = (release(t.get("sdk api l06", "")) for t in (first, last))
    try:
        rise = sum(exposures(os.path.join(folder, key), want[key]["shutter"]) for key in runs)
    except OSError as e:
        return "a file is missing: %s" % e
    if before is None or after is None:
        why.append("no shutter count in before-flow.log or restore.log")
    elif after - before != rise:
        why.append("the shutter count rose by %d, expected %d" % (after - before, rise))
    a, b = (settings(t.get("app tool getmodeinfo", "")) for t in (first, last))
    if not a or not b:
        why.append("no settings table in before-flow.log or restore.log")
    else:
        ok = set(want.get("flow", {}).get("settings", []))
        changed = [i for i in sorted(set(a) | set(b)) if a.get(i) != b.get(i) and i not in ok]
        if changed:
            why.append("changed by the flow and not declared: %s" % ", ".join(
                "%d (%s -> %s)" % (i, a.get(i), b.get(i)) for i in changed))
    return "; ".join(why)


def per_run(camera, check):
    """Return the reasons of a check over both runs, joined, or ''."""
    why = []
    for n in RUNS:
        if n == 4 and not os.path.isdir(os.path.join(camera, "run4")):
            continue  # run 4 is the ISO LOW run; a build without ISO LOW has none
        try:
            r = check(os.path.join(camera, "run%d" % n), n)
        except OSError as e:
            r = "a file is missing: %s" % e
        if r:
            why.append("run %d: %s" % (n, r))
    return "; ".join(why)


def selftest():
    """Check the parsers on a transcript in the form `epm2mod camera run` writes."""
    t = ("> sdk api l06\nAPI_SUCCESS\nMaintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_RELEASE 0x0000339E\n"
         "  expect /API_MAINTENANCE_RELEASE/: ok\n> app tool getmodeinfo\n@D6,0,0\n@D47,2263,2263\n@E\n")
    a = answers(t)
    assert release(a["sdk api l06"]) == 0x339E, a
    assert settings(a["app tool getmodeinfo"]) == {6: "0,0", 47: "2263,2263"}
    def ev(name, **f):
        if name == "myset_touch":
            mode = f.pop("mode")
            return {"event": name, "seq": 0, "args": {"what": f, "touch": {"mode": mode}}}
        if name == "myset_mode":
            return {"event": name, "args": {}}
        return {"event": name, "args": {"what": f}}
    good = [ev("myset_screen", kind="open", mode=16),
            ev("myset_touch", result="picked", code=42, cell=1, rows=4, mode=17), ev("myset_screen", kind="choice", mode=17),
            ev("myset_mode"),
            ev("myset_touch", result="elsewhere", code=42, cell=0, rows=0, mode=17), ev("myset_screen", kind="choice", mode=17),
            ev("myset_touch", result="picked", code=42, cell=3, rows=4, mode=19), ev("myset_screen", kind="choice", mode=19),
            ev("myset_mode"),
            ev("myset_touch", result="other_place", code=45, cell=0, rows=0, mode=19), ev("myset_screen", kind="open", mode=19),
            ev("myset_touch", result="other_place", code=45, cell=0, rows=0, mode=19), ev("myset_screen", kind="choice", mode=9),
            ev("myset_mode")]
    assert taps(good) == "", taps(good)
    assert "2 or more" in taps(good[:4] + good[9:])
    assert "stock choice" in taps(good[:9])
    wrong = list(good)
    wrong[2] = ev("myset_screen", kind="choice", mode=16)
    assert "not the choice of mode 17" in taps(wrong), taps(wrong)
    early = good[:5] + [ev("myset_mode")] + good[5:]
    assert "a mode change before" in taps(early), taps(early)
    assert "2 or more" in taps([]) and "stock choice" in taps([])
    def mode(dial, last):
        return {"event": "myset_mode", "args": {"mode": {"dial": dial, "last": last}}}

    def label(shown, m):
        return {"event": "myset_label", "seq": 0, "args": {"label": {"shown": shown, "mode": m}}}
    on_off = [label(1, 16), mode(53, 1), label(1, 16), mode(1, 53), label(0, 9)]
    assert labels(on_off) == "", labels(on_off)
    assert "the label shows Myset" in labels(on_off[:4] + [label(1, 16)])
    assert "after a Myset was left" in labels(on_off[:3])
    assert "while a Myset is on" in labels([mode(1, 53), label(0, 9)])
    assert "shows 1 mode 17" in labels([mode(53, 1), label(1, 17), mode(1, 53), label(0, 9)])
    assert "after a Myset was left" in labels([])
    def lrec(m, entry):
        return {"event": "myset_list", "seq": 0, "args": {"list": {"mode": m, "entry": entry, "current": 16, "rows": 4}}}

    pick = ev("myset_touch", result="picked", code=42, cell=2, rows=4, mode=18)
    flow_ok = [mode(1, 0), lrec(9, 6), pick, ev("myset_screen", kind="choice", mode=18), lrec(18, 3), mode(53 + 2, 1),
               lrec(18, 6), ev("myset_screen", kind="choice", mode=9), mode(1, 55), lrec(9, 6)]
    assert lists(flow_ok) == "", lists(flow_ok)
    assert "the list marks mode 16" in lists(flow_ok + [lrec(16, 6)])
    assert "while a Myset is on" in lists(flow_ok[:5] + flow_ok[7:])
    assert "no row picked" in lists([mode(1, 0), lrec(9, 3), pick] + flow_ok[3:])
    import tempfile

    def transcript(count, table):
        return "> sdk api l06\nAPI_MAINTENANCE_RELEASE 0x%X\n> app tool getmodeinfo\n%s@E\n" % (
            count, "".join("@D%d,%s\n" % kv for kv in table.items()))
    plan = {"run1": {"shutter": 1}, "run2": {"shutter": 2}, "run4": {"shutter": "pictures"}, "flow": {"settings": [9]}}
    with tempfile.TemporaryDirectory() as folder:
        def flow_of(before, after, runs):
            for name, text in (("before-flow.log", before), ("restore.log", after)):
                with open(os.path.join(folder, name), "w") as fh:
                    fh.write(text)
            return flow(folder, plan, ["run%d" % n for n in runs])
        same = {6: "0,0,0,0,0", 9: "1,1,1,1,0"}
        assert flow_of(transcript(10, same), transcript(13, {**same, 9: "2,2,2,2,0"}), [1, 2]) == ""
        assert "rose by 2, expected 3" in flow_of(transcript(10, same), transcript(12, same), [1, 2])
        assert "6 (0,0,0,0,0 -> 1,1,1,1,0)" in flow_of(transcript(10, same), transcript(11, {**same, 6: "1,1,1,1,0"}), [1])
        os.mkdir(os.path.join(folder, "run4"))
        for name, text in (("card-before.txt", ""), ("card-after.txt", "1 /DCIM/100OLYMP/P1010001.ORF\n1 /DCIM/100OLYMP/P1010002.JPG\n")):
            with open(os.path.join(folder, "run4", name), "w") as fh:
                fh.write(text)
        assert flow_of(transcript(10, same), transcript(13, same), [1, 4]) == "", "run 4 rises by its 2 pictures"
    gap = {"marker": "gap", "cpu": 1, "seq": 9, "lost": 4}
    run = [{"session": 2, "event": "boot", "args": {}}, {"session": 2, "event": "cmd_start", "args": {}}]
    assert log_events([gap, {"session": 1, "event": "boot", "args": {}}] + run) == ""
    assert "gap markers" in log_events(run[:1] + [gap] + run[1:])
    with open(os.path.join(HERE, "host", "restore.txt")) as fh:
        steps = fh.read().splitlines()
    writes = [i for i, t in enumerate(steps) if t.startswith("send app Set_")]
    checks = [i for i, t in enumerate(steps) if t.startswith("expect value:")]
    table = steps.index("send app tool getmodeinfo")
    assert writes and checks and writes[-1] < table < checks[0], "restore.txt: every write, the table, then the checks"
    with tempfile.TemporaryDirectory() as folder:
        def shoot(*names):
            """Write an LSS JPEG and the ORF on 31 December, then a JPEG per name on 1 January; return ABK's reason."""
            for f in os.listdir(folder):
                os.remove(os.path.join(folder, f))
            files = ["PC310001.JPG", "PC310002.ORF"] + ["P101%04d.JPG" % (i + 3) for i in range(len(names))]
            for f, name in zip(files[:1] + files[2:], ("LSS",) + names):
                exif = Image.Exif()
                exif[0x010E] = name
                Image.new("RGB", (8, 8)).save(os.path.join(folder, f), exif=exif)
            Image.new("RGB", (8, 8)).save(os.path.join(folder, files[1]), "PNG")
            with open(os.path.join(folder, "card-after.txt"), "w") as fh:
                fh.write("".join("1 /DCIM/100OLYMP/%s\n" % f for f in files))
            return abk(folder)
        assert shoot("OLYMPUS DIGITAL CAMERA", "Portra 400", "Velvia") == ""
        assert "found once" in shoot("OLYMPUS DIGITAL CAMERA", "Portra 400", "Portra 400")
        assert "2 JPEGs" in shoot("Portra 400", "Velvia")
    print("release_check selftest: ok")


def main(argv):
    """Print one verdict per criterion; return 1 when one fails."""
    if argv == ["--selftest"]:
        selftest()
        return 0
    if len(argv) == 2 and argv[0] in ("--tch", "--lbl", "--list"):
        cid = argv[0][2:].upper()
        why = {"TCH": tch, "LBL": lbl, "LIST": lst}[cid](argv[1])
        print("%-9s %s" % ("FAIL" if why else "PASS", cid))
        if why:
            print("  " + why)
        return 1 if why else 0
    if argv and argv[0] == "--flow" and len(argv) >= 2:
        with open(EXPECTED) as fh:
            want = json.load(fh)
        runs = [("run" + argv[i + 1]) if argv[i + 1].isdigit() else argv[i + 1]
                for i, a in enumerate(argv) if a == "--run"] or ["run1", "run2", "run3"] + (
                    ["run4"] if os.path.isdir(os.path.join(argv[1], "run4")) else [])
        why = flow(argv[1], want, runs)
        print("%-9s %s" % ("FAIL" if why else "PASS", "FLOW"))
        if why:
            print("  " + why)
        return 1 if why else 0
    if (len(argv), argv[:1]) in ((3, ["--regression"]), (2, ["--lss"])):
        with open(EXPECTED) as fh:
            want = json.load(fh)
        verdicts = regression(argv[1], argv[2], want) if len(argv) == 3 else regression(argv[1], None, want, "lss")
        for cid, why in verdicts:
            print("%-9s %s" % ("FAIL" if why else "PASS", cid))
            if why:
                print("  " + why)
        return 1 if any(why for _, why in verdicts) else 0
    if len(argv) == 2 and argv[0] == "--shots":
        with open(EXPECTED) as fh:
            part = json.load(fh)["shots"]
        run = argv[1]
        verdicts = [(cid, check()) for cid, check in (
            ("SHUT", lambda: shut(run, part["shutter"])), ("SETS", lambda: sets(run, part["settings"])),
            ("CARD", lambda: card(run, part)), ("LOG", lambda: log(run)))]
        for cid, why in verdicts:
            print("%-9s %s" % ("FAIL" if why else "PASS", cid))
            if why:
                print("  " + why)
        return 1 if any(why for _, why in verdicts) else 0
    if len(argv) == 2 and argv[0] == "--usb":
        why = usb(argv[1])
        print("%-9s %s" % ("FAIL" if why else "PASS", "USB"))
        if why:
            print("  " + why)
        return 1 if why else 0
    global RUNS
    if "--run" in argv:
        RUNS = [int(argv[i + 1]) for i, a in enumerate(argv) if a == "--run"]
        argv = [a for i, a in enumerate(argv) if a != "--run" and (i == 0 or argv[i - 1] != "--run")]
    if len(argv) != 2:
        sys.exit(__doc__)
    camera, lab = argv
    with open(EXPECTED) as fh:
        want = json.load(fh)
    def look():
        found = {desc for _, desc, _ in jpegs(os.path.join(camera, "run2"))}
        return "" if set(NAMES) <= found else "names missing: %s; found %s" % (sorted(set(NAMES) - found), sorted(found))

    def iso():
        shots = jpegs(os.path.join(camera, "run2"))
        ok = shots and all(i == 100 for _, _, i in shots)
        return "" if ok else "ISO of the run's JPEGs: %s" % ([(n, i) for n, _, i in shots] or "no JPEG")

    # (criterion, its run or 0 for every run, the check); a check runs only when its run is chosen (--run)
    checks = [
        ("HLP", 1, lambda: same(os.path.join(camera, "run1"), os.path.join(lab, "run1"), 6)),
        ("STK", 1, lambda: same(os.path.join(camera, "run1"), os.path.join(lab, "run1"), 7)),
        ("LOOK", 2, look),
        ("SHUT", 0, lambda: per_run(camera, lambda run, n: shut(run, want["run%d" % n]["shutter"]))),
        ("SETS", 0, lambda: per_run(camera, lambda run, n: sets(run, want["run%d" % n]["settings"], want.get("taps", {}).get("settings", ())))),
        ("CARD", 0, lambda: per_run(camera, lambda run, n: card(run, want["run%d" % n]))),
        ("LOG", 0, lambda: per_run(camera, lambda run, n: log(run))),
        ("RAW", 3, lambda: raw(os.path.join(camera, "run3"))),
    ]
    # ISO and ILOW belong to the ISO LOW builds, the only ones with a run 4
    if os.path.isdir(os.path.join(camera, "run4")):
        checks += [("ISO", 2, iso), ("ILOW", 4, lambda: ilow(os.path.join(camera, "run4")))]
    verdicts = [(cid, check()) for cid, run, check in checks if run == 0 or run in RUNS]
    for cid, why in verdicts:
        print("%-9s %s" % ("FAIL" if why else "PASS", cid))
        if why:
            print("  " + why)
    return 1 if any(why for _, why in verdicts) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
