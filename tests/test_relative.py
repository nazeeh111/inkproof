"""Compare the attainable-order algorithm with all input masks on tiny crops."""

from fractions import Fraction
from itertools import combinations

import numpy as np
import pytest

from inkproof.relative import ordered_ink, script_position


def cells(box):
    x, y, r, b = box
    return {(i, j) for j in range(y, b) for i in range(x, r)}


def rank(a, b, idx):
    return Fraction(
        sum(2 * (x[idx] > y[idx]) + (x[idx] == y[idx]) for x in a for y in b), 2 * len(a) * len(b)
    )


def exact(source, first, second, idx, k):
    data = []
    for q in range(100, 104):
        ink = {p for p in first | second if source[p[1], p[0]] <= q}
        for m in range(k + 1):
            for moves in combinations(first | second, m):
                current = ink.symmetric_difference(moves)
                data.append(rank(first & current, second & current, idx))
    return min(data), max(data)


@pytest.mark.parametrize("axis", ["x", "y"])
@pytest.mark.parametrize("budget", [0, 1, 2, 3])
def test_rank_against_every_swap(budget, axis):
    rng = np.random.default_rng(777)
    for _ in range(5):
        src = rng.integers(99, 105, (5, 5), dtype=np.uint8)
        src[1:3, :2] = 99
        src[2:4, 3:5] = 99
        boxes = ([0, 0, 2, 3], [3, 1, 5, 4])
        if axis == "x":
            src = src.T
            boxes = ([0, 0, 3, 2], [1, 3, 4, 5])
        a, b = map(cells, boxes)
        low, high = exact(src, a, b, int(axis == "y"), budget)
        r = ordered_ink(src, *boxes, axis=axis, levels=(100, 103), budget=budget)
        for label, target in (("lower", low), ("upper", high)):
            endpoint = r[label]
            assert Fraction(*endpoint["fraction"]) == target
            q = endpoint["threshold"]
            assert 100 <= q <= 103
            original = {p for p in a | b if src[p[1], p[0]] <= q}
            ink = set(original)
            for name, box in [("first", a), ("second", b)]:
                for move in ("insert", "remove"):
                    for site in endpoint[name][move]:
                        p = tuple(site)
                        assert p in box and ((p in ink) == (move == "remove"))
                        ink.symmetric_difference_update([p])
            assert len(original ^ ink) <= budget
            assert rank(ink & a, ink & b, int(axis == "y")) == target


def test_script_order_abstention_and_validation():
    src = np.full((50, 40), 255, np.uint8)
    pair = ([3, 1, 17, 49], [20, 1, 34, 49])
    src[19:31, 6:14] = 0
    assert script_position(src, *pair)["position"] is None
    for top, expected in [(5, "super"), (19, "baseline"), (33, "sub")]:
        a = src.copy()
        a[top : top + 12, 24:29] = 0
        r = script_position(a, *pair)
        assert r["position"] == expected
        reverse = ordered_ink(a, *reversed(pair))
        assert Fraction(*reverse["lower"]["fraction"]) + Fraction(*r["upper"]["fraction"]) == 1
    src[6:18, 23:26] = 150
    src[33:45, 23:26] = 70
    assert script_position(src, *pair)["position"] is None
    for bad in (dict(levels=[255, 220]), dict(budget=True), dict(axis="z")):
        with pytest.raises(ValueError):
            ordered_ink(src, *pair, **bad)
    with pytest.raises(ValueError):
        ordered_ink(src, pair[0], pair[0])
    with pytest.raises(ValueError):
        script_position(src, *reversed(pair))


def test_full_mass_maximum_and_ties():
    page = np.zeros((128, 512), np.uint8)
    boxes = ([0, 0, 256, 128], [256, 0, 512, 128])
    r = ordered_ink(page, *boxes, budget=0)
    assert r["lower"]["fraction"] == r["upper"]["fraction"] == [1, 2]
    r = ordered_ink(page, *boxes, budget=4)
    assert Fraction(*r["lower"]["fraction"]) < Fraction(1, 2) < Fraction(*r["upper"]["fraction"])
