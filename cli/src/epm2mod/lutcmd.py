"""``epm2mod lut convert`` and ``epm2mod lut tune``: fit a .cube LUT as a film simulation, and choose the fitter's settings.

``convert`` reads a LUT as the page does (a LUT for F-Log2 or F-Log2C footage is converted to sRGB input, another log
or linear LUT is refused), fits it with the settings of data/films/lut-fit-settings.json, and returns a ``LutResult``:
the scores of the colour groups that the page shows, each against ``REGION_LIMIT``, and the warnings the page shows.

``tune`` fits every LUT of a corpus with each configuration of ``GRID`` and keeps the winner by ``choose``: no LUT's
natural or skin score may be worse than the base configuration's by more than that LUT's noise band, and among the
configurations that pass, the lowest sum of natural, skin, highlights and gray tint wins. It writes the winner into
the settings file and the evidence table beside it. Needs numpy (the ``looks`` extra).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from . import lutfit
from .errors import FileError

#: A colour group whose mean ΔE2000 reaches this differs noticeably from the LUT (groups.ts BAND_EDGES: 3).
REGION_LIMIT = 3.0
#: A miss of the LUT's near-white grays, in L*, from which highlights differ (accuracy.ts HIGHLIGHT_MISS).
HIGHLIGHT_MISS = 2.0
#: The page's notes (LutCreator.tsx), word for word.
CANNOT_REACH = (
    "The camera cannot change colors as strongly as your LUT does. Strong colors come out closer to the "
    "camera's own colors."
)
REFUSED = "{name} is not made for finished pictures. It expects linear or log input, so the result would be wrong."
#: The noise band of a score never counts as less than this (ΔE2000).
NOISE_FLOOR = 0.02
#: How far ``noise_band`` moves each LUT value: a quarter of an 8-bit code.
NOISE_STEP = 0.25 / 255


class LutError(FileError):
    """The LUT cannot be fitted: not a .cube file, or not made for finished pictures."""


@dataclass(frozen=True)
class Region:
    """One colour group of the result, as the page's table shows it.

    Attributes:
        id: the group's id (groups.ts GROUPS).
        label: its name on the page.
        n: how many test patches it holds.
        mean: the mean ΔE2000 between the camera (the model) and the LUT.
        p95: the 95th percentile of the same.
        over: True if ``mean`` reaches ``REGION_LIMIT``.
    """

    id: str
    label: str
    n: int
    mean: float
    p95: float
    over: bool


@dataclass(frozen=True)
class LutResult:
    """What ``convert`` found: the page's result for one LUT.

    Attributes:
        name: the LUT's file name.
        converted: the log curve the LUT was converted from, or None.
        grade: close, approximate or poor, from the natural colours.
        regions: the colour groups, in the page's order.
        highlight_shift: how much lighter the camera makes the LUT's near-white grays, in L*.
        at_limit: True if the saturation gain or a six-axis value is at the end of its range.
        warnings: the page's notes for this fit, then one line per region over its limit.
        seconds: how long the fit took.
        fit_file: the fit file written, or None.
    """

    name: str
    converted: str | None
    grade: str
    regions: tuple[Region, ...]
    highlight_shift: float
    at_limit: bool
    warnings: tuple[str, ...]
    seconds: float
    fit_file: str | None

    def to_json(self) -> dict[str, Any]:
        """Return the result as a ``--json`` document's values."""
        return asdict(self)


def read(name: str, text: str) -> tuple[Any, str | None]:
    """Return the LUT as the fit reads it and the curve it was converted from.

    Raises:
        LutError: if the text is not a .cube LUT or the LUT expects linear or log input of an unknown curve.
    """
    try:
        cube, _, converted = lutfit.read_lut(name, text)
    except (AssertionError, ValueError, IndexError) as error:
        raise LutError(f"{name} is not a .cube LUT: {error}") from None
    if converted is None and not lutfit.for_finished_pictures(cube):
        raise LutError(REFUSED.format(name=name))
    return cube, converted


def result_of(
    name: str,
    converted: str | None,
    fit: dict[str, Any],
    seconds: float,
    fit_file: str | None,
) -> LutResult:
    """Return the ``LutResult`` of a fit."""
    regions = tuple(
        Region(
            g["id"], g["label"], g["n"], g["mean"], g["p95"], g["mean"] >= REGION_LIMIT
        )
        for g in fit["score"]["groups"]
    )
    warnings: list[str] = []
    shift = float(fit["highlight_shift"])
    if abs(shift) >= HIGHLIGHT_MISS:
        warnings.append(
            f"Highlights come out {'lighter' if shift > 0 else 'darker'} than in your LUT."
        )
    if fit["at_limit"]:
        warnings.append(CANNOT_REACH)
    warnings += [
        f"{r.label}: {r.mean:.1f} on average, noticeably different from your LUT."
        for r in regions
        if r.over
    ]
    return LutResult(
        name,
        converted,
        fit["score"]["grade"],
        regions,
        shift,
        bool(fit["at_limit"]),
        tuple(warnings),
        seconds,
        fit_file,
    )


def convert(
    lut: Path,
    model: dict[str, Any],
    tables: dict[str, list[int]],
    settings: dict[str, Any],
    out: Path | None = None,
    progress: Callable[[str, int, float], None] | None = None,
) -> LutResult:
    """Fit a LUT file as the page does and write its fit file to ``out`` if given.

    Raises:
        LutError: as ``read``.
    """
    cube, converted = read(lut.name, lut.read_text(errors="replace"))
    started = time.monotonic()
    fit = lutfit.fit_lut(model, tables, cube, settings, progress=progress)
    seconds = time.monotonic() - started
    if out is not None:
        lutfit.save_fit(out, fit, lut.name)
    return result_of(lut.name, converted, fit, seconds, str(out) if out else None)


# ---- tune ----

#: The configurations that ``tune`` compares: a name and the settings that differ from all off.
GRID: tuple[tuple[str, dict[str, Any]], ...] = (
    ("base", {}),
    ("neutral 5", {"neutralWeight": 5}),
    ("neutral 10", {"neutralWeight": 10}),
    ("neutral 20", {"neutralWeight": 20}),
    ("plain gray highlights", {"plainHighlightL": 85}),
    ("hard 1", {"hardWeight": 1}),
    ("hard 2", {"hardWeight": 2}),
    ("multi-start", {"saturationStart": True, "probe": 60}),
    (
        "neutral 20, multi-start",
        {"neutralWeight": 20, "saturationStart": True, "probe": 60},
    ),
    ("neutral 20, plain gray highlights", {"neutralWeight": 20, "plainHighlightL": 85}),
)
#: The settings with every option off: the base configuration.
OFF: dict[str, Any] = {
    "plainHighlightL": None,
    "hardWeight": 0,
    "neutralWeight": 0,
    "saturationStart": False,
    "probe": 300,
    "fitNfev": 300,
}
#: The scores that ``tune`` keeps per LUT; ``choose`` sums them.
METRICS = ("natural", "skin", "highlights", "gray tint")


def metrics(fit: dict[str, Any], target: Any, kind: Sequence[int]) -> dict[str, float]:
    """Return a fit's ``METRICS``: mean ΔE2000 of natural colours, skin and highlights, and the gray ramp's tint.

    The gray tint is the mean distance in a*, b* between the camera's gray-ramp patches and the LUT's.
    """
    groups = {g["id"]: g["mean"] for g in fit["score"]["groups"]}
    p = fit["predicted"]
    _, a, b = lutfit.srgb_to_lab(p[:, 0], p[:, 1], p[:, 2])
    gray = np.array(kind) == lutfit.KIND_GRAY_RAMP
    tint = np.hypot(a[gray] - target[gray, 1], b[gray] - target[gray, 2])
    return {
        "natural": float(fit["score"]["natural"]["mean"]),
        "skin": float(groups.get("skin", 0.0)),
        "highlights": float(groups.get("highlights", 0.0)),
        "gray tint": float(tint.mean()) if gray.any() else 0.0,
    }


def jitter(cube: Any, seed: int) -> Any:
    """Return the LUT with each value moved by up to ``NOISE_STEP``, from a fixed seed."""
    rng = np.random.default_rng(seed)

    def moved(table: dict[str, Any] | None) -> dict[str, Any] | None:
        """Return the table with its values moved."""
        if table is None:
            return None
        data = table["data"] + rng.uniform(-NOISE_STEP, NOISE_STEP, len(table["data"]))
        return {**table, "data": data}

    return (moved(cube[0]), moved(cube[1]))


@dataclass(frozen=True)
class Job:
    """One fit of ``tune``: a LUT file, a configuration, and the seed of its jitter (0: none)."""

    lut: str
    config: str
    settings: dict[str, Any]
    seed: int


def run_job(
    job: Job, model: dict[str, Any], tables: dict[str, list[int]]
) -> dict[str, float]:
    """Fit one job and return its ``METRICS``."""
    path = Path(job.lut)
    cube, _ = read(path.name, path.read_text(errors="replace"))
    if job.seed:
        cube = jitter(cube, job.seed)
    fit = lutfit.fit_lut(model, tables, cube, job.settings)
    jpg = np.array(model["patches"]["jpg"], float).reshape(-1, 3)
    return metrics(fit, lutfit.target_lab(cube, jpg), model["patches"]["kind"])


def _run(args: tuple[Job, dict[str, Any], dict[str, list[int]]]) -> dict[str, float]:
    """Run one job in a worker process."""
    return run_job(*args)


@dataclass(frozen=True)
class Choice:
    """What ``choose`` decided.

    Attributes:
        winner: the name of the winning configuration.
        rows: per configuration: its name, whether it passes, its summed score, and its first failure ("" if none).
    """

    winner: str
    rows: tuple[tuple[str, bool, float, str], ...]


def choose(
    scores: dict[str, dict[str, dict[str, float]]], noise: dict[str, dict[str, float]]
) -> Choice:
    """Choose the configuration by the fixed rule.

    Args:
        scores: per configuration name, per LUT, the ``METRICS``; it holds "base".
        noise: per LUT, the noise band of "natural" and "skin".

    Returns:
        The winner: among the configurations where no LUT's natural or skin score is worse than base by more than
        its noise band, the lowest sum of ``METRICS`` over all LUTs. Base always passes.
    """
    base = scores["base"]
    rows: list[tuple[str, bool, float, str]] = []
    for name, per_lut in scores.items():
        failure = ""
        for lut, m in per_lut.items():
            for key in ("natural", "skin"):
                if m[key] > base[lut][key] + noise[lut][key]:
                    failure = (
                        failure or f"{lut} {key} {base[lut][key]:.2f} to {m[key]:.2f}"
                    )
        total = sum(m[key] for m in per_lut.values() for key in METRICS)
        rows.append((name, not failure, total, failure))
    passing = [r for r in rows if r[1]]
    winner = min(passing, key=lambda r: (r[2], r[0]))[0]
    return Choice(winner, tuple(rows))


def tune(
    luts: Sequence[Path],
    model: dict[str, Any],
    tables: dict[str, list[int]],
    jobs: int | None = None,
    grid: Sequence[tuple[str, dict[str, Any]]] = GRID,
    log: Callable[[str], None] = lambda _: None,
) -> tuple[Choice, dict[str, dict[str, dict[str, float]]], dict[str, dict[str, float]]]:
    """Fit every LUT with every configuration of the grid, and the base once more with a jitter for the noise bands.

    Returns:
        The choice, the scores (per configuration, per LUT) and the noise bands (per LUT).
    """
    work = [Job(str(p), name, {**OFF, **over}, 0) for name, over in grid for p in luts]
    work += [Job(str(p), "noise", dict(OFF), 1) for p in luts]
    started = time.monotonic()
    with ProcessPoolExecutor(jobs) as pool:
        done = list(pool.map(_run, [(j, model, tables) for j in work]))
    log(f"{len(work)} fits in {time.monotonic() - started:.0f} s")
    scores: dict[str, dict[str, dict[str, float]]] = {}
    for job, m in zip(work, done):
        scores.setdefault(job.config, {})[Path(job.lut).name] = m
    jittered = scores.pop("noise")
    noise = {
        lut: {
            key: max(abs(jittered[lut][key] - scores["base"][lut][key]), NOISE_FLOOR)
            for key in ("natural", "skin")
        }
        for lut in scores["base"]
    }
    return choose(scores, noise), scores, noise


def settings_of(
    name: str, grid: Sequence[tuple[str, dict[str, Any]]] = GRID
) -> dict[str, Any]:
    """Return the full settings of a configuration of the grid."""
    return {**OFF, **dict(grid)[name]}


def write_settings(path: Path, settings: dict[str, Any]) -> None:
    """Write the settings into the settings file, keeping its description."""
    about = json.loads(path.read_text()).get("about", "") if path.exists() else ""
    path.write_text(json.dumps({"about": about, **settings}, indent=2) + "\n")


def evidence(
    choice: Choice,
    scores: dict[str, dict[str, dict[str, float]]],
    noise: dict[str, dict[str, float]],
    corpus: str,
) -> str:
    """Return the evidence table: the rule, each configuration's verdict, and each LUT's scores, base against winner."""
    lines = [
        "# LUT fitter settings: the evidence",
        "",
        "Written by `epm2mod lut tune`. Do not edit it by hand: run the command again.",
        "",
        f"Corpus: {corpus}. Rule: a configuration passes when no LUT's natural or skin score (mean ΔE2000) is worse"
        " than the base configuration's by more than that LUT's noise band (the change after moving every LUT value"
        f" by up to a quarter of an 8-bit code, at least {NOISE_FLOOR}). Among those that pass, the lowest sum of"
        " natural, skin, highlights and gray tint over all LUTs wins.",
        "",
        f"Winner: **{choice.winner}**.",
        "",
        "| Configuration | Passes | Sum | First failure |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {n} | {'yes' if ok else 'no'} | {total:.2f} | {fail} |"
        for n, ok, total, fail in choice.rows
    ]
    lines += [
        "",
        "Per LUT, base → winner (natural, skin, highlights, gray tint), and the noise band of natural and skin:",
        "",
        "| LUT | Natural | Skin | Highlights | Gray tint | Noise (natural, skin) |",
        "|---|---|---|---|---|---|",
    ]
    for lut in sorted(scores["base"]):
        b, w = scores["base"][lut], scores[choice.winner][lut]
        cells = " | ".join(f"{b[k]:.2f} → {w[k]:.2f}" for k in METRICS)
        lines.append(
            f"| {lut} | {cells} | {noise[lut]['natural']:.2f}, {noise[lut]['skin']:.2f} |"
        )
    return "\n".join(lines) + "\n"
