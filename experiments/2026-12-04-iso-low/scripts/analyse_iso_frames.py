#!/usr/bin/env python3
"""Say in plain words what the photos of an ISO LOW camera run show, without notes.

    uv run epm2mod log /path/to/EPM2LOG.BIN --json > /path/to/log.json
    uv run --group research python experiments/2026-12-04-iso-low/scripts/analyse_iso_frames.py \
        /path/to/folder-with-photos [/path/to/log.json]

Research code for the build iso-low-4 (NOTES.md section 12; it also reads the runs of iso-low-2 and iso-low-3).
Needs exiftool, rawpy and Pillow. The last part, VERDICTS, is what the pin needs, one line each: no hang (every
photo has its ORF and its JPEG, the size of each burst), the RAW gain of LOW against ISO 200 in M (+0.33 stop is
the 2013 design), the JPEG brightness and the exposure of LOW against ISO 200 in A, the clipped fraction with a lamp,
the tags, RAW Data Edit, the movie file, and from the log: ISO Auto, movie mode, the power cycle, the playback text.
  * Sets. The ORF files are sorted by time and name. Files in a row with the same ISO, shutter speed, aperture and
    mode are one set (a burst, or photos one by one). A set's value is the median of its frames, so one frame that
    caught the lamps' flicker does not move it; the spread of the frames is printed, and a set with more than 5 %
    is marked.
  * RAW at equal exposure. Each set is compared with the nearest ISO 200 set (in time, at most 15 minutes away)
    that has the same shutter speed and aperture: the ratio of the green RAW means above black, in stops. This is
    the sensor gain against ISO 200's. It works for a run shot in M only.
  * A mode. Each LOW set in A is compared with the nearest ISO 200 set in A at the same aperture: the shutter
    speed, the RAW ratio and the JPEG ratio (the mean of the linear green values of each file's JPEG).
  * Highlights. For the same pairs, when one of the two has clipped RAW values: the clipped fraction of each.
  * Tags, per ISO: EXIF GainControl, SensorCalibration's second number, and the sensor ISO value that the file
    carries (maker note FocusInfo 0x0201, first number).
  * The log, when given: its frames are aligned with the files by their ISO order (lost records leave holes, not
    a shift), and the sensor ISO value of each frame is compared with the file's.
A JPEG without an ORF of the same number is listed as developed in the camera (RAW Data Edit).
Self-check: `analyse_iso_frames.py --selftest`.
"""
import difflib
import json
import math
import os
import statistics
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import read_iso_log  # noqa: E402

CLIP_MARGIN = 16                 # a green value within this of the file's white level counts as clipped
NEAR_S = 900                     # two sets are compared when they are at most this many seconds apart
MODES = {1: "M", 2: "P", 3: "A", 4: "S"}
TAGS = ["-ISO", "-ExposureTime", "-FNumber", "-GainControl", "-SensorCalibration", "-DateTimeOriginal",
        "-ExposureProgram", "-SerialNumber", "-Olympus_FocusInfo_0x0201"]


def exif(folder):
    """The EXIF fields of every ORF and JPG in the folder: (ORF records sorted by time and name, {stem: JPG record})."""
    names = sorted(os.path.join(folder, n) for n in os.listdir(folder)
                   if n.lower().endswith((".orf", ".jpg")) and not n.startswith("."))
    if not names:
        raise SystemExit("no ORF or JPG file in %s" % folder)
    out = json.loads(subprocess.run(["exiftool", "-j", "-n", "-U", *TAGS, *names], check=True, capture_output=True,
                                    text=True).stdout)
    stem = lambda r: os.path.splitext(os.path.basename(r["SourceFile"]))[0].upper()  # noqa: E731
    raws = sorted((r for r in out if r["SourceFile"].lower().endswith(".orf")),
                  key=lambda r: (r.get("DateTimeOriginal", ""), r["SourceFile"]))
    return raws, {stem(r): r for r in out if r["SourceFile"].lower().endswith(".jpg")}, stem


def seconds(r):
    """The EXIF time of a record as seconds of the day plus the day (enough to order one run)."""
    t = str(r.get("DateTimeOriginal", "0:0:0 0:0:0")).replace(" ", ":").split(":")
    return int(t[2]) * 86400 + int(t[3]) * 3600 + int(t[4]) * 60 + int(t[5])


def raw_stats(path):
    """(mean of green above black, fraction of green values at the clip level) of an ORF."""
    import numpy as np
    import rawpy
    with rawpy.imread(path) as raw:
        img, colors = raw.raw_image_visible.astype(np.int64), raw.raw_colors_visible
        desc = raw.color_desc.decode()
        green = np.zeros(img.shape, bool)
        mean = 0.0
        for c in range(4):
            if desc[c] == "G":
                m = colors == c
                green |= m
                mean += float((img[m] - raw.black_level_per_channel[c]).mean()) * m.sum()
        return mean / green.sum(), float((img[green] >= int(raw.white_level) - CLIP_MARGIN).mean())


def jpeg_stats(path):
    """(mean of the linear green values, 0 to 1; fraction of green values of 250 or more) of a JPEG."""
    import numpy as np
    from PIL import Image
    with Image.open(path) as im:
        im.draft("RGB", (im.width // 4, im.height // 4))     # a quarter of the size is enough for a mean
        g = np.asarray(im.convert("RGB"))[:, :, 1].astype(np.float64) / 255
    lin = np.where(g <= 0.04045, g / 12.92, ((g + 0.055) / 1.055) ** 2.4)
    return float(lin.mean()), float((g >= 250 / 255).mean())


def shown(iso):
    return "LOW" if iso == 100 else str(iso)


def exposure_name(r):
    t = r["ExposureTime"]
    return "%s s f/%s" % ("1/%.0f" % (1 / t) if t < 1 else "%.1f" % t, r["FNumber"])


def make_sets(frames):
    """Group frames in a row with the same ISO, shutter speed, aperture and mode."""
    sets = []
    for f in frames:
        key = (f.get("ISO"), f["ExposureTime"], f["FNumber"], f.get("ExposureProgram"))
        if sets and sets[-1]["key"] == key and f["t"] - sets[-1]["frames"][-1]["t"] <= NEAR_S:
            sets[-1]["frames"].append(f)
        else:
            sets.append({"key": key, "frames": [f]})
    for n, s in enumerate(sets, 1):
        fr, means = s["frames"], [f["mean"] for f in s["frames"]]
        jp = [f["jpeg"][0] for f in fr if f.get("jpeg")]
        s.update(n=n, iso=key_iso(s), time=fr[0]["ExposureTime"], fno=fr[0]["FNumber"], t=fr[0]["t"],
                 mode=MODES.get(fr[0].get("ExposureProgram"), "?"), mean=statistics.median(means),
                 spread=(max(means) - min(means)) / statistics.median(means) if statistics.median(means) else 0.0,
                 clipped=statistics.median(f["clipped"] for f in fr), jpeg=statistics.median(jp) if jp else None,
                 jclip=statistics.median(f["jpeg"][1] for f in fr if f.get("jpeg")) if jp else None,
                 ev=math.log2(fr[0]["ExposureTime"] / fr[0]["FNumber"] ** 2))
    return sets


def key_iso(s):
    return s["key"][0]


def nearest(s, sets, test):
    """The set nearest to s in the order of the sets (at most NEAR_S away in time) for which test(other) holds, or
    None. Of two sets equally near, the one before s: the sheet takes ISO 200 first on each scene in A."""
    found = [o for o in sets if o is not s and test(o) and abs(o["t"] - s["t"]) <= NEAR_S]
    return min(found, key=lambda o: (abs(o["n"] - s["n"]), o["n"] > s["n"])) if found else None


def gain_verdict(iso, stops):
    """What a RAW ratio against ISO 200 at equal exposure means, in words."""
    stock = math.log2(iso / 200) if iso > 200 else None
    if iso == 100:
        if abs(stops - 0.33) <= 0.05:
            return "as expected: LOW has a third of a stop MORE sensor gain than ISO 200 (the 2013 design, E-P5 and E-PL6)"
        if abs(stops) <= 0.03:
            return "NOT the 2013 design: LOW has ISO 200's sensor gain"
        return "NOT as expected: LOW's sensor gain is neither a third of a stop over ISO 200's nor equal to it"
    if abs(stops - stock) <= 0.05:
        return "the stock gain step (%+.2f stop is ISO %d against 200)" % (stock, iso)
    return "NOT the stock gain step of %+.2f stop" % stock


def align(file_isos, log_isos):
    """{file index: log index} for the longest common order of the two ISO lists."""
    out = {}
    for a, b, n in difflib.SequenceMatcher(None, file_isos, log_isos, autojunk=False).get_matching_blocks():
        for k in range(n):
            out[a + k] = b + k
    return out


def report(frames, loose, log_frames, more=()):
    """Print the report for the frames (each with ISO, exposure, mean, clipped, jpeg) and return the verdict lines."""
    sets = make_sets([f for f in frames if not f.get("unreadable")])
    alone = [f["name"] for f in frames if not f.get("jpeg")]
    bad = [f["name"] for f in frames if f.get("unreadable")]
    frames = [f for f in frames if not f.get("unreadable")]
    sizes = ", ".join("%d x ISO %s (%s)" % (len(s["frames"]), shown(s["iso"]), s["mode"]) for s in sets)
    if bad:
        verdicts = ["Files: BROKEN ORF (%s): the camera did not finish writing, a hang or a pulled battery" % ", ".join(bad)]
    elif alone:
        verdicts = ["Files: %d of %d ORF files have NO JPEG (%s): a hang before the JPEG was written, or the image "
                    "quality was RAW only. Sets: %s" % (len(alone), len(frames), ", ".join(alone[:6]), sizes)]
    else:
        verdicts = ["Files: no hang seen: each of the %d photos has its ORF and its JPEG. Sets: %s" % (len(frames), sizes)]
    serials = sorted({str(f.get("SerialNumber", "?")) for f in frames})
    print("%d ORF files (%d with a JPEG) in %d sets; body serial %s" % (
        len(frames), sum(1 for f in frames if f.get("jpeg")), len(sets), ", ".join(serials)))
    print("\nSets (median of the frames; spread = highest less lowest frame):")
    for s in sets:
        print("  set %2d  %s..%s  %2d frames  %s  ISO %-5s %-14s RAW green %7.1f  spread %4.1f %%%s  clipped %.3f %%%s" % (
            s["n"], s["frames"][0]["name"], s["frames"][-1]["name"][-8:], len(s["frames"]), s["mode"], shown(s["iso"]),
            exposure_name(s["frames"][0]), s["mean"], 100 * s["spread"], " UNSTEADY LIGHT" if s["spread"] > 0.05 else "",
            100 * s["clipped"], "  JPEG %.4f" % s["jpeg"] if s["jpeg"] is not None else ""))

    print("\n1. RAW at equal exposure, against the nearest ISO 200 set with the same shutter speed and aperture:")
    lows, n = [], 0
    for s in sets:
        if s["iso"] == 200:
            continue
        ref = nearest(s, sets, lambda o: o["iso"] == 200 and (o["time"], o["fno"]) == (s["time"], s["fno"]))
        if not ref:
            continue
        n += 1
        stops = math.log2(s["mean"] / ref["mean"])
        print("  set %d (ISO %s, %s, %s) against set %d: RAW %+.2f stop: %s" % (
            s["n"], shown(s["iso"]), s["mode"], exposure_name(s["frames"][0]), ref["n"], stops,
            gain_verdict(s["iso"], stops)))
        if s["iso"] == 100:
            lows.append(stops)
    if not n:
        print("  no two sets with one exposure and different ISO: this needs LOW and 200 in M at one shutter speed "
              "and aperture")
    if lows:
        verdicts.append("RAW, LOW over ISO 200 at equal exposure: %s stop (%d pair%s): %s" % (
            ", ".join("%+.2f" % v for v in lows), len(lows), "s" if len(lows) > 1 else "",
            gain_verdict(100, statistics.median(lows))))
    else:
        verdicts.append("RAW, LOW over ISO 200 at equal exposure: NOT MEASURED (no LOW and 200 sets with one "
                        "shutter speed and aperture)")

    print("\n2. The camera's own exposure (A, P or S): LOW against the nearest ISO 200 set at the same aperture:")
    pairs = []
    for s in sets:
        if s["iso"] != 100 or s["mode"] == "M":
            continue
        ref = nearest(s, sets, lambda o: o["iso"] == 200 and o["mode"] == s["mode"] and o["fno"] == s["fno"])
        if ref:
            pairs.append((s, ref))
    jratios = []
    for s, ref in pairs:
        text = "  set %d (LOW, %s) against set %d (200, %s): exposure %+.2f stop, RAW %+.2f stop" % (
            s["n"], exposure_name(s["frames"][0]), ref["n"], exposure_name(ref["frames"][0]), s["ev"] - ref["ev"],
            math.log2(s["mean"] / ref["mean"]))
        if s["jpeg"] and ref["jpeg"]:
            j = math.log2(s["jpeg"] / ref["jpeg"])
            text += ", JPEG %+.2f stop" % j
            if s["clipped"] < 0.001 and ref["clipped"] < 0.001:
                jratios.append(j)
            else:
                text += " (not counted: clipped highlights)"
        print(text)
    if not pairs:
        print("  no LOW set and ISO 200 set in one automatic mode at one aperture")
        verdicts.append("JPEG, LOW against ISO 200 in A: NOT MEASURED (no such pair)")
    elif not jratios:
        verdicts.append("JPEG, LOW against ISO 200 in A: NOT MEASURED (no JPEG files, or only clipped scenes: set "
                        "the image quality to RAW+JPEG)")
    else:
        j = statistics.median(jratios)
        verdicts.append("JPEG, LOW against ISO 200 in A: %+.2f stop: %s" % (
            j, "as bright as ISO 200's" if abs(j) <= 0.12 else "NOT as bright as ISO 200's (%s)" % (
                "darker" if j < 0 else "brighter")))
    if pairs:
        ev = statistics.median(s["ev"] - ref["ev"] for s, ref in pairs)
        verdicts.append("Exposure, LOW against ISO 200 in A: %+.2f stop: %s" % (
            ev, "one stop more light, as LOW must meter" if abs(ev - 1) <= 0.34 else "NOT one stop more"))

    print("\n3. Highlights (pairs of 1 and 2 where one set has clipped RAW values):")
    lamp = [(s, ref) for s, ref in pairs if max(s["clipped"], ref["clipped"]) >= 0.0001]
    for s, ref in lamp:
        text = "  set %d (LOW) RAW clipped %.3f %% against set %d (ISO 200) %.3f %%" % (
            s["n"], 100 * s["clipped"], ref["n"], 100 * ref["clipped"])
        if s["jclip"] is not None and ref["jclip"] is not None:
            text += "; JPEG at 250 or more: %.3f %% against %.3f %%" % (100 * s["jclip"], 100 * ref["jclip"])
        print(text)
        verdicts.append("Highlights with a lamp in A: the RAW has %.3f %% clipped at LOW and %.3f %% at ISO 200 "
                        "(LOW gets one stop more light and a third of a stop more gain: 1.33 stop less RAW "
                        "highlight room)" % (100 * s["clipped"], 100 * ref["clipped"]))
    if not lamp:
        print("  none")
        verdicts.append("Highlights with a lamp in A: NOT MEASURED (no LOW and 200 pair in A with clipped values)")

    print("\n4. Tags per ISO (files): GainControl | SensorCalibration, second number | sensor ISO value of the file")
    by = {}
    for f in frames:
        cal = str(f.get("SensorCalibration", "? ?")).split()[-1]
        by.setdefault(f.get("ISO"), {}).setdefault((f.get("GainControl"), cal, f["sensor_tag"]), []).append(f)
    tag_bad = []
    for iso_n in sorted(by):
        for (gc, cal, sensor), fr in by[iso_n].items():
            want_gc = 0 if iso_n <= 100 else 1 if iso_n <= 200 else 2     # as iso-low-2 and the E-P5 write it
            want_cal = 256 if iso_n >= 200 else None
            notes = []
            if gc != want_gc:
                notes.append("GainControl is not %d" % want_gc)
            if want_cal and cal != str(want_cal):
                notes.append("SensorCalibration is not %d" % want_cal)
            if iso_n == 100:
                notes.append({"646": "SensorCalibration says 1.33 stop (646 / 256), the 2013 design's number of LOW",
                              }.get(cal, "SensorCalibration says %.2f stop" % math.log2(int(cal) / 256)
                                    if cal.isdigit() else "no SensorCalibration"))
            print("  ISO %-5s %3d files: GainControl %s | %s | %s%s" % (
                shown(iso_n), len(fr), gc, cal, "0x%04X" % sensor if sensor is not None else "?",
                "  <- " + "; ".join(notes) if notes else ""))
            tag_bad += [n for n in notes if " is not " in n]
    low_cal = sorted({k[1] for k in by.get(100, {})})
    low_sensor = sorted({k[2] for k in by.get(100, {}) if k[2] is not None})
    s200 = sorted({k[2] for k in by.get(200, {}) if k[2] is not None})
    if low_cal:
        verdicts.append("Tags at LOW: SensorCalibration %s (646 expected), GainControl %s (0 expected), sensor ISO "
                        "value %s (0x0500 expected) against ISO 200's %s (0x04AB expected)" % (
                            "/".join(low_cal), "/".join(str(k[0]) for k in by[100]),
                            "/".join("0x%04X" % v for v in low_sensor) or "?", "/".join("0x%04X" % v for v in s200) or "?"))
    verdicts.append("Tags at ISO 200 and above: %s" % (
        "as expected (GainControl 1 at ISO 200 and 2 above, which is what the E-P5 writes and differs from the stock "
        "E-PM2's 0, 1, 2; SensorCalibration 256)" if not tag_bad else "NOT as expected: " + "; ".join(sorted(set(tag_bad)))))

    for r in loose:
        mean = jpeg_stats(r["SourceFile"])[0]
        src = [f for f in frames if f.get("jpeg") and (f.get("DateTimeOriginal"), f.get("ISO"), f["ExposureTime"]) ==
               (r.get("DateTimeOriginal"), r.get("ISO"), r["ExposureTime"])]
        text = "JPEG without an ORF (developed in the camera): %s ISO %s %s" % (
            os.path.basename(r["SourceFile"]), shown(r.get("ISO")), exposure_name(r))
        if src:
            j = math.log2(mean / src[0]["jpeg"][0])
            text += ": %+.2f stop against the camera's JPEG of %s" % (j, src[0]["name"])
            verdicts.append("RAW Data Edit of %s (ISO %s): its JPEG is %+.2f stop against the camera's own: %s" % (
                src[0]["name"], shown(r.get("ISO")), j, "equal" if abs(j) <= 0.12 else "NOT equal"))
        else:
            text += ", linear green mean %.4f; no photo with its time, ISO and shutter speed" % mean
        print("\n" + text)

    if log_frames is not None:
        pos = align([shown(f.get("ISO")) for f in frames], [p["iso"] for p in log_frames])
        agree = sum(1 for i, j in pos.items() if frames[i]["sensor_tag"] == log_frames[j]["sensor"])
        print("\n5. The log: %d captured frames; %d of the %d files have a frame in the log's order (the others were "
              "lost from the ring or shot with Debug Log Off); the sensor ISO value agrees for %d of them" % (
                  len(log_frames), len(pos), len(frames), agree))
        seen = {}
        for i, j in sorted(pos.items()):
            p = log_frames[j]
            seen.setdefault((shown(frames[i].get("ISO")), p["sensor"], p["digital"], p.get("tone"), p.get("cls"),
                             p.get("f")), []).append(i)
        for (iso_s, sensor, digital, tone, cls, f), idx in seen.items():
            print("  ISO %-5s %3d frames: sensor ISO value 0x%04X, digital gain %.2f, tone flag %s, class %s, f %s" % (
                iso_s, len(idx), sensor, digital, tone, cls, f))
        verdicts.append("Log: %d of %d files have their frame; sensor ISO value of file and log agree for %d" % (
            len(pos), len(frames), agree))

    if not loose:
        verdicts.append("RAW Data Edit: NOT MEASURED (no JPEG without an ORF of its number in the folder)")
    verdicts += list(more)
    print("\nVERDICTS")
    for v in verdicts:
        print("  " + v)
    return verdicts


def selftest():
    assert align(["LOW", "LOW", "200", "200", "250"], ["LOW", "200", "200", "250"]) == {1: 0, 2: 1, 3: 2, 4: 3} or \
        align(["LOW", "LOW", "200", "200", "250"], ["LOW", "200", "200", "250"]) == {0: 0, 2: 1, 3: 2, 4: 3}
    assert gain_verdict(100, 0.01).startswith("NOT") and gain_verdict(100, 0.33).startswith("as expected")
    assert gain_verdict(250, 0.34).startswith("the stock") and gain_verdict(400, 0.6).startswith("NOT")

    def frame(i, iso, t, fno, mode, mean, clip=0.0, jpeg=None):
        return dict(name="P%07d.ORF" % i, ISO=iso, ExposureTime=t, FNumber=fno, ExposureProgram=mode, mean=mean,
                    clipped=clip, jpeg=jpeg, t=10 * i, GainControl=0 if iso <= 100 else 1, sensor_tag=0x04AB,
                    SensorCalibration="4000 %d" % (646 if iso == 100 else 256), SerialNumber="X")
    fr = [frame(i, 100, 1 / 60, 5, 1, 605 + i) for i in range(5)] + [frame(i, 200, 1 / 60, 5, 1, 481) for i in range(5, 9)]
    fr += [frame(9, 200, 1 / 60, 8, 3, 300, 0.0, (0.2, 0.0)), frame(10, 100, 1 / 30, 8, 3, 600, 0.0, (0.2, 0.0))]
    fr += [frame(11, 200, 1 / 60, 22, 3, 300, 0.01, (0.2, 0.01)), frame(12, 100, 1 / 30, 22, 3, 600, 0.03, (0.2, 0.02))]
    v = report(fr, [], None)
    assert v[0].startswith("Files: 9 of 13 ORF files have NO JPEG"), v[0]
    assert v[1].startswith("RAW, LOW over ISO 200 at equal exposure: +0.34 stop (1 pair): as expected"), v[1]
    assert v[2].startswith("JPEG, LOW against ISO 200 in A: +0.00 stop: as bright"), v[2]
    assert v[3].startswith("Exposure, LOW against ISO 200 in A: +1.00 stop: one stop more"), v[3]
    assert v[4].startswith("Highlights with a lamp in A: the RAW has 3.000 % clipped at LOW and 1.000 %"), v[4]
    assert v[6].startswith("Tags at ISO 200 and above: as expected"), v[6]
    for f in fr:
        f["jpeg"] = f["jpeg"] or (0.2, 0.0)
    assert report(fr, [], None)[0].startswith("Files: no hang seen: each of the 13 photos"), "files"
    print("selftest: pass")


def main(argv):
    if argv == ["--selftest"]:
        return selftest()
    if len(argv) not in (1, 2) or argv[0].startswith("-"):
        print(__doc__)
        return 2
    raws, jpegs, stem = exif(argv[0])
    frames = []
    for r in raws:
        j = jpegs.pop(stem(r), None)
        try:
            mean, clipped = raw_stats(r["SourceFile"])
        except Exception:  # noqa: BLE001  a file the camera did not finish
            frames.append(dict(r, name=os.path.basename(r["SourceFile"]), unreadable=True, jpeg=j))
            continue
        tag = str(r.get("Olympus_FocusInfo_0x0201", "")).split()
        frames.append(dict(r, name=os.path.basename(r["SourceFile"]), mean=mean, clipped=clipped, t=seconds(r),
                           jpeg=jpeg_stats(j["SourceFile"]) if j else None,
                           sensor_tag=int(tag[0]) if tag and tag[0].isdigit() else None))
    doc = json.load(open(argv[1])) if len(argv) == 2 else None
    movies = sorted(n for n in os.listdir(argv[0]) if n.lower().endswith((".mov", ".avi")) and not n.startswith("."))
    more = ["Movie file: %s" % (", ".join(movies) if movies else "NONE in the folder")]
    more += read_iso_log.verdicts(doc) if doc else ["Log: NOT GIVEN (ISO Auto, movie mode, the power cycle and the "
                                                    "playback text are read from it)"]
    report(frames, sorted(jpegs.values(), key=lambda r: r["SourceFile"]), read_iso_log.frames(doc) if doc else None, more)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
