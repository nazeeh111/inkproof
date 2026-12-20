"""Literal bit-flip oracle and receipt checks on self-contained examples."""

import json
import subprocess
import sys
from copy import deepcopy
from fractions import Fraction
from functools import cache
from itertools import combinations, product
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from inkproof.trimmed import TRIMS, trimmed_position
from tools.verify_trimmed import verify_trimmed


@cache
def _geometry(a, b):
    delta = Fraction(sum(a), 2) - Fraction(sum(b), 2)
    radius = Fraction(18, 100) * (a[1] - a[0] + 1)
    label = "super" if delta >= radius else "sub" if delta <= -radius else "baseline"
    minus, plus = 50 * (delta - radius), 50 * (delta + radius)
    assert minus.denominator == plus.denominator == 1
    return label, minus.numerator, plus.numerator


def _oracle(gray, left, right, rule, levels, k):
    """Enumerate actual pixel subsets and every cutoff, without dominance shortcuts."""
    points = [
        (x, y) for x0, y0, x1, y1 in (left, right) for y in range(y0, y1) for x in range(x0, x1)
    ]
    labels = set()
    bounds = {"minus": [float("inf"), -float("inf")], "plus": [float("inf"), -float("inf")]}
    for q in range(levels[0], levels[1] + 1):
        ink = {(x, y) for x, y in points if gray[y, x] <= q}
        for cost in range(k + 1):
            for edits in combinations(points, cost):
                rows = [[], []]
                for x, y in ink.symmetric_difference(edits):
                    rows[int(x >= right[0])].append(y)
                ends = []
                for samples in rows:
                    t = {"raw": 0, "budget": k, "2pct": len(samples) * 2 // 100}[rule]
                    support = sorted(samples)[t : len(samples) - t]
                    if not support:
                        return "insufficient_ink", None
                    ends.append((support[0], support[-1]))
                label, minus, plus = _geometry(*ends)
                labels.add(label)
                for name, score in (("minus", minus), ("plus", plus)):
                    limits = bounds[name]
                    limits[0] = min(limits[0], score)
                    limits[1] = max(limits[1], score)
    return labels.pop() if len(labels) == 1 else "position_varies", bounds


def _compare(gray, a, b, rule, levels, k):
    label, expected = _oracle(gray, a, b, rule, levels, k)
    report = trimmed_position(gray, a, b, trim=rule, levels=levels, budget=k)
    assert (report["position"] or report["reason"]) == label
    if expected is None:
        assert "margins" not in report
    else:
        for name, pair in expected.items():
            assert [report["margins"][name][side]["value"] for side in ("lower", "upper")] == pair
    assert verify_trimmed(json.loads(json.dumps(report, allow_nan=False)))


def test_all_binary_pairs_of_two_by_two_marks():
    assert TRIMS == ("raw", "budget", "2pct")
    for pixels in product((0, 255), repeat=8):
        gray = np.array(pixels, dtype=np.uint8).reshape(2, 4)
        for rule, k in product(TRIMS, range(5)):
            _compare(gray, (0, 0, 2, 2), (2, 0, 4, 2), rule, (128, 128), k)


def test_grayscale_subsets_with_gaps_ties_and_offsets():
    rng = np.random.default_rng(9206)
    for i in range(20):
        gray = rng.choice(np.array([0, 0, 80, 80, 81, 82, 84, 255], np.uint8), (6, 8))
        before = gray.copy()
        for rule in TRIMS:
            _compare(gray, (1, 1, 3, 5), (4, 2, 6, 5), rule, (80, 84), i % 5)
        np.testing.assert_array_equal(before, gray)


def test_four_edits_with_nonempty_budget_trim():
    gray = np.zeros((15, 2), np.uint8)
    gray[2, 0] = gray[1, 1] = gray[13, 1] = 255
    _compare(gray, (0, 0, 1, 15), (1, 0, 2, 15), "budget", (80, 80), 4)


def test_budget_trim_across_distinct_grayscale_masks():
    gray = np.zeros((8, 4), np.uint8)
    gray[0] = [81, 255, 82, 255]
    gray[1] = [80, 82, 81, 81]
    gray[-1] = [255, 82, 80, 255]
    _compare(gray, (0, 0, 2, 8), (2, 0, 4, 8), "budget", (80, 82), 2)


def test_fraction_recomputed_across_49_to_50_edited_samples():
    gray = np.zeros((14, 5), np.uint8)
    gray[:2, :4] = 255
    gray[0, 0], gray[1, 0] = 0, 81
    _compare(gray, (0, 0, 4, 14), (4, 4, 5, 10), "2pct", (80, 81), 2)


@pytest.mark.parametrize(
    ("rows", "expected"),
    [([9, 10], "super"), ([18, 19], "sub"), ([10], "baseline"), ([18], "baseline")],
)
def test_raw_center_only_inclusive_script_boundaries(rows, expected):
    gray = np.full((30, 2), 255, dtype=np.uint8)
    gray[2:27, 0] = 128
    gray[rows, 1] = 128
    # Base center 14, height 25, inclusive decision radius 4.5.
    result = trimmed_position(
        gray, [0, 0, 1, 30], [1, 0, 2, 30], trim="raw", levels=(128, 128), budget=0
    )
    assert result["position"] == expected
    if expected != "baseline":
        margin = "minus" if expected == "super" else "plus"
        assert result["margins"][margin]["lower"]["value"] == 0
    assert verify_trimmed(result)


def test_cutoff_is_shared_and_inclusive():
    # The same threshold moves both centers together, preserving baseline.
    gray = np.array([[176, 176], [255, 255], [80, 80]], np.uint8)
    result = trimmed_position(gray, [0, 0, 1, 3], [1, 0, 2, 3], trim="raw", budget=0)
    assert result["position"] == "baseline"
    assert result["distinct_thresholds"] == 2
    assert result["margins"]["minus"]["lower"]["threshold"] == 176
    assert verify_trimmed(result)


def test_full_area_and_cutoff_limits():
    # Maximal count and no available insertions in either mark.
    gray = np.zeros((1, 65536), np.uint8)
    result = trimmed_position(
        gray, (0, 0, 32768, 1), (32768, 0, 65536, 1), trim="2pct", levels=(0, 254), budget=4
    )
    assert result["position"] == "baseline" and verify_trimmed(result)
    assert result["margins"]["plus"]["upper"]["first"]["t"] == 655


def _shared_budget(k, **kwargs):
    gray = np.full((5, 4), 255, np.uint8)
    gray[1:4] = 0
    return trimmed_position(gray, (0, 0, 2, 4), (2, 1, 4, 5), trim="raw", budget=k, **kwargs)


def test_budget_is_shared_and_may_be_split():
    one = _shared_budget(1)
    two = _shared_budget(2)
    assert one["position"] == "baseline"
    assert two["reason"] == "position_varies" and two["position"] is None
    event = two["margins"]["plus"]["lower"]
    assert len(event["first"]["insert"]) == len(event["second"]["insert"]) == 1
    assert verify_trimmed(one) and verify_trimmed(two)


def test_too_little_ink_even_if_some_remains():
    gray = np.zeros((7, 2), np.uint8)
    args = (gray, (0, 0, 1, 7), (1, 0, 2, 7))
    assert "margins" in trimmed_position(*args, budget=2)
    gray[0, 1] = 81
    report = trimmed_position(*args, budget=2)
    assert report["reason"] == "insufficient_ink"
    mark = report["undefined"]["second"]
    assert mark["ink"] == 2 * mark["t"] == 4 and mark["interval"] is None
    assert verify_trimmed(report)
    report["undefined"]["second"]["interval"] = [1, 1]
    with pytest.raises(ValueError):
        verify_trimmed(report)


def test_real_raster_and_isolated_python_replay():
    image = Image.new("L", (72, 46), 255)
    draw = ImageDraw.Draw(image)
    draw.text((4, 10), "x", fill=0, font=ImageFont.load_default(size=30))
    draw.text((36, 3), "2", fill=0, font=ImageFont.load_default(size=15))
    gray = np.asarray(image)
    left, right = (0, 0, 32, 46), (32, 0, 72, 46)
    crops = (gray[:, :32].tobytes(), gray[:, 32:].tobytes())
    result = trimmed_position(gray, left, right)
    assert verify_trimmed(result, crops=crops)
    assert result["position"] == "super"
    script = Path(__file__).resolve().parents[1] / "tools" / "verify_trimmed.py"
    checked = subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(script)],
        input=json.dumps(result),
        capture_output=True,
        text=True,
        check=True,
    )
    assert checked.stdout.strip() == "Verified super"
    compact = trimmed_position(gray, left, right, detail=False)
    assert "crops" not in compact and verify_trimmed(compact, crops=crops)
    with pytest.raises(ValueError):
        verify_trimmed(compact)
    with pytest.raises(ValueError):
        verify_trimmed(result, crops=crops[::-1])


def test_reject_tampering_including_attainable_nonextreme_values():
    good = _shared_budget(2)
    for key, value in (
        ("status", "bounded"),
        ("position", "super"),
        ("hashes", ["x", "y"]),
        ("budget", True),
        ("distinct_thresholds", 2),
        ("trim", "budget"),
    ):
        with pytest.raises(ValueError):
            verify_trimmed(dict(good, **{key: value}))
    for bad_edit in ([[0, 1]], [[0, 0], [0, 0]], [[2, 0]], [[0, 0], [1, 0]], [[False, 0]]):
        report = deepcopy(good)
        report["margins"]["plus"]["lower"]["first"]["insert"] = bad_edit
        with pytest.raises(ValueError):
            verify_trimmed(report)
    # This upper witness is real and its score is correct, but it cannot prove the minimum.
    pair = good["margins"]["plus"]
    pair["lower"] = pair["upper"]
    with pytest.raises(ValueError, match="incorrect bound"):
        verify_trimmed(good)


def test_input_contract():
    gray = np.zeros((513, 66), dtype=np.uint8)
    a, b = (0, 0, 1, 1), (1, 0, 2, 1)
    for bad in (
        dict(trim="auto"),
        dict(budget=True),
        dict(budget=5),
        dict(budget=-1),
        dict(levels=(0, 255)),
        dict(levels=(176, 80)),
        dict(levels=(True, 80)),
        dict(detail=1),
    ):
        with pytest.raises(ValueError):
            trimmed_position(gray, a, b, **bad)
    for first, second in (
        (b, a),
        (a, a),
        ((0, 0, 1, 0), b),
        (a, (1, 0, 2, 513)),
        (a, (1, 0, 66, 512)),
        (a, (1, 0, 67, 1)),
        ((False, 0, 1, 1), b),
    ):
        with pytest.raises(ValueError):
            trimmed_position(gray, first, second)
    for wrong in (gray.astype(float), gray[:, :, None], gray.tolist()):
        with pytest.raises(ValueError):
            trimmed_position(wrong, a, b)
