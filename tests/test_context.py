"""Review-priority semantics, ties, treatment controls and safety checks."""

import json
from copy import deepcopy
from itertools import product
from pathlib import Path

import numpy as np
import pytest

from benchmarks.aperture.metrics import ap_by_scan, apply_curve, calibration_fit, decisions, rank
from inkproof.context import context_priority, extension

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "examples/aperture"
SAMPLE = PACK / "f069ac074d9b533d7b520eaa1b251640.json"


def test_extension_requires_repeated_evidence():
    case = json.loads(SAMPLE.read_bytes())
    risk = context_priority(case)
    assert risk["priority"] == 1 and risk["corroborated_extension"]
    assert risk["extension"] == {"side": "right", "extra": "8", "reading": "7,18"}
    assert 0 < risk["doubt"] < 0.01
    for key in ["original", "left", "right", "wide", "paper"]:
        altered = deepcopy(case["views"])
        altered[key]["greedy"]["text"] = "42"
        assert extension(altered) is None
    altered = deepcopy(case)
    altered["geometry"]["edges"]["right"]["distance"] = 5
    assert context_priority(altered)["priority"] == risk["doubt"]
    altered["claim"] = "7,18"
    with pytest.raises(ValueError):
        context_priority(altered)
    mirror = {"original": "730", "paper": "730", "right": "730", "left": "1730", "wide": "1730"}
    assert extension({k: {"greedy": {"text": t}} for k, t in mirror.items()})["side"] == "left"


def test_unknown_and_expansion_harm_are_not_auto_confirmed():
    row = json.loads((PACK / "3771deb5bc7bfa5a94b0c9907f9e097b.json").read_bytes())
    assert not context_priority(row)["corroborated_extension"]
    row["views"]["wide"]["support"] = None
    assert context_priority(row)["priority"] == 1 and context_priority(row)["doubt"] is None


def items():
    return [
        dict(id=f"{i:03d}", wrong=i in (3, 4, 8), scan=i % 3, scores={"s": i // 2})
        for i in range(12)
    ]


def test_ap_at_ties_and_cluster_replication():
    rows = items()
    scores = rank(rows, "s")
    assert scores["ap"] == pytest.approx((1 / 4 + 2 / 8 + 3 / 10) / 3)
    assert scores["to_recall"] == {50: 8, 80: 10, 90: 10}
    assert rank(reversed(rows), "s") == scores
    all_tied = [dict(x, scores={"s": 1}) for x in rows]
    item = rank(all_tied, "s")
    assert item["ap"] == 1 / 4
    assert item["review"][10]["expected"] == 0.5
    factors = np.array(list(product(range(4), repeat=3)))
    values = ap_by_scan(rows, "s", {i: i for i in range(3)}, factors)
    for w, a in zip(factors, values, strict=True):
        copies = [x for x in rows for _ in range(w[x["scan"]])]
        expect = rank(copies, "s")["ap"]
        if expect is None:
            assert np.isnan(a)
        else:
            assert a == pytest.approx(expect)


def test_calibration_cuts_do_not_split_ties():
    rows = [dict(r, scores={"s": r["scores"]["s"] / 6}) for r in items()]
    ac = calibration_fit(rows, "s")
    ys = [apply_curve(i / 100, ac) for i in range(101)]
    assert ys == sorted(ys) and 0 < ys[0] <= ys[-1] < 1
    assert ac == calibration_fit(rows[::-1], "s")


def test_wrong_to_wrong_survives_the_audit():
    rows = [
        dict(
            scores={"warning": 1, "repeat": 0},
            side=None,
            wrong=a != "10",
            reads={"original": a, "paper": a, "wide": b},
            label="10",
        )
        for a, b in [("10", "12"), ("20", "10"), ("30", "31"), ("10", "10")]
    ]
    stat = decisions(rows)["always_widen"]
    assert stat == dict(
        changed=3,
        fixed=1,
        damaged=1,
        changed_wrong_to_other_wrong=1,
        wrong_proposals=2,
        precision=1 / 3,
        net=0,
    )
