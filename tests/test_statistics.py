from itertools import permutations

import numpy as np
import pytest

from benchmarks.study.metrics import (
    _multiplicities,
    _resample_ap,
    calibration,
    calls,
    closed,
    fit_calibrator,
    probability,
    ranking,
    resample,
)
from benchmarks.trials import controlled


def test_threshold_precision_recall_includes_all_ties():
    for order in permutations([0, 1, 1, 0]):
        result = ranking(order, [0.5] * 4, curve=True)
        assert result["ap"] == 0.5 and result["effort_at_80"] == pytest.approx(0.8)
        assert result["recall_at_10"] == 0.1 and len(result["pr"]) == 1
    example = ranking([1, 0, 1, 0], [3, 2, 1, 0])
    assert example["ap"] == pytest.approx((1 + 2 / 3) / 2)
    assert ranking([0, 0], [1, 0])["ap"] is None
    assert ranking([1, 1, 1], [2, 0, 1])["ap"] == 1
    with pytest.raises(ValueError):
        ranking([1, 1], [np.nan, 2])


def test_cluster_ap_matches_explicit_replication():
    groups = ["a", "b", "b", "b", "c", "d", "d"]
    truth = np.array([0, 1, 0, 1, 1, 0, 0])
    scores = np.array([0, 0.2, 0.2, -0.9, 0.9, 0, 0.5])
    keys, multiplicities, lookup = _multiplicities(groups, 500, 72)
    values = _resample_ap(truth, scores, keys, multiplicities)
    assert len(values[lookup]) == 500
    for row, value in zip(multiplicities, values, strict=True):
        ids = np.repeat(np.arange(len(truth)), row[keys])
        got = ranking(truth[ids], scores[ids])["ap"]
        if got is not None:
            assert value == pytest.approx(got)
        else:
            assert np.isnan(value)


def example():
    truth = ["1", "2", "3", "4", "5", "6", "7", "8"]
    claims = ["8", "7", "7", "4", "5", "1", "7", "8"]
    states = ["flag", "flag", "supported", "flag", "supported", "abstain", "abstain", "supported"]
    fixes = ["1", "0", None, "0", None, None, None, None]
    rows = []
    for i, target in enumerate(truth):
        v = 1.0 if claims[i] != target else -1.0
        rows.append(
            dict(
                family=str(i // 3),
                claim=claims[i],
                truth=target,
                status=states[i],
                suggestion=fixes[i],
                scores={"inkproof": v, "null": 0.0},
            )
        )
    return rows


def test_abstentions_and_false_suggestions_have_distinct_denominators():
    rows = example()
    result = calls(rows)
    assert result["errors"] == 4 and result["true_flags"] == 2 and result["false_flags"] == 1
    assert result["recall"] == 0.5 and result["precision"] == pytest.approx(2 / 3)
    assert result["support_error_rate"] == pytest.approx(1 / 3)
    assert result["coverage"] == 0.75 and result["selective_accuracy"] == pytest.approx(4 / 6)
    assert result["false_correction_rate"] == 0.25
    assert result["wrong_on_error"] == 1 and result["suggestion_precision"] == pytest.approx(1 / 3)
    assert calls([])["recall"] is None
    result = resample(rows, ["inkproof", "null"], draws=4000, seed=37)
    assert result["paired_gain"]["null"]["low"] >= 0


def test_calibration_bins_and_direction():
    result = calibration([0, 1, 1, 1], [0.0, 0.05, 0.5, 1.0])
    assert result["bins"][0]["observed"] == 1 and result["bins"][9]["observed"] == 1
    assert result["ece"] == pytest.approx((0.95 + 0.5) / 4)
    rows = example()
    y = probability(rows, fit_calibrator(rows, ["inkproof"]))
    assert y[0] > 0.5 and y[-1] < 0.5
    with pytest.raises(ValueError):
        calibration([0], [1.3])


def test_corruptions_do_not_depend_on_the_ocr_or_decorative_labels():
    values = ["12·5", "48.6", "+1", "15", "67,223", "103", "-4", "77", "5", "09"]
    record = {
        "id": "p",
        "words": [dict(id=str(i), text=t, box=[0, i, 10, i + 1]) for i, t in enumerate(values)],
    }
    trials = controlled(record)
    assert len(trials) == 10 and sum(r["claim"] != r["truth"] for r in trials) == 2
    assert [r["truth"] for r in trials] == values and all(r["truth"] != r["foil"] for r in trials)
    for item in record["words"]:
        item["confidence"] = 0.9999
    assert controlled(record) == trials
    sample = [
        dict(closed_tie=False, closed_decision=True, closed_strict=True),
        dict(closed_tie=True, closed_decision=False, closed_strict=False),
    ]
    assert closed(sample)["strict_accuracy"] == 0.5
    assert closed(sample)["selective_accuracy"] == 1.0
