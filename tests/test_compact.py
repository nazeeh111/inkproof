"""Exact and interrupted optimization with independent disclosure checks."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from benchmarks.optimization.leading.check import all_fields, exhaustive_rows, subsets
from benchmarks.optimization.leading.compare import construction
from benchmarks.optimization.leading.verify import verify
from inkproof import _barriers
from inkproof.compact import optimize_first
from inkproof.leading import first_run
from tools.check_leading import check

ROOT = Path(__file__).resolve().parents[1]
GAZETTE = ROOT / "benchmarks/gazette/blind/images/9c94cf1ab9e0a11af1423a5196b4d52f.png"


def test_real_aperture_has_a_short_start_but_no_leading_decimal():
    # Several specks precede 678. Minimize only the geometric observation.
    with Image.open(GAZETTE) as im:
        gray = np.asarray(im.convert("L"))
    settings = dict(levels=(105, 164), body=(16, 46), budget=2)
    original = first_run(gray, **settings)
    out = optimize_first(gray, **settings)
    assert out["initial_observations"] == 1393
    assert out["lower_bound"] == out["observations"] == out["arithmetic_bound"] == 255
    assert out["minimum_proved"] and out["gap"] == out["nodes"] == 0
    receipt = json.loads(json.dumps(out["receipt"], allow_nan=False))
    assert receipt["lower_bound"] == 231
    assert receipt == dict(original, samples=receipt["samples"], observations=255)
    raw = gray.tobytes()
    assert not check(receipt, raw)["minimum_checked"]
    checked = verify(receipt, raw, explain=True)
    assert checked["arithmetic_minimum_checked"]
    assert checked["wall_cases"] == [
        dict(failing_start=29, demand=1, walls=[21, 22, 23], base=333, same_count=333, surplus=385),
        dict(
            failing_start=None, demand=0, walls=[21, 22, 31], base=241, same_count=255, surplus=293
        ),
    ]
    for key, value in (("lower_bound", 255), ("minimum_proved", True)):
        with pytest.raises(ValueError):
            verify(dict(receipt, **{key: value}), raw)
    wrong = deepcopy(receipt)
    wrong["samples"][0][2] ^= 1
    with pytest.raises(ValueError):
        verify(wrong, raw)


@pytest.mark.parametrize("h,d,m", [(2, 1, 1), (4, 2, 2), (128, 1, 253), (8192, 1, 1)])
def test_incompatible_rows(h, d, m):
    crop = construction(h, d, m)
    s = optimize_first(crop, body=[0, h], budget=d - 1)
    assert s["initial_observations"] == 3 * d + h * (m + d)
    assert s["observations"] == s["lower_bound"] == d * (m + 3 + h)
    assert verify(s["receipt"], crop.tobytes())["arithmetic_minimum_checked"]


@pytest.mark.parametrize("budget", [0, 2, 4])
def test_original_birr_receipt_unchanged(budget):
    raw = (ROOT / "examples/434/crop.gray").read_bytes()
    image = np.frombuffer(raw, dtype="u1").reshape(32, 56)
    kw = dict(body=[11, 23], levels=[153, 179], budget=budget)
    s = optimize_first(image, **kw, nodes=40)
    assert s["receipt"] == first_run(image, **kw)
    assert s["nodes"] == 0
    if budget == 4:
        assert s["termination"] == "insufficient" and not s["minimum_proved"]
        assert s["gap"] is s["observations"] is s["lower_bound"] is None
        assert not verify(s["receipt"], raw)["forced"]
    else:
        assert s["termination"] == "optimal" and s["minimum_proved"]


INK = [0, 0, 0, 16, 0, 32, 0, 10, 0, 0]
PAPER = [91, 127, 127, 111, 127, 95, 127, 117, 127, 62]


def shifting_rows():
    cols = [
        [0 if a & (1 << y) else 255 if b & (1 << y) else 128 for y in range(7)]
        for a, b in zip(INK, PAPER, strict=True)
    ]
    return np.array(cols, dtype="u1").T


def test_bounds_tighten_to_independent_subset_optimum():
    gray = shifting_rows()
    # Exhaust all eligible wall subsets and every feasible row selection.
    walls = sum(1 << x for x, p in enumerate(PAPER) if p == 127)
    prices = [exhaustive_rows(INK, PAPER, 7, (0, 7), 3, s) for s in subsets(walls)]
    optimum = min(c for c in prices if c is not None)
    assert optimum == 48
    previous = 0, 70
    for nodes in (0, 1, 2, 4, 40):
        out = optimize_first(gray, body=(0, 7), budget=2, nodes=nodes)
        lb, ub = out["lower_bound"], out["observations"]
        assert previous[0] <= lb <= optimum <= ub <= previous[1]
        assert out["gap"] == ub - lb and out["nodes"] <= nodes
        assert out["minimum_proved"] is (lb == ub)
        assert verify(out["receipt"], gray.tobytes())["arithmetic_bound"] == 46
        assert not out["receipt"]["minimum_proved"]
        if nodes == 0:
            assert (lb, ub, out["termination"]) == (46, 52, "node_limit")
        previous = lb, ub
    assert previous == (48, 48)
    assert out["termination"] == "optimal"


@pytest.mark.parametrize(
    "guard,cap,finished_root",
    [
        ("MAX_PAIRS", 0, False),
        ("MAX_WORK", 0, False),
        ("MAX_WORK", 200, False),  # Interrupt the first node partway through.
        ("MAX_WORK", 400, True),
        ("MAX_WORK", 800, True),
    ],
)
def test_interrupted_search_still_returns_certified_bounds(monkeypatch, guard, cap, finished_root):
    monkeypatch.setattr(_barriers, guard, cap)
    gray = shifting_rows()
    out = optimize_first(gray, body=(0, 7), budget=2, nodes=40)
    assert out["termination"] == "work_limit" and out["gap"] > 0
    assert out["lower_bound"] <= 48 <= out["observations"]
    assert (out["nodes"] > 0) is finished_root
    assert check(out["receipt"], gray.tobytes())["forced"]


def test_extra_wall_can_reduce_the_optimum():
    # Every two-wall proof costs at least 24. Three walls permit 19.
    gray = np.full((3, 11), 255, dtype="u1")
    gray[0, [0, 8]] = 0
    gray[:, 10] = 0
    kw = dict(body=(0, 3), budget=1)
    original = optimize_first(gray, **kw)
    assert (original["lower_bound"], original["observations"]) == (19, 24)
    result = optimize_first(gray, **kw, nodes=8)
    checked = verify(result["receipt"], gray.tobytes(), explain=True)
    assert checked["wall_cases"] == [
        dict(failing_start=None, demand=0, walls=[1, 9], base=18, same_count=24, surplus=19)
    ]
    assert result["observations"] == 19 and checked["arithmetic_minimum_checked"]
    assert result["minimum_proved"] and not result["receipt"]["minimum_proved"]


@pytest.mark.parametrize(
    "h,w,body",
    [(3, 3, (0, 3)), (4, 2, (1, 3)), (3, 2, (0, 1))],
)
def test_every_source_with_a_fixed_band(h, w, body):
    state = all_fields(h, w, body)
    assert state["fields"] == 3 ** (h * w)
    assert 0 < state["arithmetic"] <= state["forced"]


def test_no_silent_input_coercion():
    a = shifting_rows()
    for n in (-1, True, 1.5, None, "1", 1025):
        with pytest.raises(ValueError):
            optimize_first(a, body=(0, 7), nodes=n)
    with pytest.raises(ValueError):
        optimize_first(np.ma.asarray(a), body=(0, 7))
    with pytest.raises(ValueError):
        optimize_first(a, body=(0, 8))
