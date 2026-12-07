#!/usr/bin/env python3
"""Report the RAW files of an ISO LOW camera run beside what the Debug Log recorded for them.

    uv run epm2mod log /path/to/EPM2LOG.BIN --json > /path/to/log.json
    uv run --group research python experiments/2026-12-04-iso-low/scripts/analyse_iso_frames.py \
        /path/to/folder-with-ORF-files /path/to/log.json

Research code for the build iso-low-2 (NOTES.md section 9). Needs exiftool and rawpy. No notes are needed:
  * each ORF: EXIF ISO, shutter speed, aperture, GainControl, the maker note's SensorCalibration, the mean of the
    green RAW values above the black level, and the fraction of green values at the clip level;
  * the log's captured frames (read_iso_log.frames) are matched to the ORF files by order: the files sorted by
    EXIF time, the log's frames in the log's order, and the shift between the two lists that makes the most ISO
    values agree. Two log frames less than 1.5 s apart with equal values count as one photo (RAW and JPEG);
  * each two photos in a row with different ISO: how much brighter the RAW is in stops, how much more exposure
    it had (shutter speed and aperture), and the rest, which is the difference in gain. For two photos with the same
    shutter speed and aperture the rest is the whole ratio.
Self-check of the matching: `analyse_iso_frames.py --selftest`.
"""
import json
import math
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import read_iso_log  # noqa: E402

CLIP_MARGIN = 16                 # a green value within this of the file's white level counts as clipped


def exif(folder):
    """The EXIF fields of every ORF in the folder, sorted by time and name."""
    names = sorted(os.path.join(folder, n) for n in os.listdir(folder) if n.lower().endswith(".orf") and not n.startswith("."))
    if not names:
        raise SystemExit("no ORF file in %s" % folder)
    out = json.loads(subprocess.run(["exiftool", "-j", "-n", "-ISO", "-ExposureTime", "-FNumber", "-GainControl",
                                     "-SensorCalibration", "-DateTimeOriginal", "-ExposureProgram", *names],
                                    check=True, capture_output=True, text=True).stdout)
    return sorted(out, key=lambda r: (r.get("DateTimeOriginal", ""), r["SourceFile"]))


def raw_stats(path):
    """(mean of green above black, fraction of green values at the clip level, white level) of an ORF."""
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
        mean /= green.sum()
        white = int(raw.white_level)
        return mean, float((img[green] >= white - CLIP_MARGIN).mean()), white


def photos(log_frames):
    """The captured frames of the log as photos: a frame that repeats the one before within 1.5 s is the same photo."""
    out = []
    for f in log_frames:
        if f["kind"] != "captured":
            continue
        same = out and out[-1]["session"] == f["session"] and f["time_s"] - out[-1]["time_s"] < 1.5 and \
            all(out[-1].get(k) == f.get(k) for k in ("iso", "sensor", "offset_stops", "digital", "cls"))
        if same:
            out[-1]["time_s"] = f["time_s"]
        else:
            out.append(dict(f))
    return out


def match(file_isos, log_isos):
    """The shift s for which file i is the log's photo i + s, with the most equal ISO values, and that count."""
    best = (-1, 0)
    for s in range(-len(file_isos) + 1, len(log_isos)):
        n = sum(1 for i, v in enumerate(file_isos) if 0 <= i + s < len(log_isos) and log_isos[i + s] == v)
        if n > best[0] or (n == best[0] and abs(len(log_isos) - len(file_isos) - s) < abs(len(log_isos) - len(file_isos) - best[1])):
            best = (n, s)
    return best[1], best[0]


def shown(iso):
    return "LOW" if iso == 100 else str(iso)


def selftest():
    assert match([200, 100, 250], [800, 200, 100, 250]) == (1, 3)
    assert match([200, 100], [200, 100]) == (0, 2) and match([100, 200, 400], [200, 400]) == (-1, 2)
    two = [{"kind": "captured", "session": 1, "time_s": 5.0, "iso": "LOW", "sensor": 1280, "offset_stops": 0.0,
            "digital": 1.0, "cls": 0}]
    two.append(dict(two[0], time_s=5.4))
    two.append(dict(two[0], time_s=9.0))
    two.append(dict(two[0], kind="RAW Data Edit, preview", time_s=20.0))
    assert len(photos(two)) == 2
    print("selftest: pass")


def main(argv):
    if argv == ["--selftest"]:
        return selftest()
    if len(argv) != 2:
        print(__doc__)
        return 2
    files = exif(argv[0])
    log = photos(read_iso_log.frames(json.load(open(argv[1]))))
    shift, agree = match([shown(r.get("ISO")) for r in files], [p["iso"] for p in log])
    print("%d ORF files, %d photos in the log; file 1 is the log's photo %d; the ISO agrees for %d of the %d files"
          % (len(files), len(log), shift + 1, agree, len(files)))
    rows = []
    for i, r in enumerate(files):
        mean, clipped, white = raw_stats(r["SourceFile"])
        p = log[i + shift] if 0 <= i + shift < len(log) else None
        t, n = r["ExposureTime"], r["FNumber"]
        rows.append(dict(r, mean=mean, log=p, ev=math.log2(t / (n * n))))
        text = "%-14s %s  ISO %-5s %s s f/%s  GainControl %s  SensorCalibration %s  green mean %.1f  clipped %.4f %% (white %d)" % (
            os.path.basename(r["SourceFile"]), r.get("DateTimeOriginal", "?"), shown(r.get("ISO")),
            ("1/%.0f" % (1 / t) if t < 1 else "%.1f" % t), n, r.get("GainControl"), r.get("SensorCalibration"), mean,
            100 * clipped, white)
        if p is None:
            text += "\n    log: no photo for this file"
        else:
            flag = "" if p["iso"] == shown(r.get("ISO")) else "  THE ISO DIFFERS FROM THE FILE'S: the matching is in doubt"
            text += "\n    log: ISO %s, sensor gain %s (ISO value 0x%04X), offset %.2f stop, digital gain %.2f, tone flag %s, class %s, body headroom %.2f stop%s" % (
                p["iso"], p["row"], p["sensor"], p["offset_stops"], p["digital"], p.get("tone", "?"), p.get("cls", "?"),
                p.get("headroom_stops", float("nan")), flag)
        print(text)
    print("\nPhotos in a row with different ISO (the second against the first):")
    for a, b in zip(rows, rows[1:]):
        if a.get("ISO") == b.get("ISO"):
            continue
        raw, exposure = math.log2(b["mean"] / a["mean"]), b["ev"] - a["ev"]
        same = a["ExposureTime"] == b["ExposureTime"] and a["FNumber"] == b["FNumber"]
        text = "%s (ISO %s) -> %s (ISO %s): RAW %+.2f stop, exposure %+.2f stop%s, rest (gain) %+.2f stop" % (
            os.path.basename(a["SourceFile"]), shown(a.get("ISO")), os.path.basename(b["SourceFile"]), shown(b.get("ISO")),
            raw, exposure, " (the same shutter speed and aperture)" if same else "", raw - exposure)
        if a["log"] and b["log"]:
            text += "; log: offset %.2f -> %.2f stop, %s -> %s" % (a["log"]["offset_stops"], b["log"]["offset_stops"],
                                                                   a["log"]["row"], b["log"]["row"])
        print("  " + text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
