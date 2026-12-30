"""``epm2mod lut convert`` and ``epm2mod lut tune``: fit a .cube LUT or a HaldCLUT picture as a film simulation, and
choose the fitter's settings.

``convert`` reads a LUT as the page does (a LUT for F-Log2 or F-Log2C footage is converted to sRGB input, one for a linear
tone curve is refused, and one that may be for other log footage gets a warning), fits it with the settings of the settings file, and returns a ``LutResult``:
the scores of the colour groups that the page shows, each against ``REGION_LIMIT``, and the warnings the page shows.

``tune`` fits every LUT of a corpus with each configuration of ``GRID`` and keeps the winner by ``choose``: no LUT's
natural or skin score may be worse than the base configuration's by more than that LUT's noise band or 0.10, and among the
configurations that pass, the lowest sum of natural, skin, highlights, gray tint, bright warm and red clip wins. It writes the winner into
the settings file and the evidence table beside it. Needs numpy, and Pillow for a HaldCLUT (the ``looks`` extra).
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import tempfile
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from . import lutfit
from .errors import FileError

#: A colour group whose mean ΔE2000 reaches this differs noticeably from the LUT (the page's groups BAND_EDGES: 3).
REGION_LIMIT = 3.0
#: A miss of the LUT's near-white grays, in L*, from which highlights differ (the page's accuracy HIGHLIGHT_MISS).
HIGHLIGHT_MISS = 2.0
#: The page's notes (the page's LutCreator), word for word.
CANNOT_REACH = (
    "The camera cannot change colors as strongly as your LUT does. Strong colors come out closer to the "
    "camera's own colors."
)
#: Why a LUT is refused, and the way past the refusal (the page's cube cubeAdvice, with the command's option).
#: The page's note for a LUT whose grays look like those of a LUT for log footage (the page's cube cubeAdvice).
MAYBE_LOG = "{name} may be made for log footage. If it is, the result will be wrong. Choose the sRGB file if there is one."
REFUSED_LINEAR = (
    "{name} is made for pictures with a linear tone curve (FujifilmCameraProfiles), not for finished pictures,"
    " so the result would be wrong."
)
OVERRIDE = " If it is made for finished pictures, run again with --finished-pictures."
#: The most seconds one fit may take in the website's code path (manifest key ``lut_fit_script``) on the tuning computer.
TIME_LIMIT = 60.0
#: The test LUTs that ``time_fits`` times; the slowest counts.
TIMED = ("velvia-like.cube", "dimmed-white.cube", "teal-orange.cube")
#: The noise band of a score never counts as less than this (ΔE2000).
NOISE_FLOOR = 0.02
#: A natural or skin score may always get this much worse (ΔE2000): far below a difference anyone can see.
GUARD_MIN = 0.10
#: The most that a LUT's red clipping (percentage points) and bright warm score (ΔE2000) may rise: the reported
#: problem must not move from one LUT to another.
GUARD_FIXED = {"red clip": 0.25, "bright warm": 0.10}
#: How far ``noise_band`` moves each LUT value: a quarter of an 8-bit code.
NOISE_STEP = 0.25 / 255


class LutError(FileError):
    """The LUT cannot be fitted: not a .cube file or a HaldCLUT, or not made for finished pictures."""


@dataclass(frozen=True)
class Region:
    """One colour group of the result, as the page's table shows it.

    Attributes:
        id: the group's id (the page's groups GROUPS).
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


def read(name: str, text: str, finished: bool = False) -> tuple[Any, str | None]:
    """Return the LUT of a .cube text as the fit reads it and the curve it was converted from. ``finished``: the user
    says the LUT is made for finished pictures, so it is never refused for its input.

    Raises:
        LutError: if the text is not a .cube LUT, or as ``_checked``.
    """
    try:
        cube = lutfit.parse_cube(text)
    except (AssertionError, ValueError, IndexError) as error:
        raise LutError(f"{name} is not a .cube LUT: {error}") from None
    header = "".join(
        line for line in text.splitlines() if line.lstrip().startswith("#")
    )
    return _checked(name, cube, header, finished)


def read_hald(name: str, data: bytes, finished: bool = False) -> tuple[Any, str | None]:
    """Return the LUT of a HaldCLUT picture (a .png file's bytes) as the fit reads it, and the curve it was converted
    from; ``finished`` as ``read``. Needs Pillow (the ``looks`` extra).

    Raises:
        LutError: if the data is not a HaldCLUT picture, or as ``_checked``.
    """
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data)) as image:
            rgb = image.convert("RGB")
    except OSError:
        raise LutError(f"{name} is not a HaldCLUT: not a picture") from None
    try:
        cube = lutfit.parse_hald(rgb.width, rgb.height, np.asarray(rgb), 3)
    except ValueError as error:
        raise LutError(f"{name} is not a HaldCLUT: {error}") from None
    return _checked(name, cube, "", finished)


def _checked(
    name: str, cube: Any, header: str, finished: bool
) -> tuple[Any, str | None]:
    """Return the LUT converted from F-Log2 or F-Log2C footage if it is made for that, and the curve.

    Raises:
        LutError: unless ``finished``, if the file is a FujifilmCameraProfiles LUT for a linear tone curve (by its
            name or header).
    """
    if finished:
        return cube, None
    if lutfit.made_for_linear(name, header):
        raise LutError(REFUSED_LINEAR.format(name=name) + OVERRIDE)
    cube, _, converted = lutfit.read_table(name, cube)
    return cube, converted


def result_of(
    name: str,
    converted: str | None,
    fit: dict[str, Any],
    seconds: float,
    fit_file: str | None,
    maybe_log: bool = False,
) -> LutResult:
    """Return the ``LutResult`` of a fit; ``maybe_log``: the LUT's grays look like those of a LUT for log footage."""
    regions = tuple(
        Region(
            g["id"], g["label"], g["n"], g["mean"], g["p95"], g["mean"] >= REGION_LIMIT
        )
        for g in fit["score"]["groups"]
    )
    warnings = [MAYBE_LOG.format(name=name)] if maybe_log else []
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
    finished: bool = False,
) -> LutResult:
    """Fit a LUT file as the page does and write its fit file to ``out`` if given; ``finished`` as ``read``.

    Raises:
        LutError: as ``read``.
    """
    cube, converted = (
        read_hald(lut.name, lut.read_bytes(), finished)
        if lut.suffix.lower() == ".png"
        else read(lut.name, lut.read_text(errors="replace"), finished)
    )
    started = time.monotonic()
    fit = lutfit.fit_lut(model, tables, cube, settings, progress=progress)
    seconds = time.monotonic() - started
    if out is not None:
        lutfit.save_fit(out, fit, lut.name)
    maybe_log = not finished and not lutfit.for_finished_pictures(cube)
    return result_of(
        lut.name, converted, fit, seconds, str(out) if out else None, maybe_log
    )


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
#: The scores that ``tune`` keeps per LUT; ``choose`` sums them, each times its ``WEIGHTS`` entry (1 if none).
METRICS = ("natural", "skin", "highlights", "gray tint", "bright warm", "red clip")
#: A percentage point of red clipping counts as a tenth of a ΔE2000 in the sum.
WEIGHTS = {"red clip": 0.1}


def metrics(
    fit: dict[str, Any], target: Any, kind: Sequence[int], target_rgb: Any
) -> dict[str, float]:
    """Return a fit's ``METRICS``: mean ΔE2000 of natural colours, skin and highlights, the gray ramp's tint, the
    mean ΔE2000 of the bright saturated warm colours, and the percentage of patches whose red clips.

    The gray tint is the mean distance in a*, b* between the camera's gray-ramp patches and the LUT's. Bright warm
    and red clip count every patch of the model data (the score's groups count only the test kinds, which hold few
    bright saturated warm colours).
    """
    groups = {g["id"]: g["mean"] for g in fit["score"]["groups"]}
    p = fit["predicted"]
    L, a, b = lutfit.srgb_to_lab(p[:, 0], p[:, 1], p[:, 2])
    gray = np.array(kind) == lutfit.KIND_GRAY_RAMP
    tint = np.hypot(a[gray] - target[gray, 1], b[gray] - target[gray, 2])
    warm = lutfit.bright_warm(target)
    de = lutfit.de2000(L, a, b, target[:, 0], target[:, 1], target[:, 2])
    return {
        "natural": float(fit["score"]["natural"]["mean"]),
        "skin": float(groups.get("skin", 0.0)),
        "highlights": float(groups.get("highlights", 0.0)),
        "gray tint": float(tint.mean()) if gray.any() else 0.0,
        "bright warm": float(de[warm].mean()) if warm.any() else 0.0,
        "red clip": lutfit.red_clip(p, target_rgb),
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
    rgb = lutfit.target_rgb(cube, jpg)
    lab = np.stack(lutfit.srgb_to_lab(rgb[:, 0], rgb[:, 1], rgb[:, 2]), 1)
    return metrics(fit, lab, model["patches"]["kind"], rgb)


def _run(args: tuple[Job, dict[str, Any], dict[str, list[int]]]) -> dict[str, float]:
    """Run one job in a worker process."""
    return run_job(*args)


@dataclass(frozen=True)
class Choice:
    """What ``choose`` decided.

    Attributes:
        winner: the name of the winning configuration, or None if none passes.
        rows: per configuration: its name, whether it passes, its summed score, its first failure ("" if none),
            and the seconds of its slowest timed fit (None if it was not timed).
    """

    winner: str | None
    rows: tuple[tuple[str, bool, float, str, float | None], ...]


def choose(
    scores: dict[str, dict[str, dict[str, float]]],
    noise: dict[str, dict[str, float]],
    seconds: Callable[[str], float] = lambda _: 0.0,
) -> Choice:
    """Choose the configuration by the fixed rule.

    Args:
        scores: per configuration name, per LUT, the ``METRICS``; it holds "base".
        noise: per LUT, the noise band of "natural" and "skin".
        seconds: the seconds of a configuration's slowest fit in the website's code path.

    Returns:
        The winner: a configuration fails when a LUT's natural or skin score is worse than base by more than the
        larger of its noise band and ``GUARD_MIN``, when its red clip or bright warm rises by more than
        ``GUARD_FIXED``, or when its slowest fit takes over ``TIME_LIMIT``. Of the rest, the lowest sum of ``METRICS``
        over all LUTs wins. The configurations that pass the scores are timed in the order of their sums until one
        is fast enough; the others stay untimed.
    """
    base = scores["base"]
    rows: list[list[Any]] = []
    for name, per_lut in scores.items():
        failure = ""
        for lut, m in per_lut.items():
            allowed = {
                **{k: max(noise[lut][k], GUARD_MIN) for k in ("natural", "skin")},
                **GUARD_FIXED,
            }
            for key, slack in allowed.items():
                if m[key] > base[lut][key] + slack:
                    failure = (
                        failure or f"{lut} {key} {base[lut][key]:.2f} to {m[key]:.2f}"
                    )
        total = sum(
            m[key] * WEIGHTS.get(key, 1.0) for m in per_lut.values() for key in METRICS
        )
        rows.append([name, not failure, total, failure, None])
    winner = None
    for row in sorted((r for r in rows if r[1]), key=lambda r: (r[2], r[0])):
        row[4] = seconds(row[0])
        if row[4] > TIME_LIMIT:
            row[1], row[3] = False, f"{row[4]:.0f} s per fit, over {TIME_LIMIT:.0f} s"
            continue
        winner = row[0]
        break
    return Choice(winner, tuple((r[0], r[1], r[2], r[3], r[4]) for r in rows))


def time_fits(
    node: Path,
    script: Path,
    model: dict[str, Any],
    tables: dict[str, list[int]],
    settings: dict[str, Any],
    luts: Sequence[Path],
) -> float:
    """Return the seconds of the slowest fit of the LUTs in the website's code path.

    Args:
        node: the project's Node tool (manifest key ``node_tool``).
        script: the website's fitter for Node (manifest key ``lut_fit_script``); the folder above it holds the web
            packages.
        model: the model data.
        tables: the firmware's tone tables.
        settings: the settings to time.
        luts: the LUT files to fit.

    Raises:
        subprocess.CalledProcessError: if Node, the web packages or a fit fail.
    """
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        bundle = str(folder / "lut_fit.mjs")
        web = script.parent.parent
        subprocess.run(
            [
                str(node),
                "npx",
                "rolldown",
                str(script.relative_to(web)),
                "--format",
                "esm",
                "--platform",
                "node",
                "-o",
                bundle,
            ],
            cwd=web,
            check=True,
            capture_output=True,
        )
        (folder / "model").write_text(json.dumps(model))
        (folder / "tables").write_text(json.dumps(tables))
        env = {
            **os.environ,
            "EPM2_LUT_MODEL": str(folder / "model"),
            "EPM2_LUT_TABLES": str(folder / "tables"),
        }
        slowest = 0.0
        for lut in luts:
            done = subprocess.run(
                [
                    str(node),
                    "node",
                    bundle,
                    "fit",
                    str(lut),
                    "--settings",
                    json.dumps(settings),
                ],
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )
            slowest = max(slowest, float(json.loads(done.stdout)["seconds"]))
        return slowest


def tune(
    luts: Sequence[Path],
    model: dict[str, Any],
    tables: dict[str, list[int]],
    jobs: int | None = None,
    grid: Sequence[tuple[str, dict[str, Any]]] = GRID,
    log: Callable[[str], None] = lambda _: None,
    seconds: Callable[[dict[str, Any]], float] = lambda _: 0.0,
) -> tuple[Choice, dict[str, dict[str, dict[str, float]]], dict[str, dict[str, float]]]:
    """Fit every LUT with every configuration of the grid, and the base once more with a jitter for the noise bands.

    The fits run side by side; ``seconds`` times a configuration's settings afterwards, alone on the computer.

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
    full = dict(grid)

    def timed(name: str) -> float:
        """Time one configuration and log it."""
        took = seconds({**OFF, **full[name]})
        log(f"{name}: {took:.1f} s per fit")
        return took

    return choose(scores, noise, timed), scores, noise


def settings_of(
    name: str, grid: Sequence[tuple[str, dict[str, Any]]] = GRID
) -> dict[str, Any]:
    """Return the full settings of a configuration of the grid."""
    return {**OFF, **dict(grid)[name]}


def write_settings(path: Path, settings: dict[str, Any], seconds: float) -> None:
    """Write the settings and the winner's measured seconds per fit into the settings file, keeping its description."""
    about = json.loads(path.read_text()).get("about", "") if path.exists() else ""
    path.write_text(
        json.dumps({"about": about, **settings, "seconds": round(seconds)}, indent=2)
        + "\n"
    )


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
        "`epm2mod lut tune` writes this file. Run the command again in place of editing it.",
        "",
        f"The corpus is {corpus}. A configuration passes the rule when two things hold:",
        "",
        "- No LUT's natural or skin score (mean ΔE2000) is worse than the base configuration's by more than that"
        f" LUT's noise band or {GUARD_MIN:.2f}, whichever is larger. The noise band is the change after moving every"
        f" LUT value by up to a quarter of an 8-bit code, and at least {NOISE_FLOOR}.",
        f"- No LUT's red clip rises by more than {GUARD_FIXED['red clip']:.2f} percentage points, and no LUT's bright"
        f" warm score by more than {GUARD_FIXED['bright warm']:.2f}.",
        f"- Its slowest fit of {', '.join(TIMED[:-1])} and {TIMED[-1]} in the website's code path takes {TIME_LIMIT:.0f} s or less on the"
        " tuning computer.",
        "",
        "Of the configurations that pass, the lowest sum over all LUTs wins. The sum adds these scores:",
        "",
        "- natural, skin and highlights: mean ΔE2000;",
        "- gray tint: the mean a*, b* distance of the gray ramp;",
        "- bright warm: mean ΔE2000 of the colors with L* over 65, chroma 50 or more and a red to yellow hue;",
        "- a tenth of red clip: the percentage of colors whose red reaches 255 where the LUT's does not.",
        "",
        "The configurations are timed in the order of their sums until one is fast enough.",
        "",
        f"The winner is **{choice.winner}**.",
        "",
        "| Configuration | Passes | Sum | Seconds per fit | First failure |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {n} | {'yes' if ok else 'no'} | {total:.2f} | {'' if t is None else f'{t:.1f}'} | {fail} |"
        for n, ok, total, fail, t in choice.rows
    ]
    if choice.winner is None:
        return "\n".join(lines) + "\n"
    lines += [
        "",
        "The table gives each LUT's scores as base → winner, and the noise band of its natural and skin scores.",
        "",
        "| LUT | Natural | Skin | Highlights | Gray tint | Bright warm | Red clip % | Noise (natural, skin) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for lut in sorted(scores["base"]):
        b, w = scores["base"][lut], scores[choice.winner][lut]
        cells = " | ".join(f"{b[k]:.2f} → {w[k]:.2f}" for k in METRICS)
        lines.append(
            f"| {lut} | {cells} | {noise[lut]['natural']:.2f}, {noise[lut]['skin']:.2f} |"
        )
    return "\n".join(lines) + "\n"
