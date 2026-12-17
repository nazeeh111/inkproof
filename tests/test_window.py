"""Check both the optimizer and the meaning of the bound, independently."""

from __future__ import annotations

import itertools
from base64 import b64decode

import numpy as np
import pytest

from inkproof.comparison import Pair, compare
from inkproof.window import (
    DIAGONAL,
    VIEWS,
    _Bounds,
    _minimum,
    inspect_window,
    sufficient_window,
)
from tools.check_window import check


def paired(source, left, right, paper=247, flip=False):
    h, w = source.shape
    a, b = (right, left) if flip else (left, right)
    return compare(source, (5, 8, 5 + w, 8 + h), Pair("a", "b", a, b, {"paper": paper}), paper)


def rectangles(height, width):
    for x, r in itertools.combinations(range(width + 1), 2):
        for y, b in itertools.combinations(range(height + 1), 2):
            yield x, y, r, b


def test_joint_minimum_exhaustive():
    rng = np.random.default_rng(1283)
    for h, w, k in [(1, 7, 1), (7, 1, 3), (6, 7, 4), (5, 8, 21), (2, 2, 2)]:
        for _ in range(16):
            gain = rng.integers(0, 200, (k, h, w))
            limit = (gain.sum((1, 2)) * rng.uniform(0, 1.05, k)).astype(np.int64)
            feasible = []
            for x, y, r, b in rectangles(h, w):
                if np.all(gain[:, y:b, x:r].sum((1, 2)) > limit):
                    feasible.append(((b - y) * (r - x), y, x, b - y, r - x))
            got = _minimum(gain, limit)
            if not feasible:
                assert got is None
            else:
                _, y, x, dy, dx = min(feasible)
                assert got == (x, y, x + dx, y + dy)


def test_all_rectangles_against_all_endpoint_replacements():
    rng = np.random.default_rng(736)
    for i in range(6):
        left, right = rng.integers(0, 256, (2, 2, 3), dtype=np.uint8)
        src = right if i % 2 else left
        comp = paired(src, left, right)
        sign = comp["preference"]
        for tol in (0, 4):
            data = _Bounds(comp["witness"], 247, sign, tol)
            if not data.verify_views(comp["probes"]):
                data = _Bounds(comp["witness"], 247, sign, tol, "half_up")
            assert data.verify_views(comp["probes"])
            for x, y, r, b in rectangles(2, 3):
                lo, hi = np.zeros_like(src), np.full_like(src, 255)
                lo[y:b, x:r] = np.maximum(0, src[y:b, x:r].astype(int) - tol)
                hi[y:b, x:r] = np.minimum(255, src[y:b, x:r].astype(int) + tol)
                masks = np.array(list(itertools.product((0, 1), repeat=6))).reshape(64, 2, 3)
                versions = np.where(masks, hi, lo).astype(np.int64)
                deltas = sign * (
                    ((versions[:, None] - data.a) ** 2 - (versions[:, None] - data.b) ** 2).sum(
                        (2, 3)
                    )
                )
                got = inspect_window(comp, [5 + x, 8 + y, 5 + r, 8 + b], tolerance=tol)
                assert int(deltas.min()) == got["vertex_min"]
                if got["status"] == "certified":
                    assert check(got["certificate"])["minimum_gap"] > 0
                    weights = rng.dirichlet(np.ones(len(VIEWS)))
                    am, bm = (np.einsum("i,ijk->jk", weights, z) for z in (data.a, data.b))
                    scores = sign * (((versions - am) ** 2 - (versions - bm) ** 2).sum((1, 2)))
                    assert scores.min() >= got["blend_bound"] - 1e-7
                if got["status"] == "counterexample":
                    z = np.frombuffer(b64decode(got["completion"]), np.uint8).reshape(src.shape)
                    assert np.all((lo <= z) & (z <= hi))
                    j = VIEWS.index(got["probe"])
                    score = sign * (((z - data.a[j]) ** 2 - (z - data.b[j]) ** 2).sum())
                    assert score == got["vertex_min"] <= 0


def test_inconclusive_mixed_bound_is_not_a_counterexample():
    # A six-way win does not by itself make every mixed term positive.
    a, b, x = (
        np.uint8(v).reshape(2, 2)
        for v in ([34, 17, 140, 158], [55, 242, 190, 118], [75, 195, 172, 148])
    )
    comp = paired(x, a, b, 199)
    d = _Bounds(comp["witness"], 199, 1, 0, "half_up")
    scores = d.gaps((0, 0, 2, 2))
    assert min(scores[i] for i in DIAGONAL) > 0 and min(scores) < 0
    comp["probes"] = dict(zip(VIEWS, [scores[i] for i in DIAGONAL], strict=True))
    out = sufficient_window(comp)
    assert out["status"] == "abstain" and out["reason"] == "inconclusive_bound"
    assert inspect_window(comp, comp["box"])["status"] == "inconclusive"


def test_binding_and_limits():
    a = np.full((7, 9), 240, dtype=np.uint8)
    b = a.copy()
    b[2:5, 3:6] = 0
    assert sufficient_window(paired(a, a, a))["reason"] == "missing_pair"
    comp = paired(b, a, b)
    first = sufficient_window(comp, diagnostics=True)
    assert check(first["certificate"])["preference"] == 1
    assert first["lower_area"] <= first["upper_area"] < first["frame_area"]
    second = sufficient_window(paired(b, a, b, flip=True))
    assert second["window"] == first["window"]
    assert check(second["certificate"])["preference"] == -1
    assert first["minimum_gap"] == second["minimum_gap"]
    assert sufficient_window(comp, tolerance=255)["status"] == "abstain"
    for wrong in (True, -1, 1.5, 256):
        with pytest.raises(ValueError):
            sufficient_window(comp, tolerance=wrong)
    with pytest.raises(ValueError):
        inspect_window(comp, [0, 1, 3, 4])
    comp["probes"]["nominal"] += 1
    with pytest.raises(ValueError):
        sufficient_window(comp)
    a = np.zeros((1, 513), np.uint8)
    assert sufficient_window(paired(a, a, 255 - a))["reason"] == "frame_limit"


def test_individual_capacity_prefixes_can_miss_the_best_common_rectangle():
    # Pinning the highest-capacity pixels independently misses a shared crop.
    rivals = np.asarray([[[255, 0, 240, 230]], [[0, 255, 240, 230]]], np.int64)
    worst = rivals**2 - 510 * rivals
    table = 510 * rivals
    solution = _minimum(table, -worst.sum((1, 2)))
    assert solution == (2, 0, 4, 1)
    assert min(worst.sum((1, 2)) + table[:, :, 2:].sum((1, 2))) == 45475
