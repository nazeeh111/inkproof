"""Regression tests for strict separator replay and diagnostic text drift."""

import pytest

from benchmarks.attribution.replay_reader import OBSERVED, require_replay


def changed():
    return {
        "studies": {
            "disjoint": {
                "changed_winner": [],
                "sdk_withheld": [],
                "changed_greedy": [OBSERVED[0]],
                "greedy_examples": [list(OBSERVED)],
            }
        }
    }


def test_strict_by_default():
    with pytest.raises(ValueError, match="Greedy text"):
        require_replay(changed())
    require_replay(changed(), True)


def test_retains_both_variants_but_no_others():
    same = changed()
    same["studies"]["disjoint"].update(changed_greedy=[], greedy_examples=[])
    require_replay(same, True)
    require_replay(same)
    for k in ("changed_winner", "sdk_withheld", "changed_greedy", "greedy_examples"):
        report = changed()
        report["studies"]["disjoint"][k].append(OBSERVED[0])
        with pytest.raises(ValueError):
            require_replay(report, True)
    for i in range(3):
        report = changed()
        report["studies"]["disjoint"]["greedy_examples"][0][i] = "altered"
        with pytest.raises(ValueError):
            require_replay(report, True)
    report = changed()
    report["studies"]["first"] = report["studies"].pop("disjoint")
    with pytest.raises(ValueError):
        require_replay(report, True)
