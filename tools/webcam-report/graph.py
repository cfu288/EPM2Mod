# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib==3.10.0"]
# ///
"""Draw one PNG from a webcam run's report: does the camera stay below its heat warning for the whole run?

    uv run tools/webcam-report/graph.py REPORT.json OUT.png

REPORT.json is ``camwebcam.Report.save`` (``epm2mod camera webcam --report``, or the app's report that camera run A1
saves): its ``samples`` are one row a minute. The PNG has four panels on one time axis: the temperatures in degrees
with the image sensor's warning and lock thresholds as lines, the battery's raw voltage, the frame rate and the longest
gap of each minute; a fifth, the share of each heap pool's bitmap that is set, when the samples hold the heap. Degrees come from the camera-temperature notes' NTC model, inferred until one reading at a known
room temperature checks it; the label says so. The same report gives the same PNG.
"""

from __future__ import annotations

import json
import math
import sys
import textwrap
from pathlib import Path
from typing import Any

#: The reader's question; the title asks it.
QUESTION = "Does the camera stay below its heat warning for the whole stream?"
#: The colours of the reference palette's first two categorical slots, and the text inks.
BODY, SENSOR, INK, MUTED = "#257de0", "#f47230", "#191919", "#666666"


def celsius(raw: float) -> float:
    """Degrees for a raw 10-bit NTC reading (10 kOhm, B 3435, under a 10 kOhm pull-up): inferred."""
    adc = min(max(raw, 1), 1022)
    resistance = 10_000 * adc / (1024 - adc)
    return round(1 / (1 / 298.15 + math.log(resistance / 10_000) / 3435) - 273.15, 1)


def series(report: dict[str, Any]) -> dict[str, Any]:
    """The plotted values: minutes, body and sensor degrees, thresholds in degrees, battery, rate, gap."""
    rows = report.get("samples", [])
    return {
        "minutes": [r["at"] / 60 for r in rows],
        "body": [r["body_celsius"] for r in rows],
        "sensor": [celsius(r["sensor"]) for r in rows],
        "warn": celsius(rows[0]["warn"]) if rows else None,
        "lock": celsius(rows[0]["lock"]) if rows else None,
        # the level word: a session reads no voltage (cammovie.MovieRecorder.battery)
        "battery": [r.get("battery_level") for r in rows],
        "fps": [r["fps"] for r in rows],
        "gap": [r["gap"] for r in rows],
        "warning": any(r["state"] in ("WARNING", "LOCK") for r in rows),
        # the snapshots an event triggered (a table wrap, a photo, a restart, a reconnect, a state change, ...)
        "events": [
            (r["at"] / 60, celsius(r["sensor"]), r["event"])
            for r in rows
            if r.get("event", "interval") != "interval"
        ],
        # the share of each heap pool's bitmap that is set (sc heapshow), when the report has it
        "heap": {
            pool: [
                100 * r["heap"][f"{pool}_set"] / r["heap"][f"{pool}_bits"] for r in rows
            ]
            for pool in ("small", "middle", "large")
            if rows and all("heap" in r and r["heap"].get(f"{pool}_bits") for r in rows)
        },
    }


def slope_last_hour(minutes: list[float], values: list[float]) -> float | None:
    """The least-squares slope of ``values`` over the last 60 minutes, in degrees an hour; None with under 2 rows."""
    if not minutes:
        return None
    rows = [(m, v) for m, v in zip(minutes, values) if m >= minutes[-1] - 60]
    if len(rows) < 2:
        return None
    mean_m = sum(m for m, _ in rows) / len(rows)
    mean_v = sum(v for _, v in rows) / len(rows)
    spread = sum((m - mean_m) ** 2 for m, _ in rows)
    if not spread:
        return None
    return round(60 * sum((m - mean_m) * (v - mean_v) for m, v in rows) / spread, 2)


def summary(report: dict[str, Any]) -> str:
    """One line under the title: the hottest sensor reading against the warning, and the last hour's slope."""
    s = series(report)
    if not s["minutes"]:
        return "no temperature samples in this report"
    hottest = max(s["sensor"])
    slope = slope_last_hour(s["minutes"], s["sensor"])
    trend = (
        "slope unknown"
        if slope is None
        else f"{slope:+.2f} °C an hour in the last hour"
    )
    state = "the heat warning came on" if s["warning"] else "no heat warning"
    return (
        f"Sensor at most {hottest} °C (warning {s['warn']} °C, lock {s['lock']} °C); {trend}; {state}; "
        f"{s['minutes'][-1]:.0f} minutes. Degrees inferred from the raw readings."
    )


def draw(report: dict[str, Any], out: Path) -> None:
    """Write the PNG."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update(
        {
            "svg.hashsalt": "epm2mod",
            "font.size": 9,
            "axes.edgecolor": MUTED,
            "text.color": INK,
        }
    )
    s = series(report)
    panels = 5 if s["heap"] else 4
    fig, axes = plt.subplots(
        panels,
        1,
        figsize=(9, 9 + 2 * (panels - 4)),
        sharex=True,
        gridspec_kw={"height_ratios": [3] + [1.3] * (panels - 1)},
    )
    heat, battery, rate, gap = axes[:4]
    fig.suptitle(QUESTION, x=0.01, ha="left", fontsize=12, fontweight="bold")
    fig.text(
        0.01,
        0.95,
        textwrap.fill(summary(report), 120),
        ha="left",
        va="top",
        fontsize=8.5,
        color=MUTED,
    )
    heat.plot(
        s["minutes"],
        s["sensor"],
        color=SENSOR,
        lw=2,
        label="image sensor (inferred °C)",
    )
    heat.plot(
        s["minutes"], s["body"], color=BODY, lw=2, label="body thermistor (inferred °C)"
    )
    for value, name in (
        (s["warn"], "heat warning"),
        (s["lock"], "camera switches off"),
    ):
        if value is not None:
            heat.axhline(value, color=MUTED, lw=1, ls="--")
            heat.annotate(
                name,
                (0, value),
                xytext=(2, 2),
                textcoords="offset points",
                color=MUTED,
                fontsize=8,
            )
    if s["events"]:
        heat.scatter(
            [m for m, _, _ in s["events"]],
            [v for _, v, _ in s["events"]],
            s=36,
            color=INK,
            zorder=3,
            label="event snapshot",
        )
        for minute, value, name in s["events"]:
            heat.annotate(
                name,
                (minute, value),
                xytext=(0, 6),
                textcoords="offset points",
                ha="center",
                fontsize=7,
                color=MUTED,
                rotation=90,
            )
    heat.set_ylabel("°C")
    heat.legend(loc="lower right", frameon=False)
    battery.plot(s["minutes"], s["battery"], color=BODY, lw=2)
    battery.set_ylabel("battery level\n(%)")
    rate.plot(s["minutes"], s["fps"], color=BODY, lw=2)
    rate.set_ylabel("pictures a\nsecond")
    gap.plot(s["minutes"], s["gap"], color=BODY, lw=2)
    gap.axhline(0.5, color=MUTED, lw=1, ls="--")
    gap.set_ylabel("longest gap\nin the minute (s)")
    if s["heap"]:
        heap = axes[4]
        for (pool, values), colour in zip(s["heap"].items(), (BODY, SENSOR, "#00b894")):
            heap.plot(s["minutes"], values, color=colour, lw=2, label=f"{pool} blocks")
        heap.set_ylabel("heap bitmap set\n(% of each pool)")
        heap.legend(loc="lower right", frameon=False)
    axes[-1].set_xlabel("minutes since the start")
    for ax in axes:
        ax.grid(True, color="#e6e6e6", lw=0.8)
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    fig.savefig(out, dpi=110, metadata={"Software": None})
    plt.close(fig)


def main(argv: list[str]) -> int:
    """Read the report, write the PNG, print the summary line."""
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 2
    report = json.loads(Path(argv[0]).read_text())
    draw(report, Path(argv[1]))
    print(summary(report))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
