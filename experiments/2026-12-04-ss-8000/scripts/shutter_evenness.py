"""Measure how even the shutter's exposure is across the frame, from RAW frames of one steady scene.

    uv run --with rawpy --with numpy --with matplotlib python shutter_evenness.py FRAMES_DIR OUT_DIR

FRAMES_DIR holds the ORF files of the camera runs of 2026-12-03/04 (docs/camera-log/2026-12-04-ss-8000.md): one
steady scene in M at f/1.8, sets at 1/1000, 1/2000, 1/4000 and 1/8000 s on two bodies. The frames are sorted by the
body's serial number and the shutter time in the EXIF. Per frame: the mean of one green plane above the black level,
per sensor row, over the centre half of the width. Per body and speed: the rows' mean over the set, divided by the
1/1000 s set's (this removes the scene and the lens), then by the nominal ratio. The result, in stops, is the
exposure error of that speed against 1/1000 s at each height of the picture.

Writes OUT_DIR/shutter-evenness.png and OUT_DIR/shutter-evenness.csv.
"""

import csv
import json
import subprocess
import sys
from pathlib import Path

import matplotlib
import numpy as np
import rawpy

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BANDS = 16
SPEEDS = (2000, 4000, 8000)
COLOURS = {2000: "#86b6ef", 4000: "#2a78d6", 8000: "#0d366b"}  # one hue, light to dark = slower to faster
INK, MUTED, GRID, SURFACE = "#1f1f1e", "#6b6b68", "#e4e3df", "#fcfcfb"
# The first body's four-speed run only (the earlier sets on that card have no 1/1000 s frames).
RUNS = {"BGC508243": ("PC030032", "PC030078"), "BG5512246": ("PC040079", "PC040137")}


def profiles(frames_dir):
    """Row profile per (serial, speed): mean over the set of the green plane above black, in BANDS bands."""
    files = sorted(str(p) for p in Path(frames_dir).glob("*.ORF"))
    meta = json.loads(subprocess.run(
        ["exiftool", "-j", "-n", "-SerialNumber", "-ExposureTime", "-FNumber", *files],
        capture_output=True, text=True, check=True).stdout)
    sets = {}
    for m in meta:
        serial, stem = str(m.get("SerialNumber")).strip(), Path(m["SourceFile"]).stem
        if serial not in RUNS or not RUNS[serial][0] <= stem <= RUNS[serial][1]:
            continue
        with rawpy.imread(m["SourceFile"]) as raw:
            green = raw.raw_image_visible[0::2, 1::2].astype(float) - np.mean(raw.black_level_per_channel)
        width = green.shape[1]
        rows = green[:, width // 4: 3 * width // 4].mean(axis=1)
        step = len(rows) // BANDS
        sets.setdefault((serial, round(1 / m["ExposureTime"])), []).append(
            [rows[i * step:(i + 1) * step].mean() for i in range(BANDS)])
    return {k: (np.mean(v, axis=0), len(v)) for k, v in sets.items()}


def main():
    frames_dir, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    prof = profiles(frames_dir)
    x = (np.arange(BANDS) + 0.5) * 100 / BANDS
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.2), sharey=True, facecolor=SURFACE)
    rows_out = []
    for ax, (serial, title) in zip(axes, (("BGC508243", "Body 1 (serial BGC5…), ISO 200"),
                                          ("BG5512246", "Body 2 (serial BG55…), ISO 1600"))):
        ref, n_ref = prof[(serial, 1000)]
        ax.set_facecolor(SURFACE)
        ax.axhspan(-1 / 3, 1 / 3, color="#eeeeea", zorder=0)
        ax.axhline(0, color=MUTED, lw=1, zorder=1)
        ax.text(1, 0.05, "nominal", color=MUTED, fontsize=9, va="bottom")
        for speed in SPEEDS:
            p, n = prof[(serial, speed)]
            err = np.log2((p / ref) / (1000 / speed))
            # body 1: the scene changed in the top eighth between the two passes, so that part is left out
            keep = x > 12.5 if serial == "BGC508243" else np.ones(BANDS, bool)
            ax.plot(x[keep], err[keep], color=COLOURS[speed], lw=2, solid_capstyle="round", zorder=3)
            ax.text(101.5, err[-1], f"1/{speed} s", color=INK, fontsize=10, va="center")
            for xi, e, k in zip(x, err, keep):
                rows_out.append([serial, speed, n, f"{xi:.1f}", f"{e:.3f}" if k else ""])
        ax.set_title(title, loc="left", color=INK, fontsize=11)
        ax.set_xlim(0, 100)
        ax.set_xticks([0, 25, 50, 75, 100])
        ax.set_xticklabels(["top", "25 %", "50 %", "75 %", "bottom"], color=MUTED)
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.tick_params(colors=MUTED, length=0)
        for side in ax.spines.values():
            side.set_visible(False)
        ax.set_xlabel("Height in the picture", color=MUTED)
    axes[0].set_ylabel("Exposure against the set speed (stops)", color=MUTED)
    axes[0].text(99, 0.30, "within 1/3 stop", color=MUTED, fontsize=9, ha="right", va="top")
    fig.suptitle("E-PM2 shutter: the faster the speed, the darker and less even the frame",
                 x=0.06, ha="left", color=INK, fontsize=13, fontweight="bold")
    fig.text(0.06, 0.008, "Each line: the mean of 9 to 16 RAW frames of one steady scene, divided by the 1/1000 s "
             "frames of the same body.\n1/8000 s is the candidate build ss-8000; the other speeds are stock.",
             color=MUTED, fontsize=8.5)
    fig.subplots_adjust(left=0.06, right=0.93, top=0.86, bottom=0.17, wspace=0.16)
    fig.savefig(out / "shutter-evenness.png", dpi=160, facecolor=SURFACE)
    with open(out / "shutter-evenness.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["serial", "speed", "frames", "height_percent", "error_stops_against_1_1000"])
        w.writerows(rows_out)
    for (serial, speed), (p, n) in sorted(prof.items()):
        print(serial, f"1/{speed}", "frames", n, "mean above black %.1f" % p.mean())


if __name__ == "__main__":
    main()
