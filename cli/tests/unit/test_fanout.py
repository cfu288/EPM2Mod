"""The start-settings profiles: every pair of values occurs, the same way each time, and a failure shrinks."""

from __future__ import annotations

import itertools

import fanout
from fanout import FACTORS, FEATURES, Profile


def test_every_pair_occurs() -> None:
    for feature, about in FEATURES.items():
        apart = fanout.apart(feature)
        rows = [p.levels for p in fanout.generated(feature)]
        for a, b in itertools.combinations(about["depends"], 2):
            seen = {(r[a], r[b]) for r in rows}
            every = set(itertools.product(FACTORS[a], FACTORS[b]))
            never = {(x, y) for x, y in every if frozenset(((a, x), (b, y))) in apart}
            assert seen == every - never, (feature, a, b)


def test_the_combinations_do_not_change() -> None:
    factors = {"a": ["0", "1"], "b": ["0", "1", "2"], "c": ["0", "1"]}
    assert fanout.pairwise(factors) == fanout.pairwise(dict(factors))
    assert len(fanout.pairwise(factors)) == 6


def test_the_named_values_exist() -> None:
    """features.json names only factors and values that factors.json has."""
    for feature, about in FEATURES.items():
        for factor, levels in about["depends"].items():
            assert set(levels) <= set(FACTORS[factor]), (feature, factor)


def test_shrink_keeps_only_what_fails() -> None:
    levels = {f: list(v)[-1] for f, v in FACTORS.items()}
    whole = fanout.of_levels("whole", levels)

    def fails(p: Profile) -> bool:
        return p.dial == "movie" and p.settings.get(442) == [1] * 4

    least = fanout.shrink(whole, {}, fails)
    assert least.levels == {"shooting mode": "movie", "Mysets for iAUTO": "On"}


def test_shrink_a_camera_table() -> None:
    stock = {i: [0, 0, 0, 0] for i in range(700)}
    camera = fanout.camera("second-camera")
    least = fanout.shrink(camera, stock, lambda p: 48 in p.settings and 653 in p.settings)
    assert sorted(least.settings) == [48, 653]
    assert least.dial == "S"
