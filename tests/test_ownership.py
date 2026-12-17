"""Check conditional ownership on small, explicit geometry and bridge cases."""

from copy import deepcopy

import numpy as np
import pytest

from inkproof import ownership
from inkproof.layout import inspect_layout
from inkproof.ownership import inspect_ownership


def word(key, *box):
    return {"id": key, "box": list(box), "text": key}


def crowded(ruled=False):
    gray = np.full((90, 100), 255, dtype=np.uint8)
    gray[10:23, 62:78] = 0
    for x in (12, 62):
        gray[36:50, x : x + 16] = 0
        gray[60:74, x : x + 16] = 0
        if ruled:
            gray[4:85, x] = 0
    words = [
        word("value", 55, 42, 85, 80),
        word("row", 5, 31, 35, 68),
        word("column", 55, 3, 85, 27),
        word("upper", 55, 32, 85, 54),
        word("lower", 5, 54, 35, 80),
    ]
    return gray, words, [{"kind": "cell", "ids": ["value", "row", "column"]}]


@pytest.mark.parametrize("method", ["connected", "exclusive"])
def test_shared_ink_can_withdraw_but_never_reverse_support(method):
    gray, words, claims = crowded()
    gray.setflags(write=False)
    old = inspect_layout(gray, words, claims)
    assert old[0]["status"] == "supported"
    original = deepcopy((words, claims, old))
    revised = inspect_ownership(gray, words, claims, observations=old, method=method)
    assert revised == inspect_ownership(gray, words[::-1], claims, method=method)
    assert revised[0]["status"] == "abstain"
    trace = revised[0]["evidence"]["ownership"]
    assert trace["original_status"] == "supported"
    assert trace["remeasured_status"] == "flag"
    assert trace["shared_ink_pixels"] == [128, 128, 0]
    assert revised[0]["evidence"]["row_offset_px"] > old[0]["evidence"]["row_offset_px"]
    assert (words, claims, old) == original


def test_a_rule_can_join_marks_from_different_rows():
    # A rule touches both rows at the left edge of their ink. Both connected
    # components acquire a unique pixel in each of two competing crops.
    gray, words, claims = crowded(ruled=True)
    assert inspect_ownership(gray, words, claims)[0]["status"] == "supported"
    strict = inspect_ownership(gray, words, claims, method="exclusive")
    assert strict[0]["status"] == "abstain"


def test_uncontested_ink_preserves_support_and_other_findings():
    gray, words, _ = crowded()
    # A little padding overlaps only paper. Foreground is exclusive.
    words[0]["box"][1] = 51
    words[1]["box"][3] = 58
    claims = [
        {"kind": "order", "ids": ["row", "upper"]},
        {"kind": "order", "ids": ["upper", "row"]},
        {"kind": "field", "ids": ["value"], "value": "value"},
    ]
    old = inspect_layout(gray, words, claims, coverage=True)
    assert [o["status"] for o in old[:3]] == ["supported", "flag", "supported"]
    assert inspect_ownership(gray, words, claims, observations=old) == old
    words.append(word("duplicate", *words[3]["box"]))
    old = inspect_layout(gray, words, claims, coverage=True)
    revised = inspect_ownership(gray, words, claims, observations=old)
    assert revised[0]["status"] == "abstain"
    assert revised[0]["evidence"]["ink_boxes"][1] is None
    assert revised[1:] == old[1:]


def test_a_contested_box_is_measured_once(monkeypatch):
    gray, words, claims = crowded()
    original = ownership._core
    calls = []

    def counted(mask, box):
        calls.append(box)
        return original(mask, box)

    monkeypatch.setattr(ownership, "_core", counted)
    outcome = inspect_ownership(gray, words, claims * 100)
    assert len(outcome) == 100 and all(o["status"] == "abstain" for o in outcome)
    assert len(calls) == len(set(calls)) == 2


def test_refuse_unmatched_observations_and_unknown_methods():
    gray, words, claims = crowded()
    old = inspect_layout(gray, words, claims)
    with pytest.raises(ValueError):
        inspect_ownership(gray, words, list(reversed(claims)) * 2, observations=old)
    with pytest.raises(ValueError):
        inspect_ownership(gray, words, claims, method="guess")
