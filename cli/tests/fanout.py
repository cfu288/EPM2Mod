"""Start settings for the feature checks: the profiles, and the smallest part of one that still fails.

A profile is the settings store a check starts from: stock defaults, a real camera's table (tests/settings) or a
combination of factor levels (tests/settings/factors.json) from ``pairwise``.
"""

from __future__ import annotations

import itertools
import json
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

SETTINGS = Path(__file__).with_name("settings")
Level = Mapping[str, Any]


def _json(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((SETTINGS / f"{name}.json").read_text())
    return data


FACTORS: dict[str, dict[str, Level]] = _json("factors")["factors"]
APART: list[dict[str, Any]] = _json("factors")["apart"]
FEATURES: dict[str, dict[str, Any]] = _json("features")["features"]


@dataclass(frozen=True)
class Profile:
    """One set of start settings.

    Attributes:
        name: the profile's name in a test id.
        settings: setting id -> its columns, over the stock defaults.
        dial: the shooting mode.
        clock: False when the clock was never set.
        card: False when there is no card.
        levels: the factor levels it was made from; empty for a camera's table.
    """

    name: str
    settings: Mapping[int, Sequence[int]] = field(default_factory=dict)
    dial: str = "P"
    clock: bool = True
    card: bool = True
    levels: Mapping[str, str] = field(default_factory=dict)

    def __str__(self) -> str:
        """The settings that are not the stock defaults, for a failure's message."""
        if self.levels:
            return ", ".join(f"{f} {v}" for f, v in self.levels.items())
        ids = ", ".join(f"{i} = {row[0]}" for i, row in self.settings.items())
        return f"{self.dial}; {ids or 'stock defaults'}"


def of_levels(name: str, levels: Mapping[str, str]) -> Profile:
    """The profile of one level per factor; a factor that is not named keeps its default."""
    settings: dict[int, list[int]] = {}
    other: dict[str, Any] = {}
    for factor, level in levels.items():
        for key, value in FACTORS[factor][level].items():
            if key.isdigit():
                settings[int(key)] = [value] * 4
            else:
                other[key] = value
    return Profile(name, settings, levels=dict(levels), **other)


#: setting 43 -> the shooting mode a camera's table was read in
MODES = {3: "P", 4: "A", 5: "S", 6: "M"}


@cache
def camera(name: str) -> Profile:
    """The profile of a camera's settings table in tests/settings."""
    table = {int(k): v for k, v in _json(name)["table"].items()}
    return Profile(name, table, dial=MODES[table[43][0]])


Pair = frozenset[tuple[str, str]]


def apart(feature: str) -> set[Pair]:
    """The pairs of levels that no combination of a feature holds: states no camera has, and its known faults."""
    found = set()
    for entry in APART:
        (a, x), (b, many) = entry["pair"].items()
        found |= {frozenset(((a, x), (b, y))) for y in many}
    for fault in FEATURES[feature].get("known", {}).values():
        found.add(frozenset(fault["levels"].items()))
    return found


def pairwise(
    factors: Mapping[str, Sequence[str]], never: Collection[Pair] = ()
) -> list[dict[str, str]]:
    """Combinations of one level per factor that hold every pair of levels of two factors at least once, but no pair
    of ``never``.

    Greedy and deterministic: each combination starts from the first pair that is still missing, and each further
    factor takes the level that adds the most missing pairs.
    """
    names = list(factors)
    left = {
        ((a, x), (b, y)): None
        for a, b in itertools.combinations(names, 2)
        for x in factors[a]
        for y in factors[b]
        if frozenset(((a, x), (b, y))) not in never
    }
    order = {n: i for i, n in enumerate(names)}

    def pair(
        p: tuple[str, str], q: tuple[str, str]
    ) -> tuple[tuple[str, str], tuple[str, str]]:
        return (p, q) if order[p[0]] < order[q[0]] else (q, p)

    rows = []
    while left:
        row = dict(next(iter(left)))
        for name in names:
            if name not in row:
                row[name] = max(
                    (
                        v
                        for v in factors[name]
                        if not any(
                            frozenset(((name, v), p)) in never for p in row.items()
                        )
                    ),
                    key=lambda v: sum(pair((name, v), p) in left for p in row.items()),
                )
        for p, q in itertools.combinations(
            sorted(row.items(), key=lambda x: order[x[0]]), 2
        ):
            left.pop((p, q), None)
        rows.append({n: row[n] for n in names})
    return rows


def generated(feature: str) -> list[Profile]:
    """The pairwise profiles of what a feature depends on."""
    factors = {f: list(FACTORS[f]) for f in FEATURES[feature]["depends"]}
    return [
        of_levels(f"pair-{i:02}", row)
        for i, row in enumerate(pairwise(factors, apart(feature)))
    ]


def named() -> list[Profile]:
    """Stock defaults and the two cameras."""
    return [Profile("stock"), camera("test-camera"), camera("second-camera")]


def shrink(
    profile: Profile,
    stock: Mapping[int, Sequence[int]],
    fails: Callable[[Profile], bool],
) -> Profile:
    """The profile with as many settings back at the stock default as the failure allows (delta debugging)."""
    parts: list[Any]
    if profile.levels:
        parts = [f for f, v in profile.levels.items() if v != next(iter(FACTORS[f]))]

        def make(keep: list[Any]) -> Profile:
            return of_levels(profile.name, {f: profile.levels[f] for f in keep})

    else:
        parts = [
            i
            for i, r in profile.settings.items()
            if list(r)[:1] != list(stock.get(i, r))[:1]
        ]

        def make(keep: list[Any]) -> Profile:
            rows = {i: profile.settings[i] for i in keep}
            return Profile(profile.name, rows, profile.dial)

    if fails(make([])):
        return make([])
    size = max(1, len(parts) // 2)
    while parts:
        for at in range(0, len(parts), size):
            rest = parts[:at] + parts[at + size :]
            if fails(make(rest)):
                parts = rest
                break
        else:
            if size == 1:
                break
            size = max(1, size // 2)
            continue
        size = min(size, max(1, len(parts) // 2))
    return make(parts)
